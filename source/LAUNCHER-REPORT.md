# UFC 6 Launcher polish report

Source clone: `<source-clone>` (branch `integration/fix-srt-read-fallback`, based on `b5a48ca`).
Only files under `ufc6/launcher/` were edited; no commit or push was made. Release-repo root `UFC6-Launcher.exe` and both existing patches were not overwritten.

## Changes

Edited files:
- `<source-clone>/ufc6/launcher/launch.c`
- `<source-clone>/ufc6/launcher/launch.h` (comment only)
- `<source-clone>/ufc6/launcher/ui.cpp` (demo fixture literal only)

### 1. Removed hardcoded `E:\Games...` default game paths
- `LaunchDetectDefaultPaths()` public branch (`UFC6_PUBLIC`): when the configured game folder is empty or defaults are being refreshed, keep the existing folder if it still contains `eboot.bin`. Otherwise probe `%USERPROFILE%\Games\UFC 6\eboot.bin` and use that folder when present; if absent, leave `gameDir` empty so Home still asks the user. Previously it simply cleared an invalid/empty folder without profile detection.
- `LaunchDetectDefaultPaths()` non-public branch: removed the `E:\Games\ufc 6 (2)` check. It now uses `%USERPROFILE%\Games\UFC 6` only when `eboot.bin` exists there, otherwise leaves the value empty.
- Existing config is still preserved on load: `LaunchLoad()` reads `launch.path_game` and calls detection with `overwriteExisting = 0`; non-empty registry values are untouched.
- Replaced remaining `E:\Games` test/demo literals with `C:\Users\Demo\Games\UFC 6` in `LaunchSelfTest()` and `ui.cpp` `DemoData()`. No `E:\Games` literal remains anywhere under `ufc6/launcher/` sources or in the built binary.

### 2. Visual patch no longer requires or writes `_launcher-patch.json`
- `LaunchStart()` now resolves `cfg->runDir\ufc6-visual-01.004.json` early (`useVisual = PathExists(visualPatch)`).
  - If `ufc6-visual-01.004.json` exists: skips `BuildPatch(portheon-patch.json)`, does not open/write `_launcher-patch.json`, and passes the visual patch to the engine via `--game-patch`. Launch message reports `Started <exe> with ufc6-visual-01.004.json...`.
  - If absent: unchanged old behavior — builds `_launcher-patch.json` from `portheon-patch.json` and reports `Started <exe> with <N> patches...`.
- `LaunchValidatePaths()` run-folder check now succeeds when the engine exists and **either** `ufc6-visual-01.004.json` **or** `portheon-patch.json` exists. Error text is `Missing ufc6-visual-01.004.json or portheon-patch.json`. This prevents the launcher from rejecting visual-patch-only packages before `LaunchStart()` runs.
- No change to `_launcher-patch.json` inclusion in problem reports; stale files from older runs are simply ignored when the visual patch is present.

### 3. AMD profile and visual patch argument kept
- The `b5a48ca` AMD env block in `LaunchStart()` is unchanged: `KYTY_TRINITY_MODE=0`, `KYTY_PORTABILITY_TIER=default`, `KYTY_PORTABILITY_FORCE=1`, `KYTY_DCE_PLAN_ROOTS=1`, `KYTY_DCE_PLAN_ROOTS_HASHES=47e9336dc80f381f,a8faef16ddd2db27`, `KYTY_PRO_SKIP_SHADERS=939730bf775eaf46,4136896e866848ff`, `KYTY_DEBUG_SKIP_SHADERS` unset, `KYTY_SHADOW_INTERVAL=0`, `KYTY_FSR_SHARPNESS=1.0`, `KYTY_FSR_VERSION=3`, `KYTY_FSR_DIR` when `fsr` exists, barrier OFF list, `KYTY_DEBUG_FRAME_LIMIT_MS` unset, and `--game-patch` selection.
- `--game-patch` selection now reuses the early `useVisual` result instead of re-probing the file.

### 4. Optional quality selection
- Not added. UI behavior is unchanged apart from the demo path literal to avoid UI risk.

## Build result
- Command: `cmd.exe /c build.cmd` run in `<source-clone>/ufc6/launcher` (public build, `/DUFC6_PUBLIC`, MSVC BuildTools 2022, `/O2 /W3 /MT /DUNICODE /D_UNICODE` with `app.res`).
- Result: exit code 0; no compiler or linker errors/warnings shown.
- Built artifact: `<source-clone>/ufc6/launcher/UFC6-Launcher.exe`, 513,536 bytes.
- Delivered artifact: `<repo>/dist/UFC6-Launcher-polished.exe`, 513,536 bytes, SHA-256 `e6d5c0db9dea98ce4c1c5315c75581610f15d09a23ecf3ea3b74bc3df8ebc034`.
- Untouched release root `<repo>/UFC6-Launcher.exe`: 513,024 bytes, SHA-256 `7ad37444a241bdfc63cbc5a0192dd2bbfd6d0c343362ebb12061b4d0f8a3fb48`.

## Verification
- Self-test: `UFC6CHEATS_TESTKEY=1 ./UFC6-Launcher-polished.exe --selftest` exited with code 0.
- Binary string scan (ASCII and UTF-16LE extraction of the built exe):
  - `E:\Games` occurrences: 0 in ASCII, 0 in UTF-16LE (case-insensitive).
  - Present (UTF-16LE wide literals): `ufc6-visual-01.004.json` (3), `portheon-patch.json` (2), `_launcher-patch.json` (2), `Missing ufc6-visual-01.004.json or portheon-patch.json` (1), `%s\Games\UFC 6` (1), `Started %s with ufc6-visual-01.004.json. Log: _Logs\%s_play.log` (1), `--game-patch` (1), `C:\Users\Demo\Games\UFC 6` (1).
  - AMD markers present: `KYTY_PORTABILITY_TIER`, `KYTY_PORTABILITY_FORCE`, `KYTY_DCE_PLAN_ROOTS`, `KYTY_DCE_PLAN_ROOTS_HASHES`, `KYTY_PRO_SKIP_SHADERS`, `KYTY_DEBUG_SKIP_SHADERS`, `KYTY_SHADOW_INTERVAL`, `KYTY_FSR_SHARPNESS`, `KYTY_TRINITY_MODE`, `KYTY_GLOBAL_BARRIER_LITE`, `47e9336dc80f381f,a8faef16ddd2db27`, `939730bf775eaf46,4136896e866848ff`.
- Size delta vs previous root build: +512 bytes (513,536 vs 513,024).

## Limitations / notes
- No live game run was performed (not required). `LaunchStart()`'s new visual-patch branch was verified by source review, build, and string inspection, not by spawning `kyty_emulator.exe`. The self-test covers preset/patch-builder/command-line/validation-failure checks but does not call `LaunchStart()`.
- Only the public build (`/DUFC6_PUBLIC`) was compiled; the non-public branch edit in `LaunchDetectDefaultPaths()` is source-reviewed only.
- AMD environment overrides remain unconditional at launch, as in `b5a48ca`; the `launcher-env.txt` test hook is still parsed before those overrides (unchanged).
- A pre-existing `_launcher-patch.json` in a user's run folder is not deleted when a visual patch is present; it is simply no longer written or passed.
- Build-generated artifacts in the source clone (`app.res`, `core.obj`, `launch.obj`, `ui.obj`, and ignored `UFC6-Launcher.exe`) remain untracked/ignored; no commit was created.
