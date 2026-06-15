# SPDX-License-Identifier: MPL-2.0
"""[NRFU] Verify PIM neighbor adjacencies on the VXLAN EVPN fabric underlay.

PyATS Direct-to-Device (D2D) test. For multicast-based BUM replication, PIM
sparse-mode runs on the fabric underlay point-to-point links (the same links
that run OSPF). For each switch it runs `show ip pim neighbor` and asserts:
  * at least one PIM neighbor is present, and
  * the number of PIM neighbors equals the expected count derived from
    fabric.underlay.links (one neighbor per underlay link end).

Unlike OSPF/BGP there is no per-neighbor "up" state to check — a neighbor's
presence in the table IS the adjacency — so this test validates presence/count.

Device credentials come from NXOS_USERNAME / NXOS_PASSWORD (switch SSH login,
NOT the NDFC controller credentials).

The NXOSTestBase below is intentionally duplicated from the other d2d files:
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

TITLE = "Verify PIM Neighbor Adjacencies On The Underlay"

_IP_RE = re.compile(r"^(\d{1,3}(?:\.\d{1,3}){3})\b")


def _neighbors_from_genie(parsed: Any) -> list[str]:
    """Collect PIM neighbor addresses from a Genie-parsed dict (schema-tolerant)."""
    neighbors: list[str] = []

    def walk(obj: Any) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                if key == "neighbors" and isinstance(value, dict):
                    neighbors.extend(str(k) for k in value.keys())
                else:
                    walk(value)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(parsed)
    return neighbors


def _neighbors_from_text(text: str) -> list[str]:
    """Fallback: each neighbor row of `show ip pim neighbor` starts with its address."""
    neighbors: list[str] = []
    for line in (text or "").splitlines():
        stripped = line.strip()
        m = _IP_RE.match(stripped)
        if m:
            neighbors.append(m.group(1))
    return neighbors


class TestPimUnderlayNeighbors(NXOSTestBase):
    """[NX-OS] Verify PIM neighbors are present on each switch's underlay links."""

    @aetest.test  # type: ignore[misc]
    def test_pim_neighbors_present(self, steps: Any) -> None:
        """Entry point — delegates to the framework's async verification runner."""
        self.run_async_verification_test(steps)

    def get_items_to_verify(self) -> list[dict[str, Any]]:
        """One verification context per device (the framework runs this per switch)."""
        return [
            {
                "check_type": "pim_underlay_neighbors",
                "hostname": self.hostname,
                "expected_neighbors": (self.device_data or {}).get("expected_pim_neighbors"),
            }
        ]

    async def verify_item(self, semaphore: Any, client: Any, context: dict[str, Any]) -> Any:
        """Run `show ip pim neighbor`, count neighbors, assert presence + count."""
        async with semaphore:
            command = "show ip pim neighbor"
            hostname = context.get("hostname")
            expected = context.get("expected_neighbors")
            api_context = self.build_api_context("PIM Underlay", hostname or "switch")
            context["api_context"] = api_context
            context["display_context"] = "PIM Underlay -> Neighbor Adjacency"

            start = time.time()
            try:
                with self.test_context(api_context):
                    output = await self.execute_command(command)
                parsed = self.parse_output(command, output=output)
                neighbors = _neighbors_from_genie(parsed) if parsed else []
                if not neighbors:
                    neighbors = _neighbors_from_text(output)
            except Exception as e:  # noqa: BLE001 — surface any device/parse error as a failure
                return self.format_verification_result(
                    status=ResultStatus.FAILED,
                    context=context,
                    reason=f"Failed to execute or parse '{command}' on {hostname}: {e}",
                    api_duration=time.time() - start,
                )

            api_duration = time.time() - start
            total = len(neighbors)
            context["total_neighbors"] = total
            context["expected_neighbors"] = expected

            count_ok = expected is None or total == expected
            has_any = total > 0

            if count_ok and has_any:
                exp_txt = "any" if expected is None else str(expected)
                return self.format_verification_result(
                    status=ResultStatus.PASSED,
                    context=context,
                    reason=(
                        f"PIM underlay healthy on {hostname}: {total} neighbor(s) "
                        f"adjacent (expected {exp_txt})."
                    ),
                    api_duration=api_duration,
                )

            problems = []
            if total == 0:
                problems.append("no PIM neighbors found")
            if expected is not None and total != expected:
                problems.append(f"neighbor count {total}, expected {expected}")
            return self.format_verification_result(
                status=ResultStatus.FAILED,
                context=context,
                reason=(
                    f"PIM underlay check FAILED on {hostname}: "
                    + "; ".join(problems)
                    + f". (neighbors seen: {neighbors or 'none'})"
                ),
                api_duration=api_duration,
            )
