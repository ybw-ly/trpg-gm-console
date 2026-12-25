@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --v08
timeout /t 2 /nobreak >nul
start "" "work\v08\DM.html"
start "" "work\v08\PL.html"
start "" "work\v08\PL2.html"
echo Y14 - 0.8 rehearsal. Close this window to stop.
pause >nul
