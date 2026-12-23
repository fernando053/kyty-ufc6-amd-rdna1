# Maximum-fidelity-without-fps-loss plan (RDNA1 / UFC 6 01.004)

Date: 2026-12-23. Target machine class: RX 5700 XT (RDNA1, gfx1010), amdvlk / AMD proprietary driver
26.12.1, 1920x1080 fullscreen, 60 Hz cap, 12 threads (`rebar=0`). Placeholders: `<repo>` = release
folder, `<game-folder>` = folder containing `eboot.bin` (PPSA23566-app0), `<temp>` = scratch outside
`<repo>`, `<source-clone>` = `KytyPS5-UFC6-v135` source tree. No game run, launch, process kill, or
repo edit was made for this analysis; only this document was added.

## 0. TL;DR (what is actually true right now)

- **Current shipped state (source of truth; verified against current scripts/configs):**
  - `ufc6-visual-01.004.json`: dynamic resolution off ON; `No motion blur` OFF (motion blur ON);
    `No film grain` **ON (film grain OFF)**; filmic pass / vignette / lens dirt OFF (all three
    effects ON); `No depth of field` OFF (DOF ON, restored after a neutral Stage 3 A/B); `No crowd` ON (crowd OFF); shadows High
    quarter mode-12 + fallback ON (all Low/Medium/Ultra pairs OFF); render-scale retarget ON;
    `Render scale constant 0.7` ON; `Fight at the PS5 pace` OFF; real-time game speed v3 ON.
  - `jogar.ps1`: `KYTY_FSR_VERSION=3`, `KYTY_FSR_SHARPNESS=0.0`, `KYTY_SHADOW_INTERVAL=2`,
    `--fxaa false`, `--present-mode Mailbox` (remapped to Fifo on AMD proprietary),
    `--vblank-frequency 120`, `--async-pipelines true`, `--shader-precompile true`,
    `KYTY_PORTABILITY_FORCE=1`, tier `default`, DCE plan roots, approved skip pair
    `939730bf775eaf46,4136896e866848ff`, six barrier-narrow opt-outs at `0`,
    `KYTY_VIDEO_OUT_FHD=1`, `KYTY_BDA_ZERO_PAGE=0`, `KYTY_SUBMIT_MIN_INTERVAL_US=1000`.
  - Commit `5f71e88` ("Disable FSR sharpening and film grain to stop hair sparkle flicker") set
    sharpness `0.0` and re-enabled `No film grain` (grain OFF) in scripts, launcher, profiles and
    visual presets. `profiles/default-07.ufcprofile.json` matches the current JSON SHA-256
    `04aaa1775f8bbe34f0a551e43514dea14d3dab7bc61287abe96fa98eb9c7183b` (updated again after DOF
    restoration; older `e61ec195...6fa` was the pre-DOF state).
- **FSR sharpness `0.0` is almost certainly a no-op in the default base route.** PSSR2 requests are
  emitted by `libPsml_mfsr2`; the source comment says the title calls it **only in PS5 Pro mode**
  (`KYTY_TRINITY_MODE=1`). `docs/PERF-AB-RESULTS.md` confirms no `FSR inputs:` line in any base
  run: "the tutorial upscale appears to come from the game's own path in this route". The base
  upscaler is the game's own TAAU / FSR2-style Lanczos2 temporal accumulate shader
  `37eda09a71af8251` (replaced with a verified-equivalent rewrite, max error 0.00195). Therefore
  `KYTY_FSR_SHARPNESS=0.0` cannot explain current base-mode softness, and the sharpness=1.0 ->
  0.0 change was not proven to be the hair-sparkle fix; **turning `No film grain` ON is the real
  measured high-frequency change** (grain ON adds +37% flat-dark residual noise and ~+10% edge
  gradient in the captured frames). Verify on the next log: grep `FSR:`, `FSR inputs:`, `PSSR2:`.
- **Measured cost ladder (tutorial HUD, FIDELITY-AB):** five post-fx effects restored = +0.7 fps
  vs adjacent baseline (free within noise, +53 shader permutations); shadows High quarter interval
  1 = -3.9 fps vs post-fx; shadows High quarter interval 2 = -1.6 to -2.5 fps vs warm baseline
  (56.0 vs 57.7 fps at interval 24; 55.4 vs 57.85 pooled 23-24). `0.8` render scale = ~49-53 fps
  (~-7 to -10 fps vs ~59.5). Crowd restored = ~-4.3 fps in the 1440p lab reference (not free).
  DOF was later tested in Stage 3: neutral (tutorial 55.6 vs 55.3 fps, 0 errors, clean
  menus/brightness) and is now restored in all three presets (`No depth of field` disabled). FXAA
  is blur-only. HDR is a separate PQ path with no emulator tonemap and no evidence on this
  GPU/display; the launcher now hides/disables the HDR toggle (docs/LAUNCHER-HDR-GUARD.md).
- **Maximum fidelity without fps loss = the current config, plus only these possible free/conditional
  wins:**
  1. Restore **film grain** (`No film grain` -> `enabled: false`) **if and only if** a grain-on
     burst passes hair-sparkle/flicker checks with FSR sharpness kept at `0.0` (hair-safe default).
  2. **DOF is restored** (`No depth of field` -> `enabled: false`) after the Stage 3 A/B passed
     (neutral 55.6 vs 55.3 fps, 0 errors); keep it on.
  3. Keep everything else as shipped: filmic pass, vignette, lens dirt, motion blur ON; shadows
     High quarter + `KYTY_SHADOW_INTERVAL=2`; crowd off (restoration not free-proven); render scale 0.7; FXAA off;
     FSR 3 / sharpness 0.0; anisotropy 16x / LOD bias 0 (both are unset = max-fidelity defaults);
     all color-bearing game shaders and post-FX enabled; barrier opt-outs `0`.
  **Strict zero-loss vs the stripped baseline** (if the ~2 fps interval-2 shadow delta is not
  acceptable) means shadows off (`KYTY_SHADOW_INTERVAL=0`), which removes PS5 shadows entirely.
  **Cannot be restored without fps loss:** full-resolution shadows, interval-1 shadows, crowd,
  render scale 0.8, FSR sharpness 1.0 (and FSR only runs in Pro mode anyway, which is much slower
  and previously reverted), HDR on SDR displays.

## 1. Current state audit

### 1.1 Visual patch (`ufc6-visual-01.004.json`)

| Mod | Enabled | Effective meaning | Fidelity / cost note |
|---|---:|---|---|
| Dynamic resolution off | yes | fixed 0.7 internal (1344x756) | keeps image stable; turning dynamic res on trades fidelity for fps; keep |
| No motion blur | no | motion blur ON | restored; part of free post-fx bundle; motion-only softening |
| No film grain | **yes** | **film grain OFF** | current mitigation; restore only if hair-safe (Stage 1) |
| No film effects: filmic pass | no | filmic ON | restored; tone/contrast; free in bundle |
| No film effects: vignette | no | vignette ON | restored; corner darkening; free in bundle |
| No film effects: lens dirt | no | lens dirt ON | restored; bloom/dirt smudges; free in bundle |
| Shadows quarter: High (mode 12 + fallback) | yes | High preset shadow maps at 1/4 linear (area 1/16) | needed for shadow fps; full High is not free |
| Shadows quarter Low/Medium/Ultra | no | inert unless active preset matches; keep off | do not blindly enable all; quarter is quality loss |
| No depth of field | no | DOF ON (restored after Stage 3 A/B: 55.6 vs 55.3 fps, 0 errors, clean menus) | keep disabled |
| Render scale fixed 0.8 | no | conflicting old scale patch; keep off | inert / do not enable |
| Render scale fixed 0.5 (retarget 08 -> 0x94E3138) | yes | retarget mechanism | keep; required for scale constant below |
| Render scale constant 0.7 | yes (`3333333F`) | 0.7 (1344x756) | 0.8 is 1536x864 (~49-53 fps); 0.5 is softer/faster; keep 0.7 |
| No crowd + no crowd animation | yes | arena crowd removed | biggest fidelity sacrifice vs PS5; restoring costs ~-2 to -4 fps; keep |
| Fight at the PS5 pace | no | pacing only | keep disabled (not image) |
| Real-time game speed v3 | yes | guest timer | keep (pacing; not image) |

The launcher's graphics toggles for crowd/DOF/blur/grain/filmic/vignette/dirt/shadowq are only
consumed by the legacy `portheon-patch.json` path (`BuildPatchFromBuf` runs only when no visual
patch exists). With `ufc6-visual-01.004.json` present, **edit/temp-copy the visual JSON, not the
launcher toggles**; launcher HDR, FXAA, present mode, tuned-shaders, amd_quality and FPS cap are
still passed. Launcher hard-codes `KYTY_FSR_SHARPNESS=0.0`, `KYTY_FSR_VERSION=3`,
`KYTY_SHADOW_INTERVAL=2`.

### 1.2 Env, args and presentation

- `KYTY_FSR_DIR` + `KYTY_FSR_VERSION=3` forces the first FSR 3.x from AMD's runtime (3.1.6 in
  docs). FSR is only dispatched from `RenderExecutor::ProcessPssr` for a `Pssr::Version` (2)
  request (colour slot 1, output slot 0, motion slot 2, depth slot 3, plain request); no request
  -> the game's own linear/TAAU path renders. Sharpness `0..1` (default 0.3); `enableSharpening`
  is false at 0.0. RCAS cost is inside the FSR dispatch (likely ~0.1-0.3 ms at 1080p when active,
  not measured in repo); sharpness 1.0 amplified specular/grain sparkle, 0.2-0.3 is the safe
  active range if FSR is ever exercised.
- `KYTY_SHADOW_INTERVAL`: default 1 when unset/empty; clamped 0..16; 0 = shadow atlas never
  drawn; N>1 draws only when `frame % N == 0`, and only for draws with colour mask 0, depth write
  on, depth RT >= 4096x4096. At 60 fps, interval 2 = 30 Hz shadow updates: visible 2-frame shadow
  stepping/lag in fast strikes; interval 1 removes the cadence artifact but measured -3.9 fps.
- Texture quality: `KYTY_MAX_ANISOTROPY` default 16 (clamped 1..16), `KYTY_TEXTURE_LOD_BIAS`
  default 0 (clamped 0..4, positive = blurrier), applied only to anisotropic samplers; unset is
  already max fidelity. A log line "Texture quality: ..." appears only if non-default. Keep both
  unset. `KYTY_NO_IMAGE_SHRINK` is an old-behaviour fallback for the dynamic-res bloom chain;
  shrink is enabled by default; keep unset.
- `KYTY_VIDEO_OUT_FHD=1`: reports 1080p output / PS5 base platform mode and 1080p buffers
  (`resolution = 1`; otherwise 2 = 4K). Keep `1`; changing it can alter the game's platform mode.
- HDR: not set by `jogar.ps1`; only `--hdr` requests it. The rebuilt launcher hides/disables the
  HDR toggle and never passes `--hdr` (`docs/LAUNCHER-HDR-GUARD.md`). `Swapchain`
  selects HDR10 ST2084 + `A2B10G10R10/A2R10G10B10` only if `--hdr`, surface advertises it and
  blit is supported; otherwise log `HDR10 surface unavailable; using SDR output`. Video-out PQ
  pixels are presented unchanged: **no HDR-to-SDR tonemap** (`Warning: HDR output is unavailable;
  HDR-to-SDR conversion is not implemented, displaying PQ video-out pixels unchanged`). SDR path
  is `B8G8R8A8/R8G8B8A8 UNORM` with `eSrgbNonlinear`; no emulator gamma/LUT is applied.
- Color adjustment gap: `VideoOutColorSettings` has only `gamma`; `VideoOutAdjustColor` stores it
  in `ctx->gamma` (`videoOut.cpp:2488`) and **nothing reads `ctx->gamma`**. The game's boot
  Brightness/Contrast calibration therefore cannot change emulator output gamma; SDR black level
  depends on the game's internal image + Windows/display, not the in-game slider. This needs code
  to change; no env knob.
- Correctness/flicker guards: `KYTY_GLOBAL_BARRIER_LITE=0`, `KYTY_SHADER_BARRIER_NARROW=0`,
  `KYTY_UPLOAD_BATCH_NARROW=0`, `KYTY_FILL_BATCH_NARROW=0`, `KYTY_TILER_BARRIER_NARROW=0`,
  `KYTY_UPSCALER_BARRIER_NARROW=0` are deliberately off (narrowing left stale resources/flicker on
  AMD). Keep `0`. `KYTY_PORTABILITY_FORCE=1` is the measured +44% fps win; visual risk class is
  intermittent flicker/stale textures, so keep the sampled + burst checks in the A/B plan.
- `--async-pipelines true`: skips draws whose pipeline is still compiling; warm cache/prewarm
  makes this steady-state clean. Keep, but record "new" pipelines during captures.
- `KYTY_PRESENT_STRETCH` unset = aspect-preserving; `=1` stretches/distorts. `KYTY_PRESENT_WHEN_READY`
  default on, `KYTY_MAX_FRAMES_AHEAD` default off, `--gpu-frames-ahead 1` is parsed but inert.
  None are color knobs; do not change for fidelity.
- `KYTY_HALF_UNIFORM=1`, `KYTY_UNIFORM_BUFFERS=1`, `KYTY_WAVE64_PROJECTION=1`, plus the other 50
  `=1`/`=2` switches are shader/perf translations already in the tested profile. Changing them
  changes shader translations and can invalidate the 45 shipped replacements (44 original + third 5429 interface); keep current values.

### 1.3 Shader layer (color/post-fx/shadow relevant)

| Shader | Role (from `<source-clone>/ufc6/lab` sources) | Shipped replacement | Note |
|---|---|---|---|
| `37eda09a71af8251` | 8x8 TAAU / FSR2-style Lanczos2 temporal accumulate (base upscaler/TAA) | yes, v3 | verified tol 0, max err 0.00195; this is the real base upscale |
| `eb327e4a9a3a8d57` | uber post-FX PS: lens distortion, UV warp, chromatic aberration/radial blur, bloom + lens dirt, auto-exposure, 32^3 ACEScct tetrahedral LUT, dual-zone vignette, FP16 film grain, IGN dither | yes | hand-written GLSL; claims exact float/rounding/FMA order; **critical color/tone shader** |
| `8c58173ea55386e4` | 5-tap cross edge-aware luminance sharpening + optional IGN dither | yes | game's own sharpen; lab calls it Pro-only in one profile, verify hit lines in base log |
| `bf924ea020a1e2e4` | height/distance atmospheric fog + panoramic sky fog + dither | yes | verify hit lines |
| `0df40019f205c72d` | PCF shadow filter / light merge path | yes, wave64 rewrite | pcfbench 0 mismatches, dirty bits equal |
| `5429ea1e35018eb5` | hair-lighting compute (separate hair agent owns this) | yes, attenuated cloud-16 cube-swap, 3 iface files (`ebc6`/`e2f8`/`f3bbb`) | glint*0.25 / R*0.5; MD5 `f58f1922…`/`b00d5423…`/`f3c3077f…`; do not skip; do not reintroduce old rewrite |
| `2398a94b8882c303`, `72122c802f09d293` | body skin / head skin 6-MRT G-buffer PS | yes, `_iface_` copies | fixed r20b-fixed builds shipped (MD5 `c993025ec30e8671b360e119ae240bbe` / `e9de8a5e1198cd6b8dd9d0f4c667f1fa`); the earlier cloud-18d black-patch risk is removed — verify `shader-replace:` hit lines and skin in menu/select/fight as a regression check. |
| `KYTY_PRO_SKIP_SHADERS` pair | two compute shaders (`939730bf775eaf46`, 800 B code; `4136896e866848ff`, 2528 B code; stage 4 in `shader_map.json`), docs call them "safe post-processing skips" | skipped | never isolated in FIDELITY-AB; role unverified in repo; approved pair only; do not add/remove casually |

`KYTY_SHADER_REPLACE` is fixed by `jogar.ps1` to `<repo>\shaders`; a shader-fidelity A/B needs a
scratch copy outside `<repo>` plus a temp wrapper (the same pattern as `SHADER-AB.md`).

### 1.4 Documentation/tool drift (historical — resolved after this analysis)

- **Resolved 2026-12-23 (commits 03aa671/3bccaed):** `README.md`, `docs/FAQ.md`, `docs/UX-GUIDE.md`,
  `docs/KNOWN_ISSUES.md` and `docs/COMMUNITY_POSTS.md` now state FSR sharpness `0.0`,
  `KYTY_SHADOW_INTERVAL=2` and film grain OFF; the earlier stale `1.0`/`0` text and the empty
  `docs/FAQ.md` entry were fixed.
- `docs/FIDELITY-AB.md` captures were taken at sharpness 1.0, grain ON, postfx ON, shadows off/i2
  (before `5f71e88`); it is clearly marked as a historical measurement, not a capture of the current
  grain-off/sharpness-0 state.
- `tools/ufcprofile.py` `ENV_DIRECT` now defaults `KYTY_FSR_SHARPNESS=0.0` and
  `KYTY_SHADOW_INTERVAL=2`, and `KNOWN_PATCH_SHA256` matches the current visual JSONs
  (`04aaa177...` / `281fb98b...` / `87852861...`, all with DOF restored); `profiles/default-07`
  `patch_files` matches.
- `docs/REA-RENDER-ANALYSIS.md` now exists (added 2026-12-23) and should be included with
  `docs/TEXTURE-READBACK-ANALYSIS.md` in the analysis baseline; this analysis earlier used
  `docs/FIDELITY-AB.md`, `docs/PERF-AB-RESULTS.md`, `docs/PERF-INTRO-AB.md`, `docs/UX-GUIDE.md`,
  `README.md`, `docs/BENCHMARK.md`, `docs/VISUAL-GUARD.md`, `docs/SHADER-AB.md`, `docs/UFCPROFILE.md`,
  `source/`, and the lab sources listed above.

## 2. Complete color/fidelity knob inventory: cost + image effect

Cost symbols: **measured** = from repo A/B; **est** = qualitative/derived; **free** = inside a
measured-free bundle or below run-to-run drift (~1-2 fps on this host). "Fps cost" is tutorial HUD
unless noted.

### 2.1 Game patch knobs (visual JSON)

| Knob | Current | Cost | Typical image effect / temporal artifact | Max-fidelity verdict |
|---|---|---|---|---|
| Filmic pass (No filmic = off) | ON | free (post-fx bundle +0.7 fps adjacent) | tone curve/ACEScct; deepens blacks, slight warm shift, -4% saturation with bundled effects; static | keep ON |
| Vignette | ON | free | corner darkening; measured mat edge/mid 0.953 vs 1.025 baseline (-4.7% extra); static | keep ON |
| Lens dirt | ON | free | bloom/dirt smudges near bright lights; static | keep ON |
| Film grain | OFF | free (bundle) | +37% dark flat residual std, +~10% gradients measured; can shimmer/sparkle with TAA/RCAS; spatial+temporal noise | restore ON if Stage 1 hair-safe; else keep OFF |
| Motion blur | ON | free (bundle; not isolated in combat) | streaks/smear on fast strikes/camera; hides detail in motion; no static effect | keep ON (PS5 look) |
| DOF (No DOF = off) | ON | Stage 3 A/B neutral (55.6 vs 55.3 fps); 0 errors; clean menus/brightness | background bokeh/blur in fights/walkouts/replays; no temporal artifact observed | restored; keep ON |
| Shadows High quarter | ON | part of shadow cost; interval1 -3.9 fps, interval2 -1.6..-2.5 vs baseline | shadow maps at 1/4 linear (area 1/16) => softer/blockier shadow edges; PCF replacement bit-exact | keep (best tested no-loss shadow config) |
| `KYTY_SHADOW_INTERVAL` | 2 | i2: -1.6..-2.5 fps; i1: -3.9; i0: max fps but no shadows; i3/4 untested (+~0.5-1.5) | interval 2 = 30 Hz shadows: 1-frame lag + 2-frame stepping in fast movement; interval 1 clean but slow; interval >=3 worse lag | keep 2; i3 only if fps headroom needed |
| Crowd | OFF | restoring ~-4.3 fps (1440p ref); est -2..-4 at 0.7 | empty arena seats vs animated crowd; ringside people/cameramen remain | keep OFF (not free) |
| Dynamic resolution | OFF | turning ON may raise fps under load; not measured | resolution changes softness/shimmer; inconsistent PS5-like scaling | keep OFF |
| Render scale | 0.7 (1344x756) | 0.8: ~49-53 fps (-7..-10); 0.5: faster, softer; 0.75 untested | 1.43x upscale vs 1.25x at 0.8; main softness source; TAAU sharpness/ghosting; 0.7 has 23% fewer pixels than PS5 0.8 | keep 0.7; 0.75 optional Stage 7 probe only |
| Real-time game speed v3 / Fight PS5 pace | ON / OFF | pacing only | none (not color) | keep |

### 2.2 Emulator/launcher env and args

| Knob | Current | Cost | Image effect / artifact | Verdict |
|---|---|---|---|---|
| `KYTY_FSR_SHARPNESS` | 0.0 | free; RCAS pass cost only when FSR active (est 0.1-0.3 ms) | base: no-op if no PSSR2; if active: 0 = none, 0.3 = mild RCAS, 1.0 = strong edge contrast + halo/ringing, amplifies hair specular + grain sparkle, temporal shimmer | keep 0.0 in base; 0.2-0.3 only if FSR proven active (Stage 1) |
| `KYTY_FSR_VERSION` | 3 | n/a | selects FSR 3.x instead of runtime's newest/FSR4 | keep 3 (only matters if FSR active) |
| `KYTY_TRINITY_MODE` | 0 | Pro mode slower/artifacts; disabled | Pro enables PSSR2/RT path, FSR becomes reachable, shader hashes change | keep 0; not free |
| `KYTY_MAX_ANISOTROPY` | unset (=16) | 16x aniso on RX 5700 XT @1080p ~free; lowering saves tiny bandwidth | 16x = sharpest oblique textures; 8/4/1 blur floors/walls | keep unset (16); do not set |
| `KYTY_TEXTURE_LOD_BIAS` | unset (=0) | free | 0 = base; +1/+2 blur all anisotropic textures, reduce shimmer | keep unset (0); cannot go sharper (clamped >=0) |
| `KYTY_NO_IMAGE_SHRINK` | unset (shrink on) | free | old behavior fallback for dynamic-res bloom chain; not a sharpness upgrade | keep unset |
| `KYTY_VIDEO_OUT_FHD` | 1 | changing to 0 changes platform mode/4K report; likely heavier | 1 = 1080p PS5 base mode; 0 may report 4K | keep 1 |
| `--hdr` | absent | unknown; display-dependent | SDR UNORM vs HDR10 PQ passthrough, no tonemap; SDR display + HDR = washed PQ if surface appears; HDR only valid on HDR10 display | keep off; launcher hides toggle and never passes `--hdr` (`LAUNCHER-HDR-GUARD.md`); Stage 6 only |
| `--fxaa` | false | low (one fullscreen pass) | FXAA blurs edges/text; no temporal benefit beyond AA | keep false |
| `--present-mode` / `--vblank-frequency` | Mailbox -> Fifo / 120 | sync only | Fifo strict vsync on AMD; Immediate tears; not color | keep |
| `--async-pipelines` / `--shader-precompile` | true / true | helps stutter/fps | cold-cache async skips transient draws; warm cache steady; not a color knob | keep true; prewarm |
| Barrier opt-outs (6) | 0 | enabling 1 risks stale/flicker on AMD | barrier narrowing = flicker/stale resource risk | keep 0 |
| `KYTY_PRO_SKIP_SHADERS` pair | approved pair | unverified; skipping two tiny compute shaders | docs call them safe post-process skips; unproven visual delta | keep approved pair |
| `KYTY_DCE_PLAN_ROOTS` + hashes | 1 / pair | required for hair/shorts correctness | fixes missing shorts/hair SRT values; disabling can cause white hair/pale skin | keep |
| `KYTY_HALF_UNIFORM`, `UNIFORM_BUFFERS`, `WAVE64_PROJECTION`, other ON switches | 1/1/1 etc. | tested perf defaults | change shader translations; keep current tested set | keep |
| `KYTY_SHADER_REPLACE` | `<repo>\shaders` (45: 44 original + third 5429 iface) | replacements speed hair/SSS/TAA/post-fx | post-fx SPVs are hand-written; verify hits; skin SPVs are fixed r20b-fixed builds (old black-patch risk removed) | keep; inspect logs; optional scratch A/B |
| `VideoOutAdjustColor` gamma | ignored | code change needed | in-game brightness calibration has no effect on output | known limitation; no knob |

### 2.3 Quantified screenshot analysis (PIL, docs/media)

Note: the three `fidelity-*` captures are the latest (2026-12-22 16:33), taken with FSR sharpness
1.0, grain ON for `postfx`/`shadows`, grain OFF for `baseline`, postfx off for `baseline`; they are
not the current grain-off/sharpness-0 state. Camera/fighter poses differ slightly at the same
242 s wall time (open-loop), so cross-image deltas are directional, not a controlled pixel diff.
`fidelity-baseline` overlay 58 fps/17.3 ms, new pipelines 0; `fidelity-postfx` 53 fps/19.0 ms, new
10; `fidelity-shadows-i2` 61 fps/16.4 ms, new 4.

| Metric (1920x1080) | baseline (post-fx off, grain off, shadows off) | postfx (5 effects ON, grain ON) | shadows-i2 (post-fx + grain + High quarter i2) |
|---|---:|---:|---:|
| mean luma (0-1) | 0.269 | 0.263 (-2.2%) | 0.236 (scene darker) |
| luma std | 0.275 | 0.272 | 0.258 |
| luma p1 / p5 | 0.038 / 0.051 | 0.023 / 0.040 (-39% / -22%) | 0.023 / 0.035 |
| luma p50 / p95 / p99 | 0.116 / 0.828 / 0.850 | 0.115 / 0.818 / 0.862 | 0.101 / 0.795 / 0.833 |
| R,G,B means | .250,.270,.311 | .250,.263,.299 | .219,.237,.277 |
| mean saturation / colorful | 0.433 / 0.085 | 0.415 / 0.078 (-4.2% / -8.2%) | 0.467 / 0.084 |
| warm R-B | -0.060 | -0.049 (+0.011 warmer) | -0.059 |
| full-frame grad x/y | 0.0143 / 0.0174 | 0.0160 / 0.0192 (+12% / +10%) | 0.0127 / 0.0162 |
| center grad x/y | 0.0200 / 0.0230 | 0.0218 / 0.0254 (+9% / +10%) | 0.0172 / 0.0215 |
| high-freq FFT ratio (center) | 0.1717 | 0.1847 (+7.6%) | 0.1642 |
| full-frame Laplacian var | 0.00708 | 0.00832 (+17.5%) | 0.00613 |
| dark flat-region residual std / mean abs (5x5 box) | 0.0315 / 0.0167 | 0.0432 / 0.0227 (+37% / +36%) | 0.0249 / 0.0129 |
| mat region residual std | 0.0390 | 0.0395 | 0.0365 |
| mat outer(0.85-1.0)/mid(0.45-0.65) luma | 0.819/0.799 = 1.025 | 0.763/0.801 = 0.953 (-4.7% edge) | 0.767/0.772 = 0.994 |
| mat luma <0.45 fraction | 22.7% | 26.6% | 28.7% (contact shadows visible under feet) |
| hair heuristic crop / whole bright-low-sat | 0.0188 / 0.117 | 0.0136 / 0.078 | 0.0136 / 0.035 |

Interpretation:

- The post-fx bundle (filmic + vignette + lens dirt + grain + motion blur) makes the still frame
  **darker in the toe/corners** (p1 -39%), **slightly desaturated/warmer**, **~10% more textured**
  and **+37% noisier in flat dark areas** (film grain). This is the PS5-style cinematic treatment,
  not a bug; it is measurable and free in the tutorial HUD.
- The shadows capture shows the expected **contact shadows under feet/referee** (mat luma <0.45
  rises 26.6% -> 28.7% in the floor ROI) absent in the shadow-off captures; no obvious shadow
  splitting or stale shadow blobs in this single frame. Cadence/lag artifacts cannot be judged
  from a still.
- `pr-test-tutorial.webp` and `amd-prs-tutorial.webp` (2026-12-21, pre-mitigation, cold-cache)
  show the same luma/saturation family (mean 0.259/0.269, center grad 0.0233/0.0214) and are not a
  current-state baseline.
- **No capture exists for the current grain-off / sharpness-0 state.** Predicted still-frame
  effect vs `fidelity-postfx`: grain residual returns near baseline in flat areas (the +37%
  dark-noise gain disappears), while filmic/vignette/lens dirt darkening and saturation shift
  remain; sharpness 0.0 changes nothing unless FSR/PSSR2 is actually active.
- What makes the current image look softer than PS5: (1) 0.7 render scale (1344x756, 1.43x
  upscale; PS5 base 0.8 = 1536x864), (2) game TAAU temporal accumulation (`37eda09a`), (3) film
  grain off (less micro-texture/dither), (4) no FSR RCAS in base route, (5) quarter shadows soft
  edges. DOF is now ON after the Stage 3 A/B. It is **not** FSR sharpness 0.0 unless the log
  proves FSR/PSSR2 requests.

## 3. Proposed maximum-fidelity (no additional fps loss) configuration

### 3.1 Visual JSON (`ufc6-visual-01.004.json`; apply through a temp copy + profile for A/B, or later
as a repo change by the owner)

Keep every current mod value, except:

| Mod | Current | Proposed max-fidelity | Condition |
|---|---:|---:|---|
| `No film grain` | enabled true (grain OFF) | **enabled false (grain ON)** | only if Stage 1 hair-sparkle/flicker passes; otherwise keep `true` (grain OFF) as hair-safe fallback |
| `No depth of field (01.004)` | **enabled false (DOF ON)** (restored after Stage 3 passed) | **enabled false (DOF ON)** — applied | keep restored (`enabled: false`); Stage 3 was neutral (55.6 vs 55.3 fps) |
| all other mods | as shipped | unchanged | keep dynamic-res off, motion blur ON, filmic/vignette/lens dirt ON, High quarter pair ON only, crowd OFF, retarget ON, render scale 0.7 ON, fixed 0.8 OFF, pace OFF |

If the goal is strictly **zero loss vs stripped baseline** and the measured shadow interval-2
delta (-1.6..-2.5 fps) is unacceptable: disable shadows entirely (`KYTY_SHADOW_INTERVAL=0` and
keep shadow mods OFF/unchanged) or leave interval 2 if current ~56 fps is acceptable. There is no
free full-quality shadow option.

### 3.2 Environment / args (keep shipped `jogar.ps1` defaults; exact values)

```
KYTY_FSR_VERSION=3
KYTY_FSR_SHARPNESS=0.0          # base route inert; hair-safe. If log shows FSR inputs/PSSR2: test 0.20-0.30, never 1.0
KYTY_SHADOW_INTERVAL=2          # keep; 1 costs ~-4 fps, 0 removes shadows, 3+ adds visible lag
KYTY_TRINITY_MODE=0
KYTY_PORTABILITY_TIER=default
KYTY_PORTABILITY_FORCE=1
KYTY_DCE_PLAN_ROOTS=1
KYTY_DCE_PLAN_ROOTS_HASHES=47e9336dc80f381f,a8faef16ddd2db27
KYTY_PRO_SKIP_SHADERS=939730bf775eaf46,4136896e866848ff
KYTY_VIDEO_OUT_FHD=1
KYTY_BDA_ZERO_PAGE=0
KYTY_SUBMIT_MIN_INTERVAL_US=1000
KYTY_UNMAP_DRAIN_NEEDED=3
KYTY_GC_DIRTY_INTERVAL=30
KYTY_GLOBAL_BARRIER_LITE=0
KYTY_SHADER_BARRIER_NARROW=0
KYTY_UPLOAD_BATCH_NARROW=0
KYTY_FILL_BATCH_NARROW=0
KYTY_TILER_BARRIER_NARROW=0
KYTY_UPSCALER_BARRIER_NARROW=0
# leave UNSET on purpose (defaults already max fidelity):
# KYTY_MAX_ANISOTROPY (16), KYTY_TEXTURE_LOD_BIAS (0), KYTY_NO_IMAGE_SHRINK (shrink on),
# KYTY_PRESENT_STRETCH (aspect fit), --hdr (SDR)
--fxaa false
--present-mode Mailbox          # AMD proprietary remaps to Fifo
--vblank-frequency 120
--async-pipelines true
--shader-precompile true
--screen-width 1920 --screen-height 1080 --fullscreen
```

Do not use `--hdr` on an SDR display (the launcher hides the toggle and never passes it; see `docs/LAUNCHER-HDR-GUARD.md`); do not change `--fxaa` to true; do not enable Pro mode,
frame generation, or the five `=1` narrow barrier switches; do not set positive LOD bias or lower
anisotropy; do not skip `0df40019` or `5429ea1e` or add skips beyond the approved pair.

## 4. Rigorous staged A/B plan

### 4.1 Common harness (sequential, warm cache, fixed scene windows)

1. **Quiesce host:** close GPU-heavy apps; one emulator instance; fixed 1920x1080 display, 60 Hz,
   no external display change; keep host load notes.
2. **Temp configs:** create `<temp>\ufc6-visual-fid-<tag>.json` as a copy of the current visual
   JSON with only the tested `enabled` flags changed, placed as an untracked file in `<repo>` root
   (required by `jogar.ps1`/`ufcprofile.py` path rules) with its SHA-256 in a temp profile's
   `patch_files`. Temp profiles go in `<temp>` and are validated with
   `python tools/ufcprofile.py validate <temp>\<tag>.ufcprofile.json --check-files --root <repo>`.
   Keep `Render scale constant 0.7` enabled and `on=3333333F`, or `jogar.ps1` warns.
   Env keys not on the profile allowlist (`KYTY_TEXTURE_LOD_BIAS`, `KYTY_MAX_ANISOTROPY`, etc.)
   need a temp wrapper copy of `jogar.ps1` outside `<repo>` with an extra-env hook, as in
   `docs/PERF-INTRO-AB.md`; allowlisted keys (`KYTY_FSR_SHARPNESS`, `KYTY_SHADOW_INTERVAL`,
   `KYTY_PRO_SKIP_SHADERS`, etc.) can go through the temp profile.
3. **Warm cache:** run `precarregar-cache.ps1 -Game <game-folder> -Quality 0.7 -Profile <temp-profile>`
   per config family (post-fx/DOF/shadow mods change the permutation set: 1570 -> 1623 in
   FIDELITY-AB). Snapshot the resulting `_PipelineCache` (copy the directory). For each timed run,
   use a fresh `<temp>\run_<tag>` working directory containing a copy of that snapshot, run
   `jogar.ps1` with that cwd (runtime dirs stay outside `<repo>`), and copy the `<repo>\_Logs` log
   out; delete repo runtime dirs after. Never share a mutating cache between repeated runs.
4. **Replay/run shape:** `readme_replay.txt` (Cross every 1.8 s; Up before Cross; start file at
   +15 s), 252 s wall duration per timed run; close only the run's own emulator window.
   Scene windows fixed by 10 s `drain-stats` index and confirmed with screenshots: 3-4 menus,
   7-17 intro cinematic, 18-22 pre-fight/walkout, **23-24 tutorial HUD (primary)**, 25 late
   tutorial; exclude transitional intervals per run (record which ones were transitional).
5. **Timed runs and stats:** parse every log with `python tools/bench.py <log> --all` and
   `python tools/bench_card.py <log> --gpu "RX 5700 XT" --driver "amdvlk 26.12.1" --out-prefix
   <temp>\<tag>_card` (JSON/HTML/MD/PNG). Record per-window median/mean fps, gpu-busy, gpu-gap,
   p50/p95/p99, >=25 ms %, game-time%. Run **at least A-B-A-B (2 interleaved runs per config)**
   with cache snapshots; for small expected effects use 4 runs per config and report median of
   pairs vs drift. On this host identical baseline runs moved 52.2 -> 57.7 fps across a session,
   so treat <~2 fps as noise unless interleaved repeats agree.
6. **Pass/fail criteria (per stage):** candidate within ±1.5 fps of interleaved baseline (or
   >=97% of warm baseline) in the tutorial window 23-24, p95 not worse than baseline +2 ms, 0
   Error/Fatal/materialize-failed, same `portability: ... force=1 gated=[none]`, expected
   `Successfully applied cheat:` lines, expected `Shadows: rendering the shadow atlas on one frame
   in N` / `FSR: on, sharpness ...` lines, no new pipeline compilation at capture (warm), no
   white-hair/flicker anomaly in bursts, and human review of hair/skin/shadows/color.
7. **Separate visual runs:** PrintWindow screenshots can perturb timing, so capture screenshots in
   a second run per config (or exclude captured intervals from timings): static frames at
   215/225/232/238/242/248 s, plus a **burst of 6-8 frames at 0.1-0.2 s spacing in the tutorial
   window (~230-240 s)** and menu/DOF frames at 35-45 s. Save 1920x1080 PNG; mask the top-left
   perf overlay and bottom-left HUD text.
8. **Image metrics (PIL/numpy):** for each ROI (full minus HUD, center/hair crop
   0.25,0.05-0.75,0.55, per-fighter head/upper-body ROIs, skin torso, mat floor
   0.22,0.76-0.80,0.93, corner ROI): luma mean/std and p1/p5/p50/p95/p99, clipping <2%/>98%,
   RGB means/quantiles, saturation/colorfulness/warm R-B, gradient and Laplacian variance,
   center FFT high-frequency ratio, flat-region 5x5 residual std (grain), mat radial luma ratio
   (vignette), dark-pixel fraction in floor ROI (contact shadows), bright-low-sat hair heuristic.
   For temporal bursts run `python tools/visual_guard.py --frames <burst_dir> --baseline-dir
   <baseline_burst> --json --fail-on-anomaly` and `tools/visual_regression.py --hair-check` on
   hair crops; for near-identical paired frames use `tools/visual_regression.py --baseline A
   --candidate B --json` and compare against an A/A repeat noise floor.
9. **Checks every run:** grep log for `FSR:`, `FSR inputs:`, `PSSR2:`, `shader-replace:` (especially
   `2398a94b`, `72122c80`, `eb327e4a`, `bf924ea0`, `8c58173e`, `37eda09a`, `5429ea1e`,
   `0df40019`), `Shadows:`, `Texture quality:`, `HDR`, `async-skip`, `new` pipelines.

### 4.2 Stages (sequential; all runs 252 s unless noted)

| Stage | Question | Configs / runs | Measurements / decision |
|---|---|---|---|
| **0 — baseline & log audit** | What is actually active? Establish drift | Current shipped config, 2-4 timed runs (A1,B? no; A1,A2) + 1 visual run with bursts; plus one baseline capture without postfx/shadows if needed as visual reference | Log audit: confirm FSR active/inert (PSSR2/FSR inputs), skin/postfx shader hits, shadow interval line, cache warm. Record tutorial 23-24 baseline and pixel metrics for current state (missing screenshot). |
| **1 — film grain + FSR sharpness** | Is grain restore free and hair-safe? Is FSR inert? | G0 = current (grain OFF); G1 = `No film grain` false (grain ON), both `KYTY_FSR_SHARPNESS=0.0`. Interleaved G0-G1-G0-G1 (4 timed) + 2 visual/burst runs. If Stage 0 log shows FSR requests, add S=0.3 and S=1.0 visual/timed runs (3 configs, 6 runs). | Expect fps neutral; grain ON floor rises ~+37% dark residual, gradients ~+10%; pass only if hair burst has no new sparkle/flicker/white specks and human hair check OK. If sparkle appears, keep grain OFF (hair priority). If FSR active, choose lowest sharpness with no sparkle (prefer 0.0-0.3); if inert, record no-op and stop testing FSR. |
| **2 — post-fx bundle sanity** | Confirm current filmic/vignette/dirt/motion blur remains free/faithful | Current (all four + grain result) vs temp `postfx-off` (all five disabled) visual-only or 2 timed runs; compare to `FIDELITY-AB` | Expect ~0 fps delta (free), visual deltas reproduce table (p1/p5 darker, sat -4%, dark noise +37%); reject only if artifacts or >2 fps loss. Not a change to ship (keep ON). |
| **3 — DOF** (done — see Applied result) | Is DOF free and non-breaking now? | D0 = current (DOF OFF); D1 = `No depth of field` false (DOF ON). Prewarm D1 separately (new perms). 2-4 interleaved timed runs + 2 visual runs (menu 35-45 s, tutorial 225-248 s, fight action if route allows). | Hard fail on broken menu shaders/black UI (historical v1.0 issue) or any Error; hard fail if tutorial median drops >1.0 fps vs D0. If passes and background bokeh visible in walkout/replay/action, enable DOF; otherwise keep OFF and record "not free-proven". Result: neutral (55.6 vs 55.3 fps), 0 errors, clean menus/brightness → DOF restored. |
| **4 — shadows** | Verify active preset pair; bound interval/quality trade | (a) current High quarter i2; (b) i3 (fps recovery vs shadow lag); (c) full High (High pair disabled) + i2 (quality ceiling, expect large loss); optional 1 short run each (timed + shadow ROI burst). To test preset identity: one run with all 8 shadow-quarter pairs enabled vs High-only vs none, compare gpu-busy/patches (no marker exists for active preset). | Keep High quarter i2 as default. Expect full High i2 to exceed budget by several fps -> flag as "cannot restore full shadows without fps loss". i3 is only for headroom if needed; inspect shadow ROI stepping in burst (lag grows). If active preset is not High, enable the matching pair by A/B (do not enable Ultra/Medium blindly). |
| **5 — texture filtering** | Confirm no hidden degradation | No run needed: confirm no `Texture quality:` line in logs => aniso 16, LOD 0; verify `KYTY_MAX_ANISOTROPY`/`KYTY_TEXTURE_LOD_BIAS` unset in wrapper env. Optional one visual run with `KYTY_MAX_ANISOTROPY=8` only to quantify a tiny perf gain, not for fidelity. | Keep unset (16/0). Record defaults verified. |
| **6 — HDR / color** | Can HDR path improve color? Is gamma limited? | Only if HDR10 display + Windows HDR enabled: SDR (`--hdr` absent) vs HDR (`--hdr`) one timed + visual pair, using a wrapper/launcher HDR toggle; check log `Vulkan presentation: HDR10 (PQ)` vs SDR; check `HDR10 surface unavailable`/PQ warning. Otherwise skip and document untested. Launcher HDR toggle is now hidden/disabled and `--hdr` never passed (`docs/LAUNCHER-HDR-GUARD.md`); emulator-side `--hdr` remains unvalidated. | HDR is not free-tested; require no washed PQ, no fps loss >1.5, and screenshot/visual review (PrintWindow captures PQ-encoded values; inspect on-screen or convert PQ->SDR). On SDR display never enable. Gamma: confirm in-game brightness slider does not affect output (`ctx->gamma` unused); code limitation, no config fix. |
| **7 — render scale probe (optional)** | Is there free detail above 0.7? | 0.70 vs 0.75 (hex float `0000403F`, temp copy) vs 0.80 (`quality08` / CDCC4C3F) one timed run each + visual. | 0.80 known ~49-53 fps; expect 0.75 -1..-3 fps. Only adopt if within ±1.5 fps and hair/skin/shadow checks pass; otherwise keep 0.70 and state 0.8 fails no-loss. |
| **8 — shader fidelity cross-checks (diagnostic only)** | Are rewritten post-fx/skin SPVs color-faithful? | Read `shader-replace:` hit lines from Stage 0 logs. Optional scratch `KYTY_SHADER_REPLACE` copies (outside `<repo>`, temp wrapper): (a) minus 3 post-fx SPVs (`eb327e4a`, `8c58173e`, `bf924ea0`) one timed+visual run; (b) minus skin SPVs (`2398a94b`, `72122c80`) only if black patches appear. | If post-fx SPV removal changes color/metrics beyond noise or costs >1.5 fps, keep shipped (fps) and note potential color delta; if skin SPVs hit and any black/patchy skin appears in menu/select/fight, remove them from scratch set and report to hair/shader owner. Do not change shipped shaders in this plan. |

**Run budget:** stages 0-4 ≈ 16-22 runs × 252 s ≈ 67-92 min plus prewarm and wrapper overhead;
optional 6-8 add ~30 min. Do one stage at a time; stop early on any Error/Fatal, device loss,
white hair, flicker, or fps fail.

## 5. What cannot be changed without fps loss or risk

- **Full-resolution shadows / interval 1:** quarter + interval 2 already costs ~1.6-2.5 fps vs
  warm baseline; interval 1 measured -3.9 fps; disabling quarter multiplies shadow pixels ~16x.
  Full PS5 shadows are not reachable at zero fps cost.
- **Crowd restoration:** launcher "Performance: Very High"; lab base 1440p ~-4.3 fps; at 0.7 est
  -2..-4 fps. Not free.
- **Render scale 0.8 (PS5 base 0.8):** 1536x864 measured ~49-53 fps (~-7..-10 vs 59.5); 0.75
  untested but expected to cost fps. 0.7 is the no-loss ceiling.
- **FSR sharpening / FSR upscale in base mode:** sharpness 0.0 is a no-op if no PSSR2; enabling
  PS5 Pro mode to make FSR active is slow/artifact-prone and disabled. Sharpness 1.0 adds
  halo/temporal sparkle (hair risk) even when active. No emulator RCAS pass exists for the base
  TAAU path; base sharpening is the game's `8c58173e` (already shipped) or a new code path.
- **DOF, HDR, post-fx SPV changes:** not proven free/safe until the staged runs pass; DOF has a
  known historical menu break; HDR has no SDR fallback tonemap and needs HDR10 hardware.
- **Texture/aniso/LOD:** already at maximum fidelity defaults (16x, bias 0); there is no
  sharper-than-default/negative LOD knob (clamped 0..4). No gain available there.
- **In-game brightness/gamma calibration:** stored but ignored by emulator (`ctx->gamma` unused);
  fixing requires emulator code, not config.

## 6. Cleanup and reporting

- Temp visual JSON copies must be removed from `<repo>` root after A/B; temp profiles, wrappers,
  cache snapshots, screenshots, cards and logs stay under `<temp>`; remove `<repo>\_Logs` and
  runtime dirs created by runs. No commit/push.
- Report per stage: run tags, cache bytes/perms, applied-cheat lines, log checks, interval table
  (23-24 primary, 23-25 pooled, intro 8-18, pre-fight 19-22), card paths, pixel-metric table and
  burst verdicts, and a single recommendation for grain/DOF/shadows/scale.
- Known limits: open-loop route only reaches tutorial HUD (~225-240 s), no prolonged real fight;
  screenshots are sampled PrintWindow; host drift ~few fps; FSR/RCAS and HDR unmeasured on this
  hardware; post-fx/skin SPV color equivalence is documented by interface/float verification, not
  proven bit-identical on screen; the hair/skin SPVs now use the fixed 2026-12-23 builds and the
  stale docs were refreshed, so keep the shader-replace/skin checks as regressions.


## Applied result (2026-12-23)
- DOF Stage 3 tested: `No depth of field` disabled (DOF ON) in the tutorial gave 0 errors, normal visuals and neutral fps (55.6 vs 55.3 baseline median); boot/menu/brightness screenshots clean. All three visual presets now have DOF restored (`No depth of field` disabled): hashes `04aaa177…7183b` (0.7), `281fb98b…ff6db` (0.5), `87852861…e0806` (0.8); profiles and `tools/ufcprofile.py` hashes updated. HDR remains unvalidated and the launcher toggle is hidden/disabled (`docs/LAUNCHER-HDR-GUARD.md`).
