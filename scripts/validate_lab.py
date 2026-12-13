#!/usr/bin/env python3
"""Check the deployed lab's control plane, VNIs, and forwarding behavior."""

from __future__ import annotations

import ipaddress
import json
import subprocess
import sys
import time
from typing import Any

from scripts.validate_network import DEFAULT_DATA, NetworkDataError, load_lab


class LabValidationError(RuntimeError):
    pass


def ospf_errors(payload: dict[str, Any], expected_neighbors: int) -> list[str]:
    neighbors = [
        neighbor
        for entries in payload.get("neighbors", {}).values()
        for neighbor in entries
    ]
    errors = []
    if len(neighbors) != expected_neighbors:
        errors.append(
            f"expected {expected_neighbors} OSPF neighbors, found {len(neighbors)}"
        )
    non_full = [
        neighbor.get("converged", "unknown")
        for neighbor in neighbors
        if neighbor.get("converged") != "Full"
    ]
    if non_full:
        errors.append(f"OSPF neighbors not Full: {', '.join(non_full)}")
    return errors


def bgp_errors(payload: dict[str, Any], expected_peers: set[str]) -> list[str]:
    peers = payload.get("peers", {})
    errors = []
    missing = expected_peers - peers.keys()
    if missing:
        errors.append(f"missing EVPN peers: {', '.join(sorted(missing))}")
    down = sorted(
        peer for peer in expected_peers & peers.keys()
        if peers[peer].get("state") != "Established"
    )
    if down:
        errors.append(f"EVPN peers not Established: {', '.join(down)}")
    return errors


def vni_errors(
    payload: dict[str, Any],
    expected: dict[int, tuple[str, str]],
) -> list[str]:
    errors = []
    for vni, (vni_type, tenant) in expected.items():
        status = payload.get(str(vni))
        if status is None:
            errors.append(f"VNI {vni} is absent")
            continue
        if status.get("type") != vni_type or status.get("tenantVrf") != tenant:
            errors.append(
                f"VNI {vni} expected {vni_type}/{tenant}, got "
                f"{status.get('type')}/{status.get('tenantVrf')}"
            )
        if vni_type == "L2" and not isinstance(status.get("numRemoteVteps"), int):
            errors.append(f"L2 VNI {vni} has no remote VTEP")
        elif vni_type == "L2" and status["numRemoteVteps"] < 1:
            errors.append(f"L2 VNI {vni} has no remote VTEP")
    return errors


def _evpn_ip_prefixes(payload: Any, route_type: int) -> set[str]:
    prefixes = set()
    if isinstance(payload, dict):
        if (
            payload.get("routeType") == route_type
            and isinstance(payload.get("ip"), str)
            and isinstance(payload.get("ipLen"), int)
        ):
            prefixes.add(
                str(
                    ipaddress.ip_network(
                        f"{payload['ip']}/{payload['ipLen']}", strict=False
                    )
                )
            )
        for value in payload.values():
            prefixes.update(_evpn_ip_prefixes(value, route_type))
    elif isinstance(payload, list):
        for value in payload:
            prefixes.update(_evpn_ip_prefixes(value, route_type))
    return prefixes


def evpn_route_errors(
    payload: dict[str, Any], route_type: int, expected_prefixes: set[str]
) -> list[str]:
    missing = expected_prefixes - _evpn_ip_prefixes(payload, route_type)
    if missing:
        return [
            f"missing EVPN Type {route_type} routes: {', '.join(sorted(missing))}"
        ]
    return []


def _docker_output(node: str, *command: str) -> str:
    result = _docker_run("exec", f"clab-vxlan-{node}", *command)
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        raise LabValidationError(
            f"{node}: {' '.join(command)} failed ({result.returncode}): {detail}"
        )
    return result.stdout


def _json_output(node: str, *command: str) -> dict[str, Any]:
    output = _docker_output(node, *command)
    try:
        payload = json.loads(output)
    except json.JSONDecodeError as exc:
        raise LabValidationError(
            f"{node}: {' '.join(command)} returned invalid JSON: {exc}"
        ) from exc
    if not isinstance(payload, dict):
        raise LabValidationError(
            f"{node}: {' '.join(command)} returned JSON that is not an object"
        )
    return payload


def _docker_run(*arguments: str) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["docker", *arguments],
            capture_output=True,
            check=False,
            text=True,
            timeout=10,
        )
    except FileNotFoundError as exc:
        raise LabValidationError("Docker CLI is unavailable") from exc
    except subprocess.TimeoutExpired as exc:
        raise LabValidationError(
            f"Docker command timed out: {' '.join(arguments)}"
        ) from exc


def _router_peers(name: str, devices: dict[str, dict[str, Any]]) -> set[str]:
    spines = sorted(
        node for node, device in devices.items() if device["role"] == "spine"
    )
    vteps = sorted(
        node
        for node, device in devices.items()
        if device["role"] in {"leaf", "border"}
    )
    neighbors = vteps if devices[name]["role"] == "spine" else spines
    return {
        str(ipaddress.ip_interface(devices[neighbor]["router_id"]).ip)
        for neighbor in neighbors
    }


def _control_plane_errors(
    fabric: dict[str, Any], require_endpoint_routes: bool = True
) -> list[str]:
    devices = fabric["devices"]
    routers = {
        name: device
        for name, device in devices.items()
        if device["role"] in {"spine", "leaf", "border"}
    }
    errors = []
    for name in sorted(routers):
        expected_neighbors = sum(
            name in (link["spine"], link["leaf"])
            for link in fabric["fabric_links"]
        )
        try:
            ospf = _json_output(name, "vtysh", "-c", "show ip ospf neighbor json")
            for error in ospf_errors(ospf, expected_neighbors):
                errors.append(f"{name}: {error}")
            bgp = _json_output(
                name, "vtysh", "-c", "show bgp l2vpn evpn summary json"
            )
            for error in bgp_errors(bgp, _router_peers(name, devices)):
                errors.append(f"{name}: {error}")
        except LabValidationError as exc:
            errors.append(str(exc))

    border = fabric["border"]
    border_address = str(ipaddress.ip_interface(border["firewall_address"]).ip)
    firewall_address = str(ipaddress.ip_interface(border["firewall"]["address"]).ip)
    for node, command, peer in (
        (
            "BORDER-1",
            "show bgp vrf PROD ipv4 unicast summary json",
            firewall_address,
        ),
        ("FIREWALL-1", "show bgp ipv4 unicast summary json", border_address),
    ):
        try:
            bgp = _json_output(node, "vtysh", "-c", command)
            for error in bgp_errors(bgp, {peer}):
                errors.append(f"{node}: {error}")
        except LabValidationError as exc:
            errors.append(str(exc))

    tenants = fabric["tenants"]
    for name, device in routers.items():
        if device["role"] not in {"leaf", "border"}:
            continue
        expected_vnis: dict[int, tuple[str, str]] = {}
        tenant_names = tenants if device["role"] == "leaf" else {"PROD": tenants["PROD"]}
        for tenant_name, tenant in tenant_names.items():
            if device["role"] == "leaf":
                expected_vnis.update(
                    {
                        vlan["l2_vni"]: ("L2", tenant_name)
                        for vlan in tenant["vlans"].values()
                    }
                )
            expected_vnis[tenant["l3_vni"]] = ("L3", tenant_name)
        try:
            vnis = _json_output(name, "vtysh", "-c", "show evpn vni json")
            for error in vni_errors(vnis, expected_vnis):
                errors.append(f"{name}: {error}")
        except LabValidationError as exc:
            errors.append(str(exc))

    endpoints = fabric["endpoints"]
    external_network = str(
        ipaddress.ip_interface(border["external_host"]["address"]).network
    )
    for name, device in routers.items():
        if device["role"] != "leaf":
            continue
        remote_endpoint_prefixes = {
            str(ipaddress.ip_interface(endpoint["address"]).ip) + "/32"
            for endpoint in endpoints.values()
            if endpoint["leaf"] != name
        }
        try:
            if require_endpoint_routes:
                macip = _json_output(
                    name,
                    "vtysh",
                    "-c",
                    "show bgp l2vpn evpn route type macip json",
                )
                for error in evpn_route_errors(macip, 2, remote_endpoint_prefixes):
                    errors.append(f"{name}: {error}")
            prefixes = _json_output(
                name,
                "vtysh",
                "-c",
                "show bgp l2vpn evpn route type prefix json",
            )
            for error in evpn_route_errors(prefixes, 5, {external_network}):
                errors.append(f"{name}: {error}")
        except LabValidationError as exc:
            errors.append(str(exc))
    return errors


def _wait_for_control_plane(
    fabric: dict[str, Any],
    require_endpoint_routes: bool,
    timeout: int = 60,
) -> None:
    deadline = time.monotonic() + timeout
    errors = _control_plane_errors(fabric, require_endpoint_routes)
    while errors and time.monotonic() < deadline:
        time.sleep(2)
        errors = _control_plane_errors(fabric, require_endpoint_routes)
    if errors:
        raise LabValidationError(
            "control-plane checks did not converge:\n- " + "\n- ".join(errors)
        )
    if require_endpoint_routes:
        print("PASS: endpoint Type-2 routes are advertised on remote leaves")
    else:
        print("PASS: OSPF, EVPN, border/firewall BGP, Type-5 routes, and VNIs")


def _prime_endpoint_gateways(fabric: dict[str, Any]) -> None:
    tenants = fabric["tenants"]
    for name, endpoint in fabric["endpoints"].items():
        gateway = tenants[endpoint["tenant"]]["vlans"][endpoint["vlan"]]["gateway"]
        if not _ping(f"{name} anycast gateway reachability", name, gateway, True):
            raise LabValidationError(
                f"{name}: unable to reach anycast gateway {gateway}"
            )


def _ping(
    label: str, source: str, destination: str, expect_success: bool
) -> bool:
    result = _docker_run(
        "exec",
        f"clab-vxlan-{source}",
        "ping",
        "-n",
        "-c",
        "3",
        "-W",
        "2",
        destination,
    )
    passed = (result.returncode == 0) == expect_success
    print(f"{'PASS' if passed else 'FAIL'}: {label}")
    if not passed:
        detail = result.stdout.strip() or result.stderr.strip()
        print(detail, file=sys.stderr)
    return passed


def validate_lab(fabric: dict[str, Any]) -> bool:
    _wait_for_control_plane(fabric, require_endpoint_routes=False)
    _prime_endpoint_gateways(fabric)
    _wait_for_control_plane(fabric, require_endpoint_routes=True)
    endpoints = fabric["endpoints"]
    prod_vlan_10_endpoints = [
        name
        for name, endpoint in endpoints.items()
        if endpoint["tenant"] == "PROD" and endpoint["vlan"] == 10
    ]
    if len(prod_vlan_10_endpoints) < 2:
        raise LabValidationError(
            "same-subnet acceptance requires two PROD VLAN 10 endpoints"
        )
    prod_vlan_10, same_subnet_peer = prod_vlan_10_endpoints[:2]
    prod_vlan_20 = next(
        name
        for name, endpoint in endpoints.items()
        if endpoint["tenant"] == "PROD" and endpoint["vlan"] == 20
    )
    dev_endpoint = next(
        name for name, endpoint in endpoints.items() if endpoint["tenant"] == "DEV"
    )
    external_address = str(
        ipaddress.ip_interface(fabric["border"]["external_host"]["address"]).ip
    )
    prod_address = str(ipaddress.ip_interface(endpoints[prod_vlan_10]["address"]).ip)
    inter_vlan_address = str(
        ipaddress.ip_interface(endpoints[prod_vlan_20]["address"]).ip
    )
    checks = [
        _ping(
            "same-subnet bridging across leaves",
            prod_vlan_10,
            str(ipaddress.ip_interface(endpoints[same_subnet_peer]["address"]).ip),
            True,
        ),
        _ping(
            "PROD inter-subnet routing",
            prod_vlan_10,
            inter_vlan_address,
            True,
        ),
        _ping(
            "PROD external reachability through firewall",
            prod_vlan_10,
            external_address,
            True,
        ),
        _ping("DEV isolation from PROD", dev_endpoint, prod_address, False),
        _ping(
            "DEV isolation from external network",
            dev_endpoint,
            external_address,
            False,
        ),
    ]
    return all(checks)


def main() -> int:
    try:
        data = load_lab(DEFAULT_DATA)
        if not validate_lab(data["fabric"]):
            return 1
    except (LabValidationError, NetworkDataError) as exc:
        print(f"Lab validation failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
