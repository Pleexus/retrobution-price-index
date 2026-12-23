# setup.ps1 - one-time environment setup for the FusionFall Inventory Explorer.
$ErrorActionPreference = "Stop"
$ProjectRoot = $PSScriptRoot

Write-Host "=== FusionFall Retrobution Inventory Explorer - setup ===" -ForegroundColor Cyan

# 1. Locate a Python 3.11+ interpreter (prefer the 'py' launcher).
$PyCmd = $null
if (Get-Command py -ErrorAction SilentlyContinue) {
    foreach ($v in "3.13", "3.12", "3.11") {
        & py -$v --version *> $null
        if ($LASTEXITCODE -eq 0) { $PyCmd = "py"; $PyVer = "-$v"; break }
    }
    if (-not $PyCmd) {
        & py -3 --version *> $null
        if ($LASTEXITCODE -eq 0) { $PyCmd = "py"; $PyVer = "-3" }
    }
}
if (-not $PyCmd -and (Get-Command python -ErrorAction SilentlyContinue)) {
    $PyCmd = "python"; $PyVer = ""
}
if (-not $PyCmd) {
    throw "Python 3.11+ not found. Install it from https://www.python.org/downloads/"
}
Write-Host "Using interpreter: $PyCmd $PyVer"

# 2. Create the virtual environment (nothing is installed globally).
if (-not (Test-Path (Join-Path $ProjectRoot ".venv\Scripts\python.exe"))) {
    Write-Host "Creating virtual environment in .venv ..."
    & $PyCmd $PyVer -m venv (Join-Path $ProjectRoot ".venv")
}
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

# 3. Install dependencies inside the venv.
Write-Host "Installing dependencies into .venv ..."
& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -r (Join-Path $ProjectRoot "requirements.txt")

Write-Host "Setup complete. Launch the app with .\run.ps1" -ForegroundColor Green