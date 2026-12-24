@echo off
setlocal
cd /d "%~dp0"

rem Versao do Python usada para compilar (a mesma em que voce instalou hidapi, pystray e pillow).
rem Se o seu Python for outro, troque o numero abaixo (ex.: 3.12).
set PYVER=3.13

echo.
echo [1/3] Instalando as dependencias...
py -%PYVER% -m pip install --upgrade pyinstaller -r requirements.txt
if errorlevel 1 goto erro

echo.
echo [2/3] Gerando o executavel (leva 1 a 2 minutos)...
py -%PYVER% -m PyInstaller --noconfirm --clean --onefile --noconsole --name LogiBateria --icon icone.ico --version-file versao_info.txt --hidden-import pystray._win32 logi_bateria.py
if errorlevel 1 goto erro

echo.
echo [3/3] Calculando o SHA-256 do executavel...
powershell -NoProfile -Command "$h=(Get-FileHash 'dist\LogiBateria.exe' -Algorithm SHA256).Hash.ToLower(); Set-Content -Encoding ASCII 'dist\LogiBateria.exe.sha256' ($h + '  LogiBateria.exe'); Write-Host ('SHA-256: ' + $h)"
if errorlevel 1 goto erro

echo.
echo Pronto!
echo O arquivo para compartilhar esta em:
echo     %~dp0dist\LogiBateria.exe
echo A conferencia de integridade esta em:
echo     %~dp0dist\LogiBateria.exe.sha256
echo.
echo Antes de enviar aos amigos, teste em outro PC (ou feche o app e abra o .exe).
pause
exit /b 0

:erro
echo.
echo Algo deu errado. Confira se o Python %PYVER% esta instalado (py -%PYVER% --version)
echo e se o computador tem internet para baixar o PyInstaller.
pause
exit /b 1
