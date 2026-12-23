# Shader replacement `.meta` feature fixes

Scope: metadata-only follow-up to `docs/REPLACEMENT-INTEGRITY.md` (§4 M1-M3) and
`docs/COLOR-SHADER-AUDIT.md`. Edited files: 39 `shaders/*.meta` sidecars plus this document.
No `.spv`, emulator source, launch script, release payload or `.crush` file was touched; no
commit/push and no game launch. The 45 shipped `.spv` SHA-256 values were re-checked against
`docs/REPLACEMENT-INTEGRITY.md` and are byte-identical.

## Verdict

- **M1 (Float16 gate): fixed for all 3 files** - added `fp16` to `37eda09a71af8251`,
  `5a05e4de5a0da96b`, `bd01272b30f8f199`. Their SPIR-V declares `Float16` + `Int16` +
  `DenormPreserve 16` + `SignedZeroInfNanPreserve 16/32`.
- **M2 (BDA gate): fixed for all 16 files** - added `bda` to the 16 `.meta` files whose SPIR-V
  declares `PhysicalStorageBufferAddresses` but lacked `features=bda`. Four other BDA-using
  metas already had it (`683ae5d7`, `7defe0f5`, `ccad416e`, `d50a4cc1`).
- **M3 (`float_controls_f32`): fixed for all 39 missing files** - every one of the 45 shipped
  SPIR-V modules declares `OpCapability SignedZeroInfNanPreserve` and
  `OpExecutionMode SignedZeroInfNanPreserve 32`, so all 45 metas now declare
  `float_controls_f32`.
- **M4 subgroup-width issues are not feature mismatches** and were deliberately left unchanged
  (see "Files deliberately left unchanged / unresolved").
- **VulkanMemoryModel (`ba78160c`) cannot be gated by `.meta`** in this engine build: the loader
  has no keyword for it. `ba78160c` received only its valid `bda,float_controls_f32` tokens;
  the VulkanMemoryModel/Int64 caveat remains for an emulator-side change and is documented below.

## Engine semantics (verified in `ufc6rel/src/KytyPS5-UFC6-v135`)

- `src/graphics/host_gpu/portability.cpp:169-205` `ParseReplacementMeta`: reads `key=value`
  lines, strips `#` comments. The `features` value is matched by **case-sensitive substring**
  (`val.find(...)`) for exactly five tokens:
  - `fp16` -> `needs_fp16`
  - `int8` -> `needs_int8`
  - `bda` -> `needs_bda`
  - `uniform_std` -> `needs_uniform_std`
  - `float_controls_f32` -> `needs_float_ctrl`
  Unknown tokens (including any `vulkan_memory_model` spelling) are silently ignored. A later
  duplicate `features=` line overwrites the earlier one, so each `.meta` keeps a single
  `features=` line.
- `portability.cpp:207-210` `ReplacementCompatible`: returns `true` immediately when
  `!g_state.initialized || g_state.force`; `force` is `EnvTruthy("KYTY_PORTABILITY_FORCE")`
  (`portability.cpp:294`). Standard launches set `KYTY_PORTABILITY_FORCE=1` (`jogar.ps1:207`,
  `precarregar-cache.ps1:179`, `profiles/default-07.ufcprofile.json:56`, `tools/ufcprofile.py:75`),
  so these feature gates are **inactive in forced launches** and only act as guards in
  non-forced/portable launches.
- Feature checks (`portability.cpp:263-282`) and their device flags (`portability.cpp:308-312`):
  - `fp16` requires `features12.shaderFloat16 == VK_TRUE` (`g_state.has_fp16`). The engine only
    enables `shaderFloat16` when `native_float16` holds (`vulkanWindow.cpp:1105-1110`):
    `supported shaderFloat16 && shaderDenormPreserveFloat16 && shaderSignedZeroInfNanPreserveFloat16`.
    The three M1 SPVs declare exactly `Float16`, `DenormPreserve 16` and
    `SignedZeroInfNanPreserve 16`, so the gate matches their requirements.
  - `bda` requires `features12.bufferDeviceAddress == VK_TRUE` (`g_state.has_bda`). Device
    selection already requires `bufferDeviceAddress` (`vulkanWindow.cpp:76`, checked at
    `vulkanWindow.cpp:304-305`), so any device that reaches `Portability::Init` has
    `has_bda == true`. Adding `features=bda` **cannot reject a replacement on RDNA1** (or any
    accepted device); it only encodes the SPIR-V requirement.
  - `float_controls_f32` requires
    `float_controls.shaderSignedZeroInfNanPreserveFloat32 == VK_TRUE`
    (`g_state.has_float_ctrl_f32`). This is exactly the Vulkan property required by
    `OpExecutionMode SignedZeroInfNanPreserve 32`, which all 45 SPVs declare. AMD RDNA/RDNA1
    float-controls support reports it true; if a host reported false it could not legally run
    these SPIR-V modules anyway, so skipping to the guest translation is the correct fallback.
  - `int8` requires `features12.shaderInt8 == VK_TRUE`; no shipped SPV declares `Int8`
    capability, so no meta uses it.
  - `uniform_std` requires `features12.uniformBufferStandardLayout == VK_TRUE`; it is not a
    SPIR-V capability and no shipped SPV requires it via metadata, so no meta uses it.
- Rejection is handled in `src/graphics/shader/recompiler/ShaderRecompiler.cpp:830-840`:
  a rejected `.spv` logs `shader-replace: ... skipped (...): <reason>` and (with
  `KYTY_REPLACE_PORTABLE_V2=1`) may fall back to the interface-keyed file or the guest
  translation; it is never a crash path.
- Other relevant capabilities with no `.meta` keyword:
  - `StorageBuffer16BitAccess` (7 SPVs: `5429` x3, `935361a7`, `ccad416e`, `d50a4cc1`,
    `e6869730`): engine globally requires `storageBuffer16BitAccess`
    (`vulkanWindow.cpp:63-65`, checked at `293-295`), so always enabled.
  - `Int64` (4 SPVs: `5f131363`, `7646d6f0`, `7defe0f5`, `ba78160c`): engine globally requires
    and enables `shaderInt64` (`vulkanWindow.cpp:1074,1099`), so always enabled.
  - `Int16` (8 SPVs: `37eda09a`, `5a05e4de`, `bd01272b`, `8c58173e`, `fea7abc8`, `5429` x3):
    no `.meta` token exists (`shaderInt16` is not part of the meta vocabulary). Note that
    `device_features.shaderInt16` is only assigned inside the `amd_ffx_features` branch
    (`vulkanWindow.cpp:1167`); this is an engine-device-feature question, not fixable in
    `.meta`, and was left alone.
  - 16-bit float-control execution modes `DenormPreserve 16` / `SignedZeroInfNanPreserve 16`
    (8 SPVs: `37eda09a`, `5a05e4de`, `bd01272b`, `8c58173e`, `fea7abc8`, `5429` x3): no `.meta`
    token maps to `shaderDenormPreserveFloat16` / `shaderSignedZeroInfNanPreserveFloat16`.
    For the 5 `Float16` SPVs the new `fp16` gate covers them indirectly through
    `native_float16`; the 3 `5429` SPVs have no metadata guard for these 16-bit modes.
  - `VulkanMemoryModel` (`ba78160c` only): no `.meta` keyword; the engine enables
    `features12.vulkanMemoryModel` only in the DLSS-G path (`dlssg.cpp:742-746`). Since only
    `.meta` and this doc may be edited, it cannot be gated here. Adding a fake token would be
    ignored by the parser and only mislead; do not add one. Engine-side fix (new
    `ParseReplacementMeta` token + `g_state.has_vulkan_mem_model` from `features12`) is the
    proper follow-up.

## Exact `.meta` changes

All edits preserve existing comments and each file's existing line endings (CRLF for 42 metas,
LF for the three `5429ea1e35018eb5_iface_*` metas). All 45 files were validated with
`python tools/shader_ab.py validate --spv ... --meta ...` -> `RESULT: OK` (45/45), and
`python tools/shader_ab.py --selftest` -> `selftest ok (118 checks)`.

Legend: `A` = appended a new `features=` line at end of file; `E` = extended existing
`features=` line in place. Comments were not modified.

| File (`shaders/...`) | Change |
|---|---|
| `049c677f85fc3962_iface_b91169326feed3a6.meta` | A: `features=float_controls_f32` |
| `0df40019f205c72d_iface_c7669257422fe537.meta` | A: `features=bda,float_controls_f32` |
| `0e9d8b7fb18a29a8_iface_d8f52575afcc77e4.meta` | A: `features=float_controls_f32` |
| `1cbda4f8babf50a0_iface_5414ed41603fec20.meta` | A: `features=float_controls_f32` |
| `2398a94b8882c303_iface_fa2ba49a8d3a931e.meta` | A: `features=float_controls_f32` |
| `2ef93a49dbbed099_iface_20234946a427bcad.meta` | A: `features=bda,float_controls_f32` |
| `37eda09a71af8251_iface_46991d19236c9631.meta` | A: `features=fp16,float_controls_f32` |
| `423a08a8032c6233_iface_7d73529f8e1a42f5.meta` | A: `features=float_controls_f32` |
| `4b2e6b1318fe062e_iface_68473e5732b7f136.meta` | A: `features=float_controls_f32` |
| `505c73f3aa713b00_iface_3640a94c5f327e1b.meta` | A: `features=bda,float_controls_f32` |
| `5429ea1e35018eb5_iface_e2f8c63357d4d37f.meta` | A: `features=bda,float_controls_f32` (LF kept) |
| `5429ea1e35018eb5_iface_ebc6bb5a670c5b1c.meta` | A: `features=bda,float_controls_f32` (LF kept) |
| `5429ea1e35018eb5_iface_f3bbb940ab64083b.meta` | A: `features=bda,float_controls_f32` (LF kept) |
| `5a05e4de5a0da96b_iface_b05b268a63c0c0b7.meta` | A: `features=fp16,float_controls_f32` |
| `5f131363b01fe111_iface_172d0a3d3879a663.meta` | A: `features=bda,float_controls_f32` |
| `7646d6f07cfe5864_iface_514681b1dfb0a047.meta` | A: `features=bda,float_controls_f32` |
| `78f6d988020c9665_iface_6107a84211ece0f3.meta` | A: `features=float_controls_f32` |
| `80843122128bd2a6_iface_293415278c806cf8.meta` | A: `features=float_controls_f32` |
| `8ea8643a6be5c986_iface_3bb7b1025c9846a0.meta` | A: `features=float_controls_f32` |
| `9030fc64062e3620_iface_16dc889628878750.meta` | A: `features=bda,float_controls_f32` |
| `935361a738ab9248_iface_633439ed24aeb389.meta` | A: `features=bda,float_controls_f32` |
| `a31f7bf9cc65e227_iface_dbcd226e887c32a8.meta` | A: `features=bda,float_controls_f32` |
| `ade917edf1af1123_iface_600d7febdb6350e4.meta` | A: `features=float_controls_f32` |
| `ba78160c39d50f77_iface_148d6a45f4249a38.meta` | A: `features=bda,float_controls_f32` (VMM/Int64 still ungated) |
| `bd01272b30f8f199_iface_53651946f37ad8d4.meta` | A: `features=fp16,float_controls_f32` |
| `bf924ea020a1e2e4_iface_47e3bacf9f70ffb1.meta` | A: `features=float_controls_f32` |
| `c45d30e208a5eafb_iface_b91169326feed3a6.meta` | A: `features=float_controls_f32` |
| `cc0ee5255f797ede_iface_2db57d5866f61393.meta` | A: `features=float_controls_f32` |
| `cc724e02334703a8_iface_6125869c297b0fc3.meta` | A: `features=float_controls_f32` |
| `ccad416e65279d53_iface_74655cd49fa9a672.meta` | E: `features=bda` -> `features=bda,float_controls_f32` |
| `d50a4cc1d8f9688c_iface_51e9822049abc224.meta` | E: `features=bda` -> `features=bda,float_controls_f32` |
| `df673177243d1173_iface_005023fbad981a8b.meta` | A: `features=bda,float_controls_f32` |
| `e68697303300ac9e_iface_229298308dae22ed.meta` | A: `features=bda,float_controls_f32` |
| `eaa2e4314416a692_iface_a79583d754366b13.meta` | A: `features=bda,float_controls_f32` |
| `eb327e4a9a3a8d57_iface_b3995baf76c6ff0a.meta` | A: `features=float_controls_f32` |
| `ec873fd17a27ea9e_iface_b703147a73394ffb.meta` | A: `features=float_controls_f32` |
| `f30163c1e33cef26_iface_4a5e325d536220fb.meta` | A: `features=bda,float_controls_f32` |
| `f390c8f7f6df562c_iface_600d7febdb6350e4.meta` | A: `features=float_controls_f32` |
| `fea7abc8f8264e95_iface_cb88fcf8b72525c5.meta` | E: `features=fp16` -> `features=fp16,float_controls_f32` |

Note on recorded hashes: `docs/HAIR-F3BBB-FIX.md` records the pre-edit 32 B
`5429ea1e35018eb5_iface_f3bbb940ab64083b.meta` (`437fd487...`). All three `5429` metas are
now 64 B with SHA-256 `c758eeac37e102e1718cfb48ea439f66b4f625cc09f38ca629de334219aa944c`
(MD5 `40f1562e2de69a8cedde5df3c7a51483`). That doc is outside the allowed edit scope and was
not updated; its 32 B value is historical.

## Files deliberately left unchanged

These 6 metas already matched their SPIR-V and were not modified (byte-identical):
- `46328ab47f62679d_iface_487b040a07674f01.meta` (`features=float_controls_f32`)
- `683ae5d72270dbab_iface_5d9cf99f30b2bd18.meta` (`features=bda,float_controls_f32`)
- `72122c802f09d293_iface_adf41d71b7f6f8ab.meta` (`features=float_controls_f32`)
- `7defe0f5a1a5356a_iface_053a165e8272eb58.meta` (`features=bda,float_controls_f32`)
- `8c58173ea55386e4_iface_ed36b75a914f3d0d.meta` (`features=fp16,float_controls_f32`)
- `ca552b5bf4a57833_iface_67569a40211aefcc.meta` (`features=float_controls_f32`)

Left unchanged / unresolved by design:
- **M4 subgroup metadata** (`7defe0f5`, `7646d6f0`, `ba78160c`, `cc0ee525`, `46328ab4`): these
  need runtime/subgroup validation, not feature tokens; no subgroup values were altered.
- **`ba78160c` VulkanMemoryModel/Int64**: `bda` + `float_controls_f32` added, but VMM has no
  `.meta` keyword and remains a source-level follow-up (engine only enables VMM via DLSS-G).
- **SPIR-V `Int16` and 16-bit float-control modes**: no `.meta` vocabulary; noted above.
- **`5429` x3 without `fp16`**: these SPIR-V modules have `Int16` + `StorageBuffer16BitAccess`
  + `DenormPreserve 16` + `SignedZeroInfNanPreserve 16`, but do **not** declare the SPIR-V
  `Float16` capability. Adding `fp16` would be an over-claim against their declared
  capabilities, so only `bda,float_controls_f32` was added.
- **`int8` / `uniform_std`**: no shipped SPV declares `Int8` capability or requires these
  metadata gates; not added.
- No `.spv`, config, script or emulator source files were modified. All 45 SPV SHA-256 values
  still match `docs/REPLACEMENT-INTEGRITY.md`.

## Verification performed

- `python tools/shader_ab.py validate --spv <each> --meta <each>`: 45 OK / 0 fail, `meta warnings: none`.
- `python tools/shader_ab.py --selftest`: `selftest ok (118 checks)`.
- `python tools/shader_ab.py list`: `pairs=45 (shaders/*.spv + paired .meta)`.
- `python tools/validate_repo.py`: `repo checks ok`.
- Python SPIR-V scan of all 45 `.spv`: every file has `OpExecutionMode SignedZeroInfNanPreserve 32`;
  5 `Float16` capability files (`37eda09a`, `5a05e4de`, `bd01272b`, `8c58173e`, `fea7abc8`) of
  which the 3 lacking `fp16` were gated; 20 `PhysicalStorageBufferAddresses` files (4 pre-existing
  `bda`, 16 added); 0 `Int8` files; `ba78160c` is the only `VulkanMemoryModel` file.
- All 45 SPV SHA-256 values confirmed present in `docs/REPLACEMENT-INTEGRITY.md` (no SPV edits).
