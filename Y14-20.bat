@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --v20
timeout /t 2 /nobreak >nul
start "" "work\v20\DM.html"
start "" "work\v20\PL.html"
start "" "work\v20\PL2.html"
echo Y14 - 0.20 rehearsal. Close this window to stop.
pause >nul
