# SPDX-License-Identifier: MPL-2.0
"""[NRFU] Verify the distributed anycast gateway MAC on the VXLAN EVPN fabric.

PyATS Direct-to-Device (D2D) test. The anycast gateway MAC must be identical on
every VTEP — a mismatch silently breaks east-west (inter-subnet) routing. For
each VTEP this test runs `show running-config | include anycast-gateway-mac` and
asserts the configured MAC equals the expected value from the data model
(`fabric.overlay.anycast_gateway_mac`). Because every VTEP is checked against the
same expected value, consistency across the fabric is verified too.

Spines are not VTEPs and have no anycast gateway MAC, so the test is SKIPPED for
them. Credentials come from NXOS_USERNAME / NXOS_PASSWORD. The device-inventory
contract lives in the shared `_nxos_base.NXOSTestBase`.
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

TITLE = "Verify Distributed Anycast Gateway MAC"

_MAC_RE = re.compile(r"([0-9a-fA-F]{4}\.[0-9a-fA-F]{4}\.[0-9a-fA-F]{4})")


def _mac_from_text(text: str) -> str | None:
    """Extract the MAC from `... anycast-gateway-mac XXXX.XXXX.XXXX` output."""
    m = _MAC_RE.search(text or "")
    return m.group(1).lower() if m else None


class TestAnycastGatewayMac(NXOSTestBase):
    """[NX-OS] Verify each VTEP's anycast gateway MAC matches the fabric intent."""

    @aetest.test  # type: ignore[misc]
    def test_anycast_gateway_mac(self, steps: Any) -> None:
        """Entry point — delegates to the framework's async verification runner."""
        self.run_async_verification_test(steps)

    def get_items_to_verify(self) -> list[dict[str, Any]]:
        """One context per device; non-VTEP devices are flagged to be skipped."""
        dd = self.device_data or {}
        return [
            {
                "check_type": "anycast_gateway_mac",
                "hostname": self.hostname,
                "is_vtep": dd.get("is_vtep", False),
                "expected_mac": dd.get("expected_anycast_gw_mac"),
            }
        ]

    async def verify_item(self, semaphore: Any, client: Any, context: dict[str, Any]) -> Any:
        async with semaphore:
            hostname = context.get("hostname")
            context["display_context"] = "Anycast Gateway -> MAC"

            if not context.get("is_vtep"):
                return self.format_verification_result(
                    status=ResultStatus.SKIPPED,
                    context=context,
                    reason=f"{hostname} is not a VTEP (no anycast gateway MAC) — skipped.",
                )

            expected = context.get("expected_mac")
            if not expected:
                return self.format_verification_result(
                    status=ResultStatus.SKIPPED,
                    context=context,
                    reason="No fabric.overlay.anycast_gateway_mac in the data model — skipped.",
                )
            expected_norm = str(expected).lower()

            command = "show running-config | include anycast-gateway-mac"
            context["api_context"] = self.build_api_context("Anycast GW MAC", hostname or "switch")

            start = time.time()
            try:
                with self.test_context(context["api_context"]):
                    output = await self.execute_command(command)
                actual = _mac_from_text(output)
            except Exception as e:  # noqa: BLE001
                return self.format_verification_result(
                    status=ResultStatus.FAILED,
                    context=context,
                    reason=f"Failed to execute '{command}' on {hostname}: {e}",
                    api_duration=time.time() - start,
                )

            api_duration = time.time() - start
            context["actual_mac"] = actual
            context["expected_mac"] = expected_norm

            if actual is None:
                return self.format_verification_result(
                    status=ResultStatus.FAILED,
                    context=context,
                    reason=f"No anycast gateway MAC configured on {hostname} (expected {expected_norm}).",
                    api_duration=api_duration,
                )
            if actual == expected_norm:
                return self.format_verification_result(
                    status=ResultStatus.PASSED,
                    context=context,
                    reason=f"Anycast gateway MAC on {hostname} is {actual} (matches intent).",
                    api_duration=api_duration,
                )
            return self.format_verification_result(
                status=ResultStatus.FAILED,
                context=context,
                reason=f"Anycast gateway MAC mismatch on {hostname}: {actual} (expected {expected_norm}).",
                api_duration=api_duration,
            )
