# TAAU + hair deep analysis: `37eda09a`, `5429ea1e`, `2ef93a49`

Date: 2026-12-23. Scope: static audit + offline glslang 16.7.0 compiles in
`%TEMP%/taa-hair-deep` (outside the repo). No game launch, no root/source edit, no
`.crush`/payload access, no commit/push. Only this document was written in the repo.
Paths: `<repo>` = release repo; `<lab>` = `ufc6/lab` in the source clone
(`.../ufc6rel/src/KytyPS5-UFC6-v135/ufc6/lab`); `<temp>` = scratch outside the repo.
`<TEMP>/ufc6_smoke_shaderup/jogar.log` is an existing 2026-12-23 14:19 smoke artifact
used only as runtime evidence (not produced by this audit).

## TL;DR

1. **TAAU `37eda09a` is v3, byte-identical to the shipped file and interface-exact.**
   Compiling `<lab>/study5/37eda09a71af8251_v3.comp` with glslang 16.7.0
   (`--target-env vulkan1.3 -V`) gives 65,924 B / MD5 `b31c1c1420459775462d1b9a609c8d42`,
   equal to `<repo>/shaders/37eda09a71af8251_iface_46991d19236c9631.spv` (SHA-256
   `77ce7c48…b913225`). Interface: `GLCompute main`, LocalSize `8x8x1`, 5 descriptors,
   no subgroup/LDS/barrier ops, caps `Shader,Float16,Int16,StorageImageWriteWithoutFormat,DenormPreserve,SignedZeroInfNanPreserve`.
   Lab `taabench` proved tol 0 / max error 0.00195 on both no-history and history paths
   (`<lab>/HANDOFF.md:185`), **but only at `fDownscale=1.0`, display=render=2560x1440 and
   `s20=1.0`** (`<lab>/study5/harness/taabench.cpp:296,314,316,317`). There is no
   equivalence harness run at 0.7/0.8/0.9 or with `s20 != 1`.
2. **The base-route soft/shimmer is intrinsic to the game's TAAU + 0.7 render scale**, not
   a v3 math deviation: steady-state history weight is ~92–97% (current alpha ~2.7–5.8% at
   0.7–1.0), the 3x3 Lanczos2 reconstruction has negative lobes (at 1:1/zero jitter:
   centre +1, axial 0, diagonal −0.125, sum 0.5), and history is clipped by a ±3σ variance
   box with an instability bypass (`instab > 0.6` keeps unclipped history). The kernel
   sharpening/ringing changes with per-frame jitter/phase; thin hair speculars alias at
   0.7 and are then held by a long temporal tail. In base mode the host FSR pass is not
   dispatched at all (existing smoke log: 0 `FSR request:` lines; `FSR: on, sharpness 0.00`).
3. **Tuning TAAU cannot add clarity for free.** At steady state `kBlendT` is already
   saturated (`effHistW ≥ 0.2`) and `kScale` is already at `1/fDownscale`
   (`effHistW ≥ 0.4`), so changing the `5.0`/`2.5` coefficients does nothing in static
   scenes. Real levers are: widen the Lanczos radius (`invDownX`), raise current weight
   (`currW` scale), tighten the variance box (`gamma`), reduce the ringing blend
   (`tUpsample`), or lower the instability keep. Each trades sharpness against
   ringing/shimmer or ghosting; none adds a pass or texture fetch, so the fps cost is
   neutral (same 8x8 dispatch; lab v3 0.482 ms vs translation 0.814 ms with history).
4. **Hair `5429ea1e` has all three interfaces and all three recompile bit-exactly to the
   shipped SPVs** from `<TEMP>/f3bbb_work/f3bbb.comp` with the attenuation edits
   (`ebc6` 490,816 / `f58f1922…`; `e2f8` 490,828 / `b00d5423…`; `f3bbb` 491,004 /
   `f3c3077f…`). All three metas are 64 B: `min_subgroup=1`, `max_subgroup=128`,
   `features=bda,float_controls_f32` (MD5 `40f1562e…`, SHA-256 `c758eeac…`); no wave is
   forced, and the SPIR-V is LocalSize `64x1x1` with no subgroup ops.
5. **The current attenuation is specular-lobe-only but not brightness- or material-masked:**
   `out_glint = glint_exp * glint_w * 0.25` and `out_r0 = (M.x * a0) * 0.5` are inside
   `evalHairBSDF` (`<lab>/study16/5429ea1e35018eb5.comp:431-432` unattenuated; temp
   `f3bbb.comp:439-440` attenuated), so every call site is affected: local lights (1489),
   both probe branches (2930, 3126), skylight (3254), sun (3366). `r1/r2/r3/ms` and base
   colour (`v26`/`c0..c3`/`IMG3_0`) are untouched. Halving the broad white R lobe and
   quartering the sharp white glint reduces white sheen/rim on all hair; this can visibly
   dull dark hair/beards where the white lobes dominate the tinted absorption lobes. It is
   an intentional reference deviation, not PS5-faithful colour. No dispatch dump (`b6`
   base colour) exists on disk to quantify natural-gray vs specular.
6. **`2ef93a49` is geometry/OIT only** (strand spline raster + depth-slab resolve; reads
   colour LUT `b9`); it has no white lighting terms. Shipped is the testing3 root build
   (113,416 B / `aead205f…`), not `<lab>/study13b` (112,272 / `83ea181c…`) or
   `<lab>/study5` (111,788 / `cc3ba10e…`); both lab sources use `.x` ballot counts and are
   unsafe at subgroup 64 (do not rebuild/install them). OIT quality is data-driven
   (`CB(27)` buckets, `CB(29)` fragment budget, `CB(23)` transmittance cutoff); raising it
   can reduce coverage/ordering aliasing but does not remove the analytic glint peak.
7. **All candidates compiled cleanly in temp** (`rc=0`, glslang 16.7.0), all pass
   `tools/shader_ab.py validate` (`RESULT: OK`), and every candidate has exactly the same
   interface/caps/descriptors/builtins as its shipped baseline (verified with the SPIR-V
   grammar parser). Candidate hashes/sizes and the A/B protocol are in sections 1.6, 2.6
   and 3. No repo shader/meta was changed.

---

## 1. TAAU `37eda09a71af8251`

### 1.1 Shipped identity and interface

- File: `<repo>/shaders/37eda09a71af8251_iface_46991d19236c9631.spv`, 65,924 B,
  MD5 `b31c1c1420459775462d1b9a609c8d42`, SHA-256
  `77ce7c48218c1577b7001a35e23e3ffad82fb18b1394d5ebd1f6f1df2b913225`.
- Meta: 179 B, MD5 `8d877b31500f9717cbaf547a11b3bf15`, SHA-256
  `9487ebd40955d319a626ea2fd7d7878ae58ef2cb2f0fb5faecca9b2e8a36120a`; bytes:
  comment `# Wave-size agnostic (0 subgroup ops, 0 LDS, 0 barriers, native FP16); lets AMD
  RDNA choose wave32 or wave64.\r\n` then `min_subgroup=1\r\nmax_subgroup=128\r\nfeatures=fp16,float_controls_f32\r\n`.
- SPIR-V parse: `GLCompute main`, LocalSize `[8,8,1]`, modes
  `DenormPreserve 16`, `SignedZeroInfNanPreserve 32/16`; caps
  `Shader,Float16,Int16,StorageImageWriteWithoutFormat,DenormPreserve,SignedZeroInfNanPreserve`;
  descriptors: push `vsharp` 32 dwords, b0/b56 `uniform_buffers[1]` 16,384 dwords,
  b3 `image_3[6]` 2D sampled, b31 `image_31[1]` 2D storage image, b49 `samplers[3]`;
  builtins only `LocalInvocationId`, `WorkgroupId`. No subgroup/LDS/barrier opcodes
  (matches the meta).
- Shipped = compile of v3 (`<lab>/study5/37eda09a71af8251_v3.comp`), exact MD5/size.
  Source header lists image_3 slots (`v3.comp:8-16`): `[0]` reactive/transparency masks,
  `[1]` motion vectors, `[2]` previous internal YCoCg + weight, `[3]` Lanczos2 LUT,
  `[4]` current prepared input YCoCg, `[5]` disocclusion/luma instability mask.
  Existing smoke log line 36 confirms the replacement hit:
  `37eda09a71af8251 translation 7865e9b804da1f1b (iface) -> ..._iface_46991d19236c9631.spv ... subgroup 0`.

### 1.2 What the pass computes (source evidence)

All line numbers are `<lab>/study5/37eda09a71af8251_v3.comp`.

- **Coordinates / CB fields** (144-169): `fInvDisplay = CB_F(24,25)` (offset 96),
  `fRenderSize = CB_F(12,13)` (48), `fJitter = CB_F(28,29)` (112),
  `fInvRender = CB_F(20,21)` (80), `uHasHistory = CB_U(39)` (156; 0 = reset/skip
  history). `uvDisp = fpx * fInvDisplay`; motion vector fetched at `fRenderSize * uvDisp`;
  reactive mask sampled at `uvDisp + fJitter * fInvRender`; `histUV = uvDisp + mv`.
  Comment on `fJitter`: it is used directly in render-pixel units (`ox` at 299 subtracts
  `fJitter.x`), so the jitter is a render-space subpixel offset.
- **History resample / perceptual decode** (178-273): enters only if
  `uHasHistory != 0 && histUV in [0,1]^2`. 4x4 `image_3[2]` gathers; Lanczos2 LUT
  `image_3[3]` at `(0.5 - 0.25*f, 0.5)`; horizontal weights normalized as
  `(wxRaw * invSumWy) * invSumWx` (204); history is clamped to the 4 centre texels min/max
  (anti-ringing, 241-251). Weight channel is bilinearly interpolated (253-256). Co/Cg
  decode: `2.00195312h * c - 1` (`kCoCgScale` half bits `0x4001`, 258-261). Y decode
  (263-273): `yClamped = clamp(hR,0,1)`; if `hR <= 0.5`: `lin = sqrt(0.5*y)`; else
  `lin = 1 - 0.707106769*sqrt(1-y)`; quantize `q15 = cvtu(clamp(lin,0,1)*31743)` (15-bit,
  `31743 = 0x7BFF`); `qScaled = uint(bits(half(fma(s20, float(halfbits(q15)), -0.0))))`
  where `s20 = CB_F(37)` (148); `yNorm = clamp(3.15030084e-5 * qScaled,0,1)`
  (`3.15030084e-5 = 1/31743`); inverse curve: `yLo=2*yNorm^2`,
  `yHi=4*yNorm-yLo-1`, select at `qScaled > 15871` (`15871/31743 = 0.5`).
  **Exposure caveat:** the `s20` multiply operates on the *FP16 bit pattern* of `q15`
  (reinterpreted as a half, not an integer); at `s20=1` it is an identity round-trip, but
  `taabench` hard-codes `s20=1.0` (`taabench.cpp:316`). Behaviour with runtime `s20 != 1`
  is not harness-tested.
- **Temporal weight and kernel** (276-301):
  - `fDownscale = CB_F(34,35)` (136); `iRenderSz = CB_U(4,5)` (16). `rPos = fDownscale *
    fpx`; `cx=floor(rPos)`, `ox = 0.5 + fma(-fDownscale, fpx, floor(rPos)) - jitter.x`
    (292-300). Since `fpx` is in display pixels and `rPos` indexes the render grid,
    `fDownscale` is render/display ratio (0.7/0.8/0.9/1.0 in the analysis below; at 1.0 it
    is 1:1).
  - `wDecay = histW * (1 - react)` (280); `wTransp = lerp(wDecay, 0.1, transp)` (281);
    `velFac = clamp(0.05 * velLen, 0, 1)` where `velLen = |mv * (3840,2160)|` (170-171,
    282); `wVel = lerp(wTransp, 0.25, velFac)` (283); `effHistW = min(wTransp, wVel)`
    (284).
  - `kBlendT = clamp(5.0 * effHistW, 0, 1)` (286); `tUpsample = float16_t(kBlendT)` (287);
    `invDownX = min(1.99, 1.0/fDownscale) - 1.0` (289);
    `kScale = f16(fma(clamp(2.5*effHistW,0,1), invDownX, 1.0))` (290).
  - **Kernel** `upsample_weight` (102-123): `scale` multiplies both offsets, `sd2 = min(4,
    sx^2+sy^2)`, `u4 = 0.399902344*sd2-1`, `u14 = 0.142822266*sd2-1`,
    `u25 = 0.25*sd2-1` (constants half `0x3666, 0x3092, 0x3400`); `w_win=u25^2`,
    `w_base=(u14^2)*w_win`, `w_lanc=fma(1.5625*u4, u4, -0.5625)*w_win` (half `0x3e40`,
    `0x3880`); returns `fma(t, w_lanc - w_base, w_base)`. At `t=1` this is Lanczos2 with
    negative lobes outside the centre.
  - **Gaussian 3x3 variance** (128-141, 330-503): per-tap `g = exp2(-3.31835938h * d^2)`
    (`kNegG` half `0xc2a3`), two-branch FP16 summation matching RDNA listing order; mean
    `meanCol = cRef + invGW*gM1`; `varCol = invGW*gM2 - dMean^2`; `stdCol = sqrt(|varCol|)`
    (496-503). `cRef` is tap 0 (-1,-1) decoded YCoCg (331).
- **Stage 4 / 5 accumulation** (505-541):
  - Current upsampled colour is clamped to the 3x3 min/max `mn9/mx9` (506-513);
    `currW = (upWSum > 6.1e-5) ? upWSum : 0`, then `currW = 0.0844594613 * currW` (514),
    with `0.0844594613` a fixed scale factor.
  - `gamma = 3.0 - 2.0 * max(max(1 - kBlendT, react), min(1, 0.05*velLen))` (518);
    `boxMax/Min = meanCol ± gamma*stdCol` (519-520).
  - If history is outside the box (523-532): `instab = image_3[5]`; `keep =
    clamp(clamp(2.5 * clamp(instab - 0.6, 0, 1), 0, 1) * kBlendT, 0, 1)`; history blends
    toward the clipped value with `keep` (531). At `instab >= 1.0` and `kBlendT=1`, `keep=1`
    → unclipped history is retained.
  - `totalW = med3f(1.0, currW + effHistW, 6.1e-5)` (534); `alpha = clamp(currW /
    totalW, 0, 1)` (535); `outY = clamp(fma(alpha, currY - histY, histY),0,1)` (537);
    `outCo/Cg = 0.499511242 * fma(alpha, currC - histC, histC) + 0.499511242` (538-539);
    store `(outY,outCo,outCg,totalW)` to `image_31[0]` (541). Output luma is clamped to
    `[0,1]`; Co/Cg are not clamped.

### 1.3 Behaviour at render scales 0.7 / 0.8 / 0.9 / 1.0

Shipped presets only expose 0.5/0.7/0.8 (`jogar.ps1:3,130,167`; visual JSON constants:
0.7 `3333333F`, 0.5 `0000003F`, 0.8 default `CDCC4C3F` / quality08 constant equal to
default), so 0.9/1.0 are not selectable by the shipped launcher; the algebra below is
source-derived for those scales. For 1920x1080 display output the render sizes are
1344x756 (0.7), 1536x864 (0.8), 1728x972 (0.9), 1920x1080 (1.0).

A source-derived FP16 model of the kernel/weights (phase sweep over display pixels ×
jitter −0.5..+0.5, steady static history `effHistW=1`, **not a GPU run**) gives:

| `fDownscale` | render size (1080p) | `kScale` max (`eff=1`) | steady `alpha` mean (range) | history retained | kernel `sum<=0` phases* | motion/edge point (`eff=0.1`): `kScale`, `t`, `alpha` at `histW=0.1` |
|---:|---|---:|---|---:|---:|---|
| 0.5 (ref) | 960x540 | 1.990 | 0.0136 (0.0014–0.0389) | 98.6% | 27.3% | 1.2475, 0.50, 0.504 |
| 0.7 | 1344x756 | 1.4286 | 0.0272 (0.0009–0.0511) | 97.3% | 1.8% | 1.1071, 0.50, 0.565 |
| 0.8 | 1536x864 | 1.2500 | 0.0361 (0.0315–0.0491) | 96.4% | 0% | 1.0625, 0.50, 0.585 |
| 0.9 | 1728x972 | 1.1111 | 0.0486 (0.0310–0.0649) | 95.1% | 0% | 1.0278, 0.50, 0.601 |
| 1.0 | 1920x1080 | 1.0000 | 0.0582 (0.0423–0.0777) | 94.2% | 0% | 1.0000, 0.50, 0.614 |

\*A phase where `upWSum <= 0` makes `currW=0` (`v3.comp:506-514`), so that pixel has
`alpha=0` (pure history) and can freeze until phase/jitter changes. This is a real
consequence of the unnormalized negative-lobe sum at low `fDownscale`; the 1.8% figure is
a model count, not a measured runtime fraction.

Details:
- **Kernel scale and negative lobes:** at `t=1`, `kScale = 1/fDownscale` (for
  `fDownscale ≥ 0.5026`, because `1.99` cap); at 0.7 the kernel covers ±1.43 render
  texels = ±1.0 display px. Sampled no-jitter phases at 0.7 give centre weights
  0.432–0.991, minimum tap −0.133, sum 0.509–0.957; at 1.0/zero-jitter the exact weights
  are centre `1.0`, axial `0`, diagonal `-0.125`, sum `0.5` (normalized: centre 2.0,
  diagonal −0.25). Thus the pass is **not** a plain bilinear upsample even at 1:1: it is
  an unsharp/ringing 3x3 kernel whose negative lobes vary with jitter phase.
- **Temporal weight:** in a static region, `effHistW` converges to 1 and `totalW` caps at
  1, so `alpha ≈ currW`; the current frame therefore contributes only ~2.7% at 0.7 and
  ~5.8% at 1.0 (mean), i.e. a time constant of roughly 17–37 frames at 60 fps. At
  `react=1`, `wTransp=0.1`; at 20 px/4K-frame motion, `velFac=1` and `effHistW` is capped
  near 0.25 (and min with `wTransp`); the box also tightens (`gamma` from 3 → 1).
- **Variance box:** static `gamma=3.0` (`mean ± 3σ`); with `react=1` or ≥20 px/4K motion
  `gamma=1.0` (tight); at `effHistW=0.1`, `kBlendT=0.5` → `gamma=2.0`. History is only
  clipped if it falls outside this box; `instab > 0.6` linearly relaxes clipping.
- **At 1.0:** `kScale=1` always (`invDownX=0`), but the render-scale pass still runs and
  still temporally accumulates (same 8x8 dispatch, 5.8% current); there is no dedicated
  "off" path in this shader. At zero jitter the kernel is still the 1/−0.125 diagonal
  sharpener; with jitter it resamples the same 3x3 taps with phase-dependent weights.

### 1.4 Why hair/graphics look soft or shimmer

Softness sources (all supported by source and existing docs):
1. **Upscale ratio:** 0.7 = 1344x756 → 1920x1080 (1.43x linear, 49% of pixels), vs PS5 base
   0.8 (64% of pixels) and 1.0 (100%). This is the largest geometric loss (`v3.comp:277-300`).
2. **Long temporal tail:** `alpha` ~2.7–5.8% in steady state (above table), so static
   detail is an exponential average dominated by history; moving hair/edges lag and smear,
   and any residual phase-dependent ringing/detail is mixed over many frames. In motion,
   alpha rises (table `eff=0.1` ~0.56–0.61) and the box tightens; the transition is where
   ghosting/clipping artifacts occur.
3. **Reconstruction is a sharpening/ringing kernel with negative lobes**, not a
   blur-only filter (`v3.comp:102-123, 330-515`). At 0.7 the normalized negative taps can
   be significant (−0.13 raw, up to ~−0.4 relative to a small sum at some phases); this
   adds halos/edge contrast that can shimmer as jitter changes weights. The final current
   colour is clamped to the 3x3 min/max (`506-513`), which limits over/undershoot but does
   not remove ringing inside that range.
4. **History clamp at 3σ + instability bypass:** `gamma=3` is wide (keeps near-outliers);
   `keep` retains unclipped history when `instab>0.6`, especially for bright unstable hair
   pixels (`523-532`). This preserves highlights but can retain bright specks/trails for
   several frames instead of removing them.
5. **Filmic/tonemap/grain:** film grain is OFF in the shipped visual profiles (so it cannot
   mask residual aliasing), and the base route has **no host FSR/RCAS**: existing smoke log
   shows `FSR: on, sharpness 0.00` but zero `FSR request:` lines (base route does not emit
   PSSR2 requests), so `KYTY_FSR_SHARPNESS=0.0` is inert in the base route; `--fxaa false`.
6. **Colour-space/quantization:** history Y is decoded through the quadratic curve and
   re-quantized to 15 bits (`263-273`), Co/Cg through 2.001953/0.499511 (`258-261, 538-539`);
   output Y is clamped to `[0,1]` (`537`). This is faithful to the pass but costs highlight
   headroom and adds FP16 rounding; it does not by itself create softness at 0.7.

Shimmer sources:
- **Subpixel thin geometry + specular:** hair strands/OIT coverage is subpixel at 0.7, and
  the 5429 glint term is a steep analytic `exp2` peak (section 2.2). Even after 0.25
  attenuation, view-dependent white terms vary strongly per pixel/frame; TAAU's low alpha
  and 3σ/keep logic cannot fully remove a moving subpixel peak.
- **Phase-dependent kernel/jitter:** the negative-lobe weights depend on `ox/oy`
  (`299-300`) and `kScale` (`290`), which change with jitter every frame; temporal blending
  averages but does not eliminate the residual pattern, especially at high-contrast hair
  edges.
- **Strand coverage/OIT:** `2ef93a49` does 8x8 depth-slab OIT with quantization and a
  fragment budget (section 2.5); coverage/ordering aliasing can add temporal flicker
  independent of lighting. `37eda09a` cannot fix geometry aliasing that happens before it.
- **Exposure changes (`s20`):** if runtime `s20 != 1` is exercised, the history luma path
  applies `s20` through the FP16 bit-pattern operation above; a wrong/odd scaling relative
  to current exposure would show as brightness pumping/ghosting on exposure transitions.
  This has no runtime dump evidence either way.

### 1.5 Does the shipped replacement match guest semantics?

- **Proven at the tested point:** `<lab>/study5/37eda09a71af8251_v3.comp` recompiles
  byte-exact to the shipped SPV; `<lab>/HANDOFF.md:185` records `taabench` vs the in-game
  translation `55bb462e03c55ca7` (31 runs): `uReset=0` (no history) tol 0, max 0.00195,
  0.598→0.212 ms; `uReset=1` (history, normal) tol 0 (v2 had 66,655 tol mismatches / max
  0.0298), max 0.00195, 0.814→0.482 ms; 64 regs, 0 LDS, 0 spill. Source constants/order
  were matched to the RDNA listing (comments at `102-141, 224-273, 330-503`), and the
  interface/caps match the shipped file. Existing smoke log line 36 shows the replacement
  actually loads on RDNA1 (`subgroup 0`, replacement 45/45).
- **Not proven:** `taabench` fixes `W=H=2560x1440` (`taabench.cpp:296`), `fDownscale=1.0`
  (`314`), `s20=1.0` (`316`), `reset` values (`317`), one jitter (`28/29` at `312-313`,
  0.25/−0.35), synthetic masks/MVs/instability (`326-358`); it has no 0.7/0.8/0.9 or
  `s20!=1` case. The real smoke log proves load and 0 errors, not pixel equivalence at 0.7.
- **Verdict:** at its verified point the replacement is faithful; there is no evidence it
  adds extra flicker compared with the translation. Disabling it only falls back to the
  slower translation (~+0.3 ms/f with history in lab) and cannot fix the intrinsic
  TAAU/0.7 aliasing. The main open semantic risk is the `s20` FP16 path when exposure
  changes; it should be A/B'd against the translation (disable 37eda in a temp replace dir)
  in a scene with exposure change before treating v3 as proven for all frames.

### 1.6 Can tuning TAAU improve clarity without ghosting/fps loss?

**Knob reality (source-derived):**
- `kBlendT = clamp(5.0*effHistW,0,1)` saturates at `effHistW ≥ 0.2`; `kScale` saturates at
  `effHistW ≥ 0.4`. In static content `effHistW→1`, so changing `5.0` or `2.5` has **no
  steady-state effect**; it only changes transition frames (motion/react).
- At steady state, increasing clarity requires either widening the kernel radius
  (`invDownX` multiplier > 1, or a direct `kScale` floor), reducing history retention
  (raising `currW` scale / lowering `totalW` cap), or reducing ringing/box clipping. Wider
  Lanczos → more negative lobes/halos/shimmer; higher current weight → less smear/ghost but
  more temporal aliasing; tighter box → less ghost/firefly persistence but more clipping;
  lower `tUpsample` → fewer halos but softer. There is **no free clarity knob**; fps is
  essentially fixed because the pass already runs once at 8x8 with no extra samples.
- The instability keep (`2.5 * clamp(instab-0.6,0,1)`, line 530) is another lever: lowering
  2.5 or raising the 0.6 threshold clips unstable history sooner (less bright trail) at the
  risk of clipping real highlights.
- Any change keeps the same dispatch/interface/caps; ALU change is tiny, so fps neutral
  (v3 lab 0.482 ms vs translation 0.814 ms with history; real fight zone 1.34 ms/f in
  `<lab>/HANDOFF.md:140`).

**Compiled candidates (temp `<TEMP>/taa-hair-deep/spv`, glslang 16.7.0
`--target-env vulkan1.3 -V`, all `rc=0`, `validate` RESULT: OK, interface identical to
shipped):**

| Candidate | Source edit (line) | Size / MD5 | Intended effect | Risk |
|---|---|---|---|---|
| `taa_base` | none (`v3.comp`) | 65,924 / `b31c1c1420459775462d1b9a609c8d42` (= shipped) | control | — |
| `taa_sharp_kernel` | `invDownX = 1.15*(…)` (289) | 65,960 / `2284e399d92259e04a570ad1daaf75d1` | wider Lanczos radius at <1.0 (0.7: 1.4286→1.4929) for sharper edges/detail | more negative lobes/halos/shimmer; +1 `OpFMul` |
| `taa_alpha_14` | `currW = 0.1182432458*currW` (514; 1.4×) | 65,924 / `3e8e764530f29b5be11c0b63ed8fe1ec` | mean alpha 0.027→~0.038 at 0.7 (faster response, less smear/ghost) | less temporal averaging → more shimmer/aliasing |
| `taa_tight_box` | `gamma = fma(-1.5, …, 3.0)` (518) | 65,924 / `ac765d124bae7775335cb2ad8f41fb7e` | box ±3σ→±1.5σ static; clips out-of-range history sooner | may clip legit highlights, increase sparkle/clipping |
| `taa_t08` | `tUpsample = 0.8*kBlendT` (287) | 65,960 / `20a9d8bef4b912e26c708fd460a02254` | 20% less Lanczos blend → fewer negative lobes/ringing | softer; useful control to separate ringing vs detail |

Recommendation: A/B `taa_base` vs `taa_alpha_14` (clarity/smear) and `taa_sharp_kernel`
(sharpness/ringing), with `taa_t08`/`taa_tight_box` as controls. Reject if any increase in
temporal head-ROI flicker or halo; do not claim a clarity win from a single still.

---

## 2. Hair `5429ea1e35018eb5` and `2ef93a49dbbed099`

### 2.1 Shipped files, all three interfaces, wave metadata

| File (`<repo>/shaders/…`) | Size (B) | MD5 | SHA-256 (prefix) | Interface facts from SPIR-V |
|---|---:|---|---|---|
| `5429ea1e35018eb5_iface_ebc6bb5a670c5b1c.spv` | 490,816 | `f58f192218dcad058bc31e83825b3a09` | `da3059f7…` | LocalSize `64x1x1`; `image_3[9]` 2D, `image_4[5]` 2DArray, `image_24[3]` 2D; no b25 |
| `5429ea1e35018eb5_iface_e2f8c63357d4d37f.spv` | 490,828 | `b00d5423bda474507288c34e5e7e5917` | `6e540fd4…` | LocalSize `64x1x1`; `image_3[8]`, `image_4[6]`, `image_24[3]`; `-DVARIANT_R615` |
| `5429ea1e35018eb5_iface_f3bbb940ab64083b.spv` | 491,004 | `f3c3077f0502d0115b5c2b0d5e7ea577` | `e01c4557…` | LocalSize `64x1x1`; `image_3[9]`, `image_4[5]`, `image_24[2]`, **`image_25[1]` 2DArray**; `-DVARIANT_F3BBB` |
| `5429…iface_ebc6….meta` | 64 | `40f1562e2de69a8cedde5df3c7a51483` | `c758eeac…` | bytes `6d 69 6e 5f 73 75 62 67 72 6f 75 70 3d 31 0a …` = `min_subgroup=1\nmax_subgroup=128\nfeatures=bda,float_controls_f32\n` |
| `5429…iface_e2f8….meta` | 64 | same `40f1562…` | same `c758eeac…` | same agnostic meta |
| `5429…iface_f3bbb….meta` | 64 | same `40f1562…` | same `c758eeac…` | same agnostic meta |
| `2ef93a49dbbed099_iface_20234946a427bcad.spv` | 113,416 | `aead205f917ab99d78fbffee6c481ca4` | `1b622ff1…` | LocalSize `256x1x1`; caps include `GroupNonUniform,Arithmetic,Ballot`; 2 ballots, 3 `BallotBitCount`, 1 `Broadcast`, 8 barriers, 2 memory barriers, 2 atomicOr, 2 atomicExchange, 3 image writes |
| `2ef93a49dbbed099_iface_20234946a427bcad.meta` | 148 | `ba28018c520919ea875422268e5dacce` | `d02fa163…` | CRLF; `required_subgroup=64`; `features=bda,float_controls_f32`; comment says native wave64 |

- All 3 `5429` SPIR-Vs: `GLCompute main`, `LocalSize 64x1x1`, modes `DenormPreserve 16` +
  `SignedZeroInfNanPreserve 32/16`, caps `Shader,Int16,ImageGatherExtended,StorageBuffer16BitAccess,DenormPreserve,SignedZeroInfNanPreserve,PhysicalStorageBufferAddresses`;
  builtins `LocalInvocationIndex`, `WorkgroupId`; 2 `OpControlBarrier` and 2 `OpAtomicOr`
  (for `shared uint wg_any_ibl`, source lines 475, 3236-3238), no subgroup ops → wave-size
  agnostic meta is appropriate. Note: the source header comment (lines 3-4) says "0 shared
  memory, 0 barriers"; the shipped binary/real source have one shared uint and two
  barriers for the IBL any-lane check.
- All three interfaces were hit in the existing 2026-12-23 smoke log:
  lines 56 (`ebc6`), 74 (`e2f8`), 83 (`f3bbb`), all `subgroup 0`; 53 total
  `shader-replace:` lines and grep count 0 for `Error|Fatal|materialize-failed`; line 21
  `portability: … subgroup=64(min=32,max=64,ctrl=1,wave64=1)` and line 25 `FSR: on, sharpness 0.00`,
  zero `FSR request:` lines. This is runtime load evidence, not a screenshot comparison.
- **Provenance discrepancy:** `<lab>/study16/5429ea1e35018eb5.comp:431-432` is still the
  **unattenuated** source (`out_glint = glint_exp * glint_w; out_r0 = M.x * a0;`); compiling
  it gives 490,776 / `c4860d48…` (default) and 490,788 / `2980a74c…` (`R615`). The
  attenuation and `VARIANT_F3BBB` exist only in temp: `<TEMP>/5429_attenuated.comp:431-432`
  and `<TEMP>/f3bbb_work/f3bbb.comp:439-440, 70-83, 911+` (not in `<lab>`). To reproduce
  shipped files, use `f3bbb.comp`; to maintain the fix, save it to `<lab>/study16` (and
  `5429_attenuated.comp`/its diff) — without it, the lab tree only reverts to the pre-fix
  build. Docs saying lab source was edited are inaccurate for this snapshot.

### 2.2 `5429ea1e` lighting terms: probe / skylight / glint / R

All line numbers in `<lab>/study16/5429ea1e35018eb5.comp` unless noted. The file defines
the Marschner/d'Eon BSDF in `evalHairBSDF` (356-476).

- **LUT decode / R lobe:** `M = SAMPLE_LUT288(u_lut, h.v32, 0.0)` (392); if
  `useLut23` it blends layers 1/2 with `h.v30`/`h.v68` (395-399). `M.y/z/w` feed R1–R3
  (TT/TRT/TRRT, lines 433-435), `M.x` feeds `out_r0`. `a0` is the dual-scatter term from
  `IMG4_0` (2D array): `n0 = layer 0` (408/424), `a0 = n0.x` without dual or
  `fma(v56, d0, n0.x)` with dual (411-422); `out_r0 = M.x * a0` (432). It is a **white**
  (not absorption-tinted) R surface lobe; R1–R3 are multiplied by `c0/c1/c2` and MS by `c3`
  (433-470).
- **Glint:** `glint_exp = exp2(0x4106927e + 0x3fb8aa3b * (logI0 + arg0) + 0xc4753de5)`
  (393), with `arg0 = 0xc42a2974 * sinTiTo` (385),
  `x_bess = 0x442a2974 * cosTiTo` (389), `logI0` from the 3-branch I0 approximation
  (375-389). Decoded constants: `0x4106927e=8.4107647`, `0x3fb8aa3b=1.4426950`,
  `0xc4753de5=-980.9671`, `0xc42a2974=-680.6477`, `0x442a2974=+680.6477`; the
  ±680.6477·(cos/sin) and −980.967 in the exponent make this a very steep white specular
  peak. `glint_w = n1.x * h.v56` (411) where `n1 = IMG4_0` layer 1 at `(v31, phi_u)`;
  `h.v56` is a material/dual-scatter weight computed in Section 3 (around 1256-1280; 1412
  sets `s56_b = (0 < v56)` and 1437 `hctx.useDual = s56_b`). Without dual, `glint_w = 0`
  (423). `out_glint = glint_exp * glint_w` (431), added equally to R,G,B in the
  accumulation (e.g., local sum 1543-1545: `v11=v6+v11`, `v12=v6+v12`, `v3=v6+v3`).
- **Local lights:** Section 4 (1439-2756) calls `evalHairBSDF` at 1489, multiplies by
  light colour/attenuation/shadow, and uses `IMG4_1` (line 1644) as a per-light 2D-array
  sample; adds to `v36/v37/v38`.
- **Reflection probes:** Section 5 (2757-3233), probe list from `buffers[16]` (2757-2769);
  calls `evalHairBSDF` in both branches at 2930 and 3126. Samples `IMG4_2` (scalar) and
  `IMG4_3` (colour) via `SAMPLE_CUBE_ARRAY` (line 191 macro, uses `cubeRemapUV`), at 3005 /
  3011 (dual/key path) and 3195 / 3196 (other path); layers are `6*probe + face`; probe
  colour multiplies the BSDF sum (`v0..v3`, 3031-3033 etc), weighted by scalar/roughness.
  Swap comment on 3005/3011/3195/3196: `RDNA T# off160 = scalar, off128 = colour`; this is
  the cloud-16 cube swap.
- **Skylight / global IBL:** Section 6 (3235-3332): only executes if any active lane sets
  `v0 != 0` (`wg_any_ibl`, 3236-3244); calls `evalHairBSDF` at 3254, samples `IMG4_4` cube
  array at 3297, weights `v0/v1/v2 *= v75` (3315-3317), then adds with `s9`:
  `v74 = fma(s9,v0,v74)`, `v15 = fma(s9,v1,v15)`, `v16 = fma(s9,v2,v16)` (3323-3330).
  `s9` is loaded from b2 offset 3056+1 (line 606); `s8` from offset 3056+0.
- **Directional sun / final store:** Section 7 (3334-3521): calls `evalHairBSDF` at 3366
  and sums sunlight/ambient; final `v0/v1/v2 = s8 * v4/v5/v6` (3495-3497), `vcc_lo` at
  offset 776 (3498-3502), optional half-float emissive from `buffers[17]` (3503-3517), then
  `storeB6RGBA16F(v53,...,v0,v1,v2,v3)` (3519). `packF16FiniteSat` (318-329) only clamps
  finite values above half max `0x477fe000` (65,504); it does **not** clamp to 1.0, so the
  RGBA16F output preserves HDR values up to 65,504.

**Attenuation application:** temp `f3bbb.comp:439-440` changes only:
```
out_glint = glint_exp * glint_w * 0.25;   // was glint_exp * glint_w
out_r0    = M.x * a0 * 0.5;               // was M.x * a0
```
Because it is inside `evalHairBSDF`, it applies to **all** 5 call sites (local lights,
probe branch A/B, skylight, sun). It does not change probe/sky cube samples themselves,
light colours, `r1/r2/r3/ms`, `a0`/`M` computation, or base colour inputs (`b6`/`v26`/
`c0..c3`).

### 2.3 Attenuation side effects for darker hair

- Both attenuated terms are **white** and additive. `out_r0 = M.x*a0` is the broad surface
  R lobe; `out_glint` is the narrow, very high dynamic-range specular peak. Halving R0
  subtracts `0.5*M.x*a0` white from every lighting source (including probes/skylight/sun);
  quartering glint subtracts `0.75*(glint_exp*glint_w)` white. All coloured absorption/
  transmission terms (`r1..r3`, `ms`) stay at 1.0.
- For **dark hair**, `c0..c3` are small, so the tinted TT/TRT/TRRT/MS lobes are dim and
  the white R/glint often dominates rim/backlit sheen; the attenuation therefore darkens
  and flattens dark hair/beards the most, especially against bright arena/skylight probes.
  For **gray/white hair**, the base/absorption terms are already bright, so the same
  absolute reduction is a smaller fraction of the highlight, but it still removes white
  specular energy. Base hair colour is unchanged, so a naturally gray crown stays gray;
  only the white specular contribution is reduced. This is a visible art-fidelity tradeoff
  and a deviation from PS5/guest output (not a correctness fix).
- No `b6` base-colour dump exists on disk (checked `%TEMP%` and the repo/lab for
  `_dispatch_dumps`/`5429` dumps: none), so the split between natural-gray albedo and
  R/glint/probe output for the tutorial crown remains unproven. The existing HAIR doc's
  pixel stats (hair ROI: no pixels with min RGB ≥ 200; luminance p99 ~162, median ~58)
  describe a mid-gray highlight before the attenuation, not clipped white.

### 2.4 Masked/specular-only tweak vs higher-quality sampling

- **Current tweak is already lobe-masked** (only R0 + glint; no diffuse/transmission/MS
  change), but it is **not** masked by material or brightness: every hair gets 0.5× R0
  and 0.25× glint, including low/mid sheen on dark hair. To reduce sparkle without the
  dulling side effect, the useful levers are:
  1. **Lobe-selective attenuation** — keep glint suppressed (it is the sharp subpixel
     flicker term) but restore R0 (or tune 0.5→0.75). Candidate `hair_glint_only` does
     `glint*0.25, r0*1.0`; `hair_r075` does `0.25/0.75`; `hair_g015_r075` does
     `0.15/0.75`. These are cheap scalar edits (no extra samples); A/B tells whether the
     crown/white is R0 or glint.
  2. **Brightness soft-knee** — `hair_softknee` keeps low/mid R0 and glint at 1.0 and
     compresses only bright peaks: `_rk = smoothstep(0.25,1.0,max(r0))`, `_gk =
     smoothstep(0.125,0.5,g)`, `out_glint = g*mix(1,0.25,_gk)`, `out_r0 =
     r*mix(1,0.5,_rk)` (temp `hair_softknee.comp`, +~556 B SPIR-V, same interface). This
     is the best “no dulling” concept but the thresholds are not calibrated against real
     pixel values without a dump; if low-level glint still sparkles it will fail the
     flicker metric.
  3. **Do not change base colour** (`b6`/`v26`/`c0..c3`); that would recolor natural gray
     hair and be irreversible without another dump.
- **Higher-quality sampling is not a substitute for the analytic peak:** `glint_exp` is a
  procedural `exp2` function of view/light geometry (393), not a texture-filtering
  artifact; `IMG4_0`/`IMG3_5` are LUT lookups (`407-408`, `406`) and probe/sky samples are
  prefiltered cube arrays with explicit LOD (`191`, `3005/3011/3195/3196/3297`). More taps
  or higher LOD would blur/spread the reflections (dulling) and cost ALU/LSU; it cannot
  remove subpixel aliasing of the analytic glint spike. Real aliasing reduction requires
  higher render scale (0.8 is measured ~49–53 fps vs ~57 in `docs/FIDELITY-MAX-PLAN.md`,
  not free), FXAA (blur), or a temporal/supersampling pass (new cost). The 0.25 glint
  attenuation is the cheap, effective knob; R0 attenuation is the dulling one.

### 2.5 `2ef93a49dbbed099` (strand raster + OIT resolve)

- Lab source `<lab>/study13b/2ef93a49dbbed099.comp` (compiled copy 112,272 B /
  `83ea181c…`) and `<lab>/study5/2ef93a49dbbed099.comp` (111,788 B / `cc3ba10e…`) are
  both **not** the shipped binary (113,416 B / `aead205f…`). Shipped is the Dec-10 testing3
  root build; statically it has full 64-lane ballot logic (`BallotBitCount` ×3,
  `Broadcast` ×1, no `.x` half truncation), unlike both lab sources which do
  `bitCount(line_ballot.x)` / `bitCount(act_ballot.x)` (study13b lines 638, 793; study5
  lines 635, 790) while intended for subgroup 64 → at 64 lanes they drop lanes 32–63 and
  double-count 0–31. Do not rebuild/install lab 2ef with `required_subgroup=64`.
- Function: persistent 256-thread workgroup (4 virtual wave64s, 16x16 tile), Catmull-Rom/
  Hermite strand segments (`one_minus_tension = 1-CBF(45)`), per-pixel 8x8 depth-slab OIT
  (`z_bin = cvtu(63 * ...)` line 843; `bucket = (z_bin>>3)&7`, `sub = (z_bin<<1)&14`,
  844-845), front-to-back FP16 sub-bucket accumulation (881-977), colour read from b9
  `loadFormatted(9u, ...)` (821-822) quantized to 11-11-10 (`rgb111110`, 828-830), output
  `image_31[0]` RGBA16F, `image_31[1]` depth, `image_36[0]` ids (1016-1023).
- Quality knobs are constant-buffer values: `s48_num_buckets = CB(27)` (400), `s50_frag_budget
  = CB(29)` (402), `s46_t_cutoff = CBF(23)` (395), `s45_opac_scale = CBF(22)` (393). Raising
  buckets/budget or lowering cutoff increases OIT accuracy/coverage at GPU cost and could
  reduce coverage/ordering shimmer, but **does not change 5429 glint intensity**; it is a
  different fix axis and needs CB dumps to know current defaults. It adds no white term
  (`b9` is the only colour input), so it cannot explain the white crown by itself.

### 2.6 Compiled hair candidates (temp, all three interfaces)

Baseline `hair_f3bbb_base` (from `<TEMP>/f3bbb_work/f3bbb.comp`) reproduces shipped
exactly: `ebc6` 490,816 / `f58f1922…`; `e2f8` 490,828 / `b00d5423…`; `f3bbb` 491,004 /
`f3c3077f…`. All candidates compiled with `--target-env vulkan1.3 -V` (plus
`-DVARIANT_R615` / `-DVARIANT_F3BBB`), `rc=0`, `validate` RESULT: OK, and SPIR-V
interface/caps/descriptors/builtins equal to shipped for every interface (`checks` script;
no extra bindings/caps).

| Candidate (`src`) | ebc6 (size / MD5) | e2f8 (size / MD5) | f3bbb (size / MD5) | Diff vs baseline |
|---|---|---|---|---|
| `hair_f3bbb_base` (control) | 490,816 / `f58f1922…` | 490,828 / `b00d5423…` | 491,004 / `f3c3077f…` | shipped |
| `hair_r075` | 490,816 / `6b4200837dd323c1c80056992535f0cc` | 490,828 / `35d7a8d1e8eb8341f4b5aad27dd2d74c` | 491,004 / `1f0543eee9aae4487f614d3e6915e93f` | `r0*0.75`, glint unchanged |
| `hair_glint_only` | 490,796 / `a50e66ec722fc1594b6b0acec83aec3b` | 490,808 / `b47b60106a22b6446053fb2203e0edfa` | 490,984 / `004176065934d9f6d25d6b0f8d315b11` | `r0*1.0`, glint 0.25 only |
| `hair_softknee` | 491,372 / `9f9a34b0fed9cfe37a61828cd29e3836` | 491,384 / `32ee7b9c5746d11d6941e71478542d78` | 491,560 / `fed44832c7fcc95b8a21fdcf3b678bca` | soft-knee bright-only R/glint |
| `hair_g015_r075` | 490,832 / `6441300e0fe01454adf5b6b7f53a8f97` | 490,844 / `e66c576d20021cc94bf34e24674df7f0` | 491,020 / `d19053480bfbaa0d630c86a3475aec5a` | glint 0.15, r0 0.75 |

All four candidate families keep the same `min_subgroup=1/max_subgroup=128/
features=bda,float_controls_f32` meta; no new sampling instructions (only ALU edits; opcode
deltas: `hair_glint_only` loses 1 `OpVectorTimesScalar`; `hair_softknee` adds 3 AccessChain/
8 Load/4 Store/6 ExtInst; `r075`/`g015_r075` byte-size changes from constants only).

---

## 3. Proposed A/B validation (no repo edits, no game launch by this audit)

Use the existing `tools/shader_ab.py` workflow (`docs/SHADER-AB.md`). Never write candidates
to `<repo>/shaders`; `jogar.ps1` forces `KYTY_SHADER_REPLACE=$root/shaders`, so copy
`jogar.ps1` to a temp `jogar-ab.ps1` and alter only `$root` and that line (Option A in
`shader_ab.py plan`), or use the direct `kyty_emulator.exe` command with the exact env/args
from `jogar.ps1:195-300`. Keep `KYTY_REPLACE_PORTABLE_V2` unset (schema v1).

1. **Validate/prepare (already done offline):**
   ```
   glslang.exe --target-env vulkan1.3 -V -o <temp>\candidate.spv <temp>\source.comp
   glslang.exe --target-env vulkan1.3 -V -DVARIANT_R615 -o <temp>\candidate_e2f8.spv <temp>\source.comp
   glslang.exe --target-env vulkan1.3 -V -DVARIANT_F3BBB -o <temp>\candidate_f3bbb.spv <temp>\source.comp
   python -B tools/shader_ab.py validate --spv <temp>\candidate.spv --meta <repo>\shaders\<matching>.meta
   ```
   For TAAU:
   `python -B tools/shader_ab.py prepare --hash 37eda09a71af8251 --iface 46991d19236c9631 --candidate <temp>\taa_alpha_14.spv --meta <repo>\shaders\37eda09a71af8251_iface_46991d19236c9631.meta --workdir <temp>\ab\taa_alpha_14 --copy`
   For hair, make one temp replace dir per candidate family with all 45 pairs copied and
   all three `5429ea1e35018eb5_iface_{ebc6,e2f8,f3bbb}` SPVs swapped (use
   `shader_ab.py prepare` for each iface if preferring separate dirs; if a dir only swaps
   one iface, the other permutations still run baseline and can hide the change).
2. **Run baseline/candidate pairs** (same scene, camera, preset `-Quality 0.7`, warm shader
   cache; interleaved A/B/A/B; no other process using the emulator):
   `powershell -NoProfile -ExecutionPolicy Bypass -File tools\game_smoke.ps1 -RunGame -Game
   <PPSA23566-app0> -Quality 0.7 -DurationSeconds 60-90 -ScreenshotSeconds
   20,21,22,23,24,25 -ArtifactsDir <temp>\ab\<run>` for baseline; for candidate run the
   temp `jogar-ab.ps1` with same args (or replicate its env/args directly) and copy the log
   to `<temp>\ab\<candidate>\jogar.log`. For exposure testing, add a scene/frame where
   brightness changes; for 0.8 use `-Quality 0.8`.
3. **Log gates (must pass before judging fps/visual):**
   - TAAU: `shader-replace: 37eda09a71af8251 ... -> 37eda09a71af8251_iface_46991d19236c9631.spv ... subgroup 0`;
     hair: all three `5429ea1e35018eb5 ... -> ..._iface_{ebc6,e2f8,f3bbb}...spv ... subgroup 0`
     (current smoke log lines 36/56/74/83); **no** `5429ea1e35018eb5 kept:` or
     `37eda09a71af8251 kept:`; `2ef93a49` remains `subgroup 64`; `0df40019` subgroup 64;
     `replacements=shaders(45/45)`; grep count 0 for `Error|Fatal|materialize-failed`; no
     Vulkan validation errors; base route still 0 `FSR request:` lines (do not set Pro mode).
4. **Visual/hair metrics (same crop across all runs):**
   - `python tools/visual_guard.py --frames <shots> --baseline-dir <baseline_shots>
     --hair-crop 0.31,0.14,0.45,0.33 --hair-brightness 150 --hair-saturation 45
     --hair-threshold 0.10 --json --fail-on-anomaly` (hair crop from
     `docs/HAIR-FIDELITY-ANALYSIS.md`; tune only if framing differs, keep identical between
     A/B).
   - Head ROI crops: report median/mean luma, p95/p99, saturation, bright-low-sat ratio,
     and **temporal flicker** = mean/p95 absolute luma difference between consecutive
     frames in the 6-frame burst, plus count/p99 of large toggles. Sharpness control =
     gradient/Laplacian energy on hair/edges.
   - Acceptance: no white crown/pale patch return (visual_guard crop ratio not worse than
     baseline + margin; manual head crop), temporal flicker not worse than baseline (or
     improved for hair candidates), dark-hair median luma not reduced by more than ~3–5%
     for “no dulling” candidates (or within noise); TAAU sharpness must not increase
     halo/ringing or ghosting; check stills and burst manually. Because `visual_guard` is a
     heuristic, human/PS5 comparison is required for final sign-off.
5. **FPS/GPU time:** `python -B tools/shader_ab.py compare --baseline-log <base.log>
   --candidate-log <cand.log> --json --visual-ok "hair/skin/shadow checked"` and
   `tools/bench.py`/`fightreport.py`. Pass = both logs 0 Error/Fatal/materialize-failed,
   interleaved median delta ≥ −0.5 fps (target neutral; never lose >1 fps), no new
   pipeline stalls. Expect ~0 ms change for all ALU-only candidates; 5429 is ~0.53–0.79
   ms/f in lab notes and 37eda ~0.48 ms with history (translation 0.814) at 2560x1440.
6. **Promotion/rollback:** only after multiple clean runs and visual sign-off, back up the
   shipped pair and copy one candidate family into `<repo>/shaders`; otherwise leave repo
   untouched and delete temp workdirs. `shader_ab.py` temp dirs have `rollback.ps1`.

## 4. Limits and open evidence

- No game launch or GPU timing/visual run was performed by this audit; the only runtime
  evidence is the pre-existing 2026-12-23 smoke log/artifacts (`<TEMP>/ufc6_smoke_shaderup`,
  median fps 55.2/55.1, 3 screenshots, 0 errors), which shows current shipped files hit and
  FSR is inert in base, not candidate quality.
- No `5429`/`2ef93a49` dispatch dumps exist on disk, so base colour `b6` vs specular
  contributions and `s20` runtime value, `2ef` CB defaults, and actual per-frame instab
  values are unknown; no claim is made about the exact fraction of the gray crown due to
  albedo vs lighting.
- TAAU equivalence is proven only by `taabench` at 1:1/2560x1440/`s20=1`; the render-scale
  table is a source-derived FP16 model, not a GPU measurement. `spirv-val` is not installed
  in this environment; validation is glslang compile + grammar parse + `shader_ab.py`
  shallow validate.
- `f3bbb.comp` and the attenuated 5429 source exist only in `%TEMP%`; lab still has the
  unattenuated source. Save them to `<lab>/study16` before relying on reproducibility.


## Runtime adoption (2026-12-24)
- `taa_alpha_14` adopted in shipped 37eda09a after smoke: loaded iface 46991d19, 0 Error/Fatal, clean fight screenshots; intended less smear/ghost with faster temporal response.
