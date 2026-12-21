# UFC 6 Launcher UI change report: AMD visual quality selector

Source clone: `<source-clone>` (branch `integration/fix-srt-read-fallback`, based on `100c28b`).
Only files under `ufc6/launcher/` were edited; no commit or push was made. The release root `UFC6-Launcher.exe` and source patch were not modified.

## Changes

Edited files:
- `<source-clone>/ufc6/launcher/launch.h`
- `<source-clone>/ufc6/launcher/launch.c`

`ui.cpp` was not edited: the settings UI is table-driven from `LOPTS`, so the new option is drawn, clicked and persisted through the existing generic `LK_SEG` handling.

### 1. New launcher setting
- Added `LO_AMD_QUALITY` (`LOPTS` id `amd_quality`) at the end of the option table (existing option indices and registry IDs are unchanged).
- Presented in the **Graphics** tab as a segmented control: `AMD visual quality` with choices `0.7 Default` (default, `LQ_DEFAULT_07`), `0.5 Fast` (`LQ_FAST_05`) and `0.8 Sharp` (`LQ_SHARP_08`, marked experimental in the note).
- Persisted by the existing generic mechanism in `LaunchSave()`/`LaunchLoad()`: DWORD value `launch.amd_quality` under `HKCU\Software\UFC6-Kyty-Launcher` in the public build (`Software\UFC6-Cheats` otherwise). `LaunchRestoreTabDefaults`/`LaunchRestoreAllDefaults` reset it to `0` (0.7). No extra file/env fallback was needed because the registry path is already the launcher's standard persistence mechanism.

### 2. Visual patch selection in `LaunchStart()`
- Added shared helper `LaunchVisualPatchPath()` (declared in `launch.h`, defined in `launch.c`):
  - `0.7 Default` -> `ufc6-visual-01.004.json`
  - `0.5 Fast` -> `ufc6-visual-01.004.performance.json`
  - `0.8 Sharp` -> `ufc6-visual-01.004.quality08.json`
  - If the chosen variant file is missing, it falls back to `ufc6-visual-01.004.json`.
  - If no visual patch file is present, it returns 0 and the existing legacy `portheon-patch.json` -> `_launcher-patch.json` workflow runs unchanged.
- `LaunchStart()` now passes the resolved file to `--game-patch` and reports its basename in the launch message (`Started <exe> with <selected patch>. Log: ...`); `_launcher-patch.json` is still skipped when a visual patch is used.
- `LaunchValidatePaths()` uses the same helper for the run-folder check, so a selected variant alone (e.g. only the performance file) satisfies validation without requiring `portheon-patch.json` or the default visual file.
- The unconditional AMD environment/profile block in `LaunchStart()` (`KYTY_TRINITY_MODE=0`, `KYTY_PORTABILITY_TIER=default`, `KYTY_PORTABILITY_FORCE=1`, `KYTY_DCE_PLAN_ROOTS`, `KYTY_PRO_SKIP_SHADERS`, `KYTY_SHADOW_INTERVAL=0`, `KYTY_FSR_SHARPNESS=1.0`, FSR version/dir, barrier OFF list, etc.) was left unchanged.

### 3. Self-test coverage
- Added self-test checks `9050`-`9055` in `LaunchSelfTest()`: option-table shape/default, no-visual-file legacy behavior, default / performance / quality08 selection, missing-variant fallback to 0.7, run-folder validation with a selected variant, and Graphics-tab defaults restoring the option to 0.7. Uses a temporary folder and starts no engine.

## Build and verification
- Build: `cmd.exe /c build.cmd` in `<source-clone>/ufc6/launcher` (public `/DUFC6_PUBLIC`, MSVC BuildTools 2022). Exit code 0; `core.c`, `launch.c`, `ui.cpp` compiled and linked.
- Built artifact: `<source-clone>/ufc6/launcher/UFC6-Launcher.exe`, 516,608 bytes.
- Delivered artifact: `<repo>/dist/UFC6-Launcher-ui.exe`, 516,608 bytes, SHA-256 `6231e1a3f6376d67d106f62a81716a0b71478f85d40b10a88e0b46f7188b6de2`.
- Self-test: `./UFC6-Launcher.exe --selftest` exited with code 0, both with `UFC6CHEATS_TESTKEY=1` and without it.
- Binary string scan of the built exe:
  - Present (ASCII): `amd_quality`.
  - Present (UTF-16LE): `ufc6-visual-01.004.json`, `ufc6-visual-01.004.performance.json`, `ufc6-visual-01.004.quality08.json`, `AMD visual quality`, `0.7 Default`, `0.5 Fast`, `0.8 Sharp`, `Started %s with %s`, `Software\UFC6-Kyty-Launcher`.
  - AMD markers still present: `KYTY_TRINITY_MODE`, `47e9336dc80f381f,a8faef16ddd2db27`, `939730bf775eaf46,4136896e866848ff`.
  - `E:\Games` absent in both ASCII and UTF-16LE scans.

## Limitations / notes
- No live UI click-through or game launch was performed. UI display/click handling is inherited from the existing table-driven `LK_SEG` path and registry round-trip from the existing generic `LaunchLoad`/`LaunchSave` loops (source-reviewed, plus the self-test's option/restore checks).
- Only the public build (`/DUFC6_PUBLIC`) was compiled; the new code is not public-only and shares the same table path in private builds.
- A pre-existing `_launcher-patch.json` is still not deleted when a visual patch is selected; it is simply not written or passed.
