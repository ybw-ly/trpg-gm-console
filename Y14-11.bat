@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --v11
timeout /t 2 /nobreak >nul
start "" "work\v11\DM.html"
start "" "work\v11\PL.html"
start "" "work\v11\PL2.html"
echo Y14 - 0.11 rehearsal. Close this window to stop.
pause >nul
