@echo off
title Launching Crosop Inventory Web App...
cd /d "%~dp0"

:: Ensure server is running on port 5050
netstat -ano | findstr ":5050" | findstr "LISTENING" >nul
if %errorlevel% neq 0 (
    start "" pythonw.exe src\server_runner.py
    timeout /t 2 /nobreak >nul
)

:: Open in standalone application window
if exist "C:\Program Files\Google\Chrome\Application\chrome.exe" (
    start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" --app=http://localhost:5050/
) else if exist "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" (
    start "" "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --app=http://localhost:5050/
) else (
    start http://localhost:5050/
)

exit
