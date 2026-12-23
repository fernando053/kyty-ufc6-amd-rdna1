# Texture/readback/color pipeline analysis (hair white/flicker, color fidelity)

Date: 2026-12-23. Scope: static source/log/dump analysis only; no game launch, no source edits, no commit/push.
Source clone: branch `integration/amd-prs-bundle`, HEAD `554b8f65` at analysis time ("fix(launcher): disable FSR RCAS
sharpening to stop hair sparkle"; `source/README.md` patched tree was `e6f7b413…` at analysis time and is now `afe6e52`; historical snapshot). Release patch: `source/kytyps5-ufc6-rdna1.patch`.
Paths beginning `src/`, `ufc6/`, `tests/` below refer to the source clone; `docs/`, `source/`
refer to this release repository.

Local commits touching the named files:

- `8b18de5`: `textureCache.cpp/h` (`InsertImage` retry, `ReleaseIdleImages`, GC budget clamp) and
  `image.cpp` (`Image` returns with null backing when `CreateImage` fails).
- `dbe90d0`: `ResourceMaterialization.cpp` (clean/ordinary read fallback).
- `SrtWalker.cpp`, `ResourceTracking.cpp`, `DeadCodeElimination.cpp` are **not** modified by the
  local patch (`git diff 5a09ff2..HEAD` confirms); their SRT/DCE switches are upstream/Womack
  baseline and are configured by environment only.

## 1. `Warning: format Bc5UnormBlock does not support storage access`

### 1.1 Exact code path

1. `Image::Image` (`src/graphics/host_gpu/renderer/image/image.cpp:1253-1298`) builds
   `create.usage = ImageUsageFlags(graphics, info)` at line 1275.
2. `ImageUsageFlags` (`image.cpp:208-249`):
   - Block-compressed images (`info.IsBlock()`; `ImageInfo::IsBlock` is
     `BlockCompressedBytesPerBlock(guest_format) != 0`, `imageInfo.h:93-95`) always get
     `TransferSrc|TransferDst|Sampled`.
   - If `graphics.supports_block_texel_view` is true it tries
     `GetImageFormatProperties(info.pixel_format, ..., ImageTiling::eOptimal, usage|eStorage,
     ImageCreateFlags(...), nullptr)` (`image.cpp:212-218`).
   - On failure it emits the warning **once per process** with a static `std::atomic_flag`
     (`image.cpp:220-226`) and leaves `eStorage` out of the image usage.
3. `supports_block_texel_view` is set `true` by probing **BC1 sampled only**
   (`src/graphics/presentation/window/vulkanWindow.cpp:1869-1879`, format
   `eBc1RgbaUnormBlock`, usage `eSampled`, flag `eBlockTexelViewCompatible`). It is not a probe of
   BC5 storage support.
4. `ImageCreateFlags` (`image.cpp:187-201`) adds `eMutableFormat|eExtendedUsage` to non-depth
   images and `eBlockTexelViewCompatible` for block images when that probe succeeded.
5. `vulkanCommon.cpp:145-146` maps guest `kBc5UNorm`/`kBc5SNorm` to
   `vk::Format::eBc5UnormBlock`/`eBc5SnormBlock` (all BC mappings at lines 137-150).
6. The later `Image` validity check (`image.cpp:1279-1288`) uses the already-reduced `usage`, so
   creation itself succeeds without storage.

Consequences:

- The warning is emitted when the **first block-compressed image is created**, even if that image
  is only sampled/transfer. It is not emitted at a storage write.
- The message's format name is just the first BC format encountered (BC5 here); the process-wide
  flag suppresses all later BC formats.
- On the RX 5700 XT / amdvlk 26.12.1 logs checked, `tex1.log:671` is immediately followed by the
  BC5 texture diagnostic at `tex1.log:672` (`0x11a021d000`, 512x512, fmt=141, 10 levels) and a CPU
  refresh at `tex1.log:690` (`texture refresh (cpu write) ... Bc5UnormBlock tiled, 344 KiB`);
  `attr1.log:670-671` shows the same pattern for `0x11a03a9000`. The dump metadata
  (`tex_11a021d000_512x512.txt`) shows `guest_format 177`, `host_format 141`, 16 bytes/block,
  10 mip levels (consistent with a normal-map-style BC5 texture, but the raw tiled dump carries no
  asset name; identity is not proven).
- The same single warning appears in every checked run log (65 matching lines across the lab
  `run/*.log` set) and in every run documented in `docs/FIDELITY-AB.md:62`,
  `docs/LIVE-VALIDATION.md:59,155,204` and `docs/PERF-INTRO-AB.md:127`, including clean runs.
  No `unsupported storage texture` or `failed to create image view` line was present in the run
  logs checked.

### 1.2 Can it be a storage-write path, and what resources could use it?

A backend storage binding would go through:

- `TextureViewInfo` sets `view.usage = storage ? eStorage : eSampled`
  (`src/graphics/host_gpu/renderer/pipeline/descriptors.cpp:688`).
- `ValidateStorageTexture` (`descriptors.cpp:472-514`) accepts any format whose
  `SampledTextureNumericClass` is Float/Uint; BC5 UNorm is `Float` (`gpu_format.cpp:228-236`,
  BC5 info at `gpu_format.cpp:99-100`), so **BC formats are not explicitly rejected as storage
  targets**.
- `storage_view_format` keeps `pixel_format` (BC5) except for sRGB/Sint/atomic cases
  (`descriptors.cpp:960-974`).
- `Image::FindView` (`imageView.cpp:310-388`) sets `ImageViewUsageCreateInfo.usage = eStorage`
  (`imageView.cpp:363-365`) without checking that the image was created with `eStorage`;
  `FormatsCompatible` accepts `Bc5UnormBlock` for a BC5 image (`imageView.cpp:267-268, 299-306`);
  `ValidateStorageColorView` only checks format compatibility/swizzle (`imageView.h:118-130`).
- SPIR-V storage images are emitted with `ImageFormatUnknown` +
  `StorageImageWriteWithoutFormat` (`spirvEmitterAnalysis.cpp:123-133, 248-269`).

So a real guest write to a BC5 storage image would not be diagnosed separately; it could create an
invalid/unusable storage view or silently leave the BC5 surface unwritten (which would render as
stale/gray/white content). However, the existing evidence does **not** show such a binding:

- The BC5 images in the logs are created and CPU-refreshed; no GPU-storage refresh reason or
  storage-binding error appears.
- The known hair/white/flicker causes documented in this repository are elsewhere:
  `docs/KNOWN_ISSUES.md:21` and `CHANGELOG.md:65-69` describe the `5429ea1e` hair-lighting
  replacement and the later FSR RCAS sharpening mitigation; the 2026-12-23 glint/R attenuation
  and fixed skin shaders (`2398a94b`/`72122c80`, `r20b-fixed`) are documented in `CHANGELOG.md`
  and `docs/HAIR-FIDELITY-ANALYSIS.md`/`docs/HAIR-F3BBB-FIX.md`; `README.md:100` states skipping hair
  shaders `5429ea1e`/`0df40019` causes white hair. `source/README.md:15` and `CHANGELOG.md:26-27`
  attribute the hair/skin flicker fix to the `ResourceMaterialization.cpp` fallback.
- The warning appears identically in runs with normal hair/skin and has no per-frame correlation
  (it fires once at startup before any frame is presented).

Conclusion: the `Bc5UnormBlock` warning by itself is **not a demonstrated cause** of the left
fighter's white/gray crown, flicker or color drift. It remains a real diagnostic gap: a BC-format
storage write would be unsupported on this driver and is not logged or rejected. Because the
warning is emitted for sampled BC images too, its text overstates what happened.

### 1.3 Safe implementation / fallback options

1. **Fix diagnostics first (low risk, no behavior change).**
   - Replace the process-wide `atomic_flag` with once-per-format logging (mutex-protected set or
     bitmask over BC formats) and include guest address/format/extent, or only warn when a
     block-compressed resource is actually bound as storage.
   - In `RenderExecutor::ResolveTextureInto` (when `storage && desc.info.IsBlock()`) and/or
     `ValidateStorageTexture`, log once per address/shader hash under a new
     `KYTY_DEBUG_BC_STORAGE=1` switch, and reject/redirect the binding instead of creating an
     `eStorage` view on an image without `eStorage`. `descriptors.cpp:1136-1160` (storage
     validation in `ResolveTextureInto`), `descriptors.cpp:1255-1305` (storage view check) and
     `668-706` (`TextureViewInfo` view usage) are the relevant sites; `TextureCache::FindTexture` storage
     path is `textureCache.cpp:4350-4410`.
   - Existing validation tools: `KYTY_DEBUG_BC_ALIAS=1` (`textureCache.cpp:3420-3445`),
     `KYTY_DEBUG_IMAGE_REFRESH=min:<hex>` (`textureCache.cpp:262-278`), `KYTY_DEBUG_IMAGE_CHURN=1`
     (`textureCache.cpp:591-603, 5099+`), `KYTY_DEBUG_IMAGE_DOWNLOADS=1`
     (`textureCache.cpp:6301+`), `KYTY_DEBUG_DUMP_IMAGES`/`_FILE` (`textureCache.cpp:5944+`).
     A BC5 dump with `.txt` metadata is under the lab `run/texdump/` folder.

2. **Keep the driver-native path when available.** The existing
   `GetImageFormatProperties(..., storage, ...)` test already enables `eStorage` only when the
   driver reports support; do not force `eStorage` on BC images or create views with usage bits
   absent from the image.

3. **If a BC storage write is confirmed, add an explicit uncompressed staging path** rather than
   relying on BC storage image views:
   - Allocate the BC image for sampling/copies plus a separate same-size uncompressed storage
     image (e.g. raw 128-bit block-sized texels, format selected from the BC block size) or a
     block-texel-view-compatible view if the driver supports the required format feature; bind the
     guest storage descriptor to that image.
   - After the dispatch, copy/encode the raw blocks into the BC image on the GPU (compute encoder
     or copy with matching block layout), mark the BC image GPU-modified and invalidate guest
     copies. The correct raw block layout/coordinate convention must first be proven against a
     real guest shader/dump; do not guess the guest store semantics.
   - If the write is only used as a temporary compression target, a simpler safe fallback is to
     keep a placeholder/uncompressed alias and log it loudly; silently dropping writes is the worst
     option for color fidelity.

## 2. Local patch paths and upstream PR candidates

### 2.1 What the local patch changes (and risks)

| Path | Change | Risk / relevance to hair/color |
|---|---|---|
| `textureCache.cpp:711-731` (`InsertImage`) and `813-875` (`ReleaseIdleImages`) | On failed image creation, erase and release idle images (downloading GPU-modified ones when `SafeToDownload`, no stencil, no pending download), retry until created; otherwise `EXIT`. | This is the PR #2551/#1395-style path. It can now download GPU-written idle images during allocation pressure and release them. `ReleaseIdleImages` does not explicitly exclude depth images with HTile metadata (only `depth_id` stencil associations and `HasStencil`); compressed DCC images are skipped by `BuildDownload` because `metadata.compression != Uncompressed` (`textureCache.cpp:1920-1950`). Potential for stale/HTile interactions under VRAM pressure; not observed in normal runs. |
| `textureCache.cpp:6166+` (`CollectGarbage`) | Clamp pressure/critical thresholds to current `GetTotalMemoryBudget()`. | For an 8 GB card (`m_initial_pressure=1.5 GiB`, `critical=3 GiB`) the caps are non-binding; only small/dynamic budgets change. Low visual risk. |
| `image.cpp:1288-1295` | `Image` returns with null backing if `CreateImage` fails, allowing `InsertImage` retry. | If failure is not OOM (e.g. unsupported format/usage), `ReleaseIdleImages` returns false and the retry loop exits with the original error. No direct visual risk. |
| `ResourceMaterialization.cpp:239-261` (`ReadScalarTable`), `1400-1406` (`CleanBlockCache::Exact`), `1481-1487` (`OrdinaryBlockCache::Exact`) | If the clean/ordinary reader fails (GPU-dirty/unbacked), calls `LibKernel::Memory::ReadGuestOnGpuThread` and returns `true` instead of failing the plan. | **High-interest suspect.** See below. |
| Baseline SRT/DCE (`SrtWalker.cpp`, `ResourceTracking.cpp`, `DeadCodeElimination.cpp`) | `KYTY_SRT_VOID_AS_ZERO` (`SrtWalker.cpp:1301-1306`), `KYTY_SRT_NATIVE_READS` (`ResourceTracking.cpp:796-840`), `KYTY_DCE_PLAN_ROOTS` (`DeadCodeElimination.cpp:67-91`). | Not local patch changes; env-controlled. See §3. |
| Baseline HTile/DCC | `KYTY_HTILE_SURFACE_KEEP`/`KYTY_HTILE_META_KEEP` (`textureCache.cpp:931-1070`), `KYTY_STENCIL_READ_ADOPT` (`textureCache.cpp:3374-3388`), DCC/CMASK `MaterializeColorClear` (`textureCache.cpp:2666-2890`), `MarkHtileStale`/`SyncHtile` (`textureCache.cpp:5520+`). | The local patch's `ReleaseIdleImages` is new pressure-path behavior over these; watch `KYTY_DEBUG_STENCIL_MISS=1`, `KYTY_VERIFY_COLOR_CLEAR=1`, `KYTY_DEBUG_IMAGE_CHURN=1` under memory pressure. |

#### The `ResourceMaterialization.cpp` fallback is the main local-path risk

`ReadShaderGuestMemory` (`pipelineCache.cpp:199-204`) is deliberately clean-only: it returns
`false` when any byte of the range is GPU-dirty or unbacked. The draw-speculation reader
`ReadShaderGuestMemoryAhead` (`pipelineCache.cpp:291-324`) returns `false` and marks
`read_set->complete=false` on a dirty page, so speculation cannot adopt a stale read.

The local fallback bypasses those semantics:

- `CleanBlockCache::Exact` / `OrdinaryBlockCache::Exact` now return `true` after reading guest
  memory with `ReadGuestOnGpuThread` whenever the supplied reader returns false.
- `ReadGuestOnGpuThread` (`src/kernel/memory.cpp:1155-1215`) only takes the clean-backing shortcut
  when the page is marked dirty and the clean-backing read succeeds; otherwise it copies guest
  bytes. On the draw-speculation thread (`GuestGpu::IsGpuThread()` false) it similarly tries
  `TryReadBacking` for a dirty hint, then copies the address. It does not wake/read back a GPU
  image/buffer and does not record the read in the speculation read set.
- `ReadScalarTable` is used for material/table descriptors (`MaterializeIndirectDescriptor`), so
  the same fallback applies there.

If a table page is GPU-dirty (or shares a page with GPU-written bytes) and the clean read fails,
the fallback can therefore make a draw use stale SRT/descriptor bytes, and in speculation windows
can do so without invalidating `reads_current`. That is a plausible source of one-frame wrong
texture binding/color or flicker on the fighters. The fallback is also documented as the fix for
fight flicker/white hair (`source/README.md:15`, `CHANGELOG.md:26-27`), so both effects are
possible: it may hide a materialize failure while introducing stale-read cases.

Recommended investigation/change (not applied here): keep the fallback only where it is actually
an exact GPU-thread read, e.g. gate on `GuestGpu::IsGpuThread()` and never use it for the
speculative `ReadShaderGuestMemoryAhead`/`ReadShaderGuestMemoryClean` readers; return failure so
the plan stays on the GPU or re-materializes. Add an env gate (e.g.
`KYTY_SRT_EXACT_FALLBACK=0`) for A/B and a unit test with a reader returning false and a dirty page.

### 2.2 Upstream PR candidates (raw diffs fetched 2026-12-23, `gh pr diff`)

All four raw diffs fail `git apply --check` on this fork (context/architecture mismatch):
`#2886` fails on `textureCache.cpp/h`, `image.h`, `renderContext.cpp`, tests; `#2889` adds
`cache/imageEdges.{cpp,h}` and fails `textureCache.cpp/h`, `image.cpp/h`, tests; `#2802` fails
`bufferCache.cpp/h`, `streamBuffer.*`, `textureCache.cpp`, `commandScheduler.*`, etc.; `#2615`
fails `graphicsRun.*`, `renderContext.h`, `sync.cpp`, `videoOut.*`.

| PR | Local status / what is missing | Likely to fix remaining flicker/white/color? | Port effort / risk |
|---|---|---|---|
| **#2886** save GPU-written images before unmap | **Missing.** Local `TextureCache::UnmapMemory` (`textureCache.cpp:5910-5942`) frees every image in the range without downloading; `FreeImage` clears `IsGpuModified` before `DeleteImage` (`textureCache.cpp:1114-1118`), and `RenderContext::UnmapMemory` (`renderContext.cpp:232-235`) explicitly documents rule 3 (`KYTY_UNMAP_DRAIN_NEEDED=3`, shipped): "GPU-written images are dropped without a download". | **Highest of the four** for stale-texture/flicker symptoms, if the game unmaps memory holding GPU-written images. Local profile uses `KYTY_UNMAP_SKIP_DRAIN=1` + `KYTY_UNMAP_DRAIN_NEEDED=3`, making this path active by design. It does not explain the `Bc5UnormBlock` warning and has no direct evidence in current logs because there are no recent unmap counters/logs. | **1–2 days**, medium risk. Core port is small (~60–100 lines): sort affected images by last GPU write, resolve maybe-CPU-dirty edge state, call `DownloadImageMemory`, wait for the deferred publication, then free. Local needs `LastGpuWrite` or consistent `write_stamp` updates (local `Image::MarkGpuModified` at `image.h:327-331` does not set a stamp; `CommitGpuWrite` sets `write_stamp` at `textureCache.cpp:4514-4525`, but other `MarkGpuModified` callers do not); skip or explicitly handle compressed-DCC/depth/stencil/metadata images; return whether a download was recorded so `RenderContext::UnmapMemory` can `Finish()`/wait; avoid holding `m_lock` while waiting. Performance risk: extra writebacks/drains on every unmap can undo the 3–5 ms/frame saving rule 3 was introduced for; measure `unmap-wait` counters and fps. Test: PR's `--image-unmap-only` is not in this fork; port it into `ShaderRecompilerComputeTests` (offline GPU test) before a live run. |
| **#2889** edge pages with read-back on | **Concept absent; different design.** Local has `Image::HashGuestEdges` (`image.cpp:1303-1321`), `MarkAsMaybeDirty`/`ResolveMaybeCpuHash` (`textureCache.cpp:1129-1136`, `3123-3145`), and `TrackImageDownload` (`textureCache.cpp:1251-1257`), but no `ImageEdges`, `MarkDirtyIfEdgesModified`, or protected edge-content reconciliation. Local only has `m_readback_linear_images`; `--readback-linear-images` defaults **false** (`emulatorConfig.h:99`, launcher config `configuration.h:142`) and the shipped launcher/jogar scripts do not enable it. `KYTY_READBACK_QUEUE`/`KYTY_GPU_READ_QUEUE` are buffer readback queues, not image readback. | **Low for the shipped profile**, because image read-back is off. It could matter only in an experiment with `--readback-linear-images true` or if image downloads from GC/ReleaseIdleImages race CPU writes to edge pages. Not a first-line explanation for the current hair/white symptom. | **2–3 days**, medium-high risk. Requires replacing local hash-based maybe-dirty logic with `ImageEdges` (`Head`/`Tail`, `Untrack`/`Track`, `BeginReadBack`/`LandReadBack`/`ReadBackTick`) and adapting `TrackImage`/`UntrackImageHead/Tail`/`MarkAsMaybeDirty`/`RefreshImage`; local does not have upstream's `m_readback_tiled_images`/`m_readback_storage_images`, and the test hunk relies on upstream harness helpers. Porting tests manually is required. Defer unless readback-linear is enabled or edge-page truncation is reproduced. |
| **#2802** read back submitted buffer data without a flush | **Partial conceptual overlap, different implementation.** Local already has deferred reads (`KYTY_DEFER_DIRTY_READS`, `KYTY_READBACK_QUEUE`, `KYTY_GPU_READ_QUEUE`, `defer-reads-v2` flags in `bufferCache.cpp:1266-1305, 1743-1756`) and synchronous `DownloadBufferMemory` (`bufferCache.cpp:541+`). PR #2802 adds detached command buffers (`CommandScheduler::BeginDetached`/`SubmitDetached`) and unsubmitted-write range tracking to avoid flush/wait. | **Very low for visual correctness**; it is a drain/performance optimization. It could reduce CPU/GPU gaps but adds ordering hazards if a read overlaps unsubmitted writes. | **2–4 days**, medium-high risk (new detached scheduler state/fence, `renderCompute`/`renderDraw` pending-write recording, `StreamBuffer::MapDownload` wait semantics, tests). Not recommended for the white/flicker issue; only as a measured performance experiment after visual stabilization. |
| **#2615** drain GPU commands while waiting in FlipQueue | **Missing.** Local `RenderContext::GetVideoOut()` returns a reference and asserts non-null (`renderContext.cpp:82-85`, source API differs), `FlipQueue::WaitForSubmitSlot`/`Wait` block on condition variables, and `GuestGpu::ProcessCommands` is not public/pumped from the flip wait. | **Very low for visual correctness**; intended for cp2077 intro latency (CPU/GPU gap up to VBlank). Not a texture/color fix. | **1–2 days**, medium risk (must make `GetVideoOut` nullable or add a narrow hook, change `SendCommand`/`NotifyGpuCommandQueued`, unlock/lock around `ProcessCommands`; GPU-thread/reentrancy risks). Defer. |

Other notes:

- `docs/UPSTREAM-RADAR.md` ranks **#2799/#2798** (HTile clear ownership / stencil association) as
  the top UFC 6-specific fixes. This fork's baseline already contains the earlier equivalent
  switches `KYTY_HTILE_SURFACE_KEEP=1` (comment says upstream PR 1743) and
  `KYTY_STENCIL_READ_ADOPT=1`; they are not part of the four PRs requested here, but should be
  checked before deeper texture changes if fighter silhouettes/black blocks return.
- Profile switches worth A/B-ing for color/flicker (not in the four PRs): the shipped launcher sets
  `KYTY_PORTABILITY_FORCE=1`, which makes `Portability::Allow` return true for every switch
  (`portability.cpp:375-380`), including the `NvidiaOnly` `KYTY_CHAIN_IMAGE_SKIP=1` and
  `KYTY_COMPUTE_CHAIN=1`; `KYTY_SAMPLE_GENERAL=1` is also set. `KYTY_CHAIN_IMAGE_SKIP` skips
  same-layout image hazards inside compute chains (`image.cpp:535-575`, with an explicit comment
  that sampling after a storage write keeps its barrier after black boxes on fighters with
  `KYTY_SAMPLE_GENERAL`). `KYTY_GLOBAL_BARRIER_LITE` is forced back to `0` by the launcher
  (`launch.c:1297-1299`). These are candidates for an offline/static review and later visual A/B,
  not proven causes.

## 3. DCE plan roots, SRT switches, GPU dirty/readback flags and offline test plan

### 3.1 Switch semantics and exact values

| Env | Where / semantics | Shipped state |
|---|---|---|
| `KYTY_DCE_PLAN_ROOTS` | `DeadCodeElimination.cpp:67-91`; enabled when value is non-null and not `"0"`. Roots all `program.descriptor_sources` dwords, indirect selector fields and `program.srt_reads` values for final and resource-tracking DCE (`ShaderRecompiler.cpp:1069`, `ResourceTracking.cpp:393`). Comment: with it cs `47e9336d`/`a8faef16` run instead of being skipped (and notes blue haze); as a global root it changed other shaders' resource tracking (exploding vertices). | Launcher/jogar set `KYTY_DCE_PLAN_ROOTS=1` and `KYTY_DCE_PLAN_ROOTS_HASHES=47e9336dc80f381f,a8faef16ddd2db27` (`ufc6/launcher/launch.c:1289-1290`; `jogar.ps1:209-210`). |
| `KYTY_DCE_PLAN_ROOTS_HASHES` | `HashList` of 16-hex prefixes; empty means all shaders when plan roots enabled. | Exactly the two hashes above. |
| `KYTY_SRT_NATIVE_READS` | `ResourceTracking.cpp:796-840`; enabled only when value is exactly `"1"` (`text[0]=='1'`). Validates a scalar read whose address registers are a phi across structured CFG using the native-CFG address. Comment: without it cloth copy `f00685dcc53ec93e` read record count 0 from BDA and opponent shorts became NaN. Optional `KYTY_SRT_NATIVE_READS_HASHES` scopes it. | Default `"1"` for `PPSA23566` in `src/main.cpp:415` (if env absent); not explicitly set by the launcher but active in the title profile. |
| `KYTY_SRT_VOID_AS_ZERO` | `SrtWalker.cpp:1301-1306`; checked as `KYTY_GETENV(...) != nullptr`, so **any value including `"0"` enables it**. Evaluates a removed `Void`/undefined value as 0 instead of failing the plan. Comment labels it "Diagnostic (the title missing shorts, cs/ps 47e9336d / a8faef16)". | Not set by launcher/jogar; diagnostic only. |
| `KYTY_DEBUG_PLAN_VOID` | `ResourceMaterialization.cpp:1256-1275`; prints plan values pointing at removed `Void` instructions (`plan-void: shader=... stage=... place index`). | Bring-up diagnostic. |
| `KYTY_DEBUG_SRT_FAIL` | `ResourceMaterialization.cpp:1577-1581`; prints first 32 `materialize-failed` lines with shader/stage/index. | Bring-up diagnostic. |
| `KYTY_DEBUG_ACTIVE_SOURCES=<hex>` | `ResourceMaterialization.cpp` around `Materialize`; prints active descriptor sources for one shader (max 400). | Bring-up diagnostic. |
| `KYTY_DEBUG_SCALAR_READS=<hex>` | `ResourceTracking.cpp` comment around `ValidateNativeScalarRead`; logs scalar-read planning and remaining GPU address loads. | Bring-up diagnostic. |
| `KYTY_GPU_DIRTY_TRACK` | `textureCache.cpp:447-520`, `dirtyRefresh.h`; when `"1"`, tracked compute storage-buffer writes set per-DWORD bits in the image's bitmap and `RefreshTracked` copies only marked DWORDs; off-file `KYTY_GPU_DIRTY_TRACK_OFF_FILE`; F9 pause in overlay. | Launcher ON (`launch.c:1192`) and title profile default (`main.cpp:478`). |
| `KYTY_GPU_WRITE_RANGES` | `textureCache.cpp:309-332`; partial GPU buffer writes mark only written ranges; `KYTY_GPU_WRITE_RANGES_OFF_FILE` in-run A/B. | Launcher ON (`launch.c:1191`). |
| `KYTY_IMAGE_REFRESH_NARROW` | `textureCache.cpp:329-340`; range upload for narrow tiled images; `KYTY_VERIFY_IMAGE_REFRESH_NARROW=1` validates. | Launcher SET list sets `1` (`launch.c:1230`). |
| `KYTY_DEFER_DIRTY_READS` / `KYTY_DEFER_READS_V2` (`_GFX`) | `bufferCache.cpp:1266-1305`; deferred GPU-result reads; each has `_OFF_FILE` in-run switch. | `KYTY_DEFER_DIRTY_READS=1` in launcher ON list (`launch.c:1191`). |
| `KYTY_READBACK_QUEUE`, `KYTY_GPU_READ_QUEUE`, `KYTY_STAGING_DEVICE` | `bufferCache.cpp:927`, `1178-1250`, `1743-1756`; separate readback queue / device staging ring; each has `_OFF_FILE`. These are **buffer** readbacks, not image readback. | ON in launcher (`launch.c:1189, 1230`). |
| `KYTY_UNMAP_SKIP_DRAIN`, `KYTY_UNMAP_DRAIN_NEEDED` | `renderContext.cpp:180-310`; skip unmap drain; `NEEDED=1/2/3` selects which cached memory drains (3 = only downloads/labels/GPU-buffer bytes, drops GPU-written images; uses `TextureCache::OnlyCpuWrittenImages`, `textureCache.cpp:5878-5893`). | `SKIP=1`, `NEEDED=3` in launcher (`launch.c:1189, 1230`). This is the #2886 interaction. |
| `KYTY_GC_DIRTY_INTERVAL` | `bufferCache.cpp:4864-4880`; default 0 (every pass); 30 = background cleanup every 30 presented frames. | Launcher `30` (`launch.c:1236`). |
| HTile/DCC/stencil switches | `KYTY_HTILE_META_KEEP=1`, `KYTY_HTILE_SURFACE_KEEP=1` (comments: upstream PR 1743), `KYTY_STENCIL_READ_ADOPT=1` set in `main.cpp:379-389`; `KYTY_DEPTH_STENCIL_REUSE=1`, `KYTY_SAMPLE_DEPTH_CLEAN=1`, `KYTY_DEPTH_EPOCH_EXACT=1` in launcher ON (`launch.c:1207-1209`); `KYTY_ALIAS_SYNC` unset/off (`textureCache.cpp:5068-5069`, comment says hazed in 3/12 runs). | As listed. |
| Color/format switches | `KYTY_SAMPLE_GENERAL=1`, `KYTY_CHAIN_IMAGE_SKIP=1`, `KYTY_COMPUTE_CHAIN=1`, `KYTY_PORTABILITY_FORCE=1`, `KYTY_GLOBAL_BARRIER_LITE=0`; `KYTY_TRANSIT_INLINE=1`, `KYTY_REFRESH_FAST=1`, `KYTY_REFRESH_ADOPT_FAST=1`. | Launcher/jogar defaults; see table above. |
| A/B and verification | `KYTY_DEBUG_AB=<feature>[,feature]` with `KYTY_DEBUG_AB_OFF_FILE=<path>`, `KYTY_DEBUG_AB_SECONDS=<n>`, `KYTY_DEBUG_AB_OFF=1` (`debug.cpp:914-966`); features include `unmapdrain`, `chainimg`, `samplegeneral`, `computechain`, `colorclear`, `cleanpages`, `imagegroups`, `cleanepoch`, `reuse`, `viewmemo`, `storagereuse`, `regiongen`, `rangememo`, `texelwhole`, `exactwrite`, `overlap`, `depthepoch`, `metamemo`, `retick`. Verification: `KYTY_VERIFY_COLOR_CLEAR=1`, `KYTY_VERIFY_IMAGE_REFRESH_NARROW=1`, `KYTY_VERIFY_IMAGE_GROUPS=1`, `KYTY_VERIFY_CLEAN_EPOCH=1`, `KYTY_DEBUG_REFRESH_STATS=1`, `KYTY_DEBUG_DIRTY_GPU_READS=<n>`, `KYTY_DEBUG_STENCIL_MISS=1`. | Offline/static diagnostics; live A/B only when a run is permitted. |

### 3.2 Non-game offline test plan

All commands below are offline (no game launch, no window). Use a build of the current source
clone; `shader-bench` bypasses the `PPSA23566` title profile in `main.cpp`, so profile switches
must be supplied explicitly. The existing lab handoff (`ufc6/lab/HANDOFF.md:47`) also warns that
shader-bench hashes differ from runtime unless the full title-profile environment and arguments
are supplied.

**A. Build offline tools** (configure once with `-DBUILD_TESTING=ON`; target names from
`CMakeLists.txt:760-855`):

```text
cmake -S <source-clone> -B <build> -G Ninja -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON
cmake --build <build> --target kyty_emulator shader_recompiler_compute_tests \
  resource_materialization_tests resource_tracking_tests shader_cfg_tests \
  scalar_provenance_tests image_page_table_tests
```

**B. Offline shader translation matrix** (`--shader-bench`; no game, no window):

Inputs: `<journal>` must be a compatible `.shaders` journal (e.g.
`<build>/_PipelineCache/PPSA23566.shaders` was read successfully: 630 records, key `KytyPC3:...`;
`run/_PipelineCache/PPSA23566.shaders` in the lab is an older/legacy format and was rejected by the
current binary). **Verified caveat:** hashes `47e9336d`/`a8faef16` are not present in the 630-record
journal (`--hash 47e9336d,a8faef16` selected 0 records), so use a journal captured from a
fight/Pro run where those shaders execute, or first extract them via a non-game shader capture.

Base environment for a runtime-matching bench (also set the profile's loop-guard tight list if
matching runtime hashes):

```text
KYTY_TRINITY_MODE=1
KYTY_UNIFORM_BUFFERS=1
KYTY_WAVE64_PROJECTION=1
KYTY_HALF_UNIFORM=1
KYTY_GPU_DIRTY_TRACK=1
KYTY_BDA_ZERO_PAGE=0
KYTY_LDS_WAIT_BARRIER=1
KYTY_SRT_NATIVE_READS=1
KYTY_PRO_SWAPPC_SKIP=1
KYTY_PRO_SWAPPC_LINK=1
KYTY_DEBUG_LOOP_GUARD=1000000
KYTY_DCE_PLAN_ROOTS=1
KYTY_DCE_PLAN_ROOTS_HASHES=47e9336dc80f381f,a8faef16ddd2db27
```

Command:

```text
<build>/kyty_emulator.exe --shader-bench <journal> \
  --hash 47e9336d,a8faef16 --bindless 0 --hw-bounds 1 \
  --validate --repeat 2 --jobs 1 --out <out-dir>
```

Run this matrix and compare: selected-record count, `skipped by replay checks`, `spirv_xxh3`,
`transl_ms`, `--validate` result, and `spv_*.spv` diffs from `--out`:

1. Baseline env above.
2. `KYTY_DCE_PLAN_ROOTS=0` (both hashes leave plan roots; expect different/skipped rows).
3. `KYTY_DCE_PLAN_ROOTS=1` with `KYTY_DCE_PLAN_ROOTS_HASHES` empty (global roots; expect other
   shaders' `spirv_xxh3` to change — do not ship global roots without visual review).
4. `KYTY_SRT_NATIVE_READS=0` and `=1`; scoped `KYTY_SRT_NATIVE_READS_HASHES=47e9336dc80f381f,a8faef16ddd2db27`.
5. `KYTY_SRT_VOID_AS_ZERO=1` and `=0` (note both enable it; unset is the only off state) to test
   whether the two shaders plan with Void-as-zero instead of DCE roots.
6. Add `KYTY_DEBUG_PLAN_VOID=1`, `KYTY_DEBUG_SRT_FAIL=1`, `KYTY_DEBUG_ACTIVE_SOURCES=<hash>` and
   (for GPU-dirty reads) `KYTY_DEBUG_DIRTY_GPU_READS=20`; record output per variant.
7. Optionally run all 630 records with no `--hash` to detect collateral translation changes from
   `KYTY_DCE_PLAN_ROOTS`, `KYTY_SRT_NATIVE_READS`, `KYTY_GPU_DIRTY_TRACK`.

Expected: `--validate` passes in every variant; `--repeat 2` reports no differing SPIR-V; only the
intended hashes change `spirv_xxh3`; no `materialize-failed`/plan-void lines for the selected
shaders in the intended configuration.

**C. Offline GPU unit tests (Vulkan harness, no game):**

```text
<build>/shader_recompiler_compute_tests --image-overlap-only
<build>/shader_recompiler_compute_tests --htile-clear-only
<build>/shader_recompiler_compute_tests --dcc-clear-only
<build>/shader_recompiler_compute_tests --depth-readback-only
<build>/shader_recompiler_compute_tests --storage-sampled-only
<build>/shader_recompiler_compute_tests --buffer-cache-gc-only
<build>/shader_recompiler_compute_tests --buffer-cache-range-only
<build>/shader_recompiler_compute_tests --image-transition-only
<build>/shader_recompiler_compute_tests --image-rebind-only
<build>/shader_recompiler_compute_tests --image-view-only
<build>/shader_recompiler_compute_tests --storage-texture-descriptor-death <hash>
```

Also run `ctest --test-dir <build> -R "resource_materialization|resource_tracking|shader_cfg|scalar_provenance|image_page_table|texture_cache|buffer_cache|image_transfer_layout|host_image_allocation" --output-on-failure`.

Gaps to cover with new offline tests before touching the release build:

- Port/adapt PR #2886's `--image-unmap-only` (`UnmapKeepsImageWrites`) for local
  `UnmapMemory`; assert GPU-written images are written back before unmap, overlapping images keep
  newest writes, and an untracked CPU write on an edge page survives.
- Add a `ResourceMaterialization` test where the clean/ordinary reader returns false for a dirty
  page and assert the fallback does not let draw speculation adopt stale bytes without marking the
  read set incomplete. Use the local `resource_materialization_tests` / `resource_tracking_tests`
  harness (`tests/ResourceMaterializationTests.cpp`, `tests/ResourceTrackingTests.cpp`).
- Add a `ReleaseIdleImages` failure-path test if practical (force a `CreateImage` failure or expose
  the release decision); currently no unit test covers this local patch.

**D. Offline log/dump validation already available:**

- `run/tex1.log`/`run/attr1.log`: warning at BC5 image creation; `0x11a021d000`/`0x11a03a9000`
  512x512 BC5, 10 mips, CPU refresh; no storage-binding failure. Use `KYTY_DEBUG_BC_ALIAS=1`,
  `KYTY_DEBUG_IMAGE_REFRESH=min:<hex>`, `KYTY_DEBUG_IMAGE_DOWNLOADS=1`,
  `KYTY_DEBUG_IMAGE_CHURN=1`, `KYTY_DEBUG_DUMP_IMAGES`/`_FILE`, `KYTY_DEBUG_STENCIL_MISS=1`,
  `KYTY_DEBUG_REFRESH_STATS=1`, `KYTY_VERIFY_COLOR_CLEAR=1` on the next permitted run.
- The release validation logs documented in `docs/LIVE-VALIDATION.md` and `docs/FIDELITY-AB.md`
  had 0 `Error`/`Fatal`/`materialize-failed`, the single `Bc5UnormBlock` warning and no correlation
  with visual anomalies; use those as the baseline expectations.

**E. Live A/B knobs for a later permitted run** (not part of this offline plan): first try
`KYTY_SRT_VOID_AS_ZERO` unset vs `1` (with `KYTY_DEBUG_PLAN_VOID=1`), `KYTY_DCE_PLAN_ROOTS=0` vs
scoped `1`, `KYTY_CHAIN_IMAGE_SKIP=0`, `KYTY_SAMPLE_GENERAL=0`, `KYTY_UNMAP_DRAIN_NEEDED=1/3`,
`KYTY_GPU_DIRTY_TRACK_OFF_FILE`, `KYTY_IMAGE_REFRESH_NARROW=0`, and the #2886 port with
`KYTY_DEBUG_AB=unmapdrain` / `unmap-wait` counters. Validate with the visual guard and
`materialize-failed`/`dirty-gpu-read` log checks.

## 4. Recommended patch outline

1. **BC5 warning/diagnostic (P0, low risk).**
   - `image.cpp` `ImageUsageFlags`: log unsupported storage once per format with guest address/format
     (or downgrade to a debug line when only sampled).
   - `descriptors.cpp` `ResolveTextureInto` / `ValidateStorageTexture` + `textureCache.cpp`
     `FindTexture`: if `storage && info.IsBlock()` (or `BlockCompressedBytesPerBlock(format) != 0`),
     log the binding (shader hash, address, format, extent) under `KYTY_DEBUG_BC_STORAGE=1` and
     bind a safe placeholder/reject rather than creating an `eStorage` view on an image created
     without storage. This makes the warning actionable and prevents a silent bad view.
2. **Make the `ResourceMaterialization.cpp` fallback exact-only (P1, medium risk; A/B first).**
   - Restore `return false` on failed clean reads for speculative/ordinary callers, or at minimum
     gate `ReadGuestOnGpuThread` fallback on `GuestGpu::IsGpuThread()` and never on
     `ReadShaderGuestMemoryAhead`. Add `KYTY_SRT_EXACT_FALLBACK=0` to reproduce the old path for
     comparison, and add a unit test for false-reader + dirty-page behavior.
3. **Port #2886 only as a controlled offline-tested patch (P2, medium risk).**
   - Add per-image `LastGpuWrite` (or guarantee `write_stamp` is set by every
     `MarkGpuModified`/`CommitGpuWrite` call); in `TextureCache::UnmapMemory` sort affected
     GPU-modified images by last write, resolve maybe-CPU-dirty edges (`TrackImage` + edge hash),
     `DownloadImageMemory` them, wait for deferred priority publication, then free; return whether
     a download was recorded and have `RenderContext::UnmapMemory` wait/finish. Explicitly decide
     behavior for DCC/HTile/stencil/metadata and non-`SafeToDownload` images; keep the existing
     `KYTY_UNMAP_DRAIN_NEEDED` paths measurable. Port `--image-unmap-only` to local tests.
4. **BC block-storage fallback (P3, only if P0 diagnostic confirms a write).**
   - Implement an uncompressed staging image + GPU copy/encode into the BC image (or block-texel
     view if the driver reports storage support for the view format); do not assume guest store
     layout without a captured shader/dump. Until then, reject/placeholder and log rather than
     silently dropping writes.
5. **Do not port #2889/#2802/#2615 for this symptom yet.**
   - Revisit #2889 only if `--readback-linear-images` is enabled or edge-page truncation is
     reproduced; revisit #2802/#2615 only as performance experiments after the readback/color
     correctness path is stable.
