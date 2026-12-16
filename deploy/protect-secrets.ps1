# Run as the same Windows account that will operate the application.
$ErrorActionPreference = 'Stop'
$secretProjectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$secretDirectory = Join-Path $secretProjectRoot 'runtime/secrets'
New-Item -ItemType Directory -Path $secretDirectory -Force | Out-Null
$secretIdentity = [Security.Principal.WindowsIdentity]::GetCurrent().User
$secretSystem = New-Object Security.Principal.SecurityIdentifier('S-1-5-18')
$secretAdmins = New-Object Security.Principal.SecurityIdentifier('S-1-5-32-544')
foreach ($secretPath in @((Join-Path $secretProjectRoot '.env'), $secretDirectory)) {
    if (-not (Test-Path -LiteralPath $secretPath)) { continue }
    $secretAcl = Get-Acl -LiteralPath $secretPath
    $secretAcl.SetAccessRuleProtection($true, $false)
    foreach ($secretRule in @($secretAcl.Access)) { $secretAcl.RemoveAccessRuleSpecific($secretRule) }
    foreach ($secretOwner in @($secretIdentity,$secretSystem,$secretAdmins)) {
        if (Test-Path -LiteralPath $secretPath -PathType Container) {
            $secretAccess = New-Object Security.AccessControl.FileSystemAccessRule($secretOwner, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow')
        } else {
            $secretAccess = New-Object Security.AccessControl.FileSystemAccessRule($secretOwner, 'FullControl', 'Allow')
        }
        $secretAcl.AddAccessRule($secretAccess)
    }
    Set-Acl -LiteralPath $secretPath -AclObject $secretAcl
    Write-Output ('Protected ' + $secretPath)
}
