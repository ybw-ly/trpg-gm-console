@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --v09
timeout /t 2 /nobreak >nul
start "" "work\v09\DM.html"
start "" "work\v09\PL.html"
start "" "work\v09\PL2.html"
echo Y14 - 0.9 rehearsal. Close this window to stop.
pause >nul
