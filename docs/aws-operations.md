# AWS lab operations

The AWS deployment is an on-demand learning host, not a production fabric.
Terraform creates one EC2 instance and a dedicated one-subnet VPC. The host
boots Ubuntu, Docker Engine, Containerlab 0.83.0, and the repository. No AWS
resources have been created by this project. First boot also creates the
repository's pinned Python virtual environment for rendering and validation.
Buildkite can run the lab's deploy, start, stop, and destroy lifecycle from a
per-build `AWS_LAB_ACTION` variable. The one-time Buildkite OIDC role and
Terraform state bucket must be configured before those actions can run.

## Cost boundary

The AWS account must remain on the **Free plan**. The project does not inspect
your account plan, remaining credits, or billing status, and Terraform cannot
guarantee that a resource is covered. The pipeline approval is an operational
check, not a billing control. Do not upgrade to the Paid plan to continue a
deployment if credits or eligibility are insufficient.

The default `t4g.large` (2 vCPU, 8 GiB RAM) and 40-GiB encrypted gp3 disk are
selected for the full 11-node lab, not because they are guaranteed free. AWS's
current T4g trial offer is for `t4g.small` through December 31, 2026; its 2 GiB
of RAM is not the supported full-lab size. Verify your account's Free plan,
credit balance, region pricing, and current offer terms before applying:

- [AWS Free Tier and plan terms](https://aws.amazon.com/free/)
- [AWS T4g trial details](https://aws.amazon.com/ec2/instance-types/t4/)
- [EC2 pricing](https://aws.amazon.com/ec2/pricing/on-demand/)
- [VPC and public IPv4 pricing](https://aws.amazon.com/vpc/pricing/)

This design deliberately avoids NAT Gateways and paid VPC interface endpoints.
The host uses a temporary public IPv4 address for outbound HTTPS to Systems
Manager, package repositories, GitHub, and container registries. There are no
inbound security-group rules. Compute, the EBS volume, public IPv4 while
allocated, state-bucket storage/requests, and any data transfer can consume
credits or incur charges. T-family CPU credit mode is set to `standard` to
avoid surplus CPU credit charges; sustained high CPU use may therefore be
throttled.

Stopping the instance stops compute but retains the EBS volume and Terraform
resources. Destroying the deployment is the cost-off action: it removes the
instance, its delete-on-termination volume, security group, IAM role/profile,
subnet, route table, internet gateway, and VPC. The remote state bucket and
state object are managed separately and remain after destroy.

## One-time Buildkite and AWS setup

These are prerequisites, not lab deployment steps. They require AWS and
Buildkite administration and must be completed before selecting a lifecycle
action:

1. Create a private S3 bucket dedicated to this Terraform state, in the chosen
   region. Enable S3 Block Public Access, default encryption, and versioning.
   The pipeline uses the object key `aws-vxlan-lab/terraform.tfstate` and
   S3-native state locking. Do not configure this bucket as a Terraform-managed
   lab resource: it must survive `destroy` so state history/recovery remains
   available.
2. Register the Buildkite OIDC provider `https://agent.buildkite.com` in the
   AWS account with audience `sts.amazonaws.com`.
3. Create a dedicated IAM deployment role. Its trust policy must check the
   issuer/audience, the immutable Buildkite organization and pipeline IDs, and
   a `sub` restricted to this pipeline's `main` branch and only the
   `aws-lab-plan`, `aws-lab-apply`, and `aws-lab-start-stop` step keys. Buildkite
   subjects use the form
   `organization:ORG_SLUG:pipeline:PIPELINE_SLUG:ref:REF:commit:COMMIT:step:STEP_KEY`;
   a suitable subject pattern is
   `organization:ORG_SLUG:pipeline:PIPELINE_SLUG:ref:refs/heads/main:commit:*:step:aws-lab-*`.
   Do not rely on the subject pattern alone: also require the immutable
   organization and pipeline ID claims. See the [Buildkite AWS OIDC
   guide](https://buildkite.com/docs/pipelines/security/oidc/aws.md).
4. Give the role only the permissions needed for this lab: access to the
   specified state and `.tflock` objects in the bucket; the Terraform
   operations for the tagged VPC, EC2 host, security group, instance profile,
   and SSM role; narrowly scoped `iam:PassRole` for the lab host role; and the
   SSM/EC2 start-stop commands used by the pipeline. Terraform also needs
   read-only AWS discovery permissions (for example AMI and resource
   descriptions). Validate the final policy with IAM policy simulation and a
   non-production account; do not substitute `AdministratorAccess`.
5. The pipeline currently targets the existing Buildkite queue named
   `default`. Confirm that this queue is trusted for AWS lifecycle jobs and
   that its agents do not expose static AWS credentials to untrusted builds.
   The IAM OIDC trust policy must restrict role assumption to this pipeline's
   validated `main` lifecycle step keys. Protect `main`, review pipeline
   changes, and restrict who can modify pipeline settings and upload pipeline
   steps. A dedicated isolated deployment queue is preferable if `default` is
   shared with untrusted builds.
6. Configure these Buildkite pipeline environment variables: `AWS_DEPLOY_ROLE_ARN`
   (the IAM role ARN), `TF_STATE_BUCKET` (the bucket name), and `AWS_REGION`
   (the bucket and deployment region, such as `us-east-1`). Keep them in
   Buildkite settings, not repository files. Verify the pipeline points to this
   repository's `.buildkite/pipeline.yml`.

Buildkite's OIDC issuer and pipeline YAML conditions are not a substitute for
the AWS trust policy or a protected queue. Restrict access to the Buildkite
plan artifact: Terraform plans can contain sensitive values. The workflow
uploads that exact plan to the build so the approval gate and apply step use
the reviewed plan rather than silently planning again.

## Run a lifecycle action

Start a new Buildkite build for `main` and set `AWS_LAB_ACTION` to exactly one
of these values:

| `AWS_LAB_ACTION` | Pipeline behavior |
|---|---|
| `deploy` | Plans creation, waits for approval, applies the saved plan, waits for SSM/bootstrap, deploys the topology, and runs routing acceptance checks. |
| `start` | Waits for approval, starts the existing host, waits for SSM, deploys the topology, and runs acceptance checks. |
| `stop` | Waits for approval, destroys only the Containerlab topology on the host, then stops the EC2 instance. EBS, VPC, IAM, and state remain. |
| `destroy` | Plans Terraform destruction, waits for approval, then applies the saved destroy plan. The state bucket remains. |

Only validated `main` builds without a pull request can run AWS lifecycle
steps. Each action waits for successful repository tests and a manual approval;
deploy/destroy additionally show a Terraform plan before approval. The Buildkite
agent needs Bash, Python 3, Terraform, AWS CLI, and Buildkite agent OIDC support.
No long-lived AWS access keys are used by the workflow.

## Connect and test routing

After `deploy` or `start` succeeds, use the instance ID and region from the
Buildkite output. An engineer can open the AWS console's Systems Manager
**Session Manager**, or use AWS CLI v2 and the Session Manager plugin from a
workstation authenticated through IAM Identity Center/SSO. For the CLI path,
configure `TF_STATE_BUCKET` and `AWS_REGION` in the local environment, then run
`make aws-lab-connect` from Ubuntu/WSL. Do not store AWS access keys in the
repository.

The human engineer needs IAM permission to start a Session Manager shell on
this lab instance. This is separate from the instance role created by
Terraform, which lets the SSM Agent register with Systems Manager. No SSH keys,
bastion, or inbound security-group rules are needed. See [Session
Manager](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager.html).

From the Session Manager shell, inspect the running topology:

From the Session Manager shell:

```bash
cd /opt/aws-vxlan-lab
sudo make lab-deploy
sudo make lab-status
sudo make lab-validate
```

`lab-deploy` builds the pinned endpoint/firewall images, deploys the
Containerlab topology, and runs its acceptance checks. `lab-validate` checks
OSPF, EVPN/BGP, VNIs, endpoint learning, same- and cross-subnet routing,
external reachability, and DEV isolation.

For interactive troubleshooting, enter a router container and use FRR/Linux
commands, for example:

```bash
sudo docker exec -it clab-vxlan-LEAF-1 vtysh
show ip ospf neighbor
show bgp l2vpn evpn summary
show bgp l2vpn evpn route
exit
sudo docker exec clab-vxlan-LEAF-1 ip route
sudo docker exec clab-vxlan-HOST-1 ping -c 3 192.168.20.30
```

Container names and the executable checks are in `sudo make lab-status` and
`scripts/validate_lab.py`. Re-run `sudo make lab-validate` after changes.

The host's auto-assigned public IPv4 may change after a restart. Reconnect
through Session Manager; if the host is not yet connected, inspect
`/var/log/aws-vxlan-lab-bootstrap.log`. Run `sudo make lab-status` and
`sudo make lab-validate`, or redeploy with `sudo make lab-deploy` if containers
are no longer running.

Run `start` to resume compute and redeploy; run `stop` to pause compute while
retaining billable disk/network resources. Use `destroy` for full Terraform
teardown. Keep the S3 state bucket and its versioned state object; the
destroy action intentionally leaves them in place. The S3 bucket itself may
incur charges and is not removed by the lab lifecycle.
