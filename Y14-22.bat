@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --v22
timeout /t 2 /nobreak >nul
start "" "work\v22\DM.html"
start "" "work\v22\PL.html"
start "" "work\v22\PL2.html"
echo Y14 - 0.22 rehearsal. Close this window to stop.
pause >nul
