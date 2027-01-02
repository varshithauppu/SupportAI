$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$createdVenv = $false
if (-not (Test-Path ".venv")) {
    python -m venv .venv
    if (-not $?) {
        throw "Could not create the virtual environment."
    }
    $createdVenv = $true
}
& .\.venv\Scripts\Activate.ps1
if ($createdVenv) {
    python -m pip install -r requirements.txt
    if (-not $?) {
        throw "Dependency installation failed."
    }
} elseif (-not (Test-Path ".venv\Scripts\uvicorn.exe")) {
    throw "FastAPI dependencies are missing. Install them with: python -m pip install -r requirements.txt"
}
$listener = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if ($listener) {
    throw "Port 8000 is already in use. The existing process was left running."
}
if (-not $env:APP_ENV) {
    $env:APP_ENV = "development"
}
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
