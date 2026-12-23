# Intro cinematic CPU/GPU gap and crowd draw cost

Scope: static analysis of the shipped release and its matching source clone. No build, run or
game launch was done for this document; no source or payload file was changed. References use
`REPO` = this release repository and `SRC` = the matching source clone
(`src/graphics/...` paths are relative to `SRC`; `jogar.ps1` and the visual JSONs are relative to
`REPO`).

## 1. Bottom line

- The intro is **not GPU-work bound**. Measured shipped baseline: `gpu-busy` ~13.8-13.95 ms/frame,
  `gpu-gap` ~4.0-5.4 ms/frame, median ~52-56 fps depending on route/warm-cache/host drift
  (`docs/PERF-AB-RESULTS.md`, `docs/PERF-INTRO-AB.md`). The frame-time distribution is bimodal:
  p50 ~16-17 ms, p95 ~23-29 ms. That shape means most frames hit the 60 Hz cadence and **tail
  frames overrun the ~16.7 ms CPU/vsync budget and miss a refresh**; the average gap is largely
  those missed refreshes, not a uniform GPU stall.
- The existing logs do **not** attribute that gap: no intro `fl`/`tl cpx`/draw-count/zone breakdown,
  no `FSR inputs:` lines, no useful unmap counters in the published runs. Any claim that one
  component is the cause is therefore a hypothesis until the diagnostics in §6 are captured.
- Ranked hypotheses (details in §3): (1) CPU recording/submission of guest draws/dispatches on
  `Thread_Gpu`; (2) slice/submit pacing and incomplete-slice deferral; (3) `Thread_Gpu` blocked in
  `FlipQueue::Wait`/`WaitForSubmitSlot` while other threads' `SendCommandSync` commands (unmap /
  readback / texture page) wait for it; (4) present/queue-lock contention or vsync misses;
  (5) unmap drains (mostly already mitigated by shipped rule 3); (6) FSR stream drain (only if an
  FSR request fires); (7) crowd draws (shipped visual patch already selects crowd-off, but residual
  draws from the unpatched function body are unproven — see §3.7).
- **Best low-risk code change:** a narrow port of upstream PR #2615 — pump pending `GuestGpu`
  commands while the GPU thread waits in `FlipQueue::Wait` / `WaitForSubmitSlot`, with a wakeup
  from `GuestGpu::SendCommand` (§5.1). It is small, output-neutral and should leave fights
  unchanged; however it only helps if the intro actually blocks in those waits, so instrument it
  first.
- **Best zero-code experiments before any patch:** `KYTY_GPU_IDLE_KICK=1` and an in-run
  `KYTY_SUBMIT_MIN_INTERVAL_US` A/B via `KYTY_DEBUG_AB=submitdefer` (plus
  `KYTY_SUBMIT_MIN_INTERVAL_AB_OFF_US`). `KYTY_PRESENT_WHEN_READY=0` is a diagnostic only.
- **Do not** weaken the unmap rule, turn off deferred recording (`KYTY_RECORD_THREAD=0`), add
  shader skips, or retry `ret` at `0x4A1E4B0`/`0x4A20450`. Those are known regressions/crashes.

## 2. What the measured data says

| Source / run | Window | fps median (mean) | gpu-busy ms | gpu-gap ms | p50 / p95 ms |
|---|---|---:|---:|---:|---:|
| `PERF-AB-RESULTS.md`, shipped baseline A1+A2 | intro 7-17 | 56.10 (56.03) | 13.77 | 4.05 | 16 / 23.0 |
| `PERF-AB-RESULTS.md`, FORCE B1+B2 | intro 7-17 | 55.90 (55.28) | 13.05 | 4.83 | 16 / 24.5 |
| `PERF-INTRO-AB.md`, shipped base+base2 | intro 8-18 | 51.90 (52.08) | 13.95 | 5.35 | 17 / 28.5 |
| `PERF-INTRO-AB.md`, FORCE + TC_IN_CHAIN | intro 8-18 | 54.50 (54.45) | 13.42 | 5.01 | 16 / 26.0 |
| `PERF-AB-RESULTS.md`, FORCE tutorial | tutorial 21-24 | 59.50 (60.01) | 15.45 | 1.33 | 16 / 19.0 |

Notes:

- `docs/FIDELITY-AB.md` and `docs/PERF-INTRO-AB.md` show run-to-run/warm-cache drift of several fps
  in identical baseline runs (intro 44.0 -> 51.1 fps in one session; tutorial 51.15 -> 56.30 in
  another). Small single-run deltas are not evidence.
- In `PERF-INTRO-AB.md` the only switch with runtime activity (`KYTY_TC_BARRIER_NARROW`) gained
  +1.5 fps intro / +2.95 fps tutorial against a pooled baseline whose own repeats differed by
  up to 5 fps; that is within noise and weakens a barrier on AMD. No switch there is supported for
  shipping.
- `gpu-gap` attribution caveats (`docs/PERFORMANCE-NEXT.md` §0.2): the gap is charged to the later
  command buffer's submit cause, and presentation runs on its own scheduler on the same queue
  (`SRC/src/graphics/presentation/window/swapchain.cpp:804,844`), so its GPU work can appear in
  render `gpu-gap` and is not in `gpu-busy`.

Therefore the useful target is the intro's **tail / CPU frame budget**, measured with `fl`, `tl`,
`tl cpx`, draw counts, `p95` and slow-frame share — not just the interval-average `gpu-busy`.

## 3. Where the gap can come from (source mechanics and evidence)

### 3.1 Draw/dispatch recording and submission on `Thread_Gpu`

Mechanics:

- Guest PM4 is processed on `Thread_Gpu` (`GuestGpu::ThreadRun`, `SRC/src/graphics/guest_gpu/graphicsRun.cpp:1745+`;
  `GuestGpu::Process` around `:2100`; `CommandProcessor::Process` / `ProcessPm4`).
- A draw enters `RenderExecutor::DrawIndex` (`SRC/src/graphics/host_gpu/renderer/renderDraw.cpp:7044`)
  or `DrawAuto` (`:7219`), resolves state/targets/pipeline/bindings and records in
  `ExecutePreparedDraw` (`:5738`); empty draws and skipped shadow-atlas draws return early
  (`:7067`, `:7015`).
- A compute dispatch enters `RenderExecutor::DispatchDirect` (`SRC/src/graphics/host_gpu/renderer/renderCompute.cpp:2443`)
  or `DispatchIndirect` (`:3157`).
- Per-draw CPU cost from the lab's Tracy capture (`SRC/ufc6/lab/gpu-thread-attack/01-hot-path.md`,
  `03-threading.md`): about **3.3 us/draw on `Thread_Gpu`**, of which ~2.6-2.7 us is GPU-only
  renderer zones and ~2.05 us is the four memoized hot-path zones; `CpOpDispatchDirect` was
  ~1.90 us/dispatch in that capture (documented as inflated by Tracy zones in `04-pm4-and-skips.md`).
  That capture is from a different route/build; it establishes magnitude, not the intro count.
- Deferred recording (`CommandStream`) is active by default: `m_async_submit` is on and a stream is
  created when `CommandRecordingDeferred()` is true (`commandScheduler.cpp:1312-1319`,
  `commandHooks.cpp:1663-1668`). `KYTY_RECORD_THREAD=0` removes the stream and moves recording to
  the producer; measured in `docs/PERF-AB-RESULTS.md` (C1): intro -2.4 fps, tutorial -6.6 fps,
  `gpu-gap` +0.3/+1.6 ms. Deferred recording is helping; do not disable it.
- `KYTY_LATE_UPLOAD_JOIN=1` is shipped (`jogar.ps1:222-241`); it moves `JoinAsyncUploads()` from
  the GPU thread to the submit thread (`commandScheduler.cpp:1082-1100,1111-1122`).

Evidence / verdict:

- If the intro renders ~1,000-1,500 draws/frame, 3.3 us/draw is already ~3.3-5.0 ms of CPU time,
  matching the gap. If it renders ~2,300+ draws (crowd-on lab count), CPU recording alone exceeds
  the gap. This is the most plausible generic explanation, but it is **not measured for the intro**.
- If diagnostics show `Thread_Gpu` cycles near the full frame and `tl cpx` dominated by
  draw/dispatch/other, PR #2615 will not help; the low-risk micro-fixes in the lab notes
  (`gpu-thread-attack/01-hot-path.md` findings 1/2/3/5) total only ~0.07-0.15 us/draw
  (~2-5%), not enough to close 4-5 ms. Larger changes (`fork draws`, `drawForker`, split worker)
  are outside "low-risk" and untested on AMD.

### 3.2 Slice deferral and submit pacing (`KYTY_SUBMIT_MIN_INTERVAL_US`, `KYTY_SLICE_FLUSH_DEFER`, `KYTY_GPU_IDLE_KICK`)

Mechanics:

- `KYTY_SUBMIT_MIN_INTERVAL_US` (`SRC/src/graphics/guest_gpu/graphicsRun.cpp:2040-2059`) defers
  completed guest submissions while the last host submit is younger than the interval; shipped
  `1000` us (`REPO/jogar.ps1:216`; code default 0). The comment notes the title submits ~50 command
  buffers per frame and each new tick costs the CP ~0.1 ms in revalidation.
- `FlushSlice` (`graphicsRun.cpp:2077-2098`) decides deferral:
  - complete submission: `SubmitDeferAllowed(micros) && !scheduler.IsFree(tick - 1)` (unless the
    `idleflush` A/B is off). So a completed submission already submits when the host GPU is free;
  - incomplete slice stopped at a wait: `SliceFlushDeferEnabled()` (default on; title profile sets
    `1` at `SRC/src/main.cpp:376`) and, with `KYTY_GPU_IDLE_KICK`, only when the GPU is not free
    (`graphicsRun.cpp:2031-2040,2087-2090`).
- `KYTY_GPU_IDLE_KICK=1` (`graphicsRun.cpp:2061-2075`) also kicks an open non-rendering command
  buffer mid-submission once the GPU is idle and >=250 us since the last submit, in the split-worker
  `DispatchIndirect` execute path (`graphicsRun.cpp:394-400`) and in
  `CommandProcessor::DispatchIndirect` (`graphicsRun.cpp:3704-3711`). It is not shipped.
- `ThreadRun` submits a deferred slice end before going idle (`graphicsRun.cpp:1780-1790`).
- `CommandScheduler::SubmitOpen` (`commandScheduler.cpp:1105-1265`) hands jobs to the async submit
  stream or submit queue; `QueueSubmit` (`:1266-1310`) takes `graphics.queue_mutex` only around
  `vkQueueSubmit` and does not drain the stream when `m_async_submit` is true.

Evidence / verdict:

- The 2026-10-18 title profile note (`SRC/src/main.cpp:372-377`) records slice deferral taking
  61 -> 53 submits and 29.1 -> 28.3 ms/frame in a heavy run. That is a useful default, but it can
  leave an incomplete slice unsubmitted while the GPU is already idle — exactly an intro-style
  gap. `KYTY_GPU_IDLE_KICK=1` is the intended guard and is the cheapest intro experiment.
- Risk: lowering the interval to 0 may increase submit count and CP revalidation CPU; raising it
  to 3000 may increase GPU idle. Test both directions with the in-run A/B switch
  (`KYTY_DEBUG_AB=submitdefer`, `KYTY_SUBMIT_MIN_INTERVAL_AB_OFF_US=0` or `3000`,
  `KYTY_DEBUG_AB_SECONDS=10`) so host drift is reduced.

### 3.3 `FlipQueue` wait and `SendCommandSync` head-of-line blocking (PR #2615)

Mechanics:

- `CommandProcessor::WaitFlipDone` (`graphicsRun.cpp:3740-3746`), reached from PM4 packet
  `0xc0051018` (`CpOpWaitFlipDone`, `SRC/src/graphics/guest_gpu/command_processor/pm4Handlers.cpp:2868-2877`),
  calls `RenderContext::GetVideoOut().WaitFlipDone` -> `FlipQueue::Wait`
  (`SRC/src/graphics/presentation/videoOut.cpp:1461-1470`). `Wait` blocks on `m_done_cond_var`
  while the request is not complete. There is no command pumping and no timeline-idle line.
- `PrepareVideoOutFlip` (`SRC/src/graphics/host_gpu/renderer/sync.cpp:161-183`) calls
  `WaitForSubmitSlot` only when the 16-entry flip queue is full
  (`videoOut.cpp:1366-1377`). The queue-full loop does print `tl idle`, but also does not pump
  `GuestGpu` commands.
- `GuestGpu::SendCommand` (`graphicsRun.cpp:723-734`) pushes work and signals `m_work_available`,
  waking `ThreadRun` only when it is in its own idle wait. It does **not** wake `FlipQueue::Wait`.
  `SendCommandSync` (`graphicsRun.cpp:754-766`) is used by:
  - `RenderContext::UnmapMemory` (`renderContext.cpp:314`);
  - `BufferCache::ReadMemoryAsync` (`SRC/src/graphics/host_gpu/renderer/cache/bufferCache.cpp:1710+`,
    `SendCommandSync` inside around `:1730`);
  - `TextureCache` page/upload handling (`SRC/src/graphics/host_gpu/renderer/cache/textureCache.cpp:4772`).
  A worker thread therefore blocks until `Thread_Gpu` drains the command. If `Thread_Gpu` is
  sleeping in `FlipQueue::Wait`, that wait lasts until the next flip completion/present, up to one
  vblank interval (~16.7 ms at 60 Hz). This is exactly upstream PR #2615
  ("graphics: drain GPU commands while waiting in FlipQueue", `KytyPS5/KytyPS5#2615`,
  `REPO/docs/UPSTREAM-RADAR.md:94`, `REPO/docs/TEXTURE-READBACK-ANALYSIS.md:197`).
- Our tree differs from the PR's base: `RenderContext::GetVideoOut()` returns a reference and
  asserts non-null (`renderContext.cpp:82-85`, `renderContext.h:47`), `GuestGpu::ProcessCommands`
  is private (`graphicsRun.h:98`), and there is no `NotifyGpuCommandQueued` on `VideoOutDriver`
  or `FlipQueue`.

Evidence / verdict:

- No published run shows whether the intro executes `R_WAIT_FLIP_DONE` or saturates the flip queue.
  If neither happens, this patch is a no-op for the intro (and harmless for fights).
- If it does happen, the patch removes a real up-to-vblank stall for unmaps/readbacks that are
  otherwise unrelated to rendering. It does not reduce per-draw recording cost or GPU work.
- This is the best low-risk targeted code change; see §5.1 for the exact outline.

### 3.4 Unmap/readback drains

Mechanics:

- `RenderContext::UnmapMemory` (`SRC/src/graphics/host_gpu/renderer/renderContext.cpp:194-315`)
  runs on the GPU thread through `SendCommandSync`.
- Shipped `KYTY_UNMAP_SKIP_DRAIN=1` (`jogar.ps1:222-241`, `profiles/default-07.ufcprofile.json:83`)
  skips the drain for memory no cached buffer/image owns (`renderContext.cpp:180-192,219-220`).
- Shipped `KYTY_UNMAP_DRAIN_NEEDED=3` (`jogar.ps1:217`; code default 0) implements rule 3
  (`renderContext.cpp:222-300`): a cached unmap waits only for (a) an image download or pending
  EOP label, or (b) the in-flight tick of GPU-written buffer bytes; GPU-written images are dropped
  without a download; otherwise it joins async uploads and invalidates. It logs `unmap-wait`
  every 2000 cached unmaps. When `rule_on` is false it falls back to the old full
  `Finish()` + `WaitPriorityOperations` drain (`renderContext.cpp:301-310`).
- Readback queue switches are on (`KYTY_READBACK_QUEUE`, `KYTY_DEFER_DIRTY_READS`,
  `KYTY_GPU_READ_QUEUE`, `KYTY_GPU_DIRTY_TRACK`; `jogar.ps1:222-241`); queued readbacks use
  `BufferCache::ReadMemoryAsync` and `SendCommandSync` for the GPU-thread side.
- `RenderContext::RunGarbageCollector` (`renderContext.cpp:605-632`) processes the fault buffer on
  flips only when `on_flip` or `KYTY_FAULT_SCAN_GPU_FLIP=1`; the comment notes UFC 6 makes no CPU
  flips, so without that switch `ProcessFaultBuffer` is skipped and only `PopPendingOperations`
  runs. This is a separate possible source of delayed work, not a drain; verify its counters
  before touching it.

Evidence / verdict:

- Lab result (`SRC/ufc6/lab/HANDOFF.md:294`): unmap rule ON vs OFF in a 1440p fight was neutral
  (-0.18 fps); the gap attributable to unmap was only ~0.07-0.15 ms/frame, and the larger
  "full-drain" number was CPU wait hidden behind a GPU-bound frame. Rule 3 was introduced because
  unconditional drains cost 3-5 ms/frame in fights.
- In a CPU-bound intro a drain that is hidden by GPU work in a fight could be exposed, but there
  is no evidence of frequent cached unmaps in the intro. Weakening rule 3 further has a known
  correctness cost: PR #2886 documents that GPU-written images are dropped on unmap without
  download (`REPO/docs/TEXTURE-READBACK-ANALYSIS.md:185-190`).
- Verdict: keep `UNMAP_SKIP_DRAIN=1` + `NEEDED=3`; use the `unmap-wait`/`unmap-drain` counters to
  decide. If unmaps are frequent and the queue is the issue, PR #2615 (§5.1) is the safer fix.

### 3.5 FSR/upscaler stream drain

Mechanics:

- `RenderPssr::ProcessPssr` drains deferred recording before letting an external runtime record
  into the command buffer: `DrainGpuThreadCommands()` at `SRC/src/graphics/host_gpu/renderer/renderPssr.cpp:490,692,766,930,996`.
  `DrainGpuThreadCommands` is `BeforeDirect()` (`commandHooks.cpp:1715-1717,556-560`), which runs
  `CommandStream::Impl::Drain()` (`commandHooks.cpp:574-590`), an unbounded `_mm_pause` spin until
  the consumer catches up.
- `KYTY_UPSCALER_BARRIER_MERGE=1` (`renderPssr.cpp:101-116`) merges 4-5 pre-upscaler barriers and
  omits the post barrier; it does **not** remove the drain at `:996`. It also marks `Zone::Blit`
  so FSR time becomes visible.
- `docs/PERF-AB-RESULTS.md` reports no `FSR inputs:`/upscaler-request markers in the tested route;
  D1 (`MERGE=1`) matched FORCE within noise and emitted no merge marker. The 0.7 -> 1080p upscale
  in that route appears to come from the game's own path, not `renderPssr.cpp`.

Evidence / verdict:

- Check the current intro log for `FSR inputs:`, `FSR:`, `upscaler-barrier-merge: ON` before
  attributing anything to FSR. If absent, ignore this path.
- If present in the intro, the low-risk env switch `KYTY_UPSCALER_BARRIER_MERGE=1` reduces barrier
  count but leaves the drain; the targeted fix is to record `Fsr::Dispatch` through the consumer
  stream (`ReserveRecordedCall`/`CommitRecordedCall`, `commandHooks.cpp:1719-1740`) or a targeted
  drain, which is medium risk and outside the low-risk first step.

### 3.6 Present path, vblank pacing and queue lock

Mechanics:

- The PPSA23566 title profile sets `KYTY_PRESENT_WHEN_READY=1` by default
  (`SRC/src/main.cpp:346`; `videoOut.cpp:898-975`). The present thread wakes at the refresh period,
  polls up to 250 us while waiting, and presents a finished frame when ready but not sooner than
  `interval * refresh` spacing (16.67 ms at 60 Hz, `flip_rate=0`). `KYTY_PRESENT_WHEN_READY=0`
  disables the early poll and uses the vblank-aligned path.
- AMD proprietary drivers remap `Mailbox` to `Fifo` (`swapchain.cpp:965-981`); shipped fullscreen
  runs log `present mode: Fifo`.
- `Swapchain::Present` holds `graphics.queue_mutex` across `vkQueuePresentKHR`
  (`swapchain.cpp:1745-1805`, lock at `:1794`). `CommandScheduler::QueueSubmit` takes the same
  mutex around `vkQueueSubmit` (`commandScheduler.cpp:1266-1310`). The present scheduler is a
  separate `CommandScheduler` on the same graphics queue (`swapchain.cpp:804,844`), so its GPU
  work is not in render `gpu-busy`.
- `KYTY_MAX_FRAMES_AHEAD` is off by default (`videoOut.cpp:1030-1046`); `--gpu-frames-ahead` in
  `jogar.ps1` is parsed but has no callers (`docs/PERFORMANCE-NEXT.md` §2.4).

Evidence / verdict:

- `queue-lock-wait` rows in `drain-stats` and `tl wait` would show queue-lock contention; p50
  16-17 ms with p95 28-29 ms is consistent with frames occasionally finishing just after the
  deadline and waiting a full vblank.
- `KYTY_PRESENT_WHEN_READY=0` is worth a diagnostic A/B but must not become a default without
  evidence: the title profile comment says the setting was added deliberately because frames
  around 29 ms otherwise waited for the second vblank (31 -> 33.5 fps; `main.cpp:339-346`), and
  the comment at `videoOut.cpp:898-901` warns about game-speed/pace effects when frames run off
  the vblank grid. Watch `game-time%` and pacing, not just fps.
- No low-risk code change is proposed here. A dedicated present queue / avoiding `queue_mutex`
  around presentation is larger (Womack v1.3.5 adds `KYTY_PRESENT_OWN_QUEUE`, untested on AMD,
  not in this source tree).

### 3.7 Crowd draw cost

Current shipped state:

- `REPO/ufc6-visual-01.004.json` enables `No crowd + no crowd animation (most FPS)`
  (`REPO/ufc6-visual-01.004.json:211-241`): branch patches at `0x04A14A45`, `0x04A1540B`,
  `0x04A1581C`, `0x04A1731C` (`0F 84` -> `90 E9`) and an early `ret` (`48` -> `C3`) at
  `0x04A1E9A0`. `jogar.ps1:130,139,297` always passes the shipped visual preset; a scratch copy
  is needed to test crowd enabled.
- The mod is present in all three shipped visual presets. `ufc6-perf-01.004.json` has the same
  five crowd bytes (`REPO/ufc6-perf-01.004.json:1-35`).

Measured cost when crowd is enabled (different lab env: 1440p, fullshadows, `replace`):

- `SRC/ufc6/lab/HANDOFF.md` entries 164/167/102: crowd-on vs no-crowd fight: ~45.8 -> ~41.5 fps
  (~-4.3 fps), `gpu-busy` 21.3-23.1 vs ~19.4 ms/frame, draws/frame ~3750 vs ~2400
  (**+1350 draws/frame**, ~+56%). Nsight crowd trace: ~2.3 ms/frame total crowd cost; verified
  breakdown: ~1.3-1.4 ms real GPU cost, ~50% emulator BDA overhead in crowd VS
  `52b4cf2e`/`2ecbace3` (`FLAT_LOAD_DWORDX3` off SRT `s12:s13`), ~50% real crowd draws
  (`0aabe032` motion vectors, `4786e2d1`/`806d8cdf` G-buffer); the `9489de35` 1.26 ms was an
  Nsight range artifact, real ~0.007 ms.
- At ~3.3 us CPU per draw, +1350 draws/frame is roughly **+4.5 ms CPU/frame** on top of the base
  draw submission. If those draws were live in the intro, they alone could account for the gap.
- `REPO/docs/FIDELITY-MAX-PLAN.md` lists crowd as OFF by default and restoring it at ~-2 to
  -4 fps at 0.7 scale (~-4.3 fps in the 1440p lab reference); `REPO/docs/FIDELITY-AB.md` did not
  test crowd restoration.

The unresolved part:

- `REPO/docs/PERFORMANCE-NEXT.md` §5 and `REPO/docs/ROADMAP.md` item 1 state that the shipped
  patch's early `ret` is at `0x4A1E9A0`, `0x4F0` bytes **after** job entry `0x4A1E4B0`; the first
  `0x4F0` bytes still run. Replacing entry `0x4A1E4B0` with `ret` crashed, and the root-join
  bypass at `0x4A20450` did nothing. `ROADMAP.md` therefore calls crowd ES draw batches
  (`crowdEsDrawBatchPerView` indirect draws inside `0x4A1E4B0`) the biggest GPU/CPU target.
  Whether the shipped patch still emits some crowd draws (or only suppresses the visible ones)
  is **not established**; the published runs did not capture draw counts with the mod disabled.
- Therefore do not claim crowd is the intro cause. First prove it: capture `fl` draw counts and
  `KYTY_PIPELINE_COST_MAP`/`game-draw` rows with the shipped JSON, and with a scratch copy with
  only the crowd mod disabled, using the same replay and warm cache. If draw counts and `0x4A1E4B0`
  cost do not change, the shipped patch already suppresses the batches and crowd is not a lever for
  the shipped intro.
- If residual batches are proven live (and only then): patch the inner per-view batch count/leaf
  call inside `0x4A1E4B0..0x4A1E9A0` via a scratch `--game-patch` JSON with exact `off`/`on` bytes.
  Do not use `ret` at `0x4A1E4B0` or `0x4A20450` (crashed/no effect), do not skip
  `0df40019`/`5429ea1e` (breaks hair/lighting), and do not add intro-only shader skips (freezes the
  title transition). This is guest patching/REA work (1-2 days + visual validation), not an engine
  low-risk patch; it cannot improve the shipped default if the mod is already active.

### 3.8 Other factors already in the shipped profile

- `KYTY_EOP_IRQ_AT_CP=1` is set by the PPSA23566 title profile (`SRC/src/main.cpp:419-424`;
  `SRC/src/graphics/host_gpu/renderer/sync.cpp:238-282`). Its comment records that at GPU-completion
  the title's next frame could not start before the previous GPU tail (~5 ms, Tracy `tracy1`);
  with it the CP triggers the end-of-pipe interrupt early. If a log prints
  `KYTY_EOP_IRQ_AT_CP ignored: KYTY_EOP_LABEL_AT_GPU ...`, that is a configuration problem;
  `KYTY_EOP_LABEL_AT_GPU` is not shipped.
- `KYTY_SHADOW_INTERVAL=2` (`jogar.ps1:218`) skips the >=4096 depth-only shadow atlas on alternate
  frames (`renderDraw.cpp:7015-7041`). This changes GPU load per frame and can make frame timing
  alternate; it is already the shipped tradeoff (interval 1 cost ~-4 fps tutorial, interval 2
  ~-1.6 to -2.5 fps; `docs/REA-RENDER-ANALYSIS.md` §9). Not a new lever.
- `KYTY_GC_DIRTY_INTERVAL=30` (`jogar.ps1:219`) and `KYTY_FAULT_SCAN_GPU_FLIP` defaults are existing
  settings; do not change them without counters.

## 4. Env switches relevant to this investigation

Shipped values are from `REPO/jogar.ps1:193-243` and the PPSA23566 title profile in
`SRC/src/main.cpp:334-430`. "Title default" means the emulator sets it if the environment does not
already define it.

| Switch | Source location | Shipped / default | Notes for intro |
|---|---|---|---|
| `KYTY_SUBMIT_MIN_INTERVAL_US` | `graphicsRun.cpp:2040-2059` | shipped `1000`; code default 0 | Coalesces completed guest submissions up to 1 ms while GPU busy. Jogar overwrites an outer value; use `KYTY_DEBUG_AB=submitdefer` + `KYTY_SUBMIT_MIN_INTERVAL_AB_OFF_US` for in-run A/B, or a scratch wrapper/direct exe. |
| `KYTY_SUBMIT_MIN_INTERVAL_AB_OFF_US` | `graphicsRun.cpp:2050-2054` | unset (0) | Off-window interval for `submitdefer` A/B (e.g. 0 vs 1000, or 3000 vs 1000). |
| `KYTY_GPU_IDLE_KICK` | `graphicsRun.cpp:2061-2075,394-400,3704-3711` | off; not shipped | Never defer an incomplete slice when GPU is free; kick an open non-rendering buffer when GPU idle and >=250 us since submit. Low-risk experiment; may increase submit count. |
| `KYTY_SLICE_FLUSH_DEFER` | `graphicsRun.cpp:2026-2040`; title default `1` at `main.cpp:376` | on | Defers slices stopped at waits; default already on. Setting `0` may submit more, likely worse; do not ship a change without A/B. |
| `KYTY_PRESENT_WHEN_READY` | `videoOut.cpp:898-975`; title default `1` at `main.cpp:346` | on | `0` uses vblank-aligned flip instead of early present/poll. Diagnostic A/B only; may restore 30 fps second-vblank wait and change pace/game-time. |
| `KYTY_RECORD_THREAD` | `commandHooks.cpp:1663-1668`; default from Config | on | `0` disables deferred stream; measured regression in intro/tutorial (`PERF-AB-RESULTS.md` C1). Keep on. |
| `KYTY_LATE_UPLOAD_JOIN` | `commandScheduler.cpp:1082-1100,1111-1122`; `jogar.ps1:239` | on | Submit thread joins uploads; GPU thread avoided spin at submits. Keep on. |
| `KYTY_UPSCALER_BARRIER_MERGE` | `renderPssr.cpp:101-116`; FSR path `:941-1000` | off | No-op unless FSR request fires; does not remove the drain at `:996`. D1 flat (`PERF-AB-RESULTS.md`). |
| `KYTY_UPSCALER_BARRIER_NARROW` | `renderPssr.cpp:89-99`; `jogar.ps1:241` | `0` | Barrier weakening on AMD; keep off. |
| `KYTY_THREADCOUNT_MERGE` | `renderCompute.cpp:1684-1697`; portability `portability.cpp:49` | `1` via `jogar.ps1:228`; active under FORCE | Thread-count pass on chain handle; requires `KYTY_COMPUTE_CHAIN` and is NvidiaOnly-gated unless FORCE/aggressive. |
| `KYTY_THREADCOUNT_CPU` | `graphicsRun.cpp:3610-3619` | `1` (`jogar.ps1:228`) | Reads thread-count args on CPU when page is GPU-clean, dispatches directly. |
| `KYTY_THREADCOUNT_BATCH` | `renderCompute.cpp:1699-1734,3428+` | `1` (`jogar.ps1:230`) | Defers consecutive chained thread-count indirect dispatches. Logs `threadcount-batch: deferred 0 of 50000` on the tested route (`PERF-INTRO-AB.md`), so currently inert there. |
| `KYTY_THREADCOUNT_BATCH_TRUST_CHAIN` | `renderCompute.cpp:1874-1890` | `1` (`jogar.ps1:230`) | Allows deferring untracked-write chains (only with BATCH). |
| `KYTY_THREADCOUNT_BARRIER_COALESCE` | `renderCompute.cpp:1736-1750` | off | Only inside deferred batch; no-op when `deferred 0 of 50000`. Tested no-op (`PERF-INTRO-AB.md`). |
| `KYTY_TC_IN_CHAIN` | `renderCompute.cpp:1623-1631,3386-3406`; `dispatchThreadGroups.cpp:43-52` | off | Skip thread-count pre-barrier when args already visible. No runtime marker in tested route; gain unverified (within noise). |
| `KYTY_TC_BARRIER_NARROW` | `renderCompute.cpp:1634-1642,3518-3548`; `dispatchThreadGroups.cpp:33-41` | off | Narrows indirect-args barrier; active 96,499 times in tested route but delta within baseline swing and weakens AMD barrier. Keep off. |
| `KYTY_UNMAP_SKIP_DRAIN` | `renderContext.cpp:180-192` | `1` (`jogar.ps1:222`) | Skips drain for uncached unmap ranges. Keep on. |
| `KYTY_UNMAP_DRAIN_NEEDED` | `renderContext.cpp:222-300` | `3` (`jogar.ps1:217`; code default 0) | Rule 3 only waits for image downloads/labels + in-flight GPU-written buffer ticks; keep unless counters show a problem. |
| `KYTY_SHADOW_INTERVAL` | `renderDraw.cpp:7015-7041` (`SkipShadowAtlasDraw`) | `2` (`jogar.ps1:218`) | Alternate-frame 4096+ shadow atlas; GPU load/pacing tradeoff already shipped. |
| `KYTY_GC_DIRTY_INTERVAL` | `SRC/src/graphics/host_gpu/renderer/cache/bufferCache.cpp:4864-4875`; `jogar.ps1:219` | `30` | Aggressive GC pass cadence in presented frames; existing setting, not a target here. |
| `KYTY_EOP_IRQ_AT_CP` | `sync.cpp:238-282`; title default `1` at `main.cpp:423-424` | on | End-of-pipe interrupts at CP time; already mitigates the ~5 ms GPU-tail handoff. Check for `ignored` log. |

Diagnostics (all off by default; use one or two per run, because several cannot coexist):

| Switch | Location | What it gives |
|---|---|---|
| `KYTY_FRAME_LOG=1` | `drainStats.h:196`; `drainStats.cpp:968` | `fl` per game frame: Thread_Gpu cycles used/passed, draws, dispatches, upload-join, full-drain, tick/priority/blocked wait, idle, drain count; `fg` GPU busy/span; `fp` present. |
| `KYTY_DEBUG_CP_SPLIT_STATS=1` | `drainStats.h:205-211` | `tl cpx` TSC ticks per frame in draw/dispatch/other and between handlers. |
| `KYTY_DEBUG_GPU_TIMELINE=<start>:<sec>` + `--drain-stats` | `drainStats.h:286`; `drainStats.cpp:1298` | `tl` handover/GPU start/end, `tl wait`, `tl idle`; pair with `KYTY_DEBUG_QUEUE_SYNC=1` for `tl qs`. |
| `KYTY_DEBUG_QUEUES=1` | `graphicsRun.cpp:1758-1761` | Every 5 s per queue: completed/blocked/pending and blocked packet (WAIT_REG_MEM op/address/value). |
| `KYTY_DEBUG_STREAM_STATS=1` | `commandHooks.cpp:1786-1808` | `command-stream:` packets/s, MB/s, wakes/s, drains/s, sleeps/s, direct/s. |
| `KYTY_DEBUG_LATENCY=1` | `videoOut.cpp:1020-1027,1505-1571` | Per-window p50/p95/max pad->submit, submit->gpu, gpu->done, done->present, queued ahead. |
| `KYTY_DEBUG_PACING=1` | `videoOut.cpp:1474-1500` | Flip interval mean/deviation/min/median/max every 120 flips. |
| `KYTY_DEBUG_DRAW_STATS=1` | `renderDraw.cpp:196-200` | Draws/s, render restarts. |
| `KYTY_DEBUG_DRAW_PHASES=all` or `<pixel hash>` | `debug.h:213-239`; `debug.cpp:632-641` | Per-phase CPU time (setup, programs, targets, bindings, commit, record) for all/hash-selected draws; heavy, use for a short window/one run. |
| `KYTY_DEBUG_BARRIER_SOURCES=1` | `drainStats.h:222` | Barrier sources/stage masks; shows whether render passes/barriers are a problem. |
| `KYTY_GPU_ZONES=1` or `KYTY_GPU_ZONES_SAMPLE=30` | `commandScheduler.cpp:1322-1366` | GPU zones per shader/draw/area; sampled variant is low overhead; do not combine with `KYTY_PIPELINE_COST_MAP`. |
| `KYTY_PIPELINE_COST_MAP=<csv>` | `commandScheduler.cpp:1330-1352` | Per-pipeline calls/frame, gpu ms/frame, replaced flag; separate run. |
| `KYTY_THREAD_CPU_LOG=1` | `performanceOverlay.cpp:193-260` | Process CPU and busiest host threads every 5 s; identifies Thread_Gpu vs Present vs submit thread. |
| `KYTY_DEBUG_SHADER_ACTIVITY=1` | `debug.cpp:787-808` | First use / re-use of each shader after 3 s; useful for intro/crowd shader hashes. |
| `KYTY_DEBUG_UNMAP_TEST=<n>` | `renderContext.cpp:317+` | Synthetic unmaps for replay/verification; diagnostic only. |
| `KYTY_DEBUG_AB`, `KYTY_DEBUG_AB_SECONDS`, `KYTY_DEBUG_AB_OFF_FILE`, `KYTY_DEBUG_AB_OFF` | `debug.cpp:914-968` | In-run alternating A/B. Relevant feature names: `submitdefer`, `idleflush`, `unmapdrain`, `slicedefer`, `faultflip`, `pending`, `prioritywait`, `chain`, `pipechain`, `cxhash`, `computechain`, `skipshaders`. Requires a triggering condition (`KYTY_DEBUG_AB_SECONDS`, `KYTY_DEBUG_AB_OFF_FILE`, or a draw-phase hash). |
| `KYTY_DEBUG_SKIP_SHADERS` / `_LIVE` / `_FILE` | `debug.cpp:707-890` | Upper-bound skip probe only; **never** a shipping fix; full 64-bit hashes needed outside bisect. Do not add intro skips (title transition freeze). |
| `KYTY_DEBUG_READBACK_AGE`, `KYTY_DEBUG_EOP_LABEL_DRAIN`, `KYTY_DEBUG_FULL_BARRIERS`, `KYTY_DEBUG_GLOBAL_BARRIER_COUNT` | `debug.cpp`, `drainStats*/graphicsRun` | Optional diagnostics for readback/drain/barrier questions; heavy or slow; use only when their subsystem is suspected. |

## 5. Proposed changes, in order

### 5.1 P1 — narrow port of PR #2615: pump `GuestGpu` commands while waiting in `FlipQueue`

Goal: when `Thread_Gpu` is blocked in `FlipQueue::Wait` (from PM4 `R_WAIT_FLIP_DONE`) or
`FlipQueue::WaitForSubmitSlot` (16-deep queue), it must not leave worker-thread `SendCommandSync`
work (unmap, readback, texture page) queued until the next flip/vblank. This is the same intent as
upstream PR #2615, adapted to this tree's API (which differs; see `REPO/docs/TEXTURE-READBACK-ANALYSIS.md:197`).

Patch outline (only if the diagnostics in §6 show the wait path is exercised; otherwise do not
carry the complexity):

1. `SRC/src/graphics/guest_gpu/graphicsRun.h`:
   - move `void ProcessCommands();` to public (or add a public `DrainCommands()` wrapper), and add
     `[[nodiscard]] bool HasPendingCommands() const noexcept;` (`m_pending_commands` is already
     atomic; `graphicsRun.cpp:736-738`).
2. `SRC/src/graphics/guest_gpu/graphicsRun.cpp`:
   - implement `HasPendingCommands() { return m_pending_commands.load(std::memory_order_acquire) != 0; }`;
   - in `GuestGpu::SendCommand` (`:723-734`), after the queue-lock block ends, notify video-out if
     present:
     ```cpp
     if (auto* video_out = m_renderer.GetVideoOutIfPresent(); video_out != nullptr) {
         video_out->NotifyGpuCommandQueued();
     }
     ```
     Do not call while holding `m_queue_mutex`.
3. `SRC/src/graphics/host_gpu/renderer/renderContext.h/.cpp`:
   - add `[[nodiscard]] VideoOut::VideoOutDriver* GetVideoOutIfPresent() const noexcept { return m_video_out; }`
     next to the existing `GetVideoOut()` (`renderContext.cpp:82-85`) rather than changing the
     reference API used by 9 call sites; avoids touching sync/flip APIs.
4. `SRC/src/graphics/presentation/videoOut.h/.cpp`:
   - `FlipQueue`: add `void NotifyGpuCommandQueued();`; in `WaitForSubmitSlot` (`:1366-1377`) and
     `Wait` (`:1461-1470`), inside the loop before blocking:
     ```cpp
     if (Libs::Graphics::GuestGpu::IsGpuThread() &&
         m_presenter.Renderer().GetGpu().HasPendingCommands()) {
         m_mutex.Unlock();
         m_presenter.Renderer().GetGpu().ProcessCommands();
         m_mutex.Lock();
         continue;
     }
     ```
     Keep the condition re-check after re-locking. `NotifyGpuCommandQueued()` takes `m_mutex`,
     signals `m_done_cond_var` and `m_submit_slot_cond_var` (not `m_submit_cond_var`, which is for
     a flip request, not a GPU-thread command).
   - `VideoOutDriver`: add `void NotifyGpuCommandQueued();` forwarding to `m_impl->GetFlipQueue()`.
5. Optional low-noise instrumentation in the same patch: a `KYTY_DEBUG_FLIP_WAIT=1` static in
   `FlipQueue::Wait`/`WaitForSubmitSlot` counting wait entries, total wait time, and pumped
   commands, printed every ~5 s. This is how we prove the patch is even on the intro path. Also
   add a counter/line in `CommandProcessor::WaitFlipDone` (`graphicsRun.cpp:3740`) if the PM4
   packet itself is the unknown.

Why low risk: it adds one `std::atomic` load and one mutex/condition-variable signal per
`SendCommand` (worker-thread path), and a pending-command check only while the GPU thread is
already waiting in a flip queue call. It makes no visual/output change, does not change submit
order of rendering, and does not alter fights unless they also block in those waits (then it
removes the same head-of-line stall, not adds work).

Residual risks: reentrancy (only pump when `GuestGpu::IsGpuThread()`, never hold
`FlipQueue::m_mutex` across `ProcessCommands`); a queued command callback that itself calls into
`FlipQueue` could re-enter, so audit `UnmapMemory`, `ReadMemoryAsync`, `TextureCache` callbacks;
lost wakeup between `HasPendingCommands()` and condition wait (the `SendCommand` notification and
the re-check under `m_mutex` must order correctly; add a stress test with concurrent unmaps);
shutdown/null video-out (`GetVideoOutIfPresent` handles it). If any of these cannot be verified,
drop the `WaitForSubmitSlot` part first (the 16-entry queue is rarely full) and keep `Wait`.

### 5.2 P1 — no-code experiments before editing

1. `KYTY_GPU_IDLE_KICK=1` on top of the shipped environment. If intro gap drops and p95 improves
   without exhausting CPU (watch `thread-cpu` and submits), this is a one-line default candidate;
   verify fights are unchanged.
2. In-run submit-interval A/B:
   - `KYTY_DEBUG_AB=submitdefer`, `KYTY_DEBUG_AB_SECONDS=10`, `KYTY_SUBMIT_MIN_INTERVAL_AB_OFF_US=0`
     (1000 us vs 0); repeat with `=3000` (1000 vs 3000). This does not require editing `jogar.ps1`,
     which overwrites `KYTY_SUBMIT_MIN_INTERVAL_US`. Compare alternating windows, not whole-run
     averages.
3. `KYTY_PRESENT_WHEN_READY=0` as a diagnostic only; also inspect `queue-lock-wait` and
   `KYTY_DEBUG_LATENCY`/`PACING` before considering any present-path code.
4. Do not change `KYTY_UNMAP_*`, `KYTY_THREADCOUNT_*`, `KYTY_TC_*`, `KYTY_RECORD_THREAD`, or
   `KYTY_UPSCALER_BARRIER_MERGE` defaults from this evidence.

### 5.3 P2 — only when diagnostics prove the specific cost

- **CPU recording dominant (`Thread_Gpu` full, `tl cpx` draw/dispatch):** apply the small,
  low-risk hit-path cleanups from `SRC/ufc6/lab/gpu-thread-attack/01-hot-path.md` (skip
  `ResetVertexInputInfo`/`ps_input_info = {}` on speculative hit, cache color export mapping,
  store depth view aspect on the binding, write `shader_data` in place). Expected ~0.07-0.15
  us/draw (2-5%) — measure; likely insufficient alone. Bigger options (multi-thread draw
  preparation / Womack `drawForker`, split worker) are high-risk and untested on AMD; not in this
  low-risk scope. Do not enable `KYTY_DRAW_MEMO=1` (tested regression: +1.79 ms gap, -2.64 fps,
  `HANDOFF.md:337`, `04-pm4-and-skips.md`). Do not enable `KYTY_CMD_SPLIT` (lab -5 fps).
- **FSR active (`FSR inputs:` present in intro):** record `Fsr::Dispatch` through the consumer
  stream or use a targeted drain at `renderPssr.cpp:996` instead of `DrainGpuThreadCommands()`.
  Medium risk (ordering with AMD runtime, context create/release at `:930`); keep
  `KYTY_UPSCALER_BARRIER_MERGE=1` separate and check `Zone::Blit`/fps. If no FSR marker, do nothing.
- **Unmap counters high in intro (`unmap-wait` image/label drains):** first apply §5.1; do not
  weaken rule 3 or force `NEEDED=0/1` (stale GPU-written images, PR #2886). If specific image
  downloads dominate, handle those images selectively rather than global drain removal.
- **Crowd proven live:** guest patch the inner batch count/leaf inside `0x4A1E4B0..0x4A1E9A0`
  through a scratch `--game-patch` JSON (exact bytes, reversible, 01.004.000 only). Do not patch
  function entry `0x4A1E4B0` or `0x4A20450` with `ret`; do not skip shaders. If the shipped crowd
  mod already removes the batches, leave it alone; restoring crowd is a fidelity choice with a
  measured ~-2 to -4 fps cost, not an intro fix.
- **Present queue contention (`queue-lock-wait` high):** consider a dedicated present queue or
  narrowing the `queue_mutex` hold; this is a larger change (Womack v1.3.5 `KYTY_PRESENT_OWN_QUEUE`
  is untested on AMD and not in this tree). Do not mix it into the first patch.

## 6. A/B validation plan

Use the same warm `_PipelineCache` snapshot copy per run, a fresh working directory outside
`REPO`, the existing replay route (`docs/PERF-INTRO-AB.md` method), 240 s per run, and the same
`jogar.ps1` baseline. Do not mix diagnostics that install competing GPU markers.

### Phase 0 — diagnose (one or two runs, no code changes)

Run 1 (low overhead, `--drain-stats` already on via `jogar.ps1`):

```
KYTY_FRAME_LOG=1
KYTY_DEBUG_CP_SPLIT_STATS=1
KYTY_DEBUG_GPU_TIMELINE=70:60          # adjust to land on intro; e.g. 80:30 plus 200:25
KYTY_DEBUG_QUEUE_SYNC=1
KYTY_DEBUG_STREAM_STATS=1
KYTY_DEBUG_LATENCY=1
KYTY_DEBUG_PACING=1
KYTY_DEBUG_DRAW_STATS=1
KYTY_THREAD_CPU_LOG=1
KYTY_DEBUG_BARRIER_SOURCES=1
KYTY_GPU_ZONES_SAMPLE=30               # or KYTY_GPU_ZONES=1 for a short run
```

Run 2 (separate): `KYTY_PIPELINE_COST_MAP=<temp>\cost.csv` for per-pipeline draw/dispatch/GPU
cost and replacement flags. Run 3 (optional short window): `KYTY_DEBUG_DRAW_PHASES=<intro pixel
hash>` or `all` if Thread_Gpu draw time dominates. Use the same log grep for
`FSR inputs:`/`FSR:`/`upscaler-barrier-merge` and `unmap-wait`/`unmap-drain`/`fl`/`tl`.

What to read in the intro window (intervals 7-17 or 8-18; verify scene boundaries by screenshot):

- `fl`: `Thread_Gpu` cycles used vs passed, draws/frame, dispatches/frame, full-drain,
  tick/priority/blocked wait, log duration, `gpu-thread-idle`; `fg`: GPU busy/span; `fp` present.
- `tl cpx`: draw/dispatch/other/between ticks; `tl wait`/`tl idle`; `tl qs` queue waits.
- `command-stream:` packets/s, MB/s, drains/s, direct/s; `flip` PM4 `WAIT_FLIP_DONE` presence
  (add the tiny counter in §5.1 if not visible; otherwise infer from `tl idle`/`fl`).
- `drain-stats` rows: `submit`, `queue-lock-wait`, `tick-wait`, `priority-wait`, `blocked-poll`,
  `full-drain` reason rows; `unmap-wait`/`unmap-drain`; `FSR inputs:`/`FSR:` lines.
- `KYTY_THREAD_CPU_LOG`: whether `Thread_Gpu`, submit thread, Present thread, or guest CPUs are
  saturated.
- `gpu-zone` for `game-draw` hashes/area/us/Mpx; `KYTY_PIPELINE_COST_MAP` for per-pipeline calls
  and ms/frame (crowd hashes in the lab were `52b4cf2e`/`2ecbace3`, `0aabe032`, `4786e2d1`,
  `806d8cdf`; treat as unverified for the current date/build until the current cost map confirms).

Decision rules:

- If `fl` shows `Thread_Gpu` full (cycles used ~ passed) and `tl cpx` draw/dispatch dominates, the
  gap is recording CPU; PR #2615 is not the fix; prioritize §5.3 recording work or a larger
  redesign.
- If `tl idle`/`fl` idle or `blocked` waits dominate with GPU idle and few draws, investigate slice
  deferral/submission (`GPU_IDLE_KICK`, interval A/B) first.
- If `tl` shows the GPU thread parked in `FlipQueue::Wait`/`WaitForSubmitSlot` or `fl` shows
  worker unmap/readback stalls, implement/validate §5.1.
- If `queue-lock-wait` dominates, test present pacing/queue-lock separately.
- If `FSR inputs:` is absent, eliminate FSR drain from consideration.

### Phase 1 — PR #2615 patch A/B

1. Build the patched source clone; keep the same payload and warm cache snapshot.
2. Run interleaved A/B/A/B (at least 2 runs each, preferably alternating on the same host load
   window): baseline vs patched. Keep `KYTY_DEBUG_AB` off; do not change env defaults.
3. Metrics per window: intro 7-17/8-18, pre-fight 18-22/19-22, tutorial/fight 23-24 (and a real
   fight if available): median/mean fps, p50/p95/p99, `>=25 ms` share, `gpu-busy`, `gpu-gap`,
   `submit`, `queue-lock-wait`, `tick/priority/blocked`, `fl` Thread_Gpu cycles, `command-stream`
   drains/s, and the new `flip-wait` counter.
4. Pass criteria: intro mean/median improvement outside baseline repeat noise (existing repeats
   differ by up to ~3-5 fps; require the same direction in both pairs and lower p95/gap or slow
   share), no tutorial/fight regression beyond ~1 fps / ~0.5 ms (or no consistent regression), no
   hang/device loss/Error/Fatal lines, zero visual anomalies on sampled cinematic and tutorial
   frames (`tools/visual_guard.py` as in `docs/LIVE-VALIDATION.md`), and `flip-wait` counters
   prove the path ran. If `flip-wait` is zero, the patch has no intro effect; do not ship it on
   speculation.

### Phase 2 — env switches

- `KYTY_GPU_IDLE_KICK=1` vs baseline: interleaved pairs, same windows; accept only if intro gap/p95
  improves consistently and fight/tutorial are unchanged. Check submit rate and `Thread_Gpu` CPU.
- Submit interval in-run A/B (`submitdefer`, `AB_OFF_US=0` and `3000`, 10 s phases): compare
  adjacent alternating windows inside each run; repeat the run; confirm whether 0 or 3000 is
  better than shipped 1000 and check fight windows too.
- `KYTY_PRESENT_WHEN_READY=0`: diagnostic; inspect `KYTY_DEBUG_PACING`, `game-time%`, second-vblank
  behavior. Do not ship without repeatable intro+p95 gain and no fight/game-speed regression.

### Phase 3 — crowd proof

Run a scratch copy of `ufc6-visual-01.004.json` with only `No crowd + no crowd animation`
disabled through a direct `--game-patch` launch (not `jogar.ps1`, which always selects the shipped
JSON). Compare `fl` draw counts, `gpu-zone game-draw` rows and `KYTY_PIPELINE_COST_MAP` with the
shipped JSON. Only if draw counts change materially and `0x4A1E4B0` work appears in the intro
should REA/guest patching be scheduled; otherwise record that the shipped crowd patch already
covers the route.

## 7. Risks and rollback

- **PR #2615 patch:** concurrency/deadlock/reentrancy in `FlipQueue::Wait` and
  `ProcessCommands`; lost wakeup; shutdown/null video-out; extra check on every `SendCommand`.
  Guard with `IsGpuThread()`, never hold `FlipQueue::m_mutex` around callbacks, audit callbacks,
  and keep a device/error check. Rollback is the small diff (3-4 files); no payload or shader
  cache change.
- **Submit interval / idle kick:** fewer submits can leave gaps; more submits can raise CPU
  (CP revalidation ~0.1 ms/tick; title ~50 submits/frame baseline). Measure both directions.
- **`KYTY_PRESENT_WHEN_READY=0`:** may reintroduce fixed-30/33 ms wait for frames slightly over
  16.7 ms and can alter game pace/speed; diagnostic only.
- **Changing unmap rule:** stale/flicker/incorrect GPU-written images; PR #2886 documents the
  current no-download tradeoff. Do not weaken `UNMAP_DRAIN_NEEDED=3` without replay/visual proof.
- **FSR stream change:** ordering with AMD runtime/context create/release; medium risk; only if
  markers show FSR is active.
- **Crowd guest patch:** entry `ret` at `0x4A1E4B0`/`0x4A20450` crashes or does nothing; only
  01.004.000 RVAs are known; use a scratch JSON and byte checks, expect visual differences if crowd
  is actually removed/restored.
- **Measurement:** baseline run-to-run drift of several fps; `gpu-gap` cause rows name the later
  submit, not necessarily the idle cause; present-scheduler GPU work can appear in gap; cache
  warmth and host load matter. Use interleaved repeats and report all windows, not one hot window.

## 8. Open unknowns (must not be filled with guesses)

- Exact split of the intro's 4-5 ms `gpu-gap` among recording CPU, submit deferral, FlipQueue
  wait, unmap/readback, present work, and vsync misses: not measured in the published runs; §6
  Phase 0 is required.
- Whether the intro executes PM4 `R_WAIT_FLIP_DONE` or saturates the 16-entry flip queue; if not,
  PR #2615 is a no-op for intro.
- Whether the intro emits `FSR inputs:`/`FSR:` requests; published route did not (so the
  `renderPssr.cpp:996` drain is not supported as an intro cause yet).
- Whether residual crowd draws from `0x4A1E4B0` exist with the shipped crowd mod enabled; compare
  draw counts with the mod disabled.
- Whether a p95 tail frame is caused by a guest/CPU deadline overrun, a queue-lock wait, or a
  GPU-completion handoff; the EOP-at-CP default and current route need the `fl`/`tl` evidence.
- Quantitative effect of any proposed patch on real fights: only the A/B plan in §6 can establish
  it; no build/run was done for this document.
