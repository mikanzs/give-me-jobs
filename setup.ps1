# Windows one-time setup (PowerShell):  powershell -ExecutionPolicy Bypass -File setup.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -U pip
pip install -e ".[dev]"
python -m playwright install chromium
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
gmj init
Write-Host "`nDone. Activate with: .\.venv\Scripts\Activate.ps1   then: gmj doctor"
