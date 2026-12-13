#!/usr/bin/env bash
set -euo pipefail

powershell_path=""
for candidate in \
  /mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe \
  /c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe
do
  if [[ -x "$candidate" ]]; then
    powershell_path="$candidate"
    break
  fi
done

if [[ -n "$powershell_path" ]]; then
  "$powershell_path" -NoProfile -NonInteractive -ExecutionPolicy Bypass \
    -File .buildkite/scripts/terraform-check.ps1
else
  terraform -chdir=terraform fmt -check -recursive
  terraform -chdir=terraform init -backend=false -input=false -lockfile=readonly
  terraform -chdir=terraform validate
fi
