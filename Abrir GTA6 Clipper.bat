@echo off
rem Abre o aplicativo GTA6 Clipper (janela propria, sem janela preta). Pode usar o atalho "GTA6 Clipper" no lugar.
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" goto SEM_VENV
start "" ".venv\Scripts\pythonw.exe" -m clipper.cli app
exit /b 0

:SEM_VENV
echo O programa ainda nao foi instalado. Rode primeiro o instalar-windows.bat
pause
exit /b 1
