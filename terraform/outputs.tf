output "instance_id" {
  description = "EC2 instance ID for the lab host."
  value       = aws_instance.lab_host.id
}

output "private_ip" {
  description = "Private IP address of the lab host."
  value       = aws_instance.lab_host.private_ip
}

output "public_ip" {
  description = "Public IPv4 address, if explicitly enabled."
  value       = aws_instance.lab_host.public_ip
}

output "session_manager_command" {
  description = "AWS CLI command to open a Session Manager shell."
  value       = "aws ssm start-session --target ${aws_instance.lab_host.id} --region ${var.aws_region}"
}
