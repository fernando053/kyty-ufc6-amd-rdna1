# Video-out gamma / brightness / contrast deep analysis

Date: 2026-12-23. Scope: read-only deep audit of `VideoOutColorSettingsSetGamma`,
`VideoOutAdjustColor`, SDR/HDR presentation and the guest's Brightness/Contrast screen.
Only this document was written. No source/root/payload edit, build, commit/push, game launch
or `.crush` access was performed; no runtime result is claimed below.

Evidence used:

- `docs/HDR-SDR-COLOR-AUDIT.md`, `docs/REA-RENDER-ANALYSIS.md`, `docs/FIDELITY-MAX-PLAN.md`,
  `docs/BC5-HDR-COLOR-FIX.md`, `docs/LAUNCHER-HDR-GUARD.md`, `docs/LIVE-VALIDATION.md`,
  `docs/PERF-AB-RESULTS.md`, `docs/media/settings.webp`.
- Matching source snapshot extracted to `%TEMP%\ufc6_gamma_deep\src\KytyPS5-UFC6-v135` from
  `%TEMP%\srcsnap\kytyps5-ufc6-rdna1-source-8a79352.tar.gz` (patched source tree
  `8a793528fb7466e5c11eeed9e2de35a7441ceeb6`; line numbers below are from this snapshot).
- Guest `eboot-flat.bin` (`%TEMP%\eboot-flat.bin`, 179,175,516 bytes) with Python 3 + Capstone
  5.0.7, using the flat mapping documented in `docs/EBOOT-REA-DEEP.md`
  (`flat_index == vaddr`; PT_LOAD data). The flat matches the 01.004 visual patch patterns;
  `portheon-patch.json` is 01.006 and many of its patterns do not match this flat.
- No runtime trace exists in the repository or temp logs for `VideoOut: color gamma ...`,
  and no HDR-enabled log exists.

## 1. Bottom line

1. **Gamma is accepted, range-checked, stored and logged, but never consumed.** The only
   `VideoOutColorSettings` field is `gamma` (`videoOut.cpp:174-178`). `VideoOutAdjustColor`
   stores it into `VideoOutConfig::gamma` (`videoOut.cpp:215,2499-2500`); a grep over `src/`
   finds no reader in the presenter, swapchain, shaders or any other subsystem.
2. **The verified 01.004 guest does not statically import the PS5 colour-adjust exports.**
   The guest's dynamic NID string table contains other `libSceVideoOut` NIDs (open/close/
   register buffers/get output status/VRR/etc.), but `DYhhWbJSeRg`
   (`VideoOutColorSettingsSetGamma`) and `pv9CI5VC+R0` (`VideoOutAdjustColor`) are absent from
   the whole `eboot-flat.bin` (zero byte matches for both 11-char NID strings). There is
   therefore **no static evidence that the brightness screen calls either emulator export**.
3. **The guest brightness/contrast calibration is guest-side.** The guest contains an
   in-engine calibration path (`RENDERFLAGS.enableCalibration`, `calibration`,
   `ColourCorrection.ColourTransform.brightness`, `COLOUR_TRANSFORM_BRIGHTNESS/CONTRAST`,
   `HdrCalibrationScreen`, `DrawHdrCalibrationScreen`, `OutputBrightnessTestEnable`,
   `UI_Gamma_Reference_Show/Hide`, `UI_RENDER_CALIBRATION`) and external UI assets; the
   screenshot `docs/media/settings.webp` shows the in-game BRIGHTNESS/CONTRAST page and three
   EA reference logos. The exact runtime request made during this screen is **not captured**
   in any log; static evidence shows it is not a `VideoOutAdjustColor` request.
4. **Implementing gamma/brightness/contrast in the emulator is not a safe fix for the
   brightness screen and should not be shipped as one.** The PS5 gamma domain/direction,
   per-handle scope, overlay ordering and HDR semantics are unknown; brightness/contrast are
   not even fields of `VideoOutColorSettings`; and the current guest does not call the API.
   A guessed presentation curve would not address the guest-side slider and could double-apply
   or alter the shipped SDR image. Keep the default SDR path byte-identical.
5. **Recommended code change now is documentation/comment correction only** (Proposal A in
   §6). If third-party/future guests really call `VideoOutAdjustColor`, an opt-in, gamma-only,
   `gamma != 1.0` presentation pass can be prototyped (Proposal B) but must stay disabled by
   default and pass the §6 validation before any release.

## 2. Source path: why `ctx->gamma` has no effect

| Fact | Evidence in source snapshot |
|---|---|
| `VideoOutColorSettings` has only `float gamma = 1.0f` and `reserved[3]`; no brightness/contrast/offset fields | `src/graphics/presentation/videoOut.cpp:174-178` |
| `VideoOutConfig::gamma` defaults to `1.0f` | `videoOut.cpp:215` |
| Only exports are `VideoOutColorSettingsSetGamma` and `VideoOutAdjustColor` | `src/libs/libVideoOut.cpp:49-50`; `videoOut.h:111-112` |
| Setter validates finite and `[0.1, 2.0]` and writes `settings->gamma` | `videoOut.cpp:2462-2475` |
| `VideoOutAdjustColor` checks handle, validates finite/range, stores `ctx->gamma` under `ctx->mutex`; non-1.0 produces at most 8 `VideoOut: color gamma ... not applied` notices | `videoOut.cpp:2477-2515` |
| `VideoOutGetOutputStatus` reports `resolution`, `dynamicRange` only; no colour-adjust state | `videoOut.cpp:2265-2293` |
| Guest frame handling in `FlipQueue::Prepare` reads only pixel format/HDR flag/alpha option; no gamma read | `videoOut.cpp:1240-1306` |
| `Presenter::Frame` has no gamma/colour field | `src/graphics/presentation/window/swapchain.cpp:51-65`; `presenter.h:16-42` |
| `Presenter::PrepareFrame` converts sRGB guest formats to UNORM for the frame pool; no colour math | `swapchain.cpp:1820-1839` |
| `Frame::CopyFrom` is a raw `vkCmdCopyImage`; no decode/encode or LUT | `swapchain.cpp:270-287` |
| SDR swapchain selects UNORM (`B8G8R8A8Unorm`/`R8G8B8A8Unorm`) + `eSrgbNonlinear` | `swapchain.cpp:864-896` |
| `RecordPresentCommands` uses either `vkCmdBlitImage` (linear filter) or `PresentFilter::Record`; no gamma source | `swapchain.cpp:1422-1605` |
| `PresentFilter` push constants are size, scale, mip level, padding, offset only; downscale/FXAA shaders do no gamma | `swapchain.cpp:450-545`; `src/graphics/host_gpu/shaders/gpu_video_out_downscale.frag`; `gpu_video_out_fxaa.frag` |
| Overlay shader has only `SdrToHdr10` (overlay conversion), no gamma control | `src/graphics/host_gpu/shaders/gpu_video_out_overlay.frag` |
| HDR source is passed through raw when no HDR swapchain; warning only; no tonemap/colour stage | `videoOut.cpp:1284-1295`; `swapchain.cpp:750-754,864-881` |

Consequence: with no `VideoOutAdjustColor` call, `ctx->gamma` remains `1.0f`; nothing in the
host reads it anyway. Default SDR output is raw guest display-referred code values. The
in-game Brightness/Contrast page therefore cannot work through this emulator path.

## 3. Guest static analysis: what the 01.004 eboot imports and contains

### 3.1 Dynamic imports

The guest's NID string table (around `0x9e37191..0x9e37241`) contains the following
`libSceVideoOut` NIDs recognised by `src/libs/libVideoOut.cpp`:

| NID string | Emulator export |
|---|---|
| `Up36PTk687E` | `VideoOutOpen` |
| `uquVH4-Du78` | `VideoOutClose` |
| `HXzjK9yI30k` | `VideoOutAddFlipEvent` |
| `rWUTcKdkUzQ` | `VideoOutGetEventData` |
| `CBiu4mCE1DA` | `VideoOutSetFlipRate` |
| `MTxxrOCeSig` | `VideoOutSetWindowModeMargins` |
| `rKBUtgRrtbk` | `VideoOutRegisterBuffers2` |
| `PjS5uASwcV8` | `VideoOutSetBufferAttribute2` |
| `utPrVdxio-8` | `VideoOutGetOutputStatus` |
| `5tRaBjtdTzY` | `VideoOutVrrPegToFixedRate` |
| `T4ucGB8CsnM` | `VideoOutVrrUnpegFromFixedRate` |

Full-file byte search:

- `DYhhWbJSeRg` (`VideoOutColorSettingsSetGamma`): **0 occurrences**.
- `pv9CI5VC+R0` (`VideoOutAdjustColor`): **0 occurrences**.
- `AdjustColor`, `ColorSettings`, `SetGamma`: **0 occurrences** as strings in the flat.

Static limitation: this establishes absence of a normal import; a runtime dynamic lookup
could compute/resolve a NID without the literal string, but no evidence of that exists and
no `VideoOut: color gamma` log has ever been recorded. Do not assume a call.

### 3.2 Guest calibration / brightness code and settings

Strings and code sites found in the 01.004 flat (all addresses are flat/vaddr):

| Guest string/site | Address | Notes |
|---|---:|---|
| `Brightness` | `0x9284abb` | settings/property name |
| `BrightnessAdjustment` | `0x9217872` (`World...`), `0x92c8f3a` (`Overlay...`) | engine property names |
| `Contrast` | `0x935ddc3` | settings/property name |
| `RENDERFLAGS.enableCalibration` | `0x9470a24` | code refs at `0x609963b`, `0x6099670`, `0x609bb82` |
| `calibration` | `0x93a1ce6` | passed by code at `0x6099628`; function `0x6099610` sets `RENDERFLAGS.enableCalibration=0`; function `0x6099660` sets it `=1` and updates calibration values |
| `ColourCorrection.ColourTransform.brightness` | `0x92f05df` | code ref `0x60996d6` |
| `COLOUR_TRANSFORM_BRIGHTNESS` / `COLOUR_TRANSFORM_CONTRAST` | `0x9311728` / `0x943940f` | code refs `0x714953d` / `0x71495d4` |
| `HdrCalibrationScreen` / `DrawHdrCalibrationScreen` | `0x9484514` / `0x942bd93` | referenced from rendering/reflection metadata (`0x3c56b63`, `0x3c9bc94`, `0x3e1ae15`, `0x3e1d229`) |
| `OutputBrightnessTestEnable` | `0x942bd21` | refs `0x3e19f4c`, `0x3e1c2dd` |
| `UI_RENDER_CALIBRATION`, `UI_Gamma_Reference_Show/Hide`, `UI_Gamma_Update` | `0x91ad827`, `0x91ad80f`, `0x91ad7f7`, `0x932c61c` | UI/engine property names; no direct call-site proof of the boot screen logic |
| `CalibrationScreen` | `0x942bd9a` | metadata string |

All of the `RENDERFLAGS.enableCalibration` / colour-transform references are guest code and
the guest's own property system; none read or write the emulator's `VideoOutConfig::gamma`.
The boot Brightness/Contrast page itself is largely external UI data/resources (the screen
text such as the logo captions is not in `eboot-flat.bin`), so the exact UI-to-render flow
cannot be reconstructed from the flat alone. `docs/media/settings.webp` shows the rendered
page: `BRIGHTNESS` slider, `CONTRAST` slider, colorblind mode, camera flashes, three EA
reference logos. That existing screenshot happens to show `BRIGHTNESS -10%`, `CONTRAST +0%`;
it is not a fresh-profile default reference. The acceptance baseline for this task is
`BRIGHTNESS -0%` on a fresh/restored save.

### 3.3 What the PS5/guest requests during the brightness screen

- **Verified statically:** no import or string for `VideoOutAdjustColor` /
  `VideoOutColorSettingsSetGamma`; no runtime log of either API in the repo/temp logs.
- **Observed in guest code/metadata:** an internal calibration/colour-correction mechanism
  and calibration-screen render settings exist.
- **Not verified:** the exact guest function invoked when the slider moves, whether it
  applies only to the calibration preview or also to gameplay, and whether the saved value is
  a profile preference. This requires a future permitted run with logging/tracing and
  screenshots at fixed slider values. No such runtime result is claimed here.

Therefore the earlier note in `docs/HDR-SDR-COLOR-AUDIT.md` and the `videoOut.cpp:2503`
comment that the boot Brightness/Contrast screen “may call” `VideoOutAdjustColor` should be
treated as an **unverified hypothesis contradicted by the 01.004 import table**.

## 4. Safety assessment for gamma / brightness / contrast

### 4.1 Not safe to implement now as a brightness-screen fix

1. **Wrong layer:** the 01.004 guest does not call the video-out colour export; adding a
   video-out curve cannot change a guest-internal calibration screen and could double-apply
   if a future guest does use both.
2. **No API contract for brightness/contrast:** `VideoOutColorSettings` carries only one
   `float gamma` plus reserved words. There are no brightness/contrast fields in the PS5
   layout modeled here. Inventing offsets/contrast math would be a guess.
3. **Unknown gamma semantics:** PS5 may apply gamma in linear or display-referred domain,
   with `pow(x, gamma)` or `pow(x, 1/gamma)`, possibly as a LUT, and possibly per output
   instead of per handle. No PS5 reference capture or curve is available.
4. **Unknown output-stage interaction:** ordering relative to FXAA/downscale, video-out
   overlay layers, system overlay/ImGui, screenshots, HDR PQ frames, and multiple
   `VideoOutDriver` handles/buses is not specified. HDR passthrough is already unvalidated.
5. **Default-image preservation:** adding a stage to the SDR path can alter pixels even when
   no colour adjustment is requested. The shipped path must stay byte-identical at
   `gamma == 1.0` and when no `VideoOutAdjustColor` call occurs.
6. **Default brightness acceptance:** the game's Brightness screen default must remain
   `BRIGHTNESS -0%` (`CONTRAST +0%`); do not map `-0%`/UI values to a nonzero host curve and
   do not modify guest UI/save data.

### 4.2 Safe approach

- **Default: no pixel-path change.** Keep the SDR UNORM + `eSrgbNonlinear` swapchain, raw
  `CopyFrom`, and current blit/filter path. Correct the misleading comment and document that
  the API is diagnostic/stored only for this guest.
- **If an opt-in implementation is ever needed:** apply only when a caller actually requests
  `gamma != 1.0`, only on SDR frames, with default `1.0f` taking the existing code path
  unchanged; do not add config/env knobs or UI options; do not apply to HDR/PQ frames; log
  the request and keep a way to verify identity.
- **Validation before enabling any curve:** verify the guest request in a run first (log
  `VideoOutAdjustColor` or prove the brightness slider is guest-side). If no guest calls the
  export, do not implement a curve to chase a UI that is handled elsewhere.

## 5. Exact proposed diff (not applied)

### Proposal A — recommended now: comment/doc-only, zero pixel change

This changes no executable behavior. The default SDR path remains exactly as shipped and the
Brightness screen default stays whatever the guest renders (acceptance: `-0%`).

```diff
--- a/src/graphics/presentation/videoOut.cpp
+++ b/src/graphics/presentation/videoOut.cpp
@@ -2502,7 +2502,9 @@ KYTY_SYSV_ABI int VideoOutAdjustColor(int handle, const VideoOutColorSettings* s
-	// The game's boot Brightness/Contrast calibration may call this with gamma != 1.0. The host
-	// presentation path has no video-out gamma/color-adjust stage, so log it (bounded) instead of
-	// silently ignoring the request; default gamma 1.0 keeps output byte-identical.
+	// Diagnostic only. The verified PPSA23566 01.004 eboot does not import this export
+	// (the pv9CI5VC+R0 NID is absent from its import NID table) and no runtime gamma request
+	// has been logged. The host presentation path has no video-out gamma/color-adjust stage;
+	// requests are logged (bounded) and ignored. Gamma 1.0 keeps output byte-identical.
```

Optional follow-up doc edit (outside this file's write scope): in
`docs/HDR-SDR-COLOR-AUDIT.md` replace the statements that the boot calibration “may call”
`VideoOutAdjustColor` with the import-table finding above.

### Proposal B — optional, developer-only gamma pass (NOT recommended to ship yet)

Only for a future build with a confirmed caller and a PS5/curve reference. It preserves
`gamma == 1.0f` by keeping the existing path and existing shader outputs untouched whenever
gamma is identity.

Files and changes:

1. `src/graphics/presentation/presenter.h`: extend the prepare signature with a defaulted
   `float gamma = 1.0f`.
2. `src/graphics/presentation/window/swapchain.cpp` (add `#include <cmath>` if not already
   included):
   - add `float gamma = 1.0f;` to `Presenter::Frame`;
   - set `frame->gamma = gamma;` in `Presenter::PrepareFrame(...)`;
   - keep `PrepareBlankFrame` at `1.0f`;
   - pass `source->gamma` into `PresentFilter::Record(...)`;
   - in `RecordPresentCommands`, when `source->gamma != 1.0f` and the frame is SDR
     (`!source->hdr && !m_hdr_active`), force the fullscreen `PresentFilter` path even for an
     upscale/exact-size blit so gamma is applied; retain the existing `filtered` decision
     when `gamma == 1.0f` (bit-identical default path);
   - replace the unused `uint32_t pad` in `PresentFilter::Constants` with `float gamma` and
     push it to both downscale and FXAA pipelines. FXAA and downscale shaders add
     `float gamma;` in the same layout slot and apply
     `if (gamma != 1.0) color.rgb = pow(clamp(color.rgb, 0.0, 1.0), vec3(gamma));` on the
     final output (also on FXAA's early-return branch).
3. `src/graphics/presentation/videoOut.cpp`: in `FlipQueue::Prepare`, capture
   `float gamma = 1.0f;` under the existing `cfg->mutex` block (`gamma = cfg->gamma;`) and pass
   it to `m_presenter.PrepareFrame(buffer, source_info, hdr, gamma)`. Do not apply it to
   `special`/blank frames or HDR frames unless HDR gamma semantics are independently
   validated.
4. Do **not** add brightness/contrast offsets or change swapchain formats/overlay shaders.
   There is no PS5 API evidence for those fields and adding them would be guessed colour math.

Example diff shape (abridged; compile/test not performed):

```diff
@@ src/graphics/presentation/presenter.h
-	[[nodiscard]] Frame&         PrepareFrame(CommandBuffer& command, const ImageInfo& info,
-	                                         bool hdr = false);
+	[[nodiscard]] Frame&         PrepareFrame(CommandBuffer& command, const ImageInfo& info,
+	                                         bool hdr = false, float gamma = 1.0f);

@@ src/graphics/presentation/window/swapchain.cpp
 	bool          hdr          = false;
 	bool          blank        = false;
+	float         gamma        = 1.0f;

-	frame->hdr   = hdr;
-	frame->blank = false;
+	frame->hdr   = hdr;
+	frame->blank = false;
+	frame->gamma = std::isfinite(gamma) && gamma >= 0.1f && gamma <= 2.0f ? gamma : 1.0f;
...
-	filtered    = fxaa || PresentNeedsFilter(blit_extent, target.extent);
+	const bool gamma_pass = source != nullptr && source->gamma != 1.0f &&
+	                        !source->hdr && !m_hdr_active;
+	filtered    = fxaa || PresentNeedsFilter(blit_extent, target.extent) || gamma_pass;
...
-	m_filter.Record(..., target, fxaa);
+	m_filter.Record(..., target, fxaa, source != nullptr ? source->gamma : 1.0f);

@@ src/graphics/presentation/videoOut.cpp
 	bool                hdr                 = false;
+	float               gamma               = 1.0f;
...
 			hdr                 = Graphics::IsHdrVideoOutPixelFormat(group.attribute.pixel_format);
+			gamma               = cfg->gamma;
...
-		frame = &m_presenter.PrepareFrame(buffer, source_info, hdr);
+		frame = &m_presenter.PrepareFrame(buffer, source_info, hdr, gamma);
```

## 6. Validation plan (for a future permitted build/run; not performed)

### A. Shipped default SDR — hard acceptance gate

1. Use a fresh/restored save profile (backup `_SaveData` outside `<repo>` first) and the
   shipped `jogar.ps1`/wrapper unchanged (no `--hdr`, `--fxaa false`, `KYTY_VIDEO_OUT_FHD=1`).
2. Log must contain `Vulkan presentation: SDR`; no `Vulkan presentation: HDR10 (PQ)`; no
   new `VideoOut: color gamma ...` notice expected with the 01.004 guest; `Error` / `Fatal`
   / `materialize-failed` lines **0**.
3. Reach the boot Brightness page without touching Left/Right. Screenshot must show
   `BRIGHTNESS -0%` and `CONTRAST +0%` (fresh profile). Capture screenshots at the same
   fixed time points as the baseline (menu/legal, Brightness/Contrast, intro cinematic,
   tutorial HUD) to temp files; compare candidate vs shipped baseline with
   `python tools/visual_regression.py --baseline <a.png> --candidate <b.png> --json`
   and ROI luma/RGB/saturation metrics. Acceptance for Proposal A: no pixel delta beyond
   capture noise; no bright-low-saturation/hair anomalies.
4. If a screenshot shows a different saved value, stop and restore the profile; do not
   interpret a saved `-10%` profile as a default regression (`docs/media/settings.webp`
   itself is such a non-default capture).

### B. Brightness/contrast screen check

5. On the same fresh/restored save, capture the default `-0%` screen, then move the
   Brightness slider to min/max in separate throwaway runs (restore save after each). Record:
   - whether the guest's preview/logos change (guest-side path);
   - whether any `VideoOut: color gamma ...` line appears (expected **none** on 01.004);
   - that no saved brightness value changes permanently when the save is restored.
6. Hard fail if default screen is not `-0%`, if any Error/Fatal occurs, or if Proposal A
   changes the screenshot pixels.

### C. Only if Proposal B is built (developer opt-in)

7. Verify a synthetic/patched caller drives `VideoOutAdjustColor` with gamma `1.0` (output
   must be byte-identical to baseline) and `0.5/2.0` (monotonic change, no clipping beyond
   expected, 0 errors). Test SDR only; reject any default-path diff, any FPS regression
   beyond noise, or any HDR/overlay change. Do not enable it for release until a PS5 gamma
   reference/curve confirms direction and domain.

## 7. Open unknowns / limits

- No runtime trace or log of the boot brightness screen exists; the exact guest function
  behind the slider and the preview/render connection cannot be asserted from the flat
  alone, only the absence of the `VideoOutAdjustColor` import and presence of guest internal
  calibration/colour-transform code.
- No PS5 SDR/HDR reference capture exists; gamma exponent domain/direction and any
  brightness/contrast offset formula are unverified.
- The NID import check covers static import strings; a hypothetical runtime-computed NID
  resolution cannot be excluded, but no evidence supports it and no gamma log exists.
- No build or launch was performed, so Proposal B is an untested design sketch only.
