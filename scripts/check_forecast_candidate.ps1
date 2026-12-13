param([switch]$Download)
$ErrorActionPreference = 'Stop'
$workspaceDirectory = Split-Path -Parent $PSScriptRoot
$researchPython = Join-Path $workspaceDirectory '.tools\forecast-research\Scripts\python.exe'
Push-Location $workspaceDirectory
try {
    if ($Download) { & $researchPython 'scripts/check_forecast_candidate.py' '--download' }
    else { & $researchPython 'scripts/check_forecast_candidate.py' }
    if ($LASTEXITCODE -ne 0) { throw 'Forecast replay did not complete. Existing data and the live model are preserved.' }
} finally { Pop-Location }
