param([switch]$Pilot)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$secretFile = Join-Path $PSScriptRoot '.secrets\tiingo.dpapi'
if (Test-Path -LiteralPath $secretFile) {
    try {
        Import-Module (Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Security\Microsoft.PowerShell.Security.psd1') -ErrorAction Stop
        $secureToken = (Get-Content -LiteralPath $secretFile -Raw).Trim() | ConvertTo-SecureString
        $env:TIINGO_API_KEY = [System.Net.NetworkCredential]::new('', $secureToken).Password
    } catch {
        # Optional reference feed must not stop XM/Delta capture. Never log the secret.
        Write-Warning 'Tiingo credential could not be loaded. XM and Delta will start; Tiingo will be unavailable unless configured in the environment.'
    }
}
try {
    if ($Pilot) { python scripts\pilot.py } else { python -m gold_observatory serve }
} finally { Remove-Item Env:TIINGO_API_KEY -ErrorAction SilentlyContinue }
