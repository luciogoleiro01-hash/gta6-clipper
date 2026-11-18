@echo off
echo Encerrando tudo do GTA6 Clipper: gravacoes, ffmpeg e revisar...
echo.
powershell -NoProfile -Command "$n=0; Get-CimInstance Win32_Process | Where-Object { (($_.Name -in @('python.exe','streamlink.exe','yt-dlp.exe','uv.exe')) -and ($_.CommandLine -like '*gta6-clipper*')) -or ($_.Name -eq 'ffmpeg.exe') } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; $n++ }; Write-Host ('Processos encerrados: ' + $n)"
echo.
echo Pronto. Agora pode abrir o ao-vivo.bat de novo.
pause
