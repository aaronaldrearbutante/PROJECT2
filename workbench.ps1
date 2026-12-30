# workbench.ps1 - one entry point for the backend, the command client and the tests.
#
#   powershell -ExecutionPolicy Bypass -File .\workbench.ps1 setup
#
# setup | start [-Lan] | stop | status | password | provision [--broker-auto] | command <...> | test | smoke
# No administrator rights are needed. Firewall, Wi-Fi and Windows services are never changed.
param(
    [Parameter(Position = 0)]
    [ValidateSet('setup', 'start', 'stop', 'status', 'password', 'provision', 'command', 'test', 'smoke', 'help')]
    [string]$Action = 'help',
    [switch]$Lan,
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$Rest = @()
)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$py = Join-Path $root '.venv\Scripts\python.exe'
Push-Location $root
try {
    if ($Action -eq 'help') {
        Get-Content $PSCommandPath -TotalCount 7 | ForEach-Object { $_ -replace '^# ?', '' }
        exit 0
    }
    if (-not (Test-Path $py)) {
        if ($Action -ne 'setup') { Write-Host 'Run setup first: .\workbench.ps1 setup'; exit 2 }
        $base = Join-Path $env:USERPROFILE '.platformio\penv\Scripts\python.exe'
        if (-not (Test-Path $base)) { Write-Host 'PlatformIO is required: its Python creates the project environment.'; exit 2 }
        & $base -m venv .venv
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    $env:PYTHONPATH = Join-Path $root 'backend'
    switch ($Action) {
        'setup' {
            & $py -m pip install --quiet --disable-pip-version-check -r backend\requirements.txt
            if ($LASTEXITCODE -eq 0) { & $py -m wm.manage setup }
        }
        'start' {
            if ($Lan) { & $py -m wm.manage start --lan @Rest } else { & $py -m wm.manage start @Rest }
        }
        'command' { & $py -m wm.control @Rest }
        'test' { & $py tools\run_checks.py @Rest }
        'smoke' { & $py tests\integration\run_e2e.py @Rest }
        default { & $py -m wm.manage $Action @Rest }
    }
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
