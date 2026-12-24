@echo off
setlocal EnableExtensions
title Desinstalar - Logi Bateria

echo ==================================================
echo   Desinstalar o Logi Bateria
echo ==================================================
echo Feche o programa antes: clique no widget ^> Sair.
echo.
pause

reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v LogiBateria /f >nul 2>nul
del /q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Logi Bateria.lnk" >nul 2>nul
del /q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Logi Bateria.lnk" >nul 2>nul
if exist "%LOCALAPPDATA%\LogiBateria\app" rmdir /s /q "%LOCALAPPDATA%\LogiBateria\app"
del /q "%LOCALAPPDATA%\LogiBateria\instalacao.log" >nul 2>nul

echo.
choice /c SN /m "Apagar tambem as suas configuracoes (nomes, cores, avisos)"
if errorlevel 2 goto fim
if exist "%APPDATA%\LogiBateria" rmdir /s /q "%APPDATA%\LogiBateria"

:fim
echo.
echo Pronto. O Python e as bibliotecas nao foram removidos.
pause
exit /b 0
