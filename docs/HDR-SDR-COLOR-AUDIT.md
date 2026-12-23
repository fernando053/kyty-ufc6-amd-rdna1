# HDR / SDR / gamma presentation audit

Date: 2026-12-23. Scope: read-only static audit of the color/HDR/gamma gaps reported in
`docs/REA-RENDER-ANALYSIS.md`, `docs/FIDELITY-MAX-PLAN.md` and `docs/BC5-HDR-COLOR-FIX.md`.
Only this document was written. No source/repo/payload edit, no build, no commit/push and no
game launch were performed; no runtime result is claimed below.

- Release repository: `<repo>`
  (HEAD `1c4ad6a` when audited; working tree clean before this file).
- **Status update (2026-12-23):** recommendation R1 was implemented in the launcher: root
  `UFC6-Launcher.exe` (516,608 B, SHA-256
  `7a217b99f1dcb93e0ebb5872bf4651f65c9344841b5f9d4932407242191ad853`) hides/disables the HDR
  toggle, ignores saved `launch.hdr`, strips `--hdr` and passes `--selftest`; see
  `docs/LAUNCHER-HDR-GUARD.md`. Emulator-side R1 diagnostics/tonemap remain unvalidated;
  keep `--hdr` off.
- Source clone: `<source-clone>`
  (HEAD `80253d7` plus one unrelated uncommitted `emulatorConfig.cpp` label-flush override,
  which shifts later line numbers; line refs below are from the current working tree).

## 1. Verdict

1. **Default SDR is structurally correct and should not be "fixed".** The shipped path
   (`--hdr` absent; `jogar.ps1` does not pass it) is raw guest SDR data written into a
   `B8G8R8A8Unorm`/`R8G8B8A8Unorm` swapchain with `VK_COLOR_SPACE_SRGB_NONLINEAR_KHR`.
   sRGB guest video-out frames are viewed/copied raw as UNORM, never sRGB-decoded or
   sRGB-encoded by the presenter. There is no emulator gamma/LUT or color grade. This is the
   standard no-op display-referred SDR presentation: the presentation path does not wash out
   or oversaturate colors. Switching the SDR swapchain to `*_SRGB` or adding an encode/decode
   pass would risk double-encoding and is not recommended.
2. **Default SDR cannot be certified against a PS5 reference here.** There is no PS5 SDR/HDR
   reference capture or colorimetric log in the repository, and no runtime run was allowed in
   this task. Known non-presentation deviations remain: intentional guest hair-glint
   attenuation (`docs/COLOR-SHADER-AUDIT.md:160-168`), narrow-channel sRGB texture fallback
   (`vulkanCommon.cpp:127-131`), UNORM sRGB storage views (`imageView.h:53-58`), and whatever
   Windows/display color processing is active. Those are not the swapchain path.
3. **`--hdr` is passthrough-only and not safe to expose or default.** With an HDR10-capable
   surface it selects `eA2B10G10R10UnormPack32`/`eA2R10G10B10UnormPack32` +
   `VK_COLOR_SPACE_HDR10_ST2084_EXT` and passes guest PQ code values through unchanged. There is
   **no HDR→SDR tonemap**, **no HDR metadata (`vkSetHdrMetadataEXT` is never called)**, and
   **no check that Windows/HDR output is actually enabled**. If the game sends PQ frames while
   the active swapchain is SDR (no HDR10 surface at boot, display HDR toggled off after boot, or
   a driver that advertises HDR10 color space while Windows HDR is off), PQ code values are
   displayed as SDR: ST2084 code ≈0.506 (100-nit SDR white) becomes ~mid-gray, so the image is
   washed/flat and wrong. Only a one-shot warning is logged. HDR on RX 5700 XT / amdvlk 26.12.1
   Windows is **unmeasured** in the project's docs (`FIDELITY-MAX-PLAN.md:427`), so HDR is not
   proven usable on this target.
4. **Video-out gamma is accepted and ignored.** `VideoOutAdjustColor` stores `ctx->gamma` and
   warns when a non-1.0 gamma is requested, but nothing in `src/` reads it. The game's boot
   Brightness/Contrast calibration therefore has no effect on output. Default gamma 1.0 is
   byte-identical. This is a documented limitation, not a config knob.
5. **Lowest-risk fix (code/config): keep the shipped SDR path byte-identical; keep `--hdr`
   off/guarded and remove it from normal launcher exposure until validated on an HDR10 display;
   document the gamma limitation; do not add a guessed gamma or PQ curve.** A PQ→SDR fallback
   shader is the correct follow-up only as a guarded fallback for an otherwise-broken HDR-on-SDR
   state, after validation (see §7).

## 2. Current SDR swapchain and presentation path (verified)

| Fact | Source reference |
|---|---|
| `--hdr` default off; only command line sets config | `src/common/emulatorConfig.h:76`; `src/main.cpp:89,540-541` |
| `Present` calls `swapchain.Create()` at construction, so `IsHdrSupported` is populated before the game queries it | `src/graphics/presentation/window/swapchain.cpp:802-808` |
| SDR format: `eB8G8R8A8Unorm` or `eR8G8B8A8Unorm` + `eSrgbNonlinear`; fallback `R8G8B8A8Unorm`/`eSrgbNonlinear` | `swapchain.cpp:864-896` (`SelectFormat`; SDR search `885-894`) |
| Swapchain create sets `imageFormat`/`imageColorSpace`; format must support `eBlitDst` | `swapchain.cpp:938-950`, check `941-945` |
| Log line `Vulkan presentation: SDR` / `HDR10 (PQ)` | `swapchain.cpp:1016-1021` |
| Guest SDR video-out formats map to `eR8G8B8A8Srgb`, `eB8G8R8A8Srgb`, or 10-bit `A2B10G10R10/A2R10G10B10UnormPack32`; 10-bit SDR and BT.2100 PQ **share the same Vulkan 10-bit UNORM formats** and are distinguished by the guest pixel-format ID | `src/graphics/host_gpu/renderer/image/imageInfo.h:348-371` |
| `PrepareFrame`: incoming `eR8G8B8A8Srgb`/`eB8G8R8A8Srgb` frame format is changed to UNORM for the prepared frame pool | `swapchain.cpp:1820-1839` (`1824-1827`) |
| `Frame::CopyFrom` is a raw `vkCmdCopyImage` (no sRGB decode/encode); `Frame::Configure` recreates the pool image with the requested format | `swapchain.cpp:181-228`, `270-285` |
| `Presenter` blits raw UNORM → UNORM with `vk::Filter::eLinear`; no shader reads/writes color space | `swapchain.cpp:1566-1568`; `PresentFilter::Record` `450-555` |
| Downscale/FXAA mip/downscale filtering operates on encoded SDR values (normal gamma-space filtering; no decode) | `swapchain.cpp:324-376`; `gpu_video_out_downscale.frag`, `gpu_video_out_fxaa.frag` |
| `VideoOutGetOutputStatus`: `dynamicRange = hdr_allowed && IsHdrSupported() ? 2 : 1`; `IsHdrSupported` requires `--hdr` + HDR10 surface candidate | `src/graphics/presentation/videoOut.cpp:2265-2293`; `swapchain.cpp:867-875,749` |
| Shipped `jogar.ps1` passes `--fxaa false`, no `--hdr`, and sets `KYTY_VIDEO_OUT_FHD=1` | `jogar.ps1:211,291-297` |

### Why default SDR is not washed/oversaturated by the presenter

- The guest SDR buffer is already display-referred sRGB (or 10-bit SDR). The presenter stores and
  presents the encoded bytes unchanged in a UNORM swapchain whose color space tells the OS/display
  "these are sRGB-nonlinear values". It does not decode to linear and does not encode again.
- The `PrepareFrame` sRGB→UNORM format change (`swapchain.cpp:1824-1827`) is the key safeguard: the
  prepared frame image is UNORM, so the linear blit/sampling path (`PresentFilter`, `blitImage`)
  treats values as raw encoded values. If it remained `*Srgb`, sampling would hardware-decode sRGB
  and write decoded values into the swapchain (dark/wrong contrast).
- `VideoOutAdjustColor` gamma is not applied (`ctx->gamma` has no reader), so the emulator adds no
  hold/contrast/gamma shift. In-game brightness/contrast calibration being ineffective is the
  only gamma-related behavior; it is not evidence that the base SDR image is washed.

### Residual SDR color caveats (not the swapchain)

- Intentional guest-shader color deviation: `5429ea1e` hair glint ×0.25 and R lobe ×0.5 for all
  hair/beards; documented as "not PS5/translation-faithful colour" in
  `docs/COLOR-SHADER-AUDIT.md:160-168`.
- Narrow sRGB texture formats (`k8Srgb`, `k8_8Srgb`) fall back to `R8Unorm`/`R8G8Unorm` and bypass
  hardware sRGB decode (`vulkanCommon.cpp:127-131`); sRGB storage views use UNORM
  (`imageView.h:53-58`). These can affect texture gamma/saturation if such textures are used, but
  are texture-side paths, not the output swapchain; changing them is higher risk and out of scope
  for this fix.
- OS/AMD driver/display color management is outside the emulator; HDR/color profiles can alter
  perceived output while SDR PNG captures stay unchanged.

## 3. HDR10 / PQ path and gaps

| Fact | Source reference |
|---|---|
| `VK_EXT_swapchain_colorspace` instance extension requested only when `--hdr` and offered by driver | `src/graphics/presentation/window/vulkanWindow.cpp:1437-1442` |
| HDR candidate requires `eHdr10St2084EXT` + one of the two 10-bit UNORM formats + optimal `eBlitDst` | `swapchain.cpp:867-874`; `src/graphics/host_gpu/vulkanCommon.h:31-37` |
| `m_hdr_supported = HdrEnabled() && candidate_found`; `m_hdr_active = m_hdr_requested && IsHdrSupported()`; `--hdr` without candidate logs `HDR10 surface unavailable; using SDR output` and stays SDR | `swapchain.cpp:874-881` |
| `SetHdr` changes state when main frame `hdr` differs; `Present` recreates the swapchain on a change (`RecoverSwapchain`), and `frames.SetFormat` is updated | `swapchain.cpp:750-754,1929-1975,810-815` |
| HDR video-out format IDs are `0x8100070422000000` / `0x8100070400000000`, detected by `IsHdrVideoOutPixelFormat` | `imageInfo.h:348-357`; `videoOut.cpp:1270` |
| Guest PQ frames are prepared in `A2B10G10R10/A2R10G10B10UnormPack32` and presented raw; no tonemap shader exists in the main path | `swapchain.cpp:1820-1839,1566-1568`; only `SdrToHdr10` exists in `gpu_video_out_overlay.frag:5-18` |
| On HDR source with no HDR support, one-shot warning; pixels still shown as SDR | `videoOut.cpp:1285-1292` |
| Overlays (video-out layer/UI and ImGui/system overlay) are SDR→HDR10 converted only when target is HDR; `SdrToHdr10` maps SDR to BT.2020 PQ with **250-nit reference white** | `swapchain.cpp:1245-1247`; `gpu_video_out_overlay.frag:5-17`; `CMakeLists.txt:436-437`; `systemOverlay.cpp:1023-1027` |
| No HDR metadata is set: `VK_EXT_hdr_metadata` is added only when `FrameGen::Loaded()`; `set_hdr_metadata` is only assigned a pointer, never called | `vulkanWindow.cpp:1921-1929`; `src/graphics/host_gpu/renderer/frameGen.cpp:57,728` (no call site in `src/`) |
| Debug screenshots in HDR mode are raw PQ quantized to 8-bit (`10-bit >> 2`), not PQ→SDR converted | `swapchain.cpp:680-719,1401-1424` |

### Failure modes (static)

1. **`--hdr` requested, no HDR10 surface** → `m_hdr_supported` false, `VideoOutGetOutputStatus`
   reports `dynamicRange=1`; game should stay SDR. If the title still submits PQ pixel formats,
   the warning fires once and raw PQ is blitted to 8-bit SDR UNORM: wrong tone/contrast
   (washed/flat). Current code only warns.
2. **HDR10 surface offered, but HDR output is not actually active** → the code never queries
   Windows HDR/display state; it trusts the surface format list. If the driver advertises
   `eHdr10St2084EXT` while Windows HDR is off, the game is told `dynamicRange=2` and PQ is shown as
   SDR. This conditional driver behavior is not verified on RX 5700 XT / amdvlk 26.12.1 here.
3. **HDR→SDR transition after boot** (Windows HDR off, display switch, swapchain recreation loses
   HDR format) → `m_hdr_supported` is recomputed false on recreate; the game already sends PQ,
   warning is one-shot, output becomes PQ-as-SDR until restart. No fallback tonemap exists.
4. **Missing HDR metadata** → no mastering display color volume/MaxCLL/MaxFALL is sent to Windows;
   HDR tone mapping/gamut depends on compositor defaults and can differ from PS5 mastering.
5. **Overlay calibration mismatch** → overlays are converted with 250-nit white
   (`gpu_video_out_overlay.frag:10-17`); the game's PQ reference white/mastering is assumed, not
   verified. Brightness ordering between game and overlays is unvalidated.
6. **Format toggling lifecycle** → every change of `main_frame->hdr` forces a synchronous
   swapchain recreation (`RecoverSwapchain`); HDR/SDR mode transitions recreate the swapchain and
   dependent pipelines. No crash was proven by reading, but this path is unvalidated with HDR
   formats on RDNA1 Windows.

### Usability on RX 5700 XT / RDNA1 Windows

- Project test platform: RX 5700 XT (RDNA1, gfx1010) with amdvlk 26.12.1 on Windows
  (`README.md:46`, `docs/KNOWN_ISSUES.md:9-10`); AMD proprietary is also listed as supported
  (`README.md:91`) and present-mode workaround checks it (`swapchain.cpp:966-969`,
  `portability.cpp:390-393`).
- No repository log or result shows `Vulkan presentation: HDR10 (PQ)`; `docs/FIDELITY-MAX-PLAN.md`
  explicitly records HDR as untested/unmeasured (`:390`, `:427`) and says not to use `--hdr` on an
  SDR display (`:317`), with "no SDR fallback tonemap" (`:412`).
- `CHANGELOG.md:78` says "validated gamma/HDR diagnostics", but that refers to the diagnostic
  warning/validation edits (BC5-HDR-COLOR-FIX §4), not a measured HDR output validation. No
  runtime evidence accompanies it.
- **Verdict:** HDR is usable only conditionally if the driver exposes an HDR10 ST2084 surface
  while Windows HDR is genuinely on and the game sends PQ; it is **not validated on this target**
  and **not safe as a default/user-facing toggle**. Risk is primarily wrong (washed) color and
  unvalidated swapchain recreation, not a proven crash.

## 4. Video-out gamma / color settings behavior

| Fact | Source reference |
|---|---|
| `VideoOutColorSettings` has only `float gamma = 1.0f` + `reserved[3]`; no brightness/contrast fields are modeled | `videoOut.cpp:174-178` |
| `VideoOutConfig::gamma` defaults to `1.0f` | `videoOut.cpp:215` |
| Only exports: `VideoOutColorSettingsSetGamma` and `VideoOutAdjustColor` | `src/libs/libVideoOut.cpp:49-50`; `videoOut.h:111-112` |
| Setter validates finite + `0.1..2.0` and writes `settings->gamma` | `videoOut.cpp:2462-2475` |
| `VideoOutAdjustColor` validates handle/struct/gamma, stores `ctx->gamma` under mutex, logs at most 8 notices when gamma changes to non-1.0 | `videoOut.cpp:2477-2515` |
| No consumer: grep for `gamma` across `src/` finds only these definitions/setter/storage/log/export; none in `swapchain.cpp`, shaders or presenter | verified read-only grep (no production reader) |

Game-facing behavior: the title can build a `VideoOutColorSettings` via the exported setter and
submit it with `VideoOutAdjustColor` (the emulator comment notes the boot Brightness/Contrast
calibration may call it, `videoOut.cpp:2503`). Any value in `0.1..2.0` is accepted and stored;
non-1.0 produces the bounded notice `VideoOut: color gamma ... requested ... not applied ...
(output pixels unchanged)`, and output stays identical. No repo doc/log reports an actual game
gamma request; the notice is the runtime diagnostic to look for. Consequence: the in-game
brightness/contrast calibration screen cannot change output gamma, and the base SDR image keeps
default gamma 1.0. This is a missing adjustment, not a wash/oversaturation bug; the correct PS5
curve direction (`pow(x, gamma)` vs `pow(x, 1/gamma)`, encoded vs linear, per-handle vs global) is
unverified and must not be guessed.

## 5. Emulator flags relevant to color/HDR

| Flag | Default / shipped | Code path | Color/HDR effect |
|---|---|---|---|
| `--hdr` | config default `false` (`emulatorConfig.h:76`); `jogar.ps1` does **not** pass it; parsed `main.cpp:89,540-541` | Enables `VK_EXT_swapchain_colorspace` (`vulkanWindow.cpp:1437-1442`), gates HDR candidate (`swapchain.cpp:867-875`), gates `dynamicRange=2` (`videoOut.cpp:2292`) | Passthrough HDR10 PQ only; no tonemap/fallback, no metadata, no OS HDR check. Keep off/guarded. Launcher HDR toggle (per `FIDELITY-MAX-PLAN.md:86,110`) is the only normal path that passes it; disable/hide until validated. |
| `--fxaa` | config default `false` (`emulatorConfig.h:120`); `jogar.ps1:292` passes `false`; parsed `main.cpp:154-155,903-905` | `swapchain.cpp:1485-1487` selects FXAA when enabled; `PresentFilter::Record` builds `GPU_VIDEO_OUT_FXAA_SPV` for swapchain format (`swapchain.cpp:450-555`) | Single fullscreen pass on encoded code values; no color-space conversion. On SDR it only spatial-blurs/AA (and replaces the downscale filter when both apply); on HDR PQ it would filter PQ code values (not linear light). Keep `false`; it is not a color fix. |
| `--gpu-timestamp-scale` | config default 100 (`emulatorConfig.h:112`); CLI accepts 25–1000 (`main.cpp:834-845`); F2/settings runtime clamp 25–200 (`emulatorConfig.cpp:286-295`); `jogar.ps1:296` passes 50 | Scales guest-observed GPU timestamp (`graphics/guest_gpu/graphicsRun.cpp:659-667`); game-patch `gpu_timestamp_scale` also feeds it (`loader/gamePatch.cpp:1346-1356`) | No swapchain/gamma/HDR effect. Indirectly changes guest timing/dynamic-resolution decisions (if the game's dynamic resolution responds, internal render resolution can change, affecting perceived sharpness/detail but not color). Keep 50 as shipped for default behavior. |

## 6. Evidence available in docs (no fabricated results)

- `docs/REA-RENDER-ANALYSIS.md:481-505` describes the same SDR/HDR structure (`SelectFormat`,
  UNORM + `eSrgbNonlinear`, no host HDR→SDR tonemap, warning) and `:658-665` recommends only a
  display-dependent HDR/sRGB review if color issues appear.
- `docs/FIDELITY-MAX-PLAN.md:110-120,203-204,212,390,411-415,427` records gamma unused, HDR
  untested/unmeasured on this hardware, no tonemap, and says never enable `--hdr` on SDR.
- `docs/BC5-HDR-COLOR-FIX.md:76-114,444-465` documents the diagnostic changes already applied
  (gamma warning, HDR warning text, range/finite checks); it explicitly says no gamma curve or
  HDR→SDR tonemap was implemented. Its runtime integration notes report 0 errors, tutorial
  ~59.5–59.6 fps and `visual_guard` exit 0, but no HDR display test or gamma-request log result.
- `docs/FIDELITY-MAX-PLAN.md:214-236` has a PIL metric methodology (mean luma, p1/p5/p50/p95/p99,
  RGB means, mean saturation/colorful ratio) usable for the validation plan below; those
  numbers are scene captures, not a PS5 color reference.
- No PS5 reference capture, HDR-enabled run log, `Vulkan presentation: HDR10 (PQ)` line, or
  `VideoOut: color gamma ...` log line exists in the repository (`docs/` / logs). Therefore this
  audit does not claim measured SDR-vs-PS5 color error or measured HDR output quality.

## 7. Risk-ranked recommendations

### R0 — Zero-risk docs/shipping default (do now; no pixel change)

- Keep shipped `jogar.ps1` args/env unchanged: no `--hdr`, `--fxaa false`,
  `--gpu-timestamp-scale 50`, `KYTY_VIDEO_OUT_FHD=1`. Default SDR path needs no color edit.
- Document in user-facing docs (follow-up outside this file's write scope):
  - SDR output is raw guest display-referred sRGB into UNORM/`eSrgbNonlinear`; the emulator does
    not tone-map or color-grade.
  - In-game brightness/contrast calibration gamma is accepted but not applied
    (`ctx->gamma` unused); the screen cannot change output gamma.
  - HDR is experimental passthrough: requires HDR10 display + Windows HDR enabled + driver
    HDR10 surface + `Vulkan presentation: HDR10 (PQ)` log; do not use `--hdr` on SDR, no SDR
    fallback tonemap exists; HDR is unmeasured on the tested RX 5700 XT/amdvlk 26.12.1 setup.
  - Do not attempt to "fix" SDR by changing swapchain to `_SRGB` or adding a gamma curve blindly.
- Disable/hide the launcher HDR toggle (or mark experimental and warn) until HDR validation on an
  HDR10 display passes; it is currently the easiest way for a user to hit washed PQ output.

### R1 — Lowest-risk code guard for `--hdr` (small, fail-closed; not applied here)

Concrete, low-risk changes to consider after this audit (no color math):

1. In `Swapchain::SelectFormat` (`swapchain.cpp:864-896`) when `Config::HdrEnabled()`: log a
   one-time diagnostic of the offered surface formats/color spaces and whether the HDR10
   candidate was found, plus confirm `VK_EXT_swapchain_colorspace` was actually enabled at
   instance creation (`vulkanWindow.cpp:1437-1442`). This makes the existing `VK_EXT_hdr_metadata`
   absence and HDR capability auditable from logs without changing selection.
2. In `VideoOutGetOutputStatus` (`videoOut.cpp:2265-2293`), log once the computed
   `dynamicRange` along with `hdr_allowed` and `IsHdrSupported` so a game run proves whether the
   guest was told SDR (`1`) or HDR (`2`).
3. In `FlipQueue::Prepare` (`videoOut.cpp:1285-1292`), keep the warning but make it state-change
   driven (warn again if HDR-on-SDR recurs after a swapchain recreation / mode change), or at
   minimum include the active swapchain format. Do not silently present PQ on SDR.
4. Keep `m_hdr_supported` fail-closed: only `Config::HdrEnabled()` + a real `eHdr10St2084EXT`
   candidate with blit support; never report `dynamicRange=2` from `--hdr` alone. (Already true
   in this code; preserve it and add the log above.)
5. In `main.cpp` help/usage (`main.cpp:89`) label `--hdr` experimental/unsupported-on-SDR until
   Stage 6 validation exists; do not add it to `jogar.ps1`.

### R2 — Medium risk (only if HDR remains user-exposed): PQ→SDR fallback tonemap

Implement only as a **fallback when `frame.hdr && !m_hdr_active`** (HDR source on SDR target);
keep SDR→SDR and HDR→HDR paths bit-identical/passthrough. Required pieces:

- Normalize guest BT.2100 PQ 10-bit codes to `[0,1]`, apply ST2084 inverse EOTF to linear light
  (nits), map BT.2020 → BT.709 primaries, tone-map with a chosen SDR reference white (e.g.,
  100-nit or 203-nit) and highlight rolloff, then sRGB-encode into the UNORM swapchain (because
  `eSrgbNonlinear` expects encoded values).
- Reuse the existing `PresentFilter`/fullscreen-pipeline infrastructure but add a dedicated
  tonemap shader/pipeline for the fallback; do not insert it into the HDR10 passthrough or SDR
  path. Add diagnostics (one-time log when fallback is taken, source/target formats).
- Validate before enabling: PQ code 0.508 (100 nits) should output SDR near white (not mid-gray);
  black/white ramp monotonic; BT.709 color bars/gamut check; no HDR10 path regression
  (bit-exact passthrough check); no SDR regression. If no PS5/reference HDR capture is available,
  treat as an approximation and keep it only for the broken fallback state, not as a claimed
  PS5-faithful conversion.
- Do **not** guess a gamma curve in the same change; see R3.

### R3 — Medium risk: gamma support (`VideoOutAdjustColor`)

Only after capturing the game's boot Brightness/Contrast behavior and verifying PS5 curve
direction: snapshot `ctx->gamma` into the presentation path (push constant or per-frame copy),
apply `pow`-based curve only when `gamma != 1.0f` in the SDR output stage, keep gamma `1.0`
byte-identical, and decide separately whether it applies to HDR/PQ passthrough (unknown, do not
assume). Until then, the correct action is documentation and the runtime notice, not a guessed
LUT. Adding a config/env knob is unnecessary and risks masking the missing game API behavior.

### R4 — Low-priority, only if HDR is ever supported: metadata/overlay calibration

- Set HDR metadata via `VK_EXT_hdr_metadata` (`vkSetHdrMetadataEXT`) for the HDR10 swapchain, or
  explicitly document that Windows compositor defaults are used. Request the extension for the
  normal swapchain, not only `FrameGen::Loaded()` (`vulkanWindow.cpp:1921-1929`).
- Revisit `SdrToHdr10`'s 250-nit overlay white (`gpu_video_out_overlay.frag:10-17`) against the
  game's actual PQ mastering/reference white once measurable on HDR hardware.

### R5 — Do not touch without evidence

- Do not change SDR swapchain UNORM/`eSrgbNonlinear`.
- Do not add sRGB decode/encode around the blit.
- Do not touch narrow sRGB texture fallback (`vulkanCommon.cpp:127-131`) or sRGB storage views
  (`imageView.h:53-58`) as part of this fix; they are broad texture-side behavior changes.
- Do not enable `--fxaa true` or change `--gpu-timestamp-scale` as a color fix; neither targets
  gamma/HDR.

## 8. Validation plan (for a later permitted build/run; not performed here)

No game launch, build or screenshot capture was performed by this audit. When a run is allowed:

### A. Shipped SDR default (must remain the baseline)

1. Run shipped `jogar.ps1` unchanged (no `--hdr`) on RX 5700 XT/amdvlk 26.12.1; parse the new log:
   - expect `Vulkan presentation: SDR`; no `Vulkan presentation: HDR10 (PQ)`; no `color gamma`
     notice at default calibration (if the game requests non-1.0, expect at most 8 bounded
     `VideoOut: color gamma ... not applied` lines and identical pixels).
   - count `Error` / `Fatal` / `materialize-failed` = **0** (project convention used in
     `docs/FIDELITY-AB.md` and live validation docs).
2. Capture fixed-scene screenshots with the existing PrintWindow method (tutorial HUD around
   242/248 s or menu + brightness screen) outside `<repo>`. Choose ROIs excluding HUD/overlay:
   e.g., skin/uniform/hair crop, arena dark corner, saturated UI/menu swatch, white/gray patch.
   Compare candidate vs shipped baseline using:
   - `python tools/visual_regression.py --baseline <a.png> --candidate <b.png> --json`
     (pixel delta/mean abs diff + bright low-saturation heuristic; `--hair-check` for hair ROI);
   - PIL ROI metrics (same method as `FIDELITY-MAX-PLAN.md:214-236`): mean/median luma, p1/p5/
     p95/p99 luma, per-channel R/G/B means, saturation and colorful ratio. For a no-pixel-change
     guard/docs change expect delta ≈ 0 (within PrintWindow/scene drift); a color-path change
     must show no ROI luma/chroma regression and no new bright-low-saturation anomaly.
   - Because open-loop captures can drift between runs/cameras, compare same scene/time and
     prefer self A/B on the same build before/after to prove bit-identical SDR output.
3. Sanity: capture a known sRGB gray ramp/colorbar scene if available (or game menu swatches) and
   verify SDR white/black/primaries are not clipped/shifted after any change.

### B. Gamma diagnostic (no curve expected to be applied)

4. Visit the game's boot Brightness/Contrast calibration screen and move the in-game slider.
   Log should show `VideoOut: color gamma <value> requested on handle <n>; ... not applied`
   (≤8 lines); screenshots/ROI metrics should remain **unchanged** (proving the current known
   limitation). If no such log line appears, the game does not use `VideoOutAdjustColor` in that
   screen on this build; record that and do not add gamma code from assumption.

### C. HDR guard / HDR hardware (only when an HDR10 display is available)

5. **Negative test (SDR display or Windows HDR off) with `--hdr`:**
   - Expect `HDR10 surface unavailable; using SDR output` (if driver offers no HDR10 surface),
     `Vulkan presentation: SDR`, and `dynamicRange=1` from the added diagnostic.
   - Confirm the game stays SDR; if the game nevertheless sends a PQ pixel format, expect the
     one-shot `HDR video-out source pixel_format=...` warning. With current code this is the
     washed-PQ failure; with R2 guard it must show the fallback result/no washed PQ instead.
   - Do not ship any HDR change unless this negative path is explicitly handled or disabled.
6. **Positive test (HDR10 display + Windows HDR enabled + driver offers `eHdr10St2084EXT`):
   only if explicitly permitted:**
   - Run SDR (`--hdr` absent) vs HDR (`--hdr`) pair on the same scene/config. Log must show
     `Vulkan presentation: HDR10 (PQ)` for the HDR run (note first swapchain creation may log
     `SDR` before the first HDR frame and then recreate to HDR; confirm recreation/`Recovering
     Vulkan swapchain` if present), 0 Error/Fatal.
   - Inspect on-screen (or photograph) rather than judging only the PNG: `PrintWindow` captures
     in HDR mode are raw PQ values quantized by `ConvertSwapchainToRgb` (`swapchain.cpp:701-718`)
     and will look wrong as SDR PNGs. If offline analysis is needed, convert PQ→SDR with a
     documented formula before computing luma/chroma ROI; compare SDR vs converted-HDR for
     washed/flat/oversaturated output, black level, white clipping, and overlay-vs-game
     brightness.
   - Performance gate from `FIDELITY-MAX-PLAN.md:390`: no HDR fps loss >1.5 fps vs SDR on the
     same scene/cache; record host drift; reject if any washed/incorrect tone or new errors.
7. **HDR/SDR transition test (only after R2 fallback exists):** start in HDR, toggle Windows HDR
   off or switch display mode mid-run; ensure swapchain recreation succeeds, log states the
   fallback/SDR state, output remains usable (no persistent washed PQ), 0 errors. Without R2,
   document this as known broken and keep HDR disabled.

### D. Flags sanity

8. `--fxaa true` optional A/B only if requested: expect edge softening/local blend changes in
   ROI diffs, no global luma/chroma conversion; keep `--fxaa false` for shipped color fidelity.
9. `--gpu-timestamp-scale 50` (shipped) vs default 100: only timing/dynamic-resolution effects;
   color ROI metrics should be unchanged for the same fixed-resolution scene. Do not use it as a
   color/HDR knob.

## 9. Open unknowns / limits

- No runtime trace exists in the repo of the Vulkan surface format/color-space list on RX 5700 XT
  with amdvlk 26.12.1 (or AMD proprietary) under Windows HDR on/off; whether HDR10 ST2084 is
  advertised independently of Windows HDR is unverified.
- No PS5 SDR or HDR reference capture/mastering metadata is present; "correct vs PS5" cannot be
  quantified here. The SDR conclusion is limited to the host presentation path being a neutral
  raw pass-through; guest shader deviations and display processing remain.
- Whether and with what value the game calls `VideoOutAdjustColor` is not documented in repo
  logs; the exact PS5 gamma curve and whether it applies to PQ output are unverified.
- HDR10 metadata defaults, overlay 250-nit calibration and PQ→SDR fallback appearance require
  real HDR hardware/display inspection; no such run was permitted or performed.
