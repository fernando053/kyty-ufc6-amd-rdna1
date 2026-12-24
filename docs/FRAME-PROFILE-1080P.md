# Frame profile at native 1080p: where the 40 ms goes (RX 5700 XT / RDNA1, crowd ON, full shadows, PCF2x, MVFG 2x)

Date: 2026-12-24. Scope: read-only analysis of the latest run log and the uncommitted source
clone; **no game launch, no build, no source/payload edit, no commit**. The only file written is
this document. Placeholders:

- `<REPO>` = `<repo>`
- `<SRC>` = `<source-clone>` (HEAD `90f0b73`
  + uncommitted MVFG/pacing edits in `mvfg.cpp/.h`, `swapchain.cpp`, `performanceOverlay.cpp`)
- `<LOG>` = `<REPO>/_Logs/jogar_20261224_025815.log` (3228 lines; all `:NNN` line numbers are this file)
- `<LAB>` = `<SRC>/ufc6/lab`

Companion docs read and cross-referenced (not repeated here): `docs/SHADOW-DEEP.md`,
`docs/TAAU-HAIR-DEEP.md`, `docs/POSTFX-COLOR-DEEP.md`, `docs/RENDERSCALE-DEEP.md`,
`docs/PERF-AB-RESULTS.md`, `docs/PERFORMANCE-NEXT.md`, `docs/FIDELITY-AB.md`,
`docs/FIDELITY-MAX-PLAN.md`, `docs/INTRO-CROWD-DEEP.md`, `docs/INTRO-GAP-ANALYSIS.md`,
`docs/INTRO-GAP-NEXT.md`, `docs/CROWD-PERF.md`, `docs/MVFG-IMPL.md`, `docs/MVFG-QUALITY.md`,
`docs/VRAM-STUTTER-AUDIT.md`, `docs/ROADMAP.md`.

---

## 0. TL;DR

1. **The steady fight is GPU-work-bound, and also nearly CPU-recording-bound.** In the last
   steady window (`:3143-3145`, 240 frames in 10 s = **24.0 real fps**, frame 41.7 ms):
   `gpu-busy 38.18 ms/f` + `gpu-gap 3.50 ms/f` = 41.68 ms (~100 % of the real interval), while
   `Thread_Gpu` reports only **1.90 ms/frame idle** (`gpu-thread-idle` 456 ms / 240). MVFG adds
   the second displayed frame (shown ~48-50 fps) without moving the 40 ms floor: `real 24.6` /
   `gen 24.6`, `gen->real 20.5 ms`, `real->gen 20.3 ms`, 0 dropped (`:3226`).
2. **The 40 ms is not one bug; it is a stack of recurring 4-7 ms blocks plus ~44 000 small
   ops/s.** Trace-derived GPU split of the 38 ms (59 complete frame segments from the 20
   `gpu-trace` windows at `:2662-3225`, sum 37.62 ms/f, frame span 39.8 ms):
   - mixed draw+compute heavy passes (`c>=40`): **15.18 ms/f** (4.05 packets/f), of which group A
     `ps150a73ae/46801493/83a9423c/...` **5.67 ms/f** and group B
     `psab00ec7f/470208a9/18270563/...` **4.54 ms/f** (with ~2.3 MB/f uploads);
   - pure compute packets: **7.21 ms/f**, dominated by the **c150-200 dispatch cluster
     (5.53 ms/f; 6.1-7.3 ms when present, 68 packets/59 frames; uploads up to 4.5 MB)**;
   - draw-only packets (`c=0`, 3605 draws/f): **6.97 ms/f**; the crowd G-buffer packets
     (`ps4786e2d1`/`ps806d8cdf`) are **2.03 ms/f / 781 draws/f**, the crowd motion-vector packets
     (`ps0aabe032`) **1.62 ms/f / 833 draws/f** → **crowd ≈ 3.6 ms/f GPU and ~1600 of the
     4404 draws/f**;
   - light mixed packets (`c=1..39`): **6.33 ms/f** (draws+scoffolding, 2.0 MB upload/f);
   - `R_FLIP` present packet: **1.93 ms/f** (1/frame; `cs7ea7abc8` [= replaced `fea7abc8`] +
     `cs7f5764a807a33289` + post/UI PS).
   `gpu-gap 3.50 ms/f` = render command-buffer bubbles visible in the trace (~2.19 ms/f) plus
   the MVFG generated command buffer + swapchain blits/present on the same queue (~1.3 ms/f
   inferred; presentation work is documented as falling inside `gpu-gap`, `PERFORMANCE-NEXT.md` §0).
3. **The installed shadow shader is NOT the baseline v2 — the repo ships the experimental PCF2x
   candidate.** `shaders/0df40019f205c72d_iface_c7669257422fe537.spv` is 66,748 B, MD5
   `2fbe269e36aef94d6727506390b13c31` = SHADOW-DEEP's `pcf2x` (2 `OpImageDrefGather` per tap,
   +16/+14 ALU per tap), loaded at `:80`. `SHADOW-DEEP.md` §2.1 still describes `a1e613e4`
   (66,228 B) as shipped — stale. Baseline v2 is backed up at
   `%TEMP%\shadow-deep\ab_pcf2x\backup\0df40019f205c72d_iface_c7669257422fe537.spv`
   (MD5 `a1e613e434c308b4b79989ef2d169a34`). Expected recovery from reverting PCF2x → v2:
   **~1.0-2.5 ms/f** (estimate; SHADOW-DEEP: 2x costs +40-80 % of the PCF part, so the delta is
   29-44 % of the PCF2x time; the whole c150-200 cluster it sits in is 5.53 ms/f).
4. **PSSR2 is being fulfilled by AMD FSR 3.1.6 at 1920x1080 → 1920x1080 (1:1) on every title
   frame** (`:1541-1542` context 1920→1920; `:890,1060` "1800 requests 1800 upscaled" in the
   earlier 100 fps phase; the fight had ~1680 requests in ~70 s so no second summary printed; high-confidence
   inference, verify with `gpu-zone blit`).
   It is recorded inline on the render command buffer (`renderPssr.cpp:989-1047`,
   `DrainGpuThreadCommands` then `Fsr::Dispatch`), so its time is **inside** one of the mixed
   packets above, not in `gpu-gap`. The game's TAAU (`37eda09a`, replaced) has **0 trace hits**
   in this route: "TAAU replacement vs original" is inactive here. Estimated FSR 1:1 cost
   **~1-2.5 ms/f** (inferred, measure with `KYTY_UPSCALER_BARRIER_MERGE=1` + GPU zones →
   `gpu-zone blit`).
5. **MVFG's own GPU passes are not a 3-5 ms item.** They are a separate command buffer that
   appears in `gpu-gap`: `gpu-gap 3.50 ms/f` minus trace-visible bubbles 2.19 ms/f leaves
   **~1.3 ms/f** for MVFG's 17-dispatch generated frame + generated blit/UI + any real-present
   blit. Do not blame MVFG for the 40 ms floor; its measurable problem is CPU/present pacing —
   the uncommitted pacer holds `graphics.queue_mutex` across `vkQueuePresentKHR` (`mvfg.cpp:702-706`,
   present mode `Fifo` at `:47`), matching `submit 10.52 ms/f` with `queue-lock-wait 9.81 ms/f`
   (`:3143`) and paired 20.5-23.0 ms `slow-wait: submit/queue-lock-wait` lines (`:3120-3121`,
   `:3133-3134`; also VRAM-STUTTER-AUDIT F4).
6. **CPU side is tighter than it looks.** `Thread_Gpu` idle is only 0.54-1.90 ms/f across fight
   windows (`:2705,2860,2996,3143`), `submit 10.52 ms/f` is 93 % `queue-lock-wait 9.81 ms/f`,
   guest threads spend `tick-wait 8.09 ms/f` (`guest-write-fault 6.55 ms/f`,
   `gpu-thread-read-fault 1.54 ms/f`, `:3149,3153`), and buffer GC costs `full-drain 0.81 ms/f`
   plus 17-27 ms spikes every 30 frames (`:3159`; VRAM-STUTTER-AUDIT F2). After ~2 ms of GPU
   savings, CPU recording/submit is likely to cap the gain unless draw/submit CPU also drops.
7. **Largest single unknown lever: VRAM spill.** VRAM-STUTTER-AUDIT F1 reports 5 guest buffers
   (2,336 MiB total) placed in system memory (`:1916,1957,2008,2352,2459`; budget 6,262 MiB at
   `:1921`) — the GPU reading those over PCIe can inflate any packet touching them. The single
   6.9 ms crowd G-buffer packet (`#69962`, `:3225`) vs a 2.0 ms/f average for the same shader
   pair is consistent with such stalls (inference). Fixing placement is the only lever that can
   plausibly move the floor by several ms; it is covered in depth in `docs/VRAM-STUTTER-AUDIT.md`.
8. **Do not chase:** shadow interval 2 (cannot skip `0df40019`; only the atlas raster, ~0.5-1 ms
   at best, plus 30 Hz shadow cadence), DOF/postFX (~1.35 ms/f in packets containing the filmic
   shader; DOF restoration was neutral 55.6 vs 55.3 fps at 0.7), MVFG pass removal, crowd worker
   `ret` patches (CPU-only 0.3-1.5 ms, unproven safety), or TAAU tuning (not dispatched).

---

## 1. Configuration actually measured (`<LOG>`)

| Item | Value | Evidence |
|---|---|---|
| Device / driver | RX 5700 XT, amdvlk 26.12.1, 12 threads, **rebar=0**, `tier=default force=1 gated=[none]` | `:23-24` |
| Render scale | 1.0 native (1920x1080), preset `ufc6-visual-01.004.quality10.json` | `:1541`, `jogar.ps1:3,130` |
| Shadows | Full shadows (no quarter pairs), `KYTY_SHADOW_INTERVAL=1` ("shadow atlas on one frame in 1") | `:275`, `jogar.ps1:222` |
| Shadow PCF shader | **PCF2x candidate** 66,748 B / MD5 `2fbe269e36aef94d6727506390b13c31`, `shader-replace: 0df40019...` | `:80`; repo file stats |
| PostFX / DOF | filmic/vignette/lens dirt/motion blur ON, film grain OFF, DOF ON; FSR sharpness 0.00 | `:28`, `:94-110`, CHANGELOG |
| Safe post skip | `KYTY_PRO_SKIP_SHADERS=939730bf...,4136896e...` (already applied) | `jogar.ps1:220`, `:394` |
| Crowd | ON (crowd mod not applied); crowd PS/VS live (`4786e2d1`/`806d8cdf`/`0aabe032`, VS `52b4cf2e`/`2ecbace3`) | `:1406-1419`; CROWD-PERF §1 |
| Upscaler | PSSR2 request → AMD FSR 3.1.6, **1920x1080 → 1920x1080**, jitter ±0.25 px, sharpness 0.00 | `:620-624`, `:1541-1542`, `:890,1060` |
| Frame generation | MVFG 2x, pacer ON, present `Fifo`, swapchain `R8G8B8A8Unorm` SDR, container `R8G8B8A8Unorm` | `:45-48`, `:626` |
| Shader replacements | 45/45 (`replacements=shaders(45/45)`) | `:24` |
| VM / caches | texture-cache 3854 images / 2239 MiB; buffer-cache 896 MiB; VRAM budget 6262 MiB | `:3145`, `:1921` |

Fight windows (`:2705,2860,2996,3143`): 21.8 → 22.2 → 24.2 → 24.0 real fps, `gpu-busy`
39.80 / 39.93 / 37.53 / 38.18 ms/f, `gpu-gap` 6.04 / 5.17 / 3.82 / 3.50 ms/f,
`draws/f` 4474 / 4461 / 4370 / 4404, `dispatches/f` 813 / 831 / 790 / 782.
The 10 s before the end (`:3055-3144`) is the cleanest steady state: p50 40 ms, p95 48 ms,
p99 58 ms, max 100 ms, all 240 frames ≥25 ms, `game-time<=80%`, 1 late vblank, MVFG 25 real /
25 gen, 0 dropped / 0 resets / 0 pauses.

---

## 2. The 41.7 ms budget (last steady window `:3143-3145`, 240 frames)

```text
real frame 41.7 ms
├─ GPU render-scheduler command buffers  38.18 ms  (91.6 %)  [gpu-busy]
│   ├─ mixed draw+compute heavy (c>=40)  15.18 ms  (4.05 pkt/f)   ── group A 5.67 + group B 4.54 + other ~5.0
│   ├─ pure compute (d=0)                 7.21 ms  (2.0 pkt/f)    ── c150-200 cluster 5.53 + c50-149 1.33
│   ├─ draw-only (c=0, 3605 draws)        6.97 ms  (11.2 pkt/f)   ── incl. crowd GBuf 2.03 + crowd MV 1.62
│   ├─ mixed light (c=1..39)              6.33 ms  (3.5 pkt/f)    ── c10-39 5.49 + c1-9 0.84
│   └─ R_FLIP present packet              1.93 ms  (1.0 pkt/f)
├─ GPU gap between our render buffers      3.50 ms  (8.4 %)   [gpu-gap]
│   ├─ inter-packet bubbles seen in trace ~2.19 ms  (6.8 gaps/frame >0.05 ms)
│   └─ MVFG generated cb + swapchain blits/present + outside-frame ≈1.3 ms (inferred)
└─ CPU (not additive to the GPU wall, but co-limiting)
    ├─ Thread_Gpu idle                    1.90 ms/f  (active ≈39.8 ms/f)
    ├─ GpuQueueSubmit: submit 10.52 ms/f of which queue-lock-wait 9.81 ms/f
    ├─ guest threads tick-wait 8.09 ms/f (guest-write-fault 6.55, gpu-thread-read-fault 1.54)
    ├─ buffer-gc full-drain 0.81 ms/f amortized + 17-27 ms stall every 30 frames
    └─ readback 1733/10 s = 7.2/frame, 0.33 MiB/frame; defer-reads fallbacks tiny (390 ms/10 s)
```

Trace-to-drain-stats consistency: 59 complete frame segments parsed from the 20 `gpu-trace`
windows at `:2662-3225` sum to **37.62 ms/f** of command-buffer time vs `gpu-busy 38.18 ms/f`;
trace-visible gaps sum to **2.19 ms/f**; average segment span 39.8 ms vs 41.7 ms real interval.
The 20 windows are the race's own `tick-wait`/`full-drain` diagnostic traces (100 ms history,
max 80 runs, 0.1 ms quantized).

How the trace was read (important for interpreting hashes): each run lists at most **6 distinct
shaders** (`BufferShaderSlots = 6`, `drainStats.cpp` `GpuRun::shaders`), with bit 63 used as the
compute flag and printed hex without leading zeros. Therefore `ps6d8cdf773f84a7` = `806d8cdf773f84a7`,
`psaabe032a553d822` = `0aabe032a553d822`, `cs7ea7abc8f8264e95` = `fea7abc8f8264e95`, and
`0df40019f205c72d` / `5429ea1e35018eb5` (printed `df40019...` / `5429ea1e...`) have **0 hits**
only because they sit in packets that already show 6 other shaders.

---

## 3. Where the GPU time goes

### 3.1 Coarse split over 59 complete frames (ms/frame)

| Packet class | ms/f | packets/f | draws/f | dispatches/f | upload/f |
|---|---:|---:|---:|---:|---:|
| mixed draw+compute, `c>=40` | **15.18** | 4.05 | 397 | 535 | 3.3 MiB |
| mixed draw+compute, `c=10..39` | 5.49 | 2.00 | 291 | 26 | 1.3 MiB |
| mixed draw+compute, `c=1..9` | 0.84 | 0.51 | 67 | 5 | 0 |
| draw-only (`c=0`, `d>0`) | **6.97** | 11.19 | 3605 | 0 | 0.36 MiB |
| compute-only `c>=150` (`d=0`) | **5.87** | 1.20 | 0 | 221 | 3.0 MiB |
| compute-only `c=50..149` (`d=0`) | 1.33 | 0.71 | 0 | 69 | 0.4 MiB |
| compute-only `c=1..49` (`d=0`) | 0.01 | 0.12 | 0 | 1 | 0 |
| `R_FLIP` present (1/frame, 24 draws, 3 disp) | 1.93 | 1.00 | 24 | 3 | 0 |
| **sum** | **37.62** | | **4384** | | |

Totals match `workload draws/f=4404, dispatches/f=782` (`:3145`; some dispatches are drawless
and some draws are in the tiny gaps/end packets). `gpu-busy` rows at `:3146-3159` attribute
33.16 ms/f to `unattributed -`, 2.41 ms/f to `R_FLIP`, 1.53 ms/f to `DISPATCH_INDIRECT`,
0.97 ms/f to `R_RELEASE_MEM`.

### 3.2 Recurring heavy blocks (named, with evidence)

| Block | Time | Evidence / contents |
|---|---:|---|
| **c150-200 compute cluster** | **5.53 ms/f** avg; 6.1-7.3 ms when present; 68 packets / 59 frames | `d0 c178-200`, 0 draws, 0-4.5 MiB upload; e.g. `#69948` 6.5 ms `:3225`, `#69969` 6.1 ms `:3225`, `#68070` 7.1 ms `:3132`, `#68550` 6.3 ms `:3202`; listed shaders `cs2316f0a8`, `cs21c0ec52`, `cs1127da93`, `cs27f9f9d9`, `cs375ca937`, `cs562024d7` + hidden. **This is the almost certain host of `0df40019` and `5429ea1e`** (docs: 0df40019 ~3.2 ms and 5429ea1e ~1.9 ms at 0.7, ROADMAP / PERFORMANCE-NEXT §3); hidden by the 6-shader cap. |
| **Heavy pass group A** | **5.67 ms/f**, 0.85 pkt/f, 105 draws/f, 79 disp/f | packets with `ps150a73ae`, `ps2b032e83`, `ps84a57b33`, `ps83a9423c`, `ps46801493`, `ps7465fe82`, `ps61f90869`; e.g. `#69950` d101 c93 **7.1 ms** `:3225`, `#69925` d156 c51 6.0 ms `:3225`, `#68506` d101 c93 6.7 ms `:3202` |
| **Heavy pass group B** | **4.54 ms/f**, 0.90 pkt/f, 95 draws/f, 50 disp/f, ~2.3 MiB upload/f | packets with `psab00ec7f`, `ps53dc8651`, `ps2a7fd17e`, `ps6c873fd1`, `ps18270563`, `ps470208a9`, `ps3c07c9c7`, `ps5e4ee54c`; e.g. `#69951` d111 c49 **5.2 ms** u2888 `:3225`, `#69974` d111 c49 **5.8 ms** u6356 `:3225` |
| **c50-149 compute packets** | 1.33 ms/f; e.g. 5.9-6.5 ms in ~1 frame of 2-3 | `#68551` d0 c60 **5.9 ms** u0 `:3202`; `#69972` d56 c82 **6.5 ms** `:3225`; `#69924` d0 c91 6.2 ms `:3225`; guest shaders like `cs4f48fb67`, `cs57fa0b32`, `cs17c74dba`, `cs82e737e9`, `cseb32973d`, `cs33090374`, `cs193f1a19`, `cs78f6d988` |
| **Frame-start compute** | ~1-2 ms/f (part of mixed c>=40) | `#68535` 3.0 ms d0 c153 u3416, `#68536` 1.3 ms d3 c253, `#68537` 1.9 ms DISPATCH_INDIRECT d134 c164 `:3202`; `cs1ef289bf`/`cs5b391216`/`cs5c88a697`/`cs4b8ae54f`/`cs120a6ef3` etc. |
| **Crowd G-buffer** | **2.03 ms/f**, 2.98 pkt/f, 781 draws/f | packets containing `ps4786e2d1`/`ps806d8cdf` only: typical d256 packets 0.4-1.3 ms; **outlier `#69962` d256 c0 6.9 ms `:3225`** (same shader pair, 10x the typical packet — PCIe-spill/VRAM suspect). Docs (CROWD-PERF §2.2, INTRO-GAP §3.7): crowd G-buffer PS `4786e2d1`/`806d8cdf`, motion vectors `0aabe032`, crowd VS `52b4cf2e`/`2ecbace3`. |
| **Crowd motion vectors** | **1.62 ms/f**, 2.25 pkt/f, 833 draws/f | packets containing `psaabe032`; often mixed with `ps57754cc4`/`ps3f3aa3b2`/`ps4fbe1e29` (d~330-512, 0.3-1.0 ms each); `#68540` d172 1.6 ms `:3202`, `#69940`-class d512 1.0 ms `:3225` |
| **End / post / UI + present** | **4.40 ms/f** (incl. `R_FLIP` 1.93) | packets with `ps1c3d34af`/`ps33b6b0fc`/`ps11dd6891`/`ps51c0de3c` and `cs9bdd9591`/`ps6eed951f`; `#69975` d48 4.1 ms + `#69976` R_FLIP 1.9 ms `:3225`; filmic ACES `eb327e4a` packets alone: **1.35 ms/f** (0.34 pkt/f, 19 draws/f); safe-skipped `939730bf` already off (`:394`) |
| **Hair OIT `2ef93a49`** | 0.22 ms/f (0.05 pkt/f, 3.2 disp/f) | tiny in trace; `5429ea1e` hair shading is hidden inside the c150-200/mixed packets (docs ~1.9 ms at 0.7) |

No packets carry `cs37eda09a` (TAAU replaced v3), `cs5429ea1e`, `cs0df40019`, `ps8c58173e`
(sharpening) or `psbf924ea0` in the printed 6-shader lists. `37eda09a` is genuinely not
dispatched (0 hits across all `cs` tokens regardless of masking); the others are masked by the
6-shader cap (their likely hosts are the heavy compute/mixed packets above).

### 3.3 What is *not* where the 40 ms goes

- **MVFG passes:** bounded by `gpu-gap`: 3.50 ms/f total, of which trace-visible renderer bubbles
  already account for 2.19 ms/f → ~1.3 ms/f shared by MVFG's generated command buffer (prep,
  clear, keys, scatter, 6×down, 6×up, resolve, 2×motion capture, colour capture = ~20 dispatches
  at 1080p) and the swapchain blit/UI/present. It is worth keeping, not removing; micro-opts are
  worth ≤0.5 ms (see §6).
- **PostFX/DOF:** filmic/present packets ~1.35-4.4 ms/f total including present; DOF was measured
  neutral (55.6 vs 55.3 fps, FIDELITY-MAX-PLAN §Stage 3); sharpening (`8c58173e`) is at
  sharpness 0 and effectively unused. No 3-5 ms there.
- **Shadow interval:** `KYTY_SHADOW_INTERVAL` only skips shadow-atlas draws; `0df40019` executes
  every frame regardless (SHADOW-DEEP §2.4). Full+i1 vs no-shadow baseline was ~−1.7..−2.5 fps
  at 0.7 (~0.7 ms/f); at 1.0 the atlas raster is ~1-1.5 ms/f, so interval 2 saves ~0.5-1 ms/f
  with 30 Hz shadow cadence.
- **TAAU replacement vs original:** inactive (see §0.4). The active upscaler is FSR 3.1.6 at 1:1.
- **Readbacks:** 7.2/frame but only 0.33 MiB/frame (`readback n=1733 78.4MiB` per 10 s,
  `:3143`); `gpu-read-queue queued=5 (1.8 ms) fallback=2` (`:3220`); `defer-reads` fallback
  113 events / 390 ms per 10 s (`:3128`). Not a steady-frame lever.
- **Render-scale / pixel count:** 1.0 is the user's quality requirement; 0.7/0.8 are the only
  existing large lever (`CROWD-PERF.md` §0.2) but they lower resolution, so excluded here.

---

## 4. CPU, submit and stall picture (same window, `:3143-3196`)

| Metric | Value | Evidence |
|---|---:|---|
| `gpu-busy` | 38.18 ms/f | `:3143` |
| `gpu-gap` | 3.50 ms/f (unattributed 2.42, R_RELEASE_MEM 0.88, rest ~0.2) | `:3143`, `:3158-3171` |
| `full-drain` | 0.81 ms/f; `buffer-gc` 8/10 s, avg 19.8 ms (158 ms/10 s = 0.66 ms/f) | `:3143`, `:3159` |
| `tick-wait` | 8.09 ms/f: `guest-write-fault` 6.55 ms/f (n=332, avg 4.73 ms), `gpu-thread-read-fault` 1.54 ms/f (n=108, avg 3.41 ms) | `:3149`, `:3153` |
| `submit` / `queue-lock-wait` | 10.52 / **9.81 ms/f** (n=6110; 93 % lock wait) | `:3143` |
| `slow-wait` 20-23 ms pairs | 17 `submit` + 16 `queue-lock-wait` in fight 3 (~0.4 s / 30 s) | `:3120-3121`, `:3133-3134`; VRAM-STUTTER F4 |
| `Thread_Gpu` idle | 1.90 ms/f (456 ms/10 s); 0.54-1.72 ms/f in earlier windows | `:3152`; `:2705,2860,2996` |
| `priority-wait` / `blocked-poll` | 0.17 / 0.00 ms/f | `:3143` |
| `workload` | draws/f 4404, dispatches/f 782, submits/f 25.5, write-faults/f 116.9, upload 7.84 MiB/f, download 0.30 MiB/f | `:3145` |
| diagnostics | compute chain 57.5 % dispatches without barrier (897 ended a rendering instance); cross-buffer find 86.1 % / rebind 77.4 % (fast-clean 0); sampler-group 96.7 %; `readback clean=4` | `:3209`, `:3218`, `:3207`, `:3143` |
| `slow-wait` guest faults | `tick-wait/guest-write-fault` 20.3 ms at :3141; top `fault-site write` PCs on Job1 (1029×771 ms and 1070×740 ms per 10 s) | `:3141`, `:3194-3195` |

Two viable mechanisms explain `Thread_Gpu` only 1.9 ms/f idle while the GPU is 38 ms busy:
(a) the emulator really spends ~38-40 ms/frame recording 4404 draws + 782 dispatches + 7.8 MiB
uploads (docs quote ~3.3 us/draw at base, INTRO-GAP §3.7: 1350 crowd draws ≈ +4.5 ms CPU), or
(b) `Thread_Gpu` is back-pressured behind `GpuQueueSubmit`'s 9.8 ms/f lock wait (pacer/present
holding `queue_mutex`, `mvfg.cpp:702-706`). The log cannot separate (a) from (b). Either way:
**GPU-only savings above ~2 ms/f will not translate 1:1 into fps until draw/submit CPU also
shrinks or the queue-lock stall is removed**, and crowd draw reduction (density/LOD) or the
pacer fix is the lever that helps both sides.

---

## 5. GPU vs CPU verdict

- **Steady fight = GPU busy 91.6 % of the real frame**; there is no CPU wall in the sense of
  idle GPU time: `gpu-busy` + `gpu-gap` ≈ 100 % of the 41.7 ms interval; frames only get longer
  when a submission bubble/stall (buffer GC drain, queue-lock submit stall, write-fault tick)
  lands.
- **But CPU has <2 ms headroom** (`Thread_Gpu` idle 1.9 ms/f; `submit` 10.5 ms/f; guest
  `tick-wait` 8.1 ms/f). The 40 ms frame is best described as *co-limited*: 38 ms of guest GPU
  command buffers, ~2 ms of renderer bubbles + ~1.3 ms MVFG/present, and a CPU/command path with
  only 0.5-1.9 ms idle and 20-23 ms stalls when the queue lock is held.
- **MVFG is not the bottleneck:** confirmed by `gpu-gap` budget and by the paced cadence
  (`real 41-42 ms`, `gen 41 ms`, `gen->real 20.1`, `real->gen 21.9`, 0 paused/dropped).

---

## 6. Ranked changes by expected ms gain / risk (no visual-quality reduction)

Gains are per real frame (41.7 ms ≈ 24 fps); `[M]` = measured in log/docs, `[C]` = calculated
from log + docs, `[E]` = estimate to confirm by A/B. Every item must pass §7.

| # | Change | Expected gain | Risk | Visual | Evidence / how |
|---|---|---:|---|---|---|
| 1 | **Keep the guest arena in VRAM (fix F1 spill)** — reclaim caches, retry device-local before VMA host fallback, cap texture cache for ≤8 GB (details and code in `VRAM-STUTTER-AUDIT.md` F1/F5) | **0-5+ ms [E]** (only lever that can explain multi-ms floor and the 6.9 ms crowd outlier) | Medium | None | `:1916,1957,2008,2352,2459,1921`; 2336 MiB host-placed; trace `#69962` 6.9 ms vs 0.4-1.3 ms typical crowd packet `:3225`; c178-200 cluster uploads 0-4.5 MB |
| 2 | **Revert `0df40019` from PCF2x to baseline v2** (or keep PCF2x only if the softer penumbra is required), restore 66,228 B / MD5 `a1e613e4...` (temp backup `%TEMP%\shadow-deep\ab_pcf2x\backup\...`) | **1.0-2.5 ms [C/E]** (PCF2x extra = 40-80 % of PCF part per SHADOW-DEEP; delta 29-44 % of PCF2x time; whole c150-200 cluster 5.53 ms/f) | Low | Shadow penumbra slightly sharper (documented baseline) | `:80`; repo file MD5 `2fbe269e` = SHADOW-DEEP `pcf2x`; backup MD5 `a1e613e4`; ROADMAP/PERFORMANCE-NEXT: 0df40019 ~3.2 ms at 0.7 |
| 3 | **Measure and cheapen the 1:1 PSSR2→FSR 3.1.6 pass** — first run with `KYTY_UPSCALER_BARRIER_MERGE=1` + `KYTY_GPU_ZONES_SAMPLE=30` and read `gpu-zone blit`; then A/B `KYTY_FSR_VERSION=2` (FSR 2.3.4, offered at `:26`), or route plain 1:1 requests through a TAAU-v3-style pass (`37eda09a`, lab 0.482 ms vs 0.814 ms translation, TAAU-HAIR-DEEP §3) while keeping MVFG motion capture | **1-2.5 ms [E]** if FSR 1:1 is ≥2 ms | Medium (upscaler replacement / motion capture coupling) | AA/shimmer must match: screenshots static + pan, hair, HUD text | FSR context 1920→1920 `:1541-1542`; 1800/1800 `:890,1060`; TAAU 0 trace hits; FSR inline `renderPssr.cpp:989-1047` |
| 4 | **Remove the pacer/present `queue_mutex` stall** — A/B `KYTY_MVFG_PACE=0` first (no rebuild); if confirmed, have the pacer not hold `graphics.queue_mutex` across a blocking `Fifo` present (or bound outstanding presents / move to a present queue), keeping Vulkan external sync | **0.5-1.5 ms gap [E] + removes 17×20-23 ms stalls/30 s [M]**; may free `Thread_Gpu` back-pressure | Medium | None (same frame order/content; `PACE=0` changes spacing for the test only) | `:3120-3121`, `:3133-3134`, `:3143`; `mvfg.cpp:693-705`; VRAM-STUTTER F4 |
| 5 | **Crowd PS optimized shader replacements (`0aabe032`, `4786e2d1`, `806d8cdf`)** + prove `KYTY_PROMOTE_GLOBAL_LOADS=1` (default ON; run `=0` once as regression check); bit-exact replacement verified with `tools/shader_ab.py` | **0.5-1.5 ms GPU [E]** (crowd packets 2.03 + 1.62 ms/f; ~half is real crowd draws per Nsight) | Medium (shader parity + visual) | Must be bit-exact equivalent | CROWD-PERF §0.5, §3 table; `:1406-1419`; trace crowd packets `:3202,3225` |
| 6 | **Async buffer-GC publication** (F2) — queue copies via `ReadbackQueue` and retire next frame instead of `m_scheduler.Wait(completion_tick)`; zero-code first: `KYTY_GC_DIRTY_INTERVAL=60/120`, `KYTY_BUFFER_IDLE_FRAMES=30..45` | **0.5-0.8 ms average [M/C]** + removes 17-27 ms spikes (`full-drain 0.81 ms/f`, buffer-gc 0.66 ms/f) | Medium-Low | None | `:3143,3159`; slow-wait lines `:3083,3092,3112,3123,3135`; VRAM-STUTTER F2 |
| 7 | **Crowd density/LOD via `attendanceLevel`** (future REA mapping; reduces both GPU draws and CPU recording; CROWD-PERF §3) | **1-2+ ms [E]** proportional to cut | High (unmapped binding; gameplay/visual) | Fewer/less-distant crowd actors; requires A/B | INTRO-CROWD-DEEP `/crowd` state; CROWD-PERF §3 |
| 8 | **Shadow atlas interval 2** (`KYTY_SHADOW_INTERVAL=2`) | ~0.5-1.0 ms [C/E] (atlas raster only; `0df40019` unchanged) | Low | 30 Hz shadows, 2-frame stepping in motion (quality trade) | FIDELITY-AB `shhigh_i1` vs `i2` (+1.6-2.5 fps at 0.7); SHADOW-DEEP §2.4 |
| 9 | **MVFG micro-opts:** PASS 8 identity copy when VideoOut size == output/container; skip generation on `F_SHOW_B` frames; exact image barriers between passes instead of `AllCommands` | **0.2-0.6 ms [E]** | Low-Medium | None if copy path byte-exact | `mvfg_passes.comp:486-505`, `mvfg.cpp:843-850`; MVFG-QUALITY §3.12; MVFG total ≈1.3 ms/f (§3.3) |
| 10 | **Hair `5429ea1e` shading-rate/LOD** (shader rewrite, keep colour) | 0.5-1.5 ms [E] | High (hair look) | Visible hair shading risk | ROADMAP item 3; docs ~1.9 ms at 0.7; hidden in c150-200 cluster |
| — | **Do not do:** crowd worker `ret` (CPU only 0.3-1.5 ms, unproven safety, CROWD-PERF §0.4), disabling MVFG (loses 2x shown, real gain <1 fps, verified by gap budget), shadow interval 0, TAAU tuning (not dispatched), postFX/DOF cuts (neutral), skip list additions (only the approved pair at `jogar.ps1:220`) | | | | |

Practical 3-5 ms combination: **#1 (VRAM) + #2 (PCF2x→v2) + #4 (pacer lock)** is ~2-4 ms with
low/medium risk and no intended visual change beyond the documented shadow baseline; add **#3**
(FSR 1:1) after its zone measurement if ≥2 ms, or **#5/#6** for another ~1 ms. Because
`Thread_Gpu` has only 1.9 ms/f idle, land #4/#6 (CPU/submit) in the same pass as #2/#3 so the GPU
savings are not eaten by CPU/submit stalls; verify with real-fps and p95 gates, not just
`gpu-busy`.

---

## 7. Validation plan (A/B replay, fps gate, screenshots)

1. **Reproduce the scene deterministically.** Reuse the `KYTY_DEBUG_PAD_REPLAY` route from
   `docs/PERF-AB-RESULTS.md` §"Replay route and scene timing" (Cross/Up taps; tutorial HUD at
   ~200-210 s) or a recorded fight route that reaches the same fight camera; wrapper outside
   `<REPO>` (as in that doc). Keep `-Quality 1.0`, MVFG 2x, crowd ON, full shadows, interval 1.
   Prewarm `_PipelineCache` once (`precarregar-cache.cmd`) so each arm starts cache-hot.
   Interleave **A-B-A-B** in fresh PowerShell windows (host drift ±3 fps is documented in
   FIDELITY-AB); ignore the first 10 s after scene entry (pipeline/shader compiles).
2. **Collect per arm:** `drain-stats` every 10 s (fight windows analogous to `:2705,2860,2996,3143`),
   `frame-times`, `workload`, `MVFG: 1920x1080 render -> ...` lines, `slow-wait:` lines,
   `shader-replace:` lines, `Error`/`Fatal` count.
3. **Per-shader/zone attribution run (one per arm, short):**
   `KYTY_GPU_ZONES_SAMPLE=30` + `KYTY_UPSCALER_BARRIER_MERGE=1` (+ optionally
   `KYTY_PIPELINE_COST_MAP=<csv>` in a separate run). Read `gpu-zone` rows for
   `game-dispatch key=0df40019f205c72d`, `game-dispatch key=5429ea1e35018eb5`, crowd
   PS/VS keys (`4786e2d1`, `806d8cdf`, `0aabe032`), and `gpu-zone blit` (= PSSR/FSR cost with
   merge ON). This pins PCF2x, hair and FSR before/after instead of inferring them.
4. **Specific A/Bs:**
   - PCF2x → v2: swap only `shaders/0df40019...spv` in a scratch `KYTY_SHADER_REPLACE` copy; confirm
     `shader-replace: 0df40019f205c72d ... (iface) -> ...` and `replacements=shaders(45/45)`
     still appear; gate `gpu-zone 0df40019` drop ≥1.0 ms/f or real fps +≥0.5.
   - Pacer: `KYTY_MVFG_PACE=0` vs default on the **same** build (no rebuild) to confirm the
     20-23 ms `submit/queue-lock-wait` group (`:3120-3121` etc.) disappears; then apply the
     pacer fix and re-run default.
   - FSR 1:1: `KYTY_UPSCALER_BARRIER_MERGE=1` + zones first; then `KYTY_FSR_VERSION=2` or the
     replacement path; never disable PSSR2 without an AA screenshot gate.
   - Crowd shader: `tools/shader_ab.py validate/prepare` for bit-exact parity; run
     `KYTY_PROMOTE_GLOBAL_LOADS=0` once to confirm promotion is active (expected regression if
     it matters, not a shipping change).
   - VRAM/GC/texture: `grep -c "placed in system memory"` must be 0; watch `vram:` peaks vs
     budget, `buffer-cache`/`texture-cache` MiB, `full-drain buffer-gc` slow-waits and
     `KYTY_DEBUG_IMAGE_CHURN=1` if texture GC moves.
5. **Acceptance gate (per change, paired A/B):**
   - `Error`/`Fatal` = 0; MVFG `dropped 0 / resets 0 / pauses 0`; `game-time%` not lower.
   - Real fps median (drain frames/10 s and MVFG real) **+≥0.8 fps or ≥+2 %** with
     `gpu-busy` **−≥1.0 ms/f** (target 3-5 ms for the combined set);
     `frame-times` p50/p95/p99/max not worse; `≥25 ms` share not worse.
   - `queue-lock-wait`, `submit`, `full-drain`, `tick-wait` not worse; the 20-23 ms `slow-wait`
     submit group reduced/absent for #4; `shader-replace` lines present for #2.
   - MVFG shown fps ≥ baseline (~48-50), `gen->real` / `real->gen` ≈ 20 ms each.
6. **Screenshots:** fixed-time PrintWindow captures at the same replay times (script pattern in
   PERF-AB-RESULTS §"How the runs were driven"), compared with `tools/visual_regression.py` and
   by eye at 100 %: close-up shadow edges (PCF2x revert), skin/hair/AA/text/HUD and cage fence
   (FSR/TAAU/crowd shader candidates), generated-frame HUD text + limbs + crowd pan (MVFG).
   Cycle/looping captures on shadows/pans are required for temporal checks (camera-cut ghosting,
   30 Hz shadow stepping if #8 is tried).

---

## 8. Limits / stale notes

- Single run log; it **ends abruptly** at `:3225-3228` right after a `gpu-trace` line (no
  shutdown/save lines), so the last trace frames may be truncated and MVFG/pipeline save behavior
  is not visible.
- No GPU per-shader timing was enabled in this run; the trace has 0.1 ms resolution, prints at
  most 6 distinct shaders per command buffer (`BufferShaderSlots = 6`), and `0df40019` / `5429ea1e`
  / FSR/PSSR2 are not individually visible. Statement "0df40019 is inside the c150-200 cluster"
  is an inference from docs + packet shape; the zone run in §7.3 settles it.
- No same-route A/B arms exist in this log (no MVFG-off, crowd-off, PCF2x-off, FSR-off, or
  0.7 arm); all delta estimates lean on repo docs and are labelled `[C]`/`[E]`.
- Trace-derived shares cover the fight phase only (`:2662-3225`, 20 windows, 59 complete frame
  segments); the arena-load and 100 fps earlier phases (`:688-1543`) are different workloads
  (draws/f 63-84, MVFG shown ~200 fps, FSR 1800/1800).
- **Doc drift found:** `docs/SHADOW-DEEP.md` §2.1/§2.4 lists the baseline v2 (`a1e613e4…`, 66,228 B)
  as the shipped `0df40019` shader; the file on disk is the `pcf2x` candidate (`2fbe269e…`,
  66,748 B). `docs/ROADMAP.md`/`PERFORMANCE-NEXT.md` still call `0df40019` "SSS light merge" while
  SHADOW-DEEP establishes it as the tiled shadowed-light/PCF mask resolve; either way it is the
  largest single compute dispatch and the PCF2x delta applies.
- `docs/CROWD-PERF.md`, `docs/MVFG-QUALITY.md` and `docs/VRAM-STUTTER-AUDIT.md` were written from
  the same log in parallel; their F1/F2/F4/F5, crowd-shader and MVFG-quality findings are cited
  rather than re-derived here.
