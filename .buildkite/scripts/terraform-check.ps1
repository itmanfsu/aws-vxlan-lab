$ErrorActionPreference = "Stop"

function Invoke-CheckedCommand {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Executable,
        [Parameter(Mandatory = $true)]
        [string[]]$Arguments
    )

    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Executable exited with code $LASTEXITCODE."
    }
}

Invoke-CheckedCommand -Executable "terraform" -Arguments @("-chdir=terraform", "fmt", "-check", "-recursive")
Invoke-CheckedCommand -Executable "terraform" -Arguments @("-chdir=terraform", "init", "-backend=false", "-input=false", "-lockfile=readonly")
Invoke-CheckedCommand -Executable "terraform" -Arguments @("-chdir=terraform", "validate")
