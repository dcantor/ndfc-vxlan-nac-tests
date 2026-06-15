# SPDX-License-Identifier: MPL-2.0
"""[NRFU] Verify OSPF underlay neighbor adjacencies on the VXLAN EVPN fabric.

PyATS Direct-to-Device (D2D) test. nac-test discovers any *.py under a `d2d/`
directory (or any class inheriting SSHTestBase) as a D2D test, SSHes to each
switch in the device inventory, and runs the verification per device.

For each switch it runs `show ip ospf neighbors`, collects every neighbor's
state, and asserts:
  * the number of neighbors equals the expected count derived from
    fabric.underlay.links in the data model, and
  * every neighbor is in the FULL state.

Device credentials come from environment variables NXOS_USERNAME / NXOS_PASSWORD
(the switch SSH login, NOT the NDFC controller credentials).

The NX-OS device-inventory contract lives in the shared `_nxos_base.NXOSTestBase`
(imported below) so it is defined once for all D2D tests.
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

TITLE = "Verify OSPF Underlay Neighbors Are FULL"

# OSPF neighbor states as they appear before the "/" in NX-OS output (FULL/ -, FULL/DR, ...)
_OSPF_STATES = ("FULL", "2-WAY", "INIT", "EXSTART", "EXCHANGE", "LOADING", "DOWN", "ATTEMPT")
_STATE_RE = re.compile(r"\b(" + "|".join(_OSPF_STATES) + r")\b\s*/", re.IGNORECASE)


def _states_from_genie(parsed: Any) -> list[str]:
    """Collect every neighbor 'state' value from a Genie-parsed dict (schema-tolerant)."""
    states: list[str] = []

    def walk(obj: Any) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                if key == "state" and isinstance(value, str):
                    states.append(value)
                else:
                    walk(value)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(parsed)
    return states


def _states_from_text(text: str) -> list[str]:
    """Fallback: pull neighbor states from raw `show ip ospf neighbors` text."""
    return [m.group(1).upper() for m in _STATE_RE.finditer(text or "")]


class TestOspfUnderlayNeighbors(NXOSTestBase):
    """[NX-OS] Verify OSPF underlay neighbors are present and FULL on each switch."""

    @aetest.test  # type: ignore[misc]
    def test_ospf_neighbors_full(self, steps: Any) -> None:
        """Entry point — delegates to the framework's async verification runner."""
        self.run_async_verification_test(steps)

    def get_items_to_verify(self) -> list[dict[str, Any]]:
        """One verification context per device (the framework runs this per switch)."""
        return [
            {
                "check_type": "ospf_underlay_neighbors",
                "hostname": self.hostname,
                "expected_neighbors": (self.device_data or {}).get("expected_ospf_neighbors"),
                "ospf_process": (self.device_data or {}).get("ospf_process"),
            }
        ]

    async def verify_item(self, semaphore: Any, client: Any, context: dict[str, Any]) -> Any:
        """Run `show ip ospf neighbors`, collect states, assert count + FULL."""
        async with semaphore:
            command = "show ip ospf neighbors"
            hostname = context.get("hostname")
            expected = context.get("expected_neighbors")
            api_context = self.build_api_context(
                "OSPF Underlay", hostname or "switch", process=context.get("ospf_process")
            )
            context["api_context"] = api_context
            context["display_context"] = "OSPF Underlay -> Neighbor State"

            start = time.time()
            try:
                with self.test_context(api_context):
                    output = await self.execute_command(command)
                # Prefer Genie-structured states; fall back to raw text.
                parsed = self.parse_output(command, output=output)
                states = _states_from_genie(parsed) if parsed else []
                if not states:
                    states = _states_from_text(output)
            except Exception as e:  # noqa: BLE001 — surface any device/parse error as a failure
                return self.format_verification_result(
                    status=ResultStatus.FAILED,
                    context=context,
                    reason=f"Failed to execute or parse '{command}' on {hostname}: {e}",
                    api_duration=time.time() - start,
                )

            api_duration = time.time() - start
            total = len(states)
            not_full = [s for s in states if s.upper() != "FULL"]
            context["total_neighbors"] = total
            context["expected_neighbors"] = expected
            context["neighbors_not_full"] = len(not_full)

            count_ok = expected is None or total == expected
            all_full = total > 0 and not not_full

            if count_ok and all_full:
                exp_txt = "any" if expected is None else str(expected)
                return self.format_verification_result(
                    status=ResultStatus.PASSED,
                    context=context,
                    reason=(
                        f"OSPF underlay healthy on {hostname}: {total} neighbor(s), "
                        f"all FULL (expected {exp_txt})."
                    ),
                    api_duration=api_duration,
                )

            problems = []
            if expected is not None and total != expected:
                problems.append(f"neighbor count {total}, expected {expected}")
            if total == 0:
                problems.append("no OSPF neighbors found")
            if not_full:
                problems.append(f"{len(not_full)} neighbor(s) not FULL: {', '.join(not_full)}")
            return self.format_verification_result(
                status=ResultStatus.FAILED,
                context=context,
                reason=(
                    f"OSPF underlay check FAILED on {hostname}: "
                    + "; ".join(problems)
                    + f". (states seen: {states or 'none'})"
                ),
                api_duration=api_duration,
            )
