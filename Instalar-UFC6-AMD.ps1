<#
.SYNOPSIS
    Portable installer / updater helper for the UFC 6 KytyPS5 AMD RDNA1 package.

.DESCRIPTION
    Works from the extracted Release ZIP folder without administrator rights.
    It verifies that the runtime files are present, and can optionally:
      - check the latest GitHub release (read-only, version and URL only),
      - create a Desktop shortcut to Iniciar-UFC6-AMD.cmd,
      - delete only the known runtime cache/log folders after confirmation,
      - remove the shortcut created by this helper (optionally with caches).

    Safety:
      - never requests elevation and never touches system folders or the registry;
      - never downloads, extracts or executes release assets automatically;
      - never launches the game or touches game dumps;
      - destructive actions (cache deletion, shortcut removal) ask for confirmation;
      - -DryRun prints planned actions without changing anything, without prompts
        and without network access.

    Compatible with Windows PowerShell 5.1 and PowerShell 7+.
#>
[CmdletBinding()]
param(
    [switch]$CheckUpdate,
    [switch]$CreateShortcut,
    [switch]$CleanCaches,
    [switch]$Uninstall,
    [switch]$DryRun,
    [switch]$Help,
    [string]$DesktopDir = ''
)

$ErrorActionPreference = 'Continue'

$root = $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($root)) {
    $root = Split-Path -Parent $MyInvocation.MyCommand.Definition
}
if ([string]::IsNullOrWhiteSpace($root)) {
    Write-Host '[ERRO] Nao foi possivel determinar a pasta do helper / Could not determine helper folder.'
    exit 1
}
$root = [System.IO.Path]::GetFullPath($root)

$releasePageUrl = 'https://github.com/fernando053/kyty-ufc6-amd-rdna1/releases/latest'
$releaseApiUrl = 'https://api.github.com/repos/fernando053/kyty-ufc6-amd-rdna1/releases/latest'
$shortcutName = 'UFC 6 - KytyPS5 AMD RDNA1.lnk'
$shortcutTarget = [System.IO.Path]::Combine($root, 'Iniciar-UFC6-AMD.cmd')

$runtimeFiles = @(
    'kyty_emulator.exe',
    'UFC6-Launcher.exe',
    'jogar.ps1',
    'Iniciar-UFC6-AMD.cmd',
    'shader_map.json',
    'ufc6-visual-01.004.json',
    'ufc6-visual-01.004.performance.json',
    'ufc6-visual-01.004.quality08.json',
    'ufc6-visual-01.004.quality09.json',
    'ufc6-visual-01.004.quality10.json',
    'rdna1\ufc6_barycentric_layer.json',
    'rdna1\ufc6_barycentric_layer.dll'
)
$runtimeDirs = @('shaders', 'fsr')

# Only these folders (direct children of the package folder) may be deleted by -CleanCaches.
$cacheDirNames = @(
    '_Logs',
    '_PipelineCache',
    '_TempData',
    '_SaveData',
    '_Textures',
    '_DownloadData',
    '_Diagnostics'
)

function Join-RootPath {
    param([string]$RelativePath)
    return [System.IO.Path]::Combine($root, $RelativePath)
}

function Get-LocalVersion {
    $p = Join-RootPath 'version.txt'
    if (Test-Path -LiteralPath $p -PathType Leaf) {
        try {
            $line = Get-Content -LiteralPath $p -TotalCount 1 -Encoding UTF8 -ErrorAction Stop
            if ($null -ne $line -and ([string]$line).Trim().Length -gt 0) {
                return ([string]$line).Trim()
            }
        } catch { }
    }
    return ''
}

function Get-VersionTag {
    param([string]$VersionText)
    if ([string]::IsNullOrWhiteSpace($VersionText)) { return '' }
    $t = $VersionText.Trim()
    if ($t -match '^(v[^\s]+)') { return [string]$Matches[1] }
    if ($t -match '^([0-9][^\s]*)') { return 'v' + [string]$Matches[1] }
    return $t
}

function Get-MissingRuntime {
    $missing = New-Object System.Collections.Generic.List[string]
    foreach ($rel in $runtimeFiles) {
        $p = Join-RootPath $rel
        if (-not (Test-Path -LiteralPath $p -PathType Leaf)) {
            $missing.Add($rel)
        }
    }
    foreach ($rel in $runtimeDirs) {
        $p = Join-RootPath $rel
        if (-not (Test-Path -LiteralPath $p -PathType Container)) {
            $missing.Add($rel + '\')
        }
    }
    $shaderDir = Join-RootPath 'shaders'
    if (Test-Path -LiteralPath $shaderDir -PathType Container) {
        $spv = @(Get-ChildItem -LiteralPath $shaderDir -Filter '*.spv' -File -ErrorAction SilentlyContinue)
        if ($spv.Count -eq 0) {
            $missing.Add('shaders\*.spv')
        }
    }
    return $missing
}

function Get-ShortcutDirectory {
    if (-not [string]::IsNullOrWhiteSpace($DesktopDir)) {
        return [System.IO.Path]::GetFullPath($DesktopDir)
    }
    $desktop = [Environment]::GetFolderPath('Desktop')
    if ([string]::IsNullOrWhiteSpace($desktop)) {
        $desktop = [Environment]::GetFolderPath('DesktopDirectory')
    }
    if ([string]::IsNullOrWhiteSpace($desktop)) {
        throw 'Pasta Desktop nao encontrada / Desktop folder not found.'
    }
    return [System.IO.Path]::GetFullPath($desktop)
}

function Get-ShortcutPath {
    return [System.IO.Path]::Combine((Get-ShortcutDirectory), $shortcutName)
}

function Get-ShortcutInfo {
    param([string]$ShortcutPath)
    $info = [pscustomobject]@{
        Exists           = $false
        TargetPath       = ''
        WorkingDirectory = ''
        Matches          = $false
    }
    if (-not (Test-Path -LiteralPath $ShortcutPath -PathType Leaf)) {
        return $info
    }
    $info.Exists = $true
    $shell = $null
    try {
        $shell = New-Object -ComObject WScript.Shell
        $sc = $shell.CreateShortcut($ShortcutPath)
        $target = [string]$sc.TargetPath
        if (-not [string]::IsNullOrWhiteSpace($target)) {
            $info.TargetPath = $target
            try {
                $fullTarget = [System.IO.Path]::GetFullPath($target)
                $fullExpected = [System.IO.Path]::GetFullPath($shortcutTarget)
                $info.Matches = [string]::Equals($fullTarget, $fullExpected, [System.StringComparison]::OrdinalIgnoreCase)
            } catch {
                $info.Matches = $false
            }
        }
        $info.WorkingDirectory = [string]$sc.WorkingDirectory
    } catch {
        # Keep Exists = true and Matches = false: unknown shortcuts are never deleted.
    } finally {
        if ($null -ne $shell) {
            try { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($shell) } catch { }
        }
    }
    return $info
}

function New-DesktopShortcut {
    param([string]$ShortcutPath)
    $desktop = Split-Path -Parent $ShortcutPath
    if (-not [string]::IsNullOrWhiteSpace($desktop) -and -not (Test-Path -LiteralPath $desktop -PathType Container)) {
        [void][System.IO.Directory]::CreateDirectory($desktop)
    }
    $shell = $null
    try {
        $shell = New-Object -ComObject WScript.Shell
        $sc = $shell.CreateShortcut($ShortcutPath)
        $sc.TargetPath = $shortcutTarget
        $sc.WorkingDirectory = $root
        $sc.Description = 'UFC 6 - KytyPS5 AMD RDNA1 (portable)'
        $launcher = Join-RootPath 'UFC6-Launcher.exe'
        if (Test-Path -LiteralPath $launcher -PathType Leaf) {
            $sc.IconLocation = $launcher + ',0'
        }
        $sc.Save()
    } finally {
        if ($null -ne $shell) {
            try { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($shell) } catch { }
        }
    }
}

function Read-Confirmation {
    param([string]$Prompt)
    try {
        $answer = Read-Host $Prompt
    } catch {
        return $false
    }
    if ($null -eq $answer) { return $false }
    $a = ([string]$answer).Trim().ToLowerInvariant()
    return ($a -eq 'y' -or $a -eq 'yes' -or $a -eq 's' -or $a -eq 'sim')
}

function Get-CacheTargets {
    $targets = @()
    foreach ($name in $cacheDirNames) {
        $p = Join-RootPath $name
        if (-not (Test-Path -LiteralPath $p -PathType Container)) { continue }
        $isLink = $false
        try {
            $item = Get-Item -LiteralPath $p -Force -ErrorAction Stop
            if (($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) {
                $isLink = $true
            }
        } catch {
            $isLink = $true
        }
        $targets += [pscustomobject]@{
            Name   = $name
            Path   = $p
            IsLink = $isLink
        }
    }
    return $targets
}

function Invoke-CacheCleanup {
    $targets = @(Get-CacheTargets)
    if ($targets.Count -eq 0) {
        Write-Host '[INFO] Nenhuma pasta de cache encontrada / No cache folders found. Nada a apagar / Nothing to delete.'
        return $true
    }

    $deletable = @()
    foreach ($t in $targets) {
        if ($t.IsLink) {
            Write-Host ('[AVISO] Ignorado (link/reparse point) / [SKIP] Skipped (link/reparse point): ' + $t.Path)
        } else {
            $deletable += $t
        }
    }
    if ($deletable.Count -eq 0) {
        Write-Host '[INFO] Nada seguro para apagar / Nothing safe to delete.'
        return $true
    }

    if ($DryRun) {
        foreach ($t in $deletable) {
            Write-Host ('[DryRun] Seria apagado / Would delete: ' + $t.Path)
        }
        Write-Host '[DryRun] Caches nao foram alteradas / Caches were not changed.'
        return $true
    }

    Write-Host ''
    Write-Host 'Pastas de cache a apagar / Cache folders to delete (apenas estas / only these):'
    foreach ($t in $deletable) {
        $note = ''
        if ($t.Name -eq '_SaveData') {
            $note = '  <-- pode conter saves do jogo / may contain game saves'
        }
        Write-Host ('  - ' + $t.Path + $note)
    }
    Write-Host ''
    if (-not (Read-Confirmation 'Apagar estas pastas de cache? / Delete these cache folders? [y/N] ')) {
        Write-Host '[INFO] Cancelado / Cancelled. Nada foi apagado / Nothing was deleted.'
        return $true
    }

    $ok = $true
    foreach ($t in $deletable) {
        try {
            Remove-Item -LiteralPath $t.Path -Recurse -Force -ErrorAction Stop
            Write-Host ('[OK] Apagado / Deleted: ' + $t.Path)
        } catch {
            $ok = $false
            Write-Host ('[ERRO] Nao foi possivel apagar / Could not delete: ' + $t.Path + ' - ' + $_.Exception.Message)
        }
    }
    return $ok
}

function Invoke-CreateShortcut {
    try {
        $lnk = Get-ShortcutPath
    } catch {
        Write-Host ('[ERRO] ' + $_.Exception.Message)
        return $false
    }
    if (-not (Test-Path -LiteralPath $shortcutTarget -PathType Leaf)) {
        Write-Host ('[ERRO] Iniciar-UFC6-AMD.cmd nao encontrado / not found: ' + $shortcutTarget)
        return $false
    }
    $existing = Get-ShortcutInfo $lnk
    if ($DryRun) {
        Write-Host ('[DryRun] Criaria atalho no Desktop / Would create Desktop shortcut: ' + $lnk)
        Write-Host ('[DryRun]   Destino / Target: ' + $shortcutTarget)
        Write-Host ('[DryRun]   Pasta de trabalho / Working dir: ' + $root)
        if ($existing.Exists -and -not $existing.Matches) {
            Write-Host ('[DryRun]   Nota / Note: atalho existente aponta para outro destino e seria substituido / existing shortcut points elsewhere and would be replaced: ' + $existing.TargetPath)
        }
        return $true
    }
    if ($existing.Exists -and -not $existing.Matches) {
        Write-Host ('[AVISO] Atalho existente aponta para outro destino e sera substituido / [WARN] Existing shortcut points elsewhere and will be replaced: ' + $existing.TargetPath)
    }
    try {
        New-DesktopShortcut -ShortcutPath $lnk
        Write-Host ('[OK] Atalho criado / Shortcut created: ' + $lnk)
        Write-Host ('     Destino / Target: ' + $shortcutTarget)
        return $true
    } catch {
        Write-Host ('[ERRO] Nao foi possivel criar o atalho / Could not create shortcut: ' + $_.Exception.Message)
        return $false
    }
}

function Invoke-UninstallShortcut {
    try {
        $lnk = Get-ShortcutPath
    } catch {
        Write-Host ('[ERRO] ' + $_.Exception.Message)
        return $false
    }
    $info = Get-ShortcutInfo $lnk
    if ($DryRun) {
        if (-not $info.Exists) {
            Write-Host ('[DryRun] Atalho nao existe (nada a remover) / Shortcut not found (nothing to remove): ' + $lnk)
            return $true
        }
        if ($info.Matches) {
            Write-Host ('[DryRun] Seria removido o atalho / Would remove shortcut: ' + $lnk)
            Write-Host ('[DryRun]   Destino / Target: ' + $info.TargetPath)
        } else {
            Write-Host ('[DryRun] Atalho existe mas aponta para outro destino; nao seria removido / Shortcut exists but targets another path; would not be removed: ' + $lnk)
            if ($info.TargetPath) {
                Write-Host ('[DryRun]   Destino actual / Current target: ' + $info.TargetPath)
            }
        }
        return $true
    }
    if (-not $info.Exists) {
        Write-Host ('[INFO] Atalho nao encontrado (nada a remover) / Shortcut not found (nothing to remove): ' + $lnk)
        return $true
    }
    if (-not $info.Matches) {
        Write-Host ('[AVISO] O atalho nao aponta para este pacote; nao sera removido / [WARN] Shortcut does not target this package; leaving it untouched: ' + $lnk)
        if ($info.TargetPath) {
            Write-Host ('  Destino actual / Current target: ' + $info.TargetPath)
        }
        Write-Host ('  Esperado / Expected: ' + $shortcutTarget)
        return $true
    }
    Write-Host ('Atalho a remover / Shortcut to remove: ' + $lnk)
    Write-Host ('Destino / Target: ' + $info.TargetPath)
    if (-not (Read-Confirmation 'Remover este atalho do Desktop? / Remove this Desktop shortcut? [y/N] ')) {
        Write-Host '[INFO] Cancelado / Cancelled. Atalho mantido / Shortcut kept.'
        return $true
    }
    try {
        Remove-Item -LiteralPath $lnk -Force -ErrorAction Stop
        Write-Host ('[OK] Atalho removido / Shortcut removed: ' + $lnk)
        return $true
    } catch {
        Write-Host ('[ERRO] Nao foi possivel remover o atalho / Could not remove shortcut: ' + $_.Exception.Message)
        return $false
    }
}

function Invoke-UpdateCheck {
    $localVersion = Get-LocalVersion
    $localVersionText = $localVersion
    if ([string]::IsNullOrWhiteSpace($localVersionText)) {
        $localVersionText = '(version.txt em falta / missing)'
    }

    if ($DryRun) {
        Write-Host ('[DryRun] Consultaria a API GitHub (somente leitura) / Would query GitHub API (read-only): ' + $releaseApiUrl)
        Write-Host ('[DryRun] Pagina de releases / Releases page: ' + $releasePageUrl)
        Write-Host ('[DryRun] Versao local / Local version: ' + $localVersionText)
        Write-Host '[DryRun] Mostraria apenas versao e URL; sem download nem execucao / Would show version and URL only; no download or execution.'
        return $true
    }

    try {
        try {
            [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        } catch { }
        $headers = @{
            'User-Agent' = 'UFC6-AMD-RDNA1-Portable-Helper'
            'Accept'     = 'application/vnd.github+json'
        }
        $release = Invoke-RestMethod -Uri $releaseApiUrl -Headers $headers -TimeoutSec 15 -ErrorAction Stop

        $tag = ''
        $name = ''
        $url = ''
        if ($null -ne $release) {
            if ($null -ne $release.PSObject.Properties['tag_name']) { $tag = [string]$release.tag_name }
            if ($null -ne $release.PSObject.Properties['name']) { $name = [string]$release.name }
            if ($null -ne $release.PSObject.Properties['html_url']) { $url = [string]$release.html_url }
        }
        if ([string]::IsNullOrWhiteSpace($url)) { $url = $releasePageUrl }

        Write-Host '--- Actualizacoes / Updates (somente leitura / read-only) ---'
        Write-Host ('Versao local / Local version: ' + $localVersionText)
        if (-not [string]::IsNullOrWhiteSpace($tag)) {
            Write-Host ('Ultima release / Latest release: ' + $tag)
        } else {
            Write-Host 'Ultima release / Latest release: (tag em falta / missing)'
        }
        if (-not [string]::IsNullOrWhiteSpace($name) -and $name -ne $tag) {
            Write-Host ('Nome / Name: ' + $name)
        }
        Write-Host ('URL: ' + $url)

        $localTag = Get-VersionTag $localVersion
        if (-not [string]::IsNullOrWhiteSpace($localTag) -and -not [string]::IsNullOrWhiteSpace($tag)) {
            if ([string]::Equals($localTag, $tag, [System.StringComparison]::OrdinalIgnoreCase)) {
                Write-Host ('[OK] A versao local parece igual a ultima release / Local version matches the latest release tag (' + $tag + ').')
            } else {
                Write-Host ('[AVISO] A versao local (' + $localTag + ') difere da ultima release (' + $tag + '). Compara na pagina / Local tag differs from latest; compare on the release page.')
            }
        }
        Write-Host 'Nada foi descarregado ou executado por este helper / Nothing was downloaded or executed by this helper.'
        Write-Host 'Para actualizar: descarrega o ZIP manualmente, extrai para uma pasta nova e corre -CreateShortcut / To update: download the ZIP manually, extract to a new folder and run -CreateShortcut.'
        return $true
    } catch {
        Write-Host ('[AVISO] Nao foi possivel verificar actualizacoes / [WARN] Could not check for updates: ' + $_.Exception.Message)
        Write-Host ('Abre manualmente / Open manually: ' + $releasePageUrl)
        return $false
    }
}

function Show-Usage {
    Write-Host ''
    Write-Host 'UFC 6 - KytyPS5 AMD RDNA1 - Instalar / Portable helper (sem admin / no admin)'
    Write-Host ''
    Write-Host 'Uso / Usage:'
    Write-Host '  Instalar-UFC6-AMD.cmd'
    Write-Host '  Instalar-UFC6-AMD.cmd -DryRun'
    Write-Host '  Instalar-UFC6-AMD.cmd -CheckUpdate'
    Write-Host '  Instalar-UFC6-AMD.cmd -CreateShortcut'
    Write-Host '  Instalar-UFC6-AMD.cmd -CleanCaches'
    Write-Host '  Instalar-UFC6-AMD.cmd -Uninstall'
    Write-Host '  Instalar-UFC6-AMD.cmd -Uninstall -CleanCaches'
    Write-Host '  powershell -NoProfile -ExecutionPolicy Bypass -File Instalar-UFC6-AMD.ps1 -DryRun'
    Write-Host ''
    Write-Host 'Opcoes / Options:'
    Write-Host '  -DryRun          Mostra o que faria sem alterar nada (sem rede, sem perguntas) / Print planned actions without changes (no network, no prompts).'
    Write-Host '  -CheckUpdate     Consulta a API GitHub releases/latest (somente leitura) e mostra versao/URL / Read-only GitHub releases/latest lookup; shows version/URL only.'
    Write-Host '  -CreateShortcut  Cria um atalho no Desktop para Iniciar-UFC6-AMD.cmd / Creates a Desktop shortcut to Iniciar-UFC6-AMD.cmd.'
    Write-Host '  -CleanCaches     Apaga apenas as pastas de cache/log apos confirmacao / Deletes only the cache/log folders after confirmation.'
    Write-Host '  -Uninstall       Remove o atalho criado por este helper (opcionalmente com -CleanCaches) / Removes the shortcut created by this helper (optionally with -CleanCaches).'
    Write-Host '  -DesktopDir <p>  Opcional: pasta alternativa para o atalho (avancado/testes) / Optional: alternate shortcut folder (advanced/tests).'
    Write-Host '  -Help            Mostra esta ajuda / Show this help.'
    Write-Host ''
    Write-Host 'Pastas de cache alvo / Target cache folders (only these, inside the package folder):'
    Write-Host ('  ' + ($cacheDirNames -join ', '))
    Write-Host ''
    Write-Host 'Seguranca / Safety:'
    Write-Host '  - Nao precisa de administrador; nao altera o registo nem pastas do sistema / No admin; no registry or system folder changes.'
    Write-Host '  - Nunca descarrega nem executa actualizacoes automaticamente / Never downloads or executes updates automatically.'
    Write-Host '  - Nunca arranca o jogo nem toca nos dumps do jogo / Never launches the game and never touches game dumps.'
    Write-Host '  - _SaveData pode conter saves; apagar caches e sempre confirmado / _SaveData may contain saves; cache deletion always asks first.'
    Write-Host ''
}

# --- Entry point -------------------------------------------------------------

if ($Help) {
    Show-Usage
    exit 0
}

if ($CreateShortcut -and $Uninstall) {
    Write-Host '[ERRO] -CreateShortcut e -Uninstall nao podem ser usados juntos / cannot be used together.'
    Write-Host 'Ajuda / Help: Instalar-UFC6-AMD.cmd -Help'
    exit 1
}

$missing = @(Get-MissingRuntime)
if ($missing.Count -gt 0) {
    Write-Host ''
    Write-Host 'UFC 6 - KytyPS5 AMD RDNA1 - Instalar / Portable helper'
    Write-Host ('Pasta / Folder: ' + $root)
    Write-Host ''
    Write-Host ('[ERRO] Faltam ficheiros de runtime / Missing runtime files (' + $missing.Count + '):')
    foreach ($m in $missing) {
        Write-Host ('  - ' + $m)
    }
    Write-Host ''
    Write-Host 'Esta pasta nao parece ser o ZIP da release extraido / This folder does not look like an extracted Release ZIP.'
    Write-Host ('1. Descarrega o ZIP da release / Download the Release ZIP: ' + $releasePageUrl)
    Write-Host '2. Extrai tudo com "Extract All" para uma pasta nova (nao executes nada de dentro do ZIP) / Extract All into a new folder (do not run from inside the ZIP).'
    Write-Host '3. Mantem todos os ficheiros juntos e corre este helper de novo / Keep all files together and run this helper again.'
    Write-Host 'Nota / Note: GitHub "Code > Download ZIP" so tem scripts/configs/fonte, sem runtime / has only scripts, configs and source, no runtime.'
    exit 1
}

$localVersion = Get-LocalVersion
$localVersionText = $localVersion
if ([string]::IsNullOrWhiteSpace($localVersionText)) {
    $localVersionText = '(version.txt em falta / missing)'
}

Write-Host ''
Write-Host 'UFC 6 - KytyPS5 AMD RDNA1 - Instalar / Portable helper'
Write-Host ('Pasta / Folder: ' + $root)
Write-Host ('Versao local / Local version: ' + $localVersionText)
Write-Host 'Runtime: OK (emulador, launcher, layer, shaders, FSR e presets visuais encontrados / emulator, launcher, layer, shaders, FSR and visual presets found)'
if ($DryRun) {
    Write-Host 'Modo -DryRun: nada sera alterado, sem rede e sem perguntas / DryRun: nothing will be changed, no network, no prompts.'
}
Write-Host ''

if (-not ($CheckUpdate -or $CreateShortcut -or $CleanCaches -or $Uninstall)) {
    Write-Host '[INFO] Nenhuma acao pedida / No action requested. A pasta parece pronta / The folder looks ready.'
    Write-Host 'Usa / Use -CheckUpdate, -CreateShortcut, -CleanCaches, -Uninstall ou -Help para ver as opcoes / or -Help for all options.'
    Write-Host 'Sugestao / Tip: corre -DryRun para ver o plano sem alterar nada / run -DryRun to preview without changes.'
    exit 0
}

$ok = $true

if ($Uninstall) {
    if (-not (Invoke-UninstallShortcut)) { $ok = $false }
}
if ($CreateShortcut) {
    if (-not (Invoke-CreateShortcut)) { $ok = $false }
}
if ($CleanCaches) {
    if (-not (Invoke-CacheCleanup)) { $ok = $false }
}
if ($CheckUpdate) {
    if (-not (Invoke-UpdateCheck)) { $ok = $false }
}

Write-Host ''
if ($ok) {
    if ($DryRun) {
        Write-Host '[DryRun] Concluido sem alteracoes / Done, nothing was changed.'
    } else {
        Write-Host '[OK] Concluido / Done. Sem direitos de administrador / No admin rights used.'
    }
    exit 0
}

Write-Host '[ERRO] Uma ou mais acoes falharam / One or more actions failed.'
exit 1
