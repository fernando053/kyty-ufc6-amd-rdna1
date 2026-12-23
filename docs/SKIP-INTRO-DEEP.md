# Skip intro video / brightness setup feasibility (launcher + guest 01.004)

Date: 2026-12-23. Scope: static analysis of the launcher `LO_INTRO` option and PPSA23566
01.004 guest bootflow / cinematic skip code, to propose a safe test-only way to shorten or
skip the intro and avoid changing saved brightness.

Only this document was written. No source/root/payload edit, build, commit/push, game launch
or `.crush` access was performed; no runtime result is claimed below.

Evidence used:

- Matching source snapshot extracted to `%TEMP%\ufc6_gamma_deep\src\KytyPS5-UFC6-v135`
  (`ufc6/launcher/launch.c`; patched tree `8a79352`).
- `%TEMP%\eboot-flat.bin` (PPSA23566 01.004 flat image) with Python 3 + Capstone 5.0.7,
  same flat mapping as `docs/EBOOT-REA-DEEP.md` (`flat_index == vaddr`).
- `portheon-patch.json` (PORTHEON 01.006.000) and the three
  `ufc6-visual-01.004*.json` files.
- `docs/LIVE-VALIDATION.md`, `docs/PERF-AB-RESULTS.md`, `docs/FIDELITY-MAX-PLAN.md`,
  `docs/EBOOT-REA-DEEP.md`, `docs/media/settings.webp`.

## 1. Bottom line

- **`LO_INTRO` is dead in the shipped visual-patch path.** It is only used by `Keep()` in
  `launch.c:918-930` to filter a mod named `"Skip intro logos"` while building a legacy
  `_launcher-patch.json` from `portheon-patch.json`. In shipped `LaunchStart`, when
  `ufc6-visual-01.004.json` exists, `useVisual=1` (`launch.c:1154-1165`) bypasses
  `BuildPatch`/`Keep`, and there is no `--intro` argument or env in `BuildCommandLine`.
  The 01.004 visual JSON has no intro mod.
- **The two `Skip intro logos` mods in `portheon-patch.json` do not match the 01.004 eboot.**
  Both 32-byte `off` patterns (offsets `0x572F6EA` and `0x572F76E`) have zero matches in
  `eboot-flat.bin`; `portheon-patch.json` identifies itself as `PORTHEON 01.006.000`.
- **The 01.004 guest defaults all three relevant bootflow switches to false:**
  `ui_opening_experience_allow_skip_movie`, `ui_bootflow_short_legal_timer`, and
  `ui_bootflow_short_movie` (plus `ui_short_bootflow`) are bound to thunks that return 0.
  This is consistent with the previously observed unresponsive intro `SKIP` prompt; it is a
  strong candidate cause, not yet runtime-proven.
- **A safe test route exists without touching saved brightness:** the already verified replay
  input sequence advances the Brightness/Contrast page by pressing Up taps to reach
  `CONTINUE` and Cross, without Left/Right on the slider; back up/restore the save outside the
  repo. No guest patch/flag was found that specifically bypasses the Brightness/Contrast page;
  do not invent one.
- **Test-only guest patch candidates for 01.004** (exact bytes in §5) enable the native
  bootflow switches `ui_bootflow_short_legal_timer`, `ui_bootflow_short_movie` and/or
  `ui_opening_experience_allow_skip_movie`. Applying the 01.006-style pointer shift to 01.004
  is not equivalent and should not be copied. None of these patches was applied or validated
  here.

## 2. Launcher `LO_INTRO` evidence

Source snapshot `ufc6/launcher/launch.c`:

| Location | Evidence |
|---|---|
| `launch.c:181-182` | `LOPTS[LO_INTRO]`: id `"intro"`, label `Skip intro logos`, note `Shortens startup legal timers and intro movies.`, Game tab, `LK_TOGGLE`, default `1` |
| `launch.c:918-931` | `Keep()` maps JSON mod-name prefix `"Skip intro logos"` to `LO_INTRO` |
| `launch.c:940+` | `BuildPatchFromBuf()` calls `Keep()` for each mod line |
| `launch.c:989-1021` | `BuildCommandLine()` has no `LO_INTRO` token/env; only HDR/FXAA/present/etc. |
| `launch.c:1154-1165` | `const int useVisual = LaunchVisualPatchPath(...)`; `if (!useVisual) BuildPatch(...)` else no `_launcher-patch.json` is built |
| `launch.c:1305-1306` | argument is `useVisual ? visualPatch : outPatch` (`--game-patch`) |

Registry/settings impact: `launch.intro` is loaded/saved like any toggle, but `LO_INTRO` is
never read by `BuildCommandLine`, `LaunchStart` environment setup, or any other runtime code
in the snapshot. Flipping it in `UFC6-Launcher.exe` on the shipped visual package therefore
only writes the registry key; it cannot affect the emulator command line or the guest.

Current shipped patches:

- `ufc6-visual-01.004.json` (and `.performance` / `.quality08`): 21 mods, none containing
  `intro`, `logo`, `legal`, or `movie`.
- `portheon-patch.json` (`PORTHEON 01.006.000`): 34 mods, including two intro mods:
  - `Skip intro logos: short legal timer`: offset `0x572F6EA`,
    `off` `B24509FC488B35AB71CC05488D15B41601004889C74989C7E819011CFD488D05` →
    `on` ...`A4150100`...
  - `Skip intro logos: short movie`: offset `0x572F76E`,
    `off` `2E4509FC488B352771CC05488D15401601004889C74989C7E895001CFD488D05` →
    `on` ...`20150100`...
- Byte check against `eboot-flat.bin`: **neither `off` nor `on` pattern has any occurrence**
  in the flat image. The 01.004 visual JSON patterns all match the same flat.
- Those 01.006 patterns change a RIP-relative `lea rdx` displacement by `-0x110`/`-0x120`
  (`-> target -0x10`). In the 01.004 flat the equivalent strings/registration are at
  `0x571ef05` (`ui_bootflow_short_legal_timer`) and `0x571ef89`
  (`ui_bootflow_short_movie`), but their `target - 0x10` thunks are also `false` (see §3).
  Blindly copying the 01.006 displacement trick would therefore not enable anything on
  01.004.

## 3. Guest 01.004 bootflow settings (evidence)

The setting-registration block in function beginning `0x571ccc0` (entries from `0x571cda0`
through `0x571fd70`) binds UI config keys to tiny callback thunks. Each callback below was
read at its address; `false` means `31 c0 c3` (`xor eax,eax; ret`), `true` means `b0 01 c3`
(`mov al,1; ret`), followed by `int3` padding.

Relevant entries:

| Key string (address) | Registration / key site | Callback thunk | Default return |
|---|---:|---:|---|
| `ui_opening_experience_allow_skip_movie` (`0x92cf3e6`) | LEA at `0x571d21d`; key at `0x571d22f` | `0x5730240` | **false (0)** |
| `ui_bootflow_short_legal_timer` (`0x9259536`) | LEA at `0x571ef05`; key at `0x571ef17` | `0x57305c0` | **false (0)** |
| `ui_bootflow_short_movie` (`0x92cf423`) | LEA at `0x571ef89`; key at `0x571ef9b` | `0x57305d0` | **false (0)** |
| `ui_short_bootflow` (`0x921d9e3`) | key at `0x571e52e`; call `0x571e54e` | `0x5730490` | **false (0)** |
| `ui_skip_eula_check` (`0x9346722`) | key at `0x571e428`; call `0x571e448` | `0x5730470` | false |
| `ui_skip_hospitality_screen` (`0x939e59a`) | key at `0x571e4aa`; call `0x571e4ca` | `0x5730480` | false |
| `ui_skip_check_opex_flow` (`0x93bb6e1`) | key at `0x571d2b1`; call `0x571d2d1` | `0x5730250` | false |
| `ui_skip_caflite` (`0x91a9650`) | key at `0x571d3b7`; call `0x571d3d7` | `0x5730270` | false |
| `ui_skip_opex_fights` (`0x94c7a66`) | key at `0x571d439`; call `0x571d459` | `0x5730280` | false |
| `ui_skip_opex_fight` (`0x9131ec7`) | key at `0x571de06`; call `0x571de26` | `0x57303b0` | true |
| `ui_bootflow_popups_enabled` (`0x92ecd25`) | key at `0x571e324`; call `0x571e344` | `0x5730450` | true |

Nearby thunk bytes (for verification):

- `0x5730240`: `31 c0 c3 cc...` (false) — `ui_opening_experience_allow_skip_movie`
- `0x5730230`: `b0 01 c3 cc...` (true) — nearest existing true thunk, used by
  `ui_liveevent_tile_switch_enabled`
- `0x57305c0`: `31 c0 c3 cc...` (false) — `ui_bootflow_short_legal_timer`
- `0x57305d0`: `31 c0 c3 cc...` (false) — `ui_bootflow_short_movie`
- `0x57305b0`: `31 c0 c3 cc...` (false) — would be the `-0x10` target if the 01.006
  displacement change were copied; **it does not enable the switch on 01.004**
- `0x5730490`: `31 c0 c3 cc...` (false) — `ui_short_bootflow`
- `0x5730500`: `b0 01 c3 cc...` (true) — existing true thunk (used by
  `ui_skip_fs_online_check`), not needed if patching the callback bytes directly.

Static interpretation (not runtime-proven): the opening-experience movie skip is disabled
by default; shortening the legal timer / movie is also off by default. The shipped game
therefore has no reason to honor the `SKIP` prompt unless either the guest enables these
settings at runtime or a test build patches them.

## 4. Cinematic skip handler and movie subsystem mapping

### 4.1 Executable handlers found by log-format cross-references

All direct `lea` references below are RIP-relative references to the quoted strings; no REA
decompilation is claimed, only Capstone disassembly.

| Function / site | Evidence |
|---|---|
| `CinematicManager` per-frame skip/hold logic, function start `0x1356040` (ends ~`0x135672a`) | Finds active entry from map `[rdi+0x623b8]` keyed by `[rdi+0x1868]`; requires entry bytes `[rbx+0x2a0]==1`, `[rbx+0x251]==1`, `[rbx+0xcc]==0`, `[rbx+0xd9]==0`; requires byte `[rdi+0x1822]==1` (`and al,[rdi+0x1822]` at `0x1356109`), `[rdi+0x1864]!=1`, `[rdi+0x185d]==0`, vtable byte `[entry_vtable+0xa4]==1`; accumulates hold timing at `[rdi+0x1840]` vs `[rdi+0x1844]`; when `[rdi+0x185c]==1` it sends event `0x9721fe2e` via `0x134f830` and sets `[rdi+0x185d]=1` (`0x13565d2`); otherwise sends `0xa3f70935` (`0x135660c`) and updates skip-prompt state |
| `CinematicManager::inEvent` handler, function start `0x1354760` | Direct xref at `0x1354929` to format string `CinematicManager: inEvent: event_RequestSkip: %s` (`0x912362d`); requires `[rdi+0x185c]==1` and `[rdi+0x185d]==1` (`0x1354781/0x135478e`), finds active entry; if entry `[+0x2a0]==1 && [+0x251]==1`, calls `0x1354240`; otherwise `0x135496b` calls `0x13549a0` (`doRequestSkip`) and clears `[rbx+0x185d]=0` (`0x1354970`) |
| `CinematicManager::doRequestSkip`, function start `0x13549a0` | Direct xref at `0x1354a4f` to `CinematicManager:doRequestSkip run` (`0x9141992`); sets entry byte `[r15+0x294]=1` (`0x1354a9a`), calls `0x1359180`, checks `[r15+0xc0]`, `[r15+0x298]` and vtable byte `+0xaa`, sends event `0x9bb5cb4f` via `0x134f830` (`0x1354b43`) |
| Event handler function `0x134c720` | Direct xref at `0x134cc5d` to the same `event_RequestSkip` format; also xref at `0x134cef0` to `event_ResetSkipState` (`0x9338a6f`); sets `[r14+0x185c]=1` at `0x134d339` in one event branch (input/request path) and jumps to end |
| `ClientCinematicManager::RequestSkip` / `doResetSkipState` / `CinematicEntry::doSkip` / `IsSkippingEnabled` | Present as reflection/metadata strings (`0x949acfb`, `0x9319a83`, `0x9338af8`, `0x9338b34`); direct call-site mapping not established by this scan |

Flags `0x185c`/`0x185d` behavior shows a two-step path: a hold/request flag is set
(`0x185c`), the update function accumulates hold time and emits the skip event
(`0x185d=1` + event `0x9721fe2e`), then the `event_RequestSkip` handler calls
`doRequestSkip`. The exact input-to-`0x185c` mapping and the gate `[rdi+0x1822]` source were
not resolved to a specific pad button/event; do not treat a particular button as proven from
this static scan.

Related config/schema strings (registered in the metadata block around
`0x1367f80..0x136c5d8`, not runtime values): `RequestSkipPadButton` (`0x92a35e7`),
`RequestSkipPadButtonPlatformMappings` (`0x9372896`), `RequestSkipHoldDownTime` (`0x9372901`),
`RequestImmediateSkipPadButton` (`0x93cba2a`), `ConsoleRequestSkipButtonEntry` (`0x91f392f`),
`CinematicSkipDeviceInputType` (`0x9285c86`), `IsSkippingEnabled` (`0x9338b34`). Their
button/time values live in guest configuration data and were not decoded here.

### 4.2 Movie player and bootflow strings

- Engine movie/player type and API names exist in the guest string table: e.g.
  `MoviePlayerStatus_Opening` (`0x93ef113`), `MoviePlayerStatus_Playing` (`0x926e2d5`),
  `MoviePlayerStatus_Ended` (`0x926e2ef`), `RimeMoviePlayerState_Waiting/Paused/Playing/...`
  (`0x928e9f5`, `0x923620f`, `0x93f1b11`, ...), `createMoviePlayer` (`0x9378b3c`),
  `playMoviePlayer` (`0x9447e06`), `stopMoviePlayer` (`0x91f93df`),
  `destroyMoviePlayer` (`0x930265f`), `setMoviePlayerMedia` (`0x928bed8`),
  `movieFunctions_API_Cs` (`0x9215fb2`), `FullScreenMovieRenderModule` (`0x91f9403`).
  These appear as reflection/type metadata strings; this scan did not find a direct
  executable call edge from the bootflow registration to a specific movie-player function.
- `SkipIntroNIS` (`0x938d7b8`) is referenced at `0x5688e1`, inside a large metadata/object
  registration block (not an executable skip decision); no behavior is claimed from it.
- `OpeningExperience` (`0x918d986`), `ufc-splash` (`0x918c182`), `splashscreen`
  (`0x941a6c2`), `ui_opening_experience_allow_skip_movie` (`0x92cf3e6`) show the bootflow
  has an opening-experience/splash stage, but the exact intro-file playback function is not
  identified without runtime tracing. Do not claim a specific movie-player function from
  metadata names alone.

## 5. Safe test-only patch candidates (not applied; for future validation)

These are exact 01.004 flat offsets. They are **test candidates only**, not shipped mods.
Put them in a temp copy of `ufc6-visual-01.004.json` outside the release payload (or a temp
profile pointing to that copy); do not edit the shipped JSON. Each entry is 16 bytes and
fit the existing `gamePatch` format (`off`/`on` must be same length; bytes are checked at
the listed offset).

Byte strings:

- `false` thunk (existing at all four targets): `31c0c3cccccccccccccccccccccccccc`
- return-true thunk: `b801000000c3cccccccccccccccccccc` (`mov eax,1; ret` + padding)

Test mod entries (keep one variable per run):

```json
{
  "name": "Test only: short legal timer (01.004)",
  "type": "checkbox",
  "enabled": true,
  "memory": [{
    "offset": "0x57305C0",
    "off": "31c0c3cccccccccccccccccccccccccc",
    "on": "b801000000c3cccccccccccccccccccc"
  }]
}
{
  "name": "Test only: short movie (01.004)",
  "type": "checkbox",
  "enabled": true,
  "memory": [{
    "offset": "0x57305D0",
    "off": "31c0c3cccccccccccccccccccccccccc",
    "on": "b801000000c3cccccccccccccccccccc"
  }]
}
{
  "name": "Test only: allow skip opening movie (01.004)",
  "type": "checkbox",
  "enabled": true,
  "memory": [{
    "offset": "0x5730240",
    "off": "31c0c3cccccccccccccccccccccccccc",
    "on": "b801000000c3cccccccccccccccccccc"
  }]
}
```

Notes and options:

- `ui_bootflow_short_legal_timer` (`0x57305c0`) and `ui_bootflow_short_movie`
  (`0x57305d0`) are the 01.004 equivalents of the 01.006 "Skip intro logos" pair; enabling
  them should shorten the startup legal timer/movie. Verify by wall-clock timing/screenshots.
- `ui_opening_experience_allow_skip_movie` (`0x5730240`) only *allows* skipping; it does not
  by itself send the skip input. Test it together with the existing replay input route and
  see whether the `SKIP` prompt now reacts. An equivalent smaller pointer patch for this one
  is the `lea rdx` at `0x571d21d`: change `488d151c300100` → `488d150c300100` so it points
  to the existing true thunk at `0x5730230`; direct callback replacement above avoids
  relying on another function's thunk.
- Optional but broader: `ui_short_bootflow` (`0x5730490`, false → true) may shorten the
  whole bootflow; it is not recommended as the first test because its exact scope/effect is
  unknown and it may bypass screens needed by other tests.
- Do **not** patch `ui_skip_eula_check` (`0x5730470`) or `ui_skip_hospitality_screen`
  (`0x5730480`) for this purpose; those alter first-run/legal flow rather than the intro
  movie and are not needed to shorten the cinematic.
- The `0x572F6EA`/`0x572F76E` portheon entries must not be copied to 01.004 (patterns absent,
  and the 01.004 `-0x10` thunks are also false).

Brightness setup / saved brightness:

- No guest setting was found that specifically skips the Brightness/Contrast page. The
  `ui_skip_*` keys found are for EULA, hospitality, OPEX flows and online checks, not
  calibration; do not guess at an offset for a calibration skip.
- Existing verified route (`docs/PERF-AB-RESULTS.md:69-73`): on the Brightness/Contrast
  page send **Up** taps to move the selection to `CONTINUE`, then **Cross**; do not send
  Left/Right on the Brightness/Contrast sliders. That advances to the next screen without
  changing the highlighted slider value. `docs/LIVE-VALIDATION.md:12-14` confirms this
  route reaches the intro cinematic.
- To guarantee saved brightness is never altered by tests, back up the game's save data
  outside the repo before the run and restore it afterwards; use a fresh/restored test
  profile for baseline screenshots. Acceptance screenshot on the fresh profile must show
  `BRIGHTNESS -0%` / `CONTRAST +0%`. (`docs/media/settings.webp` shows `-10%` from a
  non-default/saved state and is not the baseline.)
- Input-only intro skipping remains unverified: existing runs tried Cross taps/holds,
  Circle, Square, Triangle, Options and Touchpad and the prompt did not react
  (`docs/PERF-AB-RESULTS.md:74-75`). Re-test input only after enabling the
  `ui_opening_experience_allow_skip_movie` test patch; do not claim an input button works
  from the static data alone.

## 6. Validation plan (future, permitted build/run; not performed)

1. **Baseline run:** fresh/restored save, shipped visual JSON, same wrapper/env/cache as
   existing routes; capture screenshots at menu, Brightness/Contrast, intro start/mid/end,
   and tutorial HUD. Record time from launch/replay to cinematic start/end and tutorial HUD,
   plus log `Error`/`Fatal`/materialize failures (must be 0). Record save-data hash before
   and after; restore afterward.
2. **Each candidate mod alone** (`short_legal_timer`, `short_movie`, `allow_skip_movie`,
   then optional `short_bootflow`) using a temp copy of the visual JSON:
   - logs: 0 Error/Fatal, no black screen/hang; `Game cheat:`/mod application lines show
     the mod applied (gamePatch byte-checks each write);
   - screenshots prove the Brightness page still appears with `BRIGHTNESS -0%`,
     `CONTRAST +0%` (unless intentionally testing a different save); no UI/menu break;
   - compare run duration and time-to-tutorial against baseline; shorten/skip must be
     repeatable across at least two runs (warm cache) and not regress intro/tutorial fps
     outside run-to-run noise.
3. **Skip prompt test:** with `allow_skip_movie` enabled, send the replay input candidates
   (one button per run, tap and hold) while the SKIP prompt is on screen; verify with logs
   or screenshots that the cinematic ends early and the next scene loads normally. If no
   input works, record that and do not ship the toggle as "Skip intro" without a verified
   mechanism.
4. **Hard rejects:** crash/device loss, Error/Fatal, missing/black Brightness page, changed
   default `-0%` brightness, saved brightness changed after save restore, skipped tutorial
   or menu state, or a mod that applies but produces no timing/behavior difference.

## 7. Open unknowns

- Exact input-to-`0x185c` mapping and the source of gate byte `[rdi+0x1822]` were not
  decoded; the safe button/hold sequence for the SKIP prompt is therefore unproven.
- The exact opening movie playback function and its file/codec were not mapped from
  metadata names; runtime tracing is needed to confirm which subsystem consumes
  `ui_opening_experience_allow_skip_movie` and `ui_bootflow_short_movie`.
- Whether `ui_bootflow_short_movie` shortens or bypasses the full intro, and whether
  `ui_short_bootflow` bypasses the Brightness page, is untested.
- Save-data writes performed by the Brightness/Contrast `CONTINUE` action are not verified;
  backup/restore is required until a runtime check proves otherwise.


## Runtime test (2026-12-23)
- Applied the three guest patches (`0x57305C0`, `0x57305D0`, `0x5730240`) via a temp visual JSON and ran with the Cross-only replay. Bootflow was shortened (title 25s, brightness 45s with BRIGHTNESS -0% untouched, cinematic 65s), but at 145s a story cinematic was still playing; the Cross replay did not trigger the in-game SKIP prompt. The patches alone do not skip the opening movie; guest skip handler/input mapping remains required.
