param([string]$OutDir = '')
$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
if (-not $OutDir) { $OutDir = Join-Path $root '_Diagnostics' }
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$work = Join-Path $OutDir "diag_$stamp"
New-Item -ItemType Directory -Force -Path $work | Out-Null
$report = Join-Path $work 'system.txt'
$gpu = (Get-CimInstance Win32_VideoController | ForEach-Object { "$($_.Name) | driver=$($_.DriverVersion) | vram=$($_.AdapterRAM)" }) -join "`n"
$os = Get-CimInstance Win32_OperatingSystem | ForEach-Object { "$($_.Caption) $($_.Version) build=$($_.BuildNumber)" }
$cpu = (Get-CimInstance Win32_Processor | Select-Object -First 1).Name
@("OS: $os", "CPU: $cpu", "GPU:`n$gpu", "Node/PS: $($PSVersionTable.PSVersion)", "Game-dir present: $(Test-Path (Join-Path $root 'game-dir.txt'))",
  "Runtime present: $(Test-Path (Join-Path $root 'kyty_emulator.exe'))", "",
  "KYTY/VK env:", ((Get-ChildItem Env: | Where-Object { $_.Name -match '^(KYTY|VK|FSR|DXVK)' } | Sort-Object Name | ForEach-Object { "$($_.Name)=$($_.Value)" }) -join "`n")) |
  Set-Content -Encoding UTF8 $report
$logs = Join-Path $root '_Logs'
if (Test-Path $logs) {
    Get-ChildItem $logs -Filter '*.log' | Sort-Object LastWriteTime -Descending | Select-Object -First 3 | ForEach-Object {
        Copy-Item $_.FullName (Join-Path $work $_.Name) -Force
    }
}
$zip = Join-Path $OutDir "diagnose_$stamp.zip"
Compress-Archive -Path (Join-Path $work '*') -DestinationPath $zip -Force
Remove-Item -Recurse -Force $work
Write-Host "Diagnostico criado: $zip"
Write-Host 'Reve o zip antes de publicar (pode conter caminhos do teu PC); nao envies dumps/chaves.'
