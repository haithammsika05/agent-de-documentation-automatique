$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$env:PYTHONIOENCODING = "utf-8"
& .\.venv\Scripts\python.exe -m pytest @args
npm --prefix frontend run build
