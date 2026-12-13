# Architecture

## Status and scope

This is the target architecture. The local Containerlab/FRR topology has passed
its current control-plane, forwarding, and isolation acceptance checks. AWS
infrastructure code is separate and has not been applied. See
[project status](project-status.md).

The project is a learning lab, not a production reference design. All routers,
firewall behavior, and endpoints share one host in the local topology. The
optional AWS form provisions a dedicated VPC and one EC2 host, so host failure
removes the whole lab. The Terraform module has not been applied. There is no
physical switch ASIC, redundant firewall, or initial server multihoming.

## Logical fabric

```mermaid
flowchart TB
  subgraph Fabric["Single Linux host: local Containerlab or one AWS EC2 instance"]
    H1[HOST-1<br/>192.168.10.10] --- L1[LEAF-1<br/>VTEP 10.255.1.11]
    H4[HOST-4<br/>192.168.30.40] --- L1
    H2[HOST-2<br/>192.168.10.20] --- L2[LEAF-2<br/>VTEP 10.255.1.12]
    H3[HOST-3<br/>192.168.20.30] --- L2
    S1[SPINE-1<br/>OSPF + EVPN RR] --- L1
    S1 --- L2
    S1 --- B[BORDER-1<br/>VTEP 10.255.1.13]
    S2[SPINE-2<br/>OSPF + EVPN RR] --- L1
    S2 --- L2
    S2 --- B
    B --- FW[FIREWALL-1<br/>AS 65100 + nftables]
    FW --- E[EXTERNAL-HOST<br/>172.20.100.10]
  end
```

Every leaf and the border leaf has a routed point-to-point connection to both
spines. The spines provide underlay transit and EVPN route reflection; they do
not host tenant VLANs, bridges, or VXLAN interfaces.

## Underlay and overlay

The underlay is intended to use OSPF area 0 on numbered `/31` point-to-point
links, with router loopbacks and VTEP loopbacks advertised for reachability.
Equal-cost paths across the two spines provide ECMP. Tenant VRFs are not
redistributed into OSPF.

The overlay is intended to use iBGP AS 65000 and MP-BGP EVPN. Both spines
reflect EVPN routes to the VTEPs. Leaf and border Linux forwarding uses
VXLAN devices, bridges, tenant VRFs, and FRR. EVPN Type 2 advertises MAC/IP
reachability; Type 3 supports ingress replication; Type 5 advertises IP
prefixes. L2 VNIs provide tenant broadcast domains and L3 VNIs provide tenant
routing for symmetric IRB. Each VNI's route-targets and route-distinguisher
must be deterministic and explicitly validated.

FRR controls routing and EVPN signaling; Linux kernel interfaces, bridges,
VRFs, and forwarding tables provide the data plane. Configuration must use
FRR's supported syntax for the pinned release, not vendor-specific CLI. See the
[FRR EVPN documentation](https://docs.frrouting.org/en/stable-10.2/evpn.html).

## Tenant and external traffic

- PROD contains VLANs 10 and 20, subnets `192.168.10.0/24` and
  `192.168.20.0/24`, with distributed gateway `.1`.
- DEV contains VLAN 30 and `192.168.30.0/24`, with distributed gateway `.1`.
- PROD uses L3 VNI 50000; DEV uses L3 VNI 50001.
- DEV has no route-target import or firewall permission to reach PROD or the
  external network by default.
- BORDER-1 peers with the simulated firewall (AS 65100) over
  `172.16.0.0/31`, using explicit route import/export policy. External
  reachability is advertised into the fabric using EVPN Type 5.

The firewall is a Linux router using FRR and `nftables`, not an NGFW. Traffic
within the same tenant VRF can be routed directly by a distributed gateway and
may bypass the border firewall. Firewall and tenant-isolation policy must be
tested from endpoint namespaces, not inferred from configuration alone.

## Address plan summary

| Purpose | Addresses |
|---|---|
| Spine router IDs | `10.255.0.1/32`, `10.255.0.2/32` |
| Leaf/border router IDs | `10.255.0.11/32` through `10.255.0.13/32` |
| VTEP loopbacks | `10.255.1.11/32` through `10.255.1.13/32` |
| Spine-to-leaf/border links | `10.0.0.0/31` through `10.0.0.10/31` |
| PROD VLANs | VLAN 10/VNI 100; VLAN 20/VNI 200 |
| DEV VLAN | VLAN 30/VNI 300 |
| PROD/DEV L3 VNIs | 50000 / 50001 |
| Border/firewall transit | `172.16.0.0/31` |
| External subnet | `172.20.100.0/24` |

The locally administered anycast gateway MAC is `02:00:00:00:00:01`. The
complete endpoint and link assignment table belongs in
[addressing.md](addressing.md). A static address/VNI validator is required
before generated network configuration is accepted.

## Hosting and trust boundaries

```mermaid
flowchart LR
  GH[Public GitHub repository] -->|untrusted change| U[Disposable unprivileged validation]
  GH -->|reviewed protected commit| T[Trusted deployment workflow]
  T -->|short-lived OIDC credentials| AWS[AWS control plane]
  AWS --> VPC[Dedicated lab VPC]
  VPC --> EC2[Single EC2 lab host]
  ENG[Network engineer] -->|SSM, outbound-only| EC2
  EC2 --> CL[Containerlab and network namespaces]
```

Pull-request validation must not receive AWS credentials, Buildkite deployment
secrets, the Docker socket, or access to privileged hosts. Repository-controlled
conditions alone are not a trust boundary. Any trusted deployment flow
requires external Buildkite access controls, protected agents/queues, a
commit-bound approval, and restricted artifacts. The public repository's
Buildkite connection and organization settings have not yet been verified.

## Implementation order

1. Security baseline, public docs, and repository settings checklist.
2. Local topology, renderer, static validators, and functional network tests.
3. Terraform isolated VPC/host module and first-boot installation; no AWS apply
   or remote-state bootstrap.
4. Operator-driven host access, routing validation, and explicit lab lifecycle.
5. Credentialless Buildkite validation; trusted deployment/destroy remains a
   separate, future workflow.
6. Explicitly approved AWS deployment, acceptance testing, and release review.

The local network proof must precede AWS provisioning. The repository Buildkite
pipeline is limited to credentialless tests and Terraform validation; it does
not deploy the lab or access AWS. Trusted deployment requires separate review
and external controls.
