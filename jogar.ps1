param(
    [string]$Game = '',
    [ValidateSet('0.5','0.7')][string]$Quality = '0.7',
    [switch]$DryRun,
    [switch]$ForceClose
)
$ErrorActionPreference = 'Continue'
$root = $PSScriptRoot
if (-not $Game) {
    $f = Join-Path $root 'game-dir.txt'
    if (Test-Path $f) { $Game = (Get-Content $f -TotalCount 1).Trim() }
}
if (-not $Game) {
    try { $Game = (Get-ItemProperty 'HKCU:\Software\UFC6-Kyty-Launcher' -Name 'launch.path_game').'launch.path_game' } catch {}
}
if (-not $Game -or -not (Test-Path -LiteralPath $Game)) {
    Write-Host 'Pasta do jogo nao encontrada. Poe o caminho em game-dir.txt ou passa como argumento (-Game).'
    exit 1
}
$Game = (Resolve-Path -LiteralPath $Game).Path
if (-not (Test-Path -LiteralPath (Join-Path $Game 'eboot.bin'))) {
    Write-Host "AVISO: nao encontrei eboot.bin em '$Game'. Usa a pasta PPSA23566-app0 que contem eboot.bin."
}
$required = @('kyty_emulator.exe','rdna1/ufc6_barycentric_layer.json','shaders','fsr','shader_map.json')
$missing = @($required | Where-Object { -not (Test-Path -LiteralPath (Join-Path $root $_)) })
if ($missing.Count -gt 0) {
    Write-Host ('Faltam ficheiros de runtime: ' + ($missing -join ', ') + '. Descarrega o ZIP da release (o Git so tem scripts/configs/source).')
    exit 1
}
$procs = @(Get-Process kyty_emulator -ErrorAction SilentlyContinue)
if ($procs.Count -gt 0) {
    if ($ForceClose) { $procs | Stop-Process -Force; Start-Sleep -Milliseconds 800 }
    else {
        Write-Host 'Ja existe um kyty_emulator.exe aberto. Fecha-o primeiro ou usa -ForceClose (fecha apenas o emulador).'
        exit 2
    }
}
$visualPatch = Join-Path $root $(if ($Quality -eq '0.5') { 'ufc6-visual-01.004.performance.json' } else { 'ufc6-visual-01.004.json' })
if (-not (Test-Path -LiteralPath $visualPatch)) { Write-Host "Patch visual em falta: $visualPatch"; exit 1 }
$env:VK_LAYER_PATH = Join-Path $root 'rdna1'
$env:KYTY_SHADER_REPLACE = Join-Path $root 'shaders'
$fsrDir = Join-Path $root 'fsr'
if (Test-Path $fsrDir) {
    $env:KYTY_FSR_DIR = $fsrDir
    $env:KYTY_FSR_VERSION = '3'
    $env:KYTY_FSR_SHARPNESS = '1.0'
}
$shaderMap = Join-Path $root 'shader_map.json'
if (Test-Path $shaderMap) {
    $env:KYTY_SHADER_MAP = $shaderMap
    $env:KYTY_SHADER_MAP_ROOT = $Game
}
$env:KYTY_TRINITY_MODE = '0'
# Flicker/texturas no combate: desliga o tier safe (barrier narrowing) como opt-out
$env:KYTY_PORTABILITY_TIER = 'default'
# Shaders 47e9336d/a8faef16: manter vivos os valores usados no plano SRT (corrige cabelo/texturas em vez de Void->0)
$env:KYTY_DCE_PLAN_ROOTS = '1'
$env:KYTY_DCE_PLAN_ROOTS_HASHES = '47e9336dc80f381f,a8faef16ddd2db27'
$env:KYTY_VIDEO_OUT_FHD = '1'
$env:KYTY_BDA_ZERO_PAGE = '0'
# frame limit off (test headroom)
$env:KYTY_DEBUG_SKIP_SHADERS = 'f09e3f823e353e6f'
# Compute stages de pós-processamento já desligado (sem efeito visual; -12ms GPU)
$env:KYTY_PRO_SKIP_SHADERS = '939730bf775eaf46,4136896e866848ff'
$env:KYTY_SUBMIT_MIN_INTERVAL_US = '1000'
$env:KYTY_UNMAP_DRAIN_NEEDED = '3'
$env:KYTY_SHADOW_INTERVAL = '0'
$env:KYTY_GC_DIRTY_INTERVAL = '30'
# Switch set the Womack launcher enables for every play (tested defaults in test-1.3.5)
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
# Flicker no combate: sem narrowing de barreiras (assume flush tipo NVIDIA; em AMD deixa recursos stale)
foreach ($v in 'KYTY_GLOBAL_BARRIER_LITE','KYTY_SHADER_BARRIER_NARROW','KYTY_UPLOAD_BATCH_NARROW','KYTY_FILL_BATCH_NARROW','KYTY_TILER_BARRIER_NARROW','KYTY_UPSCALER_BARRIER_NARROW') { Set-Item -Path "env:$v" -Value '0' }
$set = @{
    KYTY_PM4_FAST_REGS = '2'; KYTY_DRAW_LEAN = '2'; KYTY_COMPUTE_ADOPT_FAST = '2';
    KYTY_BIND_PLAN = '2'; KYTY_GPU_MARK_SKIP = '2'
}
foreach ($k in $set.Keys) { Set-Item -Path "env:$k" -Value $set[$k] }
$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$logDir = Join-Path $root '_Logs'
if (-not (Test-Path $logDir)) { New-Item -ItemType Directory -Path $logDir -Force | Out-Null }
$log = Join-Path $logDir "jogar_$stamp.log"
$argList = @(
    '--game', $Game,
    '--screen-width', '1920', '--screen-height', '1080', '--fullscreen',
    '--present-mode', 'Mailbox', '--fxaa', 'false', '--dualsense-fix',
    '--no-splash', '--perf-overlay', 'true', '--gpu-frames-ahead', '1',
    '--async-pipelines', 'true', '--shader-precompile', 'true',
    '--vblank-frequency', '120', '--drain-stats', '10',
    '--skip-notice-screen', 'true', '--gpu-timestamp-scale', '50',
    '--game-patch', $visualPatch
)
if ($DryRun) {
    Write-Host "DRY RUN: qualidade=$Quality patch=$visualPatch"
    Write-Host ("Comando: kyty_emulator.exe " + ($argList -join ' '))
    exit 0
}
Write-Host "A iniciar KytyPS5 (qualidade $Quality, log: $log)..."
& (Join-Path $root 'kyty_emulator.exe') @argList 2>&1 | ForEach-Object { "$_" } | Out-File -FilePath $log -Encoding utf8
