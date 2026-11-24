# Launch Dashboard Doctor (Streamlit app) — 100% offline.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\run_app.ps1
# Or from an activated venv:  scripts\run_app.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path "$root\.venv\Scripts\streamlit.exe")) {
    Write-Host "Creating virtual environment and installing requirements..."
    python -m venv .venv
    & "$root\.venv\Scripts\python.exe" -m pip install -r requirements.txt
}

Write-Host "Starting Dashboard Doctor on http://localhost:8501 (Ctrl+C to stop)..."
& "$root\.venv\Scripts\streamlit.exe" run app/main.py --server.port 8501 --server.address localhost
