# SPDX-License-Identifier: MPL-2.0
"""[NRFU] Verify VXLAN VNI status and mapping on the VXLAN EVPN fabric.

PyATS Direct-to-Device (D2D) test. For each VTEP it runs `show nve vni` and, for
every VNI expected from the data model, asserts:
  * the VNI is present and in the `Up` state,
  * its type matches (L2 for networks' l2_vni, L3 for VRFs' vni), and
  * its mapping matches (L2 -> the network VLAN id; L3 -> the VRF name).

Expected VNIs come from the shared inventory (`expected_vnis`), built from
`fabric.networks` (L2VNIs) and `fabric.vrfs` (L3VNIs). One result is produced per
VNI for granular reporting; `show nve vni` is executed once (command cache).

Spines are not VTEPs, so the test is SKIPPED for them. Credentials come from
NXOS_USERNAME / NXOS_PASSWORD. The device-inventory contract lives in the shared
`_nxos_base.NXOSTestBase`.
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

TITLE = "Verify VXLAN VNI Status And Mapping"

# Interface VNI Multicast-group State Mode Type [BD/VRF] ...
_VNI_ROW = re.compile(
    r"^\s*\S*nve\S*\s+(?P<vni>\d+)\s+\S+\s+(?P<state>\S+)\s+\S+\s+(?P<type>L[23])\s+\[(?P<mapping>[^\]]+)\]"
)


def _vni_map_from_text(text: str) -> dict[int, dict[str, str]]:
    """Parse `show nve vni` -> {vni: {state, type, mapping}}."""
    result: dict[int, dict[str, str]] = {}
    for line in (text or "").splitlines():
        m = _VNI_ROW.match(line)
        if m:
            result[int(m.group("vni"))] = {
                "state": m.group("state"),
                "type": m.group("type").upper(),
                "mapping": m.group("mapping").strip(),
            }
    return result


def _vni_map_from_genie(parsed: Any) -> dict[int, dict[str, str]]:
    """Extract {vni: {state, type, mapping}} from a Genie-parsed dict (schema-tolerant)."""
    result: dict[int, dict[str, str]] = {}

    def walk(obj: Any) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                if (
                    isinstance(value, dict)
                    and "type" in value
                    and ("vni_state" in value or "state" in value)
                ):
                    try:
                        vni = int(key)
                    except (TypeError, ValueError):
                        vni = None
                    if vni is not None:
                        mapping = value.get("vlan", value.get("bd", value.get("vrf", "")))
                        result[vni] = {
                            "state": str(value.get("vni_state", value.get("state", ""))),
                            "type": str(value.get("type", "")).upper(),
                            "mapping": str(mapping).strip(),
                        }
                walk(value)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(parsed)
    return result


class TestVniStatus(NXOSTestBase):
    """[NX-OS] Verify each expected VNI is Up and correctly mapped on every VTEP."""

    @aetest.test  # type: ignore[misc]
    def test_vni_status(self, steps: Any) -> None:
        """Entry point — delegates to the framework's async verification runner."""
        self.run_async_verification_test(steps)

    def get_items_to_verify(self) -> list[dict[str, Any]]:
        """One context per expected VNI on VTEPs; a single skip context otherwise."""
        dd = self.device_data or {}
        if not dd.get("is_vtep"):
            return [{"check_type": "vni_status", "hostname": self.hostname, "skip": True}]
        return [
            {
                "check_type": "vni_status",
                "hostname": self.hostname,
                "vni": vni["vni"],
                "vni_type": vni["type"],
                "vni_mapping": vni["mapping"],
                "vni_name": vni.get("name"),
            }
            for vni in dd.get("expected_vnis", [])
        ]

    async def verify_item(self, semaphore: Any, client: Any, context: dict[str, Any]) -> Any:
        async with semaphore:
            hostname = context.get("hostname")
            context["display_context"] = "VXLAN VNI -> Status & Mapping"

            if context.get("skip"):
                return self.format_verification_result(
                    status=ResultStatus.SKIPPED,
                    context=context,
                    reason=f"{hostname} is not a VTEP (no VNIs) — skipped.",
                )

            command = "show nve vni"
            vni = context.get("vni")
            vtype = str(context.get("vni_type", "")).upper()
            mapping = str(context.get("vni_mapping", ""))
            name = context.get("vni_name")
            context["api_context"] = self.build_api_context(
                "VXLAN VNI", str(vni), name=name, type=vtype
            )

            start = time.time()
            try:
                with self.test_context(context["api_context"]):
                    output = await self.execute_command(command)
                vmap = _vni_map_from_text(output)
                if not vmap:
                    vmap = _vni_map_from_genie(self.parse_output(command, output=output))
            except Exception as e:  # noqa: BLE001
                return self.format_verification_result(
                    status=ResultStatus.FAILED,
                    context=context,
                    reason=f"Failed to execute or parse '{command}' on {hostname}: {e}",
                    api_duration=time.time() - start,
                )

            api_duration = time.time() - start
            found = vmap.get(int(vni)) if vni is not None else None

            if found is None:
                return self.format_verification_result(
                    status=ResultStatus.FAILED,
                    context=context,
                    reason=f"VNI {vni} ({name}) not present on {hostname}.",
                    api_duration=api_duration,
                )

            problems = []
            if found["state"].lower() != "up":
                problems.append(f"state {found['state']} (expected Up)")
            if vtype and found["type"] and found["type"] != vtype:
                problems.append(f"type {found['type']} (expected {vtype})")
            if mapping and found["mapping"] != mapping:
                kind = "VLAN" if vtype == "L2" else "VRF"
                problems.append(f"{kind} mapping {found['mapping']} (expected {mapping})")

            if not problems:
                return self.format_verification_result(
                    status=ResultStatus.PASSED,
                    context=context,
                    reason=(
                        f"VNI {vni} ({name}) Up and correctly mapped on {hostname} "
                        f"(type {vtype}, mapping {mapping})."
                    ),
                    api_duration=api_duration,
                )
            return self.format_verification_result(
                status=ResultStatus.FAILED,
                context=context,
                reason=f"VNI {vni} ({name}) on {hostname}: " + "; ".join(problems),
                api_duration=api_duration,
            )
