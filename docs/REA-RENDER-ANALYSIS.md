# UFC 6 / KytyPS5 AMD RDNA1 — Render, Color and Post-Processing Analysis (REA + Static)

Scope: document the render/runtime pipeline of this release from guest PM4 submission to
Vulkan presentation, the RDNA1 barycentric layer, shader translation/replacement, FSR,
post-processing, shadows, color/HDR, texture/readback/SRT/HTile paths, and separate
GPU work from CPU and compile-time cost. Evidence is from the shipped layer DLL, the shipped
emulator executable, the launcher/configs and the matching source tree.

Placeholders used below: `<REPO>` = this repository root; `<SRC>` = the matching KytyPS5 source
tree (`src/` layout); `<GAME>` = the user-supplied PPSA23566 01.004 dump (not in the repo).

---

## 0. Evidence, tool coverage and limits

Artifacts analyzed:

| Artifact | Method | Result / evidence |
|---|---|---|
| `<REPO>/rdna1/ufc6_barycentric_layer.dll` | REA 7.1.0 CLI (`rea analyze`, `search --kind procedures/strings`, `xrefs`, `procedure-references`, `decompile`, `inspect-native-instruction`; Ghidra 12.2, ephemeral PE import) | Full PE overview: 7 segments, 918 procedures, 564 strings, SHA-256 `8d9b50d0…1d9e`; evidence IDs `ev_4ccc3fd1…` (overview), `ev_ed22977a…` (procedure search), `ev_81357eb8…` (decompile `FUN_1800037a0`), `ev_a97954b5…` (incoming refs). |
| `<REPO>/kyty_emulator.exe` | PE/string/offset scan (Python `pefile` + exact byte search), cross-checked against `<SRC>` and `<REPO>/source/kytyps5-ufc6-rdna1.patch` | PE image base `0x140000000`, entry `0x188e324`; key string file offsets listed in §9. A full REA Ghidra import of the 35 MB executable did not complete within the analysis budget and was stopped; no emulator function decompilation is claimed. |
| `<REPO>/UFC6-Launcher.exe` | UTF-16 string scan | `KYTY_SHADOW_INTERVAL` at file `0x591a8`, `0.0` at `0x591d8`, `KYTY_FSR_SHARPNESS` at `0x591e0`, visual preset names at `0x56470+`. |
| `<SRC>` | Static source reading; HEAD `554b8f6` at analysis time (`fix(launcher): disable FSR RCAS sharpening to stop hair sparkle`; `source/README.md` patched tree was `e6f7b413995362b7dace9700a588ff83a7cd2ee8` at analysis time and is now `afe6e52`) | Exact line/function evidence below. |
| Configs/visual JSON | JSON inspection and offset/byte comparison | Current shipped states and patch offsets in §6 and §9. |

Limits to keep in mind:

- REA MCP tools were not directly exposed to this session; the same REA engine was driven through
  its CLI (`rea.mjs`). The layer DLL analysis is complete; the emulator evidence is string/offset +
  source/patch, not decompiled functions.
- The guest `eboot.bin` is not in the repo. Guest patch offsets are from the shipped visual JSONs
  and `portheon-patch.json`; their runtime effect is inferred from byte patterns and docs, not from
  a live `eboot` disassembly here.
- No live capture/run was done. FSR runtime internals and the FSR 3.1.6 RCAS shader were not
  decompiled; RCAS behavior is established from the FFX API fields passed by the emulator.
- The exact emitter of the single observed `Bc5UnormBlock` log warning was not located in source;
  see §8.

---

## 1. Pipeline overview

```text
Guest (PS5 eboot/GNM)
  PM4 packets (draw / dispatch / metadata)
        │
        ▼
<SRC>/src/graphics/guest_gpu/command_processor/*  (guest_gpu PM4 decode)
        │
        ▼
RenderExecutor::DrawIndex / DrawAuto / DispatchDirect / DispatchIndirect
  <SRC>/src/graphics/host_gpu/renderer/renderDraw.cpp:7044+, renderCompute.cpp:2443+
        │  skip shadow-atlas draws (KYTY_SHADOW_INTERVAL)
        │  pipeline/program lookup → shader translation / replacement / skip
        │  resource materialization (SRT, buffers, images, HTile sync)
        ▼
Vulkan graphics pipelines / compute pipelines + descriptor sets
  ExecutePreparedDraw (renderDraw.cpp:5738+) · DispatchDirect
  CommandScheduler command buffers / barriers (commandScheduler.cpp)
        │
        ▼
Guest video-out image (render scale 0.5/0.7/0.8 internal → 1920×1080)
        │
        ├─ optional PS5 Pro/PSSR2 request → FSR 3.1.6 (FFX runtime, external DLL)
        │        renderPssr.cpp:790+ → fsr.cpp Create/Dispatch
        ▼
Presenter / Swapchain (swapchain.cpp)
  PrepareFrame → CopyFrom → blit/FXAA → swapchain image → vkQueuePresentKHR
        │
        ▼
Windows swapchain (SDR UNORM sRGB-nonlinear, or HDR10 PQ only with --hdr)
```

Additional RDNA1-specific path at pipeline creation:

```text
vkCreateShaderModule (emulator SPIR-V)
  → <REPO>/rdna1/ufc6_barycentric_layer.dll  FUN_1800037a0 (traceCreateShaderModule)
      SPV_KHR_fragment_shader_barycentric → SPV_AMD_shader_explicit_vertex_parameter
  → amdvlk (RDNA1)
```

---

## 2. Guest draw/dispatch → Vulkan

### 2.1 Draw path

- `RenderExecutor::DrawIndex` (`<SRC>/src/graphics/host_gpu/renderer/renderDraw.cpp:7044`)
  processes a guest indexed draw: empty-count early out, shadow-atlas skip, metadata/copy/resolve
  handling, vertex/pixel shader validation, topology, index source, then `PrepareDrawRenderState`
  (line 4036) and either a draw-template fast path or `ExecutePreparedDraw` (line 5738).
- `ExecutePreparedDraw` does the Vulkan emit: vertex/index binds, descriptor/flattened-SRT updates,
  push constants, dynamic state, `CommandScheduler::BeginRendering`, draw call recording. In the
  template fast path it keeps render-target transitions lazy so consecutive draws stay in one
  rendering instance (lines 5766–5792).
- Draws that fail the shadow-atlas test return **before** shader/resource lookup
  (`SkipShadowAtlasDraw` at lines 7010–7037, call inside `DrawIndex` immediately after the
  empty-draw check). This saves both guest/CPU preparation and GPU draws.

### 2.2 Dispatch path

- `RenderExecutor::DispatchDirect` (`renderCompute.cpp:2443`) and `DispatchIndirect`
  (`renderCompute.cpp:3157`) handle compute: zero-size early out, guest CS lookup via
  `PipelineCache::GetComputeProgram`, deferred dirty-read checks (`KYTY_DEFER_DIRTY_READS`),
  optional deferral (`may_defer`), `DebugSkipShader`, compute fast path (`KYTY_COMPUTE_FAST_PATH`),
  metadata/HTile handling and dispatch recording.
- Memory dependencies use the buffer/texture cache write tracking and the command scheduler's
  chained-dispatch / indirect-in-chain switches (`KYTY_COMPUTE_CHAIN`, `KYTY_INDIRECT_IN_CHAIN`,
  `KYTY_THREADCOUNT_MERGE`, `KYTY_LATER_ACCESS`; behavior gated in
  `<SRC>/src/graphics/host_gpu/portability.cpp:314-340,375-392`). `KYTY_PORTABILITY_FORCE=1`
  bypasses the AMD gating: measured tutorial median **43.8 → 59.5 fps**, `gpu-busy`
  **21.35 → 15.45 ms/frame** (`docs/PERF-AB-RESULTS.md`).

### 2.3 Presentation path

- `Swapchain::SelectFormat` (`swapchain.cpp:866-899`) chooses format/color space; `Create`
  (line 911+) creates the swapchain, views and semaphores.
- `Presenter::PrepareFrame` (`swapchain.cpp:1820-1834`) converts an sRGB guest frame format to
  UNORM for the presentation frame pool, then copies the guest video-out image. `Swapchain::Present`
  (`swapchain.cpp:1745`) and the `Presenter` (lines 1892–2005) do the blit (and optional FXAA) and
  `vkQueuePresentKHR`. Presentation runs on its own `present_scheduler` on the same queue
  (`swapchain.cpp:844`), so its GPU work can show up in render `gpu-gap`.

---

## 3. RDNA1 barycentric layer (`ufc6_barycentric_layer.dll`)

### 3.1 Why it exists

The RDNA1 AMD driver exposes `VK_AMD_shader_explicit_vertex_parameter` but not
`VK_KHR_fragment_shader_barycentric`. The emulator requires the KHR feature
(`<SRC>/src/graphics/presentation/window/vulkanWindow.cpp:245-289`:
`fragment_barycentric.fragmentShaderBarycentric` is checked as a required feature) and enables it
(`vulkanWindow.cpp:1133-1150`), and emits `SPV_KHR_fragment_shader_barycentric` with built-ins
`BaryCoordKHR`/`BaryCoordNoPerspKHR` (`spirvEmitterModule.cpp:554-555,909-918`). The layer makes
the emulator see the KHR capability while translating the SPIR-V to the AMD extension.

### 3.2 REA function/call-graph evidence (layer DLL)

| Address (VA) | Name / role | Evidence |
|---|---|---|
| `0x1800012d0` | `ufc6_layer_Negotiate` (`vkNegotiateLoaderLayerInterfaceVersion`) | REA procedure search (exported symbol) |
| `0x1800015d0` | `ufc6_layer_CreateInstance` (`vkCreateInstance` alias) | REA procedure search |
| `0x180001770` | `ufc6_layer_CreateDevice` (`vkCreateDevice` alias) | REA procedure search |
| `0x180001d40` | `ufc6_layer_EnumerateDeviceExtensionProperties` | REA procedure search |
| `0x1800023e0` | `ufc6_layer_GetPhysicalDeviceFeatures2` | REA procedure search |
| `0x180002500` | `ufc6_layer_GetPhysicalDeviceFragmentShaderBarycentricFeaturesKHR` | REA procedure search |
| `0x180002600` | `vkGetInstanceProcAddr` (layer export) | REA incoming refs: returns `FUN_1800037a0` via data at `0x180002c12` |
| `0x180007c9e` | `vkGetDeviceProcAddr` data entry for `FUN_1800037a0` | REA incoming refs |
| `0x1800037a0` | `traceCreateShaderModule` / `RewriteBarycentricSpv` (inlined, non-contiguous body `0x1800037a0–0x180004280` + `0x180004290–0x1800044f89`, ~6.1 KB) | REA `decompile` (+34,666-char pseudocode); `inspect-native-instruction` at `0x18000397d` = `LEA RDX,[0x18002aff3]` (string `SPV_KHR_fragment_shader_barycentric`), procedure `0x1800037a0` |

REA `xrefs` to the string at `0x18002aff3` returned `0x18000397d`, `0x180004278`, `0x1800042cb`,
`0x180004cd1`, all inside `FUN_1800037a0`.

Decompiled `FUN_1800037a0` key facts (line numbers from REA pseudocode, evidence bundle
`ev_81357eb8…`):

1. Resolves downstream `vkCreateShaderModule` via `pfnNextGetDeviceProcAddr` (pseudocode line 121);
   `FUN_1800037a0` is the wrapper that both rewrites and forwards the call.
2. Honors `UFC6_NO_BARY_REWRITE` (line 144) and `UFC6_BARY_PROBE_FLAT` (line 826), optional dumps
   via `UFC6_LAYER_REWRITTEN_DIR` (line 619), `UFC6_LAYER_SPV_DIR` / `UFC6_LAYER_TRACE` (lines 684–695).
3. Parses SPIR-V words: looks for `OpExtension` 35 (`SPV_KHR_fragment_shader_barycentric`), built-in
   `BaryCoordKHR` (decoration `BuiltIn` 5286) and rejects `PerVertexKHR` (5285) / `BaryCoordNoPerspKHR`
   (5287); requires exactly one barycentric input variable of vec3 float in Input storage class.
4. Rewrites:
   - extension string → `SPV_AMD_shader_explicit_vertex_parameter`;
   - capability 5284 → 52 (`CapabilityInterpolationFunction`);
   - `BuiltIn BaryCoordKHR` (5286) → `BuiltIn BaryCoordSmoothAMD` (4995);
   - input variable type vec3 → newly allocated vec2 type (`OpTypeVector` + `OpTypePointer`);
   - constant `OpAccessChain` index `1 → 0`, `2 → 1`; rejects non-constant or other indices;
   - emits new constants (0/1) and increments the SPIR-V bound.
5. Logs `ufc6 layer: SPV_KHR_fragment_shader_barycentric module rewritten to
   SPV_AMD_shader_explicit_vertex_parameter` or `NOT rewritten` (source lines 932–939).

Source correspondence: `<REPO>/rdna1/ufc6_barycentric_layer.cpp:693-895` (`RewriteBarycentricSpv`),
`896-968` (`traceCreateShaderModule`), `1409-1486` (`ufc6_layer_CreateDevice`),
`1487-1538` (`EnumerateDeviceExtensionProperties`), `1540-1574` (`GetPhysicalDeviceFeatures2` and KHR getter).
This works because the emulator reads only barycentric components 1 and 2 of the vec3 KHR value via
constant indices (`spirvEmitterFlow.cpp:251-263` / `EmitBuiltinU32` component+1), which become
components 0 and 1 of the AMD vec2.

### 3.3 Device/feature interception

- `ufc6_layer_CreateDevice` (`ufc6_barycentric_layer.cpp:1409-1486`):
  - strips `VK_KHR_fragment_shader_barycentric` from `ppEnabledExtensionNames` (driver rejects it);
  - if running inside `kyty_emulator`, requests `VK_AMD_memory_overallocation_behavior` with
    `VK_MEMORY_OVERALLOCATION_BEHAVIOR_ALLOWED_AMD` (disable with `UFC6_NO_MEM_OVERALLOC=1` or
    `UFC6_MEM_OVERALLOC=0`);
  - forces any `VkPhysicalDeviceFragmentShaderBarycentricFeaturesKHR` in the device create `pNext`
    chain to `fragmentShaderBarycentric = VK_FALSE` before forwarding.
- `ufc6_layer_EnumerateDeviceExtensionProperties` (`:1487-1538`) appends
  `VK_KHR_fragment_shader_barycentric` and `VK_AMD_shader_explicit_vertex_parameter` to the driver list.
- `ufc6_layer_GetPhysicalDeviceFeatures2` (`:1540-1558`) and
  `ufc6_layer_GetPhysicalDeviceFragmentShaderBarycentricFeaturesKHR` (`:1560-1574`) force
  `fragmentShaderBarycentric = VK_TRUE` and return success.
- `vkGetInstanceProcAddr`/`vkGetDeviceProcAddr` (`:1576-1767`) route `vkCreateShaderModule` to
  `traceCreateShaderModule`; `vkCreateGraphicsPipelines` to `traceCreateGraphicsPipelines`.

### 3.4 Other layer behavior (not barycentric, but in the same DLL)

- **FSR frame-generation draw-without-bind crash guard** (`ufc6_barycentric_layer.cpp:114-193,
  1183-1344`): tracks the last pipeline created per `VkRenderPass` and pipeline binds per command
  buffer; if a `vkCmdDraw`/`vkCmdDrawIndexed` reaches the driver without a bound graphics pipeline
  (amdvlk null-derefs), it binds the newest pipeline for the current render pass first. Toggle:
  `UFC6_LAYER_TRACE`; this is the README "guards the FSR frame-generation draw-without-bind crash".
- **Pipeline creation filtering** (`:499-631`): optional `UFC6_R11B10_NO_BLEND=1` disables blending
  on `VK_FORMAT_B10G11R11_UFLOAT_PACK32` color attachments; optional trace via `UFC6_LAYER_TRACE`.
- **Precompile progress overlay** (`:214-393,479-485`): when the process is `kyty_emulator`, sets
  `KYTY_PRECOMPILE_PROGRESS=1` and tails the log/stdout to print `[ufc6] N% …` progress and pipeline
  counts.
- **Optional in-process game patches** (off by default, only when env set and byte pattern matches):
  - `UFC6_VIDEO_60FPS=1` patches `eboot`/module RVA `0xF30E49` (`B8 01 00 29 80` → `31 F6 90 90 90`),
    clamping `VideoOutSetFlipRate` to every vblank;
  - `UFC6_VRAM_BUDGET_NO_RESERVE=1` patches `0xDBDBAB` (`48 29 D0` → NOPs), removing the 12.5% VRAM
    reserve; `UFC6_FORCE_VRAM_BUDGET_MIB=<n>` replaces the budget getter at `0xDBDA40` with a
    `mov rax, mib<<20; ret`.
- **Per-frame cost of the layer:** shader rewriting and pipeline tracking are once per shader /
  pipeline creation (CPU, compile/prewarm time). Per-draw work is only map lookup + mutex in the
  draw guard and spare wrappers (`traceCmd*` forward calls), negligible; no GPU work is added.

---

## 4. Shader translation, SPIR-V replacement, skips and DCE

### 4.1 Translation and barycentric emission

Flow in `<SRC>/src/graphics/shader/recompiler/`:

1. Guest RDNA2 ISA decode → IR (`ShaderRecompiler.cpp` phases: decode, CFG, IR, passes, SPIR-V emit).
2. Frontend maps pixel shader barycentric VGPRs to IR stage inputs
   (`frontend/translate/Translate.cpp:1610-1620`):
   `ps_perspective_center_vgpr → BaryCoordSmooth`, `ps_perspective_sample_vgpr →
   BaryCoordSmoothSample`, `ps_perspective_centroid_vgpr → BaryCoordSmoothCentroid`.
3. Backend emits SPIR-V (`backend/spirv/spirvEmitterModule.cpp`):
   `BuiltIn BaryCoordKHR` (line 554) / `BuiltIn BaryCoordNoPerspKHR` (555), vec3 f32 type (618–619),
   requires capability `FragmentBarycentricKHR` and extension `SPV_KHR_fragment_shader_barycentric`
   (909–918).
4. Barycentric reads use component+1 (`spirvEmitterFlow.cpp:251-263`; centroid/sample paths use
   `InterpolateAtCentroid`/`InterpolateAtSample` at lines 64–70, 103–110 and cache the vec3 result
   in `centroid_barycentrics`/`sample_barycentrics`).
5. `Spirv::EmitProgram` → `ApplyShaderReplacement` (`ShaderRecompiler.cpp:1178`) → optional
   `RunLightweightSpirvOpt`.

See `docs/PERF-AB-RESULTS.md` and `docs/PERFORMANCE-NEXT.md` for the observed `shader-replace:`
lines; the log line is authoritative for whether a replacement actually ran.

### 4.2 SPIR-V replacement keys and metadata

`ApplyShaderReplacement` (`ShaderRecompiler.cpp:776-861`) checks files only for guest hashes that
have a 16-hex-named `.spv` in `KYTY_SHADER_REPLACE`:

- **Exact key:** `<guesthash16>_<translated_xxh3_16>.spv`, where `translated` is XXH3-64 of the
  generated SPIR-V (`ShaderRecompiler.cpp:799-802`). Keeps the translation's descriptor bindings
  and push constants, so a changed translator (different xxh3) leaves the translation in place.
- **Interface key:** `<guesthash16>_iface_<iface16>.spv`, where `iface` is
  `ComputeInterfaceFingerprint` (`ShaderRecompiler.cpp:722-774`): schema version, stage,
  push-data layout, shader-data dword count, memory-offset/dispatch-thread dwords, dirty-track
  layout, table flag, user-data register list, buffer strides, (v2) buffer formats, descriptor
  list (kind, resource count), workgroup shape (`threads_num`, `wave_size`, `lds_size_dwords`),
  LDS storage/dispatch dimensions, and (v2) pixel static key. This is host-subgroup invariant, so
  one `_iface_` file matches wave64 translations. `KYTY_REPLACE_PORTABLE_V2=1`
  (`ShaderRecompiler.cpp:707-720`) enables the v2 fingerprint, capability fallback from exact to
  iface, and fragment `required_subgroup`.
- **`.meta` sidecar** (`portability.cpp:169-205`): `min_subgroup`, `max_subgroup`,
  `required_subgroup`, `skip_driver`, `features` (`fp16`, `int8`, `bda`, `uniform_std`,
  `float_controls_f32`).
- **Compatibility** (`portability.cpp:207-280+`): no `.meta` is accepted on NVIDIA or when the host
  subgroup is fixed 32; otherwise skipped. `required_subgroup` is accepted if fixed-match or if the
  host supports subgroup-size control in that stage and the range contains it; compute/fragment
  pipeline requests that size. `skip_driver` rejects a matching driver string; feature requirements
  are checked.
- **Shipped set:** 45 `.spv/.meta` pairs in `<REPO>/shaders` (44 original + the third `5429` interface; one guest hash `5429ea1e35018eb5` has three interface variants). Key entries:
  - `0df40019f205c72d_iface_c7669257422fe537.{spv,meta}` — meta `required_subgroup=64`
    (native 64x1x1 wave64 rewrite, SSS/light merge; ROADMAP/PERFORMANCE-NEXT attribute ~3.2 ms/frame).
  - `2ef93a49dbbed099_iface_20234946a427bcad.{spv,meta}` — meta `required_subgroup=64`
    (native wave64 hair/fragment-list shader).
  - `5429ea1e35018eb5_iface_e2f8c63357d4d37f.{spv,meta}`,
    `5429ea1e35018eb5_iface_ebc6bb5a670c5b1c.{spv,meta}` and
    `5429ea1e35018eb5_iface_f3bbb940ab64083b.{spv,meta}` — meta `min_subgroup=1`, `max_subgroup=128`
    (wave-size agnostic; attenuated cloud-16 cube-swap replacement: `out_glint * 0.25` / `out_r0 * 0.5`,
    MD5 `f58f1922…`/`b00d5423…`/`f3c3077f…`; the older wave-agnostic rewrite caused white crown/flicker).
  - Intro skip `049c677f85fc3962` must not be added (freezes title transition, `docs/KNOWN_ISSUES.md`).

### 4.3 Skip list

- `KYTY_PRO_SKIP_SHADERS=<hash>[,<hash>…]` (`pipelineCache.cpp:1053-1064`, also check sites at
  3625 and 4304): `PipelineCache::Get` returns an empty program before translation/cache lookup, so
  draws/dispatches of those hashes are dropped. `jogar.ps1` and `precarregar-cache.ps1` allow only
  the safe pair `939730bf775eaf46,4136896e866848ff`; the script rejects any other value.
- `KYTY_DEBUG_SKIP_SHADERS` is a separate diagnostic (`debug.cpp:762+`), removed from the env by
  the launcher scripts (and forbidden in profiles).
- `KYTY_SKIP_UNTRANSLATABLE=1` is a diagnostic fallback that saves `_pro_shaders/<hash>.bin`
  (`pipelineCache.cpp` near 1225); not used.

### 4.4 DCE plan roots and SRT clean-read fallback (hair/texture fix)

- **DCE plan roots:** `DeadCodeElimination.cpp:40-45,67-92`. `PlanRoots` collects descriptor source
  dwords, indirect-descriptor key count/selector first/mask and all `srt_reads` values; when
  `KYTY_DCE_PLAN_ROOTS=1` and the hash is in `KYTY_DCE_PLAN_ROOTS_HASHES` (shipped:
  `47e9336dc80f381f,a8faef16ddd2db27`), `EliminateDeadCode` marks those instructions live.
  Reason (source comment): resource-plan values are referenced outside IR uses; removing them left
  the plan pointing at Void instructions (title cs `47e9336d`/`a8faef16` skipped, flicker/haze).
  This is compile-time CPU only, no per-frame cost, and must stay enabled for those two hashes.
- **Clean SRT read fallback:** `<SRC>/.../ir/passes/ResourceMaterialization.cpp` (patched delta
  `source/kytyps5-ufc6-rdna1.patch:2420-2465`; clone lines 239-263, 1369-1435, 1570-1600):
  `ReadScalarTable`, `CleanBlockCache::Exact`, `OrdinaryBlockCache::Exact` and `ProbeBindlessHeapClass`
  fall back to `Libs::LibKernel::Memory::ReadGuestOnGpuThread(address, …)` when the strict
  "clean" reader refuses (GPU-dirty or unbacked memory). Previously the strict read could fail and
  the walker treated missing values as zero/Void, which produced white hair/flickering textures in
  fights. The fallback reads the real guest memory on the GPU thread; it is correctness-first CPU
  read work at pipeline specialization/refresh time (not a GPU pass).
- **`KYTY_SRT_VOID_AS_ZERO`** exists only as a diagnostic in `SrtWalker.cpp:1301` (not enabled by
  the shipped profile).

---

## 5. FSR upscaler, render scale and RCAS sharpness

### 5.1 Request and dispatch path

- Render scale: guest constant at `0x94E3138` (visual patch "Render scale constant 0.7" writes
  `3333333F` = 0.7; performance preset `0000003F` = 0.5; quality08 `CDCC4C3F` = 0.8). The
  "Render scale fixed 0.5 (retarget 08 → 0x94E3138)" mod only retargets the 0.8 code path to that
  same constant. Dynamic resolution is off (`0x3bd5891`). At 0.7 on a 1920×1080 output the internal
  render target is 1344×756 (README/FIDELITY-AB), upscaled to 1080p.
- `renderPssr.cpp:790+` handles the PS5 Pro/PSSR2 request as an FSR request only when the gate
  matches: request version == PSSR2, color in slot 1, output in slot 0, motion vectors slot 2,
  depth slot 3, `g_fsr.refused < 8`, and a "plain" motion-vector/reset/flag/origin shape
  (`renderPssr.cpp:805-821`). Otherwise the request is counted as "left linear".
- Context creation (`renderPssr.cpp:920-940`): `Fsr::Create(frame.width, frame.height,
  output.width, output.height, reverse_depth, auto_exposure)`; the FFX context is created with
  `maxRenderSize = maxUpscaleSize = {output_width, output_height}` (`fsr.cpp:497-518`).
- Dispatch (`fsr.cpp:560-625`) sets:
  - `color` (COMPUTE_READ), `depth` (COMPUTE_READ + DEPTH/STENCIL target), `motionVectors`,
    optional `exposure`, `output` (UAV);
  - `renderSize = {frame.width, frame.height}`, `upscaleSize = {output.width, output.height}`;
  - `jitterOffset`, `motionVectorScale`, `frameTimeDelta` (clamped 1–100 ms),
    `preExposure`, `reset`, `cameraNear/Far` (swapped for reverse depth unless `KYTY_FSR_NEARFAR=keep`),
    `cameraFovAngleVertical` (default 1.0, `KYTY_FSR_FOV`), `viewSpaceToMetersFactor = 1.0`;
  - **sharpness/RCAS:** `dispatch.enableSharpening = g_sharpness > 0.0f`;
    `dispatch.sharpness = g_sharpness` (fsr.cpp:602-603).
- `g_sharpness = FloatSwitch(KYTY_GETENV("KYTY_FSR_SHARPNESS"), 0.3f, 0.0f, 1.0f)` (fsr.cpp:383).
  If the env value is unset, FSR RCAS runs at 0.3; if set to `0.0`, `enableSharpening=false` and
  the AMD runtime skips RCAS (no sharpening pass in its dispatch).

### 5.2 Current shipped sharpness and documentation drift

- Actual shipped launch path: `jogar.ps1:196` and `precarregar-cache.ps1:170` set
  `KYTY_FSR_SHARPNESS = '0.0'`; `UFC6-Launcher.exe` contains the UTF-16 string `0.0` at file offset
  `0x591d8` adjacent to `KYTY_FSR_SHARPNESS` at `0x591e0`; `<SRC>` HEAD commit at analysis time is
  `554b8f6 fix(launcher): disable FSR RCAS sharpening to stop hair sparkle` (branch head has since
  advanced; `source/README.md` patched tree was `e6f7b413…` at analysis time and is now `afe6e52`).
- Reason: RCAS 1.0 amplified specular sparkle and film-grain noise on fine hair; with sharpness 0.0
  the white specks/flicker disappear at no fps cost (slightly softer output). The current default
  visual JSON also re-enables the "No film grain" mod (i.e. **film grain is disabled**), see §6.
- **Docs/profile alignment (resolved 2026-12-23):** `jogar.ps1:196`, `precarregar-cache.ps1:170`,
  `UFC6-Launcher.exe` (`0.0` at `0x591d8`), `profiles/*.ufcprofile.json` and
  `tools/ufcprofile.py` `ENV_DIRECT` now use `KYTY_FSR_SHARPNESS=0.0` and
  `KYTY_SHADOW_INTERVAL="2"`; current docs state 0.0/2 and grain off (`docs/FIDELITY-AB.md` line 2
  notes its captures used 1.0/grain ON). Treat scripts + launcher binary as source of truth.

### 5.3 FSR cost and open questions

- FSR upscale is GPU work inside AMD's signed runtime, recorded directly into the emulator's
  `VkCommandBuffer` (`fsr.cpp:517-625`, `renderPssr.cpp:970-1000`). It is not zone-marked unless
  `KYTY_UPSCALER_BARRIER_MERGE=1` (then marked `Zone::Blit`).
- Per upscaled frame the producer drains deferred recording before recording the external dispatch
  (`DrainGpuThreadCommands` around `renderPssr.cpp:930/996`; see `docs/PERFORMANCE-NEXT.md` §2.5).
  That is CPU/submission time, not GPU; it can appear in `gpu-gap` and is the target of the
  "record FSR through the consumer thread" change in `docs/PERFORMANCE-NEXT.md`.
- `docs/PERF-AB-RESULTS.md` reports **no `FSR inputs:`/upscaler-request markers** in its tutorial/intro
  route, so FSR was not exercised in those A/B runs and the 0.7→1080p upscale may have come from the
  game's own path in that route. Check `_Logs/jogar_*.log` for `FSR: runtime`, `FSR: on, sharpness`,
  `FSR inputs:`, `FSR: of 1800 requests` before attributing time to FSR. (The emulator binary does
  contain these strings: `FSR: on, sharpness %.2f` at `0x191b165`, `FSR: context flags ... sharpness
  %.2f%s` at `0x191b21a`, `KYTY_FSR_SHARPNESS` at `0x191b00b`.)

---

## 6. Post-processing and shadows

All film/DOF/crowd controls are guest `eboot` byte patches applied by `--game-patch <visual JSON>`
(`ufc6-visual-01.004*.json`). The emulator itself has no filmic/vignette/lens-dirt/motion-blur/grain
pass; it only presents the guest frame (optional FXAA is `--fxaa true`, and `jogar.ps1:292` passes
`--fxaa false`; `Config::FxaaEnabled()` default false in `emulatorConfig.h:120`).

### 6.1 Current shipped visual patch state

`ufc6-visual-01.004.json` (default 0.7) enabled mods and offsets:

| Effect / mod | Current state | Patch offset(s) | Byte behavior / notes |
|---|---|---|---|
| Dynamic resolution off | enabled | `0x3bd5891` | Makes resolution choice fixed (`41 B7 00 90` vs original branch) |
| No motion blur | disabled (motion blur restored) | `0x79fd74f` | changes compare constant `01 → 02`, branch bypassed only when mode==2; effectively effect enabled |
| No film grain | **enabled (film grain disabled)** | `0x3caa4d1` | changes compare constant `01 → 02`; with `enabled=true` grain off (hair-sparkle mitigation) |
| No film effects: filmic pass | disabled (filmic pass restored) | `0x79fdca0` | replaces `movzx/mov` constant with `xor eax,eax; nop` to force pass off only when mod enabled; currently original |
| No film effects: vignette | disabled (vignette restored) | `0x3caa36c` | `cmp ...01` → `cmp ...02`; currently original |
| No film effects: lens dirt | disabled (lens dirt restored) | `0x79fec8d` | replaces `movzx` with `xor eax,eax; nop`; currently original |
| No depth of field | enabled (DOF off) | `0x1b4518f` | `mov ecx,[rsi+0x708]` → `mov ecx,0; nop`; zeroes DOF strength |
| Shadows quarter High (mode 12) | enabled | `0x1b46e06` | replaces zero-check with `mov edx,[r14+0x510]; sar edx,2; js …` → quarters shadow mode value |
| Shadows quarter High (fallback) | enabled | `0x1b46efa` | fallback path also `sar edx,2` (with `mov ebp,1`) |
| Low/Medium/Ultra shadow pairs | all disabled | `0x1b46ad4`…`0x1b47093` | same pattern for other presets |
| No crowd + no crowd animation | enabled | `0x04A14A45`, `0x04A1540B`, `0x04A1581C`, `0x04A1731C`, `0x04A1E9A0` | branch NOP/JMPs + early `ret` at `0x4A1E9A0`; removes crowd draw batches/animation |
| Real-time game speed v3 | enabled | `0x07ED8640`, `0x07ED86C0`, `0x00035156`, `0x0003517B`, `0x0003538F` | guest sim timer hooks; CPU/game-time, not GPU |
| Render scale fixed 0.8 | disabled | `0x1b453d6` | alternative retarget |
| Render scale constant 0.7 | enabled | `0x94E3138` | `CDCC4C3F` (0.8) → `3333333F` (0.7) |

Preset differences: `ufc6-visual-01.004.performance.json` changes only the render-scale constant
to 0.5 (`0000003F`); `ufc6-visual-01.004.quality08.json` enables the 0.8 alternative and sets the
constant to 0.8. All three currently keep "No film grain" enabled and restore the other four film
effects; all keep DOF off, crowd off, dynamic resolution off and shadows High quarter on.
`docs/FIDELITY-AB.md` §"Recommended exact changes" describes the earlier `postfx` state (all five
restored, shadows off); the repository has since moved to grain off + shadows interval 2.

### 6.2 Shadow pipeline

Two independent controls:

1. **Guest shadow resolution quartering** (`ufc6-visual-01.004.json` offsets above): the guest
   takes its selected shadow mode (`[r14+0x510]` / `[r14+0x508]` style value) and right-shifts by 2
   (`sar edx,2`) before use. This cuts the shadow-map resolution for the High preset (and fallback
   path) while keeping shadow rendering on. The comment/notes in `docs/FIDELITY-AB.md` call it
   "Shadows High quarter". All other presets' quarter pairs are off, so if the game's graphics preset
   is not High the pair must be enabled to match.
2. **Emulator shadow-atlas cadence** `KYTY_SHADOW_INTERVAL` (`renderDraw.cpp:7010-7037`,
   `SkipShadowAtlasDraw`): recognizes a depth-only render target (render-target mask 0, depth writes
   enabled, valid depth format, width/height ≥ 4096) — the shadow atlas. `0` never renders it;
   `N>1` renders it only when `frame % N == 0`; `1` renders every frame. Skipped draws return before
   shader/resource lookup (`renderDraw.cpp` in `DrawIndex` right after empty check), saving CPU
   preparation and GPU shadow draws. Source comment: in UFC 5 about half of each frame's draws go
   to an 8192×8192 shadow atlas; UFC 6 is "50-58%" (line 10-11). `jogar.ps1:218` and
   `precarregar-cache.ps1:188` now set `KYTY_SHADOW_INTERVAL=2`; `docs/FIDELITY-AB.md` measured:
   interval 0 baseline, interval 1 ≈ −3.9 fps tutorial HUD (busy +0.84 ms), interval 2 ≈ −1.6 to
   −2.5 fps vs warm baseline (best tested compromise). `tools/ufcprofile.py:83` now defaults
   `KYTY_SHADOW_INTERVAL` to `"2"` (matched to scripts).

### 6.3 Post-fx cost

- Restoring the five film effects (filmic pass, vignette, lens dirt, motion blur, film grain) was
  effectively free in the tutorial HUD: `docs/FIDELITY-AB.md` adjacent runs `base` 52.20 →
  `postfx` 52.90 fps (+0.70, noise), `gpu-busy` 15.99 → 16.11 ms, p95 25 → 23 ms, with 53 extra
  shader permutations (1570 → 1623) and identical 0 error / 23 unresolved stubs / 1 `Bc5UnormBlock`
  warning. The cost is guest GPU/small passes, not emulator overhead.
- Film grain was then disabled again only as a hair-sparkle/noise mitigation together with RCAS
  sharpness 0.0 (CHANGELOG "Hair sparkle/flicker mitigation"); with RCAS off, grain's visual cost
  is small (but grain itself can add high-frequency noise). Restoring grain is zero-fps per the
  A/B above and should be re-validated on hair.
- DOF is currently disabled (`No depth of field` enabled). It was deliberately left out of the
  fidelity A/B; restoring it may cost GPU (blur passes) and needs a separate A/B before shipping.

---

## 7. Color space, sRGB, tonemap and HDR

The emulator does **not** tone-map or color-grade the image; tonemapping/filmic/grading happen in
guest shaders and are controlled by the guest patches in §6. The host responsibilities are format
mapping, sRGB view semantics and swapchain/presentation.

### 7.1 Guest→Vulkan format mapping

- Format table: `<SRC>/src/graphics/host_gpu/vulkanCommon.cpp:101-154`.
  - `k10_10_10_2UNorm/SNorm/UScaled/UInt → eA2B10G10R10*`;
  - `k8_8_8_8Srgb → eR8G8B8A8Srgb`, and BC formats map to `eBc*SrgbBlock`;
  - color-mapping swizzle for BGRA: `textureCommon.cpp:47-48` maps `k8_8_8_8Srgb` to
    `eB8G8R8A8Srgb` + `ColorMappingBgra`.
  - **BC5:** `vulkanCommon.cpp:145` maps `kBc5UNorm → vk::Format::eBc5UnormBlock` (and BC5 SNorm
    line 146); `imageView.cpp:267-268` classifies BC5 as `Bc5 | Bit128`; `gpu_format.cpp:99-100`
    gives BC5 16 bytes, not renderable.
  - **Narrow sRGB fallback:** `vulkanCommon.cpp:127-131` maps `k8Srgb → eR8Unorm`,
    `k8_8Srgb → eR8G8Unorm` ("Keep a same-width fallback until sampler-aware sRGB emulation is
    available"). These narrow sRGB formats therefore bypass hardware sRGB decode; this is a
    known fidelity gap, not a performance feature.
- **sRGB storage views:** `imageView.h:52-58` `SrgbStorageViewFormat` turns `eR8G8B8A8Srgb`/
  `eB8G8R8A8Srgb` into `eR8G8B8A8Unorm` for storage-image access; `descriptors.cpp:971` uses that
  view format. Sampled sRGB textures use the Vulkan `*Srgb` format (hardware decode on read);
  storage writes do not apply sRGB encoding.
- **Clear/DCC decode:** `textureCache.cpp:150-235` (`DecodeColorClear`) handles sRGB/UNORM/float
  formats and component swizzles when decoding guest DCC/register clears.

### 7.2 Swapchain and HDR

- `common/emulatorConfig.h:76` default `hdr_enabled = false`; `main.cpp:540-541` sets it only with
  `--hdr`. `jogar.ps1` does not pass `--hdr`, so the shipped output is SDR.
- `Swapchain::SelectFormat` (`swapchain.cpp:866-899`):
  - if `Config::HdrEnabled()` and a surface format has `eHdr10St2084EXT` with an HDR-capable format
    and `eBlitDst` support → select it (`hdr_format`); otherwise logs
    `HDR10 surface unavailable; using SDR output`;
  - SDR selects `eB8G8R8A8Unorm` or `eR8G8B8A8Unorm` with color space `eSrgbNonlinear`.
    Note the SDR swapchain format is UNORM (not `_SRGB`), so the swapchain itself does no sRGB
    encode; the guest output already contains display-referred values.
- `Swapchain::Create` (`swapchain.cpp:950-1017`) sets `imageFormat`/`imageColorSpace`, present
  mode (Mailbox is remapped to Fifo on AMD proprietary drivers, lines 965-981), logs
  `Vulkan presentation: HDR10 (PQ)` or `SDR`.
- `Presenter::PrepareFrame` (`swapchain.cpp:1820-1834`) converts incoming `eR8G8B8A8Srgb`/
  `eB8G8R8A8Srgb` guest frame formats to UNORM for the frame pool, then copies/blits the video-out
  image. The blit is `vk::Filter::eLinear` (`swapchain.cpp:1540-1575`); FXAA uses
  `GPU_VIDEO_OUT_FXAA_SPV` only when `Config::FxaaEnabled() && --fxaa` (lines 1478-1530), and
  `jogar.ps1:292` passes `--fxaa false`.
- **HDR video-out:** `videoOut.cpp:2277-2300` reads `KYTY_VIDEO_OUT_FHD=1` (shipped) to report a
  Full-HD PS5 (`status->resolution = 1`, so Frostbite picks `PlatformMode_Ps5Base` instead of 4K
  and flips 1080p buffers); `status->dynamicRange = hdr_allowed && IsHdrSupported() ? 2 : 1`.
  `videoOut.cpp:1246-1295`: if the game sends an HDR pixel format but the presenter has no HDR
  support, it warns `"HDR output is unavailable; HDR-to-SDR conversion is not implemented"` — there
  is no host HDR→SDR tonemap; HDR is a passthrough-only feature today.

---

## 8. Texture formats, readback, SRT, HTile and hair/texture artifacts

### 8.1 BC5 warning

- BC5 mapping exists (`vulkanCommon.cpp:145-146`, `imageView.cpp:267-268`, `gpu_format.cpp:99-100`).
- Every FIDELITY-AB run logged one identical `Bc5UnormBlock` warning; the string at
  `kyty_emulator.exe` file offset `0x190a7e8` sits in the Vulkan format-name table
  (`Bc5UnormBlock`, `Bc5SnormBlock`, etc.). No fatal error accompanies it and 0 errors were logged
  across all runs. The exact source line emitting the warning was not located in `<SRC>` by static
  search (only the format mappings above); treat it as a single format-conversion/compatibility
  warning, not an active failure. If BC5 textures show artifacts, check whether the affected texture
  is requested as sRGB or with a swizzle, and whether the source is BC5 UNORM vs SNORM.

### 8.2 HTile (depth metadata synthesis)

- `HtileWriter` (`<SRC>/src/graphics/host_gpu/renderer/cache/htileWriter.{h,cpp}`) owns a compute
  pipeline built from `htile_synth_spv` (pipeline name `Kyty.HtileSynth`, `htileWriter.cpp:20-78`).
  It writes guest-visible HTile (min/max depth per 8×8 tile; 32 KiB per 1024×512 block,
  `htileWriter.cpp:36-40,88+`) from a linear copy of the depth target.
- Trigger: guest shaders/compute reads of HTile metadata. `TextureCache::MarkHtileStale` marks
  metadata stale when a depth target is used; `TextureCache::SyncHtile` (`textureCache.cpp:5559-5575`)
  finds overlapping stale entries and calls `SynthesizeHtile` (`:5597-5705`):
  copies depth layers to a scratch linear buffer (`Download(copies, linear…)`), obtains the guest
  HTile buffer, records `HtileWriter::Record` with a full `eAllCommands` barrier before compute
  (`htileWriter.cpp:104-118`), then runs the synth compute. `SyncHtileReads`
  (`renderCompute.cpp:389-437`, called from `DispatchDirect` at `:2819` and `DispatchIndirect` at
  `:3244`) syncs stale HTile before compute and can drop stale entries if a compute dispatch writes
  over the range (`DropStaleHtile`).
- Cost: GPU depth-to-linear copy + compute + barrier, only when a stale HTile is actually read
  (event-driven, not every frame); CPU bookkeeping and logging (`htile: not synthesized…` when the
  target is unsupported / multisampled / stencil-compressed). It exists so guest shaders that read
  HTile see plausible min/max depth; missing synthesis can cause depth-dependent artifacts, not
  frame-rate loss.

### 8.3 Readback, SRT and GPU-thread faults

- **SRT/descriptor materialization:** see §4.4. The clean-read fallback is the fix for strict SRT
  reads failing on GPU-dirty/unbacked memory (white hair/flicker and missing geometry). SRT slots,
  descriptors and indirect tables are evaluated at specialization/refresh time; the read path
  (`ReadScalarTable`, `CleanBlockCache`, `OrdinaryBlockCache`, `ProbeBindlessHeapClass`) falls back
  to `ReadGuestOnGpuThread` instead of treating failure as zero. This is CPU work per shader
  specialization/refresh (memoized; `CleanBlockCache` caches 64-byte blocks), not a per-pixel GPU
  cost. `KYTY_SRT_NATIVE_READS=1` is the default (`main.cpp:415`) for native SRT reads; diagnostic
  knobs `KYTY_VERIFY_SRT`, `KYTY_SRT_STATS`, `KYTY_DEBUG_SRT_FAIL` exist in `pipelineCache.cpp`/
  `ResourceMaterialization.cpp`.
- **GPU readback queue:** `BufferCache` (`cache/bufferCache.cpp`) queues guest readbacks instead of
  synchronously draining (`KYTY_READBACK_QUEUE`, default-on in `jogar.ps1`), with
  `KYTY_UNMAP_SKIP_DRAIN`, `KYTY_DEFER_DIRTY_READS`, `KYTY_GPU_DIRTY_TRACK`, `KYTY_WRITE_DATA_BACKED`
  and `KYTY_GPU_READ_QUEUE` also enabled by the profile. The patch adds queue verification/stats
  and a `ReadGuestOnGpuThread`-safe fallback (`source/kytyps5-ufc6-rdna1.patch:259-476`). Queued
  readbacks avoid a full GPU pipeline drain; the cost is CPU queue bookkeeping and occasional
  `gpu-gap` when a read actually needs the GPU to finish.
- **Hair artifact causes and shipped fixes (evidence chain):**
  1. Skipping hair/lighting compute (`5429ea1e`, `0df40019`) causes white hair by design (README,
     `docs/PERFORMANCE-NEXT.md`); both must run.
  2. Old wave-agnostic `5429ea1e` rewrite produced pale/white crown + temporal flicker; current
     `5429ea1e35018eb5_iface_*.spv` are the attenuated cloud-16 builds (`out_glint * 0.25`,
     `out_r0 * 0.5`; MD5 `f58f1922…`/`b00d5423…`/`f3c3077f…`, `min_subgroup=1/max_subgroup=128`),
     and the fixed skin shaders `2398a94b`/`72122c80` (`r20b-fixed`) are shipped (CHANGELOG,
     `docs/HAIR-FIDELITY-ANALYSIS.md`, `docs/HAIR-F3BBB-FIX.md`).
  3. Strict SRT clean reads returning failure/Void produced flicker/white hair; the
     `ReadGuestOnGpuThread` fallbacks in `ResourceMaterialization.cpp` fix it.
  4. DCE plan roots for `47e9336dc80f381f,a8faef16ddd2db27` keep SRT/descriptor plan values alive.
  5. FSR RCAS 1.0 amplified specular sparkle/grain noise on fine hair; shipped sharpness is now
     `0.0` and film grain is disabled (`No film grain` enabled). These are visual mitigations with
     no fps cost; the hair color is fixed by 1–4 plus the 2026-12-23 glint/R attenuation and the fixed skin shaders.
- `KYTY_DCE_PLAN_ROOTS` + `ReadGuestOnGpuThread` fallback are **correctness/CPU** changes; skipping
  `5429ea1e`/`0df40019` or enabling extra skips (`049c677f`) breaks output/title transition. Keep the
  approved skip pair only: `939730bf775eaf46,4136896e866848ff`.

---

## 9. What controls fidelity vs fps (cost model)

| Control | Current default | Type | GPU cost | CPU cost | Effect on fidelity / fps |
|---|---|---|---|---|---|
| Render scale (`0x94E3138`) | 0.7 (1344×756 → 1080p) | guest constant | **High** (pixel/fill scales ~quadratically) | low | Sharper 0.8 measured 49–53 fps in one run vs ~59.5 at 0.7; 0.5 softer/faster (docs/README/FIDELITY-AB). Biggest direct fps lever. |
| Dynamic resolution | off (`0x3bd5891`) | guest patch | none by itself | none | Prevents resolution drift/blur in fights; fixed 0.7 gives stable image. If enabled, could lower internal res under load (fps up, sharpness down). |
| FSR upscale + RCAS sharpness | FSR 3.1.6, sharpness **0.0** | emulator FFX env | FSR upscale GPU pass (external runtime); RCAS off at 0.0 | per-frame stream drain around `renderPssr.cpp:996` if FSR request fires | Sharpness 0.0 removes hair sparkle/noise at no fps cost (softer). Unset default is 0.3. FSR may not be exercised in some routes (`docs/PERF-AB-RESULTS.md`); verify `FSR inputs:` in log. |
| Post-fx filmic/vignette/lens dirt/motion blur/film grain | restored except film grain off | guest branches | small (guest passes) | none | Restoring 5 effects: +0.7 fps noise in tutorial HUD, +53 permutations (`docs/FIDELITY-AB.md`). Film grain currently off only to avoid hair noise; restoring it should be ~free once RCAS is 0.0. |
| Depth of field | off (`0x1b4518f`) | guest patch | small/medium (blur passes) | none | Not A/B-tested; restoring may cost GPU/fps; needs measurement. |
| Shadows: quarter High pair | on (`0x1b46e06`, `0x1b46efa`) | guest patch | cuts shadow map resolution | none | Huge reduction vs full-res shadows while keeping shadows visible; fix the pair if graphics preset is not High. |
| Shadows: `KYTY_SHADOW_INTERVAL` | 2 (scripts, launcher, profiles, docs) | emulator env | **High** when active (shadow atlas ~50–58% of draws; 4096²+ depth-only) | early return skips CPU shader/resource prep | 0 = off (fastest, no shadows); 1 = every frame (≈ −3.9 fps in tutorial A/B); 2 = every other frame (≈ −1.6–2.5 fps vs warm baseline, best compromise). |
| Crowd + crowd animation | off (`0x04A14A45` etc. + `ret 0x4A1E9A0`) | guest patch | **High** (crowd draw batches) | lower draw recording | ROADMAP calls crowd the biggest target; lab notes show crowd-on costs ~−4.3 fps and ~+1350 draws/frame on a different env; keep off for fps, restore only for crowd fidelity A/B. |
| Real-time game speed v3 | on | guest timer hooks | none | guest simulation timer | Keeps game speed real-time independent of render fps; not a GPU cost. |
| DCE plan roots for `47e9336d/a8faef16` | on | emulator compile-time | none | compile-time only | Correctness (no Void→0); no fps cost. |
| SRT clean-read fallback | compiled in | emulator CPU | none | GPU-thread read fallback when clean read fails | Fixes white hair/flicker; no GPU cost. |
| HTile synthesis | automatic | emulator GPU compute | copy+compute+barrier only on stale HTile reads | bookkeeping | Correctness for depth-dependent guest shaders; event-driven cost. |
| Readback queue (`KYTY_READBACK_QUEUE`, deferred reads, dirty tracking) | on | emulator scheduler | avoids full GPU drains | queue bookkeeping | Reduces CPU/GPU sync stalls; no visual change. |
| `KYTY_PORTABILITY_FORCE=1` (+ compute chain / indirect-in-chain / threadcount merge / later access / staging device) | on | emulator gating | lowers barrier serialization on hot compute | lower handoff/gap | A/B: tutorial median 43.8 → 59.5 fps, gpu-busy 21.35 → 15.45 ms/frame; bypasses deliberate AMD gating, watch flicker/stale textures (barrier-narrowing vars explicitly `0`). |
| SPIR-V replacements (`0df40019`, `2ef93a49`, `5429ea1e`, others) | 45 pairs in `shaders/` | emulator compile/prewarm then GPU | rewritten shaders can cut GPU ms (`0df40019` ~3.2 ms, `5429ea1e` ~1.9 ms attributed in ROADMAP/PERF-NEXT; lab env differs) | translation/replacement only at compile/prewarm | Fidelity-critical (5429ea1e hair, 0df40019 lighting); verify `shader-replace:` log and subgroup meta; do not skip. |
| Barycentric layer | active via `VK_LAYER_PATH` | layer at shader/pipeline creation | none per frame | SPIR-V rewrite at module creation | Required for KHR barycentric correctness on RDNA1; logs `ufc6 layer: SPV_KHR...` per module. |
| FXAA (`--fxaa`) | off | presenter | small full-screen pass | none | Off by launcher; enabling softens edges at some GPU cost. |
| HDR (`--hdr`) | off | swapchain/config | none vs SDR | none | No host HDR→SDR tonemap; only selects HDR10 PQ surface if display offers it. Not a perf lever here. |

---

## 10. Prioritized high-fidelity / no-fps-cost adjustments

Ordered by fidelity gain per risk; **P0/P1 can be tested with config/files only**, code changes are
flagged.

1. **P0 — Restore film grain at zero expected fps cost (config; superseded by shipped state).** Set `No film grain`
   `enabled: false` in the visual presets *after* keeping `KYTY_FSR_SHARPNESS=0.0` (RCAS off).
   Evidence: restoring all five film effects was +0.70 fps (noise) in the tutorial HUD
   (`docs/FIDELITY-AB.md`), and the hair-sparkle trigger was RCAS 1.0 amplifying grain/specular
   noise (`docs/FAQ.md:43`, CHANGELOG). Validate on hair with a short fight; if grain still
   re-introduces sparkle, keep it off. No GPU/CPU code change. **Shipped config keeps `No film
   grain` enabled (grain OFF, commit 5f71e88) as the hair-sparkle mitigation; treat grain-on only as
   an A/B candidate, not the shipped default.**
2. **P0 — Documentation/profile drift (RESOLVED 2026-12-23, commits 03aa671/3bccaed).**
   Scripts, launcher, profiles and docs now use `KYTY_FSR_SHARPNESS=0.0` and
   `KYTY_SHADOW_INTERVAL=2`; `tools/ufcprofile.py` defaults `0.0`/`2` and `KNOWN_PATCH_SHA256`
   matches the shipped visual JSONs. Keep it aligned in future changes.
3. **P1 — Verify every replacement actually hits, especially `0df40019`, `2ef93a49`, `5429ea1e`
   (log/run, no code change).** Check `_Logs/jogar_*.log` for
   `shader-replace: 0df40019f205c72d … (iface) -> …`, `shader-replace: 5429ea1e35018eb5 …`,
   `shader-replace: 2ef93a49dbbed099 …`; if any says `kept`/`skipped`, fix the key/meta before
   changing performance. `0df40019`/`2ef93a49` require `required_subgroup=64`; the host must expose
   compute subgroup-size control and range containing 64 (`portability.cpp:234-252`). The current
   `5429ea1e` files must be the attenuated cloud-16 pair (glint*0.25/R*0.5; MD5 `f58f1922…`/`b00d5423…`,
   `min_subgroup=1`, `max_subgroup=128`), not the old rewrite; fixed skin shaders `2398a94b`/`72122c80`
   (`r20b-fixed`) must be present. This protects both fidelity (hair/skin/shadows) and the ~3.2/1.9 ms GPU
   attributions.
4. **P1 — Keep the verified hair/lighting correctness path intact (config/code invariant).**
   `KYTY_DCE_PLAN_ROOTS=1` + `KYTY_DCE_PLAN_ROOTS_HASHES=47e9336dc80f381f,a8faef16ddd2db27`, the
   `ReadGuestOnGpuThread` SRT fallback, and never skipping `5429ea1e`/`0df40019`/`2ef93a49`.
   Skipping or removing these recreates white hair/pale skin/blue haze and can cost much more than
   the savings.
5. **P1 — Keep `KYTY_SHADOW_INTERVAL=2` + High quarter patches; do not enable interval 1 unless the
   scene is static (config).** Interval 2 is the tested fidelity/fps compromise (~1.6–2.5 fps cost
   vs warm baseline); interval 1 costs ~4 fps. If the game preset is Low/Medium/Ultra, enable the
   matching quarter pair (same SAR-by-2 pattern) instead of leaving High mismatched. For maximum
   fps, interval 0 is still available but loses visible dynamic shadows.
6. **P1 — Do not restore DOF without A/B (config).** It is currently off and untested in
   `docs/FIDELITY-AB.md`; restoring filmic/vignette/lens dirt/motion blur is already free, but DOF
   may add GPU blur passes. Measure with `KYTY_GPU_ZONES_SAMPLE=30` on a fight.
7. **P2 — Optional visual sharpening without RCAS noise: try `KYTY_FSR_SHARPNESS=0.2`–`0.3` with
   film grain restored (env, zero fps cost in FSR pass).** RCAS is inside the FSR dispatch; changing
   strength does not change the number of passes. Evidence: worker default is 0.3 (`fsr.cpp:383`);
   1.0 caused hair sparkle, 0.0 is soft. Validate hair/speculars; revert to 0.0 if sparkle returns.
8. **P2 — FSR CPU drain optimization (code change, only if logs prove FSR requests and gap).**
   In `renderPssr.cpp:996` the producer calls `DrainGpuThreadCommands()` before recording AMD's FSR
   dispatch directly into the command buffer. Recording `Fsr::Dispatch` via the consumer-stream
   mechanism (`ReserveRecordedCall`/`CommitRecordedCall`, `commandHooks.cpp:1719-1740`) with copied
   `Fsr::Frame`/`Fsr::Inputs` would remove per-upscaled-frame drain stalls. Zero visual change
   expected; measure `drains/s`, `gpu-gap`, and verify ordering/context create-release drains.
   First check whether the user's scene actually emits `FSR inputs:`/`FSR:` lines (PERF-AB route
   did not).
9. **P2 — HDR/sRGB fidelity review (code change, display-dependent).** No host HDR→SDR tonemap
   exists (`videoOut.cpp:1284-1286`); HDR10 PQ is selected only with `--hdr` and a capable surface.
   For SDR, swapchain is UNORM + `eSrgbNonlinear` and sRGB guest frames are converted to UNORM for
   the pool (`swapchain.cpp:1820-1828`); sampled textures use hardware `*Srgb` formats except
   narrow R8/R8G8 sRGB, which fall back to UNORM (`vulkanCommon.cpp:127-131`), and storage views use
   UNORM (`imageView.h:52-58`). If color/banding issues appear, the narrow-sRGB fallback and
   storage-view gamma are the first places to audit; enabling `--hdr` on an HDR display is a
   passthrough test, not a performance change.
10. **P2 — Leave BC5 warning/HTile/readback as-is; only audit if artifacts appear.** The single
    `Bc5UnormBlock` warning is identical across runs and non-fatal; HTile synthesis runs only on
    stale HTile reads and is required for depth-shader correctness; readback queue switches are
    already enabled and reduce sync stalls. Do not disable them for fps.
11. **P2 — Barycentric layer verification (env/log, zero fps cost).** Confirm the emulator log has
    `ufc6 layer: SPV_KHR_fragment_shader_barycentric module rewritten to
    SPV_AMD_shader_explicit_vertex_parameter`; ensure `VK_LAYER_PATH` points to `<REPO>/rdna1`,
    `UFC6_NO_BARY_REWRITE` is unset, and `UFC6_BARY_PROBE_FLAT` is unset. The rewrite is per shader
    module at creation; no per-frame cost. Do not add shader-module hacks in the emulator for
    barycentrics while the layer handles it.
12. **P3 — If more fight fps is needed, use the documented compute/barrier experiments
    (`docs/PERFORMANCE-NEXT.md` §1–§4), not visual downgrades.** In order: verify `portability:`
    `gated=[none]`/`force=1`, confirm replacements hit, then A/B
    `KYTY_THREADCOUNT_BARRIER_COALESCE`, `KYTY_TC_IN_CHAIN`, `KYTY_TC_BARRIER_NARROW` one at a time
    (they affect `5429ea1e`'s 14 indirect dispatches/cycle and `mesh-args`), and investigate the
    `0df40019` target/sample constants via REA on guest `eboot` (`0x3CC11B0`). Any barrier narrowing
    is a flicker/stale-texture risk; keep `KYTY_*_BARRIER_NARROW=0` defaults until validated.
13. **P3 — `KYTY_UPSCALER_BARRIER_MERGE=1`** is a no-op when no upscaler request fires
    (PERF-AB run). Re-test only in a scene whose log shows `FSR inputs:`; if it fires, it merges
    4–5 barriers and marks the `blit` zone so FSR cost becomes visible.

---

## 11. Open unknowns (state explicitly in follow-up work)

- Whether a given user scene actually issues PS5 Pro/PSSR2/FSR upscale requests or uses the game's
  own upscale path; `FSR inputs:` / `FSR:` lines in `_Logs/jogar_*.log` are authoritative.
- Whether `0df40019`/`2ef93a49` `required_subgroup=64` and the attenuated `5429ea1e` cloud-16 pair
  are accepted by the installed amdvlk version in the actual run; check `shader-replace:` lines and the
  `portability:` `subgroup=… ctrl=… wave64=…` fields.
- Exact source of the single `Bc5UnormBlock` log warning and whether any texture actually samples a
  BC5 format through an sRGB path; only the format mapping and log string were located.
- Real GPU vs CPU split of the ~5.7 ms intro `gpu-gap`: presentation scheduler work, FSR drain,
  submission pacing (`KYTY_SUBMIT_MIN_INTERVAL_US=1000`), or guest draw recording; `fl`/`tl`/
  `KYTY_DEBUG_STREAM_STATS` measurements are needed.
- Crowd draw counts after the shipped "No crowd" patch: compare `fl` draw counts with the mod
  disabled before spending more REA time on `0x4A1E4B0`.
- DOF restoration cost and real-fight (not tutorial) post-fx cost; current fidelity A/B is a single
  sampled tutorial run per config.
