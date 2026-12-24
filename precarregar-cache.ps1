param(
    [string]$Game = "",
    [int]$ReplayThreads = 8,
    [int]$TimeoutSeconds = 300,
    [ValidateSet('0.5','0.7','0.8','0.9','1.0')][string]$Quality = '1.0',
    [string]$Profile = "",
    [switch]$DryRun
)
$ErrorActionPreference = 'Continue'
$root = $PSScriptRoot
# -Profile sets the quality itself (render.quality): reject an explicit non-default -Quality
# (0.5/0.8/0.9/1.0) to avoid ambiguity. The default 0.7 may still be passed by wrappers; profile wins.
if ($Profile -and $PSBoundParameters.ContainsKey('Quality') -and $Quality -ne '0.7') {
    Write-Host "-Profile e -Quality $Quality nao podem ser combinados: o perfil define a qualidade (0.5/0.7/0.8/0.9/1.0). Usa apenas -Profile."
    exit 1
}

function Get-GameDirFromFile {
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $null }
    try {
        $line = Get-Content -LiteralPath $Path -TotalCount 1 -ErrorAction Stop
        if ($null -eq $line) { return $null }
        $line = $line.Trim() -replace '^["'']|["'']$', ''
        if ($line) { return $line }
    } catch { }
    return $null
}
function Test-GameFolder {
    param([string]$Path)
    if ([string]::IsNullOrWhiteSpace($Path)) { return $false }
    return (Test-Path -LiteralPath $Path -PathType Container)
}
function Test-GameEboot {
    param([string]$Path)
    if (-not (Test-GameFolder $Path)) { return $false }
    return (Test-Path -LiteralPath (Join-Path $Path 'eboot.bin') -PathType Leaf)
}

# Same game-folder resolution as jogar.ps1: -Game, game-dir.txt, launcher registry,
# then a nearby PPSA23566-app0 folder. Prewarm still requires eboot.bin.
$candidates = New-Object System.Collections.Generic.List[string]
if ($Game) {
    $candidates.Add($Game)
} else {
    $fromFile = Get-GameDirFromFile (Join-Path $root 'game-dir.txt')
    if ($fromFile) { $candidates.Add($fromFile) }
    try {
        $reg = Get-ItemProperty -Path 'HKCU:\Software\UFC6-Kyty-Launcher' -Name 'launch.path_game' -ErrorAction Stop
        $regPath = [string]$reg.'launch.path_game'
        if ($regPath) { $candidates.Add(($regPath.Trim() -replace '^["'']|["'']$', '')) }
    } catch { }
    $parent = Split-Path -Parent $root
    if ($parent) {
        foreach ($p in @(
            (Join-Path $root 'PPSA23566-app0'),
            (Join-Path $root 'Games\PPSA23566-app0'),
            (Join-Path $root 'Jogos\PPSA23566-app0'),
            (Join-Path $parent 'PPSA23566-app0'),
            (Join-Path $parent 'Games\PPSA23566-app0'),
            (Join-Path $parent 'Jogos\PPSA23566-app0')
        )) { $candidates.Add($p) }
    }
}
$picked = $null
foreach ($cand in $candidates) {
    if ([string]::IsNullOrWhiteSpace($cand)) { continue }
    $c = $cand.Trim() -replace '^["'']|["'']$', ''
    if (Test-GameEboot $c) { $picked = $c; break }
}
if (-not $picked) {
    Write-Host "Pasta do jogo nao encontrada (eboot.bin). Usa: precarregar-cache.cmd -Game <pasta do jogo>"
    exit 1
}
$Game = (Resolve-Path -LiteralPath $picked).Path
foreach ($need in @('kyty_emulator.exe','rdna1/ufc6_barycentric_layer.json','shaders','fsr','shader_map.json')) {
    if (-not (Test-Path -LiteralPath (Join-Path $root $need))) {
        Write-Host "Falta $need na pasta. Descarrega o ZIP da release."
        exit 1
    }
}
$profileData = $null
$profilePath = $null
$profileEnvCount = 0
if ($Profile) {
    if (-not (Test-Path -LiteralPath $Profile -PathType Leaf)) {
        Write-Host "Perfil nao encontrado: $Profile"
        exit 1
    }
    $profilePath = (Resolve-Path -LiteralPath $Profile).ProviderPath
    $pythonCmd = Get-Command python -ErrorAction SilentlyContinue
    if (-not $pythonCmd) {
        Write-Host "Perfil .ufcprofile requer Python 3 ('python') para validar com tools/ufcprofile.py validate --check-files. Instala Python ou arranca sem -Profile."
        exit 1
    }
    $validator = Join-Path $root 'tools\ufcprofile.py'
    if (-not (Test-Path -LiteralPath $validator -PathType Leaf)) {
        Write-Host "Validador de perfis em falta: $validator"
        exit 1
    }
    $pyLines = @(& $pythonCmd.Source $validator 'validate' $profilePath '--check-files' '--root' $root 2>&1 | ForEach-Object { "$_" })
    $pyCode = $LASTEXITCODE
    if ($pyCode -ne 0) {
        Write-Host "Perfil .ufcprofile invalido (tools/ufcprofile.py validate --check-files, codigo $pyCode): $profilePath"
        foreach ($ln in $pyLines) { if ($ln) { Write-Host "  $ln" } }
        exit 1
    }
    try {
        $profileData = Get-Content -LiteralPath $profilePath -Raw -Encoding UTF8 | ConvertFrom-Json
    } catch {
        Write-Host "Perfil .ufcprofile invalido (JSON): $profilePath - $($_.Exception.Message)"
        exit 1
    }
    $profileQuality = ''
    try {
        $profileQuality = ([double]$profileData.render.quality).ToString('0.0', [System.Globalization.CultureInfo]::InvariantCulture)
    } catch { }
    if (@('0.5','0.7','0.8','0.9','1.0') -notcontains $profileQuality) {
        Write-Host "Perfil .ufcprofile com qualidade invalida: '$profileQuality'"
        exit 1
    }
    $Quality = $profileQuality
}
$qualityPatchName = if ($Quality -eq '0.5') { 'ufc6-visual-01.004.performance.json' } elseif ($Quality -eq '0.8') { 'ufc6-visual-01.004.quality08.json' } elseif ($Quality -eq '0.9') { 'ufc6-visual-01.004.quality09.json' } elseif ($Quality -eq '1.0') { 'ufc6-visual-01.004.quality10.json' } else { 'ufc6-visual-01.004.json' }
$visualPatch = Join-Path $root $qualityPatchName
if ($profileData) {
    $profilePatch = [string]$profileData.render.visual_patch
    if (-not [string]::IsNullOrWhiteSpace($profilePatch)) {
        if ($profilePatch -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]*\.json$' -or $profilePatch.Contains('..')) {
            Write-Host "Perfil .ufcprofile com render.visual_patch invalido: '$profilePatch'"
            exit 1
        }
        $shippedPatches = @('ufc6-visual-01.004.json','ufc6-visual-01.004.performance.json','ufc6-visual-01.004.quality08.json','ufc6-visual-01.004.quality09.json','ufc6-visual-01.004.quality10.json')
        if (($shippedPatches -contains $profilePatch) -and ($profilePatch -ne $qualityPatchName)) {
            Write-Host "Perfil .ufcprofile inconsistente: visual_patch '$profilePatch' nao corresponde a qualidade $Quality (esperado $qualityPatchName)."
            exit 1
        }
        $candidatePatch = Join-Path $root $profilePatch
        if (Test-Path -LiteralPath $candidatePatch -PathType Leaf) {
            $visualPatch = $candidatePatch
        } elseif ($profilePatch -eq $qualityPatchName) {
            Write-Host "Patch visual em falta: $candidatePatch"
            exit 1
        } else {
            Write-Host "AVISO: visual_patch do perfil '$profilePatch' nao existe; a usar o patch da qualidade $Quality ($qualityPatchName)."
        }
    }
}
if (-not (Test-Path -LiteralPath $visualPatch)) { Write-Host "Patch visual em falta: $visualPatch"; exit 1 }
try {
    $preset = Get-Content -LiteralPath $visualPatch -Raw -Encoding UTF8 | ConvertFrom-Json
    $expectedName = if ($Quality -eq '0.5') { 'Render scale constant 0.5 (performance)' } elseif ($Quality -eq '0.8') { 'Render scale constant 0.8 (original value)' } elseif ($Quality -eq '0.9') { 'Render scale constant 0.9 (experimental)' } elseif ($Quality -eq '1.0') { 'Render scale constant 1.0 (native 1080p)' } else { 'Render scale constant 0.7' }
    $expectedOn = if ($Quality -eq '0.5') { '0000003F' } elseif ($Quality -eq '0.8') { 'CDCC4C3F' } elseif ($Quality -eq '0.9') { '6666663F' } elseif ($Quality -eq '1.0') { '0000803F' } else { '3333333F' }
    $scale = @(@($preset.mods) | Where-Object { $_.name -eq $expectedName })
    if ($scale.Count -eq 0) { Write-Host "AVISO: mod '$expectedName' nao encontrado em $visualPatch." }
    elseif ($Quality -ne '0.8' -and -not $scale[0].enabled) { Write-Host "AVISO: mod '$expectedName' desligado em $visualPatch." }
    else {
        $mem = @($scale[0].memory)
        $on = ''
        if ($mem.Count -gt 0) { $on = [string]$mem[0].on }
        if ($on -and $on.ToUpperInvariant() -ne $expectedOn) { Write-Host "AVISO: mod '$expectedName' tem valor '$on' (esperado $expectedOn) em $visualPatch." }
    }
} catch {
    Write-Host "Patch visual invalido (JSON): $visualPatch - $($_.Exception.Message)"
    exit 1
}

# Runtime env mirrors jogar.ps1 so prewarm warms the same shader/pipeline cache as gameplay.
# Keep KYTY_TRINITY_MODE=0: PS5 Pro mode (=1) changes the title-profile switches and shader
# translation hashes, so prewarming with it would fill the cache with different shaders.
$env:VK_LAYER_PATH = Join-Path $root 'rdna1'
$env:KYTY_SHADER_REPLACE = Join-Path $root 'shaders'
$fsrDir = Join-Path $root 'fsr'
if (Test-Path $fsrDir) {
    $env:KYTY_FSR_DIR = $fsrDir
    $env:KYTY_FSR_VERSION = '3'
    $env:KYTY_FSR_SHARPNESS = '0.0'
    $env:KYTY_FRAMEGEN_DIR = $fsrDir
    $env:KYTY_FRAMEGEN_LOG = '1'
    $env:KYTY_FRAME_GENERATOR = 'mvfg'
    $env:KYTY_MVFG_MODE = '2'
}
$shaderMap = Join-Path $root 'shader_map.json'
if (Test-Path $shaderMap) {
    $env:KYTY_SHADER_MAP = $shaderMap
    $env:KYTY_SHADER_MAP_ROOT = $Game
}
$env:KYTY_TRINITY_MODE = '1'
$env:KYTY_PORTABILITY_TIER = 'default'
$env:KYTY_PORTABILITY_FORCE = '1'
$env:KYTY_DCE_PLAN_ROOTS = '1'
$env:KYTY_DCE_PLAN_ROOTS_HASHES = '47e9336dc80f381f,a8faef16ddd2db27'
$env:KYTY_VIDEO_OUT_FHD = '1'
$env:KYTY_BDA_ZERO_PAGE = '0'
Remove-Item Env:\KYTY_DEBUG_SKIP_SHADERS -ErrorAction SilentlyContinue
$env:KYTY_PRO_SKIP_SHADERS = '939730bf775eaf46,4136896e866848ff'
$env:KYTY_SUBMIT_MIN_INTERVAL_US = '1000'
$env:KYTY_UNMAP_DRAIN_NEEDED = '3'
$env:KYTY_SHADOW_INTERVAL = '1'
$env:KYTY_GC_DIRTY_INTERVAL = '30'
$on = @(
    'KYTY_READBACK_QUEUE','KYTY_UNMAP_SKIP_DRAIN','KYTY_STAGING_DEVICE',
    'KYTY_COMPUTE_CHAIN','KYTY_CHAIN_IMAGE_SKIP','KYTY_SAMPLE_GENERAL',
    'KYTY_INDIRECT_IN_CHAIN','KYTY_LATER_ACCESS','KYTY_GPU_WRITE_RANGES','KYTY_DEFER_DIRTY_READS',
    'KYTY_GPU_DIRTY_TRACK','KYTY_LABEL_JOIN_UPLOADS','KYTY_INDIRECT_THREADS_GPU','KYTY_WRITE_DATA_BACKED',
    'KYTY_UNIFORM_BUFFERS','KYTY_WAVE64_PROJECTION','KYTY_HALF_UNIFORM',
    'KYTY_VB_IB_CACHE','KYTY_DYNAMIC_STATE_CHAIN','KYTY_WRITE_DATA_SPLIT',
    'KYTY_FILL_BATCH','KYTY_THREADCOUNT_MERGE','KYTY_THREADCOUNT_CPU',
    'KYTY_BVH8_WIDE_LOAD','KYTY_BVH8_FAST_SORT','KYTY_BVH8_FAST_STACK',
    'KYTY_THREADCOUNT_BATCH','KYTY_THREADCOUNT_BATCH_TRUST_CHAIN','KYTY_CROSS_BUFFER_CACHE',
    'KYTY_REFRESH_FAST','KYTY_SAMPLER_GROUP','KYTY_STAGE_RECORD_FAST',
    'KYTY_CROSS_BUFFER_CACHE_V2','KYTY_VB_IB_CACHE_V2','KYTY_STATS_THROTTLE',
    'KYTY_DEPTH_STENCIL_REUSE','KYTY_SAMPLE_DEPTH_CLEAN','KYTY_DEPTH_EPOCH_EXACT',
    'KYTY_TRANSIT_INLINE',
    'KYTY_SKIP_SAME_REGS','KYTY_REFRESH_ADOPT_FAST','KYTY_COMPUTE_FAST_PATH','KYTY_DETILE_DIRECT',
    'KYTY_DESC_POOL_PREALLOC','KYTY_LATE_UPLOAD_JOIN','KYTY_REBIND_TIGHT','KYTY_IMAGE_REFRESH_NARROW',
    'KYTY_GPU_READ_QUEUE','KYTY_CORE_KEEP_OTHERS','KYTY_SORT_PREFETCH'
)
foreach ($v in $on) { Set-Item -Path "env:$v" -Value '1' }
# Same barrier-narrowing opt-out as jogar.ps1 (AMD stale-resource/flicker fix).
foreach ($v in 'KYTY_GLOBAL_BARRIER_LITE','KYTY_SHADER_BARRIER_NARROW','KYTY_UPLOAD_BATCH_NARROW','KYTY_FILL_BATCH_NARROW','KYTY_TILER_BARRIER_NARROW','KYTY_UPSCALER_BARRIER_NARROW') { Set-Item -Path "env:$v" -Value '0' }
$set = @{ KYTY_PM4_FAST_REGS = '2'; KYTY_DRAW_LEAN = '2'; KYTY_COMPUTE_ADOPT_FAST = '2'; KYTY_BIND_PLAN = '2'; KYTY_GPU_MARK_SKIP = '2' }
foreach ($k in $set.Keys) { Set-Item -Path "env:$k" -Value $set[$k] }
# Preload-only + faster precompile flags (not used during normal gameplay)
$env:KYTY_PRELOAD_ONLY = '1'
$env:KYTY_PRECOMPILE_PROGRESS = '1'
$env:KYTY_PRECOMPILE_FAST = '1'
$env:KYTY_PRECOMPILE_WAIT_COMPUTE = '1'
$env:KYTY_PIPELINE_SAVE_MINUTES = '1'
Remove-Item Env:\KYTY_DEBUG_PAD_REPLAY -ErrorAction SilentlyContinue
# Community profile env overrides: applied AFTER the built-in defaults above.
# tools/ufcprofile.py validate --check-files already enforced the safe allowlist; these
# checks are defense in depth so no unsafe key/value can ever reach the emulator.
if ($profileData) {
    $overrides = New-Object System.Collections.Generic.List[object]
    if ($null -ne $profileData.env) {
        foreach ($prop in $profileData.env.PSObject.Properties) {
            $ek = [string]$prop.Name
            $ev = [string]$prop.Value
            if ($ek -notmatch '^KYTY_[A-Z0-9_]+$') { Write-Host "Perfil .ufcprofile com chave de ambiente nao permitida: $ek"; exit 1 }
            if (@('KYTY_SHADER_REPLACE','KYTY_FSR_DIR','KYTY_SHADER_MAP','KYTY_SHADER_MAP_ROOT','KYTY_DLSS_DIR','KYTY_DEBUG_SKIP_SHADERS','KYTY_DEBUG_PAD_REPLAY','KYTY_PRELOAD_ONLY','KYTY_PRECOMPILE_PROGRESS','KYTY_PRECOMPILE_FAST','KYTY_PRECOMPILE_WAIT_COMPUTE','KYTY_PIPELINE_SAVE_MINUTES') -contains $ek) {
                Write-Host "Perfil .ufcprofile com chave de ambiente gerida/nao permitida: $ek"
                exit 1
            }
            if (-not ($prop.Value -is [string]) -or $ev -notmatch '^[A-Za-z0-9_,.\-]{1,128}$') { Write-Host "Perfil .ufcprofile com valor invalido para $ek"; exit 1 }
            if ($ek -eq 'KYTY_PRO_SKIP_SHADERS') {
                $skipParts = @($ev.Split(',') | ForEach-Object { $_.Trim().ToLowerInvariant() } | Where-Object { $_ } | Sort-Object -Unique)
                if ($skipParts.Count -ne 2 -or $skipParts[0] -ne '4136896e866848ff' -or $skipParts[1] -ne '939730bf775eaf46') {
                    Write-Host "Perfil .ufcprofile com KYTY_PRO_SKIP_SHADERS fora do par seguro aprovado (939730bf775eaf46,4136896e866848ff)."
                    exit 1
                }
            }
            $overrides.Add(@($ek, $ev))
        }
    }
    foreach ($kv in $overrides) { Set-Item -Path ("env:" + $kv[0]) -Value $kv[1] }
    $profileEnvCount = $overrides.Count
    # Safe-skip invariant must still hold after profile overrides.
    Remove-Item Env:\KYTY_DEBUG_SKIP_SHADERS -ErrorAction SilentlyContinue
    $skipCheck = (@(([string]$env:KYTY_PRO_SKIP_SHADERS).Split(',') | ForEach-Object { $_.Trim().ToLowerInvariant() } | Where-Object { $_ } | Sort-Object -Unique) -join ',')
    if ($skipCheck -ne '4136896e866848ff,939730bf775eaf46') {
        Write-Host 'Regra de seguranca: KYTY_PRO_SKIP_SHADERS tem de ser apenas o par aprovado 939730bf775eaf46,4136896e866848ff.'
        exit 1
    }
    if ($env:KYTY_DEBUG_SKIP_SHADERS) {
        Write-Host 'Regra de seguranca: KYTY_DEBUG_SKIP_SHADERS nao e permitido.'
        exit 1
    }
}
$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$logs = Join-Path $root '_Logs'
$log = Join-Path $logs "precarregar_$stamp.log"
$argList = @(
    '--game', ('"' + $Game + '"'),
    '--screen-width', '1280', '--screen-height', '720',
    '--no-splash', '--shader-precompile', 'true',
    '--pipeline-compile-threads', '0',
    '--pipeline-compile-threads-replay', "$ReplayThreads",
    '--skip-notice-screen', 'true',
    '--game-patch', ('"' + $visualPatch + '"')
)
if ($DryRun) {
    Write-Host "DRY RUN: game=$Game qualidade=$Quality patch=$visualPatch log=$log"
    if ($profilePath) { Write-Host "  perfil: $profilePath (qualidade=$Quality, patch=$visualPatch, env=$profileEnvCount)" }
    Write-Host "  env:    VK_LAYER_PATH=$env:VK_LAYER_PATH"
    Write-Host "  env:    KYTY_SHADER_REPLACE=$env:KYTY_SHADER_REPLACE"
    if ($env:KYTY_FSR_DIR) { Write-Host "  env:    KYTY_FSR_DIR=$env:KYTY_FSR_DIR" }
    if ($env:KYTY_SHADER_MAP) { Write-Host "  env:    KYTY_SHADER_MAP=$env:KYTY_SHADER_MAP" }
    Write-Host ("Comando: kyty_emulator.exe " + ($argList -join ' '))
    exit 0
}
if (@(Get-Process kyty_emulator -ErrorAction SilentlyContinue).Count -gt 0) {
    Write-Host 'Fecha o kyty_emulator.exe antes de precarregar o cache.'
    exit 2
}
New-Item -ItemType Directory -Force -Path $logs | Out-Null
Write-Host "Pre-carregando shaders + pipelines do jogo (sem jogar)..."
Write-Host "  game:  $Game"
Write-Host "  patch: $visualPatch"
Write-Host "  log:   $log"
$proc = Start-Process -FilePath (Join-Path $root 'kyty_emulator.exe') -ArgumentList $argList -WorkingDirectory $root -PassThru -RedirectStandardOutput $log -RedirectStandardError "$log.err"
function Read-Log {
    $sb = New-Object System.Text.StringBuilder
    foreach ($p in @($log, "$log.err")) {
        if (-not (Test-Path -LiteralPath $p)) { continue }
        try {
            $fs = New-Object System.IO.FileStream($p, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
            $sr = New-Object System.IO.StreamReader($fs)
            [void]$sb.Append($sr.ReadToEnd()); $sr.Close(); $fs.Close()
        } catch { }
    }
    return $sb.ToString()
}
$start = Get-Date
$last = ""
$timedOut = $false
while (-not $proc.HasExited) {
    Start-Sleep -Milliseconds 500
    if (((Get-Date) - $start).TotalSeconds -gt $TimeoutSeconds) {
        Write-Host "`nTimeout; a terminar..."
        $timedOut = $true
        try { $proc.Kill() } catch { }
        break
    }
    $t = Read-Log
    $shTotal = 0; $shDone = 0; $gTotal = 0; $gDone = 0
    if ($t -match 'Shader precompile: replaying (\d+)') { $shTotal = [int]$Matches[1] }
    if ($t -match 'Shader precompile: replayed (\d+)') { $shDone = [int]$Matches[1] }
    $g = [regex]::Matches($t, 'Graphics preload: (\d+)/(\d+)')
    if ($g.Count -gt 0) { $gDone = [int]$g[$g.Count-1].Groups[1].Value; $gTotal = [int]$g[$g.Count-1].Groups[2].Value }
    $pct = 0
    if ($shTotal -gt 0 -and $shDone -eq 0) { $pct = 5 }
    elseif ($gTotal -gt 0) { $pct = [int](20 + 75 * ($gDone / [double]$gTotal)) }
    elseif ($shDone -gt 0) { $pct = 95 }
    $detail = if ($gTotal -gt 0) { "pipelines $gDone/$gTotal" } elseif ($shTotal -gt 0) { "shaders $shTotal" } else { "a iniciar" }
    $line = ("[{0}{1}] {2,3}%  {3}" -f ('#' * [int]($pct / 4)), ('-' * (25 - [int]($pct / 4))), $pct, $detail)
    if ($line -ne $last) { try { [Console]::Write("`r" + $line.PadRight(78)) } catch { }; $last = $line }
}
if (-not $proc.HasExited) { try { $proc.WaitForExit(3000) | Out-Null } catch { } }
$t = Read-Log
$g = [regex]::Matches($t, 'Graphics preload: (\d+)/(\d+)')
$gd = 0; $gt = 0
if ($g.Count -gt 0) { $gd = [int]$g[$g.Count-1].Groups[1].Value; $gt = [int]$g[$g.Count-1].Groups[2].Value }
$pctDone = if ($gt -gt 0) { [int](100 * $gd / $gt) } else { 100 }
$exitCode = 0
try { $exitCode = $proc.ExitCode } catch { $exitCode = 1 }
Write-Host "`nPronto: pipelines pre-carregadas $gd/$gt ($pctDone%)  exit=$exitCode"
$saved = [regex]::Match($t, 'Vulkan pipeline cache: saved (\d+) bytes')
if ($saved.Success) { Write-Host "Cache Vulkan guardada: $($saved.Groups[1].Value) bytes" }
if ($timedOut) { Write-Host 'Timeout: pre-carregamento incompleto.'; exit 1 }
if ($exitCode -ne 0) { exit $exitCode }
exit 0
