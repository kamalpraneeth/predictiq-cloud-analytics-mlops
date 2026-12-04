# PredictIQ Local Windows Startup Script
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

Write-Host "Initializing PredictIQ database & demo data..."
Set-Location $Root
& "$Root\.venv\Scripts\python.exe" scripts\init_db.py
& "$Root\.venv\Scripts\python.exe" scripts\seed_demo_data.py

Write-Host "Starting FastAPI backend on http://127.0.0.1:8000 ..."
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$Root\backend'; & '$Root\.venv\Scripts\python.exe' -m uvicorn app.main:app --host 127.0.0.1 --port 8000"

Write-Host "Starting Vite frontend on http://127.0.0.1:5173 ..."
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$Root\frontend'; npm run dev"
