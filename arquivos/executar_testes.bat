@echo off
setlocal
cd /d "%~dp0"

set "PY="
for /f "delims=" %%i in ('py -3.13 -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%i"
if not defined PY set "PY=python"

echo Compilando os modulos (verificacao de sintaxe)...
"%PY%" -m py_compile logi_core.py logi_hid.py logi_hidpp.py logi_ble.py logi_hyperx.py logi_8bitdo.py logi_mice.py logi_hidstd.py logi_extra.py logi_gamesir.py logi_brands.py logi_compat.py logi_ui.py logi_bateria.py
if errorlevel 1 goto erro

echo.
echo Executando os testes (unittest)...
"%PY%" -X utf8 -m unittest discover -s tests -v
if errorlevel 1 goto erro

echo.
echo Todos os testes passaram.
pause
exit /b 0

:erro
echo.
echo Houve falhas. Veja as mensagens acima.
pause
exit /b 1
