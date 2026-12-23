# Replacement upgrades for unknown/risky shaders

Scope: follow-up to `docs/REPLACEMENT-INTEGRITY.md`, `docs/COLOR-SHADER-AUDIT.md` and
`docs/META-FEATURES-FIX.md`. Read the existing 45 `shaders/*.spv/.meta` pairs, `shader_map.json`,
and the lab tree (`<source-clone>/ufc6/lab`,
including `amd-audit/replace-amd2`, `study*` and `HANDOFF.md`).
Changed in this pass: **5 `.spv` files** (upgrades listed below) and this document.
All 45 `.meta` files were left byte-identical; no game launch, no commit/push, no `.crush`,
payload, config, launcher or emulator source was touched.

## Method / same-interface proof

- Sources in `lab/study*` were recompiled with glslang 16.7.0 (`glslang.exe --target-env vulkan1.3 -V`)
  and the SHA-256/MD5 of each output was compared with the lab candidate. Every candidate below
  reproduces bit-exactly from its named lab source (11/11 candidates + 3 known-good shipped sources).
- Each candidate is the lab file named `<base>_iface_<same-iface>.spv` in `lab/amd-audit/replace-amd2`
  (the iface-keyed copy made from the logged 3090 `shader-replace ... iface <hash>` line), i.e. the
  same engine interface fingerprint. In addition, a local SPIR-V parser compared current vs candidate:
  entry stage/name, execution modes (LocalSize + SignedZeroInfNanPreserve 32), extensions,
  addressing/memory model, descriptor bindings (set/binding + type/array/image shape) and
  push-constant block, plus caps and subgroup/atomic/barrier opcode counts. Descriptor/mode matches
  are shown as "sig="; capability/op differences are listed explicitly so they can be reviewed.
- Candidates were validated with `python tools/shader_ab.py validate --spv <candidate> --meta <current meta>`
  (all `RESULT: OK`, `meta warnings: none`). Meta gates from `portability.cpp` were rechecked;
  see §"Meta feature guards". Lab behavioral evidence is from `lab/HANDOFF.md` and study notes.
- `docs/REPLACEMENT-INTEGRITY.md` §2 hash values describe the pre-upgrade set; this file records the
  new state. Full post-upgrade hashes are in §"Applied".

## Decision table (10 unknown + 8 risky entries)

Legend: **Upgrade applied** = lab source+hash match, same descriptor/interface, bit-exact lab
capture/harness evidence, meta gates match. **Needs runtime** = candidate exists but no bit-exact
lab proof (or AMD-specific cap/subgroup risk); do not ship blindly. **Skip/keep** = no safe
alternative, known-bad, or already identical.

| Category | Base / iface | Current (size B / MD5 / SHA-256 prefix) | Lab candidate (size B / MD5 / SHA-256 prefix; source) | Same-iface / caps / ops proof | Lab behavior evidence | Status |
|---|---|---|---|---|---|---|
| unknown | `0df40019f205c72d` / `c7669257422fe537` | 71856 `6798046e189a9aca0ecece8e7668b61d` `5e472717e9bdfbb5` | 66228 `a1e613e434c308b4b79989ef2d169a34` `2d0cf45e3e368b34`; `study17/0df40019f205c72d_v2.comp` | sig= exact (descriptor/IO/LocalSize 64x1x1/SZINP32/memmodel 5348,1); caps drop unused `GroupNonUniformBallot`; All 3→2, Any 1→2, BroadcastFirst 1→0, ShuffleXor 2, barriers 1→5, AtomicIAdd/AtomicOr same | pcfbench all 4 configs 0 mismatches + exact dirty bits; regs 114→68; 0.600→0.559 ms (config 2) | **Upgrade applied** |
| unknown | `0e9d8b7fb18a29a8` / `d8f52575afcc77e4` | 152980 `717be4664656318aba55f5c59e6a30c8` `4f1b5608cc9fa95a` | 151656 `df81aaad8710cb9b8e2317e04b6d93fd` `791bd8613366b141`; `study17/0e9d8b7fb18a29a8_v2.comp` | sig= exact (LocalSize 8x8x1, SZINP32); caps add `GroupNonUniformShuffle`; Any 3→2, add 4 barriers + Shuffle x1 | dispatchbench #0/#1/#4000 0 diff (10M channels, max_ulp=0), 1.11–1.12x (~-0.13 ms/f); SMEM 8448→3728 B | **Upgrade applied** |
| unknown | `2ef93a49dbbed099` / `20234946a427bcad` | 113416 `aead205f917ab99d78fbffee6c481ca4` `1b622ff1d9660179` | 112272 `83ea181c0bc691c3168c577107220fde` `d8d091feda86da6f`; `study13b/2ef93a49dbbed099.comp` | sig= exact, but candidate source reads `bitCount(line_ballot.x)` / `act_ballot.x` (32-lane) while compiled for subgroup 64; drops/double-counts lanes 32–63 | known unsafe; do not install | **Skip** (keep current; study13b never) |
| unknown | `5f131363b01fe111` / `172d0a3d3879a663` | 170660 `8b501939b1e2ec6a139caee5f94cbab4` `53e1a3b7e13ccbe8` | 165988 `ff4286941dd88ad2b4571622587ad4ad` `ff57a81622519dc9`; `study20/r20a/5f131363b01fe111.comp` | sig= exact (bindings 0/3/51–54, LocalSize 8x4x1, memmodel 5348,1); caps add Ballot; adds 67 BroadcastFirst (constant-index uniform buffer reads) | no bit-exact harness (bdabench lacks image support); menu Nsight same-framing -6.8% (18.00→16.78 ms/f), visual clean, hit in night test 3/001127 | **Needs runtime** (hold; source+hash valid) |
| unknown | `683ae5d72270dbab` / `5d9cf99f30b2bd18` | 149492 `fdd91a1fa84cf042a0f9aa1150d8ed2d` `f721d4e4363246a4` | 143104 `150febf1b5ee94145c6598444fa5c93c` `99ceae004a0a8088`; `study18/683ae5d72270dbab.comp` | sig= exact; caps/entry/exec modes identical; only AtomicOr x1 | spirv-val ok, interface/barrier/dirty-track audited; regs 255→168; visual clean in 52-spv menu/fight run; no output harness | **Needs runtime** (low-risk hold) |
| unknown+risky | `7646d6f07cfe5864` / `514681b1dfb0a047` | 272432 `7897b2b964c7ae1e75de03a9f739cb5f` `3aec82d99cc99c7a` | 279856 `d2bef1a2bdd78fea359bb8df00cf01d3` `c5cf1d255bf78396`; `study15/7646d6f07cfe5864.frag` | descriptor sig matches, but candidate adds input BuiltIn `SubgroupId` (Flat) and changes `GroupNonUniformQuad`→`GroupNonUniformShuffle` (QuadSwap→Shuffle x3); All/Any/UMin/UMax/BitwiseOr still present | no output harness; cloud-15d only interface match; M4 subgroup-width risk remains | **Needs runtime** (skip; interface delta + M4) |
| unknown | `935361a738ab9248` / `633439ed24aeb389` | 150192 `ea356e78a0f858d791e668122a79e5a3` `aa6204424f54edd6` | 149348 `f44bae1c8e3ada08d255aae156c1e794` `4b122fd3c0f24409`; `study20/r20c-t2/935361a738ab9248.comp` | sig= exact, caps identical; ops: current Ballot/BallotBitCount/Broadcast x2/Shuffle x5 → candidate Ballot x1 + 1 barrier + Shuffle x5; **source is 32-lane only** (`subgroupBallot(...).x`, peer15 mask) | never returned/verified for wave64; lab notes list it as unreplaced menu shader; would need meta `required_subgroup=32` (current 64) | **Needs runtime** (do not apply under current 64 meta) |
| unknown | `a31f7bf9cc65e227` / `dbcd226e887c32a8` | 55300 `122bd346c43969cb7ffa72e05e5ba30b` `1f993d276bf48f80` | 56824 `116a858620f57cb9cce5c16b9b102415` `969c8849fd2bf053`; `study17/a31f7bf9cc65e227.comp` | sig= exact (BDA push/buffers/uniforms, LocalSize 64x1x1, SZINP32, memmodel 5348,1); caps drop all GroupNonUniform; all subgroup ops replaced by LDS + 9 ControlBarrier; AtomicOr same | dispatchbench #0/#10000/#20000 0 diff, 1.37–1.62x faster (0.074→0.046 ms); dirty-track vsharp.w[9..10]+176 verified; regs 126→49 | **Upgrade applied** |
| unknown+risky | `ba78160c39d50f77` / `148d6a45f4249a38` | 87052 `c4cd33ff6cae8955bcb84742e19da232` `54e70d7fdff1e69b` | 79536 `f5f6bce4440af343d43c89f27f55b0c0` `293b473e6e0f2a77`; `study5/ba78160c39d50f77.comp` | sig= exact; caps/memmodel (`VulkanMemoryModel`, 5348,3)/all opcode counts identical (Any 6, Ballot 1, BallotBitCount 0, Elect/BroadcastFirst, Shuffle/ShuffleXor, etc.) | live-output bit-exact vs `_out.bin` at #0/#1/#1000/#50000/#150000 on 32-lane host, 0 fault bits; 0.29→0.07 ms, regs 168→64 | **Needs runtime** (bit-exact at 32, but VMM ungated + meta min 4..64; AMD wave64 unverified) |
| unknown+risky | `cc0ee5255f797ede` / `2db57d5866f61393` | 11412 `021f53d524c3b0ed8ac09257ea1107ae` `f4e4161aeace1041` | none (no lab SPV/source) | no same-iface candidate exists | untraceable testing3 build; P4/All/QuadSwap subgroup risk | **Skip** (no candidate) |
| unknown | `d50a4cc1d8f9688c` / `51e9822049abc224` | 176560 `ec3a0c82b2707486530e5b28953db73d` `3e7d3bc77e8eebde` | 173572 `66b6e4b7ef210f863ce8bde797451017` `d40270cc68ff8123`; `study20/r20c-t2/d50a4cc1d8f9688c.comp` | sig= exact, caps identical; ops current Ballot/Broadcast x2/Shuffle x5 → candidate Ballot x1 + 1 barrier + Shuffle x5; **source is 32-lane only** (`subgroupBallot(...).x`) | never returned/verified for wave64; would need meta `required_subgroup=32` (current 64) | **Needs runtime** (do not apply under current 64 meta) |
| unknown | `df673177243d1173` / `005023fbad981a8b` | 64192 `19846a3355526923164a9ade561b4c9c` `d5c1736c02412ed3` | 65160 `607498976c6f3b4220042798b705fac3` `bba27cd591738cb4`; `study16/df673177243d1173.comp` | sig= exact (LocalSize 64x1x1, BDA, SZINP32); caps identical; Ballot/BallotBitCount unchanged, Broadcast x1 replaced by 2 barriers; handles `gl_NumSubgroups==1` and `>1` explicitly | dispatchbench bit-exact on #5000/#9800/#15000 incl. sorted ray list + dirty bitmaps; 0.435→0.275 ms (1.58x); regs 112→48 | **Upgrade applied** |
| unknown | `eaa2e4314416a692` / `a79583d754366b13` | 96768 `8ac08161373b639de8f6de80893f3ba1` `7609039f4b29bfa5` | 83948 `c57f3424b69652b0254a319bf9b27777` `85e8c7b087051234`; `study20/r20d/eaa2e4314416a692.comp` | sig= exact (LocalSize 64x1x1, BDA, SZINP32); caps identical; Elect/Ballot/BallotBitCount/BroadcastFirst/UMin/UMax/AtomicIAdd same; current has extra Broadcast x1 and AtomicOr 2→1, ControlBarrier 1→3 | dispatchbench MATCH on #0/#1/#2000/#4000/#6000 (b3/b4/b5/b7 exact, b6 sorted multiset, dirty bitmaps identical), 1.6–10.3x faster | **Upgrade applied** |
| risky | `37eda09a71af8251` / `46991d19236c9631` | 65924 `b31c1c1420459775462d1b9a609c8d42` `77ce7c48218c1577` | identical lab file `b31c1c14…` (`study5/37eda09a71af8251_v3.comp`) | descriptor/exec modes identical (no subgroup ops/LDS/barriers; Float16+Int16 caps) | taabench tol 0, max_err 0.00195 both history paths; meta M1 already fixed (`features=fp16,float_controls_f32`) | **Skip** (keep; already verified v3) |
| risky | `5429ea1e35018eb5` / `f3bbb940ab64083b` | 491004 `f3c3077f0502d0115b5c2b0d5e7ea577` `e01c45574a52b1ad` | none in lab (scratch source only) | no alternative; keep attenuated f3bbb | no GPU/smoke log on disk for the 2D-array shadow layer; meta `bda,float_controls_f32` already present | **Needs runtime** (keep; require 3-interface smoke) |
| risky | `5a05e4de5a0da96b` / `b05b268a63c0c0b7` | 15272 `9b47f02e8b1684d48b465260374f2aca` `0e1f797b20aca025` | identical lab file `9b47f02e…` (`study5/5a05e4de5a0da96b.comp`) | same caps/exec modes (`LocalSize 128,1,1`, Int16+Float16, 3 barriers) | morphbench 0 exact mismatches; 56→32 regs; meta M1 already fixed (`features=fp16,float_controls_f32`) | **Skip** (keep; already verified) |
| risky | `7defe0f5a1a5356a` / `053a165e8272eb58` | 123580 `415fc5f73ae5c1b63c0d254558ce0ac0` `33493cef6a5c3349` | identical lab file `415fc5f7…` | same caps/exec modes/descriptor; QuadSwap + whole-subgroup UMin/UMax/BitwiseOr (M4) | already the lab-identical binary; no alternative; subgroup-width validation outstanding | **Skip** (keep; M4 needs runtime A/B) |
| risky | `bd01272b30f8f199` / `53651946f37ad8d4` | 58248 `0b955a7b8e7aa8ec81c9ad3d4a6bc2fa` `2422beb371e5b79c` | identical lab file `0b955a7b…` (`study16/bd01272b30f8f199_r2.comp`) | same caps/exec modes/descriptor (8x8x1, 1 barrier, Int16/Float16) | source/compile match; lab dispatchbench ch0 had small ULP diffs (max_ulp 22 default, `sigc` ulp 1), other channels 0 diff; meta M1 already fixed (`features=fp16,float_controls_f32`) | **Skip** (keep; no alternative) |

## Applied upgrades (5 `.spv` changes; all `.meta` unchanged)

All five files were copied byte-for-byte from
`lab/amd-audit/replace-amd2/<base>_iface_<iface>.spv`; the same bytes exist under the lab's
non-iface/study5 copies. `python tools/shader_ab.py validate` on every changed pair:
`RESULT: OK (shallow check: magic, version and OpEntryPoint only)`, `meta warnings: none`.

| File (`shaders/…`) | Old MD5 / size | New MD5 / size | New SHA-256 | Recompile proof (glslang 16.7.0 `--target-env vulkan1.3 -V`) |
|---|---|---|---|---|
| `0df40019f205c72d_iface_c7669257422fe537.spv` | `6798046e…` / 71856 | `a1e613e434c308b4b79989ef2d169a34` / 66228 | `2d0cf45e3e368b348cc7712110a74169acd987cbbc0ffa3c8ba88f64ab3fcf74` | `study17/0df40019f205c72d_v2.comp` → same MD5/SHA |
| `0e9d8b7fb18a29a8_iface_d8f52575afcc77e4.spv` | `717be466…` / 152980 | `df81aaad8710cb9b8e2317e04b6d93fd` / 151656 | `791bd8613366b1416b86e394bad3759298650896b79ffb91f2a0d3dab80287e6` | `study17/0e9d8b7fb18a29a8_v2.comp` → same |
| `a31f7bf9cc65e227_iface_dbcd226e887c32a8.spv` | `122bd346…` / 55300 | `116a858620f57cb9cce5c16b9b102415` / 56824 | `969c8849fd2bf0538f7c1e55b3822f077d7a9f8341a2464a43237b4ac2727d2e` | `study17/a31f7bf9cc65e227.comp` → same |
| `df673177243d1173_iface_005023fbad981a8b.spv` | `19846a33…` / 64192 | `607498976c6f3b4220042798b705fac3` / 65160 | `bba27cd591738cb4bf8af13806f014a218f360ff7de67522668c225556bf8bec` | `study16/df673177243d1173.comp` → same |
| `eaa2e4314416a692_iface_a79583d754366b13.spv` | `8ac08161…` / 96768 | `c57f3424b69652b0254a319bf9b27777` / 83948 | `85e8c7b0870512349a72827bbb1123499bf5ae6d70d97d4576ee71cf9b4c97a2` | `study20/r20d/eaa2e4314416a692.comp` → same |

Offline checks after the edits:
- `python tools/shader_ab.py validate` on all 45 `.spv/.meta` pairs: 45 OK / 0 fail, `meta warnings: none`.
- `python tools/shader_ab.py --selftest`: `selftest ok (118 checks)`; `list`: 45 pairs.
- `python tools/validate_repo.py`: `repo checks ok`.
- `shaders/` is git-ignored in this repo, so these edits do not show in `git status` (no repo
  tracking/payload files were touched).

## Meta feature guards (from `META-FEATURES-FIX` / `portability.cpp`)

- All 45 metas were left unchanged from the `META-FEATURES-FIX` state; the tokens parsed are
  `fp16`, `int8`, `bda`, `uniform_std`, `float_controls_f32` (case-sensitive substrings of
  `features=`), plus `required_subgroup` / `min_subgroup` / `max_subgroup`. Standard launchers set
  `KYTY_PORTABILITY_FORCE=1` (gates inactive); non-forced runs use the gates.
- Applied candidates match the existing gates:
  - `0df40019`, `a31f7bf9`, `df673177`, `eaa2e431` declare `PhysicalStorageBufferAddresses(5347)`
    and `SignedZeroInfNanPreserve 32` (`OpCapability 4466`) → meta `features=bda,float_controls_f32`
    is correct; none declares Float16/Int8/VulkanMemoryModel.
  - `0e9d8b7f` declares no BDA and declares `SignedZeroInfNanPreserve 32` → meta
    `features=float_controls_f32` is correct.
  - `required_subgroup` stays valid: `0e9d` = 32 (LocalSize 8x8, two 32-lane subgroups, source uses
    `gl_SubgroupID` 2-slot arrays); `0df` = 64 (LocalSize 64; source has explicit
    `gl_NumSubgroups > 1` and single-subgroup paths); `a31f` = 64 (LocalSize 64, no subgroup ops,
    only LDS+barriers; safe at wave32/64); `df673` = 64 (handles `NumSubgroups==1` and `>1`);
    `eaa2` = 64 (LocalSize 64; wave64 single-subgroup path supported; verified at 32-lane host with
    the 2-subgroup path).
- Unchanged risky safeguards remain: `ba78160c` still declares `VulkanMemoryModel` (no meta token;
  candidate and shipped share this), M4 metas (`7defe0f5`, `7646d6f0`, `ba78160c`, `cc0ee525`) were
  not loosened, `5429` metas keep `bda,float_controls_f32` without `fp16` (SPIR-V has no Float16
  capability).

## Exact validation plan (runtime not run here; no game launch in this pass)

1. **Log hit + zero errors** (normal launch, e.g. `jogar.cmd`; inspect `_Logs/jogar_*.log`):
   - Require all five lines (match kind `iface`, exact filenames):
     - `shader-replace: 0df40019f205c72d translation <t> (iface) -> 0df40019f205c72d_iface_c7669257422fe537.spv iface c7669257422fe537 subgroup 64`
     - `shader-replace: 0e9d8b7fb18a29a8 translation <t> (iface) -> 0e9d8b7fb18a29a8_iface_d8f52575afcc77e4.spv iface d8f52575afcc77e4 subgroup 32`
     - `shader-replace: a31f7bf9cc65e227 translation <t> (iface) -> a31f7bf9cc65e227_iface_dbcd226e887c32a8.spv iface dbcd226e887c32a8 subgroup 64`
     - `shader-replace: df673177243d1173 translation <t> (iface) -> df673177243d1173_iface_005023fbad981a8b.spv iface 005023fbad981a8b subgroup 64`
     - `shader-replace: eaa2e4314416a692 translation <t> (iface) -> eaa2e4314416a692_iface_a79583d754366b13.spv iface a79583d754366b13 subgroup 64`
   - Require **no** `shader-replace: <hash> kept:` / `skipped (` for those five hashes, and **0**
     `Error`/`Fatal`/Vulkan device-loss/`shader-replace` parse failures.
   - All other 40 replacements should hit as before; only `1df15270` may still show `kept:`.
2. **Screenshot / visual check** (6-frame bursts + stills in a hair/shadow/reflection-heavy fight
   and main menu): compare against pre-upgrade build for (a) shadow edges / pale-skin / white-hair
   (0df, 0e9d), (b) hair strands, spline tile coverage and shimmer (a31f, eaa2), (c) Hi-Z AO / ray
   compaction ghosting and reflections (df673, 0e9d). Any regression → revert the single `.spv` to
   the old MD5 above (or temp-test with `KYTY_SHADER_REPLACE` outside the repo).
3. **FPS check** (same fixed camera/fight, ≥45 s steady window, vs pre-upgrade log): compare
   `fps`, `p50`, `p95`, `gpu-busy` median and `gpu-gap`; expect no regression and lab gains
   (`0df` regs 114→68; `0e9d` ~-0.13 ms/f; `a31f` 1.37–1.62x; `df673` 0.435→0.275 ms; `eaa2`
   1.6–10.3x). Optional: `python tools/shader_ab.py compare --baseline-log old.log --candidate-log new.log --visual-ok`.
4. **Hold candidates if revisited**: use `python tools/shader_ab.py prepare --hash <base>
   --iface <iface> --candidate <lab_spv> --workdir <temp outside repo>` and require the same log
   hit, 0 errors, screenshots and fps comparison **plus** their specific blockers:
   - `2ef93a49`: never use `study13b` (`83ea181c`, `.x` ballot truncation).
   - `935361a7` / `d50a4cc1`: do **not** swap with the current `required_subgroup=64` meta; their
     source is 32-lane (`.x` ballot) and needs meta change to `required_subgroup=32` plus wave
     verification.
   - `5f131363`: needs image-bearing harness/output equivalence (67 new BroadcastFirst ops) before
     trusting the visual-only evidence.
   - `683ae5d7`, `7646d6f0`, `ba78160c`: no bit-exact proof on AMD/wave64 (7646 also adds a
     `SubgroupId` input and changes Quad→Shuffle; ba78160c has ungated VulkanMemoryModel and
     min/max subgroup 4..64).
   - `cc0ee525`: no candidate; keep only as documented untraceable risk.
   - `5429` `f3bbb`: keep; require one smoke run with all three iface lines (`ebc6`, `e2f8`,
     `f3bbb`), no `kept:` for 5429, normal hair/shadow visuals; source exists only in scratch.


## Runtime verification (2026-12-23)
- 260s smoke with upgraded shaders: GAME SMOKE PASS, 0 Error/Fatal, all five replacement lines loaded (0df40019/a31f7bf9/df673177/eaa2e431 subgroup 64, 0e9d8b7f subgroup 32), no kept lines; tutorial ~58-60 fps; visual_guard clean.
