# Project instructions

## Purpose and status

Build a public, reusable AWS-hosted and fully local data-center networking lab
using Linux, Containerlab, FRRouting, Terraform, Ansible, and Buildkite. The
repository is public: treat every tracked file and CI log as public.
Implementation is in progress. Never describe a component as working until it
has been exercised and the result recorded in `docs/project-status.md`.

## Architectural boundaries

- Prove the local Linux/Containerlab/FRR lab before AWS deployment.
- The target lab is a two-spine, two-leaf, one-border-leaf EVPN/VXLAN fabric.
- Underlay routing and tenant overlay routing are separate. Do not leak tenant
  routes into the underlay.
- DEV is isolated from PROD and external networks by default.
- AWS is a single-host lab failure domain, not a production-redundant fabric.
- Buildkite agents must remain independent of the lab instance.
- Keep bootstrap state separate from lab state; never destroy bootstrap
  resources as part of ordinary lab teardown.

## Public-repository security

- Never add credentials, private keys, account identifiers, personal addresses,
  Terraform state/plans, real inventories, or captures containing sensitive
  data. Use documented placeholders and examples.
- Keep `.gitignore` current, but do not treat ignore rules as a security
  control. Inspect staged changes and run secret scanning before publication.
- Do not print secret or temporary credential values. Do not enable shell
  tracing around authentication or secret handling.
- Prefer short-lived AWS credentials and least-privilege roles. Never use
  `AdministratorAccess` as a default.
- Do not grant AWS credentials, Docker access, private network access, or
  privileged host mounts to untrusted pull-request code.
- Treat Terraform plans as sensitive artifacts. Never publish raw plans or
  unsanitized inventories, logs, or test output.

## Implementation conventions

- Make small, reviewable changes and preserve existing integrations.
- Pin provider, image, and tool versions. Commit Terraform provider lock files.
- Validate inputs, addressing, duplicate IPs, VNIs, and route-policy intent.
- Keep generated configuration reproducible from structured source data.
- Make Ansible playbooks idempotent and distinguish reloads from disruptive
  topology recreation.
- Keep safe validation separate from trusted, approved deployment and destroy
  workflows. Destruction is never an automatic test-failure response.
- Update documentation and project status with every material behavior change.
- Never create billable cloud resources, alter GitHub/Buildkite settings, or
  push commits without explicit user approval.

## Validation expectations

Run the narrowest applicable checks first. Before claiming network behavior,
run the local lab on a supported Linux host with Docker Engine and Containerlab
and record which control-plane, data-plane, failure, and security tests actually
passed. Static configuration checks are not a substitute for packet-forwarding
tests.

The current safe local checks are `python3 scripts/validate_network.py`,
`python3 -m pytest -q`, and `python3 -m scripts.render_network`; install the
pinned entries from `requirements.txt` in a local virtual environment first.
The optional `make lab-deploy` target creates local containers only.
`make lab-destroy` requires `CONFIRM_LAB_DESTROY=1` and must only remove this
project's Containerlab topology.

The current development host is Windows. Do not claim Linux networking or
Containerlab tests passed unless they were run in a supported Linux environment.
Record missing tools and blocked checks in `docs/project-status.md`.
