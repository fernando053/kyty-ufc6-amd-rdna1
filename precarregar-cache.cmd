@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0precarregar-cache.ps1" %*
pause
