@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --v21
timeout /t 2 /nobreak >nul
start "" "work\v21\DM.html"
start "" "work\v21\PL.html"
start "" "work\v21\PL2.html"
echo Y14 - 0.21 rehearsal. Close this window to stop.
pause >nul
