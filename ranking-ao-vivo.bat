@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
echo Ranking das lives de GTA VI (YouTube, Twitch, Kick). Atualiza a cada 60 s.
echo Para parar: Ctrl+C
echo.
uv run clipper top --limit 20 --watch 60
pause
