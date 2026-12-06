# One-time setup on Windows: Python virtualenv + backend deps + frontend deps.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if (-not (Test-Path ".venv")) { python -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
npm --prefix frontend install
if (-not (Test-Path "backend\.env")) { Copy-Item backend\.env.example backend\.env }
Write-Host "Setup done. Start with scripts\start.ps1"
