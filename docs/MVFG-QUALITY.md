# MVFG 2x visual-quality analysis: bugs, ranked fixes, and A/B validation

Date: 2026-12-24. Scope: read-only quality review of the uncommitted MVFG 2x implementation in
the source clone `<source-clone>`
(worktree was being edited by another agent; line numbers are as inspected on 2026-12-24 and
`mvfg.cpp`/`swapchain.cpp` line numbers may shift by a few lines). No source file was edited,
no game was launched, no commit was made; the only repository file written is
`docs/MVFG-QUALITY.md`.

Citations use `path:line` or `path:start-end`. "Observed" = read in the cited source or log;
"calculated" = arithmetic reproduced with a script from the cited constants; "inferred" =
concluded from code/log structure but not measured on a GPU.

Evidence roots:

- `SRC/` = `<source-clone>` (all Kyty
  file paths below are relative to `SRC/` unless prefixed `repo/`).
- `repo/` = `<repo>`.
- `%TEMP%/lumegx-ref` = LumeGX-RDNA1 @ `89317f5fde62886c668bd8527d8a46e462461242`.
- `%TEMP%/larp-navi-ref` = Larp-Navi @ `4cfc938ce857bb5db2147c8e09ee4d8342c215c4`.
- `%TEMP%/ps5-mvfg-ref` = ps5-fgng / ps5-mvfg @ `d0417f5a06980b3cebbaa4f03237d4f064930f72`.
- `repo/_Logs/jogar_20261224_025815.log` = 2026-12-24 02:58 run (SDR 1920x1080, 2x, pacer on).
  An earlier 02:51 log was rotated out by that run while this analysis was in progress; numbers
  quoted from it (480x272 render mode, 100+100 presented fps, `motion capture 480x272 render,
  480x272 vectors`) were read before rotation and are marked accordingly.
- `%TEMP%/mvfg{4,5,6}_{110,130}.{png,jpg}` = scratch screenshots from earlier test runs; their
  capture script is not part of the repo. They are used only for the narrow observations stated
  in section 2.3, with the caveat that the screenshots do not identify real vs generated frames.

This document complements `repo/docs/MVFG-FORMATS.md` and `repo/docs/MVFG-IMPL.md`; it does not
repeat their format/presentation/lifecycle findings except where a quality fix depends on them.

## 1. Verified baseline: what is already right and should not be disturbed

These are confirmed by the current source and the 02:58 log; proposed changes must preserve them.

1. **Colour source is the final presented picture.** `Presenter::PrepareFrame` calls
   `Mvfg::CommitPresentation` for main-bus VideoOut frames (`swapchain.cpp:1989-2026`), PASS 8
   copies that frame into the presentation container (`mvfg_passes.comp:486-505`), and
   `F_HDR` is set only for linear-float presentation (`mvfg.cpp:2246-2250`,
   `SelectContainerFormat` `mvfg.cpp:1223-1253`). Log: `presentation colour 1920x1080 container
   R8G8B8A8Unorm (swapchain R8G8B8A8Unorm, display-encoded)` (`log:626`).
2. **Generated frames are presented before the real frame** (`swapchain.cpp:1872-1924`,
   `mvfg.cpp:2399-2738`); 02:58 log: `first generated frame scheduled BEFORE real frame
   (swapchain image 4, 1920x1080, token 113)` (`log:631`), and `shown 203.9 fps (real 102.0 +
   gen 102.0) paced` (`log:688`). The 02:51 log likewise showed ~200 presented fps at 1080p with
   `0 dropped` in nearly every window, i.e. the current 2x compute load is not frame-rate
   limiting on this machine.
3. **Kyty overlays are composited over generated frames** via the premultiplied UI texture
   (`swapchain.cpp:1502-1505`, `swapchain.cpp:1715-1787`, `mvfg.cpp:1838-1905`,
   `mvfg.cpp:1864-1869`). Both screenshot frames (`%TEMP%/mvfg6_110.png`, `mvfg6_130.png`) show
   the Kyty performance overlay including `MVFG gen ... fps | total ... fps`; the game's own HUD
   is in the VideoOut picture and cannot be separated without a HUDless/UI-layer capture.
4. **Motion sign/scale matches the references for the observed configuration.** The title sends
   `motion scale -960.00,540.00` = `(-W/2, +H/2)` with render 1920x1080 and R16G16F vectors
   1920x1080 (`log:621`). LumeGX computes `render_motion_scale(scale, render, vectors) = scale *
   render/vectors` (`%TEMP%/lumegx-ref/crates/larp-gpu/src/mvfg.rs:339-351`, used at
   `:466-473`), which is `(-960, +540)` when render == vectors. Our `MakePush` passes the title
   scale unchanged (`mvfg.cpp:922-925`) and the shader treats it as render pixels pointing B→A
   (`mvfg_passes.comp:30-32, 103-110, 166-179, 337-342`). For `rsz == vsz` the two agree. The
   missing `render/vector` ratio (section 4.10) is a latent mismatch only when the vector
   texture differs from the render grid; both observed runs had them equal (1920x1080, and
   480x272 render/vectors in the 02:51 log).
5. **Depth convention** is reverse-Z with `flags 0x1` (`log:621`), `near 0.1 far 1000.0`, raw
   D32S8 depth captured to R32F through the PSSR2 sampled view (`renderPssr.cpp:518-531`,
   `mvfg_passes.comp:465-478`), `meters()` matches LumeGX (`mvfg_passes.comp:83-89`,
   `%TEMP%/lumegx-ref/crates/larp-gpu/src/mvfg.hlsl:54-68`).
6. **2x time `t` is correct:** `count = min(Mode()-1, 3)` and `t = (k+1)/(count+1)`
   (`mvfg.cpp:2302, 2319-2322`), so one generated frame at `t = 0.5`; 3x/4x give 1/3,2/3 and
   1/4,1/2,3/4. This matches LumeGX (`%TEMP%/lumegx-ref/crates/larp-gpu/src/mvfg.rs:29-33`).
7. **The shader core is a faithful port of LumeGX `mvfg.hlsl`** except for the key packing
   (section 3.1) and the PASS 7/8 additions. Dilation, scatter footprint, pyramid, offB/hole
   fill, visibility blend, edge fade and shading/text/overlay heuristics match LumeGX lines
   79-490 nearly line for line; this is the right baseline to tune from.
8. **Device support for 64-bit buffer atomics already exists:** `features.shaderBufferInt64Atomics
   = VK_TRUE` (`vulkanWindow.cpp:77`) and is checked at device creation (`vulkanWindow.cpp:306-307`);
   shaders compile with `glslangValidator -V --target-env vulkan1.3` (`CMakeLists.txt:420-435`).
   This makes the preferred key fix (3.1) cheap to implement without a new feature request.

## 2. Evidence limitations and what the screenshots show

1. No GPU run was performed for this analysis; all defect claims below are from source,
   reference comparison, arithmetic, and the existing logs. Any statement about pixel-level
   improvement is a hypothesis to confirm with the A/B plan in section 6.
2. The 02:58 log and the 02:51 log both ran SDR, 1920x1080 render and output, vectors 1920x1080,
   mode 2x, MVFG pacer on (`log:45-52, 620-631, 688`). HDR10 (`A2B10G10R10`), 4K render,
   3x/4x, and non-native window sizes were not observed.
3. `%TEMP%/mvfg6_110.png` vs `mvfg6_130.png` (1920x1080 PNGs, ~0.2 s apart in the run) were
   compared for static regions: the game HUD tutorial text region `(45,850)-(400,990)` changed
   by mean absolute luma difference 5.01 (9.4% of pixels > 12/255), while the mat directly below
   it `(45,1000)-(400,1065)` changed by 0.94 (0.2% > 12). That is consistent with either (a) the
   HUD text itself animating/fading or (b) one of the two captures being a generated frame where
   the baked HUD was warped/softened/held by the heuristics. It is **not** proof of an MVFG HUD
   defect; it motivates the generated-frame capture and metrics in section 6 (a debug dump of
   generated output, or forced-`t` comparison, is needed to attribute it).

## 3. Ranked findings (visual gain vs GPU cost)

Cost is relative to the current generated frame, which already dispatches clear + scatter +
6x down + 6x up + resolve at render/output size with full `ALL_COMMANDS` barriers
(`mvfg.cpp:1501-1545`). The 2x load currently sustains ~100 real + ~100 generated fps at 1080p
(`log:688-956`), so the P0/P1 items are negligible in cost.

| # | Finding | Visual gain | GPU/CPU cost | Confidence | Priority |
|---|---|---|---|---|---|
| 3.1 | Scatter key depth band saturates at 31 for all real depths; speed quantised to 8 px; tie broken by bottom-right source id; 4K id spills into speed. | Very high (ghosting, wrong foreground layer, holes, edge shimmer, 4K) | 8 B vs 4 B per texel key, same atomic count (64-bit) or +1 cheap pass + 4 B (fallback) | High (arithmetic + source) | P0 |
| 3.2 | Resolve never rejects B when B's own vector at the sample disagrees with the field vector; A motion check is soft and only when B is visible. | High (double edges/ghosting on silhouettes, limbs, hair, skin edges) | ~1 RG16F fetch on moving pixels | Medium-high (ps5-fgng tested rule) | P0 |
| 3.3 | "Thin near object over far background" is only protected for text/overlay when both real frames are >15 m; shading hold can erase thin foreground (cage fence, posts, limbs against crowd). | High in pans/turns (thin-object erasure/specks, broken edges) | 2 depth loads + ALU per output pixel | Medium-high | P1 |
| 3.4 | Warped samples use plain bilinear; both samples blended 50/50 at `t=0.5`, which blurs and double-images fine detail; ps5-fgng's `sharp()` and nearest-time single sample fix this. | Medium-high (sharpness, reduced double-image on hair/skin/text) | ~0 fetch, ~10 ALU; single sample is free | Medium (aliasing/judder risk, needs A/B) | P1 |
| 3.5 | Non-finite/huge vectors are not sanitised; when both warped samples are off-frame (cuts, sky `-10000` vectors) output blends edge-clamped colours; no in-game camera-cut reset beyond 150 ms hitch/title reset flag. | Medium-high on cuts/camera switches (one corrupted frame per cut) | ~4 ALU in PASS 7; 0 extra fetches in resolve | Medium (cut rate/reset flag unobserved) | P1 |
| 3.6 | Motion capture matched to colour frame by "newest pending seq" rather than frame identity/FIFO. | High **if** render and VideoOut runs are out of phase; zero currently if 1:1 | CPU only | Unverified; risk | P1 (diagnostic first) |
| 3.7 | Baked HUD: only the generic text/same-place heuristics; text rule gated at `length(m) > 2 px`; no UI mask/HUDless path. | Medium (HUD text softness/smear under small motion) | Small if heuristic-only | Medium; title-specific | P2 |
| 3.8 | Real frame uses mip prefilter/`PresentFilter`/FXAA path when scaling; generated frame uses a single linear `vkCmdBlitImage` and never gets FXAA. | Low at 1:1 (observed), medium at non-native window sizes or FXAA on | Only when scaling/FXAA; could reuse filter draw | Medium (conditional) | P2 |
| 3.9 | `vscale` lacks LumeGX's `render/vector` ratio; per-slot near/far/reverse-depth of A ignored in push constants. | Low today (`rsz == vsz` in logs); latent | 0 | High (source) | P2 |
| 3.10 | HDR10 10-bit/PQ path uses 8-bit thresholds; fallback container RGBA16F + `vkCmdBlitImage` to 10-bit UNORM is unvalidated. | Unknown (no HDR run) | 0 | Low/unverified | P2 |
| 3.11 | Hole fill lacks ps5-fgng's long-range 16-tap hole search; A-side neighbour test is weaker (20%/both-edges vs 10%/any). | Medium in fast pans with silhouette disocclusion; risk of changing tuned behavior | 1 pass, early-out mostly; extra taps at edges | Medium | P2/P3 |
| 3.12 | Generated frames are in container at VideoOut size; PASS 8 is identity resample when sizes match; whole generation runs for `F_SHOW_B` frames (wasted GPU only); full `ALL_COMMANDS` barriers between passes. | None (perf/robustness only) | Potential small savings | High (source) | P3 |

### 3.1 P0: Scatter key depth band is saturated and precision is lost at every resolution

**What the code does now** (`SRC/src/graphics/host_gpu/shaders/mvfg_passes.comp:190-200`):

```glsl
uint band = 1u; // the sky (depth 0) still counts
if (v.z > 0.0) {
    band = uint(min(int(floor((log2(v.z) + 40.0) * 3.8018)), 31)); // 1 / log2(1.2)
}
uint speed = 31u - min(uint(length(m)) >> 3u, 31u);
uint key = (band << 27u) | (speed << 22u) |
           uint(o.y * int(params.rsz.x) + o.x);
```

**Reference:** LumeGX uses `key = ((uint(q) << 8) | uint(255 - min(int(length(v.xy)), 255))) + 1`
with no upper clamp on `q` (`%TEMP%/lumegx-ref/crates/larp-gpu/src/mvfg.hlsl:176-182`): full
8-bit log2 band (20% tie steps) and 1-pixel speed resolution. Larp-Navi adds a second word and
a TIE pass because equal `(band, inv_speed)` keys otherwise let several texels write the field
(`%TEMP%/larp-navi-ref/crates/larp-gpu/src/mvfg.hlsl:172-214`). `repo/docs/MVFG-FORMATS.md:492-498`
noted only the 4K id overflow; the saturation below affects 1080p too and is the larger bug.

**Calculated evidence** using the title's values from `log:621` (reverse depth, near 0.1,
far 1000, `rz = d`, `meters(rz) = n*f/(n + rz*(f-n))`, `mvfg_passes.comp:83-89`):

| distance | rz (reverse-Z) | log2(rz) | LumeGX `q` | our `band` |
|---:|---:|---:|---:|---:|
| 0.2 m | 0.49995 | -1.00 | 148 | 31 |
| 1 m | 0.09991 | -3.32 | 139 | 31 |
| 5 m | 0.01990 | -5.65 | 130 | 31 |
| 20 m | 0.00490 | -7.67 | 122 | 31 |
| 100 m | 0.00090 | -10.12 | 113 | 31 |
| 900 m | 1.11e-05 | -16.46 | 89 | 31 |

`band` reaches 31 whenever `rz >= 2**-(40 - 31/3.8018) = 2.59e-10` (calculated), i.e. for
effectively every real scene depth; only exact sky (`rz == 0`, band 1) and astronomically small
`rz` differ. Consequences, in order of visibility:

1. **Depth ordering is replaced by "slower screen motion wins".** With band fixed at 31, the
   higher `speed` field (`31 - (|m| >> 3)`) wins. A stationary or slow background texel beats a
   fast moving foreground texel on every overlapping 2x2 splat cell. In a fight this is the
   common case: a punch/kick/step crossing mat, cage, crowd or torso. The cell receives the
   background's motion and depth (`mvfg_passes.comp:174-176, 183-200`), the field marks the
   cell non-hole (`keys != 0`, line 286), and the resolve samples A/B along background motion:
   the fast limb is replaced by background/ghosted content for that generated frame. The
   LumeGX intent ("nearest depth generally wins; equal depth bands prefer slower motion",
   `%TEMP%/lumegx-ref/crates/larp-gpu/src/mvfg.hlsl:173-181`) is lost: the 20% depth tie window
   became a 100% tie window.
2. **Speed is quantised to 8-render-pixel buckets** (`length(m) >> 3`, capped at 248 px) and
   only 5 bits. At 1080p render this makes 0-7 px motions tie; at the 480x272 render mode seen
   in the 02:51 log it is 32-output-pixel buckets (with `sc = 4`).
3. **Tie-break favours the bottom-right-most source texel.** `atomicMax` keeps the largest key,
   and the id is `o.y*rsz.x + o.x`; among equal band/speed cells the writer is the largest id
   (bottom-right). That is deterministic (good, one writer in PASS 3 at <= 1440p) but biases
   shared edges toward one side; combined with the lost depth band it makes the bias visible.
4. **At 4K the id is not masked and needs 23 bits.** 1920x1080 = 2,073,600 (21 bits) and
   2560x1440 = 3,686,400 (22 bits) fit the 22-bit field; 3840x2160 = 8,294,400 (23 bits) and
   5120x2880 = 14,745,600 (24 bits) overflow into the speed bits via the OR (bits 22/23 of the
   id OR into speed bits 0/1; at 8K bits 22-24). This corrupts the speed ordering (lower rows
   get spurious speed priority) and makes key collisions possible: e.g. source `id = 0` with
   `speed = s` and `id = 4194304` with `speed = s-1` OR to the same key, so PASS 3 can have two
   non-atomic writers of `lvl[0]` (`mvfg_passes.comp:176`) -> outline shimmer/racing, and the
   keys buffer is still only 32-bit (`mvfg.cpp:1173,1189`).

**Fix, preferred: 64-bit key with `GL_EXT_shader_atomic_int64` (no extra pass).**
`shaderBufferInt64Atomics` is already forced/checked (`vulkanWindow.cpp:77,306-307`) and the
build targets Vulkan 1.3 (`CMakeLists.txt:427`). Layout: `band` 16 bits (bits 48-63; max
`q+2 = 161`), `invspeed` 8 bits (bits 40-47; 1 px resolution, capped at 255), `id` 32 bits
(bits 0-31; unique up to 4G texels and nonzero).

Shader changes in `mvfg_passes.comp`:

```glsl
#extension GL_EXT_shader_atomic_int64 : require
layout(set = 0, binding = 7) buffer KeysBuf { uint64_t data[]; } keys;
// PASS 0 (clear):
keys.data[i] = 0ul;
// PASS 2 (keys):
uint band = 1u;
if (v.z > 0.0)
    band = uint(clamp(floor((log2(v.z) + 40.0) * 3.8018), 0.0, 159.0)) + 2u;
uint invspeed = 255u - uint(clamp(length(m), 0.0, 255.0));
uint64_t tie = uint64_t(uint(o.y) * params.rsz.x + uint(o.x)) + 1ul;
uint64_t key = (uint64_t(band) << 48) | (uint64_t(invspeed) << 40) | tie;
splat(o, key, v);            // splat takes uint64_t key; atomicMax(keys.data[i], key)
// PASS 3: if (keys.data[i] == key) imageStore(...)
// PASS 6, hole test: keys.data[uint(r.y) * params.rsz.x + uint(r.x)] == 0ul
```

Host changes: keys buffer/descriptor range `rx * ry * sizeof(uint64_t)` (`mvfg.cpp:1173,1189`);
buffer usage and `keys_info` otherwise unchanged; add one startup log of the key mode and a
device-feature check if `shaderBufferInt64Atomics` is ever not enabled. Band `>= 2` preserves
"sky band 1 counts as a key" (`mvfg_passes.comp:193`). Memory: +8.3 MB at 1080p render,
+14.7 MB at 1440p, +33 MB at 4K.

**Fallback if 64-bit buffer atomics must not be relied on: Larp-Navi's 2-word key + TIE pass**
(`%TEMP%/larp-navi-ref/crates/larp-gpu/src/mvfg.hlsl:172-214`): keys become two `uint32` per
texel (`band<<8 | invspeed`, and `tie = o.y*rsz.x+o.x+1`); PASS 2 `atomicMax(keys[2i], key)`;
new PASS (number it 9 to keep PASS 8 display) does `if (keys[2i]==key) atomicMax(keys[2i+1], tie)`;
PASS 3 writes only when both words match; clear writes both words 0; hole checks `keys[2i]==0`.
Cost: 8 B/texel plus one extra cheap dispatch over the render grid (only a buffer load + rare
atomic; no image reads) and one barrier. Either fix restores the depth-band/speed precision;
both fit the current command structure in `GenerateOne` (`mvfg.cpp:1521-1545`).

A/B comparison: keep the old key under a temporary selector (`KYTY_MVFG_KEY=legacy|64|tie`) and
compare generated frames on overlapping fast foreground/background (section 6). Do not keep
the legacy key for 4K.

### 3.2 P0: B sample is accepted even when B's own vector disagrees; A motion test is weak/soft

**Gap.** In `mvfg_passes.comp:346-375`, `visA` is checked against A's depth (with soft `softA`
for motion mismatch only when `visA && visB0`) and B (`visB0 = !hole && inB`) is only rejected
by `near_edge` in the fringe rule (`:369-375`). If the field vector came from a foreground
depth/dilation or from the slower-wins / wrong-layer behaviour of 3.1, B's own vector at `qB`
can be a different object's vector at similar depth; the code then samples B with the wrong
motion, producing a ghost/duplicate edge. ps5-fgng rejects this explicitly in
`%TEMP%/ps5-mvfg-ref/shaders/motion/resolve.comp:183-190`:

```glsl
bool visB = !hole && inB;
if (prev && visB && dot(m, m) > 16.0) {
    const vec2 mB = motion_of(ng.cur, ivec2(qB / s)) * s;
    if (length(mB - m) > 0.25 * length(m) + 6.0) { visB = false; thrownB = true; }
}
```

and applies an A motion test at `resolve.comp:171-181` (`dot(m,m)>16`,
`length(mA*s - m) > 0.35*length(m)+8` -> hard reject unless in HUD box) plus an A neighbour
depth test at `resolve.comp:154-160` (`max depth of 4 A neighbours`, reject if
`metres(max) <= zP*0.90 - 0.05`). Our `softA` threshold is `lim_m = max(4.0, 0.6*len(v.xy))`
with a soft ramp over another `0.5*lim_m` (`:360-363`), i.e. much later than the ps5 rule
(0.35*len+8), and it never applies when B is not the other sample.

**Fix (P0 part: B check; P2: A hard test and A neighbour test).** Add after `bool visB = visB0;`
(`mvfg_passes.comp:366`); note `m = v.xy * sc` is already in output pixels (`:337`), and `mB`
returns render pixels (`:103-106`), so multiply by `sc`:

```glsl
if (visB && (params.flags & F_NOBVIS) == 0u && dot(m, m) > 16.0) {
    vec2 mBq = mB(ivec2(qB / sc)) * sc;
    if (length(mBq - m) > 0.25 * length(m) + 6.0) visB = false;
}
```

Suggested new flag bit `F_NOBVIS = 1u << 9` (512) mapped to `nobvis` in `RuleFlags()`
(`mvfg.cpp:132-138`) for A/B. Optional A hard test after `mA_land = mA(ra)` (`:353`), gated by
`F_NOAMV` and only when `dot(m,m) > 16.0`; keep `softA` for the fringe/edge fade so changes are
incremental:

```glsl
if (visA && (params.flags & F_NOAMV) == 0u && dot(m, m) > 16.0) {
    if (length(mA_land * sc - m) > 0.35 * length(m) + 8.0) visA = false;
}
```

Caveat for both: `mA_land`/`mBq` are sampled at render-grid cells; on sub-pixel motion and at
object boundaries the nearest-cell lookup can differ from the vector used by half a cell.
ps5-fgng's thresholds (`+6` output pixels, 25%/35% slack) are deliberately loose for this.
Because the current title's motion vectors come from PSSR2 at render resolution and `sc = 1`
at 1080p (`log:621`), the units above match ps5-fgng directly.

### 3.3 P1: `passing` guard for thin near things (cage fence, posts, limbs over crowd)

**Gap.** `thin` is `visA && visB && z0 > 15.0 && meters(v.z) < z0 * 0.9`
(`mvfg_passes.comp:436-438`): both real frames at the pixel must be farther than 15 m. It only
suppresses `text_here` and the final overlay rule (`:442,457`); the shading hold at `:393-430`
still replaces the warped result with the static same-place blend when `kdis > 0`. In a fast
pan, the field motion of a thin near object that crosses a still far place (chain-link fence,
cage post, a thin arm/wrist over the crowd, a referee's microphone) is the thin object's
motion; the two warped samples see background on one side and the object on the other, so
`dw3` is large -> `kdis = 1`; `d0 = |A0 - B0|` at the place is near zero if the place itself
barely changed -> `kst` is high -> `o.rgb = mix(o.rgb, a0*(1-t)+b0*t, kst)` erases/mangles
the thin object. The same applies to the final overlay rule (`:457-462`) when `dw > 48` and
`du < 0.25*dw`. This is the exact failure ps5-fgng documents as "thin posts broken up / white
specks on foliage" and guards with `passing` (`%TEMP%/ps5-mvfg-ref/shaders/motion/resolve.comp:345-358, 
416-429`; `%TEMP%/ps5-mvfg-ref/shaders/motion/fill.glsl:142-166`):

```glsl
// ps5-fgng (depth = rz, larger = nearer)
const bool passing = !hole && depth > 1.25 * depth_of(ng.cur, r) &&
                     (!prev || depth > 1.25 * depth_of(ng.prev, r));
const bool passEdge = passPan && ... && depth_of(ng.prev, ra) > 1.25 * depth_of(ng.prev, r) &&
                      depth_of(ng.cur, ivec2(qB/s)) > 1.25 * depth_of(ng.cur, r);
```

and disables the same-place still rule (`if (du < 3.0 && moving && !passing && same)`) and the
shadow-edge rule (`if (!keep && !passEdge && du < 24 ...)`), while rule 4
(`du < 0.25*dw && du < 24 && dw > 48`) is only reached when rule 3 does not fire.

**Fix.** Compute once after `hole` and before the shade block (in `mvfg_passes.comp` after
`:286`; `sc`/`scA` defined at `:280-281`):

```glsl
float zfield = v.z;
float zAp    = rzA(clamp(ivec2((vec2(p) + 0.5) / scA), ivec2(0), ivec2(params.rszA) - 1));
float zBp    = rzB(r);
bool passing = (params.flags & F_NOPASS) == 0u && !hole && zfield > 1.25 * zBp &&
               zfield > 1.25 * zAp;
```

Then gate: the shading hold `want` / `kst` in `:393-430` (at least branches 1 and 2; branch 3
already requires `hole`, so `passing` is false there), the `text_here` rule `:442` (add
`&& !passing`, matching ps5's rule 2), and the overlay rule `:457` (add `&& !passing`, matching
ps5's passing guard). New flag `F_NOPASS = 1u << 10` (1024) -> `nopass` in `RuleFlags()`. Depth
is already in registers in most pixels (`zBp`/`zAp` are the same place depths ps5 uses); cost
is two R32F loads plus compare. This does not depend on the 15 m gate and works for the cage
and foreground limbs in UFC6.

### 3.4 P1: Bilinear blur and 50/50 double-image at `t = 0.5`; ps5-fgng `sharp()` and nearest sample

**Gap.** `bilinear()` (`mvfg_passes.comp:246-248`, used at `:341-342`) samples A and B with
hardware bilinear; the weighted blend at `:381-386` gives `wA = 0.5, wB = 0.5` at `t = 0.5`
when both samples are visible (through `shA/shB`). Two bilinear-resampled frames are averaged,
which is two resamplings at different subpixel offsets: fine grain (hair, stubble, tattoos,
crowd, subtitles) is softened and can show a double edge. ps5-fgng addresses both:

1. `sharp()` (`%TEMP%/ps5-mvfg-ref/shaders/motion/resolve.comp:76-84,118-120`): before
   sampling, pulls the coordinate toward the nearest texel with a smoothstep on the fractional
   offset, cutting the bilinear blur without extra fetches:

```glsl
vec2 sharp(vec2 q) {
    vec2 f = fract(q - 0.5);
    f = f * f * (3.0 - 2.0 * f);
    return floor(q - 0.5) + 0.5 + f;
}
```

2. "Visible in both: the sample nearer in time alone, not the two mixed" (comment at
   `resolve.comp:13-16`; weighting at `resolve.comp:307`: `visA && visB ? (t < 0.5 ? 1.0 : 0.0)
   : ...`). At 2x `t = 0.5`, that picks B (the real frame that follows the generated frame)
   rather than averaging A and B; at 3x/4x it picks A for `t = 1/3` and B for `t = 2/3`.

**Fix (experimental, A/B).**
`sharp()`: add

```glsl
vec2 sharp_coord(vec2 q) {
    vec2 f = fract(q - 0.5);
    f = f * f * (3.0 - 2.0 * f);
    return floor(q - 0.5) + 0.5 + f;
}
vec4 bilinear_sharp(texture2D s, vec2 q) {
    if ((params.flags & F_NOSHARP) != 0u) return bilinear(s, q);
    vec2 r = clamp(sharp_coord(q), vec2(0.0), vec2(params.osz) - 1.0);
    return enc(vec4(texture(sampler2D(s, linearClamp), r / vec2(params.osz)).rgb, 1.0));
}
```

and use `bilinear_sharp` at `:341-342`. New flag `F_NOSHARP = 1u << 11` (2048) -> `nosharp`.

Single-near-sample: the minimal change that keeps the existing `softA`/edge-fade code is to
zero the farther sample when both are visible, behind `F_NEAR1 = 1u << 12` (4096) -> `near1`:

```glsl
float shA = visA && !((params.flags & F_NEAR1) != 0u && visB && params.t >= 0.5)
                ? (1.0 - params.t) * softA * max(fA, 0.02) : 0.0;
float shB = visB && !((params.flags & F_NEAR1) != 0u && visA && params.t < 0.5)
                ? params.t * max(fB, 0.02) : 0.0;
```

At `t = 0.5` this yields `wA = 0` -> `cB` only when both are visible; a hidden A/B still falls
back to the visible one through `shA/shB`; `wNone` (`:384-385`) is unchanged for both-hidden.
Note this raises crossfade error `|G - (A+B)/2|` by construction; validate with the sharpness
and ghost metrics together (section 6), not by one metric. If the smoothing transition between
generated and real frames looks like judder on pans, keep `sharp()` and drop `near1`; they are
independent flags.

Aliasing risk: `sharp()` steepens edges and can emphasize TAAU grain/sweat speculars in UFC6;
test close-ups and hair. `near1` can make generated frames track B slightly more than A,
potentially increasing A->G vs G->B mismatch on fast pans.

### 3.5 P1: Vector sanitisation, out-of-frame fallback, and camera cuts

**Gaps.**

1. `PASS 7` stores raw motion (`mvfg_passes.comp:478-484`) without rejecting NaN/Inf or the
   title's large "no motion" vectors (ps5-fgng normalizes NaN/Inf to `(-10000,-10000)` in
   `%TEMP%/ps5-mvfg-ref/shaders/motion/snap.comp:21-28` and treats `|m| >= 1600` shown pixels as
   no-motion; `fill.glsl:36-38`). In our shader a huge `m` in PASS 1/2 (`length`, `floor`) can
   produce out-of-range splats (all skipped -> all cells holes), `offB` walking to the edge,
   and `v` fallback in resolve using huge `m` (`:285`), so `qA`/`qB` are far outside the frame.
2. When both `qA` and `qB` are out of frame (`!inA && !inB`, `:344-345, 384-386`), both
   `visA`/`visB` are false and `shA=shB=0`, so `wA = wNone = 1 - t`, and `o` blends `cA`/`cB`
   which are clamp-to-edge bilinear samples far outside the image: constant border colours
   (edge stretch). This is what a camera cut with large motion vectors does: scatter produces
   holes everywhere, hole fill follows the huge vectors to the frame edge, and the generated
   frame becomes border-colour blocks/streaks for one interval. A cut with zero vectors instead
   blends A and B in place (a 50/50 crossfade), which is benign.
3. Host reset detection is only `p[kReset]` (`renderPssr.cpp:493` -> `CaptureSlot.reset`),
   `MaxHitchMs()` = 150 ms (`mvfg.cpp:171-183, 2228-2238`), blank frames and first frame.
   Whether UFC6 sets the PSSR2 reset byte on its in-game camera cuts (replay angles, KO cameras,
   walk-in cuts) is not visible in the inspected log; the only reset observed was the first
   frame (`reset/encoding 0x00000001`, `log:621`; later requests `0x00000000` around `log:640`).
   ps5-fgng has a dedicated scene-cut/stale detector and outputs the nearer real frame unmoved
   at a cut (`%TEMP%/ps5-mvfg-ref/shaders/motion/scene.glsl:1-25`).

**Fix.**
(a) In PASS 7 (`mvfg_passes.comp:482-483`), one comparison catches NaN, Inf and huge vectors
(`NaN < x` is false):

```glsl
vec2 m = texelFetch(sampler2D(srcMotion, nearestClamp), q, 0).xy;
vec2 ms = m * vec2(params.vscale);
float lim = 2.0 * length(vec2(params.rsz));   // 2x render diagonal, in render pixels
if (!(dot(ms, ms) < lim * lim)) m = vec2(0.0);
imageStore(mvB, o, vec4(m, 0.0, 0.0));
```

(`p.vscale` is already populated for PASS 7 at `mvfg.cpp:2135-2138`; it is the title scale,
`-960/+540` in the observed log.) Zeroing the sky's "no vector" marker makes sky texels scatter
in place with depth 0 (band 1), which is the normal stationary-sky case; it also removes the
"all sky cells are holes and offB walks to the edge" failure.

(b) In resolve, after all heuristics and before `imageStore` (`mvfg_passes.comp:463`), replace
the edge-clamped blend when neither frame contains the sample with a same-place crossfade
(no extra fetches; `a0`/`b0` already exist at `:387`):

```glsl
if (!inA && !inB) o = a0 * (1.0 - params.t) + b0 * params.t;
```

This turns the worst cut frame (border-colour streaks) into a crossfade or, with (a) zeroing
vectors, into a static frame. A real cut fix is an explicit `F_SHOW_B`: add a one-shot log when
`b.reset`/`cut` triggers so cut handling of the title can be measured; if cuts do not set the
reset byte, a cheap detector can be added on the host by downsampling A/B (e.g., 32x18 grid)
and comparing luma before `GenerateOne`, or in-shader by treating `max |A0-B0|` over the
frame; either needs a flag/readback and should only be added if the measured cut rate justifies
it.

### 3.6 P1: Motion capture <-> colour frame pairing ("newest pending seq") needs verification

`CommitPresentation` chooses the ring slot with the highest `seq` among pending captures
(`mvfg.cpp:2196-2203`), then clears all other pending slots (`:2215-2219`). `CaptureMotion`
runs at PSSR2 upscale time (`renderPssr.cpp:497-542`); `CommitPresentation` runs at the VideoOut
main-bus `PrepareFrame` (`swapchain.cpp:1989-2026`). At a clean 1:1 cadence (as in `log:620-956`,
~100 PSSR2/commit per second, `gen 1:1`), newest pending is the same frame. But the match is
implicit:

- if the render thread runs one frame ahead of the VideoOut/flip thread, capture N+1 can become
  pending before commit N reads it; commit N then uses N+1's motion/depth with N's colour and
  clears N's capture -> motion vectors describe a different interval, a classic warping/ghosting
  cause on all moving edges;
- if a VideoOut frame has no new PSSR2 capture (menus, stalled render), `bslot < 0`
  (`mvfg.cpp:2204-2214`) correctly drops the frame, but if a commit is prepared and never
  presented, history is still rotated for the unshown frame.

This is **inferred**, not observed; the 02:58 log shows matching rate and `0 dropped`, and the
02:51 log had `0 resets` windows with `0 generated` during non-PSSR2 menu frames, which the
current logic explains. Required diagnostic before changing behavior: in `CommitPresentation`,
count pending slots and time between `captured_at` (`:2122`, currently stored but unused in
matching) and commit; log once per second (with `KYTY_MVFG_LOG=1`) `pending_at_commit` max and
the age of the matched slot relative to the frame interval. If `pending_at_commit` is ever > 1
or the matched slot is newer than the commit by a frame, switch to FIFO (oldest pending) or
propagate the PSSR2 request's frame id/reset and match explicitly. Cost: CPU only.

### 3.7 P2: Baked HUD/UI handling (what is possible without masks, and what is not)

- Kyty overlay/SystemOverlay are already composited on generated frames and are sharp (drawn
  in swapchain resolution over the generated image, `swapchain.cpp:1715-1787`,
  `mvfg.cpp:1838-1905`). That part needs no change.
- The game's HUD is part of the VideoOut picture (`repo/docs/MVFG-IMPL.md:224-227`); there is no
  UI mask or HUDless input. The shader's only UI protection is `text_here` (`du < 2.5` at the
  place and 3 of 4 neighbours 2 px away, `length(m) > 2.0`, not thin, `mvfg_passes.comp:439-454`)
  and the overlay rule (`du < 0.25*dw && du < 24 && dw > 48`, `:455-462`).
- For `length(m) <= 2.0` (slow pans, slow-motion replays, subtle breathing camera) the text rule
  is off; a static HUD is then warped by the background field with a sub-pixel/<=1 px shift at
  `t = 0.5` (`qB = c - 0.5 m`, `qA = c + 0.5 m`), which softens/ghosts HUD edges by up to 1 px.
  The screenshot comparison in section 2.3 (HUD text MAD 5.01 vs mat 0.94) is consistent with
  this but does not isolate it.
- Do **not** port ps5-fgng's alpha-mark rules (`UI_A=215`, `tch`, `off_level`, `UI_A` in
  `%TEMP%/ps5-mvfg-ref/shaders/motion/resolve.comp:192-290,500-560`): they require the game's
  own RGBA UI layer (`ng_ui.glsl:1-18`, `core/ui.c`); our container alpha is the source
  picture's alpha (`b0.a`, `mvfg_passes.comp:463`), not a UI mark, and the SDR title picture is
  opaque. Its minimap/compass/HUD boxes and `guard.comp`/`hold.glsl` car/travel rules are
  GTA6-specific (`guard.comp:1-40`, `hold.glsl:1-14`, `ng_hud.glsl`) and would misfire in UFC6.
- Possible title-generic improvement (P2, only with A/B): lower the text-rule motion gate from
  `2.0` to e.g. `0.75` output pixels, or add a local-contrast term so flat textured areas are
  not held (ps5-fgng warns that naive still-mean rules lose detail on slow dark scenes,
  `resolve.comp:396-403`). Keep the 3-of-4-neighbour consistency check; test slow pans, dark
  arena/crowd, skin/sweat grain and tutorial text. Do not add UFC6-specific HUD rectangles
  unless a per-element "element is up" check is also implemented (ps5-fgng's `hud_fix` boxes
  require that; otherwise hidden HUD areas would freeze).

### 3.8 P2: Generated presentation uses a different scaler/FXAA path from the real frame

The real frame path downsamples through a mip chain and draws with `PresentFilter` plus optional
FXAA when the window size differs from the frame (`swapchain.cpp:1521-1576,1601-1604`; same-size
unfiltered blit `:1605-1645`). The generated path always uses one `vkCmdBlitImage` with
`vk::Filter::eLinear` from the container to `target.target_rect` (`mvfg.cpp:1826-1837`). At the
observed 1920x1080 -> 1920x1080, 1:1 this is identical (no blur difference). At a non-native
window size (e.g., 1080p frame in a 1440p window, or 4K frame downscaled to a 1080p window)
real frames get mip prefiltering (and FXAA if enabled) while generated frames get a single-tap
linear blit: generated frames can alias/shimmer where real frames are clean, and with FXAA
enabled real frames are antialiased while generated frames are not. Fix (optional): record the
generated present through the same `PresentFilter` (or at least a shader with the same
filter/FXAA flags) when `PresentNeedsFilter(blit_extent,target)` is true; the container format
is already the swapchain format for SDR/HDR10 and can be sampled. If kept as a blit, add a
validation case and document the limitation. Also note the blit requires linear-filter and
blit format features on the container format; A2B10G10R10 / RGBA16F fallback
(`SelectContainerFormat`, `mvfg.cpp:1223-1253`) should be feature-checked (the existing
`repo/docs/MVFG-FORMATS.md` already recommends a display pass instead of blit).

### 3.9 P2: Missing `render/vector` scale ratio and per-slot depth metadata

LumeGX scales vectors by `scale * (render/vectors)` (`%TEMP%/lumegx-ref/crates/larp-gpu/src/mvfg.rs:339-351,466`).
Our `MakePush` uses `b.motion_scale` directly (`mvfg.cpp:922-925`); with the observed
`rsz == vsz` this is identical, and the one-shot 02:51 `motion capture 480x272 render, 480x272
vectors` line also had equal sizes. Still, `motion_coord` handles a differing vector size
(`mvfg_passes.comp:98-102`), so the host should multiply by `rsz/vsz` for consistency; and
`CommitPresentation` sets `F_DEPTH_INVERTED` from B's `reverse_depth` only (`:2242-2245`) while
A's slot stores its own `reverse_depth`, `nearp`, `farp` (`mvfg.cpp:2116-2118`) that are never
used; `MakePush` passes only B's planes (`:929-930`). If the title ever switches depth
convention/planes, A's depth comparisons (`rzA`/`meters`) use B's metadata. Add a check/log on
A/B metadata mismatch (reset history if changed). Cost 0.

### 3.10 P2: HDR10 / 10-bit path thresholds and fallback container

Only SDR was observed. `SelectContainerFormat` picks the swapchain 10-bit format when it is
storage-capable else RGBA16F (`mvfg.cpp:1232-1239`); `linear_hdr` remains false, so PASS 6
runs the display path on PQ code values quantised into 0..255 units (`enc`/`out_of`,
`mvfg_passes.comp:240-262`). ps5-fgng's 10-bit variant keeps PQ codes as hardware-decoded
0..255 values but scales several thresholds for PQ contrast (`%TEMP%/ps5-mvfg-ref/shaders/
motion/resolve.comp:26-31,129-133`, `fill.glsl:129-133`, `hold.glsl` "The numbers with 10-bit
buffers"), e.g., `du < 6` instead of `10`, `UI_A`-style 10-bit handling off. Our SDR-tuned
values (`du<2.5`, `10`, `48`, `24`) will behave differently in PQ code space (a 24-code
difference is a much larger contrast in shadows/less in highlights than in sRGB), so HDR10
quality is unvalidated. Treat as a separate test item, not a default change.

### 3.11 P2/P3: Optional stronger hole handling and A-edge test; diagnostics

- **ps5-fgng hole pass** (`%TEMP%/ps5-mvfg-ref/shaders/motion/holes.comp:1-56`): after the
  pyramid, a hole whose motion A does not show with (`a_shows` depth test) searches 16 cells at
  12/24/48/96 render cells for the farthest valid cell that A shows. In our resolve the hole
  fill already does 5 iterations of A's own motion with depth/motion checks (`:317-336`), and
  the offB loop (`:289-313`) handles frame-exit. A separate render-resolution pass would be
  cheap (early-outs on non-holes; 16 field loads only for failing holes) and helps silhouette
  disocclusion in fast pans; add only if A/B shows see-through/ghost blocks beside fighters.
- **A-neighbour depth test**: ps5-fgng rejects A when the maximum depth (rz) of its 4
  neighbours exceeds `zP*0.90 - 0.05` (i.e., any neighbour is closer in metres than about 90% +
  0.05 m of zP) (`resolve.comp:154-160`), whereas our `near_edge` uses
  `meters < zP*0.8 - 0.1` and only drops A when `eA && !eB` (`:265-272, 369-375`). The ps5 version
  is stricter (10% vs 20%) and applies whenever A is visible; it can reduce outline halos on
  hair/limbs but risks cutting valid A samples where both frames have a mixed edge texel.
  Keep as a P3 flag (`noaedge`) for A/B.
- **Barriers/perf**: `GenerateOne` issues a full `eAllCommands/eMemoryWrite -> eAllCommands
  /eMemoryRead|eMemoryWrite` barrier after every pass (`mvfg.cpp:841-851, 1521-1545`), 16+
  barriers per generated frame. On this GPU the 02:58 log shows 100 real + 100 generated fps
  with no dropped frames, so this is not currently limiting; if future rules add passes or
  3x/4x is used, narrow barriers to compute shader read/write (`eComputeShader` +
  `eShaderStorageRead/Write`, `eShaderSampledRead`) to reduce serialization. Purely perf.

## 4. Prioritized implementation roadmap

| Order | Change | Files | Effort | Why first |
|---:|---|---|---|---|
| 1 | 64-bit key (band 16b, invspeed 8b 1 px, id 32b) or Larp-Navi 2x u32 + TIE pass | `mvfg_passes.comp` lines 157-200, 286; `mvfg.cpp:1173-1189`; `CMakeLists.txt:420` only if new pass | S | Largest and most certain quality bug; depth ordering is currently disabled; fixes 4K |
| 2 | B vector consistency rejection (`visB`), flag `nobvis` | `mvfg_passes.comp:366-368`, flags; `mvfg.cpp:132-138` | S | Removes wrong-layer B samples (ghost/double edges) at one fetch |
| 3 | `passing` guard on shade/text/overlay rules, flag `nopass` | `mvfg_passes.comp:286+`, `393-462`; flags | S | Stops thin foreground (cage, posts, limbs) being erased in pans |
| 4 | `sharp()` resampling + optional nearest-time single sample (`nosharp`, `near1`) | `mvfg_passes.comp:246-248, 341-342, 381-386` | S | Crisper generated frames, less double-image; A/B gate for aliasing/judder |
| 5 | PASS 7 vector sanitise + no-frame crossfade fallback + cut logging/pairing diagnostic | `mvfg_passes.comp:463, 482-483`; `mvfg.cpp:2196-2223`; `renderPssr.cpp:493` | S | Removes one-frame edge-clamp garbage on cuts/huge vectors; pairing risk |
| 6 | HUD small-motion text rule / optional HUD-box; 10-bit threshold pass | `mvfg_passes.comp:439-454` | M | Only with measured HUD smear; title-specific |
| 7 | Presentation scaler/FXAA parity; optional hole pass; A-neighbour test; narrowed barriers | `mvfg.cpp:1826-1837`; `swapchain.cpp:1521-1604`; `mvfg_passes.comp` | M | Conditional on non-native window/FXAA/fast-pan evidence |

Top five for the immediate next change, in order: **1 key**, **2 visB**, **3 passing**,
**4 sharp/near1**, **5 sanitise + no-frame fallback (+ pairing diagnostic)**. Items 1-3 are
straightforward port/constant restorations of the reference algorithm; item 4 is a tuned
visual choice that must be A/B'd; item 5 is safety against cuts and verification of frame
pairing.

## 5. Proposed constants and rule-toggle wiring

Existing `KYTY_MVFG_OFF` parses comma-separated names into shader flag bits
(`mvfg.cpp:113-151`), currently up to bit 8 and bit 31. Add new bits in the free range
(9..12) and mirror them in `mvfg_passes.comp`:

```text
F_NOBVIS  = 1u << 9   "nobvis"   // disable B own-vector consistency rejection
F_NOPASS  = 1u << 10  "nopass"   // disable passing (thin near object) guard
F_NOSHARP = 1u << 11  "nosharp"  // use plain bilinear for A/B warp samples
F_NEAR1   = 1u << 12  "near1"    // single nearer-time sample when both visible
```

Use `KYTY_MVFG_OFF` to compare baseline behaviour against each rule without rebuilding:
baseline on the new build = `KYTY_MVFG_OFF=` (empty) with key64; per-rule off =
`KYTY_MVFG_OFF=nobvis` / `nopass` / `nosharp` / `near1`; all old = `nogap,noedge,...` as
before. Add the same names to `Rules` logging (`mvfg.cpp:144-147`). For the key A/B, a host
env `KYTY_MVFG_KEY=legacy|64|tie` (temporary) or two builds is enough because the key layout
is a buffer/shader layout change, not a push flag.

Tuning constants worth keeping in one place for experiments (with the reference values):

- Depth band: `1/log2(1.2) = 3.8018`, offset `+40.0`, upper clamp `159` (Larp-Navi) or none
  (`152` max for near=0.1/far=1000; clamp 4095 in 64-bit layout).
- Speed: `255 - min(|m|, 255)` in render pixels (64-bit layout); legacy `31 - (|m| >> 3)`.
- B motion check: gate `|m|^2 > 16` (shown px), reject if `|mB - m| > 0.25|m| + 6`.
- A motion check (optional): `|mA - m| > 0.35|m| + 8`, gate `|m|^2 > 16`.
- Passing: field depth `> 1.25 *` both real frames' depth at the place (rz convention).
- Fringe near-edge: keep LumeGX `meters(n) < zP*0.8 - 0.1`; A-neighbour pS5 test optional
  `max(neighbour rz) < zP*0.90 - 0.05` in metres.
- Text/same-place: `du < 2.5`, neighbour diff `< 2.5`, 3 of 4 at 2 px, gate `|m| > 2.0`;
  overlay `du < 0.25*dw && du < 24 && dw > 48`; do not lower without A/B (section 3.7).
- Sharp: `smoothstep` on `fract(q - 0.5)`; clamp sharpened coordinate to `[0, osz-1]`.

## 6. A/B validation plan (screenshots, flicker metrics, fps gate)

### 6.1 Test configurations

Build the new shader/host once with all rule flags and `KYTY_MVFG_KEY` selector, then run on
the same machine/scene:

1. baseline current build (or new build with `KYTY_MVFG_KEY=legacy`),
2. `key64` (or `tie` if 64-bit is rejected),
3. `key64` + `nobvis` off (B check on),
4. `key64` + B check + `nopass` off (passing guard on),
5. each of 4 plus `nosharp` (sharp on) and `near1`,
6. default pacer on for final fps gate; `KYTY_MVFG_PACE=0` only for deterministic frame capture.

Keep `KYTY_FRAME_GENERATOR=mvfg`, SDR, 1920x1080, mode 2x first; then one 4K/mode-3x spot test
for key/format sanity and one non-native window test for 3.8. Enable `KYTY_MVFG_LOG=1`.

### 6.2 Scenes (UFC6)

- **Entrance walk / face-off** (as in the `%TEMP%/mvfg6_*.png` screenshots): slow camera pan,
  full game HUD/tutorial text overlay, crowd, cage fence, fighters walking; deterministic
  timing can be approximated by multiple runs from the same saved start.
- **Fight stand-up**: fast punches/kicks/head movement, camera pans, sweat/skin speculars,
  hair/beard, tattoos, mat logos, ground shadows, referee and crowd background, cage
  chain-link crossing crowd/sky over bright arena lights.
- **Grapple / close-up**: large skin areas, hair, limbs against torso and crowd, thin rope/
  wrist tape over skin.
- **KO/replay/cutscenes**: camera cuts between angles (replay, walk-in cut, KO camera), menus
  and loading/blank frames (reset path), pause/alt-tab.
- **Dark arena/crowd** and **slow pan** for the still-rule detail-loss regression.

### 6.3 Capturing generated frames specifically

The existing `KYTY_DEBUG_AB_SHOTS` captures the presented real swapchain image (`swapchain.cpp:
2131-2159`), not the generated output containers. For quality metrics, prefer one of:

1. Add a temporary debug dump of the generated output container: after `GenerateOne` or in
   `PresentGenerated` before `RecordGeneratedPresent`, copy `g.out[slot]` to a readback buffer
   for every Nth generated frame and write PNG using the existing `WriteRgbPng`
   (`swapchain.cpp:573-...`); this gives exact A/G/B triplets with token/t index and avoids
   display timing. This is the recommended QA hook; remember to keep it off by default.
2. Or force a known `t` (debug env `KYTY_MVFG_T=0|0.5|1`) and hold/step the scene so the
   generated output can be compared to the source real frame: `t=1` generated should reproduce
   B (where B is visible), `t=0` should reproduce A; error maps at `t=0/1` isolate holes, wrong
   key winners, fringe/vis rules and blur without needing motion ground truth. Do not ship
   forced `t`.
3. Or external PresentMon + screen capture (record at >=60 fps, identify generated frames by
   the `G`/`R` alternation or by a temporary corner marker). Lower fidelity but needs no
   source hook.

### 6.4 Metrics (computed on captured triplets / frame sequences)

Define `A`, `G`, `B` for one title frame (`A` = previous real, `G` = generated at `t`, `B` =
current real), 8-bit sRGB luma `Y = 0.299R + 0.587G + 0.114B`, and region masks chosen once
(static HUD box, fighter edges, cage/fence, crowd/background, motion region `|B-A| > 8`).

1. **HUD / static overlay stability**: `MAD_HUD = mean |Y(G) - Y(B)|` and `mean |Y(G) - Y(A)|`
   over the static HUD text mask. Target: near the noise floor of `MAD(Y(A),Y(B))` on that mask
   (for static HUD, real frames differ only by exposure/fade); baseline vs on. Also compute
   signed subpixel shift of G's HUD edge map vs A/B (phase correlation) to detect warp offset.
   Inspect the `%TEMP%/mvfg6_110 vs 130` HUD MAD 5.01 observation as a starting point only
   after knowing which captured frame is generated.
2. **Blur / sharpness**: ratio of mean gradient magnitude at the top 10% gradient pixels and
   variance of a 3x3 Laplacian of G vs B (and A) in moving textured regions (`|m|` known from
   debug or approximate by `|B-A|`). `sharp()` should raise G's high-frequency energy toward
   B; `near1` should also raise it and reduce two-image softening. Watch for overshoot above B
   (aliasing/grain).
3. **Ghost / double-edge score**: with forced `t=1` (and `t=0`), PSNR/SSIM of G vs B (vs A)
   overall and per region. With `t=0.5` and no ground truth, use temporal prediction error
   `E = mean |Y(G) - (Y(A)+Y(B))/2|` over moving pixels as a flicker proxy, plus a
   "double-edge" count: pixels where G has a local gradient peak not aligned with either A's
   or B's edge map at the sampled positions. For a clean 2x result both `E` and false edges
   should be low; note `near1` increases `E` by design, so compare `sharp()` with and without
   `near1` on false edges/blur, not `E` alone.
4. **Edge tear / wrong-layer score**: fraction of moving pixels where `G` equals neither
   warped sample in any channel within tolerance and the depth band test indicates a nearer
   object was expected; more practically, count pixels where `|G - B|` is large while
   `|A - B|` at the corresponding place is small (foreground erased) or `|G - A|` small while
   `|B - A|` large. The key fix should reduce these strongly at punch/kick frames.
5. **Cut/stroke detector**: fraction of G pixels within 1 LSB of the frame border ring colour
   while the pixel is > 2% of the frame from the border, and fraction of G pixels where both
   warped frames are off-screen. Expected: nonzero on cut frames before fix, near zero after
   the no-frame fallback/vector sanitise.
6. **Flicker/temporal stability**: over a sequence, mean absolute luma second difference
   `mean |Y(G_n) - (Y(B_{n-1}) + Y(B_n))/2|` and real->generated vs generated->real edge
   flicker; compare configurations; inspect HUD text and cage edges visually at 100% zoom.
7. **Dropped/reset/pairing counters** from `MVFG:` log: `dropped`, `resets`, `shown` rates,
   `gaps ms: gen->real / real->gen`, plus the new `pending_at_commit` diagnostic. Reject any
   config that increases drops/resets or creates pacer holes.

Suggested acceptance thresholds (to confirm on captures): HUD MAD within +1.0/255 of baseline
or better; gradient/Lap variance of G at least 0.90x of baseline and closer to B; foreground
erasure/false-edge pixel share reduced by >=30% on the punch scene; cut-frame border-colour
share reduced to near zero; no visible double gloving/fence break in 100% crops.

### 6.5 FPS gate (must not lose quality or FPS)

- From `KYTY_MVFG_LOG=1` per-second line (`mvfg.cpp:1334+`, observed format at `log:688-956`):
  1. `shown fps` and `real fps` with all changes on vs baseline on the same scene/duration;
     gate: real fps and total presented fps within 2% of baseline (or within run-to-run p95
     shown gap), `dropped` unchanged (0 in current logs), `resets` unchanged.
  2. `gaps ms` distribution (shown mean/dev/min-max, `<12ms`, `>25ms`) unchanged or better;
     no new pacer wait.
- GPU timing: use PresentMon or GPU timer queries if enabled; at 1080p 2x the current 200 fps
  total leaves headroom, but 64-bit atomics on RDNA1 and the extra `passing`/`visB` loads must
  be shown not to move frame time beyond noise. Estimate: key64 = same 4 atomics/texel +
  4 extra bytes; visB = one RG16F fetch for moving pixels; passing = two R32F loads;
  sharp = ~10 ALU; fallback = 0 new fetches. If key64 atomics measurably cost on RDNA1, the
  two-word 32-bit key + tie pass (additional tiny dispatch, no 64-bit atomics) is the fallback;
  measure both.
- Memory gate: log keys buffer size and total VRAM (`vram:` lines in log show heap usage);
  +8 MB at 1080p for key64 is negligible; 4K +33 MB should be checked against the 6 GB/8 GB
  budget noted in the logs.
- At 3x/4x (mode 3/4), re-check fps and drops because generation repeats clear/scatter/
  pyramid/resolve per output (`mvfg.cpp:2319-2322`); the P0 fixes apply to all outputs.

### 6.6 Validation order

1. Key64 only on the punch/kick scene and 4K spot: expect the largest reduction in
   foreground-erasure/false-edge pixels; verify no collision/validation issues in the log.
2. Add `nobvis`: check hair/skin/limb edges and crowd; watch for lost B samples where motion
   is fast but smooth (the 0.25|m|+6 slack should prevent most).
3. Add `nopass`: check cage fence/posts against crowd and fighters against arena lights in
   fast pans; ensure no regression on ground shadow/mat logos.
4. Add `nosharp`, then `near1`: compare graft sharpness, aliasing on chain-link/tattoos,
   flicker on pan, HUD text; keep each only if both visual crops and metrics improve.
5. Add sanitise/no-frame fallback: run KO/replay cuts; verify cut frames become crossfade/B
   instead of border streaks; verify sky/crowd no longer leaks border colour.
6. Check pairing diagnostic before/after; if `pending_at_commit > 1`, implement FIFO/frame-id
   matching and re-run the ghost metrics.

## 7. Regression warnings specific to UFC6

1. **HUD is baked into the VideoOut picture.** There is no UI mask/HUDless texture in this
   integration (`repo/docs/MVFG-IMPL.md:224-227`; `renderPssr.cpp` only captures colour via
   final VideoOut main bus). Do not copy ps5-fgng's alpha-mark (`UI_A`), `compass`, `minimap`,
   `car_texel`/`hold` or `guard` rules: they assume GTA6's separate RGBA UI layer and scene
   layout; applied here they would misclassify skin/sky/HUD and worsen the picture. Only the
   generic `text_here`/overlay/`passing`/visibility rules are portable. Kyty's own
   overlay/menu/SystemOverlay composition must stay as is (`swapchain.cpp:1502-1505,
   1715-1787`; `mvfg.cpp:1838-1905`).
2. **TAAU/PSSR2 interplay.** Generated frames are made from the post-TAAU final picture
   (PASS 8) and PSSR2 motion/depth (slot 2/3); do not add extra TAA jitter or re-run PSSR2.
   The only title cut signal currently wired is the PSSR2 reset flag/payload
   (`renderPssr.cpp:493`); verify whether UFC6 sets it on camera cuts (replay/KO angles,
   broadcast cuts) and how often the 150 ms hitch reset fires. `sharp()` amplifies existing
   TAAU grain and sweat speculars; `near1` can change temporal consistency (A/G/B cadence)
   even when single frames look sharper.
3. **Hair/skin.** Hair strands, eyebrows, stubble and sweaty skin edges are the hardest case
   for all three new rules: `visB`/A-motion rejection can throw a valid sample on hair edge
   cells where the field motion comes from the dilated nearest depth; `sharp()` can turn
   skin grain into shimmer; `passing` must not disable the shading hold on mat/ground shadows
   under fighters. Test close-ups in the grapple and face-off scenes at 100% crops, not only
   full-frame.
4. **Thin bright cage/chain-link and posts** are the intended beneficiaries of `passing`;
   watch for the opposite failure (warped thin object left doubled) if `passing` disables the
   still rule where the thin object is actually in both A and B. A/B `nopass` on the entrance
   walk and a fast camera turn.
5. **Fast motion vs 15 m gate.** The old `thin` gate (`z0 > 15 m`) excluded foreground cage
   and limbs; the new `passing` uses only relative depth. Check bright arena-light/sky
   background cases and overexposed reflections where depth is unreliable.
6. **Slow motion/replays.** `text_here` is off at `|m| <= 2 px`; slow-motion replays and slow
   pans are where baked HUD text can soften/smear up to 1 px. Do not lower the motion gate or
   add HUD boxes without the A/B in 6; the ps5-fgng warning about still-mean rules losing
   detail on slow dark scenes applies to any heuristic that freezes pixels based on `du`.
7. **480x272 render mode** was observed in the 02:51 log (`sc = 4` at 1080p output). At that
   size the old speed buckets are 32 output px, the id is still within 22 bits
   (480x272 = 130,560), and `motion_scale` is correspondingly smaller; key64 restores depth
   ordering there too. Motion ring recreation on size changes resets history (one `F_SHOW_B`
   frame); verify no validation errors and that the 480x272->1080p transition does not leave
   stale keys/history (`EnsureMotionResourcesLocked`, `mvfg.cpp:1132-1201`).
8. **HDR10 / RGBA16F path untested.** If HDR is enabled, the 10-bit thresholds and the
   RGBA16F fallback blit need separate validation; do not claim HDR quality from SDR results.
9. **License/attribution.** Keep the independent reimplementation and `NOTICE-MVFG.md`
   attribution when porting ideas/rules from GPL-3.0-or-later references; do not paste
   reference code verbatim.

## 8. Open questions / not verified

- Which frames the `%TEMP%/mvfg{4,5,6}` screenshots captured (real vs generated); the HUD
  MAD 5.01 observation is therefore not attributed to a specific code path.
- Whether VideoOut/prepare and PSSR2 capture can ever be out of phase in UFC6; needs the
  `pending_at_commit` diagnostic (3.6).
- Whether UFC6 sets PSSR2 reset on camera cuts; only the first-frame reset (`0x00000001`,
  `log:621`) was observed.
- Actual GPU cost of 64-bit buffer atomics and the added resolve loads on the RDNA1 target;
  no GPU run was done here. The 02:51/02:58 logs show ~200 presented fps at 1080p with no
  drops, so the budget exists, but measure.
- HDR10 quality, 4K render quality, non-native window scaling/FXAA parity, and 3x/4x motion
  quality were not exercised in the available logs.

## 9. Implemented fixes (2026-12-24 change set)

Status: implemented the top five roadmap items (3.1 key, 3.2 visB/noamv, 3.3 passing, 3.4
sharp/near1, 3.5 sanitise + no-frame fallback + pairing diagnostic) in
`SRC/src/graphics/host_gpu/shaders/mvfg_passes.comp`,
`SRC/src/graphics/host_gpu/renderer/mvfg.cpp` and `mvfg.h`. This section is the only edit to
`repo/docs/MVFG-QUALITY.md`. No pacing/overlay/swapchain or other renderer file was touched,
`CMakeLists.txt` and `vulkanWindow.cpp` were unchanged, no commit/push was made and the game was
not launched. Build verification: `source/build.ps1 -Source SRC -Build C:/tmp/ulp_mvfg_build
-Target kyty_emulator` completed with EXIT=0, 0 errors and only the two pre-existing warnings in
untouched files (`imageView.h:51` `-Winvalid-noreturn`, `swapchain.cpp:903` `-Wreturn-type`);
`mvfg.cpp` compiled with no warnings. All 9 shader passes (PASS 0..8) compile with glslang
16.7.0 `-V --target-env vulkan1.3 -Os`.

The fixes are independent `KYTY_MVFG_OFF` tokens (rules are ON by default; listing a token turns
that rule off, preserving the existing tokens). Existing `nogap,noedge,noshade,nocore,noboth,
mvflip,nofringe` are unchanged. New flag bits (mirrored in shader `#define`s and `mvfg.cpp`
constants): `F_NOBVIS = 1u<<9` (512, `nobvis`), `F_NOPASS = 1u<<10` (1024, `nopass`),
`F_NOSHARP = 1u<<11` (2048, `nosharp`), `F_NEAR1 = 1u<<12` (4096, `near1`), and
`F_NOAMV = 1u<<13` (8192, `noamv`, the free bit after the proposed 9..12 range). `RuleFlags()`
logs the names/flags as before.

### 9.1 P0 64-bit scatter key (replaces the saturated 32-bit key)

- Shader requires `GL_ARB_gpu_shader_int64` and `GL_EXT_shader_atomic_int64` (the first enables
  the `uint64_t` type in glslang; both are required). Binding 7 is
  `buffer KeysBuf { uint64_t data[]; } keys;`.
- Key layout (`PASS 2`, `splat(uint64_t)` with `atomicMax`): `band` in bits 48..63,
  `invspeed` in bits 40..47, `tie = id + 1` in bits 0..31.
  - `band = 1` for `v.z <= 0` (sky); otherwise
    `band = uint(clamp(floor((log2(v.z) + 40.0) * 3.8018), 0.0, 159.0)) + 2u`
    (`1/log2(1.2)`, 20 % depth steps, bands 2..161; no longer saturates at 31).
  - `invspeed = 255 - uint(min(length(m), 255))` in render pixels (1 px resolution instead of
    8 px, capped at 255; NaN/huge uses 255 = slowest, safe).
  - `tie = uint64_t(uint(o.y) * params.rsz.x + uint(o.x)) + 1ul` (nonzero, unique up to 4G
    texels; no 4K/8K spill into speed). Equal `(band, invspeed)` still resolve to the largest
    id (bottom-right) under `atomicMax`, as before, but now only as the last tie-break after the
    restored depth band and 1 px speed.
- `PASS 0` writes `0ul`; `PASS 3` writes the field only when `keys.data[i] == key`; `PASS 6`
  hole test is `keys.data[...] == 0ul`.
- Host: keys buffer and descriptor range are `rx * ry * sizeof(uint64_t)` (8 B/texel; total
  16.6 MiB at 1920x1080, 29.5 MiB at 1440p, 66.4 MiB at 4K). Usage/layout unchanged; startup
  logs `MVFG: scatter keys 64-bit (band16 | invspeed8 | id32, 8 B/texel, ... MiB at WxH;
  shaderBufferInt64Atomics is a required device feature)`.
- Device support verified in source, unchanged: `vulkanWindow.cpp:77` sets
  `features.shaderBufferInt64Atomics = VK_TRUE` and `:306-307` checks the required feature;
  shaders already build with `--target-env vulkan1.3`. The 2x u32 + TIE-pass fallback was not
  needed. There is no runtime `KYTY_MVFG_KEY=legacy|64` selector because the binding type and
  stride changed; use the pre-change build/binary as the legacy-key baseline.

### 9.2 P0 B vector-consistency rejection and optional A hard rejection

- After `bool visB = visB0;`: if `visB && (flags & F_NOBVIS)==0 && dot(m,m) > 16.0`, compute
  `mBq = mB(ivec2(qB / sc)) * sc` (output pixels) and reject B when
  `!(length(mBq - m) <= 0.25 * length(m) + 6.0)` (the inverted comparison also rejects NaN).
  Disable with `KYTY_MVFG_OFF=nobvis`.
- Inside the `visA` block after `mA_land = mA(ra)` (and the depth test): if
  `visA && (flags & F_NOAMV)==0 && dot(m,m) > 16.0`, reject A when
  `!(length(mA_land * scA - m) <= 0.35 * length(m) + 8.0)`. `scA = osz/rszA` is used so A's
  render-pixel vector converts to output pixels (identical to `sc` when `rszA == rsz`). The
  existing `softA` soft weighting remains for the fringe/edge fade. Disable with
  `KYTY_MVFG_OFF=noamv`.
- Cost: one RG16F fetch for moving pixels (B check) and one for A when visible; CPU unchanged.

### 9.3 P1 `passing` thin-foreground guard (`nopass`)

- Computed once after `hole`, only when `(flags & F_NOPASS)==0 && !hole`:
  `zAp = rzA(clamp(ivec2((vec2(p)+0.5)/scA), 0, rszA-1))`, `zBp = rzB(r)`,
  `passing = v.z > 1.25 * zBp && v.z > 1.25 * zAp` (rz convention: nearer = larger). This is
  the depth-relative test, with no 15 m gate, so cage wire/posts and foreground limbs over the
  crowd are covered.
- Gates: the entire shading hold (`F_NOSHADE` block, including branches 1/2; branch 3 requires
  `hole` so `passing` is already false), `text_here` (`&& !passing`), and the final
  overlay rule (`&& !passing`). No separate `passEdge` flag was added: our single overlay rule
  is the leaf that `passEdge` protects in ps5-fgng, and `passing` guards it. `thin` (15 m) is
  kept for its existing text/overlay gate. Disable with `KYTY_MVFG_OFF=nopass`.
- Cost: two R32F loads plus compare per non-hole output pixel.

### 9.4 P1 sharp coordinate sampling and nearer-time single sample

- `sharp_coord(q)`: `f = smoothstep`-style `fract(q-0.5)`, `f = f*f*(3-2*f)`,
  `floor(q-0.5)+0.5+f`; `bilinear_sharp()` clamps the result to `[0, osz]` and samples with the
  existing linear clamp sampler. The clamp upper bound is `osz` (not `osz-1` from the proposal):
  in this shader `q` is in pixel-centre units (texel centres at `p+0.5`, `bilinear` uses
  `q/osz`), so `osz-1` would shift the right/bottom edge inward by half a pixel; `[0, osz]`
  preserves the old bilinear result at valid centres and only pins out-of-frame coordinates.
  Used for `cA`/`cB`. `KYTY_MVFG_OFF=nosharp` restores plain `bilinear`.
- `near1` weights:
  `shA = visA && !((flags & F_NEAR1)!=0 && visB && t >= 0.5) ? (1-t)*softA*max(fA,0.02) : 0`,
  `shB = visB && !((flags & F_NEAR1)!=0 && visA && t < 0.5) ? t*max(fB,0.02) : 0`.
  At 2x `t=0.5` and both visible, only B is used; at 3x/4x the nearer polyphase sample wins; a
  hidden sample falls back to the visible one and `wNone` (`!inA && !inB`/one-side) is unchanged.
  `KYTY_MVFG_OFF=near1` restores the 50/50 blend. `sharp` and `near1` are independent.

### 9.5 P1 PASS 7 sanitisation, off-frame fallback, pairing diagnostic

- `PASS 7` motion capture (level 2): `ms = m * params.vscale` (render pixels),
  `lim = 2.0 * length(vec2(params.rsz))` (2x render diagonal), and if
  `!(dot(ms, ms) < lim * lim)` (`NaN`, `Inf`, or huge vectors such as the title's `-10000`
  sky marker) store `m = vec2(0.0)` instead of the raw vector. `params.vscale` is already set
  for PASS 7 in `CaptureMotion` (host forces 1 when the title scale is zero).
- Resolve: after all heuristics and before `imageStore`, if `!inA && !inB` then
  `o = a0 * (1 - t) + b0 * t` (same-place crossfade using the already-fetched real samples,
  no extra fetches) instead of blending clamp-to-edge border colours.
- Pairing diagnostic (CPU only, no behavior change): `CommitPresentation` counts pending
  motion slots before clearing, computes matched-slot age (`now - b.captured_at`) and commit
  interval, accumulates max/count in `Context`, and the existing `KYTY_MVFG_LOG=1` per-second
  line now ends with
  `| pair: pending <=%u (>1 %llu), matched age %.2f ms (max %.2f), interval %.2f ms`
  (fields reset each window). If `pending <=` is ever >1 or `>1` count grows, the render
  thread is ahead of colour commit; then switch matching to FIFO/frame-id as in 3.6.

### 9.6 Concrete A/B validation for this build

1. Baseline: previous build/binary (old 32-bit key + old resolve) vs new build with default
   flags. A new-build approximation that isolates key64 + PASS 7 sanitise + off-frame fallback
   is `KYTY_MVFG_OFF=nobvis,noamv,nopass,nosharp,near1` (all old tokens still work).
2. Per-rule off, in order: `KYTY_MVFG_OFF=nobvis` (B rejection off), `noamv` (A hard rejection
   off), `nopass` (passing off), `nosharp` (sharp off), `near1` (single-sample off); combine
   with commas, e.g. `KYTY_MVFG_OFF=nopass,near1`. Keep `KYTY_FRAME_GENERATOR=mvfg`, SDR
   1920x1080, mode 2x, `KYTY_MVFG_LOG=1`; use the scenes/orders in 6.2/6.6, the metrics in
   6.4 and the fps/memory gate in 6.5.
3. Checks specific to this change: new startup `MVFG: scatter keys 64-bit ...` line appears;
   no Vulkan validation/feature error for 64-bit buffer atomics; keys memory in `vram:` is
   +8 B/texel; the new `pair:` fields stay at `pending <= 1` and `>1 0` on a healthy run;
   `sharp()` vs `nosharp` and `near1` vs `near1` off must be compared on sharpness/false-edge
   metrics (near1 raises temporal prediction error by design); 4K spot test has no key/id
   overflow; KO/replay cuts no longer show border-colour streaks.

Left alone (out of scope for this change): the runtime legacy-key selector, items 6-7 of the
roadmap (HUD box/text-gate changes, 10-bit thresholds, scaler/FXAA parity, long-range hole
pass, A-neighbour `noaedge`, narrowed barriers), all pacing/overlay/swapchain files, and GPU
visual validation (no game launch).
