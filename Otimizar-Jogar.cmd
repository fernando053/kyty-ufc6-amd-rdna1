@echo off
setlocal EnableExtensions
title UFC 6 - Otimizar e Jogar (Optimize and Play)

rem Otimizar-Jogar.cmd - one-click Optimize & Play helper wrapper (PT/EN, ASCII)
rem Usage / Uso:
rem   Otimizar-Jogar.cmd
rem   Otimizar-Jogar.cmd 0.7
rem   Otimizar-Jogar.cmd 0.5 "D:\Games\PPSA23566-app0"
rem   Otimizar-Jogar.cmd "D:\Games\PPSA23566-app0"
rem   Otimizar-Jogar.cmd -Quality 0.7 -Game "D:\Games\PPSA23566-app0"
rem   Otimizar-Jogar.cmd -Game "D:\Games\PPSA23566-app0" -NoPrewarm
rem   Otimizar-Jogar.cmd -DryRun
rem   Otimizar-Jogar.cmd -Help
rem Extra switches (-NoPrewarm, -DryRun, ...) are forwarded to tools\optimize_play.ps1.
rem This wrapper never closes processes by itself.

set "QUALITY="
set "GAME="
set "EXTRA="
set "ARG1="
rem Save the script folder before any SHIFT: %0 (and therefore %~dp0) follows SHIFT.
set "HERE=%~dp0"

if not exist "%HERE%tools\optimize_play.ps1" goto missing_script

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
set "QVAL=%ARG1%"
if "%ARG1:~0,2%"=="0." goto bad_quality
if "%ARG1:~0,1%"=="-" goto collect_extra
if "%ARG1:~0,1%"=="/" goto collect_extra
if not defined GAME (
    set "GAME=%ARG1%"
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

:collect_extra
if "%~1"=="" goto args_done
set "EXTRA=%EXTRA% %1"
shift
goto parse

:args_done
if not defined QUALITY set "QUALITY=0.7"
if not defined GAME goto run
if "%GAME:~-1%"=="\" set "GAME=%GAME:~0,-1%"

:run
set "ARGS=-Quality %QUALITY%"
if defined GAME set "ARGS=%ARGS% -Game "%GAME%""
if defined EXTRA set "ARGS=%ARGS%%EXTRA%"
echo.
echo  UFC 6 - Otimizar ^& Jogar / Optimize ^& Play
echo  Qualidade / Quality: %QUALITY%
if defined GAME echo  Pasta do jogo / Game folder: "%GAME%"
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%HERE%tools\optimize_play.ps1" %ARGS%
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto run_failed
exit /b 0

:run_failed
echo.
echo  [ERRO] Otimizar ^& Jogar terminou com codigo %RC%. / Optimize ^& Play exited with code %RC%.
echo   1 = pasta do jogo ou ficheiros de runtime em falta / game folder or runtime files missing
echo   2 = kyty_emulator.exe ja esta aberto / already running
echo  Ajuda / Help: docs\OPTIMIZER.md e _Logs\optimize_play_*.log (ou / or Otimizar-Jogar.cmd -Help)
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
echo  UFC 6 - KytyPS5 AMD RDNA1 - Otimizar-Jogar.cmd
echo.
echo  Uso / Usage:
echo    Otimizar-Jogar.cmd
echo    Otimizar-Jogar.cmd 0.7
echo    Otimizar-Jogar.cmd 0.5 "D:\Games\PPSA23566-app0"
echo    Otimizar-Jogar.cmd "D:\Games\PPSA23566-app0"
echo    Otimizar-Jogar.cmd -Quality 0.7 -Game "D:\Games\PPSA23566-app0"
echo    Otimizar-Jogar.cmd -Game "D:\Games\PPSA23566-app0" -NoPrewarm
echo    Otimizar-Jogar.cmd -DryRun
echo    Otimizar-Jogar.cmd -Help
echo.
echo  Opcoes / Options:
echo    0.5, 5, -Quality 0.5   mais rapida, imagem mais suave / faster, softer image
echo    0.7, 7, -Quality 0.7   nitida, padrao / sharper, default
echo    0.8, 8, -Quality 0.8   experimental, escala original / experimental, original scale
echo    0.9, 9, -Quality 0.9   experimental (1728x972) / experimental
echo    1.0, -Quality 1.0      experimental, nativo 1080p / native 1080p
echo    -Game ^<pasta^>          pasta do jogo com eboot.bin / game folder with eboot.bin
echo                           ou arrasta a pasta para cima deste .cmd / or drag the folder onto this .cmd
echo    -NoPrewarm             nao pre-carregar o cache / skip cache prewarm
echo    -DryRun                mostra o plano e comandos sem arrancar / show plan and commands, do not run
echo    -Help, /?              mostra esta ajuda / show this help
echo.
echo  Mostra GPU/RAM/OS, processos com GPU, pasta do jogo, runtime e patches; faz
echo  pre-carregamento opcional do cache e arranca via jogar.ps1. Nunca fecha browsers/apps.
echo  Shows GPU/RAM/OS, GPU processes, game folder, runtime and patches; runs optional
echo  cache prewarm and launches via jogar.ps1. Never closes browsers/apps.
echo  Docs: docs\OPTIMIZER.md (PT/EN)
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

:missing_script
echo.
echo  [ERRO] tools\optimize_play.ps1 nao encontrado nesta pasta. / not found in this folder.
echo  Extrai o ZIP da release completo (ou usa a pasta do repositorio com tools\) e tenta outra vez.
echo  Extract the full Release ZIP (or use the repo folder with tools\) and try again.
echo.
pause
exit /b 1
