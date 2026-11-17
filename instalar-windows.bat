@echo off
setlocal
cd /d "%~dp0"
set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"
echo.
echo === GTA6 Clipper - instalacao no Windows ===
echo.

where uv >nul 2>nul
if not errorlevel 1 goto TEM_UV
echo [1/5] Instalando o uv, o gerenciador de Python...
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"
where uv >nul 2>nul
if errorlevel 1 goto ERRO_UV
goto INSTALAR

:TEM_UV
echo [1/5] uv ja instalado.

:INSTALAR
echo [2/5] Instalando as dependencias, incluindo a legenda automatica. Pode levar alguns minutos...
uv sync > instalacao.log 2>&1
if errorlevel 1 goto ERRO_SYNC

echo [3/5] ffmpeg, o programa que grava e corta os videos...
where ffmpeg >nul 2>nul
if not errorlevel 1 goto TEM_FFMPEG
where winget >nul 2>nul
if errorlevel 1 goto FFMPEG_RESERVA
winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements
goto ENV
:FFMPEG_RESERVA
echo winget nao encontrado: vou usar o ffmpeg de reserva que veio com o projeto.
goto ENV
:TEM_FFMPEG
echo ffmpeg ja instalado.

:ENV
echo [4/5] Preparando legenda automatica e verificando a placa de video...
uv run clipper preparar
if errorlevel 1 echo AVISO: a legenda nao ficou pronta. Os clipes saem sem legenda. Mande um print para o Claude.

echo [5/5] Arquivo de configuracao .env
if exist ".env" goto ENV_OK
copy ".env.example" ".env" >nul
echo.
echo PRONTO! O Bloco de Notas vai abrir o arquivo .env.
echo Cole as chaves, salve com Ctrl+S e depois rode ranking-ao-vivo.bat
echo.
start "" notepad ".env"
pause
exit /b 0

:ENV_OK
echo .env ja existe, com as suas chaves. Nao mexi nele.
echo.
echo PRONTO! Atalhos:
echo   ranking-ao-vivo.bat  - quem esta ao vivo e a vigia
echo   ensaio-ao-vivo.bat   - testar gravacao e corte com qualquer live
echo   ao-vivo.bat          - gravar a vigia e cortar
echo   revisar.bat          - assistir e aprovar os clipes
echo.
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
