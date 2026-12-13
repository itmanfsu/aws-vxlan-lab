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
    -File .buildkite/scripts/validate-python.ps1
else
  python3 -m venv .venv
  .venv/bin/python -m pip install -r requirements.txt
  .venv/bin/python scripts/validate_network.py
  .venv/bin/python -m pytest -q
  .venv/bin/python -m scripts.render_network
fi
