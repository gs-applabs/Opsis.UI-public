@echo off
setlocal
cd /d "%~dp0"
echo OPSIS R133 MEGA QA - keep this window open.
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\cinematic-engine\qa-r133\Start-QA.ps1"
set "RC=%ERRORLEVEL%"
echo.
echo QA launcher exit code: %RC%
echo Upload the OPSIS-MEGA-QA-RESULTS ZIP created in this folder.
pause
exit /b %RC%
