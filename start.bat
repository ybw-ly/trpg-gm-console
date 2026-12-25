@echo off
cd /d "%~dp0"
"C:\nodejs\node.exe" --env-file-if-exists=.env server.mjs
pause