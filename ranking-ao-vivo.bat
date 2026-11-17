@echo off
setlocal
cd /d "%~dp0"
set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"
set PYTHONIOENCODING=utf-8
where uv >nul 2>nul
if errorlevel 1 goto SEM_UV
echo Ranking das lives de GTA VI - YouTube, Twitch e Kick. Atualiza a cada 60 s.
echo Mostra a VIGIA dos streamers de config\vigia.yaml, o top 15 do MUNDO e o top 10 do BRASIL.
echo Quando um streamer da vigia entrar em GTA VI, aparece um aviso com bipe.
echo YouTube: vigia a cada 5 min e busca geral a cada ~45 min, por causa da cota diaria gratis.
echo Para parar: Ctrl+C
echo.
uv run clipper top --limit 15 --brasil 10 --vigia config\vigia.yaml --watch 60
pause
exit /b 0

:SEM_UV
echo O uv nao foi encontrado. Rode primeiro o instalar-windows.bat
pause
exit /b 1
