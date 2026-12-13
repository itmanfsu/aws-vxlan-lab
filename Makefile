.DEFAULT_GOAL := help

.PHONY: help validate-network test render endpoint-image firewall-image lab-deploy lab-validate lab-status lab-destroy terraform-check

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
		'' \
		'No target applies Terraform or provisions AWS resources.'

validate-network:
	python3 scripts/validate_network.py

test:
	python3 -m pytest -q

render: validate-network
	python3 -m scripts.render_network

endpoint-image:
	docker build --tag local/aws-vxlan-lab-endpoint:0.1.0 --file containerlab/images/endpoint/Dockerfile containerlab/images/endpoint

firewall-image:
	docker build --tag local/aws-vxlan-lab-firewall:0.1.0 --file containerlab/images/firewall/Dockerfile .

lab-deploy: render endpoint-image firewall-image
	docker info --format '{{.OSType}}' | grep -qx linux
	containerlab deploy --topo artifacts/network/topology.clab.yml
	$(MAKE) lab-validate

lab-validate: render
	python3 -m scripts.validate_lab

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
