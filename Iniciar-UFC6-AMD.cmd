@echo off
setlocal EnableExtensions
title UFC 6 - KytyPS5 AMD RDNA1

rem Iniciar-UFC6-AMD.cmd - friendly double-click launcher (Portuguese/English)
rem Usage / Uso:
rem   Iniciar-UFC6-AMD.cmd
rem   Iniciar-UFC6-AMD.cmd 0.7
rem   Iniciar-UFC6-AMD.cmd 0.5 "D:\Games\PPSA23566-app0"
rem   Iniciar-UFC6-AMD.cmd "D:\Games\PPSA23566-app0"
rem Extra switches such as -DryRun or -ForceClose are passed through to jogar.ps1.
rem This wrapper never closes or kills processes by itself.

set "QUALITY="
set "GAME="
set "EXTRA="

rem --- (1) Check that this is the extracted Release ZIP folder -----------------
if not exist "%~dp0kyty_emulator.exe" goto missing_runtime
if not exist "%~dp0jogar.ps1" goto missing_runtime

rem --- (2) Optional arguments: quality (0.7/0.5 or 7/5), game folder, extras --
:parse
if "%~1"=="" goto args_done
if /I "%~1"=="0.7" (
    set "QUALITY=0.7"
    shift
    goto parse
)
if /I "%~1"=="7" (
    set "QUALITY=0.7"
    shift
    goto parse
)
if /I "%~1"=="0.5" (
    set "QUALITY=0.5"
    shift
    goto parse
)
if /I "%~1"=="5" (
    set "QUALITY=0.5"
    shift
    goto parse
)
set "ARG1=%~1"
if "%ARG1:~0,1%"=="-" goto collect_extra
if "%ARG1:~0,1%"=="/" goto collect_extra
if not defined GAME (
    set "GAME=%~1"
    shift
    goto parse
)

:collect_extra
if "%~1"=="" goto args_done
set "EXTRA=%EXTRA% %1"
shift
goto collect_extra

:args_done
if defined QUALITY goto run
goto ask_quality

rem --- (2b) Simple quality choice when no 0.7/0.5 argument was given ----------
:ask_quality
echo.
echo  UFC 6 - KytyPS5 AMD RDNA1
echo  ---------------------------
echo.
echo  Escolhe a qualidade / Choose quality:
echo.
echo    [1] 0.7  Nitida, padrao / sharper, default  - about 43-52 fps in fights
echo    [2] 0.5  Mais rapida, imagem mais suave / faster, softer image
echo.
set "CHOICE="
set /p "CHOICE=Opcao / Choice [Enter = 1]: "
if "%CHOICE%"=="2" goto quality_05
if /I "%CHOICE%"=="0.5" goto quality_05
if /I "%CHOICE%"=="5" goto quality_05
set "QUALITY=0.7"
goto run
:quality_05
set "QUALITY=0.5"
goto run

rem --- (3) Invoke jogar.ps1 (never force-closes anything automatically) --------
:run
set "GAME_ARG="
if defined GAME set GAME_ARG=-Game "%GAME%"
echo.
echo  A iniciar / Starting with quality %QUALITY%
if defined GAME echo  Pasta do jogo / Game folder: %GAME%
echo  Logs: %~dp0_Logs
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0jogar.ps1" -Quality %QUALITY% %GAME_ARG% %EXTRA%
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto run_failed
exit /b 0

:run_failed
echo.
echo  [ERRO] O jogo nao arrancou (codigo %RC%).
echo  [ERROR] The game did not start (exit code %RC%).
if "%RC%"=="1" echo  Verifica a pasta do jogo (eboot.bin) e os ficheiros do ZIP da release. / Check the game folder (eboot.bin) and Release ZIP files.
if "%RC%"=="2" echo  Ja existe um kyty_emulator.exe aberto. Fecha-o primeiro. / A kyty_emulator.exe is already running. Close it first.
echo  Ajuda / Help: docs\UX-GUIDE.md e _Logs\jogar_*.log
echo.
pause
exit /b %RC%

rem --- Missing runtime / wrong folder ------------------------------------------
:missing_runtime
echo.
echo  [ERRO] Faltam ficheiros de runtime nesta pasta: kyty_emulator.exe ou jogar.ps1
echo  [ERROR] Runtime files are missing in this folder: kyty_emulator.exe or jogar.ps1
echo.
echo  Este repositorio Git so tem scripts, configs e codigo-fonte. O emulador e os restantes
echo  ficheiros de runtime estao no ZIP da release.
echo  1) Descarrega o ZIP da release em https://github.com/fernando053/kyty-ufc6-amd-rdna1/releases/latest
echo     (nao uses o botao Code / Download ZIP do GitHub, que so traz o repositorio).
echo  2) Clica com o botao direito no ZIP e escolhe Extrair Tudo / Extract All para uma pasta nova.
echo  3) Executa este Iniciar-UFC6-AMD.cmd (ou UFC6-Launcher.exe) de dentro dessa pasta extraida.
echo     Nao executes a partir de dentro do ZIP.
echo.
echo  This Git repo only has scripts, configs and source. The emulator and the rest of the
echo  runtime files are in the Release ZIP.
echo  1) Download the Release ZIP from the link above (do not use GitHub Code / Download ZIP,
echo     which only contains this repository).
echo  2) Right-click the ZIP and choose Extract All into a new folder.
echo  3) Run this Iniciar-UFC6-AMD.cmd (or UFC6-Launcher.exe) from that extracted folder.
echo     Do not run from inside the ZIP.
echo.
pause
exit /b 1
