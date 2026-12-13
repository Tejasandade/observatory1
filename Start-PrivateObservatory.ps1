param(
    [Parameter(Mandatory = $true)][string]$Origin,
    [string]$WorkspaceLabel = 'Private trader workspace',
    [ValidateRange(1024, 65535)][int]$Port = 8765
)
$ErrorActionPreference = 'Stop'
# Owner-side launcher. Account grants must already exist; private startup fails
# closed without an owner. This does not create a tunnel or change MT5 identity.
$taskSavedMode = $env:GOLD_ACCESS_MODE
$taskSavedOrigin = $env:GOLD_ACCESS_ORIGIN
$taskSavedLabel = $env:GOLD_WORKSPACE_LABEL
$taskSavedPort = $env:GOLD_PORT
try {
    $env:GOLD_ACCESS_MODE = 'private'
    $env:GOLD_ACCESS_ORIGIN = $Origin
    $env:GOLD_WORKSPACE_LABEL = $WorkspaceLabel
    $env:GOLD_PORT = [string]$Port
    & (Join-Path $PSScriptRoot 'Start-Observatory.ps1')
} finally {
    $env:GOLD_ACCESS_MODE = $taskSavedMode
    $env:GOLD_ACCESS_ORIGIN = $taskSavedOrigin
    $env:GOLD_WORKSPACE_LABEL = $taskSavedLabel
    $env:GOLD_PORT = $taskSavedPort
}
