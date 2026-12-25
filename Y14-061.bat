@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --v061
timeout /t 2 /nobreak >nul
start "" "work\v061\DM.html"
start "" "work\v061\PL.html"
start "" "work\v061\PL2.html"
echo Y14 - 0.6.1 rehearsal. Close this window to stop.
pause >nul
