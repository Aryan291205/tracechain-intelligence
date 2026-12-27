# TRACECHAIN INTELLIGENCE — One-Click Local Startup Script (Zero Docker Required)
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "1/3 Starting SAHYOG API Gateway Sandbox (HMAC HTTP Server on :8100)..." -ForegroundColor Yellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\backend'; .\.venv\Scripts\python.exe sahyog_sandbox_server.py"

Start-Sleep -Seconds 1

Write-Host "2/3 Starting TRACECHAIN INTELLIGENCE Backend (FastAPI on :8000)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\backend'; .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000"

Start-Sleep -Seconds 2

Write-Host "3/3 Starting TRACECHAIN INTELLIGENCE Frontend (Vite on :5173)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\frontend'; npm run dev"

Write-Host "`nSAHYOG Sandbox API: http://127.0.0.1:8100/docs" -ForegroundColor Yellow
Write-Host "TRACECHAIN API Docs: http://localhost:8000/docs" -ForegroundColor Green
Write-Host "TRACECHAIN UI:       http://localhost:5173" -ForegroundColor Green
