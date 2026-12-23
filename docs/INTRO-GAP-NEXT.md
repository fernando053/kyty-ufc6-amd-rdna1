# Intro gap after the FlipQueue pump test: measured decomposition and next A/B

Date: 2026-12-23. Scope: no source, script or payload edit was made for this document; only this
file is new. Historical snapshot note: line numbers are from the `e6f7b41` tree (current
`source/README.md` tree is `afe6e52`). `REPO` = this release repository; `SRC` = the matching
source clone (paths written `src/...` are relative to `SRC`, line numbers are from the verified
`e6f7b41` tree with the pump experiment reverted). `jogar.ps1` and `docs/...` are relative to `REPO`.

## 0. Bottom line

- The FlipQueue waits are **not** the intro gap: in the 260 s pump smoke run (`KYTY_FLIP_WAIT_PUMP=1
  KYTY_DEBUG_FLIP_WAIT=1`), 50 `flip-wait:` rows show `wait` 276-624 calls per 5 s (median 279.5,
  ~1 per frame), **0.00 ms total in 49 of 50 rows** (the one exception is 2.18 ms total during the
  startup transition), `slot=0`, `pumps=0`, `commands=0` in every row. The pump path was active and
  never waited. Do not re-propose PR #2615 for the intro.
- The remaining intro gap is **GPU queue-empty time produced on the producer side**, not GPU work:
  steady intro (intervals 11-18) measures `gpu-busy` 13.66 ms/frame but `gpu-gap` 4.32 ms/frame in
  ~11.4 empty bubbles/frame, while the host GPU thread (`Thread_Gpu`) is **idle-waiting for guest
  submissions 3.96 ms/frame** (1.78 waits/frame, avg 2.25 ms). GPU and GPU thread are both idle
  ~4 ms/frame; the guest frame-production cadence (~18.0 ms/frame) is the limiter.
- The 4.32 ms/frame gap splits into two measured halves:
  1. **~2.04 ms/frame** in ~1.02 bubbles/frame (avg 1.99 ms) immediately before command buffers
     submitted while `Thread_Gpu` processed an `R_RELEASE_MEM` packet (label / EOP-interrupt
     flush). The average is 1.93-2.09 ms in every intro interval and equals the
     `label_flush_interval_us = 2000` gate (`SRC/src/common/emulatorConfig.h:111`), but it is also
     what a wait for the guest's first submission after the GPU drained would look like. The log
     cannot separate the two; §4 T2 does.
  2. **~2.09 ms/frame** in ~8.42 bubbles/frame (avg 0.249 ms) before unattributed command buffers
     (slice / submission-end flushes). This matches the deferred slice-end pattern documented at
     `SRC/src/graphics/guest_gpu/graphicsRun.cpp:2083-2085` ("~6 gaps of 0.24 ms a frame before
     draws"); `KYTY_GPU_IDLE_KICK=1` exists to remove it and has never been run.
  3. ~0.18 ms/frame: the one `R_WAIT_FLIP_DONE` buffer per frame (0.15-0.18 ms) plus `R_FLIP`
     (0.03 ms).
- Draw count does not explain the intro: 1400 draws + 288 dispatches/frame at 55.6 fps versus
  2182 draws + 668 dispatches/frame at 58.7 fps in the tutorial window of the same run. Residual
  crowd draws are **not** established as the cause; the only crowd-adjacent lead is a guest fault
  PC (`0x4a1e1fe`) whose function is not mapped in `docs/EBOOT-REA-DEEP.md` (§3.4).
- Next test: **`KYTY_GPU_IDLE_KICK=1`** (T1, env only), then **`--label-flush-interval-us`**
  500/4000 with `KYTY_THREAD_CPU_LOG=1 KYTY_FRAME_LOG=1` (T2, CLI + diagnostics) to settle whether
  the label bubble is the 2 ms gate or guest starvation. Exact criteria in §4.

## 1. Data source and limits

- `%TEMP%/ufc6_smoke_pump/jogar.log` (3,217 lines): the 2026-12-23 smoke run of the pump candidate
  build, shipped visual preset (`Successfully applied cheat: No crowd + no crowd animation (most
  FPS)`), `portability: ... force=1 gated=[none] replacements=shaders(45/45)`, `present mode: Fifo`,
  `--vblank-frequency 120 --drain-stats 10` (`REPO/jogar.ps1:295`). Pump counters are zero, so the
  render/submit behaviour is the shipped one.
- The log has 26 ten-second `drain-stats` rows with per-packet-cause breakdown rows, `frame-times`
  p50/p95/p99, `workload` rows (draws/frame, dispatches/frame, submits/frame, write-faults/frame,
  upload MiB/frame, late-vblanks, guest-clock), `fault-site` rows, `slow-wait`/`gpu-trace`/
  `queue-trace` rows. It has **no** `fl`/`tl`/`thread-cpu`/`latency`/`pacing`/`command-stream`
  (those diagnostics were off).
- Window labels: intervals 8-18 are the steady cinematic and intervals 23-26 the tutorial HUD
  (`LAND 5 PUNCHES`), by the same draw/fps signature as `docs/PERF-INTRO-AB.md`; interval 7 is the
  transition into the cinematic, 19-22 pre-fight (37-54 fps, `gpu-busy` 15.4-20.9 ms). Interval
  numbers are the 10 s `drain-stats` rows.
- Caveats: single run, no warm-cache control, host load unknown. The intro values agree with the
  published baseline (`docs/PERF-INTRO-AB.md`: `gpu-busy` 13.87-14.06, `gpu-gap` 5.34-5.36, p50 17,
  p95 28; here 13.66/4.32, p50 16, p95 25). `gpu-gap` is charged to the packet that submitted the
  later command buffer (`SRC/src/graphics/host_gpu/renderer/commandScheduler.cpp:1057-1068`), not
  to the cause of the idle.

## 2. Interval-level data

### 2.1 Frame timing, GPU and waits (per 10 s interval, ms/frame unless noted)

| Iv | frames | fps | p50/p95/p99/max ms | >=25 ms | gpu-busy | gpu-gap | Thrd_Gpu idle | tick-wait | submit | q-lock | draws/disp |
|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| 8 | 527 | 52.7 | 17/29/33/44 | 65 (12.3%) | 14.21 | 4.75 | 4.03 | 1.06 | 1.01 | 0.10 | 1401/288 |
| 9 | 535 | 53.5 | 16/28/35/39 | 56 (10.5%) | 14.20 | 4.52 | 4.34 | 1.05 | 0.97 | 0.09 | 1401/288 |
| 10 | 549 | 54.9 | 16/26/30/34 | 41 (7.5%) | 13.89 | 4.34 | 4.19 | 0.82 | 0.98 | 0.09 | 1400/288 |
| 11 | 554 | 55.4 | 16/25/28/34 | 33 (6.0%) | 13.69 | 4.36 | 3.95 | 0.73 | 0.99 | 0.10 | 1403/288 |
| 12 | 557 | 55.7 | 16/25/29/32 | 39 (7.0%) | 13.61 | 4.34 | 4.01 | 0.69 | 1.03 | 0.12 | 1400/288 |
| 13 | 556 | 55.6 | 16/26/30/32 | 40 (7.2%) | 13.66 | 4.35 | 3.83 | 0.70 | 0.98 | 0.10 | 1401/288 |
| 14 | 560 | 56.0 | 16/25/29/32 | 36 (6.4%) | 13.63 | 4.23 | 3.85 | 0.63 | 0.96 | 0.09 | 1399/288 |
| 15 | 548 | 54.8 | 16/25/31/33 | 36 (6.6%) | 13.82 | 4.43 | 4.24 | 0.74 | 0.98 | 0.10 | 1400/288 |
| 16 | 561 | 56.1 | 16/24/28/30 | 26 (4.6%) | 13.57 | 4.26 | 3.88 | 0.69 | 0.99 | 0.10 | 1400/288 |
| 17 | 553 | 55.3 | 16/25/29/31 | 31 (5.6%) | 13.71 | 4.36 | 4.01 | 0.66 | 0.97 | 0.09 | 1400/288 |
| 18 | 562 | 56.2 | 16/24/28/30 | 28 (5.0%) | 13.57 | 4.24 | 3.93 | 0.73 | 0.99 | 0.10 | 1400/288 |
| 19-21 pre-fight | 393-431 | 37.0-43.1 | 18-24 / 35-44 / 43-56 / 62-100 | 105-177 (24-48%) | 18.41-20.93 | 3.65-7.05 | 3.70-5.46 | 1.27-1.39 | 1.38-1.53 | 0.20-0.27 | 2041-2643/570-689 |
| 23-26 tutorial | 581-594 | 58.1-59.4 | 16-17 / 20-21 / 25-29 / 33-36 | 7-15 (1.2-2.6%) | 14.68-15.21 | 2.00-2.39 | 0.43-0.57 | 0.14-0.16 | 1.07-1.10 | 0.12-0.13 | 2141-2244/660-674 |

- Steady intro (intervals 11-18) means: `gpu-busy` 13.66, `gpu-gap` 4.32, idle 3.96, `tick-wait`
  0.70 (guest-read-fault 0.53 on guest Job threads, guest-write-fault 0.17), `full-drain` 0.05,
  `priority-wait` 0.01, `blocked-poll` 0.00, `submit` 0.99, `queue-lock-wait` 0.10, `lookahead` 0.00.
  `gpu-busy + gpu-gap` = 17.98 ms = 1000/55.64 fps: the accounting closes to the frame period.
- The intro warms up over intervals 8-10 (`>=25 ms` 12.3% -> 10.5% -> 7.5%) and is flat from 11
  (4.6-7.2%); intervals 8-9 also have the highest guest-read-fault tick-wait (0.85 and 0.84 ms/frame
  against 0.47-0.56 from interval 11) and the highest p95 (29 and 28 ms).
- 52 `hitch:` rows exist, but **none** between the intro's first and last frame (frames 6112-12173);
  they are in the transition into the cinematic (frames 5757-5879) and from pre-fight on (12356+).
  Intro frames are quantised at the 2-vblank grid (16, 25, 33 ms); there are no stall frames, only
  frames that miss the second vblank.
- `late-vblanks=0` in every intro `workload` row (4 only in interval 7); `vblanks=1200` per 10 s.
  `VideoOut: flip rate 0 -> 1 (every 2 vblank)` is logged before interval 7 and `1 -> 0` in
  interval 22 (`SRC/src/graphics/presentation/videoOut.cpp:1796`), so the 16.67 ms slot is the
  guest's own flip cadence at 120 Hz (`REPO/jogar.ps1:295`), not a host present lag.

### 2.2 Gap decomposition (`gpu-gap` rows by submitting packet; steady intro, intervals 11-18)

| Later buffer submitted at | bubbles/frame | avg bubble ms | ms/frame | notes |
|---|---:|---:|---:|---|
| `R_RELEASE_MEM` (label / EOP interrupt) | 1.02 (0.98-1.08) | 1.99 (1.93-2.09) | 2.04 (1.96-2.10) | cb `gpu-busy` avg 1.40 ms; tutorial: 0.27/frame, 1.08 ms avg, 0.29 ms/frame |
| unattributed (slice / submission end) | 8.42 (8.34-8.56) | 0.249 (0.240-0.260) | 2.09 (2.00-2.19) | cb `gpu-busy` avg ~1.2 ms; tutorial: 12.4/frame, 0.144 ms avg, 1.79 ms/frame |
| `R_WAIT_FLIP_DONE` | 1.00 | 0.15-0.18 | 0.17 | once per frame |
| `R_FLIP` | 1.00 | 0.03 | 0.03 | once per frame |

Busy side, same intervals: `R_FLIP`-submitted buffers 2.14 ms/frame (1/frame), `R_RELEASE_MEM` 1.40
ms/frame (~1/frame), unattributed 10.05 ms/frame (~8.5/frame) = 13.66 ms.

### 2.3 Thread_Gpu budget (steady intro)

| Component | ms/frame | evidence |
|---|---:|---|
| frame period | 17.97 | 1000/fps |
| idle waiting for guest submissions (`gpu-thread-idle`) | 3.96 | 1.78 waits/frame, avg 2.25 ms; tutorial 0.50 |
| `vkQueueSubmit` incl. queue-lock (`submit`) | 0.99 | 12.5 submits/frame: unattributed 0.41, `present-frame` 0.49, label 0.08, flip/wait 0.06 |
| `full-drain` (gpu-thread-read-fault, `DISPATCH_DIRECT`/op) | 0.05 | 8-13 per 10 s, 1-13 ms each |
| `priority-wait` / `blocked-poll` / `lookahead` | <=0.01 / 0.00 / 0.00 | |
| remainder: command processing + recording | ~12.9 | derived (period minus the rows above); no `fl`/`tl cpx` in this log |

- `tick-wait` 0.70 ms/frame is **not** Thread_Gpu time: the matching `slow-wait:` rows name
  `thread=Job1/Job2/Job4/Job6` (guest job threads waiting on GPU-written data via
  `BufferCache::ReadMemory` -> `Wait(tick)`), not `Thread_Gpu`. Tutorial has guest-read-fault 0.00.
- Submit-side contrast: the lab's Pro fight was GPU-thread bound (`gpu-thread-idle` ~0.08 ms/frame,
  `SRC/ufc6/lab/HANDOFF.md` entries of 12-06). The intro is the opposite: Thread_Gpu has ~4 ms/frame
  with no guest submission queued.

### 2.4 What changes between intro and tutorial in the same run

| Metric (per frame) | intro 11-18 | tutorial 23-26 |
|---|---:|---:|
| draws / dispatches | 1400 / 288 | 2182 / 668 |
| `gpu-busy` ms | 13.66 | 14.91 |
| `gpu-gap` ms | 4.32 | 2.14 |
| label-bubble gap ms | 2.04 | 0.29 |
| Thread_Gpu idle ms | 3.96 | 0.50 |
| guest-read-fault tick-wait ms (Job threads) | 0.53 | 0.00 |
| write-faults/frame | 143.6 | 92.4 |
| upload MiB/frame | 9.44 | 6.54 |
| submits/frame | 12.5 | 15.7 |
| GPU-timestamp writes at `R_RELEASE_MEM` / frame | 4.0 | 4.3-4.5 |
| eager-readback visits at `R_RELEASE_MEM` / frame | 6.4 | 6.8 |

The intro has **fewer** draws and dispatches, a *lower* `gpu-busy`, and a higher gap; it is not
draw-count or GPU-execution bound. What is intro-specific: the label-triggered bubbles, the
Thread_Gpu idle wait for guest submissions, the guest-thread read-fault waits, and the higher
write-fault / upload rate.

## 3. What the data rules in and out

### 3.1 Ruled out or unsupported as the cause

- **FlipQueue waits (PR #2615).** Measured zero wait time; `slot=0` (16-deep queue never full);
  `R_WAIT_FLIP_DONE` buffers start 0.15-0.18 ms after GPU drain (about 1% of the frame).
- **FSR / upscaler drain.** No `FSR inputs:` / `upscaler-barrier-merge` line anywhere; FSR lines are
  init only (5 lines), so the `renderPssr.cpp:996` drain is not on this route.
- **Unmap drains.** No `unmap` rows in intervals 8-18; they appear only at startup/transition
  (interval 2, interval 7, intervals 20-22). Shipped `KYTY_UNMAP_*` stay as they are.
- **Queue lock / present contention.** `queue-lock-wait` 0.09-0.12 ms/frame; the `present-frame`
  submit costs 0.49 ms/frame on the present thread; `late-vblanks=0`.
- **Readback queue / deferred reads.** `gpu-read-queue queued=0` in intro intervals;
  `defer-reads ... deferred=0 flushes=0`; readbacks `n~4400 0.4 MiB/10 s` are eager page arms.
- **Per-packet CPU lookups.** `lookahead=0` in intervals 8-18; `shader-compile`/`pipeline-create`
  0 in steady intro; `threadcount-batch: deferred 0 of 50000`; `unmap-wait` absent.
- **Draw recording CPU as the sole wall.** Thread_Gpu has 3.96 ms/frame idle, so recording is not
  continuously saturating the frame; ~12.9 ms/frame of processing is close to the 16.67 ms budget
  but it is not what the GPU gap consists of.
- **Audio thread.** The log only has 7 `AudioDiag:` init lines (3 output ports, 256 frames at
  48 kHz) and no audio timing/CPU data. There is no evidence for or against audio involvement in
  this log; a periodic audio callback is speculation and is not proposed.

### 3.2 Measured mechanism of the two gap components

- **Label/interrupt bubbles (2.04 ms/frame).** `CpOpReleaseMem`
  (`SRC/src/graphics/guest_gpu/command_processor/pm4Handlers.cpp:2502-2600`) calls
  `BufferFlushForInterrupt()` (lines 2538, 2583) or `BufferFlushIfGpuIdle()` (2585). Both submit
  only when `scheduler.MicrosSinceSubmit() >= Config::GetLabelFlushIntervalUs()`
  (`SRC/src/graphics/guest_gpu/graphicsRun.cpp:951` and `:975`; default 2000 us,
  `SRC/src/common/emulatorConfig.h:111`), and `ExecuteBufferFlushIfIdle` additionally requires
  `scheduler.IsFree(tick - 1)` (`graphicsRun.cpp:952`). `KYTY_EOP_IRQ_AT_CP` (title default,
  `SRC/src/main.cpp:424`; `SRC/src/graphics/host_gpu/renderer/sync.cpp:246-268`) raises the game's
  next-frame interrupt at CP time on this packet type. The guest issues ~4 timestamp label packets
  and ~6.4 eager-readback label visits per frame, but only ~1.02/frame ends up as a submitting
  buffer; in the tutorial (GPU busy, rarely `IsFree`) it is 0.27/frame. So these buffers are
  submitted exactly when the GPU is already drained.
- **Two readings of the 1.99 ms average bubble, not distinguishable here:**
  (a) the 2000 us gate is binding: a label packet arriving while the GPU is free waits for the
  interval, so the buffer starts ~2 ms after the previous submit; or (b) the guest has not
  submitted the next slice yet (`Thread_Gpu` is in its idle wait, avg 2.25 ms), and the first
  label packet after the new submission flushes immediately. The 1.99 ms average matching the
  2000 us default, and its stability across 11 intervals (1.93-2.09), favors (a) for at least part
  of it, but the coincidence with the idle-wait duration (2.25 ms) prevents a claim. T2 decides.
- **Small bubbles (2.09 ms/frame).** ~8.4 unattributed buffers per frame each start 0.25 ms after
  the previous GPU work ends. This is the pattern `FlushSlice` documents
  (`graphicsRun.cpp:2083-2085`) for a deferred incomplete slice end while the GPU is free:
  `defer = SliceFlushDeferEnabled() && (!GpuIdleKickEnabled() || !scheduler.IsFree(tick - 1))`
  (`graphicsRun.cpp:2087-2090`; `KYTY_SLICE_FLUSH_DEFER` title default at `SRC/src/main.cpp:372`).
  Without `KYTY_GPU_IDLE_KICK` an incomplete slice that stops at a wait is deferred even when
  `IsFree(tick - 1)` is true, and is only submitted later (next complete submission, pending slice
  flush at `graphicsRun.cpp:1782-1786`, or every queue blocked).

### 3.3 Producer-side (guest) evidence

- Thread_Gpu goes into the idle wait (`graphicsRun.cpp:1781-1795`, `GpuThreadIdle` at 1789) only
  when `m_commands.empty() && m_submission_count == 0`, i.e. no guest submission is queued. 1.78
  times/frame for 2.25 ms each in the intro, 0.43-0.57 ms/frame in the tutorial.
- Guest threads do block on GPU results: `tick-wait guest-read-fault` 0.47-0.56 ms/frame in steady
  intro (96-132 waits per 10 s, avg 3.1-4.3 ms each; slow-wait stacks name `Job1/Job2/Job4/Job6`)
  and `tick-wait guest-write-fault` 0.16-0.18 ms/frame. `fault-site read pc=0x1406997d0` (Job
  threads, ~0.16/frame, avg 3.2-3.9 ms) and `fault-site read pc=0x140061993` (host thread, ~15 per
  10 s) account for most of it. That is ~0.7 ms/frame aggregated; the remaining ~3.3 ms/frame of Thread_Gpu idle
  is guest execution that does not touch a GPU-shared page and cannot be attributed from this log.
- Guest fault-handler time visible in `fault-site` rows is 1.5-1.9 ms/frame aggregated over guest
  threads in steady intro (1.86-2.34 in intervals 8-10).

### 3.4 Crowd residual leads (not established)

- Frame draw counts are 1399-1403/frame in the intro with the shipped "No crowd + no crowd
  animation (most FPS)" patch applied. There is no run with that patch disabled in this route, so
  the residual draws from `0x4A1E4B0..0x4A1E9A0` (which `docs/EBOOT-REA-DEEP.md` §5.1-5.2 says still
  run `crowdTerrainCull` `0x4a1e9e0` and `crowdEsResolveShaderInstances` `0x4a174f0`, and the
  sorted-search prefixes of the four branch-patched bodies) cannot be counted here.
- Against crowd draws being the limiter: the intro has 36% fewer draws than the tutorial and a
  lower `gpu-busy`.
- The only intro-only guest lead is the write-fault PC `pc=0x904a1e1fe` (guest offset `0x4a1e1fe`,
  run by `Job1/Job2/Job4/Job5/Job6`): 7315-7795 write faults per 10 s in every intro interval
  (intervals 8-18), 5202-6044 in pre-fight (19-21), absent from the tutorial top-8 rows (22-26);
  173-281 ms per 10 s = 0.31-0.51 ms/frame aggregated, 0.022-0.048 ms per fault. `0x4a1e1fe` is
  **not** inside the documented crowd phase bodies or callbacks (`0x4a14a00`, `0x4a15340`,
  `0x4a15750`, `0x4a17250`, `0x4a174f0`, `0x4a1e9e0`, thunks `0x4a1e9a0-0x4a1eab0`) and is not
  mapped in `docs/EBOOT-REA-DEEP.md`. Mapping that function (REA or disassembly) is a prerequisite
  for any crowd/guest-patch claim, and no guest patch is proposed here.

## 4. Next tests (no source change; ordered)

Common method (as in `docs/PERF-INTRO-AB.md`): fresh working directory outside `REPO`, identical
copy of the warm `_PipelineCache` snapshot per arm, existing 240 s replay route, shipped
`jogar.ps1` env/args, `KYTY_DEBUG_AB` off, interleaved A/B/A/B (two pairs minimum), same window
labels (intro 8-18; also report 11-18; tutorial 23-26), screenshots/visual sample per
`docs/LIVE-VALIDATION.md`. Because the switches below are not in the shipped env, a scratch copy
of the launch wrapper (or a direct `kyty_emulator.exe` invocation with the same args) is used to
add the variable/argument after `jogar.ps1`'s env block; no `REPO` file changes.

### T1 (primary, env only): `KYTY_GPU_IDLE_KICK=1`

- Code: `GpuIdleKickEnabled()` `SRC/src/graphics/guest_gpu/graphicsRun.cpp:2064-2075` (prints
  `gpu-idle-kick: ON`), used in `GuestGpu::FlushSlice` `graphicsRun.cpp:2087-2090` (an incomplete
  slice is no longer deferred when `IsFree(tick - 1)`), and as a mid-submission kick in
  `CommandProcessor::DispatchIndirect` `graphicsRun.cpp:3704-3711` and the split-worker dispatch
  path `graphicsRun.cpp:394-401` (the split worker is only active with `KYTY_CMD_SPLIT`, which the
  lab measured as a regression and which stays off). It is not in the profile allowlist
  (`REPO/tools/ufcprofile.py:120-124`), so set it in the wrapper environment, not in a profile.
- Target: the 2.09 ms/frame unattributed bubbles (8.42/frame, avg 0.249 ms).
- Read from the `drain-stats` breakdown rows each interval: `gpu-gap unattributed -`
  count/frame and ms/frame and avg, total `gpu-gap`, `gpu-busy`, `gpu-thread-idle`, submits/frame,
  `submit` ms/frame, `queue-lock-wait`, `frame-times` p95/>=25 ms, fps, plus the `gpu-idle-kick: ON`
  marker and no new `slow-wait` rows in the intro.
- Pass (promote to a default only if all hold in both pairs): intro 11-18
  `gpu-gap unattributed -` drops by >=0.8 ms/frame and total `gpu-gap` drops >=0.8 ms/frame; intro
  mean and median fps rise >=2 fps (or the >=25 ms share falls by at least a third) in the same
  direction in both pairs; `submit` ms/frame rises <=0.3 and submits/frame <=+30%; tutorial 23-26
  and pre-fight 19-22 do not regress beyond 0.5 fps / 0.3 ms `gpu-gap`; zero Error/Fatal lines;
  sampled intro/tutorial frames normal.
- If the small bubbles do not move, the deferral is not their cause; do not flip the default; go
  to T2.

### T2 (CLI argument + diagnostics): `--label-flush-interval-us` 500 vs 2000 vs 4000, with `KYTY_THREAD_CPU_LOG=1 KYTY_FRAME_LOG=1`

- Code: option `--label-flush-interval-us <us>` `SRC/src/main.cpp:808-817` (help `:136-137`);
  default 2000 `SRC/src/common/emulatorConfig.h:111`; gate `graphicsRun.cpp:950-952` and
  `:970-980`; comment on the original regression ("submitting at every idle label made hundreds of
  tiny submits a frame whose CPU cost starved the GPU") at `graphicsRun.cpp:947-949`. `jogar.ps1`
  does not pass this option (`REPO/jogar.ps1:293-297`), so it is added in the scratch launch call.
  Do not test 0 first (the unbounded case the comment warns about); 500 and 4000 bracket the
  default.
- Measurements: `gpu-gap unattributed R_RELEASE_MEM` ms/frame, count/frame, avg bubble; total
  `gpu-gap`, `gpu-busy`, `submit` ms/frame, submits/frame, fps, p95, >=25 ms share as above.
  `KYTY_THREAD_CPU_LOG=1` prints `thread-cpu 5s: fps=.. low1=.. max=..ms process=..% | <thread>=..%`
  (`SRC/src/graphics/presentation/performanceOverlay.cpp:193-262`) naming the busiest host threads
  (Thread_Gpu, Present, submit thread, guest threads) - this settles whether the 3.96 ms/frame
  Thread_Gpu idle is guest CPU saturation or a guest wait. `KYTY_FRAME_LOG=1` (`--drain-stats`
  required; `SRC/src/graphics/host_gpu/renderer/drainStats.h:196-199`) adds one `fl` line per game
  frame from Thread_Gpu (cycles used/passed, draws, dispatches, waits, idle) to get the per-frame
  tail instead of 10 s averages. Optional in the same run: `KYTY_DEBUG_LATENCY=1`
  (`SRC/src/graphics/presentation/videoOut.cpp:1020-1027`) for submit->GPU->present stages and
  frames queued ahead.
- Interpretation rules:
  - If the 2000 us gate binds: at 500 the `R_RELEASE_MEM` bubble avg falls toward ~0.5-0.7 ms and
    ms/frame falls >=1.0 ms with submits/frame rising; at 4000 they rise. A 500 run that keeps
    `submit` ms/frame <= +0.3 and has no tutorial regression with intro fps +>=2 in both pairs
    would be the first intro-positive setting found (then it would need a default/`jogar.ps1`
    decision in a separate change).
  - If the bubble is guest starvation: the `R_RELEASE_MEM` bubble avg stays ~2 ms at 500 and 4000
    (only the attribution/submit count may move), and `thread-cpu` shows the guest thread(s)
    saturated for the frame; then no emulator flush knob will close the intro gap, and the next
    work is guest-side (guest CPU cost / guest pacing investigation), not another engine switch.

### 4.3 Do not do on this evidence

- Do not re-enable or default `KYTY_FLIP_WAIT_PUMP`; the wait path never waits.
- Do not change `KYTY_SUBMIT_MIN_INTERVAL_US` (1000), `KYTY_UNMAP_*` (SKIP_DRAIN=1 /
  DRAIN_NEEDED=3), `KYTY_RECORD_THREAD`, `KYTY_PRESENT_WHEN_READY`, `KYTY_TC_*`,
  `KYTY_THREADCOUNT_*`, `KYTY_SHADOW_INTERVAL`, `KYTY_GC_DIRTY_INTERVAL` from this data.
- Do not enable `KYTY_CMD_SPLIT` (lab: -5 fps) or `KYTY_DRAW_MEMO`.
- Do not add intro shader skips, do not restore or `ret` the crowd entry points, do not write any
  guest patch before the `0x4a1e1fe` function is mapped (see §3.4).

## 5. Open items that this log cannot answer

- Split of the 3.96 ms/frame Thread_Gpu idle between guest CPU execution and a guest-side wait
  (needs `KYTY_THREAD_CPU_LOG=1`; T2).
- Which of the two readings of the 1.99 ms label bubble is right (T2, `--label-flush-interval-us`).
- Per-frame distribution of `gpu-busy` / `gpu-gap` on the >=25 ms frames (needs `KYTY_FRAME_LOG=1`
  with `--drain-stats`; the 10 s rows only give means and p95/p99).
- Residual crowd cost under the shipped crowd patch: no draw-count A/B without the patch exists in
  this route, and guest PC `0x4a1e1fe` is unmapped.
- Whether the `present-frame` 0.49 ms/frame submit (present scheduler) and the async submit thread
  ever delay the label/slice submissions (needs `thread-cpu` and `KYTY_DEBUG_STREAM_STATS=1`).


## T1 result (2026-12-23)
- Tested `KYTY_GPU_IDLE_KICK=1` on verified build in 260s smoke: GAME SMOKE PASS, 0 errors, log confirms `gpu-idle-kick: ON`; steady intro rows avg were ~55.6 fps / 3.98 ms gap vs baseline ~55.2-55.9 fps / 3.79-3.83 ms gap (no >=0.8 ms reduction, no >=2 fps gain). T1 did not meet pass criteria; leave `KYTY_GPU_IDLE_KICK` off by default. T2 (`--label-flush-interval-us`) remains the next discriminator.

## T2 result (2026-12-23)
- Tested `KYTY_LABEL_FLUSH_INTERVAL_US=500` in 260s smoke: GAME SMOKE PASS, 0 errors, log `label-flush-interval: 500 us (KYTY_LABEL_FLUSH_INTERVAL_US)`. Steady intro rows were ~54.6 fps / 3.35 ms gap vs baseline ~56.0 fps / 3.46 ms; tutorial intervals dropped to ~52-56 vs ~58 baseline. No pass criteria met; the env override experiment was reverted and the verified BC6H binary restored. Keep the default 2000 us. Details: `docs/LABEL-FLUSH-ENV.md`.
