@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --v12
timeout /t 2 /nobreak >nul
start "" "work\v12\DM.html"
start "" "work\v12\PL.html"
start "" "work\v12\PL2.html"
echo Y14 - 0.12 rehearsal. Close this window to stop.
pause >nul
