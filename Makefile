.DEFAULT_GOAL := help

.PHONY: help validate-network test render endpoint-image firewall-image lab-deploy lab-validate lab-status lab-destroy terraform-check aws-lab-plan aws-lab-up aws-lab-connect aws-lab-stop aws-lab-start aws-lab-destroy

PYTHON := $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)

help:
	@printf '%s\n' \
		'Safe local targets:' \
		'  make validate-network  Validate network addresses, VLANs, and VNIs' \
		'  make test              Run the network-data unit tests' \
		'  make render            Render local Containerlab/FRR configurations' \
		'  make endpoint-image    Build the pinned local endpoint image' \
		'  make firewall-image    Build the pinned local firewall image' \
		'  make lab-deploy        Deploy and validate the local Containerlab topology' \
		'  make lab-validate      Check control plane and network reachability' \
		'  make lab-status        Show local Containerlab node status' \
		'  make lab-destroy CONFIRM_LAB_DESTROY=1' \
		'                         Remove only this local Containerlab topology' \
		'  make terraform-check   Format and validate Terraform without a backend' \
		'  make aws-lab-plan      Review the isolated AWS lab plan (no changes)' \
		'  make aws-lab-up AWS_FREE_PLAN_CONFIRMED=1 CONFIRM_AWS_CREDIT_USE=1' \
		'                         Create AWS resources after reviewing the plan' \
		'  make aws-lab-connect   Open an SSM shell to the lab host' \
		'  make aws-lab-stop      Stop the host; its EBS disk remains billable' \
		'  make aws-lab-start     Start the stopped host' \
		'  make aws-lab-destroy CONFIRM_AWS_LAB_DESTROY=1' \
		'                         Destroy Terraform-managed AWS lab resources' \
		'' \
		'AWS targets require AWS credentials; no target runs automatically.'

validate-network:
	$(PYTHON) scripts/validate_network.py

test:
	$(PYTHON) -m pytest -q

render: validate-network
	$(PYTHON) -m scripts.render_network

endpoint-image:
	docker build --tag local/aws-vxlan-lab-endpoint:0.1.0 --file containerlab/images/endpoint/Dockerfile containerlab/images/endpoint

firewall-image:
	docker build --tag local/aws-vxlan-lab-firewall:0.1.0 --file containerlab/images/firewall/Dockerfile .

lab-deploy: render endpoint-image firewall-image
	docker info --format '{{.OSType}}' | grep -qx linux
	containerlab deploy --topo artifacts/network/topology.clab.yml
	$(MAKE) lab-validate

lab-validate: render
	$(PYTHON) -m scripts.validate_lab

lab-status: render
	containerlab inspect --topo artifacts/network/topology.clab.yml

lab-destroy:
	@test "$(CONFIRM_LAB_DESTROY)" = "1" || (echo 'Set CONFIRM_LAB_DESTROY=1 to remove this lab.'; exit 1)
	$(MAKE) render
	containerlab destroy --topo artifacts/network/topology.clab.yml

terraform-check:
	terraform -chdir=terraform fmt -check -recursive
	terraform -chdir=terraform init -backend=false -input=false -lockfile=readonly
	terraform -chdir=terraform validate

aws-lab-plan:
	terraform -chdir=terraform init -input=false -lockfile=readonly
	terraform -chdir=terraform plan -input=false

aws-lab-up:
	@test "$(AWS_FREE_PLAN_CONFIRMED)" = "1" || (echo 'Confirm the account remains on AWS Free Plan with AWS_FREE_PLAN_CONFIRMED=1.'; exit 1)
	@test "$(CONFIRM_AWS_CREDIT_USE)" = "1" || (echo 'Confirm eligible free credits may be consumed with CONFIRM_AWS_CREDIT_USE=1.'; exit 1)
	terraform -chdir=terraform apply -input=false

aws-lab-connect:
	aws ssm start-session --target "$$(terraform -chdir=terraform output -raw instance_id)" --region "$$(terraform -chdir=terraform output -raw aws_region)"

aws-lab-stop:
	aws ec2 stop-instances --instance-ids "$$(terraform -chdir=terraform output -raw instance_id)" --region "$$(terraform -chdir=terraform output -raw aws_region)"
	aws ec2 wait instance-stopped --instance-ids "$$(terraform -chdir=terraform output -raw instance_id)" --region "$$(terraform -chdir=terraform output -raw aws_region)"

aws-lab-start:
	aws ec2 start-instances --instance-ids "$$(terraform -chdir=terraform output -raw instance_id)" --region "$$(terraform -chdir=terraform output -raw aws_region)"
	aws ec2 wait instance-running --instance-ids "$$(terraform -chdir=terraform output -raw instance_id)" --region "$$(terraform -chdir=terraform output -raw aws_region)"

aws-lab-destroy:
	@test "$(CONFIRM_AWS_LAB_DESTROY)" = "1" || (echo 'Set CONFIRM_AWS_LAB_DESTROY=1 to destroy only the AWS lab tracked in this Terraform state.'; exit 1)
	terraform -chdir=terraform destroy -input=false
