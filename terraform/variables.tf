variable "aws_region" {
  description = "AWS region for the lab host."
  type        = string
  default     = "us-east-1"
}

variable "name" {
  description = "Name prefix used for the lab host and supporting resources."
  type        = string
  default     = "aws-vxlan-lab"

  validation {
    condition     = can(regex("^[a-z0-9-]{1,32}$", var.name))
    error_message = "name must be 1-32 lowercase letters, numbers, or hyphens."
  }
}

variable "vpc_id" {
  description = "Existing VPC ID. This module does not create VPC networking."
  type        = string

  validation {
    condition     = can(regex("^vpc-[0-9a-f]+$", var.vpc_id))
    error_message = "vpc_id must be an AWS VPC ID."
  }
}

variable "subnet_id" {
  description = "Existing subnet ID with outbound access for SSM and package/image downloads."
  type        = string

  validation {
    condition     = can(regex("^subnet-[0-9a-f]+$", var.subnet_id))
    error_message = "subnet_id must be an AWS subnet ID."
  }
}

variable "instance_type" {
  description = "EC2 instance type; t4g.large is sized for the local container lab."
  type        = string
  default     = "t4g.large"
}

variable "ami_architecture" {
  description = "Ubuntu AMI architecture; select the architecture matching instance_type."
  type        = string
  default     = "arm64"

  validation {
    condition     = contains(["arm64", "x86_64"], var.ami_architecture)
    error_message = "ami_architecture must be arm64 or x86_64."
  }
}

variable "root_volume_size" {
  description = "Encrypted root EBS volume size in GiB."
  type        = number
  default     = 40

  validation {
    condition     = var.root_volume_size >= 30 && var.root_volume_size <= 200
    error_message = "root_volume_size must be between 30 and 200 GiB."
  }
}

variable "associate_public_ip_address" {
  description = "Associate a public IPv4 address. A private subnet must provide NAT or required VPC endpoints when false."
  type        = bool
  default     = false
}

variable "tags" {
  description = "Additional tags to apply to created resources."
  type        = map(string)
  default     = {}
}
