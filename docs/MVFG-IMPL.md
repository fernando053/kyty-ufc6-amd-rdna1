# MVFG frame generation — implementation notes (corrected 2x architecture, honest overlay, even present pacer)

Date: 2026-12-24. Scope: what is implemented in the source clone for the built-in MVFG (motion
vector frame generation) generator, the corrected 2x architecture, the honest performance overlay
and the even present pacer, how to drive them, and how to validate at runtime. Follows
`docs/MVFG-FORMATS.md` in this repository. No game was launched for these notes; the build was
verified in this task (`build.ps1 ... -Target kyty_emulator`, EXIT=0).

## 1. What MVFG is here

MVFG generates 1–3 extra frames per title frame (2x–4x) by warping with the title's **own**
motion vectors and depth — no optical flow, no vendor runtime, no DLLs. The algorithm is the
LumeGX/Larp-Navi MVFG (kazin1898/Larp-Navi commit `8f9b63f`, as credited by gabztoo/LumeGX-RDNA1,
GPL-3.0-or-later); this tree carries an independent Vulkan/GLSL reimplementation of it (see
`NOTICE-MVFG.md`). The AMD FSR FG path (`frameGen.cpp/.h`) is untouched and remains available
with `KYTY_FRAME_GENERATOR=fsr` and `KYTY_FRAMEGEN_DIR` set. MVFG is opt-in/opt-out through
`KYTY_FRAME_GENERATOR` (the code default remains `mvfg`; the launcher scripts currently set
`fsr` until MVFG is validated in-game).

Passes (one compute source, compiled per pass with `-DPASS=n`):

| PASS | Name | Work |
|---|---|---|
| 1 | prep | dilate B's motion/depth from the nearest of its 3x3 (+ 17-neighbor edge refinement) into `dil`, once per title frame |
| 0 | clear | zero the keys buffer and field level 0 (per generated frame) |
| 2 | scatter keys | B's texels move to `o + (1-t)*m`, 2x2 footprint; key = depth band + inverse speed + source id packed in one uint32, combined with `atomicMax` (deterministic tie-break, one writer per cell) |
| 3 | scatter motion | the texel whose key equals the stored winner writes motion/depth/valid into level 0 |
| 4 | down | pyramid down x6: each coarser cell = its farthest valid child |
| 5 | up | pyramid up x6: a hole takes its parent |
| 6 | resolve | at the picture size: field motion (or B's own), off-B edge continuation, hole candidates checked against A, A/B visibility blend, edge fade, shading/text/overlay heuristics; output RGB from the blend, alpha from B; `F_SHOW_B` copies B |
| 7 | capture motion | copy the PSSR2 depth (slot 3) and motion vectors (slot 2), through their sampled views, into the next per-frame ring slot |
| 8 | display/capture colour | bilinearly resample the final presented picture (VideoOut / Presenter::Frame) into the presentation-colour history container, converting channel order/bit depth via the storage image format |

Timing: `count = mode - 1` outputs per title frame, each at `t = (k+1)/(count+1)` (2x: 1/2; 3x:
1/3, 2/3; 4x: 1/4, 1/2, 3/4).

## 2. Corrected 2x architecture

The previous integration generated from the PSSR2 slot-0 picture (pre-tonemap/pre-sRGB, HUDless,
B10G11R11) and blitted it after the real frame; it also misclassified HDR, presented one interval
late, and had no overlay composition, no clear barrier and unsafe lifecycle handling. The
corrected architecture has two render-thread phases and a present-thread pre-present phase:

1. **Motion capture (render command buffer, `ProcessPssr` → `Mvfg::CaptureMotion`).** Right after
   the PSSR2 upscale, PASS 7 copies depth (slot 3) and motion vectors (slot 2) through their
   sampled PSSR2 views into the next slot of a 4-frame owned ring (`R32_SFLOAT` depth, `R16G16_SFLOAT`
   motion, render/vector sizes, motion scale, near/far, reverse depth, reset flag). The ring slot
   is matched to the final picture B when that frame is prepared; its metadata carries the
   B-relative-to-A vectors of the same title frame.
2. **Final picture commit (render command buffer, `Presenter::PrepareFrame` on the main VideoOut
   bus → `Mvfg::CommitPresentation`).** The frame copied from VideoOut into `Presenter::Frame`
   is the **final presented picture** (after the game's post chain and in-game HUD), not the PSSR2
   output slot. PASS 8 resamples it into the owned colour history B in the **presentation colour
   container**: SDR UNORM 8-bit (`R8G8B8A8_UNORM`, converted to the swapchain format by the final
   blit) or the HDR path format (HDR10 10-bit UNORM container when storage-capable, else
   `R16G16B16A16_SFLOAT` holding the PQ display values). Prep runs once; each generated output then
   runs clear, scatter keys, scatter motion, 6x down, 6x up and resolve into an output-ring slot.
   Colour history A/B rotates (`prev_color`/`cur_color` swap), the motion ring slot becomes A for
   the next frame, and a batch `{frame_token, count, output slots}` is queued. The VideoOut main-bus
   frame token is stored in the `Presenter::Frame` and matched at present time. Blank/CPU/special
   frames or frames with no fresh PSSR2 capture produce no generated batch and reset history
   (passthrough).
3. **Present (present thread, `Swapchain::Present` → `Mvfg::PresentGenerated`).** For the token of
   the main frame being presented, generated frames are acquired, submitted and presented
   **before** the real frame's `vkQueuePresentKHR` (LumeGX/Larp-Navi/FFX order): the generated
   frame between A and B is shown after A and before B, not one interval late. If no generated
   batch is pending the real frame is still presented. `PresentGenerated` also owns the real
   present (`PresentTarget::real_present`, `real_image_index`, `real_wait_semaphore`) so the even
   present pacer can space the generated and real presents together (section 10).

### Presentation details

- **Order and semaphores.** `Presenter::Impl::Present` records/submits the real present command
  (which blits the real frame and composes the UI texture), then calls `Swapchain::Present(
  new_frame, mvfg_token, blank)`. `Swapchain::Submit` signals the real image's
  `m_render_complete` semaphore and a per-swapchain timeline semaphore `m_mvfg_ui_ready` with a
  monotonically increasing value. `Swapchain::Present` calls `Mvfg::PresentGenerated`: each
  generated frame acquires a swapchain image (100 ms acquire timeout, never infinite), records
  into a per-output-slot persistent command buffer, submits on the graphics queue waiting the
  acquire semaphore and the UI-ready timeline value (at `COLOR_ATTACHMENT_OUTPUT`) and signaling a
  per-swapchain-image signal semaphore. With the pacer off (`KYTY_MVFG_PACE=0`) it then calls
  `vkQueuePresentKHR` immediately waiting that signal semaphore and presents the real frame
  waiting `m_render_complete`, exactly as before. With the pacer on (default) the GPU work stays
  on the calling thread and only the `vkQueuePresentKHR` calls are queued to the pacer worker at
  even steps (section 10). No host fence is waited per extra present; slot fences are checked
  non-blockingly and only waited when the 6-slot output ring needs a slot back.
- **Colour conversion and clear.** Generated outputs are in the presentation container. The blit
  to the swapchain image converts to the swapchain format. A black clear is only recorded when
  the target rectangle is letterboxed (not full-frame), followed by a transfer-write→transfer-read
  barrier before the blit; a full-frame target skips the clear entirely.
- **Overlay/UI composition.** `Swapchain::RecordPresentCommands` composes the VideoOut overlay
  layer and SystemOverlay into the existing premultiplied-alpha `m_fg_ui_image` (swapchain format)
  when MVFG is active, exactly like the FSR FG UI texture path; the real swapchain keeps its
  direct overlay draw. `PresentGenerated` draws that UI texture over every generated swapchain
  image with the same `gpu_video_out_overlay` shader (premultiplied blend; for HDR10 the UI is
  already PQ-encoded, so the shader's `PQ_SOURCE` bit prevents a second conversion). HUD/overlay
  therefore stay on generated frames. The pacer only delays the present calls, not the GPU
  commands, so the single-buffered UI texture and queue submission order are unchanged.
- **HDR classification.** `F_HDR` is set only when the presentation path is genuinely linear HDR
  (float presentation format such as `R16G16B16A16_SFLOAT`/`R32G32B32A32_SFLOAT`). The PSSR2
  `B10G11R11_UFLOAT_PACK32` slot is never the colour source and never sets `F_HDR`. HDR10 PQ
  10-bit presentation is display-referred and runs the display path with the PQ values preserved
  (no double PQ encode/decode).

## 3. GPU-safe lifecycle and buffering

- **Output ring / pending batches.** Six output images (`OutputSlots = 6`) and up to four pending
  batches (`MaxBatches = 4`) keyed by the unique prepared main-frame token. A slot is never
  written while a present/blit may still read it: reuse checks the slot's fence (non-blocking,
  waiting only when needed) and slots released by dropped/stale batches are flagged `needs_idle`
  and wait the device idle before reuse. `batch.next` is incremented per queued/presented frame;
  stale batches (older frame tokens) and blank frames are dropped cleanly before any swapchain
  image is acquired.
- **Early-break cleanup.** On acquire timeout / present failure the remaining frames of the batch
  are dropped; an acquired swapchain image is never abandoned silently: a command buffer is
  submitted and presented when possible, and a present failure returns the swapchain result so
  `Swapchain::Present` recreates the surface/swapchain (which releases acquired images). Recorded
  command buffers are persistent per output slot and are reset only after their fence has
  signaled; they are never freed while in flight. Submit failure keeps the command buffer and
  flags the slot `needs_idle`.
- **Pacer lifecycle.** `Swapchain::Destroy` calls `Mvfg::DrainPresentPacer()` before the queue
  idle wait and before any swapchain/semaphore is destroyed: pending paced presents are flushed
  immediately (timed condition-variable waits, no busy loop), an in-flight `vkQueuePresentKHR` is
  waited for (2 s warning, then still waits rather than destroying live Vulkan objects), and the
  pacing cadence resets in `OnSwapchainDestroy`. The pacer queue is hard-capped: at 16 waiting
  presents the whole queue is flushed instead of dropping any acquired swapchain image. A late
  present failure (from the worker) is stored and returned by `Mvfg::TakePresentError()`; the
  next `Swapchain::AcquireNextImage` maps it to Recreate/SurfaceLost/EXIT (the same statuses as a
  direct present) and the swapchain is recreated. `AcquireNextImage` also flushes still-waiting
  presents (`Mvfg::FlushPresentPacer()`) before acquiring, so the pacer's real hold never makes
  the next title frame wait for a displayed image. When no batch is pending (blank, passthrough,
  token 0) the real present is still flushed immediately through the pacer.
- **Recreate.** Motion ring images (render/vector size change) and colour images (presentation
  size/format change) are destroyed only after `vkQueueWaitIdle` (graphics queue, under
  `queue_mutex`) while holding the MVFG mutex; history and pending batches are reset on every
  context change. `Mvfg::OnSwapchainDestroy` (called from `Swapchain::Destroy` after its queue
  wait-idle) destroys all per-swapchain resources — the per-image signal semaphores, target
  image views, the UI draw pipeline/layout/descriptor/sampler, per-slot fences/acquire semaphores
  and the present command pool — and resets history/pending batches/pacer cadence.
  `Swapchain::Create` calls `Mvfg::OnSwapchainCreate` with the presentation format/HDR class and
  creates the timeline semaphore (destroyed in `Swapchain::Destroy`).
- **Cut/reset handling.** PSSR2 reset byte/extra reset, first frame, motion/colour size or
  presentation format change, swapchain recreate, blank frame, and a real-frame gap greater than
  `KYTY_MVFG_MAX_HITCH_MS` all force `F_SHOW_B` (generated frames are copies of B) and reset
  history.
- **Mutual exclusion.** `Mvfg::Requested()` is false when `KYTY_DLSSG=1`; the AMD FSR FG path has
  priority when selected (`KYTY_FRAME_GENERATOR=fsr` + `KYTY_FRAMEGEN_DIR`). MVFG only drives the
  plain Kyty swapchain; the FSR/DLSS-G proxy swapchain paths are unchanged.

## 4. Files changed / added (source clone)

| File | Change |
|---|---|
| `src/graphics/host_gpu/renderer/mvfg.h` | API: `CaptureMotion`, `CommitPresentation`, `PresentGenerated`, `NoteRealFramePresented`, `Presented`, `PresentedStats`/`PresentGapStats`, `TakePresentError`, `DrainPresentPacer`, `OnSwapchainCreate`, `OnSwapchainDestroy`, `Reset`, `Image`/`MotionFrame`/`PresentationFrame`/`PresentTarget` (now with `real_image_index`, `real_wait_semaphore`, `real_present`), `KYTY_MVFG_PACE`/`KYTY_MVFG_PACE_MAX_HOLD_MS` switches documented |
| `src/graphics/host_gpu/renderer/mvfg.cpp` | Two-phase capture/generation, presentation-colour container + PASS 8, output ring + batch queue, pre-present with acquire timeout/clear barrier/UI composite, GPU-safe recreate; **honest measured present stats** (real/generated/total rates only from successful `vkQueuePresentKHR`, plus present-submit gap/jitter windows: shown, real interval, generated interval, gen→real, real→gen, `<12 ms`/`>25 ms` counts, pauses); **even present pacer** (`KYTY_MVFG_PACE`, default auto/on): worker thread presents generated + real frames at even steps from a smoothed title cadence, holds the real frame at most `min(step*count, 33 ms)`, half-step minimum gap from the last shown, flushes what waits at the next title present, finite timed waits, late errors via `TakePresentError`, drain in `Destroy`; `KYTY_MVFG_PACE=0` keeps the direct synchronous present path |
| `src/graphics/host_gpu/shaders/mvfg_passes.comp` | PASS 7 captures depth/motion into the ring slot; PASS 8 converts the final presented picture into the presentation-colour container |
| `CMakeLists.txt` | Compiles/embeds `mvfg_passes.comp` for `PASS=0..8` |
| `src/graphics/host_gpu/renderer/renderPssr.cpp` | `dispatch_frame_gen` calls `Mvfg::CaptureMotion` for PSSR2 slots 2/3 |
| `src/graphics/presentation/presenter.h` | `PrepareFrame` gains `main_bus` flag |
| `src/graphics/presentation/videoOut.cpp` | passes `cfg->bus == VIDEO_OUT_BUS_TYPE_MAIN` to `PrepareFrame` |
| `src/graphics/presentation/performanceOverlay.cpp` | honest header `25 fps 40.0 ms \| MVFG gen 25 fps \| total 50 fps`; detailed `Frames` rows `MVFG real`, `MVFG generated`, `MVFG total`, present-gap/jitter rows (`real intervals`, `generated intervals`, `shown gaps`, `gen -> real`, `real -> gen`, `short / long`), `presented` totals and `pacing` state from `Mvfg::PresentedStats()` |
| `src/graphics/presentation/window/swapchain.cpp` | `Presenter::Frame::mvfg_token`; `PrepareFrame` calls `Mvfg::CommitPresentation`; swapchain image count bump when MVFG active (`Mode()-1`, plus 2 when the pacer is on); UI texture composition for MVFG; timeline semaphore signal in `Submit`; `Present` hands the real present to `Mvfg::PresentGenerated` (`real_image_index`/`real_wait_semaphore`/`real_present`) and no longer calls `vkQueuePresentKHR`/`NoteRealFramePresented` itself in the MVFG branch; `AcquireNextImage` checks `Mvfg::TakePresentError()` and calls `Mvfg::FlushPresentPacer()`; `Destroy` calls `Mvfg::DrainPresentPacer()` before wait-idle; `Create`/`Destroy` call `Mvfg::OnSwapchainCreate`/`OnSwapchainDestroy` |
| `src/graphics/host_gpu/renderer/frameGen.cpp` | unchanged FSR FG path (only the earlier MVFG selector guard remains) |
| `src/loader/gamePatch.cpp` | pace-cap trigger widened to MVFG switches (unchanged from prior work) |
| `NOTICE-MVFG.md` | attribution for the MVFG algorithm (unchanged) |
| `docs/MVFG-IMPL.md` | this file |

## 5. Environment switches

| Switch | Values | Default | Meaning |
|---|---|---|---|
| `KYTY_FRAME_GENERATOR` | `mvfg`, `fsr`, `off` (aliases `1`, `2`, `none`, `0`) | `mvfg` unless `KYTY_FRAMEGEN_DIR` is set (then the shipped FSR FG path) | which frame generator runs; `fsr` without `KYTY_FRAMEGEN_DIR` falls back to MVFG; `KYTY_DLSSG=1` disables MVFG |
| `KYTY_MVFG_MODE` | `2`, `3`, `4` | `2` | generated frames per title frame (2x–4x) |
| `KYTY_MVFG_OFF` | comma list: `nogap,noedge,noshade,nocore,noboth,mvflip,nofringe` | empty | rules turned off for A/B comparison (shader flag bits, as LumeGX's `LARP_MVFG_OFF`) |
| `KYTY_MVFG_LOG` | `1` | off | per-second stats: real/generated/presented/resets/dropped, measured shown/real/gen FPS, and present-gap/jitter stats (shown, real, gen, gen→real, real→gen, `<12 ms`/`>25 ms` counts, pauses), paced/unpaced |
| `KYTY_MVFG_MAX_HITCH_MS` | ms | `150` | a real-frame gap above this counts as a camera cut/reset (generated frame = B, no warp) |
| `KYTY_MVFG_PACE` | on/default/`auto`/`1`; off: `0`, `off`, `false`, `no`, `none` | on (auto) | even present pacer: generated and real presents issued from a worker thread at even steps, never blocking the title's present thread; off restores direct synchronous presents in the same order as before |
| `KYTY_MVFG_PACE_MAX_HOLD_MS` | ms (1–200) | `33` | upper bound on how long the real frame's present is held after the generated frames are ready (2x/25 fps naturally holds ~20 ms = half a title frame; the bound only caps slow-frame/paused cases) |

Launcher scripts currently set `KYTY_FRAME_GENERATOR=fsr`; switch them to `mvfg` (or unset with no
`KYTY_FRAMEGEN_DIR`) only after the runtime validation below passes.

## 6. Expected `MVFG:` logs

- `MVFG: on, mode 2 (...)` / `MVFG: off (...)` at selector evaluation.
- `MVFG: present pacer on (even spacing ...)` / `MVFG: present pacer off (KYTY_MVFG_PACE)` once.
- `MVFG: infrastructure ready (...)`, `MVFG: motion capture ... ring`, `MVFG: presentation colour
  ... container ... (swapchain ..., display-encoded|linear HDR)`, `MVFG: swapchain created ...`.
- `MVFG: first title frame committed: token ... output(s) ... history reset/warp` (persistent,
  once).
- `MVFG: first generated frame scheduled|presented BEFORE real frame (swapchain image ..., size,
  token)` (persistent flag, once; `scheduled` when the pacer owns the present).
- With `KYTY_MVFG_LOG=1`, every second:
  `MVFG: WxH render -> WxH out, mode 2x: N real N generated N presented N resets N dropped |
  shown S fps (real R + gen G) paced | gaps ms: shown M (dev D, min-max, <12ms A, >25ms B), real
  Rm (dev Rd), gen Gm (dev Gd), gen->real GR, real->gen RG, pauses P`.
  `shown` is the measured presentation rate; `gaps ms` are measured between successful
  `vkQueuePresentKHR` calls in the last completed window (pauses >250 ms excluded and counted).
- `MVFG: swapchain released: per-swapchain semaphores/views/UI pipeline destroyed, history and
  pending frames reset`.
- `MVFG: warning: CommitPresentation without motion capture resources` appears at most once per
  process.
- `MVFG: warning: present pacer still busy after 2 s; waiting for it` only if a destroy drain
  takes unusually long (still waits before freeing).

## 7. Memory

Per render texel: `dil` (8 B) + keys (4 B) + 7 pyramid levels (~8 B/texel level 0) + 4 ring
slots x (depth 4 B + motion 4 B); colour side: 2 history pictures + 6 outputs in the presentation
container (1 B/texel SDR UNORM 8-bit, 4 B/texel HDR10 or RGBA16F). Roughly 90 MB at 1080p render
and ~180–220 MB at 1440p; the 4-frame ring and 6-output ring trade memory for safe in-flight
overlap. The pacer adds no GPU memory (it only defers `vkQueuePresentKHR` calls); when it is on
`Swapchain::Create` adds two swapchain images (about 16 MB at 1080p SDR / 64 MB at 4K SDR, clamp
to `maxImageCount`).

## 8. Risks / known limitations

1. **Pacing is a CPU present scheduler, not a display/vblank scheduler.** The GPU work
   (acquire, blit, UI, submit) stays on the title's present thread; the pacer only spaces the
   `vkQueuePresentKHR` calls evenly (first generated picture as soon as ready, others and the
   real frame at `production_interval/(count+1)` steps from it, real hold at most 33 ms by
   default). Cadence is measured at `CommitPresentation`, never from paced presents, so the hold
   cannot feed back into a lower real frame rate; the extra two swapchain images and the 4 ms
   paced generated acquire keep the next title frame from waiting for a held image. On a
   fixed 60 Hz FIFO display a true 50 fps presentation still quantises to 60 Hz vblanks
   (16.7 ms steps with periodic 33.3 ms gaps — unavoidable without VRR/120 Hz); the pacer removes
   the back-to-back cluster and the present-wait stall on the title thread, and the measured
   `gen -> real` / `real -> gen` / `shown gaps` stats now show exactly what reaches the
   presentation engine. If the pacer misbehaves, `KYTY_MVFG_PACE=0` is the exact previous direct
   present path.
2. **No exact UI mask input:** the game HUD is part of the final VideoOut picture (so it is in
   the colour history and generated frames), and the Kyty VideoOut overlay + SystemOverlay are
   composited over every generated frame; MVFG still relies on the resolve heuristics for
   in-picture UI under camera motion (`KYTY_MVFG_OFF` for A/B).
3. **MV direction/sign is assumed** (vectors point B→A after the title's scale, Y up like the
   PSSR2 convention). If edges streak, try `KYTY_MVFG_OFF=mvflip` or the `KYTY_FRAMEGEN_MOTION_*`
   factors before changing code.
4. **HDR10 path:** the PQ code values are preserved through the display path; the shader's
   heuristics operate in 0..255 display units, so 10-bit PQ thresholds are approximate. Only
   linear-float presentation sets `F_HDR`.
5. **Motion scale zero** becomes 1 (LumeGX behavior).
6. **Acquire timeout:** under extreme swapchain pressure a generated acquire can time out and
   that frame's extras are dropped (counted in `dropped`) rather than blocking the presenter.
7. **Base route (no PSSR2):** MVFG stays inactive there (no motion/depth exposure); the normal
   linear/DLSS/FSR upscaler path is unchanged.
8. **Real-frame latency:** with the pacer on the real frame's present is held by about half a
   title frame (the even-spacing cost, as in AMD FSR FG / LumeGX `LARP_FG_PACE_MADE`); the hold
   is bounded and never touches the GPU submission path. `KYTY_MVFG_PACE=0` removes the hold.

## 9. Runtime validation plan

1. **Boot, MVFG selected** (`KYTY_FRAME_GENERATOR=mvfg`): expect `MVFG: on`, `present pacer on`,
   `infrastructure ready`, `motion capture ... ring`, `presentation colour ... container
   R8G8B8A8_UNORM (swapchain ..., display-encoded)`, `first title frame committed`, `first
   generated frame scheduled BEFORE real frame` once, and with `KYTY_MVFG_LOG=1` per-second
   real/generated/presented counts plus the `shown`/gap stats. Generated frames should be full
   colour/post/HUD, with Kyty overlay/menu/SystemOverlay visible on them.
2. **Ordering:** capture with an external tool or `KYTY_DEBUG_PACING=1`; the generated frame must
   sit between the previous real frame and the current real frame (not one interval late).
3. **Pacing:** with `KYTY_MVFG_LOG=1`, at 25 real fps / 2x expect `real` ≈25 fps (real intervals ≈40 ms),
   `gen` ≈25 fps (gen intervals ≈40 ms), `shown` ≈50 fps, `gen->real` and `real->gen` both near
   ~20 ms, no pauses (instead of `gen->real` near 0 ms and `real->gen` near 40 ms when unpaced with
   `KYTY_MVFG_PACE=0`). After the cadence feedback fix the real rate must not drop below the
   pre-pacer 24-26 fps (the first pacer build showed 19-22 real fps with 47-54 ms real intervals and
   24-27 ms steps: cadence was measured from paced presents and included the hold; it is now
   measured from `CommitPresentation` production timestamps and the swapchain has two extra
   images + a 4 ms generated acquire timeout while pacing). `short / long` shows the fraction of
   shown gaps `<12 ms` (clustered) and `>25 ms` (display holes). Check the overlay `Frames` table
   matches the log. Switching between `KYTY_MVFG_PACE=0` and default should visibly change the
   `gen -> real` / `real -> gen` rows.
4. **Generator selection:** `KYTY_FRAME_GENERATOR=fsr` + `KYTY_FRAMEGEN_DIR=<folder>` → AMD FSR
   FG, MVFG idle; `=fsr` without folder → MVFG; `=off` → no FG.
5. **Modes:** `KYTY_MVFG_MODE=3/4` → 2/3 extras before each real frame, swapchain image count
   6/7 with the pacer on (clamped); pacer steps are `production/3`, `production/4` with the real
   hold capped at 33 ms.
6. **Reset/cut:** pause >150 ms, menu, alt-tab, resize → history reset (`F_SHOW_B`), no stale
   warp; swapchain release log shows per-swapchain resources destroyed; no validation/device
   loss; pacer drains cleanly on resize/alt-tab (no hang, no use-after-free).
7. **Visual A/B:** fixed camera/replay at 1080p, 2x first: check HUD/text (subtitles), limbs,
   camera pans, disocclusion holes; compare against MVFG off/fsr.
8. **Pace cap:** with MVFG active the Pace v3 cap is lifted (default 5; `KYTY_GAMEPATCH_PACE_STEPS=2`
   pins it).
9. **Fallbacks:** `KYTY_FRAME_GENERATOR=off` / `KYTY_DLSSG=1` / FSR FG selected → MVFG does not
   touch the swapchain; existing paths behave as before. `KYTY_MVFG_PACE=0` → direct presents.

## 10. Honest on-screen FPS and the even present pacer

### 10.1 Overlay format (measured only, never invented)

When MVFG owns the plain swapchain, the Kyty performance overlay header appends the measured
rates to the existing real FPS/frame-time line:

- compact: `25 fps 40.0 ms | MVFG gen 25 fps | total 50 fps` (unmeasured: `| MVFG gen -- fps |
  total -- fps`)
- detailed `Frames` table:
  - `MVFG real` — measured real presents/s and mean real interval (`25 fps (40.0 ms)`)
  - `MVFG generated` — measured generated-only presents/s (`25 fps (40.0 ms)`; `0 fps` when
    passthrough)
  - `MVFG total` — measured real+generated presents/s (`50 fps (20.0 ms)`)
  - `real intervals` / `generated intervals` — mean, mean absolute deviation (jitter), min-max
    of gaps between successive same-kind successful presents
  - `shown gaps` — mean/jitter/min-max of gaps between any two successive successful presents
  - `gen -> real` / `real -> gen` — measured gap from a generated present to the following real
    present and vice versa (clustering shows up here: unpaced ~0 ms / ~40 ms, paced ~20 ms / ~20 ms
    at 25 real fps)
  - `short / long` — share of shown gaps `<12 ms` (clustered) and `>25 ms` (display holes)
  - `presented` — cumulative successful real/generated presents; `pacing` — `even pacer on` /
    `direct (unpaced)`

`Mvfg::PresentedStats()` reports rates and gaps over the last completed window of at least one
second, updated **only** when `vkQueuePresentKHR` returned `eSuccess`/`eSuboptimalKHR`:

- real presents: `RecordRealPresented()`, called right after the successful real
  `vkQueuePresentKHR` inside `Mvfg` (direct path or pacer worker); `NoteRealFramePresented()`
  remains for callers that present the real frame themselves;
- generated presents: called after each successful generated `vkQueuePresentKHR` (direct path or
  pacer worker);
- `total_fps = real_fps + generated_fps` (the measured presented total); no value is derived from
  `KYTY_MVFG_MODE` or the real rate. `measured` stays false until the first window closes
  (`--`). If no generated frame is being presented, `generated_fps` is 0 and the labels still
  show real and total honestly (never a fake `MVFG 50 fps`).
- With MVFG off/FSR FG/DLSS-G, `active`/`measured` are false and the existing overlay text is
  unchanged.

### 10.2 Even present pacer (LumeGX `fgpace` / AMD FSR FG proxy comparison)

Reference behaviour inspected: LumeGX `crates/larp-gpu/src/fgpace.rs` and
`presentqueue.rs`, its environment docs (`LARP_FG_PACE_MADE` on by default: the generated pictures
after the first are timed from when the card made the first one, the first keeps half a step from
the previous picture, and on the title's own queue at most just under one step is waited for;
`LARP_FG_PRESENT_QUEUE` is an opt-in dedicated present queue, off by default because of
device-removal reports; `LARP_SWAP_BUFFERS` = pictures+1 clamped 2..4; the 5 s "pictures shown"
log reports shortest/median/95th/longest gap, `<8 ms` and `>25 ms` counts, generated let go and
real shown late), and the AMD FFX replacement swapchain in `FrameInterpolationSwapchainVK.cpp`
(two presenter threads; `PacingData::FrameType` order `Interpolated_1` then `Real`; a pacer
waits `previousPresentQpc + presentQpcDelta` where the delta is `average/2 - variance*factor -
safety`, computed from title present intervals, and `presentInterpolated` returns immediately
while presents happen asynchronously). The FSR path in Kyty keeps its own FFX three-queue proxy
and is untouched.

Kyty's MVFG before this change presented every generated frame and then the real frame back to
back inside `Swapchain::Present` on the VideoOut thread. On a 60 Hz FIFO display with a ~25 fps
title that put two `vkQueuePresentKHR` calls in the same instant (measured `gen->real` ≈ 0 ms,
`real->gen` ≈ 20–40 ms depending on title jitter) and, if a present had to wait for the
display/queue, blocked the title's present thread (the same failure LumeGX documents for presents
on the title's own queue and that its `LARP_FG_PRESENT_QUEUE`/pacer avoid).

Implemented pacer (`mvfg.cpp`, default on, `KYTY_MVFG_PACE=0` disables):

- **Where the work stays:** image acquire, blit, UI overlay composition and `vkQueueSubmit`
  remain on the calling present thread, so GPU submission order, the single-buffered UI texture
  and per-slot fences are unchanged; only the `vkQueuePresentKHR` calls (generated and real) are
  handed to a dedicated portable worker thread (asynchronous, like the FFX presenter thread), so
  a present that waits for the display refresh never blocks the title's present thread.
- **Cadence:** a `Cadence`-like average (`interval = min((interval + step)/2, step)`, paused
  above 250 ms, single >2x steps ignored until a second confirms the new pace, default 33.3 ms)
  follows the title/GPU frame **production**: `ObserveCadenceLocked()` is called from
  `Mvfg::CommitPresentation` (the final-picture commit on the render thread), not from the paced
  present calls. The pacer's real hold therefore cannot lengthen the measured interval and feed
  back into a lower real frame rate (the first pacer build observed cadence at present time and
  regressed 25 real fps to 19-22 because hold + image wait lengthened the observed interval from
  ~40 ms to ~50 ms → step ~25 ms → longer hold).
- **Even steps:** for a frame with `count` generated pictures, `step = production_interval /
  (count + 1)` (≈20 ms for 40 ms title frames at 2x); the first generated picture is queued
  immediately (or held to half a step from the last shown picture if it would come too close),
  the remaining generated pictures at `g0 + step*k` and the real frame at `g0 + step*count`. The
  real hold is bounded: `g0_delay + hold <= KYTY_MVFG_PACE_MAX_HOLD_MS` (default 33 ms; 25 fps 2x
  holds ~20 ms). This mirrors LumeGX's `LARP_FG_PACE_MADE` "steps from when the first picture is
  ready, keep half a step from the previous picture" and the FFX `Interpolated_1` then `Real`
  order spaced by `presentQpcDelta`.
- **Never unbounded, never blocking:** the worker uses timed condition-variable waits (no sleep
  loop); at the next title present anything still waiting is flushed before the new frame's
  presents (LumeGX: what still waits is sent before the present); `Swapchain::AcquireNextImage`
  also calls `Mvfg::FlushPresentPacer()` (non-blocking) before acquiring so a still-held real
  present is handed to the presentation engine before the next title frame's images; the queue
  cap (16) flushes rather than dropping an acquired swapchain image; stale batches are dropped
  before acquire; with the pacer on the generated acquire timeout is 4 ms (instead of 100 ms) so
  a missing generated image drops the extras rather than stalling the title present thread; a
  late present failure drops the rest and is reported via `TakePresentError()` to the next
  `AcquireNextImage` (recreate, like the FFX proxy returning the previous present's result).
- **Swapchain buffers:** `Swapchain::Create` adds `Mode()-1` images plus **2 more when the pacer
  is on** (LumeGX `LARP_SWAP_BUFFERS` reasoning: too few buffers make a generated present wait
  for the refresh and the title's next frame waits behind it; with the pacer the real image is
  held ~half a frame longer before display). At 2x that is `minImageCount + 1 + 1 + 2` images
  (clamped to `maxImageCount`).
- **Lifecycle:** `Swapchain::Destroy` drains the pacer (flush + wait for the in-flight present,
  2 s warning then still waits) before `vkQueueWaitIdle` and before destroying swapchain
  images/semaphores; `OnSwapchainDestroy` resets cadence and pending batches.
- **Measured verification:** `KYTY_MVFG_LOG=1` per-second line and the overlay gap rows above
  report the actual present submission gaps for both modes; comparing `KYTY_MVFG_PACE=0` and
  default shows whether generated presents are clustered or evenly spaced.

Why FIFO cannot show a perfectly flat 50 fps on a 60 Hz display: 50 presents/s on 60 vblanks/s
necessarily leaves some vblanks empty (about one 33.3 ms gap per five shown intervals at 25 fps
real); the pacer removes the CPU-side cluster and title-thread stalls, keeps content order
(real A → generated(A,B) → real B), and makes the timing measurable. VRR or a 100/120 Hz display
removes the quantisation itself.
