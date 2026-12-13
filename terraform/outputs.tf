output "instance_id" {
  description = "EC2 instance ID for the lab host."
  value       = aws_instance.lab_host.id
}

output "private_ip" {
  description = "Private IP address of the lab host."
  value       = aws_instance.lab_host.private_ip
}

output "public_ip" {
  description = "Temporary public IPv4 address used for outbound-only management and downloads while running."
  value       = aws_instance.lab_host.public_ip
}

output "aws_region" {
  description = "AWS region containing the lab."
  value       = var.aws_region
}

output "vpc_id" {
  description = "ID of the isolated lab VPC."
  value       = aws_vpc.lab.id
}

output "session_manager_command" {
  description = "AWS CLI command to open a Session Manager shell (requires AWS CLI and Session Manager plugin)."
  value       = "aws ssm start-session --target ${aws_instance.lab_host.id} --region ${var.aws_region}"
}
