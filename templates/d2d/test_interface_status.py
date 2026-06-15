# SPDX-License-Identifier: MPL-2.0
"""[NRFU] Verify fabric uplink interface status and MTU on the VXLAN fabric.

PyATS Direct-to-Device (D2D) test. For each fabric uplink interface (derived from
`fabric.underlay.links`) it runs `show interface <intf>` and asserts:
  * the interface is operationally up, and
  * its MTU is at least the required jumbo value (`fabric.underlay.mtu`, 9216) —
    a too-small underlay MTU silently breaks VXLAN, and
  * input/output error counters are zero (when available from the parser).

One result is produced per interface for granular reporting. Credentials come
from NXOS_USERNAME / NXOS_PASSWORD. The device-inventory contract lives in the
shared `_nxos_base.NXOSTestBase`.
"""

import os
import re
import sys
import time
from typing import Any

from pyats import aetest

from nac_test.pyats_core.reporting.types import ResultStatus

# nac-test imports each test file in isolation and does not add this directory to
# sys.path, so make the shared base importable before importing it.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _nxos_base import NXOSTestBase  # noqa: E402

TITLE = "Verify Fabric Uplink Interfaces Up With Jumbo MTU"

_UP_RE = re.compile(r"\bis up\b", re.IGNORECASE)
_DOWN_RE = re.compile(r"\bis down\b", re.IGNORECASE)
_MTU_RE = re.compile(r"\bMTU\s+(\d+)\s+bytes", re.IGNORECASE)


def _iface_from_genie(parsed: Any, intf: str) -> dict[str, Any] | None:
    """Pull {up, mtu, in_errors, out_errors} for an interface from Genie output."""
    if not isinstance(parsed, dict):
        return None
    data = parsed.get(intf)
    if not isinstance(data, dict):
        return None
    counters = data.get("counters", {}) if isinstance(data.get("counters"), dict) else {}
    oper = str(data.get("oper_status", data.get("enabled", ""))).lower()
    return {
        "up": oper in ("up", "true"),
        "mtu": data.get("mtu"),
        "in_errors": counters.get("in_errors"),
        "out_errors": counters.get("out_errors"),
    }


def _iface_from_text(text: str) -> dict[str, Any] | None:
    """Fallback: parse up/MTU from `show interface <intf>` raw text."""
    if not text:
        return None
    up = bool(_UP_RE.search(text)) and not _DOWN_RE.search(text)
    m = _MTU_RE.search(text)
    mtu = int(m.group(1)) if m else None
    return {"up": up, "mtu": mtu, "in_errors": None, "out_errors": None}


class TestFabricInterfaces(NXOSTestBase):
    """[NX-OS] Verify each fabric uplink is up, jumbo-MTU, and error-free."""

    @aetest.test  # type: ignore[misc]
    def test_fabric_interfaces(self, steps: Any) -> None:
        """Entry point — delegates to the framework's async verification runner."""
        self.run_async_verification_test(steps)

    def get_items_to_verify(self) -> list[dict[str, Any]]:
        """One context per fabric uplink interface on this switch."""
        dd = self.device_data or {}
        interfaces = dd.get("fabric_interfaces", []) or []
        if not interfaces:
            return [{"check_type": "interface", "hostname": self.hostname, "skip": True}]
        return [
            {
                "check_type": "interface",
                "hostname": self.hostname,
                "interface": intf,
                "expected_mtu": dd.get("expected_mtu", 9216),
            }
            for intf in interfaces
        ]

    async def verify_item(self, semaphore: Any, client: Any, context: dict[str, Any]) -> Any:
        async with semaphore:
            hostname = context.get("hostname")
            context["display_context"] = "Fabric Interface -> Status & MTU"

            if context.get("skip"):
                return self.format_verification_result(
                    status=ResultStatus.SKIPPED,
                    context=context,
                    reason=f"{hostname} has no fabric uplink interfaces in the data model — skipped.",
                )

            intf = context.get("interface")
            expected_mtu = int(context.get("expected_mtu", 9216))
            command = f"show interface {intf}"
            context["api_context"] = self.build_api_context("Fabric Interface", f"{hostname}:{intf}")

            start = time.time()
            try:
                with self.test_context(context["api_context"]):
                    output = await self.execute_command(command)
                info = _iface_from_genie(self.parse_output(command, output=output), intf)
                if info is None:
                    info = _iface_from_text(output)
            except Exception as e:  # noqa: BLE001
                return self.format_verification_result(
                    status=ResultStatus.FAILED,
                    context=context,
                    reason=f"Failed to execute or parse '{command}' on {hostname}: {e}",
                    api_duration=time.time() - start,
                )

            api_duration = time.time() - start
            if info is None:
                return self.format_verification_result(
                    status=ResultStatus.FAILED,
                    context=context,
                    reason=f"Could not read {intf} on {hostname}.",
                    api_duration=api_duration,
                )

            problems = []
            if not info.get("up"):
                problems.append("not up")
            mtu = info.get("mtu")
            if mtu is None:
                problems.append("MTU not reported")
            elif int(mtu) < expected_mtu:
                problems.append(f"MTU {mtu} < required {expected_mtu}")
            for direction in ("in_errors", "out_errors"):
                errs = info.get(direction)
                if errs is not None and int(errs) > 0:
                    problems.append(f"{direction}={errs}")

            if not problems:
                return self.format_verification_result(
                    status=ResultStatus.PASSED,
                    context=context,
                    reason=f"{hostname} {intf}: up, MTU {mtu} (>= {expected_mtu}), no errors.",
                    api_duration=api_duration,
                )
            return self.format_verification_result(
                status=ResultStatus.FAILED,
                context=context,
                reason=f"{hostname} {intf}: " + "; ".join(problems),
                api_duration=api_duration,
            )
