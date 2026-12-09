@echo off
setlocal
cd /d "%~dp0"
if not "%~1"=="" goto args
echo OPSIS.UI Cinematic Engine local checks
echo 1. Set up isolated Python environment and run CPU-only quick checks
echo 2. CPU-only quick checks with existing environment
echo 3. CPU-only full checks including 30-second 4K rendering
echo 4. GPU capability and local inference check
echo 5. GPU compute probe only (AMD ROCm or NVIDIA CUDA)
choice /c 12345 /n /m "Select: "
if errorlevel 5 goto probe
if errorlevel 4 goto gpu
if errorlevel 3 goto full
if errorlevel 2 goto quick
powershell.exe -NoProfile -File "%~dp0RUN-CHECKS.ps1" -Setup -Mode quick
goto finish
:quick
powershell.exe -NoProfile -File "%~dp0RUN-CHECKS.ps1" -Mode quick
goto finish
:full
echo Full check may use substantial CPU for several minutes. Close other heavy applications first.
choice /c YN /n /m "Continue? "
if errorlevel 2 goto cancel
powershell.exe -NoProfile -File "%~dp0RUN-CHECKS.ps1" -Mode full
goto finish
:gpu
choice /c YN /n /m "Explicit GPU execution. Continue? "
if errorlevel 2 goto cancel
echo This checks capability. For inference supply reviewed model and manifest using the documented command.
powershell.exe -NoProfile -File "%~dp0RUN-CHECKS.ps1" -Mode gpu
goto finish
:probe
choice /c YN /n /m "Explicit GPU and hardware encoder probe. Continue? "
if errorlevel 2 goto cancel
powershell.exe -NoProfile -File "%~dp0RUN-CHECKS.ps1" -Mode probe
goto finish
:cancel
echo Cancelled. No test started.
exit /b 0
:args
powershell.exe -NoProfile -File "%~dp0RUN-CHECKS.ps1" %*
exit /b %errorlevel%
:finish
set "rc=%errorlevel%"
echo Exit code: %rc%
pause
exit /b %rc%
