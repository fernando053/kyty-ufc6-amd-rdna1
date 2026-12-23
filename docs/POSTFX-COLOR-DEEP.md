# Post-FX color / sharpening deep audit (`eb327e4a`, `8c58173e`, `bf924ea0`)

Date: 2026-12-23. Scope: static/deep analysis of the three shipped post-FX replacement
fragment shaders and the current visual profile. Only this file was written in the repository.
Temporary recompiles, Python models and candidate SPVs were written outside the repository
under `<user>/AppData/Local/Temp/postfx-deep/`. No game launch, no
`shaders/`/`eboot` edit, no `.crush` access, no commit/push.

Placeholders:

- `<REPO>` = `<repo>`
- `<LAB>` = `<source-clone>/ufc6/lab`
- `<TOOLS>` = `<user>/Desktop/tools/glslang/bin/glslang.exe` (glslang 16.7.0)
- `<TEMP>` = `<user>/AppData/Local/Temp/postfx-deep`

## 0. TL;DR

1. **Shipped binaries are exactly the reviewed study-17 GLSL, but there is still no guest-dump
   parity proof.** All three shipped SPVs recompile bit-exactly from
   `<LAB>/study17/*.frag` with `glslang --target-env vulkan1.3 -V` and are byte-identical to
   the lab `study5/replace` and `amd-audit/replace-amd2` copies (hashes in §1). No
   `spv_*_r*.spvasm`, guest SPIR-V or dispatch/UBO dump exists on disk (`<LAB>/study17` has only
   the 10 source/comp files; `<LAB>/HANDOFF.md:339/342` records the earlier Pro audit as
   interface/exec-mode parity only). The instruction-by-instruction claim therefore rests on
   the source comments, not on an independently re-runnable guest-vs-replacement diff.
2. **ACES/tone math in `eb327e4a` checks out.** ACEScct encode/decode constants are the exact
   nearest FP32 values of the ACEScct equations; the Rec.709→AP1 D65 matrix is the standard
   matrix; encode/decode continuity is exact at the cut (`0.15525115`), round-trip error is
   `<= 6e-7` relative for `x≈0.001..222` (at `x=1e-6` it is `~1.2e-4` relative, absolute
   `~1e-10`, from FP32 slope/offset rounding), and values above `222.86` saturate at the LUT
   top cell; the 32³ tetrahedral classification/weights match the standard simplex on 100,000
   random samples and ties. No ACES/LUT math change is recommended.
3. **Two real, source-visible quality risks are in the post-FX math boundaries, not in the
   constants:**
   - **Highlight ceiling in `eb327e4a`:** ACEScct encode is clamped to `[0,1]`, so scene-linear
     values above **~222.86** map to the top LUT corner. Bloom is added **before** exposure and
     the LUT encode (`eb327` lines 301–330 before 347–376), so bright bloom/speculars can be
     pushed into a flat white LUT cell (washed/clipped highlights). This is inherent to the game
     design; the safe lever is bloom gain (`buf0[20..22]`, candidates `bloom_x0.75/x0.5`).
   - **`8c58173e` quantizes through FP16/FP32 half curve math:** in a Python model of the exact
     shipped GLSL half/FMA order, a uniform color passed through the shader with sharpness 0
     changes by up to **12 half-ULP for 0..1 values** (mean 2.0) and by up to **1.44% of the
     max channel / 1.35% luma for random 0..1 colors** (p99 0.72% luma). For values 0.5–1.0,
     1,024 input FP16 codes collapse to **111 distinct output codes** (~6-bit relative
     precision, like R11G11B10F). This is harmless if the downstream target is R11G11B10F
     (likely, because the dither scale matches it) but is real precision loss if the target is
     RGBA16F. Confirm the target format with a runtime log/Nsight or with the temp `diag_copy`
     diagnostic before calling it a bug.
4. **Sharpening is luma-only, edge-aware, and its strength value is unknown.** The 5-tap cross
   Laplacian is mathematically consistent (`w_center=2*(wh+wv)`), but `sharpness` is read as a
   half from `uniform_buffers[0].d[ubo_base+10] & 0xffff` and its runtime value is not on disk.
   Modeled response at `k=1.0`: isolated bright dots +11–19% linear, 1-pixel step edges
   +4–8%; at `k=1.5`: +17–31% / +7–11%. Flat/noise detail gets the full Laplacian
   (`1+2k` amplitude, e.g. 3× at `k=1.0`), which is the main over-sharpening / hair-sparkle
   risk. `8c58173e` is still only recorded as **Pro-only** in the lab Nsight notes; whether it
   even hits in the default base route is unverified (`shader-replace: 8c58173e...` must be
   checked in a normal log before tuning it).
5. **Dither / film grain:**
   - Film grain (`eb327` Stage 8) is disabled by the current profile (`No film grain` enabled,
     `ufc6-visual-01.004.json:32-42`), so Stage 8 should be dormant; the final IGN dither
     (`buf0[152] != 0`) is a separate flag and should still be active unless the guest clears
     it.
   - `eb327` Stage 10 dither **always uses R11G11B10F scales** (`±2^16`/`±2^17` FP32 bits =
     `131072`/`262144`), unlike `8c`/`bf924`, which select `8192` (FP16 half-LSB) vs
     `131072/262144` (R11 half-LSB) from a mode bit. If `eb327`'s MRT is actually RGBA16F,
     its dither is **16× (R/G) / 32× (B) the FP16 half-LSB**, i.e. up to ±0.78% multiplicative
     noise; if the MRT is R11G11B10F (most likely), it is correct. `dither_fp16scale` and
     `dither_off` diagnostics are compiled in `<TEMP>/cand/` for a flat-gradient A/B.
   - `eb327` material-mask bypass does `floatBitsToUint(mask.g)` and tests bits 5..7 == 2. If
     the mask texture is UNORM8, `float(k/255)` bits 5..7 only take values 0,4,5,6,7 and
     **never 2**, so the bypass would silently never fire. It only makes sense if the mask
     texture carries a raw/packed bit pattern (e.g. R32F/R32UINT bitcast). Verify the format.
   - `image_3[5]` (mask) is fetched unconditionally even when the LUT/mask flags are off
     (`eb327:347-352`). If `image_3[5]` is not bound in every permutation, that fetch is a
     descriptor hazard (same risk as `docs/COLOR-SHADER-AUDIT.md:88-93`).
6. **Latent edge risks (not proven runtime failures):** `eb327` CA branch hardcodes alpha 1.0
   (`:292`), assumes an odd `tap_count` in its unrolled+loop path (`:222,266-288`), and
   `log2(x)*gamma` produces NaN for `x=0, gamma=0` in lens dirt (`:314-316`) and vignette
   (`:459`). `bf924` has unguarded divisions by `ray_w`, `amax` and `h_scale`
   (`:135,171,243,256`). `8c` clamps neighbors using `max_x/max_y` from UBO +8/+9; if those are
   texture width/height rather than width-1/height-1, the right/bottom border fetches one
   texel out of bounds (texelFetch returns 0).
7. **No sRGB decode/encode is missing here.** `eb327` is linear-Rec.709 in, ACEScct only inside
   the LUT, and linear FP16 out; `bf924` is linear/fog blend; `8c` works in its FP16 bit-code
   curve domain. None should get an sRGB curve; SDR presentation is raw UNORM/`eSrgbNonlinear`
   (`docs/HDR-SDR-COLOR-AUDIT.md:22-29, 51-55, 74-85`). In-game gamma/brightness is accepted
   but unused by the emulator (same doc, §4); that is not a post-FX shader issue.
8. **Candidate SPVs compiled in temp** (no repo change): sharpness `off/x0.5/x0.75/cap0.5/cap0.75`
   + `diag_copy` for `8c`; bloom `x0.75/x0.5`, dither `off/fp16scale`, grain `x0.5` for `eb327`.
   All pass `tools/shader_ab.py validate` with the shipped metas (shallow check). Hashes and
   exact changes are in §7; validation plan in §8.

## 1. Exact artifacts and provenance

Shipped files (hashes re-verified in this pass):

| Shipped file (`<REPO>/shaders/`) | Size | MD5 | SHA-256 | `.meta` |
|---|---:|---|---|---|
| `eb327e4a9a3a8d57_iface_b3995baf76c6ff0a.spv` | 65864 | `e6bb87e587c7d5a36a67fcbd5aa73d30` | `76dd235b847e6c982ed65df6f90fb79465f7181e596adcea4240f4606960dc2c` | `min=1 max=128 features=float_controls_f32` |
| `8c58173ea55386e4_iface_ed36b75a914f3d0d.spv` | 32932 | `bbbddc6bc275d68cff38baaafe74c036` | `52ccc5bcfbde14de9d4421284ef3ae435f5d35e1d4dffa4b0da31ae34332450a` | `min=1 max=128 features=fp16,float_controls_f32` |
| `bf924ea020a1e2e4_iface_47e3bacf9f70ffb1.spv` | 45200 | `d68dea9e8651c45974444bab65688a7d` | `1900b4b773962dfb7cb3f6c6b9f020688e874c02cd9954df858e9b09f4dea11a` | `min=1 max=128 features=float_controls_f32` |

Verification performed:

- Recompiled `<LAB>/study17/eb327e4a9a3a8d57.frag`,
  `<LAB>/study17/8c58173ea55386e4.frag`, `<LAB>/study17/bf924ea020a1e2e4.frag` with
  `<TOOLS> --target-env vulkan1.3 -V` in `<TEMP>/`:
  - `eb327e4a.frag.spv` 65864 B `e6bb87e5…` / `76dd235b…` = shipped.
  - `8c58173e.frag.spv` 32932 B `bbbddc6b…` / `52ccc5bc…` = shipped.
  - `bf924ea0.frag.spv` 45200 B `d68dea9e…` / `1900b4b7…` = shipped.
- `<LAB>/study5/replace/eb327e4a9a3a8d57_74e88ec5d2d979e3.spv`,
  `.../8c58173ea55386e4_4e02ed1593f23190.spv`,
  `.../bf924ea020a1e2e4_baca45811eb1a895.spv` and the `amd-audit/replace-amd2` iface files are
  byte-identical to shipped (same SHA-256).
- SPIR-V word scan of the shipped files (Python, in `<TEMP>/spv_scan.py`, `spv_reflect.py`):
  - `eb327`: 4,175 instructions; capabilities `Shader` + `SignedZeroInfNanPreserve`;
    modes `OriginUpperLeft`, `EarlyFragmentTests`, `SignedZeroInfNanPreserve 32`; extension
    `SPV_KHR_float_controls`; descriptors: `buffers` StorageBuffer set 1 binding 57,
    `image_3` texture2D array set 1 binding 60, `image_7` texture3D array set 1 binding 64,
    `samplers` set 1 binding 106, `uniform_buffers` Uniform set 1 binding 113; two outputs
    MRT0/MRT1.
  - `8c`: 2,090 instructions; capabilities `Shader`, `Float16`, `Int16`, `DenormPreserve`,
    `SignedZeroInfNanPreserve`; modes `OriginUpperLeft`, `EarlyFragmentTests`,
    `DenormPreserve 16`, `SignedZeroInfNanPreserve 32/16`; descriptors: `buffers` 57,
    `image_3` array set 1 binding 60, `uniform_buffers` 113; one output MRT0.
  - `bf924`: 2,830 instructions; capabilities `Shader` + `SignedZeroInfNanPreserve`; modes
    `OriginUpperLeft`, `EarlyFragmentTests`, `SignedZeroInfNanPreserve 32`; descriptors:
    `buffers` 57, `image_3` array binding 60, `samplers` 106, `uniform_buffers` 113; one output.
- The source header comments claim the replacements replace 4,330 (`eb327`), 3,222 (`8c`) and
  1,912 (`bf924`) guest-translation SPIR-V instructions from `spv_*_r*.spvasm`; those spvasm
  files are **not present** on disk. The comparison below against the guest translation is
  therefore limited to those line-number comments and to `docs/COLOR-SHADER-AUDIT.md:63-97`.

## 2. Current visual profile and what is actually active

`<REPO>/ufc6-visual-01.004.json` (SHA-256 `b24e6a42c9daa3a2a15781f8c8237548ec52446141d2be49bfdb2270a3f9c6ae`),
read in this pass:

| Mod | State | Line | Post-FX relevance |
|---|---|---|---|
| No film grain | **enabled** | `:32-42` | guest film-grain effect OFF; `eb327` Stage 8 (flags & 2) and grain texture sampling should be dormant (inferred; no UBO dump) |
| No film effects: filmic pass | disabled | `:44-54` | filmic/LUT pass ON |
| No film effects: vignette | disabled | `:56-66` | vignette ON (`eb327` Stage 7) |
| No film effects: lens dirt | disabled | `:68-78` | lens dirt ON (`eb327` Stage 4 flags & 2048) |
| No depth of field (01.004) | disabled | `:176-186` | DOF ON |
| Shadows quarter High / all quarters | disabled | `:80-174`, `:128-151` | full shadow resolution in the default profile |
| No motion blur | disabled | `:20-30` | motion blur ON |
| Render scale constant 0.7 | enabled | `:288-298` | 1344×756 internal → 1080p |

Also verified: `jogar.ps1:191` forces `KYTY_SHADER_REPLACE = <REPO>/shaders`;
`:196` sets `KYTY_FSR_SHARPNESS='0.0'` (RCAS off); `:218` sets
`KYTY_SHADOW_INTERVAL='1'` (README.md:64 still says interval 2 — stale);
`:207` sets `KYTY_PORTABILITY_FORCE=1`. `ufc6-visual-01.004.performance.json` SHA-256
`281fb98b…` (0.5 scale + High quarter ON) and
`ufc6-visual-01.004.quality08.json` SHA-256 `4373597a…` (0.8 scale, quarters OFF).

Consequences:

- The FIDELITY-AB still-frame metrics (`docs/FIDELITY-AB.md` table / `docs/FIDELITY-MAX-PLAN.md:212-236`)
  were captured with **grain ON and FSR sharpness 1.0**; they are not a measurement of the
  current grain-off/sharpness-0 (and DOF-on) state. Use them only as directional
  filmic/vignette/lens-dirt numbers.
- With grain off, the most visible remaining high-frequency/noise sources are the game TAAU
  (`37eda09a` v3), possible `8c58173e` sharpening (if hit), and final dither. Restoring grain
  (`No film grain` → `enabled:false`) is zero-cost in the FIDELITY-AB bundle but was the
  measured +37% dark residual noise and is the hair-sparkle risk (`docs/REA-RENDER-ANALYSIS.md:611-617`).
- `8c58173e` hit in the base route is **unverified**. The lab Nsight runs were Pro/DLAA
  `native1440`; lab notes call it Pro-only (`docs/COLOR-SHADER-AUDIT.md:15-16, 93-97`).
  If the next normal log has no `shader-replace: 8c58173ea55386e4 ...` line, every sharpening
  tuning result is inert in that route and base softness is render scale 0.7 + TAAU, not this
  shader.

## 3. `eb327e4a` — uber post-FX, instruction/constant audit

Source path: `<LAB>/study17/eb327e4a9a3a8d57.frag` (602 lines). Stage order: lens distortion
(150–177) → UV warp/refraction (181–198) → scene sample / CA radial blur (202–299) → bloom +
lens dirt (302–330) → exposure/auto-exposure (333–344) → ACEScct LUT (347–451) → vignette
(454–484) → film grain (487–561) → alpha select (565) → IGN dither (568–592) → RTZ FP16 export
(595–601).

### 3.1 Constants verified against standards

All values below were read from the shipped SPV constant pool (hex bit patterns) and checked
with Python (`<TEMP>/check_consts.py`):

| Quantity | Shipped hex / literal | Standard / nearest FP32 | Verdict |
|---|---|---|---|
| ACEScct linear slope | `0x4128a4d0` `10.5402374` | `f32(10.5402377416545) = 10.540237427` | exact nearest FP32 |
| ACEScct linear offset | `0x3d954f7f` `0.072905533` | `f32(0.0729055341958355) = 0.072905533` | exact |
| ACEScct log slope | `0x3d69ca3a` `0.0570776239` | `f32(1/17.52) = 0.0570776239` | exact |
| ACEScct log offset | `0x3f0e0704` `0.55479455` | `f32(9.72/17.52) = 0.55479455` | exact |
| ACEScct cut | `0x3c000000` `0.0078125` | `0.0078125` | exact; `encode(0.0078125) = 0.15525115` = decode cut |
| ACEScct decode slope | `0x3dc24d93` `0.0948745236` | `f32(1/10.5402377416545) = 0.0948745236` | exact |
| ACEScct decode offset | `0xbbe2a6fa` `-0.00691687781` | `f32(-0.0729055341958355/10.5402377416545) = -0.00691687781` | exact |
| ACEScct decode cut | `0x3e1efa28` `0.155251145` | `f32(0.15525114155251146) = 0.155251145` | exact |
| ACEScct decode exp args | `0x418c28f6` `17.5200005`, `0xc11b851f` `-9.72000027` | `f32(17.52)`, `f32(-9.72)` | exact |
| Rec.709→AP1 R row | `0.613097012, 0.339522988, 0.0473789982` | ACES Rec709 D65→AP1 row `0.613097, 0.339523, 0.047379` | exact FP32 match |
| Rec.709→AP1 G row | `0.0701939985, 0.916354001, 0.013452` | `0.070194, 0.916354, 0.013452` | exact |
| Rec.709→AP1 B row | `0.0206160005, 0.109569997, 0.869814992` | `0.020616, 0.109570, 0.869815` | exact |
| LUT max coordinate | `0x41f7ffff` `30.9999981` | clamps `31*enc` just below 31 so `floor=30`, `+1` corner ≤31 | correct guard |
| Grain Rec.709 luma | `0.212599993, 0.715200007, 0.0722000003` | standard Rec.709 f32 | correct |
| IGN constants | `0.0671105608`, `0.00583714992`, `52.9829178`, `0.251941085`, `0.168853834` | same constants as other lab ports | correct |
| Dither scales | `131072.0`, `262144.0` (`0x48000000`, `0x48800000`) | half-LSB of R11G11B10F 6/5-bit mantissa | see §3.4 |

Other checks:

- **ACEScct encode/decode** (`:122-136`): branch uses `0.0078125 < v` → log else linear, and
  `0.155251145 < v` → exp else linear. At the cut both branches meet at the same FP32 value;
  encode→decode round-trip is within `6e-7` relative for `x≈0.001..222` (at `x=1e-6` relative
  error is `~1.2e-4`, absolute `~1e-10`, from FP32 slope/offset rounding), and **saturates above
  `222.8609`** because `clamp01_nan0` limits the encode to 1.0 (`:127`). `31 * 1 = 31` is
  then clamped to `30.9999981` (`:374-376`), i.e. the entire scene-linear range `>222.86`
  maps to the single top LUT cell.
- **32³ tetrahedral classification/weights** (`:387-446`): a Python replica on 100,000 random
  `(fr,fg,fb)` samples found 0 vertex-set mismatches and 0 weight/sum issues against the
  standard simplex; all partial ties resolve to a valid tetrahedron. The exact all-equal tie
  sets three `m_s*` flags but the cascading `if` order gives `wA = wB = 0` and a valid
  `c000/c111` pair. Coordinate order `ivec3(ir,ig,ib)` reads `r→x, g→y, b→z`; weights sum to
  1; `c111` max index 31 is guarded by `kMaxCoord`.
- **Stage 5 exposure/auto-exposure** (`:333-344`): linear RGB is multiplied by `buf0[24..26]`
  then optionally by `floatBitsToFloat(uniform_buffers[0].d[u0])` when `flags & 65536`; the
  scale is applied before LUT encode, so auto-exposure changes the LUT input. No clamp/guard
  exists if the UBO value is 0/NaN/denormal; verify a dump before changing it. `u0` is
  `((vsharp.w[0] >> 8) & 0xff) >> 2`, within the 16,384-dword UBO.
- **Stage 6 matrix order** (`:356-366`): columns are `c_r,c_g,c_b`; rows are R/G/B of AP1.
  `r_ap`, `g_ap`, `b_ap` are then individually ACEScct-encoded and scaled by 31; all three
  feed the tetrahedral LUT.
- **Stage 4 bloom + lens dirt** (`:302-330`): bloom is sampled from `image_3[3]` at explicit
  LOD 0, multiplied by `buf0[20..22]`; dirt is sampled from `image_3[4]` with implicit
  `texture()` (not `textureLod(...,0)`, line 309) and clamped to `[0,1]`; gamma is
  `exp2(buf0[140..142] * log2(dirt))`, then `fma(pow, scale, bias)` with
  `buf0[144..146]`/`buf0[148..150]`; `col += bloom * dirt_factor`. Bloom is added **before**
  exposure and **before** the LUT; it is additive in linear light. `pow(x,0)` with `x=0`
  yields `0 * log2(0) = NaN` if a dirt channel is 0 and gamma is 0 (unguarded).
- **Stage 7 vignette** (`:454-484`): radial `1 - exp2(gamma * log2(clamp01(1-r2)))`; if `r2 >= 1`
  and `gamma = 0`, `0 * -inf = NaN`; otherwise radial saturates at 1. Zone widths divide by
  `flushf(buf0[50]/[58])`; `clamp01_nan0` catches NaN resulting from 0/0. Blending is a
  lerp in linear light toward two tint colors; after ACEScct decode.
- **Stage 8 film grain** (`:487-561`): operates on FP16 bit codes. `p_pre`/`p_norm`/`p_post`/
  `p_scale` (`buf0[28..31]`) transform linear RGB to half bit patterns, add signed noise from
  `image_3[6]` (mono `.r` unless `flags & 16384`, then saturation `buf0[39]`), apply optional
  luminance scaling (`flags & 4096`, `buf0[136..139]`), clamp, convert back through half.
  With the shipped profile grain is off, so this branch is skipped; if restored, note the
  `clamp01_nan0` inside `cvtu` means noise can only lift black where the noise term is
  positive, and any non-finite `p_scale`/half NaN would export NaN.
- **Stage 10 dither** (`:568-592`): IGN 3-channel noise added to `floatBitsToUint` of the FP32
  color, then `uint(max(-int(u), int(u)))` (RDNA `abs(int)` idiom, same as `049c`/`78f6`/`0e9d`
  lab ports). `buf0[152] != 0` enables; pixel scale `buf0[2..3]`; seed `buf0[153]`.

### 3.2 `eb327` activation flags and parameter map (guest SSBO `buffers[0]`, binding 57)

`b0 = (vsharp.w[0] & 0xff) >> 2` (`:139`); `flags = buf0_u(b0, 0)` (`:142`). Stored dword
index in `buf0`; source byte offsets in comments are `/4` of these.

| Flag bit | Meaning | Line | Parameter dwords (`buf0`) |
|---|---|---|---|
| `8` | lens distortion | `:150-177` | k1 `[8]`, k2 `[9]`, ks `[10]`, uv scale x/y `[16],[17]` |
| `16` | distortion model branch (quadratic vs cubic) | `:163-171` | same |
| `32` | UV warp/refraction map + LOD blur | `:181-198` | lod scale `[11]`, wx/wy scale `[12],[13]`, bias `[14],[15]` |
| `64` | chromatic aberration / radial blur | `:202-299` | step x/y `[64],[65]`, ca power `[66]`, tap count `[67]`, radial x/y `[68],[69]`, jitter x/y `[70],[71]`, tap weights `[72+4i]` |
| `128` | bloom | `:302-330` | bloom scale `[20..22]` |
| `2048` | lens dirt | `:308-326` | gamma `[140..142]`, scale `[144..146]`, bias `[148..150]` |
| `65536` | auto-exposure | `:336-344` | `uniform_buffers[0].d[u0]` (float) |
| `4` | ACEScct LUT | `:347-451` | mask w/h `[62],[63]`; LUT texture `image_7[0]` |
| `1024` | mask bypass enabled | `:352` | mask coord `in_u*[62]`, `in_v*[63]`, `image_3[5]` |
| `32768` | CA jitter noise sample | `:226-242` | jitter scales `[70],[71]`, `image_3[1]` |
| `2` | film grain | `:486-561` | strength `[36..38]`, saturation `[39]`, pre/norm/post/scale `[28..31]`, lum range `[136..139]` |
| `16384` | grain saturation | `:495-506` | `[39]` |
| `4096` | grain luminance weighting | `:512-532` | `[136..139]` |
| `8192` | alpha select from scene alpha | `:565` | — (`scene_a` from single-tap path; CA path forces 1.0) |
| `buf0[152]` | IGN dither enable | `:568` | pixel scale `[2],[3]`, seed `[153]` |

Other parameter groups not behind a dedicated flag: exposure scale `[24..26]` (`:333-335`);
vignette `[40..42]` radial, `[44..46]/[48]/[50]` zone 0, `[52..54]/[56]/[58]` zone 1,
`[60],[61]` uv offsets (`:455-480`).

### 3.3 Source-level hazards specific to `eb327`

1. **LUT highlight ceiling + bloom-before-LUT** (§3.1): scene-linear > ~222.86 is flat top LUT.
   Candidate bloom reduction tests whether visible highlights are being pushed into the ceiling.
2. **Stage 3 CA/radial blur alpha** (`:292`): `scene_a = 1.0` in the multi-tap path; the
   single-tap path uses `sc.a` (`:294-298`). With `flags & 8192`, output alpha is 1.0 whenever
   CA/multitap is on, even if the source had alpha < 1. If this MRT is composited with alpha,
   verify against the alpha-off/CA-off path.
3. **Even `tap_count`** (`:222, 245-288`): initial 3 taps always executed; loop `i=3; i<tap_count;
   i+=2` consumes taps in pairs. If the guest passes an even count, the last iteration samples
   tap `tap_count` (one extra) with weights at `72+4*tap_count`; if `tap_count == 0`, 3 taps
   still execute with whatever weights `72..82` contain. No runtime values are on disk; verify
   the UBO before relying on CA quality.
4. **Sampler pairing** (`:229,250-252,274-275,294,303,309,490`): warp/bloom/CA use
   `samplers[0]`; scene single-tap uses `samplers[2]`; jitter uses `samplers[1]`; grain uses
   `samplers[3]`. The multi-tap scene path and single-tap path use different sampler slots for
   `image_3[2]`. If the guest binds different filter/wrap states there, CA on/off can change
   edge filtering/border behavior; check a seam/edge A/B and descriptor log.
5. **Mask bypass** (`:347-352`): see TL;DR #5; unconditional fetch of `image_3[5]` and
   `floatBitsToUint` bits 5..7 == 2 depends on raw-bit mask format. Under UNORM8, bits 5..7
   are only {0,4,5,6,7}, so bypass never triggers (Python check in this pass).
6. **Unconditional dirty sample** (`:309` uses implicit `texture()` rather than
   `textureLod(...,0)`): harmless if dirt has no mips; if mips exist, LOD is UV-derivative
   dependent. Grain (`:490`) likewise uses `texture()`. Verify texture mip settings if dirt or
   grain looks soft/shifting.
7. **Unsafe arithmetic edge cases** (`:314-316`, `:459`): `0^0`/negative gamma produce NaN/inf;
   `1/flushf(buf0[50])`, `1/flushf(buf0[58])`, exposure/auto-exposure unguarded. These need
   degenerate params to trigger; normal game values are likely fine, but if a black/white block
   appears in a corner, inspect these UBO values first.

### 3.4 Dither target-format mismatch risk

The export is `f32_to_f16_rtz_u16(color)` packed as two half values to both MRTs (`:595-601`),
i.e. the shader itself quantizes to FP16 RTZ. Stage 10 adds bits at ±`2^16` (R/G) and ±`2^17`
(B) of the FP32 bit pattern, which is exactly half-LSB for a **6/5-bit-mantissa R11G11B10F**
target (and the same scales `0e9d8b7f` uses for `mode & 2` = R11). `8c` and `bf924` choose
between `8192` (FP16 half-LSB) and `131072/262144` (R11 half-LSB) from the guest mode bit;
`eb327` unconditionally uses the R11 numbers. If `eb327`'s MRT is R11G11B10F (consistent with
the R11-scale dither and the R11-style pipeline), it is correct. If it is RGBA16F, the dither
amplitude is 16× (R/G) / 32× (B) the FP16 half-LSB: at color midtones ±0.78% relative
multiplicative noise, which would look like fixed fine static noise in flat gradients. Test
with `eb327_dither_off` / `eb327_dither_fp16scale` (§7) and confirm the MRT format from the
emulator log or Nsight before drawing conclusions. The raw RTZ half packing itself loses only
1/16 of an R11 LSB, so it is not a problem for an R11 target.

## 4. `8c58173e` — 5-tap luminance sharpener + dither

Source path: `<LAB>/study17/8c58173ea55386e4.frag` (335 lines). All parameters come from
`uniform_buffers[0]` (binding 113) with `ubo_base = (vsharp.w[0]&0xff)>>2` (`:182`); the
`buffers[0]` binding 57 is declared but unused. Dwords: `+4` dither flags, `+5` seed,
`+8` max_x, `+9` max_y, `+10` sharpness in the low 16 bits interpreted as half (`:266`).

### 4.1 What the math does

- Five `texelFetch` taps in order left, up, center, right, down (`:195-199`); neighbors clamped
  with signed-16-bit min/max helpers (`:127-137`, `:189-192`).
- Per-tap channel conversion uses per-channel RNE/RTZ rules (`:202-220`): left/right/up/down
  R=RNE, G/B=RTZ; center R=RTZ, G=RNE, B=RTZ. For exact half-texel input, RTZ and RNE both
  recover the same half value; the difference matters only if the source format has more
  mantissa bits than FP16 (e.g. R32F/RGBA16F with values not representable in half).
- `fwd_curve` (`:140-150`): `bits = uint16(gmax16(0, h))`; `s = half(bits/31743)`; `c = clamp(s)`;
  `lo = 2c²` for `s <= 0.5`; `hi = 4c - 2c² - 1` for `s > 0.5`. The inverse (`:164-173`) is
  `sqrt(c/2)` / `1 - 0.70703125*sqrt(1-c)`; `*31743` → bits.
- Luma (`:153-161`): FP16 coefficients `kR=0.212646484`, `kG=0.715332031`, `kB=0.0722045898`
  (sum `1.000183`), FP32 `fma` for the final B term; chroma (`:230-243`) uses Rec.709
  `Cr/Cb` coefficients; reconstruction (`:271-279`) uses FP16 `fma`s.
- Edge weights (`:176-179`): `w = clamp(1 - 12*abs(lum_neighbor - lum_center), 0, 1)` in the
  curve domain, converted to half; `wh=0.25*wL*wR`, `wv=0.25*wU*wD`,
  `w_center=2*(wh+wv)`; `lap = w_center*center - wh*(left+right) - wv*(up+down)` in FP32
  (`:252-264`); `y_sharp = clamp01(fma(sharpness, lap, lum_center))` (`:266-268`).
- Because `w` is computed in the perceptual curve domain (where 0..1 linear maps to roughly
  0..0.47), the 1/12 threshold suppresses sharpening on strong linear edges. Model examples:
  a 0.18→0.24 step has `wL≈0.70`; 0.25→0.5 has `wL≈0.33`; a 0.1→0.5 edge gives `w≈0`
  (no sharpening). So it is an edge-preserving detail/noise enhancer, not a general edge
  sharpener. Only **luma** is modified; chroma is the center pixel's `Cr/Cb`.

### 4.2 Sharpening strength: unknown runtime value, measured response

`sharpness` is read from UBO `+10` low half; no dispatch/UBO dump exists, so the actual game
value is **not known** in this analysis. Python model of the full pipeline on gray edges/dots
(`<TEMP>/sim_8c_edge.py`):

| Input pattern (linear half values) | k=0.25 | k=0.5 | k=1.0 | k=1.5 |
|---|---:|---:|---:|---:|
| 1-pixel step 0.18→0.24, bright side | +1.1% | +2.3% | +4.4% | +9.1% |
| 1-pixel step 0.5→0.75, bright side | +1.5% | +3.1% | +5.5% | +8.6% |
| isolated dot 0.18→0.24 on 0.18 field | +3.1% | +8.2% | +19.3% | +31.1% |
| isolated dot 0.5→0.75 on 0.5 field | +3.5% | +7.1% | +13.6% | +20.2% |
| isolated dot 0.5→0.6 on 0.5 field | +3.0% | +6.1% | +11.7% | +17.4% |

`k=0` is not exactly transparent because of the curve/YCbCr round-trip (below). For
high-frequency alternating detail/noise, all four edge weights are 1 (when `12*|diff|<1`),
so `lap` approaches `center - average(neighbors)` and the effective amplitude is `1+2k` on a
Nyquist-style pattern: **k=0.5 → 2×, k=1.0 → 3×**. This is why an unbounded `k` can amplify
TAAU residual aliasing, hair specular and (if restored) film grain. With the current film grain
off, the noise floor is lower, but TAAU residual/hair aliasing remains.

Candidates `sharp_x0.5`, `sharp_x0.75` scale the guest value exactly (delta above identity
halved/quartered), while `sharp_cap0.5`, `sharp_cap0.75` only act if the guest value exceeds
the cap. `sharp_off` isolates the round-trip loss without the enhancement.

### 4.3 Precision/round-trip analysis (Python model, not GPU execution)

`<TEMP>/sim_8c.py` implements the shipped GLSL half/float operations with round-to-nearest for
ordinary half ops, fused double-rounding-free FMA for `fma()`, and the source RTZ converter
(independently checked against 20,000 random float32 values with 0 mismatches). Uniform-color
inputs (all 5 taps equal, so `lap=0`) give:

- Gray values 0..1 (bits `0x0000..0x3bff`, 15,360 input codes):
  - output differs from input on 88% of codes; mean bit error 2.02, p95 7, max 12 bits;
  - **4,273 distinct output codes** out of 15,360; for the `[0.5,1.0]` binade, **111 distinct
    outputs for 1,024 inputs** (~6.8 bits); `[0.25,0.5]`: 104 distinct; `[1,2]`: 84 distinct.
  - step distribution over consecutive inputs: 11,088 zero steps, 1,419 one-step, 993 two-step,
    then jumps of 4/7/8/15/16/23 bits as the half curve loses resolution near code top.
- Random RGB colors in `0..1` (10,000 samples): max channel error **1.44% of max channel**,
  p99 0.78%, mean 0.185%; Rec.709 luma error p99 0.72%, max 1.35%; color channels above 5%
  of max have p99 relative error 0.79%, max 3.73%.
- Full-half-value range (`0..65504`): errors grow rapidly near the top (p99 max-channel error
  ~26%, up to ~61% near 65504, because the high end saturates at `0x7bff`); this matches the
  curve's zero-derivative saturation at `c=1`. Values up to 4.0 have p99 max error ~1.3%.

Interpretation: this is **not a transparent pass** at full FP16 precision. The precision it
keeps (~6–7 relative bits in the mid/high range) matches an R11G11B10F (6/5-bit mantissa)
render target, which is likely what the pass writes. If the actual target is RGBA16F, the pass
discards about 3–4 mantissa bits and can add contouring/color shifts; `diag_copy` is the
diagnostic. Whether the original guest shader has identical FP16 rounding cannot be rechecked
because the guest SPIR-V/spvasm is absent; the source comments explicitly claim exact
FP16/32 order and the shipped SPV matches the source bit-for-bit.

Also note:

- Luma coefficients sum to `1.000183`, chroma coeffs sum to `±6.1e-5`; the reconstruction is
  not an exact identity even in real arithmetic (0.018% luma gain, tiny neutral tint), but
  the dominant error is the half-curve quantization above.
- The inverse curve clamps each channel independently to `[0,1]` in the curve domain
  (`:282-284`). `1` maps to `65504`, not to linear 1.0, so ordinary highlights do not clip
  at 1.0; however, if sharpening pushes a channel below 0 or above 1, it clips to 0/half-max,
  which can desaturate or hue-shift dark saturated undershoots. With luma-only sharpening this
  is a possible colored-edge artifact, check saturated jerseys/UI in the A/B.
- `max_x/max_y` (`:186-187`) are used as the maximum allowed texel index (`xp1=min(max_x,
  ix+1)`). If the guest stores width/height rather than width-1/height-1, the last row/column
  fetches out of bounds (robust texelFetch returns 0), giving a dark/colored 1-pixel border
  after sharpening. No runtime values exist; flag for UBO dump.
- Dither (`:295-329`) is target-aware (`mode & 2` selects `131072/262144`, else `8192`), uses
  the same IGN constants as `eb327`/`bf924` and the other lab ports; it only dithers the final
  FP16/R11 rounding, not the curve quantization loss. The `gmax16(0, ...)`/`gmin(65504, ...)`
  steps keep the dither result inside finite half range.

## 5. `bf924ea0` — atmospheric fog (no color/sharpen tunables needed)

Source path: `<LAB>/study17/bf924ea020a1e2e4.frag` (366 lines). Height/distance fog +
panoramic sky fog + IGN dither; linear/FP16.

- Depth fetch `image_3[0]` with horizontal shift `ubo[143] & 31` (`:106-112`); NDC from
  `ubo[140]/[141]` and interlaced jitter `ubo[70]` (`:114-122`); ray/position matrices from
  `ubo[100..131]`, camera y `ubo[137]`, fog parameters `ubo[72..99]`, `[139]` flags,
  base color `[84..86]`, pano `[7]/[20]/[21]`, exposure `[142]`, dither `[196]/[197]`.
- Atan2 polynomial error measured `1.2e-5 rad` (0.00068°) max over `[0,1]`; azimuth branch
  uses `fma(-2,poly,pi/2)` etc., consistent with standard octant folding. `y_fade` uses
  `clamp01_nan0`; fog ramps are cubic in clamped distance; transmittance `exp2(-|h_tau|)`.
- Dither is identical in structure to `8c` with the `mode & 2` target check (`:328-354`);
  final `gmin(65504, ...)` before RTZ half export.
- Hazards (not proven runtime): no guard on `1/flushf(ray_w)` (`:135`), `1/flushf(amax)`
  (`:171`; exact vertical view with `dir_nx=dir_nz=0` → 0/0), `1/flushf(h_scale)` (`:256`);
  no clamp on `pano_u` before sampling (`:218-219`, relies on sampler clamp/wrap); `texelFetch`
  of depth can go out of bounds if the shift is applied to a full-width depth texture. These
  only affect degenerate views/params; no quality tuning candidate is recommended for this
  shader because fog strength/color/exposure are entirely guest UBO values.
- Fog blend is done in linear space before the final FP16 export; no sRGB handling here.

## 6. Interaction with current profile, DOF and film grain off

- **Film grain off:** `eb327` Stage 8 dormant; `8c`/`bf924` dither still independent and
  should remain active to hide LUT/sharpener/half rounding steps. With grain off, the FIDELITY-AB
  +37% dark residual noise and +10% gradient increases from grain disappear; the remaining
  filmic/vignette/lens-dirt darkening/saturation shift (±4% saturation, p1 −39% in the old
  captures) stays. DOF bokeh gradients now rely on dither + 32³ LUT tetrahedral interpolation;
  if banding appears in blurred backgrounds, check the dither candidate/flag before raising
  grain.
- **DOF on + sharpening:** if `8c` is active and runs after DOF, the 5-tap cross Laplacian can
  add a slight halo to bokeh edges with local contrast < 1/12 in curve space; strong bokeh
  edges are suppressed by the edge weights. If it runs before DOF, DOF hides the sharpening.
  The pass order is not recorded in repo/lab logs; A/B with DOF on (current) and sharp-off
  candidate isolates it.
- **Strengths/tradeoff:** with grain off and RCAS off, the base route gets no FSR/RCAS
  sharpening (`jogar.ps1:196`, and `docs/FIDELITY-MAX-PLAN.md:24-27` says base route has no
  FSR/PSSR2 requests). Render scale 0.7 (1344×756) + TAAU `37eda09a` v3 is the main softness;
  `8c` is the only game-side sharpener. If `8c` is hit and the guest sharpness is low,
  raising it is an option; if it is high, halos/noise/hair sparkle risk. Do not add an sRGB
  curve or modify `37eda09a` as a "sharpness fix" (v3 is verified tol 0, max err 0.00195).

## 7. Candidate SPVs compiled in temp (no repo edits)

All candidates were built from copies of the study-17 sources in `<TEMP>/cand/`, with
`<TOOLS> --target-env vulkan1.3 -V`; each passes `python tools/shader_ab.py validate --spv
<cand.spv> --meta <shipped-meta>` (shallow magic/version/OpEntryPoint + meta check, 0 meta
warnings). Descriptor bindings/modes/caps were re-scanned and match the shipped target
(`8c` keeps Float16/Int16/Denorm/SZINP; `eb327` keeps Shader/SZINP32); `diag_copy` compiles
with the same descriptors but drops unused helpers (still declares the same bindings in the
SPIR-V scan). **None is installed in `<REPO>/shaders/`.**

| Candidate file in `<TEMP>/cand/` | Size | SHA-256 | MD5 | Exact source change (line) |
|---|---:|---|---|---|
| `8c58173e_sharp_off.spv` | 32724 | `498a1d2516d70336ae46ebab645061f868394c474bfdf7d925a545d736e99d01` | `8a3be92bf93dac9c784221389f62167e` | replace line 266 with `const float sharpness = 0.0;` (diagnostic) |
| `8c58173e_sharp_x0.5.spv` | 32964 | `2f13b6d48788fe9aa2c85af694bc717bb05856eaaac73f2967585ce5fdb8cd01` | `c352d987336427b66ba673daacf1a81f` | line 266 `* 0.5` |
| `8c58173e_sharp_x0.75.spv` | 32980 | `d84896a8be1db2478c3a296c1f2f475afa64a60c221497f18a2bf586c396bdf6` | `987de8e81e7e6044e2bac3bf7a112fe8` | line 266 `* 0.75` |
| `8c58173e_sharp_cap0.5.spv` | 32960 | `dfe083c64c74d27b058389e0804a2d77b16bf8b4c717a903a9e269308a6c9df5` | `82d9eb41b19232d3e25fd3ac9378a541` | line 266 `min(..., 0.5)` |
| `8c58173e_sharp_cap0.75.spv` | 32976 | `8dff9a3421b92293b177e92ea3bddf04e8600948fc6f678cc4156a05d7595d2d` | `2c317a694c521b057ac5f1a425d5b6c1` | line 266 `min(..., 0.75)` |
| `8c58173e_diag_copy.spv` | 22204 | `cef3618a2c68e538f39555bc6f88d8cd0303c91898cdb1e2bf9ee5e2470f270da` | `5c531b772dd8293eda89e0587f20af96` | diagnostic: early `out_mrt_0 = vec4(texelFetch(image_3[0], ivec2(ix,iy),0).rgb, 0.0); return;` (bypasses curve/YCbCr/sharp/dither) |
| `eb327e4a_bloom_x0.5.spv` | 65960 | `f4fa5ae4d2e534bd688231a3c6e77c37e0926ed435941c879131279493214841` | `2d25f0993d951f0733bd1ca24187d0fa` | lines 304-306 bloom scale `* 0.5` |
| `eb327e4a_bloom_x0.75.spv` | 65976 | `965f89e4625e8187da4ba4876f96bde4562900c58848ddce1b07a510098e74a1` | `24f695f302f93fb824b5a026403281cb` | lines 304-306 bloom scale `* 0.75` |
| `eb327e4a_dither_off.spv` | 65712 | `dd274adc09f83b8a1d1d9ea3bdd30ca174d8ca247b23d71ef9bda42c6eb14665` | `5315d0132b7a879656dad9493b5d6b66` | line 568 `if (false)` (diagnostic) |
| `eb327e4a_dither_fp16scale.spv` | 65832 | `bf5b1a3147157d5916aec57ab42c28296fb24d680d67745dffcc2c2c79b0723e` | `62ed9b5085468fa63bc67af44ea61270` | lines 580-582 replace 131072/262144/131072 with 8192/4096 (FP16 half-LSB dither; only use if MRT is FP16) |
| `eb327e4a_grain_x0.5.spv` | 65960 | `d142258067df25ac2517f05d5900ded21d2f43e414ce4810df54e9444aa0e490` | `a327e1cfe0d1dc1a7c80d860e5d56ad9` | lines 508-510 grain strengths `* 0.5` (only when grain restored) |

How to use without changing shipped files: run `python tools/shader_ab.py prepare --hash
<16hex> --iface <iface> --candidate <TEMP>/cand/<file>.spv --workdir <TEMP>/run_<tag>` and
launch through a temp copy of `jogar.ps1` (it overrides `KYTY_SHADER_REPLACE`, so export alone
is ignored; see `docs/SHADER-AB.md`). Keep `KYTY_PORTABILITY_FORCE=1`; the shipped metas can
be passed with `--meta` or copied next to the candidate.

What was deliberately **not** compiled/changed:

- **ACEScct/LUT constants or matrix:** verified exact standard; any change would alter the
  authored grade without reference and cannot be validated by a static test. LUT content is
  the game's 3D texture; no dump exists to regenerate it.
- **sRGB curve:** none belongs in these shaders (§0.7); host SDR path is raw display-referred.
- **`bf924ea0` fog:** no quality knob; its parameters are guest fog values; leave unchanged.
- **A `sharpen` candidate that changes edge threshold:** threshold `-12.0` at line 177 is a
  design/art tradeoff (halo suppression vs detail); scale/cap candidates are lower risk. If
  caps still leave halos, `-12.0 → -24.0` (stronger suppression) is a future experiment, not
  compiled here.
- **Dither/format candidate recommendation:** `dither_fp16scale` must not be shipped blindly;
  it is correct only if the actual MRT format is FP16, and would under-dither an R11 target.
  `dither_off` is purely a diagnostic to detect whether dither is noisy or masking banding.

## 8. Risk-ranked findings and what to verify first

| Risk | Shader / evidence | Status | First check |
|---|---|---|---|
| Unverified guest parity (hand-written 4,330/3,222/1,912-instruction rewrites) | all three; no spvasm/dumps on disk; `docs/COLOR-SHADER-AUDIT.md:88-93,281-284` | **unproven, not a proven bug** | compare against translation fallback in a temp `KYTY_SHADER_REPLACE` dir (remove each SPV) on fixed frames |
| `eb327` R11-scale dither on possibly FP16 MRT | `:568-592`; 16×/32× FP16 half-LSB if FP16 | high-quality risk, target unverified | flat-gradient A/B `dither_off` / `dither_fp16scale`; log/Nsight MRT format |
| `eb327` LUT ceiling + bloom-before-LUT | `:127`, `:369-376`, `:327-329` | verified math consequence | `bloom_x0.75/0.5` on highlight-heavy scene; clip fraction >0.98/p99 luma |
| `8c` half-curve precision loss if target is FP16 | `:140-150, 164-173, 282-292`; model §4.3 | quantified model, target unverified | `diag_copy` vs shipped on smooth gradient; banding/ΔROI chroma |
| `8c` over-sharpening / noise amplification | `:266-268`; response table §4.2; k unknown | unverified magnitude | `sharp_off`, `x0.5`, `cap0.5` on hair/specular/edges |
| `eb327` mask bypass semantics (UNORM8 never ==2) | `:347-352`; Python check | format-dependent risk | dump/inspect `image_3[5]` format; bypass flag A/B |
| `eb327` CA alpha hardcoded 1.0; even tap count; sampler split | `:292,222-288,229/294` | latent; params unknown | check CA-on route, UBO dump, edge/border A/B |
| `eb327`/`8c`/`bf924` zero/infinite guards | `eb327:314-316,459`; `bf924:135,171,256`; `8c:186-191` | latent; degenerate params only | UBO dump / look for black/white block; no evidence in current captures |
| Film grain restore / hair sparkle | `ufc6-visual-01.004.json:32-42`; `docs/REA-RENDER-ANALYSIS.md:611-617` | behavioral risk (historical) | Stage 1 A/B: grain ON vs OFF, RCAS stays 0.0, hair bursts/visual guard |

## 9. A/B validation plan (future run; no launch here)

Follow `docs/FIDELITY-MAX-PLAN.md` §4.1 for harness, cache snapshots, 252 s runs, log checks
and `bench.py` parsing. Add the post-FX specifics below.

### 9.1 Preconditions / log audit (must pass before any candidate is meaningful)

1. Copy `<REPO>/shaders` to a temp dir outside the repo (or use `tools/shader_ab.py prepare`)
   and point a temp `jogar.ps1` wrapper at it; never edit `<REPO>/shaders`.
2. On the baseline run, grep the log for:
   - `shader-replace: eb327e4a9a3a8d57 ...` and `bf924ea020a1e2e4 ...` — required to know
     whether the replacements actually run; if absent, those shaders fall back to translation
     and the shipped replacements are not in the frame.
   - `shader-replace: 8c58173ea55386e4 ...` — if absent in the base route, do not tune
     `8c` for base mode; record inert. Also capture the `iface` hash from the line.
   - `FSR:`, `FSR inputs:`, `PSSR2:` — confirm FSR/RCAS is not active (expected in base).
   - `portability: ... force=1 ...`, `Error|Fatal|materialize-failed` = 0, `Bc5UnormBlock`
     warning count unchanged.
   - Check whether `No film grain`/`No depth of field` patch lines are present
     (`Successfully applied cheat: ...`), and `KYTY_SHADOW_INTERVAL` log line = 1.
3. Record the host drift floor with an A/A repeat (current docs measured 52.2→57.7 fps across
   a session; treat <2 fps as noise unless interleaved repeats agree).

### 9.2 Frame capture and ROI metrics

- Use the same tutorial-camera windows and fixed 1080p PNG captures as `FIDELITY-MAX-PLAN`
  (static frames at 215/225/232/238/242/248 s + 6–8 frame burst at 0.1–0.2 s in the
  tutorial window; menu/DOF frames at 35–45 s). Save outside the repo; keep HUD/overlay
  masked. Captures are open-loop, so interpret cross-run differences with pose drift in mind;
  for candidate-vs-shipped prefer paired close-time bursts and `visual_regression.py
  --baseline/--candidate --json`.
- ROIs: full frame minus HUD; center/hair crop; fighter head/upper body; skin/torso;
  mat floor; corners (vignette); bright specular/highlight ROI (glove/light/white shorts);
  dark flat arena ROI (grain/dither/banding); saturated color ROI (red/blue corner/UI).
- Per ROI compute with PIL/numpy:
  - **Luma:** mean/std, p1/p5/p50/p95/p99; clipping `<2%` and `>98%`; fraction exactly 0/255.
  - **Chroma/hue:** CIE Lab/RGB channel means, warm R−B, saturation/colorfulness, hue angle
    shift on saturated ROIs; `ΔCr/ΔCb` near edges for `8c` chroma preservation.
  - **Edges/detail:** mean gradient, Laplacian variance, center FFT high-frequency ratio;
    halo metric: overshoot amplitude across synthetic/real step edges (ROI profile across
    fighter/jersey edge; compare k candidates); checker/aliasing energy in hair/bright
    outlines.
  - **Banding:** local 5×5 residual std and flat-gradient histogram unique-level count;
    flat dark-region noise std (grain off vs on vs `grain_x0.5`); high-bit gradient count
    around sky/fog and blurred DOF background.
  - **Vignette/dirt:** corner vs center luma ratio; dirt pattern difference on highlight ROI.
  - **Highlight/LUT ceiling:** pixels ≥ 0.98/0.995 luma fraction; count of clipped-white
    connected area in highlight ROI; compare `eb327_bloom_x0.75/x0.5`.
  - **Color loss:** mean/exemplar squared error and ΔE2000 on flat and gradient patches after
    align; for `diag_copy` vs shipped check whether differences are only sharpening/dither or
    also mean/chroma shifts.
- Temporal: run `tools/visual_guard.py --frames <burst> --baseline-dir <baseline> --json
  --fail-on-anomaly` and `tools/visual_regression.py --hair-check`; inspect 6-frame bursts
  for hair sparkle/flicker/stipple and TAAU noise amplification.

### 9.3 Candidate experiment order

1. **Baseline and hit audit** (current shipped config, 2–4 timed + 1 visual burst). Confirm
   which of `eb327`/`8c`/`bf924` hit, FSR inert, grain/DOF flags. This is Stage 0 of
   FIDELITY-MAX-PLAN; no candidate yet.
2. **`8c` diagnostic and sharpening strength** (only if `8c` hits):
   - Run A: `sharp_off` vs shipped; compare gradient/edge/hair/banding/ROI luma/chroma.
     `diag_copy` vs shipped measures how much of the difference is the curve/YCbCr round-trip
     vs actual sharpening. If `diag_copy` already improves banding/color on smooth gradients
     with no fps cost, investigate target format/precision before tightening anything.
   - Run B: `sharp_x0.5` and `sharp_cap0.5` (plus `x0.75/cap0.75` if needed) vs shipped and
     vs `sharp_off`. Pass a candidate only if edge/hair ROI shows lower overshoot/aliasing
     without losing midtone detail (gradient/Laplacian ratio restored, no halo/ringing), hair
     bursts pass visual_guard, mean luma/chroma within noise, and fps within ±1.5 fps of
     interleaved shipped (post-FX is ~0.48 ms/f if active in lab; negligible fps expected).
   - Do not pick by screenshots alone; k is unknown and the base route may not hit `8c`.
3. **`eb327` dither/target check:**
   - Compare shipped vs `dither_off` and `dither_fp16scale` on flat sky / dark arena / fog /
     smooth gradient ROIs in a static scene. If shipped shows a fixed high-frequency noise
     pattern (not temporal grain; grain is off) that disappears with `dither_off` and drops
     strongly with `dither_fp16scale`, the MRT is likely FP16 and the R11 scale is 16× too
     large. If `dither_off` shows contouring/banding instead, shipped dither is doing its job
     for an R11 target; keep shipped. Confirm MRT format from the log/Nsight before shipping a
     dither change.
4. **`eb327` bloom / highlight preservation:**
   - Compare `bloom_x0.75` and `bloom_x0.5` vs shipped on a scene with bright gloves/lights/
     glossy skin and after bloom-heavy transitions. Look for reduced clipped-white area
     (fraction ≥0.98/p99 luma), recovered highlight gradient/texture, less halo; reject if
     the look becomes flat/under-bloomed or mat/skin contrast shifts materially. Check fps
     neutral and 0 errors. This is the cleanest lever for the verified LUT-ceiling/bloom-before-
     LUT clipping; keep it conservative (x0.75 first).
5. **Film grain restoration / grain scale** (only if user/owner wants grain back):
   - Profile A/B: `No film grain` false vs true (current), with `KYTY_FSR_SHARPNESS=0.0`,
     `eb327_grain_x0.5` optional if full-strength grain is too noisy. Metrics: dark flat
     residual std (expect +~37% full strength; half scale intermediate), hair burst
     sparkle/flicker/visual_guard, banding in DOF backgrounds (grain can mask banding but adds
     noise). Reject grain restore if any new hair sparkle/white specks appear; grain was
     originally disabled for that reason (`docs/REA-RENDER-ANALYSIS.md:352-361`). No fps change
     expected (FIDELITY-AB bundle free).
6. **DOF/film-grain-off artifact sweep:** with DOF ON and grain OFF (current), capture menu,
   walkout, tutorial and a replay/action burst; inspect bokeh gradients for banding/contours,
   hair/skin edges for sharpening halos, and background fog for seam/NaN blocks. If banding
   is found, compare shipped vs `dither_off` to decide whether dither is missing/weak rather
   than adding grain blindly. Check that DOF on does not expose the `8c` curve precision loss
   as contouring in smooth blurred backgrounds.
7. **Optional hardening (only if runtime evidence shows it):** guards for `0^0` in
   dirt/vignette, `amax=0` in fog, `tap_count` even, CA alpha; do not ship preemptively
   because all change the bit-exact replacement and have no runtime trigger evidence yet.

### 9.4 Acceptance gates / stop conditions

- Per candidate: 0 `Error`/`Fatal`/`materialize-failed`; identical `portability`/force line;
  expected `shader-replace` line points at the candidate (log the candidate filename/iface);
  no new pipeline compilations at capture in warm runs; 0 `kept:` for the target hash; no
  white-hair/flicker in 6-frame bursts (`visual_guard` exit 0, hair heuristic not worse than
  A/A noise floor); ROI luma/chroma/saturation within noise of shipped unless the candidate
  is specifically a quality improvement (then better banding/highlight metrics without
  color-cast or halo regressions); tutorial median fps within ±1.5 fps of interleaved shipped
  (or ≥97% of warm baseline) and p95 not > baseline+2 ms.
- Reject/stop immediately on any black/white block, NaN-looking pixels, device loss, new
  error, hair sparkle burst, or visible halo. Restore via temp rollback; shipped files stay
  untouched.

## 10. Limits / open questions

- No game launch, no Vulkan capture, no `shader-replace` base log, no UBO buffer values, no
  LUT texture, and no MRT format dump were available in this task. All numeric "current"
  claims above are therefore either static (source/constants/SPV/meta) or explicitly labelled
  as a Python model of the shipped GLSL; none is a measured GPU frame.
- The guest translation (`spv_*_r*.spvasm`) is not on disk, so instruction-by-instruction
  equality between shipped replacement and guest translation cannot be re-derived here;
  `docs/COLOR-SHADER-AUDIT.md` already stated the same limitation. If a base-route log shows
  a target hash `kept:`/`skipped`, the replacement is not running at all and the shader
  conclusions for that route must be based on the translation fallback.
- `8c` runtime sharpness, `eb327` tap count/weights/dirt/vignette/exposure values, and the
  actual LUT/mask/dirt/grain texture formats are all unknown until a dispatch/UBO dump or a
  debug log is captured. The candidate list is designed to bound those unknowns without
  asserting a wrong value.
- `HDR-SDR-COLOR-AUDIT.md` remains the authority for SDR/HDR presentation/gamma; this document
  only covers the three post-FX shaders and their immediate profile interaction.
