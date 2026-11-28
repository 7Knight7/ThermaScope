# Build the UI (if needed) and serve ThermaScope as ONE process: API + UI on the same port.
#
#   powershell -ExecutionPolicy Bypass -File scripts\start_production.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\start_production.ps1 -Port 8020 -Rebuild
#   powershell -ExecutionPolicy Bypass -File scripts\start_production.ps1 -BindHost 0.0.0.0   # expose on the LAN
param(
    [int]$Port = 8000,
    [string]$BindHost = "127.0.0.1",
    [switch]$Rebuild
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root

if ($Rebuild -or -not (Test-Path "frontend\dist\index.html")) {
    Write-Host "Building frontend..."
    Push-Location frontend
    if (-not (Test-Path "node_modules")) { npm ci; if ($LASTEXITCODE) { throw "npm ci failed" } }
    npm run build; if ($LASTEXITCODE) { throw "frontend build failed" }
    Pop-Location
}

$busy = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($busy) { throw "Port $Port is already in use (pid $($busy[0].OwningProcess)). Pass -Port <free port>." }

$env:THERMASCOPE_HOST = $BindHost
$env:THERMASCOPE_PORT = "$Port"
Write-Host "ThermaScope on http://${BindHost}:$Port/  (Ctrl+C to stop)"
py -m backend
