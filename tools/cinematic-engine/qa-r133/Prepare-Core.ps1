# R133B: prepare QA-local Python and FFmpeg; no system PATH/driver changes.
function Invoke-QACorePrepare([string]$Root,[string]$Out,[string[]]$Candidates) {
    $ErrorActionPreference='Stop'
    $store=Join-Path $Root 'QA-RUNTIME'
    New-Item -ItemType Directory -Force -Path $store | Out-Null
    $log=Join-Path $Out 'core-bootstrap.log'
    function Note([string]$Message) {
        Add-Content -LiteralPath $log -Value $Message -Encoding UTF8
        Write-Host $Message
    }
    function RunQA([string]$Exe,[string[]]$Argv) {
        $old=$ErrorActionPreference
        try {
            $ErrorActionPreference='Continue'
            & $Exe @Argv 2>&1 | ForEach-Object { Add-Content -LiteralPath $log -Value "$_" -Encoding UTF8 }
            return $LASTEXITCODE
        } finally { $ErrorActionPreference=$old }
    }
    $probe='import sys,struct; assert sys.version_info[:2] in ((3,11),(3,12),(3,13)) and struct.calcsize(''P'')==8; print(sys.version)'
    $coreProbe='import numpy,cv2,scipy,PIL,wgpu,trimesh; print(''CORE_OK'')'
    $venv=Join-Path $store 'core-venv'
    $venvPy=Join-Path $venv 'Scripts\python.exe'
    if ((Test-Path -LiteralPath $venvPy) -and (RunQA $venvPy @('-I','-c',$coreProbe)) -eq 0) {
        Note 'Reusing previously prepared isolated core environment.'
        return $venvPy
    }
    $base=$null
    foreach($p in $Candidates) {
        if ((Test-Path -LiteralPath $p -PathType Leaf) -and (RunQA $p @('-I','-c',$probe)) -eq 0) { $base=$p;break }
    }
    if (-not $base) {
        $target=Join-Path $store 'Python312'
        $base=Join-Path $target 'python.exe'
        if (-not (Test-Path -LiteralPath $base)) {
            Note 'No supported x64 Python 3.11-3.13; downloading signed Python 3.12.10 installer from python.org.'
            $installer=Join-Path $store 'python-3.12.10-amd64.exe'
            [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12
            Invoke-WebRequest -UseBasicParsing -Uri 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' -OutFile $installer -TimeoutSec 300
            $sig=Get-AuthenticodeSignature -FilePath $installer
            if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'Python Software Foundation') { throw 'Python Authenticode verification failed; installer not executed.' }
            $md5=(Get-FileHash -LiteralPath $installer -Algorithm MD5).Hash.ToLowerInvariant()
            if ($md5 -ne '5eddb0b6f12c852725de071ae681dde4') { throw 'Python published release checksum mismatch.' }
            Note ('Python SHA256: '+(Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash)
            $args='/quiet InstallAllUsers=0 PrependPath=0 AppendPath=0 Include_launcher=0 Include_test=0 Include_doc=0 Include_tcltk=0 Include_pip=1 Shortcuts=0 AssociateFiles=0 TargetDir="'+$target+'"'
            $proc=Start-Process -FilePath $installer -ArgumentList $args -PassThru
            if (-not $proc.WaitForExit(600000)) { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue;throw 'Python installer timed out' }
            if ($proc.ExitCode -notin @(0,3010)) { throw ('Python installer exit '+$proc.ExitCode) }
        }
        if ((RunQA $base @('-I','-c',$probe)) -ne 0) { throw 'Downloaded Python not usable' }
    }
    Note 'Preparing isolated core venv.'
    if ((RunQA $base @('-m','venv','--copies',$venv)) -ne 0) { throw 'venv creation failed; see core-bootstrap.log' }
    $deps=@('numpy==2.2.6','opencv-python-headless==4.12.0.88','scipy==1.15.3','pillow==11.2.1','wgpu==0.33.0','trimesh==4.6.10','safetensors==0.5.3')
    $argv=@('-m','pip','--isolated','--disable-pip-version-check','install','--no-input','--only-binary=:all:','--index-url','https://pypi.org/simple','--timeout','60','--retries','2')+$deps
    if ((RunQA $venvPy $argv) -ne 0) { throw 'Core dependency installation failed; see core-bootstrap.log' }
    if ((RunQA $venvPy @('-I','-c',$coreProbe)) -ne 0) { throw 'Installed dependencies failed import; see core-bootstrap.log' }
    Note 'CORE_OK'
    return $venvPy
}
function Invoke-QAFFmpegPrepare([string]$Root,[string]$Out) {
    $ErrorActionPreference='Stop'
    if ((Get-Command ffmpeg.exe -ErrorAction SilentlyContinue) -and (Get-Command ffprobe.exe -ErrorAction SilentlyContinue)) { return }
    $store=Join-Path $Root 'QA-RUNTIME'
    New-Item -ItemType Directory -Force -Path $store | Out-Null
    $dest=Join-Path $store 'ffmpeg'
    $log=Join-Path $Out 'ffmpeg-bootstrap.log'
    $ff=Get-ChildItem -LiteralPath $dest -Recurse -Filter ffmpeg.exe -File -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $ff) {
        $url='https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip'
        $archive=Join-Path $store 'ffmpeg-release-essentials.zip'
        [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12
        $expected=(Invoke-WebRequest -UseBasicParsing -Uri ($url+'.sha256') -TimeoutSec 60).Content
        $m=[regex]::Match([string]$expected,'(?i)\b[0-9a-f]{64}\b')
        if (-not $m.Success) { throw 'FFmpeg upstream SHA256 unavailable' }
        Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $archive -TimeoutSec 900
        $actual=(Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash
        if ($actual -ne $m.Value) { throw 'FFmpeg SHA256 mismatch; archive not extracted' }
        Add-Content -LiteralPath $log -Value "Gyan official build SHA256 $actual"
        Expand-Archive -LiteralPath $archive -DestinationPath $dest -Force
        $ff=Get-ChildItem -LiteralPath $dest -Recurse -Filter ffmpeg.exe -File | Select-Object -First 1
    }
    if (-not $ff -or -not (Test-Path -LiteralPath (Join-Path $ff.DirectoryName 'ffprobe.exe'))) { throw 'FFmpeg pair missing' }
    $env:PATH=$ff.DirectoryName+[IO.Path]::PathSeparator+$env:PATH
    & $ff.FullName -version | Out-File -LiteralPath $log -Encoding utf8 -Append
}
