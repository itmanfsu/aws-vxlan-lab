.DEFAULT_GOAL := help

.PHONY: help validate-network test render endpoint-image firewall-image lab-deploy lab-validate lab-status lab-destroy terraform-check aws-lab-state-init aws-lab-connect

PYTHON := $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)
AWS_TF_STATE_BUCKET ?= $(TF_STATE_BUCKET)
AWS_REGION ?= us-east-1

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
		'  Buildkite AWS actions: deploy, start, stop, destroy (AWS_LAB_ACTION)' \
		'  make aws-lab-connect   Open an SSM shell to the lab host' \
		'' \
		'AWS pipeline actions require OIDC, a remote state bucket, and approval.'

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

aws-lab-state-init:
	@test -n "$(AWS_TF_STATE_BUCKET)" || (echo 'Set TF_STATE_BUCKET to the pre-created private S3 state bucket.'; exit 1)
	terraform -chdir=terraform init -input=false -reconfigure -lockfile=readonly \
		-backend-config="bucket=$(AWS_TF_STATE_BUCKET)" \
		-backend-config="key=aws-vxlan-lab/terraform.tfstate" \
		-backend-config="region=$(AWS_REGION)" \
		-backend-config="encrypt=true" \
		-backend-config="use_lockfile=true"

aws-lab-connect: aws-lab-state-init
	aws ssm start-session --target "$$(terraform -chdir=terraform output -raw instance_id)" --region "$$(terraform -chdir=terraform output -raw aws_region)"
