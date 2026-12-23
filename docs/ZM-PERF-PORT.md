# ZM-PERF port analysis — KytyPS5-zm-perf -> UFC6-Kyty-v1.3.4-AMD

Date: 2026-12-23
Scope: study `https://github.com/Z0mbieee547/KytyPS5-zm-perf` (`main` at
`00209d7c037222fe2e9afa809a4d4d8d651aa446`) against our source snapshot
(`source` tree, HEAD `8a793528fb7466e5c11eeed9e2de35a7441ceeb6`, shallow) and prototype only
clean, low-risk ports in a temporary clone. No source-clone or release-repo edits were made
other than this document; no build of the full emulator, no game launch, no commit/push.

Paths are sanitized: `<temp>` is the scratch directory (`%TEMP%/zm-port`), `<source>` is the
source clone, `<repo>` is this release repository. The prototype diff is at
`<temp>/kyty-zm-perf-port.patch`; upstream commit extracts are under `<temp>/diffs/`.

## Baseline / conflict summary

Our source snapshot is a newer, differently-specialized KytyPS5 lineage than the base the
zm-perf steps were measured on. It already carries several `cloud-*` optimizations
(`KYTY_DRAW_TEMPLATE`, `KYTY_RT_STATE_CHAIN`, target reuse, readback/async-defer
infrastructure, BDA hint/selective sync, per-range generations). Upstream's `Common::LiveSwitch`
and `shaderEnv.h` do not exist in our tree; our switches are `KYTY_GETENV` static booleans or
`FileSwitch`, and env names are lowercase-independent `KYTY_*` names.

| # | Candidate | Upstream commits (full SHA) | Status in our base | Temp patch |
|---|-----------|-----------------------------|--------------------|------------|
| 1 | `KYTY_PIPELINE_CACHE_ZSTD` zstd driver cache | `8c8f6199ef3a9e8f03887d353dc699c00e530c9b` | Applicable (self-contained), ported | Yes |
| 2 | `perf_bda_dirty_filter` dirty-page subrange filter | `b6594b505481529347d4c932bbd0352580938a30`, promoted `1c2b591ddbfed4664e3b38b2536294c8b4977930` | Adaptable; only legacy/null-region BDA fallback in our base | Yes |
| 3 | Skip intro launcher flags | `c71b35c6f46c10540e3d98285bc7cd8de7ab3d06` | Release path already passes both flags; Qt launcher aligned | Yes (1 line) |
| 4 | `perf_target_repeat_fast` repeat render-target fast path | `1fde535e832d01a38f08b9aabdf0993d86347b72`, promoted `fbdd8fe5f3af682e0a108cf85a5061cfebe0756f` | Superseded/conflicting architecture | No |
| 5 | `perf_region_buf_proof` 4 MiB region buffer-epoch proof | `c236a1c1d0b925837f08aa9129b87206d9330972`, promoted `93fe1e5ea6d2c0ffe1f0522672fc7ecc431187d7` | Architecture absent; concept covered by liveness/per-range proofs | No |
| 6 | `KYTY_PERF_ASYNC_CALLER_DL` async caller downloads | origin `a8f1079f6a285c9b4282447ca5ed6415f49d5520`, live switch `ba3889eef1f3f88f4607faf0652e6f75e6e6379e`, promote/revert-eager `ecf3837f752778e9da10e6f4de71694966ce0353` | Superseded by `ReadMemoryAsync` + readback queue | No |
| 7 | `WavePairRule` cap / branchless `EmitPairExchange` | `778519fc2f459ebe4371fd274d07e346ef6910c9` | No wave-pair architecture in our backend | No |
| 8 | PC-style quality presets launcher | `1007d5db837b17b88a2108b5899991398fd3e9a2` | Release/custom launcher already has quality presets; different Qt/NVIDIA stack | No |

## Recommended order

1. **zstd pipeline cache** — self-contained disk-size/load win; already ported and syntax-compiled.
   Validate one startup load/save cycle, then measure cache size and save time.
2. **Launcher skip-intro line (`--no-splash`)** — zero risk; release launcher scripts already pass
   both flags, this only aligns the bundled Qt launcher checkbox.
3. **BDA dirty filter** — safe fallback-path improvement; A/B with
   `KYTY_PERF_BDA_DIRTY_FILTER=0` vs `1` only if BDA fallback is visible in profiles.
4. **Do not port Step 5D** unless profiling shows `AcquireRenderTargets` as a hotspot; our base
   already has target reuse + chain render-state reuse + draw templates. If revisited, extend the
   existing `TakeChainRenderState` validation instead of adding upstream's `TargetAcquireMemo`.
5. **No action** for Step 5A, Step 1B, Step 6B, or upstream quality presets: the first three depend
   on upstream-only architecture or are already superseded; quality presets are covered by the
   shipped release/custom launcher.

---

## 1. zstd pipeline cache — PORTED (highest value, low risk)

Upstream commit: `8c8f6199ef3a9e8f03887d353dc699c00e530c9b`
`perf(pipelineCache): add automatic zstd compression for Vulkan driver pipeline cache`
(1 file, +195/-32 in `src/graphics/host_gpu/renderer/pipeline/pipelineCache.cpp`; upstream already
linked `libzstd_static` via CMake commit `ec8b75b244ddc4dcadd43d558a345cfb0b10df94`).

What upstream does:
- Keeps the existing `signature + XXH3(payload) + payload` file prefix unchanged.
- If `KYTY_PIPELINE_CACHE_ZSTD` is unset or truthy (default ON), writes `KZST` magic + `uint64`
  raw size followed by a zstd stream (level 3, 4 MiB output buffer, `ZSTD_c_nbWorkers=4`).
- On load, detects the magic, streams decompression, then verifies the same XXH3 hash over the
  uncompressed payload; uncompressed legacy files still load. `=0` disables compression.
- Upstream claims transparent disk savings with zero startup penalty (its `Tried_Tested` only
  notes the feature; no separate A/B number in the commit).

Adaptation in our source (`<temp>/kyty-zm-perf-port.patch`):
- `src/graphics/host_gpu/renderer/pipeline/pipelineCache.cpp`
  - Added `<zstd.h>` and helpers `DriverCacheZstdEnabled`, `ReadFileChunked`/`WriteFileChunked`
    (1 GiB pieces for our `Common::File` 32-bit sizes), `DecompressDriverCacheZstd`,
    `WriteDriverCacheFile`.
  - `LoadDriverCacheShard`: reads payload into `stored_data`, decompresses only when the payload
    starts with `KZST`, then runs the existing XXH3 validation; uncompressed files are moved
    straight into `initial_data` (backward compatible).
  - `WriteDriverCache`: builds the same `signature + XXH3` prefix, then calls
    `WriteDriverCacheFile`; logs compressed/original sizes.
  - Env default matches upstream: unset/ON compresses; `KYTY_PIPELINE_CACHE_ZSTD=0`/`false`/`no`
    writes the old uncompressed format. Uses `KYTY_GETENV` (our switch mechanism) instead of
    upstream `std::getenv`.
  - **Deliberate deviation:** our `3rdparty/CMakeLists.txt` builds zstd with
    `ZSTD_MULTITHREAD_SUPPORT OFF`, so the patch does **not** set `ZSTD_c_nbWorkers` (single-threaded
    stream, level 3). Upstream's `ZSTD_c_nbWorkers=4` would not be available in this dependency
    configuration.
- `CMakeLists.txt`
  - Added `libzstd_static` to `kyty_emulator_link_libraries`, mirroring upstream's CMake commit.
    (Our existing build already links `_deps/zstd-build/lib/zstd_static.lib` transitively through
    `common -> ZArchive::zarchive -> libzstd_static`; the explicit link also propagates zstd's
    public include directory so `<zstd.h>` compiles in `pipelineCache.cpp`.)

Conflicts/risks: none with gameplay; cache format is backward-compatible and hash remains over the
uncompressed payload, so driver/shader signatures are unchanged. First save after enabling writes
the compressed format; compression runs on the existing save thread / shutdown save and adds CPU
time there (level 3 single-thread). Decompression runs once at shard load. No new files, no game
data. If exported binary size matters, note `src/common/archivePack.cpp` intentionally kept the
zstd writer out of the emulator object graph; this patch now pulls zstd compressor symbols in,
which is expected for the feature.

Verification: `pipelineCache.cpp` compiled cleanly with `clang-cl` using the existing release
compile flags (temp clone headers first, zstd include from the cached dependency), return code 0;
only pre-existing warnings. Not full-linked.

Expected benefit: large `_PipelineCache/<title>.bin` shards (often hundreds of MB to multiple GB
for UFC6) shrink substantially on disk; load I/O decreases; saves are transparent. No direct FPS
change.

## 2. `perf_bda_dirty_filter` — PORTED (adapted, fallback-path only in our base)

Upstream commits:
- `b6594b505481529347d4c932bbd0352580938a30` — `perf(bufferCache,shaderBench): add live-switchable
  perf_bda_dirty_filter + split prep columns (Step 3A)`
- `1c2b591ddbfed4664e3b38b2536294c8b4977930` — promote default to 1

Upstream diff:
- `memoryTracker.h`: adds `ForEachCpuDirtySubrange(vaddr, size, range_func)` emitting exact
  CPU-dirty page runs without clearing dirty bits; untracked regions emit their full slice.
- `bufferCache.cpp` (`SynchronizeBuffersInRange`): collects dirty runs, walks `m_buffers` with an
  O(log N) clean-gap jump, calls `SynchronizeBuffer` at most once per overlapping buffer over the
  dirty span.
- Measurement-only `shaderBench.cpp` / `scripts/bench_ab.py` columns are not applicable/ported.

Upstream measured result (`Tried_Tested.md`): `bda` `-19.86%`, `sync_buf` `-7.29%`, `avg_us`
`-7.61%`, `p50_us` `-3.94%`; controlled spin +0.40 FPS (+2.55%, -1.59 ms/frame).

Adaptation in our source:
- `src/graphics/host_gpu/memoryTracker.h`: adds `ForEachCpuDirtySubrange` implemented with our
  `RegionManager::ForEachModifiedRange<DirtySource::Cpu, false>` under the manager lock, plus the
  conservative full-slice emission for an untracked (`nullptr`) region because our new managers
  start fully CPU-dirty. Does not create regions, clear bits, or publish hints.
- `src/graphics/host_gpu/renderer/cache/bufferCache.cpp`: adds `BdaDirtyFilterEnabled()`
  (`KYTY_PERF_BDA_DIRTY_FILTER`, default ON; `0` falls back to the old full scan) and ports the
  dirty-run filter into `SynchronizeBuffersInRange`, using `thread_local` runs and the same
  clean-gap jump. Our function has no `BufferSyncStats*` parameter, so the lambda calls the
  existing two-argument signature. No `Common::LiveSwitch` exists here; a static `KYTY_GETENV`
  bool is used like the rest of our tree.

Conflict/applicability: our base's main BDA path is `SynchronizeBdaSelective` (BDA hint words per
4 MiB region + `SynchronizeDirtyOwners` / `SynchronizeDirtyOwnerSpans`), which already syncs only
dirty runs/owners. `SynchronizeBuffersInRange` is called by `SynchronizeBdaLegacy` and by
`SynchronizeBdaRegion` when a region has no `RegionManager` yet. Therefore the upside on UFC6 is
much smaller than upstream's Step 3A; if the selective path always succeeds, this is close to a
no-op. It is still safe and cheap, and matches upstream semantics if the filter is enabled only
for those fallback ranges. Default ON mirrors upstream; can be disabled with
`KYTY_PERF_BDA_DIRTY_FILTER=0` for A/B or if a problem is suspected.

Verification: `bufferCache.cpp` (which instantiates the new `memoryTracker.h` template) compiled
cleanly with `clang-cl` using the existing release flags and temp headers, return code 0.

Expected benefit: none-to-small on UFC6's selective BDA path; up to low-single-digit CPU/frame in
titles that hit legacy/null-region BDA sync repeatedly (upstream saw +2.5% spin).

## 3. Skip intro / launcher features — PARTIAL (1-line Qt launcher alignment; rest already in release)

Upstream commit: `c71b35c6f46c10540e3d98285bc7cd8de7ab3d06`
`launcher: add Skip Sony intro toggle (--no-splash --skip-notice-screen)`
- Adds `skip_sony_intro` to `Configuration`, a checkbox in both `.ui` files, dialog wiring, and in
  `CreateEmulatorArgs` passes `--no-splash` + `--skip-notice-screen` when checked.

Our state:
- The shipped release path already passes both flags: `jogar.ps1` includes `--no-splash` and
  `--skip-notice-screen true`; the custom `ufc6/launcher` already passes `--no-splash` and has a
  “Skip intro logos” patch toggle. So the release launcher does not need a new toggle.
- The bundled Qt `src/launcher` already has `skip_notice_screen` (“Skip boot logos”, tooltip
  “Skip startup logos and notices in supported games.”) and passes `--skip-notice-screen`, but it
  never passed `--no-splash`. Patched `src/launcher/src/mainDialog.cpp` to append `--no-splash`
  in the same `if (info.skip_notice_screen)` block.

Conflict: none. Upstream's `configuration.h` layout and UI files are different (our custom
launcher is unrelated to the Qt UI), so only the one-line `--no-splash` behavior was ported.
Quality presets from upstream `1007d5db837b17b88a2108b5899991398fd3e9a2` are tied to the upstream
Qt+DLSS/FSR settings UI; our release already ships AMD visual quality 0.5/0.7/0.8 profiles and
the custom launcher's own quality/presentation controls, so that commit was not ported.

Verification: change is identical in form to existing `args << ...` calls; the Qt launcher was
not compiled here because the temp build has no Qt autogen headers (`ui_main_dialog.h` is
generated and absent). Reviewed by inspection only.

Expected benefit: no change to the shipped release path (already has bootflow/skip-intro flags);
keeps the optional Qt launcher consistent.

## 4. `perf_target_repeat_fast` — NOT PORTED (superseded / architecture conflict)

Upstream commits:
- `1fde535e832d01a38f08b9aabdf0993d86347b72` — implementation, default 0
- `fbdd8fe5f3af682e0a108cf85a5061cfebe0756f` — promote default 1 + ledger
- Files: `textureCache.cpp/.h` (`m_meta_epoch`, `BumpMetaEpoch`, `VerifyRepeatRenderTargets`,
  `alias_free_epoch`), `imageInfo.h` (`operator==`), `renderDraw.cpp` (`TargetAcquireMemo`,
  `AcquireRenderTargets`).
- Upstream measurement (`Tried_Tested.md`): CPU frame time `14.83 -> 14.19 ms` (`-0.64 ms/f`,
  `-4.3%`); `--shader-bench` weighted avg `-2.54%`, `bindless -4.08%`, `prep_today -3.16%`,
  `sync_buf -2.08%`. The win is removing per-target exclusive `m_lock` acquisitions, metadata map
  lookups, stencil association and view scans on repeated identical target sets.

Why not ported:
- Our `renderDraw.cpp` already has a whole-render-state fast path: `KYTY_RT_STATE_CHAIN`
  (`TakeChainRenderState` / `RecordChainRenderState`, default ON) returns the cached
  `RenderState` when the chain's targets still pass `IsRenderTargetCurrent` /
  `IsDepthTargetCurrent` and no metadata/clear/feedback changed.
- Our `AcquireRenderTargets` already reuses per-target views via `TargetReuseEnabled` (default
  ON) with per-image `RangeGeneration` (`IsRenderTargetCurrent`/`IsDepthTargetCurrent`); depth
  reuse validates metadata/frame generations per target.
- `KYTY_DRAW_TEMPLATE` (default ON) pre-validates targets with per-target
  `TextureCache::TemplateMetaReason`, explicitly ignoring unrelated global generation bumps, and
  has its own target/descriptor checks.
- `Image::Transit` has an inline no-barrier fast path (`TransitInline`) when layout/access already
  match.

Directly applying upstream's patch would duplicate/conflict with those paths:
- Upstream keys the memo on `DebugPresentCount()`, `cache.GcTick()`, `DrawRepeat::g_image_registry_epoch`
  and `m_meta_epoch`; our `TextureCache` exposes neither `GcTick()` nor those globals, and our
  `Image`/`ImageMetadataInfo` fields (metadata kind, stencil record, alias tracking) differ from
  the upstream fork's `Image` fields (`alias_free_epoch`, `lru_touch_tick`, etc.).
- Our `m_draw_chain`/`m_color_target_sources`/`m_depth_target_source` state and clear/feedback
  rules already encode the equivalent invariants (`surface_meta_generation`,
  `meta_clear_generation`, `HasPendingHtileFills`, later `KYTY_HTILE_LATE_CLEAR` handling).

Recommendation: do not force the patch. If profiling on RDNA1 shows `AcquireRenderTargets` is
still significant, implement a smaller experiment that generalizes `TakeChainRenderState`'s
existing checks (same buffer/targets/view generations, no clears/feedback, same meta
generations) to non-chain repeats, with a verification switch that compares against a full
acquire. Expected benefit on our base is smaller and unproven because target/chain/template reuse
already covers the common repeats.

## 5. `perf_region_buf_proof` — NOT PORTED (architecture absent; concept already present)

Upstream commits:
- `c236a1c1d0b925837f08aa9129b87206d9330972` — implementation default 0
- `93fe1e5ea6d2c0ffe1f0522672fc7ecc431187d7` — promote default 1
- Depends on upstream-only infrastructure added by `d23dbd92` and others:
  `BufferPeek` / `PeekBuffer` / `PeekProofFail` / `ObtainMemoRegions` / `PlanStageEntry` /
  `BufferSourceHolds` in `bufferCache.h/.cpp` and `descriptors.cpp`, plus
  `g_buffer_registry_epoch`, `g_buffer_region_epochs`, `ReadBufferRegionEpochs`,
  `CaptureBufferRegionEpochs`, `BufferRegionEpochsMatch`, `CPU_DIRTY_REGION_COUNT`.
- Upstream measurement (`Tried_Tested.md`): spin `18.38 -> 19.71 FPS` (`+7.26%`, `-3.68 ms/f`,
  CPU `-3.15 ms/f`); standing `+4.03%` (`-1.98 ms/f`); stage-1 check 1,048,576 compared, `bad=0`.
  It replaces the global buffer-registry epoch check on `BufferPeek::Ready` / `BufferSourceHolds` /
  `FindBuffers` plan entries with local 4 MiB region epochs so unrelated buffer creates/deletes stop
  invalidating untouched buffer proofs.

Why not ported:
- Our `bufferCache.cpp` has no `PeekBuffer`, no `BufferPeek`/plan stage entry, no
  `g_buffer_registry_epoch` or region-epoch arrays; `ObtainBuffer` is called directly through
  `RenderExecutor`/descriptors. The patch has no anchor points.
- Our base already has the same *concept* in its own hot paths: `BufferCache::IsBufferAlive()`
  (live slot + in-bounds, exact for non-overlapping buffers) is used as a fallback when the
  global `BufferSetGeneration` changes in `VbIbCacheV2` (vertex/index ranges) and
  `CrossBufferCacheV2` (descriptor buffers), and the texture cache uses per-range
  `RangeGeneration` / `ImageGeneration` plus per-target template validation instead of global
  generation rejections. `BufferKeep` (`KYTY_BUFFER_KEEP`) is env-gated and its previous-source
  check still compares `source.buffer_set == buf_set`; a future small experiment could add the
  same `IsBufferAlive` fallback there, but that is not upstream's 4 MiB epoch design and is not
  needed for the default path.
- `VbIbCacheV2` and `CrossBufferCacheV2` are opt-in env switches in our tree
  (`KYTY_VB_IB_CACHE_V2`, `KYTY_CROSS_BUFFER_CACHE_V2`); enabling them plus `KYTY_BUFFER_KEEP` is
  the closest existing equivalent to the upstream proof path and should be measured first before
  adding new epoch tables.

Expected benefit if reproduced natively: the concept is high value in descriptor/buffer-heavy
scenes (upstream +4-7% FPS), but it requires a design matched to our `RenderExecutor`/descriptor
memo rather than a cherry-pick. Document only; do not force.

## 6. `KYTY_PERF_ASYNC_CALLER_DL` — NOT PORTED (already superseded)

Upstream history:
- `a8f1079f6a285c9b4282447ca5ed6415f49d5520` (`feat(gpu): merge AnyKyty-Perf v40b GPU stack`)
  introduced the async caller-driven download path in `BufferCache::ReadMemory`: for a faulting
  guest thread (`allow_defer`, `!census.active`, `buffer.Mapped().empty()`), issue
  `DownloadBufferMemory<true>` on the GPU thread, return the copy tick as `*defer`, flush without
  waiting on the GPU thread, and let the caller wait off-thread.
- `ba3889eef1f3f88f4607faf0652e6f75e6e6379e` made it live-switchable (`perf_async_caller_dl`,
  also added the reverted `eager_batch`).
- `ecf3837f752778e9da10e6f4de71694966ce0353` promoted `perf_async_caller_dl` default 1, reverted
  `eager_batch`.
- Upstream A/B: standing `18.58 -> 19.25 FPS` (`+0.67 FPS`, `+3.59%`, `-1.86 ms/frame`); spin
  `+6.06%`, `-3.46 ms/frame`.

Our base: `BufferCache::ReadMemory` already sends non-GPU-thread reads to `ReadMemoryAsync`
(`BufferCache.cpp`), which asks the GPU thread for a download and publishes it while the caller
waits (`PublishQueuedReadback`, `m_readback_queue`, armed pages/`QueryReadback`, `Wait`,
`WaitPriorityOperations`). GPU-thread reads are intentionally synchronous because the thread
consumes the bytes itself. There is no `allow_defer` / `DownloadBufferMemory<true>` split to
carry the upstream patch. Keep `ReadMemoryAsync`/readback queue behavior; do not add the env
switch.

## 7. `WavePairRule` exchange cap / branchless `EmitPairExchange` — NOT PORTED (N/A)

Upstream commit: `778519fc2f459ebe4371fd274d07e346ef6910c9`
`perf(shader): Step 6B cap WavePairRule on high-exchange medium shaders (90:3600) and drop dead
sequence store in pair-barrier exchange`
- `shaderEnv.h`: adds `KYTY_PERF_STEP6B_PAIR_BARRIER_FAST` / `KYTY_PERF_STEP6B_PAIR_MAX_EXCHANGES`.
- `ShaderRecompiler.cpp`: counts exchange opcodes (`ConditionRef` non-scalar, `Ballot`,
  `ReadLane`, `ReadFirstLane`) and disables `ir.pair_by_rule` for medium wave64 shaders with
  >90 exchanges under 3600 words; changes `EliminateReadLane` arity to pass the pairing result.
- `spirvEmitterHelpers.cpp`: moves the pair exchange store into the barrier branch and drops the
  release store for the barrier path.

Our base has no wave-pair translation at all: no `WavePairPlanned`, `pair_by_rule`,
`EmitPairExchange`, `pair_barrier` or `common/shaderEnv.h`; our `IR::EliminateReadLane(ir,
wave_size)` has a different signature and the downstream emitter has no pair exchange helper.
Porting would require the unrelated wave-pairing backend; documented as not applicable.

## 8. Quality launcher presets — NOT PORTED (already covered / different stack)

Upstream commit `1007d5db837b17b88a2108b5899991398fd3e9a2` adds PC-style Low/Medium/High/Ultra/Custom
presets + live VRAM bar to the Qt launcher and adjusts `samplerCache.cpp`. Our release already
ships AMD visual quality profiles 0.5/0.7/0.8 (`ufc6-visual-*.json`, `jogar.ps1 -Quality`) and the
custom `ufc6/launcher` already exposes quality/DLSS/FSR/presentation/preset options. The upstream
Qt UI is not the shipped launcher stack; no port.

---

## Prototype patch and verification

- Temp clone: local clone of `<source>` at `8a793528fb7466e5c11eeed9e2de35a7441ceeb6` into
  `<temp>/zm-port/kyty`; upstream clone of the public repo into `<temp>/zm-port/upstream`
  (HEAD `00209d7c037222fe2e9afa809a4d4d8d651aa446`); candidate diffs exported to
  `<temp>/zm-port/diffs/*.diff`.
- Patch file: `<temp>/zm-port/kyty-zm-perf-port.patch` (461 lines, relative `a/`/`b/` paths, no
  personal paths). It contains:
  - `CMakeLists.txt` (`libzstd_static` link)
  - `src/graphics/host_gpu/renderer/pipeline/pipelineCache.cpp` (zstd cache)
  - `src/graphics/host_gpu/memoryTracker.h` (`ForEachCpuDirtySubrange`)
  - `src/graphics/host_gpu/renderer/cache/bufferCache.cpp` (`KYTY_PERF_BDA_DIRTY_FILTER`)
  - `src/launcher/src/mainDialog.cpp` (`--no-splash` with skip-notice-screen)
- Compile verification performed (no full build):
  - `pipelineCache.cpp`: compiled with `clang-cl` using the existing release build's compile
    defines/flags, temp-clone headers first and the cached zstd include; return code 0 (only
    pre-existing warnings).
  - `bufferCache.cpp`: compiled the same way (instantiates `ForEachCpuDirtySubrange` and the
    bufferCache changes against temp `memoryTracker.h`); return code 0 (only pre-existing warnings).
  - `mainDialog.cpp`: not compiled because the cached build lacks generated Qt autogen headers
    (`ui_main_dialog.h`); change is one line matching existing `args <<` usage.
- Release repo changed only by adding `docs/ZM-PERF-PORT.md`. Source clone untouched. No game
  files/dumps added, no game launch, no commit/push.


## Runtime verification (2026-12-23)
- Built candidate and 260s smoke: GAME SMOKE PASS, 0 Error/Fatal; log `saved 28245124 bytes (7907209 bytes zstd) to _PipelineCache/PPSA23566.bin`; adopted in root emulator (e4e0868a…).
