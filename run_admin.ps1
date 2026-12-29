$ErrorActionPreference = "Stop"
& .\.venv\Scripts\Activate.ps1
streamlit run frontend/admin_dashboard.py --server.port 8502
