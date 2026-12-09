[CmdletBinding()]
param([ValidateSet('Auto','PowerShell','WinGet')][string]$Method='Auto',[switch]$ForceProvision)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows' -or -not $env:RUNNER_TEMP -or -not $env:GITHUB_PATH) {
    throw 'Provisioning restricted to GitHub-hosted Windows VMs.'
}
$version='8.1.2'
$url='https://github.com/GyanD/codexffmpeg/releases/download/8.1.2/ffmpeg-8.1.2-full_build.zip'
$expected='B8CDEFAB5F50590A076C27C2B56B0294A0E6154FADED28BA1BA05EBC4F801F57'
function Publish-Bin([string]$Bin,[string]$Provider,[string]$RequiredVersion='') {
    foreach ($name in @('ffmpeg.exe','ffprobe.exe')) {
        $exe=Join-Path $Bin $name
        if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { throw "Missing $name" }
        $lines=@(& $exe -version)
        if ($LASTEXITCODE -ne 0 -or $lines.Count -eq 0) { throw "Version probe failed: $name" }
        if ($RequiredVersion -and $lines[0] -notmatch (' version '+[regex]::Escape($RequiredVersion)+'(?:[-\s]|$)')) { throw "Unexpected version: $($lines[0])" }
        Write-Host $lines[0]
    }
    $enc=@(& (Join-Path $Bin 'ffmpeg.exe') -hide_banner -encoders)
    if ($LASTEXITCODE -ne 0 -or ($enc -join [Environment]::NewLine) -notmatch '\blibvpx-vp9\b') { throw 'Required libvpx-vp9 encoder unavailable' }
    $env:PATH=$Bin+';'+$env:PATH
    [IO.File]::AppendAllText($env:GITHUB_PATH,$Bin+[Environment]::NewLine,[Text.UTF8Encoding]::new($false))
    Write-Host "FFmpeg verified via $Provider"
}
if (-not $ForceProvision) {
    $ff=Get-Command ffmpeg.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    $fp=Get-Command ffprobe.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($ff -and $fp -and (Split-Path $ff.Source) -eq (Split-Path $fp.Source)) {
        try { Publish-Bin (Split-Path $ff.Source) 'preinstalled runner tools'; return }
        catch { Write-Warning "Preinstalled tools failed verification: $_" }
    }
}
if ($Method -ne 'PowerShell') {
    $wg=Get-Command winget.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($wg) {
        try {
            & $wg.Source install --id Gyan.FFmpeg --exact --version $version --source winget --scope user --accept-package-agreements --accept-source-agreements --disable-interactivity
            if ($LASTEXITCODE -ne 0) { throw "WinGet exit $LASTEXITCODE" }
            $roots=@((Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links'))
            $packages=Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages'
            if (Test-Path -LiteralPath $packages) {
                foreach ($pkg in @(Get-ChildItem -LiteralPath $packages -Directory -Filter 'Gyan.FFmpeg_*')) {
                    $roots+=Join-Path $pkg.FullName "ffmpeg-$version-full_build\bin"
                }
            }
            foreach ($bin in $roots) {
                if ((Test-Path -LiteralPath (Join-Path $bin 'ffmpeg.exe') -PathType Leaf) -and (Test-Path -LiteralPath (Join-Path $bin 'ffprobe.exe') -PathType Leaf)) {
                    Publish-Bin $bin 'WinGet Gyan.FFmpeg' $version
                    return
                }
            }
            throw 'WinGet executable pair not located'
        } catch {
            if ($Method -eq 'WinGet') { throw }
            Write-Warning "WinGet failed; using pinned PowerShell archive: $_"
        }
    } elseif ($Method -eq 'WinGet') { throw 'WinGet unavailable on this runner' }
}
$dir=Join-Path $env:RUNNER_TEMP ('opsis-ffmpeg-'+[Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $dir | Out-Null
$zip=Join-Path $dir 'ffmpeg.zip'
Invoke-WebRequest -Uri $url -OutFile $zip -TimeoutSec 180
$hash=(Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash
if ($hash -ne $expected) { throw "FFmpeg archive hash mismatch: $hash" }
Write-Host "Verified archive SHA256: $hash"
Expand-Archive -LiteralPath $zip -DestinationPath $dir
Publish-Bin (Join-Path $dir "ffmpeg-$version-full_build\bin") 'PowerShell verified portable archive' $version
