# MVFG (motion-vector frame generation) research and port assessment

Date: 2026-12-23. Scope: assess the MVFG frame generator from LumeGX/Larp-Navi and the PS5
`ps5-mvfg`/`ps5-fgng` tree against this UFC 6 KytyPS5 AMD/RDNA1 tree. No source was changed, no
build was run and no game was launched for this report.

## 1. Evidence baseline and one important scope correction

The release repository has no `src/` directory; the Kyty source patch and rebuild notes are in
`source/README.md` (patched tree `920159fcf3ad4c987c8c5da70b2c2af5c6e0940d`). For line-level
comparison this report inspected the working source checkout at
`<source-clone>` (HEAD `920159f`). That
checkout has uncommitted source-stage `docs/FSR-FG-FIX.md` changes in four files
(`frameGen.cpp/.h`, `vulkanWindow.cpp`, `gamePatch.cpp`); the shipped
`source/kytyps5-ufc6-rdna1.patch` does not contain `KYTY_FRAMEGEN_ASYNC` or
`ApplyFrameGenPaceCap` (grep of the patch). Those changes are useful design input, but are not
shipped v1.3.4 behavior.

Reference revisions used:

| Reference | Revision | Notes |
|---|---|---|
| LumeGX-RDNA1 (`gabztoo/LumeGX-RDNA1`) | `89317f5fde62886c668bd8527d8a46e462461242` | Local clone `%TEMP%/lumegx-ref`; GPL-3.0-or-later. |
| Larp-Navi (`kazin1898/Larp-Navi`) | `4cfc938ce857bb5db2147c8e09ee4d8342c215c4` | Local clone `%TEMP%/larp-navi-ref`; GPL-3.0-or-later. |
| MVFG original addition | `8f9b63f9fe2ff27cde999b088d75d50dd7e568cf` | Larp-Navi commit "Add MVFG, a motion-vector frame generator for any GPU" (2026-12-05). |
| ps5-fgng (formerly `Swordpdf/ps5-mvfg`) | `d0417f5a06980b3cebbaa4f03237d4f064930f72` | Local clone `%TEMP%/ps5-mvfg-ref`; GitHub redirects `Swordpdf/ps5-mvfg` to `Swordpdf/ps5-fgng`; GPL-3.0-or-later. |

`larpcity/larp` and `gamingwithhomie/larp` returned GitHub HTTP 451 (DMCA-blocked) when checked
on 2026-12-23, so they were not inspected; LumeGX credits them as upstream/credit sources for
other work, and credits Larp-Navi specifically for MVFG.

**Title mismatch:** all three MVFG implementations are for **GTA 6**, not UFC 6. Larp-Navi
identifies GTA 6 shaders and launcher features; LumeGX is an Xbox/Windows compatibility layer for
the GTA 6 title (GTA keys, vehicle/car fixes, police lights, minimap etc.). ps5-fgng's game
profile is `games/gta6` and its docs describe GTA 6 UI/car rules. The generic motion-field
algorithm is title-agnostic, but its concrete thresholds, UI rules and test numbers were tuned on
that title and are not evidence for UFC 6. The LumeGX launcher screenshot showing MVFG 2x/3x/4x on
an RX 5700 XT is also for that title.

## 2. License blocker for direct copying

This project is GPL-2.0 (`LICENSE.txt:1-3`, `README.md:133`; `source/README.md:1`). LumeGX,
Larp-Navi and ps5-fgng are GPL-3.0-or-later (LumeGX `Cargo.toml` workspace license / `NOTICE:1-8`;
Larp-Navi `LICENSE`; ps5-fgng `README.md:98-100`). GPLv2-only and GPLv3 material cannot simply be
combined into one work. Therefore the reference implementations can be **studied** and their
algorithm can be independently reimplemented, but copying their shader/Rust code into this GPL-2.0
tree needs a licensing decision (relicense, permission/dual license, or clean-room implementation).
This report does not give legal advice; it flags the issue as a first-order project risk.

## 3. Where MVFG lives and what it depends on

### 3.1 LumeGX-RDNA1 (the simplest portable reference)

- Algorithm: [`crates/larp-gpu/src/mvfg.rs:1-17`](https://github.com/gabztoo/LumeGX-RDNA1/blob/89317f5fde62886c668bd8527d8a46e462461242/crates/larp-gpu/src/mvfg.rs#L1-L17)
  and [`crates/larp-gpu/src/mvfg.hlsl:1-11`](https://github.com/gabztoo/LumeGX-RDNA1/blob/89317f5fde62886c668bd8527d8a46e462461242/crates/larp-gpu/src/mvfg.hlsl#L1-L11).
  It credits Larp-Navi/Yve, commit `8f9b63f`. It is explicitly "neither vendor's runtime" and
  generates 1 to 3 frames per title frame (2x to 4x): `mvfg.rs:1-3`, `MOST = 3` at `mvfg.rs:29-33`.
- Integration with the layer's common pacer/presenter and input copies:
  [`dlssfg.rs:2367-2382`](https://github.com/gabztoo/LumeGX-RDNA1/blob/89317f5fde62886c668bd8527d8a46e462461242/crates/larp-gpu/src/dlssfg.rs#L2367-L2382)
  (`Of::Mvfg`), generator selection/default
  [`dlssfg.rs:209-248`](https://github.com/gabztoo/LumeGX-RDNA1/blob/89317f5fde62886c668bd8527d8a46e462461242/crates/larp-gpu/src/dlssfg.rs#L209-L248),
  input copy of depth/MVs
  [`dlssfg.rs:943-998`](https://github.com/gabztoo/LumeGX-RDNA1/blob/89317f5fde62886c668bd8527d8a46e462461242/crates/larp-gpu/src/dlssfg.rs#L943-L998).
- Configuration: `LARP_FRAME_GENERATION` (`off/2x/3x/4x`) and `LARP_FRAME_GENERATOR`
  (`dlss/fsr/mvfg`) in
  [`larp-game/src/settings.rs:435-454`](https://github.com/gabztoo/LumeGX-RDNA1/blob/89317f5fde62886c668bd8527d8a46e462461242/crates/larp-game/src/settings.rs#L435-L454);
  documented in
  [`docs/environment-variables.md:143-150`](https://github.com/gabztoo/LumeGX-RDNA1/blob/89317f5fde62886c668bd8527d8a46e462461242/docs/environment-variables.md#L143-L150)
  and `LARP_MVFG_OFF` at
  [`docs/environment-variables.md:364`](https://github.com/gabztoo/LumeGX-RDNA1/blob/89317f5fde62886c668bd8527d8a46e462461242/docs/environment-variables.md#L364).
- Pacing/presentation: [`fgpace.rs:50-91`](https://github.com/gabztoo/LumeGX-RDNA1/blob/89317f5fde62886c668bd8527d8a46e462461242/crates/larp-gpu/src/fgpace.rs#L50-L91),
  [`fgpace.rs:176-303`](https://github.com/gabztoo/LumeGX-RDNA1/blob/89317f5fde62886c668bd8527d8a46e462461242/crates/larp-gpu/src/fgpace.rs#L176-L303),
  `LARP_SWAP_BUFFERS` in
  [`host.rs:15783-15804`](https://github.com/gabztoo/LumeGX-RDNA1/blob/89317f5fde62886c668bd8527d8a46e462461242/crates/larp-gpu/src/host.rs#L15783-L15804).
- **Dependency verdict:** `mvfg.rs` uses `windows::Win32::Graphics::Direct3D12` and DXGI types
  (`mvfg.rs:22-23`), compiles SM 5.1 HLSL with `D3DCompile` per pass (`mvfg.rs:217-231`), and
  records D3D12 root constants/UAVs (`mvfg.rs:562-620`). The *shader algorithm* has no Windows or
  vendor DLL dependency; the *host plumbing* is D3D12-only.

### 3.2 Larp-Navi (newer MVFG, still D3D12/HLSL)

- Same algorithm, extended to 1..5 generated frames (2x..6x): `MOST = 5` and `LEVELS = 6` at
  [`mvfg.rs:33-60`](https://github.com/kazin1898/Larp-Navi/blob/4cfc938ce857bb5db2147c8e09ee4d8342c215c4/crates/larp-gpu/src/mvfg.rs#L33-L60).
- Adds a deterministic scatter tie-break pass (`PASS == 8`, unique linear source index) and active
  mip bounds: [`mvfg.hlsl:172-214`](https://github.com/kazin1898/Larp-Navi/blob/4cfc938ce857bb5db2147c8e09ee4d8342c215c4/crates/larp-gpu/src/mvfg.hlsl#L172-L214),
  [`mvfg.hlsl:216-260`](https://github.com/kazin1898/Larp-Navi/blob/4cfc938ce857bb5db2147c8e09ee4d8342c215c4/crates/larp-gpu/src/mvfg.hlsl#L216-L260);
  3x–6x loop at [`mvfg.rs:588-620`](https://github.com/kazin1898/Larp-Navi/blob/4cfc938ce857bb5db2147c8e09ee4d8342c215c4/crates/larp-gpu/src/mvfg.rs#L588-L620).
  The release notes call this "MVFG anti-flicker": [`README.en.md:28-31`](https://github.com/kazin1898/Larp-Navi/blob/4cfc938ce857bb5db2147c8e09ee4d8342c215c4/README.en.md#L28-L31).
- Adds HUDless/interface restoration: `mvfg::Frame` is given the title picture without interface
  (`dlssfg.rs:2689-2712`), generated outputs are passed through `mvfg::interface`
  ([`mvfg.rs:652-723`](https://github.com/kazin1898/Larp-Navi/blob/4cfc938ce857bb5db2147c8e09ee4d8342c215c4/crates/larp-gpu/src/mvfg.rs#L652-L723)),
  and shader `PASS == 7` blends the interface back unmoved
  ([`mvfg.hlsl:532-550`](https://github.com/kazin1898/Larp-Navi/blob/4cfc938ce857bb5db2147c8e09ee4d8342c215c4/crates/larp-gpu/src/mvfg.hlsl#L532-L550)).
  Related env `LARP_FG_HUDLESS` is documented at
  [`docs/environment-variables.md:92`](https://github.com/kazin1898/Larp-Navi/blob/4cfc938ce857bb5db2147c8e09ee4d8342c215c4/docs/environment-variables.md#L92).
- Still D3D12/HLSL: imports at `mvfg.rs:22-24`, pipeline creation at `mvfg.rs:237-253`, D3D12
  state/descriptors in `mvfg.rs:503-620`. There is no Vulkan shader or Vulkan host path.

### 3.3 ps5-fgng (the original GLSL/Vulkan-ish shader reference)

- Repository history: `Swordpdf/ps5-mvfg` up to v0.9 was rewritten as `ps5-fgng`; README says so
  at `README.md:89-94` (`ps5-fgng` repo, commit above). The current tree keeps the same "MOTION"
  generator method.
- Shader source is GLSL 450 compute (`shaders/motion/*.comp`, `shaders/common/ng_motion.glsl`),
  compiled at build time with `glslangValidator` -> SPIR-V -> PS5 GPU code (`tools/ngsc`), then run
  on PS5; no Vulkan layer or shader compiler on console: `docs/ARCHITECTURE.md:5-24`, and
  `docs/REFERENCE.md:508-511`.
- Host is PS5-specific: direct GPU command words in `gpu/`, flip hooks, PS5 memory and game profile
  `games/gta6`; there is no Vulkan API path (`docs/ARCHITECTURE.md:21-22`).
- The shader set is much larger/quality-focused than LumeGX: passes in
  [`shaders/motion/passes.txt:1-24`](https://github.com/Swordpdf/ps5-fgng/blob/d0417f5a06980b3cebbaa4f03237d4f064930f72/shaders/motion/passes.txt#L1-L24)
  include snap, clear/prep, keys, write, down/up, holes, resolve, Character Guard, UI mask/HUD/UI
  motion, and an HDR resolve. `core/motion.c:1-24` describes method and snapshot timing; it keeps
  `LEVELS=10`, `SLOTS=3`, `FRAMES=2` (up to 2 added frames = 3x) at `core/motion.c:45-58`.
- UI masks and HUD are **GTA6-specific**: exact masks come from the game's own UI layer
  (`core/ui.c:1-52`, `shaders/motion/ui.glsl:1-35` documents the game's 8-bit alpha mark values
  0/85/170/255), HUD boxes for minimap/compass/money/phone etc. are hardcoded to that title. These
  cannot be expected to work on UFC 6/Kyty.
- Scene/cut handling: `core/scene.c:1-31` describes "stale" (no upscaler call in a row) and "cut"
  (upscaler's cut byte or FOV jump); at such frames the added frame is the nearer real frame, not a
  warp (`scene.c:93-110`, `215-228`).
- Host tests compile the GLSL to C++ with `tools/glsl2cpp.py` (`Makefile:278-295`), not to a
  Vulkan runtime. So the GLSL source is portable in principle, but there is no ready-made Vulkan
  host/pipeline/descriptor implementation to drop in.

## 4. How MVFG generates 2x/3x/4x frames

The following is from LumeGX `mvfg.hlsl`/`mvfg.rs` (simplest complete version); Larp-Navi's
additions are noted. No optical flow is computed: MVFG warps with the **title's** motion vectors
and depth.

### 4.1 Inputs and conventions

Shader constant block and output: `mvfg.hlsl:13-52`. Inputs are:

- `frameA` (older real frame, t=0), `frameB` (newer real frame, t=1), both at output size.
- `depthB`, `depthA` at render size (stored as `rz`: 1 near, 0 far; `rz_of(d)` is `d` when
  `F_DEPTH_INVERTED` else `1-d`): `mvfg.hlsl:54-68`.
- `mvB`, `mvA` at vector-texture size, scaled to render pixels (`vscale = scale * render/vectorSize`;
  zero scale becomes 1): `mvfg.rs:339-351`, `mvfg.hlsl:62-77`, `motion_coord` `mvfg.hlsl:69-75`.
- `nearp`, `farp`; `meters(rz)` converts reversed normalized depth to metres, supports far=infinity:
  `mvfg.hlsl:55-61`.
- `t` (time of this generated frame), `flags` (`F_DEPTH_INVERTED`, `F_HDR`, `F_SHOW_B`, and
  comparison disable bits from `LARP_MVFG_OFF`), render/vector/output sizes: `mvfg.hlsl:13-40`,
  `mvfg.rs:56-85`.

Convention: vectors are in render pixels after the title's scale and point from B back to A:
`A(p + m(p)) = B(p)` (`mvfg.hlsl:5-7`). A texel of B is at `p + (1-t)*m` at time t; the resolve
samples `qA = c + t*m` in A and `qB = c - (1-t)*m` in B (`mvfg.hlsl:354-358`).

History: `mvfg::Context::generate` copies the current frame's picture, depth and vectors into
owned history textures at the end of generation (`mvfg.rs:586-606`); the frame before is `A`.
`show_b` is true (and the output is simply B, `F_SHOW_B`) on first history, reset, render-size
change, vector-size change or depth-inversion change (`mvfg.rs:452-463`, shader `mvfg.hlsl:274-278`).
There is no camera matrix/FOV/jitter/exposure input to the shader.

### 4.2 Passes (LumeGX 7 passes; Larp-Navi adds tie-break and interface)

| Pass | Name | Work |
|---|---|---|
| 1 | prep (once per game frame, not per output) | Dilate B's motion/depth from the nearest of its 3x3; optional edge refinement across depth discontinuities (17 neighbors, compares metres) to avoid edge streaks: `mvfg.hlsl:79-136`. Writes `dil` RGBA16F. |
| 0 | clear | Zero keys buffer and field level 0 before each generated frame: `mvfg.hlsl:137-145`. |
| 2 | scatter keys | Each B texel moves to `o + (1-t)*dil.xy` and splats a 2x2 footprint. Key is depth band + inverse speed (`(band<<8)|(255-min(len(m),255))`, depth in log2 steps with ~20% tie bands; sky key=1); `InterlockedMax` per destination cell: `mvfg.hlsl:146-183`. Nearest depth generally wins; equal depth bands prefer slower screen motion. |
| 3 | scatter motion | Texels whose key equals the winning key write their motion/depth/valid into field level 0 (`mvfg.hlsl:156-162`). LumeGX allows multiple matching writers (racy); Larp-Navi adds PASS 8 tie-break with unique source index then writes only the unique winner: Larp-Navi `mvfg.hlsl:172-214`. |
| 4 | pyramid down (6 levels) | Each coarser cell becomes the valid child with the **farthest** depth (`rz` smallest): `mvfg.hlsl:184-208`. Level sizes halve, rounded up; LumeGX has 7 levels incl. level 0 (`mvfg.rs:375-384`). |
| 5 | pyramid up (6 levels) | Empty finer cells take a coarser parent: `mvfg.hlsl:209-223`. Larp-Navi adds active bounds and more nuanced up rules. |
| 6 | resolve (output size) | Maps output pixel to render cell, gets field motion; if no motion, uses B's own motion/depth. Holes (`keys==0`) are regions B hides: first tries following B's own motion to the frame edge (`offB`), otherwise tries candidates from the filled field and A's motion followed back, validating against A's own depth/motion and preferring the farthest valid: `mvfg.hlsl:269-353`. Samples A/B, tests visibility by depth and motion agreement, fades near frame edges, blends with weighted `wA`; fallback is nearer frame's pixel: `mvfg.hlsl:354-406`. Additional rules handle shading that stays in place (car shadow), `offB`, thin near objects, unchanged text/overlays: `mvfg.hlsl:410-488`. Output RGB from the resolved blend and alpha from B (`mvfg.hlsl:489`). |

The field is therefore a scattered motion field at time t with pyramid-filled holes, checked
against A's depth/motion and B's own motion, then resolved at the display size. This is why it is
much cheaper than optical-flow FSR frame generation, but also why it depends on title MVs being
accurate and on tuning for the title's motion/UI patterns.

### 4.3 Multi-frame timing (2x/3x/4x)

`count = min(outputs.len(), MOST)`, and each output gets
`t = (k + 1) / (count + 1)` (`mvfg.rs:421-423`, `564-585`; t formula at `569`):

- 2x: one output, t = 1/2.
- 3x: two outputs, t = 1/3, 2/3.
- 4x: three outputs, t = 1/4, 1/2, 3/4.
- LumeGX max 3 outputs (4x); Larp-Navi max 5 outputs (6x); ps5-fgng host max 2 added (3x).

PREP runs once per game frame; CLEAR/KEYS/SCATTER/(TIE)/DOWN×6/UP×6/RESOLVE run per generated
output (`mvfg.rs:564-585`). History copy runs once after all outputs (`mvfg.rs:586-606`). For
LumeGX this is 1 + 16×N dispatches per game frame (N=1/2/3 for 2x/3x/4x), plus history copies;
Larp-Navi adds one tie pass per output.

### 4.4 Color, alpha, HDR

- Colors are worked in "8-bit units" (0..255 display encoding) for normal UNORM/SDR pictures:
  `mvfg.hlsl:225-226`, `237-239`, `251-256`.
- `F_HDR` is set only when the picture format is `R16G16B16A16_FLOAT`
  (`mvfg.rs:458-460`); the shader then treats the input as linear HDR, PQ-encodes to 0..255 for
  comparisons and PQ-decodes back on output (`mvfg.hlsl:227-256`).
- 10-bit UNORM/PQ formats (e.g. HDR10 swapchains) are not handled by this simple path; ps5-fgng
  has a separate `NG_HDR` resolve variant and `hdr.glsl` for 10-bit buffers.
- Alpha: bilinear/weighted color math uses RGB only; output alpha is B's original alpha
  (`mvfg.hlsl:489`). There is no premultiplied-alpha decomposition. On an opaque final frame this
  is fine; UI/overlay alpha must be composited separately.

### 4.5 UI/HUD, reset and scene changes

- LumeGX MVFG has no exact UI mask or HUDless input; `mvfg::Frame` has no hudless field
  (`mvfg.rs:129-147`), and the MVFG call passes `pictures.kept` (the normal picture)
  (`dlssfg.rs:2367-2382`). It relies on in-shader same-place/text heuristics (`mvfg.hlsl:410-488`):
  unchanged pixels, unchanged text, overlay mismatch. `LARP_FG_HUDLESS` in LumeGX is used by
  DLSS/FSR paths (`dlssfg.rs:2308-2364`), not LumeGX MVFG. Expect some HUD/overlay leakage under
  camera motion.
- Larp-Navi does pass a HUDless picture and runs `PASS 7` interface restoration
  (`dlssfg.rs:2689-2735`, `mvfg.hlsl:532-550`). This puts the title's UI back unmoved, but still
  does not implement ps5-fgng's per-element UI masks/UI motion.
- ps5-fgng has the most complete UI handling: exact masks from the game's UI layer, HUD check,
  UI motion and GTA6-specific HUD rules (`core/ui.c`, `shaders/motion/ui.glsl`, `uihud.comp`,
  `uimotion.comp`). Those hooks/values are title-specific and unavailable generically in Kyty.
- Reset in LumeGX: `show_b`/history invalid conditions plus `f.reset`, pause (>250 ms), first
  present and frame reset (`dlssfg.rs:2251`, `598-624`, `mvfg.rs:452-463`). ps5-fgng additionally
  detects camera cuts via the game's upscaler cut byte/FOV jump and "stale" frames without an
  upscaler call (`core/scene.c:1-31`, `93-110`).

### 4.6 Pacing, present queue and swap buffers

- LumeGX paces generated pictures independently from the game's present: `LARP_FG_PACE_MADE`
  (default on) times pictures from when the GPU made the first generated picture
  (`fgpace.rs:87-91`; docs `environment-variables.md:149`). `LARP_FG_PRESENT_QUEUE` optionally
  presents from a dedicated queue; it is off by default due to device-removal reports
  (`environment-variables.md:147`). `LARP_SWAP_BUFFERS` sets back buffers to
  `pictures+1` clamped to 2..4, i.e. 3 at 2x and 4 from 3x
  (`host.rs:15783-15804`; `environment-variables.md:146`). The changelog records a measured RX
  5700 XT effect with FSR at 60 Hz: game frames went from 40 ms to 34.5 ms with more buffers
  (`CHANGELOG.md:171`).
- `LARP_FG_LEAST_COMMIT` (MB) disables FG when free Windows commit is low:
  `environment-variables.md:144`.
- LumeGX `fgpace.rs` defines the cadence, overdue-drop and "timed from first made" rules
  (`fgpace.rs:1-32`, `50-91`, `176-303`). ps5-fgng's pacer/flip loop is PS5-specific
  (`core/show.c`, e.g. lines 1-28 and 479-560); LumeGX's rules are the cleaner reference for a
  portable pacer.

## 5. Current Kyty implementation and where MVFG would fit

### 5.1 Existing FFX FSR FG

- `FrameGen` wraps AMD's `FrameInterpolationSwapChainVK` through the signed FidelityFX SDK 2.4.0
  DLLs, opt-in via `KYTY_FRAMEGEN_DIR` (`frameGen.h:14-37`, `frameGen.cpp:540-598`). It needs
  three distinct queues (`game`, `present`, `acquire`); source-stage changes add an optional
  fourth async compute queue (`frameGen.cpp:82-86`, `605-649`, `691-815`).
- `FrameGen::Prepare` is called after the PSSR2 upscale and dispatches
  `ffxDispatchDescFrameGenerationPrepare` with render size, jitter, MV scale, frame time delta,
  reset, near/far, FOV=1.0, depth and MVs (`renderPssr.cpp:376-493`, `frameGen.cpp:935-1037`).
- `FrameGen::Present` registers the Kyty overlay (`VideoOut` overlay + `SystemOverlay`) as a
  premultiplied-alpha UI texture, optionally with internal UI double buffering, then calls AMD's
  proxy `queuePresentKHR` (`frameGen.cpp:863-886`; UI texture creation in
  `swapchain.cpp:1276-1333`, recording in `swapchain.cpp:1637-1704`). `cfg.HUDLessColor` is always
  empty (`frameGen.cpp:347`); the game's own HUD is baked into the title frame, not separated.
- `Swapchain::Present` routes to `FrameGen::Present` when `m_fg_active` (`swapchain.cpp:1745-1784`);
  `AcquireNextImage` routes through FFX when active (`swapchain.cpp:1156-1192`). The FFX swapchain
  owns generation, pacing and extra presents internally.
- Reset heuristics in `FrameGen::Prepare`: PSSR2 reset flag, first frame, render-size change,
  raw wall-clock frame >150 ms, near-plane ratio >2 or <0.5, exposure ratio >4 or <0.25
  (`frameGen.cpp:960-985`), plus observed-exposure state read from PSSR2 `p[kPreExposure]`
  (`renderPssr.cpp:414-421`). `FrameGen::Present` turns generation off (passthrough) when no fresh
  PSSR2 prepare arrives (menus/loading/pause) (`frameGen.cpp:899-915`).
- Notably `FrameGen::Prepare` swaps `cameraNear/cameraFar` when `frame.reverse_depth` is true
  unless `KYTY_FSR_NEARFAR=keep` (`frameGen.cpp:998-1013`); this is an FFX workaround and must not
  be copied blindly into MVFG's `F_DEPTH_INVERTED` convention.

### 5.2 PSSR2 route data

`pssr.h:14-24` documents the title's PSSR2 request: slot 0 output (3840x2160 11_11_10 float), slot
1 color at render size (11_11_10 float, before post-processing), slot 2 motion vectors (R16G16
float), slot 3 depth (R32 float), slot 4 1x1 R32 exposure; params include render width/height,
Halton jitter (-0.5..0.5), motion-vector scale `(-width/2, height/2)`, near/far, reset at
`+0x64`. `ProcessPssr` identifies slots mostly by components/size and gates FG on PSSR2 version,
color slot 1, output slot 0, motion slot 2, depth slot 3, and the "plain" check (no motion offset,
X/Y zero, reset high byte zero, flags bit 2 clear) (`renderPssr.cpp:265-374`, `380-425`).

The PSSR2 route is Pro/Trinity only: the game calls `Psml_mfsr2` in PS5 Pro mode
(`libPsml.cpp:355-359`); the release does not enable PS5 Pro/Trinity by default (`README.md:68`),
and `docs/FSR-FG-FIX.md:96-109` states the base route never issues PSSR2 requests. Therefore any
MVFG capture from `ProcessPssr` is opt-in Pro/Trinity-route work, not a base-route feature.

### 5.3 Base route

On the base route the game renders natively and does not issue PSSR2; its depth and motion-vector
targets are not exposed to the emulator (`docs/FSR-FG-FIX.md:96-109`). MVFG needs both depth and
MVs (plus final color); it has no optical-flow fallback. Implementing MVFG on the base route would
first require tracking UFC 6's render passes/depth attachments/motion-vector targets in the guest
command stream (`graphicsRun.cpp`/`renderContext`), a separate reverse-engineering project, or a
color-only optical-flow generator (not MVFG and expensive). Recommendation: **PSSR2 route only**
for any first MVFG prototype; do not claim base-route support.

### 5.4 Presentation path that a custom MVFG must replace

Kyty's current `VideoOut` `PresentThread`/`FlipQueue` presents one frame per guest flip through
`Presenter::Present` (`videoOut.cpp:898-1018`, `1584-1658`); `Presenter::Impl::Present` acquires one
swapchain image, records copy/overlay and submits, then calls `Swapchain::Present`
(`swapchain.cpp:1923-2015`). FFX's proxy swapchain hides multiple generated presents inside its
`queuePresentKHR`. A custom MVFG cannot use that FFX pacing; it must add its own multi-present
and pacing layer. Current swapchain image count is `surface.minImageCount + 1`
(`swapchain.cpp:924-927`), and the default present mode `Mailbox` is mapped to `Fifo` on AMD's
proprietary driver (`swapchain.cpp:965-970`); both matter for 2x/3x/4x cadence.

## 6. Required data and caveats for a Kyty MVFG port

| Item | Requirement / finding |
|---|---|
| Motion vectors | Slot 2, R16G16F, render-pixel units after scale. Copy to owned history. Compute `vscale = rawScale * render/vectorsSize` (zero -> 1); handle vectors at output size too. Confirm direction (B->A; `mvflip` if opposite) and Y orientation; PSSR2's `(-w/2,+h/2)` scale sign must be tested, not assumed. |
| Depth | Slot 3, R32F. Copy raw depth channel to owned `R32_SFLOAT` history to avoid D32S8/layout reuse issues. Set `F_DEPTH_INVERTED` from PSSR2 flags/env; pass actual near/far (shader sorts min/max and supports infinity). Do not copy FFX's near/far swap. If depth dimensions differ from render dimensions, resample in prep/snap (ps5-fgng `snap.comp` maps `render_size` to `textureSize(depth)`); LumeGX assumes same grid. |
| Color | Use the final game picture at output size (`Presenter` main layer), not the pre-post PSSR2 color. History A/B copies. SDR B8G8R8A8/R8G8B8A8 UNORM uses 0..255 path; `R16G16B16A16_SFLOAT` uses `F_HDR`. 10-bit/HDR10 PQ needs a separate shader variant; do not feed it through the 8-bit path. |
| Jitter | MVFG shader does not use jitter. Verify whether title MVs are jittered; if edges wobble, add a test/knob; PSSR2 jitter is still useful for logs. |
| Exposure | Not used by MVFG shader. Keep PSSR2 pre-exposure only for reset heuristics/logging; slot 4 texture is not needed. |
| Reset/cut | PSSR2 reset low byte + extra reset (size/vector/depth-inversion change, >150 ms hitch, near/far jump, optional exposure jump), first frame/missing history, menu/blank/no-fresh-PSSR2. On reset present the real frame (or B) rather than a stale warp. PSSR2 high reset byte/non-plain requests must fall back to passthrough as today. |
| UI/HUD | Game HUD is baked into the final title frame; LumeGX heuristics are only generic fallback and were tuned on GTA6. Larp-Navi needs a HUDless capture (not currently available for UFC6) and ps5-fgng needs the game's UI layer masks (unavailable). Start with heuristics and optional per-rule disable switches; expect HUD artifacts and plan title-specific tuning. |
| Kyty overlays | `VideoOut` overlay + `SystemOverlay` are separate; keep the existing premultiplied-alpha UI image approach and composite onto every real and generated frame (or draw over each output) rather than baking them into MVFG's A/B. |
| Alpha/transparency | Shader blends RGB and copies B alpha; no premultiplied alpha. Works for opaque final frames; overlays separate. Transparent/soft game UI is treated via heuristics. |
| 2x/3x/4x | `t=(k+1)/(n+1)`. 2x: 1 output; 3x: 2; 4x: 3. Each adds scatter+pyramid+resolve work and an output texture. Present pacing/display rate must support the presented rate; on 60 Hz output, 3x/4x only makes sense if real rate is low enough. LumeGX caps at 4x; Larp-Navi at 6x; start at 2x. |
| Swap buffers/present | Need `pictures+1` buffers clamped 2..4 (3 for 2x, 4 for 3x/4x), custom multi-present/pacing, overdue drop, reset/catch-up on pause/menu/resize, and test FIFO/Immediate/Mailbox. Avoid assuming current `minImageCount+1` suffices. |
| Slow-motion / Pace v3 | MVFG only adds displayed frames; it does not speed up the simulation. UFC 6 Pace v3 caps sim at 2 steps (33.3 ms)/frame; at 43-45 ms real frame the sim runs ~77% speed (`docs/FSR-FG-FIX.md:34-44`). `ApplyFrameGenPaceCap` (`gamePatch.cpp:1208-1231`) only triggers on `KYTY_FRAMEGEN_DIR` or explicit `KYTY_GAMEPATCH_PACE_STEPS`; an MVFG switch must also count as "FG requested", or slow-motion remains. Extra GPU work can lower real FPS and worsen it. |
| Memory | LumeGX context estimate at `mvfg.rs:386`: 16 bytes per render texel + 4 bytes keys/render texel + 4 bytes/output texel, plus history depth/MV copies and output frames. Rough: ~50 MB workspace at 1080p, ~100-150 MB at 1440p, ~200-300 MB at 4K (estimates, excluding outputs/history). ps5-fgng targets under 350 MiB at 4K with two added frames (`docs/ARCHITECTURE.md:993-997`). 8 GB RX 5700 XT can afford 2x, but 3x/4x + game pressure needs budgeting. |

## 7. Existing Vulkan/GLSL implementation to adapt?

- **Larp-Navi: no.** HLSL SM 5.1 + D3D12 host only; algorithm/pass order is clear and useful, but
  shader/host code is not Vulkan/GLSL.
- **LumeGX: no.** Same D3D12/HLSL model; simplest 7-pass reference and includes a D3D12-only test
  harness.
- **ps5-fgng / ps5-mvfg: GLSL source yes, Vulkan host no.** `shaders/motion/*.comp` + shared GLSL
  are valid GLSL 450 compute and are compiled through SPIR-V to PS5 code; `gpu/` writes PS5 GPU
  words directly and has no Vulkan API/swapchain/descriptor path. The host tests convert GLSL to
  C++, not Vulkan. It is the best shader/rule reference, but still requires a Vulkan port of host,
  UI-mask data and pacing, and its UI/scene logic is GTA6-specific with GPLv3 licensing.
- Therefore: there is **no drop-in Vulkan MVFG implementation** in these sources. A fresh Vulkan
  compute port of the algorithm (7–9 passes) is required.

## 8. Candidate architecture and phased plan

### 8.1 Proposed architecture (PSSR2 route, opt-in, default off)

1. **New `Mvfg` module** (e.g. `src/graphics/host_gpu/renderer/mvfg.{h,cpp}` plus GLSL/SPIR-V
   compute shaders), independent of FFX `FrameGen`; selected by a new switch such as
   `KYTY_MVFG=1` (or `KYTY_FRAMEGEN=mvfg`), with multiplier `KYTY_MVFG_MULT=2|3|4` (start 2).
   If the switch is unset, no resources/queues/features are created; existing FFX/normal paths are
   untouched.
2. **Input capture at PSSR2 (`renderPssr.cpp`):** after slot identification and plain/reset gate,
   record copies of depth (slot 3) and MVs (slot 2) into owned ring textures, with metadata
   `{frame_id, render size, vector size, vector scale, near/far, depth_inverted, reset, output
   size}`. Use owned copies because the title may reuse guest images before present. Capture only
   for PSSR2 `request.version == Version`, color slot 1/output slot 0, slots 2/3 valid, plain
   request; otherwise mark inputs absent -> passthrough.
3. **Picture capture at present:** copy the main game frame (`layers[0]`) into `PictureB` at output
   size (copy/blit) before the frame is released; keep `PictureA`. Do not include Kyty overlay
   layers. If no fresh inputs, blank frame, pause/menu, or reset conditions -> invalidate history
   and present real only. After generating a frame's outputs, rotate B->A once.
4. **Compute passes:** implement six-level pyramid + scatter/resolve:
   - resources: dilated RGBA16F at render size; keys buffer (u32/texel; 2×u32 if using Larp-Navi
     tie-break); levels RGBA16F mip chain; 1–3 output images at output size (RGBA8 UNORM or
     RGBA16F work textures, then blit to swapchain format; avoid requiring BGRA8 storage if
     unsupported, query format features).
   - pipelines: clear, prep, keys scatter, optional tie-break, scatter write, down×6, up×6,
     resolve; 8×8x1 workgroups. Use linear clamp sampler for resolve; texture loads for depth/MV.
   - dispatch count per output: clear + keys + [tie] + write + 12 pyramid + resolve; prep once
     per game frame. Barrier between passes; outputs consumed by present/copy.
   - start with LumeGX rules; add Larp-Navi tie-break/active-mip bounds early (low cost, avoids
     non-atomic overwrite flicker); add ps5-fgng-style extra rules only after UFC 6 captures show
     specific artifacts.
5. **Presentation/pacing:**
   - **Phase A (visual-only prototype):** inside `Presenter::Impl::Present`, after recording the
     real frame, run MVFG on the render/present queue, then present generated output(s) and the
     real frame (immediate back-to-back is acceptable only for correctness/profiling, not gameplay
     quality). Reuse existing overlay drawing (`DrawOverlay` / `m_fg_ui_image`) for generated
     targets; do not route through FFX.
   - **Phase B (usable pacing, recommended for 2x/60 Hz):** extend `VideoOut`'s vblank/present
     loop or `FlipQueue` so a generated frame is held and shown on the next vblank when no newer
     real frame is ready; with 3x/4x keep up to N-1 pending generated frames, drop oldest when a
     newer real frame arrives, and never show stale frames after pause/reset. This matches existing
     vblank pacing and avoids a new presenter thread.
   - **Phase C (general/Vrr, optional):** dedicated pacer modeled on LumeGX `fgpace` with timeline
     fences and `LARP_FG_PACE_MADE`-style timing; only if Phase B cannot meet cadence on 60/120 Hz
     and VRR.
   - Set swapchain image count to 3 at 2x and 4 at 3x/4x (clamp/recreate), test Mailbox,
     Immediate and Fifo; keep `KYTY_PRESENT_WHEN_READY` interaction in mind.
6. **Safety/observability:** logs for active/multiplier, formats/sizes, vector scale/sign/depth
   flags, generated/real/dropped/reset per second; fail-safe fallback to passthrough on unsupported
   format, pipeline creation failure, no fresh PSSR2, blank/menu/pause, resize, device lost.
   Extend `ApplyFrameGenPaceCap` to recognize the MVFG switch as "FG requested" (and keep
   `KYTY_GAMEPATCH_PACE_STEPS=2` as opt-out); otherwise leave shipped defaults unchanged.

### 8.2 Effort/risk estimate (engineering estimate, not measured)

| Phase | Work | Estimate | Risk |
|---|---|---|---|
| 0 | Offline Vulkan/CPU-reference harness; port 7–9 passes; synthetic tests; RX 5700 XT 1080p/1440p/4K timing | 1–3 days | Low–medium (shader port, conventions) |
| 1 | Owned PSSR2 capture/history + formats; generate into textures; visual output at present | 3–5 days | Medium (input lifetime, depth/MV layout, reset) |
| 2 | Multi-present + vblank pacing + swap buffers + overlay on generated frames | 4–8 days | Medium–high (present thread, FIFO/pause/resize, race/tearing) |
| 3 | UFC 6 quality tuning: HUD heuristics, edge/disocclusion fixes, 2x→3x, perf caps | 1–3+ weeks | High (title-specific; GTA6 numbers don't transfer; UI leakage) |
| 4 | Hardening/tests/docs; optional HDR10/10-bit variant | ongoing | Medium |

Overall: a **2x experimental PSSR2-route prototype** is feasible in roughly 1–2 engineer-weeks;
a **usable, tuned 2x** with pacing and UFC 6 visual acceptance is more likely 3–6 weeks; 3x/4x and
HUD quality add substantial risk. Base-route support is a separate, much larger effort and not
recommended.

### 8.3 RX 5700 XT feasibility

- Feasible in principle: pure Vulkan compute, no D3D12/vendor DLL, no ray tracing/mesh shader
  requirement; RDNA1 supports storage buffers/images and buffer atomics. The shader workload is
  much smaller than FSR 3.1 optical flow (no optical flow search), and reference projects target
  "any card" / RX 5000 RDNA1.
- Unknowns must be measured, not assumed: RDNA1 global atomicMax scatter throughput at 1080p/1440p,
  cost of 12 pyramid dispatches per output, repeated work for 3x/4x, and memory bandwidth. No
  published MVFG-specific RX 5700 XT timing was found in the references (the RX 5700 XT changelog
  measurement in LumeGX is for swap buffers with FSR, `CHANGELOG.md:171`).
- Prior RDNA1 experience here is negative for FSR FG (slow-motion/artifacts; FSR FG disabled in
  release, `README.md:68`, `docs/ROADMAP.md:20`). MVFG removes FSR's runtime/optical flow and its
  crash surface, but adds its own compute passes and present pacing; it should be considered an
  experimental opt-in, not a default replacement.
- At the shipped 0.7 render scale on RX 5700 XT, fights are already near display rate; adding
  frames costs GPU time and only helps if real rate is below display rate. 2x is the realistic
  first target; 3x/4x should remain off unless tests show a net benefit and the Pace v3 cap is
  lifted.

### 8.4 Test plan (all without launching the game in this task)

1. **Synthetic compute tests (must pass before integration):**
   - Moving 32-px bar by 16 render pixels, flat depth, MV = -16 px, 256x144; 2x/3x/4x expected bar
     centers `100 + 16*(k+1)/(n+1)` ±1 px, width 32±2 (mirrors LumeGX
     `mvfg.rs:626-779` test intent).
   - Depth occlusion/disocclusion: foreground block moving over static background; verify hole
     fill uses background motion, no foreground smear.
   - Reverse depth true/false, near/far normal and far=infinity; `mvflip`/Y-sign test; vector
     texture size != render size; render size != output size; 2x/3x/4x t spacing.
   - Color formats: RGBA8 SDR, RGBA16F HDR path; alpha copy; fixed-size GPU readback compare.
2. **Parameter/unit tests:** `render_motion_scale` cases (cf. `mvfg.rs:346-351`), PSSR2 slot/format
   classification, reset triggers, state rotation (B->A), no generation without fresh PSSR2.
3. **Integration safety tests:** menu/loading/pause/no PSSR2 -> passthrough and no generated
   presents; base `KYTY_TRINITY_MODE=0` -> inactive; resize/alt-tab; unsupported format -> clean
   fallback; MVFG off -> existing FFX/normal path unchanged; logs show real/generated/reset/dropped.
4. **Visual A/B (when later authorized on the test PC):** fixed camera/replay route at 1080p 0.7
   and 1.0, 2x first; inspect HUD, text/subtitles, player/crowd limbs, camera cuts, menus, Kyty
   overlays; compare real frame time and present spacing against MVFG off; only then try 3x/1440p.
5. **Performance gate:** measure real-frame GPU ms with MVFG off vs on, generated pass times,
   present spacing and dropped frames at 2x/3x; require no regression in real FPS/slow-motion and
   no stale frames; keep feature default off until both visual and timing checks pass.

## 9. Bottom line

- MVFG is a title-motion-vector + depth frame interpolation method: scatter B's motion field to
  intermediate t, fill holes with a depth-aware pyramid and A/B checks, resolve two warped samples
  with edge/HUD heuristics. It needs no optical flow, vendor runtime, camera matrices, jitter or
  exposure — only MVs, depth, final color, near/far, depth orientation, scales and reset.
- It is technically portable to Vulkan compute on our PSSR2 route, where slot 2/3 already provide
  R16G16 motion vectors and R32 depth. The main engineering gap is not the shader math but
  (a) capture/history/reset plumbing, (b) multi-present pacing and swapchain buffers to replace
  FFX's proxy swapchain, and (c) HUD/UI tuning for UFC 6 rather than GTA 6.
- There is no Vulkan/GLSL drop-in implementation in Larp-Navi (D3D12/HLSL only); ps5-fgng has GLSL
  450 shaders but PS5-only GPU command host and GTA6-specific UI/scene logic.
- Licensing is a hard blocker for copying: the three references are GPL-3.0-or-later while this
  project is GPL-2.0; a clean-room implementation or a licensing decision is required first.
- Base route cannot use MVFG without exposing UFC 6 depth/motion targets or inventing an optical
  flow fallback; keep MVFG as an opt-in PSSR2/Trinity experiment, 2x first, with Pace v3 cap
  integration and strict passthrough fallbacks. RX 5700 XT feasibility is plausible (no vendor
  dependency, much lighter than FSR optical flow) but unmeasured; a synthetic + in-game benchmark
  must decide.

### Key external links

- Larp-Navi MVFG commit: <https://github.com/kazin1898/Larp-Navi/commit/8f9b63f9fe2ff27cde999b088d75d50dd7e568cf>
- LumeGX MVFG host/shader: <https://github.com/gabztoo/LumeGX-RDNA1/blob/89317f5fde62886c668bd8527d8a46e462461242/crates/larp-gpu/src/mvfg.rs>, <https://github.com/gabztoo/LumeGX-RDNA1/blob/89317f5fde62886c668bd8527d8a46e462461242/crates/larp-gpu/src/mvfg.hlsl>
- Larp-Navi MVFG host/shader: <https://github.com/kazin1898/Larp-Navi/blob/4cfc938ce857bb5db2147c8e09ee4d8342c215c4/crates/larp-gpu/src/mvfg.rs>, <https://github.com/kazin1898/Larp-Navi/blob/4cfc938ce857bb5db2147c8e09ee4d8342c215c4/crates/larp-gpu/src/mvfg.hlsl>
- ps5-fgng (formerly ps5-mvfg): <https://github.com/Swordpdf/ps5-fgng/tree/d0417f5a06980b3cebbaa4f03237d4f064930f72>
- Kyty source checkout used for line numbers: `<source-clone>` at `920159f` (with uncommitted FSR-FG-FIX changes noted above).
