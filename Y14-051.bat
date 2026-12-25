@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --v051
timeout /t 2 /nobreak >nul
start "" "work\v051\DM.html"
start "" "work\v051\PL.html"
start "" "work\v051\PL2.html"
echo Y14 - 0.5.1 rehearsal. Close this window to stop.
pause >nul
