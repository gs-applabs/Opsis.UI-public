param([string]$Target)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$expected = @{
    'payload\opsis-cinematic-mechanical-time\index.html' = 'a5fb13a165a23f958e0c6c78ca9890227ff23f08d27d8ab04906544e2fc25ff6'
    'payload\opsis-cinematic-mechanical-time\opsis-wallpaper.json' = 'e26e4a8dd6e1382bcc5f3246c02086f455c08f4f3ebd163ce5eb14a44381be95'
    'payload\opsis-cinematic-mechanical-time\poster.webp' = '841104481d745287284018bd4cbbcb8d3ed467ddb0c5c68dc1a0a439e0eb2c5e'
    'payload\opsis-cinematic-mechanical-time\wallpaper.webm' = 'b0fb3f5b024ed6a1fc250e6e395bc08ac01dc37adb59266f50223c201bf2ab40'
    'payload\opsis-volos-lantern-spectrum\index.html' = 'a5fb13a165a23f958e0c6c78ca9890227ff23f08d27d8ab04906544e2fc25ff6'
    'payload\opsis-volos-lantern-spectrum\opsis-wallpaper.json' = '725c82079a74d52b9343d36f41f5c9665ff3fa18be5864656269948212a85c31'
    'payload\opsis-volos-lantern-spectrum\poster.webp' = '9ca0a3b997565eca3073abd0ee90846ae7cf636a5b1d1488385e1bb32d7e9352'
    'payload\opsis-volos-lantern-spectrum\wallpaper.webm' = '01a9aa5e757a148b9f5d9865a4b5b87df98682bb50dbe39b4ec72aa997f6b775'
    'OpsisWallpapers-Compatible-1.4.5-REVIEW.exe' = 'e547dbfc510c18c5402327ddeadc93582d3a7af90d415f93a053c391a5f34e42'
    'payload\wallpaper.webm' = '54b73c9d92d32ae441227f3d627e7a4104d37eda38a29de1ed411b893078ee4e'
    'payload\poster.webp' = '8613728e03b5e6653829639e0311ffb46af2879080369a07d422830ff9427c88'
}
function Check-Hash([string]$Path, [string]$Hash) {
    if (!(Test-Path -LiteralPath $Path -PathType Leaf)) { throw "Missing file: $Path" }
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() -ne $Hash) { throw "SHA256 mismatch: $Path" }
}
try {
    foreach ($rel in $expected.Keys) { Check-Hash (Join-Path $root $rel) $expected[$rel] }
    if (!$Target) {
        $default = Join-Path $env:ProgramFiles 'Opsis - Desktop Customization'
        $Target = Read-Host "OPSIS installation folder (Enter for $default)"
        if (!$Target) { $Target = $default }
    }
    $Target = [IO.Path]::GetFullPath($Target.Trim('"'))
    if (!(Test-Path -LiteralPath (Join-Path $Target 'Opsis.exe') -PathType Leaf)) { throw "OPSIS host not found in $Target. No changes were made." }
    $admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    if (!$admin) {
        $exe = Join-Path $PSHOME 'powershell.exe'
        $args = '-NoProfile -ExecutionPolicy Bypass -File "' + $PSCommandPath + '" -Target "' + $Target + '"'
        $p = Start-Process -FilePath $exe -Verb RunAs -ArgumentList $args -Wait -PassThru
        exit $p.ExitCode
    }
    if (Get-Process -Name 'Opsis' -ErrorAction SilentlyContinue) { throw 'Close OPSIS completely before installing the wallpapers; then run the installer again.' }
    $folder = Join-Path $Target 'wallpapers\packs\opsis-100\opsis-christmas-spectrum'
    $manifestPath = Join-Path $folder 'opsis-wallpaper.json'
    $staticPath = Join-Path $Target 'wallpapers\packs\opsis-100\opsis-christmas-spectrum-static\opsis-wallpaper.json'
    # The validated base installer installs the complete pack and retains the static wallpaper.
    # For an existing compatible 1.4.5 installation, do not reinstall or disturb other assets.
    $registry = @('HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\{6B53AD88-5B18-4EC3-9A2F-B2AB14408E05}_is1','HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\{6B53AD88-5B18-4EC3-9A2F-B2AB14408E05}_is1')
    $existing145 = $false
    foreach ($key in $registry) {
        $r = Get-ItemProperty -LiteralPath $key -ErrorAction SilentlyContinue
        if ($r -and $r.DisplayVersion -eq '1.4.5' -and $r.InstallLocation -and ($r.InstallLocation.TrimEnd('\') -ieq $Target.TrimEnd('\')) -and (Test-Path -LiteralPath $manifestPath) -and (Test-Path -LiteralPath $staticPath)) { $existing145 = $true }
    }
    if (!$existing145) {
        $installer = Join-Path $root 'OpsisWallpapers-Compatible-1.4.5-REVIEW.exe'
        $p = Start-Process -FilePath $installer -ArgumentList ('/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="' + $Target + '"') -Wait -PassThru
        if ($p.ExitCode -ne 0) { throw "Base installer failed: $($p.ExitCode). Christmas was not replaced." }
    }
    if (!(Test-Path -LiteralPath $staticPath)) { throw 'Expected static Christmas wallpaper missing; refusing overlay.' }
    $m = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
    if ($m.WallpaperId -ne 'opsis-christmas-spectrum') { throw 'Unexpected wallpaper identity; refusing overlay.' }
    foreach ($newId in @('opsis-volos-lantern-spectrum','opsis-cinematic-mechanical-time')) {
        $existing = Join-Path (Split-Path -Parent $folder) $newId
        if (Test-Path -LiteralPath $existing) {
            foreach ($name in @('wallpaper.webm','poster.webp','index.html','opsis-wallpaper.json')) {
                Check-Hash (Join-Path $existing $name) $expected[('payload\' + $newId + '\' + $name)]
            }
        }
    }
    $video = Join-Path $folder 'wallpaper.webm'; $poster = Join-Path $folder 'poster.webp'
    if (!(Test-Path -LiteralPath $video -PathType Leaf) -or !(Test-Path -LiteralPath $poster -PathType Leaf)) { throw 'Existing wallpaper media missing; refusing overlay.' }
    $id = [Guid]::NewGuid().ToString('N'); $vnew = "$video.$id.new"; $pnew = "$poster.$id.new"; $vbak = "$video.$id.bak"; $pbak = "$poster.$id.bak"
    $vreplaced = $false; $preplaced = $false; $committed = $false
    try {
        Copy-Item -LiteralPath (Join-Path $root 'payload\wallpaper.webm') -Destination $vnew
        Copy-Item -LiteralPath (Join-Path $root 'payload\poster.webp') -Destination $pnew
        Check-Hash $vnew $expected['payload\wallpaper.webm']; Check-Hash $pnew $expected['payload\poster.webp']
        [IO.File]::Replace($vnew,$video,$vbak,$true); $vreplaced = $true
        [IO.File]::Replace($pnew,$poster,$pbak,$true); $preplaced = $true
        Check-Hash $video $expected['payload\wallpaper.webm']; Check-Hash $poster $expected['payload\poster.webp']; $committed = $true
    } catch {
        if ($preplaced -and (Test-Path -LiteralPath $pbak)) { [IO.File]::Replace($pbak,$poster,$null,$true) }
        if ($vreplaced -and (Test-Path -LiteralPath $vbak)) { [IO.File]::Replace($vbak,$video,$null,$true) }
        throw
    } finally {
        foreach($f in @($vnew,$pnew)) { if(Test-Path -LiteralPath $f) { Remove-Item -LiteralPath $f -Force -ErrorAction SilentlyContinue } }
        if ($committed) { foreach($f in @($vbak,$pbak)) { if(Test-Path -LiteralPath $f) { Remove-Item -LiteralPath $f -Force -ErrorAction SilentlyContinue } } }
    }
    $volosName = 'opsis-volos-lantern-spectrum'
    $volos = Join-Path (Split-Path -Parent $folder) $volosName
    $sourceVolos = Join-Path $root ('payload\' + $volosName)
    $volosStage = Join-Path $Target ('.opsis-volos-stage-' + [Guid]::NewGuid().ToString('N'))
    $volosFiles = @('wallpaper.webm','poster.webp','index.html','opsis-wallpaper.json')
    if (Test-Path -LiteralPath $volos) {
        foreach ($name in $volosFiles) { Check-Hash (Join-Path $volos $name) $expected[('payload\' + $volosName + '\' + $name)] }
    } else {
        try {
            New-Item -ItemType Directory -Path $volosStage | Out-Null
            foreach ($name in $volosFiles) {
                Copy-Item -LiteralPath (Join-Path $sourceVolos $name) -Destination (Join-Path $volosStage $name)
                Check-Hash (Join-Path $volosStage $name) $expected[('payload\' + $volosName + '\' + $name)]
            }
            [IO.Directory]::Move($volosStage,$volos)
        } finally {
            if (Test-Path -LiteralPath $volosStage) { Remove-Item -LiteralPath $volosStage -Recurse -Force }
        }
    }
    Write-Host 'Volos Lantern Spectrum V7 installed and SHA256 verified.'
    $mechanicalName = 'opsis-cinematic-mechanical-time'
    $mechanical = Join-Path (Split-Path -Parent $folder) $mechanicalName
    $sourceMechanical = Join-Path $root ('payload\' + $mechanicalName)
    $mechanicalStage = Join-Path $Target ('.opsis-mechanical-stage-' + [Guid]::NewGuid().ToString('N'))
    $mechanicalFiles = @('wallpaper.webm','poster.webp','index.html','opsis-wallpaper.json')
    if (Test-Path -LiteralPath $mechanical) {
        foreach ($name in $mechanicalFiles) { Check-Hash (Join-Path $mechanical $name) $expected[('payload\' + $mechanicalName + '\' + $name)] }
    } else {
        try {
            New-Item -ItemType Directory -Path $mechanicalStage | Out-Null
            foreach ($name in $mechanicalFiles) {
                Copy-Item -LiteralPath (Join-Path $sourceMechanical $name) -Destination (Join-Path $mechanicalStage $name)
                Check-Hash (Join-Path $mechanicalStage $name) $expected[('payload\' + $mechanicalName + '\' + $name)]
            }
            [IO.Directory]::Move($mechanicalStage,$mechanical)
        } finally {
            if (Test-Path -LiteralPath $mechanicalStage) { Remove-Item -LiteralPath $mechanicalStage -Recurse -Force }
        }
    }
    Write-Host 'Mechanical Time R2 installed and SHA256 verified.'
    Write-Host 'Christmas Spectrum V6 installed and SHA256 verified. Existing wallpaper ID and static variant retained.'
    exit 0
} catch { Write-Host $_.Exception.Message -ForegroundColor Red; exit 1 }
