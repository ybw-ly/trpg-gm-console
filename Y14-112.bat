@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --v112
timeout /t 2 /nobreak >nul
start "" "work\v112\DM.html"
start "" "work\v112\PL.html"
start "" "work\v112\PL2.html"
echo Y14 - 0.11.2 rehearsal. Close this window to stop.
pause >nul
