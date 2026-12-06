$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
npm --prefix frontend run dev
