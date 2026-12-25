@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --v03
timeout /t 2 /nobreak >nul
start "" "work\v03preview\DM.html"
echo Y14 - 0.3 isolated preview. Close this window to stop.
pause >nul
