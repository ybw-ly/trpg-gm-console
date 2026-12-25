@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --v071
timeout /t 2 /nobreak >nul
start "" "work\v071\DM.html"
start "" "work\v071\PL.html"
start "" "work\v071\PL2.html"
echo Y14 - 0.7.1 rehearsal. Close this window to stop.
pause >nul
