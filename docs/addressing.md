# Addressing plan

This is the planned lab address plan. Validate duplicate addresses, prefixes,
VLANs, and VNIs before rendering or deployment.

## Loopbacks

| Device | Router ID | VTEP |
|---|---|---|
| SPINE-1 | `10.255.0.1/32` | — |
| SPINE-2 | `10.255.0.2/32` | — |
| LEAF-1 | `10.255.0.11/32` | `10.255.1.11/32` |
| LEAF-2 | `10.255.0.12/32` | `10.255.1.12/32` |
| BORDER-1 | `10.255.0.13/32` | `10.255.1.13/32` |

## Routed fabric links

| Connection | Spine address | Leaf/border address | Prefix |
|---|---|---|---|
| SPINE-1 — LEAF-1 | `10.0.0.0/31` | `10.0.0.1/31` | `10.0.0.0/31` |
| SPINE-1 — LEAF-2 | `10.0.0.2/31` | `10.0.0.3/31` | `10.0.0.2/31` |
| SPINE-2 — LEAF-1 | `10.0.0.4/31` | `10.0.0.5/31` | `10.0.0.4/31` |
| SPINE-2 — LEAF-2 | `10.0.0.6/31` | `10.0.0.7/31` | `10.0.0.6/31` |
| SPINE-1 — BORDER-1 | `10.0.0.8/31` | `10.0.0.9/31` | `10.0.0.8/31` |
| SPINE-2 — BORDER-1 | `10.0.0.10/31` | `10.0.0.11/31` | `10.0.0.10/31` |

## Tenant segments

| Tenant | VLAN | L2 VNI | L3 VNI | Subnet | Anycast gateway |
|---|---:|---:|---:|---|---|
| PROD | 10 | 100 | 50000 | `192.168.10.0/24` | `192.168.10.1` |
| PROD | 20 | 200 | 50000 | `192.168.20.0/24` | `192.168.20.1` |
| DEV | 30 | 300 | 50001 | `192.168.30.0/24` | `192.168.30.1` |

Use the same locally administered anycast gateway MAC, `02:00:00:00:00:01`, on
all leaves.

## Endpoints and external link

| Endpoint | Leaf | VLAN | Address |
|---|---|---:|---|
| HOST-1 | LEAF-1 | 10 | `192.168.10.10/24` |
| HOST-2 | LEAF-2 | 10 | `192.168.10.20/24` |
| HOST-3 | LEAF-2 | 20 | `192.168.20.30/24` |
| HOST-4 | LEAF-1 | 30 | `192.168.30.40/24` |
| EXTERNAL-HOST | FIREWALL-1 | — | `172.20.100.10/24` |

BORDER-1 uses `172.16.0.0/31` and FIREWALL-1 uses `172.16.0.1/31`.
FIREWALL-1's external gateway is `172.20.100.1`. Firewall route policy and
endpoint return routes must be explicit and tested.

These addresses exist only inside the lab topology; AWS VPC addresses are a
separate configurable deployment input and must not overlap the lab overlay.
