@echo off
setlocal EnableExtensions
title Atualizar - Logi Bateria
cd /d "%~dp0"

set "INSTALL_DIR="
for /f "tokens=2,*" %%a in ('reg query "HKCU\Software\LogiBateria" /v InstallDir 2^>nul ^| findstr /i "InstallDir"') do set "INSTALL_DIR=%%b"
if not defined INSTALL_DIR set "INSTALL_DIR=%LOCALAPPDATA%\LogiBateria"
set "APPDIR=%INSTALL_DIR%\app"
set "DATADIR=%APPDATA%\LogiBateria"
set "ALVO_PADRAO=%LOCALAPPDATA%\LogiBateria\LogiBateria.exe"
set "RC=0"

set "NOVA=nao encontrada"
if exist "logi_core.py" for /f "tokens=3" %%a in ('findstr /b /c:"APP_VERSION = " logi_core.py') do set "NOVA=%%~a"
set "ATUAL=nao instalada"
if exist "%APPDIR%\logi_core.py" for /f "tokens=3" %%a in ('findstr /b /c:"APP_VERSION = " "%APPDIR%\logi_core.py"') do set "ATUAL=%%~a (instalacao com Python)"

echo ==================================================
echo   Atualizacao assistida - Logi Bateria
echo ==================================================
echo Versao nova (nesta pasta): %NOVA%
echo Versao instalada em %APPDIR%: %ATUAL%
echo.
echo Esta rotina ajuda a atualizar sem perder as preferencias.
echo Suas configuracoes ficam em %DATADIR% e continuam valendo depois.
echo.
echo Escolha o que fazer:
echo   [1] Atualizar a instalacao com Python (abre o instalador no modo console)
echo   [2] Atualizar um executavel LogiBateria.exe (confere o SHA-256 antes)
echo   [3] So fazer copia de seguranca das preferencias
echo   [4] Sair
choice /c 1234 /n /m "Opcao [1-4]: "
if errorlevel 4 goto fim
if errorlevel 3 goto backup
if errorlevel 2 goto exe
if errorlevel 1 goto python
goto fim

:python
set "LAUNCHER="
if exist "..\instalar.bat" set "LAUNCHER=..\instalar.bat"
if not defined LAUNCHER if exist "instalar.bat" set "LAUNCHER=instalar.bat"
if not defined LAUNCHER goto python_ps1
echo.
echo O instalador confere os arquivos, preserva suas preferencias com copia de
echo seguranca e, se o Logi Bateria estiver aberto, pergunta se pode fecha-lo.
echo.
call "%LAUNCHER%" --console --no-pause --destino "%INSTALL_DIR%"
set "RC=%errorlevel%"
goto fim

:python_ps1
if not exist "instalar.ps1" goto python_sem
powershell -NoProfile -ExecutionPolicy Bypass -File "instalar.ps1" --console --no-pause --destino "%INSTALL_DIR%"
set "RC=%errorlevel%"
goto fim

:python_sem
echo.
echo ERRO: nao encontrei o instalar.bat nesta pasta nem na pasta acima.
echo Baixe o pacote completo da versao nova e rode o atualizar.bat de novo.
set "RC=1"
goto fim

:exe
set "NOVOEXE="
if exist "dist\LogiBateria.exe" set "NOVOEXE=dist\LogiBateria.exe"
if not defined NOVOEXE if exist "LogiBateria.exe" set "NOVOEXE=LogiBateria.exe"
if not defined NOVOEXE (
    echo.
    echo ERRO: nao encontrei dist\LogiBateria.exe nem LogiBateria.exe nesta pasta.
    echo Coloque o executavel novo e o arquivo LogiBateria.exe.sha256 junto do atualizar.bat.
    set "RC=1"
    goto fim
)
set "HASHFILE=%NOVOEXE%.sha256"
if not exist "%HASHFILE%" (
    echo.
    echo ERRO: nao encontrei o arquivo de conferencia %HASHFILE%.
    echo O pacote de atualizacao precisa trazer o executavel e o .sha256 correspondente.
    set "RC=1"
    goto fim
)

echo.
echo Conferindo o SHA-256 de %NOVOEXE% ...
powershell -NoProfile -Command "$linha=Get-Content -LiteralPath '%HASHFILE%' -TotalCount 1 -ErrorAction Stop; if ($linha -match '([0-9a-fA-F]{64})') { $esperado=$matches[1].ToLower(); $real=(Get-FileHash -LiteralPath '%NOVOEXE%' -Algorithm SHA256).Hash.ToLower(); Write-Host ('  Esperado:  ' + $esperado); Write-Host ('  Calculado: ' + $real); if ($real -ne $esperado) { exit 1 } } else { exit 2 }"
if errorlevel 2 (
    echo.
    echo ERRO: o arquivo %HASHFILE% nao contem um SHA-256 valido.
    set "RC=1"
    goto fim
)
if errorlevel 1 (
    echo.
    echo ERRO: o SHA-256 do executavel novo NAO confere com o arquivo .sha256.
    echo O download pode estar incompleto ou corrompido. Baixe de novo e tente outra vez.
    set "RC=1"
    goto fim
)
echo   SHA-256 conferido: o executavel novo esta integro.

echo.
echo Destino do executavel:
echo   - Arraste o LogiBateria.exe antigo para esta janela e pressione Enter; ou
echo   - Pressione Enter sem digitar nada para usar:
echo       %ALVO_PADRAO%
set "ALVO=%ALVO_PADRAO%"
set /p "ALVO=Destino: "
set "ALVO=%ALVO:"=%"
if not defined ALVO set "ALVO=%ALVO_PADRAO%"

echo.
echo Feche o Logi Bateria antes de continuar: clique no widget ^> Sair.
echo.
pause

call :backupdados
for %%i in ("%ALVO%") do set "ALVODIR=%%~dpi"
if not exist "%ALVODIR%" mkdir "%ALVODIR%"
if exist "%ALVO%" (
    copy /y "%ALVO%" "%ALVO%.bak" >nul
    if errorlevel 1 (
        echo ERRO: nao consegui fazer a copia de seguranca do executavel antigo.
        set "RC=1"
        goto fim
    )
    echo   Executavel anterior guardado como: %ALVO%.bak
)
copy /y "%NOVOEXE%" "%ALVO%" >nul
if errorlevel 1 (
    echo ERRO: nao consegui copiar o executavel novo para %ALVO%.
    set "RC=1"
    goto fim
)
powershell -NoProfile -Command "$a=(Get-FileHash -LiteralPath '%NOVOEXE%' -Algorithm SHA256).Hash; $b=(Get-FileHash -LiteralPath '%ALVO%' -Algorithm SHA256).Hash; if ($a -ne $b) { exit 1 }"
if errorlevel 1 (
    echo ERRO: a copia do executavel ficou diferente do original.
    set "RC=1"
    goto fim
)
echo.
echo Pronto! O LogiBateria.exe foi atualizado em:
echo   %ALVO%
echo   - A copia confere com o SHA-256 do arquivo novo.
echo   - As preferencias continuam em %DATADIR%.
echo   - O executavel anterior ficou guardado com a extensao .bak.
goto fim

:backup
call :backupdados
goto fim

:backupdados
if not exist "%DATADIR%\logi_bateria_config.json" (
    echo.
    echo Nenhuma preferencia encontrada em %DATADIR%; nada para copiar.
    exit /b 0
)
powershell -NoProfile -Command "$stamp=Get-Date -Format 'yyyyMMdd-HHmmss'; $src=Join-Path $env:APPDATA 'LogiBateria\logi_bateria_config.json'; $dst=Join-Path $env:APPDATA ('LogiBateria\logi_bateria_config.backup-' + $stamp + '.json'); Copy-Item -LiteralPath $src -Destination $dst -Force; Get-ChildItem -LiteralPath (Join-Path $env:APPDATA 'LogiBateria') -Filter 'logi_bateria_config.backup-*.json' | Sort-Object LastWriteTime -Descending | Select-Object -Skip 3 | Remove-Item -Force -ErrorAction SilentlyContinue; Write-Host ('  Copia de seguranca das preferencias: ' + $dst)"
if errorlevel 1 echo   AVISO: nao consegui fazer a copia de seguranca das preferencias.
exit /b 0

:fim
echo.
pause
exit /b %RC%
