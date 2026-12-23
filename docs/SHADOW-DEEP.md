# Shadow quality / performance deep analysis (UFC6 01.004): guest shadow slots + `0df40019` PCF

Scope: static analysis of the guest `eboot.bin` shadow-slot stores (flat image
`%TEMP%/eboot-flat.bin`, Capstone 5.0.7) and of the currently shipped `0df40019f205c72d`
compute shader (shipped SPV + lab source/SPV variants + candidate recompiles with glslang
16.7.0 in `%TEMP%/shadow-deep`). No game launch, no root/source/payload/JSON edit, no
`.crush` access, no commit/push. Paths: `<REPO>` = release repo, `<LAB>` =
`ufc6rel/src/KytyPS5-UFC6-v135/ufc6/lab`, `<W>` = `%TEMP%/shadow-deep` (temp scratch, outside
`<REPO>`). Read first: `docs/EBOOT-REA-DEEP.md`, `docs/COLOR-SHADER-AUDIT.md`,
`docs/SHADER-RUNTIME-B.md`, `<LAB>/study5/NOTES.md`, `<LAB>/study17/0df40019f205c72d_v2.comp`,
`<LAB>/HANDOFF.md`, `renderDraw.cpp` in the source clone, `source/kytyps5-ufc6-rdna1.patch`.

TL;DR
1. **The five slot stores are confirmed exactly**: `[settings+0x474/0x4b0/0x6d4/0x5d0/0x74c]`
   = defaults `0x100/0x100/0x200/0x400/0x800`; mode-12 (`ebx=12`, selector `[preset+0x1c]=13`)
   reads `+0x650/+0x6a0/+0x330/+0x510/+0x3d0`; fallbacks `+0x618/+0x668/+0x2f8/+0x4d8/+0x398`.
   JSON labels map Low=`0x4b0`, Medium=`0x6d4`, High=`0x5d0`, Ultra=`0x74c`; `0x474` is the
   unlabeled 5th store (no JSON quarter patch).
2. **Quarter patches verified**: each pair does `slot = floor(field/4)` if the field is
   non-negative, else `floor(fallback/4)` if non-negative, else `default/4`
   (`0x40/0x80/0x100/0x200`). High pair (`0x5d0`) is enabled only in the `.performance` (0.5)
   preset; the default 0.7 JSON and quality08 have **all** quarter pairs off (full values).
3. **Consumer evidence**: the runtime reads `0x474`,`0x4b0`,`0x74c` at `0x79fc37e/0x79fc2ed/0x79fc3f9`
   and feeds them to `0x7591100`, which computes the tile-grid budget (`ceil_sqrt(0x474)` →
   16×16 for 0x100; `int(0.5*0x4b0)` = 128 cap; `0x74c` = 2048 cap) for the tiled shadow
   mask/cache object. `0x5d0` is only seen as the start of a 0x580-byte block copied verbatim
   at `0x79fc77f`; no scalar consumer of `0x6d4` was found. Exact engine names/atlas dims for
   the 4 named slots are **not** statically proven here.
4. **Current `0df40019` shipped SPV is the study17 v2**: 66,228 B, MD5 `a1e613e4…`, SHA-256
   `2d0cf45e…`, bit-exact to `glslang --target-env vulkan1.3 -V -S comp` of
   `<LAB>/study17/0df40019f205c72d_v2.comp`. (`docs/COLOR-SHADER-AUDIT.md` still lists the
   older 71,856 B / `6798046e…` testing3 build; stale.) It is a deterministic 8×8-tile
   shadowed-light mask resolver: N from per-light kernel config, `(N/2)²` `OpImageDrefGather`
   per pixel/light (each 4 depth compares), 16 kernel weights per gather, **no rotation, no
   dither, no denoise**.
5. **Current shipped state = full shadows + interval 1**: `ufc6-visual-01.004.json`
   (SHA-256 `b24e6a42…`, matches CHANGELOG) has no shadow-quarter mods ON, `jogar.ps1:218`,
   `precarregar-cache.ps1:188`, `tools/ufcprofile.py:83`, `profiles/default-07.ufcprofile.json:67`
   are `KYTY_SHADOW_INTERVAL=1`. CHANGELOG line 14's "High quarter shadows + interval 1"
   wording does not match the JSON bytes (doc drift).
6. **Verdict**: current full+i1 ≈ the old quarter+i2 measured cost (~−2 fps vs no-shadow warm
   baseline; docs caveat: host drift is ±3 fps), with cleaner cadence and sharper shadows →
   keep as default. Slot quarter/half at interval 1 has no proven fps win (existing quarter+i1
   A/B was worse than post-fx only in a noisy window). `0x400→0x800` is an unmeasured opt-in
   experiment; PCF oversampling costs real `0df40019` ms. Candidates compiled and prepared in
   `<W>`; exact patch bytes below. No fabrication: unverified items are labelled.

---

## 0. Evidence base, tools and limits

- `%TEMP%/eboot-flat.bin`: 179,175,516 bytes (`0xaae005c`), built from original `eboot.bin`
  file offset `0x4000` (mapping `flat = p_vaddr` per `docs/EBOOT-REA-DEEP.md` §0). Flat index
  == VA for every address below. `eboot-flat.bin` header bytes were not re-verified against
  the original `eboot.bin` in this pass; the flat image is the same artifact the earlier
  REA-DEEP pass validated (all enabled/disabled JSON patterns matched it, re-checked here).
- Capstone 5.0.7 / Python 3.14; glslang 16.7.0 at
  `<user>/Desktop/tools/glslang/bin/glslang.exe` (the earlier
  `%TEMP%/glslang/bin` dir is empty; `%TEMP%/shadow-deep/spvdis.py` is a local SPIR-V
  disassembler built from `3rdparty/SPIRV-Headers/.../spirv.core.grammar.json`).
- JSON patterns of `ufc6-visual-01.004*.json` re-checked byte-for-byte against the flat image
  (`match_off=True` for all shadow/DOF/render-scale patterns that are disabled/enabled; the
  legacy disabled `Render scale fixed 0.8 (NAO TESTADO)` pattern does not match, as expected).
- No runtime data: no dispatch dumps for `0df40019`, no runtime config object values, no AMD
  per-shader ms for `0df40019`, no game launch. Performance claims are either repo-cited
  measurements or explicitly labelled estimates.

---

## 1. (a) Guest shadow slots: `0x1b46a3b / 0x1b46bd4 / 0x1b46d6d / 0x1b46f06 / 0x1b470af`

### 1.1 Store map (verified with Capstone; `0x1b44ea0` preset→settings snapshot)

Each store writes the runtime settings singleton loaded from global `0xa21f798`
(`mov rax, qword ptr [rip+...]` at `0x1b468b2`, `0x1b46a48`, `0x1b46be1`, `0x1b46d7a`,
`0x1b46f13`). Selection: `ebx = [preset+0x1c] - 1` (valid `ebx <= 0x11`, i.e. 18 presets
`esi = 1..18`); each group has two 32-bit relative switch tables (`movsxd rdx,[table+rbx*4];
add rdx,table; jmp rdx`) — first-stage selects the per-mode field and sign-tests it, second
stage loads it; on negative it jumps to the fallback block (`mov edx,[rcx]` where `rcx` is the
group's fallback-base pointer; `cmovns` picks base vs default). Mode 12 in JSON = `ebx=12`
(`[preset+0x1c]=13`), table entry index 13.

| JSON label | store | default | mode-12 field (selector == value) | first-stage block | second-stage case block | fallback base | fallback/ default block |
|---|---|---|---|---|---|---|---|
| (none) `0x474` | `0x1b46a3b` | `0x100` | `[preset+0x650]` | `0x1b4693b` (`tbl 0x953487c`+`0x1b468c2`) | `0x1b47704` (`tbl 0x95348c4`+`0x1b46a08`) | `[preset+0x618]` (`lea rcx` at `0x1b46878`) | `0x1b46a2f`: `mov edx,[rcx]; mov ecx,0x100; test; cmovns` |
| Low `0x4b0` | `0x1b46bd4` | `0x100` | `[preset+0x6a0]` | `0x1b46ad4` (`tbl 0x953490c`+`0x1b46a5b`) | `0x1b47712` (`tbl 0x9534954`+`0x1b46ba1`) | `[preset+0x668]` (`0x1b46a41`) | `0x1b46bc8`: default `0x100` |
| Medium `0x6d4` | `0x1b46d6d` | `0x200` | `[preset+0x330]` | `0x1b46c6d` (`tbl 0x953499c`+`0x1b46bf4`) | `0x1b47720` (`tbl 0x95349e4`+`0x1b46d3a`) | `[preset+0x2f8]` (`0x1b46bda`) | `0x1b46d61`: default `0x200` |
| High `0x5d0` | `0x1b46f06` | `0x400` | `[preset+0x510]` | `0x1b46e06` (`tbl 0x9534a2c`+`0x1b46d8d`) | `0x1b4772e` (`tbl 0x9534a74`+`0x1b46ed3`) | `[preset+0x4d8]` (`0x1b46d73`) | `0x1b46efa`: default `0x400` |
| Ultra `0x74c` | `0x1b470af` | `0x800` | `[preset+0x3d0]` | `0x1b46f9f` (`tbl 0x9534abc`+`0x1b46f26`) | `0x1b4773c` (`tbl 0x9534b04`+`0x1b4706c`) | `[preset+0x398]` (`0x1b46f0c`) | `0x1b47093`: default `0x800` |

Mode-12 block bytes (High, the only pair ever enabled in a shipped preset):
`0x1b46e06: 49 8d 96 10 05 00 00` (`lea rdx,[r14+0x510]`), `0x1b46e0d: 83 3a 00` (`cmp
dword [rdx],0`), `0x1b46e10: 0f 89 b4 00 00 00` (`jns 0x1b46eca` = second-stage table),
`0x1b46e16: e9 df 00 00 00` (`jmp 0x1b46efa`).
Fallback `0x1b46efa: 8b 11 b9 00 04 00 00 85 d2 0f 49 ca` (`mov edx,[rcx]; mov ecx,0x400;
test edx,edx; cmovns ecx,edx`), store `0x1b46f06: 89 88 d0 05 00 00` (`[rax+0x5d0]=ecx`).
Correction to `docs/EBOOT-REA-DEEP.md` §1.4: the group-1 (`0x474`) mode-12 value field is
`[preset+0x650]` (same as its selector), not `[preset+0x62c]`; `0x62c` is mode 11 (`ebx=11`),
and the group-1 fallback base is `[preset+0x618]` (not previously traced).

#### All 18 preset modes → config field (selector == value in every group; verified by decoding each table entry block)

| `ebx` (`[preset+0x1c]-1`) | `0x474` | `0x4b0` Low | `0x6d4` Med | `0x5d0` High | `0x74c` Ultra |
|---|---|---|---|---|---|
| 0..6 | `0x634,0x638,0x63c,0x640,0x644,0x648,0x64c` | `0x684..0x69c` (+4) | `0x314..0x32c` (+4) | `0x4f4..0x50c` (+4) | `0x3b4..0x3cc` (+4) |
| 7..11 | `0x61c,0x620,0x624,0x628,0x62c` | `0x66c..0x67c` (+4) | `0x2fc..0x30c` (+4) | `0x4dc..0x4ec` (+4) | `0x39c..0x3ac` (+4) |
| 12..17 | `0x650,0x654,0x658,0x65c,0x660,0x664` | `0x6a0..0x6b4` (+4) | `0x330..0x344` (+4) | `0x510..0x524` (+4) | `0x3d0..0x3e4` (+4) |

(`ebx` = 12 is the active mode assumed by every visual patch; JSON calls it "mode 12" because
`ebx=12`, preset index `13`.) Runtime preset values live in game data and were not read.

### 1.2 Quarter pairs: exact behavior

JSON patterns match the flat image byte-for-byte. Each mode-12 pair replaces the two
instructions at the mode-12 block only (identical shape for Low/Medium/Ultra with their own
field displacement and branch displacements; the High pair is written out here because it is
the shipped performance-preset pair):

`Shadows quarter (01.004): High (mode 12)` — offset `0x1b46e06`
- off: `498D9610050000833A000F89B4000000E9DF000000`
  = `lea rdx,[r14+0x510]; cmp [rdx],0; jns 0x1b46eca; jmp 0x1b46efa`
- on: `418B9610050000C1FA020F88E4000000E9E8000000`
  = `mov edx,[r14+0x510]; sar edx,2; js 0x1b46efa; jmp 0x1b46f03` (the `cmovns ecx,edx` at
  `0x1b46f03`)

`Shadows quarter (01.004): High (fallback)` — offset `0x1b46efa`
- off: `8B11B90004000085D20F49CA` = `mov edx,[rcx]; mov ecx,0x400; test edx,edx; cmovns ecx,edx`
- on: `8B1131C9B501C1FA020F49CA` = `mov edx,[rcx]; xor ecx,ecx; mov ch,1; sar edx,2; cmovns ecx,edx`
  (`mov ch,1` → `ecx=0x100`; `sar` before `cmovns` so the stored value is `base>>2`)

Pair defaults in the patched fallback (`mov ecx,imm` → `xor ecx,ecx; mov ch/cl`):
Low `0x100→0x40` (`b1 40`), Medium `0x200→0x80` (`b1 80`), High `0x400→0x100` (`b5 01`),
Ultra `0x800→0x200` (`b5 02`).

Net patched semantics per group (all four pairs): `slot = v>>2` when `v=[preset+field] >= 0`;
if `v<0`, `slot = base>>2` when `base=[preset+fallback] >= 0`; else the quartered default;
`>>` is `sar` (floor for negatives, but a negative shifted result routes to fallback).
Enabled pairs today: **only** `ufc6-visual-01.004.performance.json` has the High pair ON;
`ufc6-visual-01.004.json` and `.quality08.json` have all 8 shadow-quarter mods OFF.

### 1.3 What the slots actually feed (static consumer evidence)

- `0x79fbba0` (frame/view setup) reads from a settings object `r13` and builds a 0x34-byte
  stack struct (`[rbp-0x68]..[rbp-0x34]`), then calls `0x7591100`:
  - `0x79fc2ed: mov ecx,[r13+0x4b0]` → param `+0x1c`
  - `0x79fc37e: mov ecx,[r13+0x474]` → param `+0x14`
  - `0x79fc388: mov ecx,[r13+0x6d8]` → param `+0x18` (neighbour field, **not** slot `0x6d4`)
  - `0x79fc394: vmovss xmm0,[r13+0x6e4]` → param `+0x30` (float neighbour)
  - `0x79fc3f9: mov eax,[r13+0x74c]` → param `+0x20`
  - `0x79fc3f1: call 0x75910b0(r13)` → param `+0x24`
  - `0x79fc44e: call 0x7591100(obj, rsi, &struct)`
- `0x75910b0` (pure arithmetic; `0x75910b0..0x75910fc`):
  `min( max( max(a0x1b0, a0x70, a0x104), max(a0x88, a0x130) ), int( float([r+0x4b0]) * 0.5f ) )`
  (`vmulss` constant at `0x94d1074` = `0.5f`). For default `0x4b0=0x100` the cap is **128**;
  quartered `0x40` → cap **32**.
- `0x7591100` (constructor; allocates 0x534e0 bytes at `0x759135b`, stores `[obj+0x50]=[param+0x20]`
  = slot `0x74c`, `[obj+0x4c]=eax`, `[obj+0x6c]=0x75910b0 result`):
  - `r13 = ceil(sqrt(slot 0x474))` (`vcvttss2si` at `0x759120a`, `r13*r13 < v → ++` at
    `0x7591216..0x7591218`); default `0x100` → 16. If byte `[r+0x7ba] != 0`, round up to
    next power of two (`dec/or-shift/inc` at `0x7591220..0x759124a`).
  - `r14 = [r+0x6d8]`, next-pow2 when `[r+0x7ba]` and not already pow2 (`blsr` test at
    `0x75911bb`).
  - if `r13*r14 < slot 0x74c` (default `0x800`=2048): `r13 = ceil_pow2(floor((slot74c-1)/r14))`
    (`0x759124d..0x75912a1`).
  - `eax = ceil( float(r13*r13) * ratio )` (`0x75912f9..0x7591358`), where
    `ratio = (r14 / min(slot 0x4b0, r14))²` if `slot 0x4b0 != 0`, else `1.0`; if byte
    `[param+0x10]` (`[r+0x8af]` when `[r+0x88a]==1`, else 0) is 0, `eax = 0x7e` (126).
  - This is the tiled shadow-mask/cache allocator (object carries 0x51c40/0x52868/0x53460
    sub-structures; the shadow resolve shader works on 8×8 tiles). So `0x474` is a **square
    cell/tile budget** (ceil-sqrt), `0x4b0` a **cap/ratio denominator** (0.5× scale in
    `0x75910b0`), `0x74c` a **2048 cell-grid cap**, `[+0x6d8]` a normalisation factor.
- `0x5d0`: only observed as a block-copy source: `0x79fc77f: lea rsi,[r13+0x5d0]`, `rdi=[r12+0xa60]`,
  `call 0x3b72e20` (0x580-byte block; other copies `[+0x50]→[+0x4e0]`, `[+0xb50]→[+0xfe0]`,
  `[+0x10d0]→[+0x1560]`, `[+0x1650]→[+0x1ae0]` in `0x79fc600`). No scalar read of `[settings+0x5d0]`
  was located in `0x79fbba0`/`0x75910b0`/`0x7591100`; no scalar read of `[settings+0x6d4]` was
  located at all in this pass (whole-image displacement scans are dominated by other structs).
- Therefore: the values are proven to be shadow-subsystem quality/budget parameters (tile
  budget/caps/ratio for the mask resolver, plus two fields consumed outside these functions).
  Interpreting `0x4b0/0x6d4/0x5d0/0x74c` as Low/Medium/High/Ultra shadow-map resolution tiers
  (docs: "shadow maps at 1/4 linear, area 1/16") is the repo's documented interpretation; it
  is **consistent** with defaults 256/512/1024/2048 and quarter semantics but is not proven
  from static code in this pass. Do not patch `0x474` as if it were a resolution tier: its
  consumer is `ceil_sqrt` tile-budget arithmetic.

---

## 2. (b) `0df40019f205c72d` current shipped shader

### 2.1 Identity (verified)

| File | Size | MD5 | SHA-256 |
|---|---:|---|---|
| `shaders/0df40019f205c72d_iface_c7669257422fe537.spv` | 66,228 | `a1e613e434c308b4b79989ef2d169a34` | `2d0cf45e3e368b348cc7712110a74169acd987cbbc0ffa3c8ba88f64ab3fcf74` |
| `shaders/0df40019f205c72d_iface_c7669257422fe537.meta` | 147 | — | `adf17da108c11777a7c299adcf8d6341e8d274e1772f1cb8e87cd3a6ab5dc8b6` |

- Recompiled `<LAB>/study17/0df40019f205c72d_v2.comp` with
  `glslang.exe --target-env vulkan1.3 -V -S comp` → 66,228 B, MD5 `a1e613e434c308b4b79989ef2d169a34`
  → **bit-identical to shipped** (temp output `<W>/v2_recomp.spv`).
- Meta: `required_subgroup=64`, `features=bda,float_controls_f32`, comment "REWRITE: native
  64x1x1 wave64 (1 guest lane/thread, halves VGPRs, removes T[3][2] array)".
- Documentation drift: `docs/COLOR-SHADER-AUDIT.md` §3/table still describes the earlier
  71,856 B / `6798046e…` testing3 build; `docs/REPLACEMENT-INTEGRITY.md:119` already lists the
  v2 compile (`a1e613e4…`, 66228) as the lab candidate. On disk the v2 is what ships.
- Earlier lab variant: `<LAB>/study5/0df40019f205c72d_track.comp` compiles (per docs, not
  re-run here) to 82,500 B / `a24f24…`; v2 header lists its changes: native 64-thread
  workgroup (one guest lane/pixel/thread, 2 warps/CTA), cooperative shared staging of
  `s_sh[23]`/`s_kcfg[3]` and `kc4[127]` (2,168 B shared vs 2,304 B), streaming weight loads,
  functum predicate before loop.

### 2.2 Shipped v2 SPIR-V facts (parsed with `<W>/spvdis.py`; dump `<W>/shipped_v2.spvasm`)

- `OpEntryPoint GLCompute %4 "main"`; `OpExecutionMode %4 LocalSize 64 1 1`;
  `OpExecutionMode %4 SignedZeroInfNanPreserve 32`.
- Capabilities: `Shader(1)`, `GroupNonUniform(61)`, `GroupNonUniformVote(62)`,
  `GroupNonUniformShuffle(65)`, `SignedZeroInfNanPreserve(4466)`,
  `PhysicalStorageBufferAddresses(5347)`; extension `SPV_KHR_float_controls`;
  `OpMemoryModel 5348 1` (`PhysicalStorageBuffer64`, `GLSL450`).
- Interface (from source + decorations): `push_constant` 32 dwords (`vsharp`), set 0
  `b0` `buffers[10]` SSBO, `b3` `image_3[2]` (`texture2D`), `b24` `image_24[1]` (`texture2D`),
  `b49` `samplers[1]` (`samplerShadow`). Interface is unchanged by all candidates below.
- Opcode counts (shipped baseline): 4186 static instructions; `OpLoad` 924, `OpStore` 443,
  `OpExtInst` 178 (`GLSL.std.450`), `OpControlBarrier` 5, `OpMemoryBarrier` 1,
  `OpAtomicIAdd` 1, `OpAtomicOr` 1 (dirty-track mark), `OpImageDrefGather` 2 (static: fast +
  fallback path), `OpImageFetch` 2 (depth `image_3[0]`, normal/material `image_3[1]`),
  `OpSampledImage` 2, `OpGroupNonUniformAll` 2, `OpGroupNonUniformAny` 2,
  `OpGroupNonUniformShuffleXor` 2 (masks 1 and 2), no ballot/quad/clustered ops,
  no `OpDPdx*`, no trig/noise, no `OpImageWrite`.

### 2.3 What it computes (source `study17/..._v2.comp`, validated against SPIR-V)

- One workgroup = 64 threads = one 8×8 pixel tile (`t = gl_LocalInvocationIndex`, pixel
  `(px,py) = (tile.tx<<3 + (t&7), tile.ty<<3 + (t>>3))`). Tile comes from `b1` tile list +
  `b2`/`b3` counts; depth `image_3[0]`, normal+material `image_3[1]`.
- Early outs: wave `subgroupAny(!outP)` (depth ≥ FLT_MIN and inside `cb[64]/cb[65]`); if no
  lane is in, return without writing. Else view position P from `cb[0..15]` inverse-projection
  rows and `1/depth`; normal is octahedral xy + reconstructed z, rotated by a per-material 3×3
  row selected by `min(2*cvt(3*n.w+0.5) + (n.z>0.5), 5)` from material-frame rows at
  `(178+3*m)*stride` (`vsharp.w[3]`).
- Per tile light loop (`count = b2[tile]`, stride `cb[27]`): `d2 = |L−P|²`; `ri = inversesqrt(d2)`;
  `a1 = L7 + d2` (`L7 = light dword 7`, float); `a2 = Lp.w·d2`; `rcpd = 1/max(1e-4, a1)`;
  `fall = clamp(1 − a2², 0, 1)`; `cone = clamp(s20·dot(Ld,l)+s21, 0, 1)`;
  `atten = (fall·fall)·rcpd·cone²`; `lit = atten >= FLT_MIN`; wave vote
  `subgroupAny(lit)`; if none, skip PCF.
- Staging (v2): once per workgroup `.kc4[0..126]` = `cb[68..575]` copied to shared (508
  floats; actually the kernel table is `cb[68..547)` + configs `548..557`); per light
  `s_sh[23]` = shadow block (208 B: 4×4 matrix rows `0..15`, strength `19`, cone `20/21`,
  depth `22/23`, atlas offset `24/25`, atlas scale `50/51`), `s_kcfg[0..2]` = kernel config
  `(N, tbl0, R)` at `cb[548+4*ks]`, `ks = bitfieldExtract(light.dword8, 13, 1)`.
- PCF (for `lit` lanes; `half = (N-1)>>1`):
  - `su = cb[20]*(s21*ux + s19) - 0.5`, `sv = cb[20]*(s22*vy + s20) - 0.5`,
    `a=fract(su)`, `b=fract(sv)` (clamped 0.99999994), `iu=floor(su)-half`,
    `iv=floor(sv)-half`, `u0 = cb[22]*(iu+1)`, `vv0 = cb[22]*(iv+1)`, `step = 2*cb[22]`.
  - Nested `oy`/`ox` loops step 2 → `(N/2)*(N/2)` iterations, **one `textureGather`
    (`OpImageDrefGather`, 4 depth compares) per iteration** → `N²` compare texels per pixel
    per light (N=4 → 4 gathers/16 texels; N=6 → 9/36; N=8 → 16/64). Window covers `N×N`
    shadow-map texels centred on texel `(floor(su), floor(sv))`; **PCF radius = N/2 texels**;
    tap spacing = 2 texels.
  - Per gather: 4 shared `uvec4` kernel-weight loads (16 floats) from `kc4[k], kc4[k+1],
    kc4[k+R], kc4[k+R+1]`; bilinear factors `wa=b*oma, wb=a*b, wc=a*omb, wd=oma*omb` weight
    each 4-float vector (dot of 4 FMAs) and multiply the 4 compare results `g.x,g.y,g.z,g.w`;
    accumulate (select on `lit`). "fast" path uses the shared `kc4`, fallback path reads the
    same weights from global `b0` (`cb` guarded loads) if the kernel exceeds `kc4[126]`.
    Text: 16 FMA per gather; per-tap loop body in SPIR-V = **156 instructions / 1 gather**
    (measured in `<W>/shipped_v2.spvasm` loop 2808..2963: 67 Load, 26 AccessChain, 16 ExtInst,
    16 stores/selects/address ops).
  - `s0 = clamp(max(0,sum), 0, 1)`; `sh = lit_in ? s0 : 1` where
    `lit_in = lit && (1 >= max(max(1-zw, |ux|), |vy|))` (frustum test);
    `g1 = 1 + s_sh[16]*(sh-1)` (strength = block field 19);
    `f = lit ? 1 + cone2*(g1-1) : 1` → `f = 1 - cone²·strength·(1-PCF)`.
  - **No rotation, no blue-noise/dither/offset, no temporal jitter, no denoise**: purely
    deterministic N×N PCF with game-provided weights; no `textureLod`, no explicit filter
    control (hardware `textureGather(sampler2DShadow)` / `OpImageDrefGather` with the
    game's compare sampler).
- Per-light output: votes `subgroupAll(f<0.01)` (drop) and `subgroupAll(f>0.99)` (record
  `slot=0x3fffff` = no mask); else thread 0 `atomicAdd(b6[1])` allocates a mask slot (if
  `slot<<4 + 16 <= cb[558]`), quantises `f` to `round(255f)` and packs 16 dwords into `b7`
  using `ShuffleXor(1)`/`ShuffleXor(2)` on 4-lane quads; record `slot | light<<22` into `b8`
  (`b9` = count). Dirty-track marks (`markStore` → one `OpAtomicOr`) cover b6/b7/b8/b9.

### 2.4 Quality levers and expected GPU cost

| Lever | Mechanism | Cost | Status |
|---|---|---|---|
| Shadow-map/slot resolution (`eboot` slots) | shadow-atlas raster + texel footprint; **does not change** `0df40019` tap count or instruction path | shadow-atlas draws (emulator side); `0df40019` roughly flat | full values shipped in 0.7/0.8; quartered only in 0.5 |
| Kernel size N | game `cb[548+4*ks]`; `(N/2)²` gathers, N² compares | quadratic: N=4→4 gathers, 6→9, 8→16 | data-driven; not shader-editable without new weights |
| Kernel select `ks` (bit 13 of light dword 8) | selects config 0 vs 1 (`cb[548..550]` vs `552..554`) | unknown until cb values are dumped | candidate `ks1`/`ks0` (diagnostic only) |
| Gather oversampling | extra gathers per tap using the same 16 weights, averaged | per-tap gathers 1→2 or 4 | candidates `pcf2x` (Δu=+1 texel), `pcf2diag` (Δu=Δv=+1), `pcf4` (2×2) |
| Wider/softer kernel | needs larger N or extra outer taps with their own weights; table has no extra rows | ≥ (N+2)² compares | not built; would need a weight synthesis or larger kernel table |
| Filtering | `samplerShadow` state + hardware DrefGather; shader cannot change filter mode | n/a | none |

Candidate SPV stats (all compiled clean with glslang 16.7.0, interface delta = none vs
baseline: same decorations/caps/entry/LocalSize/shared, `shader_ab.py validate` → `RESULT:
OK` with the shipped meta; all in `<W>`):

| Candidate | Source edit | SPV (`<W>/`) | Size (B) | MD5 | SHA-256 | Static loop body | Gathers/tap (dynamic) |
|---|---|---|---:|---|---|---|---|
| baseline | shipped | `<REPO>/shaders/…spv` | 66228 | `a1e613e4…` | `2d0cf45e…` | 156 insn / 1 gather | 1 |
| `pcf2x` | `0.5*(G(uu,vv)+G(uu+c22,vv))` | `v_pcf2x.spv` | 66748 | `2fbe269e36aef94d6727506390b13c31` | `4325e7ac…` | 170 insn / 2 gathers | 2 (support +1 texel in u → softer/smoother penumbra) |
| `pcf2diag` | `0.5*(G(uu,vv)+G(uu+c22,vv+c22))` | `v_pcf2diag.spv` | 66820 | `d79d54b433d197b1e884036e48c34c2d` | `47d06cb7…` | 172 insn / 2 gathers | 2 (support +1 texel both axes) |
| `pcf4` | `0.25*(G(0,0)+G(1,0)+G(0,1)+G(1,1))` in texels | `v_pcf4.spv` | 67796 | `12b8ec66d34e5281b4d0b88abc38e5e2` | `c30f1bcb…` | 198 insn / 4 gathers | 4 (support +1 texel both axes, densest) |
| `ks1` | `ks = 1u` (kernel config 1) | `v_ks1.spv` | 65764 | `858fbb195201b58f98c05b196d9f89d8` | `c8bfe147…` | same as base | unknown data; **do not run blind** |
| `ks0` | `ks = 0u` (config 0, control) | `v_ks0.spv` | 65764 | `24ad94af247bedc6c72804318a73e724` | `99a8637c…` | same as base | control |

Source copies: `<W>/0df40019_v2_{pcf2x,pcf2diag,pcf4,ks1,ks0}.comp` (only the `TAP` first
gather line or `ks` expression differs from `study17/0df40019f205c72d_v2.comp`). Prepared
temp A/B dirs: `<W>/ab_{pcf2x,pcf2diag,pcf4,ks1}/shader-replace/` (candidate installed as
`0df40019f205c72d_iface_c7669257422fe537.spv` next to the shipped meta, plus `manifest.json`,
`backup/`, `rollback.ps1`; `<REPO>/shaders` untouched — verified hash unchanged).

Cost estimate (explicitly an estimate, not measured):
- `0df40019` baseline is reported at *1.8–3.2 ms/f* on the lab dev GPU (RTX 3090, pre-v2
  build; `docs/COLOR-SHADER-AUDIT.md` §3, `<LAB>/SHADER_STUDY_BRIEF.md` and lab notes; v2 has
  68 vs 114 regs and 2,200 B vs 2,304 B shared). No AMD RX 5700 XT per-shader ms exists in the repo.
- Inside the PCF loop, 2x variants keep the same 16 weight FMAs and 4 shared loads but double
  the `OpImageDrefGather` count (+16 / +14 ALU ops per tap); 4x quadruples gathers (+4x
  compare-texel throughput, +42 ALU ops/tap). If the PCF gather/LSU path dominates this
  dispatch (the lab note says it does: 16 kernel loads + 2 gathers vs the translation, and v2
  already removed the global weight loads), expect roughly **+40–80 % of the PCF part** for
  2x and **+150–250 %** for 4x, weighted by the fraction of lit pixels/lights (N=4: 4 gathers,
  N=6: 9). At full shadows + interval 1 this is spent every frame (the shader runs regardless
  of `KYTY_SHADOW_INTERVAL`; interval only skips the shadow-atlas draws).
- `ks1` would change N if config 1 differs; if config 1 were N=8 vs N=4, gathers go 4→16
  (~4x loop). If `s_kcfg[0]==0` the PCF sum is 0, `sh=0`, and **all lit pixels go fully
  shadowed** — that is why `ks1` must not be installed before confirming `cb[552..554]`.

---

## 3. (c) Full-res + interval 1 vs selective upgrade

### 3.1 What is actually shipped today (verified)

- `ufc6-visual-01.004.json` SHA-256 `b24e6a42…` (equals CHANGELOG "current"): ON mods =
  Dynamic resolution off, No film grain, Render scale retarget(0.5 via global), No crowd,
  Real-time pace v3, Render scale 0.7. **No `Shadows quarter` mod ON** → all five slot stores
  run unpatched (full/default values). `ufc6-visual-01.004.quality08.json` likewise; only
  `ufc6-visual-01.004.performance.json` has the High quarter pair ON (with render scale 0.5).
- `jogar.ps1:218`, `precarregar-cache.ps1:188`, `tools/ufcprofile.py:83`,
  `profiles/default-07.ufcprofile.json:67` = `KYTY_SHADOW_INTERVAL=1`;
  `profiles/fast-05.ufcprofile.json:67` = `2`.
- CHANGELOG line 14 says "High quarter shadows + `KYTY_SHADOW_INTERVAL=1`" — contradicts the
  actual default JSON (no quarter ON); README:63 / COMMUNITY_POSTS:47 / UX-GUIDE:362 say
  "full shadows + interval 1", matching the files.
- `KYTY_SHADOW_INTERVAL` implementation (`source clone
  src/graphics/host_gpu/renderer/renderDraw.cpp:7010-7046`, `SkipShadowAtlasDraw`): skips
  draws whose RT mask is 0, depth write enabled, depth target ≥4096×4096 when
  `frame % interval != 0`; `interval==1` never skips; `interval==0` skips all. So it is an
  emulator-side cadence on the depth-only shadow-atlas draws, not a game-shadow update tick.

### 3.2 Recorded measurements (cited from docs; none new)

| Run | Config | fps (tutorial HUD, interval 24) | Notes |
|---|---|---|---|
| FIDELITY-AB `base` | shadows off (`INTERVAL=0`) | 52.20 | cold cache |
| FIDELITY-AB `postfx` | +5 post-fx, shadows off | 52.90 | shadows-off reference |
| FIDELITY-AB `shhigh_i1` | post-fx + **High quarter** (`0x5d0: 0x400→0x100`), **interval 1** | 49.00 | −3.9 vs `postfx`; intro also −3.8 → drift-suspect |
| FIDELITY-AB `shhigh_i2` | post-fx + High quarter, **interval 2** | 56.00 | −1.7 vs warm `base2`; pooled −1.6..−2.45 |
| FIDELITY-AB `base2` | shadows off, warm cache | 57.70 | warm baseline |
| CHANGELOG final | **full shadows** (no quarter), **interval 1** | ~55.4–56.0 | vs 57.7–57.9 warm baseline ≈ −1.7..−2.5 |

Caveat from `docs/FIDELITY-AB.md`: the identical baseline moved 52.2 → 57.7 across runs, so
all deltas are within host/cache drift; no clean A/B of quarter-vs-full at fixed interval was
ever recorded in the repo.

### 3.3 Evaluation

- **Full+i1 vs quarter+i2**: measured totals coincide (~−2 fps vs warm no-shadow baseline).
  `full+i1` has no 2-frame shadow stepping/lag and sharper shadow texels; so the current
  default is the better quality/cadence point at equal measured cost. Keep it.
- **Slot quarter at interval 1** (e.g. existing High-quarter pair with `INTERVAL=1`): expected
  to save *only* shadow-atlas raster/depth bandwidth; it cannot reduce `0df40019` cost (tap
  count unchanged) and the only recorded interval-1 quartered run was *worse* than post-fx
  only (drift caveat). No proven win; not recommended as a "free" fps lever.
- **`0x400→0x800` (High ×2)**: 4× shadow-map texels per High-tier light. Since the whole
  shadow system costs ~2 fps (~0.7 ms/f) at full resolution, doubling texel count may add a
  visible fraction of that (estimate, unmeasured: order 0.3–1.5 ms/f on the shadow-atlas
  draws; `0df40019` itself flat). It can only help if High-tier shadow edges are visibly
  under-resolved today; otherwise it is pure cost. Treat as opt-in experiment (`H2X`).
- **`0x400→0x200` (High ÷2)**: intermediate between quarter (0x100) and full (0x400). If an
  fps-priority user still wants interval-1 cadence, `H200` is the selective test (expect
  softer edges vs full; no proof it beats interval 2). For the shipped performance preset,
  High-quarter + interval 2 already exists.
- **PCF kernel (`pcf2x`/`pcf2diag`/`pcf4`/`ks1`)**: only changes penumbra smoothness/softness,
  not shadow-map blockiness. It multiplies the `0df40019` PCF loop gathers (2x / 4x) every
  frame; that is the most expensive lever per unit visible change and is not bit-exact (it is
  a deliberate visual change). Only worth A/B if shadow penumbra banding is the complaint and
  GPU headroom exists. `ks1` is diagnostic-only until kernel config 1 is dumped.
- **What not to touch**: `0x474` (unlabeled slot) is a tile-budget input to `0x7591100`
  (ceil-sqrt/pow2/caps); no JSON patch exists and none should be made blindly. `0x6d4` has no
  located consumer.

**Recommendation**: keep the shipped default (`ufc6-visual-01.004.json` full slots,
`KYTY_SHADOW_INTERVAL=1`) as the quality/performance optimum for normal play. Do not promote
`H2X` or PCF oversampling without an A/B that shows a visible gain for ≤ ~0.3 ms/f. Use
`H200`/`High quarter` only as performance-preset levers, and prefer `INTERVAL=2` before
degrading the 0.7 default.

---

## 4. (d) Concrete candidates

### 4.1 Eboot slot patch candidates (JSON memory entries)

All patterns were applied to a copy of the flat image in memory and disassembled with
Capstone: decoded instructions and branch targets are exact (`<W>/candidates_shadow_slots.json`
holds the same entries). They only transform the configured value (mode-12 field) and the
fallback default; they assume the active preset is mode 12 (`ebx=12`), like the existing JSON
patches. Do not enable together with the existing High quarter pair (same bytes).

`Shadows High double (01.004 mode 12)` — offset `0x1b46e06`
- off: `498D9610050000833A000F89B4000000E9DF000000`
- on:  `418B9610050000D1E2900F88E4000000E9E8000000`
  (`mov edx,[r14+0x510]; shl edx,1; nop; js 0x1b46efa; jmp 0x1b46f03`)

`Shadows High double (01.004 fallback)` — offset `0x1b46efa`
- off: `8B11B90004000085D20F49CA`
- on:  `8B1131C9B508D1E2900F49CA`
  (`mov edx,[rcx]; xor ecx,ecx; mov ch,8; shl edx,1; nop; cmovns ecx,edx`; default 0x800)

`Shadows High half (01.004 mode 12)` — offset `0x1b46e06`
- off: `498D9610050000833A000F89B4000000E9DF000000`
- on:  `418B9610050000D1FA900F88E4000000E9E8000000`
  (`mov edx,[r14+0x510]; sar edx,1; nop; js 0x1b46efa; jmp 0x1b46f03`)

`Shadows High half (01.004 fallback)` — offset `0x1b46efa`
- off: `8B11B90004000085D20F49CA`
- on:  `8B1131C9B502D1FA900F49CA`
  (`mov edx,[rcx]; xor ecx,ecx; mov ch,2; sar edx,1; nop; cmovns ecx,edx`; default 0x200)

Caveats: (i) if the preset field is negative the fallback base `[preset+0x4d8]` is doubled/halved
too (and default `0x800`/`0x200` applies only if that base is negative); (ii) if the field is
positive but its `<<1` overflows to negative (≥0x40000000, implausible for a resolution value)
the doubled mode-12 patch routes to fallback; (iii) analogous substitutions exist for
Low/Medium/Ultra at `0x1b46ad4/0x1b46bc8`, `0x1b46c6d/0x1b46d61`, `0x1b46f9f/0x1b47093` but
were not built here.

### 4.2 Shader candidates (compiled SPVs in `<W>`, prep dirs in `<W>/ab_*`)

Use `python tools/shader_ab.py prepare --hash 0df40019f205c72d --iface c7669257422fe537
--candidate <W>/v_<name>.spv --workdir <W>/ab_<name> --copy` (done). Run the candidate with a
temp `jogar-ab.ps1` copy outside `<REPO>` whose only changes are `$root` and
`$env:KYTY_SHADER_REPLACE = '<W>/ab_<name>/shader-replace'` (Option A in `tools/shader_ab.py
plan --hash 0df40019f205c72d`; note the plan's Option-B example still shows stale
`KYTY_FSR_SHARPNESS=1.0` — do not copy that). Confirm `Select-String -Path <candidate.log>
-Pattern 'shader-replace: 0df40019f205c72d'` (also `replacements=shaders(45/45)`).

| ID | What changes | Expected visual | Expected cost | Risk |
|---|---|---|---|---|
| `S2x` | `pcf2x`: 2 gathers/tap, +1 texel in u | smoother/softer horizontal PCF transition | ~+40–80 % of PCF time (est.) | non-bit-exact by design; not harvested by pcfbench |
| `S2d` | `pcf2diag`: 2 gathers/tap, +1 texel u,v | softens penumbra in both axes | same as above | same |
| `S4` | `pcf4`: 4 gathers/tap 2×2 | smoothest/softest; strongest anti-banding | ~+150–250 % of PCF time (est.) | same, heaviest |
| `K1` | `ks1`: force kernel config 1 | unknown (depends on `cb[552..554]`) | unknown (N may rise) | **blocked** until cb[548..557] values are known: if config 1 has N=0, lit pixels become fully shadowed |
| `K0` | `ks0` control | equals lights with bit13=0 | same as base | diagnostic only |

### 4.3 A/B matrix (all with `KYTY_SHADOW_INTERVAL=1`, shipped env; baseline = shipped JSON + shipped shader)

| Run | Visual JSON | Shader | Isolates |
|---|---|---|---|
| `B0` | shipped `ufc6-visual-01.004.json` | shipped v2 | baseline (full + i1) |
| `Q1` | + existing `High (mode 12)/(fallback)` quarter pair ON | shipped v2 | slot ÷4 cost & softness (the old quarter at interval 1) |
| `H2X` | + High double pair (4.1) | shipped v2 | slot ×2 quality gain / cost |
| `H200` | + High half pair (4.1) | shipped v2 | slot ÷2 mid-point |
| `S2d` / `S2x` / `S4` | shipped | `v_pcf2diag` / `v_pcf2x` / `v_pcf4` | PCF gather smoothness vs cost |
| `K1`/`K0` | shipped | `v_ks1` / `v_ks0` | kernel-config selection (only after a `cb` dump) |
| optional `B0-i2` | shipped | shipped v2 | interval 2 cadence cost on full slots |

Each run: prewarm cache once if shader set changed (`precarregar-cache.ps1 -Quality 0.7`),
≥45 s fixed-camera fight window in addition to the tutorial route; screenshots/stills at the
same timestamps; keep baseline and candidate env identical (Option A copy).

Pass criteria (all must hold to promote):
1. **Loads**: `shader-replace: 0df40019f205c72d …` present for the candidate (no `kept:` for
   this hash); `portability: … replacements=shaders(45/45)`; with
   `KYTY_DEBUG_LOG_COMPUTE_CREATE=1` confirm the 64-lane dispatch (`wave 64`) once.
2. **Zero errors**: 0 `Error` / `Fatal` / `materialize-failed` / device-loss / patch-apply
   failures; `Successfully applied cheat:` lines list exactly the expected extra mods in the
   JSON runs; `Shadows: rendering the shadow atlas on one frame in 1` printed for interval 1.
3. **Visual**: same fixture; stills + 6-frame bursts in menu, fighter select and fight
   (ground shadows of limbs/torso, hair shadow, shadow edges against bright ground):
   - `Q1/H200`: no new acne/peter-panning/leaks; accept only softer edges; if edge
     blockiness is obvious at 1440/1080, do not use on default preset.
   - `H2X`: sharper shadow-edge texels than `B0` visible in close-ups; no banding/tile seams;
     if no visible improvement over `B0`, reject (pure cost).
   - `S2x/S2d/S4`: smoother penumbra / less stair-stepping on shadow edges; no change to
     hair/skin/OIT or jitter/flicker; no halo or dark/bright bias (weights normalised by
     averaging; `0.5`/`0.25` constants already exist in the module).
4. **FPS**: median fps and `gpu-busy` from `tools/bench.py`/`shader_ab.py compare` on identical
   steady windows; host drift in the repo has been ±3 fps, so require interleaved A/B pairs
   (A/B/B/A) or ≥3 repeats. Keep default: reject a candidate if median fps drops >1.0 fps or
   `gpu-busy` rises >0.3 ms/f without a clear visible gain; accept perf-only candidates only
   if ≥1.0 fps (or ≥0.3 ms/f) improvement is reproducible and visuals do not show blockier
   shadow edges beyond the intended tier. `H2X`/S* are quality-only: promote only on visible
   gain at neutral-or-better fps.
5. **Rollback**: JSON runs = remove the added mods; shader runs = temp `ab_*` dirs are already
   outside `<REPO>` (restore = run with shipped `shaders/`); `backup/`+`rollback.ps1` in each
   ab dir. No repo `shaders/` or JSON/script was changed in this pass.

---

## 5. Gaps / not verified

- Runtime values of the preset fields (`[preset+0x1c]` mode, `[preset+0x650/0x6a0/0x330/0x510/0x3d0]`,
  fallbacks, `[settings+0x6d8]`, `+0x6e4`, bytes `+0x7ba/+0x88a/+0x8af`) are unknown; defaults
  apply only when fields/base are negative.
- `0x5d0`/`0x6d4` scalar consumers were not located; engine names and atlas dimensions for
  the four named slots are inferred from the JSON labels + docs, not proven from code.
- `0x79fbba0`'s `r13` object has the same offsets as the `0xa21f798` runtime settings snapshot
  (`0x474/0x4b0/0x6d8/0x6e4/0x74c`), but its provenance (through `0x14e05b0`/`0x14e07c0`) was
  not traced to the singleton.
- No runtime A/B was run (no game launch by scope); all candidates are compiled/validated
  statically only (no pcfbench run for the oversample variants — they are intentionally
  non-bit-exact, so `pcfbench` cannot pass them).
- Kernel config values `cb[548..557]` (so whether `ks1` is larger/smaller/N=0) are unknown;
  `ks1` must stay blocked until dumped.
- `0df40019` AMD RX 5700 XT per-shader ms is not recorded anywhere in the repo; cost estimates
  above are relative and derived from static instruction/gather counts.


## Runtime adoption (2026-12-24)
- `v_pcf2x` adopted in shipped 0df40019 after smoke: loaded iface c7669257 subgroup 64, 0 Error/Fatal, clean fight screenshots; doubles PCF gathers for smoother shadow edges.
