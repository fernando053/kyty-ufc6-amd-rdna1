# Crowd performance without disabling the crowd

Scope: static/doc/log analysis only for the release repo `<repo>`
(`<REPO>`) and the matching source clone `<source-clone>`
(`<SRC>`, uncommitted MVFG work present). **2026-12-24 update:** the only new source edit is an opt-in built-in
crowd attendance-scale hook in `<SRC>/src/loader/gamePatch.cpp` (`ApplyCrowdScale`); no JSON, payload, launcher or
MVFG file was changed. No game run was performed for this document; all runtime numbers below are read from
existing docs or the existing log `<REPO>/_Logs/jogar_20261224_025815.log`, and the new hook is built/tested only
by compilation so far. The 2026-12-24 REA findings, patch details and pending A/B validation are in §8.

## 0. Top recommendations (ranked)

1. **Crowd is currently ON; keep it ON via the shipped visual presets.** All six `ufc6-visual-01.004*.json`
   files have `"No crowd + no crowd animation (most FPS)"` with `"enabled": false`
   (`ufc6-visual-01.004.json:211-242`, same lines in `.performance.json`, `.quality08/09/10.json`,
   `.fidelity.json`; commit `0a2e990`, `CHANGELOG.md:171-174`). Only the stale `ufc6-perf-01.004.json` still
   enables it (`ufc6-perf-01.004.json:8-37`). The latest log confirms the mod is not applied
   (`_Logs/jogar_20261224_025815.log:242-250`). Do **not** re-enable it for performance; that is the only
   existing "crowd off" switch and it removes the visible crowd.
2. **If native 1080p + crowd + current `Trinity/MVFG` defaults are too slow, use the existing quality presets
   before touching crowd code.** Current `jogar.ps1` defaults to `-Quality 1.0` (native 1920x1080),
   `KYTY_TRINITY_MODE=1`, `KYTY_FRAME_GENERATOR=mvfg` (`jogar.ps1:3,197-207`). In the latest run the fight
   intervals are ~24 real fps (MVFG shown ~50), `gpu-busy` 38.18 ms/frame, `queue-lock-wait` 9.81 ms/frame,
   `draws/f=4404` (`_Logs/jogar_20261224_025815.log:3143-3145`; `draws/f` 4370-4474 across fight windows
   `:2707,2862,2998,3145`). `-Quality 0.7` (1344x756, 51% fewer pixels than 1.0) or `-Quality 0.8` keeps the
   full crowd density/animation and is the only existing high-impact lever that lowers crowd pixel/G-buffer
   cost without deleting crowd. Historical 0.8 vs 0.7 cost was ~7-10 fps (`docs/FIDELITY-MAX-PLAN.md:41-42,193`).
3. **Combine with `KYTY_SHADOW_INTERVAL=2` (currently `1` in `jogar.ps1:222` and profiles except `fast-05`).**
   Existing A/B: interval 2 beats interval 1 by ~1.6-2.5 fps in tutorial HUD; cost is 30 Hz shadow cadence with
   2-frame stepping (`docs/FIDELITY-MAX-PLAN.md:40,189-190`). It also halves any crowd shadow-atlas redraw cadence
   if crowd draws are in the shadow pass. No code change; scratch env/profile override only.
4. **Do not expect game-patch "animation off" or "worker skip" to recover the crowd cost.** Crowd cost is
   dominated by ~+1350 draw calls/frame and their CPU recording + GPU work, not by the `crowdFillAnim` thunk or
   the `0x4a1e1fe` packer fault path. Those CPU-only paths are worth at most ~0.5-1.5 ms/frame and can break
   crowd pose/instance data (`docs/INTRO-CROWD-DEEP.md:24-58,283-345`, `docs/GUEST-4A1E1FE.md:2-21,143-183`).
   Keep them as scratch diagnostics only (arms C1/C2 in §6).
5. **Highest-upside real optimization is source/shader work, not more mods:**
   - Verify crowd BDA promotion is active: `KYTY_PROMOTE_GLOBAL_LOADS` is default ON in the current source and
     payload (`<SRC>/src/graphics/shader/recompiler/ir/passes/ResourceTracking.cpp:2807-2810,2883-2889`), and the
     lab says it hit crowd VS `52b4cf2e`/`2ecbace3`/`7ea71c7b` (`<SRC>/ufc6/lab/HANDOFF.md:182`). The old
     ~0.66 ms BDA tax is therefore already partly paid down in the current build; do not count it again. Prove
     with `KYTY_PROMOTE_GLOBAL_LOADS=0` A/B.
   - Add optimized shader replacements for crowd PS `0aabe032` (motion vectors) and `4786e2d1`/`806d8cdf`
     (G-buffer) and, if needed, finish crowd VS promotion. `shaders/` has 45 pairs and none of these hashes
     (`ls shaders`, `README.md:61`); crowd PS/VS cost was ~1.3-1.4 ms GPU in the 1440p lab, ~half real draws
     (`docs/INTRO-GAP-ANALYSIS.md:281-289`). This preserves visuals/density.
   - **`attendanceLevel` / crowd-cull density lever is now mapped (2026-12-24).** The real consumer is the
     `AttendanceLevel` float in `CrowdCullDynamicState` at `state+0xcf0+0x44`, initialized from `scene+0x54` at
     `0x4a0a946` and used by the crowd culler `0x4a22650` to scale each agent's culling bounds/visibility. An
     opt-in built-in hook (`KYTY_CROWD_SCALE=0.75` or `KYTY_CROWD_PERF=1`; default OFF) is implemented in
     `<SRC>/src/loader/gamePatch.cpp` `ApplyCrowdScale` with byte-check fallback/logs; see §8. It must still pass
     in-game A/B and visual edge-crowd validation before shipping; no runtime result is claimed here.
   - Shader replacements remain the other best real optimization: `0aabe032` (motion vectors) and
     `4786e2d1`/`806d8cdf` (G-buffer) original code is not in the repo or lab (only `shader_map.json` CAS
     paths/offsets/digests, see §8.3); extract/dump them first, then build exact-translation replacements.
6. **Micro env knobs worth one A/B each, low risk:** `KYTY_FAULT_AHEAD_PAGES=32/64` (reduce 13-14
   `0x904a1e1fe` write faults/frame if blocks are contiguous; watch upload MiB/frame,
   `docs/INTRO-CROWD-DEEP.md:375-381`), `KYTY_SPEC_CORE=99` (stop reserving physical core 2 for the speculator,
   giving it back to guest Job/producer threads; `docs/INTRO-CROWD-DEEP.md:24-58,495-517`). Neither removes
   crowd draws; expected combined gain is small (~0-0.5 ms/frame) but they are reversible env-only tests.

## 1. Exact current state (verified)

| Item | State | Evidence |
|---|---|---|
| Crowd visual mod | `No crowd + no crowd animation (most FPS)`, one combined checkbox, 5 memory patches: `0x04A14A45`, `0x04A1540B`, `0x04A1581C`, `0x04A1731C` (`0F84`→`90E9`), `0x04A1E9A0` (`48`→`C3`) | `ufc6-visual-01.004.json:211-242` |
| Master presets | `enabled: false` in all six `ufc6-visual-01.004*.json` (0.7 default, performance 0.5, quality08/09/10, fidelity) | parsed all six; `ufc6-visual-01.004.json:212` |
| Stale preset | `ufc6-perf-01.004.json` still `enabled: true` with same 5 patches | `ufc6-perf-01.004.json:8-37` |
| Separate "no crowd animation" / "reduce crowd" mod | **Does not exist** in any `ufc6-visual-*.json` | parsed mods |
| Legacy PORTHEON JSON | Separate `No crowd 1-4` and `No crowd animation` patches exist at 01.006 RVAs (`0x4A272F6`, `0x4A27CBC`, `0x4A280CD`, `0x4A29BCD`, `0x4A31251`) | `portheon-patch.json:13-17`; not 01.004 patches; legacy path only when no visual patch exists (`docs/FIDELITY-MAX-PLAN.md:85-87`) |
| Current launcher default | `-Quality 1.0`, FSR dir / MVFG 2x, `KYTY_TRINITY_MODE=1`, `KYTY_SHADOW_INTERVAL=1` | `jogar.ps1:3,193-207,222` |
| Latest log applied mods | Dynamic res off, no film grain, render scale retarget + constant 1.0, pace v3, three skip-intro mods; **no crowd mod line** | `_Logs/jogar_20261224_025815.log:242-250` |
| Latest log crowd activity | crowd PS/VS first-use: `ps=4786e2d1/806d8cdf` with `vs=52b4cf2e/7ea71c7b/c342cc1c`, `ps=0aabe032` with `vs=2ecbace3/52e45d36`; `fault-site write pc=0x904a1e1fe` n=1653, 101.82 ms in a 10 s/129-frame interval (~0.79 ms/frame) | `_Logs/jogar_20261224_025815.log:1406-1419,2203,2148` |
| Stale docs | README `/docs/FIDELITY-MAX-PLAN`, `REA-RENDER-ANALYSIS`, `INTRO-GAP-ANALYSIS`, `COMMUNITY_POSTS`, `DOCS-AUDIT` still say crowd is OFF / 0.7 default | `README.md:63`, `docs/FIDELITY-MAX-PLAN.md:14,54,59,81,191`, `docs/REA-RENDER-ANALYSIS.md:404`, `docs/INTRO-GAP-ANALYSIS.md:273-279`; do not trust these for current state (only this doc was added, stale docs untouched) |

## 2. What the crowd actually does / draws

### 2.1 Guest structure (`01.004` RVAs)

- Swarm/Crowd job constructor `0x4a1e4b0` (the `+4` in `0x4a1e4b4` is inside its prologue) registers eight
  phases and creates the `0xea0` Crowd state via `0x4a0a0b0`
  (`docs/EBOOT-REA-DEEP.md:289-321`, `docs/INTRO-CROWD-DEEP.md:60-97`).
- Phase patched by the combined crowd mod: `crowdFillAnim` thunk `0x4a1e9a0` (`ret`), plus forced early-outs in
  `crowdFillBuffers` `0x4a14a00` (site `0x4a14a45`; `0x4a14a04` is inside this body), `crowdIndirectLght`
  `0x4a15340`, `crowdCullDrawVw` `0x4a15750`, `crowdEsCullBatchPerView` `0x4a17250`
  (`docs/EBOOT-REA-DEEP.md:303-338,383-393`).
- Phases **not** patched even when crowd is off: `crowdTerrainCull` `0x4a1e9e0`, `crowdEsResolveShaderInstances`
  `0x4a174f0`, and `crowdEsDrawBatchPerView` `0x4a1eab0` (already `ret` in the original image)
  (`docs/EBOOT-REA-DEEP.md:307,310-313,365-373`).
- Additional live worker created by `0x4a0a0b0`: `dispatcherWorker` at `state+0xd78`, callback `0x4a0ac90`,
  which calls `0x4a1dd90` per descriptor; `0x4a1dd90` clamps count, updates position/distance cache and calls
  packer `0x4a1e160`. The first store at `0x4a1e1fe` is the logged write-fault PC
  (`docs/GUEST-4A1E1FE.md:22-105`, `docs/INTRO-CROWD-DEEP.md:141-197`). `0x4a1e160` writes 9 qwords (`0x48` bytes)
  per `0x120`-byte record; no visibility/mode guard exists (`docs/GUEST-4A1E1FE.md:105-141`,
  `docs/INTRO-CROWD-DEEP.md:179-197`).
- Also live: `crowdCullJob` `0x4a21370` (CPU frustum/range cull output) and `mainPassJob` `0x4a0ad20` with nine
  leaf CPU handlers (`docs/INTRO-CROWD-DEEP.md:198-258`). None of these mapped CPU bodies issues a draw or
  dispatch directly; they prepare data for draw paths/consumers that were not mapped
  (`docs/INTRO-CROWD-DEEP.md:327-344`).

### 2.2 Cost decomposition (existing measurements, not new runs)

- Lab 1440p/fullshadows/`replace` fight, crowd ON vs no crowd: ~45.8 → ~41.5 fps (~-4.3 fps), `gpu-busy`
  21.3-23.1 vs ~19.4 ms/frame, draws/frame ~3750 vs ~2400 (**+1350 draws**, ~+56%)
  (`docs/INTRO-GAP-ANALYSIS.md:283-290`, `<SRC>/ufc6/lab/HANDOFF.md:164`).
- Nsight: ~1.3-1.4 ms real crowd GPU cost per frame: roughly 50% emulator BDA overhead in crowd VS
  `52b4cf2e`/`2ecbace3` (`FLAT_LOAD_DWORDX3` off SRT `s12:s13`), ~50% real crowd draws (`0aabe032` motion
  vectors, `4786e2d1`/`806d8cdf` G-buffer); `9489de35` was an Nsight range artifact (real ~0.007 ms)
  (`docs/INTRO-GAP-ANALYSIS.md:285-289`, `<SRC>/ufc6/lab/HANDOFF.md:167,171`).
- CPU draw recording estimate: +1350 draws × ~3.3 µs ≈ **+4.5 ms CPU/frame** on top of base draw submission
  (`docs/INTRO-GAP-ANALYSIS.md:290-291`). This is why total impact is quoted ~4-7 ms/frame at 1080p class
  targets, while GPU attribution alone is ~1-2 ms.
- Residual guest worker cost under the old crowd-off patch: `0x904a1e1fe` write faults 13.8-14.0/frame in intro,
  fault-site handler 0.31-0.51 ms/frame, `tick-wait guest-write-fault` 0.16-0.23 ms/frame; tutorial absent from
  top-8 (`docs/INTRO-CROWD-DEEP.md:283-325`, `docs/GUEST-4A1E1FE.md:143-152`). In the current crowd-ON log the
  same PC shows 1653 faults / 101.82 ms in one 10 s window = ~0.79 ms/frame at that low-fps interval
  (`_Logs/jogar_20261224_025815.log:2203`). Packer instruction CPU is still unmeasured.
- Current crowd-ON fight default (1080p 1.0 + Trinity/MVFG, shadow interval 1, crowd visible): 240 frames/10 s
  = 24.0 fps real, `gpu-busy` 38.18 ms/f, `gpu-gap` 3.50 ms/f, `submit` 10.52 ms/f, `queue-lock-wait`
  9.81 ms/f, `tick-wait` 8.09 ms/f, `draws/f=4404`, `dispatches/f=782`, upload 7.84 MiB/f
  (`_Logs/jogar_20261224_025815.log:3143-3145`). There is no same-route crowd-off arm in this log, so it does
  **not** isolate crowd cost; it only confirms crowd pipelines and the `0x4a1e1fe` fault path are live while
  the default is already very heavy.

### 2.3 LOD, animation, textures, shadows, postFX — what is known

- **Animation:** `crowdFillAnim` is a single thunk doing one virtual dispatch (`docs/EBOOT-REA-DEEP.md:305`).
  Its body/anim payload is not mapped; no evidence its CPU cost is large compared with draw submission.
- **LOD / density:** no crowd LOD or density mod/flag exists in the visual JSONs or docs. **Mapped 2026-12-24:**
  `CrowdCullDynamicState` has `AttendanceLevel` at offset `0x44` (schema `0x4ba41c0..0x4ba44d5`); `Crowd state
  init 0x4a0a0b0` allocates the 0x58-byte struct at `state+0xcf0` and copies `scene+0x54` into that float at
  `0x4a0a946`. The crowd culler `0x4a22650` reads it (`0x4a22752`, `0x4a228e8`, `0x4a22a51`, `0x4a22a88`) to
  scale agent culling bounds/visibility. Related LOD controls exist in other crowd schemas (`MinimumLod`,
  `GlobalLodScale`, `ClampMaxLod`; see §8.1/§8.5) but are not wired into a patch yet. The separate
  `attendanceLevel` property handle at `state+0xb60` is registered in init but has no direct read in the mapped
  crowd code; its property-system consumer is still unknown.
- **Texture/mesh:** crowd draws use the shared G-buffer/motion-vector pipelines above, not a separate render
  target or texture path identified in repo docs; no crowd texture/mesh replacement exists in `_Textures`/`shaders`.
- **Shadows:** crowd shadow contribution is not separately measured. `KYTY_SHADOW_INTERVAL` skips shadow-atlas
  draws globally on non-interval frames (`docs/FIDELITY-MAX-PLAN.md:190`), so it will also reduce any crowd
  shadow-pass cadence if crowd casts shadows, but no crowd-specific shadow attribution exists.
- **PostFX:** crowd is part of the opaque G-buffer/motion-vector path, so postFX runs after it at full frame
  cost regardless of crowd; DOF/post-fx restoration is neutral/free per `docs/FIDELITY-MAX-PLAN.md:38-45`.
- **BDA promotion:** already default ON in current source (`ResourceTracking.cpp:2807-2810,2883-2889`), and
  `KYTY_FORMATTED_HW_BOUNDS` also defaults ON (`spirvEmitterMemory.cpp:877-886`). The current build is therefore
  **after** the cloud-05 BDA fix that the old lab measured; any estimate that adds "+0.66 ms BDA recovery" to
  this build is double counting. Verify with arm E4.

## 3. What can/cannot preserve visible crowd (strategy table)

| Strategy | Exact change | Keeps visible crowd? | Est. recovery | Quality / risk | Verdict |
|---|---|---|---:|---|---|
| Existing crowd-off mod (reference only) | enable `No crowd + no crowd animation`, 5 patches above | **No** | upper bound: ~-4.3 fps / 5-7 ms at 1080p-class | empty seats; ring-side people remain | Reference arm only; do not ship |
| Existing quality presets, crowd ON | `-Quality 0.7` (`ufc6-visual-01.004.json`) or `-Quality 0.8` / `0.5` | **Yes, full density + animation** | 0.7 vs 1.0 cuts frame pixels ~51% (crowd G-buffer/MV pixel part roughly halves, ~0.3-0.7 ms GPU plus base scene; historical 0.8→0.7 was ~7-10 fps); CPU draw recording unchanged | Softer TAAU upscale; no mod/patch risk | **Primary existing lever** |
| Shadow interval 2, crowd ON | env `KYTY_SHADOW_INTERVAL=2` (override scratch wrapper/profile) | **Yes** | ~+1.6-2.5 fps vs i1 (tutorial/A-B, crowd-off; crowd-shadow component will also halve if present) | 30 Hz shadows, 2-frame stepping in fast motion | Recommended A/B; win if acceptable |
| Animation-only ret | scratch patch `0x04A1E9A0 48→C3` only (do **not** include the 4 branch patches) | Yes draws; crowd may freeze/mispose or fail load | ~0-1 fps (one virtual call/frame, unmeasured; 0 GPU/draw savings) | Static/frozen crowd or missing pose data; old gamePatch groups crowd patches | Scratch diagnostic only |
| Packer-only ret | scratch patch `0x04A1E160 45→C3` (keep crowd ON) | Draws remain; output buffers stale | ~0.5-1.5 ms/frame max (fault 0.31-0.51 ms intro / ~0.79 ms/frame in low-fps log + unmeasured packer CPU + 0.16-0.23 ms tick-wait) → roughly 0.3-1 fps at 24-40 ms frames | Could corrupt crowd/prop instance transforms; consumer unmapped | Scratch diagnostic only |
| Whole worker ret | scratch patch `0x04A0AC90 55→C3` | risky, skips state/distance cache updates | upper bound of above | Broader state risk | Do not test/ship unless C2 proves huge gain |
| Fault-ahead window | env `KYTY_FAULT_AHEAD_PAGES=32` or `64` | **Yes** | likely fraction of 0.3-0.5 ms fault handler if 14 blocks adjacent; no GPU savings | Larger CPU-dirty windows; watch upload MiB/frame | Low-risk A/B arm |
| Free speculator core | env `KYTY_SPEC_CORE=99` (keep GPU core 1) | **Yes** | 0-0.5 ms/frame producer/Job-thread contention; no visual change | None expected; core scheduling only | Low-risk A/B arm |
| Crowd BDA check | `KYTY_PROMOTE_GLOBAL_LOADS=0` vs default ON | **Yes** | 0 if already promoted (expected); ~0.5-0.7 ms regression if it is what keeps crowd VS fast | Diagnostic only | Run to confirm, don't ship off |
| Crowd shader replacements | optimized SPV for PS `0aabe032`, `4786e2d1`, `806d8cdf`; verify VS `52b4cf2e`/`2ecbace3`/`7ea71c7b` promoted | **Yes, bit-exact if verified** | potentially ~0.5-1 ms GPU/frame from real crowd draws; CPU recording unchanged | Needs shader harness/visual A/B; source/replacement work | **Best true optimization for next agent** |
| Attendance/density/LOD (implemented, opt-in, pending A/B) | `KYTY_CROWD_SCALE=0.75` (or `0.5`/`0.9`/percent `75`; or `KYTY_CROWD_PERF=1` -> 0.75) uses built-in `ApplyCrowdScale` to multiply `CrowdCullDynamicState.AttendanceLevel` (`state+0xcf0+0x44`, from `scene+0x54`) at `0x4a0a946`; culler `0x4a22650` shrinks agent cull bounds/visibility by the factor. Default OFF; byte-checked fallback; see §8 | **Yes, visible crowd path/meshes/anim kept**; marginal/edge agents may be culled earlier | Unmeasured; proportional to the fraction of marginal/edge agents dropped from cull output (not a full 30-50% actor-count cut unless A/B shows it) | Possible edge/occlusion popping if factor too low; clamp 0.25..1.0; needs visual + A/B validation; only 01.004 bytes exact | **Implemented opt-in candidate**; keep default OFF until validated |

## 4. Do-not-do list (from existing evidence)

- Do not re-enable `No crowd + no crowd animation` in any `ufc6-visual-*.json` or use `ufc6-perf-01.004.json`
  as a preset for a crowd-preserving config.
- Do not patch `0x4a1e4b0` entry to `ret` or `0x4a20450` (crashed/no effect; `docs/INTRO-GAP-ANALYSIS.md:483-486`,
  `docs/PERFORMANCE-NEXT.md:345-355`).
- Do not flip `state+0xe70` (changes output layout, not a skip), do not hardcode descriptor counts, do not
  add visibility checks inside `0x4a1dd90`/`0x4a1e160` (no guard exists; `docs/INTRO-CROWD-DEEP.md:364-381`).
- Do not skip `crowdTerrainCull`/`crowdEsResolveShaderInstances` without consumer mapping
  (`docs/INTRO-CROWD-DEEP.md:347-363`).
- Do not change shader translation/barrier env defaults or add shader skips; keep the approved skip pair only
  (`jogar.ps1:217-219`, `docs/FIDELITY-MAX-PLAN.md:149,212`).

## 5. Exact scratch configs for the next implementation agent

All scratch visual JSONs/launchers must live outside `<REPO>`; pass the scratch JSON via `--game-patch <file>`
or a temp copy of `jogar.ps1`. Never edit the shipped `ufc6-visual-*.json` or payload for experiments. The
`off` bytes are checked against the guest eboot (`gamePatch.cpp`), so each scratch patch is self-verifying.

- **C1 — animation-only (static crowd candidate):** copy `ufc6-visual-01.004.json` outside repo, keep the
  existing crowd mod disabled, add a separate checkbox at the end of `mods` (avoid the name `No crowd animation`
  because `FeatureOf` groups that name under `No crowd`, `<SRC>/src/loader/gamePatch.cpp:253-264`):

  ```json
  { "name": "Crowd anim ret only (scratch)", "type": "checkbox", "enabled": true,
    "memory": [{ "off": "48", "offset": "0x04A1E9A0", "on": "C3" }] }
  ```

- **C2 — packer-only (keep crowd):**

  ```json
  { "name": "Crowd packer ret only (scratch)", "type": "checkbox", "enabled": true,
    "memory": [{ "off": "45", "offset": "0x04A1E160", "on": "C3" }] }
  ```

- **C3 — whole worker (diagnostic upper bound only):**

  ```json
  { "name": "Crowd worker ret only (scratch)", "type": "checkbox", "enabled": true,
    "memory": [{ "off": "55", "offset": "0x04A0AC90", "on": "C3" }] }
  ```

- **C4 — crowd-off upper bound (reference):** enable the existing `No crowd + no crowd animation` entry in a
  scratch JSON (`"enabled": true`), or use `ufc6-perf-01.004.json` outside repo. Not a shipping candidate.

- **Env-only arms on the crowd-ON baseline (scratch wrapper sets these after `jogar.ps1`'s env block):**
  `KYTY_SHADOW_INTERVAL=2`; `KYTY_FAULT_AHEAD_PAGES=32` and `64`; `KYTY_SPEC_CORE=99`;
  `KYTY_PROMOTE_GLOBAL_LOADS=0` (diagnostic); `KYTY_THREAD_CPU_LOG=1 KYTY_FRAME_LOG=1` for attribution.
  Quality arms: `-Quality 0.7` and `-Quality 0.8` with the shipped visual JSON (crowd ON); `-Quality 0.5`
  (`performance.json`, crowd ON) optional.

- **Verify applied bytes:** each log must print `Successfully applied cheat: ...` for exactly the intended mods
  and no `Game cheat mismatch` (`<SRC>/src/loader/gamePatch.cpp:230-264`). The latest log applied no crowd mod
  (`_Logs/jogar_20261224_025815.log:242-250`), which is the expected crowd-ON baseline.

### 5.1 Built-in crowd attendance-scale arm (2026-12-24, no JSON edit)

The built-in is installed by `<SRC>/src/loader/gamePatch.cpp` `ApplyBuiltIn -> ApplyCrowdScale` (runs after the
cheat file, same place as GameSpeed/pace-cap). It is **OFF by default** and needs no scratch JSON:

- `KYTY_CROWD_PERF=1` -> scale `0.75` (default opt-in value).
- `KYTY_CROWD_SCALE=0.75` (or `0.50`, `0.90`, ...): scale in `0.25..1.00`; values `25..100` are accepted as percent.
  Values `<=0`, `off`, or invalid are logged and leave the game untouched; values `>1.0` become no-op/1.0; values
  below `0.25` clamp to `0.25`.
- Expected log lines (stdout, in the game log next to the pace line):
  - off: `Built-in patch: crowd attendance scale off (set KYTY_CROWD_SCALE=0.75 or KYTY_CROWD_PERF=1 to enable)`
  - on: `Built-in patch: crowd attendance scale 0.750 applied (Crowd AttendanceLevel float at 0x4a0a946, stub 0x...; KYTY_CROWD_SCALE)`
  - wrong version/bytes: `Built-in patch: crowd attendance scale skipped (UFC 6 01.004 Crowd state init bytes at
    0x4a0a938 differ; game left unchanged)`
  - no-op / bad env / no runtime page / stub failure each log their own skip line and do not patch anything.
- Build verified: `build.ps1 ... -Build C:/tmp/ulp_crowd_build -Target kyty_emulator` exited `0`
  (`C:/tmp/ulp_crowd_build/kyty_emulator.exe`); this only proves compilation, not in-game effect.
- No game launch was performed here; use the C5 arms in §6 for the runtime proof.

## 6. A/B matrix and pass criteria

Run interleaved A/B/A/B (minimum two pairs), fresh working directory outside repo, identical warm
`_PipelineCache` per arm, same replay/route and host-load window, no `KYTY_DEBUG_AB`, zero `Error`/`Fatal`/hang.
Use current shipped defaults for C0 unless an arm explicitly changes quality; also report a fixed `-Quality 0.7`
pair so the crowd delta is comparable to the historical 0.7 references (`INTRO-GAP-DEEP` §3.2 method,
`docs/INTRO-CROWD-DEEP.md:383-420`, `docs/PERF-INTRO-AB.md` windows).

| Arm | Config | Purpose / expected |
|---|---|---|
| C0 | shipped crowd-ON baseline (`ufc6-visual-01.004.json`, current defaults; record quality 1.0 + actual env) | Reference |
| C0-07 | crowd-ON baseline with `-Quality 0.7` | Practical crowd-preserving recovery; compare vs C0 and C4 |
| C4 | crowd OFF (scratch) same route/quality | Measures actual crowd cost on this build/route; expected ~4.3 fps / 1-3 ms GPU + draw CPU cost |
| C1 | animation-only ret | Visual: crowd static/frozen? CPU gain small; discard if load fails or crowd misposed |
| C2 | packer-only ret | Fault PC/cost drop; require zero crowd/prop visual change; expect <=~1 ms |
| C3 | worker ret | Diagnostic only; discard on any visual/state change |
| E2 | `KYTY_SHADOW_INTERVAL=2` | ~+1.6-2.5 fps expected; check shadow stepping |
| E3 | `KYTY_FAULT_AHEAD_PAGES=32`, `64` | Fault count/ms and upload MiB/frame |
| E1 | `KYTY_SPEC_CORE=99` | Intro/Job-thread producer tail; no visual change |
| E4 | `KYTY_PROMOTE_GLOBAL_LOADS=0` | Prove crowd VS BDA promotion is active in current build |
| C5 | `KYTY_CROWD_PERF=1` (built-in scale 0.75), crowd ON, shipped visual JSON | AttendanceLevel = 0.75; expect fewer marginal cull-output agents/draws; verify no edge/occlusion crowd popping; compare A/B/A/B vs C0 |
| C5-05 | `KYTY_CROWD_SCALE=0.5` (built-in scale 0.50), crowd ON | Stronger cut; watch edge/occlusion holes/popping; reject if visible crowd loss; compare vs C0/C5 |
| C5-09 | `KYTY_CROWD_SCALE=0.9` (built-in scale 0.90), crowd ON | Mild cut / visual safety arm; useful if 0.75 shows any popping |
| C5-off | `KYTY_CROWD_SCALE=0` or invalid `KYTY_CROWD_SCALE=abc` | Fallback/log check: `scale off`/`ignored`, no stub applied, behavior equals C0; no crash/freeze |
| D1 | `KYTY_THREAD_CPU_LOG=1 KYTY_FRAME_LOG=1` on C0 + winner | Thread CPU (`Thread_Gpu`, `Job*`, submit/present) and per-frame cycles; prerequisite for CPU attribution |

Record per window (menus, intro cinematic, pre-fight, tutorial HUD, playable fight): real fps and MVFG
shown/real separately, p50/p95/p99, `>=25 ms` share, `gpu-busy`, `gpu-gap`, `submit`, `queue-lock-wait`,
`tick-wait guest-write-fault`, `fault-site write pc=0x000904a1e1fe` count/ms/frame, `draws/f`, `dispatches/f`,
`write-faults/f`, `upload MiB/f`, `thread-cpu 5s`, `Error`/`Fatal`/slow-wait scans.

Pass criteria:
- **C4 not a ship arm**; it defines the upper bound. If C4 shows <1 fps / <0.5 ms crowd delta on this route,
  stop chasing crowd and prioritize overall GPU/Trinity/MVFG/render-scale work.
- **C1/C2/C3:** zero errors/hangs; crowd remains visible, correctly posed, dense and non-garbled; crowd props,
  ring-side people, shadow/hair/HUD frames unchanged. If any visual/game state changes, reject (C1 static/frozen
  crowd is a visible quality trade, not a no-loss optimization).
- **Quality/shadow/CPU arms:** improvement outside documented 3-5 fps drift, same direction in both pairs
  (mean/median ≥+2 fps or ≥0.8 ms gap/gpu-busy reduction or ≥1/3 `>=25 ms` share cut), no tutorial/fight
  regression beyond ~1 fps/~0.5 ms, visuals acceptable. For render scale, document softness and confirm HUD
  legibility/crowd readability.
- **E4:** if `=0` is neutral, promotion is not taking effect on crowd VS in this build and that is the first
  source target; if `=0` regresses ~0.5-0.7 ms, promotion is active and the remaining crowd GPU cost is real
  draws -> prioritize PS replacements / density.
- **C5 arms (built-in AttendanceLevel scale):** require the expected log line (`... scale 0.750 applied ...`) and
  zero `Error`/`Fatal`/hang/freeze; crowd must remain visible, dense, correctly posed and non-garbled in fight,
  intro cinematic, pre-fight, replays and camera cuts; inspect screen edges/occlusion boundaries for crowd
  popping or holes. C5-off must log off/ignored and match C0. Promote only if A/B/A/B shows an improvement
  outside drift (draws/f and/or gpu-busy/gap/fps; use same pass thresholds as above) with no visible edge
  popping; otherwise keep default OFF and try the LOD-schema levers in §8.5 or shader dumps in §8.3.
- Promote only a combo that passes both interleaved pairs and keeps crowd ON; keep all experiments in scratch
  files and revert `ufc6-perf-01.004.json`/stale docs in a separate cleanup if desired.

## 7. Open unknowns / non-claims

- No new runtime measurements were made for this document; the 4.3 fps / +1350 draws / 1.3-1.4 ms GPU numbers
  are the historical 1440p lab reference (`<SRC>/ufc6/lab/HANDOFF.md:164-171`, `docs/INTRO-GAP-ANALYSIS.md:281-291`),
  not a current-route crowd-on/off A/B.
- Consumer of the `0x48`-byte packed output and of `mainPassJob`/`crowdCullJob`/unpatched phase outputs is not
  mapped; therefore C1/C2/C3 safety is unproven (`docs/GUEST-4A1E1FE.md:74-96,157-183`,
  `docs/INTRO-CROWD-DEEP.md:327-344,518-533`).
- Crowd LOD/density mapping status: `AttendanceLevel` (`CrowdCullDynamicState+0x44`) is mapped and has the
  opt-in built-in hook in §8.1/§8.2, but its in-game effect, visual edge-crowd behavior and `scene+0x54` source
  (likely venue/attendance setup) are not runtime-proven. `MinimumLod`/`GlobalLodScale`/`ClampMaxLod` exist in a
  crowd LOD schema (§8.5) but the live struct instance and a safe LOD hook are not mapped. The separate
  `attendanceLevel` property handle at `state+0xb60` still has no direct consumer in the mapped code.
- Crowd PS/VS shader extraction/optimization status: checked 2026-12-24. `0aabe032a553d822`,
  `4786e2d10ef57d41`, `806d8cdf773f84a7` have `shader_map.json` records with game CAS paths/offsets/digests, but
  **no original `.spv`, SPIR-V text or GLSL source exists in `<REPO>`, `<SRC>/ufc6/lab`, or `%TEMP%` dumps**; no
  crowd shader replacement is present in `shaders/` (45 unrelated pairs). Extraction requires the user's game CAS
  files or `KYTY_DEBUG_DUMP_SPIRV=<hash>` on a later real run; see §8.3 for exact metadata/commands.

## 8. 2026-12-24 update: `AttendanceLevel` REA, opt-in hook, shader audit, validation

### 8.1 Exact REA findings (`%TEMP%/eboot-flat.bin`, RVA = flat offset, 01.004)

- **Schema / struct.** Type registration code at `0x4ba3e00..0x4ba44d5` builds the schema for
  `CrowdCullDynamicState` (type name at `0x914b208`, schema name `CrowdCullDynamicState[]` at `0x946966c`;
  descriptors written at `0xb2c2020..0xb2c2228`). The UTF-8 field-name/offset/code-address evidence:
  - `AttendanceLevel` name at `0x942e2cc`; `lea` at `0x4ba445c`; field-descriptor word offset `0x44` at
    `0x4ba4475`; next field `FieldFlagChanged0` word offset `0x48` at `0x4ba44a5`. Other schema fields found
    nearby: `CrowdCount` word `0x40` at `0x4ba4241`, `UseCullIdCheck` `0x4a`, `UseDifferentLrvPerAgentPartMask`
    `0x4b`, `UseDifferentLrvPartMask` `0x4c`, `CullIdHandle` `0x50`, `AgentIdxToHide` `0x20`,
    `AgentRangesToHide` `0x08`; `PartMaskOverrides`/`LrvPartMaskOverrides` and `HideAroundCamera*` fields.
  - Schema descriptor stores happen at `0xb2c21c0..0xb2c21f8` (name pointer, hash/id `0x2cc99979`, offset `0x44`,
    type pointer `0xb105f18`), followed by `CrowdCullDynamicState[]` at `0x4ba44ae`/`0xb2c2220`.
  - `0x4a0a0b0` (Crowd state init) allocates `0x58` bytes at `0x4a0a8fd` (`rax`), zeroes `+0x00..+0x3f`, and at
    `0x4a0a93c..0x4a0a95d` sets: `[rax+0x40] = scene+0x6c byte`; `[rax+0x44] = scene+0x54 float`
    (**`AttendanceLevel`**, store at `0x4a0a946`: `c5 fa 11 40 44` = `vmovss [rax+0x44],xmm0`); `[rax+0x48]=1.0`
    (`0x95d56b4`); `[rax+0x4c]=1.0` (`0x95d56b8`); `[rax+0x50]=0`; then stores pointer to `state+0xcf0`.
    Exact surrounding bytes at `0x4a0a938`: `c5 fa 10 11 48 8d 0d 71 ad bc 04 88 50 40 c5 fa 11 40 44`.
- **Consumers.** `0x4a22650` is the crowd culler/visibility/range builder. It receives a cull-context pointer in
  `rdi`; `[rdi+0xe0]` is the `CrowdCullDynamicState*` (the same `state+0xcf0` pointer copied in `0x4a159f0`:
  load `[r14+0xcf0]` at `0x4a15f5f`, store to `[rbp-0x1940]` at `0x4a15f66`, context passed at
  `0x4a161b9..0x4a161ce`). It loads `AttendanceLevel` with `vmovss xmm1,[r9+0x44]` at **`0x4a22752`**,
  **`0x4a228e8`**, **`0x4a22a51`**, **`0x4a22a88`**; multiplies per-agent culling bounds / per-agent scale and
  the `[rdi+0x1c8]` factor (`0x4a227d6`, `0x4a22aba`). It writes 8-byte cull output entries (word agent index,
  byte flags/LOD low nibble, float weight) at `0x4a229a8`, `0x4a23040..0x4a2305a`; `r12d` LOD index comes from
  comparing the distance metric against thresholds at `[rdi+0xf8 + ...]` (`0x4a22bbe..0x4a22c03`).
- **Call graph / other fields.** `0x4a22650` callers: `0x4a17f79`, `0x4a181a9` (inside `0x4a17d00`, the
  context's cull pass, called by `0x4a159f0` at `0x4a161ce`), `0x4a21370` (`crowdCullJob`) at `0x4a215dc`, and
  `0x4a2df53`/`0x4a2e0d1`. Other `0x4a15...` context fields: `scene+0x40` float (max with 0) copied to
  `context+0x118` at `0x4a16013..0x4a1601c`; `scene+0x44` copied to `context+0x1c8` when per-view flag
  `[r13+0x221]==1` (else 1.0 at `0x4a161a2..0x4a161b1`); `scene+0x28`/`scene+0x6e` and `[state+0xcc8]` feed
  other context fields (`0x4a16000..0x4a16040`). `state+0xcf0` is also read by `0x4a0afb6` (cleanup of arrays),
  `0x4a10b29`/`0x4a110bf`/`0x4a1124a`/`0x4a11405`/`0x4a1160a` (fill hidden-agent/hide arrays); `state+0xc58`
  is a separate `CrowdDataStoreDynamicState*` (`AgentCount` at `+0x10`, schema around `0x4ba5186`) used as a count limit
  in the packer path `0x4a1dd90`, not touched by this patch.
- **Related properties/schemas not yet wired:** `state+0xb60` holds a 16-byte `attendanceLevel` property handle
  created by `0x39027a0` (`0x4a0a746..0x4a0a75f`; name string `0x94106f9`, hashing helper `0x38f4ee0`), but no
  direct read of `[state+0xb60]` appears in the mapped crowd code (only bulk copies elsewhere). Related
  string/hash config found: `RENDER_SETCROWDATTENDANCE` `0x916f551`, `CROWD_ATTENDANCE_PERCENTAGE`
  `0x916a6d3`/`0x946c775` (`= 3627667767` at `0x9bd9290`), `CROWD_SMALL_ATTENDANCE_PERCENT_MAX` `0x921c7a7`
  (`= 1913821983` at `0x9bd92a0`), `VENUE_ATTENDANCE_PCT` `0x943465a`, `VANUE_ATTENDANCE` `0x9434e3d`
  (`SetVenueAttendance` refs at `0x5f28197`/`0x5f281c7`, `VANUE_ATTENDANCE` at `0x5f28241`/`0x5f28293`), and
  `Crowd_Attendance_Percentage` `0x946d430` (refs `0x561d711`, `0x60b63c7`). These are script/venue/stat paths;
  how they reach `scene+0x54` is still unmapped.

### 8.2 Implemented opt-in built-in hook (`<SRC>/src/loader/gamePatch.cpp`)

- Added `ApplyCrowdScale(const Program* program)` in the anonymous namespace and called it from
  `ApplyBuiltIn` after `ApplyFrameGenPaceCap` (before the ASTRO early return). Only title `PPSA23566` is touched.
- Hook site: `base + 0x4a0a946` (the 5-byte `vmovss [rax+0x44],xmm0` store). It verifies the exact 19 bytes at
  `0x4a0a938` (otherwise logs `... skipped ... game left unchanged` and returns). It allocates one runtime page
  (`0x4000`, `ExecuteReadWrite`) after the program mapping (tries up to 64 pages), writes an Xbyak stub:
  `vmovss xmm1, [rip+factor]`; `vmulss xmm0, xmm0, xmm1`; `vmovss [rax+0x44], xmm0`;
  `jmp base+0x4a0a94b`; followed by the float factor data. It writes a 5-byte `jmp rel32` at `0x4a0a946`, flushes
  instruction cache, and logs `Built-in patch: crowd attendance scale <f> applied (...)`. If allocation, Xbyak
  codegen, or rel32 reach fails, it frees the page (where applicable) and logs the specific `off`/`skipped` line.
- Register safety: at the hook, `rax` = `CrowdCullDynamicState*`, `xmm0` = `scene+0x54` (`AttendanceLevel`),
  `xmm1` is dead (reloaded at `0x4a0a94b`), `xmm2` is left untouched; the stub does not touch `rcx`/`rdx` or
  flags and uses no stack/locks/calls. One execution per Crowd state init; nothing per frame; no code in the
  hot path is lengthened or replaced except the one store.
- Env parsing: `KYTY_CROWD_SCALE` accepts `0.25..1.00` or percent `25..100` (e.g. `75` -> 0.75); `KYTY_CROWD_PERF=1`
  (also `on`/`true`) selects default 0.75. `<=0`/`off`/invalid logs and skips; `>1` becomes 1.0 (no-op log);
  `<0.25` clamps to 0.25; factor `>=0.999` logs no-op and does not patch. Default is **OFF** (logs
  `... off (set KYTY_CROWD_SCALE=0.75 or KYTY_CROWD_PERF=1 to enable)`).
- Why this choice: it scales the actual `AttendanceLevel` field consumed by the crowd culler, keeps the crowd
  draw/mesh/animation path and the central visible crowd, and has a strict byte-check fallback on unknown versions.
  It does **not** alter `State+0xe18`, draw-branch guards, packer, animation thunk, shaders, or profiles.
- Build: `powershell -NoProfile -ExecutionPolicy Bypass -File "<repo>/source/build.ps1" -Source "<source-clone>" -Build "C:/tmp/ulp_crowd_build" -Target kyty_emulator` -> **EXIT=0**; binary
  `C:/tmp/ulp_crowd_build/kyty_emulator.exe` (35,958,272 bytes). No game launch, install into payload, commit or
  push was done.
- Risks/limits: runtime proof pending; `AttendanceLevel` scales culling bounds/visibility, so too low a factor
  may pop edge/occluded agents or reduce visible density at the edges (use C5-09/C5/C5-05 arms). If `scene+0x54`
  is not 1.0 in a fight, the factor scales whatever value it has. It only affects the `0x4a0a0b0` init path and
  only exact 01.004 bytes; any other app version falls back safely.

### 8.3 Crowd shader audit (no shader file changed)

`shader_map.json` metadata for the three crowd PS pipelines (all `stage=2`, `wave_size=64`):

| Shader hash | code size | user_data_base/count | push_data_start | code digest | game CAS source (user's game data, not repo) |
|---|---:|---|---:|---|---|
| `0aabe032a553d822` | 272 B | 0/0 | 0 | `e938401ef6765496b1329fee5db7a739` | `Data/Ps5/superbundlelayout/ufc_installpackage_00/cas_03.cas` @ `268111333` |
| `4786e2d10ef57d41` | 1792 B | 0/10 | 0 | `77055c9bbfedaf9f075291ed90a69cd4` | `.../ufc_installpackage_02/cas_15.cas` @ `433458186` |
| `806d8cdf773f84a7` | 1744 B | 0/10 | 0 | `95efd044d99de6a3857d2ddfb97f86c1` | `.../ufc_installpackage_02/cas_15.cas` @ `437854314` |

- No original `.spv`, SPIR-V assembly, or GLSL for these hashes was found in `<REPO>`, `<SRC>/ufc6/lab`, or
  `%TEMP%` (`find`/grep only found mentions in `HANDOFF.md`; `shaders/` has 45 unrelated `.spv`/`.meta` pairs;
  `ufc6/lab/study5` has 7 unrelated optimized sources). The `shader_map.json` blobs only give CAS paths/offsets,
  not shader bytes; the user's game CAS files are required.
- Extraction path (for a later real run, not performed here): source supports
  `KYTY_DEBUG_DUMP_SPIRV=<hash>[,<hash>...]` (`<SRC>/src/graphics/shader/recompiler/ShaderRecompiler.cpp:696-707`,
  `938-940`, `1198-1200`) and writes `spv_<hash>.spv` plus `rdna_<hash>.txt` (decoded RDNA2) to the working
  directory. Run with `KYTY_DEBUG_DUMP_SPIRV=0aabe032a553d822,4786e2d10ef57d41,806d8cdf773f84a7` in a crowd-ON
  fight; then build replacements under `KYTY_SHADER_REPLACE` (exact key `<hash>_<xxh3>.spv` or interface key
  `<hash>_iface_<iface>.spv`, `<...>.meta`; see `ShaderRecompiler.cpp:702-708,776-860`). No crowd-specific SPIR-V
  optimization was implemented because neither the original code nor a valid replacement could be produced
  without the game CAS/dump, and the emulator's default BDA promotion already targets crowd VS
  `52b4cf2e`/`2ecbace3`/`7ea71c7b` (`ResourceTracking.cpp:2807-2810,2883-2889`, `HANDOFF.md:182`).

### 8.4 Validation steps for the next agent (real run, outside repo scratch)

1. Install/copy the rebuilt emulator from `C:/tmp/ulp_crowd_build/kyty_emulator.exe` into a scratch run directory
   (do not overwrite the shipped payload or edit launcher/MVFG files for this validation).
2. Confirm the log contains the `crowd attendance scale off ...` line with no env; run C0 baseline (crowd ON,
   shipped visual JSON, current defaults) and C5 with `KYTY_CROWD_PERF=1` on the same route/replay, warm
   `_PipelineCache`, interleaved A/B/A/B. Repeat with `KYTY_CROWD_SCALE=0.9` and `0.5` only if C5 passes visual
   checks. Run `KYTY_CROWD_SCALE=0` and `KYTY_CROWD_SCALE=abc` to verify skip/off logs and unchanged behavior.
3. Read the expected log lines from §5.1; verify `Built-in patch: crowd attendance scale 0.750 applied (...)` in
   every enabled run, no `Game cheat mismatch`, and no `Error`/`Fatal`/slow-wait/freeze. A changed version/bytes
   must log `skipped ... game left unchanged` and remain playable.
4. Visual checklist: arena crowd rows/ring-side/entrances still populated and posed (no frozen crowd, no
   missing center/ring-side people, no black/garbled agents); inspect screen edges, occlusion boundaries,
   camera cuts, intro cinematic, replays, tutorial and ground-and-pound for popping/holes. Compare screenshots
   against C0 at the same camera/frame; reject if edge popping is visible at 0.75 (fall back to 0.9 or keep OFF).
5. Performance: record real fps/MVFG shown-vs-real, p50/p95/p99, `gpu-busy`, `gpu-gap`, `submit`,
   `queue-lock-wait`, `draws/f`, `dispatches/f`, `fault-site 0x904a1e1fe` count/ms, upload MiB/f, plus crowd
   draw hashes (`0aabe032`/`4786e2d1`/`806d8cdf`). Pass only if A/B/A/B shows improvement outside drift (same
   thresholds as §6) with both pairs same direction and no visual regression; otherwise keep default OFF and use
   §8.5/§8.3 targets.
6. Cleanup: scratch env only; remove scratch dirs; do not re-enable `No crowd` in shipped JSONs.

### 8.5 Remaining research targets (highest value first)

- **Crowd LOD schema controls.** In the same schema region `0x4ba5460..0x4ba556b` (type name nearby
  `CrowdLodDynamicState` at `0x4ba5906`, `CrowdLodStaticState[]` at `0x4ba556b`), fields exist:
  `CrowdHandle` (`0x4ba5460`, descriptor offset `0xa`), `MinimumLod` (`0x4ba546e`, offset `0`),
  `GlobalLodScale` (`0x4ba54ca`, offset `4`), `ClampMaxLod` (`0x4ba550f`, offset `9`), `FieldFlagChanged0`
  (`0x4ba553b`, offset `8`). Also `LodGroups`/`PlanarShadowLodGroups`/`LodScale`/`MinimumLod` in the schema at
  `0x4b078c4..0x4b07949` (`LodGroups` offset `0xa0`, `PlanarShadowLodGroups` offset `0x90`). Map their live
  component/dynamic-state pointer (likely ECS state used by `0x4a22650`'s LOD selection or mesh draw grouping)
  and consider an opt-in LOD bias/clamp hook that keeps agent count but lowers crowd mesh detail—potentially
  better visual-quality trade than culling bounds.
- **Crowd PS spill/normal path / exact shader optimization.** Use §8.3 dump command to extract original crowd
  PS/VS, then optimize `0aabe032` (tiny 272 B motion-vector PS), `4786e2d1`/`806d8cdf` (1.7-1.8 KB G-buffer PS)
  and validate with a bit-exact harness/visual A/B. Also re-verify `KYTY_PROMOTE_GLOBAL_LOADS=0` arm on the current
  build.
- **`scene+0x54` source / venue attendance.** Trace writers of the scene struct (`state+0xc40` set in
  `0x4a1ed80`, `0x4a1ee60` etc.) and connect `RENDER_SETCROWDATTENDANCE` / `VENUE_ATTENDANCE_PCT` /
  `Crowd_Attendance_Percentage` / `VANUE_ATTENDANCE` to the field; an arena/data-driven attendance value may be
  a cleaner setter than the cull-state hook and may also affect crowd spawn count.
- **`scene+0x44`/`context+0x1c8` and `scene+0x40`/`context+0x118`.** These are additional cull-bound and LOD
  metric scalars already copied in `0x4a159f0`; a separate opt-in hook there could provide a LOD bias without
  touching `AttendanceLevel`. Verify ranges and visual behavior before adding.
- **`state+0xb60 attendanceLevel` property handle.** Find the generic property consumer (hash helper
  `0x38f4ee0`, handle lookup `0x39027a0`, property blocks like `0x2d7cd10`/`0x21d3a60` seen in `0x4a195e0`) to
  see whether the property system exposes an independent density/setter path.

