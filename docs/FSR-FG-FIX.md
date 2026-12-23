# FSR Frame Generation slow-motion fix (1920x1080 + crowd, RDNA1 / RX 5700 XT)

Status: source-only change in `src/KytyPS5-UFC6-v135` (not built, not launched, not committed,
release `kyty_emulator.exe` unchanged). Default behaviour is preserved: every new code path is
opt-in through `KYTY_FRAMEGEN_DIR` (FSR FG already opt-in) or an explicit env override.

## Reference / baseline

- Our source clone: `C:/Users/Fernando Vasconcelos/Desktop/ufc6rel/src/KytyPS5-UFC6-v135`
  HEAD `920159fcf3ad4c987c8c5da70b2c2af5c6e0940d` (clean before this change; `git status` now has
  only the 4 modified files below).
- zm-perf reference clone: `C:/Users/Fernando Vasconcelos/AppData/Local/Temp/zm-perf-ref`
  HEAD `00209d7c037222fe2e9afa809a4d4d8d651aa446`.
  Native AMD FSR FG commits used as reference:
  - `c8fd5d0fbc50e232cb5de54c32377489f6694c82` - native FSR FG integration and swapchain.
  - `c1f8190825a9c31a2a102a1d69200dea5d0ef522` - dedicated Vulkan queues for the FG swapchain + F2 stats.
  - `e135f006c0d56762b07eef4852fb3cc1f2feecd8` - CommandRecorder race / V2 prepare / barriers (our
    tree has no `CommandRecorder` worker; our equivalent is `DrainGpuThreadCommands()` in
    `renderPssr.cpp`, already present).
  - `2119957a3fdcaadba7a4ab22c1d9c240a586db89` - async compute workloads + real frame timing.
  - `4879d7592d20305418728e442da6a0b8b0902add` - Reflex/NV low latency (not ported; NVIDIA-only,
    irrelevant to the RDNA1 slow-motion cause).
- Runtime evidence: `C:/Users/Fernando Vasconcelos/Desktop/UFC6-Kyty-v1.3.4-AMD/_Logs/jogar_20261223_231750.log`
  (user's 2026-12-23 run at `-Quality 1.0`, Pro mode, FSR FG active).

## Why the game is in slow motion with FG active (exact cause)

The log answers the alternatives directly:

1. **FG itself works**: in fights `FG: stats: real 22, generated 22, presented 44, resets 0 (active)`
   (log lines 2562, 2684, 2817, ...), `resets 0`, `generated == real`, `presented == 2x`. Menus at
   ~99 real fps are active with `game-time<=100%` (lines 913, 999, 1085). So this is not a frame-ID
   mismatch, a present wait, PSSR2 gating, or the FG swapchain failing.
2. **The simulation is capped by Pace v3, not by presentation**: the run applied
   `Successfully applied cheat: Real-time game speed v3 (UFC sim timer: real frame time, max 2x per step)`
   (line 247). `gamePatch.cpp` (KnownPace/portheon-patch.json) advances the guest sim clock by the
   real frame time clamped to **2 fixed 1/60 steps = 33.3 ms per rendered frame**:
   `lea rdx,[rcx+rcx]` (`48 8D 14 09`), `cmp rax,rdx`, `cmovg rax,rdx` in the Pace code cave.
3. **Real frame time is 43-45 ms at 1080p/crowd on RX 5700 XT**: fight drain-stats show
   `frames=226 (22.6/s)`, `p50=43ms`, `gpu-busy 38.5-40 ms/frame`, `gpu-gap 4-6 ms`, and
   `game-time<=76%` (lines 2684, 2817, 3062, 3241; line 2469 `game-time<=64%` during the heavy
   arena load). 33.3 ms of sim per 43 ms real frame = **~77% simulation speed**: the visible slow
   motion. FG still presents the interpolated in-between frames at 44 fps, so the picture looks
   smooth but runs at ~0.77x speed.
4. **FG overhead is not the primary cause**: during intervals where FG is passthrough (no PSSR2
   request: loading/cutscene/arena intro, lines 1408-2328), the same 1080p/crowd rendering is
   already 18-28 real fps (line 1714 `22.5/s`, `game-time<=64%`), and the steady fight with FG is
   `gpu-busy 38.5 ms/frame` before counting FSR's work on `gameQueue`. At 1.0 render scale +
   crowd, the game alone is below the 30 fps Pace threshold; FSR FG runs synchronously on
   `gameQueue` (`allowAsyncWorkloads=false`, `asyncComputeQueue=null`) and adds its cost on top,
   making it worse, but async alone cannot bring 38.5 ms under 33.3 ms.
5. **Render scale / Pro mode**: the run applies `Render scale constant 1.0 (native 1080p)` +
   `Dynamic resolution off` (lines 244-248); `FSR request: render 1920x1080 ... -> output 1920x1080`
   (line 566), `FG: context 3.1.6 1920x1080 (max render 1920x1080)` (line 570). PSSR2 is 1:1
   (DLAA-like), so FSR upscaling is the fallback/FFX path and FSR FG interpolates full 1080p - the
   most expensive FG case on RDNA1.
6. **PSSR2 request gating**: `dispatch_frame_gen` in `renderPssr.cpp` only prepares FG for PSSR2
   requests with slots 2/3 (motion/depth) and the "plain" flag set. In fights all 1800/1800
   requests are upscaled (lines 910, 1062), so FG is active; during loading/cutscenes the game
   sends no PSSR2 request, so FG cleanly falls back to passthrough (expected, not slow motion).
7. **Flip rate / present-when-ready**: `VideoOut: flip rate 0 -> 1 (every 2 vblank)` (line 1562)
   during the fight, with 120 Hz vblank (`vblanks=1200` / 10 s) = 60 Hz flip cap; the game does not
   hit that cap (22 real fps is GPU-bound), and `KYTY_PRESENT_WHEN_READY=1` is the title default.
8. **Frame delta fed to FSR**: our `FrameGen::Prepare` computes `frame_ms` from the wall clock
   between prepares, clamped 1-100 ms (43 ms at 22 fps), matching zm-perf `2119957a`'s real frame
   delta; it is not the 33.3 ms pace cap.
9. **Shader replacements**: the log reports `replacements=shaders(45/45)` and all run; Pro mode
   uses different shader hashes for some passes, but that affects visuals/hits, not the frame-time
   cap that causes slow motion.

**Conclusion**: slow motion is `max 2 fixed steps/frame` (33.3 ms) in the guest Pace v3 patch while
the real frame takes 43-45 ms. Presentation is 2x and correct. The fix must (a) lift the guest sim
cap when FG is requested so the simulation tracks real time below 30 fps, and (b) move FSR's
optical-flow/interpolation work to a dedicated async compute queue so the real frame time is not
extended further by synchronous FG work on `gameQueue`.

## Changes made (source clone, 4 files)

| File | Change |
| --- | --- |
| `src/graphics/host_gpu/renderer/frameGen.h` | `QueueHandles` gains optional `async_queue` / `async_family`; documents `KYTY_FRAMEGEN_ASYNC`, `KYTY_GAMEPATCH_PACE_STEPS`. |
| `src/graphics/host_gpu/renderer/frameGen.cpp` | Stores async queue; enables `FFX_FRAMEGENERATION_ENABLE_ASYNC_WORKLOAD_SUPPORT` at context create and `cfg.allowAsyncWorkloads = g_async_supported`; passes `desc.asyncComputeQueue = {async_queue, async_family, nullptr}`; logs async on/off. `KYTY_FRAMEGEN_ASYNC=0` keeps the previous synchronous path byte-for-byte. |
| `src/graphics/presentation/window/vulkanWindow.cpp` | `FrameGenQueuePlan` allocates an optional 4th queue for FSR FG (prefers a free queue of the game's family - no cross-family ownership transfers - else a compute-only family). Logs it in `FG: queues ... async=...`. Skipped entirely when `KYTY_FRAMEGEN_ASYNC=0`. |
| `src/loader/gamePatch.cpp` | New `ApplyFrameGenPaceCap()` called from `ApplyBuiltIn()` after `InstallGameSpeed`. For UFC 6 (`PPSA23566`) only, when `KYTY_FRAMEGEN_DIR` is set (or `KYTY_GAMEPATCH_PACE_STEPS` is given), finds the Pace v3 cave code (`lea rdx,[rcx+rcx]` followed by `cmp rax,rdx` + `cmovg rax,rdx`; scans module memory + `g_applied_cave_pages`) and changes the single SIB byte of the cap: `0x09`=2 steps (default), `0x49`=3, `0x89`=5, `0xC9`=9. Default when FG is requested = **5 steps (83.3 ms)**, covering 12 fps and up; `KYTY_GAMEPATCH_PACE_STEPS=2` restores the old cap, `3` (50 ms) is a conservative option. Without FG the function returns immediately - shipped behaviour unchanged. |

### Why async compute still matters

`2119957a` showed that on FSR FG the optical-flow/interpolation passes can run on `asyncComputeQueue`
instead of synchronously on `gameQueue` inside `queuePresentKHR`. On this AMDVLK/RDNA1 setup our FG
swapchain already allocates `present=family 0[1]` and `acquire=family 0[2]` (`FG: queues ...`,
line 19); the new plan asks for one more free compute-capable queue (family 0[3] if supported,
otherwise a compute-only family). If the driver refuses or `KYTY_FRAMEGEN_ASYNC=0`, FG falls back
to the old synchronous `allowAsyncWorkloads=false` path. This is an opt-in improvement under
`KYTY_FRAMEGEN_DIR`; it does not change any non-FG default.

### Why FG cannot run on the base (non-Pro) route

Base mode (`KYTY_TRINITY_MODE=0`) never calls `Psml_mfsr2`: the game only issues PSSR2 requests
when `sceKernelIsTrinityMode()` says PS5 Pro (`libs/agc.cpp`, `KYTY_TRINITY_MODE`). FSR FG's
`ffxDispatchDescFrameGenerationPrepare` needs, every frame, the post-upscale colour, depth
(with layout), motion vectors, jitter, render size, camera near/far and exposure. In our tree the
only place those are known is `RenderExecutor::ProcessPssr` (`renderPssr.cpp`), which is reached
only from `CommandProcessor::ProcessPssr` -> guest `R_PSSR` packets. On the base route the game
renders natively and its depth/motion targets are never exposed to the emulator; synthesising
motion vectors from colour or passing zero/dummy vectors would either inject wrong motion
(artifacts/warping) or double GPU cost at 1080p on RDNA1. So base-route FSR FG is **not
implemented**; it would require tracking the game's render passes/depth attachments in
`graphicsRun.cpp`/`renderContext` (not a minimal fix). FG remains coupled to the Pro/PSSR2 route,
and with the pace cap lift that route is now usable without slow motion.

## Exact diff and hashes

Modified files (blob SHA-1, before -> after):

- `src/graphics/host_gpu/renderer/frameGen.cpp`: `2887d3ca71abb5dd76281e8838a6f9766f368749` -> `50aa9596236925267c83df4080e6d761237f7d05`
- `src/graphics/host_gpu/renderer/frameGen.h`: `418c9e04c461f7422bbdae7f644465f13643d850` -> `1e2e6e4454df6721315fc4a86a7cb99049c943ee`
- `src/graphics/presentation/window/vulkanWindow.cpp`: `3697dacfb0f59b336fe9eb9bf84040211589be4c` -> `d18f67b4607f6df65134f240f6792ccf79c5a55e`
- `src/loader/gamePatch.cpp`: `098d611e3ad64ea8d527da647271f95a915d381d` -> `635b768c73c8568f654dc99a7680a1c6b953ff9b`

Full unified diff appended at the end of this file (`git diff` against `920159f`).

## Risk

- **Pace cap change (highest risk, opt-in)**: advancing 3-5 fixed 16.67 ms simulation steps in one
  rendered frame at 12-25 fps keeps game time real-time, but physics/animation/collision and
  camera smoothing were tuned for at most 2 steps; fast motion can show more visible stepping
  between real frames, and hitches above ~83 ms still slow the game. It is enabled only when
  `KYTY_FRAMEGEN_DIR` is set; `KYTY_GAMEPATCH_PACE_STEPS=2` restores the old cap, `3` limits the
  catch-up to 50 ms (fine for >=20 fps). Revert is one line (`ApplyFrameGenPaceCap` call) if the
  game misbehaves.
- **Async compute (medium)**: a 4th queue in family 0 (or a compute-only family) plus FFX async
  workloads; on RDNA1/amdvlk this can cause driver hangs/artifacts in the worst case (see
  `docs/ZM-PERF-AUDIT.md` §4.9). It only activates with FG; `KYTY_FRAMEGEN_ASYNC=0` (or removing
  the queue allocation) restores synchronous FG. The existing queue plan already requires 3
  distinct queues; if no free compute queue exists the old sync path is used automatically.
- **Frame-ID/reset**: we did not change the existing `g_frame_id`/`Prepare`/`Present` protocol.
  The log showed resets 0 in steady fights (occasional 1-2 at scene changes), so it is not the
  slow-motion cause. Keep an eye on `resets` if async is on; a reset burst with async would be a
  reason to fall back to `KYTY_FRAMEGEN_ASYNC=0`.
- **Base route**: unchanged (FG stays passthrough), as documented above.
- **No release binary**: `UFC6-Kyty-v1.3.4-AMD/kyty_emulator.exe` was not rebuilt or replaced.

## Runtime validation plan (when a build is allowed)

1. Build `kyty_emulator.exe` from the modified source clone (no build was run here).
2. Launch with FG + Pro at 1080p/crowd, e.g. `KYTY_TRINITY_MODE=1`, `KYTY_FRAMEGEN_DIR=fsr`,
   `KYTY_FRAMEGEN_LOG=1`, `-Quality 1.0` (same as the captured log).
3. Check startup log:
   - `FG: queues present=family 0[1] ... acquire=family 0[2] ... async=family 0[3] ...` or
     `async=none` (driver exposed no free compute queue).
   - `FG: async compute workloads on (queue family N)` (or `off` with `KYTY_FRAMEGEN_ASYNC=0`).
   - `FG: on, 1920x1080, present mode Fifo (async compute on)`.
   - `Built-in patch: UFC 6 pace cap 2 -> 5 steps (N sites) for frame generation` (must print
     2 sites for the portheon-patch code caves; 0 sites => cave pattern changed, slow motion will
     persist).
4. In a fight, drain-stats every 10 s:
   - `FG: stats: real ~22, generated ~22, presented ~44, resets 0 (active)` (generation still 2x).
   - `frame-times ... game-time<=...%` should now be ~100% (was 62-76%) at p50 ~43 ms; game speed
     should look normal, not slow motion.
   - `gpu-busy` should not regress versus baseline; with async the real frame time should stay at
     or improve from ~43 ms; check for new `VG`/`FG error`/hang log lines.
5. Visual/behavior checks: body/limb animation speed matches menus/real time, no jumps in hit
   reactions at 22 fps, FG artifacts comparable to before; watch `resets` stays ~0 in steady fights.
6. A/B isolation:
   - `KYTY_FRAMEGEN_ASYNC=0`: sync FG, pace cap still raised (expect same game speed, slightly
     higher real frame time).
   - `KYTY_GAMEPATCH_PACE_STEPS=3`: conservative cap (50 ms), full speed only down to 20 fps.
   - `KYTY_GAMEPATCH_PACE_STEPS=2`: original slow-motion reproduction (sanity A/B).
   - `KYTY_FRAMEGEN_DIR` unset: default path unchanged (no new queue, pace patch untouched).
7. Base route sanity (`KYTY_TRINITY_MODE=0`, FG env set): FG should log `passthrough` with
   `generated 0` (unchanged; no PSSR2 prepare), no crash from the new queue plan.

## Full unified diff (`git diff` in source clone against 920159f)
diff --git a/src/graphics/host_gpu/renderer/frameGen.cpp b/src/graphics/host_gpu/renderer/frameGen.cpp
index 2887d3c..50aa959 100644
--- a/src/graphics/host_gpu/renderer/frameGen.cpp
+++ b/src/graphics/host_gpu/renderer/frameGen.cpp
@@ -79,6 +79,11 @@ VkQueue                 g_present_queue        = VK_NULL_HANDLE;
 uint32_t                g_present_family       = 0;
 VkQueue                 g_acquire_queue        = VK_NULL_HANDLE;
 uint32_t                g_acquire_family       = 0;
+// Optional distinct compute queue for FFX async workloads (KYTY_FRAMEGEN_ASYNC, default on when
+// the device exposed a free compute-capable queue).
+VkQueue                 g_async_queue          = VK_NULL_HANDLE;
+uint32_t                g_async_family         = 0;
+bool                    g_async_supported      = false;
 
 // Serializes all access to g_swapchain_ctx and g_fg_ctx across render (ProcessPssr) and presenter
 // threads (super-resolution-interpolation.md:527). Recursive so frameGenerationCallback invoked
@@ -334,9 +339,11 @@ void ConfigureFgLocked(bool enable, uint64_t frame_id) {
 	cfg.frameGenerationCallback            = enable ? &FrameGenDispatchCallback : nullptr;
 	cfg.frameGenerationCallbackUserContext = nullptr;
 	cfg.frameGenerationEnabled             = enable;
-	// Synchronous interpolation on gameQueue avoids cross-frame HUD/backbuffer double-buffering
-	// races and is more resilient when PSSR frames do not present (frame-interpolation-swap-chain.md:61).
-	cfg.allowAsyncWorkloads                = false;
+	// With a dedicated compute queue, hand FSR's optical-flow/interpolation work to the async
+	// queue so it overlaps the game's graphics queue (zm-perf 2119957a); otherwise synchronous
+	// on gameQueue avoids cross-frame HUD/backbuffer double-buffering races
+	// (frame-interpolation-swap-chain.md:61).
+	cfg.allowAsyncWorkloads                = g_async_supported;
 	cfg.HUDLessColor                       = {};
 	cfg.flags                              = g_debug_flags;
 	cfg.onlyPresentGenerated               = false;
@@ -421,7 +428,8 @@ bool EnsureFgContextLocked(const PrepareFrame& frame) {
 	ffx::CreateContextDescFrameGeneration fg_desc {};
 	fg_desc.flags = (frame.reverse_depth ? FFX_FRAMEGENERATION_ENABLE_DEPTH_INVERTED : 0u) |
 	                (g_swapchain_hdr ? FFX_FRAMEGENERATION_ENABLE_HIGH_DYNAMIC_RANGE : 0u) |
-	                (g_log ? FFX_FRAMEGENERATION_ENABLE_DEBUG_CHECKING : 0u);
+	                (g_log ? FFX_FRAMEGENERATION_ENABLE_DEBUG_CHECKING : 0u) |
+	                (g_async_supported ? FFX_FRAMEGENERATION_ENABLE_ASYNC_WORKLOAD_SUPPORT : 0u);
 	fg_desc.displaySize      = {g_swapchain_width, g_swapchain_height};
 	fg_desc.maxRenderSize    = {need_render_w, need_render_h};
 	fg_desc.backBufferFormat = ffx_format;
@@ -482,6 +490,8 @@ void Unload() {
 	g_game_queue         = VK_NULL_HANDLE;
 	g_present_queue      = VK_NULL_HANDLE;
 	g_acquire_queue      = VK_NULL_HANDLE;
+	g_async_queue        = VK_NULL_HANDLE;
+	g_async_supported    = false;
 	g_active.store(false, std::memory_order_release);
 }
 
@@ -622,6 +632,21 @@ void Init(GraphicContext& graphics, PFN_vkGetDeviceProcAddr get_device_proc_addr
 	g_present_family     = queues.present_family;
 	g_acquire_queue      = static_cast<VkQueue>(queues.acquire_queue);
 	g_acquire_family     = queues.acquire_family;
+	g_async_queue        = static_cast<VkQueue>(queues.async_queue);
+	g_async_family       = queues.async_family;
+	const char* fg_async = KYTY_GETENV("KYTY_FRAMEGEN_ASYNC");
+	const bool  want_async = fg_async == nullptr || fg_async[0] == 0 || std::strcmp(fg_async, "0") != 0;
+	g_async_supported = want_async && g_async_queue != VK_NULL_HANDLE &&
+	                    g_async_family != static_cast<uint32_t>(-1) &&
+	                    g_async_queue != g_game_queue && g_async_queue != g_present_queue &&
+	                    g_async_queue != g_acquire_queue;
+	if (g_async_supported) {
+		std::printf("FG: async compute workloads on (queue family %u)\n", g_async_family);
+		std::fflush(stdout);
+	} else {
+		std::printf("FG: async compute workloads off (synchronous on gameQueue)\n");
+		std::fflush(stdout);
+	}
 
 	if (g_log) {
 		ffx::ConfigureDescGlobalDebug1 debug {};
@@ -689,8 +714,8 @@ bool CreateSwapchain(const vk::SwapchainCreateInfoKHR& create_info, bool hdr_act
 	desc.gameQueue.queue               = g_game_queue;
 	desc.gameQueue.familyIndex         = g_game_family;
 	desc.gameQueue.submitFunc          = &GameQueueSubmit;
-	desc.asyncComputeQueue.queue       = VK_NULL_HANDLE; // synchronous interpolation on gameQueue
-	desc.asyncComputeQueue.familyIndex = 0;
+	desc.asyncComputeQueue.queue       = g_async_supported ? g_async_queue : VK_NULL_HANDLE;
+	desc.asyncComputeQueue.familyIndex = g_async_supported ? g_async_family : 0;
 	desc.asyncComputeQueue.submitFunc  = nullptr;
 	desc.presentQueue.queue            = g_present_queue;
 	desc.presentQueue.familyIndex      = g_present_family;
@@ -775,8 +800,9 @@ bool CreateSwapchain(const vk::SwapchainCreateInfoKHR& create_info, bool hdr_act
 	g_pending_reset    = true;
 	g_stat_has_base    = false;
 
-	std::printf("FG: on, %ux%u, present mode %s\n", g_swapchain_width, g_swapchain_height,
-	            PresentModeName(create_info.presentMode));
+	std::printf("FG: on, %ux%u, present mode %s (async compute %s)\n", g_swapchain_width,
+	            g_swapchain_height, PresentModeName(create_info.presentMode),
+	            g_async_supported ? "on" : "off");
 	if (create_info.presentMode == vk::PresentModeKHR::eFifo && display_refresh_hz > 0.0f &&
 	    display_refresh_hz <= 65.0f) {
 		std::printf("WARNING: FG: present mode Fifo on a %.0f Hz display limits real frames to "
diff --git a/src/graphics/host_gpu/renderer/frameGen.h b/src/graphics/host_gpu/renderer/frameGen.h
index 418c9e0..1e2e6e4 100644
--- a/src/graphics/host_gpu/renderer/frameGen.h
+++ b/src/graphics/host_gpu/renderer/frameGen.h
@@ -27,6 +27,14 @@ struct GraphicContext;
 //                                messages.
 //   KYTY_FRAMEGEN_FOV=<radians>  Override vertical FOV in radians (default: KYTY_FSR_FOV or 1.0).
 //   KYTY_FRAMEGEN_DEBUG=<flags>  Optional FFX debug overlay: "tear", "reset", "pacing", "view".
+//   KYTY_FRAMEGEN_ASYNC=0        Force synchronous interpolation on gameQueue. By default, when a
+//                                distinct compute-capable queue was allocated (QueueHandles), FSR's
+//                                optical flow/interpolation run as async compute workloads
+//                                (FFX_FRAMEGENERATION_ENABLE_ASYNC_WORKLOAD_SUPPORT +
+//                                allowAsyncWorkloads) so they overlap the game's graphics queue.
+//   KYTY_GAMEPATCH_PACE_STEPS=2  UFC 6 Pace v3 catch-up cap (see gamePatch.cpp). Default 5 when
+//                                KYTY_FRAMEGEN_DIR is set (real-time simulation below 30 fps),
+//                                untouched (2) without frame generation.
 namespace Libs::Graphics::FrameGen {
 
 struct Image {
@@ -64,6 +72,11 @@ struct QueueHandles {
 	uint32_t  present_family = static_cast<uint32_t>(-1);
 	vk::Queue acquire_queue  = nullptr;
 	uint32_t  acquire_family = static_cast<uint32_t>(-1);
+	// Optional compute-capable queue, distinct from the game/present/acquire queues: enables FFX
+	// async compute workloads (a compute-only family when available, else a free queue of the
+	// game's family). VK_NULL_HANDLE keeps the synchronous gameQueue path.
+	vk::Queue async_queue    = nullptr;
+	uint32_t  async_family   = static_cast<uint32_t>(-1);
 };
 
 // KYTY_FRAMEGEN_DIR is set.
diff --git a/src/graphics/presentation/window/vulkanWindow.cpp b/src/graphics/presentation/window/vulkanWindow.cpp
index 3697dac..d18f67b 100644
--- a/src/graphics/presentation/window/vulkanWindow.cpp
+++ b/src/graphics/presentation/window/vulkanWindow.cpp
@@ -435,6 +435,8 @@ struct FrameGenQueuePlan {
 	uint32_t present_index  = 0;
 	uint32_t acquire_family = static_cast<uint32_t>(-1);
 	uint32_t acquire_index  = 0;
+	uint32_t async_family   = static_cast<uint32_t>(-1);
+	uint32_t async_index    = 0;
 	[[nodiscard]] bool Valid() const noexcept {
 		return present_family != static_cast<uint32_t>(-1) &&
 		       acquire_family != static_cast<uint32_t>(-1);
@@ -720,12 +722,47 @@ static vk::Device VulkanCreateDevice(GraphicContext& graphics, vk::SurfaceKHR su
 			fg_queues->acquire_family = chosen_acquire;
 		}
 
+		// 3) asyncComputeQueue (optional): a compute-capable queue distinct from the three above
+		// for FFX async workloads (optical flow + interpolation overlap the game's graphics queue).
+		// Prefer a free queue of the game's family (no cross-family ownership transfers for the
+		// game's images), else a compute-only family. Without one FG stays synchronous on gameQueue.
+		const char* fg_async_env = KYTY_GETENV("KYTY_FRAMEGEN_ASYNC");
+		const bool  want_async   = fg_async_env == nullptr || fg_async_env[0] == 0 ||
+		                           std::strcmp(fg_async_env, "0") != 0;
+		uint32_t chosen_async = static_cast<uint32_t>(-1);
+		if (want_async) {
+			if (has_free_queue(queue_family)) {
+				chosen_async = queue_family;
+			} else {
+				for (uint32_t f = 0; f < family_count; f++) {
+					const auto flags = families[f].queueFlags;
+					if (f != queue_family && has_free_queue(f) &&
+					    (flags & vk::QueueFlagBits::eCompute) && !(flags & vk::QueueFlagBits::eGraphics)) {
+						chosen_async = f;
+						break;
+					}
+				}
+			}
+		}
+		if (chosen_async != static_cast<uint32_t>(-1) &&
+		    alloc_queue(chosen_async, fg_queues->async_index)) {
+			fg_queues->async_family = chosen_async;
+		}
+
 		if (fg_queues->Valid()) {
-			std::printf("FG: queues present=family %u[%u] (%s) acquire=family %u[%u] (%s)\n",
+			std::string async_desc = "none";
+			if (fg_queues->async_family != static_cast<uint32_t>(-1)) {
+				async_desc = fmt::format("family {}[{}] ({})", fg_queues->async_family,
+				                         fg_queues->async_index,
+				                         vk::to_string(families[fg_queues->async_family].queueFlags));
+			}
+			std::printf("FG: queues present=family %u[%u] (%s) acquire=family %u[%u] (%s) "
+			            "async=%s\n",
 			            fg_queues->present_family, fg_queues->present_index,
 			            vk::to_string(families[fg_queues->present_family].queueFlags).c_str(),
 			            fg_queues->acquire_family, fg_queues->acquire_index,
-			            vk::to_string(families[fg_queues->acquire_family].queueFlags).c_str());
+			            vk::to_string(families[fg_queues->acquire_family].queueFlags).c_str(),
+			            async_desc.c_str());
 			std::fflush(stdout);
 		} else {
 			std::printf("FG: not loaded: GPU does not expose 3 distinct Vulkan queues "
@@ -2134,6 +2171,11 @@ void WindowContext::CreateVulkan() {
 			                            &fg_queues.present_queue);
 			graphic_ctx.device.getQueue(fg_queue_plan.acquire_family, fg_queue_plan.acquire_index,
 			                            &fg_queues.acquire_queue);
+			if (fg_queue_plan.async_family != static_cast<uint32_t>(-1)) {
+				fg_queues.async_family = fg_queue_plan.async_family;
+				graphic_ctx.device.getQueue(fg_queue_plan.async_family, fg_queue_plan.async_index,
+				                            &fg_queues.async_queue);
+			}
 			FrameGen::Init(graphic_ctx, VULKAN_HPP_DEFAULT_DISPATCHER.vkGetDeviceProcAddr, fg_queues);
 		} else {
 			FrameGen::Shutdown();
diff --git a/src/loader/gamePatch.cpp b/src/loader/gamePatch.cpp
index 098d611..635b768 100644
--- a/src/loader/gamePatch.cpp
+++ b/src/loader/gamePatch.cpp
@@ -1205,6 +1205,105 @@ std::string GameSpeedLine() {
 	return text;
 }
 
+// UFC 6 Pace v3 ("Real-time game speed v3", portheon-patch.json / KnownPace below) advances the
+// simulation by the real frame time capped at 2 fixed 1/60 steps (33.3 ms) a frame. With AMD FSR
+// frame generation active at 1920x1080 + crowd on RDNA1 the real rendered frame is 40-50 ms
+// (~22 real fps, 44 presented), so the simulation runs at 33.3/43 = ~76% speed: slow motion even
+// though frame generation presents 2x. Lift the cap only when frame generation is requested
+// (KYTY_FRAMEGEN_DIR is opt-in) or explicitly with KYTY_GAMEPATCH_PACE_STEPS=2|3|5|9; without
+// frame generation the patch is untouched (2 steps, the shipped behaviour).
+// The cap is one SIB byte in the Pace code cave: `lea rdx, [rcx+rcx*scale]` = 2, 3, 5 or 9 steps
+// (48 8D 14 09 / 49 / 89 / C9). Only sites also containing `cmp rax, rdx` and `cmovg rax, rdx`
+// right after are patched, which identifies both the cheat-file and KnownPace cave copies.
+static void ApplyFrameGenPaceCap(const Program* program) {
+	if (program == nullptr || program->base_vaddr == 0 || program->mapped_size < 64) {
+		return;
+	}
+	std::string title_id;
+	if (!SystemContentParamSfoGetString("TITLE_ID", &title_id) || title_id != "PPSA23566") {
+		return;
+	}
+	const char* fg         = KYTY_GETENV("KYTY_FRAMEGEN_DIR");
+	const char* steps_text = KYTY_GETENV("KYTY_GAMEPATCH_PACE_STEPS");
+	const bool  fg_on      = fg != nullptr && fg[0] != 0;
+	if (!fg_on && (steps_text == nullptr || steps_text[0] == 0)) {
+		return;
+	}
+	int steps = fg_on ? 5 : 2;
+	if (steps_text != nullptr && steps_text[0] != 0) {
+		steps = std::atoi(steps_text);
+	}
+	uint8_t sib = 0;
+	switch (steps) {
+		case 2: return; // shipped Pace v3 cap, nothing to change
+		case 3: sib = 0x49; break;
+		case 5: sib = 0x89; break;
+		case 9: sib = 0xc9; break;
+		default:
+			::printf("Built-in patch: KYTY_GAMEPATCH_PACE_STEPS=%d ignored (use 2, 3, 5 or 9)\n",
+			         steps);
+			return;
+	}
+	auto* const    base  = reinterpret_cast<uint8_t*>(program->base_vaddr);
+	uint32_t       patched = 0;
+	const uint8_t  lea2x[4] = {0x48, 0x8d, 0x14, 0x09}; // lea rdx, [rcx+rcx]
+	// The cheat-file Pace v3 code sits inside the module; KnownPace / external edits may have
+	// their cave in allocated runtime pages (g_applied_cave_pages), so scan both.
+	const auto scan = [&](uint64_t address, uint64_t size) {
+		if (address == 0 || size < 64) {
+			return;
+		}
+		auto* bytes = reinterpret_cast<uint8_t*>(address);
+		uint64_t at = 0;
+		while (at + 4 <= size) {
+			const void* found = std::memchr(bytes + at, 0x48, static_cast<size_t>(size - at));
+			if (found == nullptr) {
+				break;
+			}
+			at = static_cast<uint64_t>(static_cast<const uint8_t*>(found) - bytes);
+			if (at + 4 > size) {
+				break;
+			}
+			if (std::memcmp(bytes + at, lea2x, sizeof(lea2x)) != 0) {
+				at++;
+				continue;
+			}
+			const uint64_t end  = std::min<uint64_t>(size, at + 48);
+			bool           cmp  = false;
+			bool           cmov = false;
+			for (uint64_t k = at + 4; k + 3 <= end; k++) {
+				if (bytes[k] == 0x48 && bytes[k + 1] == 0x39 && bytes[k + 2] == 0xd0) {
+					cmp = true;
+				}
+				if (k + 4 <= end && bytes[k] == 0x48 && bytes[k + 1] == 0x0f &&
+				    bytes[k + 2] == 0x4f && bytes[k + 3] == 0xc2) {
+					cmov = true;
+				}
+			}
+			if (!cmp || !cmov) {
+				at++;
+				continue;
+			}
+			bytes[at + 3] = sib;
+			(void)Common::VirtualMemory::FlushInstructionCache(address + at, 4);
+			patched++;
+			at += 4;
+		}
+	};
+	scan(program->base_vaddr, program->mapped_size);
+	for (const auto page: g_applied_cave_pages) {
+		scan(page, kPageSize);
+	}
+	if (patched > 0) {
+		::printf("Built-in patch: UFC 6 pace cap 2 -> %d steps (%u site%s) for frame generation\n",
+		         steps, patched, patched == 1 ? "" : "s");
+	} else {
+		::printf("Built-in patch: UFC 6 pace cap not raised (Pace v3 cave not found; the simulation "
+		         "stays at <= 33.3 ms per frame, slow below 30 real fps)\n");
+	}
+	std::fflush(stdout);
+}
+
 // ASTRO BOT 01.007.000 picks its render size from five modes (0: 1920x1080, 1 and 2: 2432x1368,
 // 3: 3328x1872, 4: 3840x2160) by GPU time; two functions take the mode, one for levels and one
 // for the galaxy map. With KYTY_ASTRO_FIXED_RESOLUTION=1 the window size chosen for the game fixes
@@ -1212,6 +1311,7 @@ std::string GameSpeedLine() {
 // default: the same patch is a cheat file (_Patches/PPSA21564.json, chosen in the launcher).
 void ApplyBuiltIn(Program* main_program) {
 	InstallGameSpeed(main_program);
+	ApplyFrameGenPaceCap(main_program);
 	std::string title_id;
 	std::string version;
 	const char* enabled = KYTY_GETENV("KYTY_ASTRO_FIXED_RESOLUTION");
