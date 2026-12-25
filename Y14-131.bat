@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --v131
timeout /t 2 /nobreak >nul
start "" "work\v131\DM.html"
start "" "work\v131\PL.html"
start "" "work\v131\PL2.html"
echo Y14 - 0.13.1 rehearsal. Close this window to stop.
pause >nul
