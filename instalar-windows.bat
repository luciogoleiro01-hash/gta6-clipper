@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo === GTA6 Clipper - instalacao no Windows ===
echo.

where uv >nul 2>nul
if errorlevel 1 (
  echo [1/3] Instalando o uv (gerenciador de Python)...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
  set "PATH=%USERPROFILE%\.local\bin;%PATH%"
) else (
  echo [1/3] uv ja instalado.
)

echo [2/3] Instalando dependencias do projeto (baixa o Python se precisar)...
uv sync
if errorlevel 1 (
  echo.
  echo ERRO na instalacao. Copie a mensagem acima e mande para o Claude.
  pause
  exit /b 1
)

echo [3/3] Arquivo de configuracao...
if not exist ".env" copy ".env.example" ".env" >nul
echo.
echo Pronto! Agora abra o arquivo .env, cole as chaves e salve.
echo Depois de duplo clique em ranking-ao-vivo.bat
echo.
start notepad ".env"
pause
