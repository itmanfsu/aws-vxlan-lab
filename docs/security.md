# Security and GitHub settings

## Repository controls

The following are administrative settings; files in this repository do not
enable them automatically:

- Require pull requests and at least one review for the default branch.
- Require the validated status checks, dismiss stale approvals, and require
  approval of the latest push where supported.
- Restrict force-pushes and branch deletion on the default branch.
- Enable secret scanning and push protection where available for the plan.
- Enable dependency/security alerts and private vulnerability reporting.
- Review GitHub repository visibility, team access, and webhook/integration
  permissions. Do not add user-specific CODEOWNERS entries until maintainers
  choose an appropriate public ownership model.

## CI trust boundaries

The repository is public, so pull-request content is untrusted. Validation must
run in a disposable, unprivileged environment without AWS credentials,
Buildkite deployment secrets, Docker socket access, sensitive host mounts, or
private network access. Trusted deployment needs separate Buildkite controls
outside repository-controlled YAML: protected queue access, pipeline upload
permissions, reviewed commit identity, manual approval, and isolated
credentials. Disable external-fork jobs on privileged agents unless those
controls are verified.

Do not run a remote-state Terraform plan for untrusted code. Do not apply a plan
other than the exact reviewed plan tied to the approved commit. Keep plans,
inventories, and test output sanitized and access-controlled.

## Threat boundaries

- The simulated firewall is not an NGFW; same-VRF traffic may bypass it.
- The single EC2 host is a single failure domain; the fabric's device count
  does not create host or AZ redundancy.
- Containers share the host kernel. Container isolation is not a substitute for
  a strong VM boundary for hostile workloads.
- AWS budgets notify; they are not hard spending limits.
- No production secrets or private services should be exposed to this lab.

Review [secrets handling](secrets.md) before configuring any environment.
