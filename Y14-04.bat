@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --retest
timeout /t 2 /nobreak >nul
start "" "work\retest04\DM.html"
start "" "work\retest04\PL.html"
start "" "work\retest04\PL2.html"
echo Y14 - 0.4.1 local rehearsal. Close this window to stop.
pause >nul
