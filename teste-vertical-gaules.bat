@echo off
setlocal
cd /d "%~dp0"
set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"
set PYTHONIOENCODING=utf-8
echo Teste da Fase C: gera o vertical com legenda dos 2 clipes do Gaules gravados no ensaio.
echo Leva alguns minutos no notebook. Depois rode o revisar.bat para ver e aprovar.
echo.
uv run clipper vertical data\clipes\2026-11-17\gaules_Twitch_115408.mp4 data\clipes\2026-11-17\gaules_Twitch_115451.mp4 --streamer Gaules --plataforma twitch --origem https://www.twitch.tv/gaules
echo.
echo Pronto. Agora abra o revisar.bat
pause
