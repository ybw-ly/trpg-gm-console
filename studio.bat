@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --studio
timeout /t 2 /nobreak >nul
start "" "campaigns\studio.html"
echo Close this window to stop the local studio.
pause >nul