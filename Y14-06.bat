@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --v06
timeout /t 2 /nobreak >nul
start "" "work\v06\DM.html"
start "" "work\v06\PL.html"
start "" "work\v06\PL2.html"
echo Y14 - 0.6 rehearsal. Close this window to stop.
pause >nul
