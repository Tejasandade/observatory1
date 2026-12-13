$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath '.secrets\pilot\config.json') -or -not (Test-Path -LiteralPath '.tools\cloudflared.exe')) { throw 'Run the owner-side pilot preparation first.' }
& (Join-Path $PSScriptRoot 'Stop-Pilot.ps1') -IncludeLocal
$taskArtifactDir = Join-Path $PSScriptRoot 'artifacts'
New-Item -ItemType Directory -Force -Path $taskArtifactDir | Out-Null
$taskWorker = Start-Process powershell.exe -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File',("`"" + (Join-Path $PSScriptRoot 'Start-Observatory.ps1') + "`""),'-Pilot' -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $PSScriptRoot 'artifacts\pilot-launch.stdout.log') -RedirectStandardError (Join-Path $PSScriptRoot 'artifacts\pilot-launch.stderr.log') -PassThru
Write-Output 'Protected pilot is starting in the background. Initial archive replay may take a few minutes.'
Write-Output ('Current status: ' + (Join-Path $PSScriptRoot 'artifacts\pilot-status.json'))
Write-Output ('When status is running, open: ' + (Join-Path $PSScriptRoot 'artifacts\pilot-link.html'))
Write-Output ('Launcher process: ' + $taskWorker.Id)
