# SPDX-License-Identifier: MPL-2.0
"""Shared NX-OS D2D base: the nac-test SSH device-inventory contract.

This module is intentionally named with a leading underscore so nac-test's test
discovery SKIPS it (it is a helper, not a test). Every D2D test file in this
directory imports `NXOSTestBase` from here instead of redefining it, so the
device-inventory logic lives in exactly one place.

Why the sys.path dance in each test file: nac-test imports each test file in
isolation (via importlib / PyATS `run(testscript=...)`) and does not put this
directory on sys.path. Each test file therefore does:

    import os, sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from _nxos_base import NXOSTestBase

nac-test builds the shared D2D device inventory from only the FIRST discovered
d2d file and hands that one inventory to every D2D test, so this single
`get_ssh_device_inventory` must carry every `expected_*` field all tests need.
Add new per-device expectations here once; all tests pick them up.

Credentials come from NXOS_USERNAME / NXOS_PASSWORD (switch SSH login, NOT the
NDFC controller credentials).
"""

import os
from typing import Any

from nac_test.pyats_core.common.ssh_base_test import SSHTestBase


class NXOSTestBase(SSHTestBase):  # type: ignore[misc]
    """NX-OS device base implementing the nac-test SSH device-inventory contract."""

    @classmethod
    def get_ssh_device_inventory(cls, data_model: dict[str, Any]) -> list[dict[str, Any]]:
        fabric = (data_model or {}).get("fabric", {}) or {}
        switches = fabric.get("switches", []) or []
        networks = fabric.get("networks", []) or []
        vrfs = fabric.get("vrfs", []) or []

        underlay = fabric.get("underlay", {}) or {}
        ospf_links = underlay.get("links", []) or []
        ospf_process = (underlay.get("ospf", {}) or {}).get("process")
        fabric_mtu = underlay.get("mtu", 9216)

        overlay = fabric.get("overlay", {}) or {}
        anycast_gw_mac = overlay.get("anycast_gateway_mac")
        evpn = overlay.get("evpn", {}) or {}
        rr_role = evpn.get("route_reflector_role", "spine")
        rr_hosts = [s.get("hostname") for s in switches if s.get("role") == rr_role]
        # VTEPs are every switch that is not a route reflector (leaves, borders).
        vtep_hosts = [s.get("hostname") for s in switches if s.get("role") != rr_role]

        # Expected VNIs (same on every VTEP in this simple all-VNIs-everywhere model):
        # L2VNIs from networks, L3VNIs from VRFs.
        expected_vnis: list[dict[str, Any]] = []
        for net in networks:
            if net.get("l2_vni") is not None:
                expected_vnis.append(
                    {
                        "vni": net.get("l2_vni"),
                        "type": "L2",
                        "mapping": str(net.get("vlan")),  # show nve vni shows [BD] = vlan id
                        "name": net.get("name"),
                    }
                )
        for vrf in vrfs:
            if vrf.get("vni") is not None:
                expected_vnis.append(
                    {
                        "vni": vrf.get("vni"),
                        "type": "L3",
                        "mapping": vrf.get("name"),  # show nve vni shows [VRF] = vrf name
                        "name": vrf.get("name"),
                    }
                )

        username = os.environ.get("NXOS_USERNAME")
        password = os.environ.get("NXOS_PASSWORD")

        inventory: list[dict[str, Any]] = []
        for sw in switches:
            hostname = sw.get("hostname")
            host = sw.get("mgmt_ip")
            if not hostname or not host:
                continue
            is_vtep = hostname in vtep_hosts
            expected_ospf = sum(
                1 for link in ospf_links if hostname in (link.get("a"), link.get("b"))
            )
            expected_evpn = len(vtep_hosts) if hostname in rr_hosts else len(rr_hosts)
            # Fabric uplink interfaces on this switch (the side of each link it owns).
            fabric_interfaces = [
                link.get("a_intf") if link.get("a") == hostname else link.get("b_intf")
                for link in ospf_links
                if hostname in (link.get("a"), link.get("b"))
            ]
            fabric_interfaces = [i for i in fabric_interfaces if i]
            inventory.append(
                {
                    # Required by the nac-test device contract.
                    "hostname": hostname,
                    "host": host,
                    "os": "nxos",
                    "username": username,
                    "password": password,
                    # Optional Unicon/Genie hints for NX-OS.
                    "platform": "nxos",
                    "type": "nxos",
                    # Custom fields surfaced to each test via self.device_data.
                    "role": sw.get("role"),
                    "is_vtep": is_vtep,
                    "expected_ospf_neighbors": expected_ospf,
                    "ospf_process": ospf_process,
                    # PIM s-m forms adjacencies on the same underlay links as OSPF.
                    "expected_pim_neighbors": expected_ospf,
                    # EVPN: RRs peer with all non-RRs and vice-versa.
                    "expected_evpn_neighbors": expected_evpn,
                    # NVE: full mesh among VTEPs (each VTEP peers with the others).
                    "expected_nve_peers": (len(vtep_hosts) - 1) if is_vtep else None,
                    # VNIs expected on each VTEP.
                    "expected_vnis": expected_vnis if is_vtep else [],
                    # Distributed anycast gateway MAC (VTEPs only).
                    "expected_anycast_gw_mac": anycast_gw_mac if is_vtep else None,
                    # Fabric uplink interfaces + required MTU (interface/MTU test).
                    "fabric_interfaces": fabric_interfaces,
                    "expected_mtu": fabric_mtu,
                }
            )
        return inventory

    def get_device_credentials(self, device: dict[str, Any]) -> dict[str, str | None]:
        return {
            "username": os.environ.get("NXOS_USERNAME"),
            "password": os.environ.get("NXOS_PASSWORD"),
        }
