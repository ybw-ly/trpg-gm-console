@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --v18
timeout /t 2 /nobreak >nul
start "" "work\v18\DM.html"
start "" "work\v18\PL.html"
start "" "work\v18\PL2.html"
echo Y14 - 0.18.1 rehearsal. Close this window to stop.
pause >nul
