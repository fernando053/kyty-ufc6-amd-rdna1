@echo off
setlocal
start "" /min powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0jogar.ps1" %*
endlocal
