$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path ".venv\Scripts\Activate.ps1")) {
    throw "Virtual environment not found. Create it and install requirements first."
}
& .\.venv\Scripts\Activate.ps1
if (-not $env:APP_ENV) {
    $env:APP_ENV = "development"
}
$listener = Get-NetTCPConnection -LocalPort 8501 -State Listen -ErrorAction SilentlyContinue
if ($listener) {
    throw "Port 8501 is already in use. The existing process was left running."
}
python -m streamlit run frontend\customer_chat.py --server.port 8501
