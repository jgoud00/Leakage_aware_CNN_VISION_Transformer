param([int]$Port = 8000, [switch]$Https)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    Write-Host 'Create the environment first: python -m venv .venv'
    Write-Host 'Then install: .\.venv\Scripts\python.exe -m pip install -r requirements.txt'
    exit 1
}
if ($Https) {
    $cert = Join-Path $PSScriptRoot 'data\devcert.pem'
    $key = Join-Path $PSScriptRoot 'data\devkey.pem'
    if (-not (Test-Path -LiteralPath $cert)) { & $python -m backend.cert | Out-Null }
    $env:NEUROVISION_HTTPS = '1'
    Write-Host "NeuroVision AI: https://127.0.0.1:$Port (self-signed certificate; the browser will warn)"
    & $python -m uvicorn backend.app:app --host 127.0.0.1 --port $Port --ssl-certfile $cert --ssl-keyfile $key
    exit $LASTEXITCODE
}
Write-Host "NeuroVision AI: http://127.0.0.1:$Port"
& $python -m uvicorn backend.app:app --host 127.0.0.1 --port $Port
