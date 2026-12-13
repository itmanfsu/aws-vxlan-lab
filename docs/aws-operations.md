# AWS lab operations

The AWS deployment is an on-demand learning host, not a production fabric.
Terraform creates one EC2 instance and a dedicated one-subnet VPC. The host
boots Ubuntu, Docker Engine, Containerlab 0.83.0, and the repository. No AWS
resources have been created by this project. First boot also creates the
repository's pinned Python virtual environment for rendering and validation.

## Cost boundary

The AWS account must remain on the **Free plan**. The project does not inspect
your account plan, remaining credits, or billing status, and Terraform cannot
guarantee that a resource is covered. The `aws-lab-up` Make target requires
explicit acknowledgement of the Free plan and eligible credit use, but that
acknowledgement is not a billing control. Do not upgrade to the Paid plan to
continue a deployment if credits or eligibility are insufficient.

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
allocated, and any data transfer can consume credits or incur charges on a
Paid plan. T-family CPU credit mode is set to `standard` to avoid surplus CPU
credit charges; sustained high CPU use may therefore be throttled.

Stopping the instance stops compute but retains the EBS volume and Terraform
resources. Destroying the deployment is the cost-off action: it removes the
instance, its delete-on-termination volume, security group, IAM role/profile,
subnet, route table, internet gateway, and VPC. Keep the local Terraform state
until destroy completes; it records exactly which resources belong to this
lab. The default local state is ignored by Git and must never be committed.

## First deployment

Install Terraform, AWS CLI v2, and the Session Manager plugin on the operator
workstation. Use AWS IAM Identity Center/SSO or another approved short-lived
credential flow; do not put access keys in the repository. Confirm that the
account is still on the Free plan and that the credits can cover a full-lab
session. Then, from Ubuntu/WSL at the repository root:

```bash
aws sso login --profile <your-profile>
export AWS_PROFILE=<your-profile>
make aws-lab-plan
```

Review the plan, region, instance type, root-volume size, public subnet route,
and security group. No AWS changes occur during planning. To create resources,
the operator must separately acknowledge the Free-plan/credit boundary:

```bash
AWS_FREE_PLAN_CONFIRMED=1 \
CONFIRM_AWS_CREDIT_USE=1 \
make aws-lab-up
```

The Terraform apply remains interactive; review its final resource summary
before confirming. The acknowledgement variables only guard the Make target.
They do not query or enforce account billing limits. Do not run `terraform
apply` directly unless the account and plan have been checked.

Once the instance appears in Systems Manager, connect and verify first-boot
installation is complete. If the marker is absent, inspect the bootstrap log:

```bash
sudo test -f /var/lib/aws-vxlan-lab-bootstrap.complete
sudo tail -n 100 /var/log/aws-vxlan-lab-bootstrap.log
```

Use the AWS console's Systems Manager **Session Manager** to connect, or from
the workstation:

```bash
make aws-lab-connect
```

The human engineer needs IAM permission to start a Session Manager shell on
this lab instance. The EC2 instance role created by Terraform is separate: it
lets the SSM Agent register with Systems Manager. The CLI route also requires
AWS CLI v2 and the Session Manager plugin. Session Manager provides a
browser-based shell without SSH keys, a bastion, or open inbound ports. See
[Session Manager](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager.html).

## Deploy and test routing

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

## Stop, restart, and destroy

To pause compute but retain the disk and VPC:

```bash
make aws-lab-stop
make aws-lab-start
```

The auto-assigned public IPv4 may change after a restart. Reconnect through
Session Manager; if the host reports not connected yet, check bootstrap logs
with `sudo tail -n 100 /var/log/aws-vxlan-lab-bootstrap.log`. Check
`sudo make lab-status`; run `sudo make lab-validate`, or redeploy with
`sudo make lab-deploy` if the lab containers are no longer running.

To remove all Terraform-managed lab resources and avoid ongoing storage costs:

```bash
CONFIRM_AWS_LAB_DESTROY=1 make aws-lab-destroy
```

Terraform destroy is interactive. Review that it targets only this lab before
confirming. Never delete or lose `terraform/terraform.tfstate` before cleanup.
No AWS provision, start, stop, or destroy operation is run by CI.
