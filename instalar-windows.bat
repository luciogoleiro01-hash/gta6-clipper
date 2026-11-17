@echo off
setlocal
cd /d "%~dp0"
set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"
echo.
echo === GTA6 Clipper - instalacao no Windows ===
echo.

where uv >nul 2>nul
if not errorlevel 1 goto TEM_UV
echo [1/3] Instalando o uv, o gerenciador de Python...
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"
where uv >nul 2>nul
if errorlevel 1 goto ERRO_UV
goto INSTALAR

:TEM_UV
echo [1/3] uv ja instalado.

:INSTALAR
echo [2/3] Instalando as dependencias do projeto. Pode levar 1 a 2 minutos...
uv sync > instalacao.log 2>&1
if errorlevel 1 goto ERRO_SYNC

echo [3/3] Arquivo de configuracao .env
if not exist ".env" copy ".env.example" ".env" >nul
echo.
echo PRONTO! O Bloco de Notas vai abrir o arquivo .env.
echo Cole as chaves, salve com Ctrl+S e depois rode ranking-ao-vivo.bat
echo.
start "" notepad ".env"
pause
exit /b 0

:ERRO_UV
echo.
echo ERRO: nao consegui instalar o uv.
echo Mande um print desta janela para o Claude.
pause
exit /b 1

:ERRO_SYNC
echo.
echo ERRO ao instalar as dependencias. Detalhes no arquivo instalacao.log
type instalacao.log
echo.
echo Mande um print desta janela para o Claude.
pause
exit /b 1
