param([string]$TokenFile)
$ErrorActionPreference = 'Stop'
$deployProjectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
Set-Location -LiteralPath $deployProjectRoot
$deployTunnel = Join-Path $deployProjectRoot 'runtime/tools/cloudflared.exe'
if (-not (Test-Path -LiteralPath $deployTunnel -PathType Leaf)) { $deployTunnel = (Get-Command cloudflared -ErrorAction Stop).Source }
if (-not $TokenFile) { $TokenFile = Join-Path $deployProjectRoot 'runtime/secrets/tunnel-token.txt' }
if (Test-Path -LiteralPath $TokenFile -PathType Leaf) {
    # The token value never appears in shell history or process command-line arguments.
    & $deployTunnel tunnel --no-autoupdate run --token-file $TokenFile
} elseif (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'cloudflared.yml') -PathType Leaf) {
    & $deployTunnel tunnel --config (Join-Path $PSScriptRoot 'cloudflared.yml') --no-autoupdate run
} else {
    throw 'Save a remotely-managed tunnel token to runtime/secrets/tunnel-token.txt, or prepare deploy/cloudflared.yml.'
}
exit $LASTEXITCODE
