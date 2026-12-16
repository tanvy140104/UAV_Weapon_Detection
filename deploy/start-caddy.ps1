$ErrorActionPreference = 'Stop'
$deployProjectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
Set-Location -LiteralPath $deployProjectRoot
$deployCaddy = Join-Path $deployProjectRoot 'runtime/tools/caddy.exe'
if (-not (Test-Path -LiteralPath $deployCaddy -PathType Leaf)) { $deployCaddy = (Get-Command caddy -ErrorAction Stop).Source }
& $deployCaddy validate --config (Join-Path $PSScriptRoot 'Caddyfile') --adapter caddyfile
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $deployCaddy run --config (Join-Path $PSScriptRoot 'Caddyfile') --adapter caddyfile
exit $LASTEXITCODE
