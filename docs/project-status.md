# Project status

Last updated: 2026-12-13

## Completed

- Created the public GitHub repository and published the validated project
  files to `main`; the latest published lifecycle baseline is commit
  `686018d`.
- Added the initial architecture, security baseline, addressing plan,
  configuration, testing, and contribution documentation.
- Added the network-data validator, deterministic Containerlab/FRR renderer,
  pinned endpoint and firewall image recipes, Make targets, and offline tests.
- Installed a native Docker Engine and Containerlab in Ubuntu 24.04 WSL. This
  keeps Containerlab and Docker on the same Linux host, with shared container
  network namespace access. Windows Docker Desktop remains separate and
  unchanged.
- Deployed the local topology. OSPF and EVPN sessions are established, and the
  cleanly deployed lab passes same-subnet forwarding, PROD inter-subnet
  forwarding, PROD-to-external forwarding, and DEV isolation.
- Reproduced the cold endpoint-learning issue with an ARP capture: an endpoint
  on another leaf replies to the distributed anycast gateway, whose duplicate
  MAC/IP on the receiving leaf consumes that ARP reply. The remote leaf must
  first learn and advertise the endpoint's Type 2 MAC/IP route.
- Updated generated startup configuration to bind L3 VNIs after Linux VRFs and
  bridges exist, and to have each endpoint make a bounded gateway probe during
  initialization. Added a live acceptance validator for OSPF, EVPN, VNIs,
  forwarding, and tenant isolation.
- Offline validation after these changes: 17 tests pass, network data
  validates, and rendering succeeds. The new acceptance validator also passes
  after a clean destroy/redeploy, without manual runtime correction.
- The clean deployment reports both PROD/DEV L3 VNIs Up and advertises endpoint
  Type 2 MAC/IP routes from startup. `make lab-deploy` completes the deployment
  and runs `make lab-validate` automatically.
- Added Buildkite AWS lifecycle steps for deploy, start, stop, and destroy,
  gated on successful validation and manual approval, using OIDC and an
  external S3 Terraform state backend. The workflow is not yet validated
  against a live Buildkite pipeline or AWS account.
- Added Terraform for an isolated VPC and one Ubuntu EC2 host, with Docker and
  Containerlab first-boot installation, SSM-only management, no inbound
  security-group rules, IMDSv2, and encrypted gp3 storage. Added guarded Make
  targets for plan, apply, Session Manager connection, stop/start, and full
  destroy. These cloud operations have not been run.
- Documented engineer access and routing tests through Session Manager. The
  full lab defaults to t4g.large; this is not guaranteed to fit a free offer.
  The operator selected eligible Free Plan credits only, with no paid-plan or
  out-of-pocket use, and must verify current eligibility before applying.

## Not yet verified or implemented

- One-time Buildkite OIDC, trusted agent queue, and remote S3 state setup;
  lifecycle actions have not been run. No AWS resources have been created and
  no remote Buildkite pipeline has been modified.
- Spine/link failover, endpoint mobility, large-packet behavior, and packet
  capture acceptance.

## Environment and validation

| Check | Result |
|---|---|
| Repository | Public `itmanfsu/aws-vxlan-lab`; latest published baseline is on `main` (`686018d`) |
| Ubuntu WSL | Ubuntu 24.04 with systemd and native Docker Engine 29.1.3 |
| Containerlab | 0.83.0, using the Ubuntu-native Docker daemon |
| Docker Desktop | Linux engine remains available independently; unrelated workloads were not altered |
| Offline tests | 17 passed |
| Network data | Valid |
| Configuration rendering | Passed |
| OSPF and EVPN | Full OSPF adjacencies and Established EVPN peers on the active lab |
| L2/L3 VNIs | Required VNIs are Up in the intended tenant VRFs after clean startup |
| Forwarding/isolation | Gateway probes, EVPN Type 2/5 routes, same- and cross-subnet traffic, external access, and DEV isolation pass |
| Clean deployment | `make lab-deploy`: completed from generated configuration; no manual correction |
| Terraform | Isolated VPC/host and lifecycle defined; fmt/validate pass; no plan/apply |
| Buildkite | Validation and conditional AWS lifecycle YAML defined; remote integration not verified |
| AWS | No resources created; Free Plan/credits eligibility not verified; no remote state |

## Decisions and safety boundaries

- Prove the network locally before applying AWS infrastructure.
- Keep the AWS lab to one configurable EC2 instance in a disposable isolated
  VPC. Account must remain on AWS Free Plan; consume eligible credits only and
  do not upgrade to Paid plan to continue.
- Stop the instance to pause compute; destroy the Terraform-managed lab to
  remove the retained disk and network resources. Make-target acknowledgements
  are guardrails, not billing enforcement.
- Configure and verify the external Buildkite OIDC role, state bucket, trusted
  queue, and pipeline before running any AWS lifecycle action.
- Separate any remote-state/bootstrap lifecycle from the lab lifecycle.
- Treat public-repository CI as untrusted unless trusted Buildkite controls
  outside repository YAML are verified.
- The Linux firewall simulation is educational and is not an NGFW.

## Next steps

1. Exercise failover, endpoint mobility, large packets, and VXLAN captures.
2. Verify AWS Free Plan, eligible credits, region offers, and engineer Session
   Manager permissions.
3. Configure and verify the one-time Buildkite/AWS prerequisites documented in
   `docs/aws-operations.md`; run no AWS action until the account and credits
   have been reviewed.
