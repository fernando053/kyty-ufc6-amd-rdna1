# Remaining shader holds + wave32/64 subgroup correctness (deep dive)

Date: 2026-12-23. Scope: `7646d6f0`, `ba78160c`, `935361a7`, `d50a4cc1`, and the already-adopted
`5f131363` / `683ae5d7`. Inputs read: `docs/SHADER-RUNTIME-B.md`,
`docs/REPLACEMENT-INTEGRITY.md`, `docs/META-FEATURES-FIX.md`, `docs/COLOR-SHADER-AUDIT.md`,
`docs/REPLACEMENT-UPGRADES.md`, the lab sources (`study20/r20c-t2`, `study5/ba78160c`,
`study15/7646...`, `study20/r20a/5f13...`, `study18/683a...`), the shipped `.spv/.meta` pairs,
`shader_map.json`, and the engine source in the source clone (`src/graphics/...`).
Paths: `<repo>` = this repository; `<lab>` = `ufc6/lab` in the source clone; `<TEMP>` = scratch
outside `<repo>` (candidates compiled there). No game launch, no emulator/source edit, no
commit/push, no `.crush` or payload edit. **Only this document was written in `<repo>`.**

## Verdict (short)

- **`5f131363` and `683ae5d7` are correctly adopted.** Shipped bytes now equal glslang 16.7.0
  compiles of the audited lab sources. `5f131363` has 67 `BroadcastFirst` over **constant-index**
  uniform/storage reads, `Any` x1, `required_subgroup=32`, guest wave32; `683ae5d7` has no subgroup
  ops at all and is width-agnostic. Keep both.
- **`7646d6f0`: hold; no new width bug introduced by the candidate, but no width fix either.**
  Candidate replaces 3 `QuadSwap` (directions 0,2,1) with 3 `Shuffle` using
  `gl_SubgroupInvocationID ^ 1/3/2` (XOR operands 1,3,2), which is equivalent for any subgroup
  >= 4. It adds BuiltIn **41 `SubgroupLocalInvocationId`** (Flat), **not** BuiltIn 40 `SubgroupId`
  (correction to `docs/REPLACEMENT-UPGRADES.md`). The width-dependent `All` x4, `Any` x1,
  `UMin/UMax` x2 each, `BitwiseOr` x2 are unchanged. Candidate is 7,424 B / 722 instructions
  larger, no output harness, no fps gain; hold.
- **`ba78160c`: hold pending AMD smoke; statically valid at wave32 and wave64.** Ballot component
  selection is `id >= 32 ? .y : .x`, shuffles are quad-local, no LDS; whole-subgroup `Any`/`Elect`/
  `BroadcastFirst` change only convergence/abort scope, not per-quad output, on the fault-free
  path. Blockers: no RDNA1 run, `VulkanMemoryModel` is not enabled outside the DLSS-G path
  (shared by shipped and candidate; no `.meta` token), and the source uses
  `if (subgroupElect()) ... subgroupBroadcastFirst(...)` (SPIR-V leaves the elected invocation
  undefined; relies on lowest-active-lane election).
- **`935361a7` / `d50a4cc1`: hold; strictly wave32-only candidates.** Both use
  `subgroupBallot(...).x` + `OpBitCount` and write `sh_half_sum[lid >> 5]` only from
  `sg_id == 31`, then sum slots 0+1 after a Workgroup barrier. That is exact at 32 lanes (two
  32-lane subgroups per 8x8 WG) and **wrong at 64 lanes** (one subgroup; only slot 0 written,
  slot 1 uninitialised, lane 31 only sums lanes 0-31, `.x` counts only 0-31). Current shipped
  binaries are native wave64 (935: full-vector `BallotBitCount` + `Broadcast`; d50: `Broadcast`;
  both 0 LDS / 0 barrier) with meta `required_subgroup=64`. Never swap SPV and meta independently. Candidate needs
  `required_subgroup=32` (not 64).
- **No new SPV should be promoted today.** `ba78160c` is the best next smoke candidate; `7646d6f0`
  is source-clean but offers no gain and leaves the same width dependency; `935`/`d50` need a
  proper perf/visual A/B with the corrected 32 meta (already measured a regression in the first
  smoke).

## 1. Candidate compile + validation performed

Tool: `glslang --target-env vulkan1.3 -V` (glslang 16.7.0) in `<TEMP>`. All six recompiled
**bit-exactly** to the candidate / shipped hash:

| Base | Candidate source | Size | MD5 | SHA-256 | Shipped now |
|---|---|---:|---|---|---|
| `7646d6f07cfe5864` | `study15/7646d6f07cfe5864.frag` | 279856 | `d2bef1a2bdd78fea359bb8df00cf01d3` | `c5cf1d255bf783960d369a488f9edc81ee52a75f4a84bcaf4ebd07cd665df93e` | **not** shipped (272432 / `7897b2b9...`) |
| `ba78160c39d50f77` | `study5/ba78160c39d50f77.comp` | 79536 | `f5f6bce4440af343d43c89f27f55b0c0` | `293b473e6e0f2a77ca0e359bef3b49d3789aa4bb97808d1928aea1a46e1adcf0` | **not** shipped (87052 / `c4cd33ff...`) |
| `935361a738ab9248` | `study20/r20c-t2/935361a738ab9248.comp` | 149348 | `f44bae1c8e3ada08d255aae156c1e794` | `4b122fd3c0f24409e0bbdcf9a86f73c82ca7e85d83cd29d1d0b94a00ee0562a3` | **not** shipped (150192 / `ea356e78...`) |
| `d50a4cc1d8f9688c` | `study20/r20c-t2/d50a4cc1d8f9688c.comp` | 173572 | `66b6e4b7ef210f863ce8bde797451017` | `d40270cc68ff81237d3fe181ed18c8e93af33f430031a7829956ca584c20cb5d` | **not** shipped (176560 / `ec3a0c82...`) |
| `5f131363b01fe111` | `study20/r20a/5f131363b01fe111.comp` | 165988 | `ff4286941dd88ad2b4571622587ad4ad` | `ff57a81622519dc9f68adadf8733c06195f9c95c771541b14730660a5e7b7116` | **shipped identical** |
| `683ae5d72270dbab` | `study18/683ae5d72270dbab.comp` | 143104 | `150febf1b5ee94145c6598444fa5c93c` | `99ceae004a0a8088e315ef63f61d557c38fed9d5befa2f10075f4abb23d0c26a` | **shipped identical** |

Checks run:
- Independent SPIR-V parse (Khronos grammar; no GPU) of all 6 shipped-vs-candidate pairs:
  capabilities/extensions/memory model/entry/exec modes/builtins/descriptors/push block/opcode
  counts/subgroup operand sources.
- `python tools/shader_ab.py validate --spv <candidate> --meta <shipped or temp meta>`: 6/6
  `RESULT: OK`, `meta warnings: none`; `--selftest`: `selftest ok (118 checks)`.
- No standalone `spirv-val` binary was found on this machine (only the validation layer DLL), so
  no claim of full SPIR-V validator proof is made; glslang accepted all modules and the shallow
  `shader_ab.py validate` is explicitly shallow.

Current shipped state (for reference): `7646` 272432 / `7897b2b9...`, meta min4/max128;
`ba7` 87052 / `c4cd33ff...`, meta min32/max64; `935` 150192 / `ea356e78...`, meta
`required_subgroup=64`; `d50` 176560 / `ec3a0c82...`, meta `required_subgroup=64`;
`5f` 165988 / `ff428694...`, meta `required_subgroup=32`; `683` 143104 / `150febf1...`,
meta min1/max128. Old testing3 copies still exist for `5f` (170660 / `8b501939...`) and `683`
(149492 / `fdd91a1f...`), useful as a same-framing rollback baseline.

## 2. Wave-size semantics on the target RDNA1 / AMD driver

Recorded host line (`docs/UPSTREAM-AMD-INTEGRATION.md:131-132`,
`docs/PR-IMPORT-TEST.md:122-123`):
`AMD Radeon RX 5700 XT`, driver string `AMD proprietary driver 26.12.1 (AMD proprietary shader
compiler)`, `subgroup=64(min=32,max=64,ctrl=1,wave64=1)`. (The DLL is often called `amdvlk64`;
`docs/UPSTREAM-RADAR.md:212` notes it is **not verified** whether that binary is open-source
AMDVLK or the Adrenalin Vulkan driver. This document only treats the logged properties above as
ground truth; no AMDVLK-specific behaviour is assumed.)

Consequences in engine code:

- `graphics.subgroup_size=64`, `min=32`, `max=64`;
  `compute_subgroup_size_control_enabled=true` because `subgroupSizeControl` is supported,
  `requiredSubgroupSizeStages` contains compute, and `min<=64 && max>=64`
  (`vulkanWindow.cpp:973-977`). `SupportsComputeWave64()` is true
  (`graphicContext.h:158-160`), so `host_subgroup_size=64` for translation.
- **Compute pipeline width (`shaders.cpp:1421-1448`)**:
  1. `required = program->required_subgroup` (from replacement meta); if nonzero it overrides the
     guest wave.
  2. Else `wave_size = program->wave_size` = guest compute wave from dispatch-initiator bit 15
     (`Pm4::ComputeWaveSize`: `CS_W32_EN ? 32 : 64`). `shader_map.json` records the guest wave:
     **`5f131363`=32; `7646`, `ba78160c`, `935`, `d50`, `683`=64**.
  3. On AMD proprietary only, `KYTY_AMD_SMALL_WG_WAVE32` (default on) clamps a compute shader with
     `required==0`, `wave_size>32`, `invocations<=32` to 32 (compiler crash workaround). It does
     not affect any target here except potentially `5f` if its meta were removed; it does not
     affect 8x8=64-thread shaders.
  4. The pipeline puts `VkPipelineShaderStageRequiredSubgroupSizeCreateInfo{requiredSubgroupSize=wave_size}`
     on the stage **only if** `compute_subgroup_size_control_enabled && wave_size in [min,max]`.
     On this RX 5700 XT both 32 and 64 are requestable.
- **Fragment pipeline width (`shaders.cpp:414-434`)**: `meta.required_subgroup` is forwarded to a
  fragment pipeline only when `KYTY_REPLACE_PORTABLE_V2=1`. Release launches do **not** set it.
  Without V2, the requested wave is the guest pixel wave (`SPI_PS_IN_CONTROL.PS_W32_EN`; `7646` is
  wave64 in `shader_map.json`). If `compute_subgroup_size_control_enabled`, the fragment stage is
  in `requiredSubgroupSizeStages`, and the wave is in range, the engine requests 64; otherwise AMD
  compiles fragment shaders as wave64 by default (code comment in `shaders.cpp`). NVIDIA has no
  compute size control and naturally runs fragment wave32. That is why the lab candidate was
  exercised at **32 on RTX 3090** and would run at **64 on this AMD host**.
- **Meta gate vs hard requirement (`portability.cpp:207-283`)**: with `KYTY_PORTABILITY_FORCE=1`
  (set by `jogar.ps1:207` and `precarregar-cache.ps1:179`) `ReplacementCompatible()` returns true
  immediately; all meta subgroup gates are bypassed. `required_subgroup=N`:
  - if the host is fixed at N (`min=max=subgroup=N`), accepted without forcing;
  - otherwise accepted and *requested* when the stage can force and `min<=N<=max`;
  - otherwise rejected **only in non-forced launches**.
  In a forced launch on a host where the stage cannot request N, `PrepareComputePipeline` still
  computes a `wave_size`, but skips the `requiredSubgroupSize` pNext and silently runs the driver
  default. That is a real enforcement gap for shipping `required_subgroup` as a hard invariant;
  it does not affect the RX 5700 XT for N=32 (ctrl=1), but it affects e.g. fixed-64 or
  Intel min8/max32 hosts, because the standard launch bypasses the gate.
- **`KYTY_WAVE64_PROJECTION=1`** is set in the profiles/scripts, but it is only a translator
  constant-folding pass in `ConstantPropagation.cpp:1294-1315` for wave64 ballot projections; it is
  not a wave-size selection knob and does not rewrite replacement SPIR-V.
- **VulkanMemoryModel**: `ba78160c` (shipped and candidate) declares capability
  `VulkanMemoryModel` (5345) and memory model `PhysicalStorageBuffer64/Vulkan` (addressing 5348,
  memory model 3), without `VulkanMemoryModelDeviceScope` (5346). The engine only enables
  `features12.vulkanMemoryModel` in `dlssg.cpp:742-746`; it is absent from
  `RequiredVulkan12Features()` and there is no `.meta` keyword for it. On a non-DLSS-G host the
  feature is not enabled even though the shader uses the capability; this is an engine-level gap,
  shared identically by the shipped and candidate modules.

## 3. Per-shader disassembly and correctness

### 3.1 `7646d6f07cfe5864` (fragment; guest wave64) - HOLD

- Interface: same fragment entry `main`, OriginUpperLeft + `SignedZeroInfNanPreserve 32`, same
  descriptor sets/bindings/types (set 1 b57 buffers[6], b60 image_3[9], b61 image_4[6], b81
  image_24[4], b106 samplers[8], b108 BDA, b109 fault, b110 flattened SRT), same push block
  `vsharp` (array[32] u32), same locations 0..7 in and location 0 out. Builtins: base has only
  `HelperInvocation`, `FragCoord`; candidate **adds `SubgroupLocalInvocationId` = BuiltIn 41,
  decorated Flat (14)**. There is **no BuiltIn 40 `SubgroupId`**.
- Capabilities: base `GroupNonUniformQuad`, candidate `GroupNonUniformShuffle`; `Int64`, BDA,
  float-controls and `DemoteToHelperInvocation` are unchanged.
- Subgroup opcode counts are otherwise identical: `All` 4, `Any` 1, `UMin` 2, `UMax` 2,
  `BitwiseOr` 2.
- The 3 changed ops:
  - base: `OpGroupNonUniformQuadSwap` with directions **0, 2, 1** (horizontal, diagonal, vertical);
  - candidate: `OpGroupNonUniformShuffle` whose index is `SubgroupLocalInvocationId XOR c`, with
    `c = 1, 3, 2` (SPIR-V constants 1, 3, 2), matching `gl_SubgroupInvocationID ^ 1/3/2` in the
    source (dither 2x2 neighbour comparison). For any subgroup size >= 4 this stays inside the
    same aligned 4-lane quad and is equivalent to the three QuadSwap directions. Both are valid at
    wave32 and wave64.
- Width-dependent remainder (same in base and candidate): `subgroupAll(!alive)` x4, `subgroupAny
  (refl_rem > 0)` x1, `subgroupMax/Min(alive ? hi/lo : ...)` x2 each (cluster light/probe loop
  window), `subgroupOr(alive ? bits : 0)` x2 (union of per-lane cluster bitsets). `cluster_idx`
  and `cluster_word` come from `gl_FragCoord` (xy + depth bucket), so lanes in one subgroup can
  belong to different clusters. `subgroupOr` expands the loop over the **union** of all lanes'
  cluster bitsets, and there is no per-lane mask check inside the loop; a lane evaluates lights
  from other lanes' clusters too. The loop always contains the lane's own bits, so no light is
  lost, but wave32 vs wave64 can compute a different union and therefore different extra-light
  contributions whenever a subgroup spans clusters. `subgroupAll(!alive)` only discards all-dead
  subgroups, so it does not remove live lanes. This is the M4 risk; candidate neither adds nor
  fixes it. Do not claim the shader is wave-size independent.
- Candidate cost: +7,424 B, 16,615 -> 17,337 instructions, +AccessChain/Load/Store/Label. No
  evidenced fps gain. Lab evidence: candidate `d2bef1a2` was installed in lab `study5/replace`
  (12-06) and the user's 52-SPV menu/select/fight visual check on RTX 3090 was clean (wave32);
  no output harness and no RDNA1 candidate-specific capture. Current shipped `7897b2b9` is the
  testing3 build with QuadSwap; it is already in use.
- Meta: keep `min_subgroup=4`, `max_subgroup=128`, `features=bda,float_controls_f32`. `min=4` is
  required for the XOR quad shuffles. A `required_subgroup` cannot be enforced for this fragment
  today (V2 off; stage support unknown); if ever pinning, set `required_subgroup` and enable V2,
  which changes the interface fingerprint v1->v2 and requires new `_iface_` names plus a fragment
  stage size-control check. Do not do that in this pass. (`GroupNonUniformShuffle` capability has
  no meta token; RDNA1 supports subgroup shuffle.)
- Decision: **hold**. Safe candidate/interface, but no benefit and same unresolved width risk.

### 3.2 `ba78160c39d50f77` (compute; guest wave64; LocalSize 64x1x1) - HOLD, best next candidate

- Capabilities/memory model/descriptors/exec modes/builtins are identical shipped vs candidate:
  `Shader`, `Int64`, `GroupNonUniform`, `Vote`, `Ballot`, `Shuffle`, `SignedZeroInfNanPreserve`,
  `VulkanMemoryModel`, `PhysicalStorageBufferAddresses`; memory model 5348/3; descriptors set 0
  b51 u64 page table, b52 fault buffer, b54 shader data; builtins `SubgroupLocalInvocationId`,
  `LocalInvocationIndex`, `WorkgroupId`; no shared memory, 0 `OpControlBarrier`.
- Opcode counts identical for every subgroup op: `Any` 6, `Ballot` 1, `Elect` 1,
  `BroadcastFirst` 2, `Shuffle` 5, `ShuffleXor` 6; `AtomicIAdd` 1, `AtomicOr` 2, `MemoryBarrier` 4.
  Candidate is smaller: 87,052 -> 79,536 B, 5,481 -> 5,067 instructions.
- Ballot/quad correctness:
  - `OpGroupNonUniformBallot` result is `vec4(u32)`; the code selects word `.x` when
    `SubgroupLocalInvocationId < 32` and `.y` when `>= 32` (verified in SPIR-V: AccessChain index
    0/1 under an `id >= 32` branch), then shifts by `id & 28`. This is correct for wave32 (only
    `.x`, id 0..31) and wave64 (`.x` lanes 0..31, `.y` lanes 32..63). Not a fixed-`.x` truncation.
  - `quad_broadcast0` uses `id & ~3`; `prev_lane` uses `(id & ~3) | ((c+3)&3)`; `ShuffleXor 1/2`
    stay in the 4-lane quad. All valid at 32 and 64.
  - `Any` (6 sites) covers loop guards / ready / reached-root / fault+loop-guard. Work is
    per-quad independent and there is no LDS; widening 32 -> 64 only makes lanes wait for other
    quads and makes fault/guard abort cover the whole 64-lane group instead of one half (cloud-14
    notes item 4). Fault-free output is identical; fault scope is conservative.
  - `Elect` + `BroadcastFirst` on the AS header pointer: at wave32 each of two subgroups elects one
    lane and walks the header; at wave64 one lane does it. Both are valid if the elected lane is
    the first active invocation. **Caveat:** SPIR-V leaves which invocation `OpGroupNonUniformElect`
    elects undefined, while `BroadcastFirst` returns the *first active* invocation's value; the
    source writes `lp/hp` only in the elected branch and broadcasts them. On AMD/NVIDIA this
    normally elects the lowest active lane, but it is a latent portability assumption (same in
    shipped and candidate; not wave-width-specific).
- Evidence: lab cloud-14 `bdabench` proved candidate live output == `_out.bin` **bit-exact** at
  #0/#1/#1000/#50000/#150000 on the 32-lane RTX 3090, 0 fault bits, 0.29 -> 0.07 ms/dispatch,
  regs 168 -> 64. No AMD/RDNA1 run exists. The candidate is valid at both widths statically, so
  the existing meta `min_subgroup=32`, `max_subgroup=64`, `features=bda,float_controls_f32` is the
  correct expression (32 and 64 allowed, <32 excluded; no `required_subgroup`). Do not set
  `required_subgroup=64` (would reject fixed-32 NVIDIA) or ship `required_subgroup=32` unless you
  deliberately want two 32-lane subgroups on RDNA1; a temp `required_subgroup=32` is useful for a
  32/64 A/B on AMD.
- Remaining blocker: no AMD smoke, and `VulkanMemoryModel` feature is not enabled outside DLSS-G
  (shared with current; cannot be fixed in `.meta`). A validation run or engine feature fix is
  needed before treating VMM as safe. `Int64` is globally enabled (`shaderInt64=VK_TRUE`), so no
  Int64 issue.
- Decision: **hold for one AMD smoke/A-B; best promotion candidate** if that passes.

### 3.3 `935361a738ab9248` and `d50a4cc1d8f9688c` (compute ReSTIR; guest wave64) - HOLD

Shipped vs candidate (both 8x8x1 = 64 threads):

| Item | `935` shipped | `935` candidate | `d50` shipped | `d50` candidate |
|---|---:|---:|---:|---:|
| Size / instructions | 150192 / 9357 | 149348 / 9325 | 176560 / 10908 | 173572 / 10757 |
| Workgroup vars / `ControlBarrier` | 0 / 0 | 2 / 1 | 0 / 0 | 2 / 1 |
| `Ballot` | 1 | 1 | 1 | 1 |
| `BallotBitCount` | 1 | 0 | 0 | 0 |
| `Broadcast` | 2 | 0 | 2 | 0 |
| `Shuffle` | 5 | 5 | 5 | 5 |
| `OpBitCount` | 0 | 1 | 2 | 1 |
| Caps / descriptors / push | same | same | same | same |

Both candidates' reduction (source lines ~962-989 / ~1115-1139):

```glsl
const uint sg_id = gl_SubgroupInvocationID;
const uint row_lane = sg_id & 15u;
// four subgroupShuffle(s, (row_lane>=k) ? sg_id-k : sg_id) for k=1,2,4,8
float peer15 = subgroupShuffle(s, ((sg_id & ~15u) ^ 16u) | 15u);
s = s + peer15;
const uint half_cnt = bitCount(subgroupBallot(W >= FLT_MIN).x);
if (sg_id == 31u) { sh_half_sum[lid >> 5u] = s; sh_half_cnt[lid >> 5u] = half_cnt; }
barrier();
const float total_sum = sh_half_sum[0] + sh_half_sum[1];
const uint  total_cnt = sh_half_cnt[0] + sh_half_cnt[1];
```

Disassembly confirms the ballot is immediately `OpCompositeExtract 0` (`.x`) then
`OpBitCount`; the barrier is `OpControlBarrier` scope Workgroup / Workgroup, semantics
`AcquireRelease | WorkgroupMemory` (0x108). Workgroup variables are the two 2-element arrays
(shared float + shared uint, 16 B total).

- **At wave32 (host subgroup exactly 32, LocalSize 64 -> 2 subgroups): correct.** The row/peer15
  tree gives lane 31 of each subgroup the full sum of its 32 lanes; `.x` covers all 32 lanes of
  that subgroup; `lid 31 -> sh[0]` and `lid 63 -> sh[1]`; barrier; total is the 64-lane sum/count.
- **At wave64 (one subgroup, sg_id 0..63): wrong.** `s` at lane 31 is only the sum of lanes
  0..31 (`peer15` swaps the two 16-lane rows), `.x` counts only lanes 0..31, and `sg_id == 31`
  writes only `sh_half_sum[0]`/`sh_half_cnt[0]` (`lid>>5 = 0`); slot 1 is never written
  (uninitialised shared memory) and lanes 32..63 never contribute to the mean. Firefly rejection
  then uses garbage; this is a correctness bug, not just performance.
- Meta/current mismatch: current shipped binaries are native wave64 (935: full-vector
  `BallotBitCount` + `Broadcast`; d50: `Broadcast`; no LDS/barrier) with `required_subgroup=64`. Candidate needs
  `required_subgroup=32` (and `features=bda,float_controls_f32`; StorageBuffer16BitAccess is a
  globally required Vulkan 1.1 feature). **Never change meta 64->32 without also swapping SPV**,
  and never swap SPV under the 64 meta.
- Runtime evidence (`docs/SHADER-RUNTIME-B.md` tail): on 2026-12-23 the candidates were compiled
  and tested with `required_subgroup=32`; both loaded (`subgroup 32`), 0 Error/Fatal, smoke PASS,
  but tutorial fps dropped to ~50-51 (median 46.1 vs ~53 baseline) and the change was reverted.
  This is a real performance signal to explain before promotion; `required_subgroup=32` forces
  two 32-lane subgroups + a barrier instead of one native wave64 and may lose more than the
  added LDS costs. No visual/firefly A/B result is recorded for the candidate.
- Additional enforcement caveat: on a forced launch with a host that cannot request 32
  (GCN fixed64, Intel min8/max32 where the engine disables subgroup size control because
  `max<64`), these candidates would silently run at a non-32 width and can read uninitialised
  shared memory. Keep the meta gate/forced-launch caveat in mind for wider distribution.
- Decision: **hold**. Ready-to-test only as candidate SPV + candidate meta `required_subgroup=32`
  with a dedicated perf/visual A/B.

### 3.4 `5f131363b01fe111` and `683ae5d72270dbab` (adopted) - KEEP, verified

- **`5f131363`** (shipped = `study20/r20a` compile, 165988 B, `ff428694...`):
  - Guest wave32 (`shader_map.json`), LocalSize 8x4x1=32, meta `required_subgroup=32`,
    `features=bda,float_controls_f32`; caps add `GroupNonUniformBallot` for
    `BroadcastFirst`, keep `Int64`, BDA, float-controls, `GroupNonUniformVote`.
  - Disassembly: `OpGroupNonUniformAny` x1, `OpGroupNonUniformBroadcastFirst` x67, 2 Workgroup
    variables, 0 barriers, `OpAtomicOr` x2. All 67 BroadcastFirst operands trace to
    `OpLoad(OpAccessChain(OpVariable, [0, const]))` on the uniform/storage buffers
    (`flattened_srt.d[const]`, `shader_data.d[const]`); no lane-dependent source was found.
    Every lane reads the same value, so BroadcastFirst is safe even if width were not honored;
    `subgroupAny` is only the loop-guard/fault early return. On RDNA1 compute size control
    requests the required 32, matching the guest wave32.
  - Benefit: RTX 3090 same-framing menu Nsight A/B recorded 18.00 -> 16.78 ms/f (-1.22 ms,
    -6.8% frame time), cs warps 26.8->29.3%, SM 67.2->72.9%, regs 127->91.
  - Runtime adoption: release smoke logged the 5f line with `subgroup 32`, 0 Error/Fatal,
    visual_guard clean; tutorial median 52.9 vs 53.5 baseline (combined adoption run, not an
    isolated same-framing A/B). RDNA1 fps gain is therefore **not established**; keep it because
    interface/caps are exact and no regression/error was seen. No bit-exact output harness exists
    for image-bearing 5f; a future image harness or same-framing menu zone A/B vs the old testing3
    binary (170660 / `8b501939...`, same iface) is the remaining verification.
- **`683ae5d7`** (shipped = `study18` compile, 143104 B, `150febf1...`):
  - Guest wave64, LocalSize 8x8x1=64, meta min1/max128, `features=bda,float_controls_f32`;
    caps only `Shader`, `SignedZeroInfNanPreserve`, `PhysicalStorageBufferAddresses`; no subgroup
    ops, no barriers, no shared memory; `OpAtomicOr` x1; descriptor/push interface exact. It is
    width-agnostic (32/64/8/16; no subgroup ops) and therefore safe on RDNA1, NVIDIA and Intel as
    far as subgroup width is concerned.
  - Benefit: lab cloud-18 notes: SASS 140.2 -> 51.3 KB, regs 255 -> 168, 0 local spill; visually
    clean in the 52-SPV menu/select/fight run on RTX 3090; no output harness. Runtime adoption
    loaded with `subgroup 0`, 0 Error/Fatal, visual_guard clean; no isolated fps measurement
    (adopted in the same run as 5f; tutorial median 52.9 vs 53.5).
- Decision: **keep both**. No rollback needed. Do not modify their metas.

## 4. Expressing `required_subgroup` / meta correctly

| Shader | Valid widths | Correct meta (shipped or candidate) | Notes |
|---|---|---|---|
| `5f131363` | 32 (guest 32; uniform broadcasts practically width-safe) | `required_subgroup=32`, `features=bda,float_controls_f32` (current) | Keep. `LocalSize 32` + guest wave32. |
| `683ae5d7` | any (no subgroup ops) | `min_subgroup=1`, `max_subgroup=128`, `features=bda,float_controls_f32` (current) | Keep. No width gate needed. |
| `7646d6f0` (candidate or shipped) | >=4 for quad XOR; whole-subgroup ops width-sensitive | `min_subgroup=4`, `max_subgroup=128`, `features=bda,float_controls_f32` (current) | Fragment `required_subgroup` is ignored without `KYTY_REPLACE_PORTABLE_V2=1`; pinning requires V2 + new v2 iface + fragment-stage size-control support + width A/B. Do not enable V2 in release casually. |
| `ba78160c` (candidate) | 32 and 64 (tested 32; static 64) | `min_subgroup=32`, `max_subgroup=64`, `features=bda,float_controls_f32` (current) | Do not set `required_subgroup=64` (rejects fixed-32 NVIDIA) or `required_subgroup=32` in release (deliberately forces two 32-lane subgroups); temp `required_subgroup=32` is a valid 32/64 A/B configuration on RDNA1. |
| `935`/`d50` candidate | **exactly 32** | `required_subgroup=32`, `features=bda,float_controls_f32` (temp verified) | Must be paired with candidate SPV only. Current shipped native-wave64 SPV needs `required_subgroup=64`. `min_subgroup=32`/`max_subgroup=32` alone is not a substitute on a variable 32..64 host: it rejects unless the range is forced; `required_subgroup=32` is the mechanism that requests 32. |

General rules verified in `portability.cpp` / `shaders.cpp`:
- `required_subgroup=N` is the only key that *requests* width N; `min/max` only gate the host's
  range. On a variable 32-64 host, `min=32 max=32` is not equivalent to requesting 32.
- A host fixed at N is accepted as `fixed_match`; a variable host can be accepted/forced if the
  stage supports subgroup size control and N is in `[min,max]`; otherwise the replacement is
  rejected only in non-forced launches.
- **Forced-launch gap**: standard scripts set `KYTY_PORTABILITY_FORCE=1`, bypassing all meta
  gates, while `PrepareComputePipeline` silently omits the required-size pNext if the host cannot
  request N. To make `required_subgroup` a true hard invariant, an engine change is needed (e.g.
  in forced launches, refuse/skip the replacement when `required != 0` cannot be requested, or do
  not bypass the `required_subgroup` check under force). This was not edited here.
- **Fragment gap**: fragment `required_subgroup` needs `KYTY_REPLACE_PORTABLE_V2=1`; V2 changes
  `ComputeInterfaceFingerprint` schema v1->v2, so existing `_iface_` names (v1) stop matching;
  new files/log replay are required. `fragment_size_control` in `portability.cpp` also needs
  `requiredSubgroupSizeStages & FRAGMENT`; the recorded RDNA1 logs only show aggregate
  `stages=0x...` in the `Vulkan subgroup:` line, not the fragment bit.
- No `.meta` token exists for `VulkanMemoryModel`, `Int64`, `StorageBuffer16BitAccess`, or
  subgroup operations (`GroupNonUniformBallot/Shuffle`). `Int64` is enabled globally;
  `StorageBuffer16BitAccess` is a required Vulkan 1.1 feature; VMM remains the one ungated
  capability and must be handled in engine source (`features12.vulkanMemoryModel` when supported,
  not only under DLSS-G).

## 5. Proposed runtime validation (not run in this pass; no game launch)

Use `tools/shader_ab.py prepare` (temp outside `<repo>`) and the Option A temp copy of `jogar.ps1`
from `docs/SHADER-AB.md`. Keep the baseline `shaders/` untouched; do not edit `_Logs` or payload.
Always verify the candidate actually hit the log before trusting fps/visuals.

### 5.1 Log checks (first run of each configuration)

Set `KYTY_DEBUG_LOG_COMPUTE_CREATE=1` and capture the startup lines:
- `portability: vendor=AMD(0x1002) device="AMD Radeon RX 5700 XT" driver="AMD proprietary driver
  26.12.1 (AMD proprietary shader compiler)" ... subgroup=64(min=32,max=64,ctrl=1,wave64=1) ...
  force=1 ... replacements=shaders(45/45)` (or the temp set count).
- `Vulkan subgroup: default=64 min=32 max=64 stages=0x... size_control=true wave64=true
  fragment_quad=...` -- record the `stages` mask and whether the fragment bit is present.
- `shader-replace: <hash> translation <xxh3> (iface) -> <file> iface <iface> subgroup <n>`:
  expected `<n>` = 5f 32, 683 0, 7646 0, ba7 0 (or 32 for a temp forced-32 meta), 935/d50 32
  with the candidate meta / 64 with the current binary. No `kept:` or `skipped (` for the target.
- `compute prepare: shader <hash> wave <n> (program <guest> required <meta>) invocations <threads>
  min <min> amd <true|false>`:
  - 5f: `wave 32 (program 32 required 32) invocations 32 min 32 amd true`
  - 683: `wave 64 (program 64 required 0) invocations 64 min 32 amd true`
  - ba7: `wave 64 (program 64 required 0) invocations 64 min 32 amd true` on RDNA1
    (expected; if guest dispatch is wave32, `wave 32 ...` is also valid for this candidate)
  - 935/d50 candidate: `wave 32 (program 64 required 32) invocations 64 min 32 amd true`
  - 935/d50 current: `wave 64 (program 64 required 64) invocations 64 min 32 amd true`
- `pixel prepare: shader 7646d6f07cfe5864 wave 64 (guest 64) id ...` on RDNA1; note this is the
  requested width, not a hardware probe. If testing `required_subgroup=32` on a compute
  candidate, the `wave` value must be 32; do not rely on the `subgroup` field alone.
- 0 `Error` / `Fatal` / `materialize-failed` / Vulkan device-loss lines; `portability` replacements
  count matches expected. For `ba78160c`, also run once with `--vulkan-validation` +
  `KYTY_DEBUG_VK_ERRORS_NONFATAL=1` (or check `KYTY_DEBUG_VK_STDOUT=1`) and look for a
  `VulkanMemoryModel` feature-not-enabled VUID; if present, it is the shared engine gap, not a
  candidate regression.

### 5.2 A/B matrix

| Target | Baseline (A) | Candidate (B) | Width / config check | Visual focus | FPS/zone focus |
|---|---|---|---|---|---|
| `7646` | current 272432 / `7897b2b9` + current meta | temp `d2bef1a2` + current meta (min4/max128) | RDNA1 guest wave64; log `pixel prepare ... wave 64`; optional later 32-vs-64 on RTX 3090 or via V2 test set | hair/fur cutout/dither/peel, clustered LTC+punctual lights, reflection probes, shadows; 6-frame bursts and stills | fight draw cost ~0.66-0.71 ms/f in lab; require no regression; candidate is larger, so only adopt if visual/provenance value is wanted |
| `ba78160c` | current 87052 / `c4cd33ff` + min32/max64 | temp `f5f6bce4` + same meta; second temp run with `required_subgroup=32` for 32/64 A/B on RDNA1 | RDNA1 expects `wave 64` (or `wave 32` if forced); Pro/async route (`KYTY_TRINITY_MODE=1`/Pro profile) must actually log the hit; if base route logs `kept`, note route | BVH/reflections/menu/fight; no missing/popping geometry, no black/NaN patches; compare 32-lane vs 64-lane runs if using the forced-32 temp meta | lab 0.29 -> 0.07 ms/dispatch; expect improvement/no regression; `bdabench` can verify bit-exactness on Pro dumps if available |
| `935`/`d50` | current native wave64 + meta `required_subgroup=64` | temp candidate + **candidate meta `required_subgroup=32`**, one hash at a time; run 3x alternating warm-cache | RDNA1 candidate `wave 32 (program 64 required 32)`; current `wave 64 ... required 64`; never run candidate under 64 meta | ReSTIR menu/fight noise/firefly rejection; watch for fireflies/black patches/new noise; compare stills/6-frame bursts | prior smoke showed ~-7 fps median (46.1 vs ~53) with subgroup 32; require fixed steady A/B showing no regression before promotion. Use `tools/shader_ab.py compare` and GPU-zone/Nsight if possible |
| `5f131363` (adopted) | old testing3 170660 / `8b501939` (temp baseline for same-framing A/B) | current 165988 / `ff428694` + existing meta | `wave 32 (program 32 required 32)` | menu RT reflections/BVH geometry, no halo/popping; use image-capable harness if ever built | RTX 3090 menu -6.8% was same-framing; RDNA1 smoke was neutral; do fixed-camera menu A/B before claiming RDNA1 gain |
| `683ae5d7` (adopted) | old testing3 149492 / `fdd91a1f` (temp baseline) | current 143104 / `150febf1` + existing meta | `wave 64 (program 64 required 0)` on RDNA1 | menu/fighter-select lighting, skin/garment brightness, shadow edges, no flicker | expect no regression from regs 255->168 / SASS shrink; record median/p50/p95/gpu-busy/gpu-gap |

### 5.3 Pass/fail and rollback

- A candidate passes only with: exact log hit (iface and subgroup fields), expected
  `compute/pixel prepare` wave line, 0 errors, visual inspection clean in menu/select/fight,
  and either an fps win >= +1.0 (fixed camera >=45 s steady window) or neutral fps with a real
  correctness/maintenance benefit. `shader_ab.py compare` is heuristic; do not treat a
  `--visual-ok` note as correctness proof for a width-sensitive shader.
- For `ba78160c`, add the 32/64 output comparison on the same inputs if feasible (forced-32 temp
  meta on RDNA1 vs default 64) before calling the shader width-correct on AMD.
- For `935`/`d50`, the prior `required_subgroup=32` smoke regression must be reproduced or ruled
  out with warm-cache alternating runs and zone attribution; if the candidate is slower, keep the
  native wave64 shipped binary (do not trade correctness-safe wave64 for a slower wave32 pair).
- Rollback: baseline `shaders/` is untouched; remove temp replace dirs or use
  `rollback.ps1`. Never copy a candidate SPV into `<repo>/shaders` without its matching meta and
  a separate reviewable update.

## 6. Files deliberately left alone

- No `.spv` or `.meta` was edited in this pass (all shipped hashes unchanged; `5f`/`683` still
  equal their adopted candidate compiles).
- No root script, `profiles/*.json`, payload, emulator source, `shader_map.json` or `.crush`
  file was edited. Only `docs/SHADER-HOLD-DEEP.md` is new in `<repo>`.
- The stale statement in `docs/REPLACEMENT-UPGRADES.md:43` that `7646` adds `SubgroupId` is
  superseded by this document: it adds BuiltIn 41 `SubgroupLocalInvocationId`; no `SubgroupId`
  exists in the candidate or shipped module.
- `README`/release docs/hashes were not updated here; if a candidate is promoted later, update
  the relevant audit/hash table in the same reviewable change.
