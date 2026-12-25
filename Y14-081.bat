@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --v081
timeout /t 2 /nobreak >nul
start "" "work\v081\DM.html"
start "" "work\v081\PL.html"
start "" "work\v081\PL2.html"
echo Y14 - 0.8.1 rehearsal. Close this window to stop.
pause >nul
