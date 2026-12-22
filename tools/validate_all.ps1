param([switch]$SkipGameSmoke)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    python tools/release.py --validate-only
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    $scripts = @(Get-ChildItem -Path $root -Filter '*.ps1' -Recurse -File | Where-Object { $_.FullName -notmatch '[\\/]\.git[\\/]' } | Sort-Object FullName)
    if ($scripts.Count -eq 0) { throw 'no PowerShell scripts found' }
    $failed = $false
    foreach ($script in $scripts) {
        $tokens = $null; $errors = $null
        [void][System.Management.Automation.Language.Parser]::ParseFile($script.FullName, [ref]$tokens, [ref]$errors)
        if ($errors -and $errors.Count -gt 0) {
            $failed = $true
            $errors | ForEach-Object { Write-Host ("ps parse FAIL " + $script.FullName + ":" + $_.Extent.StartLineNumber + " " + $_.Message) }
        }
    }
    if ($failed) { exit 1 }
    Write-Host 'PowerShell AST parse ok'
    if (-not $SkipGameSmoke) {
        powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'tools/game_smoke.ps1')
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        Write-Host 'game_smoke dry-run ok'
    }
    Write-Host 'ALL VALIDATION CHECKS PASSED'
} finally { Pop-Location }
