@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --v19
timeout /t 2 /nobreak >nul
start "" "work\v19\DM.html"
start "" "work\v19\PL.html"
start "" "work\v19\PL2.html"
echo Y14 - 0.19 rehearsal. Close this window to stop.
pause >nul
