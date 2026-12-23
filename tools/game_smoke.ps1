param(
    [string]$Game = '',
    [ValidateSet('0.5','0.7','0.8','0.9','1.0')][string]$Quality = '0.7',
    [string]$Replay = '',
    [int]$DurationSeconds = 60,
    [int]$StartDelaySeconds = 15,
    [int[]]$ScreenshotSeconds = @(20, 45),
    [string]$ArtifactsDir = '',
    [switch]$RunGame,
    [switch]$DryRun,
    [switch]$KeepRuntime
)
# Smoke/regression harness for a locally extracted release folder.
# Default behavior (no -RunGame) is a dry-run/no-launch validation.
# -RunGame requires -Game <folder containing eboot.bin>; nothing is hardcoded.
# Only the kyty_emulator.exe process(es) started by this harness are ever closed.
$ErrorActionPreference = 'Continue'
$script:Root = $PSScriptRoot
if (-not $script:Root) { $script:Root = Split-Path -Parent $MyInvocation.MyCommand.Path }
# This script lives in tools/, so the repository/package root is its parent folder.
$script:Root = Split-Path -Parent $script:Root
$script:KytyExe = Join-Path $script:Root 'kyty_emulator.exe'
$script:Invariant = [System.Globalization.CultureInfo]::InvariantCulture

function Write-Ok([string]$Message) { Write-Host "[OK] $Message" }
function Write-Warn([string]$Message) { Write-Host "[WARN] $Message" }
function Write-Fail([string]$Message) { Write-Host "[FAIL] $Message" }

if ($RunGame -and $DryRun) {
    Write-Fail 'Use either -RunGame or -DryRun, not both.'
    exit 2
}
if ($DurationSeconds -lt 5) {
    Write-Fail "-DurationSeconds must be at least 5 (got $DurationSeconds)."
    exit 2
}
if ($StartDelaySeconds -lt 0) {
    Write-Fail "-StartDelaySeconds must be >= 0 (got $StartDelaySeconds)."
    exit 2
}

$jogarPath = Join-Path $script:Root 'jogar.ps1'
$benchPath = Join-Path $script:Root 'tools\bench.py'
$replayFixture = Join-Path $script:Root 'tools\replays\smoke.txt'
if (-not (Test-Path -LiteralPath $jogarPath -PathType Leaf)) {
    Write-Fail "jogar.ps1 not found under $($script:Root)"
    exit 2
}
if (-not (Test-Path -LiteralPath $benchPath -PathType Leaf)) {
    Write-Fail "tools/bench.py not found under $($script:Root)"
    exit 2
}

# -Game is optional only for the no-run dry validation (CI-safe); -RunGame requires it.
$gameResolved = ''
if (-not [string]::IsNullOrWhiteSpace($Game)) {
    if (-not (Test-Path -LiteralPath $Game -PathType Container)) {
        Write-Fail "Game folder not found: $Game"
        exit 2
    }
    $gameResolved = (Resolve-Path -LiteralPath $Game).Path
    if (-not (Test-Path -LiteralPath (Join-Path $gameResolved 'eboot.bin') -PathType Leaf)) {
        Write-Fail "eboot.bin not found in $gameResolved (pass the folder containing eboot.bin, e.g. PPSA23566-app0)."
        exit 2
    }
}
if ($RunGame -and -not $gameResolved) {
    Write-Fail '-RunGame requires -Game <folder containing eboot.bin>; no game path is hardcoded.'
    exit 2
}

$visualPatchRel = if ($Quality -eq '0.5') {
    'ufc6-visual-01.004.performance.json'
} elseif ($Quality -eq '0.8') {
    'ufc6-visual-01.004.quality08.json'
} elseif ($Quality -eq '0.9') {
    'ufc6-visual-01.004.quality09.json'
} elseif ($Quality -eq '1.0') {
    'ufc6-visual-01.004.quality10.json'
} else {
    'ufc6-visual-01.004.json'
}
$runtimeRequired = @('kyty_emulator.exe', 'rdna1\ufc6_barycentric_layer.json', 'shaders', 'fsr', 'shader_map.json', $visualPatchRel)
$runtimeMissing = New-Object System.Collections.Generic.List[string]
foreach ($rel in $runtimeRequired) {
    if (-not (Test-Path -LiteralPath (Join-Path $script:Root $rel))) { $runtimeMissing.Add($rel) }
}
if ($runtimeMissing.Count -gt 0) {
    $missingText = ($runtimeMissing.ToArray() -join ', ')
    if ($RunGame -or $gameResolved) {
        Write-Fail "Missing runtime files: $missingText. Extract the Release ZIP or run from the payload folder."
        exit 2
    }
    Write-Host "[INFO] Runtime payload not present in this checkout (expected on a Git clone): $missingText"
} else {
    Write-Ok 'runtime payload files present'
}

function New-PeriodicReplayLines {
    param([int]$Seconds = 600)
    $lines = New-Object System.Collections.Generic.List[string]
    $lines.Add('0.000 0 128 128 128 128 0 0')
    $i = 0
    for ($t = 12.0; $t -le $Seconds; $t += 1.8) {
        if (($i % 2) -eq 0) {
            $upT = $t - 0.6
            if ($upT -ge 0.0) {
                # Up (0x10 = 16 decimal): hold 0.12 s, 0.6 s before the Cross tap.
                $lines.Add([string]::Format($script:Invariant, '{0:F3} 16 128 128 128 128 0 0', $upT))
                $lines.Add([string]::Format($script:Invariant, '{0:F3} 0 128 128 128 128 0 0', ($upT + 0.12)))
            }
        }
        # Cross (0x4000 = 16384 decimal): 0.12 s tap every 1.8 s.
        $lines.Add([string]::Format($script:Invariant, '{0:F3} 16384 128 128 128 128 0 0', $t))
        $lines.Add([string]::Format($script:Invariant, '{0:F3} 0 128 128 128 128 0 0', ($t + 0.12)))
        $i++
    }
    return $lines.ToArray()
}

function Test-ReplayLines {
    param([string[]]$Lines)
    $rx = '^\s*\d+(?:\.\d+)?\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s*$'
    $nonEmpty = 0
    $valid = 0
    foreach ($line in @($Lines)) {
        if ($null -eq $line) { continue }
        if ($line.Trim().Length -eq 0) { continue }
        $nonEmpty++
        if ($line -match $rx) { $valid++ }
    }
    return ($nonEmpty -gt 0 -and $valid -eq $nonEmpty)
}

function Quote-ProcessArg {
    param([string]$Value)
    if ($Value -match '[\s"]') {
        return '"' + ($Value -replace '"', '\"') + '"'
    }
    return $Value
}

function Get-OwnKytyProcess {
    param([int]$ProcessId, [string]$ExpectedExe)
    $proc = Get-Process -Id $ProcessId -ErrorAction SilentlyContinue
    if (-not $proc) { return $null }
    try {
        if ($proc.ProcessName -ne 'kyty_emulator') { return $null }
        $procPath = ''
        try { $procPath = [string]$proc.Path } catch { $procPath = '' }
        if ($procPath -and ($procPath.ToLowerInvariant() -ne $ExpectedExe.ToLowerInvariant())) { return $null }
    } catch {
        return $null
    }
    return $proc
}

$replayLines = $null
$replaySource = ''
if (-not [string]::IsNullOrWhiteSpace($Replay)) {
    if (-not (Test-Path -LiteralPath $Replay -PathType Leaf)) {
        Write-Fail "Replay file not found: $Replay"
        exit 2
    }
    $replayLines = @(Get-Content -LiteralPath $Replay -ErrorAction Stop)
    $replaySource = "custom replay: $Replay"
} else {
    $tempReplay = Join-Path $env:TEMP 'readme_replay.txt'
    if (Test-Path -LiteralPath $tempReplay -PathType Leaf) {
        $replayLines = @(Get-Content -LiteralPath $tempReplay -ErrorAction Stop)
        $replaySource = "temp replay: $tempReplay"
    } elseif (Test-Path -LiteralPath $replayFixture -PathType Leaf) {
        $replayLines = @(Get-Content -LiteralPath $replayFixture -ErrorAction Stop)
        $replaySource = "fixture replay: $replayFixture"
    } else {
        $replayLines = @(New-PeriodicReplayLines -Seconds 600)
        $replaySource = 'generated periodic Cross/Up replay'
    }
}
if (-not (Test-ReplayLines -Lines $replayLines)) {
    Write-Fail "Replay format invalid ($replaySource): expected '<time> <buttons> 128 128 128 128 0 0' lines."
    exit 2
}
Write-Ok ("replay: {0} ({1} non-empty lines)" -f $replaySource, @($replayLines | Where-Object { $_ -and $_.Trim().Length -gt 0 }).Count)

if (-not $RunGame) {
    Write-Host 'DRY RUN: no game will be launched (pass -RunGame -Game <folder> to run).'
    Write-Host "  jogar.ps1:  $jogarPath"
    Write-Host "  quality:    $Quality -> $visualPatchRel"
    if ($gameResolved) { Write-Host "  game:       $gameResolved" } else { Write-Host '  game:       <not supplied; -Game is required with -RunGame>' }
    Write-Host "  duration:   ${DurationSeconds}s; replay start file at +${StartDelaySeconds}s"
    Write-Host "  screenshots: $((@($ScreenshotSeconds | Sort-Object -Unique)) -join ', ')s via temp PrintWindow helper"
    Write-Host '  replay env: KYTY_DEBUG_PAD_REPLAY=<temp>\replay.txt; KYTY_DEBUG_PAD_REPLAY_START_FILE=<temp>\start_go.txt'
    exit 0
}

# ---------------------------------------------------------------------------
# Run mode
# ---------------------------------------------------------------------------
$preProcs = @(Get-Process -Name 'kyty_emulator' -ErrorAction SilentlyContinue)
if ($preProcs.Count -gt 0) {
    $preIds = ($preProcs | ForEach-Object { $_.Id }) -join ','
    Write-Fail "kyty_emulator.exe is already running (pid=$preIds). Close it first; this harness only closes kyty instances it starts."
    exit 2
}

$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
if ([string]::IsNullOrWhiteSpace($ArtifactsDir)) {
    $ArtifactsDir = Join-Path $env:TEMP ("ufc6-game-smoke_{0}" -f $stamp)
}
if (-not (Test-Path -LiteralPath $ArtifactsDir)) {
    New-Item -ItemType Directory -Path $ArtifactsDir -Force | Out-Null
}
$ArtifactsDir = (Resolve-Path -LiteralPath $ArtifactsDir).Path
$shotsDir = Join-Path $ArtifactsDir 'shots'
if (-not (Test-Path -LiteralPath $shotsDir)) {
    New-Item -ItemType Directory -Path $shotsDir -Force | Out-Null
}
$runDir = Join-Path $env:TEMP ("ufc6-game-smoke-run_{0}_{1}" -f $stamp, $PID)
if (-not (Test-Path -LiteralPath $runDir)) {
    New-Item -ItemType Directory -Path $runDir -Force | Out-Null
}
$replayTarget = Join-Path $runDir 'replay.txt'
$startFile = Join-Path $runDir 'start_go.txt'
$helperCs = Join-Path $runDir 'PrintWindowShot.cs'
$launcherStdout = Join-Path $runDir 'jogar_stdout.txt'
$launcherStderr = Join-Path $runDir 'jogar_stderr.txt'

$logsDir = Join-Path $script:Root '_Logs'
$logsDirExisted = Test-Path -LiteralPath $logsDir
$preLogs = @()
if ($logsDirExisted) {
    $preLogs = @(Get-ChildItem -LiteralPath $logsDir -Filter 'jogar_*.log' -File -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
}

$prevReplayEnv = [Environment]::GetEnvironmentVariable('KYTY_DEBUG_PAD_REPLAY', 'Process')
$prevStartEnv = [Environment]::GetEnvironmentVariable('KYTY_DEBUG_PAD_REPLAY_START_FILE', 'Process')
$launcherProc = $null
$ownKytyIds = @()
$logPath = ''
$failures = New-Object System.Collections.Generic.List[string]
$exitCode = 1
$shotTimes = @($ScreenshotSeconds | Sort-Object -Unique)
$pythonExe = ''
try {
    $pyCmd = Get-Command python -ErrorAction SilentlyContinue
    if ($pyCmd -and $pyCmd.Path) { $pythonExe = $pyCmd.Path }
} catch { $pythonExe = '' }

try {
    # Replay/start files are inside the temp scratch folder; env is inherited by jogar.ps1/emulator.
    [System.IO.File]::WriteAllLines($replayTarget, [string[]]$replayLines, (New-Object System.Text.UTF8Encoding($false)))
    $env:KYTY_DEBUG_PAD_REPLAY = $replayTarget
    $env:KYTY_DEBUG_PAD_REPLAY_START_FILE = $startFile

    # Temp PrintWindow helper: compile from a generated temp C# file (no repo changes).
    $helperSource = @'
using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;

namespace Ufc6Smoke
{
    public static class PrintWindowShot
    {
        private delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);
        [StructLayout(LayoutKind.Sequential)]
        private struct RECT { public int Left; public int Top; public int Right; public int Bottom; }

        [DllImport("user32.dll")]
        private static extern bool EnumWindows(EnumWindowsProc cb, IntPtr lParam);
        [DllImport("user32.dll")]
        private static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
        [DllImport("user32.dll")]
        private static extern bool IsWindowVisible(IntPtr hWnd);
        [DllImport("user32.dll")]
        private static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
        [DllImport("user32.dll")]
        private static extern bool PrintWindow(IntPtr hWnd, IntPtr hdcBlt, uint nFlags);

        public static string Capture(int pid, string path)
        {
            IntPtr best = IntPtr.Zero;
            int bestArea = 0;
            EnumWindows(delegate(IntPtr h, IntPtr l)
            {
                uint wp;
                GetWindowThreadProcessId(h, out wp);
                if (wp != (uint)pid) return true;
                if (!IsWindowVisible(h)) return true;
                RECT r;
                if (!GetWindowRect(h, out r)) return true;
                int w = r.Right - r.Left;
                int hh = r.Bottom - r.Top;
                if (w <= 0 || hh <= 0) return true;
                if (w * hh > bestArea) { bestArea = w * hh; best = h; }
                return true;
            }, IntPtr.Zero);
            if (best == IntPtr.Zero) return "no-window";
            RECT wr;
            if (!GetWindowRect(best, out wr)) return "no-rect";
            int width = Math.Max(1, wr.Right - wr.Left);
            int height = Math.Max(1, wr.Bottom - wr.Top);
            using (Bitmap bmp = new Bitmap(width, height, PixelFormat.Format32bppArgb))
            {
                bool ok = false;
                using (Graphics g = Graphics.FromImage(bmp))
                {
                    IntPtr hdc = g.GetHdc();
                    try
                    {
                        ok = PrintWindow(best, hdc, 2);
                        if (!ok) ok = PrintWindow(best, hdc, 0);
                    }
                    finally
                    {
                        g.ReleaseHdc(hdc);
                    }
                }
                if (!ok) return "printwindow-failed";
                bmp.Save(path, ImageFormat.Png);
            }
            return string.Format(System.Globalization.CultureInfo.InvariantCulture, "{0}x{1}", width, height);
        }
    }
}
'@
    [System.IO.File]::WriteAllText($helperCs, $helperSource, (New-Object System.Text.UTF8Encoding($false)))
    if (-not ('Ufc6Smoke.PrintWindowShot' -as [type])) {
        $sourceText = [System.IO.File]::ReadAllText($helperCs, [System.Text.Encoding]::UTF8)
        Add-Type -TypeDefinition $sourceText -ReferencedAssemblies @('System.dll', 'System.Core.dll', 'System.Drawing.dll') -ErrorAction Stop
    }
    Write-Ok "PrintWindow helper compiled from temp file $helperCs"

    $psExe = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    if (-not (Test-Path -LiteralPath $psExe -PathType Leaf)) { $psExe = 'powershell.exe' }
    $jogarArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $jogarPath, '-Game', $gameResolved, '-Quality', $Quality)
    $argLine = ($jogarArgs | ForEach-Object { Quote-ProcessArg $_ }) -join ' '
    Write-Host "Launching: $psExe $argLine"
    $launcherProc = Start-Process -FilePath $psExe -ArgumentList $argLine -WorkingDirectory $runDir -PassThru -RedirectStandardOutput $launcherStdout -RedirectStandardError $launcherStderr

    # Wait for the new kyty_emulator process (none existed before this launch).
    $detectDeadline = (Get-Date).AddSeconds(45)
    $ownIds = @()
    while ((Get-Date) -lt $detectDeadline) {
        $found = @(Get-Process -Name 'kyty_emulator' -ErrorAction SilentlyContinue)
        if ($found.Count -gt 0) {
            $ownIds = @($found | ForEach-Object { [int]$_.Id })
            break
        }
        if ($launcherProc.HasExited) { break }
        Start-Sleep -Milliseconds 500
    }
    if ($ownIds.Count -eq 0) {
        $failures.Add('kyty_emulator.exe did not start (or jogar.ps1 exited early)')
        Write-Fail $failures[$failures.Count - 1]
    } else {
        $ownKytyIds = $ownIds
        Write-Ok ("kyty_emulator started pid={0}" -f ($ownKytyIds -join ','))
        $startTime = Get-Date
        $startCreated = $false
        $nextShotIndex = 0
        $exitEarly = $false
        $wasRunning = $true
        while ($true) {
            $elapsed = ((Get-Date) - $startTime).TotalSeconds
            $alive = @()
            foreach ($id in $ownKytyIds) {
                $proc = Get-Process -Id $id -ErrorAction SilentlyContinue
                if ($proc) { $alive += $proc }
            }
            if ($alive.Count -eq 0) {
                $exitEarly = $wasRunning
                break
            }
            if (-not $startCreated -and $elapsed -ge $StartDelaySeconds) {
                [System.IO.File]::WriteAllText($startFile, '')
                $startCreated = $true
                Write-Ok ("replay start file created at +{0:F1}s" -f $elapsed)
            }
            while ($nextShotIndex -lt $shotTimes.Count -and $elapsed -ge $shotTimes[$nextShotIndex]) {
                $shotSec = $shotTimes[$nextShotIndex]
                $shotPath = Join-Path $shotsDir ("shot_{0:D3}s.png" -f $shotSec)
                $shotStatus = 'helper-failed'
                try {
                    $shotStatus = [Ufc6Smoke.PrintWindowShot]::Capture([int]$ownKytyIds[0], $shotPath)
                } catch {
                    $shotStatus = 'error: ' + $_.Exception.Message
                }
                if ($shotStatus -match '^\d+x\d+$') {
                    Write-Ok ("screenshot at +{0}s: {1} -> {2}" -f $shotSec, $shotStatus, $shotPath)
                } else {
                    if (Test-Path -LiteralPath $shotPath) { Remove-Item -LiteralPath $shotPath -Force -ErrorAction SilentlyContinue }
                    Write-Warn ("screenshot at +{0}s failed: {1}" -f $shotSec, $shotStatus)
                }
                $nextShotIndex++
            }
            if ($elapsed -ge $DurationSeconds) { break }
            Start-Sleep -Milliseconds 500
        }
        if ($exitEarly) {
            $failures.Add("kyty_emulator.exe exited before ${DurationSeconds}s")
            Write-Fail $failures[$failures.Count - 1]
        }
        if (-not $startCreated) {
            $failures.Add('replay start file was not created before the run ended')
            Write-Fail $failures[$failures.Count - 1]
        }
    }

    # Close only the kyty instances started by this run, then wait for jogar.ps1 to flush its log.
    if ($ownKytyIds.Count -gt 0) {
        Write-Host 'Closing only the kyty_emulator process started by this harness...'
        foreach ($id in $ownKytyIds) {
            $proc = Get-OwnKytyProcess -ProcessId $id -ExpectedExe $script:KytyExe
            if (-not $proc) { continue }
            try { [void]$proc.CloseMainWindow() } catch { }
        }
        $closeDeadline = (Get-Date).AddSeconds(10)
        while ((Get-Date) -lt $closeDeadline) {
            $remaining = @()
            foreach ($id in $ownKytyIds) {
                if (Get-OwnKytyProcess -ProcessId $id -ExpectedExe $script:KytyExe) { $remaining += $id }
            }
            if ($remaining.Count -eq 0) { break }
            Start-Sleep -Milliseconds 250
        }
        foreach ($id in $ownKytyIds) {
            $proc = Get-OwnKytyProcess -ProcessId $id -ExpectedExe $script:KytyExe
            if ($proc) {
                try {
                    Stop-Process -Id $id -Force -ErrorAction Stop
                    Write-Warn "force-stopped only own kyty_emulator pid=$id"
                } catch { }
            }
        }
    }
    if ($launcherProc -and -not $launcherProc.HasExited) {
        if (-not $launcherProc.WaitForExit(10000)) {
            try { Stop-Process -Id $launcherProc.Id -Force -ErrorAction SilentlyContinue } catch { }
            Write-Warn "stopped own jogar.ps1 launcher pid=$($launcherProc.Id)"
        }
    }
    Start-Sleep -Milliseconds 500

    # Find the new log written to <repo>/_Logs and copy it to artifacts.
    $newLogs = @()
    if (Test-Path -LiteralPath $logsDir) {
        $newLogs = @(Get-ChildItem -LiteralPath $logsDir -Filter 'jogar_*.log' -File -ErrorAction SilentlyContinue |
            Where-Object { $preLogs -notcontains $_.FullName } | Sort-Object LastWriteTime)
    }
    if ($newLogs.Count -gt 0) {
        $logPath = $newLogs[$newLogs.Count - 1].FullName
        Copy-Item -LiteralPath $logPath -Destination (Join-Path $ArtifactsDir 'jogar.log') -Force -ErrorAction SilentlyContinue
        Write-Ok "log: $logPath (copied to artifacts)"
    } else {
        $failures.Add('no new _Logs/jogar_*.log was produced')
        Write-Fail $failures[$failures.Count - 1]
    }
    if (Test-Path -LiteralPath $launcherStdout) { Copy-Item -LiteralPath $launcherStdout -Destination (Join-Path $ArtifactsDir 'jogar_stdout.txt') -Force -ErrorAction SilentlyContinue }
    if (Test-Path -LiteralPath $launcherStderr) { Copy-Item -LiteralPath $launcherStderr -Destination (Join-Path $ArtifactsDir 'jogar_stderr.txt') -Force -ErrorAction SilentlyContinue }

    if ($logPath) {
        $logLines = @(Get-Content -LiteralPath $logPath -ErrorAction SilentlyContinue)
        # tools/bench.py summary (preferred) ...
        if ($pythonExe -and (Test-Path -LiteralPath $benchPath -PathType Leaf)) {
            $benchRaw = & $pythonExe $benchPath $logPath 2>&1
            $benchExit = $LASTEXITCODE
            $benchText = ($benchRaw | Out-String).TrimEnd()
            if ($benchText.Length -gt 0) {
                Write-Host '--- tools/bench.py summary ---'
                Write-Host $benchText
            }
            if ($benchExit -ne 0) { $failures.Add("tools/bench.py exited with code $benchExit") }
        } else {
            Write-Warn 'python/bench.py unavailable; reporting fps with own drain-stats regex only.'
        }

        # ... plus own regex parse for independent fps reporting and error checks.
        $fpsValues = @()
        $errorLines = @()
        for ($i = 0; $i -lt $logLines.Count; $i++) {
            $line = [string]$logLines[$i]
            if ($line -match '^drain-stats:.*?frames=(\d+)\s+\(([\d.]+)/s\)') {
                $fpsValues += [double]$Matches[2]
            }
            if ($line -match '(?i)\b(error|fatal)\b' -or
                $line -match '(?i)materializ\w*[\s_-]*fail' -or
                $line -match '(?i)fail\w*\s+to\s+materializ') {
                $errorLines += ("line {0}: {1}" -f ($i + 1), $line.Trim())
            }
        }
        if ($fpsValues.Count -gt 0) {
            $sortedFps = @($fpsValues | Sort-Object)
            $medianFps = $sortedFps[[int][Math]::Floor(($sortedFps.Count - 1) / 2)]
            $maxFps = ($sortedFps | Measure-Object -Maximum).Maximum
            Write-Ok ("fps intervals={0} median={1:F1} max={2:F1}" -f $sortedFps.Count, $medianFps, $maxFps)
        } else {
            $failures.Add('no drain-stats fps intervals found in log')
            Write-Fail $failures[$failures.Count - 1]
        }
        if ($errorLines.Count -gt 0) {
            $failures.Add("log contains $($errorLines.Count) Error/Fatal/materialize-failed line(s)")
            Write-Fail $failures[$failures.Count - 1]
            $show = @($errorLines | Select-Object -First 10)
            foreach ($entry in $show) { Write-Host "  $entry" }
        } else {
            Write-Ok 'log has 0 Error/Fatal/materialize-failed lines'
        }
    }

    if ($failures.Count -eq 0) {
        $exitCode = 0
    } else {
        $exitCode = 1
    }
} catch {
    $failures.Add('unexpected: ' + $_.Exception.Message)
    Write-Fail $failures[$failures.Count - 1]
    $exitCode = 1
} finally {
    # Safety net: close only tracked own kyty pids (never pre-existing/other processes).
    if ($ownKytyIds.Count -gt 0) {
        foreach ($id in $ownKytyIds) {
            $proc = Get-OwnKytyProcess -ProcessId $id -ExpectedExe $script:KytyExe
            if (-not $proc) { continue }
            try { [void]$proc.CloseMainWindow() } catch { }
        }
        Start-Sleep -Milliseconds 500
        foreach ($id in $ownKytyIds) {
            $proc = Get-OwnKytyProcess -ProcessId $id -ExpectedExe $script:KytyExe
            if ($proc) {
                try { Stop-Process -Id $id -Force -ErrorAction SilentlyContinue; Write-Warn "force-stopped own kyty_emulator pid=$id" } catch { }
            }
        }
    }
    if ($launcherProc -and -not $launcherProc.HasExited) {
        if (-not $launcherProc.WaitForExit(5000)) {
            try { Stop-Process -Id $launcherProc.Id -Force -ErrorAction SilentlyContinue } catch { }
        }
    }
    if ($null -eq $prevReplayEnv) { Remove-Item Env:\KYTY_DEBUG_PAD_REPLAY -ErrorAction SilentlyContinue } else { $env:KYTY_DEBUG_PAD_REPLAY = $prevReplayEnv }
    if ($null -eq $prevStartEnv) { Remove-Item Env:\KYTY_DEBUG_PAD_REPLAY_START_FILE -ErrorAction SilentlyContinue } else { $env:KYTY_DEBUG_PAD_REPLAY_START_FILE = $prevStartEnv }

    # Preserve diagnostics, then clean generated repo log and temp scratch runtime.
    if (Test-Path -LiteralPath $launcherStdout) { Copy-Item -LiteralPath $launcherStdout -Destination (Join-Path $ArtifactsDir 'jogar_stdout.txt') -Force -ErrorAction SilentlyContinue }
    if (Test-Path -LiteralPath $launcherStderr) { Copy-Item -LiteralPath $launcherStderr -Destination (Join-Path $ArtifactsDir 'jogar_stderr.txt') -Force -ErrorAction SilentlyContinue }
    if (Test-Path -LiteralPath $logsDir) {
        $newLogsNow = @(Get-ChildItem -LiteralPath $logsDir -Filter 'jogar_*.log' -File -ErrorAction SilentlyContinue |
            Where-Object { $preLogs -notcontains $_.FullName })
        $copiedLog = Test-Path -LiteralPath (Join-Path $ArtifactsDir 'jogar.log')
        foreach ($lf in $newLogsNow) {
            if (-not $copiedLog) {
                Copy-Item -LiteralPath $lf.FullName -Destination (Join-Path $ArtifactsDir 'jogar.log') -Force -ErrorAction SilentlyContinue
                $copiedLog = $true
            }
            Remove-Item -LiteralPath $lf.FullName -Force -ErrorAction SilentlyContinue
        }
        if (-not $logsDirExisted) {
            $left = @(Get-ChildItem -LiteralPath $logsDir -Force -ErrorAction SilentlyContinue)
            if ($left.Count -eq 0) { Remove-Item -LiteralPath $logsDir -Force -ErrorAction SilentlyContinue }
        }
    }
    if ($KeepRuntime) {
        Write-Host "[INFO] -KeepRuntime: keeping scratch folder $runDir"
    } elseif (Test-Path -LiteralPath $runDir) {
        Remove-Item -LiteralPath $runDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}

if ($failures.Count -gt 0) {
    Write-Host '--- smoke failures ---'
    foreach ($failure in $failures) { Write-Host "  - $failure" }
}
Write-Host ("Artifacts: {0}" -f $ArtifactsDir)
if ($exitCode -eq 0) {
    Write-Host 'GAME SMOKE PASS'
} else {
    Write-Host 'GAME SMOKE FAIL'
}
exit $exitCode
