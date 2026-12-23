# Hair fidelity analysis: left fighter white/gray crown + flicker (RDNA1)

Scope: static analysis of the shipped shader set, the Kyty shader source tree, the lab
sources/SPIR-V, the real run logs and the existing screenshots. No game launch, no GPU
bench and no repo edits other than this file.

Paths below are relative to the release repo (`<repo>`) or to the source/lab tree
(`<lab>` = `.../ufc6/lab`). Temporary captures are named by file only.

## TL;DR

1. **Concrete shipped-set gap (pre-fix):** `5429ea1e35018eb5` has **three** runtime interface
   fingerprints. At analysis time the repo shipped only two (`e2f8c63357d4d37f`, `ebc6bb5a670c5b1c`).
   Every run log showed the third one falling back to the original translation:
   `5429ea1e35018eb5 kept: no valid replacement for translation 282c0f8562fef111
   (iface f3bbb940ab64083b)`. It was the **only** kept replacement in the smoke log
   (52 replacement hits, 1 kept). That permutation ran the slow Kyty wave64-projection
   translation and could not benefit from the cloud-16 replacement.
   **Resolved:** the third interface `shaders/5429ea1e35018eb5_iface_f3bbb940ab64083b.{spv,meta}`
   was added on 2026-12-23 (491,004 B; MD5 `f3c3077f0502d0115b5c2b0d5e7ea577`; SHA-256
   `e01c45574a52b1ad7bee4b0c84c0220d53459fa3f801df381858ac83fd6ee63c`); see `docs/HAIR-F3BBB-FIX.md`.
2. The **539 KB "wave-size-agnostic rewrite"** is not present in the repo or in `lab`; it
   only survives in the older `kyty-new/v135-amd/UFC6-Kyty-v1.3.5-AMD-testing3/shaders/`
   folder. It has the **same** image/probe binding use as the 490 KB cloud-16 shader
   (identical image slot histogram) and is +10% instructions. A refactor bug is plausible
   but is not proven from disk; the cube-probe swap was not the difference.
3. Before the 2026-12-23 fix the root **was** the old verified 490 KB cloud-16 shader (both interface
   variants reproduced bit-exactly with glslang from `lab/study16/5429ea1e35018eb5.comp`); the
   current shipped files are the attenuated builds in the Applied result below (490,816/490,828 B;
   MD5 `f58f1922…`/`b00d5423…`) plus the `f3bbb` interface added later.
4. **Pre-fix evidence (historical; superseded by the 2026-12-23 Applied result):** the white/gray crown
   was still visible in every captured configuration, **including all-replacements-off and after the 17:27 "fix"** (`old_w64`, `no5429`, `norepl`,
   `old5429`, `now_hair3`, `head_live`, `head_nograin`, `head_sharp0`). It is mid-gray
   (not clipped white), strand-shaped, and either natural salt-and-pepper hair or the
   white Marschner R lobe + glint + probe/skylight reflection. The **flicker** cannot be
   natural diffuse hair color; it matches view-dependent white specular/glint aliasing
   at 0.7 render scale (spatial FSR, FXAA off, no TAA). Current captures show normal dark/normal hair.
5. **Applied 2026-12-23:** Option B with `out_glint * 0.25` and `out_r0 * 0.5` (shipped interfaces),
   the fixed `r20b-fixed` skin shaders `2398a94b`/`72122c80`, and the `f3bbb` interface added (see
   `docs/HAIR-F3BBB-FIX.md` and the Applied result below).

## 1. What is in `shaders/` today

| File | Size (B) | MD5 | Origin / notes |
|---|---:|---|---|
| `5429ea1e35018eb5_iface_ebc6bb5a670c5b1c.spv` | 490 816 | `f58f192218dcad058bc31e83825b3a09` | **Current** attenuated cloud-16 (glint 0.25/R 0.5 per Applied result); default variant (`image_3[9]`, `image_4[5]`). Pre-fix unattenuated build was 490 776 B / `c4860d48c36c35a5427da2adf424d412` |
| `5429ea1e35018eb5_iface_e2f8c63357d4d37f.spv` | 490 828 | `b00d5423bda474507288c34e5e7e5917` | **Current** attenuated cloud-16 (glint 0.25/R 0.5); `-DVARIANT_R615` (`image_3[8]`, `image_4[6]`). Pre-fix unattenuated build was 490 788 B / `2980a74c6304b220034a54f8619776d1` |
| `5429ea1e35018eb5_iface_f3bbb940ab64083b.spv` | 491 004 | `f3c3077f0502d0115b5c2b0d5e7ea577` | **Added 2026-12-23** (12:21) third interface, same attenuation; SHA-256 `e01c45574a52b1ad7bee4b0c84c0220d53459fa3f801df381858ac83fd6ee63c`; see `docs/HAIR-F3BBB-FIX.md` |
| all three `.meta` | 32 | `546f46c1...` | `min_subgroup=1\nmax_subgroup=128\n` (agnostic; no forced wave32). Lab's old meta had `required_subgroup=32`. Run log: `subgroup 0` |
| `2ef93a49dbbed099_iface_20234946a427bcad.spv` | 113 416 | `aead205f917ab99d78fbffee6c481ca4` | Dec-10 `testing3` build, `required_subgroup=64`, LocalSize 256x1x1. Does not match `lab/study13b/2ef93a49...comp` output (112 272 B, `83ea181c...`); root source is not in lab |
| `0df40019f205c72d_iface_c7669257422fe537.spv` | 71 856 | `6798046e189a9aca0ecece8e7668b61d` | Dec-10 `testing3` build, `required_subgroup=64`, LocalSize 64x1x1. Lab `study17` v2 comp gives 66 228 B / `a1e613e4...`; root is a different (larger) build |
| `eaa2e4314416a692_iface_a79583d754366b13.spv` | 96 768 | `8ac08161373b639de8f6de80893f3ba1` | Dec-10 `testing3`, hair spline binning, `required_subgroup=64` |

Build recipe verified for `5429` (these hashes/sizes are for the pre-fix unattenuated comp; with
`out_glint * 0.25` / `out_r0 * 0.5` the outputs are 490,816/490,828 B with MD5 `f58f1922…`/`b00d5423…`,
see Applied result):

```
glslang.exe --target-env vulkan1.3 -V -o <out>.spv lab/study16/5429ea1e35018eb5.comp
# -> c4860d48... / 490 776 B  (r256 / ebc6 interface; pre-fix unattenuated)
glslang.exe --target-env vulkan1.3 -V -DVARIANT_R615 -o <out>.spv lab/study16/5429ea1e35018eb5.comp
# -> 2980a74c... / 490 788 B  (r615 / e2f8 interface; pre-fix unattenuated)
```

Important: `e2f8` is the **R615** variant and `ebc6` is the **r256** variant (do not swap
the mapping when replacing files).

## 2. Old 490 KB vs 539 KB rewrite

Provenance: `kyty-new/v135-amd/UFC6-Kyty-v1.3.5-AMD-testing3/shaders/` (Dec 10) contains
539 328 B `cef55458...` (e2f8) and 539 316 B `9dad7676...` (ebc6), with meta
`# REWRITE: 64x1x1 wave-size agnostic (removes 4x128 const arrays, swz[4], 3044-line main,
unused subgroup ext)` + the same agnostic `min/max`. It is absent from `lab` and from the
current repo.

SPIR-V comparison (old -> rewrite, e2f8):

- Same `LocalSize 64x1x1`, same execution modes (DenormPreserve 16, SignedZeroInfNanPreserve
  32/16), same capabilities, same bindings/arrays.
- Instructions 30 295 -> 33 396 (+10.2%); functions 24 -> 35; `OpVariable` 1 545 -> 2 144;
  `OpAccessChain` 772 -> 1 544; `OpStore` 4 740 -> 5 514; `OpLoad` 6 986 -> 7 269;
  `OpBitcast` 6 643 -> 6 289; `OpExtInst` 1 402 -> 1 327; +652 debug names.
- **Image sampling use is identical**, by slot and count. For ebc6 (r256): `image_3[0]x1,
  [1]x2, [2]x9, [3]x2, [4]x3, [5]x1, [8]x1`, gathers `[6]x4/[7]x4`, `image_4[0]x3,
  [1]x1, [2]x2, [3]x2, [4]x1`, `image_24[0]x1, [1]x1, [2]x9` (+1 Dref sample); e2f8 adds
  the r615 shifts (`image_3[4]x1`, `image_4[0]x3` LUT array, `image_4[5]x1`). Both old
  and rewrite have exactly the same table.
- Therefore the rewrite did **not** change which cube is scalar/colour, nor which probe
  slot is sampled. The cloud-16 cube swap is present in both variants of both builds.
  The rewrite's likely regression is in the refactored formatted-buffer decode/math
  (`loadFmt`/`swz`/constant tables were removed/rewritten) or operation ordering, not in
  the probe mapping. It cannot be confirmed without its GLSL source or a harness run; no
  rewrite source is saved.

## 3. Missing third interface (`f3bbb940ab64083b`) — resolved 2026-12-23

**Status:** the third interface `shaders/5429ea1e35018eb5_iface_f3bbb940ab64083b.{spv,meta}` was
added on 2026-12-23 during the audit (491,004 B; MD5 `f3c3077f0502d0115b5c2b0d5e7ea577`; SHA-256
`e01c45574a52b1ad7bee4b0c84c0220d53459fa3f801df381858ac83fd6ee63c`; `min_subgroup=1/max_subgroup=128`);
see `docs/HAIR-F3BBB-FIX.md`. The observations below are the historical pre-fix logs.

All logs (`ufc6_live/smoke/jogar.log`, `readme_shots_run1/2/3`, `ufc6_live/ab/*`,
`prewarm_logs/*`) show:

```
shader-replace: 5429ea1e35018eb5 translation 0452b4b9e0b37aa6 (iface) -> ..._iface_ebc6... subgroup 0
shader-replace: 5429ea1e35018eb5 translation 5fe2a54ef497455e (iface) -> ..._iface_e2f8... subgroup 0
shader-replace: 5429ea1e35018eb5 kept: no valid replacement for translation 282c0f8562fef111 (iface f3bbb940ab64083b)
```

`shader_map.json` has 3 records for `5429ea1e35018eb5` (same guest code digest
`07ddc41846bf9c2970b0ceb38cc411a7`, 24 048 B) whose metadata differs at two dwords:
offset 560/564 and 800/804 hold 3 or 5 in two slots: rec0 `(3,3)`, rec1 `(3,5)`,
rec2 `(5,3)`. That matches three game permutations and the three runtime interfaces.
At analysis time the repo shipped only two (the third `f3bbb` file was added on 2026-12-23; see
above). Root `kyty_emulator.exe` does contain the iface loader
(strings `_iface_`, `KYTY_REPLACE_PORTABLE_V2`, `... iface ... subgroup ...`), so adding
`shaders/5429ea1e35018eb5_iface_f3bbb940ab64083b.spv` (+ `.meta`) is the supported
mechanism. `f3bbb`'s exact descriptor layout has to be determined before picking a
variant; see Option A.

The other hair-related replacements are covered in the same logs:
`2ef93a49` iface `20234946a427bcad` subgroup 64, `0df40019` iface
`c7669257422fe537` subgroup 64, `eaa2e431` iface `a79583d754366b13` subgroup 64.

## 4. What the hair shaders actually compute

### 5429ea1e35018eb5 (hair strand lighting, LocalSize 64x1x1, writes buffer 6 RGBA16F)

`lab/study16/5429ea1e35018eb5.comp` (r256 = ebc6; `-DVARIANT_R615` = e2f8) is the
cloud-16 port of the Kyty translation (verified exact for the two translations, 1.8-5.7x
faster; -1.56 ms -> 0.65 ms in the Pro Nsight run).

Sections:

1. **Unpack (lines ~532-792)**: strand record from `buffers[1]`, formatted loads from
   `buffers[3]`, `buffers[4]`, `buffers[5]`, `buffers[7]`, `buffers[8]`, `buffers[9]`,
   `buffers[17]`; reads **buffer 6 RGBA16F** (`loadB6RGBA16F`, line ~563) = base hair
   colour/material; samples `IMG3_0` (image_3[0] 2D) at a half2 UV from the formatted load
   and multiplies by a constant -> `v26`, the hair albedo scalar fed into Section 3.
2. **Directional CSM shadow / PCF** (lines ~793-1137): `image_24[0..2]` depth/shadow maps,
   `image_3[1..3]`, `image_3[6..7]` noise/gather LUTs. No colour output.
3. **Hair material / scattering LUTs** (lines ~1138-1438): absorption `hctx.c0..c3` from
   the base colour, log/exp2 math, `SAMPLE_LUT288` and `IMG3_2/3`, `IMG3_5`.
   `useDual`, `useMS`, `useLut23`, `useSmallB` flags come from constant buffer values
   (`s56_b`, `s54_b`, `s3`, `s52_b`).
4. **Local light loop** (lines ~1439-2756): per light loads, `evalHairBSDF`, shadow via
   `image_24[2]` + PCF gathers, and **`IMG4_1` = image_4[1] (r256) / image_4[2] (r615)**,
   a 2D array sample used as a per-light projected/light texture; adds to `v38/v37/v36`.
5. **Reflection probe loop** (lines ~2757-3234): probe list from `buffers[16]`; samples
   **`IMG4_2` scalar = image_4[2] (r256) / image_4[3] (r615)** and **`IMG4_3` colour =
   image_4[3] (r256) / image_4[4] (r615)** via `SAMPLE_CUBE_ARRAY` with layer
   `6*probe + face` (`cubeRemapUV`). Cloud-16 swapped the two slots vs the first rewrite
   (`// swapped: RDNA T# off160 = scalar, off128 = colour`); the shipped old shader has
   this swap verified. Adds to `v74/v15/v16`.
6. **Global cubemap / skylight IBL** (lines ~3235-3333): samples **`IMG4_4` = image_4[4]
   (r256) / image_4[5] (r615)** along the reflection direction, weights with `v75`, adds
   with constant `s9` to `v74/v15/v16`.
7. **Directional sun + ambient + emissive + store** (lines ~3334-3521): one more
   `evalHairBSDF`; sums all lobes, `s8` gain, `CB776` scale, optional half-float
   emissive from `buffers[17]`; writes `buffers[6]` RGBA16F (the hair colour buffer read
   as `b9` by `2ef93a49`, per `hairbench.cpp` "every hair colour (b9, rgba16f)").

`evalHairBSDF` (lines 356-476) is the Marschner/d'Eon BSDF:

- `out_r0 = M.x * a0` (line 432) — R surface lobe, **white** (not tinted by absorption).
  `M` comes from `SAMPLE_LUT288`: r256 samples `image_3[4]` 2D (`texture2D`), r615
  samples `image_4[0]` 2D array (layers 0/1/2). `a0` comes from the dual-scatter probe
  `IMG4_0` layer 0 (`image_4[0]` r256 / `image_4[1]` r615) and `IMG3_5`/`IMG3_4`.
- `out_glint = glint_exp * glint_w` (line 431) — **white glint**, `glint_w = n1.x * h.v56`
  from `IMG4_0` layer 1 (`n1 = textureLod(sampler2DArray(IMG4_0...), layer 1)`); active
  when `useDual` (`s56_b`). `glint_exp = exp2(const + 1.4427*(logI0 + arg0))`, a very
  sharp specular peak -> subpixel/flicker prone. In the accumulation it is added equally
  to R, G and B.
- `out_r1..r3` (TT/TRT/TRRT) are multiplied by `c0/c1/c2` (absorption colour) and are
  brown/tinted; `out_ms` (multi-scattering = the real "hair SSS", lines 438-474) is
  multiplied by `c3` and is also tinted. So the **only colourless white terms** are
  `out_glint` and `out_r0`, plus the reflection-probe/skylight cube colours (arena
  ceiling/lights) from Sections 5-6.

### 2ef93a49dbbed099 (hair strand rasterizer + OIT resolve, LocalSize 256x1x1)

`lab/study13b/2ef93a49dbbed099.comp` (cloud-13b): persistent tile worker + Catmull-Rom
strand rasterization + per-pixel 8x8 depth-slab front-to-back OIT. It reads per-strand
colour LUT `b9` with `loadFormatted(9u, ...)` (lines 821-822), converts to 11-11-10
`rgb111110`, writes OIT `buffers[10]/[11]`, and at the end writes `image_31[0]` (RGBA16F
colour, premultiplied), `image_31[1]` (depth), `image_36[0]` (ids). It does not add any
white/ambient term; wrong colour would have to come from `b9` or from alpha/ordering.
Root's 113 416 B build is not the lab comp's 112 272 B build (extra helpers, 258 more
instructions, `required_subgroup=64`), so the lab source cannot be assumed identical to
what ships.

### 0df40019f205c72d (tiled shadowed-light resolve, LocalSize 64x1x1)

`lab/study17/0df40019f205c72d_v2.comp` / `study5/..._track.comp`: reads depth/normal
`image_3[0..1]`, per-tile light lists, shadow map `image_24[0]` (`textureGather`
PCF with kernel table `cb[68..576]`), writes packed shadow/slot/counter words into
`buffers[6..9]`. It is **not** a colour/SSS merge; it cannot directly make hair gray. Its
only hair-relevant effect is shadowing; a wrong PCF would change shadow edges, not strand
colour. (The brief's "SSS light merge ~3 ms" label does not match this source.)

### eaa2e4314416a692 (hair strand spline clipping + tile binning)

`lab/study20/r20d/eaa2e4314416a692.comp`: projects cubic spline segments, clips to
frustum, bins into 2D+depth tiles, writes tile/slot lists (`buffers[3..6]`). Geometry
only, no colour.

## 5. Natural gray hair or render error?

Evidence from the existing captures:

- `%TEMP%/hairshots` / `hairburst` / `head_*` / `UFC6-*.jpg` all show the same left
  tutorial fighter: top/front of hair is gray-white, sides/temples are dark. This is true
  in `old_w64_235.png` (17:26), `no5429_235.png` (17:14), `norepl_235.png` (17:09),
  `old5429_235.png` (17:21), and in `now_hair3.png` (17:32), `head_live.jpg` (17:38),
  `head_nograin.jpg` (17:48), `head_sharp0.jpg` (17:43) — i.e. after the 17:27 reinstall of
  the old verified 5429. Disabling all replacements did not remove it.
- Pixel stats on `hair_left_zoom.png` hair region (720x630 crop of a 1920 capture):
  `min(R,G,B) >= 200` is ~0.0% (nothing is clipped white); luminance 99th percentile is
  ~162, median ~58, 25th ~21; saturation median ~18. So the "white" crown is actually a
  mid-gray highlight, not a white/missing texture. A missing/white SRT texture or a
  broken cube probe would normally produce clipped bright values or strong colour
  garbage.
- The gray follows strand clumps across the crown/front, while the same fighter's sides
  are dark. That is consistent with either (a) the asset's salt-and-pepper hair colour
  already stored in buffer 6 / `IMG3_0` (natural gray or art-authored gray) or (b) the
  white R lobe/glint/probe terms above.
- The same `5429` math is used for other fighters (beards, etc.) and `2ef93a49` reads the
  result via `b9`; no other fighter in the captures shows a comparable white crown.
- The **flicker** cannot come from static base hair colour. It is consistent with the
  view-dependent white terms (`out_glint` has an `exp2` peak; `out_r0` and cube probes
  depend on reflection direction) aliasing at 1344x756 -> FSR 3.1.6 spatial upscale with
  FXAA off and no temporal AA, plus per-strand OIT subpixel coverage. `sharpness 0`
  removes RCAS amplification but not aliasing; film grain/shadows are unrelated.

Verdict from what is available: **not evidence of a wrong texture/probe**. The crown is
either natural/gray base colour or white hair specular; most likely both (gray base hair
makes a moderate white R/glint highlight look lighter). The decisive check is the base
colour, not more screenshot heuristics (see Validation).

## 6. Fix options (risk / fps)

### Option A — add the missing `f3bbb` interface (no visual change; fps >= 0)

- Ship `shaders/5429ea1e35018eb5_iface_f3bbb940ab64083b.spv` + `.meta`
  (`min_subgroup=1\nmax_subgroup=128\n`).
- First determine that interface's layout. The `shader_map.json` records show two
  metadata slots taking 3 or 5; one of the existing SPVs may be interface-compatible if
  only push/buffer metadata differs. Because the loader rejects a mismatch only by
  iface name, **test in a temp replace dir** (tools/shader_ab.py prepare) with the file
  copied from ebc6 first, then e2f8 (never overwrite root shaders blindly), and require:
  - log `5429ea1e35018eb5 ... (iface) -> ..._iface_f3bbb940ab64083b.spv ...`, no
    `kept` line for 5429;
  - no Error/Fatal, no garbled/black hair, smoke PASS;
  - only then install.
- If neither copy is safe (looks wrong/crashes), a third compile variant from
  `lab/study16/...comp` must be generated once the third binding layout is known
  (requires a runtime descriptor/layout dump or a third `#ifdef` mapping).
- Risk: medium if copied blindly; low once verified with one smoke fight. FPS: neutral
  to +0.5 ms/f on frames using that permutation (the replacement is 1.8-5.7x faster than
  the translation; translation cost ~0.6-1.6 ms/f depending on scene).

### Option B — attenuate only the white hair terms in 5429 (targets gray crown/flicker; zero fps)

Edit `lab/study16/5429ea1e35018eb5.comp` (both variants; keep the exact build recipe and
agnostic meta):

- `out_glint = glint_exp * glint_w * 0.25;` (line 431) — first candidate; glint is the
  high-frequency white sparkle added equally to RGB and is the most likely flicker
  source.
- `out_r0 = (M.x * a0) * 0.5;` (line 432) — the broad white R lobe, if the crown is still
  too pale.
- Only if still needed, scale the global skylight contribution in Section 6 at lines
  3315-3317 (`v0/v1/v2 *= 0.5` before `fma(s9, ...)` at 3323) or scale the Section 5
  probe accumulation; this darkens reflective highlights but also ambient hair
  reflections.
- Do **not** change base colour (`b6` read / `v26` / `c0..c3`) in the first pass: if the
  fighter really has gray hair, that would wrongly recolor every gray-haired fighter and
  does not address view-dependent flicker.
- Risk: visual-only (highlights darker across all hair); tune with 0.25/0.5 constants.
  FPS: same or slightly faster (same shader length, ~0.58-0.79 ms/f total, not a
  bottleneck). Reversible via one constant; compile two variants with the proven glslang
  command and run `tools/shader_ab.py validate`.

### Option C — reduce temporal aliasing only (if highlights must stay strong)

- FXAA via launch argument `--fxaa true` (currently `false`): small cost, spatial blur,
  no temporal accumulation; may reduce sparkle but soften hair/skin.
- Render scale 0.8 is a known ~10-15% fps cost (measured ~49-53 fps vs ~57 in that
  test); not recommended as the default fix.
- No in-repo TAA implementation was found in the patch/source; FSR 3.1.6 spatial upscale
  does not accumulate frames. A true temporal clamp would be a new pass (not cheap).

### Option D — engine read-fallback/materialization guard (only if dumps prove inputs flicker)

`ResourceMaterialization.cpp` fallbacks call `ReadGuestOnGpuThread(...)` and return true
unconditionally (lines 250-262, 1400-1406, 1481-1487 of the patched source). The helper
is a direct mapped-memory read on the GPU thread; if a guest SRT descriptor is torn or
not yet written it could feed a wrong texture descriptor. Current evidence (identical
crown with all replacements off, no clipped colors) does not support this as the main
cause, and it would require a cache-key/rebuild test. Keep as a diagnostic only if the
`b6`/descriptor dumps show frame-to-frame input changes.

**Recommended order (historical):** A, then B with `out_glint` only (0.25) -> capture/smoke ->
if still pale add `out_r0` 0.5 -> if flicker remains consider Section 6 scaling or
FXAA. A and B are complementary. **Applied 2026-12-23:** Option B with `out_glint * 0.25` and
`out_r0 * 0.5` (shipped interfaces) and the `f3bbb` interface added (see `docs/HAIR-F3BBB-FIX.md`).

## 7. Validation plan (reproducible)

1. **Offline shader checks**
   - Compile both variants with the glslang recipe above; confirm size/MD5 for the
     untouched comp matches `c4860d48...` / `2980a74c...`.
   - `python tools/shader_ab.py validate --spv <new>.spv --meta <new>.meta` (superficial;
     also run `spirv-val` if available).
   - Compare image slot histogram with the old SPV (script logic used in section 2) to
     confirm no binding/probe was accidentally changed.
   - `.meta` must stay `min_subgroup=1\nmax_subgroup=128\n` (agnostic) for 5429.
2. **Smoke / log**
   - `powershell -ExecutionPolicy Bypass -File tools/game_smoke.ps1 -RunGame -Game
     <PPSA23566-app0> -Quality 0.7 -DurationSeconds 60 -ScreenshotSeconds
     20,21,22,23,24,25 -ArtifactsDir <dir>`
   - Check no `Error/Fatal`, 0 `materialize-failed`; grep log for `shader-replace:
     5429ea1e35018eb5` and require all three iface lines (`ebc6`, `e2f8`, `f3bbb` — all three files
     are now shipped) and no `kept:` line for 5429.
3. **Visual crop / visual_guard**
   - The default visual_guard crop is too wide for a head; use a hair-focused crop, e.g.
     `--hair-crop 0.31,0.14,0.45,0.33 --hair-brightness 150 --hair-saturation 45
     --hair-threshold 0.10` (tune per frame; values are normalized fractions of the
     1920x1080 capture).
   - Capture a tight burst (`-ScreenshotSeconds 20,21,22,23,24,25`; keep the camera/
     fighter head still if possible) and run:
     `python tools/visual_guard.py --frames <shots> --baseline-dir <baselineShots>
     --hair-crop ... --json --fail-on-anomaly`.
   - Also crop the head and inspect visually; compare hair mean luminance / fraction of
     `min(R,G,B) >= 150` in the head ROI against the baseline captured the same way.
     Baseline `%TEMP%/hairburst` run with default crop gave 0 flags (whole-frame
     heuristic does not isolate the head; this is expected, not proof of clean hair).
4. **FPS / GPU time**
   - A/B/A/B with the existing fight benchmark/CSV (`tools/bench.py`, `gpu-busy`/
     `gpu-gap` CSV or `fightreport.py`): check that Option B does not regress and
     Option A improves `gpu-busy` if 5429-f3bbb is on a hot path. Target noise/no worse
     than baseline, 0 crashes.
5. **Decisive natural-gray test**
   - Run one tutorial capture with `KYTY_DEBUG_DISPATCH_INPUTS=5429ea1e35018eb5` (and
     `KYTY_DEBUG_DISPATCH_INPUTS_BIG_MIB` if needed) to dump the dispatch inputs, then
     read buffer 6 of the 5429 dispatch for the left fighter's hair strands.
   - If the pre-shading `b6` RGBA16F RGB is dark/brown (e.g. linear <= 0.1-0.2), the gray
     crown is lighting (R/glint/probes) -> Option B is the real fix. If `b6` input is
     already neutral gray (~0.3-0.8), the asset is naturally salt-and-pepper -> do not
     recolor base hair; only damp glint/flicker (and do not claim the post-17:27 shader
     fixed the color).
   - Equivalently compare a real PS5/console frame of the same fighter if available.

## 8. Limitations of this analysis

- No dispatch dumps for 5429/2ef93a49/0df40019 are present on disk (only lab sources and
  screenshots), so no bit-exact harness run or base-colour read was possible here.
- The 539 KB rewrite source and the exact source of root 2ef93a49/0df40019 builds are not
  in `lab`; conclusions about them are from SPIR-V/log inventory and file hashes only.
- The third `f3bbb` layout cannot be derived from `shader_map.json` alone (it only shows
  two descriptor-count bytes differing); a runtime descriptor dump or guarded temp-file
  smoke test is needed before Option A can be finalized.
- `visual_guard` is explicitly non-definitive and its default crop/whole-frame heuristic
  did not flag the hair in `hairburst`; head-ROI crops and human/PS5 comparison are
  required.


## Applied result (2026-12-23)
- Compiled `lab/study16/5429ea1e35018eb5.comp` with `out_glint * 0.25` and `out_r0 * 0.5` for ebc6/e2f8 (md5 f58f1922…/b00d5423…), installed in `shaders/`; tutorial capture shows dark hair crown, no white specks, 0 Error/Fatal, fps median 55.4. Fixed skin shaders 2398a94b/72122c80 from `study20/r20b-fixed` installed and verified.
