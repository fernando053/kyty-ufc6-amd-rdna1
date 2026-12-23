#requires -Version 5.1
<#
Optimize & Play (Otimizar & Jogar) one-click helper for UFC 6 on KytyPS5 (AMD RDNA1).

Read-only preflight checks (GPU / RAM / OS / top GPU processes / game folder / runtime
payload / visual patch / verify-patches.py), optional cache prewarm and launch through
jogar.ps1. ASCII only for Windows PowerShell 5.1. No personal paths, no downloads, no
process killing other than kyty_emulator.exe through jogar.ps1 -ForceClose after a prompt.
#>
param(
    [string]$Game = '',
    [ValidateSet('0.5','0.7','0.8','0.9','1.0')][string]$Quality = '0.7',
    [switch]$NoPrewarm,
    [switch]$DryRun
)
$ErrorActionPreference = 'Continue'

$scriptDir = $PSScriptRoot
$root = $scriptDir
if (-not (Test-Path -LiteralPath (Join-Path $scriptDir 'jogar.ps1') -PathType Leaf)) {
    $parentDir = Split-Path -Parent $scriptDir
    if ($parentDir) { $root = $parentDir }
}

$script:LogFile = $null
if (-not $DryRun) {
    try {
        $logDir = Join-Path $root '_Logs'
        if (-not (Test-Path -LiteralPath $logDir)) {
            New-Item -ItemType Directory -Path $logDir -Force | Out-Null
        }
        $stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
        $script:LogFile = Join-Path $logDir "optimize_play_$stamp.log"
    } catch {
        $script:LogFile = $null
    }
}

function Write-Opt {
    param([string]$Text = '', [string]$Color = '')
    if ($Color) {
        Write-Host $Text -ForegroundColor $Color
    } else {
        Write-Host $Text
    }
    if ($script:LogFile) {
        try {
            Add-Content -LiteralPath $script:LogFile -Value $Text -Encoding ASCII -ErrorAction Stop
        } catch { }
    }
}

function Test-InteractiveConsole {
    try {
        if (-not [Environment]::UserInteractive) { return $false }
        if ([Console]::IsInputRedirected) { return $false }
        return $true
    } catch {
        return $false
    }
}

function Read-OptYesNo {
    param([string]$Prompt, [bool]$DefaultYes = $false)
    $answer = ''
    try { $answer = Read-Host $Prompt } catch { $answer = '' }
    if ($null -eq $answer) { $answer = '' }
    $t = ([string]$answer).Trim().ToLowerInvariant()
    if ($t -eq '') { return $DefaultYes }
    if ($t -in @('s', 'sim', 'y', 'yes')) { return $true }
    if ($t -in @('n', 'nao', 'no')) { return $false }
    return $DefaultYes
}

function Quote-WinArg {
    param([string]$Value)
    if ($null -eq $Value) { return '""' }
    if ($Value -match '[\s"]') { return '"' + ($Value -replace '"', '\"') + '"' }
    return $Value
}

function Format-StartArguments {
    param([string]$ScriptPath, [string[]]$Arguments)
    $parts = New-Object System.Collections.Generic.List[string]
    foreach ($fixed in @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File')) { $parts.Add($fixed) }
    $parts.Add((Quote-WinArg $ScriptPath))
    foreach ($a in @($Arguments)) { $parts.Add((Quote-WinArg ([string]$a))) }
    return ($parts -join ' ')
}

function Invoke-ChildPowerShell {
    param([string]$ScriptPath, [string[]]$Arguments)
    $argLine = Format-StartArguments $ScriptPath $Arguments
    try {
        $proc = Start-Process -FilePath 'powershell.exe' -ArgumentList $argLine -NoNewWindow -Wait -PassThru -ErrorAction Stop
        try { $proc.WaitForExit() } catch { }
        $code = $null
        try { $code = $proc.ExitCode } catch { $code = $null }
        if ($null -eq $code) { $code = 0 }
        return [int]$code
    } catch {
        Write-Opt ("AVISO/WARN: Start-Process falhou / failed (" + $_.Exception.Message + "); a executar diretamente / running directly.") -Color 'Yellow'
        $global:LASTEXITCODE = 0
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $ScriptPath @Arguments | Out-Host
        $code = $LASTEXITCODE
        if ($null -eq $code) { $code = 0 }
        return [int]$code
    }
}

function Format-Bytes {
    param($Bytes)
    if ($null -eq $Bytes) { return 'desconhecido/unknown' }
    try {
        $b = [double]$Bytes
        if ($b -ge 1GB) { return ('{0:N1} GB' -f ($b / 1GB)) }
        if ($b -ge 1MB) { return ('{0:N0} MB' -f ($b / 1MB)) }
        return ('{0:N0} bytes' -f $b)
    } catch {
        return 'desconhecido/unknown'
    }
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

function Test-VisualPreset {
    param([string]$Path, [string]$Q)
    try {
        $json = Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json
    } catch {
        Write-Opt ("ERRO: patch visual invalido (JSON) / invalid visual patch (JSON): " + $Path + " - " + $_.Exception.Message) -Color 'Red'
        return $false
    }
    if ($json.id -and $json.id -ne 'PPSA23566') {
        Write-Opt ("AVISO/WARN: patch visual / visual patch " + $Path + " tem/has id '" + [string]$json.id + "' (esperado/expected PPSA23566).") -Color 'Yellow'
    }
    $expectedName = 'Render scale constant 0.7'
    $expectedOn = '3333333F'
    if ($Q -eq '0.5') {
        $expectedName = 'Render scale constant 0.5 (performance)'
        $expectedOn = '0000003F'
    } elseif ($Q -eq '0.8') {
        $expectedName = 'Render scale constant 0.8 (original value)'
        $expectedOn = 'CDCC4C3F'
    } elseif ($Q -eq '0.9') {
        $expectedName = 'Render scale constant 0.9 (experimental)'
        $expectedOn = '6666663F'
    } elseif ($Q -eq '1.0') {
        $expectedName = 'Render scale constant 1.0 (native 1080p)'
        $expectedOn = '0000803F'
    }
    $mods = @($json.mods)
    $scale = @($mods | Where-Object { $_.name -eq $expectedName })
    if ($scale.Count -eq 0) {
        Write-Opt ("AVISO/WARN: mod '" + $expectedName + "' nao encontrado / not found em/in " + $Path + ".") -Color 'Yellow'
        return $true
    }
    $mod = $scale[0]
    if (-not $mod.enabled -and $Q -ne '0.8') {
        Write-Opt ("AVISO/WARN: mod '" + $expectedName + "' esta desligado / is disabled em/in " + $Path + ".") -Color 'Yellow'
    }
    $mem = @($mod.memory)
    $on = ''
    if ($mem.Count -gt 0) { $on = [string]$mem[0].on }
    if ($on -and $on.ToUpperInvariant() -ne $expectedOn) {
        Write-Opt ("AVISO/WARN: mod '" + $expectedName + "' tem/has valor/value '" + $on + "' (esperado/expected " + $expectedOn + ") em/in " + $Path + ".") -Color 'Yellow'
    }
    return $true
}

function Get-TopGpuProcesses {
    param([int]$Top = 5)
    $samples = @(Get-Counter -Counter '\GPU Engine(*)\Utilization Percentage' -SampleInterval 1 -MaxSamples 1 -ErrorAction Stop)
    if ($samples.Count -eq 0) { return @() }
    $perPid = @{}
    foreach ($s in @($samples[0].CounterSamples)) {
        $inst = [string]$s.InstanceName
        if ($inst -match 'pid_(\d+)') {
            $procId = [int]$Matches[1]
            $v = 0.0
            try { $v = [double]$s.CookedValue } catch { $v = 0.0 }
            if ($v -gt 0) {
                if ($perPid.ContainsKey($procId)) { $perPid[$procId] = [double]$perPid[$procId] + $v }
                else { $perPid[$procId] = $v }
            }
        }
    }
    if ($perPid.Count -eq 0) { return @() }
    $rows = @()
    foreach ($k in @($perPid.Keys)) {
        $pname = "PID $k"
        try {
            $p = Get-Process -Id $k -ErrorAction Stop
            if ($p.ProcessName) { $pname = $p.ProcessName }
        } catch {
            if ($k -eq 0) { $pname = 'System Idle Process' }
            elseif ($k -eq 4) { $pname = 'System' }
        }
        $val = [double]$perPid[$k]
        if ($val -lt 0.05) { continue }
        $rows += [pscustomobject]@{ Pid = $k; Name = $pname; Value = $val }
    }
    return @($rows | Sort-Object -Property Value -Descending | Select-Object -First $Top)
}

$interactive = Test-InteractiveConsole
$jogarScript = Join-Path $root 'jogar.ps1'
$prewarmScript = Join-Path $root 'precarregar-cache.ps1'
$verifyScript = Join-Path $root 'tools\verify-patches.py'
$cacheMarker = Join-Path $root '_PipelineCache\PPSA23566.bin'
$visualPatch = ''

Write-Opt '=== UFC 6 Kyty AMD RDNA1 - Otimizar & Jogar / Optimize & Play ==='
if ($DryRun) {
    Write-Opt 'Modo / Mode: DRY RUN (nada sera alterado / nothing will be changed)'
} else {
    Write-Opt 'Modo / Mode: REAL'
    if ($script:LogFile) { Write-Opt ("Log: " + $script:LogFile) }
}
Write-Opt ("Raiz do pacote / Package root: " + $root)
Write-Opt ("Consola interativa / Interactive console: " + $(if ($interactive) { 'sim/yes' } else { 'nao/no' }))

# ---------------------------------------------------------------------------
# [1/7] GPU
# ---------------------------------------------------------------------------
Write-Opt ''
Write-Opt '[1/7] GPU'
$gpus = @()
try {
    $gpus = @(Get-CimInstance -ClassName Win32_VideoController -ErrorAction Stop)
} catch {
    Write-Opt ("AVISO/WARN: nao consegui ler Win32_VideoController / could not read Win32_VideoController: " + $_.Exception.Message) -Color 'Yellow'
}
$anyRdna1 = $false
$vramCapped = $false
if ($gpus.Count -eq 0) {
    Write-Opt 'AVISO/WARN: GPU desconhecida / unknown GPU (nenhum adaptador lido / no adapter read).' -Color 'Yellow'
}
foreach ($g in $gpus) {
    $gpuName = [string]$g.Name
    if ([string]::IsNullOrWhiteSpace($gpuName)) { $gpuName = '(sem nome / unnamed)' }
    $driver = [string]$g.DriverVersion
    $driverDate = ''
    if ($g.DriverDate) {
        try { $driverDate = ([datetime]$g.DriverDate).ToString('yyyy-MM-dd') } catch { $driverDate = [string]$g.DriverDate }
    }
    $vramText = Format-Bytes $g.AdapterRAM
    if ($null -ne $g.AdapterRAM) {
        try { if ([double]$g.AdapterRAM -ge 4GB) { $vramCapped = $true } } catch { }
    }
    $driverText = 'desconhecido/unknown'
    if (-not [string]::IsNullOrWhiteSpace($driver)) { $driverText = $driver }
    if ($driverDate) { $driverText = $driverText + ' (' + $driverDate + ')' }
    Write-Opt ("  GPU: " + $gpuName)
    Write-Opt ("    driver: " + $driverText + "; VRAM: " + $vramText)
    $isVirtual = $gpuName -match '(?i)Microsoft Basic|Remote Display|Virtual|Parsec|Meta|IddSample'
    $isAmd = $gpuName -match '(?i)AMD|Radeon'
    $isRdna1 = $gpuName -match '(?i)(RX\s*5[567]00|RDNA\s*1|Navi\s*(10|14))'
    if ($isRdna1) { $anyRdna1 = $true }
    if ([string]::IsNullOrWhiteSpace($driver) -or -not ($driver -match '^\d+(\.\d+)+')) {
        Write-Opt ("    AVISO/WARN: versao de driver desconhecida / driver version unknown para/for '" + $gpuName + "'.") -Color 'Yellow'
    }
    if (-not $isVirtual) {
        if (-not $isAmd) {
            Write-Opt ("    AVISO/WARN: GPU nao AMD / non-AMD GPU '" + $gpuName + "'. Este pacote e afinado para AMD RDNA1 / this package targets AMD RDNA1.") -Color 'Yellow'
        } elseif (-not $isRdna1) {
            Write-Opt ("    AVISO/WARN: GPU AMD nao reconhecida como RDNA1 / not recognized as RDNA1 (RX 5600/5700): '" + $gpuName + "'.") -Color 'Yellow'
        }
    }
}
if ($gpus.Count -gt 0 -and -not $anyRdna1) {
    Write-Opt 'AVISO/WARN: nenhuma GPU AMD RDNA1 (RX 5600/5700) reconhecida; desempenho/estabilidade nao sao suportados / no AMD RDNA1 GPU recognized; performance/stability are not supported.' -Color 'Yellow'
}
if ($vramCapped) {
    Write-Opt 'Nota / Note: AdapterRAM vem do CIM e pode saturar nos ~4 GB em GPUs maiores / AdapterRAM comes from CIM and may cap near 4 GB on larger GPUs.'
}

# ---------------------------------------------------------------------------
# [2/7] RAM / OS
# ---------------------------------------------------------------------------
Write-Opt ''
Write-Opt '[2/7] RAM / OS'
$os = $null
try { $os = Get-CimInstance -ClassName Win32_OperatingSystem -ErrorAction Stop } catch { $os = $null }
$cs = $null
try { $cs = Get-CimInstance -ClassName Win32_ComputerSystem -ErrorAction Stop } catch { $cs = $null }
if ($os) {
    $osCaption = ([string]$os.Caption).Trim()
    if (-not $osCaption) { $osCaption = 'Windows' }
    Write-Opt ("  OS: " + $osCaption + " " + [string]$os.Version + " (build " + [string]$os.BuildNumber + ")")
} else {
    Write-Opt '  AVISO/WARN: nao consegui ler o OS / could not read OS info.' -Color 'Yellow'
}
$ramBytes = $null
if ($cs -and $cs.TotalPhysicalMemory) {
    try { $ramBytes = [double]$cs.TotalPhysicalMemory } catch { $ramBytes = $null }
}
if ($null -eq $ramBytes -and $os -and $os.TotalVisibleMemorySize) {
    try { $ramBytes = [double]$os.TotalVisibleMemorySize * 1KB } catch { $ramBytes = $null }
}
if ($null -ne $ramBytes) {
    Write-Opt ("  RAM: " + ('{0:N1} GB' -f ($ramBytes / 1GB)) + " total")
} else {
    Write-Opt '  AVISO/WARN: RAM desconhecida / unknown RAM.' -Color 'Yellow'
}
Write-Opt ("  PowerShell: " + $PSVersionTable.PSVersion.ToString())

# ---------------------------------------------------------------------------
# [3/7] Top GPU-using processes (performance counters, read-only, guarded)
# ---------------------------------------------------------------------------
Write-Opt ''
Write-Opt '[3/7] Processos com GPU / Top GPU-using processes (leitura apenas / read-only; nada e fechado / nothing is closed)'
try {
    $topGpu = @(Get-TopGpuProcesses -Top 5)
    if ($topGpu.Count -eq 0) {
        Write-Opt '  Nenhum processo com utilizacao de GPU no momento (ou contador sem dados) / No GPU-using processes sampled (or counter returned no data).'
    } else {
        foreach ($row in $topGpu) {
            Write-Opt ("  {0} (PID {1}): {2:N1}%" -f $row.Name, $row.Pid, $row.Value)
        }
        Write-Opt '  Fecha browsers/apps pesados a mao se quiseres mais fps; este script nunca os fecha / Close heavy browsers/apps yourself for more fps; this script never closes them.'
    }
} catch {
    Write-Opt ("  Contadores de GPU indisponiveis / GPU performance counters unavailable: " + $_.Exception.Message) -Color 'Yellow'
    Write-Opt '  Pode acontecer em Windows nao-ingles ou sem contadores de GPU / May happen on non-English Windows or without GPU counters.'
}

# ---------------------------------------------------------------------------
# [4/7] Game folder (same fallback order as jogar.ps1)
# ---------------------------------------------------------------------------
Write-Opt ''
Write-Opt '[4/7] Pasta do jogo / Game folder'
$candidates = New-Object System.Collections.Generic.List[object]
if ($Game) {
    $cleanGame = $Game.Trim() -replace '^["'']|["'']$', ''
    $candidates.Add(([pscustomobject]@{ Path = $cleanGame; Source = '-Game' }))
} else {
    $fromFile = Get-GameDirFromFile (Join-Path $root 'game-dir.txt')
    if ($fromFile) { $candidates.Add(([pscustomobject]@{ Path = $fromFile; Source = 'game-dir.txt' })) }
    try {
        $reg = Get-ItemProperty -Path 'HKCU:\Software\UFC6-Kyty-Launcher' -Name 'launch.path_game' -ErrorAction Stop
        $regPath = [string]$reg.'launch.path_game'
        if ($regPath) {
            $regPath = $regPath.Trim() -replace '^["'']|["'']$', ''
            if ($regPath) { $candidates.Add(([pscustomobject]@{ Path = $regPath; Source = 'registo do launcher / launcher registry' })) }
        }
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
        )) {
            $candidates.Add(([pscustomobject]@{ Path = $p; Source = 'PPSA23566-app0 proximo / nearby' }))
        }
    }
}
$picked = $null
$pickedSource = ''
$existing = $null
$existingSource = ''
foreach ($cand in $candidates) {
    if ([string]::IsNullOrWhiteSpace($cand.Path)) { continue }
    $c = $cand.Path.Trim() -replace '^["'']|["'']$', ''
    if (-not (Test-GameFolder $c)) { continue }
    if (-not $existing) { $existing = $c; $existingSource = $cand.Source }
    if (Test-GameEboot $c) { $picked = $c; $pickedSource = $cand.Source; break }
}
if (-not $picked) {
    if ($existing) {
        Write-Opt ("ERRO: pasta encontrada / folder found (" + $existingSource + "): " + $existing) -Color 'Red'
        Write-Opt 'ERRO: falta eboot.bin nessa pasta; usa a pasta PPSA23566-app0 que contem eboot.bin. / ERROR: eboot.bin is missing in that folder; use the PPSA23566-app0 folder that contains eboot.bin.' -Color 'Red'
    } else {
        Write-Opt 'ERRO: pasta do jogo nao encontrada / ERROR: game folder not found.' -Color 'Red'
        Write-Opt 'Poe o caminho em game-dir.txt, escolhe no launcher, usa -Game <pasta> ou arrasta a pasta do jogo para Otimizar-Jogar.cmd (deve conter eboot.bin).'
        Write-Opt 'Put the path in game-dir.txt, pick it in the launcher, use -Game <folder> or drag the game folder onto Otimizar-Jogar.cmd (it must contain eboot.bin).'
    }
    exit 1
}
$Game = (Resolve-Path -LiteralPath $picked).Path
if ($Game.Length -gt 3 -and $Game.EndsWith('\')) { $Game = $Game.TrimEnd('\') }
Write-Opt ("  Pasta / Folder: " + $Game)
Write-Opt ("  Origem / Source: " + $pickedSource)
Write-Opt '  eboot.bin: OK'

# ---------------------------------------------------------------------------
# [5/7] Runtime payload + quality/patch mapping
# ---------------------------------------------------------------------------
Write-Opt ''
Write-Opt '[5/7] Runtime, qualidade e patch / Runtime, quality and patch'
$required = @('kyty_emulator.exe', 'rdna1/ufc6_barycentric_layer.json', 'shaders', 'fsr', 'shader_map.json', 'jogar.ps1')
$missing = @($required | Where-Object { -not (Test-Path -LiteralPath (Join-Path $root $_)) })
if ($missing.Count -gt 0) {
    Write-Opt ("ERRO: faltam ficheiros de runtime / ERROR: missing runtime files: " + ($missing -join ', ')) -Color 'Red'
    Write-Opt 'Este repositorio Git so tem scripts, configs e codigo-fonte. O emulador e o resto do runtime estao no ZIP da release.'
    Write-Opt 'This Git repo only has scripts, configs and source. The emulator and the rest of the runtime are in the Release ZIP.'
    Write-Opt '  1) Descarrega / Download: https://github.com/fernando053/kyty-ufc6-amd-rdna1/releases/latest'
    Write-Opt '     (nao uses Code > Download ZIP, que so traz o repositorio / do not use Code > Download ZIP, it only has the repo)'
    Write-Opt '  2) Clica com o botao direito no ZIP e escolhe Extrair Tudo para uma pasta nova / Right-click the ZIP and choose Extract All to a new folder.'
    Write-Opt '  3) Executa / Run Otimizar-Jogar.cmd (ou Iniciar-UFC6-AMD.cmd / jogar.cmd) de dentro dessa pasta extraida / from that extracted folder.'
    Write-Opt '     Nao executes a partir de dentro do ZIP / Do not run from inside the ZIP.'
    exit 1
}

$presetFile = 'ufc6-visual-01.004.json'
$presetLabel = '0.7 (nitida / sharper, padrao / default)'
if ($Quality -eq '0.5') {
    $presetFile = 'ufc6-visual-01.004.performance.json'
    $presetLabel = '0.5 (mais rapida / faster, imagem mais suave / softer image)'
} elseif ($Quality -eq '0.8') {
    $presetFile = 'ufc6-visual-01.004.quality08.json'
    $presetLabel = '0.8 (escala original / original scale, experimental)'
} elseif ($Quality -eq '0.9') {
    $presetFile = 'ufc6-visual-01.004.quality09.json'
    $presetLabel = '0.9 (1728x972, experimental)'
} elseif ($Quality -eq '1.0') {
    $presetFile = 'ufc6-visual-01.004.quality10.json'
    $presetLabel = '1.0 (nativo 1080p / native 1080p, experimental)'
}
$visualPatch = Join-Path $root $presetFile
Write-Opt ("  Qualidade / Quality: " + $Quality + " -> " + $presetLabel)
Write-Opt ("  Patch visual / Visual patch: " + $presetFile)
if (-not (Test-Path -LiteralPath $visualPatch -PathType Leaf)) {
    Write-Opt ("ERRO: patch visual em falta / ERROR: missing visual patch: " + $visualPatch) -Color 'Red'
    Write-Opt 'Extrai o ZIP da release completo / Extract the full Release ZIP.' -Color 'Red'
    exit 1
}
if (-not (Test-VisualPreset -Path $visualPatch -Q $Quality)) { exit 1 }

# ---------------------------------------------------------------------------
# [6/7] Patch verification (verify-patches.py, non-blocking)
# ---------------------------------------------------------------------------
Write-Opt ''
Write-Opt '[6/7] Verificacao de patches / Patch verification (nao bloqueante / non-blocking)'
$pythonCmd = $null
try { $pythonCmd = Get-Command -Name 'python' -ErrorAction SilentlyContinue } catch { $pythonCmd = $null }
if (-not $pythonCmd) {
    Write-Opt '  python nao encontrado no PATH; a saltar verify-patches.py (non-blocking) / python not found in PATH; skipping verify-patches.py.' -Color 'Yellow'
} elseif (-not (Test-Path -LiteralPath $verifyScript -PathType Leaf)) {
    Write-Opt ("  tools\verify-patches.py nao encontrado / not found (" + $verifyScript + "); a saltar / skipping.") -Color 'Yellow'
} else {
    Write-Opt ("  Comando / Command: python tools\verify-patches.py " + (Quote-WinArg $Game))
    try {
        $global:LASTEXITCODE = 0
        $verifyOutput = @(& $pythonCmd.Source $verifyScript $Game 2>&1 | ForEach-Object { [string]$_ })
        $verifyCode = $LASTEXITCODE
        if ($null -eq $verifyCode) { $verifyCode = 0 }
        $detailsShown = 0
        $shownLines = 0
        $hasVerifyWarning = $false
        $totalLines = $verifyOutput.Count
        foreach ($line in $verifyOutput) {
            $isKey = $line -match '^(Verifying |Summary:|WARNING|ERROR|FAILED)' -or $line -match 'entries,'
            if ($line -match '^(WARNING|FAILED)') { $hasVerifyWarning = $true }
            if ($isKey) {
                Write-Opt ("  " + $line)
                $shownLines++
            } elseif ($detailsShown -lt 6) {
                Write-Opt ("  " + $line)
                $detailsShown++
                $shownLines++
            }
        }
        if ($shownLines -lt $totalLines) {
            Write-Opt ("  ... (" + ($totalLines - $shownLines) + " linhas omitidas / lines omitted; corre manualmente / run manually: python tools\verify-patches.py <pasta-do-jogo>)")
        }
        if ($verifyCode -ne 0) {
            Write-Opt ("  AVISO/WARN: verify-patches.py terminou com codigo / exited with code " + $verifyCode + "; a continuar / continuing (non-blocking).") -Color 'Yellow'
        } elseif ($hasVerifyWarning) {
            Write-Opt '  AVISO/WARN: ha entradas de patch que nao coincidem com o teu eboot (ver acima); a continuar / some patch entries do not match your eboot (see above); continuing (non-blocking).' -Color 'Yellow'
        } else {
            Write-Opt '  verify-patches.py: OK (todas as entradas coincidem / all entries matched).' -Color 'Green'
        }
    } catch {
        Write-Opt ("  AVISO/WARN: nao consegui correr / could not run verify-patches.py: " + $_.Exception.Message + "; a continuar / continuing.") -Color 'Yellow'
    }
}

# ---------------------------------------------------------------------------
# [7/7] Cache prewarm + launch (or running emulator handling)
# ---------------------------------------------------------------------------
$emulatorProcs = @()
try { $emulatorProcs = @(Get-Process -Name 'kyty_emulator' -ErrorAction SilentlyContinue) } catch { $emulatorProcs = @() }
$emulatorRunning = ($emulatorProcs.Count -gt 0)
$cacheExists = Test-Path -LiteralPath $cacheMarker -PathType Leaf
$prewarmArgs = @('-Game', $Game, '-Quality', $Quality)
$launchArgs = @('-Game', $Game, '-Quality', $Quality)
$forceCloseArgs = @('-ForceClose', '-Game', $Game, '-Quality', $Quality)
$prewarmCmd = 'powershell.exe ' + (Format-StartArguments $prewarmScript $prewarmArgs)
$launchCmd = 'powershell.exe ' + (Format-StartArguments $jogarScript $launchArgs)
$forceCloseCmd = 'powershell.exe ' + (Format-StartArguments $jogarScript $forceCloseArgs)
$pids = @()
if ($emulatorRunning) {
    $pids = @($emulatorProcs | ForEach-Object { [string]$_.Id })
}

if ($DryRun) {
    Write-Opt ''
    Write-Opt '[7/7] Plano / Plan (DRY RUN - nada sera executado / nothing will be executed)'
    if ($emulatorRunning) {
        Write-Opt ("  Emulador em execucao / Emulator already running: kyty_emulator.exe (PID " + ($pids -join ', ') + ")") -Color 'Yellow'
        Write-Opt '  Passo / Step: seria pedido confirmacao (Y/N) para fechar APENAS o kyty_emulator.exe via jogar.ps1 -ForceClose (nunca browsers/apps).'
        Write-Opt '  Step: would ask Y/N confirmation to close ONLY kyty_emulator.exe via jogar.ps1 -ForceClose (never browsers/apps).'
        Write-Opt '  Se aceitares, o jogo arranca logo e o pre-carregamento e saltado / If accepted, the game launches right away and prewarm is skipped.'
        Write-Opt ("  Comando / Command (se/sim, if yes): " + $forceCloseCmd)
        Write-Opt '  Se recusares, nada e fechado e o script sai com codigo 2 / If declined, nothing is closed and the script exits with code 2.'
    } else {
        if ($NoPrewarm) {
            Write-Opt '  Pre-carregamento / Prewarm: saltado por / skipped by -NoPrewarm.'
        } elseif (-not (Test-Path -LiteralPath $prewarmScript -PathType Leaf)) {
            Write-Opt '  Pre-carregamento / Prewarm: precarregar-cache.ps1 em falta / missing; seria saltado / would be skipped.' -Color 'Yellow'
        } else {
            if ($cacheExists) {
                Write-Opt ("  Cache encontrada / Cache found: " + $cacheMarker)
                Write-Opt '  Interativo: seria perguntado Y/N para repetir (padrao N); nao-interativo: saltado / Interactive: would ask Y/N to re-run (default N); non-interactive: skipped.'
            } else {
                Write-Opt ("  Cache em falta / Cache missing: " + $cacheMarker)
                Write-Opt '  Interativo: seria perguntado Y/N (padrao S); nao-interativo: pre-carregamento por defeito / Interactive: would ask Y/N (default Y); non-interactive: prewarm by default.'
            }
            Write-Opt ("  Comando / Command (se aplicavel / if applicable): " + $prewarmCmd)
        }
        Write-Opt ''
        Write-Opt ("  Arranque / Launch: " + $launchCmd)
    }
    Write-Opt ''
    Write-Opt 'DRY RUN concluido: nenhum log criado, nenhum pre-carregamento executado, nenhum jogo arrancado / Dry run finished: no logs created, no prewarm run, no game launched.'
    exit 0
}

Write-Opt ''
Write-Opt '[7/7] Pre-carregamento e arranque / Prewarm and launch'
if ($emulatorRunning) {
    Write-Opt ("AVISO/WARN: kyty_emulator.exe ja esta a correr / already running (PID: " + ($pids -join ', ') + ").") -Color 'Yellow'
    if (-not $interactive) {
        Write-Opt 'Nao-interativo: fecha o kyty_emulator.exe e volta a correr, ou usa jogar.ps1 -ForceClose. Nada foi fechado.' -Color 'Yellow'
        Write-Opt 'Non-interactive: close kyty_emulator.exe and run again, or use jogar.ps1 -ForceClose. Nothing was closed.' -Color 'Yellow'
        exit 2
    }
    $closePrompt = 'Fechar APENAS o kyty_emulator.exe via jogar.ps1 -ForceClose e arrancar o jogo agora (salta o pre-carregamento)? / Close ONLY kyty_emulator.exe via jogar.ps1 -ForceClose and launch the game now (skips prewarm)? [s/N]'
    if (Read-OptYesNo -Prompt $closePrompt -DefaultYes $false) {
        Write-Opt 'A fechar o emulador e a arrancar o jogo via jogar.ps1 -ForceClose (apenas kyty_emulator.exe; browsers/apps nao sao tocados)...'
        Write-Opt 'Closing the emulator and launching the game via jogar.ps1 -ForceClose (kyty_emulator.exe only; browsers/apps are not touched)...'
        Write-Opt ("Comando / Command: " + $forceCloseCmd)
        $code = Invoke-ChildPowerShell -ScriptPath $jogarScript -Arguments $forceCloseArgs
        if ($code -ne 0) {
            Write-Opt ("jogar.ps1 terminou com codigo / exited with code " + $code + ". Ver/See _Logs.") -Color 'Yellow'
        }
        exit $code
    }
    Write-Opt 'Nada foi fechado / Nothing was closed. Fecha o kyty_emulator.exe e volta a correr. / Close it and run again.' -Color 'Yellow'
    exit 2
}

$doPrewarm = $false
if ($NoPrewarm) {
    Write-Opt 'Pre-carregamento / Prewarm: saltado por / skipped by -NoPrewarm.'
} elseif (-not (Test-Path -LiteralPath $prewarmScript -PathType Leaf)) {
    Write-Opt 'AVISO/WARN: precarregar-cache.ps1 nao encontrado / not found; pre-carregamento saltado / prewarm skipped.' -Color 'Yellow'
} else {
    if ($cacheExists) {
        Write-Opt ("Cache encontrada / Cache found: " + $cacheMarker)
        if ($interactive) {
            $doPrewarm = Read-OptYesNo -Prompt 'Repetir o pre-carregamento do cache? Pode demorar uns minutos. / Re-run cache prewarm? May take a few minutes. [s/N]' -DefaultYes $false
        } else {
            Write-Opt 'Nao-interativo com cache existente: pre-carregamento saltado / Non-interactive with existing cache: prewarm skipped.'
        }
    } else {
        Write-Opt ("Cache em falta / Cache missing: " + $cacheMarker)
        if ($interactive) {
            $doPrewarm = Read-OptYesNo -Prompt 'Pre-carregar shaders/pipelines agora? Recomendado na primeira vez. / Prewarm shaders/pipelines now? Recommended on first run. [S/n]' -DefaultYes $true
        } else {
            $doPrewarm = $true
            Write-Opt 'Nao-interativo: a pre-carregar por defeito porque falta a cache / Non-interactive: prewarming by default because cache is missing.'
        }
    }
    if ($doPrewarm) {
        Write-Opt ''
        Write-Opt 'A pre-carregar shaders/pipelines do jogo (sem jogar) / Prewarming game shaders/pipelines (no gameplay)...'
        Write-Opt ("Comando / Command: " + $prewarmCmd)
        $prewarmCode = Invoke-ChildPowerShell -ScriptPath $prewarmScript -Arguments $prewarmArgs
        if ($prewarmCode -ne 0) {
            Write-Opt ("AVISO/WARN: pre-carregamento terminou com codigo / prewarm exited with code " + $prewarmCode + "; a continuar para o jogo / continuing to launch.") -Color 'Yellow'
        } else {
            Write-Opt 'Pre-carregamento concluido / Prewarm finished.'
        }
    } else {
        Write-Opt 'Pre-carregamento saltado / Prewarm skipped.'
    }
}

Write-Opt ''
Write-Opt ("A iniciar o jogo com qualidade " + $Quality + " via jogar.ps1 / Launching the game with quality " + $Quality + " via jogar.ps1...")
Write-Opt ("Comando / Command: " + $launchCmd)
Write-Opt ("Logs: " + (Join-Path $root '_Logs'))
$code = Invoke-ChildPowerShell -ScriptPath $jogarScript -Arguments $launchArgs
if ($code -ne 0) {
    Write-Opt ("jogar.ps1 terminou com codigo / exited with code " + $code + ". Ver/See _Logs.") -Color 'Yellow'
}
exit $code
