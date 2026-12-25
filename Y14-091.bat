@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --v091
timeout /t 2 /nobreak >nul
start "" "work\v091\DM.html"
start "" "work\v091\PL.html"
start "" "work\v091\PL2.html"
echo Y14 - 0.9.1 rehearsal. Close this window to stop.
pause >nul
