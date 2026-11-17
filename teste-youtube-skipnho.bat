@echo off
setlocal
cd /d "%~dp0"
set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"
set PYTHONIOENCODING=utf-8
where uv >nul 2>nul
if errorlevel 1 goto SEM_UV
echo TESTE: live do Skipnho no YouTube (Rob Run) - qualquer jogo, so para ensaiar.
echo Depois de 2 minutos observando, ele corta SOZINHO nos picos de chat e volume.
echo Aperte 1 para cortar na hora. Q para sair. NAO clique dentro desta janela.
echo Cada corte sai em duas versoes; veja e aprove no revisar.bat.
echo.
uv run clipper ao-vivo --vigia "" --teste "https://www.youtube.com/watch?v=uW_HVRaziQ8"
pause
exit /b 0

:SEM_UV
echo O uv nao foi encontrado. Rode primeiro o instalar-windows.bat
pause
exit /b 1
