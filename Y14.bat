@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --studio --y14
timeout /t 2 /nobreak >nul
start "" "campaigns\y14.html"
echo Close this window to stop the local Y14 studio.
pause >nul
