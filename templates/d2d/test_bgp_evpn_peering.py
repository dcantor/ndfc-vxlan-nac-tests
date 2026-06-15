# SPDX-License-Identifier: MPL-2.0
"""[NRFU] Verify BGP L2VPN EVPN overlay peering on the VXLAN EVPN fabric.

PyATS Direct-to-Device (D2D) test. For each switch it runs
`show bgp l2vpn evpn summary`, inspects every neighbor's session state, and
asserts:
  * the number of EVPN neighbors equals the expected count derived from
    fabric.overlay.evpn (route reflectors <-> everyone else), and
  * every EVPN neighbor session is Established.

In NX-OS `show bgp ... summary`, an Established neighbor shows a numeric prefix
count in the State/PfxRcd column; a non-established neighbor shows a BGP state
word (Idle, Active, Connect, OpenConfirm, ...). This test treats a numeric
State/PfxRcd as Established.

Device credentials come from NXOS_USERNAME / NXOS_PASSWORD (switch SSH login,
NOT the NDFC controller credentials).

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

TITLE = "Verify BGP L2VPN EVPN Peering Is Established"

_IP_RE = re.compile(r"^(\d{1,3}(?:\.\d{1,3}){3})\b")


def _sessions_from_genie(parsed: Any) -> list[tuple[str, str]]:
    """Collect (neighbor, state_or_pfxrcd) pairs from a Genie-parsed dict (schema-tolerant)."""
    sessions: list[tuple[str, str]] = []

    def walk(obj: Any, neighbor: str | None) -> None:
        if isinstance(obj, dict):
            if "neighbor" in obj and isinstance(obj["neighbor"], dict):
                for nid, ndata in obj["neighbor"].items():
                    walk(ndata, str(nid))
            for key, value in obj.items():
                if key == "neighbor":
                    continue
                if key == "state_pfxrcd" and not isinstance(value, (dict, list)):
                    sessions.append((neighbor or "unknown", str(value)))
                else:
                    walk(value, neighbor)
        elif isinstance(obj, list):
            for item in obj:
                walk(item, neighbor)

    walk(parsed, None)
    return sessions


def _sessions_from_text(text: str) -> list[tuple[str, str]]:
    """Fallback: parse neighbor rows of `show bgp l2vpn evpn summary` raw text.

    The State/PfxRcd value is the last column on each neighbor line.
    """
    sessions: list[tuple[str, str]] = []
    for line in (text or "").splitlines():
        stripped = line.strip()
        m = _IP_RE.match(stripped)
        if not m:
            continue
        cols = stripped.split()
        if len(cols) < 2:
            continue
        sessions.append((cols[0], cols[-1]))
    return sessions


def _is_established(state_pfxrcd: str) -> bool:
    """Established neighbors report a numeric prefix count; others report a state word."""
    return state_pfxrcd.strip().isdigit()


class TestBgpEvpnPeering(NXOSTestBase):
    """[NX-OS] Verify BGP L2VPN EVPN overlay neighbors are present and Established."""

    @aetest.test  # type: ignore[misc]
    def test_evpn_peering_established(self, steps: Any) -> None:
        """Entry point — delegates to the framework's async verification runner."""
        self.run_async_verification_test(steps)

    def get_items_to_verify(self) -> list[dict[str, Any]]:
        """One verification context per device (the framework runs this per switch)."""
        return [
            {
                "check_type": "bgp_evpn_peering",
                "hostname": self.hostname,
                "expected_neighbors": (self.device_data or {}).get("expected_evpn_neighbors"),
            }
        ]

    async def verify_item(self, semaphore: Any, client: Any, context: dict[str, Any]) -> Any:
        """Run `show bgp l2vpn evpn summary`, inspect states, assert count + Established."""
        async with semaphore:
            command = "show bgp l2vpn evpn summary"
            hostname = context.get("hostname")
            expected = context.get("expected_neighbors")
            api_context = self.build_api_context("BGP EVPN Peering", hostname or "switch")
            context["api_context"] = api_context
            context["display_context"] = "BGP L2VPN EVPN -> Neighbor State"

            start = time.time()
            try:
                with self.test_context(api_context):
                    output = await self.execute_command(command)
                parsed = self.parse_output(command, output=output)
                sessions = _sessions_from_genie(parsed) if parsed else []
                if not sessions:
                    sessions = _sessions_from_text(output)
            except Exception as e:  # noqa: BLE001 — surface any device/parse error as a failure
                return self.format_verification_result(
                    status=ResultStatus.FAILED,
                    context=context,
                    reason=f"Failed to execute or parse '{command}' on {hostname}: {e}",
                    api_duration=time.time() - start,
                )

            api_duration = time.time() - start
            total = len(sessions)
            not_established = [(n, s) for (n, s) in sessions if not _is_established(s)]
            context["total_neighbors"] = total
            context["expected_neighbors"] = expected
            context["neighbors_not_established"] = len(not_established)

            count_ok = expected is None or total == expected
            all_established = total > 0 and not not_established

            if count_ok and all_established:
                exp_txt = "any" if expected is None else str(expected)
                return self.format_verification_result(
                    status=ResultStatus.PASSED,
                    context=context,
                    reason=(
                        f"BGP EVPN peering healthy on {hostname}: {total} neighbor(s), "
                        f"all Established (expected {exp_txt})."
                    ),
                    api_duration=api_duration,
                )

            problems = []
            if expected is not None and total != expected:
                problems.append(f"neighbor count {total}, expected {expected}")
            if total == 0:
                problems.append("no EVPN neighbors found")
            if not_established:
                detail = ", ".join(f"{n} ({s})" for n, s in not_established)
                problems.append(f"{len(not_established)} neighbor(s) not Established: {detail}")
            return self.format_verification_result(
                status=ResultStatus.FAILED,
                context=context,
                reason=f"BGP EVPN peering check FAILED on {hostname}: " + "; ".join(problems),
                api_duration=api_duration,
            )
