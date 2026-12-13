$ErrorActionPreference = "Stop"

$windowsRepoPath = (Get-Location).Path
if ($windowsRepoPath -notmatch "^([A-Za-z]):\\") {
    throw "The Buildkite checkout must be on a drive mounted by WSL."
}

$wslDriveLetter = $Matches[1].ToLowerInvariant()
$wslRepoPath = "/mnt/$wslDriveLetter" + $windowsRepoPath.Substring(2).Replace("\", "/")
$bashCommand = 'set -euo pipefail; python3 -m venv .venv; .venv/bin/python -m pip install -r requirements.txt; .venv/bin/python scripts/validate_network.py; .venv/bin/python -m pytest -q; .venv/bin/python -m scripts.render_network'
& wsl.exe -d Ubuntu-24.04 --cd $wslRepoPath -- bash -c $bashCommand
if ($LASTEXITCODE -ne 0) {
    throw "Python validation failed inside Ubuntu-24.04 WSL with exit code $LASTEXITCODE."
}
