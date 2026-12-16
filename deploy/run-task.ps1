param([Parameter(Mandatory=$true)][ValidateSet('backend','caddy','tunnel')][string]$Component)
$ErrorActionPreference = 'Stop'
$taskProjectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$taskLogDir = Join-Path $taskProjectRoot 'runtime/logs'
New-Item -ItemType Directory -Path $taskLogDir -Force | Out-Null
$taskScript = Join-Path $PSScriptRoot ('start-' + $Component + '.ps1')
$taskShell = Join-Path $PSHOME 'powershell.exe'
$taskProcess = Start-Process -FilePath $taskShell -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-File',('"' + $taskScript + '"')) -WorkingDirectory $taskProjectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $taskLogDir ($Component + '.log')) -RedirectStandardError (Join-Path $taskLogDir ($Component + '.error.log'))
try {
    $taskProcess.WaitForExit()
    exit $taskProcess.ExitCode
} finally {
    if (-not $taskProcess.HasExited) { Stop-Process -Id $taskProcess.Id }
}
