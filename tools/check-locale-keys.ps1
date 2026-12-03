<#
  Checks that every language file of an app has EXACTLY the same keys (and the same {0} placeholders) as the reference language.
  Works for any app of the family: flat JSON files  { "key": "text" }.

    powershell -File check-locale-keys.ps1 -Folder C:\path\to\locales -Pattern "*.json" -Reference en-US
    powershell -File check-locale-keys.ps1 -Folder src\Opsis.UI\Locales -Pattern "common.*.json" -Reference en

  Exit code 0 = all equal, 1 = differences (listed), 2 = bad input. Reads files only.
#>
param(
    [Parameter(Mandatory = $true)][string]$Folder,
    [string]$Pattern = "*.json",
    [Parameter(Mandatory = $true)][string]$Reference
)

$files = Get-ChildItem -Path $Folder -Filter $Pattern -File
if ($files.Count -lt 2) { Write-Error "Need at least two files in $Folder matching $Pattern"; exit 2 }

function Read-Keys($file) {
    $obj = Get-Content -Raw -Encoding UTF8 $file.FullName | ConvertFrom-Json
    $map = @{}
    foreach ($p in $obj.PSObject.Properties) { $map[$p.Name] = [string]$p.Value }
    return $map
}
function Placeholders([string]$text) {
    return ([regex]::Matches($text, '\{\d+\}') | ForEach-Object { $_.Value } | Sort-Object -Unique) -join ','
}

$ref = $files | Where-Object { $_.BaseName -eq $Reference -or $_.BaseName -like "*.$Reference" } | Select-Object -First 1
if (-not $ref) { Write-Error "Reference language '$Reference' not found"; exit 2 }
$refKeys = Read-Keys $ref
$bad = 0
foreach ($f in $files) {
    if ($f.FullName -eq $ref.FullName) { continue }
    $keys = Read-Keys $f
    $missing = $refKeys.Keys | Where-Object { -not $keys.ContainsKey($_) }
    $extra = $keys.Keys | Where-Object { -not $refKeys.ContainsKey($_) }
    $ph = $refKeys.Keys | Where-Object { $keys.ContainsKey($_) -and (Placeholders $refKeys[$_]) -ne (Placeholders $keys[$_]) }
    if ($missing -or $extra -or $ph) {
        $bad++
        Write-Host "$($f.Name): missing [$($missing -join ', ')] extra [$($extra -join ', ')] placeholder-mismatch [$($ph -join ', ')]"
    }
}
if ($bad -eq 0) { Write-Host "OK: $($files.Count) files, $($refKeys.Count) keys each"; exit 0 }
exit 1
