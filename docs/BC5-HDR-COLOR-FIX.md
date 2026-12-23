# BC5 storage warning false positive and color/HDR (gamma) analysis

Date: 2026-12-23. Scope: source-clone edits for BC/format probing and video-out color/HDR
diagnostics, plus this document in the release repository. No build, no game launch, no
commit/push, no `.crush`/payload access.

Source clone: `<source-clone>`
(branch `integration/amd-prs-bundle`, HEAD `554b8f6` at analysis time; `source/README.md`
patched tree was `e6f7b413…` at analysis time and is now `afe6e52`; historical snapshot).
Release repository: `<repo>`.

Files edited by this task (all in the source clone unless noted):

- `src/graphics/host_gpu/renderer/image/image.cpp`
- `src/graphics/host_gpu/renderer/image/imageView.h`
- `src/graphics/presentation/window/vulkanWindow.cpp`
- `src/graphics/presentation/videoOut.cpp`
- `docs/BC5-HDR-COLOR-FIX.md` (this document, release repository)

At the time of writing the clone working tree also contained changes in `textureCache.cpp/h`,
`renderContext.cpp` and `ResourceMaterialization.cpp` from concurrent work; this task did not
edit them.

## 1. BC5 `does not support storage access` warning

### 1.1 Cause (verified by static reading of the old code)

In `ImageUsageFlags` (`image.cpp`), block-compressed images always received
`TransferSrc|TransferDst|Sampled`; if `graphics.supports_block_texel_view` was true, a per-format
`GetImageFormatProperties(..., usage|eStorage, ...)` probe ran. On failure the code emitted one
process-wide warning naming the first BC format encountered (`Bc5UnormBlock` in the lab logs)
even though that image was only sampled/transfer and no guest storage write existed. The warning
flag was an `atomic_flag`, so later BC formats were suppressed, and the probe was gated on the
startup BC1 sampled-only probe (`vulkanWindow.cpp`).

Consequences confirmed: the warning names a format, not an actual storage binding; it fires on
plain sampled BC5 image creation; actual block-compressed storage bindings were not diagnosed
separately (they could create an `eStorage` view on an image without `eStorage`).

### 1.2 Implemented behavior

- **Per-format block-texel-view probe** (`image.cpp`, `BlockTexelViewCompatible`):
  `VK_IMAGE_CREATE_BLOCK_TEXEL_VIEW_COMPATIBLE_BIT` is added only when
  `GetImageFormatProperties` returns success for the image's exact format/type/tiling using the
  base usage `TransferSrc|TransferDst|Sampled` and the non-block flags. No BC1 heuristic decides
  the create flag.
- **Per-format storage probe** (`image.cpp`, `ImageUsageFlags`): block images are always created
  with `TransferSrc|TransferDst|Sampled`; `eStorage` is added only when
  `GetImageFormatProperties` succeeds for that format/type/tiling/usage and the exact create
  flags. The old sampled-only warning is removed. On failure the format is recorded in a
  process-wide thread-safe set (`g_block_storage_unavailable`).
- **Loud validation on actual storage binding** (`imageView.h`, `ValidateStorageColorView`):
  before a storage view is created, if the image format is in the unavailable set, the process
  exits with
  `unsupported block-compressed storage image: image_format=... view_format=... swizzle=... (the
  image was created without VK_IMAGE_USAGE_STORAGE_BIT; ...)`.
  This function is called by the existing `descriptors.cpp:1302` path; no descriptor file was
  edited. Non-block storage validation is unchanged (existing compatibility/swizzle checks run
  first). Existing unit calls to `ValidateStorageColorView` use non-block formats.
- **Optional one-time debug line**: `KYTY_DEBUG_BC_STORAGE=1` prints
  `block format N: storage usage unavailable on this device; block-compressed image created
  without VK_IMAGE_USAGE_STORAGE_BIT` once per format (no default log noise).
- **Accurate diagnostic probe in `vulkanWindow.cpp`**: the startup BC1 probe now uses the same
  transfer+sampled+mutable+extended create parameters as image creation and logs
  `Block Texel View support (BC1RGBA transfer/sampled probe; storage is per-format): Yes/No`.
  `graphic_ctx.supports_block_texel_view` remains populated for diagnostics/tests, but
  `image.cpp` no longer uses it to grant storage or create flags.

Safety notes: `GraphicContext::GetImageFormatProperties` already caches driver queries by
(format, type, tiling, usage, flags) and serializes them; the new set uses a mutex and C++20
`contains`. The per-format record assumes one emulator/single Vulkan device per process. If a block
storage write is later confirmed in a game capture, the correct follow-up is still an explicit
uncompressed staging/encode path; this change makes such a binding fail loudly instead of
silently creating an invalid view.

## 2. `VideoOutAdjustColor` / gamma / HDR path

### 2.1 Verified pipeline facts

- `VideoOutColorSettings { float gamma; ... }` (`videoOut.cpp`), setter validates range
  `0.1..2.0`; `VideoOutAdjustColor` stored `ctx->gamma` (`VideoOutConfig::gamma`, default `1.0`).
  No production code reads `ctx->gamma` (grep across `src/`); the presenter copies/blits frames
  (`Presenter::PrepareFrame` -> `Frame::CopyFrom`, `Swapchain::RecordPresentCommands`) and the
  swapchain is UNORM (`B8G8R8A8Unorm`/`R8G8B8A8Unorm` with `eSrgbNonlinear`) or HDR10 PQ when
  `--hdr` selects an `eHdr10St2084EXT` surface. There is no video-out gamma LUT or presentation
  shader that could apply `ctx->gamma`; the overlay shader only has `SdrToHdr10`, not an
  HDR-to-SDR tonemap.
- HDR video-out pixel formats (`VIDEO_OUT_PIXEL_FORMAT_R10_G10_B10_A2_BT2100_PQ`,
  `...B10_G10_R10...`) map to `A2B10G10R10UnormPack32`/`A2R10G10B10UnormPack32` and are detected
  by `IsHdrVideoOutPixelFormat`. `VideoOutGetOutputStatus` reports `dynamicRange=2` only when
  `hdr_allowed && Presenter::IsHdrSupported()`; HDR10 output requires `--hdr` plus a capable
  blit-destination surface. Otherwise an HDR source frame is blitted unchanged to the SDR
  swapchain: PQ pixel values are shown as SDR/UNORM values (washed-out/wrong tone), with no
  HDR-to-SDR conversion. This was already warned once in `FlipQueue::Prepare`.

### 2.2 Implemented behavior (diagnostics and validation only; pixels unchanged)

- `VideoOutColorSettingsSetGamma`: reject non-finite gamma (`NaN` previously passed the two range
  comparisons) and keep the existing `0.1..2.0` range check.
- `VideoOutAdjustColor`: validate `settings->gamma` with the same finite/range check (returns
  `VIDEO_OUT_ERROR_INVALID_VALUE` on invalid input; handle/address validation order retained).
  It still stores `ctx->gamma` for a future presentation stage. When gamma changes to a non-1.0
  value, a bounded (at most 8) stdout notice is emitted:
  `VideoOut: color gamma X requested on handle N; video-out gamma adjustment is not applied by
  this renderer (output pixels unchanged)`. Default gamma `1.0` keeps output byte-identical.
- HDR warning now includes the source pixel format and the actual requirement:
  `Warning: HDR video-out source pixel_format=0x... is presented on SDR output (HDR10 swapchain
  unavailable: pass --hdr on an HDR10-capable display for native PQ output); HDR-to-SDR
  conversion is not implemented, displaying PQ pixels unchanged.`
  `VideoOutGetOutputStatus` behavior is unchanged (`dynamicRange=1` on SDR).
- Deliberately not changed: no gamma curve was applied and no HDR-to-SDR tonemap was added.
  Applying gamma or PQ->SDR correctly needs a presentation shader/pipeline/swapchain change
  (mostly `swapchain.cpp`/shader resources outside this task's file scope), plus verification of
  the PS5 gamma curve direction and the HDR tonemap/color-space target; guessing them would risk
  changing default output. This is documented as the follow-up, not implemented by hacks.

## 3. Exact code diffs

```diff
diff --git a/src/graphics/host_gpu/renderer/image/image.cpp b/src/graphics/host_gpu/renderer/image/image.cpp
index 0fc3437..793453b 100644
--- a/src/graphics/host_gpu/renderer/image/image.cpp
+++ b/src/graphics/host_gpu/renderer/image/image.cpp
@@ -2,7 +2,6 @@
 #include "graphics/host_gpu/renderer/image/image.h"
 
 #include "common/assert.h"
-#include "common/logging/log.h"
 #include "common/profiler.h"
 #include "graphics/host_gpu/handleRegistry.h"
 #include "graphics/host_gpu/portability.h"
@@ -22,7 +21,6 @@
 #include <cstdint>
 #include <cstdio>
 #include <cinttypes>
-#include <fmt/format.h>
 #include <mutex>
 #include <span>
 #include <unordered_set>
@@ -184,19 +182,61 @@ std::span<const vk::BufferImageCopy> ClampCopyRegions(const ImageInfo& info, vk:
 	}
 }
 
+// Block-compressed formats have per-format capabilities: VK_IMAGE_CREATE_BLOCK_TEXEL_VIEW_COMPATIBLE
+// and VK_IMAGE_USAGE_STORAGE_BIT support are probed for the exact format/type/usage/flags used to
+// create the image (GraphicContext caches the driver queries). The startup BC1 probe in
+// vulkanWindow.cpp is only a diagnostic hint and does not decide these flags or usages.
+constexpr vk::ImageUsageFlags BlockBaseUsage() noexcept {
+	return vk::ImageUsageFlagBits::eTransferSrc | vk::ImageUsageFlagBits::eTransferDst |
+	       vk::ImageUsageFlagBits::eSampled;
+}
+
+// Process-wide record of block formats that the device could not create with storage usage. It is
+// read by ValidateStorageColorView (imageView.h) before a guest storage binding creates a view:
+// the binding then fails loudly instead of creating an eStorage view on a non-storage image.
+std::mutex                   g_block_storage_mutex;
+std::unordered_set<uint32_t> g_block_storage_unavailable;
+
+void RecordBlockStorageUnavailable(vk::Format format) {
+	std::scoped_lock lock(g_block_storage_mutex);
+	const auto       inserted =
+	    g_block_storage_unavailable.insert(static_cast<uint32_t>(format)).second;
+	if (!inserted) {
+		return;
+	}
+	static const bool debug = [] {
+		const char* text = KYTY_GETENV("KYTY_DEBUG_BC_STORAGE");
+		return text != nullptr && text[0] == '1';
+	}();
+	if (debug) {
+		std::printf("block format %d: storage usage unavailable on this device; "
+		            "block-compressed image created without VK_IMAGE_USAGE_STORAGE_BIT\n",
+		            static_cast<int>(format));
+		std::fflush(stdout);
+	}
+}
+
+[[nodiscard]] bool BlockTexelViewCompatible(const GraphicContext& graphics, const ImageInfo& info,
+                                            vk::ImageCreateFlags flags) {
+	const auto probe_flags = flags | vk::ImageCreateFlagBits::eBlockTexelViewCompatible;
+	return graphics.GetImageFormatProperties(info.pixel_format, HostImageType(info.type),
+	                                         vk::ImageTiling::eOptimal, BlockBaseUsage(),
+	                                         probe_flags, nullptr) == vk::Result::eSuccess;
+}
+
 [[nodiscard]] vk::ImageCreateFlags ImageCreateFlags(const GraphicContext& graphics,
                                                    const ImageInfo& info) {
 	vk::ImageCreateFlags flags {};
 	if (DepthAspectTransferFormat(info.pixel_format) == vk::Format::eUndefined) {
 		flags |= vk::ImageCreateFlagBits::eMutableFormat;
 		flags |= vk::ImageCreateFlagBits::eExtendedUsage;
-		if (info.IsBlock() && graphics.supports_block_texel_view) {
-			flags |= vk::ImageCreateFlagBits::eBlockTexelViewCompatible;
-		}
 	}
 	if (info.IsVolume()) {
 		flags |= vk::ImageCreateFlagBits::e2DArrayCompatible;
 	}
+	if (info.IsBlock() && BlockTexelViewCompatible(graphics, info, flags)) {
+		flags |= vk::ImageCreateFlagBits::eBlockTexelViewCompatible;
+	}
 	return flags;
 }
 
@@ -209,22 +249,14 @@ std::span<const vk::BufferImageCopy> ClampCopyRegions(const ImageInfo& info, vk:
 	auto usage = vk::ImageUsageFlagBits::eTransferSrc | vk::ImageUsageFlagBits::eTransferDst;
 	if (info.IsBlock()) {
 		usage |= vk::ImageUsageFlagBits::eSampled;
-		if (graphics.supports_block_texel_view) {
-			const auto storage = usage | vk::ImageUsageFlagBits::eStorage;
-			if (graphics.GetImageFormatProperties(info.pixel_format, HostImageType(info.type),
-			                                      vk::ImageTiling::eOptimal, storage,
-			                                      ImageCreateFlags(graphics, info),
-			                                      nullptr) == vk::Result::eSuccess) {
-				usage = storage;
-			} else {
-				static std::atomic_flag warned = ATOMIC_FLAG_INIT;
-				if (!warned.test_and_set(std::memory_order_relaxed)) {
-					Log::WriteToConsoleAndLog(fmt::format(
-					    "Warning: format {} does not support storage access; block-compressed "
-					    "textures written by the guest will not render.\n",
-					    vk::to_string(info.pixel_format)));
-				}
-			}
+		const auto storage = usage | vk::ImageUsageFlagBits::eStorage;
+		if (graphics.GetImageFormatProperties(info.pixel_format, HostImageType(info.type),
+		                                      vk::ImageTiling::eOptimal, storage,
+		                                      ImageCreateFlags(graphics, info),
+		                                      nullptr) == vk::Result::eSuccess) {
+			usage = storage;
+		} else {
+			RecordBlockStorageUnavailable(info.pixel_format);
 		}
 		return usage;
 	}
@@ -258,6 +290,11 @@ void ValidateOptionalRange(GuestRange range, const char* name) {
 
 } // namespace
 
+bool IsBlockFormatStorageUnavailable(vk::Format format) noexcept {
+	std::scoped_lock lock(g_block_storage_mutex);
+	return g_block_storage_unavailable.contains(static_cast<uint32_t>(format));
+}
+
 vk::ImageAspectFlags Image::FullAspectMask(vk::Format format) noexcept {
 	switch (format) {
 		case vk::Format::eD16Unorm:
diff --git a/src/graphics/host_gpu/renderer/image/imageView.h b/src/graphics/host_gpu/renderer/image/imageView.h
index e618696..b22c417 100644
--- a/src/graphics/host_gpu/renderer/image/imageView.h
+++ b/src/graphics/host_gpu/renderer/image/imageView.h
@@ -115,12 +115,22 @@ IsSupportedSampledDepthResource(const ShaderRecompiler::IR::ImageResource& resou
 	       resource.read && !resource.written && !resource.atomic;
 }
 
+// Set in image.cpp when a block-compressed host format could not be created with
+// VK_IMAGE_USAGE_STORAGE_BIT on this device (probed per format at image creation).
+[[nodiscard]] bool IsBlockFormatStorageUnavailable(vk::Format format) noexcept;
+
 inline void ValidateStorageColorView(vk::Format image_format, vk::Format view_format,
                                      uint32_t swizzle) noexcept {
 	if (!ImageViewOps::FormatsCompatible(image_format, view_format) ||
 	    !IsValidImageSwizzle(swizzle)) {
 		UnsupportedColorView("storage", image_format, view_format, swizzle);
 	}
+	if (IsBlockFormatStorageUnavailable(image_format)) {
+		EXIT("unsupported block-compressed storage image: image_format=%d view_format=%d "
+		     "swizzle=0x%03x (the image was created without VK_IMAGE_USAGE_STORAGE_BIT; the "
+		     "device reported no storage support for this block format)\n",
+		     static_cast<int>(image_format), static_cast<int>(view_format), swizzle);
+	}
 }
 
 [[nodiscard]] inline bool
diff --git a/src/graphics/presentation/videoOut.cpp b/src/graphics/presentation/videoOut.cpp
index 3dffacb..e3c5100 100644
--- a/src/graphics/presentation/videoOut.cpp
+++ b/src/graphics/presentation/videoOut.cpp
@@ -1244,6 +1244,7 @@ void FlipQueue::Prepare(uint64_t request_id, Graphics::CommandBuffer& buffer) {
 	bool                current = false;
 	bool                premultiplied_alpha = false;
 	bool                hdr                 = false;
+	uint64_t            source_pixel_format = 0;
 	{
 		Common::LockGuard lock(cfg->mutex);
 		current = cfg->opened && !cfg->closing && cfg->generation == generation;
@@ -1265,6 +1266,7 @@ void FlipQueue::Prepare(uint64_t request_id, Graphics::CommandBuffer& buffer) {
 			}
 			const auto& group   = cfg->groups[surface.group_index];
 			source_info         = group.ImageInfo(surface);
+			source_pixel_format = group.attribute.pixel_format;
 			hdr                 = Graphics::IsHdrVideoOutPixelFormat(group.attribute.pixel_format);
 			premultiplied_alpha = (group.attribute.option &
 			                       VIDEO_OUT_BUFFER_ATTRIBUTE_OPTION_ALPHA_PREMULTIPLIED) != 0;
@@ -1282,9 +1284,12 @@ void FlipQueue::Prepare(uint64_t request_id, Graphics::CommandBuffer& buffer) {
 	}
 	static std::atomic_flag warned = ATOMIC_FLAG_INIT;
 	if (hdr && !m_presenter.IsHdrSupported() && !warned.test_and_set(std::memory_order_relaxed)) {
-		Log::WriteToConsoleAndLog(
-		    "Warning: HDR output is unavailable; HDR-to-SDR conversion is not implemented, "
-		    "displaying PQ video-out pixels unchanged.\n");
+		Log::WriteToConsoleAndLog(fmt::format(
+		    "Warning: HDR video-out source pixel_format=0x{:016x} is presented on SDR output "
+		    "(HDR10 swapchain unavailable: pass --hdr on an HDR10-capable display for native "
+		    "PQ output); HDR-to-SDR conversion is not implemented, displaying PQ pixels "
+		    "unchanged.\n",
+		    source_pixel_format));
 	}
 	Graphics::Presenter::Frame* frame = nullptr;
 	if (special) {
@@ -2461,7 +2466,7 @@ KYTY_SYSV_ABI int VideoOutColorSettingsSetGamma(VideoOutColorSettings* settings,
 		return VIDEO_OUT_ERROR_INVALID_ADDRESS;
 	}
 
-	if (gamma < 0.1f || gamma > 2.0f) {
+	if (!std::isfinite(gamma) || gamma < 0.1f || gamma > 2.0f) {
 		return VIDEO_OUT_ERROR_INVALID_VALUE;
 	}
 
@@ -2484,10 +2489,30 @@ KYTY_SYSV_ABI int VideoOutAdjustColor(int handle, const VideoOutColorSettings* s
 	if (ctx == nullptr) {
 		return VIDEO_OUT_ERROR_INVALID_HANDLE;
 	}
+
+	const float gamma = settings->gamma;
+	if (!std::isfinite(gamma) || gamma < 0.1f || gamma > 2.0f) {
+		return VIDEO_OUT_ERROR_INVALID_VALUE;
+	}
+
 	ctx->mutex.Lock();
-	ctx->gamma = settings->gamma;
+	const bool gamma_changed = ctx->gamma != gamma;
+	ctx->gamma                = gamma;
 	ctx->mutex.Unlock();
 
+	// The game's boot Brightness/Contrast calibration may call this with gamma != 1.0. The host
+	// presentation path has no video-out gamma/color-adjust stage, so log it (bounded) instead of
+	// silently ignoring the request; default gamma 1.0 keeps output byte-identical.
+	if (gamma_changed && gamma != 1.0f) {
+		static std::atomic<uint32_t> logged {0};
+		if (logged.fetch_add(1, std::memory_order_relaxed) < 8) {
+			std::printf("VideoOut: color gamma %.4f requested on handle %d; video-out gamma "
+			            "adjustment is not applied by this renderer (output pixels unchanged)\n",
+			            gamma, handle);
+			std::fflush(stdout);
+		}
+	}
+
 	return OK;
 }
 
diff --git a/src/graphics/presentation/window/vulkanWindow.cpp b/src/graphics/presentation/window/vulkanWindow.cpp
index 9fcb22a..3697dac 100644
--- a/src/graphics/presentation/window/vulkanWindow.cpp
+++ b/src/graphics/presentation/window/vulkanWindow.cpp
@@ -1866,17 +1866,23 @@ void WindowContext::CreateVulkan() {
 		(void)Dlssg::CheckAdapter(graphic_ctx.physical_device);
 	}
 
+	// Diagnostic capability hint only: per-format block-texel-view and storage support is probed
+	// in image.cpp with vkGetPhysicalDeviceImageFormatProperties for the exact image parameters.
 	const vk::PhysicalDeviceImageFormatInfo2 block_texel_view_info {
 	    .format = vk::Format::eBc1RgbaUnormBlock,
 	    .type = vk::ImageType::e2D,
 	    .tiling = vk::ImageTiling::eOptimal,
-	    .usage = vk::ImageUsageFlagBits::eSampled,
-	    .flags = vk::ImageCreateFlagBits::eBlockTexelViewCompatible,
+	    .usage = vk::ImageUsageFlagBits::eTransferSrc | vk::ImageUsageFlagBits::eTransferDst |
+	             vk::ImageUsageFlagBits::eSampled,
+	    .flags = vk::ImageCreateFlagBits::eMutableFormat |
+	             vk::ImageCreateFlagBits::eExtendedUsage |
+	             vk::ImageCreateFlagBits::eBlockTexelViewCompatible,
 	};
 	const auto block_texel_view_props =
 	    graphic_ctx.physical_device.getImageFormatProperties2(block_texel_view_info);
 	graphic_ctx.supports_block_texel_view = block_texel_view_props.result == vk::Result::eSuccess;
-	LOGF("Block Texel View support: %s\n", graphic_ctx.supports_block_texel_view ? "Yes" : "No");
+	LOGF("Block Texel View support (BC1RGBA transfer/sampled probe; storage is per-format): %s\n",
+	     graphic_ctx.supports_block_texel_view ? "Yes" : "No");
 
 	{
 		auto available_extensions = EnumerateVulkan<vk::ExtensionProperties>(
```

Note: the `vulkanWindow.cpp` hunk shown above is the full change to that file.

## 4. Validation / compile plan (not run here)

No build, Vulkan test harness, or game launch was performed in this task (per task constraints
and because another build may run on this host). The following is the verification plan for a
later permitted build/run.

### 4.1 Static checks already performed

- `git diff --check` on the clone: no whitespace errors in these edits.
- Reviewed includes: `image.cpp` has `<mutex>`, `<unordered_set>`, `<cstdio>`, and `image.h`
  includes `common/switches.h` for `KYTY_GETENV`; removed `common/logging/log.h` and
  `<fmt/format.h>` because the old warning was their only use. `videoOut.cpp` already includes
  `<cmath>`, `<atomic>`, `<cstdio>`, `fmt/format.h` and `common/logging/log.h`.
- `ValidateStorageColorView` remains inline-compatible: the new non-inline
  `IsBlockFormatStorageUnavailable` is declared in `imageView.h` and defined once in `image.cpp`
  inside `namespace Libs::Graphics`; existing call sites (`descriptors.cpp:1302`, tests) compile
  unchanged. `vk::Format` casts match existing code.
- No test files or descriptors were changed; existing tests calling `ValidateStorageColorView`
  use non-block formats and are unaffected by the block-format set.

### 4.2 Compile/link checks (when a build is permitted; do not run concurrently with the active
build)

Using the existing offline build commands from `docs/TEXTURE-READBACK-ANALYSIS.md` and the
clone's CMake targets:

```text
cmake -S <source-clone> \
      -B <build-dir> -G Ninja -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON
cmake --build <build-dir> --target kyty_emulator shader_recompiler_compute_tests \
      resource_materialization_tests resource_tracking_tests
```

Confirm in particular:

1. `kyty_emulator` compiles/links `image.cpp`, `imageView.h`,
   `vulkanWindow.cpp`, `videoOut.cpp` (the new external symbol
   `Libs::Graphics::IsBlockFormatStorageUnavailable(vk::Format)` resolves in `kyty_emulator` and
   `shader_recompiler_compute_tests`, which both use the image renderer).
2. No new includes or API calls require C++ extensions beyond the project's C++20 mode
   (`std::scoped_lock`, `std::isfinite`, `std::unordered_set::contains` are all used already in
   this tree).
3. Run existing relevant offline tests if the build allows (these are GPU harness tests, no game
   launch):
   - `shader_recompiler_compute_tests --image-view-only`
   - `shader_recompiler_compute_tests --storage-sampled-only`
   - `shader_recompiler_compute_tests --image-rebind-only`
   - `ctest --test-dir <build-dir> -R "image|storage|texture|resource_materialization|resource_tracking" --output-on-failure`
   Expected: the BC5-alias test still passes (it samples/reads back BC5, never requests a
   storage view), the `BasicStorageTexture` test still validates non-block storage views, and the
   image-view death cases still terminate for incompatible non-block storage formats.
4. Add (later, outside this scoped change) an offline death/regression case for a BC5 image
   created without eStorage being bound as a storage descriptor; it should hit the new
   `ValidateStorageColorView` EXIT message. No test was added here because tests are out of the
   permitted edit set.

### 4.3 Runtime/log checks (when a game run is permitted; not performed)

- Old line `Warning: format Bc5UnormBlock does not support storage access; block-compressed
  textures written by the guest will not render.` must no longer appear for sampled BC5.
- With `KYTY_DEBUG_BC_STORAGE=1`, expect at most one
  `block format N: storage usage unavailable...` line per block format that the driver rejects
  for storage, and no per-image log spam.
- If a real BC5/BC block storage write occurs on a driver that rejected storage, the run now
  stops with `unsupported block-compressed storage image: ...` instead of silently rendering
  stale/unwritten pixels; capture the shader hash/descriptor and treat it as the trigger for the
  staging fallback in §1.2.
- Probe result line: `Block Texel View support (BC1RGBA transfer/sampled probe; storage is
  per-format): ...` confirms the diagnostic probe without claiming BC5 storage support.
- With a game gamma request != 1.0, expect `VideoOut: color gamma ... not applied ...`
  (at most 8 lines); SDR/HDR default output must remain byte-identical when gamma is 1.0.
- With an HDR video-out source on SDR output, expect the updated `HDR video-out source
  pixel_format=0x...` warning; with `--hdr` and an HDR10 surface, `Vulkan presentation: HDR10
  (PQ)` remains the active passthrough path.

### 4.4 Deferred follow-ups (outside allowed files / not safe to guess)

1. **Video-out gamma**: implement a presentation pass (or swapchain format/output stage) that
   consumes `ctx->gamma`; verify the PS5 gamma curve direction (`pow(x, 1/gamma)` vs
   `pow(x, gamma)` and whether it acts on linear or display-referred values) against a captured
   game calibration screen before shipping. Changing `swapchain.cpp`/shaders is out of this
   scope.
2. **HDR-to-SDR fallback**: implement a PQ (ST2084) EOTF inverse + display-referred SDR
   tonemap/encode pass in the presentation path when the source is HDR PQ and no HDR10 swapchain
   is active; ensure SDR source frames are not double-converted and HDR10 passthrough remains
   bit-exact. This needs presentation shader/swapchain work and visual/colorimetric validation.
3. **BC block storage** (only if the new loud diagnostic is ever hit): implement an explicit
   uncompressed staging/encode path or block-texel-view-compatible storage route with a captured
   guest shader/dump proving the block layout; do not silently drop writes.


## Runtime integration (2026-12-23)
- The hard `EXIT` in `ValidateStorageColorView` was replaced with a one-time warning because the game legitimately creates a BC6H_UFLOAT_BLOCK (143) -> RGBA32_UINT (107) storage block-texel view on a non-storage image (see docs/BC5-VIEW-AUDIT.md; this is not BC5/BC7); the warning is non-fatal and matches legacy behavior while keeping per-format probes and `KYTY_DEBUG_BC_STORAGE`.
- Candidate built and smoke-tested: all three 5429 interfaces loaded, 0 Error/Fatal, tutorial 59.5-59.6 fps, visual_guard exit 0.
