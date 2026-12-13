param([switch]$IncludeLocal)
$ErrorActionPreference = 'Stop'
$taskStatusFile = Join-Path $PSScriptRoot 'artifacts\pilot-status.json'
$taskStatus = $null
if (Test-Path -LiteralPath $taskStatusFile) {
    try {
        $taskStatus = Get-Content -LiteralPath $taskStatusFile -Raw | ConvertFrom-Json
    }
    catch {
        # A forced shutdown can leave this small runtime-status file truncated or
        # filled with null bytes. It is only a process pointer, never user data.
        # Preserve it for diagnosis and continue with the safe local-port checks.
        $taskCorruptStatus = Join-Path (Split-Path -Parent $taskStatusFile) ("pilot-status.corrupt-{0}.json" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))
        Move-Item -LiteralPath $taskStatusFile -Destination $taskCorruptStatus -Force
        Write-Warning "Ignored invalid pilot status file. Preserved it as $taskCorruptStatus."
    }
}
if ($taskStatus -and $taskStatus.tunnel_pid) {
    $taskTunnel = Get-CimInstance Win32_Process -Filter "ProcessId=$($taskStatus.tunnel_pid)" -ErrorAction SilentlyContinue
    if ($taskTunnel -and $taskTunnel.ExecutablePath -eq (Join-Path $PSScriptRoot '.tools\cloudflared.exe') -and $taskTunnel.CommandLine -like "*$PSScriptRoot\.secrets\pilot\quick-empty.yml*" -and $taskTunnel.CommandLine -like '*--url http://127.0.0.1:*') { Stop-Process -Id $taskTunnel.ProcessId -ErrorAction SilentlyContinue }
}
$taskPort = if ($taskStatus -and $taskStatus.port) { [int]$taskStatus.port } else { 8765 }
if ($taskPort -lt 1024 -or $taskPort -gt 65535) { throw 'Invalid recorded pilot port.' }
$taskListener = Get-NetTCPConnection -LocalPort $taskPort -State Listen -ErrorAction SilentlyContinue
$taskApp = $null
if ($taskStatus -and $taskStatus.app_pid) {
    $taskApp = Get-CimInstance Win32_Process -Filter "ProcessId=$($taskStatus.app_pid)" -ErrorAction SilentlyContinue
    # Windows may reuse a saved PID after reboot. Ignore a stale record; never
    # stop that unrelated process or let it prevent an otherwise clean start.
    if ($taskApp -and $taskApp.CommandLine -notlike '*-m gold_observatory serve*') { $taskApp = $null }
}
if (-not $taskApp -and $taskListener -and ($taskStatus -or $IncludeLocal)) {
    $taskApp = Get-CimInstance Win32_Process -Filter "ProcessId=$($taskListener[0].OwningProcess)"
}
if ($taskApp) {
    if ($taskApp.CommandLine -notlike '*-m gold_observatory serve*') { throw 'Port 8765 belongs to another application. It was not stopped.' }
    $taskParent = Get-CimInstance Win32_Process -Filter "ProcessId=$($taskApp.ParentProcessId)" -ErrorAction SilentlyContinue
    if ($taskParent -and $taskParent.CommandLine -notlike '*Start-Observatory.ps1*' -and $taskParent.CommandLine -notlike "*$PSScriptRoot\scripts\pilot.py*" -and $taskParent.CommandLine -notlike '*scripts\pilot.py*') { throw 'Unexpected Observatory parent; no process was stopped.' }
    Stop-Process -Id $taskApp.ProcessId -ErrorAction SilentlyContinue
    $taskChildren = Get-CimInstance Win32_Process | Where-Object { $_.ParentProcessId -eq $taskApp.ProcessId -and $_.CommandLine -like '*mt5_demo_collector.py*' }
    $taskChildren | ForEach-Object { Stop-Process -Id $_.ProcessId -ErrorAction SilentlyContinue }
    if ($taskParent -and $taskParent.CommandLine -like '*Start-Observatory.ps1*') { Stop-Process -Id $taskParent.ProcessId -ErrorAction SilentlyContinue }
}
if ($taskStatus -and $taskStatus.supervisor_pid) {
    $taskSupervisor = Get-CimInstance Win32_Process -Filter "ProcessId=$($taskStatus.supervisor_pid)" -ErrorAction SilentlyContinue
    if ($taskSupervisor -and $taskSupervisor.CommandLine -like '*scripts\pilot.py*') { Stop-Process -Id $taskSupervisor.ProcessId -ErrorAction SilentlyContinue }
    $taskStatus.state='stopped';$taskStatus.updated=[DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    $taskStatus | ConvertTo-Json | Set-Content -LiteralPath $taskStatusFile -Encoding UTF8
}
Write-Output 'Pilot stopped. MT5 and saved workspace data were retained.'
