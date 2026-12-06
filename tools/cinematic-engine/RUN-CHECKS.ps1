param(
 [ValidateSet('quick','full','gpu','probe')][string]$Mode='quick',
 [switch]$Setup,
 [string]$Python='',
 [string]$Model='',
 [string]$Manifest='',
 [string]$Image='',
 [string]$Output='',
 [string]$Media='',
 [string]$Scene='cinematic-14',
 [string]$Approval='',
 [ValidateSet('amd','nvidia','intel','all')][string]$Vendor='amd'
)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
if ($Setup -and $Python) { Write-Error 'Setup cannot modify a caller-supplied Python environment.'; exit 2 }
if ($Setup -and $Mode -in @('gpu','probe')) { Write-Error 'GPU setup is manual; no driver or PyTorch changes.'; exit 2 }
if (-not $Output) {
 $Output=Join-Path $env:LOCALAPPDATA ("OpsisUI\CinematicChecks\"+[DateTime]::UtcNow.ToString('yyyyMMdd-HHmmss-fff'))
}
# Prefer the installed modern interpreter; never install or downgrade Python.
$requirements='requirements-local-r15.txt'
if (-not $Python) {
 $modern=Join-Path $env:LOCALAPPDATA 'OpsisUI\CinematicVenv-R101-py315'
 $legacy=Join-Path $env:LOCALAPPDATA 'OpsisUI\CinematicVenv-R15'
 $modernExe=Join-Path $modern 'Scripts\python.exe'
 $legacyExe=Join-Path $legacy 'Scripts\python.exe'
 $Python=$modernExe
 if ($Setup) {
  $requirements='requirements-cpu.txt'
  if (-not (Test-Path -LiteralPath $modernExe)) {
   $launcher=Get-Command py -ErrorAction SilentlyContinue
   $created=$false
   if ($launcher) {
    & py -3.15 -c "import sys; assert sys.version_info[:2]==(3,15)"
    if ($LASTEXITCODE -eq 0) {
     & py -3.15 -m venv $modern
     if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
     $created=$true
    }
   }
   if (-not $created) {
    if (-not (Get-Command python -ErrorAction SilentlyContinue)) { throw 'Python 3.15 is not on PATH. No interpreter installed automatically.' }
    & python -c "import sys; assert sys.version_info[:2]==(3,15)"
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.15 required for modern setup. Existing legacy environment may still be used with option 2 or -Python.' }
    & python -m venv $modern
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
   }
  }
 } elseif (-not (Test-Path -LiteralPath $modernExe)) {
  $Python=$legacyExe
 }
 if (-not (Test-Path -LiteralPath $Python)) { throw 'No isolated environment. Select setup or supply an existing -Python executable.' }
}
if ($Setup) {
 & $Python -c "import sys; assert sys.version_info[:2]==(3,15); assert sys.prefix!=sys.base_prefix"
 if ($LASTEXITCODE -ne 0) { throw 'Refusing to install into a non-3.15 or global environment.' }
 Write-Host 'Installing pinned modern CPU dependencies in the dedicated environment only.'
 & $Python -m pip --isolated --disable-pip-version-check install --index-url https://pypi.org/simple --only-binary=:all: -r $requirements
 if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
 & $Python -m pip check
 if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
 & $Python dependency_smoke_r101.py
 if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
if ($modernExe -and $Python -eq $modernExe) {
 & $Python verify_cpu_profile.py
 if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue) -or -not (Get-Command ffprobe -ErrorAction SilentlyContinue)) {
 Write-Warning 'FFmpeg/FFprobe not on PATH. Install from https://ffmpeg.org/download.html and reopen this terminal.'
}
$a=@('local_certify.py','--mode',$Mode,'--output',$Output)
$a+=@('--vendor',$Vendor)
if ($Model) { $a+=@('--model',$Model) }
if ($Manifest) { $a+=@('--manifest',$Manifest) }
if ($Image) { $a+=@('--image',$Image) }
if ($Media) { $a+=@('--media',$Media,'--scene',$Scene) }
if ($Approval) { $a+=@('--approval',$Approval) }
& $Python @a
exit $LASTEXITCODE
