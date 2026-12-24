# VRAM / stutter audit at 8 GB — UFC6 KytyPS5 (RX 5700 XT)

Date: 2026-12-24. Scope: read-only audit of the latest run log and the uncommitted source clone.
No game launch, no build, no source edit, no commit. Only this document was written.

- Repo (`REPO`): `<repo>`
- Log: `REPO/_Logs/jogar_20261224_025815.log` (3228 lines; **ends abruptly inside a `gpu-trace`
  line, no shutdown/save lines**; line numbers below are that file)
- Source clone (`SRC`): `<source-clone>`
  (`HEAD 90f0b73` + uncommitted edits in `mvfg.cpp/.h`, `swapchain.cpp`,
  `performanceOverlay.cpp`, `docs/MVFG-IMPL.md`). Nothing in `SRC` was modified.

## 0. Run configuration actually in the log

- RX 5700 XT, amdvlk 26.12.1, ReBAR **off** (`rebar=0`, line 24); `portability ... tier=default
  force=1 gated=[none]` (line 24); FSR "on, sharpness 0.00" but upscaling 1920x1080 → 1920x1080
  (lines 27, 621-623), i.e. native 1080p; MVFG 2x pacer on (lines 45, 627, 688). This is the
  requested native + crowd + full-shadow + MVFG configuration.
- `jogar.ps1` defaults confirmed by the log: `KYTY_READBACK_QUEUE`, `KYTY_GPU_READ_QUEUE`,
  `KYTY_DEFER_DIRTY_READS`, `KYTY_STAGING_DEVICE`, `KYTY_GC_DIRTY_INTERVAL=30`,
  `KYTY_UNMAP_DRAIN_NEEDED=3` (`REPO/jogar.ps1:219-243`); readback queue family present (line 19),
  staging ring printed (line 43), defer-reads active (lines 757, 891, 983...).
- Already-shipped fixes are active in this log: readback queue (`readback queue: family 2`, line 19),
  raw-storage BC aliases (`bc-storage-alias`, line 1337), defer-reads, cross-buffer cache, etc.
  Nothing from `ZM-PERF-PORT`, `TEXTURE-READBACK-ANALYSIS`, `BC6H-STORAGE-FIX`, `BC5-HDR-COLOR-FIX`,
  `LABEL-FLUSH-ENV` needs to be re-applied; this audit is about what remains.

## 1. Measured shape of the run

| Phase (log lines) | FPS | gpu-busy/frame | gpu-gap/frame | Readback / 10 s | Notes |
|---|---|---|---|---|---|
| Menus/warm-up, ~02:58:25-02:59:16 (234-1067) | 93-100 | 8.2 ms | 1.8-2.8 ms | 1.8-1.9 MiB | VRAM peak 1.1 → 3.6 GiB; budget 7152 MiB; draws/f 0-84 |
| Arena load/entry, ~02:59:16-45 (1690, 2148, 2507) | 37.4 → 12.9 → 11.5 | 15.1 → 53.0 → 55.1 ms | 11.6 → 24.6 → 32.0 ms | 75.1 → 86.9 → 464.3 MiB | VRAM peak 4.9 → 5.7 GiB; budget drops 7152 → 6262 MiB (1759); 126 hitches |
| Fight 2, ~02:59:46-03:00:05 (2705, 2860) | 21.8-22.2 | 39.8-39.9 ms | 5.2-6.0 ms | 256-279 MiB | frame-times p50 42 ms, p95 60-65, p99 69-70, max 87-97; 89 hitches |
| Fight 3, ~03:00:06-26 (2996, 3143) | 24.0-24.2 | 37.5-38.2 ms | 3.5-3.8 ms | 72-78 MiB | frame-times p50 39-40 ms, p95 48-51, p99 57-58, max 67-100; 79 hitches |

- **Steady fight is GPU-work-bound at ~24 real fps ≈ 39-42 ms/frame** (frames 2997, 3143, 3144).
  Displayed fps is ~43-49 via MVFG 2x (line 3226: "shown 49.3 fps (real 24.6 + gen 24.6)"). Hitch
  fixes below remove the 50-100+ ms spikes; they do not change the ~38 ms GPU busy floor.
- Hitches logged (302 total): 8 before the arena load, **126 during the load** (frames 6081-6359,
  p50 78 ms, 33 of them ≥100 ms), 89 in fight 2 (frames 6360-6691), 79 in fight 3 (frames 6697-7474,
  50-104 ms). In fight 3 the attributed "worst" cause is `submit/unattributed` 36, `tick-wait/
  guest-write-fault` 25, `full-drain/buffer-gc` 12, other `full-drain` 2, `shader-compile` 2,
  `priority-wait` 2.

## 2. Top findings

### F1 — 8 GB budget exhausted; 5 large guest device-local buffers fall back to system memory (~2.3 GiB)

- `vram:` peaks climb 1128 → 1616 → 3285 → 3552 → 4272 → 4901 → 5261 → 5734 → **6182 MiB of a
  6262 MiB budget (heap 7920 MiB)** at lines 44, 314, 489, 1153, 1540, 1664, 1759, 1892, **1921**.
  The budget itself dropped from 7152 to **6262 MiB** mid-run (line 1759), because
  `GraphicContext::GetTotalMemoryBudget()` is the live `VK_EXT_memory_budget` value minus a
  `budget/8` (max 1 GiB) reserve (`SRC/src/graphics/host_gpu/vma.cpp:305-338`, call at `:324`), so
  other host GPU consumers shrink the headroom the caches plan against.
- Five allocations are explicitly reported as **placed in system memory (VRAM over budget)**:
  lines **1916** `0x11c63a0000 size=0x19100000` (401 MiB), **1957** `0x11c5ce0000
  size=0x197c0000` (407 MiB), **2008** `0x11c0000000 size=0x1f4a0000` (501 MiB), **2352**
  `0x11c0000000 size=0x1f800000` (504 MiB), **2459** `0x11c0000000 size=0x20aa0000` (523 MiB).
  Sizes are summed from the log: **2336 MiB total** of guest BDA buffers. They start at the arena
  load (between frames 6298 and 6312) and repeat through fight 2.
  Code: `Buffer::Buffer` sets `VMA_ALLOCATION_CREATE_WITHIN_BUDGET_BIT` for every buffer
  (`SRC/src/graphics/host_gpu/renderer/cache/streamBuffer.cpp:101-106`) and only prints the
  diagnostic afterwards (`:148-160`). The comment at `:148-150` states the consequence: "the GPU
  then reads it over PCIe (a 10x slower shader in UFC 6)". Note `0x11c0000000` recurs with growing
  sizes (0x1f4a0000 → 0x1f800000 → 0x20aa0000): this looks like the title's large streaming arena
  growing in place, with previous placements released and reallocated host-side.
- Meanwhile the tracked caches hold most of the remaining VRAM: texture images **1970-2337 MiB**
  (3569-4124 images; lines 2509, 2707, 2862, 2998, 3145) and buffer cache **802-919 MiB**
  (lines 2509, 2707, 3145). Together ~2.9-3.2 GiB of the budget is cache, which is what leaves
  the 0.5-1.5 GiB arenas no device-local room.
- Additional footprint item: `KYTY_STAGING_DEVICE` is on (`jogar.ps1:226`) and logs
  `staging-device: device ring memory 0x6 coherent=1, host ring 0x6, up to 4096 KiB` (line 43).
  `BufferCache` allocates a **512 MiB** `StreamBuffer` for it (`bufferCache.cpp:929-931`) on top of
  the **512 MiB** host upload/staging ring (`bufferCache.cpp:875`). Property mask `0x6` =
  host-visible | coherent with **no device-local bit** (bit 0), identical for both rings — on this
  `rebar=0` setup the "device ring" is not device-local VRAM, so it adds a second 512 MiB
  host-visible (likely non-reclaimable / pinned by VMA) ring without the intended PCIe savings.
  Verify before touching it, but do not count it as VRAM headroom it does not have.

**Low-risk optimizations**
1. Keep large guest `MemoryUsage::DeviceLocal` buffers in VRAM by making room *before* VMA's
   budget fallback: when `usage == DeviceLocal && !m_device_local` (after `vmaCreateBuffer` in
   `streamBuffer.cpp:121-160`), trigger the existing cache collectors
   (`TextureCache::CollectGarbage(true)` / `BufferCache::RunGarbageCollector` or a dedicated
   "reclaim for guest" entry) and retry the creation device-local once before accepting the host
   placement. Risk: re-entrancy with `BufferCache` page-table registration; do it at the allocation
   entry point in `BufferCache::CreateBuffer` where both caches are reachable, not inside
   `Buffer::Buffer`. Expected impact: removes the 10x-PCIe penalty for the 2.3 GiB arena set
   (the dominant candidate for the ~38 ms GPU-busy floor); must be measured, not assumed.
2. Lower the steady-state texture-cache ceiling on ≤8 GB cards so the arena fits: the cached image
   set is 2.2-2.3 GiB of 6.1 GiB budget. Also fix the texture GC trigger formula (below, F6).
3. Validation: run the same profile and require `grep -c "placed in system memory"` = 0, `vram:`
   peak at least one arena-sized margin below budget, `texture-cache` bytes, fight `gpu-busy/frame`
   and `frame-times` p50/p95. Existing diagnostics: `vram:` lines, `workload` lines,
   `KYTY_DEBUG_IMAGE_CHURN`, `KYTY_DEBUG_VRAM_BUDGET_MIB` (`vma.cpp:329-337`).

### F2 — Buffer GC does a synchronous full-drain every 30 frames (12-27 ms each) and bursts readbacks

- `jogar.ps1:223` sets `KYTY_GC_DIRTY_INTERVAL=30`. Because runtime usage is above the buffer
  critical threshold the whole fight (critical ≈ budget − 0.2×min(budget,8 GiB) = 5010 MiB for
  budget 6262, `bufferCache.cpp:955-961`, `:4873-4876`), the aggressive dirty pass runs every
  30 frames. It retires dirty buffers with `DownloadBufferMemory` into the open command buffer
  and then one `m_scheduler.Wait(completion_tick)` (`bufferCache.cpp:4920-4924`) — a full GPU
  drain on the graphics queue.
- In fight 3 (t ≥ 64095) there are 13 `slow-wait: full-drain/buffer-gc/-` lines, 20.2-27.3 ms
  each, **293.9 ms total** in ~30 s: lines 2781, 2795, 2806, 2934, 2942, 2958, 2978, 2986, 3083,
  3092, 3112, 3123, 3135; 12 of the 79 fight-3 hitches are attributed to it, plus 2-8 ms
  `priority-wait` tails. Drain-stat windows show `full-drain buffer-gc n=8 avg≈20 ms` per 10 s
  (e.g. lines 3159, 3010, 2873). Each pass also records 10-17 readbacks (`readback n=11..17` in
  the hitch lines) that cost command-buffer work and waits.
- Bigger transition versions: frame 6241 took 215 ms (`full-drain/buffer-gc 25.7 ms`, `readback
  n=67 22.9 MiB`, line 1760); frame 6195 took 496 ms (`readback n=42 44.7 MiB` + 34 full drains,
  line 1659); frame 6331 117 ms (`full-drain 56.3 ms`, line 2070); frame 6374 2610 ms (`full-drain
  n=71 309 ms`, `readback 324.7 MiB`, line 2428). `readback` totals in the load windows reach
  255-464 MiB/10 s (lines 2508, 2860).
- Code: `BufferCache::RunGarbageCollector` (`bufferCache.cpp:4839-4940`), `DownloadBufferMemory`
  (`:541-...`).

**Low-risk optimizations**
1. Publish GC victims through the existing readback queue instead of draining: the pieces already
   exist (`ReadbackQueue::Copy` on the transfer queue, `readbackQueue.h:50-110`;
   `BufferCache::QueueReadback`/`PublishQueuedReadback`, `bufferCache.cpp:1570-1710`). For GC,
   queue copies of dirty buffers with the master-timeline wait and retire them on a later frame
   after publication, rather than `m_scheduler.Wait(completion_tick)` in the same frame.
   Risk medium-low (ownership/page-table lifetime is the delicate part; `DeleteBuffer` already
   defers Vulkan erasure by two commands). Expected impact: removes the 20-27 ms full-drain spike
   and its readback burst from every 30th frame.
2. Zero-code A/B first: `KYTY_GC_DIRTY_INTERVAL=60` or `120` (shifts frequency, does not remove
   the cost per pass), and `KYTY_BUFFER_IDLE_FRAMES=30..45` (default 60, `bufferCache.cpp:4854-4857`)
   to retire stale buffers clean before the critical set fills with dirty ones. Validation:
   `slow-wait: full-drain/buffer-gc`, `drain-stats ... full-drain ... buffer-gc`, hitch lines.
3. Do not simply set the interval to 0/disabled: without periodic dirty passes the dirty set
   grows until allocation or the next pass is worse.

### F3 — Runtime pipeline/shader compiles: two ~1 s driver compiles, plus 20-250 ms shader compiles; driver cache not persisted

- On this run the driver pipeline cache started **empty**: "initializing _PipelineCache\
  PPSA23566.bin" / "initialized empty" (lines 29-30). At inspection `_PipelineCache` contained
  only `PPSA23566.shaders` (10,120,605 B) and `PPSA23566.mapmerged` (18 B); **no
  `PPSA23566.bin`**, and the log has no `Vulkan pipeline cache: saved ...` line (the log ends
  abruptly, line 3228). Whatever was compiled this session was not on disk for the next one.
- Two ~1 s driver compiles of the same compute shader, different permutations:
  - `id=1629 from=prefetch wait_ms=849.6 compile_ms=924.9 cache=miss` (line 611), inside frame
    1941 which took **1305 ms** (line 632).
  - `id=1719 from=sync wait_ms=1071.5 compile_ms=1071.5 cache=miss` (line 2414), inside frame
    6374 which took **2610 ms** (line 2428, worst `pipeline-create 1071.6 ms`; the same frame also
    has a 253.6 ms shader compile, line 2407, and 324.7 MiB readback).
  Both block `Thread_Gpu` (`slow-wait: pipeline-create/...`, lines 612, 2415). `ComputePipeline:
  id=1629/1574 waits for a running prefetch build` (lines 551, 290) shows lookahead prefetch did
  not finish before the dispatch needed it.
- Smaller runtime shader compiles on `Thread_Gpu`: 20.9-90.0 ms and one 253.6 ms (lines 1447,
  1653, 2271, 2331-2341, 2407, 2424); `workload ... pipelines=44 (1089ms)` in the load window
  (line 2509) and `pipelines=25 (19ms)` next window (line 2707). No pipelines/shaders after
  03:00:06 (lines 2862, 2998, 3145), so this is load/entry cost, not steady-frame cost.
- Startup precompile itself costs 9.2 s: 1570 permutations on 7 threads, 6982 ms compute modules,
  776 compute pipelines queued on 10 threads (line 240); boot stall 14559 ms (line 241).
- Cache-save logic (`pipelineCache.cpp`): `MarkDriverCacheDirty()` only when a compile took
  **≥ 2 000 000 µs** (`:2986-2989`), so 925 ms and 1071.5 ms compiles do not request a save;
  `NotePipelineCompiled()` (`:4760-4779`) bulk-saves only after **100** slow compiles
  (`:4765`) and **5 minutes** (`:4762`, overridden to 1 min only by `precarregar-cache.ps1:229`);
  `ComputeCacheHitMicroseconds` is 200 ms (`pipelineCache.h:449`). Shard rollover is at 2.5 GB
  (`:1893`).
- zstd on the driver cache is on by default, level 3, single-threaded (the build disables
  `ZSTD_MULTITHREAD_SUPPORT`; `pipelineCache.cpp:1930-1935, 2058-2060`, doc `ZM-PERF-PORT.md §1`).
  It runs on load/save threads only and has no frame-path effect; changing its level/threading is
  not a stutter lever. The problem is that the `.bin` is not present at all.

**Low-risk optimizations**
1. Lower the immediate-save threshold from 2 s to the existing 200 ms "miss" threshold (or 500 ms)
   for compute/graphics compile path (`pipelineCache.cpp:2986`), and trigger the existing save
   thread. Validation: after a run with a >500 ms compile, `_PipelineCache/PPSA23566.bin` exists
   and the log shows `Vulkan pipeline cache: saved ... (zstd) to ...` (format at `:3076`).
2. Save on level/arena transitions (`PipelineCache::Save()` already drains workers and writes
   under `m_driver_cache_write_mutex`, `:3002-3033`) and keep the current clean-exit path; a
   force-closed session loses the entire driver cache. Document/verify that `_PipelineCache/*.bin`
   survives between sessions (it was absent here).
3. Prewarm already exists (`precarregar-cache.cmd` → `precarregar-cache.ps1`, same env as
   `jogar.ps1`, default `-Quality 1.0` = native 1080p, `KYTY_PRELOAD_ONLY=1`,
   `KYTY_PRECOMPILE_WAIT_COMPUTE=1`, `KYTY_PIPELINE_SAVE_MINUTES=1`). Verify the `.bin` it
   produces is loaded by the next `jogar.ps1` log (`Vulkan pipeline cache: loaded ...`, not
   "initialized empty") and that its profile matches (both `KYTY_TRINITY_MODE=1`). Note it cannot
   cover the two ~1 s `d0f76103e045d1fd` permutations seen only inside live gameplay if the
   journal never recorded them (they were `prefetch`/`sync` runtime permutations, not `replay`).
4. Lookahead/prefetch lead: `id=1629` was requested by prefetch and still waited 849.6 ms; a
   longer lead or avoiding sync dispatch of an uncompiled permutation (falling back to a cheap
   path for that draw/dispatch) would hide it. Higher risk/effort; profiling `From=prefetch` waits
   first is safer.

### F4 — `vkQueueSubmit` stalls 20-23 ms on `graphics.queue_mutex` in steady fight (MVFG pacer is the suspect)

- In fight 3, `slow-wait` lines show **17 `submit/unattributed/-` (373.7 ms total)** and **16
  `queue-lock-wait/unattributed/-` (350.9 ms total)**, almost perfectly paired with identical
  times, on `thread=GpuQueueSubmit` (`+16c4c4 +16ac27 +17989c +180e3d`): e.g. lines 2788-2789
  (22.4/22.4 ms), 2809-2810 (20.7), 2814 (20.6), 2821-2822 (21.8-21.9), 2944-2945 (20.5-20.6),
  3063-3064 (22.9-23.0), 3079-3082, 3087-3090, 3098-3099, 3120-3121 (22.9-23.0), 3133-3134.
  That is ~0.4 s of submit stall in ~30 s, and 36 of 79 fight-3 hitches are attributed to
  `submit/unattributed`.
- Mechanism in code: every `CommandScheduler::QueueSubmit` takes `graphics.queue_mutex` and the
  wait is recorded as `Kind::QueueLockWait` (`commandScheduler.cpp:1283-1285`); the kind is
  documented as "held by present or another submit" (`drainStats.h:58`). With the uncommitted
  even-present pacer, the **pacer worker holds `graphics.queue_mutex` across
  `vkQueuePresentKHR`** (`mvfg.cpp:693-705`, op queue_mutex set at `:2383-2395`). The swapchain's
  own present paths also hold it (`swapchain.cpp:1934-1941`; `mvfg.cpp:2373-2376, 2647`).
  Present mode is `Fifo` (line 47); a `vkQueuePresentKHR` that cannot enqueue or has to wait can
  block the lock holder, and then the game's next `vkQueueSubmit` on the same queue waits the
  same amount. The identical `submit` and `queue-lock-wait` numbers and the 20-23 ms magnitude
  (half a ~40 ms title frame) fit the pacer holding the lock.
- Not proven: the log does not name the mutex holder. There is also one unrelated large submit
  stall without lock wait: frame 6298 took 1041 ms with `submit 402 ms / queue-lock-wait 0.0 ms`
  (line 1956) during the arena load, and frame 6195 with `submit 61.3 ms` (line 488).

**Validation and low-risk options**
1. Attribute first with an in-run A/B using the existing switch: `KYTY_MVFG_PACE=0` (disables
   the pacer, `mvfg.cpp:PaceEnabled`; restores direct presents). If `queue-lock-wait` 20 ms
   stalls and paired `submit` slow-waits disappear in fight 3, F4 is confirmed. No rebuild needed.
2. If confirmed, pacer-side fixes (in the uncommitted `mvfg.cpp` only): never let a generated
   present hold the queue lock while the WSI queue is full — check/limit outstanding presents,
   skip or coalesce a generated present when the previous real frame is late (the queue already
   has `FlushPacerLocked` and the `>=16` bound at `:756-766`), or move the pacer's
   `presentKHR` onto a path that does not overlap the title's submit window. Keep external
   synchronization of `vkQueueSubmit`/`vkQueuePresentKHR` on the same queue (Vulkan requires it),
   so do not simply drop the mutex.
3. The 36 `submit/unattributed` hitches in fight 3 also include some with smaller worst times
   (median 2.9 ms, max 14.3 ms); after removing the 20-23 ms group, re-run the same categorization.

### F5 — Texture cache pressure GC runs inside the image-lookup miss path; trigger formula is 0 on ≤8 GiB cards

- On an image miss, `FindOrInsert` calls `CollectGarbage(true)` synchronously when
  `GetDeviceMemoryUsage() >= m_pressure_gc_memory`, at most once per frame
  (`textureCache.cpp:3812-3822`). During the load this shows up as `gpu-gap texture-gc 53.38 ms`
  with `full-drain texture-gc 16.67 ms` / `gpu-busy 16.42 ms` (lines 1715-1725). No
  `texture-gc` slow-wait appears in the steady fight windows, so it is not the main fight stutter,
  but the miss path can block a frame when it fires.
- Threshold bug: `m_trigger_gc_memory = max((budget - threshold)/2, 0)` with
  `threshold = min(budget, 8 GiB)` (`textureCache.cpp:657-671`) evaluates to **0** whenever
  `budget <= 8 GiB` (all 8 GB cards). `CollectGarbage(false)` then never early-outs on
  `m_trigger_gc_memory`; when usage is below `m_pressure_gc_memory` (2505 MiB for budget
  6262) it runs the `pressured=false` branch with `minimum_age=2` and `deletions=10`
  (`:6741-6749`), i.e. clean images not touched for 2 frames can be evicted every frame. For
  comparison `BufferCache` uses `max(expected, GiB)` (`bufferCache.cpp:958-961`), so it does
  not have this hole.
- `CollectGarbage` copies the `BufferCache` pattern: dirty evictions require a batched completion
  (`m_scheduler.Wait(completion_tick)`, `textureCache.cpp:6838-6844`) and defer erasure.

**Low-risk optimizations**
1. Fix the texture trigger to a non-zero headroom (e.g. `min(initial_pressure, budget - headroom)`
   consistent with the pressure/critical margins, or mirror `BufferCache`'s `max(..., 1 GiB)`),
   so age-2 eviction only happens under real pressure. Validation: `KYTY_DEBUG_IMAGE_CHURN=1`
   before/after, `texture-cache` bytes/images, `TextureCache: extent differs ... format-alias`
   counts, miss/hit stats (`KYTY_DEBUG_FIND_STATS=1`), and FPS. Risk: higher texture hit rate
   may keep more bytes cached; pair with the 8 GB budget cap from F1.
2. Move the pressure pass out of `FindOrInsert` into the once-per-frame/Flip
   `TextureCache::RunGarbageCollector` (already called from `RenderContext::RunGarbageCollector`,
   `renderContext.cpp:605-632`) so a miss never runs a blocking collection in the middle of draw
   assembly. Keep the once-per-tick guard.

### F6 — Guest write faults/readbacks are noisy but not the dominant steady hitch

- Steady fight: `write-faults/f=116.9`, `upload=7.84 MiB/f`, `faults=113` median in hitch frames
  (lines 3145, 3144). `tick-wait/guest-write-fault` is the attributed worst in 25 of 79 fight-3
  hitches, median 1.0 ms, max 18.7 ms (e.g. line 3141 `tick-wait/guest-write-fault 20.3 ms`).
  Transition has larger fault hitches (43 `tick-wait/guest-write-fault` + 18 guest-read-fault in
  126 hitches; faults/frame median 168, buf-up median 12.7 MiB/frame; e.g. frame 6195 buf-up
  357 MiB). The fault path is `BufferCache::ProcessFaultBuffer` / `FaultManager::
  ProcessFaultBuffer` (`faultManager.cpp:104-220`), coalesced to flips (`renderContext.cpp:
  610-629`); write-fault lookahead window is `KYTY_FAULT_AHEAD_PAGES` default 16 pages
  (`bufferCache.cpp:1022-1030`).
- Readback steady state is small and mostly working as intended: gpu-read-queue `queued=5-10`
  (1.8-18 ms), `fallback=2-3` per 10 s (lines 3059, 3220); defer-reads fallback
  `43-113` flushes / 10 s = `124.7-390.2 ms` per 10 s (lines 2848, 2983, 3128; ~12-39 ms/s of
  flush wait, not a single spike). During load, readback bursts are 255-464 MiB/10 s (F2).
  The readback queue itself (`readbackQueue.h`) and defer-reads V2 are already enabled; the
  remaining fallbacks are reads whose writer is the open command buffer (`bufferCache.cpp:
  1632-1635`) or unarmed pages (`:1731-1774`), which need a flush by design.
- **Low-risk**: do not spend the first pass here. If pursued: measure `KYTY_FAULT_AHEAD_PAGES`
  (e.g. 8/32) on fault count vs upload bytes with the existing `workload` and `defer-reads`
  lines; and consider letting the last small defer-reads fallbacks queue on the readback queue
  only when the producer is already submitted. Expected impact is small relative to F1-F4.

### F7 — Kernel-level fixed costs already identified in docs (no new work needed)

- `docs/KNOWN_ISSUES.md` and `docs/PERFORMANCE-NEXT.md`: intro is CPU-bound, tutorial/fight scale
  depends on render scale; this run is native 1.0 + crowd + full shadows + MVFG 2x, so 24 real
  fps (≈39 ms GPU) is consistent with GPU work, not a regression. `LABEL-FLUSH-ENV`,
  `SHADER-RUNTIME-B`, `TEXTURE-READBACK-ANALYSIS` experiments were already run (T2 slower,
  reverted; risky shader candidates held). The two compute shaders `0df40019` and `5429ea1e` are
  the documented top GPU zones in fights (`PERFORMANCE-NEXT.md §0`); this log has no
  `KYTY_GPU_ZONES` sampling, so it cannot rank per-shader GPU time.

## 3. Cache / data directory behavior (observed, 8 GB run)

| Dir in `REPO` | Contents at audit | Meaning |
|---|---|---|
| `_PipelineCache` | `PPSA23566.shaders` 10,120,605 B; `PPSA23566.mapmerged` 18 B; **no `PPSA23566.bin`** | `.shaders` = shader/pipeline journal (`pipelineCache.cpp:2315`); `.mapmerged` = merged shader map (`:2374`); `.bin` = Vulkan driver pipeline cache shards (`:1882`, zstd-compressed by default). Log started with "initialized empty" and never logged a save; clean exit `Save()` is needed to write `.bin` (`:3002-3033`). |
| `_Textures` | empty | Debug image dump folder (`SRC/src/emulator.cpp:116`), not used in normal play. |
| `_TempData/PPSA23566` | `_replay0.bin` 22,020,096 B | Guest `/temp0`,`/temp` mount (`emulator.cpp:89-90`); `_replay0.bin` is a replay capture, not a cache. |
| `_DownloadData/PPSA23566` | small catalog/dirs only (6.5 K total) | Guest `/download0` mount (`emulator.cpp:88`). |
| `_SaveData/PPSA23566` | `PROFILE/DATA` 385,444 B + index | Guest save data. |

- zstd pipeline cache is default-on, level 3, single-threaded (`pipelineCache.cpp:1930-1935,
  2058-2060`), hash verified on load, backwards compatible; expected benefit is disk size and
  load I/O, no FPS (`ZM-PERF-PORT.md §1`). No zstd tuning is warranted for this stutter audit;
  the actionable issue is F3 (cache never written/loaded on this run).

## 4. Ordered action list (all low-risk, none applied here)

| # | Change | Where | Expected impact | Validation |
|---|---|---|---|---|
| 1 | Keep guest device-local buffers in VRAM: reclaim caches + retry device-local before accepting VMA host fallback; cap texture-cache bytes for ≤8 GB budget | `bufferCache.cpp` allocation entry (calls `TextureCache`/GC), `streamBuffer.cpp:101-160`, `textureCache.cpp:657-671` | Removes the 2.3 GiB host-placed arena set (F1); attacks the 38 ms GPU-busy floor | `grep -c "placed in system memory"` = 0; `vram:` peak vs budget; `texture-cache`/`buffer-cache`; fight `gpu-busy/frame`, `frame-times` |
| 2 | Make buffer-GC dirty publication asynchronous (readback queue/transfer, retire next frame) instead of one full drain | `bufferCache.cpp:4839-4940`, reuse `QueueReadback`/`PublishQueuedReadback` | Removes 20-27 ms `full-drain/buffer-gc` spike (~8 per 10 s) + readback burst (F2) | `slow-wait: full-drain/buffer-gc` count, `drain-stats` buffer-gc lines, fight `frame-times` p99/max |
| 3 | Persist driver cache: dirty-save from ≥200-500 ms compiles, save at transitions, verify prewarm `.bin` is loaded | `pipelineCache.cpp:2986-2989`, `:4760-4779`; `precarregar-cache.ps1` | Avoids the two observed ~1 s stalling frames (F3) on subsequent runs | `Vulkan pipeline cache: saved ... (zstd)` and next-start `loaded` (not "initialized empty") in log; `_PipelineCache/PPSA23566.bin` exists; `slow-wait: pipeline-create` |
| 4 | Attribute then fix 20-23 ms submit/queue-lock stalls: A/B `KYTY_MVFG_PACE=0`; if confirmed, stop pacer presents blocking the queue lock | `jogar.ps1` env A/B; `mvfg.cpp:693-705` (uncommitted) | Removes ~17 visible ~20 ms stalls per 30 s and the largest steady `submit/unattributed` hitch group (F4) | `slow-wait: submit/unattributed`, `queue-lock-wait`; hitch worst-cause histogram per phase |
| 5 | Move texture pressure GC from image-miss lookup to frame GC; fix trigger 0 | `textureCache.cpp:3812-3822`, `:657-671` | Removes `texture-gc` 53 ms gap in transitions; stops age-2 clean eviction on ≤8 GB (F5) | `KYTY_DEBUG_IMAGE_CHURN=1`, `texture-cache` bytes/images, texture misses, `gpu-gap texture-gc` |
| 6 | Optional: verify `KYTY_STAGING_DEVICE` ring is actually device-local (`0x6` has no device-local bit); if not, A/B it off on `rebar=0` hosts | `bufferCache.cpp:875`, `:929-938`, `streamBuffer.cpp:101-112` | Frees 512 MiB host ring or fixes intended staging placement; no FPS claim without A/B | log line `staging-device: device ring memory 0x...` must include bit 1 to be device-local; `workload upload=` and frame-times |
| 7 | Later, if needed: readback/defer-reads fallback reductions; fault-ahead tuning | `bufferCache.cpp:1570-1810`, `:1022-1030` | Small: steady fallback waits are 12-39 ms/s and fault hitches median ~1 ms | `defer-reads`/`gpu-read-queue` 10 s lines, `write-faults/f`, `tick-wait/guest-write-fault` |

Zero-code checks first (no launch done here): order 4 (`KYTY_MVFG_PACE=0`), order 2 env
(`KYTY_GC_DIRTY_INTERVAL=60/120`, `KYTY_BUFFER_IDLE_FRAMES=30..45`), and a fresh
`precarregar-cache.cmd` run followed by confirming `_PipelineCache/PPSA23566.bin` exists and the
next `jogar.ps1` log says the cache loaded.

## 5. Limits of this audit

- One log only; it ends abruptly at line 3228 without shutdown/save lines, so the session outcome
  (clean exit, force-close or still running at copy time) is not established, and the missing
  `.bin` may be a consequence of that termination rather than a save bug. The log's "saved" line
  and driver-cache load/save behavior should be checked on a cleanly closed run.
- `vram:` logs only heap 0 peak/budget; there is no per-allocation VRAM breakdown by category.
  The 2.3 GiB fallback figure is the sum of the 5 logged buffer sizes, not the full process heap.
- The log does not record which thread holds `queue_mutex` during the 20-23 ms submits; F4 is an
  inference from the measured `QueueLockWait`, the identical `Submit` times, the pacing code and
  FIFO present mode. Confirm with `KYTY_MVFG_PACE=0`.
- No GPU zone sampling (`KYTY_GPU_ZONES`/`_SAMPLE`) was active, so the ~38 ms GPU busy floor
  cannot be split per shader/pass from this log; the F1 host-buffer penalty is the strongest
  candidate but its fps impact is unmeasured here.
- Log lines cited by number are from `_Logs/jogar_20261224_025815.log` as found at audit time;
  source lines are from the working tree of `SRC` (including the uncommitted MVFG/pacing edits).
