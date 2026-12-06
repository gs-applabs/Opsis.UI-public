@echo off
setlocal
echo Collecting display adapter names and driver versions only.
set "out=%LOCALAPPDATA%\OpsisUI\GPU-INFO.json"
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; $p=Join-Path $env:LOCALAPPDATA 'OpsisUI'; New-Item -ItemType Directory -Force -Path $p | Out-Null; $a=@(Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion); $r=[ordered]@{ adapters=$a; osBuild=(Get-CimInstance Win32_OperatingSystem).BuildNumber }; $r | ConvertTo-Json -Depth 4 | Set-Content -Encoding UTF8 (Join-Path $p 'GPU-INFO.json'); $r | ConvertTo-Json -Depth 4"
if errorlevel 1 goto failed
echo Report: "%out%"
echo Dedicated VRAM: Task Manager, Performance, GPU (not WMI AdapterRAM).
pause
exit /b 0
:failed
echo GPU inventory failed.
pause
exit /b 1
