param([switch]$Apply, [switch]$TestsOnly, [switch]$BackupsOnly, [int]$KeepFullBackups=2, [int]$KeepSourceBackups=3, [int]$TestAgeDays=2)
$ErrorActionPreference = 'Stop'
if ($TestsOnly -and $BackupsOnly) { throw 'Choose only one cleanup scope.' }
if ($KeepFullBackups -lt 1 -or $KeepSourceBackups -lt 1 -or $TestAgeDays -lt 1) { throw 'Retention must preserve backups and recent tests.' }
$taskRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path.TrimEnd('\')
$taskArtifactRoot = Join-Path $taskRoot 'artifacts'
$taskBackupRoot = Join-Path $taskRoot 'backups'
$taskPrivateRoot = Join-Path $taskRoot '.secrets\pilot'
$taskProcesses = @(Get-CimInstance Win32_Process)
$taskCutoff = (Get-Date).AddDays(-$TestAgeDays)
$taskPlan = [System.Collections.Generic.List[object]]::new()

function Get-SafeTreeSize([string]$taskPath, [string]$taskAllowedRoot) {
    $taskResolved = (Resolve-Path -LiteralPath $taskPath).Path.TrimEnd('\')
    if (-not $taskResolved.StartsWith($taskAllowedRoot.TrimEnd('\')+'\', [StringComparison]::OrdinalIgnoreCase)) { throw 'Cleanup target escaped its allowed directory.' }
    $taskItems = @((Get-Item -LiteralPath $taskResolved -Force)) + @(Get-ChildItem -LiteralPath $taskResolved -Recurse -Force)
    if ($taskItems | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }) { throw 'Cleanup refuses links or junctions.' }
    return [long](($taskItems | Where-Object { -not $_.PSIsContainer } | Measure-Object -Property Length -Sum).Sum)
}

function Add-Candidate($taskItem, [string]$taskKind, [string]$taskAllowedRoot) {
    $taskPath = $taskItem.FullName
    if ($taskProcesses | Where-Object { $_.CommandLine -and ($_.CommandLine.IndexOf($taskPath,[StringComparison]::OrdinalIgnoreCase) -ge 0 -or $_.CommandLine.IndexOf($taskPath.Replace('\','/'),[StringComparison]::OrdinalIgnoreCase) -ge 0) }) { return }
    $taskBytes = Get-SafeTreeSize $taskPath $taskAllowedRoot
    $taskPlan.Add([pscustomobject]@{path=$taskPath; kind=$taskKind; bytes=$taskBytes; allowed_root=$taskAllowedRoot})
}

function Test-Backup($taskBackup) {
    $taskProofPath = Join-Path $taskBackup.FullName 'VERIFIED.json'
    if (Test-Path -LiteralPath $taskProofPath) {
        $taskProof = Get-Content -LiteralPath $taskProofPath -Raw | ConvertFrom-Json
        if (-not $taskProof.verified) { throw 'Backup completion marker is not verified.' }
        if ((Test-Path -LiteralPath (Join-Path $taskBackup.FullName 'journals.zip')) -and ($taskProof.source_only -or 'observatory.sqlite3' -notin $taskProof.databases)) { throw 'Backup lacks the main recovery journal.' }
    }
    $taskManifestPath = Join-Path $taskBackup.FullName 'SHA256.json'
    if (-not (Test-Path -LiteralPath $taskManifestPath)) { throw 'Retained backup has no verification manifest.' }
    $taskManifest = Get-Content -LiteralPath $taskManifestPath -Raw | ConvertFrom-Json
    foreach ($taskProperty in $taskManifest.PSObject.Properties) {
        if ([IO.Path]::GetFileName($taskProperty.Name) -ne $taskProperty.Name -or $taskProperty.Name -in @('.','..')) { throw 'Unsafe backup manifest.' }
        $taskFile = Join-Path $taskBackup.FullName $taskProperty.Name
        # Legacy SQLite backup manifests included transient read-connection
        # WAL/SHM sidecars. The independently backed-up .sqlite3 is authoritative.
        if ($taskProperty.Name -match '\.sqlite3-(?:wal|shm)$') { continue }
        $taskStream = [IO.File]::OpenRead($taskFile)
        $taskDigest = [Security.Cryptography.SHA256]::Create()
        try { $taskHash = [BitConverter]::ToString($taskDigest.ComputeHash($taskStream)).Replace('-','').ToLowerInvariant() }
        finally { $taskStream.Dispose(); $taskDigest.Dispose() }
        if ($taskHash -ne $taskProperty.Value) { throw 'Retained backup checksum mismatch.' }
    }
}

$taskBackups = @(Get-ChildItem -LiteralPath $taskBackupRoot -Directory | Where-Object { $_.Name -match '^observatory-\d{8}T\d{6}(?:\d{6})?Z$' } | Sort-Object Name -Descending)
$taskFull = @($taskBackups | Where-Object { (Test-Path -LiteralPath (Join-Path $_.FullName 'observatory.sqlite3')) -or ((Test-Path -LiteralPath (Join-Path $_.FullName 'journals.zip')) -and (Test-Path -LiteralPath (Join-Path $_.FullName 'VERIFIED.json'))) })
$taskSource = @($taskBackups | Where-Object { $_ -notin $taskFull -and (Test-Path -LiteralPath (Join-Path $_.FullName 'source.zip')) -and -not (Test-Path -LiteralPath (Join-Path $_.FullName 'journals.zip')) -and -not (Get-ChildItem -LiteralPath $_.FullName -Filter '*.sqlite3' -File) })
$taskKeep = @($taskFull | Select-Object -First $KeepFullBackups) + @($taskSource | Select-Object -First $KeepSourceBackups)
if (-not $TestsOnly -and -not $taskFull.Count) { throw 'No full recovery backup exists; no cleanup performed.' }
if (-not $TestsOnly) { foreach ($taskBackup in $taskKeep) { Test-Backup $taskBackup } }
foreach ($taskBackup in $(if (-not $TestsOnly) { $taskFull + $taskSource })) {
    if ($taskBackup -notin $taskKeep) { Add-Candidate $taskBackup 'redundant-backup' $taskBackupRoot }
}
# Baselines, active runtime directories, credentials, live databases,
# screenshots and loose files are deliberately outside the candidate list.
foreach ($taskItem in $(if (-not $BackupsOnly) { Get-ChildItem -LiteralPath $taskPrivateRoot -Directory })) {
    if ($taskItem.Name -match '^(?:browser|chart|public|upgrade)-qa-\d+$' -and $taskItem.LastWriteTime -lt $taskCutoff) { Add-Candidate $taskItem 'old-browser-test-profile' $taskPrivateRoot }
}
foreach ($taskItem in $(if (-not $BackupsOnly) { Get-ChildItem -LiteralPath $taskArtifactRoot -Directory })) {
    if ($taskItem.Name -match '^(?:chrome-xm-.+-qa(?:-\d+)?|private-access-qa-\d+|research-qa-\d+|pytest-.+|(?:final|live|v\d+)-verification|(?:replay(?:-access|-api)?-regression|test-replay-flow)-v\d+|volume-browser-profile|volume-test-temp(?:-\d+)?)$' -and $taskItem.LastWriteTime -lt $taskCutoff) { Add-Candidate $taskItem 'old-test-artifact' $taskArtifactRoot }
}
$taskStamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$taskReport = Join-Path $taskArtifactRoot ("storage-cleanup-"+$taskStamp+".json")
$taskResult = [ordered]@{created=(Get-Date).ToString('o'); applied=[bool]$Apply; retained_backups=@($taskKeep.FullName); candidates=@($taskPlan.ToArray()); removed=@(); skipped=@()}
$taskResult | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $taskReport -Encoding UTF8
if ($Apply) {
    foreach ($taskCandidate in $taskPlan) {
        try {
            $null = Get-SafeTreeSize $taskCandidate.path $taskCandidate.allowed_root
            $taskCurrent = @(Get-CimInstance Win32_Process)
            if ($taskCurrent | Where-Object { $_.CommandLine -and ($_.CommandLine.IndexOf($taskCandidate.path,[StringComparison]::OrdinalIgnoreCase) -ge 0 -or $_.CommandLine.IndexOf($taskCandidate.path.Replace('\','/'),[StringComparison]::OrdinalIgnoreCase) -ge 0) }) { throw 'Target is now in use.' }
            Remove-Item -LiteralPath $taskCandidate.path -Recurse -Force
            $taskResult.removed += $taskCandidate
        } catch { $taskResult.skipped += [pscustomobject]@{path=$taskCandidate.path; reason=$_.Exception.Message} }
        $taskResult | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $taskReport -Encoding UTF8
    }
}
[pscustomobject]@{report=$taskReport; applied=[bool]$Apply; candidates=$taskPlan.Count; planned_bytes=($taskPlan | Measure-Object bytes -Sum).Sum; removed_bytes=($taskResult.removed | Measure-Object bytes -Sum).Sum; skipped=$taskResult.skipped.Count} | ConvertTo-Json
