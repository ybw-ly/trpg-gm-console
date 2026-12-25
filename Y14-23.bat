@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --v23
timeout /t 2 /nobreak >nul
start "" "work\v23\DM.html"
start "" "work\v23\PL.html"
start "" "work\v23\PL2.html"
echo Y14 - 0.23.1 rehearsal. Close this window to stop.
pause >nul
