$ErrorActionPreference = 'Stop'
$forgeRoot = Split-Path -Parent $PSScriptRoot
$listener = Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 8090 -State Listen -ErrorAction SilentlyContinue
if (-not $listener) { Write-Output "Forge is already stopped"; return }
$server = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
$parent = Get-CimInstance Win32_Process -Filter "ProcessId=$($server.ParentProcessId)"
$expected = (Resolve-Path -LiteralPath "$forgeRoot\.venv\Scripts\python.exe").Path
if (($server.ExecutablePath -ne $expected -and $parent.ExecutablePath -ne $expected) -or
    $server.CommandLine -notmatch '(?:deploy\.py|backend\.deploy)"?\s*$') {
    throw 'The process on 8090 does not match this Forge installation.'
}
Stop-Process -Id $server.ProcessId
Write-Output 'Stopped Forge on port 8090. PostgreSQL is still running.'
