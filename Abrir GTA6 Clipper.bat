@echo off
setlocal
cd /d "%~dp0"
title GTA6 Clipper
set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"
set PYTHONIOENCODING=utf-8
where uv >nul 2>nul
if errorlevel 1 goto SEM_UV
echo Abrindo o painel do GTA6 Clipper no navegador: http://127.0.0.1:8787
echo.
echo Tudo fica no painel: ligar o ao vivo, revisar e editar os cortes,
echo ver as lives em alta, a lista de streamers e o visual do canal.
echo.
echo Deixe esta janela aberta (pode minimizar). Fechar a janela desliga tudo.
echo.
uv run clipper painel
pause
exit /b 0

:SEM_UV
echo O uv nao foi encontrado. Rode primeiro o instalar-windows.bat
pause
exit /b 1
