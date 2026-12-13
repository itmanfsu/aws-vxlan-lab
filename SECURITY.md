# Security policy

This is a public educational lab. Do not use it to carry production traffic or
store sensitive workloads. AWS, Buildkite, and GitHub configuration is
environment-specific and must be independently reviewed by each operator.

## Reporting a vulnerability

Do not open a public issue containing credentials, exploit details against a
third-party system, or sensitive account information. Use GitHub's private
vulnerability reporting feature for this repository if it is enabled. Otherwise
contact the repository maintainer through a private channel before disclosure.
This project does not yet publish a response-time commitment.

## Credential exposure

If a credential is found in a commit, log, artifact, or issue, report its
location without reposting its value. Revoke or rotate it immediately, then
remove it from current files and address retained Git history/artifacts with
the affected service owner. Removing a value in a later commit does not revoke
it or erase previous copies.

## Deployment safety

Never grant untrusted pull requests AWS credentials, a Docker socket, privileged
host mounts, or private network access. Terraform plans and state are sensitive.
Use temporary credentials, least privilege, protected approval controls, and
manual review before applying or destroying infrastructure.
