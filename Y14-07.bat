@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --v07
timeout /t 2 /nobreak >nul
start "" "work\v07\DM.html"
start "" "work\v07\PL.html"
start "" "work\v07\PL2.html"
echo Y14 - 0.7 rehearsal. Close this window to stop.
pause >nul
