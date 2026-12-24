@echo off
setlocal EnableExtensions
title Instalador - Logi Bateria
rem Guarda a pasta deste .bat antes de qualquer "cd": se o .bat for chamado por
rem caminho relativo (ex.: "..\instalar.bat" pelo atualizar.bat), %~dp0 muda
rem depois do "cd" e apontaria para a pasta errada.
set "ROOT=%~dp0"
cd /d "%ROOT%"

rem Instalador do Logi Bateria.
rem   Dois cliques: abre o assistente grafico.
rem   instalar.bat --console: modo console, sem janela grafica (usado tambem
rem   pelo atualizar.bat e por scripts).
rem Argumentos extras (--yes, --destino <pasta>, --no-launch, --sem-atalho,
rem --sem-autostart, --sem-deps, --no-pause) sao repassados ao instalador.
rem
rem O instalador procura o instalar.ps1 primeiro nesta pasta e, se nao estiver
rem aqui, na subpasta "arquivos" (layout usado no pacote e na pasta do projeto).

set "PS=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not exist "%PS%" set "PS=powershell.exe"

set "BASE=%ROOT%"
if not exist "%BASE%instalar.ps1" set "BASE=%ROOT%arquivos\"
if exist "%BASE%instalar.ps1" cd /d "%BASE%"

if not exist "%BASE%instalar.ps1" goto semPS1
if not exist "%BASE%instalar_core.ps1" goto semCore

set "CONSOLE=0"
set "NOPAUSE=0"
if defined LOGI_NO_PAUSE set "NOPAUSE=1"
if not "%~1"=="" for %%a in (%*) do (
    if /i "%%~a"=="--console" set "CONSOLE=1"
    if /i "%%~a"=="-console" set "CONSOLE=1"
    if /i "%%~a"=="/console" set "CONSOLE=1"
    if /i "%%~a"=="--no-pause" set "NOPAUSE=1"
    if /i "%%~a"=="-nopause" set "NOPAUSE=1"
)
if "%CONSOLE%"=="1" goto modoConsole

rem Modo grafico: abre o assistente sem deixar uma janela preta aberta.
start "" "%PS%" -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%BASE%instalar.ps1" %*
exit /b 0

:modoConsole
rem O proprio --console (presente em %*) liga o modo console no instalar.ps1.
"%PS%" -NoProfile -ExecutionPolicy Bypass -File "%BASE%instalar.ps1" %*
set "RC=%errorlevel%"
if "%NOPAUSE%"=="1" exit /b %RC%
echo.
pause
exit /b %RC%

:semPS1
echo ERRO: nao encontrei o instalar.ps1 nesta pasta nem na subpasta arquivos.
echo Baixe todos os arquivos do Logi Bateria juntos e mantenha o instalar.bat junto das pastas.
echo.
pause
exit /b 1

:semCore
echo ERRO: nao encontrei o instalar_core.ps1 nesta pasta nem na subpasta arquivos.
echo Baixe todos os arquivos do Logi Bateria juntos e mantenha o instalar.bat junto das pastas.
echo.
pause
exit /b 1
