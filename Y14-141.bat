@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --v141
timeout /t 2 /nobreak >nul
start "" "work\v141\DM.html"
start "" "work\v141\PL.html"
start "" "work\v141\PL2.html"
echo Y14 - 0.14.1 rehearsal. Close this window to stop.
pause >nul
