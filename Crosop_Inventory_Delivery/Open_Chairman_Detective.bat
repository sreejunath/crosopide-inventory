@echo off
title Crosop Detective - Chairman Web App
cd /d "%~dp0"

netstat -ano | findstr ":5050" | findstr "LISTENING" >nul
if %errorlevel% neq 0 (
    echo Starting Crosop Inventory Server...
    start "" "%~dp0crosop inventory.exe"
    timeout /t 4 /nobreak >nul
)

if exist "C:\Program Files\Google\Chrome\Application\chrome.exe" (
    start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" --app=http://localhost:5050/detective
) else if exist "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" (
    start "" "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --app=http://localhost:5050/detective
) else (
    start http://localhost:5050/detective
)

exit

