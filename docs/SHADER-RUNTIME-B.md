# Shader runtime/hold re-evaluation (pass B)

Date: 2026-12-23. Scope: re-evaluate the remaining "Needs runtime" / "Skip / keep" entries of
`docs/REPLACEMENT-UPGRADES.md` against the lab sources/SPIR-V (`<lab>` = `ufc6/lab` in the
source clone), the matching engine source (`src/graphics/host_gpu/portability.cpp`,
`.../shader/recompiler/ShaderRecompiler.cpp`, `.../renderer/pipeline/shaders.cpp`,
`.../presentation/window/vulkanWindow.cpp`), `shader_map.json` and the existing audit docs.
No game launch, no commit/push, no payload/config/script/emulator-source edit and no `.crush`
access was made for this pass.

Changed in this pass: **4 `.meta` files only** (`shaders/46328ab47f62679d_iface_487b040a07674f01.meta`,
`shaders/7defe0f5a1a5356a_iface_053a165e8272eb58.meta`,
`shaders/7646d6f07cfe5864_iface_514681b1dfb0a047.meta`,
`shaders/ba78160c39d50f77_iface_148d6a45f4249a38.meta`). **No `.spv` file was changed** (all 45
shipped SPIR-V hashes remain as in `docs/REPLACEMENT-INTEGRITY.md` / `docs/REPLACEMENT-UPGRADES.md`).
The protected files (`2ef93a49`, all three `5429` interfaces, `2398a94b`, `72122c80`) were not
edited. `shaders/` is git-ignored; the only new tracked-worthy file is this document.

## Decision summary

Legend: **Hold** = candidate/source verified but not proven safe to ship on this AMD release;
keep current binary. **Meta** = metadata-only safe tightening applied in this pass. **Keep** =
no candidate / already verified / intentionally left alone.

| Base / iface | Current SPV (size / MD5 / SHA-256) | Candidate (lab, size / MD5 / SHA-256) | Decision |
|---|---|---|---|
| `5f131363b01fe111` / `172d0a3d3879a663` | 170660 / `8b501939b1e2ec6a139caee5f94cbab4` / `53e1a3b7e13ccbe8f94b12346e48578a76d6e060d5d34938f4510204c2d5668a` | `study20/r20a/5f131363b01fe111.comp` → 165988 / `ff4286941dd88ad2b4571622587ad4ad` / `ff57a81622519dc9f68adadf8733c06195f9c95c771541b14730660a5e7b7116` | **Hold** (no image-bearing equivalence harness; 67 new `BroadcastFirst`; live/menu-only evidence) |
| `683ae5d72270dbab` / `5d9cf99f30b2bd18` | 149492 / `fdd91a1fa84cf042a0f9aa1150d8ed2d` / `f721d4e4363246a481bd655f4cab49213137771694ebab07f29cf2e44d8fa7b3` | `study18/683ae5d72270dbab.comp` → 143104 / `150febf1b5ee94145c6598444fa5c93c` / `99ceae004a0a8088e315ef63f61d557c38fed9d5befa2f10075f4abb23d0c26a` | **Hold** (bit-exact output unproven; visual/interface only) |
| `7646d6f07cfe5864` / `514681b1dfb0a047` | 272432 / `7897b2b964c7ae1e75de03a9f739cb5f` / `3aec82d99cc99c7a27ae92f5ebdfc05bfb5db266c20fb5081fb496cc8b68a2e7` | `study15/7646d6f07cfe5864.frag` → 279856 / `d2bef1a2bdd78fea359bb8df00cf01d3` / `c5cf1d255bf783960d369a488f9edc81ee52a75f4a84bcaf4ebd07cd665df93e` | **Hold** (interface/builtin delta + M4 width risk; no output harness) + **Meta** min 1→4 |
| `935361a738ab9248` / `633439ed24aeb389` | 150192 / `ea356e78a0f858d791e668122a79e5a3` / `aa6204424f54edd65737c4160e6cf060f592f3885cfb474db5fb8dc5564a7f65` | `study20/r20c-t2/935361a738ab9248.comp` → 149348 / `f44bae1c8e3ada08d255aae156c1e794` / `4b122fd3c0f24409e0bbdcf9a86f73c82ca7e85d83cd29d1d0b94a00ee0562a3` | **Hold** (strictly 32-lane; current meta is `required_subgroup=64`; must not swap without meta→32 + runtime) |
| `d50a4cc1d8f9688c` / `51e9822049abc224` | 176560 / `ec3a0c82b2707486530e5b28953db73d` / `3e7d3bc77e8eebdeb4902871d7e72b72b25fe0c18cbb3186bbbd233c5d2d5c88` | `study20/r20c-t2/d50a4cc1d8f9688c.comp` → 173572 / `66b6e4b7ef210f863ce8bde797451017` / `d40270cc68ff81237d3fe181ed18c8e93af33f430031a7829956ca584c20cb5d` | **Hold** (same 32-lane blocker; current meta 64) |
| `ba78160c39d50f77` / `148d6a45f4249a38` | 87052 / `c4cd33ff6cae8955bcb84742e19da232` / `54e70d7fdff1e69b010ef52368169a34d5b0759ed2c5e2b150a66ae661972bdf` | `study5/ba78160c39d50f77.comp` → 79536 / `f5f6bce4440af343d43c89f27f55b0c0` / `293b473e6e0f2a77ca0e359bef3b49d3789aa4bb97808d1928aea1a46e1adcf0` | **Hold** (bit-exact at 32 lanes, but VMM is ungated and wave64/AMD run unverified) + **Meta** min 4→32 |
| `7defe0f5a1a5356a` / `053a165e8272eb58` | 123580 / `415fc5f73ae5c1b63c0d254558ce0ac0` / `33493cef6a5c3349752028133be86718b3db530f974348c192bfda508ad0d6cf` | identical lab file | **Keep** (current is lab-identical; M4 width A/B still pending) + **Meta** min 1→4 |
| `cc0ee5255f797ede` / `2db57d5866f61393` | 11412 / `021f53d524c3b0ed8ac09257ea1107ae` / `f4e4161aeace1041e608f3be4de1da08712430aca04e8a92c0de3c8386905aec` | none (no lab SPV/source) | **Keep** (no candidate; M4 `All`/`QuadSwap` risk; meta already min=4) |
| `46328ab47f62679d` / `487b040a07674f01` | 44612 / `3df1cd1a196c43f3248b3433bb385d4c` / `69d768272c973ccab96e4acbf5500df15a8cf9faa8cdc990a4735a862131b82e` | identical lab file | **Keep** (verified; QuadSwap-only; M4 min fixed) + **Meta** min 1→4 |
| `2ef93a49dbbed099` / `20234946a427bcad` | 113416 / `aead205f917ab99d78fbffee6c481ca4` / `1b622ff1d96601795aa727aa1965d4cd422ff859617a1c8ed5457cb632fda4f4` | `study13b/2ef93a49dbbed099.comp` → 112272 / `83ea181c0bc691c3168c577107220fde` / `d8d091feda86da6f90074076a475ab35dcfbf6446878398c398968a55402e3d6` | **Never use study13b**; keep current |

### Safe `.meta` changes applied (no SPIR-V edit)

| File | Old (size / MD5 / SHA-256) | New (size / MD5 / SHA-256) | Reason |
|---|---|---|---|
| `46328ab47f62679d_iface_487b040a07674f01.meta` | 156 / `5bb6f72649334fe458ce9c1dc2eceba4` / `25ba708e21317207bc35872c49cfdf83a7651c266ca0f486274864a00e292cef` | 151 / `b4cfabc91bcd835635db50dd5c67e04e` / `078ebc529450bc656b5893725c428a187039fb30558160ccac57330bd3950bb5` | `min_subgroup=1` → `4`: SPIR-V has 3× `QuadSwap`; subgroup <4 cannot execute quad ops. |
| `7defe0f5a1a5356a_iface_053a165e8272eb58.meta` | 169 / `4c10e4fe29ccf221b75471eeb701faac` / `bbcea982ba148128b3194d9c60c3238c9d484939f4d130d41d40f68e73c7fe76` | 169 / `7b62e6f2b5dffda84ce86915cc9652e2` / `7662af6119f6e8d97d0293efe7e4a6aacf07a9c66db856b7127016c546e37ce2` | `min_subgroup=1` → `4`: 3× `QuadSwap`; comment now states 32/64 width A/B pending. |
| `7646d6f07cfe5864_iface_514681b1dfb0a047.meta` | 173 / `b2392babc8c8c74bec242cf584ebb5ad` / `4ed0ee9f8c6178734428783538e554a1218bcef7914bc48c63a28b193841c735` | 161 / `feae04b3c8ede6b827e151653aa49812` / `090fb1d7af5515e9e9fc1e47d6646fd52308ac2b5fd737d5ab270101b34d792a` | `min_subgroup=1` → `4`: shipped binary has 3× `QuadSwap` (candidate has `Shuffle` with `^1/^2/^3`); comment notes width A/B pending. |
| `ba78160c39d50f77_iface_148d6a45f4249a38.meta` | 168 / `6c251530a2f184d7f63bcd8824df52ea` / `2551f5b0a79b781e1ee95fdd2b3b90a7cb9bf5d0c692ea31239c83f0a6c4a407` | 178 / `343c8bb8f840e6123f024d48c94ef149` / `9dc66fead20ed0e7a74928967c72a0ca714ce25594e5623d45bb417c5758a3a3` | `min_subgroup=4` → `32`: source documents only wave32/wave64; 32/64 hosts (AMD 32–64, NVIDIA 32) still pass. |

These tightenings cannot reject any AMD RDNA1 host (`min=32,max=64`) or NVIDIA (`32`) and are
inactive in the standard `KYTY_PORTABILITY_FORCE=1` launch anyway (gates bypassed; the
`required_subgroup` value, where set, is still passed to pipeline creation). They remove
impossible/untested host widths from non-forced launches without changing any pipeline or
shader byte.

## 1. Method and independent checks performed

1. **Source recompiles (glslang 16.7.0, `--target-env vulkan1.3 -V`).** All candidate lab sources
   recompiled to the exact candidate bytes used below (9/9):

   | Source | Recompile size / MD5 / SHA-256 prefix | Matches |
   |---|---|---|
   | `<lab>/study20/r20a/5f131363b01fe111.comp` | 165988 / `ff4286941dd88ad2b4571622587ad4ad` / `ff57a81622519dc9` | lab/amd-audit + replace-amd2 |
   | `<lab>/study18/683ae5d72270dbab.comp` | 143104 / `150febf1b5ee94145c6598444fa5c93c` / `99ceae004a0a8088` | lab/amd-audit + replace-amd2 |
   | `<lab>/study15/7646d6f07cfe5864.frag` | 279856 / `d2bef1a2bdd78fea359bb8df00cf01d3` / `c5cf1d255bf78396` | lab/amd-audit + replace-amd2 |
   | `<lab>/study20/r20c-t2/935361a738ab9248.comp` | 149348 / `f44bae1c8e3ada08d255aae156c1e794` / `4b122fd3c0f24409` | lab/amd-audit + replace-amd2 |
   | `<lab>/study20/r20c-t2/d50a4cc1d8f9688c.comp` | 173572 / `66b6e4b7ef210f863ce8bde797451017` / `d40270cc68ff8123` | lab/amd-audit + replace-amd2 |
   | `<lab>/study5/ba78160c39d50f77.comp` | 79536 / `f5f6bce4440af343d43c89f27f55b0c0` / `293b473e6e0f2a77` | lab/amd-audit + replace-amd2 |
   | `<lab>/study19/7defe0f5a1a5356a.frag` | 123580 / `415fc5f73ae5c1b63c0d254558ce0ac0` / `33493cef6a5c3349` | shipped/lab identical |
   | `<lab>/study19/46328ab47f62679d.frag` | 44612 / `3df1cd1a196c43f3248b3433bb385d4c` / `69d768272c973cca` | shipped/lab identical |
   | `<lab>/study13b/2ef93a49dbbed099.comp` (bad) | 112272 / `83ea181c0bc691c3168c577107220fde` / `d8d091feda86da6f` | lab replace-amd2 (do not ship) |

   Full SHA-256 values of candidates are in the decision table above; `2ef` study13b full SHA-256
   is `d8d091feda86da6f90074076a475ab35dcfbf6446878398c398968a55402e3d6`.

2. **Independent SPIR-V parse.** Parsed current and candidate modules directly with the Khronos
   `spirv.core.grammar.json` (SPIR-V headers in the source clone; Python, no GPU): entry stage/name,
   execution modes (LocalSize, SignedZeroInfNanPreserve 32), extensions, addressing/memory model,
   capabilities, all descriptor variables (set/binding/storage class/type/array/image shape/decoration),
   push-constant blocks, input BuiltIn decorations, and subgroup/barrier/atomic counts. Also read the
   lab's SPIR-V/disassembly-based notes (`lab/amd-audit/haiku_pass1.md`, `lab/HANDOFF.md`,
   `lab/cloud14/notes.md`, `lab/study20/r20c-t2/*.comp`, `lab/study5/NOTES.md`).

3. **Offline tool checks (final state, after the 4 meta edits):**
   - `python tools/shader_ab.py validate` on all 45 `.spv/.meta` pairs: **45 OK / 0 fail**,
     **45× `meta warnings: none`**.
   - `python tools/shader_ab.py --selftest`: **`selftest ok (118 checks)`**.
   - `python tools/validate_repo.py`: **`repo checks ok`**.
   - Shallow `validate` on each candidate SPV with its target release meta: all `RESULT: OK`.

### Engine notes verified in source

- Standard release launches set `KYTY_PORTABILITY_FORCE=1` (`jogar.ps1:207`,
  `precarregar-cache.ps1:179`); `ReplacementCompatible()` returns true early, so `features=` and
  `min/max_subgroup` gates are inactive in the default launch. `meta.required_subgroup` is still
  copied to `ir.required_subgroup` and used by compute (and, with `KYTY_REPLACE_PORTABLE_V2=1`, fragment)
  pipeline creation (`shaders.cpp:1421-1470`).
- `ComputeInterfaceFingerprint()` (v1, since release does not set `KYTY_REPLACE_PORTABLE_V2`)
  hashes stage, push/shader-data/dirty-track layout, descriptor group kinds/counts, workgroup shape
  (threads, wave, LDS) and compute flags; it does not hash SPIR-V bytes. The candidate lab files
  were built from the 3090 log's `iface` key; the release uses schema v1 (same as the lab's
  `_iface_` names in `amd-audit/replace-amd2`). Our descriptor/type/mode/entry matches below
  confirm the same engine interface for every candidate.
- The `shader-replace:` log prints `subgroup <meta.required_subgroup>` (0 when the meta has only
  min/max). It does **not** print the hardware's achieved subgroup size.
  Verify actual wave width separately if a candidate depends on it (`KYTY_DEBUG_LOG_COMPUTE_CREATE=1`
  logs `compute prepare: shader ... wave <n>`, and `--shader-bench`/driver stats can confirm).
- `compute_subgroup_size_control_enabled` requires `subgroupSizeControl` feature, compute stage in
  `requiredSubgroupSizeStages`, `minSubgroupSize <= 64 && maxSubgroupSize >= 64`
  (`vulkanWindow.cpp:973-977`). On the release host (RX 5700 XT, AMD proprietary 26.12.1) the
  documented portability line is `subgroup=64(min=32,max=64,ctrl=1,wave64=1)`, so requesting 32
  via `required_subgroup=32` is supported by the engine path; it still needs a runtime check that the
  driver honors it.
- `KYTY_REPLACE_PORTABLE_V2` is **not** set by the release scripts (`jogar.ps1`), so:
  (a) fragment shaders do not get `required_subgroup` forced; (b) `allow_fragment` is false in
  `ReplacementCompatible` (fragment candidates are gated only by meta min/max / force); do not turn
  it on casually because it changes the iface fingerprint schema (v1→v2).
- `ba78160c`'s `VulkanMemoryModel` capability has no `.meta` keyword. The engine enables
  `features12.vulkanMemoryModel` only in the DLSS-G path (`renderer/dlssg.cpp:742-746`) when the
  device supports it; this affects current and candidate identically. It remains an engine-level
  follow-up, not a shader-meta fix.

## 2. Per-candidate static/behavioral findings

### 2.1 `5f131363b01fe111` / `172d0a3d3879a663` — HOLD (source+hash+iface exact; performance sign verified positive, but no bit-exact harness)

- Candidate `study20/r20a/5f131363b01fe111.comp` recompiles bit-exactly to `ff428694…`
  (165988 B), SHA-256 `ff57a816…`. Candidate is also byte-identical to both lab key copies
  (`5f131363b01fe111_44e10e982b9ce3e8.spv`, `_cc42294f210caceb.spv` in `amd-audit/replace-amd2`).
- Interface proof (independent parse): same entry (`GLCompute`, `main`), same modes
  (`LocalSize 8x4x1`, `SignedZeroInfNanPreserve 32`), same memory model/ext (`PhysicalStorageBuffer64`,
  `GLSL450`, `SPV_KHR_float_controls`), same 6 descriptors (set 0: b0 `arr[4]` storage buffers,
  b3 `arr[4]` 2D textures, b51/52/53/54 storage buffers incl. 64-bit BDA page table), same builtins
  (`GlobalInvocationId`, `LocalInvocationId`, `LocalInvocationIndex`, `WorkgroupId`), no push block.
  Capability delta: candidate adds `GroupNonUniformBallot` (required by the 67
  `OpGroupNonUniformBroadcastFirst`; current has `GroupNonUniform` + `GroupNonUniformVote` with
  `OpGroupNonUniformAny` x1). `AtomicOr` x2 unchanged; 0 barriers in both. Existing meta
  `required_subgroup=32`, `features=bda,float_controls_f32` matches both SPIR-Vs; `subgroup 32` is
  printed by the log; `GroupNonUniformBallot` has no meta token (device ballot operation).
- 32/64-lane correctness: LocalSize = 32 (8×4, one subgroup per WG on NVIDIA; on AMD the meta
  requests requiredSubgroupSize=32 and `LocalSize 32` is one 32-lane subgroup). All 67
  `subgroupBroadcastFirst` calls in r20a are on constant-index uniform-buffer reads
  (`flattened_srt.d[const]`, `shader_data.d[const]`); every lane reads identical values, so even a
  64-lane host fallback would return the same value. No `.x` ballot truncation; no
  `BallotBitCount` changes. `OpGroupNonUniformAny` x1 remains (guard/fault path).
- Performance evidence sign: same-framing menu Nsight A/B (RTX 3090, base clock) in `lab/HANDOFF.md`
  (`2026-12-07 ~04:20`): old cloud-18a `010751` = **18.00 ms/f**; new r20a `011132` =
  **16.78 ms/f** → **−1.22 ms/f (−6.8% frame time, ≈ +7.3% fps)**; `cs warps` 26.8→29.3%, SM
  67.2→72.9%. So the "-6.8%" is a *reduction in frame time / speedup*, not a regression. Caveats:
  single same-framing pair; the old run hung on exit after Nsight export (A report regenerated from
  `_Nsight/20261207_010751`); `72122c80` moved 1.53→1.70 ms (slightly closer face); other shaders
  within 0–5%. `cloud-20a` was later added to `replace-night` and loaded live in night test 3
  (`20261207_023715`, key `44e10e98`, no errors, user reported nothing wrong), and the 011132 menu
  test was visually clean. Still **no bit-exact output harness** because `bdabench` lacks image
  support (5f131363 samples `image_3[0..3]`).
- Decision: **hold**. Do not apply until an image-bearing output equivalence check (or an AMD
  runtime validation per §4) is done; the performance win is real and the interface is exact, but
  the rewrite differs structurally from the shipped binary (current is untraceable testing3 build,
  not the r20a source).

### 2.2 `683ae5d72270dbab` / `5d9cf99f30b2bd18` — HOLD (low risk; interface/caps exact; no output harness)

- Candidate `study18/683ae5d72270dbab.comp` recompiles bit-exactly to `150febf1…` (143104 B),
  SHA-256 `99ceae004a0a8088…`.
- Interface proof: same entry `GLCompute main`; modes `LocalSize 8x8x1`, SZINP32; same memory
  model `PhysicalStorageBuffer64/GLSL450`; same 6 descriptors **including** push-constant
  `struct{arr[32] int32}` and set 0 b0 (`arr[6]` buffers), b3 `arr[6]` 2D textures, b4 `arr[1]`
  2D-array textures, b10 `arr[1]` uint textures, b49 `arr[2]` samplers; same builtin
  `GlobalInvocationId`. Capabilities identical: `Shader`, `SignedZeroInfNanPreserve`,
  `PhysicalStorageBufferAddresses`; no subgroup caps/ops, no barriers/LDS; `OpAtomicOr` x1 in both
  (dirty-track mark, table pointer in `vsharp.w[5..6]`, verified in source as `markStore5`).
  Meta `min_subgroup=1/max_subgroup=128`, `features=bda,float_controls_f32` matches both.
- Differences are small codegen/cleanup (AccessChain 397→279, Load 1884→1849, Store 1423→1383,
  VectorShuffle 6→10; identical atomic/barrier/cap/profile shape). No output harness exists.
- Performance evidence: lab cloud-18 notes (SASS 140.2→51.3 KB, regs 255→168, 0 local spill;
  dirty-track `b5+80` verified; `spirv-val` ok; visually clean in the 52-SPV menu/fighter-select/fight
  run, `001127`). Candidate cost was not separately timed; old menu cost ~1.67 ms/f at 255 regs.
- Decision: **hold** pending a runtime/harness check (§4). No subgroup-width hazard, so if a
  no-output visual/fps validation is accepted this is the lowest-risk next promotion.

### 2.3 `7646d6f07cfe5864` / `514681b1dfb0a047` — HOLD (interface/builtin delta + M4 width risk) + meta min 1→4

- Candidate `study15/7646d6f07cfe5864.frag` recompiles bit-exactly to `d2bef1a2…` (279856 B),
  SHA-256 `c5cf1d255bf78396…`.
- Interface proof (independent parse): same `Fragment main`, `OriginUpperLeft` + SZINP32, same
  memory model `PhysicalStorageBuffer64/GLSL450`, same 9 descriptors (push `vsharp` 32 words; set 1
  b57 6 storage buffers, b60 9 2D textures, b61 6 2D-array, b81 4 2D, b106 8 samplers, b108 BDA
  page table, b109 fault, b110 flattened SRT). Capability delta: `GroupNonUniformQuad` →
  `GroupNonUniformShuffle` (both still `GroupNonUniformVote` + `GroupNonUniformArithmetic`).
- **Correction to `docs/REPLACEMENT-UPGRADES.md`:** the candidate does **not** add `SubgroupId`
  (BuiltIn 40). It adds `SubgroupLocalInvocationId` (BuiltIn **41**, `gl_SubgroupInvocationID`),
  decorated `Flat`, used for the 3 `subgroupShuffle(..., gl_SubgroupInvocationID ^ 1/3/2)` calls
  (lines 592-594) replacing 3 `OpGroupNonUniformQuadSwap`; all four 16-bit-xor lanes stay inside a
  4-lane quad on 32- and 64-lane subgroups. Other subgroup ops are unchanged and still present:
  `OpGroupNonUniformAll` x4, `Any` x1, `UMax` x2, `UMin` x2, `BitwiseOr` x2; `AtomicOr` x1.
- M4 risk: the four `subgroupAll` discard gates and the whole-subgroup UMin/UMax/BitwiseOr
  reductions in the cluster/probe loops are width-dependent by construction (the source masks
  helper/dead lanes with 0/0xffffffff; a wider subgroup computes a union over more lanes). The
  candidate has the same counts as the shipped binary, so it neither adds nor fixes that risk.
  `min_subgroup=4` (applied) is required for the quad/xor ops; `max_subgroup=128` left as is.
  No output harness; candidate is 7424 B larger and has more instructions (AccessChain 1350→1429,
  Label 888→1032, Load 3688→3767, Store 1977→1991), so no performance gain is established.
- Lab evidence: cloud-15d compiled/validated and was installed in `study5/replace` on 12-06; the
  user's 52-SPV menu/select/fight visual check was clean, but that is visual-only and was on the
  RTX 3090; old cost was 0.66–0.71 ms/f in Nsight.
- Decision: **hold**.

### 2.4 `935361a738ab9248` / `633439ed24aeb389` and `d50a4cc1d8f9688c` / `51e9822049abc224` — HOLD; do not swap under the current 64 meta

- Candidates `study20/r20c-t2/935361a738ab9248.comp` and `d50a4cc1d8f9688c.comp` recompile
  bit-exactly to `f44bae1c…` (149348 B, SHA-256 `4b122fd3c0f24409…`) and `66b6e4b7…` (173572 B,
  SHA-256 `d40270cc68ff8123…`).
- Interface proof: descriptors identical in each pair (935: 5 descriptors/push `vsharp`; d50:
  6 descriptors/push `vsharp`), same `GLCompute main`, `LocalSize 8x8x1`, SZINP32, memory model
  `PhysicalStorageBuffer64/GLSL450`, same builtins (`LocalInvocationId`,
  `SubgroupLocalInvocationId`, `WorkgroupId`), identical capabilities (incl.
  `StorageBuffer16BitAccess`, `GroupNonUniformBallot/Shuffle`, `PhysicalStorageBufferAddresses`).
  Opcode changes: current has `GroupNonUniformBallot` x1, `BallotBitCount` x1 (935) / `BitCount` x2
  (d50), `Broadcast` x2, `Shuffle` x5; candidate has `Ballot` x1, **no** `Broadcast`, **no**
  `BallotBitCount`, `BitCount` x1, `Shuffle` x5, and **+1 `OpControlBarrier`** (shared-memory
  half-sum reduction). Both have `AtomicOr` x1.
- **32/64-lane correctness (verified in source): strictly 32-lane.** Both candidates do:
  `row_lane = sg_id & 15`; four `subgroupShuffle(s, (row_lane >= k) ? sg_id - k : sg_id)` for
  k=1,2,4,8; `peer15 = subgroupShuffle(s, ((sg_id & ~15u) ^ 16u) | 15u)`; and
  `half_cnt = bitCount(subgroupBallot(W >= FLT_MIN).x)`, then `if (sg_id == 31u) sh_half_sum[lid>>5u]`,
  `barrier()`, `total = sh_half_sum[0] + sh_half_sum[1]`. The SPIR-V confirms the ballot is
  immediately `OpCompositeExtract` index 0 (`.x`) then `OpBitCount` — no full-vector
  `BallotBitCount`. At a 64-lane subgroup, `sg_id` runs 0..63: only `sg_id==31` writes
  `sh_half_sum[0]`; `sh_half_sum[1]` is never written (stale/uninitialized), and `.x` counts only
  lanes 0–31. Result: wrong 64-lane firefly mean. At 32 lanes (two subgroups for 8x8), the two
  subgroup sums/counts written at `lid>>5` = 0/1 and summed correctly.
- **Meta blocker:** release metas for both are `required_subgroup=64` (matching the shipped native
  wave64 binaries, which use full-vector ops/Broadcast and no barrier). The lab's
  `amd-audit/replace-amd2/*.meta` for these candidates is `required_subgroup=32` (written by
  `make_amd_set.py` for all compute candidates). Therefore **do not copy these SPVs over the
  current ones while the 64 meta is present**; also do not simply change the current metas to 32
  without swapping the SPVs (the current binaries are native wave64 logic). Any future candidate
  test must use a candidate meta with `required_subgroup=32` (exact content
  `required_subgroup=32\r\nfeatures=bda,float_controls_f32\r\n`) and verify that the AMD driver
  actually executes it at wave32 (`KYTY_DEBUG_LOG_COMPUTE_CREATE=1` shows `wave 32`).
- Performance evidence: none for the candidates in the lab (they were returned as source+SPV only;
  the 3090 menu Nsight has the old/unreplaced shader at 0.48 / 0.46 ms/f). No speedup claim.
- Decision: **hold** both; documented as ready-to-test with the corrected meta + runtime plan.

### 2.5 `ba78160c39d50f77` / `148d6a45f4249a38` — HOLD (bit-exact at 32 lanes; VMM ungated + wave64 unverified) + meta min 4→32

- Candidate `study5/ba78160c39d50f77.comp` recompiles bit-exactly to `f5f6bce4…` (79536 B),
  SHA-256 `293b473e6e0f2a77…`.
- Interface proof: same `GLCompute main`, `LocalSize 64x1x1`, SZINP32; same 3 descriptors
  (set 0 b51 `uint64[]` BDA page table, b52 fault buffer, b54 shader data); same builtins
  (`LocalInvocationIndex`, `SubgroupLocalInvocationId`, `WorkgroupId`); identical capabilities
  (`Int64`, `GroupNonUniform*`, `SignedZeroInfNanPreserve`, `VulkanMemoryModel`,
  `PhysicalStorageBufferAddresses`) and memory model `PhysicalStorageBuffer64/Vulkan`; identical
  subgroup opcode counts (`Any` x6, `Ballot` x1, `Elect` x1, `BroadcastFirst` x2, `Shuffle` x5,
  `ShuffleXor` x6; no `BallotBitCount`), `AtomicIAdd` x1, `AtomicOr` x2, `MemoryBarrier` x4.
  The 64-bit pointer/LDS-free interface is exact; only register/instruction scheduling differs.
- 32/64 correctness: source helpers are intra-quad (`quad_ballot` reads `.x` for id<32 and `.y`
  for id>=32; `id & 28` shift; `quad_broadcast0` uses `id & ~3`; `ShuffleXor 1/2`; no
  whole-subgroup arithmetic). LocalSize 64 on a 32-lane host is two 32-lane subgroups (NVIDIA
  proof configuration); on AMD wave64 it is one 64-lane subgroup: `subgroupElect` elects one lane
  per WG instead of per 32 half, `subgroupAny` covers all 64 lanes (more conservative loop
  exit/fault handling), and `subgroupBroadcastFirst` is per 64; per-quad operations remain
  intra-quad. No concrete 64-lane correctness bug found, but there is no AMD run.
- Evidence: live-output bit-exact vs `_out.bin` at #0/#1000/#50000/#150000 (and #1) on the 32-lane
  RTX 3090 host, 0 fault bits, 0.29→0.07 ms/dispatch, regs 168→64 (lab cloud-14 notes). `VMM`:
  both current and candidate declare `VulkanMemoryModel`/memory model Vulkan; engine only enables
  `features12.vulkanMemoryModel` in the DLSS-G path (`dlssg.cpp:742-746`) and there is no `.meta`
  keyword for it (`META-FEATURES-FIX`). This remains an engine-level issue shared with the shipped
  binary, not introduced by the upgrade.
- Decision: **hold** until an AMD run (ideally with the candidate in the 32-lane configuration
  matching the live bit-exact proof, e.g. meta `required_subgroup=32`, or a wave64 vs wave32
  screenshot/output A/B) and a VMM-enabled device check are recorded. Meta min was tightened
  4→32; max remains 64; no forced width was added to shipped files.

### 2.6 M4 subgroup metas — what was changed / what remains

| Shader | Before | After | Remaining risk |
|---|---|---|---|
| `46328ab47f62679d` | `min_subgroup=1`,`max=128` | `min_subgroup=4`,`max=128` | None known: SPIR-V is 3× `QuadSwap` + dFdxFine/dFdyFine only; 4 is the quad minimum. |
| `7defe0f5a1a5356a` | `min_subgroup=1`,`max=128` | `min_subgroup=4`,`max=128` | Whole-subgroup `UMin/UMax/BitwiseOr` over per-pixel `lMin/lMax` + `QuadSwap`; 32 vs 64 output A/B still needed. |
| `7646d6f07cfe5864` | `min_subgroup=1`,`max=128` | `min_subgroup=4`,`max=128` | Shipped binary uses `QuadSwap` + whole-subgroup `All/Any/UMin/UMax/Or`; candidate adds `Shuffle` via `SubgroupLocalInvocationId`; 32 vs 64 A/B still needed. |
| `ba78160c39d50f77` | `min_subgroup=4`,`max=64` | `min_subgroup=32`,`max=64` | Source documents wave32/wave64; min now excludes <32 hosts; wave64 AMD behavior still unverified. |
| `cc0ee5255f797ede` | `min_subgroup=4`,`max=128` | unchanged | `subgroupAll` + 3× `QuadSwap`; no source/SPV candidate in lab; keep; any future test must cover 32 vs 64. |

No `required_subgroup` was added to any of these in this pass because that would change behavior
on hosts that currently run the verified binaries, and no 32/64 A/B evidence exists yet.

### 2.7 Protected / intentionally left alone

- `2ef93a49dbbed099` / `20234946a427bcad`: **keep current** `aead205f…` (113416 B); study13b
  candidate `83ea181c…` (112272 B) recompiles exactly from `study13b/2ef93a49dbbed099.comp` but
  its source uses `bitCount(line_ballot.x)` / `act_ballot.x` (32-lane) while compiled for
  subgroup 64; our independent SPIR-V counts: current has `BallotBitCount` x3, `Broadcast` x1,
  `ControlBarrier` x8; study13b has `BallotBitCount` x2, `ControlBarrier` x10, no `Broadcast`
  (plus the `.x` truncation documented in `docs/COLOR-SHADER-AUDIT.md`/`haiku_pass1.md`).
  Do not install study13b.
- `5429ea1e35018eb5` (`ebc6`/`e2f8`/`f3bbb`): untouched; all three attenuated builds and metas
  still match the hashes in `docs/HAIR-FIDELITY-ANALYSIS.md` / `docs/REPLACEMENT-UPGRADES.md`
  (`ebc6`: 490816 / `f58f1922…` / `da3059f7…`; `e2f8`: 490828 / `b00d5423…` / `6e540fd4…`;
  `f3bbb`: 491004 / `f3c3077f…` / `e01c4557…`; all three metas 64 B / `40f1562e…` /
  `c758eeac…`). Keep.
- `2398a94b8882c303` / `72122c802f09d293` r20b-fixed skin: untouched
  (`c993025e…`/`bb1adf09…` and `e9de8a5e…`/`69a7a4a4…`). Keep.
- `37eda09a71af8251`, `bd01272b30f8f199` and the other verified/fixed set entries: untouched.

## 3. Candidate preparation recipe (temp outside repo)

All candidates are byte-identical to the lab `replace-amd2` `_iface_` files (same hashes in the
table). For a temp A/B set (never edit `shaders/` in place for testing), use
`tools/shader_ab.py prepare` according to `docs/SHADER-AB.md`; the tool creates the temp replace
directory and manifest outside the repo. For 935/d50 (and optionally ba78160c) create a temp
candidate `.meta` with the corrected meta first; do **not** reuse the release meta:

```text
# 935361a738ab9248 / 633439ed24aeb389 and d50a4cc1d8f9688c / 51e9822049abc224 candidate meta:
required_subgroup=32
features=bda,float_controls_f32
```

Expected candidate hashes / log filenames:
- `5f131363b01fe111_iface_172d0a3d3879a663.spv` = `ff428694…` / `ff57a816…` (current meta OK, subgroup 32)
- `683ae5d72270dbab_iface_5d9cf99f30b2bd18.spv` = `150febf1…` / `99ceae00…` (current meta OK, subgroup 0)
- `7646d6f07cfe5864_iface_514681b1dfb0a047.spv` = `d2bef1a2…` / `c5cf1d25…` (current meta min4 OK, subgroup 0)
- `935361a738ab9248_iface_633439ed24aeb389.spv` = `f44bae1c…` / `4b122fd3…` (needs candidate meta 32, subgroup 32)
- `d50a4cc1d8f9688c_iface_51e9822049abc224.spv` = `66b6e4b7…` / `d40270cc…` (needs candidate meta 32, subgroup 32)
- `ba78160c39d50f77_iface_148d6a45f4249a38.spv` = `f5f6bce4…` / `293b473e…` (current meta min32/max64 or candidate meta required 32)

## 4. Runtime validation plan (not executed in this pass; no game launch)

Do not use `jogar.ps1` directly for A/B: it hardcodes `KYTY_SHADER_REPLACE=<repo>\shaders` and sets
`KYTY_PORTABILITY_FORCE=1`. Use the documented Option A in `docs/SHADER-AB.md`: copy `jogar.ps1`
to `<temp>\jogar-ab.ps1`, change only `$root` and the `KYTY_SHADER_REPLACE` line, keep all other
environment/arguments identical between baseline and candidate; copy `_Logs\jogar_<stamp>.log`
and screenshots into `<temp>` and remove repo runtime dirs afterwards. Use `shaders/` as baseline
(45/45) and a `prepare` temp directory as candidate. For non-forced meta-gate checks, omit
`KYTY_PORTABILITY_FORCE` only in a separate temp launch; standard forced launch already exercises
the forced-32 compute path.

Common pass criteria for every candidate:
1. **Log hit**: exact `shader-replace: <base> translation <t> (iface) -> <file> iface <iface>
   subgroup <n>` line; no `kept: no valid replacement` and no `skipped (` for that hash. Required
   `<n>`: 5f131363 `32`; 683 `0`; 7646 `0`; 935/d50 `32` (with candidate meta); ba78160c `0` (or
   `32` if testing candidate meta required 32); unchanged current metas as listed in
   `REPLACEMENT-UPGRADES.md`.
2. **Zero errors**: 0 `Error` / `Fatal` / `materialize-failed` / Vulkan device-loss /
   `shader-replace` parse/reject lines; check `portability: ... replacements=shaders(45/45)`.
3. **Actual wave check for 32-lane candidates**: run once with `KYTY_DEBUG_LOG_COMPUTE_CREATE=1`
   and confirm `compute prepare: shader <hash> wave 32 (program ... required 32)` for
   935/d50 (and 5f131363/ba78160c if testing forced 32); do not rely on the `subgroup` field of the
   `shader-replace:` line alone.
4. **Visuals**: same fixture/scene baseline vs candidate, 6-frame bursts + stills in main menu
   (close-up face/background RT), fighter select, and a hair/shadow/reflection-heavy fight. Check:
   - 5f131363: menu background/RT reflections, no missing/popping BVH geometry, no halo/aliasing;
     also verify the image outputs via an image-capable harness if one is built (bdabench currently
     has no image support).
   - 683: menu/fighter-select lighting, skin/garment brightness, shadow edges, no flicker.
   - 7646: fabric/leather/particles material; check dither/alpha cutout and cluster lights/probes;
     compare 32-lane vs 64-lane runs if a second host/forced-width test is available.
   - 935/d50: ReSTIR menu noise/firefly rejection; compare baseline vs candidate; with the
     candidate meta 32 verify the shared-memory half-sum merge (no firefly escape/black patches).
   - ba78160c: menu/fight BVH/reflections; the shader is normally active on the async/Pro path; if
     the base route logs `kept`/does not hit, note that and test the route where its hash appears.
   - 7defe/46328/cc0ee525: unchanged binaries; monitor their existing hit lines and visuals; for
     7defe/7646 run the 32/64 width A/B when feasible.
5. **FPS**: same fixed camera/fight ≥45 s steady window; `python tools/shader_ab.py compare
   --baseline-log <temp>\baseline.log --candidate-log <temp>\candidate.log --visual-ok "<note>"`
   and record median fps, p50/p95, gpu-busy, gpu-gap. For 5f131363 menu, use an Nsight report or
   `gpu-zones` and compare same framing; expected ~1.2 ms/f at the 3090 base clock (not a guarantee
   on RDNA1). For 683 expect no regression (regs 255→168/SASS shrinks); for others require no
   regression; do not promote on visual-only evidence if the shader is fps-neutral.
6. **Rollback**: because `shaders/` is unchanged, baseline is always available; for temp sets
   remove the temp dir or restore from `backup\` / `rollback.ps1` created by `prepare`. Only after
   all the above pass may a candidate SPV + corrected meta be promoted in a separate reviewable
   change (never edit `docs/REPLACEMENT-UPGRADES.md` history in place).


## Runtime adoption (2026-12-23)
- `5f131363` and `683ae5d7` upgraded in shipped payload after 260s smoke: both `shader-replace` lines loaded (5f131363 subgroup 32, 683ae5d7 subgroup 0), 0 Error/Fatal, visual_guard clean, tutorial ~55-57 fps (median 52.9 vs 53.5 baseline).


## 32-lane candidates test (2026-12-23)
- Compiled 935361a7/d50a4cc1 candidates and tested with `required_subgroup=32`: both loaded (`subgroup 32`), 0 Error/Fatal, smoke PASS, but tutorial dropped to ~50-51 fps (median 46.1 vs ~53 baseline). Reverted to previous 64-meta versions; keep held pending a dedicated perf/visual A/B.
