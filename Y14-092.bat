@echo off
cd /d "%~dp0"
start "" /b "C:\nodejs\node.exe" server.mjs --rehearse --v092
timeout /t 2 /nobreak >nul
start "" "work\v092\DM.html"
start "" "work\v092\PL.html"
start "" "work\v092\PL2.html"
echo Y14 - 0.9.2 rehearsal. Close this window to stop.
pause >nul
