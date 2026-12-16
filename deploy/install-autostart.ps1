# Opt-in: run after manual deployment succeeds. Does not run during setup or testing.
$ErrorActionPreference = 'Stop'
$taskProjectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$taskIdentity = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$taskRunner = Join-Path $PSScriptRoot 'run-task.ps1'
$taskShell = Join-Path $PSHOME 'powershell.exe'
$taskTrigger = New-ScheduledTaskTrigger -AtLogOn -User $taskIdentity
$taskPrincipal = New-ScheduledTaskPrincipal -UserId $taskIdentity -LogonType Interactive -RunLevel Limited
$taskSettings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero)
foreach ($taskComponent in @('backend','caddy','tunnel')) {
    $taskName = 'UAVWeapon-' + $taskComponent
    if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) {
        throw ('Task already exists: ' + $taskName + '. Review it in Task Scheduler before replacing it.')
    }
}
foreach ($taskComponent in @('backend','caddy','tunnel')) {
    $taskName = 'UAVWeapon-' + $taskComponent
    $taskArgs = '-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $taskRunner + '" -Component ' + $taskComponent
    $taskAction = New-ScheduledTaskAction -Execute $taskShell -Argument $taskArgs -WorkingDirectory $taskProjectRoot
    Register-ScheduledTask -TaskName $taskName -Action $taskAction -Trigger $taskTrigger -Principal $taskPrincipal -Settings $taskSettings -Description 'UAV application stack; runs in the signed-in Windows account for webcam access.' | Out-Null
    Write-Output ('Registered ' + $taskName)
}
Write-Output 'Tasks start at your next Windows login. Keep the laptop signed in and disable sleep while serving.'
