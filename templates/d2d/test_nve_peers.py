# SPDX-License-Identifier: MPL-2.0
"""[NRFU] Verify NVE/VTEP overlay peers on the VXLAN EVPN fabric.

PyATS Direct-to-Device (D2D) test. For each VTEP it runs `show nve peers` and
asserts:
  * the number of NVE peers equals the expected count (full mesh among VTEPs:
    each VTEP peers with every other VTEP), and
  * every NVE peer is in the `Up` state.

Spines (route reflectors) are not VTEPs and have no NVE interface, so the test
is SKIPPED for them.

Device credentials come from NXOS_USERNAME / NXOS_PASSWORD (switch SSH login,
NOT the NDFC controller credentials). The NX-OS device-inventory contract lives
in the shared `_nxos_base.NXOSTestBase`.
"""

import os
import sys
import time
from typing import Any

from pyats import aetest

from nac_test.pyats_core.reporting.types import ResultStatus

# nac-test imports each test file in isolation and does not add this directory to
# sys.path, so make the shared base importable before importing it.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _nxos_base import NXOSTestBase  # noqa: E402

TITLE = "Verify NVE/VTEP Overlay Peers Are Up"


def _peers_from_text(text: str) -> list[tuple[str, str]]:
    """Parse `show nve peers` rows -> (peer_ip, state). Rows start with the nve interface."""
    peers: list[tuple[str, str]] = []
    for line in (text or "").splitlines():
        cols = line.split()
        if len(cols) >= 3 and cols[0].lower().startswith("nve"):
            peers.append((cols[1], cols[2]))
    return peers


def _peers_from_genie(parsed: Any) -> list[tuple[str, str]]:
    """Collect (peer, state) from a Genie-parsed dict (schema-tolerant)."""
    peers: list[tuple[str, str]] = []

    def walk(obj: Any) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                if key in ("peer_state", "peerstate", "state") and isinstance(value, str):
                    peers.append(("peer", value))
                else:
                    walk(value)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(parsed)
    return peers


class TestNvePeers(NXOSTestBase):
    """[NX-OS] Verify each VTEP has the expected NVE peers, all Up."""

    @aetest.test  # type: ignore[misc]
    def test_nve_peers_up(self, steps: Any) -> None:
        """Entry point — delegates to the framework's async verification runner."""
        self.run_async_verification_test(steps)

    def get_items_to_verify(self) -> list[dict[str, Any]]:
        """One context per device; non-VTEP devices are flagged to be skipped."""
        dd = self.device_data or {}
        return [
            {
                "check_type": "nve_peers",
                "hostname": self.hostname,
                "is_vtep": dd.get("is_vtep", False),
                "expected_neighbors": dd.get("expected_nve_peers"),
            }
        ]

    async def verify_item(self, semaphore: Any, client: Any, context: dict[str, Any]) -> Any:
        async with semaphore:
            hostname = context.get("hostname")
            context["display_context"] = "NVE Overlay -> Peer State"

            if not context.get("is_vtep"):
                return self.format_verification_result(
                    status=ResultStatus.SKIPPED,
                    context=context,
                    reason=f"{hostname} is not a VTEP (no NVE interface) — skipped.",
                )

            command = "show nve peers"
            expected = context.get("expected_neighbors")
            context["api_context"] = self.build_api_context("NVE Peers", hostname or "switch")

            start = time.time()
            try:
                with self.test_context(context["api_context"]):
                    output = await self.execute_command(command)
                parsed = self.parse_output(command, output=output)
                peers = _peers_from_genie(parsed) if parsed else []
                if not peers:
                    peers = _peers_from_text(output)
            except Exception as e:  # noqa: BLE001
                return self.format_verification_result(
                    status=ResultStatus.FAILED,
                    context=context,
                    reason=f"Failed to execute or parse '{command}' on {hostname}: {e}",
                    api_duration=time.time() - start,
                )

            api_duration = time.time() - start
            total = len(peers)
            not_up = [(p, s) for (p, s) in peers if s.lower() != "up"]
            context["total_peers"] = total
            context["expected_neighbors"] = expected
            context["peers_not_up"] = len(not_up)

            count_ok = expected is None or total == expected
            all_up = total > 0 and not not_up

            if count_ok and all_up:
                exp_txt = "any" if expected is None else str(expected)
                return self.format_verification_result(
                    status=ResultStatus.PASSED,
                    context=context,
                    reason=f"NVE overlay healthy on {hostname}: {total} peer(s), all Up (expected {exp_txt}).",
                    api_duration=api_duration,
                )

            problems = []
            if total == 0:
                problems.append("no NVE peers found")
            if expected is not None and total != expected:
                problems.append(f"peer count {total}, expected {expected}")
            if not_up:
                problems.append(
                    f"{len(not_up)} peer(s) not Up: " + ", ".join(f"{p} ({s})" for p, s in not_up)
                )
            return self.format_verification_result(
                status=ResultStatus.FAILED,
                context=context,
                reason=f"NVE overlay check FAILED on {hostname}: " + "; ".join(problems),
                api_duration=api_duration,
            )
