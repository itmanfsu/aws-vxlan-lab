# Configuration reference

This page lists the configuration surfaces for the local lab and optional
AWS/Buildkite workflows. Terraform defines an isolated, on-demand EC2 lab but
has not been applied; the Buildkite repository configuration runs validation
only.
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

## AWS lab (Terraform implemented; no AWS resources created)

| Setting | Required? | Placeholder | Obtain/configure it | Sensitive / commit-safe | Consumer |
|---|---|---|---|---|---|
| `aws_region` | Optional | `us-east-1` | Select a region; local AWS profile | No / example safe | Terraform variable |
| `name` | Optional | `aws-vxlan-lab` | Choose deployment resource prefix | No / safe example | Terraform variable |
| `vpc_cidr` | Optional | `10.64.0.0/16` | Choose a non-overlapping private range | No / safe example | Isolated lab VPC |
| `subnet_cidr` | Optional | `10.64.1.0/24` | Choose a subnet within `vpc_cidr` | No / safe example | Public lab subnet |
| `availability_zone` | Optional | `null` | Let AWS select, or set a region-specific AZ | No / safe example | Lab subnet |
| `instance_type` | Optional | `t4g.large` | Full lab sizing; verify Free plan credits and region pricing | No / safe example | EC2 host |
| `ami_architecture` | Optional | `arm64` | Must match `instance_type`; `x86_64` is also supported | No / safe example | Ubuntu AMI and SSM Agent package |
| `root_volume_size` | Optional | `40` GiB | Full lab image storage; charged while retained | No / safe example | Encrypted gp3 root volume |
| `lab_git_ref` | Optional | `main` | Use a reviewed branch, tag, or commit | No / safe example | First-boot repository checkout |
| `AWS_PROFILE` | Optional local auth | `<local-profile>` | Configure AWS CLI/SSO locally | May reveal workstation config / don't commit actual value | Local Terraform |

Sensitive Terraform values can still be stored in state or plan files even when
marked `sensitive`. The backend bootstrap, locking, encryption, access policy,
and recovery procedure must be reviewed before remote state is used. Do not
place credentials or private keys in Terraform inputs.

Terraform creates a dedicated VPC, one public subnet, an internet gateway, a
single Ubuntu EC2 host, encrypted gp3 storage, IMDSv2 enforcement, and an SSM
instance role. The host has no inbound security-group rules and uses a
temporary public IPv4 address for outbound-only Systems Manager and
software/image downloads. No NAT Gateway or paid VPC endpoint is created.
Compute, retained storage, public IPv4 allocation, and data transfer may
consume eligible Free plan credits; these resources are not guaranteed free.
The account owner must verify the active Free plan and remaining credits.

Use `make aws-lab-plan` to review only, `make aws-lab-up` with both documented
acknowledgements to interactively apply, `make aws-lab-connect` for a Session
Manager shell, and `make aws-lab-destroy` with its confirmation variable to
remove Terraform-managed resources. `make aws-lab-stop` pauses compute but
retains billable storage; destroy is the full teardown. The local Terraform
state is required for cleanup, ignored by Git, and must never be committed.
See the [AWS operations guide](aws-operations.md) for access and routing tests.

`make terraform-check` formats and validates without an AWS plan or apply. The
module has not been applied; AWS deployment remains an explicit operator
action. Do not upgrade the AWS account to a paid plan to continue a lab run.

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
