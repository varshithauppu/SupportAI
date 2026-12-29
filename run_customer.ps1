$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
& .\.venv\Scripts\Activate.ps1
streamlit run frontend\customer_chat.py --server.port 8501
