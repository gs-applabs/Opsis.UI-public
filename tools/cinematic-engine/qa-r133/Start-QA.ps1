param([ValidateSet('all','cpu','amd')][string]$Scope = 'all')
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
Set-Location $root
$stamp = (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + [Guid]::NewGuid().ToString('N').Substring(0,8)
$out = Join-Path $root "QA-RESULTS\$stamp"
New-Item -ItemType Directory -Path $out -Force | Out-Null
$zip = Join-Path $root "OPSIS-MEGA-QA-RESULTS-$stamp.zip"
$exitCode = 1
try {
    if ($Scope -ne 'cpu') { try {
        $os = Get-CimInstance Win32_OperatingSystem
        $cards = @(Get-CimInstance Win32_VideoController | ForEach-Object {
            $pci = ''; if ($_.PNPDeviceID -match 'VEN_([0-9A-Fa-f]{4})&DEV_([0-9A-Fa-f]{4})') { $pci = ($Matches[1] + ':' + $Matches[2]).ToLowerInvariant() }
            [ordered]@{ name=$_.Name; driver=$_.DriverVersion; pci=$pci }
        })
        [ordered]@{ os=$os.Caption; build=$os.BuildNumber; totalRAMBytes=([long]$os.TotalVisibleMemorySize*1024); freeRAMBytes=([long]$os.FreePhysicalMemory*1024); adapters=$cards } |
          ConvertTo-Json -Depth 5 | Out-File (Join-Path $out 'windows-inventory.json') -Encoding utf8
    } catch { 'Windows inventory unavailable' | Out-File (Join-Path $out 'inventory-warning.txt') } }
    $candidates = @()
    $py = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($py) {
        $lines = & $py.Source -0p 2>$null
        foreach ($line in $lines) {
            if ($line -match '([A-Za-z]:\\.+?python\.exe)\s*$') { $candidates += $Matches[1] }
        }
    }
    $python = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($python -and $python.Source -notmatch '\\WindowsApps\\') { $candidates += $python.Source }
    foreach ($dir in @(Get-ChildItem (Join-Path $HOME 'Downloads') -Directory -ErrorAction SilentlyContinue | Where-Object Name -like 'OPSIS*')) {
        foreach ($rel in @('.venv\Scripts\python.exe','venv\Scripts\python.exe','python\python.exe','runtime\python.exe','QA-RUNTIME\core-venv\Scripts\python.exe','QA-RUNTIME\Python312\python.exe')) {
            $p = Join-Path $dir.FullName $rel
            if (Test-Path -LiteralPath $p -PathType Leaf) { $candidates += $p }
        }
    }
    $valid = @()
    $inventory=Join-Path $out 'python-candidates.log'
    foreach ($p in ($candidates | Select-Object -Unique)) {
        if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { continue }
        try {
            $v = & $p -I -c "import sys; print(sys.version_info.major*100+sys.version_info.minor)" 2>$null
            Add-Content -LiteralPath $inventory -Value ('Candidate '+($p.Replace($HOME,'<USER_HOME>'))+' version '+$v+' exit '+$LASTEXITCODE) -Encoding UTF8
            if ($LASTEXITCODE -eq 0 -and $v -match '^\d+$' -and [int]$v -ge 311) {
                $valid += $p
            }
        } catch { }
    }
    . (Join-Path $PSScriptRoot 'Prepare-Core.ps1')
    try {
        $ready=Invoke-QACorePrepare $root $out $valid
        $valid=@($ready)+@($valid | Where-Object { $_ -ne $ready })
    } catch { $_.Exception.Message | Out-File (Join-Path $out 'core-bootstrap-error.txt') -Encoding utf8 }
    try { Invoke-QAFFmpegPrepare $root $out } catch { $_.Exception.Message | Out-File (Join-Path $out 'ffmpeg-bootstrap-error.txt') -Encoding utf8 }
    if ($valid.Count -eq 0) { throw 'BLOCKED: Python bootstrap failed; see bootstrap logs.' }
    $env:OPSIS_QA_PYTHONS = ($valid -join [IO.Path]::PathSeparator)
    $runner = Join-Path $PSScriptRoot 'qa.py'
    & $valid[0] -u $runner --out $out --scope $Scope
    $exitCode = $LASTEXITCODE
} catch {
    $_.Exception.Message | Out-File (Join-Path $out 'launcher-error.txt') -Encoding utf8
    Write-Host $_.Exception.Message
} finally {
    # Never archive environments, downloaded weights, or the user's source tree.
    try {
        $items = @(Get-ChildItem -LiteralPath $out -Force)
        if ($items.Count -eq 0) { 'No test output' | Out-File (Join-Path $out 'empty.txt') }
        Compress-Archive -Path (Join-Path $out '*') -DestinationPath $zip -CompressionLevel Optimal
        Write-Host "RESULTS ZIP: $zip"
    } catch { Write-Host "ZIP FAILED. Results directory: $out"; $exitCode = 1 }
}
exit $exitCode
