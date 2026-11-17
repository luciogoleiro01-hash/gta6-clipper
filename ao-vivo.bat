@echo off
setlocal
cd /d "%~dp0"
set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"
set PYTHONIOENCODING=utf-8
where uv >nul 2>nul
if errorlevel 1 goto SEM_UV
echo MODO AO VIVO: grava quem da vigia entrar em GTA VI.
echo Corta SOZINHO quando o chat e o volume explodem. Voce tambem pode apertar o NUMERO da live.
echo Q para sair.
echo Os clipes ficam em data\clipes
echo.
uv run clipper ao-vivo --vigia config\vigia.yaml
pause
exit /b 0

:SEM_UV
echo O uv nao foi encontrado. Rode primeiro o instalar-windows.bat
pause
exit /b 1
