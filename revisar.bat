@echo off
setlocal
cd /d "%~dp0"
set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"
set PYTHONIOENCODING=utf-8
where uv >nul 2>nul
if errorlevel 1 goto SEM_UV
echo Abrindo a pagina de aprovacao no navegador: http://127.0.0.1:8787
echo Deixe esta janela aberta enquanto revisa. Ctrl+C para fechar.
echo Aprovados vao para data\aprovados, com o texto pronto para postar.
echo.
uv run clipper revisar
pause
exit /b 0

:SEM_UV
echo O uv nao foi encontrado. Rode primeiro o instalar-windows.bat
pause
exit /b 1
