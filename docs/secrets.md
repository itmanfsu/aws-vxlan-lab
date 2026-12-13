# Secrets and private configuration

Treat all tracked files, Git history, pull-request output, Buildkite logs, and
public artifacts as public. Never commit AWS keys/tokens, Buildkite agent
tokens, GitHub tokens, SSH private keys, passwords, real account identifiers,
actual IAM role ARNs, backend bucket names, real inventories, Terraform state
or plan files, sensitive logs, or private packet captures.

## Authentication

- Prefer local AWS IAM Identity Center/SSO or another short-lived credential
  process. Do not put long-lived keys in a project `.env` file.
- For trusted CI, prefer Buildkite OIDC federation and short-lived STS sessions
  with separate plan, deploy, and destroy roles where practical.
- An AWS account number is not a secret credential, but it is environment-
  specific information. Discover it from authenticated AWS APIs when practical
  and avoid committing it or writing it into public logs.
- A Buildkite agent token is a bearer secret. Store it only in the agent's
  protected secret/configuration mechanism. Never paste it into source,
  command-line arguments captured by logs, or build annotations.
- SSH private keys remain outside the repository. Prefer Systems Manager where
  supported. If optional SSH is implemented, use public-key authentication and
  a specifically allowlisted CIDR; never expose SSH to `0.0.0.0/0`.

## Terraform and artifacts

Terraform's `sensitive` marker redacts some CLI output; it does not prevent
values from being stored in state or plans. Use an encrypted, access-controlled
backend with versioning and locking. Keep raw plans out of public logs and
artifacts; if plan handoff is implemented, use restricted encrypted storage,
verify integrity, and delete according to a documented retention policy.

Keep generated inventory, temporary private configuration, credentials, test
artifacts, and captures in ignored local paths. Inspect a file before publishing
it; a matching ignore rule does not make an already tracked file safe.

## Response to exposure

1. Stop further publication and identify the affected credential or artifact
   without copying its value into an issue or chat.
2. Revoke or rotate the credential at its issuing service immediately.
3. Remove the exposed value from current files and disable affected access.
4. Assess Git history, build logs, artifacts, caches, and forks; coordinate
   history/artifact cleanup with the repository or service administrator.
5. Re-issue least-privilege credentials and record the sanitized remediation.

Deleting a secret from the latest revision does not invalidate it or erase
historical copies.
