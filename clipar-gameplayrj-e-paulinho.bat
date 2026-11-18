@echo off
setlocal
cd /d "%~dp0"
set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"
set PYTHONIOENCODING=utf-8
where uv >nul 2>nul
if errorlevel 1 goto SEM_UV
echo AO VIVO: Gameplayrj e PAULINHO O LOKO no YouTube.
echo Ele acha a live atual de cada canal, grava e corta SOZINHO nos picos de chat e volume.
echo Primeiros 2 minutos: so observando. Teclas: 1 = corta a 1a live, 2 = corta a 2a, Q = sair.
echo NAO clique dentro desta janela (ela pausa). Veja e aprove os cortes no revisar.bat.
echo.
uv run clipper ao-vivo --vigia "" --teste "https://www.youtube.com/channel/UCJAbkIY17zAmCTNQHH0bQoQ/live" --teste "https://www.youtube.com/channel/UCdlJx-w37viXFNq__qZ7ARQ/live"
pause
exit /b 0

:SEM_UV
echo O uv nao foi encontrado. Rode primeiro o instalar-windows.bat
pause
exit /b 1
