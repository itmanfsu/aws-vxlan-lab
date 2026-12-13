# Contributing

Contributions are welcome through reviewed pull requests. Start with a focused
issue or describe the problem and expected behavior in the pull request.

## Safety requirements

- Do not include secrets, real account identifiers, personal addresses, private
  inventories, Terraform state/plans, or unsanitized logs/captures.
- Do not run untrusted pull-request code on a privileged Buildkite agent.
- Do not add a deployment workflow that exposes AWS credentials or applies
  infrastructure without a separately protected approval.
- Do not publish claims of interoperability, test success, or performance
  without reproducible evidence and version details.
- Document network behavior, limitations, and disruptive changes.

## Pull requests

Use a feature branch, explain the change and its impact, and include relevant
validation output with sensitive values removed. For network changes, include
the expected control-plane routes and data-plane tests. Keep Terraform changes
formatted, retain provider lock files, and explain any IAM permissions that
require broad resource scope.

Run the checks documented in `docs/testing.md` when they are available. If a
required tool or Linux capability is unavailable, state that explicitly rather
than marking the check as passed.
