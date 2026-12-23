# Readback/unmap fidelity fix: `ResourceMaterialization` fallback and unmap write-back

Date: 2026-12-23. Scope: static source work in the source clone
`<source-clone>`
(branch `integration/amd-prs-bundle`, base local HEAD `554b8f65` at analysis time;
`source/README.md` patched tree was `e6f7b413…` at analysis time and is now `afe6e52`; historical
snapshot). No build, no game launch,
no commit/push. Only these files were edited by this task:

- `src/graphics/shader/recompiler/ir/passes/ResourceMaterialization.cpp`
- `src/graphics/host_gpu/renderer/cache/textureCache.cpp` / `.h`
- `src/graphics/host_gpu/renderer/renderContext.cpp` (comments/log label only)
- `tests/ResourceMaterializationTests.cpp`

This follows up `docs/TEXTURE-READBACK-ANALYSIS.md` (sections 2.1 "The
`ResourceMaterialization.cpp` fallback is the main local-path risk" and 4 items 2-3) and
`docs/UPSTREAM-RADAR.md` (#2886 readback/unmap).

> Workspace note: the source clone working tree also contained unrelated modifications to
> `image.cpp`, `imageView.h`, `videoOut.cpp` and `vulkanWindow.cpp` from another process during
> this task; they were neither made nor touched here, and are not part of the diff below.

## A. `ResourceMaterialization.cpp` fallback fix

### A.1 What dbe90d0 did and why it is risky

Local commit `dbe90d0` added an unconditional `ReadGuestOnGpuThread(...); return true;` fallback
in three places when the clean/ordinary reader returns false:

- `ReadScalarTable` (indirect descriptor material/table/key reads);
- `CleanBlockCache::Exact` (both whole 64-byte block prefetch and exact dword fallback);
- `OrdinaryBlockCache::Exact`.

Problems found by static review:

1. **Draw speculation thread.** `ProgramCache::Speculate` runs on its own thread
   (`GuestGpu::IsGpuThread()` false) with `ReadShaderGuestMemoryAhead` as both readers. A failed
   exact read marks `SpeculatedReadSet::complete = false`, but the fallback still read guest
   memory and returned `true`. `ReadLogger` had already logged the reader result as failed
   (`ok=false`), so the snapshot's value came from the fallback while `ReadsUnchanged` on the GPU
   thread only compares `ok` (if the GPU reader also fails, `false == false` is treated as
   unchanged) and `DrawSpeculator::ReadsCurrent` returns `true` when no buffer/image write happened
   since `read_after`, without consulting `complete`. The fallback bytes are not in the speculated
   read set and can be stale backing/raw guest bytes, so a draw could adopt an unverified snapshot.
2. **Block prefetch.** On a 64-byte block read failure, `CleanBlockCache::Read` called `Exact` for
   the whole block; the fallback made `block->clean = true` from a raw 64-byte guest read and then
   served later dword reads from that cache, instead of falling back to the requested exact reads.
   It also read past the requested range (e.g., the `TestCleanBlockReads` table at a 0x30 offset
   would raw-read an unmapped block start).
3. **Captured reads.** `ReadScalarTable` receives the observed/capture runtime when
   `capture_specialization_reads` is set. A fallback there returns values without recording the
   range in `program.ThreadScratch().specialization_reads`, breaking the capture/disjointness proof
   (`WrittenBuffersDisjoint`).
4. **Unmapped/garbage addresses.** Any reader failure (including unbacked/invalid descriptor
   addresses) was followed by a raw copy, which could fault on an unmapped host address.

### A.2 Implemented fix

`ResourceMaterialization.cpp`:

- Added `ExactReadFallbackAllowed()` and `ReadExactGuestFallback(address, values)` (lines ~37-71):
  - fallback is allowed only when `Libs::Graphics::GuestGpu::IsGpuThread()` is true and
    `KYTY_SRT_EXACT_FALLBACK` is not `"0"` (default on for Thread_Gpu, A/B switch);
  - the range is rejected unless it is within `AddressMask` without wrap and
    `MappedRangeSize(address, bytes) == bytes` (never raw-dereference an unmapped range);
  - only then calls `ReadGuestOnGpuThread`.
- `ReadScalarTable` takes `bool allow_fallback`; callers pass `!capture_reads` from `Materialize`
  (via `MaterializeIndirectDescriptor`), so captured reads never use the fallback. On non-GPU
  threads or with capture enabled, a failed clean read returns false.
- `CleanBlockCache`:
  - new `ReadClean()` calls only the clean reader;
  - block prefetch uses `ReadClean(block_address, block->words)`. If the whole-block read fails,
    `block->clean` stays false and `Read` falls through to `Exact(requested address, values)`;
  - `Exact` = `ReadClean(...) || ReadExactGuestFallback(...)`.
- `OrdinaryBlockCache`:
  - block prefetch guards `read_memory_block != nullptr` and keeps its result uncached on failure;
  - `Exact` = `read_memory(...) || ReadExactGuestFallback(...)`.
- Updated the `dbe90d0` comments to document the Thread_Gpu-only contract and the speculation
  read-set/capture rules.
- `KYTY_SRT_EXACT_FALLBACK=0`: disables the fallback (restores pre-`dbe90d0` strict failure) for
  A/B without rebuilding. Note the speculation/non-GPU behavior is never enabled by this switch.

Why white hair/skin flicker should not regress: in-game materialization of draws/dispatches runs
on `Thread_Gpu` (`ProgramCache::Get` and `Write/Refresh` paths; look-ahead also runs on
`Thread_Gpu`), so the exact fallback that fixed the title's dirty-page material tables remains
active there for clean/ordinary failures and indirect table reads. Only non-GPU callers (draw
speculation thread, offline tools/tests, teardown/prefetch paths not on `Thread_Gpu`) now get the
reader's failure, which makes materialization fail and the GPU thread re-materialize/refresh the
draw rather than adopting unverified values. Speculation adoption on a failed read is expected to
go down (same as before `dbe90d0`); if a live A/B shows a performance/flicker change, compare
`KYTY_SRT_EXACT_FALLBACK=1` vs `0` first.

### A.3 Test added

`tests/ResourceMaterializationTests.cpp`: `TestRejectedCleanReadDoesNotFallBackOffGpuThread()`
(runs after `TestCleanBlockReads`). It refreshes a `MemoPlanExtra::MemoryPredicate` plan with
`specialization_block_reads = true` and `reject_strict = true`; off `Thread_Gpu` (the test process)
the refresh must return false instead of performing a raw guest read of the fake table address.
This is a direct regression test for the speculation/off-GPU path; the existing
`TestCleanBlockReads` 0x30-offset case also now exercises "block read fails, exact reads succeed"
without the raw block read.

## B. Minimal unmap write-back for GPU-written images (PR #2886-inspired)

### B.1 Shipped behavior before this change

With the launcher's `KYTY_UNMAP_SKIP_DRAIN=1` and `KYTY_UNMAP_DRAIN_NEEDED=3`,
`RenderContext::UnmapMemory` skips the full drain for GPU-written images (`OnlyCpuWrittenImages`
false only ends the open pass), then calls `TextureCache::UnmapMemory`. The old `UnmapMemory`
called `FreeImage` for every image in the range; `FreeImage` clears `IsGpuModified` and deletes the
image without downloading. So GPU-written guest bytes in an unmapped range were dropped (the
comment called them "gpu-written images dropped"). `TextureCache::FreeImage` already waits for
`HasPendingDownload(range)` before deleting, which makes a download-before-free safe while guest
memory is still mapped.

### B.2 Implemented minimal behavior

`TextureCache::UnmapMemory` (`textureCache.cpp:5917+`) now returns `bool` and, only when
`KYTY_UNMAP_SKIP_DRAIN=1` **and** `KYTY_UNMAP_DRAIN_NEEDED=3` are set (plus
`KYTY_UNMAP_IMAGE_DOWNLOAD` not `"0"`), and only on the GPU thread with an active scheduler:

- collects the region's images and stable-sorts them by existing `Image::write_stamp` ascending
  (oldest first) so overlapping images land newest-write-last in guest memory;
- for each registered, GPU-modified, non-association (`!depth_id`) image:
  - skips metadata/stencil images (`info.HasMetadata()` / `info.HasStencil()`) — they keep the old
    drop path;
  - resolves a maybe-CPU-dirty edge only when a baseline hash already exists
    (`IsMaybeCpuDirty() && !IsDefinitelyCpuDirty() && !NeedsMaybeCpuHash()`): if the edge hash
    changed, `ResolveMaybeCpuHash` marks the image CPU-dirty, so `SafeToDownload()` is false and
    the guest's bytes are kept; otherwise (`NeedsMaybeCpuHash()` true) it conservatively skips the
    download;
  - requires the whole image range to be tracked (`IsTracked()` and `track_addr/end` equal to the
    image range), so an image with an untracked head/tail edge (possible CPU write) is not
    overwritten by the native image;
  - requires `SafeToDownload()` and calls the existing `DownloadImageMemory(id)`; if it schedules
    a download, `write_back = true`. `FreeImage(id)` then waits for the pending publication
    (existing loop) before clearing GPU-modified and deleting;
- when the new switches are not both set, behavior is identical to before (images freed without
  download; this also keeps existing direct `TextureCache::UnmapMemory` unit tests unchanged).

`RenderContext::UnmapMemory` (`renderContext.cpp:231+`) only updates the rule-3 comment and the
`unmap-wait` log label (`gpu-written image ranges`), and explicitly discards the new return value
(`(void)m_texture_cache.UnmapMemory(...)`) because `TextureCache::UnmapMemory` waits for its own
download publications before returning. No new wait/drain was added to the hot path; the existing
`Finish`/`WaitPriorityOperations`/`EndRendering` logic is unchanged.

### B.3 Deliberate gaps vs full PR #2886 / risks

- Not a full port: this fork has `write_stamp`/`unpublished_write`/`IsMaybeCpuDirty`/`HashGuestEdges`
  but not upstream's `ImageEdges`/`MarkDirtyIfEdgesModified`/`LastGpuWrite`/`m_gpu_writes`. We use
  the existing tracker state and write stamp. `write_stamp` is updated by `CommitGpuWrite`/copies
  but not by every `MarkGpuModified` (e.g., some stencil-adopt paths); those images are skipped by
  the stencil/metadata guards, but this is not identical to #2886's per-image write counter.
- Depth images are not explicitly excluded; `BuildDownload` rejects unsupported depth formats, and
  no metadata/stencil depth image is downloaded. Images with DCC/HTile metadata, stencil, and
  non-`SafeToDownload` images are still dropped as before; HTile/DCC/stencil unmap preservation
  remains a separate project.
- No `PublishImage`/alias ordering rewrite: existing alias sync is untouched; sorted downloads use
  `DownloadImageMemory` (its `DeferPriorityOperation` writes backing) and `FreeImage`'s existing
  pending wait. If multiple images download, `FreeImage` waits per image, which can stall the GPU
  thread for each download; `KYTY_UNMAP_IMAGE_DOWNLOAD=0` is the A/B off switch. This is the main
  performance risk of the minimal port.
- The PR #2886 `CheckUnmapKeepsImageWrites` GPU test (`--image-unmap-only`) was not ported (would
  require adding/altering `tests/ShaderRecompilerComputeTests.cpp`, and no build was run here).
  Its coverage is: GPU-written linear targets survive unmap/remap, overlapping images keep newest
  writes, a guest write on an untracked edge survives. Our guards target those cases, but the
  offline GPU test should be ported/run in the next build window before relying on it live.
- The test process (`texture_cache.UnmapMemory` direct calls in `ShaderRecompilerComputeTests.cpp`)
  is off `Thread_Gpu` or lacks the two env switches, so new behavior is inactive there; runtime
  unmaps go through `RenderContext::UnmapMemory` -> `SendCommandSync` on `Thread_Gpu`.

## C. Build/link note

No build was run (another process may compile). Static checks performed: `git diff --check` clean.
Compile-ability notes:

- `ResourceMaterialization.cpp` now includes `graphics/guest_gpu/graphicsRun.h` for
  `GuestGpu::IsGpuThread()` and calls `Libs::LibKernel::Memory::MappedRangeSize` (already declared
  in `kernel/memory.h`). Note that standalone test targets `resource_materialization_tests` /
  `resource_tracking_tests` / `scalar_provenance_tests` list only
  `ResourceMaterialization.cpp`, `SrtWalker.cpp`, `gpu_format.cpp`, `hostMemory.cpp` (plus test
  sources) and do not compile `kernel/memory.cpp`/`graphicsRun.cpp`; `dbe90d0` already introduced
  a `ReadGuestOnGpuThread` reference in those targets, and this change adds
  `MappedRangeSize`/`GuestGpu::IsGpuThread`. If those test targets are built, add the required
  kernel/graphics sources (or stubs) to their CMake source lists; the full emulator target already
  has them.
- `TextureCache::UnmapMemory` return type changed from `void` to `bool`; all existing callers
  ignore the result (valid C++), and the header declaration was updated.

## D. Validation plan

1. **Static (done):** `git diff --check`; review includes/types; no `.crush`/payload changes.
2. **Offline build/tests (not run here; when build is available):**
   - configure as in `docs/TEXTURE-READBACK-ANALYSIS.md` section 3.2 (with linker fix above for
     standalone targets if needed), build `kyty_emulator`, `resource_materialization_tests`,
     `resource_tracking_tests`, `scalar_provenance_tests`, `shader_recompiler_compute_tests`;
   - run `resource_materialization_tests` (expect `all cases passed`, including the new test);
   - run `ctest --test-dir <build> -R "resource_materialization|resource_tracking|scalar_provenance|shader_recompiler_compute" --output-on-failure`;
   - for the unmap change, port/run a GPU test equivalent to PR #2886 `CheckUnmapKeepsImageWrites`
     (linear GPU-written targets, overlapping images newest-wins, untracked guest edge preserved,
     both with env `KYTY_UNMAP_SKIP_DRAIN=1 KYTY_UNMAP_DRAIN_NEEDED=3` and with
     `KYTY_UNMAP_IMAGE_DOWNLOAD=0` as the old-behavior control).
3. **Offline shader bench (no game):** run the `--shader-bench` matrix from
   `docs/TEXTURE-READBACK-ANALYSIS.md` section 3.2 variants 1-7; confirm `--validate` passes,
   `--repeat 2` stable, and only intended hashes change; check `materialize-failed`/`plan-void`
   counts with `KYTY_DEBUG_SRT_FAIL=1`/`KYTY_DEBUG_PLAN_VOID=1`; compare
   `KYTY_SRT_EXACT_FALLBACK=1` vs `0` for no unexpected SPIR-V differences.
4. **Live A/B (only when a run is permitted, no launch here):**
   - Baseline shipped: `KYTY_UNMAP_SKIP_DRAIN=1 KYTY_UNMAP_DRAIN_NEEDED=3`.
   - A/B `KYTY_UNMAP_IMAGE_DOWNLOAD=0` vs default `1` with `tools/visual_guard.py` and logs:
     check hair/skin flicker, white crown, color drift, stutter; inspect `unmap-wait` counters and
     `KYTY_DEBUG_DIRTY_GPU_READS=20`, `KYTY_DEBUG_AB=unmapdrain`, `KYTY_VERIFY_COLOR_CLEAR=1`,
     `KYTY_DEBUG_IMAGE_CHURN=1`, `KYTY_DEBUG_IMAGE_DOWNLOADS=1`.
   - A/B `KYTY_SRT_EXACT_FALLBACK=0` vs default `1` (and `KYTY_DEBUG_AB=specprep`,
     `KYTY_VERIFY_SPEC_READS=1`, `KYTY_DEBUG_SRT_FAIL=1`) to confirm the GPU-thread fallback is
     still required for hair/flicker and that speculation failures fall back cleanly to GPU-thread
     materialization.
   - If unmap downloads cause hitches, keep `KYTY_UNMAP_IMAGE_DOWNLOAD=0` as immediate mitigation;
     the source behavior is otherwise identical to previous builds when the two env switches are
     absent.

## E. Exact diff (this task only)

```diff
diff --git a/src/graphics/host_gpu/renderer/cache/textureCache.cpp b/src/graphics/host_gpu/renderer/cache/textureCache.cpp
index fb71217..5ddfbd6 100644
--- a/src/graphics/host_gpu/renderer/cache/textureCache.cpp
+++ b/src/graphics/host_gpu/renderer/cache/textureCache.cpp
@@ -5907,7 +5907,28 @@ void TextureCache::DescribeImagesIn(uint64_t address, uint64_t size) {
 	std::fflush(stdout);
 }
 
-void TextureCache::UnmapMemory(uint64_t address, uint64_t size) {
+// KYTY_UNMAP_SKIP_DRAIN=1 with KYTY_UNMAP_DRAIN_NEEDED=3 (the shipped rule) leaves an unmapped
+// range's GPU-written images dropped without a download. Save them into guest memory before they
+// are freed, as upstream PR #2886 does, so a GPU-written surface the game unmaps keeps its
+// contents. Active only for that rule so the default/full-drain paths and offline tests keep their
+// previous behavior; KYTY_UNMAP_IMAGE_DOWNLOAD=0 disables it for A/B comparison. The upload helper
+// must have a current command buffer, so this is GPU-thread only (the runtime unmap runs on
+// Thread_Gpu through RenderContext::UnmapMemory; direct TextureCache unmap tests do not).
+static bool UnmapImageWriteBackEnabled() {
+	static const bool enabled = [] {
+		const char* image = KYTY_GETENV("KYTY_UNMAP_IMAGE_DOWNLOAD");
+		if (image != nullptr && std::strcmp(image, "0") == 0) {
+			return false;
+		}
+		const char* skip = KYTY_GETENV("KYTY_UNMAP_SKIP_DRAIN");
+		const char* rule = KYTY_GETENV("KYTY_UNMAP_DRAIN_NEEDED");
+		return skip != nullptr && std::strcmp(skip, "1") == 0 && rule != nullptr &&
+		       std::strcmp(rule, "3") == 0;
+	}();
+	return enabled;
+}
+
+bool TextureCache::UnmapMemory(uint64_t address, uint64_t size) {
 	ChurnReason reason("unmap");
 	if (!GuestRange {address, size}.Valid()) {
 		EXIT("TextureCache: invalid unmap range\n");
@@ -5932,13 +5953,54 @@ void TextureCache::UnmapMemory(uint64_t address, uint64_t size) {
 	});
 	m_pending_htile_any.store(!m_pending_htile_fills.empty(), std::memory_order_relaxed);
 	auto images = FindImagesInRegion(address, size, false);
-	for (const auto id: images) {
+	const bool write_back_enabled = UnmapImageWriteBackEnabled();
+	// Oldest GPU write first: overlapping images are downloaded in write order so the newest one
+	// lands in guest memory last. A failed download keeps the previous behavior (image freed).
+	std::vector<ImageId> ordered(images.begin(), images.end());
+	if (write_back_enabled && ordered.size() > 1) {
+		std::ranges::stable_sort(ordered, {}, [this](ImageId id) {
+			return m_slot_images[id].write_stamp;
+		});
+	}
+	bool write_back = false;
+	for (const auto id: ordered) {
 		auto owner = m_slot_images.try_get(id);
 		if (owner == nullptr) {
 			continue;
 		}
+		if (write_back_enabled && m_scheduler.Active() && GuestGpu::IsGpuThread() &&
+		    owner->registered && owner->IsGpuModified() && !owner->depth_id) {
+			// Metadata/stencil images keep their old drop path: the readback formats and the
+			// compressed metadata's ownership are not proven for an unmap write-back.
+			bool download = !owner->info.HasStencil() && !owner->info.HasMetadata();
+			// Resolve a tracked-but-maybe-CPU-written edge page before deciding: a guest write
+			// whose edge hash changed marks the image CPU-dirty (SafeToDownload false) and keeps
+			// the guest bytes. Without a baseline hash the guest's bytes are kept as well.
+			if (download && owner->IsMaybeCpuDirty()) {
+				if (owner->IsDefinitelyCpuDirty() || owner->NeedsMaybeCpuHash()) {
+					download = false;
+				} else {
+					(void)owner->ResolveMaybeCpuHash(owner->HashGuestEdges());
+				}
+			}
+			if (download) {
+				// An image no longer watched over its whole guest range may have an untracked
+				// CPU write: do not overwrite guest bytes with the native image (PR #2886's
+				// edge guard, using the tracker state this cache keeps).
+				download = owner->IsTracked() &&
+				           owner->track_addr == owner->info.data.address &&
+				           owner->track_addr_end == owner->info.data.End() &&
+				           owner->SafeToDownload();
+			}
+			if (download && DownloadImageMemory(id)) {
+				write_back = true;
+			}
+		}
+		// FreeImage waits for a pending download over the image before clearing GPU-modified and
+		// deleting it, so the write-back is published while guest memory is still mapped.
 		FreeImage(id);
 	}
+	return write_back;
 }
 
 // KYTY_DEBUG_DUMP_IMAGES=<guest address, hex>[,...] with KYTY_DEBUG_DUMP_IMAGES_FILE=<path>: when
diff --git a/src/graphics/host_gpu/renderer/cache/textureCache.h b/src/graphics/host_gpu/renderer/cache/textureCache.h
index b12d0e0..293ce7c 100644
--- a/src/graphics/host_gpu/renderer/cache/textureCache.h
+++ b/src/graphics/host_gpu/renderer/cache/textureCache.h
@@ -306,7 +306,9 @@ public:
 	// (2026-10-23). GPU thread only.
 	void               DropStaleHtile(uint64_t address, uint64_t size, const char* writer);
 
-	void UnmapMemory(uint64_t address, uint64_t size);
+	// Returns whether a GPU-written image's contents were scheduled to be downloaded into guest
+	// memory before it was freed (KYTY_UNMAP_SKIP_DRAIN=1 with KYTY_UNMAP_DRAIN_NEEDED=3; PR #2886).
+	bool UnmapMemory(uint64_t address, uint64_t size);
 	void ProcessDownloadImages();
 	// KYTY_DEBUG_DUMP_IMAGES (see textureCache.cpp): writes the listed images to files at a frame's
 	// end while the trigger file exists.
diff --git a/src/graphics/host_gpu/renderer/renderContext.cpp b/src/graphics/host_gpu/renderer/renderContext.cpp
index 702c4f4..dc8433a 100644
--- a/src/graphics/host_gpu/renderer/renderContext.cpp
+++ b/src/graphics/host_gpu/renderer/renderContext.cpp
@@ -231,8 +231,10 @@ void RenderContext::UnmapMemory(uint64_t vaddr, uint64_t size) {
 		// interrupts. The upload helper may still be reading the range, so a skipped drain joins it.
 		// =3: waits only for work that still writes guest bytes of this range. A buffer download in
 		// flight: its own tick. GPU-written buffer bytes: InvalidateMemory downloads them and waits
-		// for that. GPU-written images are dropped without a download, and stay alive for queued work
-		// as any replaced image does (DeleteImage). A label or an image download here: full drain.
+		// for that. GPU-written images are downloaded into guest memory before they are freed when
+		// this rule is active (TextureCache::UnmapMemory, PR #2886-style; metadata/stencil images and
+		// untracked CPU-written edges keep the old drop path), and stay alive for queued work as any
+		// replaced image does (DeleteImage). A label or an image download here: full drain.
 		static const int needed_rule = [] {
 			const char* text = KYTY_GETENV("KYTY_UNMAP_DRAIN_NEEDED");
 			return text == nullptr ? 0 : std::strcmp(text, "1") == 0 ? 1 : std::strcmp(text, "2") == 0 ? 2
@@ -268,7 +270,7 @@ void RenderContext::UnmapMemory(uint64_t vaddr, uint64_t size) {
 			if (counts[0] % 2000 == 0) {
 				std::printf("unmap-wait: %" PRIu64 " cached unmaps: drained image-download=%" PRIu64 " label=%" PRIu64
 				            ", waited download=%" PRIu64 ", gpu-written bytes=%" PRIu64
-				            ", gpu-written images dropped=%" PRIu64 "\n",
+				            ", gpu-written image ranges=%" PRIu64 "\n",
 				            counts[0], counts[1], counts[2], counts[3], counts[4], counts[5]);
 				std::fflush(stdout);
 			}
@@ -300,7 +302,8 @@ void RenderContext::UnmapMemory(uint64_t vaddr, uint64_t size) {
 			JoinAsyncUploads();
 		}
 		m_buffer_cache.InvalidateMemory(vaddr, size);
-		m_texture_cache.UnmapMemory(vaddr, size);
+		// UnmapMemory waits for its own image write-backs before freeing them (see its comment).
+		(void)m_texture_cache.UnmapMemory(vaddr, size);
 		std::lock_guard lock(m_mapped_ranges_mutex);
 		m_mapped_ranges.Subtract(vaddr, size);
 		AdvanceBdaEpoch();
diff --git a/src/graphics/shader/recompiler/ir/passes/ResourceMaterialization.cpp b/src/graphics/shader/recompiler/ir/passes/ResourceMaterialization.cpp
index 15b5c85..0a1efb0 100644
--- a/src/graphics/shader/recompiler/ir/passes/ResourceMaterialization.cpp
+++ b/src/graphics/shader/recompiler/ir/passes/ResourceMaterialization.cpp
@@ -3,6 +3,7 @@
 #include "common/assert.h"
 #include "common/switches.h"
 #include "graphics/guest_gpu/gpu_format.h"
+#include "graphics/guest_gpu/graphicsRun.h"
 #include "graphics/shader/recompiler/ShaderRecompiler.h"
 #include "graphics/shader/recompiler/BufferFormat.h"
 #include "graphics/shader/recompiler/ir/ShaderIR.h"
@@ -32,6 +33,40 @@ namespace {
 constexpr uint64_t AddressMask            = 0x0000ffffffffffffull;
 constexpr uint64_t MaxIndirectDescriptorProbes = 65536u;
 
+// Exact-read fallback (dbe90d0): a clean/ordinary reader that rejects a table page the GPU wrote
+// must not fail the draw's resource materialization on Thread_Gpu, where ReadGuestOnGpuThread
+// serves the page's clean bytes from the backing and GPU-written bytes through the GPU's readback.
+// The fallback is valid only there. On the draw speculation thread (and other non-GPU callers) the
+// readers deliberately fail a GPU-dirty range (ReadShaderGuestMemoryAhead marks the speculated read
+// set incomplete; the block reader leaves the range unrecorded so the caller retries exact reads).
+// Reading guest memory here instead would return bytes that are not in SpeculatedReadSet and may
+// be stale, and could let a snapshot materialized without the reader's result be adopted. So a
+// non-GPU thread gets the reader's failure, the speculation is not adopted, and Thread_Gpu
+// materializes the draw itself. Offline tools and tests, which run outside Thread_Gpu, keep the
+// strict reader semantics as well. KYTY_SRT_EXACT_FALLBACK=0 disables it for A/B comparison.
+bool ExactReadFallbackAllowed() noexcept {
+	static const bool enabled = [] {
+		const char* text = KYTY_GETENV("KYTY_SRT_EXACT_FALLBACK");
+		return text == nullptr || std::strcmp(text, "0") != 0;
+	}();
+	return enabled && Libs::Graphics::GuestGpu::IsGpuThread();
+}
+
+bool ReadExactGuestFallback(uint64_t address, std::span<uint32_t> values) {
+	if (values.empty() || !ExactReadFallbackAllowed()) {
+		return false;
+	}
+	const auto bytes = values.size_bytes();
+	// The strict readers already rejected this range; never dereference an unmapped address or
+	// let a 48-bit address wrap through the copy.
+	if (address > AddressMask || bytes - 1u > AddressMask - address ||
+	    Libs::LibKernel::Memory::MappedRangeSize(address, bytes) != bytes) {
+		return false;
+	}
+	Libs::LibKernel::Memory::ReadGuestOnGpuThread(address, values.data(), bytes);
+	return true;
+}
+
 bool SpecializationFail(std::string_view message) {
 	std::fprintf(stderr, "shader resource specialization failed: %.*s\n",
 	             static_cast<int>(message.size()), message.data());
@@ -237,7 +272,7 @@ void MarkCleanFlatSlots(const ResourcePlan& program, const DescriptorSource* sou
 }
 
 bool ReadScalarTable(uint64_t base, uint64_t size, uint64_t dynamic_offset,
-                     const SrtRuntime& runtime, std::span<uint32_t> words) {
+                     const SrtRuntime& runtime, std::span<uint32_t> words, bool allow_fallback) {
 	const auto offset = dynamic_offset & ~uint64_t {3};
 	const auto count = std::min<uint64_t>(words.size(), offset < size ? (size - offset) / 4u : 0u);
 	std::ranges::fill(words.subspan(count), 0u);
@@ -257,8 +292,9 @@ bool ReadScalarTable(uint64_t base, uint64_t size, uint64_t dynamic_offset,
 	    runtime.read_specialization_memory(SpecializationUserdata(runtime), address, prefix)) {
 		return true;
 	}
-	Libs::LibKernel::Memory::ReadGuestOnGpuThread(address, prefix.data(), prefix.size_bytes());
-	return true;
+	// Exact-read fallback; refused on non-GPU threads and while reads are captured (the captured
+	// range list must contain every descriptor input the shader specialization depended on).
+	return allow_fallback && ReadExactGuestFallback(address, prefix);
 }
 
 // Plan roots for the Value-based SrtWalker and the node-based SrtEvaluator.
@@ -312,6 +348,7 @@ bool MaterializeIndirectDescriptor(const ResourcePlan& program, const Roots& roo
                                    const DescriptorValue& material_value,
                                    const DescriptorValue& table_value, uint32_t resource_index,
                                    uint32_t dword_count, const SrtRuntime& runtime,
+                                   bool exact_fallback,
                                    typename Roots::Walker& clean, ResourceSnapshot& snapshot,
                                    std::vector<DescriptorValue>& descriptors,
                                    std::vector<Specialization>&  specializations,
@@ -323,10 +360,12 @@ bool MaterializeIndirectDescriptor(const ResourcePlan& program, const Roots& roo
 	                           uint64_t count) {
 		keys.resize(count);
 		if (step == 4u) {
-			return ReadScalarTable(material.Base48(), material.GetSize(), first, runtime, keys);
+			return ReadScalarTable(material.Base48(), material.GetSize(), first, runtime, keys,
+			                     exact_fallback);
 		}
 		for (auto& key: keys) {
-			if (!ReadScalarTable(material.Base48(), material.GetSize(), first, runtime, {&key, 1}))
+			if (!ReadScalarTable(material.Base48(), material.GetSize(), first, runtime, {&key, 1},
+				                     exact_fallback))
 				return false;
 			first += step;
 		}
@@ -404,7 +443,7 @@ bool MaterializeIndirectDescriptor(const ResourcePlan& program, const Roots& roo
 				if (offset > UINT32_MAX) return false;
 				uint32_t key = 0;
 				if (!ReadScalarTable(material_base, UINT64_MAX, static_cast<uint32_t>(offset),
-				                     runtime, {&key, 1}))
+				                     runtime, {&key, 1}, exact_fallback))
 					return false;
 				keys.push_back(key);
 				mask &= mask - 1u;
@@ -453,7 +492,7 @@ bool MaterializeIndirectDescriptor(const ResourcePlan& program, const Roots& roo
 			const auto table_offset =
 			    static_cast<uint32_t>(key * indirect.table_stride) + indirect.table_offset;
 			if (!ReadScalarTable(table_base, table_size, table_offset, runtime,
-			                     std::span(candidate.dwords).first(dword_count))) {
+			                     std::span(candidate.dwords).first(dword_count), exact_fallback)) {
 				return false;
 			}
 		} else if (!clean.EvaluateDescriptor(listed[entry], candidate)) {
@@ -1397,13 +1436,15 @@ private:
 		bool                                clean = false;
 	};
 
+	// A clean reader only: a whole-block prefetch that fails must leave the block uncached and let
+	// the requested dwords be read exactly, as before dbe90d0.
+	bool ReadClean(uint64_t address, std::span<uint32_t> values) const {
+		return m_source.read_specialization_memory != nullptr &&
+		       m_source.read_specialization_memory(SpecializationUserdata(m_source), address, values);
+	}
+
 	bool Exact(uint64_t address, std::span<uint32_t> values) const {
-		if (m_source.read_specialization_memory != nullptr &&
-		    m_source.read_specialization_memory(SpecializationUserdata(m_source), address, values)) {
-			return true;
-		}
-		Libs::LibKernel::Memory::ReadGuestOnGpuThread(address, values.data(), values.size_bytes());
-		return true;
+		return ReadClean(address, values) || ReadExactGuestFallback(address, values);
 	}
 
 	bool Read(uint64_t address, std::span<uint32_t> values) {
@@ -1427,7 +1468,7 @@ private:
 				m_count++;
 			}
 			block->address = block_address;
-			block->clean   = Exact(block_address, block->words);
+			block->clean   = ReadClean(block_address, block->words);
 		}
 		if (!block->clean) {
 			return Exact(address, values);
@@ -1479,11 +1520,11 @@ private:
 	};
 
 	bool Exact(uint64_t address, std::span<uint32_t> values) const {
-		if (m_source.read_memory != nullptr && m_source.read_memory(m_source.userdata, address, values)) {
+		if (m_source.read_memory != nullptr &&
+		    m_source.read_memory(m_source.userdata, address, values)) {
 			return true;
 		}
-		Libs::LibKernel::Memory::ReadGuestOnGpuThread(address, values.data(), values.size_bytes());
-		return true;
+		return ReadExactGuestFallback(address, values);
 	}
 
 	bool Read(uint64_t address, std::span<uint32_t> values) {
@@ -1507,7 +1548,9 @@ private:
 				m_count++;
 			}
 			block->address = block_address;
-			block->whole   = m_source.read_memory_block(m_source.userdata, block_address, block->words);
+			block->whole   = m_source.read_memory_block != nullptr &&
+			                 m_source.read_memory_block(m_source.userdata, block_address,
+			                                            block->words);
 		}
 		if (!block->whole) {
 			return Exact(address, values);
@@ -1685,9 +1728,10 @@ bool Materialize(const ResourcePlan& program, const Roots& roots, const SrtRunti
 			DescriptorValue table;
 			if (!indirect_inputs(indirect, material, table) ||
 			    !MaterializeIndirectDescriptor(program, roots, buffer.source, indirect, material,
-			                                   table, i, 4u, observed, clean, snapshot,
-			                                   snapshot.buffers, specialization.buffers,
-			                                   ShaderInfo::MaxBuffers, NormalizeIndirectStoreBuffer)) {
+			                                   table, i, 4u, observed, !capture_reads, clean,
+			                                   snapshot, snapshot.buffers,
+			                                   specialization.buffers, ShaderInfo::MaxBuffers,
+			                                   NormalizeIndirectStoreBuffer)) {
 				return ReportMaterializeFailure(program, "indirect buffer", i);
 			}
 		} else if (!evaluate(buffer.source, snapshot.buffers[i])) {
@@ -1749,9 +1793,9 @@ bool Materialize(const ResourcePlan& program, const Roots& roots, const SrtRunti
 			};
 			if (!indirect_inputs(indirect, material, table) ||
 			    !MaterializeIndirectDescriptor(program, roots, image.source, indirect, material,
-			                                   table, i, 8u, observed, clean, snapshot,
-			                                   snapshot.images, specialization.images, UINT32_MAX,
-			                                   normalize)) {
+			                                   table, i, 8u, observed, !capture_reads, clean,
+			                                   snapshot, snapshot.images,
+			                                   specialization.images, UINT32_MAX, normalize)) {
 				return ReportMaterializeFailure(program, "indirect image", i);
 			}
 		} else {
diff --git a/tests/ResourceMaterializationTests.cpp b/tests/ResourceMaterializationTests.cpp
index 058487a..8db1be1 100644
--- a/tests/ResourceMaterializationTests.cpp
+++ b/tests/ResourceMaterializationTests.cpp
@@ -740,6 +740,19 @@ void TestCleanBlockReads() {
   }
 }
 
+void TestRejectedCleanReadDoesNotFallBackOffGpuThread() {
+  using namespace Libs::Graphics::ShaderRecompiler::IR;
+  // The exact-read fallback (dbe90d0) only applies on Thread_Gpu. This test runs elsewhere:
+  // a rejected strict read must fail the refresh instead of reading the raw guest address
+  // (which is not a host pointer here and would fault), as the draw speculation readers rely on.
+  const auto plan = MemoPlan(MemoPlanExtra::MemoryPredicate, false);
+  MemoFixture rejected;
+  rejected.block_reads = true;
+  rejected.memory.reject_strict = true;
+  Check(!rejected.Refresh(plan),
+        "a rejected clean read fell back to raw guest memory off Thread_Gpu");
+}
+
 void TestDirectConditions() {
   using namespace Libs::Graphics::ShaderRecompiler::IR;
   // Every refresh reads flat SRT slots directly, so a branch condition over a
@@ -921,6 +934,7 @@ int main() {
   TestMemoTracksActiveSources();
   TestMemoRejectsUntrackedInputs();
   TestCleanBlockReads();
+  TestRejectedCleanReadDoesNotFallBackOffGpuThread();
   TestDirectConditions();
   std::puts("ResourceMaterializationTests: all cases passed");
   return 0;
```



## Build/runtime verification (2026-12-23)
- Applied the `ImageIds` custom-container vector fix and Windows `small` macro rename; candidate built cleanly and passed GAME SMOKE PASS (260 s, 0 errors, 3 prints, visual_guard 0, tutorial 59.5-59.6 fps).
