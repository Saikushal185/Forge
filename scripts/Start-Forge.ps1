$ErrorActionPreference = 'Stop'
$forgeRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $forgeRoot
$forgeHome = Join-Path $env:LOCALAPPDATA 'Forge'
New-Item -ItemType Directory -Force -Path $forgeHome | Out-Null
$uri = 'http://127.0.0.1:8090'
function Test-ForgeReady {
    try {
        return ((Invoke-RestMethod "$uri/health" -TimeoutSec 3).status -eq 'ok' -and
            (Invoke-RestMethod "$uri/api/approval/openapi.json" -TimeoutSec 3).info.title -like 'Forge*')
    } catch { return $false }
}
if (-not (Test-ForgeReady)) {
    $process = Start-Process -FilePath "$forgeRoot\.venv\Scripts\python.exe" -ArgumentList '-m backend.deploy' -WorkingDirectory $forgeRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput "$forgeHome\forge-out.log" -RedirectStandardError "$forgeHome\forge-err.log"
    for ($i = 0; $i -lt 60; $i++) {
        if (Test-ForgeReady) { break }
        if ($process.HasExited) { break }
        Start-Sleep -Seconds 1
    }
    if (-not (Test-ForgeReady)) { throw "Forge did not start. Check $forgeHome\forge-err.log" }
}
Write-Output "Forge is ready at $uri"
