# Intro A/B: shipped defaults vs thread-count barrier switches

Date: 2026-12-21. Machine: AMD Radeon RX 5700 XT, AMD proprietary driver 26.12.1, 12 CPU threads,
`rebar=0`, 1920x1080 fullscreen (`Fifo`). Same release payload as `docs/LIVE-VALIDATION.md`.
Placeholders: `<repo>` = release folder, `<game-folder>` = folder containing `eboot.bin`
(PPSA23566-app0), `<temp>` = scratch outside `<repo>`, `<source-clone>` = matching source tree
(`KytyPS5-UFC6-v135`).

## Question and shipped defaults

All runs used the shipped `jogar.ps1` environment and arguments, quality 0.7, with the shipped
`KYTY_PORTABILITY_FORCE=1` still on. The four tested configurations differ only in one extra
environment variable, applied on top of the shipped defaults:

| Config | Extra env | Notes |
|---|---|---|
| baseline | (none) | shipped `jogar.ps1` defaults; run twice (`base` 16:00, `base2` 16:17) |
| coalesce | `KYTY_THREADCOUNT_BARRIER_COALESCE=1` | source: `renderCompute.cpp:1736-1750`, only read when a thread-count dispatch is deferred |
| inchain | `KYTY_TC_IN_CHAIN=1` | source: `renderCompute.cpp:1623-1631`, `dispatchThreadGroups.cpp:43-52` |
| narrow | `KYTY_TC_BARRIER_NARROW=1` | source: `renderCompute.cpp:1634-1642`, `dispatchThreadGroups.cpp:33-41` |

Exact env names were verified in `<source-clone>` and in the shipped `kyty_emulator.exe` (both root
and the old temp backup contain the strings and their marker strings). `jogar.ps1` and
`precarregar-cache.ps1` do **not** set or overwrite these three names (grep verified), but the task
requires an explicit temp copy, so a temp copy of `jogar.ps1` was used outside `<repo>`:

- `$root` pinned to `<repo>` (only in the temp copy);
- immediately before launching `kyty_emulator.exe`, the temp copy applies the extra env from
  `$env:KYTY_LAB_EXTRA_ENV` and prints it, so it lands after every built-in env line:

```powershell
# inserted only in <temp>\jogar_ab.ps1, after jogar's own env block
if ($env:KYTY_LAB_EXTRA_ENV) {
    foreach ($pair in ($env:KYTY_LAB_EXTRA_ENV -split ';')) {
        $kv = $pair -split '=', 2
        if ($kv.Length -eq 2 -and $kv[0].Trim()) {
            Set-Item -Path ("env:" + $kv[0].Trim()) -Value $kv[1].Trim()
            Write-Host ("[LAB] extra env set: " + $kv[0].Trim() + "=" + $kv[1].Trim())
        }
    }
}
```

The temp wrapper set `KYTY_LAB_EXTRA_ENV=<NAME>=1` for each variant; the variant's stdout contained
`[LAB] extra env set: <NAME>=1` in `ab_coalesce`, `ab_inchain` and `ab_narrow` (baseline had no extra
env).

Shipped defaults recorded for every run (log line `portability: ... rebar=0 tier=default force=1
gated=[none] replacements=shaders(44/44)`): `KYTY_TRINITY_MODE=0`, `KYTY_PORTABILITY_TIER=default`,
`KYTY_PORTABILITY_FORCE=1`, `KYTY_DCE_PLAN_ROOTS=1`,
`KYTY_DCE_PLAN_ROOTS_HASHES=47e9336dc80f381f,a8faef16ddd2db27`,
`KYTY_PRO_SKIP_SHADERS=939730bf775eaf46,4136896e866848ff`, `KYTY_SUBMIT_MIN_INTERVAL_US=1000`,
`KYTY_UNMAP_DRAIN_NEEDED=3`, `KYTY_SHADOW_INTERVAL=0` (at A/B time; current shipped default is `2`, see docs/FIDELITY-AB.md), `KYTY_GC_DIRTY_INTERVAL=30`, the launcher
`on` set (including `KYTY_COMPUTE_CHAIN`, `KYTY_INDIRECT_IN_CHAIN`, `KYTY_THREADCOUNT_MERGE`,
`KYTY_THREADCOUNT_BATCH`, `KYTY_THREADCOUNT_BATCH_TRUST_CHAIN`, `KYTY_STAGING_DEVICE`, etc.) and
the barrier opt-outs (`KYTY_GLOBAL_BARRIER_LITE=0`, `KYTY_SHADER_BARRIER_NARROW=0`,
`KYTY_UPLOAD_BATCH_NARROW=0`, `KYTY_FILL_BATCH_NARROW=0`, `KYTY_TILER_BARRIER_NARROW=0`,
`KYTY_UPSCALER_BARRIER_NARROW=0`); numeric `=2` switches as in `jogar.ps1`. `KYTY_TC_IN_CHAIN` and
`KYTY_TC_BARRIER_NARROW` are not portability-gated in the source; barrier-coalesce only matters
inside a deferred thread-count batch.

## Method

- Replay: `<temp>/readme_replay.txt`; replay start file created at +15 s after emulator detection;
  each run lasted 240 s, then the wrapper closed only its own `kyty_emulator` process. All runs
  exited 0 without early exit or crash; no emulator was left running.
- Isolation: each run used a fresh temp working directory with an identical copy of the warmed
  `_PipelineCache` snapshot (`.bin` 19,375,655 bytes; every log reports `loaded 19375508 bytes from
  _PipelineCache\PPSA23566.bin`) and empty `_SaveData`/`_TempData`. Each run wrote its own updated
  cache in its temp directory only.
- Windows (confirmed against screenshots): interval 1 = boot, 2 = startup, 3-6 = menus, 7 =
  transition, **8-18 = intro cinematic** (screenshot at 100 s), 19-22 = pre-fight/cage face-off
  (screenshot at 215 s), **23-24 = tutorial HUD** `1/3 LAND 5 PUNCHES` (screenshot at 225 s).
  Intervals are the 10 s `drain-stats` rows in the log (`tools/bench.py` regex format).
- Screenshots at 100, 105, 215, 220, 225 s (PrintWindow, 1920x1080). Tutorial frames for all
  variants showed the same HUD scene with normal-looking hair/skin; this is a sampled visual check,
  not a visual soak.
- Logs were parsed with the same regex as `tools/bench.py` plus a small temp parser for per-interval
  windows and switch markers.

## Results

### Per-run window statistics

Values are per-run window medians; `fps` also shows mean and min-max. `n` is the number of 10 s
intervals in the window.

| Run | Config | Window (intervals) | n | fps median | fps mean | fps min-max | gpu-busy ms | gpu-gap ms | p50 ms | p95 ms | game% |
|---|---|---|---|---|---|---|---|---|---|---|---|
| base | shipped | intro (8-18) | 11 | 52.20 | 52.35 | 50.7-54.9 | 13.87 | 5.34 | 17 | 28.0 | 100 |
| base2 | shipped (repeat) | intro (8-18) | 11 | 51.50 | 51.82 | 48.4-55.9 | 14.06 | 5.36 | 17 | 29.0 | 100 |
| coalesce | FORCE + `THREADCOUNT_BARRIER_COALESCE=1` | intro (8-18) | 11 | 53.20 | 52.59 | 50.4-54.8 | 13.92 | 5.02 | 16 | 28.0 | 100 |
| inchain | FORCE + `TC_IN_CHAIN=1` | intro (8-18) | 11 | 54.50 | 54.45 | 52.8-55.9 | 13.42 | 5.01 | 16 | 26.0 | 100 |
| narrow | FORCE + `TC_BARRIER_NARROW=1` | intro (8-18) | 11 | 53.40 | 53.37 | 51.3-54.8 | 13.81 | 4.94 | 16 | 28.0 | 100 |
| base | shipped | pre-fight (19-22) | 4 | 41.15 | 41.67 | 38.5-45.9 | 17.82 | 5.97 | 20 | 41.0 | 95 |
| base2 | shipped (repeat) | pre-fight (19-22) | 4 | 40.90 | 41.80 | 36.9-48.5 | 18.34 | 5.93 | 20.5 | 39.5 | 95.5 |
| coalesce | FORCE + coalesce | pre-fight (19-22) | 4 | 42.15 | 43.55 | 38.7-51.2 | 17.99 | 5.48 | 19 | 38.5 | 95.5 |
| inchain | FORCE + in-chain | pre-fight (19-22) | 4 | 43.20 | 44.55 | 40.4-51.4 | 17.28 | 5.39 | 18.5 | 37.5 | 96 |
| narrow | FORCE + narrow | pre-fight (19-22) | 4 | 39.40 | 41.35 | 37.2-49.4 | 18.41 | 6.31 | 20 | 42.0 | 93.5 |
| base | shipped | tutorial (23-24) | 2 | 51.15 | 51.15 | 50.2-52.1 | 18.08 | 1.44 | 18.5 | 24.0 | 100 |
| base2 | shipped (repeat) | tutorial (23-24) | 2 | 56.30 | 56.30 | 55.6-57.0 | 15.95 | 1.81 | 16.5 | 22.5 | 100 |
| coalesce | FORCE + coalesce | tutorial (23-24) | 2 | 58.30 | 58.30 | 57.9-58.7 | 15.79 | 1.35 | 16 | 20.0 | 100 |
| inchain | FORCE + in-chain | tutorial (23-24) | 2 | 57.90 | 57.90 | 57.4-58.4 | 16.27 | 1.02 | 16 | 20.0 | 100 |
| narrow | FORCE + narrow | tutorial (23-24) | 2 | 56.80 | 56.80 | 55.0-58.6 | 16.23 | 1.41 | 16.5 | 20.0 | 100 |

Combined shipped baseline (base + base2 pooled intervals) and deltas of the single variant runs:

| Config | Window | n | fps median | fps mean | gpu-busy ms | gpu-gap ms | p50 | p95 | game% |
|---|---|---|---|---|---|---|---|---|---|
| shipped baseline (base+base2) | intro 8-18 | 22 | 51.90 | 52.08 | 13.95 | 5.35 | 17 | 28.5 | 100 |
| coalesce | intro 8-18 | 11 | 53.20 (+1.30) | 52.59 (+0.51) | 13.92 | 5.02 | 16 | 28.0 | 100 |
| inchain | intro 8-18 | 11 | 54.50 (+2.60) | 54.45 (+2.37) | 13.42 | 5.01 | 16 | 26.0 | 100 |
| narrow | intro 8-18 | 11 | 53.40 (+1.50) | 53.37 (+1.29) | 13.81 | 4.94 | 16 | 28.0 | 100 |
| shipped baseline (base+base2) | tutorial 23-24 | 4 | 53.85 | 53.73 | 16.89 | 1.57 | 18 | 23.0 | 100 |
| coalesce | tutorial 23-24 | 2 | 58.30 (+4.45) | 58.30 (+4.57) | 15.79 | 1.35 | 16 | 20.0 | 100 |
| inchain | tutorial 23-24 | 2 | 57.90 (+4.05) | 57.90 (+4.17) | 16.27 | 1.02 | 16 | 20.0 | 100 |
| narrow | tutorial 23-24 | 2 | 56.80 (+2.95) | 56.80 (+3.07) | 16.23 | 1.41 | 16 | 20.0 | 100 |

### Switch effectiveness in the logs

| Switch | Runtime markers | Effective in this route? |
|---|---|---|
| `KYTY_THREADCOUNT_BARRIER_COALESCE=1` | 0 `threadcount-barrier-coalesce: ON` lines | **No-op.** All 11 `threadcount-batch:` reports in every run say `deferred 0 of 50000 indirect dispatches ... flushes 0 (all reasons 0)`. In source `ThreadCountBarrierCoalesceOn()` is called only when `will_defer` is true, so the coalescing path never ran. |
| `KYTY_TC_IN_CHAIN=1` | 0 `tc-in-chain: skipped=` lines (expected every 5 s when the condition holds) | **Not observed / unverified.** The source only prints and applies the skip when `thread_count_merged && chain_candidate && !coalesce_tc`; that condition was not met in these logs. No measurable effect can be attributed. |
| `KYTY_TC_BARRIER_NARROW=1` | 44 `tc-barrier-narrow-args: narrowed=` lines (final counter 96,499); 0 `tc-barrier-narrow: before_merged=` lines | **Active only on the indirect-args barrier path** (`renderCompute.cpp` DispatchIndirect narrowing); the DispatchThreadGroups pre-barrier narrowing marker was not reached in this route. |

All five runs: 0 `Error`/`Fatal`/materialize-failed lines, 23 `Unresolved import stub` lines, 1
`Bc5UnormBlock` warning, 24 drain-stats intervals, identical `portability: ... force=1 gated=[none]`
line, cache loaded 19,375,508 bytes at start and no crash/early exit.

## Interpretation and recommendation

- **Intro cinematic is flat within run-to-run noise.** Shipped baseline gave 52.20 and 51.50 fps
  median (combined 51.90, mean 52.08, range 48.4-55.9). The three extra-env runs gave 53.20, 54.50
  and 53.40 fps median — +0.5 to +2.6 fps against the combined baseline, with the biggest apparent
  gain (`inchain`) in a switch that emitted no runtime marker at all. No repeatable intro gain is
  demonstrated.
- **Tutorial numbers are dominated by drift/sample size.** The two shipped baseline runs differed
  by 5.15 fps in the tutorial window (51.15 vs 56.30); the variant runs gave 56.80-58.30 fps, within
  ~2 fps of the second baseline run. Coalesce and in-chain have no active runtime marker, so their
  higher tutorial numbers cannot be attributed to the switch. With only 2 tutorial intervals per run
  and one run per switch, the data does not support a claim of improvement.
- **Coalesce is confirmed inactive on this route** (`deferred 0 of 50000`, 0 coalesce markers). It
  could only matter if a route actually defers thread-count dispatches; this route does not.
- **In-chain was not exercised** (0 marker lines) and remains unverified here.
- **Narrow is the only switch with runtime evidence** (indirect-args barrier narrowed 96,499 times),
  but its measured deltas (+1.50 fps intro median, +2.95 fps tutorial vs pooled baseline; +0.5 fps
  tutorial vs base2) are within the observed baseline repeat swing and it weakens a barrier on AMD.
  It should not be promoted from this evidence; any future trial needs repeated/interleaved runs,
  `KYTY_DEBUG_BARRIER_SOURCES=1`/zone data, a real fight, and visual verification.
- **Recommendation:** keep all three variables out of the shipped `jogar.ps1` defaults. The current
  shipped `FORCE=1` defaults already produced the main tutorial gain documented in
  `docs/PERF-AB-RESULTS.md`; these three switches added no clear benefit in this route.

## Limitations

- Single run per extra-env switch; only the baseline was repeated (twice). Run order was base ->
  coalesce -> in-chain -> narrow -> base2, and later runs tended to score slightly higher (driver OS
  cache, host load, thermal/clock state, background work), so ordering/warm-up cannot be separated
  from small effects even with identical per-run `_PipelineCache` snapshots.
- Host load was not controlled; other processes were running on the machine, and the repo was being
  edited concurrently (no script/config/payload changes by this validation). This is a plausible
  contributor to the few-fps differences.
- Tutorial window is only intervals 23-24 (two 10 s intervals) because the open-loop replay reaches
  the tutorial HUD at ~225 s; prior notes already observed tutorial drift over later intervals. The
  intro cinematic plays out because SKIP did not respond to replay taps.
- The run stopped at 240 s; no later fight or prolonged tutorial soak was captured. `p95`/`p99` come
  from the 10 s `frame-times` line; no per-shader zone, barrier-source, FSR-upscaler or GPU-zone data
  was collected (kept the env minimal to isolate the three switches).
- The repo working tree's `jogar.ps1`/`precarregar-cache.ps1` were updated by another process during
  the session to add `-Profile` support; the default no-profile env/argument path used here is
  unchanged. All A/B runs used the post-update temp copy with only the extra-env hook added; the
  baseline env/args were verified in every log (`force=1 gated=[none]`).
- Visual check was sampled (screenshots at 100/105/215/225 s); tutorial frames looked normal for all
  variants, but no continuous flicker capture was done. `visual_guard.py` was run on the separate
  smoke burst only (see `docs/LIVE-VALIDATION.md`).

## Cleanup

Repo runtime directories and files (`_Logs`, `_PipelineCache`, `_TempData`, `_SaveData`, `_Textures`,
`_DownloadData`, `_Diagnostics`, `_core-keep.txt`, `_start_stdout.txt`) were removed after the runs;
the temp wrapper, logs, screenshots and summary JSON stayed outside `<repo>`. No `kyty_emulator`
process remained running. Only `docs/LIVE-VALIDATION.md` and `docs/PERF-INTRO-AB.md` were added to
the repo by this task.
