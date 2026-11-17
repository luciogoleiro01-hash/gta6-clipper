@echo off
setlocal
cd /d "%~dp0"
set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"
set PYTHONIOENCODING=utf-8
where uv >nul 2>nul
if errorlevel 1 goto SEM_UV
echo MODO AO VIVO: grava quem da vigia entrar em GTA VI.
echo Aperte o NUMERO da live para cortar os ultimos 35 segundos. Q para sair.
echo Os clipes ficam em data\clipes
echo.
uv run clipper ao-vivo --vigia config\vigia.yaml
pause
exit /b 0

:SEM_UV
echo O uv nao foi encontrado. Rode primeiro o instalar-windows.bat
pause
exit /b 1
