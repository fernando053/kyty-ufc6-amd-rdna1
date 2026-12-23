# Upstream AMD PR bundle integration — KytyPS5 #2734/#2873/#2880/#2896/#2893/#2899 + Womack v1.3.6 gamePatch

Date: 2026-12-21. Scope: import the top-priority AMD shader/barrier PR bundle from
`KytyPS5/KytyPS5` and the low-risk `gamePatch.cpp` KnownPace/GameSpeedLine cherry-pick
from `Womack1127/KytyPS5-UFC6` into the source clone, build, and run the tutorial/cinematic
smoke test. No upstream push or remote change was made; source-clone commits are local-only.
All runtime dirs created by the test were removed and the root `kyty_emulator.exe` was
restored byte-identical (`6c27a5a2…74d006`) at the end of this 2026-12-21 test.
**Historical snapshot note:** the root payload was later replaced by the sanitized AMD-PR build
`488624ce…` (35,219,968 B), then by an intermediate rebuilt payload (35,228,160 B, `d05e01c7…`),
and is now the current rebuilt payload `kyty_emulator.exe` = 35,234,816 B, SHA-256
`217e5461d00e7041244208fb040cc4e2581fbb0dfa868ea006761176f19b835c` (built from the updated
source patch, see CHANGELOG).

## 1. Sources and diffs

Diffs fetched with authenticated `gh pr diff` / GitHub API on 2026-12-21 and stored outside
the release payload under `<ufc6rel>/prs/`:

| Item | Upstream base / head | Files saved |
|---|---|---|
| PR #2734 | `KytyPS5/KytyPS5` base `d3e32515…`, head `f0d60cf5…` (author Crispy81, 5 commits) | `pr2734.diff` |
| PR #2873 | base `d3e32515…`, head `cfed2eab…` (Nawid3333, 4 commits) | `pr2873.diff` |
| PR #2880 | base `d3e32515…`, head `cf851120…` (Nawid3333, 1 commit) | `pr2880.diff` |
| PR #2896 | base `d3e32515…`, head `e14f9a48…` (Nawid3333, 2 commits; includes #2880's commit) | `pr2896.diff` |
| PR #2893 | base `d3e32515…`, head `4e5abc52…` (Nawid3333, 1 commit) | `pr2893.diff` |
| PR #2899 | base `d3e32515…`, head `49e3ed8f…` (Nawid3333, 1 commit) | `pr2899.diff` |
| Womack v1.3.6 | `Womack1127/KytyPS5-UFC6` `ufc6` `6c29b378` (source of `gamePatch.cpp` at `7b87a4e9`) | `womack_v136_gamePatch.cpp/.h/.diff`, `womack_v136_drainStats.patch` |

Note: the PR metadata lists #2734's author as `Crispy81`; the other five are `Nawid3333`.
`pr2880.diff` is fully contained in `pr2896.diff` (same first commit).

## 2. Baseline mismatch

The local clone is the Womack UFC 6 fork (`integration/fix-srt-read-fallback` at `9bec1a0`),
not upstream `d3e32515`: a tree diff against the fetched upstream commit shows **1295 files
changed / ~265k insertions / ~105k deletions**. `git apply --check` rejected every raw PR
diff on context (`textureCache`/emitter/pipeline files all diverged; local has no
`src/graphics/shader/recompiler/ir/Serialize.h`, and local `PipelineCache`, `GraphicContext`,
`vulkanWindow` and the SPIR-V emitter have different layouts).

The local baseline already carries an independent AMD/UFC 6 implementation of several PR
subjects (see per-PR status). Work was done on new local branch
`integration/amd-prs-bundle` from `9bec1a0`; the pre-existing untracked
`ufc6/launcher/*.obj`/`app.res` files were left untouched.

## 3. Per-PR status

| PR | Status | Local commit | Notes |
|---|---|---|---|
| #2734 wave32 in 64-lane host subgroups | **Already present / not re-applied** | — | Local baseline already has `WaveHalvesInHostSubgroup`, `GuestWaveMask` (`Translate.cpp`), `V_MBCNT_U32_B32` wave32 masking, `EmitOwnWaveHalfWord/Base`, wave32 lane/read/reduce handling (`spirvEmitterFlow.cpp`, `spirvEmitterHelpers.cpp`, `spirvEmitterProgram.cpp`) and condition/mask handling. Re-applying the upstream diff would duplicate/conflict with this fork's different mechanism (`split_wave`/`wave_local_insts`). Residual difference: local halves apply to vertex/local/tess-evaluation; pixel/compute request guest subgroup size through `VK_EXT_subgroup_size_control`/small-workgroup wave32 instead. |
| #2873 DPP `quad_perm` through quad ops | **Ported** | `02beadf` | Ported the concept (not the raw diff) into local DPP emitter: device flag `fragment_quad_operations` detected from `PhysicalDeviceSubgroupProperties` (`supportedOperations & Quad`, `supportedStages & Fragment`) in `vulkanWindow.cpp`, added to `GraphicContext`, passed via `SpirvEmitter::SetFragmentQuadOperations`. `spirvEmitterFlow.cpp` now has `QuadPermReadsHelpers`/`EmitQuadPermRead` using `OpGroupNonUniformQuadBroadcast` for pixel `!dpp8 && control <= 0xff`, used by `EmitDppMoveU32` and `EmitDppWriteCondition`. Falls back to existing ballot/shuffle path when the device reports no fragment quad support. |
| #2880 fences joining workgroup on AMD RDNA2 compiler | **Already present / superseded** | — | Local baseline already has `WaveBarriersOnly` / `AtomicCoherentLoads` (default on for AMD proprietary via `Portability::IsAmdProprietary()`), `EmitSubgroupBarrier` using subgroup-scoped `OpMemoryBarrier` for anchors, relaxed atomics followed by `EmitAtomicMemoryBarrier`, and existing `EmitDataCacheInvalidate` memory barrier. Upstream's `fence_joins_workgroup` profile/driver check is equivalent to this local path. |
| #2896 keep one wave's shared-memory access order | **Partially superseded / not ported** | — | Local baseline has `LdsWaitBarrier` IR on `S_WAITCNT lgkmcnt(0)`/`S_WAITCNT_LGKMCNT`, `KYTY_LDS_WAIT_BARRIER=1` enabled by default for PPSA23566 (`src/main.cpp:354`), optional `KYTY_LDS_ACCESS_BARRIER=1` (every DS access in an LDS-writing shader), `EmitLdsSubgroupBarrier`/`EmitSubgroupBarrier`, and `KYTY_LDS_WAIT_PRUNE` (`RedundantLdsWaits`). Upstream's automatic cross-block `FindSharedOrderFences` was not added because it would insert barriers across already-ordered waits and can change performance broadly; keep as a follow-up only if LDS artifacts remain with the existing switches. |
| #2893 interpolate centroid/sample once for I and J | **Ported** | `7ea21e5` | Ported into local `spirvEmitterFlow.cpp`/`spirvEmitterInternal.h`/`spirvEmitterProgram.cpp`: `EmitInterpolatedBarycentrics` helper and per-block `centroid_barycentrics`/`sample_barycentrics` cache in `EmitterState`, reset at the start of `EmitBlock`; both I and J now extract components from the one `InterpolateAtCentroid`/`InterpolateAtSample` call (AMD proprietary driver issue #1624 bug 3). Upstream test hunks were not imported (test tree diverged). |
| #2899 no guest pixel shader in ID-only draws | **Rejected / not applicable** | — | Local fork has no `object_primitive_id` / `HasObjectPrimitiveIdOutput()` / `PA_CL_OBJPRIM_ID_CNTL` path in `PipelineCache` (upstream's RT7-only draw feature). Local hardware ID buffer is emitted inside an active guest PS (`ShaderPixelInputInfo::id_buffer_slot`, `UsesIdBuffer`, `KYTY_ID_BUFFER`) and requires `pixel_active`. Porting #2899 would mean implementing the ID-only draw path in this fork's speculative pipeline; recorded as a follow-up, not applied. |

### Womack v1.3.6 `gamePatch.cpp` cherry-pick

| Item | Status | Local commit |
|---|---|---|
| `src/loader/gamePatch.cpp` (+ `.h`, + 2-line `drainStats.cpp` call) from `6c29b378` | **Applied** | `a83f946` |

- Brought `KnownPace[]` rows for 01.004.000/01.005.000 (`0x7ED8640`, `0x7ED86C0`, `0x35156`,
  `0x3517B`, `0x3538F` / 01.005 equivalents), `UseKnownPace`, `GameSpeed`/`InstallGameSpeed`,
  `GameSpeedLine`, plus the same-file relocation/MaskRelative/cave/LogPortHelp improvements
  that Womack v1.3.6 ships in `gamePatch.cpp`. Only `gamePatch.cpp`, its header declaration
  and the `drainStats.cpp` call were taken; no other v1.3.6 files (drawForker, frameGen,
  swapchain, launcher, etc.).
- Runtime result on this 01.004.000 dump (log): cheat file rows applied
  (`Real-time game speed v3` etc.), `Game speed meter: off (the UFC 6 clock code differs in
  this game)`. The eboot bytes at Womack's hard-coded meter offsets do not match the
  reference (`0x3517F` is `f64a0148…` here vs expected `49894608…`; `0x14FF390` is
  `4883c118…` vs expected `554889e5…`), so the meter gracefully disables itself. `KnownPace`
  was not triggered because the cheat file's Pace v3 rows fit this copy. No crash/error.

## 4. Branch commits (local only, not pushed)

Branch `integration/amd-prs-bundle` in `<ufc6rel>/src/KytyPS5-UFC6-v135`:

```
02beadfead75a8f0f73c710752f29d7c2a8e37de  shader: read pixel DPP quad_perm lanes through quad operations
7ea21e50a5bbf1ea5a93c91c88bc1a0379ad36e7  shader: interpolate centroid and sample weights once for I and J
a83f946d304f6625885e7d3202d7c69712e5554b  cherry-pick: Womack v1.3.6 gamePatch.cpp KnownPace and GameSpeedLine
```

Diff vs `9bec1a0`: 11 files, +733/-45. Branch head advanced to `e6f7b413995362b7dace9700a588ff83a7cd2ee8`
at this snapshot (launcher FSR sharpness 0.0 and readback/hair/skin source fixes); current
`source/README.md` patched tree is now `afe6e52` (52 files, 2,718 insertions(+), 209 deletions(-)).

## 5. Build

Command: `source/build.ps1 -Source <clone> -Build C:/tmp/ulp_amd_build -DryRun`, then the same
without `-DryRun` (VC 2022 Build Tools clang-cl 19.1.5, Ninja, Release, launcher OFF).

- First compile exposed one error in the new #2873 code (`g_fragment_quad_operations` declared
  below `EmitProgram`); moved both global atomics above `EmitProgram`, amended the commit and
  re-ran. Final build: **0 `error:` lines, exit 0** (`C:/tmp/ulp_amd_build.log` has the
  superseded first error; `C:/tmp/ulp_amd_build2.log` final log has 0).
- Build stamp (`--help`): `Release, clang-lld_link, ver = 0.3.0, git = 02beadf, date = 2026.12.21`.

| Artifact | Size (bytes) | SHA-256 |
|---|---|---|
| Raw build `C:/tmp/ulp_amd_build/kyty_emulator.exe` | 35,219,968 | `2fe5d59e5ed0d96f6717ef9c3fa4be3527ad579e9f7f634c573ff9344f693922` |
| Sanitized `dist/kyty_emulator-amd-prs.exe` | 35,219,968 | `488624ce87f542b0d1d01b5b060356885d38d36125252b46420d89ae7535be3b` |
| Root `kyty_emulator.exe` (original at test time, backed up/restored) | 35,165,184 | `6c27a5a226a5f65237123aa802e05a4b065c9bc3e0bcc6c08f9f22315674d006` |
| Intermediate root `kyty_emulator.exe` (after adoption; now historical) | 35,228,160 | `d05e01c770f79aa3056b8663f6914bf2d89d2881efb941164be4057b862f3bed` |
| Current root `kyty_emulator.exe` (2026-12-23) | 35,234,816 | `217e5461d00e7041244208fb040cc4e2581fbb0dfa868ea006761176f19b835c` |

Sanitization (equal-length in-place replacement, size unchanged):
- source-clone path prefix (157 occurrences, 67 bytes each) -> `C:\CI\agent\work\prj` + `0` padding to 67 bytes.
- build dir `C:\tmp\ulp_amd_build` (58 occurrences, 20 bytes each) -> `C:\CI\bld\agent` +
  `_` padding to 20 bytes.
- Post-sanitize scan of `dist/kyty_emulator-amd-prs.exe`: 0 occurrences of user-profile paths,
  source-clone/build-dir fragments, `C:\Users`, `C:/Users`, `AppData`, `UFC6-Kyty` or `C:\tmp`.

## 6. Game smoke test

Temporary root-exe swap only: backed up the exact root exe, replaced it with
`dist/kyty_emulator-amd-prs.exe` (hash verified `488624ce…`), ran
`tools/game_smoke.ps1 -RunGame -Game <game> -Quality 0.7 -Replay %TEMP%\readme_replay.txt
-DurationSeconds 260 -StartDelaySeconds 15 -ScreenshotSeconds 40,70,100,130,160,185,200,215,230,245,258
-ArtifactsDir C:\tmp\amd_prs_smoke`, then restored root from backup in `finally`.

- Result: `GAME SMOKE PASS`, exit 0; emulator pid 17196 closed by the harness; root exe
  restored byte-identical (`6c27a5a2…74d006` at test time; see the historical note above for the current payload); no kyty process left; runtime dirs
  (`_Logs`, `_PipelineCache`, etc.) absent after cleanup. Artifacts are under
  `C:/tmp/amd_prs_smoke` (`jogar.log`, 3274 lines; shots `shot_040s.png` … `shot_258s.png`).
- **Error/Fatal/materialize-failed: 0 lines** (case-insensitive scan of `jogar.log`). No
  crash, device loss, `slotVector` exit or materialize failure in 260 s.
- Environment: `AMD Radeon RX 5700 XT`, `AMD proprietary driver 26.12.1 (AMD proprietary
  shader compiler)`, subgroup=64(min=32,max=64,ctrl=1,wave64=1), RDNA1 layer rewriting
  barycentric modules; cold runtime dirs (overlay `new 285` pipelines).
- FPS (drain-stats per ~10 s; `tools/bench.py` median 55.7, max 60.1 over 25 scored
  intervals; 26 intervals total):
  `0.1, 33.4, 60.1, 60.0, 60.0, 60.0, 36.1, 54.0, 56.2, 54.5, 55.7, 55.7, 56.8, 57.2, 55.8,
  55.8, 55.2, 55.9, 42.0, 41.9, 46.3, 50.7, 56.8, 50.3, 57.1, 54.8`.
  Menus intervals 3–6 at 60.0–60.1 fps; cinematic/fight intervals ~54–57 fps; arena
  overview dip 18–20 at 41.9–42.0 fps; tutorial/late intervals 22–26 at ~50–57 fps.
  This is a cold-cache single run (285 new pipelines) and not a like-for-like warm A/B:
  median is close to the previous PR-build cold smoke (55.4/55.8) and below the documented
  warm-cache ~59.5 tutorial baseline; no performance regression is established from one run.
- Visual check: 11 PrintWindow captures (1920×1080) show clean rendering across settings
  menu (40 s), forest intro cinematic (70 s), fight cinematics (100/130/160 s), arena
  overhead (185 s), fight scene/face-off (200/215 s), and tutorial HUD `1/3 LAND 5 PUNCHES`
  (230/245/258 s) — no black blocks, torn silhouettes, white/broken hair, or HUD/stencil
  corruption.
- Captures saved as WebP (no personal data; gameplay/overlay only):
  - `docs/media/amd-prs-fight.webp` — 215 s fight scene, 1920×1080, 163,368 bytes, SHA-256 `a54bde599ed0d6c78aff11a73a1212c2d968b1d4c5d6648c9cfa0dd40502089e`.
  - `docs/media/amd-prs-tutorial.webp` — 245 s tutorial HUD, 1920×1080, 194,402 bytes, SHA-256 `68b597af27b6ef9c7974b13ef0574c4ad8ed012566cc3bbef2c6679a92355b7f`.

## 7. Limitations and recommendation

- The six upstream PRs were written against upstream `d3e32515`; this fork's baseline already
  contains independently written equivalents for #2734 (wave32-in-64-host), #2880 (AMD
  barrier/atomic lowering) and most of #2896 (LDS wait/ordering). Only #2873 and #2893 were
  genuinely new here; #2899 depends on an RT7/object-primitive-ID pipeline path this fork
  does not have. Re-check #2734/#2880/#2896 before any future rebase onto upstream `main`,
  because a full merge would need to choose one implementation rather than stack both.
- #2873's quad-broadcast path is gated on the device reporting `supportedOperations & Quad`
  and `supportedStages & Fragment`; the launcher discards child stdout, so `jogar.log` does
  not show the new `fragment_quad=…` LOGF line. On a device without quad ops the existing
  ballot/shuffle DPP path runs unchanged.
- #2896's automatic cross-block shared-memory fence pass was intentionally not merged due to
  the risk of extra barriers/perf changes on top of local `KYTY_LDS_WAIT_BARRIER=1`; if a
  shader/denoiser LDS-order artifact appears, first try `KYTY_LDS_ACCESS_BARRIER=1` and only
  then port `FindSharedOrderFences`.
- Womack's GameSpeed meter is inert on this 01.004.000 eboot because its hard-coded clock
  bytes differ from Womack's reference; KnownPace is untested on a copy where the cheat file's
  Pace v3 fails to fit. The cherry-pick is otherwise isolated to `gamePatch.cpp/.h` and one
  `drainStats.cpp` line.
- Recommendation (superseded by adoption): the sanitized AMD-PR build `488624ce…` (35,219,968 B)
  was adopted as the root payload and the source patch was updated (`e6f7b413…` tree at that
  point, now `afe6e52` per `source/README.md`); the current root is the later rebuilt payload
  `217e5461…` (35,234,816 B; intermediate `d05e01c7…`, 35,228,160 B).
  Keep `integration/amd-prs-bundle` as the commit chain; port #2899 only if an ID-only draw path is
  added to this fork. Do not expect a large FPS jump from this bundle; its value is the barycentric
  interpolation fix (#2893) and fragment quad-helper correctness (#2873) plus the
  Womack KnownPace/GameSpeed diagnostics.
