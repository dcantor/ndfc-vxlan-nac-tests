# NDFC VXLAN EVPN intent tests (nac-test + Robot Framework)

Robot Framework tests that verify a Cisco **NDFC-managed VXLAN EVPN fabric**
against its intended state, run through the
[`netascode/nac-test`](https://github.com/netascode/nac-test) CLI.

`nac-test` deep-merges every YAML file under `data/` into a single model, renders
the Jinja2 `.robot` templates under `templates/` against it, and runs the
generated suites in parallel with pabot. The tests log in to NDFC, GET the live
fabric / switches / VRFs / networks via REST, and assert the live state matches
the data model ("intent verification").

## Layout

```
data/
  00-defaults.yaml        # NDFC API base + endpoint paths + verify_ssl (tune per version)
  10-fabric-dc1.yaml      # the fabric model: fabric, switches, vrfs, networks  <- EDIT THIS
templates/
  common/
    ndfc_session.resource # shared auth + REST session keywords (plain Robot)
  tests/
    00_fabric.robot           # fabric exists + correct type
    10_switches.robot         # each switch present by serial + role
    20_vrfs.robot             # each VRF present + VNI/RD        (one suite per VRF)
    30_networks.robot         # each network + L2VNI/VLAN/gateway (one suite per network)
    40_config_compliance.robot# each switch In-Sync (no pending/out-of-band config)
    50_fabric_health.robot    # switch reachability/oper-status + no critical alarms
    60_fabric_settings.robot  # fabric nvPairs (ASN, replication, mcast, GW MAC, MTU) vs intent
  d2d/
    _nxos_base.py             # shared NX-OS device-inventory contract (helper, not a test)
    test_ospf_neighbors.py    # OSPF underlay neighbor check   (PyATS D2D, SSH to switches)
    test_bgp_evpn_peering.py  # BGP L2VPN EVPN peering check   (PyATS D2D, SSH to switches)
    test_pim_neighbors.py     # PIM underlay adjacency check   (PyATS D2D, SSH to switches)
    test_nve_peers.py         # NVE/VTEP overlay peer check    (PyATS D2D, SSH to switches)
    test_vni_status.py        # VXLAN VNI status + mapping     (PyATS D2D, SSH to switches)
    test_anycast_gateway_mac.py # anycast GW MAC consistency   (PyATS D2D, SSH to switches)
    test_interface_status.py  # fabric uplinks up + jumbo MTU  (PyATS D2D, SSH to switches)
```

This project has **two test engines**, both driven by the same data model and run
in one `nac-test` invocation:

- **Robot Framework** (`templates/tests/`, `templates/common/`) — NDFC *intent*
  verification via REST API (fabric / switches / VRFs / networks), per-switch
  config-compliance (In-Sync), fabric health (switch reachability + alarms), and
  fabric-settings intent (nvPairs).
- **PyATS D2D** (`templates/d2d/`) — *operational* verification by SSH to the
  switches: OSPF underlay neighbors, BGP L2VPN EVPN peering, PIM underlay
  adjacencies, NVE/VTEP overlay peers, VXLAN VNI status/mapping, anycast gateway
  MAC consistency, and fabric uplink status/MTU.

To test your real fabric, edit `data/10-fabric-dc1.yaml` (or drop in another YAML
file under `data/`). The templates iterate whatever the merged model contains.

## Prerequisites

- `nac-test` installed: `uv tool install nac-test` (or `pip install nac-test`).
  Pulls in Robot Framework, RequestsLibrary, JMESPathLibrary, JSONLibrary, pabot.
- Network reachability to your NDFC / Nexus Dashboard.

## Usage

```bash
# 1) Render only — no NDFC or credentials needed. Inspect output/ to confirm
#    the .robot files generated as expected.
make render        # == nac-test -d data/ -t templates/ -o output/ --render-only

# 2) Dry-run — validates Robot syntax, keyword and Resource resolution (no API calls).
make dryrun

# 3) Live run — set credentials first, then run against NDFC.
cp .env.example .env && $EDITOR .env
set -a; source .env; set +a
make test          # == nac-test -d data/ -t templates/ -o output/

# Tag subsets:
make test-vrf      # only VRF checks  (nac-test ... -i vrf)
make test-network  # only network checks
```

### Credentials (env vars)

| Variable        | Required | Notes                                  |
|-----------------|----------|----------------------------------------|
| `NDFC_URL`      | yes      | e.g. `https://nd.example.com`          |
| `NDFC_USERNAME` | yes      |                                        |
| `NDFC_PASSWORD` | yes      |                                        |
| `NDFC_DOMAIN`   | no       | defaults to `local`                    |
| `NXOS_USERNAME` | for D2D  | switch SSH login (OSPF test)           |
| `NXOS_PASSWORD` | for D2D  | switch SSH password (OSPF test)        |

`NDFC_*` are read at run time via Robot's `%{ENV_VAR}` syntax, so `make render`
and `make dryrun` work with none of them set. `NXOS_*` are the switch SSH
credentials used only by the OSPF D2D test (not the NDFC controller login).

## PyATS D2D device tests (`templates/d2d/`)

Direct-to-Device tests that SSH to each switch in the data model and assert on live
operational state. nac-test discovers any `.py` under `d2d/`, connects per device,
and runs the checks.

| Test | Command | Asserts |
|------|---------|---------|
| `test_ospf_neighbors.py` | `show ip ospf neighbors` | neighbor count matches `fabric.underlay.links`; every neighbor `FULL` |
| `test_bgp_evpn_peering.py` | `show bgp l2vpn evpn summary` | neighbor count matches `fabric.overlay.evpn`; every neighbor Established |
| `test_pim_neighbors.py` | `show ip pim neighbor` | neighbor count matches `fabric.underlay.links` (PIM runs on the same links as OSPF); ≥1 present |
| `test_nve_peers.py` | `show nve peers` | peer count matches VTEP full-mesh; every peer `Up` (spines skipped) |
| `test_vni_status.py` | `show nve vni` | each L2VNI/L3VNI from `networks`/`vrfs` present, `Up`, mapped to right VLAN/VRF (spines skipped) |
| `test_anycast_gateway_mac.py` | `show run \| include anycast-gateway-mac` | each leaf's anycast GW MAC equals `fabric.overlay.anycast_gateway_mac` (spines skipped) |
| `test_interface_status.py` | `show interface <intf>` | each fabric uplink (from `underlay.links`) is up, MTU ≥ `underlay.mtu`, no errors |

How it's wired:
- `fabric.underlay` defines the OSPF `process` and point-to-point `links`; each
  switch's expected OSPF neighbor count = how many links touch it.
- `fabric.overlay.evpn.route_reflector_role` (default `spine`) defines the EVPN RRs;
  every non-RR peers with all RRs and vice-versa, which gives each switch's expected
  EVPN neighbor count.
- The shared `_nxos_base.NXOSTestBase` implements nac-test's SSH device-inventory
  contract (`get_ssh_device_inventory`) once for all D2D tests: it builds the device
  list from `fabric.switches` (host = `mgmt_ip`, `os: nxos`), injects `NXOS_USERNAME` /
  `NXOS_PASSWORD`, marks VTEPs (non-RR switches), and computes every `expected_*` field
  (OSPF/PIM/EVPN/NVE counts, expected VNIs). State parsing prefers a Genie parser and
  falls back to raw CLI text, so it tolerates NX-OS version differences.

Run the D2D tests on their own:
```bash
set -a; source .env; set +a     # needs NXOS_USERNAME / NXOS_PASSWORD
make test-d2d                   # == nac-test ... --pyats  (runs OSPF + EVPN + PIM)
```

> **Adding more D2D checks** (vPC, interface status, route counts, …): add another
> `verify_item`-style test under `templates/d2d/`. Start each file with the shared-base
> import shim, then inherit `NXOSTestBase`:
> ```python
> import os, sys
> sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
> from _nxos_base import NXOSTestBase  # noqa: E402
> ```
> If your new check needs a new per-device expectation, add it once in
> `_nxos_base.get_ssh_device_inventory` (nac-test builds the shared device inventory
> from only the first d2d file and hands it to every D2D test, so it must carry every
> `expected_*` field). The shim is needed because nac-test imports each d2d file in
> isolation without putting this directory on `sys.path`.
>
> PyATS D2D requires Linux or macOS (Python 3.12+) — not supported on Windows (use WSL2).

## Results

After a run, open:
- `output/combined_summary.html` — top-level dashboard
- `output/robot_results/report.html` — pass/fail summary (all green = live state matches intent)
- `output/robot_results/log.html` — per-test detail; failures show the live value vs. the intended value

## Notes / gotchas

- **`Resource` path:** templates use `${CURDIR}/...` (the suite file's own directory) to
  reach `common/ndfc_session.resource`. Top-level suites use `../common`; the `iterate_list`
  suites render one folder deeper and use `../../common`. (`${EXECDIR}` does NOT work here —
  it points at the directory `nac-test` was invoked from, not the output tree.)
- **Reserved CLI flags:** nac-test owns `--include/--exclude/--output/--log/--report/--xunit/--dryrun`.
  Use `-i / -e / -o / --dry-run` (the Makefile already does).
- **Self-signed certs:** handled (`verify=${FALSE}` + `disable_warnings=1`). Set
  `verify_ssl: true` in `data/00-defaults.yaml` only as documentation; the resource
  defaults SSL verification off — flip `${NDFC_VERIFY_SSL}` there once you trust the cert.
- **API version differences:** all endpoint paths live in `data/00-defaults.yaml`.
  If every call 404s, drop the `/appcenter/cisco/ndfc` prefix from `ndfc.api_base`.
- **`fabric.type`:** set to the `templateName` your controller actually reports for a
  VXLAN EVPN fabric (commonly `Easy_Fabric`). Verify via
  `GET .../control/fabrics/<name>` → `.templateName`.
- **401s despite a good `/login`:** some ND/NDFC builds expect the token as cookie
  `AuthCookie` rather than `Authorization: Bearer`. See the comment in
  `templates/common/ndfc_session.resource` to switch.
- **Nested JSON fields:** RD/VLAN/gateway are read from NDFC's JSON-encoded
  `vrfTemplateConfig` / `networkTemplateConfig` string fields. If your build returns
  them at top level, simplify those checks to a direct JMESPath.
