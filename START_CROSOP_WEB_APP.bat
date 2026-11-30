@echo off
title Starting Crosop Inventory Web Application...
cd /d "%~dp0"

:: 1. Check if server is already running on port 5050
netstat -ano | findstr ":5050" | findstr "LISTENING" >nul
if %errorlevel% neq 0 (
    echo Starting Crosop Inventory background service...
    start "" pythonw.exe src\server_runner.py
    timeout /t 2 /nobreak >nul
)

:: 2. Launch in dedicated app mode (Chrome or Edge)
if exist "C:\Program Files\Google\Chrome\Application\chrome.exe" (
    start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" --app=http://localhost:5050/
) else if exist "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" (
    start "" "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --app=http://localhost:5050/
) else (
    start http://localhost:5050/
)

exit

