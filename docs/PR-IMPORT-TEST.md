# Upstream PR import test — KytyPS5 #2799 + #2798 (UFC 6 / PPSA23566)

Date: 2026-12-21. Scope: verify/import the two highest-value upstream `KytyPS5/KytyPS5` PRs on the
local source clone (`<ufc6rel>/src/KytyPS5-UFC6-v135`, branch
`integration/fix-srt-read-fallback`, HEAD `9bec1a06a51a19863c9f4907dc47d8991d889e5d`), build
`kyty_emulator` with `source/build.ps1`, run a tutorial/cinematic smoke with the PR build and
restore the root `kyty_emulator.exe` untouched. No commit or push was made. The game was not run
while the live-validate agent's emulator was active.

## 1. Upstream sources and exact commits

| PR | Upstream repo | Author | Base commit | Head commit | Title | Diff |
|---|---|---|---|---|---|---|
| #2799 | `KytyPS5/KytyPS5` (GPL-2.0) | Nawid3333 | `d3e325159e5ce6cdb580c6f6b360430489fd0cda` | `954c9f70af9df08de4792b3fefbf16971630ea06` | graphics: keep HTile clears while a depth surface is bound in another format (UFC 6) | `+114/-8`, 2 files |
| #2798 | `KytyPS5/KytyPS5` (GPL-2.0) | Nawid3333 | `d3e325159e5ce6cdb580c6f6b360430489fd0cda` | `433c93ae5357f3f6c46db41883f98049603f8187` | renderer: do not adopt a depth image as a stencil association (UFC 6) | `+97/-1`, 2 files |

Diffs fetched with `gh pr diff` (authenticated `gh`, 2026-12-21) and kept for audit at:
- `<ufc6rel>/prs/pr2799.diff`
- `<ufc6rel>/prs/pr2798.diff`
- PR bodies/review notes archived via `gh pr view` (not saved as files; key text summarised below).
- Upstream base `textureCache.cpp` (`d3e3251`) fetched for comparison:
  `<ufc6rel>/prs/upstream_textureCache.cpp`.

Historical predecessors also inspected: PR #1743 (`depth_address` surface-keyed HTile state) and
PR #1751 (`!IsDepth()` stencil adoption guard). The local fork base (`5a09ff2`, Womack1127 fork)
already ports #1743 and #1751 under different field/layout names.

## 2. Patch applicability and minimal resolution

`git apply --check` fails for both fetched diffs on the current branch:
- `textureCache.cpp` hunks fail: upstream `main` uses `m_surface_metas[...].owner` (ImageId owner),
  `stencil_ids`, `htile_initial_clear`, and other refactors absent here; this fork uses the older
  #1743 model (`MetaDataInfo::depth_address`, 32-bit `clear_mask`, `AssociateStencil` depth guard).
- `tests/ShaderRecompilerComputeTests.cpp` hunks fail as well (tree diverged; fork has no
  `Image::stencil_ids` or `owner` field).

What is already present in this tree (at base `5a09ff2`, before any edit):
- **#2798 equivalent**: `TextureCache::AssociateStencil` rejects depth-plane owners with
  `!owner->info.IsDepth()` (plus render-target/binding checks), from the base fork's #1751 port.
  In this tree `ImageInfo::IsDepth()` is true only for depth formats (D16, D16S8, D24S8, D32,
  D32S8) and false for standalone S8, matching #2798's `DataAspect(...) != eDepth` intent (the
  `DataAspect` helper does not exist in this tree). No production edit was needed for #2798.
- **#2799 equivalent**: base fork #1743 port keeps HTile clears per guest depth surface
  (`depth_address`), resets them when an HTile moves to another surface in `FindDepthTarget`, and
  erases all HTile entries of the surface in `DeleteImage` when no other depth image of the
  surface remains. It is enabled for title PPSA23566 by `main.cpp`
  (`KYTY_SET_DEFAULT_SWITCH("KYTY_HTILE_SURFACE_KEEP", "1")`, also `KYTY_HTILE_META_KEEP=1`;
  `jogar.ps1` does not override either).

Minimal uncommitted change applied in the clone (1-file, 5 lines changed incl. comment):
`<ufc6rel>/src/KytyPS5-UFC6-v135/src/graphics/host_gpu/renderer/cache/textureCache.cpp`
in `TextureCache::DeleteImage`, `surface_path` shared check:
```diff
-			          owner->info.IsDepth() && owner->info.metadata.kind == ImageMetadataKind::Htile &&
-			          owner->info.data.address == surface;
+			          owner->info.IsDepth() && owner->info.data.address == surface;
```
Reason: #2799 hands every HTile entry of a replaced depth image to the replacement depth image
regardless of whether the replacement carries HTile metadata ("When a depth image replaces another
one, it takes over all HTile entries of the old image"). The fork's surface-keyed model required
another registered depth image of the surface; requiring that image to itself have
`metadata.kind == Htile` could drop surface clear state when a depth replacement had no HTile
metadata. Removing that sub-condition aligns the fork's #1743 model with #2799's hand-over rule.
All other #2799 semantics (delete every entry owned by the deleted depth surface; keep state while
another depth image remains; non-depth replacement drops it; HTile rebound by another surface
restarts state) are already implemented by the base #1743 port and `FindDepthTarget`.

No unit-test code was imported: the upstream test hunks depend on the diverged APIs above
(`owner`, `stencil_ids`, `htile_initial_clear`, `TextureCacheTestAccess` shape), so
`shader_recompiler_compute_tests` was not built or run. Functional verification is the game smoke
below.

## 3. Build

Command (using the package builder script, launcher OFF, fresh temp build dir):
```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass `
  -File "<repo>/source/build.ps1" `
  -Source "<ufc6rel>/src/KytyPS5-UFC6-v135" `
  -Build "C:/tmp/pr2799_build" -Target kyty_emulator
```
- Toolchain: VS 2022 Build Tools `vcvars64.bat`, clang-cl 19.1.5 (`C:/Program Files (x86)/Microsoft Visual Studio/2022/BuildTools/VC/Tools/Llvm/x64/bin`), Ninja, CMake 4.x, Release, `-DCMAKE_BUILD_LAUNCHER=OFF`.
- Result: **1009/1009 steps, 0 `error:` lines, 137 warning lines (existing upstream/fork warnings), exit 0**; wall ~4 min (build log `C:/tmp/pr2799_build.log`, exe written 2026-12-21 16:26:49Z). `textureCache.cpp` compiled at step 836.
- Build stamp in binary (`--help`): `Release, clang-lld_link, ver = 0.3.0, git = 9bec1a0-dirty, date = 2026.12.21` (dirty expected: the one-line edit is uncommitted per task).

Sanitization (equal-length in-place replacement, same size before/after):
- `<source-clone>` path prefix (156 occurrences) → generic `C:\CI\agent\work\prj...` padded to the same byte length.
- `C:\tmp\pr2799_build` (19 bytes, 58 occurrences) → `C:\CI\bld\agent` padded with `_` to 19 bytes.
- Post-sanitize scan: 0 occurrences of user-profile names, project path fragments, `pr2799_build`, `C:\Users`, `C:/Users`, `AppData`, `UFC6-Kyty` or `C:\tmp` in the dist binary.

| Artifact | Size (bytes) | SHA-256 |
|---|---|---|
| Raw build `C:/tmp/pr2799_build/kyty_emulator.exe` | 35,170,816 | `9a12c985eaaa277a1dd0d4dc8d9b9eb1ddcfd05f4e1675f82979a55f1a2238e8` |
| `<repo>/dist/kyty_emulator-pr2799-2798.exe` (sanitized) | 35,170,816 | `d65c328c76f42dffe17020407e6dfb1bb4722cac4bfb9dad1cfa7966a456d159` |
| Root `kyty_emulator.exe` (original, backed up and restored) | 35,165,184 | `6c27a5a226a5f65237123aa802e05a4b065c9bc3e0bcc6c08f9f22315674d006` |
| Backup `C:/tmp/pr2799_root_backup.exe` | 35,165,184 | `6c27a5a226a5f65237123aa802e05a4b065c9bc3e0bcc6c08f9f22315674d006` |

**Historical snapshot (2026-12-21 test baseline):** the root payload was `6c27a5a2…` (35,165,184 B)
at test time. It was later replaced by the sanitized AMD-PR build `488624ce…` (35,219,968 B, see
`docs/UPSTREAM-AMD-INTEGRATION.md`), then by an intermediate rebuilt payload (35,228,160 B,
`d05e01c7…`), and is now the current rebuilt payload `kyty_emulator.exe` = 35,234,816 B, SHA-256
`217e5461d00e7041244208fb040cc4e2581fbb0dfa868ea006761176f19b835c`
(see CHANGELOG). `dist/kyty_emulator-pr2799-2798.exe` is not present now.

`dist/kyty_emulator-pr2799-2798.exe --help` exits 0 and prints the expected stamp/options.

## 4. Game smoke test

Root `kyty_emulator.exe` was backed up, replaced in place by
`dist/kyty_emulator-pr2799-2798.exe` (verified hash `d65c...`), tested, then restored from the
backup in a `finally` block (hash and timestamps verified `6c27...`). Only the harness-owned
`kyty_emulator.exe` PID (16988) was closed; no pre-existing kyty process was present at launch
(live-validate's runs had finished and its `_Logs` runtime dirs had been cleaned).

Harness: `tools/game_smoke.ps1 -RunGame` (invokes `jogar.ps1 -Game ... -Quality 0.7`), custom replay
`$env:TEMP\readme_replay.txt` (103 lines: Cross taps every ~1.8 s from 12.0 s to 94.9 s, Up taps at
42/52/62/72 s), duration 260 s, replay start file at +15 s (replay wall-clock offset), PrintWindow
screenshots at 40, 70, 100, 130, 160, 185, 200, 215, 230, 245, 258 s, artifacts
`C:/tmp/pr2799_smoke`. Wrapper script/log: `C:/tmp/pr2799_test_wrapper.ps1`,
`C:/tmp/pr2799_smoke_console.log`.

Environment line from log: `portability: vendor=AMD(0x1002) device="AMD Radeon RX 5700 XT"
driver="AMD proprietary driver 26.12.1 (AMD proprietary shader compiler)" ... subgroup=64 ...
rebar=0 tier=default force=1 gated=[none] replacements=shaders(44/44)`; title profile PPSA23566
applied. **Cold cache**: runtime dirs (`_PipelineCache`, `_SaveData`, etc.) were absent before the
run; the run built 286 new pipelines/compiled shaders during playback (overlay `loaded 0/0 ... new
286`), and the scratch runtime dir was deleted by the harness cleanup after the run.

### Results

- `GAME SMOKE PASS`, exit 0; emulator exited gracefully on harness `CloseMainWindow()` (log ends
  with `Vulkan pipeline cache: saved 27538500 bytes`).
- Log: `C:/tmp/pr2799_smoke/jogar.log` (3,154 lines; original repo `_Logs/jogar_20261221_162825.log`
  was copied to artifacts and removed by the harness cleanup).
- **Error/Fatal/materialize-failed: 0 lines** (case-insensitive scan of the log; 0 matches). No
  `slotVector.h`/`condition (!is_allocated(id))` exit, no device loss, no crash during 260 s of
  menus → cinematic → fight intro → tutorial.
  - Startup diagnostic note (not Error/Fatal): `Shader map: ... rebuilt=1570/1774 records
    (blobs=1208/1393 verified, 185 failed, 204 skipped)` — the existing shader-map rebuild report.
- Route confirmed by screenshots: 40 s Brightness/settings menu; 70 s intro cinematic (forest);
  100/130/160 s fight cinematics; 185 s arena overhead; 200 s fight intro (`Jon Anik: ... round
  one!`); 215 s pre-fight face-off; 230/245/258 s tutorial HUD `1/3 LAND 5 PUNCHES`.
- Visual check (PrintWindow captures, 1920x1080): fighters, silhouettes, UI text/stencil HUD and
  cinematics render cleanly — no black blocks, torn fighter silhouettes, black frames or white/broken
  hair. Tutorial scene matches the existing `docs/media/fight.webp` scene (same arena/fighters/HUD,
  old capture) with correct rendering; cinematics are clean like `docs/media/cinematic.webp`.
- FPS (log drain-stats per ~10 s interval; overlay numbers agree):
  - All 26 intervals: median **55.4 fps** (game_smoke regex; `bench.py` reports median 55.8 over its
    25 scored intervals), mean 51.0, max 60.1.
  - Sequence: `0.1, 36.6, 60.0, 60.1, 60.0, 60.0, 41.1, 56.9, 56.8, 55.8, 54.8, 56.3, 57.0, 56.6,
    55.9, 55.4, 55.4, 56.2, 41.7, 38.1, 41.7, 56.6, 54.3, 55.4, 50.7, 51.8`.
  - Menus (intervals 3–6): 60.0–60.1 fps. Intro/fight cinematics (8–18): ~54.8–57.0 fps.
    Arena overhead/walkout dip (19–21): 38.1–41.7 fps. Fight face-off at 215 s overlay: 61 fps.
  - Tutorial HUD window (shots 230/245/258 s overlays 53/50/52 fps; intervals 23–26
    `54.3, 55.4, 50.7, 51.8`, median ~53.0; last 3 median 51.8): **~52–53 fps vs the recent
    ~59.5 fps warm-cache tutorial baseline** (median), ~-7 fps / ~-12% on this single run.
    Caveats: cold pipeline cache (286 new pipelines built during the run), single run on a shared
    host, different replay/session length and scene drift, and the host was busy with other agents;
    this is not a like-for-like warm A/B, so the PR build is not established as a performance
    regression from this run.

### Screenshots

Full-resolution PNG captures remain at `C:/tmp/pr2799_smoke/shots/` (`shot_040s.png` …
`shot_258s.png`, 11 files). Selected captures saved as WebP (no personal data; only the in-game
overlay/gameplay) in `docs/media/`:
- `docs/media/pr-test-cinematic.webp` — 70 s intro cinematic (57 fps), 1920x1080, SHA-256 `27b49144c419b70f3e62bc93ad4424cdec3b2b562151f2d13a4d4ece9a4a8658`.
- `docs/media/pr-test-fight.webp` — 215 s pre-fight face-off (61 fps), 1920x1080, SHA-256 `bfb9130837b9587151f67ba42f94fbf94aeb37c7e99fcd7b495da285a814eb82`.
- `docs/media/pr-test-tutorial.webp` — 245 s tutorial HUD `1/3 LAND 5 PUNCHES` (50 fps), 1920x1080, SHA-256 `cd75783484d04b017f8be5b55d553bf06310038c5444a7fe2d0903d69c9c4351`.

These are illustrative captures from this cold-cache smoke, not benchmark evidence; the existing
`docs/media/README.md` policy/captions were left untouched (they were not in scope). `Desktop/UI`
was not present on disk, so comparison was against `docs/media/`.

## 5. Cleanup / repository state

- Root `kyty_emulator.exe`: restored byte-identical (`6c27a5a226a5f65237123aa802e05a4b065c9bc3e0bcc6c08f9f22315674d006`), original timestamps restored. (Historical 2026-12-21 state; current root payload is `217e5461…`, 35,234,816 B; intermediate was `d05e01c7…`, 35,228,160 B — see CHANGELOG.)
- No `kyty_emulator.exe` process left running; runtime dirs created by the run (`_PipelineCache`,
  `_SaveData`, `_TempData`, `_Textures`, `_Logs`) were in the harness temp cwd and removed with its
  scratch dir; repo root has no runtime dirs (verified `_Logs`/`_PipelineCache`/`_SaveData` absent).
- Clone `ufc6rel/src/KytyPS5-UFC6-v135`: uncommitted modification only in
  `src/graphics/host_gpu/renderer/cache/textureCache.cpp` (1 file, +5/-5); no commit/push.
  Pre-existing untracked `ufc6/launcher/{app.res,core.obj,launch.obj,ui.obj}` left untouched.
- Repo (`UFC6-Kyty-v1.3.4-AMD` working folder at test time; release name `UFC6-Kyty-v1.3.5-AMD-RDNA1`): added `dist/kyty_emulator-pr2799-2798.exe` (ignored by
  `.gitignore`), `docs/PR-IMPORT-TEST.md`, and `docs/media/pr-test-{cinematic,fight,tutorial}.webp`.
  No other repo files changed; `docs/UPSTREAM-RADAR.md` and live-validate docs untouched.
- Temp audit artifacts left outside the repo: `C:/tmp/pr2799_build/`, `C:/tmp/pr2799_build.log`,
  `C:/tmp/pr2799_smoke/`, `C:/tmp/pr2799_smoke_console.log`, `C:/tmp/pr2799_test_wrapper.ps1`,
  `C:/tmp/pr2799_root_backup.exe`, `<ufc6rel>/prs/`.
