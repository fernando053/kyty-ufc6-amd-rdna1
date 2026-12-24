# UFC 6 launcher — native 1080p + crowd + MVFG 2x defaults

Date: 2026-12-24.

Scope: `ufc6/launcher/*` in the source clone
(`<source-clone>`, HEAD `90f0b73`) and this
document in the release repository. No renderer/emulator source, `jogar.ps1`, other scripts or
payload binaries were edited. No commit or push was made, and no game was launched.

Note on file names: the task mentioned `mainDialog.cpp` and `configuration.cpp`. Those belong to
the upstream Qt launcher under `src/launcher/src/` and are **not** used by `UFC6-Launcher.exe`.
The UFC 6 launcher is `ufc6/launcher/` (`launch.c`, `launch.h`, `ui.cpp`, `core.c`, `build.cmd`).

## Before (root binary `87de…`)

`ufc6/launcher/launch.c` `LOPTS` defaults:

| Option | Old default | Result |
| --- | --- | --- |
| `res3d` (`LO_RES`) | `RES_720` | 0.7 render scale |
| `pro` (`LO_PRO`) | `0` | PS5 Pro/Trinity off |
| `dlss` (`LO_DLSS`) | `3` | Performance |
| `crowd` (`LO_CROWD`, inverted) | `1` | Crowd **off** |
| `fg` (`LO_FG`) | `0` | Frame generation off; 3 values only (Off / AMD FSR / NVIDIA) |
| `amd_quality` (`LO_AMD_QUALITY`) | `LQ_DEFAULT_07` | 0.7 base patch; 3 values (0.7 / 0.5 / 0.8) |

`LaunchStart()` wired only `KYTY_FRAMEGEN_DIR` for `LO_FG == 1` (AMD FSR) and never set
`KYTY_FRAME_GENERATOR` or `KYTY_MVFG_MODE`. The AMD RDNA1 block then forced
`KYTY_TRINITY_MODE=0` unconditionally, overriding the `LO_PRO` choice, and set `KYTY_FSR_DIR`
unconditionally when the folder existed.

## After

### Defaults (fresh settings / Restore defaults)

| Option | New default | Result |
| --- | --- | --- |
| `res3d` | `RES_1080` | 1.0 = native 1080p at 1080p output |
| `output2` | `OUT_1080` (unchanged) | 1080p output |
| `pro` | `2` | PS5 Pro + FSR (`KYTY_TRINITY_MODE=1`, `KYTY_FSR_DIR` set) |
| `dlss` | `0` | DLAA / native (legacy patch path also renders 1.0) |
| `crowd` | `0` | Crowd **on** |
| `fg` | `LFG_MVFG2` (3) | Built-in MVFG 2x |
| `amd_quality` | `LQ_NATIVE_10` (4) | `ufc6-visual-01.004.quality10.json` (render scale 1.0 native, crowd on, shadows full) |

Existing saved registry values are still preserved (`launch.<id>`); a user who previously saved
`launch.fg=1` keeps AMD FSR until they pick MVFG or press Restore defaults. A missing saved key
uses the new default (e.g. `launch.amd_quality` was never written by the old default, so existing
installs that never changed quality now select 1.0).

### Visual quality selector (`LO_AMD_QUALITY`)

Indices 0-2 are unchanged for saved settings; 0.9 and 1.0 are appended:

| Index | Enum | File |
| --- | --- | --- |
| 0 | `LQ_DEFAULT_07` | `ufc6-visual-01.004.json` |
| 1 | `LQ_FAST_05` | `ufc6-visual-01.004.performance.json` |
| 2 | `LQ_SHARP_08` | `ufc6-visual-01.004.quality08.json` |
| 3 | `LQ_SHARP_09` | `ufc6-visual-01.004.quality09.json` |
| 4 | `LQ_NATIVE_10` (default) | `ufc6-visual-01.004.quality10.json` |

`LaunchVisualPatchPath()` bounds were widened to 5 entries; a missing variant still falls back to
the 0.7 base file, and no visual patch keeps the legacy `portheon-patch.json` workflow.

### Frame-generation selector (`LO_FG`)

Indices 0-2 keep their saved meanings; MVFG modes are appended:

| Index | Enum | UI label | Factory env |
| --- | --- | --- | --- |
| 0 | `LFG_OFF` | Off | `KYTY_FRAME_GENERATOR=off`, MVFG mode/dir unset |
| 1 | `LFG_FSR` | AMD FSR | `KYTY_FRAME_GENERATOR=fsr`, `KYTY_FRAMEGEN_DIR=<fsr folder>` |
| 2 | `LFG_NVIDIA` | NVIDIA | `KYTY_DLSSG=1` (unchanged Streamline path), generator off |
| 3 | `LFG_MVFG2` (default) | MVFG 2x | `KYTY_FRAME_GENERATOR=mvfg`, `KYTY_MVFG_MODE=2` |
| 4 | `LFG_MVFG3` | MVFG 3x | `KYTY_FRAME_GENERATOR=mvfg`, `KYTY_MVFG_MODE=3` |
| 5 | `LFG_MVFG4` | MVFG 4x | `KYTY_FRAME_GENERATOR=mvfg`, `KYTY_MVFG_MODE=4` |

`LaunchFrameGenPlan()` (in `launch.c`/`launch.h`) is the single source for the plan:
- PS5 Pro off or FG Off: `KYTY_FRAME_GENERATOR=off`, `KYTY_MVFG_MODE` unset, `KYTY_FRAMEGEN_DIR` unset.
- PS5 Pro on + MVFG 2x/3x/4x: `KYTY_FRAME_GENERATOR=mvfg`, `KYTY_MVFG_MODE=2|3|4`,
  `KYTY_FRAMEGEN_DIR=<fsr folder beside dlss>` and `KYTY_TRINITY_MODE=1`. The dir mirrors the
  reference `jogar.ps1` env; the MVFG selector takes precedence over FSR FG in the engine, and
  the folder also drives the engine's pace-cap lift.
- PS5 Pro on + AMD FSR: `KYTY_FRAME_GENERATOR=fsr`, `KYTY_MVFG_MODE` unset, `KYTY_FRAMEGEN_DIR=<fsr folder>`.
- PS5 Pro on + NVIDIA: plan is off here; `KYTY_DLSSG=1` is still set for the NVIDIA path.

`LaunchStart()` now also:
- keeps `KYTY_TRINITY_MODE` tied to `LO_PRO` in the AMD RDNA1 block instead of forcing `0`;
- sets `KYTY_FSR_DIR` only when `LO_PRO == 2` (PS5 Pro + FSR).

### UI and CLI

- Graphics → Frame generation is a 6-segment picker: Off / AMD FSR / NVIDIA / MVFG 2x / MVFG 3x / MVFG 4x.
  The NVIDIA helper panel and Low-latency lock still key on `LFG_NVIDIA` (index 2).
- Graphics → AMD visual quality is a 5-segment picker: 0.7 / 0.5 / 0.8 / 0.9 / 1.0 (default 1.0).
- Launcher CLI one-session override (not saved; Settings/Restore persists):
  `UFC6-Launcher.exe --fg mvfg2|mvfg3|mvfg4|fsr|nvidia|off` (alias `--frame-gen`, numeric aliases
  `0..4`; `mvfg` means 2x). Parsed by `LaunchParseFg()` in `ui.cpp` after `LaunchFirstRun()`.

### Self-test updates

- `9037`: `LO_FG` id `fg`, default `LFG_MVFG2`.
- `9038`: `LO_FG` now has `LFG_NVALUES` (6) values; NVIDIA missing-file check unchanged.
- New `9058`: defaults and labels (`res3d=1080`, `pro=2`, `dlss=0`, `crowd=0` on, `fg=MVFG 2x`,
  `amd_quality=native 1.0`, MVFG labels).
- New `9059`: `LaunchParseFg` CLI aliases and unknown rejection.
- New `9060`: `LaunchFrameGenPlan` env plan for MVFG 2x/3x/4x, FSR, Off, NVIDIA, and PS5 Pro off.
- `9050`/`9052`-`9055`: AMD visual quality now expects 5 values and default `LQ_NATIVE_10`;
  new `9061` (0.9 → quality09 + fallback) and `9062` (default 1.0 → quality10 + validation +
  fallback to 0.7 when removed).

## Hashes

Source clone (`ufc6/launcher/`, SHA-256 before → after):

| File | Before | After |
| --- | --- | --- |
| `launch.c` | `1cb526d25feb7dd2d50c22d57a0029cf13c6b66148b1bd14510794a627719251` | `3b5f1cae2542918f5add335c678ea7970c2939d1d040f2730c07e73d65b8f66a` |
| `launch.h` | `bebd6ff901c710bec39758222d7733f9fc09412faed22bdd514abd47210d650a` | `632550cbd47b6b61b9aba617dd10a7856447216180b843a30197d828af412f15` |
| `ui.cpp` | `3c81b6c9d801a652dc8a0f7eadcd1a40ab6558dfff1fb935629b4c4aab7374d3` | `8ec6a1d1fa4fe48b77efe5448b559bb14f73c60ea7270243646e441b9fee1089` |

Artifacts:

| Artifact | Size | SHA-256 |
| --- | --- | --- |
| Source clone built `ufc6/launcher/UFC6-Launcher.exe` | 520,192 B | `4090333c3a7b0cef409429184c7bb0f984249f4c77c68804b50f2c7d001a4e83` |
| Candidate `dist/UFC6-Launcher-mvfg.exe` (identical copy, dist is ignored) | 520,192 B | `4090333c3a7b0cef409429184c7bb0f984249f4c77c68804b50f2c7d001a4e83` |
| Repo root `UFC6-Launcher.exe` (untouched, old defaults) | 517,120 B | `4090333c3a7b0cef409429184c7bb0f984249f4c77c68804b50f2c7d001a4e83` |

Visual patches used by the selector (repo working tree, untouched; current working-tree hashes,
which differ from the older hashes recorded in `docs/RELEASE-CHECKLIST.md`):

| File | SHA-256 |
| --- | --- |
| `ufc6-visual-01.004.json` (0.7) | `1fb8272979c73b952ba68c91fae36bdaeea0029414d373d867ad58d3bf3adc52` |
| `ufc6-visual-01.004.performance.json` (0.5) | `7debbbb0b6d3de7c8a854cb8741a2865bd75bb5dd933df1e4b78224dc2e8276b` |
| `ufc6-visual-01.004.quality08.json` (0.8) | `f7716b6c8f3c9c861c0f2a304bd5659df170147293e96944273729347db4605f` |
| `ufc6-visual-01.004.quality09.json` (0.9) | `f086aac6370cb59aef64fc0196e183dbb6a43d642446199b59f28e83f7043a7f` |
| `ufc6-visual-01.004.quality10.json` (default 1.0) | `1badfd800cb6110f04b56d64ccd376f48765829e399e766b13198a1576ca4d4f` |

`quality10.json` has `Render scale constant 1.0 (native 1080p)` enabled, `No crowd …` disabled
(crowd on), `Dynamic resolution off` enabled, all `Shadows quarter` disabled, skip-intro on.

## Validation

- Build command (from the gosh shell, `cmd.exe` was invoked through PowerShell):
  `powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "Set-Location '<user>\Desktop\ufc6rel\src\KytyPS5-UFC6-v135\ufc6\launcher'; & cmd.exe /c build.cmd"`
  → `BUILD_EXIT=0` (MSVC BuildTools 2022, public `/DUFC6_PUBLIC`, `/O2 /W3 /MT`, no warnings/errors).
- Self-test (source clone):
  `UFC6CHEATS_TESTKEY=1 ./UFC6-Launcher.exe --selftest` → exit `0`.
- Self-test (candidate):
  `UFC6CHEATS_TESTKEY=1 ./dist/UFC6-Launcher-mvfg.exe --selftest` → exit `0`.
- Baseline pre-change self-test of root `UFC6-Launcher.exe` → exit `0`.
- Binary string scan of the built exe (UTF-16LE): `MVFG 2x`, `MVFG 3x`, `MVFG 4x`, `--frame-gen`,
  `--fg`, `ufc6-visual-01.004.quality09.json`, `ufc6-visual-01.004.quality10.json`,
  `KYTY_MVFG_MODE`, `KYTY_FRAME_GENERATOR`, `KYTY_TRINITY_MODE`, `KYTY_FRAMEGEN_DIR` present.
  No `--hdr` regression; HDR guard self-tests still pass.

Not validated live: no `kyty_emulator.exe` run or game launch was performed. `LaunchStart()`'s
actual env application is covered by the shared `LaunchFrameGenPlan()` unit checks and source
review; runtime MVFG 2x/3x/4x visuals remain to be checked in-game. The root `UFC6-Launcher.exe`
was deliberately left untouched (candidate in `dist/`); updating the shipped root binary is a
release-step decision.
