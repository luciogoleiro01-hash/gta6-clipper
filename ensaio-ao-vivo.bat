@echo off
setlocal
cd /d "%~dp0"
set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"
set PYTHONIOENCODING=utf-8
where uv >nul 2>nul
if errorlevel 1 goto SEM_UV
echo ENSAIO: grava uma live qualquer, de qualquer jogo, para testar o corte.
echo Exemplo de link: https://www.twitch.tv/gaules
echo.
set /p LINK=Cole o link da live e aperte Enter: 
if "%LINK%"=="" goto FIM
echo.
echo Depois de 2 minutos observando, ele corta SOZINHO nos picos de chat e volume.
echo Voce tambem pode apertar 1 para cortar na hora. Q para sair.
echo.
uv run clipper ao-vivo --vigia "" --teste "%LINK%"
:FIM
pause
exit /b 0

:SEM_UV
echo O uv nao foi encontrado. Rode primeiro o instalar-windows.bat
pause
exit /b 1
