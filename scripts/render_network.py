#!/usr/bin/env python3
"""Render a Containerlab topology and FRR/Linux configs from network/lab.yml."""

from __future__ import annotations

import argparse
import ipaddress
import re
import sys
from pathlib import Path
from typing import Any

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined

from scripts.validate_network import DEFAULT_DATA, NetworkDataError, load_lab, validate_lab


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_DIR = ROOT / "network" / "templates"
DEFAULT_OUTPUT = ROOT / "artifacts" / "network"
FRR_IMAGE = (
    "quay.io/frrouting/frr:10.2.6@"
    "sha256:f8592b2b3e629e0a31ffa48a8b5c8e026db48a72c52437a40f85e5aec0b90031"
)
ENDPOINT_IMAGE = "local/aws-vxlan-lab-endpoint:0.1.0"
FIREWALL_IMAGE = "local/aws-vxlan-lab-firewall:0.1.0"
FABRIC_LINKS = {
    ("SPINE-1", "LEAF-1"),
    ("SPINE-1", "LEAF-2"),
    ("SPINE-2", "LEAF-1"),
    ("SPINE-2", "LEAF-2"),
    ("SPINE-1", "BORDER-1"),
    ("SPINE-2", "BORDER-1"),
}
DEVICE_NAME = re.compile(r"^[A-Z][A-Z0-9-]{0,30}$")
INTERFACE_NAME = re.compile(r"^eth[1-9][0-9]*$")


def _interface_address(value: str) -> ipaddress.IPv4Interface:
    return ipaddress.IPv4Interface(value)


def _checked_name(value: str, pattern: re.Pattern[str], label: str) -> str:
    if not pattern.fullmatch(value):
        raise NetworkDataError(f"{label}: unsupported identifier {value!r}")
    return value


def build_model(data: dict[str, Any]) -> dict[str, Any]:
    errors = validate_lab(data)
    if errors:
        raise NetworkDataError("\n".join(errors))

    fabric = data["fabric"]
    device_data = fabric["devices"]
    underlay: dict[str, list[dict[str, str]]] = {name: [] for name in device_data}
    ospf_networks: dict[str, set[str]] = {name: set() for name in device_data}
    for link in fabric["fabric_links"]:
        for side in ("spine", "leaf"):
            name = _checked_name(link[side], DEVICE_NAME, f"fabric link {side}")
            interface = _checked_name(
                link[f"{side}_interface"],
                INTERFACE_NAME,
                f"fabric link {side}_interface",
            )
            address = _interface_address(link[f"{side}_address"])
            underlay[name].append({"name": interface, "address": str(address)})
            ospf_networks[name].add(str(address.network))

    router_ids = {
        name: str(_interface_address(device["router_id"]).ip)
        for name, device in device_data.items()
        if "router_id" in device
    }
    router_names = {
        name for name, device in device_data.items() if device.get("role") in {"spine", "leaf", "border"}
    }
    spines = sorted(name for name in router_names if device_data[name]["role"] == "spine")
    vteps = sorted(name for name in router_names if device_data[name]["role"] in {"leaf", "border"})
    tenants: list[dict[str, Any]] = []
    for tenant_name, tenant_data in fabric["tenants"].items():
        vlan_entries = []
        prefixes = []
        for vlan_id, vlan in tenant_data["vlans"].items():
            subnet = ipaddress.IPv4Network(vlan["subnet"], strict=True)
            prefixes.append(str(subnet))
            vlan_entries.append(
                {
                    "id": vlan_id,
                    "l2_vni": vlan["l2_vni"],
                    "subnet": str(subnet),
                    "gateway": vlan["gateway"],
                    "route_target": vlan["route_target"],
                }
            )
        tenants.append(
            {
                "name": _checked_name(tenant_name, DEVICE_NAME, "tenant"),
                "l3_vni": tenant_data["l3_vni"],
                "route_target": tenant_data["route_target"],
                "vlans": sorted(vlan_entries, key=lambda value: value["id"]),
                "prefixes": sorted(prefixes),
            }
        )

    prod = next(tenant for tenant in tenants if tenant["name"] == "PROD")
    firewall = fabric["border"]["firewall"]
    border_transit = _interface_address(fabric["border"]["firewall_address"])
    firewall_transit = _interface_address(firewall["address"])
    external_address = _interface_address(firewall["external_address"])
    external_host = fabric["border"]["external_host"]
    external_host_address = _interface_address(external_host["address"])

    nodes: list[dict[str, Any]] = []
    for name, device in device_data.items():
        role = device["role"]
        node: dict[str, Any] = {
            "name": _checked_name(name, DEVICE_NAME, "device"),
            "role": role,
            "router_id": router_ids.get(name),
            "vtep": (
                str(_interface_address(device["vtep"]).ip) if "vtep" in device else None
            ),
            "fabric_interfaces": underlay[name],
            "ospf_networks": [],
            "peers": [],
            "l2_vnis": [],
            "tenants": [],
            "access_ports": [],
            "commands": [],
            "prefix_lists": [],
            "route_maps": [],
        }

        if role in {"spine", "leaf", "border"}:
            ospf_networks[name].add(f"{device['router_id']}")
            if "vtep" in device:
                ospf_networks[name].add(f"{device['vtep']}")
            node["ospf_networks"] = sorted(ospf_networks[name])
            peer_names = vteps if role == "spine" else spines
            node["peers"] = [
                {
                    "address": router_ids[peer],
                    "route_reflector_client": role == "spine",
                }
                for peer in peer_names
            ]

        if role == "leaf":
            node["tenants"] = tenants
            for tenant in tenants:
                for vlan in tenant["vlans"]:
                    node["l2_vnis"].append(
                        {
                            "id": vlan["l2_vni"],
                            "route_target": vlan["route_target"],
                        }
                    )
        elif role == "border":
            node["tenants"] = [
                dict(
                    prod,
                    firewall_peer=str(firewall_transit.ip),
                    firewall_peer_asn=device_data["FIREWALL-1"]["asn"],
                )
            ]
            node["prefix_lists"] = [
                {
                    "name": "PROD-PREFIXES",
                    "prefix": prefix,
                }
                for prefix in prod["prefixes"]
            ] + [{"name": "EXTERNAL-PREFIXES", "prefix": str(external_address.network)}]
            node["route_maps"] = [
                {"name": "BORDER-IN", "prefix_list": "EXTERNAL-PREFIXES"},
                {"name": "BORDER-OUT", "prefix_list": "PROD-PREFIXES"},
            ]
        elif role == "firewall":
            node.update(
                {
                    "asn": device["asn"],
                    "bgp_router_id": str(firewall_transit.ip),
                    "border_peer": str(border_transit.ip),
                    "border_peer_asn": fabric["asn"],
                    "external_network": str(external_address.network),
                }
            )
            node["prefix_lists"] = [
                {"name": "PROD-PREFIXES", "prefix": prefix}
                for prefix in prod["prefixes"]
            ] + [{"name": "EXTERNAL-PREFIXES", "prefix": str(external_address.network)}]
            node["route_maps"] = [
                {"name": "BORDER-IN", "prefix_list": "PROD-PREFIXES"},
                {"name": "BORDER-OUT", "prefix_list": "EXTERNAL-PREFIXES"},
            ]
        if role in {"leaf", "border"}:
            for tenant in node["tenants"]:
                prefix_list_name = f"{tenant['name']}-PREFIXES"
                if not any(item["name"] == prefix_list_name for item in node["prefix_lists"]):
                    node["prefix_lists"].extend(
                        {
                            "name": prefix_list_name,
                            "prefix": prefix,
                        }
                        for prefix in tenant["prefixes"]
                    )
                node["route_maps"].append(
                    {
                        "name": f"{tenant['name']}-CONNECTED",
                        "prefix_list": prefix_list_name,
                    }
                )
        commands = node["commands"]
        if node["router_id"]:
            commands.append(f"ip address replace {device['router_id']} dev lo")
            for interface in node["fabric_interfaces"]:
                commands.extend(
                    [
                        f"ip link set dev {interface['name']} mtu {fabric['underlay_mtu']}",
                        f"ip address replace {interface['address']} dev {interface['name']}",
                        f"ip link set dev {interface['name']} up",
                    ]
                )
            if node["vtep"]:
                commands.append(f"ip address replace {device['vtep']} dev lo")

        if role in {"leaf", "border"}:
            vrfs = node["tenants"]
            for tenant in vrfs:
                table_id = tenant["l3_vni"]
                vrf_name = tenant["name"]
                commands.extend(
                    [
                        f"ip link show dev {vrf_name} >/dev/null 2>&1 || ip link add {vrf_name} type vrf table {table_id}",
                        f"ip link set dev {vrf_name} up",
                        f"ip link show dev br{tenant['l3_vni']} >/dev/null 2>&1 || ip link add br{tenant['l3_vni']} type bridge",
                        f"ip link set dev br{tenant['l3_vni']} mtu {fabric['overlay_mtu']}",
                        f"ip link set dev br{tenant['l3_vni']} master {vrf_name} addrgenmode none",
                        f"ip link show dev vni{tenant['l3_vni']} >/dev/null 2>&1 || ip link add vni{tenant['l3_vni']} type vxlan local {node['vtep']} dstport 4789 id {tenant['l3_vni']} nolearning",
                        f"ip link set dev vni{tenant['l3_vni']} mtu {fabric['overlay_mtu']}",
                        f"ip link set dev vni{tenant['l3_vni']} master br{tenant['l3_vni']} addrgenmode none",
                        f"ip link set dev vni{tenant['l3_vni']} type bridge_slave learning off",
                        f"ip link set dev vni{tenant['l3_vni']} up",
                        f"ip link set dev br{tenant['l3_vni']} up",
                    ]
                )
                if role == "leaf":
                    for vlan in tenant["vlans"]:
                        bridge = f"br{vlan['id']}"
                        vni = f"vni{vlan['l2_vni']}"
                        commands.extend(
                            [
                                f"ip link show dev {bridge} >/dev/null 2>&1 || ip link add {bridge} type bridge",
                                f"ip link set dev {bridge} mtu {fabric['overlay_mtu']}",
                                f"ip link set dev {bridge} master {vrf_name}",
                                f"ip link set dev {bridge} address {fabric['anycast_gateway_mac']}",
                                f"ip address replace {vlan['gateway']}/{ipaddress.IPv4Network(vlan['subnet']).prefixlen} dev {bridge}",
                                f"ip link show dev {vni} >/dev/null 2>&1 || ip link add {vni} type vxlan local {node['vtep']} dstport 4789 id {vlan['l2_vni']} nolearning",
                                f"ip link set dev {vni} mtu {fabric['overlay_mtu']}",
                                f"ip link set dev {vni} master {bridge} addrgenmode none",
                                f"ip link set dev {vni} type bridge_slave neigh_suppress on learning off",
                                f"ip link set dev {vni} up",
                                f"ip link set dev {bridge} up",
                            ]
                        )

            if role == "leaf":
                for endpoint_name, endpoint in fabric["endpoints"].items():
                    if endpoint["leaf"] != name:
                        continue
                    interface = _checked_name(
                        endpoint["interface"],
                        INTERFACE_NAME,
                        f"{endpoint_name}.interface",
                    )
                    bridge = f"br{endpoint['vlan']}"
                    node["access_ports"].append(interface)
                    commands.extend(
                        [
                            f"ip link set dev {interface} mtu {fabric['overlay_mtu']}",
                            f"ip link set dev {interface} master {bridge}",
                            f"ip link set dev {interface} up",
                        ]
                    )
            else:
                transit_interface = _checked_name(
                    fabric["border"]["interface"],
                    INTERFACE_NAME,
                    "border.interface",
                )
                commands.extend(
                    [
                        f"ip link set dev {transit_interface} mtu {fabric['underlay_mtu']}",
                        f"ip link set dev {transit_interface} master PROD",
                        f"ip address replace {border_transit} dev {transit_interface}",
                        f"ip link set dev {transit_interface} up",
                    ]
                )

            commands.extend(
                [
                    "sysctl -w net.ipv4.conf.all.rp_filter=0",
                    "sysctl -w net.ipv4.conf.default.rp_filter=0",
                    "sysctl -w net.ipv4.ip_forward=1",
                ]
            )
            for tenant in vrfs:
                commands.extend(
                    [
                        f"vtysh -c 'configure terminal' -c 'no vni {tenant['l3_vni']}'",
                        (
                            "vtysh -c 'configure terminal' "
                            f"-c 'vrf {tenant['name']}' "
                            f"-c 'vni {tenant['l3_vni']}' -c 'exit-vrf'"
                        ),
                    ]
                )
        elif role == "firewall":
            transit_interface = _checked_name(
                firewall["interface"],
                INTERFACE_NAME,
                "firewall.interface",
            )
            external_interface = _checked_name(
                firewall["external_interface"],
                INTERFACE_NAME,
                "firewall.external_interface",
            )
            commands.extend(
                [
                    f"ip link set dev {transit_interface} mtu {fabric['underlay_mtu']}",
                    f"ip address replace {firewall_transit} dev {transit_interface}",
                    f"ip link set dev {transit_interface} up",
                    f"ip link set dev {external_interface} mtu 1500",
                    f"ip address replace {external_address} dev {external_interface}",
                    f"ip link set dev {external_interface} up",
                    "sysctl -w net.ipv4.ip_forward=1",
                    "sysctl -w net.ipv4.conf.all.rp_filter=0",
                    "sysctl -w net.ipv4.conf.default.rp_filter=0",
                    "nft delete table inet lab 2>/dev/null || true",
                    "nft -f /etc/nftables.conf",
                ]
            )
        elif role == "endpoint":
            if name == "EXTERNAL-HOST":
                interface = _checked_name(external_host["interface"], INTERFACE_NAME, f"{name}.interface")
                address = external_host_address
                gateway = external_host["gateway"]
                mtu = 1500
            else:
                endpoint = fabric["endpoints"][name]
                interface = "eth1"
                address = _interface_address(endpoint["address"])
                vlan = fabric["tenants"][endpoint["tenant"]]["vlans"][endpoint["vlan"]]
                gateway = vlan["gateway"]
                mtu = fabric["overlay_mtu"]
            commands.extend(
                [
                    f"ip link set dev {interface} mtu {mtu}",
                    f"ip address replace {address} dev {interface}",
                    f"ip link set dev {interface} up",
                    f"ip route replace default via {gateway} dev {interface}",
                    "attempt=0",
                    (
                        f"until ping -n -I {interface} -c 1 -W 1 {gateway} "
                        ">/dev/null 2>&1; do"
                    ),
                    "  attempt=$((attempt + 1))",
                    "  if [ \"$attempt\" -ge 10 ]; then",
                    f"    echo '{name}: gateway {gateway} did not respond' >&2",
                    "    exit 1",
                    "  fi",
                    "  sleep 1",
                    "done",
                ]
            )

        nodes.append(node)

    links: list[dict[str, Any]] = []
    for link in fabric["fabric_links"]:
        links.append(
            {
                "endpoints": [
                    f"{link['spine']}:{link['spine_interface']}",
                    f"{link['leaf']}:{link['leaf_interface']}",
                ],
                "mtu": fabric["underlay_mtu"],
            }
        )
    for endpoint_name, endpoint in fabric["endpoints"].items():
        links.append(
            {
                "endpoints": [
                    f"{endpoint['leaf']}:{endpoint['interface']}",
                    f"{endpoint_name}:eth1",
                ],
                "mtu": fabric["overlay_mtu"],
            }
        )
    links.extend(
        [
            {
                "endpoints": [
                    f"BORDER-1:{fabric['border']['interface']}",
                    f"FIREWALL-1:{firewall['interface']}",
                ],
                "mtu": fabric["underlay_mtu"],
            },
            {
                "endpoints": [
                    f"FIREWALL-1:{firewall['external_interface']}",
                    f"EXTERNAL-HOST:{external_host['interface']}",
                ],
                "mtu": 1500,
            },
        ]
    )
    return {
        "fabric": fabric,
        "nodes": nodes,
        "links": links,
        "border": {
            "transit_network": str(border_transit.network),
            "external_network": str(external_address.network),
            "prod_prefixes": prod["prefixes"],
        },
    }


def _render_template(name: str, **context: Any) -> str:
    environment = Environment(
        loader=FileSystemLoader(TEMPLATE_DIR),
        undefined=StrictUndefined,
        autoescape=False,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    return environment.get_template(name).render(**context)


def render_lab(data: dict[str, Any], output_dir: Path) -> Path:
    model = build_model(data)
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    topology_nodes: dict[str, dict[str, Any]] = {}
    for node in model["nodes"]:
        node_dir = output_dir / node["name"]
        node_dir.mkdir(parents=True, exist_ok=True)
        (node_dir / "init.sh").write_text(
            _render_template("node-init.sh.j2", commands=node["commands"]),
            encoding="utf-8",
            newline="\n",
        )
        if node["role"] in {"spine", "leaf", "border", "firewall"}:
            (node_dir / "frr.conf").write_text(
                _render_template("frr.conf.j2", node=node, fabric=model["fabric"]),
                encoding="utf-8",
                newline="\n",
            )
            (node_dir / "vtysh.conf").write_text(
                "service integrated-vtysh-config\n",
                encoding="utf-8",
                newline="\n",
            )
            (node_dir / "daemons").write_text(
                "zebra=yes\nbgpd=yes\nospfd=yes\nstaticd=yes\n",
                encoding="utf-8",
                newline="\n",
            )
            if node["role"] == "firewall":
                (node_dir / "nftables.conf").write_text(
                    _render_template("firewall.nft.j2", border=model["border"]),
                    encoding="utf-8",
                    newline="\n",
                )
            binds = [
                f"{(node_dir / 'frr.conf').as_posix()}:/etc/frr/frr.conf:ro",
                f"{(node_dir / 'vtysh.conf').as_posix()}:/etc/frr/vtysh.conf:ro",
                f"{(node_dir / 'daemons').as_posix()}:/etc/frr/daemons:ro",
                f"{(node_dir / 'init.sh').as_posix()}:/opt/lab/init.sh:ro",
            ]
            if node["role"] == "firewall":
                binds.append(
                    f"{(node_dir / 'nftables.conf').as_posix()}:/etc/nftables.conf:ro"
                )
            image = FIREWALL_IMAGE if node["role"] == "firewall" else FRR_IMAGE
        else:
            binds = [f"{(node_dir / 'init.sh').as_posix()}:/opt/lab/init.sh:ro"]
            image = ENDPOINT_IMAGE
        topology_node = {
            "kind": "linux",
            "image": image,
            "binds": binds,
            "exec": ["/bin/sh /opt/lab/init.sh"],
        }
        topology_nodes[node["name"]] = topology_node

    topology = {
        "name": model["fabric"]["name"],
        "topology": {"nodes": topology_nodes, "links": model["links"]},
    }
    topology_path = output_dir / "topology.clab.yml"
    topology_path.write_text(
        yaml.safe_dump(topology, sort_keys=False, allow_unicode=False),
        encoding="utf-8",
        newline="\n",
    )
    return topology_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA, help="Path to source network YAML")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Generated output directory")
    args = parser.parse_args()
    try:
        data = load_lab(args.data)
        output_dir = args.output.resolve()
        generated_root = (ROOT / "artifacts").resolve()
        if not output_dir.is_relative_to(generated_root):
            raise NetworkDataError(f"output directory must be under {generated_root}")
        topology_path = render_lab(data, output_dir)
    except NetworkDataError as exc:
        print(f"Network render failed:\n{exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Network render failed: {exc}", file=sys.stderr)
        return 1
    print(f"Rendered lab configuration: {topology_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
