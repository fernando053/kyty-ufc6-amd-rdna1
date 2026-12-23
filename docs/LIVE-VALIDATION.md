# Live validation: prewarm, native launcher selector, game smoke

Date: 2026-12-21. Machine: Windows PC with AMD Radeon RX 5700 XT, AMD proprietary driver
26.12.1, 12 CPU threads, `rebar=0`, 1920x1080 fullscreen (`Fifo` in the log). The release payload
(`kyty_emulator.exe`, `rdna1/`, `fsr/`, `shaders/`, `shader_map.json`, visual patch JSONs) was
present in `<repo>`; no script, config, payload or source file was modified by this validation.
Placeholders: `<repo>` = release folder, `<game-folder>` = folder containing `eboot.bin`
(PPSA23566-app0), `<temp>` = scratch folder outside the repo.

Replay used for live runs: `<temp>/readme_replay.txt` (Cross tap `0x4000` every 1.8 s from t=12 s,
periodic Up `0x10`; replay t=0 is the start-file creation). Observed route: startup/menus ->
EA Sports splash -> user agreement -> Brightness settings -> intro cinematic -> cage face-off ->
tutorial HUD ("1/3 LAND 5 PUNCHES"), reached at about 210-225 s wall. The intro cinematic's SKIP
prompt did not react to the replay Cross taps, so the cinematic plays out; the game was never left
open after a run.

## 1. Cache prewarm and launch

### Prewarm

Command (both runs):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File <repo>\precarregar-cache.ps1 `
  -Game <game-folder> -Quality 0.7
```

Two runs were made because `precarregar-cache.ps1` received a concurrent `-Profile` update in the
working tree between them; the default no-profile path and env block are unchanged.

| Run | Exit | Wall | Cache loaded | Work | Cache saved |
|---|---|---|---|---|---|
| 1 (15:52, new/empty `_PipelineCache`) | 0 | ~17 s | `initialized empty` | 1570 shaders replayed (8.2 s); 776 compute pipelines; `Preload only: pipelines loaded` | `Vulkan pipeline cache: saved 18115372 bytes to _PipelineCache\PPSA23566.bin` |
| 2 (15:59, existing cache) | 0 | ~17 s | `loaded 19375508 bytes` | 1617 shaders replayed (7.4 s); Graphics preload `66/66 (100%)`; 788 compute pipelines | `saved 19375508 bytes to _PipelineCache\PPSA23566.bin` |

Artifacts after run 1: `_PipelineCache/PPSA23566.bin` (18,115,372 bytes), `PPSA23566.shaders`
(9,825,141 bytes), `PPSA23566.mapmerged`; after run 2 the `.bin` was 19,375,655 bytes on disk
(19,375,508 bytes reported loaded/saved). Both prewarm logs had 0 Error/Fatal lines and 0 warnings;
one benign `Unresolved import stub` line was present. The `.log.err` files contain only layer
messages (`VK_AMD_memory_overallocation_behavior`, barycentric-to-explicit-vertex-parameter
rewrites). The first run printed `pipelines pre-carregadas 0/0 (100%)` because the new cache had no
graphics-preload lines yet; the second run printed `pipelines pre-carregadas 66/66 (100%)`.

### Warm launch through `jogar.ps1`

`jogar.ps1 -Game <game-folder> -Quality 0.7` was launched unmodified with the warmed `_PipelineCache`
in `<repo>` as working directory, replay env set, start file created at +15 s, run stopped after
60 s. Result: exit 0, 0 Error/Fatal/materialize-failed lines.

- Process detected 1.68 s after wrapper launch; window visible 0.28 s after emulator start; first
  frame shown 0.72 s after emulator start; first `drain-stats` at 10.06 s; replay start file at
  +15.05 s.
- Log: `Vulkan pipeline cache: loading _PipelineCache\PPSA23566.bin` -> `loaded 18115372 bytes`;
  `portability: ... tier=default force=1 gated=[none]`; `drain-stats` intervals: 36.5 fps
  (startup), then 60.0, 60.0, 60.0, 60.0 fps in menus. On exit the cache was saved at 19,375,508
  bytes.
- Screenshots (PrintWindow, 1920x1080): 25 s EA Sports splash; 35 s Electronic Arts User Agreement;
  45 s / 55 s Brightness settings. No visual anomaly was apparent in these frames.
- One warning (`format Bc5UnormBlock does not support storage access...`) and 3 unresolved import
  stub lines; neither was treated as an error by the log/error checks.

### Brief cold-cache comparison

For a direct comparison, a 45 s run was made with the same temp wrapper and an empty temp working
directory (no `_PipelineCache`), replay start at +15 s. Exit 0, 0 Error/Fatal lines; log shows
`Vulkan pipeline cache: initialized empty _PipelineCache\PPSA23566.bin`; cache saved at run end was
19,328,600 bytes.

| Metric | Cold cache | Warm cache (18,115,372 bytes loaded) |
|---|---|---|
| First frame shown (after emulator start) | 1.12 s | 0.72 s |
| First `drain-stats` | 10.16 s | 10.06 s |
| Startup interval fps | 33.0 fps | 36.5 fps |
| Menus | 60.0 fps | 60.0 fps |
| 25 s screenshot | EA Sports splash | EA Sports splash |
| 35 s screenshot | User Agreement with ACCEPT still highlighted | User Agreement transition/accept page |

Warm loading is measurably faster (about 0.4 s to first frame and +3.5 fps in the startup interval),
but both paths still spend ~7.8-8.2 s replaying the 1570/1617 shader permutations from the shader
map, so the wall-clock startup difference in this setup is modest. The route is open-loop and the
replay timing relative to game readiness can shift by part of an interval; no error appeared in
either run.

## 2. Native launcher quality selector (`UFC6-Launcher.exe`)

Artifact checked (2026-12-21 snapshot): `<repo>/UFC6-Launcher.exe`, 516,608 bytes, SHA-256
`6231e1a3f6376d67d106f62a81716a0b71478f85d40b10a88e0b46f7188b6de2` (matches
`source/LAUNCHER-UI-REPORT.md`). The launcher has since been rebuilt; the intermediate rebuild was
516,608 bytes, SHA-256 `4e5394ea1b8b42f6d7b9b29ff5e0e3b736f6f07795c8cb7a5397c0e16f6ebfef`, and
the current root `UFC6-Launcher.exe` is 516,608 bytes, SHA-256
`7a217b99f1dcb93e0ebb5872bf4651f65c9344841b5f9d4932407242191ad853` (HDR toggle hidden/disabled,
no `--hdr`; `--selftest` exit 0; see `docs/LAUNCHER-HDR-GUARD.md`).

### Self-test

`Start-Process .\UFC6-Launcher.exe -ArgumentList "--selftest" -Wait -PassThru` exited **0** both with
`UFC6CHEATS_TESTKEY=1` and without it. (The GUI-subsystem exe returns no stdout and `&` does not set
`$LASTEXITCODE`; `Start-Process -Wait -PassThru` was required to read the exit code.) The self-test
includes checks `9050`-`9055` (option-table shape/default, legacy no-visual-file path, 0.7/0.5/0.8
file selection, missing-variant fallback to 0.7, run-folder validation with a selected variant, and
Restore defaults returning to 0.7) and starts no engine.

### Binary strings

- ASCII: `amd_quality` (present); `E:\Games` absent.
- UTF-16LE: `ufc6-visual-01.004.json`, `ufc6-visual-01.004.performance.json`,
  `ufc6-visual-01.004.quality08.json`, `AMD visual quality`, `0.7 Default`, `0.5 Fast`, `0.8 Sharp`,
  `Visual patch preset: 0.7 default, 0.5 fast, 0.8 sharp (experimental). Falls back to 0.7 if the
  chosen file is missing.`, `Started %s with %s. Log: _Logs\%s_play.log`,
  `Software\UFC6-Kyty-Launcher`, `Software\UFC6-Kyty-Launcher-test`, `KYTY_TRINITY_MODE`,
  `47e9336dc80f381f,a8faef16ddd2db27`, `939730bf775eaf46,4136896e866848ff`, and `--selftest`.
- `LaunchVisualPatchPath` is an internal C symbol, not a string in the binary (verified in the source
  clone, commit `9bec1a0`, `ufc6/launcher/launch.c:705-725` and `launch.h:195`). `launch.amd_quality`
  is not a literal either; it is built from `launch.%S` + the `amd_quality` option id.

### Source/behaviour confirmation

- `LOPTS` entry `amd_quality` (id string `amd_quality`) is on the **Graphics** tab as an `LK_SEG`
  control with values `0.7 Default` / `0.5 Fast` / `0.8 Sharp`, default `LQ_DEFAULT_07`.
- `LaunchVisualPatchPath()` maps 0 -> `ufc6-visual-01.004.json`, 1 ->
  `ufc6-visual-01.004.performance.json`, 2 -> `ufc6-visual-01.004.quality08.json`; a missing
  non-default variant falls back to the 0.7 default file; if no visual patch exists it returns 0 so
  the legacy `portheon-patch.json` workflow remains.
- `LaunchLoad()`/`LaunchSave()` use the generic `launch.<id>` DWORD under
  `HKCU\Software\UFC6-Kyty-Launcher` (or the `-test` key when `UFC6CHEATS_TESTKEY` is set), so the
  value is `launch.amd_quality`; `LaunchStart()` passes the selected file to `--game-patch` and
  reports its basename; `LaunchValidatePaths()` accepts the selected variant.

### Live UI check (demo only) and what was not tested

`UFC6-Launcher.exe --demo 7` (demo data, no game launch, no registry writes) was captured with
PrintWindow. After scrolling the Graphics tab, the live UI showed the **AMD visual quality**
segmented control with **0.7 Default** selected, **0.5 Fast**, and **0.8 Sharp**, plus the fallback
note. This confirms the control is drawn in the real binary.

Not tested: clicking/selecting the control in the real (non-demo) UI, writing `launch.amd_quality`
values 0/1/2 to `HKCU\Software\UFC6-Kyty-Launcher` and reloading the launcher, or launching the game
from the launcher with each quality. The real registry key had `launch.path_game` but no
`launch.amd_quality` value before/after (default 0.7). The registry values 0/1/2 are therefore
confirmed by source and self-tests only, not by an end-to-end UI click/persistence test.

## 3. `tools/game_smoke.ps1` live run and visual guard

Parameters were checked with `-?`/dry-run. `-File` does not split a comma-separated `int[]` argument
from the external command line, so the run was invoked with `powershell -Command` and an array:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -Command `
  "& <repo>\tools\game_smoke.ps1 -RunGame -Game <game-folder> -Quality 0.7 `
   -Replay <temp>\readme_replay.txt -DurationSeconds 100 -StartDelaySeconds 15 `
   -ScreenshotSeconds 90,91,92,93,94,95 -ArtifactsDir <temp>\ufc6_live\smoke"
```

Result: exit **0**, `GAME SMOKE PASS`.

- `kyty_emulator` pid 4660; replay start file created at +15.2 s; screenshots at +90..+95 s all
  1920x1080; new log copied to artifacts; harness removed its own repo `_Logs` log and temp scratch.
- Log checks: 0 Error/Fatal/materialize-failed lines; 23 `Unresolved import stub` lines (same
  benign route as other runs); 1 `Bc5UnormBlock` warning; `portability: ... tier=default force=1
  gated=[none]`; the harness's temp working directory started with an empty pipeline cache
  (`initialized empty`) and saved 26,073,772 bytes at exit.
- `tools/bench.py` summary: 9 hot intervals, median 55.3 fps, max 60.1 fps. The harness's own regex:
  10 intervals, median 54.9 fps, max 60.1 fps. Intervals: boot 0.1; startup 32.2; menus 60.0 x4;
  transition 38.9; intro 52.8, 54.9, 55.3.
- Screenshots 090-095 s show the intro documentary cinematic (54-55 fps overlay, render 1344x756),
  not an error/black screen.

Visual guard:

```powershell
python tools\visual_guard.py --selftest
python tools\visual_guard.py --frames <temp>\ufc6_live\smoke\shots --json --fail-on-anomaly
```

- `--selftest`: exit 0 (`visual_guard selftest ok`).
- Analysis: exit **0**, `verdict: no_anomaly`, `anomaly_count: 0`, `passed: true`, 6 frames.
  Checks: `white_hair_flags=0`, `flicker_spikes=0`, `dimension_mismatches=0`.
- Per-frame hair ratios: crop_ratio 0.0-0.0001, whole_ratio 0.0010-0.0015 (far below the 0.18 /
  0.50 thresholds). Five consecutive temporal pairs: changed_pixel_ratio 0.51-0.84, mean_abs_diff
  30.6-63.3, all `flicker_spike: false` (rapid cinematic cuts/motion, no self-outlier).
- This is a heuristic triage (`definitive: false`), limited to six sampled cinematic frames; it is
  not proof that hair/skin/flicker are defect-free over the whole route.

## 4. Optional binary compare

Not run behaviourally (root exe was not swapped). Recorded metadata only:

| File | Size | SHA-256 | Env/marker strings |
|---|---|---|---|
| `<repo>\kyty_emulator.exe` (root, clean rebuild at validation time — historical snapshot) | 35,165,184 | `6c27a5a226a5f65237123aa802e05a4b065c9bc3e0bcc6c08f9f22315674d006` | all three env names and marker strings present |
| `<temp>\kyty_emulator.root-old.exe` (backup at validation time — historical snapshot) | 35,173,376 | `35c5c86408bb323bb054e7649175bd698b46538da41ece1e58cd11f4dd7051b4` | all three env names and marker strings present |
| Intermediate root `kyty_emulator.exe` (after later rebuilds; now historical) | 35,228,160 | `d05e01c770f79aa3056b8663f6914bf2d89d2881efb941164be4057b862f3bed` | not part of the 2026-12-21 validation run; see CHANGELOG |
| Current root `kyty_emulator.exe` (2026-12-23) | 35,234,816 | `217e5461d00e7041244208fb040cc4e2581fbb0dfa868ea006761176f19b835c` | not part of the 2026-12-21 validation run; includes BC6H raw-storage alias; see CHANGELOG |

No startup or tutorial fps comparison against the old backup was made; doing so would require
launching the backup with the full shipped env/argument set or swapping the root exe, which was left
untouched.

## Limitations and notes

- The repo working tree was being updated by another process during the session (`jogar.ps1` and
  `precarregar-cache.ps1` gained `-Profile` support; the no-profile env/argument block is
  unchanged). Prewarm run 1 used the pre-update script, prewarm run 2 and the A/B runs used the
  post-update script. The A/B runs used a temp copy outside `<repo>` with only an extra-env hook
  added; no repo script/config/payload was edited by this validation.
- The replay is open-loop; the intro cinematic plays out (~110-120 s) and reaches the tutorial HUD at
  ~210-225 s wall. The SKIP prompt did not respond to replay Cross taps in these runs.
- The warm/cold comparison is a single short run each; startup numbers include process/window
  detection polling granularity (~0.1-0.2 s).
- `Bc5UnormBlock` warning and unresolved import stub lines appeared in all live logs; they did not
  correlate with crashes, errors or visual anomalies in the sampled frames.

## Cleanup

At the end of the session the following runtime artifacts in `<repo>` were removed:
`_Logs`, `_PipelineCache`, `_TempData`, `_SaveData`, `_Textures`, `_DownloadData`, `_Diagnostics`,
`_core-keep.txt`, `_start_stdout.txt`. All wrapper scripts, logs, screenshots and summaries used
for this validation live outside `<repo>` under `<temp>`. No `kyty_emulator` process was left
running. The only files added to the repo by this task are `docs/LIVE-VALIDATION.md` and
`docs/PERF-INTRO-AB.md`.
