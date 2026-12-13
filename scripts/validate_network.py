#!/usr/bin/env python3
"""Validate the lab's IP, VNI, VLAN, and topology data before rendering."""

from __future__ import annotations

import argparse
import ipaddress
import sys
from pathlib import Path
from typing import Any

import yaml


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA = ROOT / "network" / "lab.yml"
REQUIRED_FABRIC_LINKS = {
    ("SPINE-1", "LEAF-1"),
    ("SPINE-1", "LEAF-2"),
    ("SPINE-2", "LEAF-1"),
    ("SPINE-2", "LEAF-2"),
    ("SPINE-1", "BORDER-1"),
    ("SPINE-2", "BORDER-1"),
}
REQUIRED_ENDPOINTS = {"HOST-1", "HOST-2", "HOST-3", "HOST-4", "EXTERNAL-HOST"}


class NetworkDataError(ValueError):
    """Raised when the source network data is missing or malformed."""


def _ip_interface(value: Any, label: str, errors: list[str]) -> ipaddress.IPv4Interface | None:
    try:
        result = ipaddress.ip_interface(value)
    except (TypeError, ValueError):
        errors.append(f"{label}: expected a valid IPv4 address with prefix")
        return None
    if not isinstance(result, ipaddress.IPv4Interface):
        errors.append(f"{label}: IPv6 is not supported by this lab address plan")
        return None
    return result


def _ip_network(value: Any, label: str, errors: list[str]) -> ipaddress.IPv4Network | None:
    try:
        result = ipaddress.ip_network(value, strict=True)
    except (TypeError, ValueError):
        errors.append(f"{label}: expected a valid canonical IPv4 network")
        return None
    if not isinstance(result, ipaddress.IPv4Network):
        errors.append(f"{label}: IPv6 is not supported by this lab address plan")
        return None
    return result


def _validate_vni(value: Any, label: str, errors: list[str]) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 16_777_215:
        errors.append(f"{label}: VNI must be an integer from 1 through 16777215")


def validate_lab(data: Any) -> list[str]:
    """Return all schema and duplicate-address errors found in a parsed lab."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["root: expected a YAML mapping"]

    fabric = data.get("fabric")
    if not isinstance(fabric, dict):
        return ["fabric: expected a YAML mapping"]
    if data.get("schema_version") != 1:
        errors.append("schema_version: only version 1 is supported")

    devices = fabric.get("devices")
    if not isinstance(devices, dict):
        return errors + ["fabric.devices: expected a mapping"]
    expected_devices = {"SPINE-1", "SPINE-2", "LEAF-1", "LEAF-2", "BORDER-1"}
    if not expected_devices.issubset(devices):
        errors.append(f"fabric.devices: missing routers {sorted(expected_devices - set(devices))}")

    seen_addresses: dict[str, str] = {}

    def record_address(value: Any, label: str) -> ipaddress.IPv4Interface | None:
        interface = _ip_interface(value, label, errors)
        if interface is not None:
            address = str(interface.ip)
            if address in seen_addresses:
                errors.append(f"{label}: address {address} duplicates {seen_addresses[address]}")
            else:
                seen_addresses[address] = label
        return interface

    for name, device in devices.items():
        if not isinstance(device, dict):
            errors.append(f"fabric.devices.{name}: expected a mapping")
            continue
        for field in ("router_id", "vtep"):
            if field not in device:
                continue
            interface = record_address(device[field], f"fabric.devices.{name}.{field}")
            if interface is not None and interface.network.prefixlen != 32:
                errors.append(f"fabric.devices.{name}.{field}: must use a /32 loopback")

    links = fabric.get("fabric_links")
    if not isinstance(links, list):
        errors.append("fabric.fabric_links: expected a list")
        links = []
    observed_pairs: set[tuple[str, str]] = set()
    used_interfaces: set[tuple[str, str]] = set()
    for index, link in enumerate(links):
        label = f"fabric.fabric_links[{index}]"
        if not isinstance(link, dict):
            errors.append(f"{label}: expected a mapping")
            continue
        spine, leaf = link.get("spine"), link.get("leaf")
        if isinstance(spine, str) and isinstance(leaf, str):
            observed_pairs.add((spine, leaf))
        if spine not in devices or leaf not in devices:
            errors.append(f"{label}: references an unknown device")
        for device_name, field in ((spine, "spine_interface"), (leaf, "leaf_interface")):
            interface_name = link.get(field)
            if isinstance(device_name, str) and isinstance(interface_name, str):
                endpoint = (device_name, interface_name)
                if endpoint in used_interfaces:
                    errors.append(f"{label}: interface {device_name}:{interface_name} is reused")
                used_interfaces.add(endpoint)
        left = record_address(link.get("spine_address"), f"{label}.spine_address")
        right = record_address(link.get("leaf_address"), f"{label}.leaf_address")
        if left is not None and right is not None:
            if left.network.prefixlen != 31 or right.network.prefixlen != 31:
                errors.append(f"{label}: routed fabric links must use /31 prefixes")
            if left.network != right.network or left.ip == right.ip:
                errors.append(f"{label}: peer addresses must be distinct members of one /31")

    if len(links) != len(REQUIRED_FABRIC_LINKS) or observed_pairs != REQUIRED_FABRIC_LINKS:
        errors.append("fabric.fabric_links: expected exactly one link from each leaf/border to both spines")

    tenants = fabric.get("tenants")
    if not isinstance(tenants, dict) or not tenants:
        errors.append("fabric.tenants: expected at least one tenant")
        tenants = {}
    seen_l2_vnis: set[int] = set()
    seen_vlan_ids: set[int] = set()
    seen_l3_vnis: set[int] = set()
    tenant_vlans: dict[tuple[str, int], dict[str, Any]] = {}
    tenant_networks: list[tuple[str, ipaddress.IPv4Network]] = []
    for tenant_name, tenant in tenants.items():
        if not isinstance(tenant, dict):
            errors.append(f"fabric.tenants.{tenant_name}: expected a mapping")
            continue
        l3_vni = tenant.get("l3_vni")
        _validate_vni(l3_vni, f"fabric.tenants.{tenant_name}.l3_vni", errors)
        if isinstance(l3_vni, int) and not isinstance(l3_vni, bool):
            if l3_vni in seen_l3_vnis or l3_vni in seen_l2_vnis:
                errors.append(f"fabric.tenants.{tenant_name}.l3_vni: duplicate VNI {l3_vni}")
            seen_l3_vnis.add(l3_vni)
        vlans = tenant.get("vlans")
        if not isinstance(vlans, dict):
            errors.append(f"fabric.tenants.{tenant_name}.vlans: expected a mapping")
            continue
        for vlan_key, vlan in vlans.items():
            label = f"fabric.tenants.{tenant_name}.vlans.{vlan_key}"
            if not isinstance(vlan_key, int) or isinstance(vlan_key, bool) or not 1 <= vlan_key <= 4094:
                errors.append(f"{label}: VLAN ID must be an integer from 1 through 4094")
                continue
            if vlan_key in seen_vlan_ids:
                errors.append(f"{label}: duplicate VLAN ID {vlan_key}")
            seen_vlan_ids.add(vlan_key)
            if not isinstance(vlan, dict):
                errors.append(f"{label}: expected a mapping")
                continue
            vni = vlan.get("l2_vni")
            _validate_vni(vni, f"{label}.l2_vni", errors)
            if isinstance(vni, int) and not isinstance(vni, bool):
                if vni in seen_l2_vnis or vni in seen_l3_vnis:
                    errors.append(f"{label}.l2_vni: duplicate VNI {vni}")
                seen_l2_vnis.add(vni)
            network = _ip_network(vlan.get("subnet"), f"{label}.subnet", errors)
            try:
                gateway = ipaddress.ip_address(vlan.get("gateway"))
            except (TypeError, ValueError):
                errors.append(f"{label}.gateway: expected a valid IPv4 address")
                gateway = None
            if network is not None:
                tenant_networks.append((tenant_name, network))
                if not isinstance(gateway, ipaddress.IPv4Address) or gateway not in network:
                    errors.append(f"{label}.gateway: must be in its tenant subnet")
            tenant_vlans[(tenant_name, vlan_key)] = vlan

    for index, (left_name, left_network) in enumerate(tenant_networks):
        for right_name, right_network in tenant_networks[index + 1 :]:
            if left_network.overlaps(right_network):
                errors.append(f"tenant subnets overlap: {left_name} {left_network} and {right_name} {right_network}")

    anycast_mac = fabric.get("anycast_gateway_mac")
    try:
        mac_octets = [int(octet, 16) for octet in anycast_mac.split(":")]
        if len(mac_octets) != 6 or not (mac_octets[0] & 0x02) or mac_octets[0] & 0x01:
            raise ValueError
    except (AttributeError, TypeError, ValueError):
        errors.append("fabric.anycast_gateway_mac: must be a locally administered unicast MAC")

    endpoints = fabric.get("endpoints")
    if not isinstance(endpoints, dict):
        errors.append("fabric.endpoints: expected a mapping")
        endpoints = {}
    if not REQUIRED_ENDPOINTS - {"EXTERNAL-HOST"} <= set(endpoints):
        errors.append(f"fabric.endpoints: missing hosts {sorted((REQUIRED_ENDPOINTS - {'EXTERNAL-HOST'}) - set(endpoints))}")
    for endpoint_name, endpoint in endpoints.items():
        label = f"fabric.endpoints.{endpoint_name}"
        if not isinstance(endpoint, dict):
            errors.append(f"{label}: expected a mapping")
            continue
        leaf = endpoint.get("leaf")
        tenant = endpoint.get("tenant")
        vlan_id = endpoint.get("vlan")
        vlan = tenant_vlans.get((tenant, vlan_id))
        leaf_device = devices.get(leaf)
        if not isinstance(leaf_device, dict) or leaf_device.get("role") != "leaf":
            errors.append(f"{label}.leaf: must reference a leaf device")
        if vlan is None:
            errors.append(f"{label}: tenant/VLAN pair is not defined")
            continue
        address = record_address(endpoint.get("address"), f"{label}.address")
        subnet = _ip_network(vlan.get("subnet"), f"{label}.subnet", errors)
        if address is not None and subnet is not None and address.ip not in subnet:
            errors.append(f"{label}.address: address is outside the tenant subnet")
        if address is not None and subnet is not None and address.network != subnet:
            errors.append(f"{label}.address: prefix must match the tenant subnet")

    border = fabric.get("border")
    if not isinstance(border, dict):
        errors.append("fabric.border: expected a mapping")
        border = {}
    transit = _ip_network("172.16.0.0/31", "fabric.border.transit", errors)
    border_address = record_address(border.get("firewall_address"), "fabric.border.firewall_address")
    firewall = border.get("firewall")
    if not isinstance(firewall, dict):
        errors.append("fabric.border.firewall: expected a mapping")
        firewall = {}
    firewall_address = record_address(firewall.get("address"), "fabric.border.firewall.address")
    if transit is not None and (
        border_address is None
        or firewall_address is None
        or border_address.network != transit
        or firewall_address.network != transit
        or border_address.ip == firewall_address.ip
    ):
        errors.append("fabric.border: firewall and border addresses must be distinct members of 172.16.0.0/31")

    return errors


def load_lab(path: Path = DEFAULT_DATA) -> dict[str, Any]:
    try:
        with path.open(encoding="utf-8") as source:
            data = yaml.safe_load(source)
    except (OSError, yaml.YAMLError) as exc:
        raise NetworkDataError(f"Unable to read network data from {path}: {exc}") from exc
    errors = validate_lab(data)
    if errors:
        raise NetworkDataError("\n".join(errors))
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA, help="Path to the lab YAML source")
    args = parser.parse_args()
    try:
        load_lab(args.data)
    except NetworkDataError as exc:
        print(f"Network data validation failed:\n{exc}", file=sys.stderr)
        return 1
    print(f"Network data is valid: {args.data}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
