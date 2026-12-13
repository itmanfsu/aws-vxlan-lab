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

variable "vpc_cidr" {
  description = "CIDR block for the isolated lab VPC."
  type        = string
  default     = "10.64.0.0/16"

  validation {
    condition     = can(cidrhost(var.vpc_cidr, 0))
    error_message = "vpc_cidr must be a valid IPv4 CIDR block."
  }
}

variable "subnet_cidr" {
  description = "Public subnet CIDR inside vpc_cidr; it carries no inbound access rules."
  type        = string
  default     = "10.64.1.0/24"

  validation {
    condition     = can(cidrhost(var.subnet_cidr, 0))
    error_message = "subnet_cidr must be a valid IPv4 CIDR block."
  }
}

variable "availability_zone" {
  description = "Optional availability zone for the one lab subnet; null lets AWS select one."
  type        = string
  default     = null
}

variable "instance_type" {
  description = "EC2 instance type; t4g.large is sized for the full local Containerlab topology."
  type        = string
  default     = "t4g.large"

  validation {
    condition     = can(regex("^t[34](g)?\\.", var.instance_type))
    error_message = "instance_type must be a T3 or T4g burstable instance type."
  }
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

variable "lab_git_ref" {
  description = "Git branch, tag, or commit checked out during host bootstrap."
  type        = string
  default     = "main"

  validation {
    condition     = can(regex("^[A-Za-z0-9._/-]+$", var.lab_git_ref))
    error_message = "lab_git_ref may contain only letters, numbers, dots, underscores, slashes, and hyphens."
  }
}

variable "tags" {
  description = "Additional tags to apply to created resources."
  type        = map(string)
  default     = {}
}
