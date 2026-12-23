@echo off
setlocal EnableExtensions
title UFC 6 - KytyPS5 AMD RDNA1

rem Iniciar-UFC6-AMD.cmd - friendly double-click launcher (Portuguese/English)
rem Usage / Uso:
rem   Iniciar-UFC6-AMD.cmd
rem   Iniciar-UFC6-AMD.cmd 0.7
rem   Iniciar-UFC6-AMD.cmd 0.5 "D:\Games\PPSA23566-app0"
rem   Iniciar-UFC6-AMD.cmd 0.8|0.9|1.0  (experimental presets)
rem   Iniciar-UFC6-AMD.cmd -Quality 0.5 -Game "D:\Games\PPSA23566-app0"
rem   Iniciar-UFC6-AMD.cmd "D:\Games\PPSA23566-app0" -DryRun
rem   Iniciar-UFC6-AMD.cmd -Help
rem Extra switches such as -DryRun or -ForceClose are passed through to jogar.ps1.
rem This wrapper never closes or kills processes by itself.

set "QUALITY="
set "GAME="
set "EXTRA="
set "DRYRUN="
set "QVAL="

rem --- (1) Check that this is the extracted Release ZIP folder -----------------
if not exist "%~dp0kyty_emulator.exe" goto missing_runtime
if not exist "%~dp0jogar.ps1" goto missing_runtime

rem --- (2) Optional arguments: quality (0.7/0.5 or 7/5), game folder, extras --
:parse
if "%~1"=="" goto args_done
if /I "%~1"=="-?" goto usage
if /I "%~1"=="/?" goto usage
if /I "%~1"=="-h" goto usage
if /I "%~1"=="-help" goto usage
if /I "%~1"=="--help" goto usage
if /I "%~1"=="/help" goto usage
if /I "%~1"=="help" goto usage
if /I "%~1"=="-Quality" goto opt_quality
if /I "%~1"=="--Quality" goto opt_quality
if /I "%~1"=="/Quality" goto opt_quality
if /I "%~1"=="-Game" goto opt_game
if /I "%~1"=="--Game" goto opt_game
if /I "%~1"=="/Game" goto opt_game
if /I "%~1"=="-DryRun" goto opt_dryrun
if /I "%~1"=="--DryRun" goto opt_dryrun
if /I "%~1"=="/DryRun" goto opt_dryrun
if /I "%~1"=="0.7" goto q07
if /I "%~1"=="7" goto q07
if /I "%~1"=="0.5" goto q05
if /I "%~1"=="5" goto q05
if /I "%~1"=="0.8" goto q08
if /I "%~1"=="8" goto q08
if /I "%~1"=="0.9" goto q09
if /I "%~1"=="9" goto q09
if /I "%~1"=="1.0" goto q10
if /I "%~1"=="10" goto q10
set "ARG1=%~1"
if "%ARG1:~0,1%"=="-" goto collect_extra
if "%ARG1:~0,1%"=="/" goto collect_extra
if not defined GAME (
    set "GAME=%~1"
    shift
    goto parse
)
goto collect_extra

:q07
set "QUALITY=0.7"
shift
goto parse

:q05
set "QUALITY=0.5"
shift
goto parse

:q08
set "QUALITY=0.8"
shift
goto parse

:q09
set "QUALITY=0.9"
shift
goto parse

:q10
set "QUALITY=1.0"
shift
goto parse

:opt_quality
if "%~2"=="" goto missing_quality
set "QVAL=%~2"
if /I "%QVAL%"=="0.7" goto opt_quality_07
if /I "%QVAL%"=="7" goto opt_quality_07
if /I "%QVAL%"=="0.5" goto opt_quality_05
if /I "%QVAL%"=="5" goto opt_quality_05
if /I "%QVAL%"=="0.8" goto opt_quality_08
if /I "%QVAL%"=="8" goto opt_quality_08
if /I "%QVAL%"=="0.9" goto opt_quality_09
if /I "%QVAL%"=="9" goto opt_quality_09
if /I "%QVAL%"=="1.0" goto opt_quality_10
if /I "%QVAL%"=="10" goto opt_quality_10
goto bad_quality
:opt_quality_07
set "QUALITY=0.7"
goto opt_quality_done
:opt_quality_05
set "QUALITY=0.5"
goto opt_quality_done
:opt_quality_08
set "QUALITY=0.8"
goto opt_quality_done
:opt_quality_09
set "QUALITY=0.9"
goto opt_quality_done
:opt_quality_10
set "QUALITY=1.0"
:opt_quality_done
shift
shift
goto parse

:opt_game
if "%~2"=="" goto missing_game
set "G2=%~2"
if "%G2:~0,1%"=="-" goto missing_game
set "GAME=%G2%"
shift
shift
goto parse

:opt_dryrun
set "DRYRUN=1"
shift
goto parse

:collect_extra
if "%~1"=="" goto args_done
set "EXTRA=%EXTRA% %1"
shift
goto collect_extra

:args_done
if defined QUALITY goto run
if defined DRYRUN (
    set "QUALITY=0.7"
    goto run
)
goto ask_quality

rem --- (2b) Simple quality choice when no explicit quality argument was given ---
:ask_quality
echo.
echo  UFC 6 - KytyPS5 AMD RDNA1
echo  ---------------------------
echo.
echo  Escolhe a qualidade / Choose quality:
echo.
echo    [1] 0.7  Nitida, padrao / sharper, default  - about 59-60 fps in fights (FORCE=1)
echo    [2] 0.5  Mais rapida, imagem mais suave / faster, softer image
echo.
echo  0.8 / 0.9 / 1.0: usa -Quality 0.8, 0.9 ou 1.0 ou o launcher / use -Quality or the launcher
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
if defined GAME set "GAME_ARG=-Game "%GAME%""
set "DRYRUN_ARG="
if defined DRYRUN set "DRYRUN_ARG=-DryRun"
set "PRESET=ufc6-visual-01.004.json"
if "%QUALITY%"=="0.5" set "PRESET=ufc6-visual-01.004.performance.json"
if "%QUALITY%"=="0.8" set "PRESET=ufc6-visual-01.004.quality08.json"
if "%QUALITY%"=="0.9" set "PRESET=ufc6-visual-01.004.quality09.json"
if "%QUALITY%"=="1.0" set "PRESET=ufc6-visual-01.004.quality10.json"
echo.
echo  A iniciar / Starting with quality %QUALITY% (preset %PRESET%)
if defined GAME echo  Pasta do jogo / Game folder: "%GAME%"
echo  Logs: %~dp0_Logs
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0jogar.ps1" -Quality %QUALITY% %GAME_ARG% %DRYRUN_ARG% %EXTRA%
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto run_failed
exit /b 0

:run_failed
echo.
echo  [ERRO] O jogo nao arrancou (codigo %RC%).
echo  [ERROR] The game did not start (exit code %RC%).
if "%RC%"=="1" echo  Verifica a pasta do jogo (eboot.bin) e os ficheiros do ZIP da release (incluindo os JSON visuais). / Check the game folder (eboot.bin) and Release ZIP files (including the visual JSONs).
if "%RC%"=="2" echo  Ja existe um kyty_emulator.exe aberto. Fecha-o primeiro. / A kyty_emulator.exe is already running. Close it first.
echo  Ajuda / Help: docs\UX-GUIDE.md e _Logs\jogar_*.log (ou / Iniciar-UFC6-AMD.cmd -Help)
echo.
pause
exit /b %RC%

rem --- Help / usage ------------------------------------------------------------
:usage
call :print_usage
exit /b 0
:usage_error
call :print_usage
exit /b 1
:print_usage
echo.
echo  UFC 6 - KytyPS5 AMD RDNA1 - Iniciar-UFC6-AMD.cmd
echo.
echo  Uso / Usage:
echo    Iniciar-UFC6-AMD.cmd
echo    Iniciar-UFC6-AMD.cmd 0.7
echo    Iniciar-UFC6-AMD.cmd 0.5 "D:\Games\PPSA23566-app0"
echo    Iniciar-UFC6-AMD.cmd -Quality 0.5 -Game "D:\Games\PPSA23566-app0"
echo    Iniciar-UFC6-AMD.cmd "D:\Games\PPSA23566-app0" -DryRun
echo    Iniciar-UFC6-AMD.cmd -Game "D:\Games\PPSA23566-app0" -ForceClose
echo.
echo  Opcoes / Options:
echo    0.7, 7, -Quality 0.7   nitida, padrao / sharper, default
echo    0.5, 5, -Quality 0.5   mais rapida, imagem mais suave / faster, softer image
echo    0.8, 8, -Quality 0.8   sharp, experimental / experimental (1536x864)
echo    0.9, 9, -Quality 0.9   ultra, experimental / experimental (1728x972)
echo    1.0, -Quality 1.0      nativo 1080p, experimental / native, experimental
echo    -Game ^<pasta^>          pasta do jogo com eboot.bin / game folder with eboot.bin
echo    -DryRun                mostra caminhos e comando sem arrancar / print paths and command, do not launch
echo    -ForceClose            fecha apenas um kyty_emulator.exe antigo / close only a stale kyty_emulator.exe
echo    -Help, /?              mostra esta ajuda / show this help
echo.
echo  Sem pasta indicada, o jogar.ps1 tenta game-dir.txt, o registo do launcher e uma pasta
echo  PPSA23566-app0 ao lado do pacote. / Without a folder argument, jogar.ps1 tries game-dir.txt,
echo  the launcher registry value and a nearby PPSA23566-app0 folder.
echo.
goto :eof

:missing_quality
echo.
echo  [ERRO] Falta o valor de -Quality (0.5, 0.7, 0.8, 0.9 ou 1.0). / Missing value for -Quality (0.5, 0.7, 0.8, 0.9 or 1.0).
goto usage_error

:bad_quality
echo.
echo  [ERRO] Qualidade invalida: "%QVAL%". Usa 0.5, 0.7, 0.8, 0.9 ou 1.0. / Invalid quality: "%QVAL%". Use 0.5, 0.7, 0.8, 0.9 or 1.0.
goto usage_error

:missing_game
echo.
echo  [ERRO] Falta a pasta depois de -Game. / Missing folder after -Game.
goto usage_error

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
