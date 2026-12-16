$ErrorActionPreference = 'Stop'
$deployProjectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
Set-Location -LiteralPath $deployProjectRoot
$env:UAV_ENV = 'production'
& (Join-Path $deployProjectRoot '.venv/Scripts/python.exe') -u run_backend_pg.py
exit $LASTEXITCODE
