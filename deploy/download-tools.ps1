$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$deployProjectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$deployTools = Join-Path $deployProjectRoot 'runtime/tools'
New-Item -ItemType Directory -Path $deployTools -Force | Out-Null
$deployHeaders = @{'User-Agent'='UAV-Weapon-Detection-Deployment'}

# Official GitHub release assets only; Caddy's ZIP is checked against its published checksum.
$deployCaddyRelease = Invoke-RestMethod -Uri 'https://api.github.com/repos/caddyserver/caddy/releases/latest' -Headers $deployHeaders
$deployZipAsset = $deployCaddyRelease.assets | Where-Object { $_.name -match '^caddy_.*_windows_amd64\.zip$' } | Select-Object -First 1
$deployHashAsset = $deployCaddyRelease.assets | Where-Object { $_.name -match '_checksums\.txt$' } | Select-Object -First 1
if (-not $deployZipAsset -or -not $deployHashAsset) { throw 'Caddy release assets not found.' }
$deployZip = Join-Path $deployTools $deployZipAsset.name
if (-not (Test-Path -LiteralPath $deployZip -PathType Leaf)) {
    Invoke-WebRequest -UseBasicParsing -Uri $deployZipAsset.browser_download_url -OutFile $deployZip -Headers $deployHeaders
}
$deployChecksumsPath = Join-Path $deployTools 'caddy-checksums.txt'
Invoke-WebRequest -UseBasicParsing -Uri $deployHashAsset.browser_download_url -OutFile $deployChecksumsPath -Headers $deployHeaders
$deployChecksums = Get-Content -LiteralPath $deployChecksumsPath -Raw
$deployChecksumLine = ($deployChecksums -split "`n") | Where-Object { $_.Trim().EndsWith($deployZipAsset.name) } | Select-Object -First 1
if (-not $deployChecksumLine) { throw 'Caddy checksum not found.' }
$deployExpectedHash = ($deployChecksumLine.Trim() -split '\s+')[0]
if ($deployExpectedHash -match '^[0-9a-fA-F]{128}$') { $deployHashAlgorithm = 'SHA512' }
elseif ($deployExpectedHash -match '^[0-9a-fA-F]{64}$') { $deployHashAlgorithm = 'SHA256' }
else { throw 'Unsupported Caddy checksum format.' }
if ((Get-FileHash -LiteralPath $deployZip -Algorithm $deployHashAlgorithm).Hash -ne $deployExpectedHash) { throw 'Caddy checksum mismatch.' }
$deployExtract = Join-Path $deployTools 'caddy-release'
Expand-Archive -LiteralPath $deployZip -DestinationPath $deployExtract -Force
Copy-Item -LiteralPath (Join-Path $deployExtract 'caddy.exe') -Destination (Join-Path $deployTools 'caddy.exe')

$deployCloudRelease = Invoke-RestMethod -Uri 'https://api.github.com/repos/cloudflare/cloudflared/releases/latest' -Headers $deployHeaders
$deployCloudAsset = $deployCloudRelease.assets | Where-Object { $_.name -eq 'cloudflared-windows-amd64.exe' } | Select-Object -First 1
if (-not $deployCloudAsset) { throw 'Cloudflared release asset not found.' }
$deployCloudPath = Join-Path $deployTools 'cloudflared.exe'
$deployCloudPartial = Join-Path $deployTools 'cloudflared.download'
for ($deployAttempt = 0; $deployAttempt -lt 3; $deployAttempt++) {
    try {
        Invoke-WebRequest -UseBasicParsing -Uri $deployCloudAsset.browser_download_url -OutFile $deployCloudPartial -Headers $deployHeaders -TimeoutSec 300
        break
    } catch {
        if ($deployAttempt -eq 2) { throw }
        Start-Sleep -Seconds 2
    }
}
if ((Get-Item -LiteralPath $deployCloudPartial).Length -ne $deployCloudAsset.size) { throw 'Cloudflared download incomplete.' }
if ($deployCloudAsset.digest -and $deployCloudAsset.digest.StartsWith('sha256:')) {
    if ((Get-FileHash -LiteralPath $deployCloudPartial -Algorithm SHA256).Hash -ne $deployCloudAsset.digest.Substring(7)) { throw 'Cloudflared checksum mismatch.' }
}
Copy-Item -LiteralPath $deployCloudPartial -Destination $deployCloudPath -Force
Write-Output ('Caddy: ' + $deployCaddyRelease.tag_name)
Write-Output ('Cloudflared: ' + $deployCloudRelease.tag_name)
Write-Output ('Tools saved in ' + $deployTools)
