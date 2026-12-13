$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
$taskTools = Join-Path $taskRoot '.tools'
New-Item -ItemType Directory -Force -Path $taskTools | Out-Null
$taskRelease = Invoke-RestMethod -Uri 'https://api.github.com/repos/cloudflare/cloudflared/releases/latest' -Headers @{ 'User-Agent' = 'Observatory-pilot-setup' }
$taskAsset = $taskRelease.assets | Where-Object { $_.name -eq 'cloudflared-windows-amd64.exe' }
if (-not $taskAsset -or $taskAsset.digest -notmatch '^sha256:[a-f0-9]{64}$') { throw 'Official release has no verifiable SHA256 digest; download stopped.' }
$taskDownload = Join-Path $taskTools 'cloudflared.download'
Invoke-WebRequest -Uri $taskAsset.browser_download_url -OutFile $taskDownload -UseBasicParsing
$taskHash = (Get-FileHash -LiteralPath $taskDownload -Algorithm SHA256).Hash.ToLowerInvariant()
if ('sha256:' + $taskHash -ne $taskAsset.digest) { throw 'Cloudflared checksum mismatch; executable was not installed.' }
$taskBinary = Join-Path $taskTools 'cloudflared.exe'
Move-Item -LiteralPath $taskDownload -Destination $taskBinary -Force
@{ version = $taskRelease.tag_name; sha256 = $taskHash; source = $taskAsset.browser_download_url } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $taskTools 'cloudflared-release.json') -Encoding UTF8
& $taskBinary --version
$taskHelp = & $taskBinary tunnel --help
Write-Output ('Email gate supported: ' + [bool]($taskHelp -match 'allowed-mail'))
