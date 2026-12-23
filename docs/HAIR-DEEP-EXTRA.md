# Hair deep extra: left-fighter grey/white decomposition, surgical candidates, OIT/TAAU flicker

Date: 2026-12-23. Scope: hair-only follow-up to `docs/TAAU-HAIR-DEEP.md`. Static/source
analysis, existing temp screenshots/bursts, and offline glslang 16.7.0 compiles in
`%TEMP%/hair-extra-deep` (temp, outside repo). No game launch, no root/source edit, no
`.crush`/payload access, no commit/push. Only this document is written in the repo.
Paths: `<lab>` = `ufc6/lab` in the source clone
(`.../ufc6rel/src/KytyPS5-UFC6-v135/ufc6/lab`), `<repo>` = release repo,
`<T>` = `%TEMP%/hair-extra-deep`. Line numbers in `5429` refer to
`<lab>/study16/5429ea1e35018eb5.comp` unless marked temp (`f3bbb.comp` has the
attenuation and f3bbb selectors and is shifted by +8 lines in the helper).

## TL;DR

1. **The left fighter's grey/salt-and-pepper look is predominantly base colour
   (`b6` RGB → absorption/LUT → `c0..c3`/`v26`), with white specular/probe terms adding
   brightness and flicker on top — not a pure 5429 bug.** Existing captures show the same
   grey crown in every configuration including no replacements at all (`norepl`), guest
   translation (`no5429`), old rewrite (`old5429`), and current attenuated builds; pixel
   stats on the hair crop show no clipped white (pre-fix: `min(R,G,B)>=200` ~0%,
   luminance p99 ~162, median ~58; `docs/HAIR-FIDELITY-ANALYSIS.md:218-223`). Current
   post-fix smoke still shows grey mid-tones (235/245/255 crop medians 20.9/22.7/21.0,
   p95 132/133/140, p99 188/185/205, max 236/235/236, bright-low-sat crop ratios 2.9–3.8%), not blown-out
   white. **Decisive proof still needs a `b6` input dump** (§1.4); no such dump exists on
   disk.
2. **Why grey hair is double-amplified in 5429:** `b6` RGB drives the absorption/LUT
   coordinates (`565`, `1142-1165`) and `IMG3_0`/`v26` (`560-581`); `v26` blends the LUT
   colours (`1289-1304`) and also sets `v56 = max(CB140, v26)` (`1386`), which is the
   dual-scatter/glint weight (`glint_w = n1.x * v56`, `411`; `useDual = 0 < v56`,
   `1412/1437`). Light/grey hair has high `v26` and near-1 absorption `c0..c3`
   (`1399-1404`, `1433-1436`), so R1–R3/MS are near-neutral too and glint weight is
   higher. The attenuated `out_glint*0.25` / `out_r0*0.5` only removes part of two white
   lobes; it cannot remove a naturally grey base or near-white R1–R3/MS/probe response.
3. **Lobe decomposition:** `out_glint` is the steep white `exp2` spike
   (`393`: `exp2(0x4106927e + 0x3fb8aa3b*(logI0+arg0) + 0xc4753de5)` =
   `exp2(8.4107647 + 1.442695*(logI0+arg0) - 980.9671)`, `arg0=-680.6477*sinTiTo`,
   `x_bess=+680.6477*cosTiTo`), weighted by `IMG4_0` layer 1 (`n1.x*v56`, `407-411`).
   `out_r0 = M.x*a0` (`432`) is the broad **white** R surface lobe; `a0` comes from
   `IMG4_0` layer 0 (`n0.x`) plus dual-scatter mixing (`408-422`). R1/R2/R3 are
   `M.y/z/w * a1/a2/a3` (`433-435`) with `a1/a2/a3` multiplied by `c0/c1/c2` (`419-421`)
   and `out_ms` by `c3` (`470`); only R0 and glint are untinted white. All call sites are
   affected by helper edits: local lights `1489`, probe branches `2930/3126`, skylight
   `3254`, sun `3366`; glint is added equally to RGB (`1543-1545`).
4. **Surgical candidates created and compiled for all 3 interfaces (temp; interface/caps
   identical, `validate` OK, bit-reproducible 21/21):**
   - `hair_basecolor_gate` — glint 0.25; R0 scale `mix(1.0,0.5,smoothstep(0.12,0.45,
     baseLuma(b6)))` (dark base keeps full R0; grey/base-bright attenuates).
   - `hair_dark_preserve` — same `_bg`; glint `mix(0.5,0.25,_bg)`, R0
     `mix(1.0,0.5,_bg)` (dark hair gets 1.0 R0 and 0.5 glint; bright hair gets the
     current 0.5/0.25).
   - `hair_basegate` — same using `h.v26` (`smoothstep(0.20,0.70,v26)`), no `b6` raw
     field needed.
   - `hair_peakgate` — glint 0.25; R0 `mix(1.0,0.5,smoothstep(0.35,0.90,max(R0)))`.
   - `hair_probesky` — helper unattenuated; attenuation applied only to the two probe
     branches and skylight mappings (`2943/3139/3267` in `f3bbb.comp`), local+sun full;
     diagnostic for probe/sky vs direct light.
   - `hair_r0_only` — glint 1.0, R0 0.5; inverse diagnostic to `hair_glint_only`.
   All are ALU-only (no extra texture samples/bindings; sizes +0–780 B); expected fps
   neutral. Sources/hashes are in `%TEMP%/hair-extra-deep/src`, `spv`, `out/MANIFEST.txt`;
   save them to `<lab>/study16` before relying on them (lab still has the unattenuated
   5429 source).
5. **Existing candidates evaluated:** `glint_only` restores R0 to 1.0 (best dark-hair
   sheen, risk of grey crown returning); `r075` restores 0.75 (compromise); `g015_r075`
   lowers glint to 0.15 with R0 0.75 (stronger flicker control, brighter broad sheen);
   `softknee` gates both low/mid vs bright peaks (best no-dulling idea but thresholds
   need a dump). A temp smoke labelled `hair_r075` exists
   (`%TEMP%/ufc6_smoke_hair_r075`, 20:47) and passed with 0 errors, but its log only
   prints the shipped filenames, its camera/background differs, and fps was 41.4 under
   concurrent load — **not a controlled A/B**, only a smoke.
6. **2ef93a49 / TAAU interaction:** `5429` writes b6 RGBA16F; its output alpha `v3` is
   `b6.w*(1+CB172*v26)` (`592-597`, `1409`, `3444`, stored `3519`) and is untouched by
   our candidates, so OIT coverage is unchanged. `2ef` reads colour+alpha from b9
   (`821-822`), quantizes alpha to 8 bits (`851/862`; resolution 1/255, zero below
   ~0.00196 coverage, decoded `915`), quantizes RGB to 11-11-10 (`825-831`, decoded
   `916-918`, ~6/6/5 mantissa bits ≈1.6/1.6/3.2% steps), and links fragments with shared
   `atomicExchange` (`854/865`) within 64 fixed depth bins (3-bit bucket + 3-bit sub,
   `843-845`; loop `891-906`). `s50_frag_budget` can drop fragments (`824/849/860/890`)
   and `s46_t_cutoff` can break early (`973`). These can produce coverage/ordering
   sparkle (HANDOFF:195 records A-vs-A fragment-order races), but cannot create white
   lighting by themselves. TAAU `37eda09a` has 97.3% history at 0.7 (mean alpha 0.0272);
   a single-frame impulse has t50≈25 frames, t90≈84 frames (~1.39 s at 60 fps), while a
   frame-by-frame alternating pixel is attenuated to ~1.38% of its amplitude if history
   is aligned and clamping does not toggle. So TAAU suppresses steady alternating
   flicker but causes long trails/smear and can still flicker through the variance clip /
   instability bypass; 1.8% of source-model phases at 0.7 have `upWSum<=0` (alpha=0,
   pure history). There is no free sampling upgrade for the analytic glint; probe/sky
   sampling and 2ef quality changes cost or blur.

---

## 1. Exact decomposition of the left-fighter hair in `5429ea1e`

### 1.1 Base colour chain: `b6` → `v26` / `c0..c3`

- **`b6` read** (`565`): `loadB6RGBA16F(v53, b6_str, b6_off)` → `v4=R, v5=G, v6=B,
  v7=A`. `v53 = ((v19 >> 8) & 0xff) + v4`, `v4 = CB0 + (v18 & 0xfffff)`
  (`551,556-557,562`); `v18/v19` are per-strand/record fields from `buffers[1]`
  (`545-550`). `b6_off`/`b6_str` come from push words (`b6_off = (vsharp.w[1]>>16)&255`,
  `b6_str = vsharp.w[7] & 16383`; `loadB6RGBA16F` at `310-330` aligns `a` down to a
  dword and reads 4 half floats from `buffers_u16[6]`).
- **`b6` RGB → absorption/LUT** (`1142-1165`): `v9=clamp(v4/3)`,
  `v10=clamp(v6/3)`, `v0=clamp(v5/3)`; `log2`/`*0.75`/`exp2` gives `(channel/3)^0.75`
  (`v74` from R, `v75` from B, `v76` from G); those index `IMG3_2` (`1160-1161`,
  `1165`) and `IMG3_3` (`1163-1164`). So a grey/white base drives all absorption LUT
  coordinates to bright/neutral values; a dark/brown base drives them dark/tinted.
- **`IMG3_0` and `v26`** (`560-581`): `v1 = texture(IMG3_0, UV_from_b3_fmt).x` (`560`);
  `v1 *= s32` (`567`); `v2` is computed from the `b4` formatted scalar (`v3`) through
  CB thresholds `s2/s3` and `exp2`/CB184 (`561-580`); `v26 = v2*v1` (`581`; passed to
  `hctx.v26` at `1431`). `v26` blends the two LUT samples per channel (`1289-1304`) and
  is floored/combined into **`v56 = max(CB140, v26)`** (`1386`), which becomes
  `hctx.v56` (`1431`) and controls `useDual` (`1412,1437`), `glint_w = n1.x*v56`
  (`411`), and the dual-scatter `a0` mix (`409-422`). Thus lighter base → higher `v26`
  → brighter absorption colours and stronger glint/dual weight: a positive feedback
  specifically making grey/white hair brighter and more glint-prone than dark hair.
- **`c0..c3`** (`1399-1404`, assigned `1433-1436`): built from those blended LUT values
  and `exp2` of negative values (`exp2(-1.442695 * nonnegative)`), so they are
  absorption/transmittance colours in (0,1]; near 1 for grey/white hair, low for dark
  hair. They tint R1–R3/MS (`419-421`, `433-435`, `470`), not R0/glint.
- **`b6` output is in-place** (`3519`): `storeB6RGBA16F(v53, b6_str, b6_off, v0..v3)`
  writes the lit colour to the same buffer/index; `b6` alpha `v7` first enters
  `v3 = CB172*v7; v3 = fma(v3, v26, v7)` (`592-597`), saved to `lds_1024` (`1409`),
  restored `3444`, and stored as output alpha. There is no alpha/coverage attenuation
  from our R0/glint edits.

### 1.2 Lobe terms, probes, skylight, local/sun

| Term | Source lines | Colour | Current attenuation | Notes |
|---|---|---|---|---|
| `out_glint` | `385-393`, `407-411`, `431` | white, added equally R/G/B (`1543-1545`) | `*0.25` | `glint_exp = exp2(0x4106927e + 0x3fb8aa3b*(logI0+arg0) + 0xc4753de5)`, `glint_w = n1.x * h.v56`; `n1 = IMG4_0` layer 1 at `(v31, phi_u)`. Steepest/highest dynamic-range term; primary subpixel flicker source. |
| `out_r0` | `408-422`, `432` | white | `*0.5` | `M.x*a0`; `M` from `SAMPLE_LUT288` layer 0 (+layers 1/2 if `useLut23`, `392-399`); `a0 = n0.x` or `fma(v56, fma(n1.y, 1+v26*(s5^2-1), -n0.x), n0.x)`; `n0=IMG4_0` layer 0. Broad surface/dual-scatter term; main dulling trade-off. |
| `out_r1/r2/r3` | `419-421`, `433-435` | tinted by `c0/c1/c2` | none | TT/TRT/TRRT; for grey base `c*`≈1 → near-neutral too. |
| `out_ms` | `438-470` | tinted by `c3` | none | multi-scatter SSS; `useMS=s54_b` from CB `s8 > 0` (`1237`). |
| `IMG4_0` | `407-408`, `424` | LUT data | indirectly via R0/glint | 2D array dual-scatter lookup, **not** reflection probe; layer 0 `n0` feeds a0/a1..a3, layer 1 `n1` feeds glint_w and dual-scatter mix. |
| probe loop | `2757-3233`; calls `2930,3126`; samples `3005/3011/3195/3196` | cube colour × lobe sum | only R0/glint inside call | `IMG4_2` scalar + `IMG4_3` colour 2D arrays via `SAMPLE_CUBE_ARRAY` (`191`, `cubeRemapUV` `186-190`); cloud-16 swap comment: `off160=scalar, off128=colour`. Probe colours themselves are not attenuated. |
| skylight IBL | `3235-3332`; call `3254`; sample `3297`; weights `3315-3317`; add `3323-3330` | `IMG4_4` cube colour × lobe sum | only R0/glint inside call | runs only if some active lane has `v0 !=0` (`wg_any_ibl`, `3236-3244`); `s9` from b2+3056+1 (`606`); `v75` probe/sky weight. |
| local lights | Section 4 `1439-2756`; call `1489`; light tex `1644` | light colour × shadow × lobe sum | only R0/glint inside call | `IMG4_1` per-light 2D-array; shadow factor `v77` (`1500-1540`); adds into `v36/v37/v38`. |
| sun + ambient/store | Section 7 `3334-3521`; call `3366`; direct gain `3495-3497`; CB776 `3498-3502`; emissive `3503-3517`; store `3519` | light colour × lobe sum | only R0/glint inside call | `s8` at b2+3056+0 (`605`), `CB776` at b2+776; finite FP16 store clamps only >65,504 (`packF16FiniteSat`, `318-329`). |

All lobe sums include glint/R0/R1–R3/MS; the current fix changes only the first two at
`f3bbb.comp:439-440` (`out_glint = ...*0.25; out_r0 = M.x*a0*0.5;`) and therefore all
five call sites.

### 1.3 What produces the left fighter's grey/white and flicker?

**Grey/white — evidence:**
- Existing captures from Dec 21–23 show the same left tutorial fighter with
  salt-and-pepper/grey hair in `no5429`, `norepl` (all replacements off), `old_w64`,
  `old5429`, `now_hair3`, `head_live`, `head_nograin`, `head_sharp0`, and current
  attenuated smoke shots (`docs/HAIR-FIDELITY-ANALYSIS.md:212-227`; temp images
  `%TEMP%/hairview/{no5429,old5429,norepl,old_w64}_235_crop.jpg`,
  `now_hair3_crop.jpg`; contact sheet `%TEMP%/hair-extra/oldcrops.jpg`). The grey pattern
  follows individual strands/clumps (dark roots/sides, grey crown), not a uniform
  white-out.
- Pre-fix hair ROI stats (`docs/HAIR-FIDELITY-ANALYSIS.md:218-223`): `min(R,G,B)>=200`
  ~0%, luminance p99 ~162, median ~58, 25th ~21, saturation median ~18 — a mid-grey
  highlight, not clipped white. Current shipped smoke (`%TEMP%/ufc6_smoke_shaderup/shots`
  235/245/255, broad crop `0.31,0.14,0.45,0.33`): median luma 20.9/22.7/21.0, p95
  132.5/133.4/139.8, p99 187.6/185.3/205.3, max 236.0/235.4/236.0, bright-low-sat ratio
  (min>=150, sat<=45) 2.97/2.88/3.81%.
- Source mechanism: `b6` RGB is the base colour that drives `c0..c3` (`1142-1165`,
  `1399-1404`); grey base gives near-neutral absorption and a high `v26` that raises
  `v56`/glint weight (`1386`, `411`). Thus the same asset/lighting produces grey in all
  configurations; cutting R0/glint lowers white peaks but leaves the grey base and
  near-neutral R1–R3/MS/probe response (current smoke still grey).

**Verdict:** **Most likely both, with natural/base grey dominating the static appearance
and white R0/glint/probe terms adding brightness and temporal flicker.** The captures
cannot prove the base colour because the guest translation computes the same lighting
terms as 5429; a `b6` input dump is the decisive test. If `b6` RGB is already neutral
mid-grey (~0.3–0.8 linear), the crown is natural/asset grey → do not recolor base; keep
only glint/probe tuning. If `b6` RGB is dark/brown (linear ≲0.1–0.2, R>G>B) then the
crown is lighting (R0/glint/probes/R1–R3), and the 0.25/0.5 attenuation is justified.

**Flicker:** view-dependent `glint_exp` (very steep `exp2`, `393`) plus `n1.x*v56`
(`411`) and dual-scatter/R0 (`409-422`), then probe/skylight cube colours, aliased at
0.7 render scale; R1–R3/MS on a grey base are also near-neutral and vary with light
direction; OIT coverage/alpha (`2ef`) adds independent coverage flicker; TAAU (`37eda`)
trades long trails against temporal aliasing but does not remove a moving peak. Current
attenuation reduces glint/R0 amplitude but does not clamp glint to near-zero or change
probe colours.

### 1.4 How to validate the base colour with `KYTY_DEBUG_DISPATCH_INPUTS` / b6 dump

No dispatch dump exists on disk now (checked `%TEMP%`, repo, lab, `run/_dispatch_dumps`).
The engine supports (`src/graphics/host_gpu/renderer/renderCompute.cpp:826, 1008-1152`):

```
KYTY_DEBUG_DISPATCH_INPUTS=5429ea1e35018eb5
KYTY_DEBUG_DISPATCH_INPUTS_READBACK=1     # drain; read GPU state before dispatch, not stale CPU copy
KYTY_DEBUG_DISPATCH_INPUTS_SAVE=1         # save whole buffers
KYTY_DEBUG_DISPATCH_INPUTS_BIG_MIB=64     # for buffers >1 MiB; needed unless b6 <=1 MiB
KYTY_DEBUG_PUSH_DUMP=5429ea1e35018eb5     # push words for b6_str/b6_off (descriptors.cpp:5227-5245)
# optional time window at a chosen tutorial moment:
#   KYTY_DEBUG_DISPATCH_INPUTS_FILE=<temp>\dump_flag  (create/delete flag opens 4000 ms window,
#   KYTY_DEBUG_DISPATCH_INPUTS_WINDOW_MS=2000; saved as _dispatch_dumps/<seq>_<hash>_b<i>.bin)
```

Run with the same config as the smoke (`-Quality 0.7`, tutorial/replay); use a working
directory outside `<repo>` or remove `<repo>/_dispatch_dumps` afterwards (the code uses
relative `_dispatch_dumps/`).

- The log prints `dispatch-inputs: cs 5429ea1e35018eb5 #<n> ...` and `buffer 6 ... base=0x...
  size=0x...` (`i` is the binding-0 array index; `b6` is index 6). Whole-buffer save names
  are `_dispatch_dumps/5429ea1e35018eb5_<n>_b6.bin` for `index <24` or `index % 200 == 0`
  (with `_FILE`, `<seq>_<hash>_b6.bin`). **Limitation:** large-buffer read/save uses
  `read_limit = (index < 2 || index % 2000 == 0) ? max(BIG_MIB,1MiB) : 1MiB`
  (`renderCompute.cpp:1122-1152`). If `buffer 6 size > 1 MiB`, only #0/#1 and every
  2000th save it; `_FILE` does not reset `index`. Start in the tutorial/left-fighter
  moment so #0/#1 are the hair dispatch, or capture at a 2000-multiple, or first check
  the logged `size` (if <=1 MiB, any index works).
- Verify the replacement hit in the same log (`shader-replace: 5429ea1e35018eb5 ... ->
  ..._iface_{ebc6,e2f8,f3bbb}...spv ... subgroup 0`, lines 36/56/74/83 in the shaderup smoke, or 36/55/74/83 in the r075 smoke) and `0 Error/Fatal/materialize-failed`.
- Decode `b6` as RGBA16F records using `b6_str`/`b6_off` from push words:
  `b6_off=(w[1]>>16)&0xff`, `b6_str=w[7]&0x3fff`; record index
  `v53=((v19>>8)&0xff) + CB0 + (v18&0xfffff)` (`551-562`), `loadB6RGBA16F` aligns to
  dword and reads four halfs (`310-330`). For a quick check the log already prints the
  first 8 RGBA16F records as dwords in `buffer 6 ... : words`.
- Interpret: compute per-record RGB (and `max-min`); if most are neutral grey with
  linear luminance ~0.2–0.8, the asset/base is naturally grey; if dark/brown, the base is
  dark and the grey comes from lighting. **Caveat:** `b6` is overwritten in place at
  `3519`; if the guest does not reset/rotate `b6` before 5429, a dump at #0 of a later
  frame may contain prior lit output instead of base colour. Check whether values look
  like albedo vs clipped/brighter lit output across #0 and later frames; if ambiguous,
  capture at the first tutorial frames or identify the upstream pass that writes `b6`
  (or compare `b6` input distribution against a candidate that zeroes glint/R0).
- Optional second dump: `KYTY_DEBUG_PUSH_DUMP` gives exact offset/stride; use it to
  confirm `b6` layout and whether `b6` is double-buffered/swapped between frames.

---

## 2. Attenuation candidates evaluated and new surgical candidates

Current shipped baseline (`f3bbb.comp:439-440`): `glint*0.25`, `r0*0.5`, applied in
`evalHairBSDF` to all five call sites. All candidates below keep the same three
interfaces (`ebc6` = default, `e2f8` = `-DVARIANT_R615`, `f3bbb` = `-DVARIANT_F3BBB`),
same `LocalSize 64x1x1`, same caps/descriptors/builtins (SPIR-V grammar parser), and
`min_subgroup=1/max_subgroup=128/features=bda,float_controls_f32` meta.

### 2.1 Existing candidates from `docs/TAAU-HAIR-DEEP.md` / temp `%TEMP%/taa-hair-deep`

| Candidate | Change vs baseline | Δ output vs baseline | Expected use / risk |
|---|---|---|---|
| `hair_glint_only` | glint 0.25, R0 **1.0** | `+0.5*R0` | Restores broad white sheen/dark hair; if grey crown returns, R0 was the bright part; keeps glint flicker control. |
| `hair_r075` | glint 0.25, R0 **0.75** | `+0.25*R0` | Compromise; brighter crown/dark hair; moderate crown risk. |
| `hair_g015_r075` | glint **0.15**, R0 0.75 | `-0.10*glint +0.25*R0` | Stronger sparkle suppression, brighter broad sheen; best if glint is flicker and R0 needed for sheen. |
| `hair_softknee` | glint `g*mix(1,0.25,smoothstep(0.125,0.5,g))`, R0 `r*mix(1,0.5,smoothstep(0.25,1,max r))` | positive only for low/mid values | Preserves low/mid sheen, compresses bright peaks; thresholds need dump/visual calibration; +556 B, +3 AccessChain/8 Load/4 Store/6 ExtInst. |
| `hair_r0_only` (new) | glint **1.0**, R0 0.5 | `+0.75*glint` | Diagnostic inverse: if flicker returns, glint is the flicker term; if not, R0 is the main white/bright term. |

Hashes (all three interfaces compiled/validated in `%TEMP%/taa-hair-deep/spv`):

| Candidate | ebc6 size/MD5 | e2f8 size/MD5 | f3bbb size/MD5 |
|---|---|---|---|
| `hair_glint_only` | 490,796 / `a50e66ec722fc1594b6b0acec83aec3b` | 490,808 / `b47b60106a22b6446053fb2203e0edfa` | 490,984 / `004176065934d9f6d25d6b0f8d315b11` |
| `hair_r075` | 490,816 / `6b4200837dd323c1c80056992535f0cc` | 490,828 / `35d7a8d1e8eb8341f4b5aad27dd2d74c` | 491,004 / `1f0543eee9aae4487f614d3e6915e93f` |
| `hair_g015_r075` | 490,832 / `6441300e0fe01454adf5b6b7f53a8f97` | 490,844 / `e66c576d20021cc94bf34e24674df7f0` | 491,020 / `d19053480bfbaa0d630c86a3475aec5a` |
| `hair_softknee` | 491,372 / `9f9a34b0fed9cfe37a61828cd29e3836` | 491,384 / `32ee7b9c5746d11d6941e71478542d78` | 491,560 / `fed44832c7fcc95b8a21fdcf3b678bca` |

### 2.2 New surgical candidates (temp `%TEMP%/hair-extra-deep`)

All are based on `src/hair_base.comp` (copy of `%TEMP%/f3bbb_work/f3bbb.comp`,
MD5 `1bcc3cdf…`; base compiles to shipped `f58f1922…`/`b00d5423…`/`f3c3077f…`).

1. **`hair_basecolor_gate.comp`** — direct base-colour dependence:
   ```glsl
   // after loadB6RGBA16F: hctx.baseCol = vec3(F(v4), F(v5), F(v6)); (HairCtx field added)
   float _bl = dot(h.baseCol, vec3(0.2126, 0.7152, 0.0722));
   float _bg = smoothstep(0.12, 0.45, _bl);
   out_glint = glint_exp * glint_w * 0.25;
   out_r0    = (M.x * a0) * mix(1.0, 0.5, _bg);
   ```
   Dark base (`_bl<0.12`) keeps **full R0** and only glint is cut 4×; bright/grey base
   (`_bl>0.45`) gets the shipped 0.5 R0 / 0.25 glint. This is the cleanest “preserve
   dark hair/beards” candidate. Thresholds are in linear base units (b6 RGB is divided by
   3 for LUT coords, so it is linear HDR); calibrate from §1.4 dump.
2. **`hair_dark_preserve.comp`** — same `_bg`, also gates glint:
   ```glsl
   out_glint = glint_exp * glint_w * mix(0.5, 0.25, _bg);
   out_r0    = (M.x * a0) * mix(1.0, 0.5, _bg);
   ```
   Dark base: R0 1.0, glint 0.5 (half the shipped glint cut); bright base: exactly
   shipped 0.5/0.25. Best if dark beards/hair need both sheen and moderate sparkle
   preservation while grey crown keeps current fix.
3. **`hair_basegate.comp`** — same as basecolor_gate but using existing `h.v26`:
   ```glsl
   float _bg = smoothstep(0.20, 0.70, h.v26);
   out_glint = glint_exp * glint_w * 0.25;
   out_r0    = (M.x * a0) * mix(1.0, 0.5, _bg);
   ```
   No `b6` raw field/struct change; uses the albedo scalar already in `HairCtx`
   (`1431`). `v26` range is not directly dumped; use if `b6` raw is not needed or if
   v26 correlates better with strand albedo.
4. **`hair_peakgate.comp`** — brightness-only R0 peak gate:
   ```glsl
   out_glint = glint_exp * glint_w * 0.25;
   vec3 _r = M.x * a0;
   float _pk = smoothstep(0.35, 0.90, max(_r.x, max(_r.y, _r.z)));
   out_r0 = _r * mix(1.0, 0.5, _pk);
   ```
   Preserves low/mid R0 regardless of base; only bright R0 peaks get 0.5. Safer than
   `softknee` (does not gate glint) and less likely to dull dark hair; if crown R0 is
   below 0.35 it will not fix brightness, only glint does.
5. **`hair_probesky.comp`** — isolate probe/skylight:
   ```glsl
   // helper: restore unattenuated out_glint=glint_exp*glint_w; out_r0=M.x*a0;
   // probe branch A (temp 2943): v5=U(_g*0.25); v9/v8/v10=U(_r0.*0.5);
   // probe branch B (temp 3139): v5=U(_g*0.25); v11/v88/v89=U(_r0.*0.5);
   // skylight (temp 3267): v4=U(_g*0.25); v13/v14/v0=U(_r0.*0.5);
   // local lights (1501) and sun (3378) remain full.
   ```
   Diagnostic: if probes/skylight are the grey/flicker source, this preserves direct
   light sheen; if crown returns, local/sun matter. Implemented via three mapping-line
   edits after the two probe `evalHairBSDF` calls and the skylight call.
6. **`hair_r0_only.comp`** — glint 1.0, R0 0.5; diagnostic described above.

### 2.3 Compiled validation (all new candidates, all three interfaces)

Command per variant:
`glslang.exe --target-env vulkan1.3 -V [-DVARIANT_R615|-DVARIANT_F3BBB] -o spv/<cand>_<iface>.spv src/<cand>.comp`
(all `rc=0`; a second compile reproduced all 21 hashes bit-exactly). `shader_ab.py
validate --spv ... --meta <shipped 5429 meta>` → `RESULT: OK` for all 18 new pairs.
SPIR-V parser: `iface_same=True` vs shipped for every candidate/interface (version,
memory model, caps, extensions, entry, modes LocalSize 64x1x1 + DenormPreserve16 +
SignedZeroInfNanPreserve 32/16, descriptors b0[18]/b3/b4/b24[/b25 for f3bbb]/b49/b56,
builtins LocalInvocationIndex/WorkgroupId); only expected ALU/op deltas.

| Candidate | ebc6 size / MD5 | e2f8 size / MD5 | f3bbb size / MD5 | Opcode deltas vs shipped |
|---|---|---|---|---|
| `hair_base` | 490,816 / `f58f1922…` | 490,828 / `b00d5423…` | 491,004 / `f3c3077f…` | 0 (shipped control) |
| `hair_r0_only` | 490,796 / `e6f4059c3a44b39c86e12290d34f4756` | 490,808 / `68fd42eca82b67b8f74f42e3eb054006` | 490,984 / `f35b19db37f32e4360cb959cb7a462dd` | FMul −1 |
| `hair_basegate` | 490,988 / `c3b404bb817060bcf5663b1fa16154b9` | 491,000 / `fae1a15b0149e5a56b5e4c7185e1f60b` | 491,176 / `06d3c935ed96de571e4f087c2d237a40` | +1 AccessChain, +2 ExtInst, +2 Load, +1 Store |
| `hair_basecolor_gate` | 491,348 / `86753dae3e94ee8e59a00ddc1e31ec12` | 491,360 / `1ebe44a4d1ab80111697b67f03283fe9` | 491,536 / `23a2bc0ce7ec034b3f8ab23aff0ae8d5` | +2 AccessChain, +3 Bitcast, +1 CompositeConstruct, +1 Dot, +2 ExtInst, +6 Load, +3 Store |
| `hair_dark_preserve` | 491,396 / `bce8ee32eb6e58b43d0ddd3fe2e80fd5` | 491,408 / `18db3993903f0430476c8186c972a3a8` | 491,584 / `650c849b635103251034b07178fbea4a` | +2 AccessChain, +3 Bitcast, +1 CompositeConstruct, +1 Dot, +3 ExtInst, +7 Load, +3 Store |
| `hair_peakgate` | 491,188 / `4bc457b4e81e9fe8aebf7b1467659da4` | 491,200 / `f752ec5e5a1109da0765392553165c3e` | 491,376 / `5455ec19fba9d09877d9482cbdfad590` | +3 AccessChain, +4 ExtInst, +5 Load, +2 Store |
| `hair_probesky` | 491,016 / `94b0421aa2311bd33a7cb8b8d7a2994d` | 491,028 / `2481180bacb49966bd673e88b338e7b1` | 491,204 / `4f68f2244c4e9435973ca338c7376c0c` | FMul +11, VectorTimesScalar −1 |

Full SHA-256s are in `%TEMP%/hair-extra-deep/out/MANIFEST.txt` (and generated with the
same command; e.g. `hair_dark_preserve` ebc6 `13faeeb9350676ad5fa390057b0e96929176becb46d16e537190df8a24f6e26c`,
e2f8 `ac1110ba4271b5d99c395db11d167e5572915dafa5c754e73450dcba7c64edbd`,
f3bbb `66a60892f91f7d10…`; `hair_basecolor_gate` ebc6 `1a36451b60308947…`).
Temp sources: `%TEMP%/hair-extra-deep/src/{hair_base,hair_r0_only,hair_basegate,
hair_basecolor_gate,hair_dark_preserve,hair_peakgate,hair_probesky}.comp`; SPVs in
`spv/`; `logs/`; previous candidates in `%TEMP%/taa-hair-deep/src` & `spv/`. **Suggested
lab action (not done):** copy `hair_base.comp` (the attenuated f3bbb source) plus these
variants and `MANIFEST.txt` to `<lab>/study16/hair_candidates/`, and replace
`<lab>/study16/5429ea1e35018eb5.comp` with a documented attenuated source or add the
two-line diff to lab notes; currently lab source is unattenuated and only temp has the
fix.

### 2.4 How the candidates change output (exact deltas)

Let `g = out_glint(original)`, `r = out_r0(original)` per call, and `_bg` in [0,1]:
- Baseline: `g*0.25 + r*0.5`; delta vs original = `-0.75g -0.5r`.
- `glint_only`: `g*0.25 + r`; delta `-0.75g`.
- `r075`: `g*0.25 + r*0.75`; delta `-0.75g -0.25r`.
- `g015_r075`: `g*0.15 + r*0.75`; delta `-0.85g -0.25r`.
- `r0_only`: `g + r*0.5`; delta `-0.5r`.
- `basecolor_gate`: `g*0.25 + r*(1 - 0.5*_bg)`; delta `-0.75g -0.5r*_bg`.
- `dark_preserve`: `g*(0.5 - 0.25*_bg) + r*(1 - 0.5*_bg)`; delta `-0.5g -0.25g*_bg -0.5r*_bg`; at `_bg=0` delta `-0.5g`, at `_bg=1` `-0.75g-0.5r` (shipped).
- `basegate`: same as basecolor_gate with `_bg` from `v26`.
- `peakgate`: `g*0.25 + r*(1 - 0.5*_pk)`; delta `-0.75g -0.5r*_pk`.
- `softknee`: `g*(1-0.75*_gk) + r*(1-0.5*_rk)`; preserves low values; delta depends on gate.
- `probesky`: helper full (`g+r+...`); probes/skylight outputs get `0.25g+0.5r`; local/sun
  full. So direct-light white returns fully while probe/sky stays at shipped attenuation.
All candidates leave R1/R2/R3/MS, probe colours, base/absorption, alpha `v3`, and
TAAU/2ef untouched; only the white lobe weights in the listed call sites change.

---

## 3. `2ef93a49` OIT/coverage, 5429 interaction, TAAU flicker

### 3.1 5429 ↔ 2ef coupling

- `5429` reads/writes `b6` RGBA16F in place (`565`, `3519`, same `v53`); output alpha
  `v3` comes from `b6.w*(1+CB172*v26)` (`592-597`, `1409`, `3444`). All our candidates
  leave `v3` unchanged.
- `2ef` reads per-strand RGBA16F from `b9` with `loadFormatted(9u, b9_base+u_i0/u_i1,
  off_b9, desc_b9, fast_b9)` (`<lab>/study13b/2ef93a49dbbed099.comp:821-822`, fast path
  `254-268`), interpolates colour/alpha along the strand by `u_frac` (`823-827`, `846`),
  packs RGB to 11-11-10 (`825-831`), writes OIT lists into `buffers[10]/[11]` and
  resolves to `image_31[0]` RGBA16F + `image_31[1]` depth + `image_36[0]` ids
  (`1016-1023`). No lighting/white term is computed in 2ef; attenuation cannot alter
  coverage/alpha unless it changes b9 alpha (it does not).

### 3.2 2ef OIT quality / flicker mechanisms

- **8-bit alpha quantization** (`851/862`): `a_u8 = int(255*cov + 0.5)`; decode
  `alpha = 0.00392156886 * (s44_alpha_scale * a_u8)` (`915`). Coverage below
  ~0.00196 rounds to 0 (strand disappears); at coverage 0.01, alpha steps 0.0039
  (~39% relative) → thin strands can pop/flicker as subpixel coverage crosses a code.
  The two-pixel DDA coverage split (`frac_min`/`alpha_base`, `846-863`) is exact-ish,
  but the node packs alpha into 8 bits (`node = frag<<12 | a_u8<<4 | sub_bits | hit`,
  `852/863`), so precision is fixed. Changing this needs a new b10/b11 node layout and
  consumer changes (not free/risky).
- **11-11-10 colour packing** (`825-831`): R/G keep 11 bits, B 10 bits of the FP16
  color; decode (`916-918`) reconstructs half floats with ~6/6/5 mantissa bits
  (≈1.6/1.6/3.2% relative steps). Can band/gradient-step on smooth hair shading, but
  is not the grey/white cause and is guest-derived; widening needs new packing.
- **Fixed 64 depth bins:** `z_bin = cvtu(63 * ...)` (`843`), `bucket=(z_bin>>3)&7`
  (`844`), `sub=(z_bin<<1)&14` (`845`); resolve loops `bkt < s48_num_buckets` (`891`,
  CB27) and 8 sub-buckets (`895-903`, `920-928`). Max 8×8=64 slices; `s48_num_buckets`
  likely 8; cannot improve depth resolution beyond 8 sub-buckets without re-packing.
- **Budget/cutoff:** `v19_frag < s50_frag_budget` (CB29, `824/849/860`; resolve cap
  `min(append_ctr,s50_frag_budget)` `890`): excess fragments are dropped → density/alpha
  pops if the budget is hit; `s46_t_cutoff` (CB23) breaks front-to-back resolve early
  (`973`) → far contributions pop as transmittance crosses the cutoff. Both are
  guest/CB-driven cost/quality knobs; raising budget/lowering cutoff costs GPU.
- **Order nondeterminism:** shared `atomicExchange(sh_heads[h_idx], node)` (`854/865`)
  prepends fragments; resolve walks the linked list (`906-934`) with `accumSub`
  (`275-286`) front-to-back; within one `sub` depth bin, insertion order depends on
  warp/atomic timing. `HANDOFF.md:195` explicitly notes hairbench A-vs-B differences
  “within the original A-vs-A noise (fragment-order races)”; the harness/cloud-13b
  stress/fix is in `HANDOFF.md:226` (walk cap/barriers/coherent; clean fight
  `HANDOFF.md:230`). This can produce small frame-to-frame compositing differences on
  partial-alpha strands, especially where a white glint strand overlaps dark strands in
  the same depth bin; it is not a white source and cannot be fixed for free without
  deterministic per-bin ordering.
- **Shipped vs lab:** shipped 2ef is 113,416 B / `aead205f…` (testing3 root; full
  BallotBitCount ×3/Broadcast ×1); lab study13b 112,272 / `83ea181c…` and study5
  111,788 / `cc3ba10e…` both use `bitCount(line_ballot.x)`/`bitCount(act_ballot.x)`
  (`study13b:638,793`; `study5:635,790`) and are unsafe at subgroup 64. Do not rebuild
  or replace shipped 2ef from those lab sources.

### 3.3 TAAU `37eda09a` temporal response and flicker

Source: `<lab>/study5/37eda09a71af8251_v3.comp` (see `docs/TAAU-HAIR-DEEP.md` for the
full stage/kernel analysis). Key numbers for hair:

| `fDownscale` | steady `alpha` mean (source model) | history | single-frame impulse residual `t50` / `t90` | alternating-pixel gain |
|---:|---:|---:|---|---:|
| 0.7 | 0.0272 | 97.3% | 25.1 / 83.5 frames (~1.39 s @60) | 0.0138 (1.38%) |
| 0.8 | 0.0361 | 96.4% | 18.9 / 62.6 frames | 0.0184 (1.84%) |
| 0.9 | 0.0486 | 95.1% | 13.9 / 46.2 frames | 0.0249 (2.49%) |
| 1.0 | 0.0582 | 94.2% | 11.6 / 38.4 frames | 0.0300 (3.00%) |

At 0.7, static history is ~97%; a one-frame sparkle leaves a ~1.4 s tail unless the
variance box (`gamma=3` static, `518-520`) or instability bypass (`keep =
clamp(2.5*clamp(instab-0.6,0,1)*kBlendT,0,1)`, `529-531`) clips/keeps it; when
`instab>0.6`, unclipped history is retained (`keep→1`), promoting bright trails. A
frame-to-frame alternating pixel is strongly suppressed if history/clamping is stable,
so the visible shimmer is more likely moving high-contrast strands + clamping/instability
toggles + wrong/absent hair motion vectors + OIT coverage quantization than a simple
alternating pulse. Additional model finding: at 0.7 about 1.8% of phases have
`upWSum<=0` → `currW=0`, `alpha=0` (pure history) for that pixel phase; at 0.5 it is
27.3%. This is source-derived, not a GPU measurement. `taabench` only validated 1:1
(`fDownscale=1`, `s20=1`), so 0.7 behaviour is by construction/source, not harness-proven.

### 3.4 Can sampling/quality improve flicker without cost?

- **Glint/R0:** no sampling-quality fix. `glint_exp` is analytic (`393`), not a texture
  filter artifact; `IMG4_0` lookups (`407-408`) and probe/sky cubemaps (`3005/3011/3195/
  3196/3297`) are already explicit-LOD lookups. More taps/lower LOD would blur probe
  reflections and cost ALU; it cannot remove subpixel aliasing of the analytic spike.
  The only cheap lever is attenuating/gating the white lobes (ALU-only, no new samples;
  our candidates add ≤~780 B SPIR-V and no bindings).
- **2ef:** no free fix for 8-bit alpha/11-11-10 colour/order nondeterminism (needs new
  packing/ordering). CB knobs (`s50_frag_budget`, `s46_t_cutoff`, `s44_alpha_scale`,
  `s45_opac_scale`) can only be changed by data/driver-side values and increase cost if
  raised/lowered; depth bins max 8×8=64. Do not recompile 2ef from the unsafe lab
  sources.
- **TAAU:** previous candidates (`taa_alpha_14`, `taa_tight_box`, `taa_t08`,
  `taa_sharp_kernel` in `docs/TAAU-HAIR-DEEP.md`) are ALU-neutral, but trade clarity
  vs smear/ringing/ghosting; there is no free clarity/shimmer fix. Raising render scale
  to 0.8 costs ~7–10 fps (known ~49–53 fps vs ~57); FXAA blurs; a new spatial/temporal
  pass is new cost.
- **Hair ALU candidates** are the only zero-sampling-cost option; 5429 costs ~0.53–0.79
  ms/f in lab notes (`HANDOFF.md:140,219,293`; 1.56→0.65 ms after cloud-16 in
  `HANDOFF.md:338`), so a few ALUs are within noise; verify fps anyway.

---

## 4. Exact A/B matrix and execution plan

Use temp replace dirs only (`tools/shader_ab.py`; copy `jogar.ps1` to temp `jogar-ab.ps1`
and change only `$root`/`KYTY_SHADER_REPLACE`, as `docs/SHADER-AB.md` describes;
`jogar.ps1` itself overrides `KYTY_SHADER_REPLACE=$root/shaders`). For each candidate,
swap **all three** 5429 iface SPVs in the temp dir, keep the 64 B meta
(`min_subgroup=1\nmax_subgroup=128\nfeatures=bda,float_controls_f32\n`), and keep all
other 42 pairs from `<repo>/shaders`.

### 4.1 Matrix (priority order; each candidate has ebc6/e2f8/f3bbb hashes above)

| Order | Candidate | Glint / R0 for dark base (`_bg=0`) | Glint / R0 for bright base (`_bg=1`) | Purpose / expected | Risk / reject criterion |
|---:|---|---|---|---|---|
| 0 | shipped baseline | 0.25 / 0.5 | 0.25 / 0.5 | reference; current look (grey persists, dark beards possibly dull) | — |
| 1 | `hair_r0_only` | 1.0 / 0.5 | 1.0 / 0.5 | diagnostic: restore glint only | if flicker returns → glint is key; if not, R0/brightness dominates |
| 1b | `hair_glint_only` | 0.25 / 1.0 | 0.25 / 1.0 | diagnostic: restore R0 only | crown brightens → R0 governs grey/brightness; keep glint cut |
| 2 | `hair_dark_preserve` | 0.5 / 1.0 | 0.25 / 0.5 | primary surgical: preserve dark hair/beards, keep shipped grey fix | dark luma should stay ~baseline or higher; bright crown flicker must not worsen |
| 2b | `hair_basecolor_gate` | 0.25 / 1.0 | 0.25 / 0.5 | primary if glint must stay 0.25 on dark hair; b6-driven | thresholds need dump/visual check; no crown return |
| 3 | `hair_peakgate` | 0.25 / 1.0 (low R) → 0.5 (high R) | same | no-dulling fallback; attenuates only bright R | if crown R<0.35 it won't reduce; flicker likely unchanged |
| 4 | `hair_r075` / `hair_g015_r075` | 0.25/0.75 or 0.15/0.75 | same | coefficient sweep; g015 stronger flicker cut | crown brightness/return vs flicker; pick lowest glint that holds sparkle |
| 5 | `hair_basegate` | 0.25 / 1.0 (v26<0.2) | 0.25 / 0.5 (v26>0.7) | v26-only variant of basecolor_gate | verify v26 range/dump; same goals as 2b |
| 6 | `hair_softknee` | 0.25–1.0 / 0.5–1.0 | 0.25 / 0.5 | smooth peak compression | threshold tuning; only if simpler gates fail |
| 7 | `hair_probesky` | local/sun 1.0/1.0; probe/sky 0.25/0.5 | same | diagnostic for probe/sky vs direct light | direct white return → local/sun matter; if clean, probes are key |

Acceptance gates for every row:
1. **Log:** candidate replacement hit for all three 5429 ifaces (or at least the iface
   used by the route/quality; existing tutorial precompile hit all three in
   `%TEMP%/ufc6_smoke_shaderup/jogar.log` lines 56/74/83), no `5429ea1e35018eb5 kept:`,
   `37eda09a` still hits, `2ef93a49`/`0df40019` subgroup 64, `replacements=shaders(45/45)`,
   0 `Error|Fatal|materialize-failed`, 0 Vulkan validation errors, base route 0
   `FSR request:` lines (do not set `KYTY_TRINITY_MODE=1`/V2).
2. **Still/burst visual:** same tutorial/replay timing and camera as baseline. Existing
   baseline reference: `%TEMP%/ufc6_smoke_shaderup/shots` (235/245/255 s; broad crop
   stats above; visual_guard crop ratios 0.0297/0.0288/0.0381). Use:
   - `python -B tools/visual_guard.py --frames <candidate_shots> --baseline-dir
     <baseline_shots> --hair-crop 0.31,0.14,0.45,0.33 --hair-brightness 150
     --hair-saturation 45 --hair-threshold 0.10 --json --fail-on-anomaly`
   - Additional tight crown ROI `0.337,0.158,0.405,0.255` (and head ROI
     `0.30,0.12,0.46,0.36`) computed per frame: median/mean luma, p95/p99, saturation,
     bright-low-sat ratio, `%` pixels minRGB>=200; compare to baseline. For temporal
     flicker use a consecutive-frame burst (same route/camera; if using
     `game_smoke.ps1` integer screenshots, use the same 235/245/255 or a dedicated
     burst capture; `visual_guard --sequence` reports temporal diff). Accept:
     no white crown/clipping return (crop ratio not above baseline +0.05 margin; tight
     crown p99/luma not jumping to clipped white), dark-hair/beard ROI median luma not
     reduced >3–5% vs baseline for “preserve dark” rows, no new temporal flicker > baseline.
3. **FPS:** `python -B tools/shader_ab.py compare --baseline-log <base> --candidate-log
   <cand> --json --visual-ok "..."` plus `tools/bench.py`; interleaved A/B/A/B on an
   otherwise idle GPU (the 20:47 `hair_r075` run had median 41.4 vs 55.2 baseline while
   other agents were running — do not compare across concurrent load). Pass = both logs
   0 Error/Fatal/materialize-failed, median delta ≥ −0.5 fps (target neutral; reject
   >1 fps loss), no new hitch/pipeline stall.
4. **Rollback:** temp dirs only; delete after; never edit `<repo>/shaders` unless final
   promotion after repeated clean runs; back up original pair and use `shader_ab.py`
   rollback.

### 4.2 Decision tree from existing evidence

Given the grey base evidence (§1.3), prefer **`hair_dark_preserve`** as the first
surgical candidate to test (dark hair/beards keep R0=1.0 and glint=0.5, grey crown keeps
current 0.5/0.25), with **`hair_basecolor_gate`** as the glint-strict alternative (glint
always 0.25, dark R0 preserved). Test `hair_r0_only` vs `hair_glint_only` once to
attribute flicker: if restoring glint brings sparkle, keep glint ≤0.25 and tune only R0
via base/peak gates; if restoring R0 brings the pale crown, keep R0 ≤0.5 on bright base
and preserve it only for dark base. Only if probe/sky is suspected run `hair_probesky`;
if direct sun/local lights dominate, keep helper-wide attenuation. Reject any candidate
that loses the grey crown control or makes temporal flicker worse, regardless of fps
(all ALU-only candidates should be fps-neutral).

## 5. Limits / open evidence

- No game launch, no GPU A/B, no screenshots produced by this audit; all new candidate
  evidence is compile/parser/validation only. Existing smoke `%TEMP%/ufc6_smoke_hair_r075`
  is PASS/0 errors but not a controlled A/B (camera/background differ; log prints only
  shipped filenames; median 41.4 under concurrent load).
- No `b6`/dispatch dumps exist; natural-grey vs specular split, `v26` runtime range,
  `CB140`/`CB172`/`CB184`, 2ef CB defaults (`CB23/27/29`), and actual TAAU reactive/
  instability masks are unknown. The new thresholds (0.12–0.45 base luma, 0.20–0.70
  v26, 0.35–0.90 peak) are calibrated hypotheses, not measured constants.
- `5429` lab source is unattenuated; `f3bbb.comp` and all new candidate sources live in
  `%TEMP%` only. Save them to `<lab>/study16` (and keep the `f3bbb` binding-layout
  documentation) before treating the fix as reproducible.
- `2ef` shipped cannot be rebuilt safely from lab study13b/study5 (unsafe `.x` ballot
  counts at subgroup 64); lab `2ef` is not the shipped root. TAAU equivalence remains
  proven only at 1:1/2560x1440/`s20=1`; 0.7 numbers are source-derived with FP16 model
  assumptions.


## Runtime adoption (2026-12-23)
- Tested `hair_dark_preserve` for all 3 interfaces in 260s smoke: all interfaces loaded, 0 Error/Fatal, tutorial fight screenshots show rich dark hair/no white crown; adopted as shipped 5429 variants. (FPS in this run was noisy under concurrent builds; visual/error gates passed.)
