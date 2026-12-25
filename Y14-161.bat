@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --v161
timeout /t 2 /nobreak >nul
start "" "work\v161\DM.html"
start "" "work\v161\PL.html"
start "" "work\v161\PL2.html"
echo Y14 - 0.16.1 rehearsal. Close this window to stop.
pause >nul
