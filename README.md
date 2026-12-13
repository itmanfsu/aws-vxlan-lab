# AWS VXLAN EVPN Data Center Lab

An open-source, single-host lab for exploring a routed leaf-spine fabric with
FRRouting, Linux VXLAN, and BGP EVPN. The intended implementation combines a
local Containerlab topology with Terraform-managed, on-demand AWS hosting.

> **Status: local acceptance checks pass.** The clean Containerlab deployment
> passes control-plane, forwarding, and isolation checks. Failover and
> large-packet scenarios remain untested. No AWS resources have been created
> and the Buildkite remote integration has not been verified. See
> [project status](docs/project-status.md).

## Intended topology

```mermaid
flowchart TB
  H1[HOST-1<br/>PROD VLAN 10] --- L1[LEAF-1<br/>VTEP]
  H4[HOST-4<br/>DEV VLAN 30] --- L1
  H2[HOST-2<br/>PROD VLAN 10] --- L2[LEAF-2<br/>VTEP]
  H3[HOST-3<br/>PROD VLAN 20] --- L2
  S1[SPINE-1<br/>BGP RR] --- L1
  S1 --- L2
  S1 --- B[BORDER-1<br/>VTEP]
  S2[SPINE-2<br/>BGP RR] --- L1
  S2 --- L2
  S2 --- B
  B --- FW[FIREWALL-1<br/>simulated Linux router]
  FW --- EXT[EXTERNAL-HOST]
```

The local lab has independent router/host containers and virtual Ethernet
links. The AWS Terraform module creates an isolated VPC and one Ubuntu EC2
host, bootstraps Docker and Containerlab, and enables outbound-only SSM access.
That host is a learning environment and a single failure domain, not a
redundant production fabric.

## Intended features

- OSPF area 0 routed underlay with `/31` links, loopbacks, and ECMP.
- iBGP EVPN with both spines as route reflectors and leaf VTEPs.
- VLAN-based L2 VNIs, tenant VRFs/L3 VNIs, and symmetric IRB.
- Explicit external-route policy and a Linux `nftables` firewall simulation.
- DEV isolation from PROD and external networks by default.
- Reproducible network configuration, tests, and optional AWS automation.

The local architecture and acceptance checks implement the listed network
features. Failover, endpoint mobility, and large-packet scenarios remain
untested. A simulated firewall is not a commercial next-generation firewall;
same-tenant distributed routing may bypass the border.

## Addressing

The target address plan is documented in [addressing](docs/addressing.md).
Environment-specific AWS account, region, CI, and state configuration belongs
in the documented local/CI configuration surfaces, never in committed secrets.

## Prerequisites

The local data-plane lab requires a supported Linux host, Docker Engine,
Containerlab 0.83.0, and Linux kernel networking capabilities. The renderer
pins FRR 10.2.6 to an upstream multi-architecture digest. On Windows, Ubuntu
WSL with its own native Docker Engine works because Containerlab and Docker
share the same Linux host and network namespaces; Docker Desktop WSL
integration alone does not provide that namespace access. The Terraform module
is code-only and has not been applied; any AWS deployment requires
authentication and a Free Plan/credits review. The full lab-sized host and
storage are not guaranteed to be covered by free allowances. No AWS resources
are created by CI or by local validation.

## Start here

1. Read [architecture](docs/architecture.md), [configuration](docs/configuration.md),
   and [secrets handling](docs/secrets.md).
2. Check [project status](docs/project-status.md) for what has actually been
   implemented and tested.
3. In a Linux/WSL shell, install the pinned Python dependencies with
   `python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt`.
4. Run `make validate-network`, `make test`, and `make render`.
5. For functional deployment, use a supported Linux host with Docker Engine
   and Containerlab; `make lab-deploy` runs the local acceptance checks.
   Review the [testing guide](docs/testing.md). Local teardown requires
   `CONFIRM_LAB_DESTROY=1`.
6. Terraform format/validation is available with `make terraform-check`.
7. For AWS operations, follow [the AWS lab guide](docs/aws-operations.md) to
   configure the one-time Buildkite OIDC role and private Terraform state
   bucket. Then run a `main` Buildkite build with `AWS_LAB_ACTION=deploy`,
   `start`, `stop`, or `destroy`; each action requires manual approval. Connect
   through Session Manager and test with `sudo make lab-validate`. The AWS
   account must remain on the Free plan; never upgrade it to paid to continue
   the lab.

## Security, contribution, and license

Never commit credentials, private keys, real Terraform state/plans, sensitive
inventories, logs, or packet captures. Review [security guidance](docs/security.md)
and [contribution guidance](CONTRIBUTING.md) before proposing changes.

Licensed under [Apache-2.0](LICENSE).
