@echo off
setlocal EnableExtensions
title UFC 6 - KytyPS5 AMD RDNA1 - Instalar / Helper

rem Instalar-UFC6-AMD.cmd - wrapper for Instalar-UFC6-AMD.ps1 (PT/EN)
rem Portable helper: no admin, no automatic download/execution, no game launch.
rem Usage / Uso:
rem   Instalar-UFC6-AMD.cmd
rem   Instalar-UFC6-AMD.cmd -DryRun
rem   Instalar-UFC6-AMD.cmd -CheckUpdate
rem   Instalar-UFC6-AMD.cmd -CreateShortcut
rem   Instalar-UFC6-AMD.cmd -CleanCaches
rem   Instalar-UFC6-AMD.cmd -Uninstall [-CleanCaches]
rem   Instalar-UFC6-AMD.cmd -Help

if not exist "%~dp0Instalar-UFC6-AMD.ps1" goto missing_ps1

if "%~1"=="" goto no_args
if /I "%~1"=="-?" goto help
if /I "%~1"=="/?" goto help
if /I "%~1"=="-h" goto help
if /I "%~1"=="-help" goto help
if /I "%~1"=="--help" goto help
if /I "%~1"=="/help" goto help
goto run_args

:no_args
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Instalar-UFC6-AMD.ps1"
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto failed
echo.
pause
exit /b 0

:help
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Instalar-UFC6-AMD.ps1" -Help
set "RC=%ERRORLEVEL%"
exit /b %RC%

:run_args
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Instalar-UFC6-AMD.ps1" %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto failed
exit /b 0

:failed
echo.
echo  [ERRO] O helper terminou com codigo %RC%. / [ERROR] The helper exited with code %RC%.
echo  Ajuda / Help: Instalar-UFC6-AMD.cmd -Help
echo.
pause
exit /b %RC%

:missing_ps1
echo.
echo  [ERRO] Instalar-UFC6-AMD.ps1 nao encontrado nesta pasta. / [ERROR] Instalar-UFC6-AMD.ps1 not found in this folder.
echo  Mantem os ficheiros do ZIP da release juntos. / Keep the extracted Release ZIP files together.
echo.
pause
exit /b 1
