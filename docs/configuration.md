# Configuration reference

This page lists the configuration surfaces for the local lab and optional
AWS/Buildkite workflows. Terraform provisions a single EC2 host but has not
been applied; the Buildkite repository configuration runs validation only.
Check [project status](project-status.md).

Never put credentials into `.env.example`, Terraform examples, YAML variables,
or committed inventories. Copy a placeholder only after reviewing the
corresponding secret-handling instructions.

## Local lab

| Setting | Required? | Example | Obtain/configure it | Sensitive / commit-safe | Consumer |
|---|---|---|---|---|---|
| Network topology | Required | `network/lab.yml` | Review addressing and tenant intent | No, if lab-only / safe after validation | Renderer, tests, and acceptance validator |
| Docker Engine | Required | Linux Engine with namespace/network capabilities | Install and start on Linux/WSL2 | No / not a repository value | Containerlab |
| Containerlab | Required | `0.83.0` | Install on the Linux host | No / version pin safe | Lab lifecycle |
| FRR image | Required | `10.2.6` plus upstream digest | Pinned in the renderer | No / pin safe | Containerlab |

Local operation does not require AWS credentials or Buildkite secrets.

## AWS host (Terraform implemented; apply not authorized)

| Setting | Required? | Placeholder | Obtain/configure it | Sensitive / commit-safe | Consumer |
|---|---|---|---|---|---|
| `aws_region` | Optional | `us-east-1` | Select a region; local AWS profile | No / example safe | Terraform variable |
| `name` | Optional | `aws-vxlan-lab` | Choose deployment resource prefix | No / safe example | Terraform variable |
| `vpc_id` | Required | `vpc-<id>` | Select an existing VPC | Account-specific / don't commit actual ID | Terraform input |
| `subnet_id` | Required | `subnet-<id>` | Select a subnet in the VPC with outbound access | Account-specific / don't commit actual ID | Terraform input |
| `instance_type` | Optional | `t4g.large` | Review region availability and current pricing; choose matching AMI architecture | No / safe example | Terraform input |
| `ami_architecture` | Optional | `arm64` | Must match `instance_type`; `x86_64` is also supported | No / safe example | Ubuntu AMI selection |
| `associate_public_ip_address` | Optional | `false` | Keep disabled for private subnets with NAT/SSM endpoints; public IPv4 is billable | No / safe example | EC2 network interface |
| `root_volume_size` | Optional | `40` GiB | Keep within the validated 30–200 GiB range | No / safe example | Encrypted gp3 root volume |
| `AWS_PROFILE` | Optional local auth | `<local-profile>` | Configure AWS CLI/SSO locally | May reveal workstation config / don't commit actual value | Local Terraform |
| `TF_STATE_BUCKET` | Not configured | `<unique-state-bucket>` | Create through a separately reviewed bootstrap process before remote state | Account-specific / placeholder only | Future Terraform backend |
| `AWS_PROFILE` | Optional local auth | `<local-profile>` | Configure AWS CLI/SSO locally | May reveal workstation config / don't commit actual value | Local Terraform |

Sensitive Terraform values can still be stored in state or plan files even when
marked `sensitive`. The backend bootstrap, locking, encryption, access policy,
and recovery procedure must be reviewed before remote state is used. Do not
place credentials or private keys in Terraform inputs.

The Terraform module requires an existing VPC and subnet, creates no network
gateways, and creates a single Ubuntu EC2 host with encrypted gp3 storage,
IMDSv2 enforcement, an SSM instance role, and no inbound security-group rules.
Egress is limited to VPC DNS plus HTTP/HTTPS for Systems Manager and software or
image registries. The selected subnet must provide outbound access; a public
IPv4 address is disabled by default.

`make terraform-check` formats and validates the module with backend
initialization disabled. No Terraform plan/apply target or remote backend is
configured. Local state, if created manually, must remain ignored and must not
be committed.

## Buildkite (repository validation only; external integration not verified)

The configured agent must provide Bash and Python 3.9 or newer or, on Windows,
Windows PowerShell with WSL and the `Ubuntu-24.04` distribution. Terraform must
be on `PATH` for Linux agents and available to PowerShell on Windows agents.
Agents need network access to the Python package index and Terraform provider
registry. The repository scripts do not require GNU Make, Docker access, or
AWS credentials.

| Setting | Required? | Placeholder | Obtain/configure it | Sensitive / commit-safe | Consumer |
|---|---|---|---|---|---|
| Organization slug | CI integration | `<organization>` | Buildkite administrator | No / placeholder only | Pipeline integration |
| Pipeline slug | CI integration | `<pipeline>` | Buildkite administrator | No / placeholder only | Pipeline integration |
| Agent token | Agent registration | Managed by Buildkite | Create/revoke through Buildkite agent controls | Secret / never commit or print | Agent process |
| Deployment queue | Trusted deployment | `<trusted-deploy-queue>` | Configure outside repository YAML | No / environment-specific | Protected deployment jobs |
| OIDC issuer/audience/claims | Trusted AWS federation | Verify against current Buildkite docs | Buildkite/AWS administrators | Configuration, not a bearer secret; don't invent claims | STS trust policy |

The committed pipeline invokes Bash launchers that run directly on Linux or
delegate to PowerShell on Windows. It runs Python tests, renders the local
config, and formats and validates Terraform without an AWS plan or apply. It
does not configure a Buildkite service or create a remote pipeline. Do not configure an external PR
to run on a privileged queue. Verify repository visibility, PR approval
requirements, agent isolation, pipeline upload permissions, artifact access,
and Buildkite log visibility before enabling trusted deployment.

## Example files

`.env.example` contains only non-secret local defaults. It is not a source of
AWS credentials. Backend and Terraform variable examples will be added only
with the relevant implementation and will use unmistakable placeholders.
