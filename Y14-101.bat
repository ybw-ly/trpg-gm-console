@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --v101
timeout /t 2 /nobreak >nul
start "" "work\v101\DM.html"
start "" "work\v101\PL.html"
start "" "work\v101\PL2.html"
echo Y14 - 0.10.1 rehearsal. Close this window to stop.
pause >nul
