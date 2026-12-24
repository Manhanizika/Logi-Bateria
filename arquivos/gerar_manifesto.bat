@echo off
setlocal
title Gerar manifesto SHA-256 - Logi Bateria
cd /d "%~dp0"

echo Gerando SHA256SUMS.txt com os modulos Python do Logi Bateria...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$arquivos=@(Get-ChildItem -LiteralPath . -Filter 'logi_*.py' | Sort-Object Name | ForEach-Object { $_.Name }); $linhas=@(foreach ($f in $arquivos) { $h=(Get-FileHash -LiteralPath $f -Algorithm SHA256).Hash.ToLower(); $h + '  ' + $f }); $linhas | Set-Content -LiteralPath 'SHA256SUMS.txt' -Encoding ASCII; Write-Host ('SHA256SUMS.txt gerado com ' + $linhas.Count + ' arquivos:'); $linhas | ForEach-Object { Write-Host ('  ' + $_) }"
if errorlevel 1 (
    echo.
    echo ERRO ao gerar o manifesto.
    pause
    exit /b 1
)
echo.
echo O instalar.bat confere estes arquivos automaticamente antes de instalar.
echo Gere o manifesto de novo sempre que alterar algum modulo.
pause
exit /b 0
