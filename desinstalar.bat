@echo off
setlocal EnableExtensions
title Desinstalar - Logi Bateria

set "INSTALL_DIR="
for /f "tokens=2,*" %%a in ('reg query "HKCU\Software\LogiBateria" /v InstallDir 2^>nul ^| findstr /i "InstallDir"') do set "INSTALL_DIR=%%b"
if not defined INSTALL_DIR set "INSTALL_DIR=%LOCALAPPDATA%\LogiBateria"

echo ==================================================
echo   Desinstalar o Logi Bateria
echo ==================================================
echo Feche o programa antes: clique no widget ^> Sair.
echo.
pause

reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v LogiBateria /f >nul 2>nul
del /q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Logi Bateria.lnk" >nul 2>nul
del /q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Logi Bateria.lnk" >nul 2>nul
if exist "%INSTALL_DIR%\app" rmdir /s /q "%INSTALL_DIR%\app"
if /i not "%INSTALL_DIR%"=="%LOCALAPPDATA%\LogiBateria" if exist "%LOCALAPPDATA%\LogiBateria\app" rmdir /s /q "%LOCALAPPDATA%\LogiBateria\app"
del /q "%LOCALAPPDATA%\LogiBateria\instalacao.log" >nul 2>nul
reg delete "HKCU\Software\LogiBateria" /f >nul 2>nul
if exist "%INSTALL_DIR%" rmdir "%INSTALL_DIR%" >nul 2>nul
if exist "%LOCALAPPDATA%\LogiBateria" rmdir "%LOCALAPPDATA%\LogiBateria" >nul 2>nul

echo.
choice /c SN /m "Apagar tambem as suas configuracoes (nomes, cores, avisos)"
if errorlevel 2 goto fim
if exist "%APPDATA%\LogiBateria" rmdir /s /q "%APPDATA%\LogiBateria"

:fim
echo.
echo Pronto. O Python e as bibliotecas nao foram removidos.
pause
exit /b 0
