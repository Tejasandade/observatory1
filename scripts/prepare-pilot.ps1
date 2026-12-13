param([Parameter(Mandatory=$true)][string]$OwnerEmail,[Parameter(Mandatory=$true)][string]$ClientEmail)
$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
$taskPrivate = Join-Path $taskRoot '.secrets\pilot'
New-Item -ItemType Directory -Force -Path $taskPrivate | Out-Null
# Credentials are created only AFTER inheritance is removed. Existing provider
# files are deliberately outside this directory and remain untouched.
$taskAcl = New-Object System.Security.AccessControl.DirectorySecurity
$taskAcl.SetAccessRuleProtection($true,$false)
$taskOwner = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
$taskAcl.SetOwner($taskOwner)
foreach ($taskSid in @($taskOwner, [System.Security.Principal.SecurityIdentifier]::new('S-1-5-18'), [System.Security.Principal.SecurityIdentifier]::new('S-1-5-32-544'))) {
    $taskRule = [System.Security.AccessControl.FileSystemAccessRule]::new($taskSid,'FullControl','ContainerInherit,ObjectInherit','None','Allow')
    $taskAcl.AddAccessRule($taskRule)
}
Set-Acl -LiteralPath $taskPrivate -AclObject $taskAcl
Set-Location -LiteralPath $taskRoot
python scripts\prepare_pilot.py --owner-email $OwnerEmail --client-email $ClientEmail
if ($LASTEXITCODE -ne 0) { throw 'Pilot account preparation failed.' }
