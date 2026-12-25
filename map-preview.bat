@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --local-show --map
timeout /t 2 /nobreak >nul
start "" "work\DM.html"
start "" "work\PL.html"
echo Local demo. Close this window to stop.
pause >nul