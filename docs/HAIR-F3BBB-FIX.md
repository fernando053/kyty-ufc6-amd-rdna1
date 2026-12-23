# Hair shader 5429ea1e35018eb5: third interface `f3bbb940ab64083b`

Scope: static analysis of the emulator source clone, `shader_map.json`, the lab
source `ufc6/lab/study16/5429ea1e35018eb5.comp`, the shipped 5429 SPIR-V files and
the compile recipe. No game launch, no GPU bench, no commit. Only this doc and the
new `shaders/5429ea1e35018eb5_iface_f3bbb940ab64083b.{spv,meta}` files were added.

## Result

The missing interface is not a simple re-ordering/count mismatch of the two shipped
variants. In the third permutation the first shadow map, `IMG24_0` (metadata image
resource #1, depth-compare `Dim2D`), becomes a depth-compare `Dim2DArray`
descriptor. The engine therefore creates a new descriptor group at binding 25
(`image_25[1]`) and shrinks `image_24` from 3 entries to 2. All other bindings match
the default (`ebc6`) layout.

Added:

| File | Size | SHA-256 |
|---|---:|---|
| `shaders/5429ea1e35018eb5_iface_f3bbb940ab64083b.spv` | 491004 B | `e01c45574a52b1ad7bee4b0c84c0220d53459fa3f801df381858ac83fd6ee63c` |
| `shaders/5429ea1e35018eb5_iface_f3bbb940ab64083b.meta` | 32 B | `c758eeac37e102e1718cfb48ea439f66b4f625cc09f38ca629de334219aa944c` |

SPV MD5: `f3c3077f0502d0115b5c2b0d5e7ea577`. Meta content is the same agnostic
32-byte file as the other 5429 variants (`min_subgroup=1\nmax_subgroup=128\n`),
so no wave32 is forced (`subgroup 0` in the log).

## How `iface` is computed

`ComputeInterfaceFingerprint()` in
`<source-clone>/src/graphics/shader/recompiler/ShaderRecompiler.cpp`
(lines 722-770) builds a `uint32_t` word array and returns `XXH3_64bits` of it.
Fields, in order:

1. schema version (`1` without `KYTY_REPLACE_PORTABLE_V2`, `2` with it), stage,
   `push_data_start_dword`, `UsesPushData()`, `ShaderDataDwords()`,
   `memory_offset_dword`, `dispatch_thread_dword`, `track`, `TrackDword()` (if
   track), `table`, `user_data_registers` (count + indices), `buffer_strides`
   (count + indices), [schema 2 only: `buffer_formats` (count + indices)],
   `descriptors` (count, then for each group: `NativeBinding(stage, kind)`,
   `kind`, `resources.size()`), workgroup shape (threads x3, wave size, LDS dwords),
   compute flags (`lds_storage`, `dispatch_thread_dimensions`).
2. It hashes only the **kind and resource count** of each descriptor group, not the
   resource indices inside the group, and no SPIR-V bytes.
3. The repo launch path (`jogar.ps1`, `profiles/default-07.ufcprofile.json`) does
   **not** set `KYTY_REPLACE_PORTABLE_V2`, so the live schema is version 1.

All three known hashes were reproduced exactly by replaying that function in Python
(`xxhash` XXH3-64) against the three `5429ea1e35018eb5` records in `shader_map.json`
(18 buffers, dynamic strides `[0,1,2,5,6,7,9,10,11,12,13,14,15,16,17]`, formats
`[3,4,8]` not included in schema 1, `track=1` at push dwords 16-17,
`ShaderDataDwords=18`, threads 64x1x1, LDS 384, wave 64):

| `shader_map` record | meta dims image #1/#6 | descriptor groups (kind:count) | replayed iface |
|---|---|---|---|
| rec 0 | 3 / 3 | Buffers 0:18, UniformBuffers 56:1, image_3 (kind 3):9, image_4 (kind 4):5, image_24 (kind 24):3, Samplers 49:7 | `ebc6bb5a670c5b1c` |
| rec 1 | 3 / 5 | 0:18, 56:1, 3:8, 4:6, 24:3, 49:7 | `e2f8c63357d4d37f` |
| rec 2 | 5 / 3 | 0:18, 56:1, 3:9, 4:5, 24:2, **25:1**, 49:7 | `f3bbb940ab64083b` |

The fingerprint vectors are 53, 53 and 56 `uint32_t` words respectively. All set
`TrackDword=16` and `ShaderDataDwords=18` (matching the replacement source's use of
`vsharp.w[16..17]` for the dirty-track table). The three records differ in `meta_b64` only at
dword 141 (byte 564) and dword 201 (byte 804), which are the `dimension` field
(`Specialization::Image::dimension`) of image resource #1 and #6:

- rec 0: image #1 `Dim2D` (3), image #6 `Dim2D` (3) -> `ebc6`
- rec 1: image #1 `Dim2D` (3), image #6 `Dim2DArray` (5) -> `e2f8` (R615)
- rec 2: image #1 `Dim2DArray` (5), image #6 `Dim2D` (3) -> `f3bbb`

`ImageDimension` enum values: 3=`Dim2D`, 5=`Dim2DArray`. `DescriptorBindingForImage()`
maps sampled float depth-compare 2D to kind 24 (`FirstComparisonImageBinding 22 + 2`)
and depth-compare 2DArray to kind 25 (`22 + 3`); normal sampled float 2D/2DArray map
to kinds 3/4.

## Semantics: which resources are these

The metadata image list is in first-use order. Mapping it through the source macros
gives a consistent map for both shipped variants:

| meta # | semantic | rec 0 (ebc6) | rec 1 (e2f8) | rec 2 (f3bbb) |
|---:|---|---|---|---|
| 0 | `IMG3_0` (hair albedo) | image_3[0] | image_3[0] | image_3[0] |
| 1 | `IMG24_0` (first CSM shadow map) | image_24[0] | image_24[0] | **image_25[0] (2DArray)** |
| 2 | `IMG24_1` (second CSM shadow map) | image_24[1] | image_24[1] | **image_24[0]** |
| 3 | `IMG3_1` | image_3[1] | image_3[1] | image_3[1] |
| 4 | `IMG3_2` | image_3[2] | image_3[2] | image_3[2] |
| 5 | `IMG3_3` | image_3[3] | image_3[3] | image_3[3] |
| 6 | `SAMPLE_LUT288` (LUT) | image_3[4] | **image_4[0]** | image_3[4] |
| 7 | `IMG3_5` | image_3[5] | image_3[4] | image_3[5] |
| 8 | `IMG4_0` | image_4[0] | image_4[1] | image_4[0] |
| 9 | `IMG4_1` | image_4[1] | image_4[2] | image_4[1] |
| 10 | `IMG24_2` (third shadow map) | image_24[2] | image_24[2] | **image_24[1]** |
| 11 | `IMG3_6` | image_3[6] | image_3[5] | image_3[6] |
| 12 | `IMG3_7` | image_3[7] | image_3[6] | image_3[7] |
| 13 | `IMG3_8` | image_3[8] | image_3[7] | image_3[8] |
| 14 | `IMG4_2` (cube) | image_4[2] | image_4[3] | image_4[2] |
| 15 | `IMG4_3` (cube) | image_4[3] | image_4[4] | image_4[3] |
| 16 | `IMG4_4` (cube) | image_4[4] | image_4[5] | image_4[4] |

Resource vectors:

- rec 0 (`ebc6`): `image_3=[0,3,4,5,6,7,11,12,13]`, `image_4=[8,9,14,15,16]`, `image_24=[1,2,10]`
- rec 1 (`e2f8`): `image_3=[0,3,4,5,7,11,12,13]`, `image_4=[6,8,9,14,15,16]`, `image_24=[1,2,10]`
- rec 2 (`f3bbb`): `image_3=[0,3,4,5,6,7,11,12,13]`, `image_4=[8,9,14,15,16]`, `image_24=[2,10]`, `image_25=[1]`

rec 1 corresponds to the existing `-DVARIANT_R615` source branch (LUT moves
from `image_3[4]` to `image_4[0]`, `IMG4_*` shift by one, `IMG3_5..8` shift down
by one), confirming the map. rec 2 keeps the `ebc6` image_3/image_4 mapping exactly
and only moves `IMG24_0` to binding 25.

## Why the existing ebc6/e2f8 SPVs cannot be reused

- `ebc6` declares `image_3[9]`, `image_4[5]`, `image_24[3]`, binding 24, and no
  binding 25. Under `f3bbb` the engine binds `image_24[0]=IMG24_1`,
  `image_24[1]=IMG24_2` and `image_25[0]=IMG24_0`. The shipped ebc6 SPV would read
  IMG24_1/IMG24_2 from the wrong slots (off by one) and never declare image_25;
  IMG24_0 would sample `image_24[0]` (actually IMG24_1) as a 2D texture, wrong
  cascade data, and the descriptor at binding 25 is unused.
- `e2f8` additionally has the R615 `image_3[8]`/`image_4[6]` layout, which is also
  wrong for `f3bbb`'s `ebc6`-style image_3[9]/image_4[5].

Neither is interface-compatible; a new third SPV was built.

## Compiled third variant

Built from `<source-clone>/ufc6/lab/study16/5429ea1e35018eb5.comp`
in a temp directory with:

- the same Option B edits already present in the shipped ebc6/e2f8 SPVs
  (`out_glint = glint_exp * glint_w * 0.25;`,
  `out_r0 = M.x * a0 * 0.5;`). Proof: unmodified source compiled to the old lab
  hashes `c4860d48...` / `2980a74c...`; with these two edits it reproduces the
  shipped files bit-exactly (`f58f192218dcad058bc31e83825b3a09` ebc6,
  `b00d5423bda474507288c34e5e7e5917` e2f8).
- added `VARIANT_F3BBB` selectors (kept default branch identical to ebc6):

```
#ifdef VARIANT_F3BBB
layout(set = 0, binding = 24) uniform texture2D image_24[2];
layout(set = 0, binding = 25) uniform texture2DArray image_25[1];
#define IMG24_0 image_25[0]
#define IMG24_1 image_24[0]
#define IMG24_2 image_24[1]
#else
layout(set = 0, binding = 24) uniform texture2D image_24[3];
#define IMG24_0 image_24[0]
#define IMG24_1 image_24[1]
#define IMG24_2 image_24[2]
#endif
```

- the only `IMG24_0` use (source line 906, CSM gather) becomes a 2D-array depth
  gather with the extra address component `v42` as layer:

```
#ifdef VARIANT_F3BBB
{ vec4 _t = textureGather(sampler2DArrayShadow(IMG24_0, shadow_samplers[1]), vec3(F(v40), F(v41), F(v42)), F(v39)); ... }
#else
{ vec4 _t = textureGather(sampler2DShadow(IMG24_0, shadow_samplers[1]), vec2(F(v40), F(v41)), F(v39)); ... }
#endif
```

`v42` is `roundEven(F(v16))` at source line 865 (current shadow cascade index),
written but dead in the 2D variants; it is the 4th address VGPR of this MIMG gather
(base v39 = dref, v40/v41 = u/v, next contiguous v42 = array layer). This matches
`ImageSampleLayout`/`CoordF32` in `spirvEmitterImage.cpp` (compare component first,
then 3 coordinates for `Dim2DArray`) and the generated SPIR-V contains
`OpImageDrefGather` with a `vec3` coordinate built from `v40,v41,v42` and dref
`v39`. No other instruction was changed.

Compile command (glslang 16.7.0, same recipe as study16):

```
glslang.exe --target-env vulkan1.3 -V -DVARIANT_F3BBB -o 5429ea1e35018eb5_iface_f3bbb940ab64083b.spv f3bbb.comp
```

Offline checks performed on the installed file:

- `python tools/shader_ab.py validate --spv ... --meta ...` -> `RESULT: OK`
  (shallow header/meta check; 491004 B, SPIR-V 1.6, entry `main` GLCompute,
  30307 instructions, same capability set as shipped ebc6).
- Reflected bindings: set 0 binding 0 `buffers[18]` + `buffers_u16[18]`, binding 3
  `image_3[9]` (2D), binding 4 `image_4[5]` (2DArray), binding 24 `image_24[2]`
  (2D), binding 25 `image_25[1]` (2DArray), binding 49 `samplers[7]` /
  `shadow_samplers[7]`, binding 56 `uniform_buffers[1]` — exactly the `f3bbb`
  layout above.
- Only one depth gather changed (the first `OpImageDrefGather`, now vec3 coord);
  `ImageGather` count (8) and `OpImageDrefGather` count (11) are unchanged vs ebc6;
  instruction count 30307 vs 30297 (+10 for the added layer coordinate/variable).
- `iface` replay with the f3bbb metadata equals `f3bbb940ab64083b`.

Not verified: real GPU execution/visual output (task forbids game launch). The
remaining uncertainty is only the runtime sampling of the 2DArray shadow layer;
the sweep above/`v42` evidence is static, so the smoke/visual steps below are
required before considering the fix fully validated.

## Validation plan (run when a launch is allowed)

1. **Pre-flight / temp replace dir** (do not modify root again): copy `shaders/`
   to a temp dir, or use `tools/shader_ab.py prepare --hash 5429ea1e35018eb5 --iface
   f3bbb940ab64083b --candidate shaders/5429ea1e35018eb5_iface_f3bbb940ab64083b.spv
   --workdir <temp> --copy` (the candidate is already in root; root `shaders/` is
   the normal replace dir for `jogar.ps1`).
2. **Smoke run**: `powershell -ExecutionPolicy Bypass -File tools/game_smoke.ps1
   -RunGame -Game <PPSA23566-app0> -Quality 0.7 -DurationSeconds 60
   -ScreenshotSeconds 20,21,22,23,24,25 -ArtifactsDir <dir>`. Inspect the log
   (`KYTY_SHADER_REPLACE` must point to `shaders/`; do not set
   `KYTY_REPLACE_PORTABLE_V2`, or the schema-v2 hash changes the filename):
   - MUST contain:
     `shader-replace: 5429ea1e35018eb5 translation 282c0f8562fef111 (iface) -> 5429ea1e35018eb5_iface_f3bbb940ab64083b.spv iface f3bbb940ab64083b subgroup 0`
     (translation hash/iface may print as `(exact)`? For this permutation it is
     `(iface)`; `subgroup 0` from the agnostic meta).
   - MUST NOT contain `shader-replace: 5429ea1e35018eb5 kept:` (previously the
     only kept line); also check no `skipped` line for 5429, no
     `Error/Fatal`, no `materialize-failed`, no Vulkan validation errors.
3. **Visual test**: tutorial/fight captures (same camera as baseline):
   - Verify hair shading/crown matches the current expected look (Option B already
     attenuates `out_glint`/`out_r0`; no bright white/gray crown or sparkle), and
     left-fighter CSM hair shadows are coherent, not black/garbled, no missing
     shadows, no flicker.
   - Compare crops/head ROI luminance/mean vs baseline captured with ebc6/e2f8 and
     run `tools/visual_guard.py` with the hair crop from
     `docs/HAIR-FIDELITY-ANALYSIS.md` (e.g. `--hair-crop 0.31,0.14,0.45,0.33
     --hair-brightness 150 --hair-saturation 45 --hair-threshold 0.10`), plus a
     baseline A/B with the f3bbb file missing to confirm the only visual delta is
     expected (no new artifacts).
   - If shadows look wrong (e.g. cascade jumps, wrong shadow layer), stop and
     remove the new files; the likely candidate is layer source `v42` vs another
     address component and would need an original f3bbb translation dump
     (`KYTY_DEBUG_DUMP_SPIRV=5429ea1e35018eb5` or equivalent) to compare.
4. **FPS / GPU time**: run an A/B/A/B fight with the existing `tools/bench.py` /
   `tools/fightreport.py` (`gpu-busy`, `gpu-gap`, per-shader zone log for
   `5429ea1e`). Expect neutral-to-better on frames using the f3bbb permutation
   (replacement is 1.8-5.7x faster than the wave64 translation; previous
   translation measured ~0.53-1.56 ms/f in different scenes), with no regression
   or crash. Verify `5429` is no longer taking the slow translation path on that
   permutation and `f3bbb` logs once per compiled permutation.
5. **Rollback**: delete
   `shaders/5429ea1e35018eb5_iface_f3bbb940ab64083b.spv` and `.meta`; the engine
   then logs `kept: no valid replacement ... (iface f3bbb940ab64083b)` again. No
   other file was modified.


Note: the f3bbb .meta was later extended with `features=bda,float_controls_f32` (64 B, SHA-256 `c758eeac37e102e1718cfb48ea439f66b4f625cc09f38ca629de334219aa944c`) by docs/META-FEATURES-FIX.md; the .spv hash is unchanged.
