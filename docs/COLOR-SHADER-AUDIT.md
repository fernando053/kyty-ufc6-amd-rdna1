# Color/fidelity shader replacement audit

Scope: static audit of the shipped replacement SPIR-V set and lab sources, with glslang
recompiles in a temp directory outside `<REPO>`. No game launch, no root shader/config edits,
no commit/push. Paths: `<REPO>` = release repo, `<LAB>` = `ufc6/lab` tree, `<TOOLS>` =
glslang tool directory outside the repo, `<TEMP>` = scratch outside the repo.

## TL;DR

1. **No new math bug was proven in the shipped color/post-FX shaders** (`eb327e4a`, `8c58173e`,
   `bf924ea0`): they recompile bit-exactly from the study-17 GLSL and the ACEScct constants,
   Rec.709->AP1 matrix, tetrahedral LUT classification/weights, bloom/lens-dirt gamma+scale+bias,
   dual-zone vignette and IGN bit-space dither all agree with the standard/RDNA pattern used by
   other lab ports. They were only interface/exec-mode checked in lab (`cloud-17b`), never
   output-harness compared against the guest translation. No evidence they cause hair shimmer;
   `8c58173e` is the only one that sharpens edges and is recorded as Pro-only in the lab Nsight
   notes (base-route hit must be checked in the log).
2. **TAAU `37eda09a` shipped is the verified v3**, not v1/v2. v3 passed `taabench` on both
   history/no-history paths (tol 0, max error 0.00195, 64 regs, 0 LDS/spill), and the shipped
   file is byte-identical to the v3 compile. It is faithful to the guest upscaler, so it cannot
   explain extra flicker relative to the translation; switching it off is only a diagnostic that
   falls back to the translation.
3. **Hair `2ef93a49` and shadow `0df40019` shipped are testing3 root builds, not lab builds.**
   Both match the Dec-10 `testing3` copies exactly and both carry dirty-track `OpAtomicOr`.
   Shipped `2ef93a49` disassembly uses full 64-lane ballot counts (`BallotBitCount` Reduce +
   ExclusiveScan, broadcast lane 63, `wave_base = lid & ~63`, `lane64 == 0` count guard), so the
   confirmed wave64 bug in the *lab study13b source* (`bitCount(line_ballot.x)` / `act_ballot.x`,
   double-count/drop lanes 32-63 at subgroup 64) is **not** in the shipped binary. Do not build
   `2ef93a49` from `<LAB>/study13b` with `.meta required_subgroup=64`; that build is unsafe.
4. **5429 attenuation is applied and reproducible** (`out_glint * 0.25`, `out_r0 * 0.5`), and a
   third `f3bbb` variant now exists in `shaders/`. The `f3bbb` file recompiles bit-exactly from a
   temp-only source with `-DVARIANT_F3BBB` that splits the shadow binding (`image_25[1]` as
   `texture2DArrayShadow` for `IMG24_0`, `image_24[2]` for `IMG24_1/2`). Its layout is
   corroborated by the `shader_map.json` metadata/fingerprint replay documented in
   `docs/HAIR-F3BBB-FIX.md` (rec 2 image #1 is `Dim2DArray` -> binding 25, image_24 count 2); the
   source still is not in `<LAB>/study16`, and runtime sampling of the new 2D-array shadow layer
   has no smoke/log proof on disk yet. Save the source and validate before claiming full closure.
5. **r20b-fixed skin shaders are what is shipped.** Shipped `2398a94b`/`72122c80` recompile
   bit-exactly from `<LAB>/study20/r20b-fixed` with `--target-env vulkan1.2 -V`; the 16-byte
   difference versus a `vulkan1.3` compile is only `OpKill` vs `OpDemoteToHelperInvocation`.
   Source diffs versus the quarantined study18 sources contain substantive index/region fixes
   (`s_img8.g`, `s_img5.b`, `s_img9.g`, `s_img15.b`, `arr_val`, per-channel SH clamp, `norm3`
   flush, region `seam_off`/`sx`). No old study18/quarantine SPV is in `<REPO>/shaders`.

## Target hashes (shipped)

| Shader | Size B | MD5 | SHA-256 |
|---|---:|---|---|
| `eb327e4a9a3a8d57_iface_b3995baf76c6ff0a.spv` | 65864 | `e6bb87e587c7d5a36a67fcbd5aa73d30` | `76dd235b847e6c982ed65df6f90fb79465f7181e596adcea4240f4606960dc2c` |
| `8c58173ea55386e4_iface_ed36b75a914f3d0d.spv` | 32932 | `bbbddc6bc275d68cff38baaafe74c036` | `52ccc5bcfbde14de9d4421284ef3ae435f5d35e1d4dffa4b0da31ae34332450a` |
| `bf924ea020a1e2e4_iface_47e3bacf9f70ffb1.spv` | 45200 | `d68dea9e8651c45974444bab65688a7d` | `1900b4b773962dfb7cb3f6c6b9f020688e874c02cd9954df858e9b09f4dea11a` |
| `37eda09a71af8251_iface_46991d19236c9631.spv` | 65924 | `b31c1c1420459775462d1b9a609c8d42` | `77ce7c48218c1577b7001a35e23e3ffad82fb18b1394d5ebd1f6f1df2b913225` |
| `2ef93a49dbbed099_iface_20234946a427bcad.spv` | 113416 | `aead205f917ab99d78fbffee6c481ca4` | `1b622ff1d96601795aa727aa1965d4cd422ff859617a1c8ed5457cb632fda4f4` |
| `0df40019f205c72d_iface_c7669257422fe537.spv` | 71856 | `6798046e189a9aca0ecece8e7668b61d` | `5e472717e9bdfbb547f4c50f2f60e2303326c0192b5627ec16fe9fe1ec23cfad` |
| `5429ea1e35018eb5_iface_ebc6bb5a670c5b1c.spv` | 490816 | `f58f192218dcad058bc31e83825b3a09` | `da3059f790cb4f56e6cbb3b5920039713482b45642afa3ed30521b9c77fadaf5` |
| `5429ea1e35018eb5_iface_e2f8c63357d4d37f.spv` | 490828 | `b00d5423bda474507288c34e5e7e5917` | `6e540fd454e58e4a572680eaa2fce77143921de82890ccb27c9f81f9ced831d0` |
| `5429ea1e35018eb5_iface_f3bbb940ab64083b.spv` | 491004 | `f3c3077f0502d0115b5c2b0d5e7ea577` | `e01c45574a52b1ad7bee4b0c84c0220d53459fa3f801df381858ac83fd6ee63c` |
| `2398a94b8882c303_iface_fa2ba49a8d3a931e.spv` | 127440 | `c993025ec30e8671b360e119ae240bbe` | `bb1adf0955dfc40f76a010c9fcc0b45d5df2b47b2624bfae8b2459209cf91134` |
| `72122c802f09d293_iface_adf41d71b7f6f8ab.spv` | 162424 | `e9de8a5e1198cd6b8dd9d0f4c667f1fa` | `69a7a4a42b6f4b7915b8c80fc669f6828de1c8473daf8d08f07c378dff9d0b71` |

`shaders/` currently has 45 `.spv/.meta` pairs (the 44 documented pairs + the new `5429 f3bbb`).

## 1. Uber post-FX `eb327e4a` and sharpen `8c58173e` (+ fog `bf924ea0`)

- Source/history: hand-written study-17 GLSL `eb327e4a9a3a8d57.frag`, `8c58173ea55386e4.frag`,
  `bf924ea020a1e2e4.frag` (lab `cloud-17b`). Lab notes say only SPIR-V interface/binding/
  input/output/exec-mode parity was verified; no pixel equivalence harness exists for these three.
  The FIDELITY-AB `postfx` still frame looks normal, but it was a static frame with grain ON and
  FSR sharpness 1.0, not a motion/flicker test of the current grain-off/sharpness-0 state.
- Recompile check: all three shipped SPVs equal a plain glslang compile of the study-17 sources
  (`--target-env vulkan1.3 -V`, same SHA-256). Therefore the shipped binaries are exactly the
  reviewed source, not an older/different build.
- Math audit:
  - ACEScct encode/decode constants are nearest FP32 values of the standard ACEScct equations and
    thresholds (`0.0078125`, `0.155251145`); the Rec.709->ACES AP1 matrix is the standard D65
    matrix; the 32^3 LUT tetrahedral classification/weights (including equality tie cases) check
    out; 3D LUT/clamp coordinate order is self-consistent (`r->x`, `g->y`, `b->z`).
  - Bloom/dirt order (bloom scale, dirt gamma via `exp2(g*log2(clamp(dirt)))`, scale+bias),
    exposure scale, two-zone vignette, and FP16-bit-space grain logic are internally consistent;
    no NaN/denorm path was found for normal parameters. The grain mid-stage intentionally uses
    `packHalf2x16` (RNE) and the final export RTZ; this matches the documented RDNA mix.
  - IGN dither uses the same constants/bit-space algorithm as other lab RDNA ports
    (`study15/049c...`, `study16/78f6...`, `study17/0e9d...`): add signed noise to `floatBitsToUint`
    then `max(-int(u), int(u))`. That is an original RDNA idiom, not a replacement typo.
  - `8c58173e` edge-aware 5-tap Laplacian weights (`wh=0.25*wL*wR`, `wv=0.25*wU*wD`,
    `w_center=2*(wh+wv)`) and the forward/inverse perceptual curves are mathematically consistent;
    no concrete defect found in the sharpening or dither math.
- Risks (not proven failures): hand-written translations of 4330/3222-instruction shaders with no
  frame-output harness; `eb327e4a` fetches the mask `image_3[5]` unconditionally even when the LUT
  and mask flags are clear (needs the descriptor bound in all permutations); several divisions
  through `flushf()`/buffer params have no explicit zero guard; `eb327e4a` Stage 3 CA/radial path
  hard-codes output alpha to 1.0; `8c58173e` sharpening can amplify hair specular/aliasing if it
  is active in the base route (lab Nsight calls it Pro-only; base hit is unverified here).
- Color/hair shimmer verdict: **not demonstrated to cause shimmer**. `8c58173e` is the only
  edge-enhancing pass; test its real hit line and do the temp-disable A/B below. Film grain is
  currently disabled by the visual profile, so `eb327e4a` grain/dither should be dormant unless
  the profile is changed.

## 2. TAAU base upscaler `37eda09a71af8251`

- Shipped file equals the glslang compile of `<LAB>/study5/37eda09a71af8251_v3.comp`
  (`--target-env vulkan1.3 -V`; md5 `b31c1c1420459775462d1b9a609c8d42`, 65924 B). Lab history:
  - v1 (`study5/...comp`) failed equivalence (swapped uReset branch; max_err 0.603; slower).
  - v2 fixed polarity/cRef but left history-path mismatches (66,655 tol mismatches, max 0.0298).
  - v3 fixed Stage-2 FP16 Y decode/variance sum order; lab `taabench` result vs translation:
    uReset=0 tol 0, max 0.00195; uReset=1 (normal history path) tol 0, max 0.00195; 64 regs,
    0 LDS, 0 spill; 0.814->0.482 ms with history. Shipped meta is wave-size agnostic and the
    SPIR-V has no subgroup/LDS/barrier ops (verified by opcode scan).
- Hair flicker/sparkle verdict: **faithful replacement, not a source of extra flicker** relative
  to the guest translation. If disabling it changes hair appearance, that points at the game's
  own TAAU/0.7-render-scale aliasing (or a stale cache), not at a v3 math deviation. Safe test:
  temp `KYTY_SHADER_REPLACE` dir outside `<REPO>` with `37eda09a` removed (fallback to
  translation; expected ~+0.3 ms/f with history), compare a 6-frame hair burst.

## 3. Hair compute `2ef93a49` and shadow/PCF `0df40019`

- Provenance: shipped `2ef93a49` (113416 B, `aead205f...`) and `0df40019` (71856 B, `6798046e...`)
  are identical to the Dec-10 `testing3` copies outside the repo. They are **not** the lab
  compiles: `<LAB>/study13b/2ef93a49...comp` gives 112272 B / md5 `83ea181c...`;
  `<LAB>/study17/0df40019...v2.comp` gives 66228 B / `a1e613e4...`; study5 track gives 82500 B /
  `a24f24...`. Root sources for the shipped builds are not in `<LAB>`, and there are no
  dispatch-input dumps for either, so no bit-exact harness run was possible.
- `2ef93a49` static review of shipped SPIR-V:
  - LocalSize 256x1x1, `.meta required_subgroup=64`; capabilities/extension include float controls,
    16-bit storage/Int16; 8 `OpControlBarrier`, 2 `OpMemoryBarrier`; `OpAtomicOr` x2 and
    `OpAtomicIAdd` (dirty tracking included); no `Sqrt`/`InverseSqrt` ext instructions.
  - Poll/rank logic is native-64-lane correct: `OpGroupNonUniformBallot` input is unconditional;
    visual compaction uses `BallotBitCount(ExclusiveScan)` + `wave_base = lid & ~63`; fragment
    `act_ballot` count uses `BallotBitCount(Reduce)` stored per wave by `lane64 == 0`, then
    `ballot + wave_prefix`; `OpGroupNonUniformIAdd(InclusiveScan)` is broadcast from lane 63
    (`Broadcast` constant 63). There is **no** `.x`-half truncation in the shipped file.
  - In contrast `<LAB>/study13b/2ef93a49dbbed099.comp` (compiled 83ea181c) uses
    `bitCount(line_ballot.x)` / `bitCount(act_ballot.x)` with 32-lane warp assumptions while its
    compile is meant for `required_subgroup=64`; at subgroup 64 this drops lanes 32-63 and
    double-counts lanes 0-31. That lab build must not be installed/rebuilt as-is.
  - No evidence shipped `2ef93a49` adds white/ambient color (it is strand raster/OIT resolve and
    reads color LUT `b9`); flicker from OIT/coverage ordering is possible in principle but not
    shown; no NaN/denorm pattern found.
- `0df40019` static review of shipped SPIR-V:
  - LocalSize 64x1x1, `.meta required_subgroup=64` (one 64-lane subgroup per WG); one
    `OpControlBarrier`/`OpMemoryBarrier`; `OpAtomicOr` x1 + `OpAtomicIAdd` x1 (dirty track);
    subgroup ops are `All` x3, `Any` x1, `BroadcastFirst` x1, `ShuffleXor` with masks 1 and 2
    (intra-quad PCF); no cross-subgroup shared voting. `Sqrt`/`InverseSqrt` are each preceded by
    a helper call (the lab `flushf` pattern), and there are no `inversesqrt(inversesqrt)` chains.
  - It is a shadowed-light/PCF resolve (depth/normal, light list, PCF kernel, packed shadow words),
    not a color/SSS merge; wrong PCF can change shadow edges, not hair colour. No concrete
    NaN/denorm/alias bug found in the shipped binary; math equivalence to the guest translation is
    unproven without the root source/dumps.
- Safe alternative/disable tests: never skip the dispatches (uses guest translation fallback
  instead). Copy `shaders/` to a temp dir outside `<REPO>`, delete one of `2ef93a49`/`0df40019`
  there, point `KYTY_SHADER_REPLACE` at it, and require the log to show
  `kept: no valid replacement for translation ...` for that hash plus the other targets still
  hitting. Expected fps cost if disabled: `0df40019` is the largest (lab ~1.8-3.2 ms/f on the
  dev machine; shipped `required_subgroup=64` rewrite likely lower), `2ef93a49` ~0.3-1.2 ms/f.
  `0df40019`/`2ef93a49` are also listed in `docs/REA-RENDER-ANALYSIS.md` as replacements worth
  keeping for fps; only fall back temporarily for A/B.

## 4. Hair lighting `5429ea1e35018eb5`

- Shipped `ebc6`/`e2f8` equal glslang compiles of `<LAB>/study16/5429ea1e35018eb5.comp` with
  the two-line attenuation (`out_glint = (glint_exp * glint_w) * 0.25;`,
  `out_r0 = (M.x * a0) * 0.5;`) and `--target-env vulkan1.3 -V`; `e2f8` uses `-DVARIANT_R615`.
  SHA-256/md5 above match bit-for-bit. The attenuation applies to every `evalHairBSDF` call
  (all lights/probes/skylight) and can only darken the white R/glint terms; it adds no NaN risk.
- This is an **intentional reference deviation**, not PS5/translation-faithful colour. It mutes
  white R-lobe/glint for all hair/beards and can make natural gray hair darker. Base hair colour
  (`b6`/`v26`/`c0..c3`) is untouched, good; but no dispatch dump proves the crown's pre-shading
  base colour. Treat as an art/fidelity trade-off requiring visual sign-off, not a correctness fix.
- Third interface: `shaders/5429ea1e35018eb5_iface_f3bbb940ab64083b.{spv,meta}` exists now and
  its SPIR-V differs from `ebc6` only by one extra sampled texture variable: `image_25` bound to
  set 0 binding 25, used for the first shadow `textureGather(sampler2DArrayShadow, vec3)`;
  `image_24` becomes a 2-element `texture2D` array for the other two gathers. It compiles
  bit-exactly with `--target-env vulkan1.3 -V -DVARIANT_F3BBB` from
  `<TEMP>/f3bbb_work/f3bbb.comp`, which is not in `<LAB>` and is not documented in
  `docs/HAIR-FIDELITY-ANALYSIS.md` (that doc still says only two variants ship). The binding
  layout is supported by the `shader_map.json` replay in the separate `docs/HAIR-F3BBB-FIX.md`
  (all three iface fingerprints reproduced; rec 2 image #1 `Dim2DArray` -> binding 25 and
  `image_24[2]`). Remaining risk is runtime-only: the `v42` layer coordinate/arrayed shadow
  gather has no smoke log or screenshot on disk. Save the source into lab and require a real
  three-interface smoke log (all three iface lines, no `kept:` for 5429) plus visual shadow/hair
  check before claiming the gap closed. Its meta (`min_subgroup=1/max_subgroup=128`) matches the
  agnostic pair; the shader uses only shared atomicOr + barriers, so wave32/wave64 is fine.
- No other 5429 variant/old 539 KB rewrite exists in `<REPO>/shaders`.

## 5. Skin r20b-fixed (`2398a94b`, `72122c80`)

- Shipped files equal glslang compiles of `<LAB>/study20/r20b-fixed/*.frag` with
  `--target-env vulkan1.2 -V` (MD5 `c993025e...`/`e9de8a5e...`, SHA-256 `bb1adf09...`/`69a7a4a4...`).
  Compiling the same source with `vulkan1.3 -V` gives 127456/162440 B
  (`1dc8975c...`/`ea047d0d...`); the only difference is `OpKill` (1.2) vs
  `OpDemoteToHelperInvocation` + capability 0x1503 (1.3). The shipped 1.2 form is valid and
  actually matches what the repo carries; not a bug.
- Diff versus quarantined study18 sources (`2398...+144 lines`, `7212...+150 lines`): `norm3()`
  with `flushf(dot)` replaces `normalize` (7-10 call sites), region seam offsets and wave `sx`
  tables corrected, and texture inputs corrected: `ao_min` uses `s_img8.g` (hot) / `s_img9.g`
  (head) instead of `s_img5.b`/`s_img15.b`; `cav_v` uses `s_img5.b` (hot) / `s_img15.b` (head)
  instead of `s_img3`/`s_img14`; albedo weight uses `arr_val` instead of `s_img12.g`; SH clamp
  per channel via `gmax`. These are exactly the kind of black-skin/dark-patch fixes expected;
  no old study18 source/spv is shipped.
- `inversesqrt(flushf(inversesqrt(flushf(...))))` at `rm_sqrt`/`coat_rough_final` is intentional:
  lab notes record two RDNA `V_RSQ_F32` instructions at 0x35e4/0x3600 and 0x3b64/0x3b80; it is
  not an `inversesqrt(inversesqrt)` bug. All divisions use `flushf` and most denominators are
  clamped; zero-length normals can still produce inf/NaN just like the original `normalize`.
- Risk: the r20b-fixed semantic changes are not backed by a frame-output harness on disk; the
  user-visible claim is “no black skin, same fps” from captures. Keep the skin files out of any
  temp disable test unless black/patchy skin appears (fallback translation is always available).

## Compiled verification (temp, outside repo)

All compiles used glslang 16.7.0 (`<TOOLS>/glslang/bin/glslang.exe`); outputs were written under
`<TEMP>/color-audit/` and never installed by this audit.

```
# 5429 attenuated variants (source copy = lab study16 comp with the two constants above)
glslang.exe --target-env vulkan1.3 -V -o 5429_ebc6.spv 5429_att.comp
glslang.exe --target-env vulkan1.3 -V -DVARIANT_R615 -o 5429_e2f8.spv 5429_att.comp
# f3bbb variant (temp source outside repo)
glslang.exe --target-env vulkan1.3 -V -DVARIANT_F3BBB -o f3bbb_check.spv f3bbb.comp
# TAAU verified v3
glslang.exe --target-env vulkan1.3 -V -o taa_37eda09a71af8251_v3.spv study5/37eda09a71af8251_v3.comp
# skins r20b-fixed at the shipped target env
glslang.exe --target-env vulkan1.2 -V -o vulkan1.2_2398a94b8882c303.spv study20/r20b-fixed/2398a94b8882c303.frag
glslang.exe --target-env vulkan1.2 -V -o vulkan1.2_72122c802f09d293.spv study20/r20b-fixed/72122c802f09d293.frag
# post-FX controls
glslang.exe --target-env vulkan1.3 -V -o c_eb327e4a.frag.spv study17/eb327e4a9a3a8d57.frag
glslang.exe --target-env vulkan1.3 -V -o c_8c58173e.frag.spv study17/8c58173ea55386e4.frag
glslang.exe --target-env vulkan1.3 -V -o c_bf924ea0.frag.spv study17/bf924ea020a1e2e4.frag
# lab-only builds checked for comparison (NOT shipped-compatible)
glslang.exe --target-env vulkan1.3 -V -o l_13b_2ef9.spv study13b/2ef93a49dbbed099.comp   # 112272 B, md5 83ea181c...
glslang.exe --target-env vulkan1.3 -V -o l_17_0df4_v2.spv study17/0df40019f205c72d_v2.comp # 66228 B, md5 a1e613e4...
glslang.exe --target-env vulkan1.3 -V -o l_5_0df4_track.spv study5/0df40019f205c72d_track.comp # 82500 B, md5 a24f24...
```

SHA-256 of the temp outputs that reproduce shipped files bit-exactly:
- `5429_ebc6.spv` `da3059f7...` and `5429_e2f8.spv` `6e540fd4...` = shipped ebc6/e2f8.
- `f3bbb_check.spv` `e01c4557...` = shipped f3bbb (MD5 `f3c3077f...`).
- `taa_37eda09a71af8251_v3.spv` `77ce7c48...` = shipped 37eda09a (also md5 `b31c1c14...`).
- `vulkan1.2_2398...` `bb1adf09...` / `vulkan1.2_7212...` `69a7a4a4...` = shipped skins.
- post-FX controls `76dd235b...`, `52ccc5bc...`, `1900b4b7...` = shipped eb327e4a, 8c58173e, bf924ea0.

No new GLSL fix was required for a proven shipped-set math/NaN/denorm/alias bug; the existing
fixes above reproduce the shipped binaries exactly. The concrete latent source bug remains the
lab `study13b` 2ef93a49 wave64 ballot logic (do not rebuild it with
`required_subgroup=64`); either keep the shipped native-wave64 binary or, if rebuilding that lab
source, request subgroup 32 (its 32-lane/warp-pair emulation assumptions) and re-run `hairbench`
and a real fight before installing. Also save/document the `f3bbb` temp source and its binding
assumption.

## Validation plan (no root edits; use temp replace dirs outside `<REPO>`)

1. **Offline**: re-run the compile commands above and compare MD5/SHA-256 to the shipped table.
   Run `spirv-val` (not present in this environment) on copied files if available; check
   `shader-replace:` lines in the next normal run: all three 5429 iface hashes (`ebc6`, `e2f8`,
   `f3bbb`) must show `-> ..._iface_...spv ... subgroup 0` with **no `kept:` line for 5429**;
   `2ef93a49`/`0df40019` must show subgroup 64 hits; check whether `8c58173e` appears in the
   base-run log (expected Pro-only per lab notes; if it hits in base it is the sharpener to A/B).
2. **Post-FX fidelity A/B**: make a temp copy of `shaders/` outside `<REPO>`, delete
   `eb327e4a`, `8c58173e`, `bf924ea0` (fallback to translation), run the same tutorial camera
   with `KYTY_SHADER_REPLACE=<temp>` and compare 6-frame bursts/PNG histograms against shipped;
   check ACES tone (blacks, warm shift, saturation), vignette/dirt corners, grain-off flat-area
   noise, and hair specular sparkle. Budget: ~0-0.8 ms/f GPU time (lab post-FX trio 0.81 ms/f;
   `8c58173e` 0.48 ms/f if it is active), no expected fps win from changing shipped files.
3. **TAAU safe disable**: temp dir with `37eda09a` removed; log should show
   `kept: no valid replacement for translation 55bb462e.../9ea8f8a...`; compare hair bursts. Cost
   if left off ~+0.3 ms/f with history. Any difference is TAAU intrinsic, not a v3 bug.
4. **2ef93a49/0df40019**: temp dir minus one shader at a time (never skip the dispatch); verify
   fallback log line and that `0df40019`/`2ef93a49` are not silently skipped; compare hair
   sparkle/OIT ordering and shadow edges. Cost if left on translation: `2ef93a49` ~0.3-1.2 ms/f,
   `0df40019` ~1.8-3.2 ms/f (lab numbers; measure on the target host). Do not install the lab
   study13b 2ef9 build.
5. **5429**: visual check all three interfaces (permutation can change per route/quality);
   compare hair crown/glint against the unattenuated translation fallback and confirm the
   attenuated values are an accepted artistic deviation. If the crown is still gray, use a
   dispatch-input dump to inspect buffer 6 base hair colour before further tuning; do not edit
   base colour blind. If `f3bbb` shows wrong shadows/hair, remove it from a temp dir first.
6. **Skins**: keep r20b-fixed; only test removing them in a temp dir if black/patchy skin appears;
   watch menu/select/fight for black patches. No fps change expected.

## Limitations

- No guest SPIR-V disassembly (`spv_*_r*.spvasm`) is present on disk, so post-FX output equality
  was checked mathematically, not instruction-by-instruction against the guest translation.
- No dispatch dumps exist for 5429/2ef93a49/0df40019; shipped compute binaries were reviewed by
  SPIR-V opcode/operand inspection and history, not executed.
- `spirv-val`/`spirv-dis` are not available in this environment; glslang compile success and
  binary comparison were used, plus a Python SPIR-V word-scanner for opcode/capability/operand
  checks.
- FPS figures are taken from the lab/HANDOFF measurements on the dev host; the AMD RDNA1 target
  may differ.
