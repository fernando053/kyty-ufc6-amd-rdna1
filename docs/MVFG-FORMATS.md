# MVFG and 2x frame generation: formats, presentation, and Kyty failure modes

Research note, 2026-12-24. Scope: compare the formats and presentation methods used by
public MVFG / 2x frame-generation implementations, then apply the results to Kyty's Vulkan
MVFG integration (`mvfg.cpp`, `swapchain.cpp`, `renderPssr.cpp`). Only `docs/MVFG-FORMATS.md`
is written by this research; no source file was changed, no game was run, and no commit was made.

Citations use `path:line` or `path:start-end`. "Observed" means read in the cited source;
"inferred" means drawn from code or logs but not verified on a GPU. Runtime evidence comes from
the existing run log `_Logs/jogar_20261224_012117.log` (SDR, 1920x1080, 2x, FIFO).

## Sources and revisions

| Source | Revision / path | What was inspected |
|---|---|---|
| LumeGX-RDNA1 | `gabztoo/LumeGX-RDNA1` @ `89317f5fde62886c668bd8527d8a46e462461242`, local clone `lumegx-ref` | `crates/larp-gpu/src/{mvfg.rs,mvfg.hlsl,dlssfg.rs,fsrfg.rs,xefg.rs,fgpace.rs,hudless.rs,planes.rs,host.rs,presentqueue.rs}`, `crates/larp-game/src/settings.rs`, `docs/environment-variables.md` |
| Larp-Navi | `kazin1898/Larp-Navi` @ `4cfc938ce857bb5db2147c8e09ee4d8342c215c4`, local clone `larp-navi-ref` | `crates/larp-gpu/src/{mvfg.rs,mvfg.hlsl,dlssfg.rs,host.rs}`, `docs/{frame-generation.md,environment-variables.md}` |
| ps5-fgng / ps5-mvfg | `Swordpdf/ps5-fgng` @ `d0417f5a06980b3cebbaa4f03237d4f064930f72`, local clone `ps5-mvfg-ref` | `gpu/ng_gpu.h`, `gpu/ng_gpu_words.c`, `core/{show.c,motion.c,fsr3.c,hdr.c,ui.c,pace.c,antilag.c}`, `shaders/motion/*`, `shaders/common/ng_*.glsl`, `shaders/fsr3/*`, `common/ng_pace.h` |
| lsfg-vk | `PancakeTAS/lsfg-vk` moved to `https://git.lsfg-vk.dev`; inspected archive `lsfg-vk-archive` @ `8b0da2661c6f3473a7fccc8ba643880050e71642` (2026-06-28) and current docs at `lsfg-vk.dev` | `lsfg-vk-layer/src/swapchain.cpp`, `lsfg-vk-layer/src/entrypoint.cpp`, `lsfg-vk-backend/include/lsfg-vk-backend/lsfgvk.hpp`, `docs/Configuration.md`, `docs/Journey.md`; v2 docs/blog via subagent |
| OptiScaler | `d2fd6af9882fe1207a6ebf215c3fc630a380b868`, local clone `fg-research/OptiScaler` | `OptiScaler/framegen/ffx/FSRFG_{Dx12,Vk}.cpp`, `xefg/XeFG_Dx12.cpp`, `dlssg/DLSSG_{Dx12,Vk}.cpp`, `IFGFeature.h`, `IFGFeature_Vk.h`, `overlap/FGOverlapPacer.h`, `flipmeter/FlipMeterSwapChain.h`, `hooks/FG_Hooks.h` |
| dlssg-to-fsr3 | `Nukem9/dlssg-to-fsr3` @ `0e253f63c3c66ee7582406bfa3dec698df7ab2c1` plus vendored FidelityFX-SDK | `source/maindll/{FFFrameInterpolator.cpp,FFInterpolator.cpp,FFFrameInterpolatorDX.cpp,FFFrameInterpolatorVK.cpp,FFInterfaceWrapper.cpp}`, SDK `docs/techniques/{frame-interpolation.md,frame-interpolation-swap-chain.md,super-resolution-interpolation.md}`, SDK `sdk/src/backends/vk/FrameInterpolationSwapchain/FrameInterpolationSwapchainVK.{cpp,h}` |
| Kyty source clone | `ufc6rel/src/KytyPS5-UFC6-v135` HEAD `90f0b73` plus uncommitted MVFG work (untracked `mvfg.cpp`, `mvfg.h`, `mvfg_passes.comp`) | `mvfg.cpp`, `mvfg.h`, `mvfg_passes.comp`, `renderPssr.cpp`, `swapchain.cpp`, `frameGen.cpp`, `dlssg.cpp`, `vulkanWindow.cpp`, `pssr.h`, `vulkanCommon.cpp`, `imageView.cpp`, `blitHelper.cpp`, `vma.cpp`, `gamePatch.cpp`, `CMakeLists.txt` |
| Kyty release repo | `UFC6-Kyty-v1.3.4-AMD` | `docs/MVFG-RESEARCH.md`, `docs/MVFG-IMPL.md`, `docs/NOTICE-MVFG.md`, `README.md`, `jogar.ps1`, `_Logs/jogar_20261224_012117.log` |

`larpcity/larp` and `gamingwithhomie/larp` could not be inspected: `git ls-remote` returned
HTTP 403/451 ("Repository unavailable due to DMCA takedown"), consistent with
`github/dmca` notice `2026/12/2026-12-15-take-two.md`. That is a verified access failure, not
an absence of code.

Launcher state at time of writing (working tree differs from HEAD): `jogar.ps1:197-200` sets
`KYTY_FRAME_GENERATOR='fsr'` when `fsr/` exists, and `jogar.ps1:206` sets
`KYTY_TRINITY_MODE='1'`. The current launcher therefore selects FSR FG rather than MVFG; the
inspected log was captured with `KYTY_FRAME_GENERATOR=mvfg` (`_Logs/...:44`). Without
`KYTY_TRINITY_MODE=1` there are no PSSR2 requests and therefore no MVFG (base route).

## 1. Conclusions first

1. **Kyty's MVFG path ran and presented in the recorded run.** The log shows MVFG active
   (`_Logs/jogar_20261224_012117.log:44`), FIFO (`:45`), `B10G11R11UfloatPack32` history/output
   (`:555`), first generated frame presented (`:561`), and per-second counts such as
   `106 real 106 generated 106 presented 0 resets` (`:692`) and
   `26 real 26 generated 26 presented 0 resets` (`:3140`).
2. **Do not misread that stat line as `presented 0`.** The format string is
   `... %llu presented %llu resets` (`mvfg.cpp:920-926`), so in `106 presented 0 resets`
   `presented = 106` and `resets = 0`. The `resets` counter is the fourth number, immediately
   before the word `resets`. If a line truly reads `... 0 presented ...`, only then is the
   third number zero.
3. **"First generated frame presented" repeating every second is a logging artifact.**
   The stats printer clears `stat_presented` every second (`mvfg.cpp:928`), and the
   first-frame message tests `stat_presented == 0` (`mvfg.cpp:1172-1175`), so it fires again
   every second (`_Logs/...:561,624,693`). It is not an extra first frame or a reset.
4. **The biggest presentation defects are not format support on this AMD system:** they are
   *which picture is generated from*, *in what order frames are presented*, *how pixels reach
   the swapchain*, and *overlay/HUD composition*. The SDR `vkCmdBlitImage` from
   `B10G11R11_UFLOAT_PACK32` to `B8G8R8A8_UNORM` is spec-valid: B10G11R11 has mandatory
   `BLIT_SRC` + `SAMPLED_IMAGE_FILTER_LINEAR` format features (Mandatory Format Support
   Table 19), B8G8R8A8_UNORM has mandatory `BLIT_DST`, and Kyty checks destination `BLIT_DST`
   (`swapchain.cpp:943-949`). The unsafe cases are colour-space/pixel-shape mismatches (HDR10
   PQ with no transfer, missing post/UI) and conditional storage-image support, not the
   float->UNORM blit itself.
5. **Ordering is reversed relative to every reference.** Kyty presents the real frame first and
   then `Mvfg::PresentExtras()` presents the generated frame(s) (`swapchain.cpp:1818-1824`,
   `mvfg.cpp:935-1180`). LumeGX, Larp-Navi, ps5-fgng, FidelityFX FrameInterpolationSwapChainVK
   and lsfg-vk all show generated frame(s) **before** the current/real frame
   (`fgpace.rs:203-206,265-330`; `show.c:20-23,1903-1915`; `FrameInterpolationSwapchainVK.h:116-121`
   and `.cpp:1089-1135`; `lsfg-vk-layer/src/swapchain.cpp:205-301`). With Kyty's 2x, the
   generated frame for interval `(A,B)` is shown between `B` and `C`, one frame late.
6. **Color source is inferred to be pre-post, not the presented picture.** Kyty feeds MVFG from
   PSSR2 slot 0 (`renderPssr.cpp:519-531`), the upscaler output slot (`pssr.h:16-18`; slot 1 is
   explicitly pre-post, and the prior research recommended the final presenter picture:
   `docs/MVFG-RESEARCH.md:307-309`). The real frame comes from the video-out buffer presented
   after the game's post/UI (`videoOut.cpp:1267-1300`, `swapchain.cpp:1834-1855`). This
   difference is inferred from the slot/presenter paths and needs visual confirmation;
   `PresentExtras()` blits the raw slot-0-derived output to the swapchain without post, UI or
   color transform (`mvfg.cpp:1093-1103`), so generated frames can be dark/missing effects and
   HUD even while `presented` increments.
7. **`F_HDR` classification differs from the references.** LumeGX and Larp-Navi set `F_HDR`
   only for `R16G16B16A16_FLOAT` linear scRGB (`mvfg.rs:458-460`, `mvfg.hlsl:32`;
   Larp-Navi `mvfg.rs:477-479`). Kyty sets `HdrColorFormat()` true for
   `B10G11R11_UFLOAT_PACK32`, `R16G16B16A16_SFLOAT`, `R32G32B32A32_SFLOAT` and
   `E5B9G9R9_UFLOAT_PACK32` (`mvfg.cpp:163-173`), and `renderPssr.cpp:541-543` sets
   `mvfg_frame.hdr` for `B10G11R11`, `R16G16B16A16` and `E5B9G9R9` but not `R32G32B32A32`.
   Verified UFC 6 output is `B10G11R11` (`_Logs/...:555`), so the PQ encode/decode path runs
   on SDR display-referred data, changing the units the heuristics were calibrated in.
8. **MVFG must not run beside DLSS-G/FSR FG proxy swapchains.** `Mvfg::Active()` is merely
   `Requested()`; `Swapchain::Present()` skips `PresentExtras()` when `m_fg_active` or
   `m_dlssg_active` (`swapchain.cpp:1823-1825`), but `Mvfg::Prepare()` still runs and the
   swapchain image count was still increased by `Mode()-1` (`swapchain.cpp:925-933`).
   `KYTY_DLSSG=1` with the default MVFG selector yields generated frames that are never
   presented and a non-standard image count that Streamline does not expect
   (`DLSSG_Vk.cpp:378-390`).
9. **No real UI mask/HUDless handling exists in Kyty MVFG.** Kyty relies on the shader's
   same-place/text heuristics and copies B's alpha (`mvfg_passes.comp` PASS 6; `mvfg.hlsl:489`
   in LumeGX as the model). The Kyty `VideoOut` overlay and system overlay are drawn only on
   the real swapchain frame, not on generated frames (`swapchain.cpp:1428-1463,1493-1534` vs
   `mvfg.cpp:1091-1103`), so overlays disappear/flicker on generated frames. FSR FG already
   has a premultiplied UI texture path (`frameGen.cpp:893-906`, `swapchain.cpp:1282-1320`);
   MVFG bypasses it.
10. **The existing implementation's safe parts should be kept:** copying guest color/depth/motion
    through sampled views in capture pass 7 (`mvfg.cpp:849-865`), using owned `R32_SFLOAT` depth
    history and `R16G16_SFLOAT` motion history, 7-level `R16G16B16A16_SFLOAT` pyramid, 3 output
    textures, 32-bit-packed keys, per-frame one-shot command buffer and fence in `PresentExtras`.
    These avoid the title's known host-backing/view format mismatch (`renderPssr.cpp:1104-1106`).

## 2. Implementation comparison

| Implementation | Generator | Color input / history / output | Depth / motion inputs | Internal formats (keys, pyramid, dilated) | HUD / alpha | Presentation method | Swapchain images, queue, pacing |
|---|---|---|---|---|---|---|---|
| LumeGX MVFG (D3D12, HLSL) | Motion-vector scatter + depth pyramid; 2x-4x (`MOST=3`) | Same format as presented picture; `write_format` strips sRGB; `read_format` maps D32/D24S8/D16/RG16/R32G32/RGBA16F; `F_HDR` only for `R16G16B16A16_FLOAT` | Depth and vectors copied via `CopyResource` into owned textures of the title's format; shader reads via SRVs with `read_format`; `render_motion_scale = scale * render/vectors` | Keys `render.w * render.h * 4` (one uint32/texel); dilated `R16G16B16A16_FLOAT` at render size; 7 levels (`LEVELS=6`, indices 0..6), shader declares `lvl[7]`; outputs in picture format | No exact UI mask in MVFG; heuristics only; HUDless used by DLSS-G/FSR paths, not MVFG; display planes blended premultiplied | Own D3D12 swapchain; `GetCurrentBackBufferIndex`; `CopyResource` into current backbuffer for generated pictures, planes drawn over; `Present(0, flags)`; optional separate present queue; pacer in `fgpace.rs` | Buffers = pictures+1 clamped 2..4 (`LARP_SWAP_BUFFERS`); `FLIP_DISCARD`; tearing allowed when supported; dedicated present queue opt-in (`LARP_FG_PRESENT_QUEUE`), off by default due to device-removal reports |
| Larp-Navi MVFG (D3D12, HLSL, by Yve) | Same family, extended; 2x-6x (`MOST=5`), `LEVELS=6`; adds interface reconstruction as pass 7 and a TIE pass as pass 8 | Same format as presented picture; `write_format`/`read_format` same surface set as LumeGX; `F_HDR` only `R16G16B16A16_FLOAT` | Same `CopyResource` of depth/vectors; `render_motion_scale`; copies sized `vectors_at_output` | Keys 2 u32 per texel (`uint2`), TIE pass; 8 bytes per cell field/dilated; outputs in picture format | HUDless input; PASS 7 `interface` restores UI from HUDless unmoved; no per-element masks | Own D3D12 swapchain; same put/present pattern; `Present(0, present_flags())`; pacing from `LARP_FG_PACE_MADE` | `pictures+1` buffers clamp 2..4; `FLIP_DISCARD`; tearing via `ALLOW_TEARING`; no separate present queue by default |
| ps5-fgng MOTION (GLSL 450 for PS5 Gnm) | Motion-vector scatter + 10-level field pyramid + guard/hole passes; 2x/3x only (`FRAMES=2`; host adds 2 only in 40-120 mode) | `NG_FMT_RGBA8` (0x80) or `NG_FMT_RGB10A2` (0x81, PQ HDR10); no RGBA16F; 8-bit uses A=mark, 10-bit path uses hardware 2_10_10_10 decode and `F_10BIT` thresholds | Snapshots pack motion half2 + depth float (8 B/texel), 3 slots; game depth/motion sampled through game descriptors (`snap.comp`, nearest); render→vector sampling handled in snap | Work buffers are raw u32/u64 arrays: keys/cells/field/dilated, 10-level field; no storage-image formats; field is 2 u32 per cell (motion half2 + depth/priority) | Most complete: exact UI masks RGBA8 (3840x2160, 1 bit per 4K pixel in `uint` buffer), alpha mark 0/85/170/255, UI_A=215, HUD check, UI motion, HDR rules; per-element boxes/votes | PS5 scanout: game's own flip packet shows first added frame in place; VRR pacer thread submits remaining flips via `sceVideoOutSubmitFlip` with gap = frame time / flips; game's own frame last | Game flip buffer ring (turn, queue limit); `added=2` only 40-120 mode; flip ordering added frames first then game frame; anti-lag CPU/GPU pacing |
| ps5-fgng FSR3 (GLSL port of FSR3.1) | FSR3 optical flow + frame interpolation in custom passes; same 2x/3x host limit | `RGBA8` or `RGB10A2` (hardware 10-bit descriptors; shader bit 7 selects 10-bit thresholds) | Depth + motion prepped at 1280x720 right after upscaler; motion in 4K pixels; 3 slots; luma R8, optical flow 60x34 | Luma pyramid R8, optical flow RG16F small grids, dilated field RGBA16F at 1280x720; ~36 MiB one frame, ~50 MiB two; fixed 3840x2160 output (`OW/OH`) | Uses same exact UI masks when enabled, otherwise alpha rule + HUD check/element boxes; UI motion pass on B's vectors | Same game flip loop as MOTION; added frames before real frame | Same PS5 display buffers; falls back to MOTION when shown size is not 4K |
| lsfg-vk archive (Vulkan implicit layer) | LSFG model, optical flow estimated internally from color only; multiplier 2..N | Exchange images: `R8G8B8A8_UNORM` SDR or `R16G16B16A16_SFLOAT` HDR (`hdr = format > 57`); app/backend exchange dma-buf images | No depth or motion inputs at all | LSFG shaders extracted from user `Lossless.dll`; internal mipmap/flow; no app-visible keys | Color only; no UI mask; interpolation smears/blends HUD | Layer hooks `CreateSwapchainKHR`/`QueuePresentKHR`; forces TRANSFER_SRC/DST, adds multiplier images, FIFO; on present blits app image into double-buffered backend source, generates, acquires extra swapchain images, blits generated, presents generated then original last | `minImageCount += multiplier` (v2: inserted+delayed, capped 8); forces FIFO; no real pacing in archive ("none" only) or v2 ("vsync" only); generated and present from present thread; backend synchronized via timeline semaphore fd |
| OptiScaler (D3D12/Vulkan proxy; FSR FG, DLSS-G, XeFG) | Provider-specific | FSR: swapchain format passed to FFX, `FfxFormat()` strips sRGB for storage and creates mutable sRGB/UNORM views; format groups compare swapchain vs HUDless (R10G10B10A2, R11G11B10, RGBA8, BGRA8, RGBA16F...); DLSS-G/XeFG: provider rules | FSR: Ffx resources; XeFG: depth any depth format (D32_FLOAT/D24_UNORM), MV R16G16F or similar; Streamline tags depth/MV | Provider-owned; OptiScaler copies game resources at present/lifecycle (`eValidUntilPresent`) with fences | HUDless transfer converts HUDless to swapchain format; FSR UI resource registered; DLSS-G `kBufferTypeHUDLessColor`, `kBufferTypeUIColorAndAlpha`; XeFG UI modes 0-5, HUDless/UI must match backbuffer format | Proxy swapchain per provider: FSR FFX replacement swapchain; DLSS-G Streamline swapchain; XeFG proxy `IDXGISwapChain4`; FlipMeter proxy for DLSS-G pacing; `onlyPresentGenerated` option | FSR FFX pacing threads + tuning keys; DLSS-G FlipMeter/AMD flip metering; XeFG XeLL + high-priority thread; `FGOverlapPacer` bounds GPU queue overlap; frame limiter target shared |
| dlssg-to-fsr3 (NVNGX replacement) | FSR3 optical flow + frame interpolation replacing DLSS-G | Backbuffer/HUDless/OutputInterpolated in the game's DLSS-G formats; FSR transfer function SRGB or PQ; `backBufferFormat` vs `previousInterpolationSourceFormat` separated for HUDless | Reads NGX params: `DLSSG.Depth`, `DLSSG.MVecs`, subrects, jittered/dilated flags, `CameraViewToClip`; copies/uses resources | FSR3.1 FFX internals; shared dilated depth/MV/prev-depth textures; single generated frame (multi-frame rejected) | HUDless used if present; UI overlay not handled here (DLSS-G provider does not register UI) | Does not create a swapchain or hook Present; it is invoked inside NVNGX evaluation and writes `DLSSG.OutputInterpolated`/`OutputReal`; presentation stays with whatever owns the DLSS-G swapchain | Multi-frame count/index >1 unsupported (single log); HDR luminance range queried from DXGI output or assumed [0.0001,1000] |
| AMD FidelityFX FSR FG SDK (used by Kyty FSR FG and LumeGX FSR FG) | Optical flow + FSR3.1 interpolation inside replacement swapchain | `FfxFrameInterpolationContextDescription.backBufferFormat` and `previousInterpolationSourceFormat` (may differ for HUDless); FFX API surface formats (R32G32B32A32, R16G16B16A16, R32G32, R8G8B8A8, B8G8R8A8, R11G11B10, R10G10B10A2, R16G16, R16, R8, R32...); transfer selected from swapchain color space (sRGB, HDR10 PQ, scRGB) | `depth`, `motionVectors` Ffx resources; flags DEPTH_INVERTED, DEPTH_INFINITE, DISPLAY_RESOLUTION_MOTION_VECTORS, JITTER, PREDILATED; `cameraNear/Far`, `motionVectorScale` | Internal FFX resources; replacement buffers/interpolation outputs created in swapchain format (`imageFormat`) | Three UI methods: premultiplied UI texture registered with swapchain; present callback UI composition; HUDLessColor mode; UI composition runs on present queue for every real/generated frame | Replacement `VkSwapchainKHR`: fake game backbuffers (`replacementSwapBuffers`, count `minImageCount`), real swapchain created with app's config; `acquireNextImageFFX` returns `acquired % gameBufferCount`; dedicated interpolation/present/acquire queues and threads; `PacingData::FrameType` order is `Interpolated_1` then `Real`; pacing thread uses frame-time average, variance, safety margin, busy wait; `WaitForPresents` | Kyty supplies 3 distinct queues (game/present/acquire) + optional async compute (`frameGen.h:67-80`); real swapchain gets transfer usage (`frameGen.cpp` FFX hooks); `onlyPresentGenerated=false`; UI registered per present (`frameGen.cpp:893-906`) |
| Intel XeFG (XeSS-FG 1.3) | XeSS-FG compute passes before present; Intel up to 4x (3 generated), non-Intel max 1 generated (2x) | Backbuffer format; HDR10 only `R10G10B10A2_UNORM` (FP16/scRGB not supported); HUDless and UI must match backbuffer format and color space | Depth: any depth format such as `D32_FLOAT` or `D24_UNORM`; MV: `R16G16_FLOAT` or similar, low-res recommended, high-res must be dilated; flags INVERTED_DEPTH, USE_NDC_VELOCITY, JITTERED_MV, HIGH_RES_MV (deprecated in header), UITEXTURE_NOT_PREMUL_ALPHA | Internal provider formats not exposed; proxy manages generated resources | UI modes 0-5: AUTO, NONE, BACKBUFFER_UITEXTURE, HUDLESS_UITEXTURE, BACKBUFFER_HUDLESS, BACKBUFFER_HUDLESS_UITEXTURE; UI formula `Final = UI + (1-UI.a)*HUDless`; UI composition state toggle | Provides an `IDXGISwapChain4` proxy. Tag per frame with `xefgSwapChainD3D12TagFrameResource` / frame constants and `xefgSwapChainSetPresentId`; generated frames submitted during `Present`; requires XeLL 1.3.0+ (fails without it); Intel driver paces, non-Intel uses high-priority background thread + internal high-priority direct queue | Max interpolated frames queried; example 3; non-Intel max 1; VSync/VRR/tearing supported; `GetLastPresentCount` may advance 2/3/4 per app present |
| NVIDIA DLSS-G (Streamline/NGX) | Neural FG via NGX/Streamline; documented max `numFramesToGenerateMax` up to 5 generated frames (6x; 2x=1, 3x=2, 4x=3) | HDR10: UINT10/RGB10 + HDR10/BT.2100; FP16/scRGB explicitly unsupported (Streamline guide §11.0); SDR 8-bit inferred (no published allow-list); backbuffer intercepted via SL SwapChain API; Kyty rejects FP16 (`dlssg.cpp:931-933`); LumeGX `ColorBuffersHDR` only RGBA16F (`dlssfg.rs:1979`) conflicts with official FP16 exclusion | Depth same as DLSS-SR (`depthInverted`, near/far/FOV, `minRelativeLinearObjectSeparation`; NGX: "FP16 or a supported depth or stencil format for the API"; no per-API list); MV `RG32_FLOAT` or `RG16_FLOAT`, dense (no separate FG dilation), `mvecScale` to [-1,1] (or 1/renderW,H), `motionVectorsJittered`, `motionVectorsDilated=false` default, low-res handled from tagged buffer size/extent; distortion same canonical format; tags `kBufferTypeDepth`/`MotionVectors` | Outputs `DLSSG.OutputInterpolated`/`OutputReal`; Streamline tags `eValidUntilPresent`/`eOnlyValidNow`; `DLSSGOptions` format fields are optional VRAM hints, not a conformance list | HUDless: full viewable scene without HUD/UI, same color space + post-processing + extents as backbuffer; UI Alpha (preferred) or UI Color+Alpha with `UI.RGB*UI.a+(1-UI.a)*Hudless.RGB=Final.RGB`; alpha=0 non-UI, non-zero UI; **do not use R10G10B10A2 for UI** (2-bit alpha); UI recomposition/fullscreen-menu options; LumeGX passes no UI; Kyty tags UI in swapchain format (`swapchain.cpp:1438-1441`), questionable for HDR10 | Streamline proxy swapchain intercepts DXGI Present / `vkQueuePresentKHR` + `vkAcquireNextImageKHR`, executes asynchronously on an extra graphics queue, host renders off-screen; DLSS-G off for resize/fullscreen switch; real frame always presented, generated frame may drop on desync | Expects `numFramesToGenerateMax + 1` swapchain images (`OptiScaler: DLSSG_Vk.cpp:378-390`); SL pacer owns frame-latency waitable unless app requests it; Reflex/PCL PresentStart/End mandatory (else `eFailReflexNotDetectedAtRuntime`); SyncInterval 1 only (>1 clamped); Kyty tags depth/MV after PSSR2 (`dlssg.cpp:1213-1240`), UI/HUDless at present (`1335-1372`), Reflex markers (`1399-1426`); LumeGX own pacer (`dlssfg.rs:1926-2001,2367-2381,2477`) |
| Kyty MVFG (current integration) | GLSL compute ports of LumeGX/Larp-Navi MVFG passes; 2x-4x via `KYTY_MVFG_MODE` (`ModeValue` 2..4) | Guest slot 0 format `B10G11R11_UFLOAT_PACK32` (observed); history and 3 outputs allocated in same format; depth history `R32_SFLOAT`; motion history `R16G16_SFLOAT` | Capture views of PSSR2 slots 0/2/3; depth view may be D32/R32; motion R16G16F; motion scale from PSSR2 `p[kMotionScale]` * env factors, no render/vector ratio correction | Keys buffer `rx*ry*sizeof(uint32_t)`; dilated `R16G16B16A16_SFLOAT` at render size; 7 levels of `R16G16B16A16_SFLOAT`, 3 outputs; key = `band<<27`, `speed<<22`, `id` (22-bit id) | No HUDless/UI mask; heuristics in PASS 6; output alpha from B; Kyty overlay drawn only on real frames | Real frame presented by `Swapchain::Present` first (`swapchain.cpp:1751-1817`); then `Mvfg::PresentExtras` post-presents generated frames on `graphics.queue` using extra `vkAcquireNextImageKHR`, `vkCmdClearColorImage` black + `vkCmdBlitImage` linear into swapchain image, host fence wait per generated frame (`mvfg.cpp:935-1180`) | Swapchain image count `minImageCount+1+Mode()-1`; FIFO observed; `PresentExtras` holds `g_mutex` and `queue_mutex` during submit/present, waits host fence after each; output format not swapchain format; HDR not converted; no explicit wait on render submission completion |

Detailed notes for the rows above follow.

### 2.1 LumeGX-RDNA1

- **Surface and format handling** (`crates/larp-gpu/src/mvfg.rs:313-337`): `read_format` maps
  `D32` to `R32_FLOAT`, `D24S8` to `R24_UNORM_X8`, `D16` to `R16_UNORM`, `R16G16_TYPELESS` to
  `R16G16_FLOAT`, `R32G32_TYPELESS` to `R32G32_FLOAT`, `R32G8X24` to `R32_FLOAT_X8X24`,
  `R10G10B10A2_TYPELESS` to UNORM. `write_format` strips sRGB. `render_motion_scale(scale,
  render, vectors)` multiplies by `render/vectors` and has a unit test with
  `([1920,-1080], [1920,1080], [960,540])` (`mvfg.rs:339-351`). This is the correct place to
  handle half-resolution vectors.
- **Resources** (`mvfg.rs:355-407`): dilated buffer `R16G16B16A16_FLOAT` at render size;
  keys `elements * 4` (32-bit per texel); 7 levels (`LEVELS = 6`, loop `0..=LEVELS`); picture history at output
  size/format; memory estimate at `mvfg.rs:386`.
- **Passes and formats** (`mvfg.rs:452-600`, `mvfg.hlsl:380-490`): `F_HDR` only when
  `read_format(format) == R16G16B16A16_FLOAT`; outputs use `write_format`; `uav_tex` at
  `mvfg.rs:538`. History is copied with `CopyResource` (`mvfg.rs:587-600`).
- **Present/HUD** (`dlssfg.rs:1505-1617`, `1695-1742`, `2119-2482`; `fgpace.rs:1-112,203-330`;
  `hudless.rs:1-18,118-180`): the picture handed to `mvfg::Frame` is the presented picture,
  `pictures_for()` allocates kept/generated textures in the swapchain format; `put()` copies
  into the current backbuffer or draws a stretch; planes are blended over every real and
  generated picture; `LARP_FG_HUDLESS` is consumed by the DLSS-G/FSR paths, not MVFG
  frame input (the MVFG call passes the normal picture). `fgpace.rs` holds the first generated
  picture for half a step after the last shown and paces groups; `LARP_FG_PRESENT_QUEUE` is
  opt-in and uses a dedicated queue (`presentqueue.rs:1-42`, with the documented device-removal
  history).
- **Environment**: `LARP_FRAME_GENERATION` off/2x/3x/4x (`settings.rs:435-444`),
  `LARP_FRAME_GENERATOR` dlss/fsr/mvfg (`:445-454`); `LARP_FG_PRESENT_QUEUE`,
  `LARP_FG_PACE_MADE`, `LARP_SWAP_BUFFERS` etc. in `docs/environment-variables.md:143-152,364`.

### 2.2 Larp-Navi

- `mvfg.rs:1-3` identifies the port and up-to-6x support; `MOST = 5` and `LEVELS = 6`
  (`mvfg.rs:30-39`); keys are two `u32` per texel (`keys_per_texel = 2`, `:62-65`) with a TIE
  pass (`:51-60`), and interface reconstruction is `PASS 7` (`mvfg.hlsl:532-550`), called from
  `dlssfg.rs:2689-2735`.
- Surface mapping and output writing follow LumeGX (`mvfg.rs:335-359,477-479,557`). The
  `interface` pass reads the HUDless copy and re-composites UI over generated frames; HUDless
  is captured at present (`dlssfg.rs:2451-2460,2576-2608`) with a shape/format match test
  (`:1553-1563`).
- Presentation is the same owned D3D12 swapchain (`dlssfg.rs:1702-1763`); generated pictures
  are copied to the backbuffer and `Present(0, present_flags())` is used; tearing flags are in
  `host.rs:16354-16361`; swapchain creation is at `host.rs:19381-19401`; pacing anchor code is
  in `dlssfg.rs:2936-2959`; docs `frame-generation.md:9-22,94-96`, `environment-variables.md:85-96`.

### 2.3 ps5-fgng / ps5-mvfg

- **Not a Vulkan host.** It is GLSL compiled to PS5 GPU code and hooks the game's upscaler and
  flip paths; the current tree splits the old `mvfg.comp` into `shaders/motion/*.comp` and
  `shaders/fsr3/*.comp`. `shaders/fsr3/README.md:1-22` credits ps5-mvfg `mvfg.comp` PASS 5/7/13
  and FSR3 SDK shaders. There is no Vulkan swapchain/descriptor code to port.
- **Display formats** (`gpu/ng_gpu.h:23-33`, `core/show.c:68-83`): output pixels are
  `NG_FMT_RGBA8` (0x80) or `NG_FMT_RGB10A2` (0x81); `format_fits` rejects `0xc0` (16F) on this
  path. `core/hdr.c:1-62` detects 10-bit buffers and switches the resolve/FSR3 to hardware
  10-bit descriptors; 8-bit frames use the alpha mark (`shaders/motion/ui.glsl:4-17`: alpha
  0/85/170 world, 255 UI; `UI_A=215`), 10-bit frames have alpha=3 and use `NG_HDR`/`hdr.glsl`
  thresholds (`shaders/motion/resolve.comp:26-31`, `shaders/motion/hdr.glsl:1-27`).
- **MOTION work formats** (`core/motion.c:1-75,303-352`): snapshots hold render-size `half2`
  motion plus `f32` depth (8 B/texel), three slots; keys, field/pyramid, guard and dilated
  buffers are plain u32/u64 arrays; the field pyramid is 10 levels. The resolve outputs one
  pass at `t=(j+1)/(count+1)` (`core/motion.c:609-618`) and `FRAMES=2` caps added frames at two
  (`:57`), with host `show.c:1726-1735` adding two only for the 40-120 Hz mode.
- **UI masks**: `core/ui.c:1-51` describes the game's UI layer masks: a 3840x2160 RGBA8 layer,
  alpha tags UI/world, composite self-check, UI motion; masks are 1 bit per 4K pixel in a
  `uint` buffer (`shaders/common/ng_ui.glsl:1-37`); `uimask.comp` builds them; `hud.comp` performs
  the HUD check (`shaders/fsr3/hud.comp:1-30`).
- **Presentation** (`core/show.c:13-28,479-527,1726-1735,1813-1915`, `core/pace.c:140-238`,
  `common/ng_pace.h:1-37`): the game's own flip packet shows the first added frame in place,
  then a pacer thread issues the rest of the frame's flips via `sceVideoOutSubmitFlip`, with
  gap = game frame time / flips; the game's own frame is last. VRR pacing uses measured flip
  times, refuses/drops frames when ordering cannot be guaranteed, and checks order against flip
  status counts. Anti-lag (`core/antilag.c:1-8`) is the pre-input pacer.

### 2.4 lsfg-vk

- Archive layer hooks only `vkCreateInstance/Device/SwapchainKHR`, `vkDestroy*`, and
  `vkQueuePresentKHR`; `vkAcquireNextImageKHR` is not hooked, instead the layer calls it for
  generated images. `swapchain.cpp` modifies usage to include TRANSFER_SRC/DST, adds
  `profile.multiplier` to `minImageCount`, and forces FIFO
  (`lsfg-vk-layer/src/swapchain.cpp:53-67`). `docs/Configuration.md:19-38` documents multiplier
  and "none" pacing; v2 docs (`lsfg-vk.dev/docs/configuration/pacing-modes/`) document "vsync"
  as the only pacing mode (force FIFO, requires V-Sync). Archive `openContext` format rule is
  `VK_FORMAT_R8G8B8A8_UNORM` or `VK_FORMAT_R16G16B16A16_SFLOAT`
  (`lsfg-vk-backend/include/lsfg-vk-backend/lsfgvk.hpp:78-107`). The archive's `swapchain.cpp`
  present path (`:131-305`) blits into double-buffered backend source images, generates, blits
  into acquired extra swapchain images, presents generated images, and presents the original
  app image last. Repository moved to `git.lsfg-vk.dev`; current v2 is CC BY-NC-ND 4.0 and the
  GitHub repo is emptied except a migration README.
- It is color-only, so it is useful for exchange/present semantics, not depth/motion formats.

### 2.5 OptiScaler

- Common resource types are `Color`, `Depth`, `Velocity`, `HudlessColor`, `UIColor`,
  `Distortion` (`IFGFeature.h:32-35`), and providers expose `FG_Flags` including
  `InvertedDepth`, `JitteredMVs`, `DisplayResolutionMVs`, `Hdr` (`IFGFeature.h:10-27`).
- FSR FG (`FSRFG_Dx12.cpp:67-140`) groups formats only for HUDless/swapchain equivalence
  (notably RGBA8, BGRA8, RGBA16F, R10G10B10A2, R11G11B10); HUDless format transfer converts to
  swapchain format (`:157-218`); `Configure` sets `HUDLessColor`, registers UI resource, sets
  `allowAsyncWorkloads`, `onlyPresentGenerated`, `presentCallback` and
  `frameGenerationCallback` (`:337-479`). Swapchain creation wraps FFX replacement swapchain
  (`:1069-1160`); FFX create context uses `backBufferFormat` from the swapchain and flags from
  `FG_Flags` (`FSRFG_Vk.cpp:758-797`), has an sRGB/UNORM mutable-view workaround for FFX
  storage images (`:103-129`), and tunes FSR FG pacing via
  `FFX_API_CONFIGURE_FG_SWAPCHAIN_KEY_FRAMEPACINGTUNING_VK` (`:860-885`).
- XeFG (`XeFG_Dx12.cpp:200-250,320-409`) tags `XEFG_SWAPCHAIN_RES_DEPTH`,
  `HUDLESS_COLOR`, `UI`, `MOTION_VECTOR`; initializes with `maxInterpolatedFrames`,
  `INVERTED_DEPTH`, `JITTERED_MV`, `HIGH_RES_MV`, `UITEXTURE_NOT_PREMUL_ALPHA`; uses
  `XeFGProxy::D3D12InitFromSwapChainDesc` and `D3D12GetSwapChainPtr`.
- DLSS-G (`DLSSG_Dx12.cpp:770-800`, `DLSSG_Vk.cpp:355-398,524-560,650-838`) uses Streamline
  resource tags (`kBufferTypeDepth`, `kBufferTypeMotionVectors`, `kBufferTypeHUDLessColor`,
  `kBufferTypeUIColorAndAlpha`, `kBufferTypeBackbuffer`), lifecycle `eValidUntilPresent` and
  input copies with fences; it warns if the driver created more than
  `numFramesToGenerateMax + 1` swapchain images (`DLSSG_Vk.cpp:378-390`). Presentation pacing
  for DLSS-G uses the FlipMeter swapchain proxy with AMD flip metering where available,
  `MinRealBuffers=3`, a dedicated high-priority present queue, and a presenter thread
  (`flipmeter/FlipMeterSwapChain.h:21-89`); the overlap pacer limits CPU queue-ahead to one
  frame (`overlap/FGOverlapPacer.h:7-31`).
- Hooks wrap swapchain creation and present (`hooks/FG_Hooks.h:11-39`; `FG_Hooks.cpp`).

### 2.6 dlssg-to-fsr3

- It replaces `nvngx` DLSS-G evaluation, not the swapchain: no `CreateSwapChain` or `Present`
  hook exists in `source/wrapper_generic`, `source/wrapper_dt` or `source/maindll` (grep
  verified). `FFFrameInterpolator::Dispatch` reads `DLSSG.Backbuffer`, `DLSSG.OutputReal`,
  `DLSSG.HUDLess`, `DLSSG.OutputInterpolated`, `DLSSG.Depth`, `DLSSG.MVecs`, distortion,
  camera matrices, MVec subrects, `MvecJittered`, `MvecDilated`, `MvecScaleX/Y`,
  `ColorBuffersHDR`, `DepthInverted`, `Reset` (`FFFrameInterpolator.cpp:29-100,264-378`); it
  rejects multi-frame (`MultiFrameCount/Index > 1`, `:31-39`). Depth and motion resources are
  loaded with `FFX_RESOURCE_STATE_COPY_DEST`; HUDless falls back to backbuffer
  (`:271-273,303-320`).
- The FSR context uses `backBufferFormat` and `previousInterpolationSourceFormat = HUDless
  format` when HUDless exists (`FFInterpolator.cpp:106-136`); the dispatch transfer function is
  SRGB or PQ from `ColorBuffersHDR` (`:63-67`, `FFFrameInterpolator.cpp:283-286`). DX12 copies
  use `CopyResource`; Vulkan obtains `VkImage`/format from the NGX Vulkan resource handle and
  builds the aspect from `IsDepthAspect` (`FFFrameInterpolatorVK.cpp:157-196,203-225`).
- Since presentation stays with the owner of the DLSS-G swapchain, it is an example of
  "generate into caller pictures" rather than "own the swapchain".

### 2.7 AMD FidelityFX FSR FG SDK (including Kyty's FSR path)

- `ffx_frameinterpolation.h:101-134` lists flags (depth inverted/infinite, HDR color input,
  display-resolution MVs, jitter, predilated), `backBufferFormat`, and
  `previousInterpolationSourceFormat`; `:206-229` lists the prepare inputs (depth, motion
  vectors, render size, jitter, scale, near/far). `docs/techniques/frame-interpolation.md:46,65-114`
  notes the output must have an alpha channel used for intermediate data.
- `docs/techniques/super-resolution-interpolation.md:237,391,429-445,482-546` describes the
  replacement swapchain and UI composition: UI callback per presented frame, UI texture still
  composed when FG is off, HUDless double-buffered when interpolation runs asynchronously.
- `docs/techniques/frame-interpolation-swap-chain.md:27-32,64-92,150-151`: two presenter threads
  (UI composition and pacing), present/UI on a second graphics queue, pacing thread tracks
  average frame time and waits for GPU completion. In
  `FrameInterpolationSwapchainVK.cpp`, present order is `PacingData::FrameType::Interpolated_1`
  then `Real` (`FrameInterpolationSwapchainVK.h:116-121`; `.cpp:1089-1135`), and the pacer
  waits on `previousPresentQpc + frameInfo.presentQpcDelta` before present (`.cpp:1132-1135`).
  Transfer function mapping is selected from the swapchain color space at
  `.cpp:1573-1592` (from prior read); fake game buffers count `minImageCount` and present
  indexing uses `acquiredCount % gameBufferCount` (`.cpp:1290,1625`); interpolation outputs are
  created in the swapchain format (`.cpp:1627-1669`); a dedicated interpolation/present/acquire
  queue set is created (`.cpp:1407-1475`), with `WaitForPresents` support
  (`frameGen.cpp:323-329`).
- Kyty's FSR wiring uses SDK 2.4.0, requires three distinct queues (`frameGen.h:67-80`), maps
  Vulkan formats to `FfxApiSurfaceFormat` including `D32->R32`, `D32S8->R32`, `R16G16->FLOAT`,
  `B10G11R11->R11G11B10` (`frameGen.cpp:233-268`), passes `HUDLessColor = {}`, registers the
  premultiplied UI texture with internal double-buffering (`frameGen.cpp:347,893-906`), and
  supports optional async workloads (`:331-363`).

### 2.8 Intel XeFG

The XeSS-FG Developer Guide 1.3 (`intel/xess/doc/xess_fg_developer_guide_english.md`,
`intel/xess/inc/xess_fg/xefg_swapchain.h`) documents an `IDXGISwapChain4` proxy that app
resources are tagged into per frame (`xefgSwapChainD3D12TagFrameResource`), with
`xefgSwapChainSetPresentId`; it generates and paces inside `Present`. XeLL 1.3.0+ is mandatory
("proxy swap chain will fail to initialize without XeLL context"; latency solutions other than
XeLL are unsupported). On Intel GPUs the driver paces; on other vendors a high-priority
background thread submits to an internal high-priority direct queue. Formats: backbuffer
format; HUDless and UI must match backbuffer format/color space; HDR is HDR10
`R10G10B10A2_UNORM` only (FP16/scRGB unsupported); depth any depth format such as
`D32_FLOAT`/`D24_UNORM`; MVs "`R16G16_FLOAT` or similar", current-to-previous, pixel or NDC,
low-res recommended or high-res dilated; flags inverted depth, NDC velocity, jittered MVs,
`UITEXTURE_NOT_PREMUL_ALPHA` (and deprecated `HIGH_RES_MV`). UI modes 0-5 (NONE, backbuffer+UI
texture, HUDless+UI texture, backbuffer+HUDless, backbuffer+HUDless+UI texture) with
`Final = UI + (1 - UI.a) * HUDless`; `UI_COMPOSITION_STATE_DISABLED` is default. Up to 3
generated frames on Intel (4x); non-Intel max one (2x).

### 2.9 NVIDIA DLSS-G

**Official requirements (Streamline `docs/ProgrammingGuideDLSS_G.md`, `include/sl_dlss_g.h`, `include/sl_consts.h`, and NGX DLSS Programming Guide):**
- **Color:** HDR10 must use UINT10/RGB10 backbuffer with HDR10/BT.2100 color space; FP16 and scRGB are *explicitly not supported* ("too expensive in terms of compute and bandwidth"); failure is `DLSSGStatus::eFailHDRFormatNotSupported`. No explicit SDR 8-bit format allow-list; the backbuffer is intercepted by Streamline's SwapChain API. `DLSSGOptions` fields `colorBufferFormat`, `mvecBufferFormat`, `depthBufferFormat`, `hudLessBufferFormat`, `uiBufferFormat` are optional format hints used for VRAM estimation, not a conformance list.
- **Depth/MV:** depth uses the same input set as DLSS-SR; NGX guide says "an FP16 buffer or a supported depth or stencil format for the API" (no per-API list concisely enumerated); `depthInverted`, `cameraNear/Far/FOV`, `minRelativeLinearObjectSeparation` set in `sl::Constants`. Motion vectors must be `RG32_FLOAT` or `RG16_FLOAT`; dense field (camera + dynamic objects), no separate FG dilation requirement; `mvecScale` normalizes to [-1,1] (pixels: 1/renderW,H); `motionVectorsJittered`/`motionVectorsDilated(false default)`; low-res handled from tagged buffer size/extent; distortion uses same canonical format/scale as MV.
- **HUDless/UI:** HUDless is the full viewable scene without HUD/UI, with the same color space and post-processing as the backbuffer and matching extents. UI Alpha (preferred single-channel) or UI Color+Alpha; alpha zero on non-UI pixels, non-zero on UI; blend formula `UI.RGB*UI.a + (1-UI.a)*Hudless.RGB = Final.RGB`. **Do not use `R10G10B10A2` for the UI buffer** (2-bit alpha lacks precision); HDR10 UI therefore needs a higher-alpha format, unlike Kyty's use of swapchain format UI (`swapchain.cpp:1438-1441`). UI recomposition (`enableUserInterfaceRecomposition`) and fullscreen-menu auto-detection (`eEnableFullscreenMenuDetection`) are documented options.
- **Presentation/pacing:** Streamline's proxy swapchain **intercepts DXGI Present / `vkQueuePresentKHR` and `vkAcquireNextImageKHR`**, runs DLSS-G and presentation asynchronously on an extra graphics queue, and makes the host render off-screen; DLSS-G must be turned off for resize/fullscreen switch (deadlock avoidance). An SL pacer manages frame delivery: if the app does not request `DXGI_SWAP_CHAIN_FLAG_FRAME_LATENCY_WAITABLE_OBJECT`, SL owns the waitable and the app must not call `GetFrameLatencyWaitableObject`/`SetMaximumFrameLatency`; preferred pacing uses `slReflexSleep`. **Reflex/PCL is mandatory** (Streamline Reflex, not legacy Reflex SDK); `ePresentStart`/`ePresentEnd` frame token must match common constants, otherwise `eFailReflexNotDetectedAtRuntime`. SyncInterval 1 only (>1 clamped); real frame is always presented, a generated frame may be dropped if presents go out of sync.
- **Multi-frame:** `numFramesToGenerate` is 1/2/3 for 2x/3x/4x; documented hard upper bound is `numFramesToGenerateMax` up to 5 generated frames (6x) depending on hardware (guide: 6x maximum), so the earlier "2x-4x" label is only a common hardware/UI range, not the API limit.
- **Kyty/LumeGX cross-check:** Kyty's path rejects FP16 HDR (`dlssg.cpp:931-933`), tags depth/MV right after PSSR2 with `eOnlyValidNow` (`dlssg.cpp:1213-1240`), tags optional HUDless/UI and backbuffer subrect at present with `eValidUntilPresent` (`dlssg.cpp:1335-1372`), emits Reflex PCL markers (`dlssg.cpp:1399-1426`), and estimates real/presented counts in stats (`dlssg.cpp:1438-1468`). LumeGX passes NGX params directly (`DLSSG.BackbufferFormat`, `ColorBuffersHDR` only for RGBA16F, `DepthInverted`, `MvecJittered`, subrects, `OutputInterpolated`/`OutputReal`, HUDless/UI tags) and paces presents itself (`dlssfg.rs:1926-2001,2367-2381,2477`); its RGBA16F HDR DLSS-G path conflicts with the current official FP16/scRGB exclusion.

## 3. Format matrix

| Role | LumeGX / Larp-Navi MVFG | ps5-fgng MOTION / FSR3 | lsfg-vk | FSR FG SDK | Intel XeFG | Kyty MVFG (observed) |
|---|---|---|---|---|---|---|
| SDR color | R8G8B8A8/B8G8R8A8 UNORM (write_format strips sRGB), R10G10B10A2/R11G11B10 accepted; history/output in presented picture format | RGBA8 (0x80); RGB10A2 (0x81) for 10-bit | R8G8B8A8_UNORM | Swapchain format (`B8G8R8A8`, `R8G8B8A8`, `R10G10B10A2`, `R11G11B10`, RGBA16F, etc.); `backBufferFormat` | Backbuffer format | Slot 0 `B10G11R11_UFLOAT_PACK32` (guest 11_11_10 float), even though final video-out SDR is `B8G8R8A8Srgb`/`R8G8B8A8Srgb` (`imageInfo.h:360-363`) |
| HDR color | 16F only triggers `F_HDR` (linear scRGB); PQ encode/decode for comparisons; 10-bit HDR10 not handled by this path | RGB10A2 with hardware 2_10_10_10 decode; separate HDR shader thresholds; no FP16 | R16G16B16A16_SFLOAT for `hdr=true` (`format > 57`); FSR/FFX SDK maps swapchain color space to sRGB/HDR10 PQ/scRGB transfer | HDR10 PQ / scRGB supported by FFX runtime | HDR10 `R10G10B10A2_UNORM` only, all color/UI/HUDless must match; no FP16/scRGB | `F_HDR` true for B10G11R11 and others; swapchain SDR B8G8R8A8 UNORM (observed SDR only); HDR10 swapchain not converted |
| Depth input/history | Read D32->R32F, D24S8->R24_UNORM_X8, D16->R16_UNORM, `R32G8X24` to `R32_FLOAT_X8X24`; copied to owned textures with title format; depth flag | Snapshot samples depth as float/half through game descriptor; no explicit owned depth image format in MOTION work buffer; FSR3 prep reads depth at 1280x720 | none | Ffx `depth` resource; flags inverted/infinite; Khronos/Vulkan mapping `D32/D32S8->R32`; copied to owned R32F | Any depth format such as D32_FLOAT/D24_UNORM; flags inverted | PSSR2 depth slot is R32 float view (backing may be D32/D32S8); copy to owned `R32_SFLOAT` history; `Image.depth` flag used only for FSR path logging/barrier aspect |
| Motion input/history | R16G16F, R32G32F, RGBA16F, typeless; `render_motion_scale = scale * render/vectors`; Y test uses `-1080` | `NG_FMT_RG16F`/snapshot half2; game motion sampled as half2? `snap.comp` reads; motion in render/4K pixels; `motion_scale` in constants | none (optical flow internal) | Ffx `motionVectors`; flags jittered/display-res/predilated; `R16G16_FLOAT` or `R32G32_FLOAT`; `motionVectorScale` | `R16G16_FLOAT` or similar; low-res recommended, high-res must be dilated; scales X/Y; NDC optional | PSSR2 `R16G16_SFLOAT` slot; owned `R16G16_SFLOAT` history; no render/vector size ratio adjustment; PSSR2 scale `(-w/2,+h/2)` with env multipliers |
| Keys | uint32/texel (`elements*4`); Larp-Navi 2 u32/texel with TIE | plain u32 arrays; separate keys/field/guard/dilated buffers | none | internal | internal | uint32/texel; packed `band<<27`, `speed<<22`, `id`; 22-bit source id overflows above 4,194,304 texels (4K render is 8.3M) |
| Field/pyramid | R16G16B16A16_FLOAT levels; LumeGX 7 levels (indices 0..6), shader declares 7; Larp-Navi LEVELS 6 | 10-level field (2 u32/cell); FSR3 luma R8 + optical-flow RG16F small grids + field RGBA16F at 1280x720 | internal | internal | internal | 7 levels `R16G16B16A16_SFLOAT`; dilated `R16G16B16A16_SFLOAT` at render size |
| HUD/UI | Heuristics; HUDless used by DLSS-G/FSR; LumeGX planes are premultiplied; Larp-Navi PASS 7 interface from HUDless | Exact masks, HUD check, UI motion; alpha mark 0/85/170/255; 10-bit separate rules; UI layer RGBA8 3840x2160; FSR3 uses same masks when enabled | none | UI texture (premultiplied), UI callback, or HUDLessColor; operations on present queue | UI modes 0-5, UI texture/HUDless must match backbuffer; premul flag | none in MVFG; Kyty overlay only on real frames; output alpha = B alpha |

## 4. Kyty integration: where black screen and "presented=0" come from

### 4.1 Actual dataflow

1. `ProcessPssr` inspects PSSR2 slots by component count/area (`renderPssr.cpp:270-345`):
   slot 0 output, slot 1 pre-post color, slot 2 motion (2 components), slot 3 depth (1
   component), slot 4 exposure. PSSR2 layout is documented at `pssr.h:14-24`.
2. `dispatch_frame_gen` runs only when `request.version == Pssr::Version`, slots 2 and 3 are
   valid, and the request is "plain" (`(p[kReset] >> 16) == 0`, `(flags & 4) == 0`,
   `motionOffset == 0`, `x == 0`, `y == 0`) (`renderPssr.cpp:381-398`). Non-plain requests
   return before MVFG (`renderPssr.cpp:393-397`).
3. The pre-barrier makes guest slot 0, depth and motion shader-readable; if
   `KYTY_UPSCALER_BARRIER_MERGE=1` the MVFG color slot is added to the merged barriers
   (`renderPssr.cpp:454-512`).
4. `Mvfg::Prepare` builds `PrepareFrame` from `p[kWidth]/[kHeight]`, output slot dimensions,
   vector slot dimensions, `fg_frame.motion_scale`, near/far, `reverse_depth` and `hdr`
   (`renderPssr.cpp:519-556`). Guest views come from
   `cache.FindTexture(binding.image_id, binding.desc)` (`renderPssr.cpp:545-551`).
5. `Mvfg::Prepare` captures current color via `texelFetch(srcColor)` into `cur_color`, depth
   into `cur_depth` (R32F), motion into `cur_mv` (RG16F), swaps history images, runs keys,
   scatter, 7-level down/up and resolve for each output (`mvfg.cpp:765-933`,
   `mvfg_passes.comp` PASS 1-7). Capture runs three dispatches with `push.level = which`
   (`mvfg.cpp:849-865`).
6. `Swapchain::Present` first presents the real frame and then calls
   `Mvfg::PresentExtras` if `!m_fg_active && !m_dlssg_active && Mvfg::Active() && result ==
   eSuccess` (`swapchain.cpp:1823-1825`). `PresentExtras` acquires up to `count` extra images,
   clears them black, blits `outputs[output]` with linear filter, transitions to
   `ePresentSrcKHR`, submits on `graphics.queue`, presents and waits the submit fence
   (`mvfg.cpp:935-1180`).

Runtime log confirms this path once prepared: `MVFG: context 1920x1080 render, 1920x1080
vectors -> 1920x1080 output, colour format B10G11R11UfloatPack32` (`_Logs/...:555`), first
generated frame presented (`:561`), and generated/presented counters track
(`:623,692,762,3140`).

### 4.2 Why `presented` can be 0, and why that is not always a black screen

| Condition | Code path | Observed effect / how to tell |
|---|---|---|
| Base (non-Pro/Trinity) route, `KYTY_TRINITY_MODE=0`, no PSSR2 requests | No `Mvfg::Prepare`; `g.pending` stays 0; `PresentExtras` returns at `mvfg.cpp:938` | No `MVFG: context` line, no stats; real frames present normally. MVFG cannot work on base route (see `docs/MVFG-RESEARCH.md:277-290`). |
| `request.version != Pssr::Version` or slots 2/3 invalid | Early return `renderPssr.cpp:388` | Same as above, no warning. Add a one-shot log when the MVFG generator is active but PSSR2 is absent/old. |
| Non-plain request (reset high byte, flags bit 2, motion offset, jitter x/y nonzero) | Early return `renderPssr.cpp:393-397` | MVFG silently does nothing on those frames; on a title/firmware revision where all requests have nonzero motion offset or jitter, MVFG never runs. |
| `Mvfg::Prepare` bad input (null image/view or zero size) | `mvfg.cpp:767-787`; prints `MVFG: Prepare skipped: ...` up to 4 times | `g.pending` stays 0. Check log for the skipped line. `color/depth/motion.format` are not validated here; add format checks. |
| `CreateResources` failure (image, sampler, descriptors, pipeline, keys) | `mvfg.cpp:366-562` | `Prepare` returns false; real frames still display; `presented=0`. Look for `MVFG: failed to ...`. |
| Real present returned `eSuboptimalKHR`/`eOutOfDateKHR`/surface lost | `swapchain.cpp:1805-1817` returns before `PresentExtras` at `:1823` | Generated frame for that frame is dropped; if this repeats (resize, occlusion, HDR change), `presented` stays 0 and the swapchain may recreate repeatedly. |
| `m_fg_active` or `m_dlssg_active` is true | Guard `swapchain.cpp:1823-1825` | FSR FG or DLSS-G owns the swapchain and presents generated frames itself; MVFG `Prepare` can still run if `Mvfg::Active()` is true (notably `KYTY_DLSSG=1` with default MVFG), so `generated` rises while `presented=0`. `KYTY_FRAME_GENERATOR=mvfg` avoids FSR FG (`frameGen.cpp:540-557`) but does not disable `KYTY_DLSSG=1`. |
| `PresentExtras` early failure: pool/semaphores/fences, `getSwapchainImagesKHR`, acquire non-success, index out of range, command buffer, submit, fence, or generated present failure | `mvfg.cpp:951-1180`; warnings at `:1164,1169` | Loop breaks and `g.pending=0` at `:1179`; up to `warn` limit 8 warnings. An out-of-date acquire during resize is a transient reason. The raw handle path is unsafe on an FSR FG/DLSS-G proxy, which is why the guard exists. |
| `KYTY_FRAME_GENERATOR=off/none/0`, or unset with `KYTY_FRAMEGEN_DIR` set | `Mvfg::Requested` (`mvfg.cpp:714-753`) | MVFG off; FSR/off path used. With `KYTY_FRAME_GENERATOR=fsr` plus `KYTY_FRAMEGEN_DIR`, MVFG is off and FSR FG owns presentation. |
| True `presented = 0` in stats (third number is zero) while `generated > 0` | All generated presents fail or `PresentExtras` not reached (above rows) | Distinguish from misreading `presented 0 resets`. The latest run has `presented == generated` (e.g. `98 presented 1 resets`, `106 presented 0 resets`), so presentation worked in that run. |
| Menu/pause/no fresh PSSR2 `Prepare` for a present | `Prepare` not called; `g.pending` not cleared; `Mvfg::Reset()` is defined (`mvfg.cpp:759-763`) but has no call sites (grep) | Stale pending outputs can be re-presented on the next real present. FSR FG explicitly disables FG and forces reset when a present has no fresh PSSR2 (`frameGen.cpp:919-935`). Clear `g.pending` on every real present with no fresh `Prepare`, and call `Reset` on menu/pause/hitch/size changes. |

### 4.3 Why the screen can be black or wrong while `presented > 0`

Ranked by likely visual impact:

1. **Generated from PSSR2 slot 0, not the presented frame.**
   `renderPssr.cpp:519-531` uses `slots[output]` as MVFG color. That slot is the PSSR2
   output; the final video-out buffer has already gone through the game's post chain and UI
   (`videoOut.cpp:1267-1300`). In the observed run the slot format is `B10G11R11_UFLOAT_PACK32`
   (`_Logs/...:555`), a 32-bit float format whose values can be linear/display-referred,
   whereas the real SDR video-out buffer is `B8G8R8A8Srgb`/`R8G8R8A8Srgb` (`imageInfo.h:360-363`),
   converted to UNORM for the presenter (`swapchain.cpp:1834-1855`). `PresentExtras` blits
   slot-0 output straight to the SDR/HDR swapchain (`mvfg.cpp:1093-1103`), with no game post,
   no color transfer, no UI composition. A linear-light image blitted as 8-bit UNORM appears
   very dark, and effects/HUD vanish on every other frame. This matches the prior research's
   explicit recommendation to use the final presenter picture (`docs/MVFG-RESEARCH.md:307-309`)
   and the reference implementations that capture the presented picture right before present
   (`LumeGX dlssfg.rs:1505-1602,2451-2460`, `Larp-Navi dlssfg.rs:2576-2608`, `ps5-fgng`
   snapshots at render then generates at flip).
2. **Generated frame order is one real frame late.** `Swapchain::Present` calls real
   `vkQueuePresentKHR` first, then `PresentExtras` for the generated frame(s)
   (`swapchain.cpp:1790-1825`, `mvfg.cpp:1021-1178`). For 2x, `Prepare` on frame B produces
   `t=0.5` between A (previous history) and B (current history) (`mvfg.cpp:786-818,898-913`),
   but that generated frame is presented after B. Display sequence becomes `A, B, mid(A,B),
   C, mid(B,C)`, not `A, mid(A,B), B, mid(B,C), C`. Every reference inserts generated frames
   before the current real frame: LumeGX pushes generated entries then the kept title picture
   (`dlssfg.rs:2477`, `fgpace.rs:203-206,265-330`); Larp-Navi same; ps5-fgng added flips go
   before the game's own frame (`show.c:1813-1915`, `ng_pace.h:12-23`); FSR FG's presenter
   loops `Interpolated_1` then `Real` (`FrameInterpolationSwapchainVK.h:116-121`,
   `.cpp:1089-1135`); lsfg-vk presents generated images then the original image last
   (`swapchain.cpp:205-301`). This causes motion to jump forward then backward, visible judder
   and a constantly one-frame-late interpolation.
3. **Blit validity vs colour-space/post composition.** The real path avoids
   `vkCmdBlitImage` on guest images because the title writes 11_11_10 float into a host image
   created as 10_10_10_2 UNORM, which the blit decoded as UNORM (`renderPssr.cpp:1104-1111`;
   `BlitHelper::ScaleColor` through views at `blitHelper.cpp:322-384`). MVFG correctly uses
   sampled views for capture, and its SDR generated-frame blit (`outputs[output]`
   `B10G11R11_UFLOAT_PACK32` -> swapchain `B8G8R8A8_UNORM`/`R8G8B8A8_UNORM`, linear;
   `mvfg.cpp:1093-1103`) is **legal and conformant**: `vkCmdBlitImage` permits format conversion
   on unorm/snorm/scaled/packed-float formats through float; B10G11R11's mandatory format
   features include `BLIT_SRC` + `SAMPLED_IMAGE_FILTER_LINEAR`, and B8G8R8A8_UNORM has
   mandatory `BLIT_DST` (`VUID-vkCmdBlitImage-srcImage-01999`, `-dstImage-02000`,
   `-filter-02001`); the only format-class restrictions are signed/unsigned integer and
   depth/stencil (`VUID-vkCmdBlitImage-srcImage-00229/00230/00231/12544`). Kyty checks
   swapchain `eBlitDst` (`swapchain.cpp:943-949`), and both images have transfer usage.
   What the blit does **not** do is apply the game's post/UI or any HDR10/PQ transfer: numeric
   float->UNORM conversion is not PQ/Rec.2020 encoding, so HDR10 swapchains and missing
   post/UI remain wrong. A fullscreen sampled view (as the real path uses) is still preferable
   because it makes transfer/UI compositing explicit and avoids depending on destination
   feature availability for non-mandatory formats.
4. **HDR10 swapchain mismatch.** `SelectFormat` selects `A2B10G10R10_UNORM_PACK32` or
   `A2R10G10B10_UNORM_PACK32` with `VK_COLOR_SPACE_HDR10_ST2084_EXT` when HDR is enabled
   (`swapchain.cpp:865-879`, `vulkanCommon.h:31-37`; `HdrEnabled` defaults false,
   `emulatorConfig.h:76`; `README.md:68` says HDR10 is not enabled in this release). If enabled,
   `PresentExtras` has no PQ/Rec.2020 conversion (`mvfg.cpp:1093-1103`), while
   `gpu_video_out_overlay.frag` has an `SdrToHdr10` path only for overlay drawing (`:5-17,33-47`).
   Feeding `B10G11R11` linear values or PQ values through a straight float-to-UNORM blit into
   an HDR10 PQ swapchain gives dark/incorrect generated frames. The FSR FG swapchain derives
   transfer from color space (`FrameInterpolationSwapchainVK.cpp:1573-1592`); MVFG must do the
   same explicitly.
5. **`F_HDR` set for `B10G11R11` in SDR.** `HdrColorFormat` treats
   `B10G11R11_UFLOAT_PACK32` as linear HDR (`mvfg.cpp:163-173`) and `renderPssr.cpp:541-543`
   sets `mvfg_frame.hdr` for it. The shader then PQ-encodes every fetch for comparisons and
   PQ-decodes output (`mvfg_passes.comp` PASS 6, equivalent to `LumeGX mvfg.hlsl:225-256`).
   LumeGX and Larp-Navi reserve that path for half-float scRGB (`mvfg.rs:458-460`;
   Larp-Navi `mvfg.rs:477-479`; HLSL comment `F_HDR // linear scRGB (half float)`). In SDR,
   the threshold constants (designed for 8-bit display values 0..255) now see a nonlinear
   PQ encoding whose white point is far below 255, changing edge/text/shading decisions; it
   does not by itself make pixels black, but it is a direct cause of wrong generated images.
   `renderPssr.cpp` also omits `R32G32B32A32_SFLOAT` while `mvfg.cpp` includes it, another
   mismatch to fix by one shared helper.
6. **Guest color/depth/motion view format can differ from the host backing image.**
   `vulkanCommon.cpp:96-101` maps both `k11_11_10Float` and `k11_11_10UNorm` to
   `B10G11R11_UFLOAT_PACK32`, and `textureCommon.cpp:36-60` remaps formats. The title's color
   input is known to be written as 11_11_10 float into a `10_10_10_2` UNORM image
   (`renderPssr.cpp:1104-1106`). `FindTexture` returns a view with the slot's T# format
   (`descriptors.cpp:668-692,955-1020,1136-1301`), and `Image::FindView` accepts a view whose
   format is in a permissive compatibility class (`imageView.cpp:299-306`) and calls `EXIT`
   on an invalid view (`:349-361`). MVFG's capture reads through the slot view, which is the
   right way to avoid the blit decode bug, but `Mvfg::Prepare` never verifies that the view's
   actual format equals `slots[].format` or that depth/motion views are whole-size and the
   expected aspect. Add format/aspect checks and fail to passthrough with a warning rather
   than sampling a view with a different format.
7. **Overlay/HUD is dropped on generated frames.** `RecordPresentCommands` draws
   `layers[1]` and the system overlay only on the real swapchain frame, or into the FSR/DLSS-G
   UI texture when those are active (`swapchain.cpp:1208-1280,1428-1463,1493-1578,1647-1713`).
   `PresentExtras` clears the acquired swapchain image black and blits only the MVFG output
   (`mvfg.cpp:1091-1103`). Kyty's own overlay (FPS/performance overlay, debug menu, VideoOut UI
   plane) is absent from generated frames and flickers on every other frame. If the game's
   HUD/UI is in a separate video-out plane or drawn after the PSSR2 output slot, generated
   frames also lack it or show pre-UI content. `m_fg_ui_image` is only allocated for FSR/DLSS-G
   variants (`swapchain.cpp:995-1013`, `EnsureFgUiImage` at `:1282-1320`); MVFG needs the
   same UI compositing option or must generate from the final composited frame.
8. **No explicit wait for the generation submission before blit, and lock/threading hazards.**
   `Mvfg::Prepare` records compute into the render command buffer; `PresentExtras` later
   submits blit/present on `graphics.queue` (`mvfg.cpp:1126-1152`). Kyty relies on queue order
   and the real present's timing rather than waiting on a semaphore/fence from the render
   submission. `Mvfg::Prepare` and `PresentExtras` both take `g_mutex`; `PresentExtras` holds
   `g_mutex` across `acquireNextImageKHR(UINT64_MAX)`, submit, `presentKHR` and `waitForFences`
   (`mvfg.cpp:937-1180`), and `presentKHR`/submit hold `graphics.queue_mutex`
   (`:1139-1152`). This serializes the render thread's `Prepare` behind the presenter's
   vblank waits and helps explain queue-lock/hitch lines in the log (e.g. `queue-lock-wait
   n=30 6.5ms gpu-busy n=30 47.2ms`, `_Logs/...:3142`; 50-60 ms frame hitches). It also can
   reuse binary semaphores per swapchain image without tracking the present wait consumption
   (`g.render_semaphores[image_index]`, `:998-1011,1139-1152`), and acquires images outside
   `Swapchain`'s `m_frame_index` ring (`swapchain.cpp:1162-1199,1751-1826`).
9. **Swapchain image count and provider ownership.**
   `image_count = minImageCount + 1 + Mode()-1` (`swapchain.cpp:923-930`) is done whenever
   `Mvfg::Active()`, even if DLSS-G/FSR FG will wrap the swapchain. Streamline expects
   `numFramesToGenerateMax + 1` images and can crash if more exist (`DLSSG_Vk.cpp:378-390`);
   FSR FG's replacement buffers assume a consistent count. The comment in `frameGen.cpp:540-548`
   documents that a raw `vkGetSwapchainImagesKHR` on AMD's FSR proxy handle crashes amdvlk,
   which is why the FSR path must not overlap MVFG. Make `Mvfg::Requested()`/`Active()` mutually
   exclusive with `Dlssg::Active()`/`Dlssg::Requested()` and FSR FG active, and only bump image
   count when MVFG actually owns the plain swapchain.
10. **Key ID overflow at 4K.** The 32-bit key packs `band` in bits 27-31, `speed` in bits
    22-26, and a 22-bit source id in bits 0-21 (`mvfg_passes.comp` scatter, ~:196-197;
    `mvfg.cpp:411-415`). `id = o.y * rsz.x + o.x` needs 23 bits at 3840x2160 (8,294,400 >
    2^22), so 4K keys alias and spill into the speed field; 1920x1080 (2,073,600) is safe.
    LumeGX uses one 32-bit key per texel and Larp-Navi uses two u32 per texel with a TIE pass
    (`mvfg.rs:30,62-65`). At minimum clamp/reject render sizes above 2^22 texels, or use the
    two-word key plus deterministic tie-break from Larp-Navi.
11. **Feature/format assumptions not checked.** The shader uses `rg16f` storage images
    (`mvfg_passes.comp` bindings 2-5 for mvA/mvB/depthA/depthB) and formatless writes
    (`writeonly image2D outImg/outColorHist`). Kyty enables
    `shaderStorageImageWriteWithoutFormat` (`vulkanWindow.cpp:1122`) but not
    `shaderStorageImageExtendedFormats` (`:1114-1136`; only `shaderInt64`, write-without-format,
    gather and FSR-FG read-without-format at `:1212-1217`). Per the Vulkan spec,
    `shaderStorageImageExtendedFormats` is a device-wide format guarantee (toggling it at
    device creation has no practical effect): `R16G16_SFLOAT` and `B10G11R11_UFLOAT_PACK32`
    are in the extended storage set, with B10G11R11's `STORAGE_IMAGE` support conditional on
    the physical device supporting that feature (Mandatory Format Support Table 19 footnote).
    Kyty's `CreateOwned` checks no `optimalTilingFeatures` at all (`mvfg.cpp:181-218`). On
    devices lacking storage support for `B10G11R11`/`R16G16_SFLOAT` or the relevant blit/filter
    bits, creation fails at validation/pipeline time; query
    `vkGetPhysicalDeviceFormatProperties` for `STORAGE_IMAGE_BIT`, `SAMPLED_IMAGE_BIT`,
    `TRANSFER_SRC/DST`, `BLIT_SRC_BIT`, `SAMPLED_IMAGE_FILTER_LINEAR_BIT` at init and fall back
    to a supported format (e.g. RGBA16F/uint packing) with a one-time log. Also check sRGB: sRGB
    storage formats are not writable; `write_format` strips sRGB in LumeGX (`mvfg.rs:331-337`),
    while Kyty uses `slots[output].format` directly, which can fail `CreateOwned` for an sRGB
    source slot.
12. **Stale docs/discrepancies.** `docs/MVFG-IMPL.md` in the source clone says 7 passes,
    7 pipelines and a 64-bit keys buffer. The actual code compiles PASS 0..7
    (`CMakeLists.txt:415-435`), has `PassCount = 8` (`mvfg.cpp:54-62`), clears/dispatches
    PASS 0..7 in `GenerateOne` (`mvfg.cpp:659-713`), and allocates 32-bit keys
    (`mvfg.cpp:415`). `NOTICE-MVFG.md` lists both GPL-3.0-or-later references while the
    project is GPL-2.0; retain the notice/attribution as-is and fix only documentation drift.

## 5. Recommended architecture and steps for Kyty Vulkan MVFG 2x

Short-term correctness fixes, in order, keeping the existing pass shader and owned resources:

1. **Fix frame phase/order first.** Generate the frame for `(previous, current)` before
   presenting the current real frame. Either:
   - compute pending outputs before the real present, then present generated frame(s) first and
     the real frame last on the same swapchain (matching lsfg-vk/FFX/LumeGX), or
   - leave the real frame presented by the game, but delay it by one present and present the
     generated frame for the previous interval first. The latter requires a small presenter
     queue like FFX's `PacingData` and a real-image copy; simpler is the first approach.
   At 2x there is exactly one generated frame `t=1/2` per real frame. Record a per-frame
   `FramePlan { real_image, generated_images[Mode-1], semaphores }` and emit generated then
   real.
2. **Use the final composited picture as color input.** Move MVFG color capture from PSSR2
   slot 0 to the same picture the real present uses (video-out main frame after post/UI, or
   the prepared `Presenter::Frame`), with a matching format/color space. Keep PSSR2 slot 2/3
   for motion/depth but capture them right after PSSR2 while they are valid (as
   `ps5-fgng` and Kyty already do), storing a snapshot of B for the frame. If generation must
   stay on the render thread, copy the final picture into history at present time (like
   LumeGX's `put`/`pictures.kept`) or delay generation until present. In the meantime, if
   testing continues from slot 0, at least disable `F_HDR` for `B10G11R11` SDR, convert the
   linear values with a proper display shader, and document the missing post/UI.
3. **Use swapchain format and a conversion shader for presentation.** Create owned outputs in
   the swapchain format (`B8G8R8A8_UNORM`/`R8G8B8A8_UNORM` for SDR, `A2B10G10R10_UNORM` for
   HDR10) or keep `B10G11R11` internally and draw a fullscreen triangle into the acquired
   swapchain image through a sampled view (reuse `BlitHelper`/present filter style), with a
   transfer function parameter (SDR sRGB-look, HDR10 PQ, scRGB FP16) instead of relying on
   `vkCmdBlitImage` for colour-space conversion. The SDR float->UNORM blit is valid
   (B10G11R11 mandatory `BLIT_SRC`+linear filter, B8G8R8A8 mandatory `BLIT_DST`), but a display
   pass makes HDR10 PQ/Rec.2020 and UI compositing explicit and removes destination feature
   dependence. Clear black only for letterbox bars. Check conditional format features
   (`eStorage`, `eTransferSrc/Dst`, `eBlitSrc`, `eBlitDst`, `eSampledImageFilterLinear`) at
   startup and fall back to passthrough with a one-time warning if unsupported.
4. **Tell the truth about HDR.** Share one `MvfgColorFormat` helper between `renderPssr.cpp`
   and `mvfg.cpp`: `F_HDR` only for `R16G16B16A16_SFLOAT`/`R32G32B32A32_SFLOAT` scRGB; SDR
   UNORM/`B10G11R11` display-referred uses the 8-bit path; HDR10 PQ uses a 10-bit/PQ variant
   (as ps5-fgng's RGB10A2 path) or disables MVFG when HDR10 is active until implemented.
   Keep `renderPssr` and `mvfg` format lists identical (currently they disagree for RGBA32F).
5. **Composite UI/overlay on every generated frame.** Either draw the existing
   `layers[1]`/`SystemOverlay` onto the acquired swapchain image after the generated blit
   (premultiplied alpha, same code as `DrawOverlay`), or add MVFG to the FSR DLSS-G
   `m_fg_ui_image` path and draw the UI texture over generated frames. Also add an optional
   HUDless input if the game's final picture can be captured without UI (Larp-Navi PASS 7 is
   the model); without it, document that game HUD leaks under motion.
6. **Make present ownership explicit and safe.** If keeping the plain Kyty swapchain:
   - acquire all swapchain images for the frame (real + generated) from the presenter thread
     before recording/presenting; keep a per-image state and binary semaphore (never signal a
     semaphore with an unconsumed wait); wait the submit fence only after submission, not while
     holding `queue_mutex`; update the swapchain's image ring/tracking;
   - wait on a semaphore/timeline value from the render command buffer that wrote `outputs`
     before blitting them; do not rely on FIFO queue timing;
   - do not hold `g_mutex` while blocking on `acquireNextImageKHR` or `presentKHR`; snapshot
     pending outputs/indices under the lock, release, then present; use a separate short-lived
     lock for output reuse or double-buffer outputs per generated frame;
   - handle `eSuboptimalKHR`/`eOutOfDateKHR` for generated acquires/presents by dropping only
     that generated frame; recreate the context on resize/format change after waiting for
     in-flight GPU work (the global image recycler returns deleted images immediately,
     `vma.cpp:385-493`, so never delete outputs while a present/command buffer may still use
     them);
   - bump `image_count` only for MVFG's plain swapchain and clamp/validate against
     `maxImageCount`; 3 images (`minImageCount+1`) is usually enough for 2x if the plan is
     generated then real, but 4 is fine when available.
   The robust long-term design is to follow FidelityFX equivalent Vulkan swapchain or an
   explicit MVFG presenter thread with its own acquired image ring, owning all generated
   images; that also solves ordering and pacing together.
7. **Pacing.** Use a pacing thread/plan like FidelityFX (`PacingData`: generated then real,
   `presentQpcDelta`, wait on GPU completion) or LumeGX's `fgpace` (timed from first generated
   picture, half-step hold, overdue drop) rather than blocking vblank inside `Present`. Log
   actual presented/generated and queue wait separately; the current log already records
   `queue-lock-wait`, `gpu-busy`, and hitches (`_Logs/...:3142`).
8. **Gate activation and modes.** Make `Mvfg::Requested()`/`Active()` false when
   `Dlssg::Requested()` (or `Dlssg::Active()`) or FSR FG proxy is requested/active; do not
   run `Mvfg::Prepare` when MVFG is not going to present. Add a one-shot log when PSSR2 is
   absent/non-plain/Prepare skipped so an expected FG does not silently produce zero frames.
   Only bump swapchain image count when the plain swapchain will be used.
9. **Key/format portability.** For render sizes above 2^22 texels switch to the two-u32
   key + Tie pass from Larp-Navi (or at least reject/limit mode), enable/check
   `shaderStorageImageExtendedFormats`, validate `eStorage` support for the chosen format and
   handle sRGB via `write_format`-style UNORM views. Validate capture view format/aspect and
   whole-subresource flags in `Mvfg::Prepare`.
10. **Keep diagnostics honest.** Split the log line into unambiguous labeled values, e.g.
    `... generated=N presented=N resets=N`, and do not reset `stat_presented` before the
    first-frame check (`mvfg.cpp:916-931,1172-1175`), so the same "first generated frame"
    line is not printed every second. Log the actual output format and swapchain format at
    context creation.

### Recommended 2x frame timeline (Vulkan, plain swapchain)

```
Render B: PSSR2 Prepare captures depth/motion (and slot 0 if retained), records MVFG compute -> outputs[0]
Present B:
  acquire real swapchain image R, generated swapchain image G (or acquire R then G on presenter)
  wait generation-complete semaphore/fence (from render submission)
  draw generated output 0 (color-converted, UI composited) into G; transition PRESENT_SRC
  draw real frame B into R (existing path); transition PRESENT_SRC
  submit blits on present queue, signal per-image semaphores
  present(G) first, then present(R)   // generated belongs between A and B
```

If the generated image is acquired before real, the WSI queue order is generated then real;
the next frame's generated comes after the previous real and before the next real, matching
`A, mid(A,B), B, mid(B,C), C`. The real frame's own timestamp/pacing stays at the same
vblank as before; only the presentation count per game frame increases.

## 6. Pitfalls checklist

- Do not generate from a pre-post PSSR2 color slot for a presented-picture generator; generated
  frames will lack post/UI/tonemap and may be dark or black.
- Do not present generated frame(s) after the real frame; all reference implementations place
  them before the current real frame.
- `vkCmdBlitImage` may convert B10G11R11 float -> B8G8R8A8 UNORM legally (mandatory
  `BLIT_SRC` + linear filter and `BLIT_DST`), but it does not apply HDR10 PQ/Rec.2020 or
  post/UI; use a display shader for colour-space conversion and never blit mismatched
  integer/depth formats (`VUID-vkCmdBlitImage-srcImage-00229/00230/00231/12544`).
- Do not classify `B10G11R11` as linear scRGB `F_HDR`; only half-float/float linear formats
  use the PQ comparison path in LumeGX/Larp-Navi.
- Do not use a 22-bit source ID for render sizes above 2^22 texels; 4K overflows.
- Do not use `rg16f` storage / formatless stores without `shaderStorageImageExtendedFormats`
  and `shaderStorageImageWriteWithoutFormat` checks; strip sRGB before storage writes.
- Do not sample a guest slot view unless its T# view format equals the format used to create
  the owned MVFG history/output; the title can write 11_11_10 float into a 10_10_10_2 UNORM
  backing image.
- Do not copy depth with a blit; use a compute capture into `R32_SFLOAT`.
- Do not acquire/present extra images outside the swapchain ring without tracking per-image
  semaphores, out-of-date, and command-buffer lifetime; never reuse a binary semaphore with a
  pending signal/wait.
- Do not hold a global mutex or `queue_mutex` across blocking `acquireNextImageKHR` /
  `presentKHR` / fence waits.
- Do not add swapchain images when DLSS-G/FSR FG owns the proxy: Streamline expects
  `numFramesToGenerateMax + 1` (`DLSSG_Vk.cpp:378-390`), and raw proxy handles can crash on
  amdvlk (`frameGen.cpp:540-548`).
- Do not skip overlay/UI composition on generated frames; Kyty's FSR path registers a
  premultiplied UI texture for every present (`frameGen.cpp:893-906`), MVFG currently does not.
- Do not delete/recreate owned images while GPU work may still reference them; Kyty's image
  recycler reuses deleted images immediately (`vma.cpp:385-493`).
- Do not trust `docs/MVFG-IMPL.md` counts (7 passes / 64-bit keys); read
  `CMakeLists.txt:415-435`, `mvfg.cpp:54-65,411-415`.
- Remember the stats parse: `N presented 0 resets` means `presented = N`, `resets = 0`;
  repeated "first generated frame presented" is a per-second counter-reset logging bug.

## 7. Verification notes and gaps

- Verified by source reading in the listed clones and Kyty tree; runtime evidence is one
  existing SDR 1080p 2x FIFO log (`_Logs/jogar_20261224_012117.log`). No game was launched and
  no GPU behavior was re-tested for this document; HDR10, 4K, mode 3/4, DLSS-G collision, and
  non-AMD drivers remain inferred risks, not observed failures.
- lsfg-vk: GitHub repo is emptied; archive inspected at `8b0da2661c6f3473a7fccc8ba643880050e71642`;
  current v2 resides at `https://git.lsfg-vk.dev/lsfg-vk` (license CC BY-NC-ND 4.0) and was
  only checked via docs/blog, not built.
- `larpcity/larp` and `gamingwithhomie/larp` are unavailable (DMCA takedown, 2026-12-15);
  no code from them was used. dlssg-to-fsr3 is a single-frame FSR3 replacement and does not
  demonstrate multi-frame presentation; its swapchain ownership is absent by design.
- Official Intel XeFG facts come from `intel/xess` `doc/xess_fg_developer_guide_english.md`
  and `inc/xess_fg/xefg_swapchain.h` (via subagent fetch); exact color format whitelists beyond
  backbuffer/HUDless/UI matching and HDR10 R10G10B10A2 are not documented there. Official
  NVIDIA DLSS-G facts come from Streamline `docs/ProgrammingGuideDLSS_G.md`, `include/sl_dlss_g.h`,
  `include/sl_consts.h`, and the NGX DLSS Programming Guide (via subagent fetch): HDR10
  UINT10/RGB10 is documented, FP16/scRGB explicitly unsupported, MV `RG32_FLOAT`/`RG16_FLOAT`,
  depth "FP16 or supported depth/stencil", UI buffer must not be R10G10B10A2, and Reflex/SL
  pacer requirements are documented. No exhaustive SDR 8-bit or Hudless format allow-list is
  published; those remain inferred.
