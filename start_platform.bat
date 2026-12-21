@echo off
chcp 65001 >nul
title Trustworthy Enterprise RAG Platform
cd /d "%~dp0"

echo ============================================================
echo   Trustworthy Enterprise AI Knowledge Intelligence Platform
echo ============================================================
echo.
echo [1/2] Dang khoi dong FastAPI server tai http://127.0.0.1:8000 ...
echo [2/2] Trinh duyet se tu dong mo sau vai giay.
echo       (De tat server, hay dong cua so nay hoac nhan Ctrl+C)
echo.

start "" cmd /c "timeout /t 3 /nobreak >nul & start http://127.0.0.1:8000"
python -m uvicorn main:app --host 127.0.0.1 --port 8000
pause
