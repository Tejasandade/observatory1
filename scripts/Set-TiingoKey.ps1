$ErrorActionPreference = 'Stop'
$secretDirectory = Join-Path (Split-Path $PSScriptRoot -Parent) '.secrets'
New-Item -ItemType Directory -Force -Path $secretDirectory | Out-Null
$secureToken = Read-Host 'Tiingo API token (hidden)' -AsSecureString
$secureToken | ConvertFrom-SecureString | Set-Content -LiteralPath (Join-Path $secretDirectory 'tiingo.dpapi')
Write-Output 'Saved using Windows current-user encryption. Restart the Observatory launcher.'
