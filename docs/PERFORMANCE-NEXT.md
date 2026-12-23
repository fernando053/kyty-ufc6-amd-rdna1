# Performance next steps — remaining limits on RX 5700 XT / amdvlk 26.12.1

Scope: engineering investigation only. No builds or game runs were done for this document; it maps
the measured limits below to the current emulator source and gives ordered, reversible experiments.

Measured baseline (from `docs/ROADMAP.md`, `docs/KNOWN_ISSUES.md`, `README.md`):

- menus: 60 fps
- intro cinematic: ~43–57 fps, GPU busy ~12 ms/frame + **gpu-gap/CPU ~5.7 ms/frame**
- tutorial/fight at 0.7 render scale (1344x756 + FSR 3.1.6): ~43–52 fps; top GPU zones are
  compute `0df40019` ~3.2 ms (likely SSS/light merge job `0x3CC11B0`) and `5429ea1e` ~1.9 ms
  (hair shading; skipping it produces white hair). Crowd job `0x4A1E4B0` is the draw-batch target;
  a root-join bypass at `0x4A20450` did nothing and `ret` at either entry crashed.

Conventions used below:

- `REPO` = `<release-repo>`
- `SRC` = `<local-KytyPS5-source>`
  (patched tree at `e6f7b413995362b7dace9700a588ff83a7cd2ee8` at analysis time; current
  `source/README.md` tree is `afe6e52`; this analysis used the earlier `dbe90d0` snapshot matching
  the delta described in `source/README.md`).
  All `src/...` paths below are relative to `SRC`; paths such as `jogar.ps1` are relative to `REPO`.
- Shader hashes are printed as full 64-bit keys in the logs; the short labels used in the issue
  summaries are prefixes:
  - `0df40019` = `0df40019f205c72d`
  - `5429ea1e` = `5429ea1e35018eb5`

## 0. Read the configuration and logs before changing anything

### 0.1 The `portability:` line is required reading

`jogar.ps1` sets `KYTY_PORTABILITY_TIER=default` (line 55), and `SRC/src/graphics/host_gpu/portability.cpp:314-340`
treats `NvidiaOnly` switches as disallowed on AMD unless the tier is `safe` (only switches whose
`SwitchSpec.safe_tier` is true) or `aggressive`, or `KYTY_PORTABILITY_FORCE=1` is set
(`:337-339`, with `Allow()` at `:375-380`). On a non-NVIDIA adapter in the default tier:

- `KYTY_COMPUTE_CHAIN` (checked in `SRC/src/graphics/host_gpu/renderer/debug.cpp:668-676`) is **off**
- `KYTY_CHAIN_DEPS` (`.../renderer/context.cpp:125-132`) is **off**
- `KYTY_CHAIN_IMAGE_SKIP` (`.../renderer/image/image.cpp:548-557`) is **off**
- `KYTY_INDIRECT_IN_CHAIN` (`.../renderer/renderCompute.cpp:1611-1620`) is **off**
- `KYTY_THREADCOUNT_MERGE` (`.../renderer/renderCompute.cpp:1687-1697`) is **off**
- `KYTY_LATER_ACCESS` (`SRC/src/graphics/host_gpu/vulkanCommon.cpp:20-26`) is **off**

Note that `jogar.ps1` puts `KYTY_COMPUTE_CHAIN`, `KYTY_INDIRECT_IN_CHAIN`, `KYTY_LATER_ACCESS`,
`KYTY_THREADCOUNT_MERGE`, etc. in its environment list (lines 70-88), but the portability gate
still disables them on AMD. Barrier-narrowing variables are explicitly set to `0` by `jogar.ps1:90`,
so `KYTY_PORTABILITY_FORCE=1` does not silently turn those back on; it mainly activates the six
compute/chain switches above (plus `STAGING_DEVICE` if the env value is `1`).

Every run prints one line from `SRC/src/graphics/host_gpu/portability.cpp:362-372`:

```text
portability: vendor=AMD(0x1002) ... tier=<...> force=<0|1> gated=[CHAIN_DEPS,COMPUTE_CHAIN,...]
```

Read it from `_Logs/jogar_*.log` before comparing numbers. If the actual log does not show the
expected `gated=[...]` list, the run is not using the configuration assumed by this document.

### 0.2 Baseline diagnostic run

Use one fresh PowerShell window per configuration (jogar.ps1 inherits previously set environment
variables). `jogar.ps1` already passes `--drain-stats 10` (line 106); zone timestamps require
`--drain-stats`, so do not remove it.

```powershell
cd <release-repo>
$env:KYTY_GPU_ZONES        = '1'      # full per-shader zones + 'fz' lines
$env:KYTY_FRAME_LOG        = '1'      # 'fl' (Thread_Gpu), 'fg' (GPU), 'fp' (present) lines
$env:KYTY_DEBUG_GPU_TIMELINE = '5:25' # (start s):(duration s) "tl" lines, needs --drain-stats
$env:KYTY_DEBUG_STREAM_STATS = '1'    # drains/s, direct/s of deferred command recording
$env:KYTY_DEBUG_CP_SPLIT_STATS = '1'  # per-frame Thread_Gpu draw/dispatch/other ticks
$env:KYTY_DEBUG_LATENCY    = '1'      # per-frame stage timestamps, p50/p95
$env:KYTY_DEBUG_BARRIER_SOURCES = '1' # barriers by source and stage masks
powershell -NoProfile -File .\jogar.ps1 -Quality 0.7
```

For long runs or lower overhead, use sampled zones instead of full zones:
`KYTY_GPU_ZONES_SAMPLE=30` (one sampled frame per 30; prints its own measured overhead as
`gpu-zone-sample: ... overhead=...`; implemented at
`SRC/src/graphics/host_gpu/renderer/commandScheduler.cpp:873-951,985-996`). Do not combine
`KYTY_GPU_ZONES` and `KYTY_PIPELINE_COST_MAP` in the same run: they install different zone markers
(`.../commandScheduler.cpp:1330-1366`).

What to read:

- `drain-stats:` header (`SRC/src/graphics/host_gpu/renderer/drainStats.cpp:602-616`):
  `frames=... (fps) presents=...` plus per-frame `full-drain`, `tick-wait`, `priority-wait`,
  `blocked-poll`, `submit`, `queue-lock-wait`, `gpu-busy`, `gpu-gap`.
- Rows after the header: time rows sorted by total ms, broken down by reason and PM4 op; then
  `gpu-zones` totals and up to 24 `gpu-zone` rows with `key`, `ms/frame`, `n/frame`, `avg=us`;
  draws also show `area=Mpx` and `us/Mpx` (`.../drainStats.cpp:242-292`).
- `fl` lines (`.../drainStats.cpp:1002-1015`): frame, end time, length us,
  **Thread_Gpu cycles used / cycles passed**, draws, dispatches, upload-join us, full-drain us,
  tick-wait us, priority-wait us, blocked-poll us, gpu-thread-idle us, shader compile us,
  pipeline-create us, lookahead us, other-thread waits, drain count, faults, upload KiB,
  shaders, pipelines. `fg` is the frame's GPU busy/span (`:1024-1040`); `fp` is present time.
- `tl` lines (`.../drainStats.h:286-305`): `tl wait` blocking waits, `tl cb` handover and GPU
  timestamps, `tl frame`, `tl idle`, and (with `KYTY_DEBUG_QUEUE_SYNC=1`) `tl qs` per guest queue.
- `command-stream:` lines every 5 s (`.../commandHooks.cpp:1786-1808`): `drains/s` and `direct/s`.
- `gpu-zone` keys are shader hashes for `game-draw`, `game-dispatch`, `game-dispatch-async`; other
  keys are noted in `src/graphics/host_gpu/renderer/drainStats.h:74-91`.

Two measurement caveats matter when reading `gpu-gap` (`.../commandScheduler.cpp:1024-1080`):

1. A gap is attributed to the packet/reason that submitted the *later* command buffer
   (`m_timeline_cause`, saved at `SubmitOpen`, `:1057-1064`); it is a correlation key, not proof
   that the packet itself caused the delay.
2. Presentation has its own `present_scheduler` on the same graphics queue
   (`SRC/src/graphics/presentation/window/swapchain.cpp:804,844,1985-1991`). Its GPU work is not
   part of the render scheduler's `gpu-busy`, and can appear inside the render scheduler's
   `gpu-gap`. Use `tl cb` / a short Nsight trace / `KYTY_PRESENT_WHEN_READY` A/B to separate real
   GPU idle from presentation work.

Also read `shader-replace:` lines (`SRC/src/graphics/shader/recompiler/ShaderRecompiler.cpp:776-861`):
`... (exact|iface) -> file ...` means a replacement ran; `kept: no valid replacement ...` or
`skipped (...)` means the shipped `.spv` did **not** run and the translation is what you measured.

## 1. First experiment (fight): unlock and bisect the AMD-gated compute chain

**Why first:** the current `jogar.ps1` default tier gates all six compute-chain/barrier switches,
which directly affects the two hottest compute zones and the fight CPU handoff:

- With `ComputeChainEnabled()` false, compute dispatches do not chain; each dispatch closes with
  the unchained access barrier (`.../renderCompute.cpp:3569-3577`, `DispatchDirect` equivalent at
  `:3113-3123`).
- With `IndirectInChainOn()` false, the indirect-argument barrier is emitted on every chained
  indirect dispatch (`.../renderCompute.cpp:3502-3551`). The source comment at `:1604-1609`
  explicitly calls out `5429ea1e` running 14 indirect dispatches in a row, each costing ~100 us
  of latency because of this barrier.
- With `ThreadCountMergeOn()` false, `thread_count_merged` is false in `DispatchIndirect`
  (`:3331`), so `KYTY_THREADCOUNT_BATCH` cannot defer and each thread-count dispatch retains its
  own conversion pre/post barriers (`.../dispatchThreadGroups.cpp:152-240`).
- With `LaterAccessEnabled()` false, barrier masks stay conservative rather than excluding
  read-only consumers.

**Quick whole-set A/B (no rebuild):** in a fresh PowerShell, set `KYTY_PORTABILITY_FORCE=1`
(jogar.ps1 does not overwrite it; the `gated=[...]` list on the `portability:` line should clear
apart from `STAGING_DEVICE` if ReBAR is unavailable). Then add the un-gated thread-count barrier
switches one at a time:

```powershell
$env:KYTY_GPU_ZONES_SAMPLE = '30'       # low-overhead per-shader ms/frame
$env:KYTY_DEBUG_BARRIER_SOURCES = '1'   # barrier sources in the periodic drain-stats report
$env:KYTY_PORTABILITY_FORCE = '1'
# Test B: add just one of these per fresh run
#   $env:KYTY_THREADCOUNT_BARRIER_COALESCE = '1'  # .../renderCompute.cpp:1736-1750
#   $env:KYTY_TC_IN_CHAIN = '1'                   # .../renderCompute.cpp:1623-1631, :3386-3406
#   $env:KYTY_TC_BARRIER_NARROW = '1'             # .../dispatchThreadGroups.cpp:33-52
powershell -NoProfile -File .\jogar.ps1 -Quality 0.7
```

`KYTY_PORTABILITY_FORCE=1` also bypasses the ReBAR capability check for `KYTY_STAGING_DEVICE`
because jogar.ps1 sets that variable to `1`. If you prefer not to bypass capability checks, launch
`kyty_emulator.exe` directly (copy the argument list from `jogar.ps1 -DryRun`) with
`KYTY_PORTABILITY_TIER=aggressive` and `KYTY_STAGING_DEVICE=0`; do not use jogar.ps1 for that
variant because line 55 overwrites the tier to `default`.

**Metrics / decision:**

- `gpu-zone game-dispatch key=0df40019f205c72d` and `key=5429ea1e35018eb5` ms/frame.
- `gpu-zone mesh-args key=00000000000007d1` (thread-count conversion pass; marked at
  `.../renderCompute.cpp:3382-3385`).
- `threadcount-batch:` and `threadcount-batch-shader:` lines (every 50k indirect dispatches,
  `.../renderCompute.cpp:1792-1819`), `tc-in-chain: skipped/emitted`, and
  `tc-barrier-narrow: before_merged/...` (`.../dispatchThreadGroups.cpp:54-79`).
- `barrier-sources` summary and `gpu-busy`/`gpu-gap`, fps and p95 from the `drain-stats:` header
  and `frame-times` line.
- Visual check first: run one short tutorial segment, then a fight. Compute chaining/barrier
  weakening is exactly the class of change that historically produced flicker or stale textures
  on AMD. Revert immediately on artifacts, GPU hang or device loss.

**Expected signal:** if the gate is the main issue, `0df40019`/`5429ea1e` per-frame times and the
`mesh-args` zone drop, and/or `gpu-gap` shrinks. If `gpu-busy` drops but `gpu-gap` rises, the
frame is now CPU-bound; continue with experiments 2 and 5.

## 2. Intro and fight handoff: attribute the 5.7 ms `gpu-gap`, then remove the stall

**Hypotheses to separate with the §0.2 run:**

1. **Thread_Gpu is recording-bound** (CPU cost of guest command processing and Vulkan recording).
   Signal: `fl` cycles used ≈ cycles passed, `tl cpx` TSC ticks concentrated in draw/dispatch or
   between handlers, `gpu-thread-idle` low. Go to experiment 5 (and note per-draw CPU cost in
   `SRC/src/graphics/guest_gpu/command_processor/pm4Handlers.cpp:1689-1815` and
   `SRC/src/graphics/host_gpu/renderer/renderDraw.cpp:7044-7216`).
2. **Deferred recording / submit handoff.** `m_async_submit` is on by default and creates a
   `CommandStream` when `CommandRecordingDeferred()` is true
   (`.../commandScheduler.cpp:1312-1319`, `SRC/src/graphics/host_gpu/renderer/commandHooks.cpp:1656-1664`).
   Some paths force the producer (Thread_Gpu) to wait until the stream consumer catches up:
   `DrainGpuThreadCommands()` → `BeforeDirect()` → `CommandStream::Impl::Drain()`
   (`.../commandHooks.cpp:556-560,574-590,1715-1717`). The FSR path calls it on every upscaled
   frame at `SRC/src/graphics/host_gpu/renderer/renderPssr.cpp:996` (and during FSR context
   create/release at `:930`; DLSS/NGX equivalents at `:490,692,766`). The drain spins with
   `_mm_pause` until the consumer has executed all prior recorded commands. Signal: `drains/s`
   is comparable to fps and the `tl`/`fl` timeline shows Thread_Gpu parked around FSR/upscale.
   A/B `KYTY_RECORD_THREAD=0` (no stream, direct recording; `.../commandHooks.cpp:1663-1664`,
   scheduler falls back to the submit-job queue at `.../commandScheduler.cpp:1211-1227`) to see
   whether deferred recording is helping or hurting this scene.
3. **Submission pacing / GPU starvation.** `KYTY_SUBMIT_MIN_INTERVAL_US=1000` is set by
   `jogar.ps1:65`; a completed guest submission is deferred into the open buffer until the
   interval elapses (`.../graphicsRun.cpp:2040-2059,2077-2098`). Test `KYTY_GPU_IDLE_KICK=1`
   (`.../graphicsRun.cpp:2061-2090`), which prevents deferral when the GPU is already idle, and
   test interval `0` or `3000` in separate runs. For the interval tests, jogar.ps1 overwrites
   `KYTY_SUBMIT_MIN_INTERVAL_US` to `1000` at line 65, so launch `kyty_emulator.exe` directly with
   the same argument list (from `jogar.ps1 -DryRun`) or use a scratch copy of the script; do not
   assume an outer environment value survives jogar.ps1. If `gpu-gap` shrinks with the kick, the
   gap is submission starvation rather than GPU work.
4. **Present path contention.** `Swapchain::Present` holds `graphics.queue_mutex` across
   `vkQueuePresentKHR` (`SRC/src/graphics/presentation/window/swapchain.cpp:1792-1797`), while
   `CommandScheduler::QueueSubmit` needs the same mutex (`.../commandScheduler.cpp:1282-1296`).
   On this setup `Mailbox` is remapped to `Fifo` for AMD proprietary drivers
   (`.../swapchain.cpp:965-981`), and the present thread polls/runs at 120 Hz when present-when-ready
   is on (`SRC/src/graphics/presentation/videoOut.cpp:893-975`). Signal: `queue-lock-wait` rows in
   `drain-stats` and `tl wait`. Test `KYTY_PRESENT_WHEN_READY=0` in a fresh run; also inspect the
   `present mode:` startup line. (An `--present-mode Immediate` run is diagnostic only; it can tear.)
   Note `--gpu-frames-ahead 1` in `jogar.ps1:104` is parsed to `config.gpu_frames_ahead`
   (`SRC/src/main.cpp:817-823`) but `GetGpuFramesAhead()` has no callers in the tree, so that flag
   currently does nothing. The active frame-ahead throttle is `KYTY_MAX_FRAMES_AHEAD`
   (`.../videoOut.cpp:1030-1046`, `:2033-2041,2044-2068`), default off.
5. **FSR upscaler work/barriers.** The FSR dispatch is recorded straight into the VkCommandBuffer
   by AMD's runtime, which is why `:996` must drain the stream. By default, the non-merge path
   records 4–5 image `Transit` calls plus `UpscalerPreBarrier`; it does **not** mark a GPU zone,
   so FSR time is hidden in the preceding zone or `unmarked`. `KYTY_UPSCALER_BARRIER_MERGE=1`
   (`.../renderPssr.cpp:101-116`) batches the pre-upscaler barriers, omits the post barrier in
   favor of exact consumer-side barriers, and (only in this path) marks `Zone::Blit`
   (`.../renderPssr.cpp:941-961`). A/B it in a fresh run; `gpu-zone ... blit` then gives a visible
   FSR/upscale figure. `KYTY_UPSCALER_BARRIER_NARROW=1` is also portability-gated
   (`.../renderPssr.cpp:89-99`), and `jogar.ps1:90` sets it to `0`; only combine it with a
   deliberate tier change and a visual check.

**Concrete code change if the FSR drain is confirmed hot:** at `renderPssr.cpp:996`, record the
FSR dispatch through the consumer thread instead of draining the producer every frame. The stream
already has `ReserveRecordedCall` / `CommitRecordedCall` (`.../commandHooks.cpp:1719-1740`), which
appends a payload call executed by the submit-thread consumer in stream order. The payload must
copy the `Fsr::Frame`/`Fsr::Inputs` values (currently references to locals at
`renderPssr.cpp:895-901`) and call `Fsr::Dispatch` on the consumer command buffer. Keep the
context-create/release drains (`:930`) unless you also make context changes stream-ordered. Measure
`drains/s` and `gpu-gap` before/after; verify no visual or ordering regression, since the external
runtime bypasses the recording hooks.

**Decision gate:** the intro target is ≤16.7 ms/frame. If the diagnostic shows Thread_Gpu
recording-bound instead of drain-bound, do not spend time on the FSR drain; use experiment 5's
draw/CPU metrics and the `KYTY_REFRESH_FAST`/`KYTY_SPEC_CARRY` family only after checking what the
timeline says. Remember the intro may not issue an upscaler request at all; check the log for
`FSR:` / `FSR inputs:` lines during the intro before attributing the gap to FSR.

## 3. `0df40019` — SSS/light-merge compute (3.2 ms)

**First check whether the shipped optimized shader actually ran.** The release payload contains
`REPO/shaders/0df40019f205c72d_iface_c7669257422fe537.spv` with a sidecar meta requiring subgroup
64 (`REPO/shaders/0df40019f205c72d_iface_c7669257422fe537.meta`). It is loaded through
`ApplyShaderReplacement` only if the interface fingerprint matches and `ReplacementCompatible`
accepts the subgroup requirement (`SRC/src/graphics/shader/recompiler/ShaderRecompiler.cpp:702-861`).
Check the log:

```powershell
Select-String -Path .\_Logs\jogar_*.log -Pattern 'shader-replace: 0df40019|subgroup=|0df40019f205c72d'
```

- `shader-replace: 0df40019f205c72d ... (iface) -> ...` = the rewrite ran; 3.2 ms is the cost of
  the already-rewritten shader.
- `kept: no valid replacement ...` or `skipped (... requires fixed subgroup 64 ...)` = the
  translation ran instead. Check the `subgroup=`/`ctrl=` fields on the `portability:` line and the
  `skipped` reason. Try `KYTY_REPLACE_PORTABLE_V2=1` only if the log shows an exact/iface schema
  mismatch (it changes the interface fingerprint schema at `ShaderRecompiler.cpp:709-719,722-773`);
  do not assume a rename is enough. For a non-destructive test, point `KYTY_SHADER_REPLACE` at a
  scratch directory (jogar.ps1:41 overwrites it to `shaders`, so launch the exe directly).

**If the rewrite ran, attack work size and the guest constants:**

- Confirm what it is bound to and how many groups it launches with
  `KYTY_DEBUG_DISPATCH_INPUTS=0df40019f205c72d` (disable other diagnostic variables; this prints
  `dispatch-inputs:` lines and can read back GPU-written buffers, so use a short diagnostic run,
  not a frame-rate measurement). Implementation:
  `SRC/src/graphics/host_gpu/renderer/renderCompute.cpp:991-1138`; avoid `_ALL=1`, which the
  source notes costs huge time (`:1047-1050`). `KYTY_DEBUG_DISPATCH_BUFFERS=0df40019f205c72d`
  prints the bound buffer ranges and whether they are VRAM/system/stream
  (`.../renderCompute.cpp:3041-3070`).
- Dump/compare the actual dispatch target size and group counts: if the target is still at output
  resolution 1920x1080 while the game renders at 1344x756, or if an SSS light-merge job at RVA
  `0x3CC11B0` uses a separate fixed-resolution target, that is a direct 1.8x–2x pixel-count win
  without touching color math. Use REA/Ghidra on `eboot.bin` (01.004.000) at `0x3CC11B0` to find
  the resolution and sample-count constants and test one constant at a time via a copied
  `--game-patch` JSON (same mechanism as the visual patch in `jogar.ps1:38,108`). Verify skin
  colour against baseline screenshots; the known pale-skin failure mode means quality/weighting
  constants are coupled to sample count or target format, so change one constant at a time.
- If the shader math itself is the limit, use the existing replacement workflow: source candidates
  are in the source clone (`SRC/ufc6/lab/study5/0df40019f205c72d.comp`,
  `SRC/ufc6/lab/study17/0df40019f205c72d_v2.comp`; the lab notes describe it as a tiled
  shadowed-light resolve; `study5/NOTES.md`). Build/verify offline with
  `kyty_emulator.exe --shader-bench _PipelineCache\PPSA23566.shaders --hash 0df40019f205c72d --time --validate`
  (`SRC/src/graphics/host_gpu/renderer/pipeline/shaderBench.cpp:79-85`), and deploy into a scratch
  replace directory with a matching `<guesthash>_<translation_xxh3>.spv` or interface-keyed
  `.spv` + `.meta`. Do not skip the dispatch: skipping `0df40019`/`5429ea1e` is known to break
  hair/lighting output (README troubleshooting).

**Measurement:** `gpu-zone ... key=0df40019f205c72d` ms/frame via
`KYTY_GPU_ZONES_SAMPLE=30` (or full zones for a short run), plus `gpu-busy`, fps and p95.
`KYTY_PIPELINE_COST_MAP=<csv>` (separate run) gives per-pipeline calls/frame, ms/frame and the
`replaced` flag (`.../commandScheduler.cpp:773-852`) if you need to verify which replacement ran.

## 4. `5429ea1e` — hair compute (1.9 ms)

**First check replacement hit** as in experiment 3. The release payload has two interface-keyed
rewrites for this shader:

- `REPO/shaders/5429ea1e35018eb5_iface_e2f8c63357d4d37f.spv`
- `REPO/shaders/5429ea1e35018eb5_iface_ebc6bb5a670c5b1c.spv`

with metadata `min_subgroup=1`, `max_subgroup=128`. The source candidates are in the clone
(`SRC/ufc6/lab/study16/5429ea1e35018eb5.comp`). Check the `shader-replace: 5429ea1e` line in the
log; if it is `kept`/`skipped`, fix the replacement key or metadata before doing anything else.

**If the rewrite ran and ~1.9 ms remains:**

- The source comment at `SRC/src/graphics/host_gpu/renderer/renderCompute.cpp:1604-1609` says
  `5429ea1e` runs 14 indirect dispatches in a row per cycle, each ~100 us of latency regardless
  of size. That makes barrier serialization the first suspect, not arithmetic.
  - Run experiment 1 first (`KYTY_PORTABILITY_FORCE=1` or `aggressive` tier) so compute chaining,
    `INDIRECT_IN_CHAIN`, and `THREADCOUNT_MERGE` actually activate.
  - Then A/B `KYTY_THREADCOUNT_BARRIER_COALESCE=1` (combines per-dispatch pre/post barriers in a
    deferred thread-count batch; `.../renderCompute.cpp:1736-1750,1842-1864`),
    `KYTY_TC_IN_CHAIN=1` (`.../renderCompute.cpp:1623-1631,3386-3406`; extends the pass barrier
    to `eDrawIndirect` and skips later pre-barriers), and `KYTY_TC_BARRIER_NARROW=1`
    (`.../dispatchThreadGroups.cpp:33-52,152-200`; narrows the pre-barrier from `eAllCommands`).
    These are not portability-gated but are inactive unless `THREADCOUNT_MERGE`/`COMPUTE_CHAIN`
    are active.
  - Measure `gpu-zone ... key=5429ea1e35018eb5`, `gpu-zone mesh-args key=00000000000007d1`, and
    the `barrier-sources` summary from `drain-stats`. `KYTY_DEBUG_BARRIER_SOURCES=1` breaks down
    barriers by source path and stage masks (`.../drainStats.h:222-233`); `threadcount-batch:`
    lines show whether chained dispatches are being deferred or flushed and why
    (`.../renderCompute.cpp:1752-1819`).
- Do **not** try the async compute queue for this shader as a quick win:
  `AsyncQueueRefusal` rejects any program with images (`.../renderCompute.cpp:2408-2414`), and
  `5429ea1e` has image bindings. (The queue could still be tested for non-image cloth dispatch,
  but earlier lab notes found widespread async splits regressed due to join/slice overhead.)
- If barrier reduction does not move it, the remaining cost is GPU work: optimize a replacement
  shader or reduce hair LOD/sample work in the guest, while keeping the output buffer written.
  Skipping the dispatch at shader level is not acceptable (white hair); any LOD change must be
  validated visually.

**Measurement:** `gpu-zone ... key=5429ea1e35018eb5` and `mesh-args` with
`KYTY_GPU_ZONES_SAMPLE=30`; `barrier-sources`; `fl`/`fg`; fps and p95. Use a short fight/tutorial
run; compare hair and skin appearance to baseline.

## 5. Crowd job `0x4A1E4B0` and draw-batch recording

**What the existing patch already does, and why entry/return patches crashed:**

`REPO/ufc6-visual-01.004.json` already enables the "No crowd + no crowd animation" mod. Its byte
patches are at RVAs `0x04A14A45`, `0x04A1540B`, `0x04A1581C`, `0x04A1731C` (branches replaced by
NOP/JMP) and `0x04A1E9A0` (`48` → `C3`, an early `ret`; lines 216-241 of the JSON). The job RVA
`0x4A1E4B0` is `0x4F0` bytes before that `ret` and is **not** listed in the JSON. If
`0x4A1E4B0` is the entry point of the containing function, the shipped patch lets the first
`0x4F0` bytes run and only returns at `0x4A1E9A0`; replacing the entry with `ret` skips setup
that the caller/stack expects, which matches the observed crashes. The `0x4A20450` root-join
attempt likewise crashed for the same reason; doing nothing there means it is not the gate you
need.

**Step 1 — prove whether the remaining batches are live.** Run the same tutorial/fight segment
twice: once normally, and once with a scratch copy of the visual JSON with the "No crowd" mod
disabled (place it outside the repo and pass it via a direct launch with `--game-patch`; jogar.ps1
always selects the shipped JSON). Compare:

- `fl` draw/dispatch counts per frame (`KYTY_FRAME_LOG=1`);
- `gpu-zone game-draw` rows and their `area`/`us/Mpx` (`KYTY_GPU_ZONES=1`);
- `KYTY_PIPELINE_COST_MAP=<csv>` (separate run): `stage,vs_hash,ps_or_cs_hash,...,calls_per_frame,gpu_ms_per_frame,...,replaced`
  (`.../commandScheduler.cpp:836-845`). This separates vertex and pixel hashes per pipeline; the
  `gpu-zone` draw key uses the pixel shader hash (or vertex shader if there is no pixel shader;
  `.../renderDraw.cpp:5857-5867,6879-6889`).
- `fl` Thread_Gpu cycles, `tl cpx` (`KYTY_DEBUG_CP_SPLIT_STATS=1`), `KYTY_DEBUG_STREAM_STATS=1`.
- Visual/log check with `KYTY_DEBUG_SHADER_ACTIVITY=1` if you need to identify short-lived crowd
  shaders (`.../debug.cpp:787-808`).

If draw counts/GPU time do not change with the crowd mod disabled, the shipped crowd patch is
already suppressing these jobs and `0x4A1E4B0` is not worth more guest-side work; prioritize
experiments 1–4.

**Step 2 — if live, attack the batch without returning from the entry:**

- In REA, find the inner call/branch inside `0x4A1E4B0..0x4A1E9A0` that emits the draw batch (the
  one producing `DRAW_INDEX_2`/`DRAW_INDEX_AUTO` or filling the per-view batch count) and zero
  the **batch count / per-view draw count** after setup has run, or patch only that leaf call.
  Test through a scratch `--game-patch` JSON with exact `off`/`on` bytes so reverting is trivial.
  Do not retry `ret` at `0x4A1E4B0` or `0x4A20450`.
- If CPU draw recording is the bottleneck (`fl` cycles near full frame, `tl cpx` draw/other
  dominant): inspect `CommandProcessor::DrawIndex`/`DrawIndexAuto`
  (`SRC/src/graphics/guest_gpu/graphicsRun.cpp:3189-3220,3714-...`), `RenderExecutor::DrawIndex`
  and `DrawAuto` (`.../renderDraw.cpp:7044-7216,7219-...`), `ExecutePreparedDraw` (`:5738-...`) and
  `PrepareDrawRenderState` (`:4036-...`). Use `KYTY_DEBUG_DRAW_PHASES=all` (or one pixel shader
  hash) to get the per-phase CPU table (`.../debug.h:213-239; debug.cpp:632-641`). Note that
  `KYTY_DRAW_MEMO` was tested in this codebase and rejected (high hit rate but increased `gpu-gap`
  and lowered fps; see `SRC/ufc6/lab/gpu-thread-attack/04-pm4-and-skips.md`), so do not retry it.
  `KYTY_CHAIN_CONTENT_HASH`, `KYTY_REFRESH_FAST`, `KYTY_REFRESH_ADOPT_FAST`, `KYTY_SKIP_SAME_REGS`
  and `KYTY_DRAW_LEAN=2` are already enabled by jogar/title profile; verify via the log before
  assuming a new experiment.
- If GPU draws are the bottleneck: identify the crowd pixel/vertex hashes from the cost map and
  optimize them via `KYTY_SHADER_REPLACE` or host-side batching. Older lab analysis (NVIDIA trace)
  named `52b4cf2e`/`2ecbace3` (crowd vertex BDA) and `0aabe032`, `4786e2d1`, `806d8cdf` (crowd
  draws) as candidates; **treat those hashes as unverified for this release/update** — read the
  full 64-bit keys from the current cost map or `gpu-zone` first. `KYTY_DEBUG_SKIP_SHADERS=<full
  64-bit hash>` is only an upper-bound probe (it removes the draw; full hash is required outside
  the bisect path, see `.../debug.cpp:832-866`), never a shipping fix.

## Order of work and decision rules

1. **§0 diagnostics + experiment 1.** Verify `portability:` gating; A/B `KYTY_PORTABILITY_FORCE=1`
   and then `KYTY_THREADCOUNT_BARRIER_COALESCE`/`TC_IN_CHAIN`/`TC_BARRIER_NARROW` one at a time.
   This is the largest low-effort lever on both hot compute zones and `gpu-gap`.
2. **Experiment 2.** On the intro scene, use `fl`/`tl`/`stream`/`drain-stats` to decide whether
   the 5.7 ms is recording CPU, FSR stream drain, present/queue lock, or `submit` deferral.
   Only edit code for the drain if `drains/s` and the timeline confirm it.
3. **Experiments 3 and 4.** First confirm the shipped `0df40019`/`5429ea1e` replacements actually
   hit. If they miss, fixing the match is likely worth more than rewriting shaders again. If they
   hit, use `dispatch-inputs` + REA for `0df40019` target/sample reduction and barrier coalescing
   (after experiment 1) for `5429ea1e`.
4. **Experiment 5.** Only if draw counts prove `0x4A1E4B0` still emits batches. Patch the batch
   count/leaf, not the function entry; keep `--game-patch` reversible.
5. **Follow-ups after these land:** dynamic-resolution fields at `0x3BD55A0`/`DAT_19e329e0` and
   `0.8/0.85` render-scale tests (ROADMAP priority 4/6) make sense only once `gpu-busy` and
   `gpu-gap` are down; then re-test FSR sharpness/quality presets and render-scale 0.8 with
   `KYTY_GPU_ZONES_SAMPLE`.

## Known dead ends / cautions (do not repeat)

- Do not add intro-only shader skips (`049c677f` and others): they freeze the title transition
  (`docs/KNOWN_ISSUES.md`, README troubleshooting).
- Do not skip `0df40019`/`5429ea1e`: skipping them breaks hair/lighting output (white hair, pale
  skin); the valid paths are output-preserving optimization, not dispatch skipping.
- Do not `ret` at `0x4A1E4B0` or `0x4A20450`: both crashed; the root-join bypass at `0x4A20450`
  had no effect. The shipped crowd patch already places a `ret` at `0x4A1E9A0`, not at the entry.
- Do not retry `KYTY_DRAW_MEMO=1`: recorded as a regression in the lab notes.
- `KYTY_PORTABILITY_FORCE=1`/`aggressive` bypasses deliberate AMD gating; only accept it after
  a clean visual check on a short fight and a longer steady run, and watch for stale textures,
  flicker, hangs or device loss.
- `--gpu-frames-ahead` (jogar.ps1:104) is inert in this tree; use `KYTY_MAX_FRAMES_AHEAD` only
  for a deliberate queue-depth test.
- `gpu-gap` cause rows name the later submit, not necessarily the idle cause; and presentation
  runs on a separate scheduler. Cross-check with `tl`/`tl cb` and `KYTY_PRESENT_WHEN_READY` A/B.

## Open unknowns (state these honestly in reports)

- Whether the user's measured intro uses FSR at all (check `FSR:`/`FSR inputs:` lines in the
  intro portion of the log).
- Whether `0df40019`'s required-subgroup-64 meta is accepted by the installed amdvlk version in
  the user's actual configuration; the `shader-replace:` line is authoritative.
- How much of the measured 5.7 ms `gpu-gap` is real GPU idle vs present-scheduler GPU work vs
  guest CPU time; §0.2/experiment 2 is designed to separate these.
- Whether the remaining crowd batches after the shipped "No crowd" mod are still emitted by
  `0x4A1E4B0`; compare draw counts with the mod disabled before spending REA time on it.
- Whether the optimized `0df40019`/`5429ea1e` rewrites (if they hit) are actually faster on
  RX 5700 XT than the translations; the measured 3.2/1.9 ms values should be compared with
  replacements disabled in a scratch `KYTY_SHADER_REPLACE` directory to establish the current
  baseline's attribution.
