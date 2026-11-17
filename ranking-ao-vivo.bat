@echo off
setlocal
cd /d "%~dp0"
set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"
set PYTHONIOENCODING=utf-8
where uv >nul 2>nul
if errorlevel 1 goto SEM_UV
echo Ranking das lives de GTA VI - YouTube, Twitch e Kick. Atualiza a cada 60 s.
echo Mostra o top 15 do MUNDO sem filtro e o top 10 do BRASIL em portugues.
echo YouTube atualiza a cada 30 min por causa da cota diaria gratis.
echo Para parar: Ctrl+C
echo.
uv run clipper top --limit 15 --brasil 10 --watch 60
pause
exit /b 0

:SEM_UV
echo O uv nao foi encontrado. Rode primeiro o instalar-windows.bat
pause
exit /b 1
