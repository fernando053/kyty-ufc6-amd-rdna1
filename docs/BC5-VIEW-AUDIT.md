# BC6H storage-view audit (remaining `format=143 view=107` warning)

Date: 2026-12-23. Scope: read-only audit of source, logs and the runtime format table; only this
document was written. No game launch, source edit, commit or push.

## Verdict

- **Formats:** `143` is `VK_FORMAT_BC6H_UFLOAT_BLOCK` (`vk::Format::eBc6HUfloatBlock`, guest
  `Prospero::BufferFormat::kBc6UFloat=179`); `107` is `VK_FORMAT_R32G32B32A32_UINT`
  (`vk::Format::eR32G32B32A32Uint`). This is **BC6H + raw RGBA32_UINT**, not BC5 or BC7
  (`BC5_UNORM=141`, `BC7_UNORM=145`). Swizzle `0xfac` decodes to `(R,G,B,A)` (identity).
- **It is a real storage binding, not the old sampled-only BC5 warning.** A 64x64
  `R32G32B32A32_UINT` storage view (16-byte texels/BC blocks) is aliased onto a cached 256x256
  BC6H image at guest address `0x1199800000`. `binding=1` is `BindingType::Storage`, and
  `resource.written` is true. The first hard-EXIT candidate hit this path and stopped; later
  candidates only warn and continue.
- **The emulator does not itself drop the writes; the Vulkan usage is invalid.** The cached BC6H
  image was created without `VK_IMAGE_USAGE_STORAGE_BIT` (the per-format storage probe failed),
  yet `Image::FindView` creates an `eStorage` view (`VkImageViewUsageCreateInfo.usage=eStorage`).
  With validation layers this violates `VUID-VkImageViewCreateInfo-pNext-02662` at
  `vkCreateImageView`. AMDVLK 26.12.1 accepted the view without a logged error and the smoke run
  passed, but writes through an invalid view are undefined: they may work on this driver or be
  dropped, and the logs do not prove which.
- **Not benign/unused, and not the old hair/attr BC5 images.** The storage request repeats
  (`#1..#512` at `0x1199800000`), and the same pattern also occurs for 128x128 BC3 images with
  32x32 RGBA32_UINT storage views. The BC5 512x512 images in `run/tex1.log`/`run/attr1.log` are
  separate sampled/CPU-refreshed images. Exact asset identity for the BC6H/BC3
  addresses is not logged; BC3 could be an ordinary diffuse/alpha texture.
- **Recommended action:** do not ignore the warning. First test a legal capability-aware
  create/probe with `VkImageFormatListCreateInfo`; if AMDVLK still rejects block storage, use a
  separate uncompressed storage image as the write target and synchronize its raw blocks back to
  the BC6H/BC3 image (reuse the existing equal-layout alias publication machinery, or explicit
  staging if that proves risky).

## 1. Exact formats and where they are defined

| Value | Vulkan name | Source |
|---:|---|---|
| 143 | `VK_FORMAT_BC6H_UFLOAT_BLOCK` | `3rdparty/Vulkan-Headers/include/vulkan/vulkan_core.h:2002`, `vulkan_enums.hpp:2138` |
| 107 | `VK_FORMAT_R32G32B32A32_UINT` | `3rdparty/Vulkan-Headers/include/vulkan/vulkan_core.h:1966` |
| 137 | `VK_FORMAT_BC3_UNORM_BLOCK` (the second alias) | `vulkan_core.h:1996` |

Relevant mappings/type classes (source clone):

- `src/graphics/host_gpu/vulkanCommon.cpp:137-150` maps guest BC formats to Vulkan formats;
  BC6H UFLOAT at lines 147-148.
- `src/graphics/guest_gpu/gpu_defs.h:437-438` defines `kBc6UFloat=179`, `kBc6SFloat=180`.
- `src/graphics/host_gpu/renderer/image/imageView.cpp:257-272` classifies BC formats as
  `Bc6h | Bit128`, `Bc3 | Bit128`, etc.; `:242-247` gives 128-bit uncompressed formats
  `Bit128`; `:299-306` `FormatsCompatible(base,view)` tests whether the view class bits are a
  subset of the base class bits. Therefore BC6H (bits `Bc6h|Bit128`) accepts RGBA32_UINT
  (`Bit128`) as a block-texel view.
- Swizzle `0xfac` via `shader.h:61-67` `DstSel` fields = `0:4(R), 1:5(G), 2:6(B), 3:7(A)` —
  identity, not a format mismatch.

## 2. Code path that produces the warning

1. `DescribeTexture` (`src/graphics/host_gpu/renderer/pipeline/descriptors.cpp:796-1026`):
   `storage = resource.written` (`:798`, `:1149` in `ResolveTextureInto`). The storage
   descriptor has `pixel_format=107`, `view_format=107`, width/height 64x64, and
   `desc.type = BindingType::Storage` (`:1025`). The cached image is 256x256 BC6H (`pixel_format
   143`), from a prior sampled use of the same guest range.
2. `TextureCache::FindImage` (`textureCache.cpp:3388-3461`) calls `ResolveOverlap` for the
   candidate BC6H image. `requested.BlockExtent()` and `cached.info.BlockExtent()` are both
   64x64 (256x256 BC blocks), so the branch is entered. Because the formats differ, the shrink
   test is false and `textureCache.cpp:1764-1766` emits
   `TextureCache: extent differs ... binding=1 fmt=107/143 ... -> keep`. Then
   `textureCache.cpp:1771-1783` returns the cached BC6H image because
   `FormatsCompatible(143,107)` is true.
3. `RenderExecutor::ResolveTextureInto` (`descriptors.cpp:1301-1303`) calls
   `ValidateStorageColorView(143,107,0xfac)` (`imageView.h:125-140`). The format is in
   `g_block_storage_unavailable` because `ImageUsageFlags` (`image.cpp:248-261`) probed
   BC6H with `TransferSrc|TransferDst|Sampled|Storage`, failed, and called
   `RecordBlockStorageUnavailable` (`image.cpp:200-217`). The one-time `static atomic<bool>`
   prints the warning and returns normally.
4. The binding keeps the cached BC6H image id. `RebindImages` (`descriptors.cpp:3887-3930`) or
   the bindless path (`descriptors.cpp:2302`) calls `TextureCache::FindTexture`
   (`textureCache.cpp:4350-4389`), which marks the image GPU-modified/committed and calls
   `Image::FindView(desc.view_info)`.
5. `Image::FindView` (`imageView.cpp:310-406`) builds a view with `format=107` and
   `VkImageViewUsageCreateInfo.usage=eStorage` (`:325`, `:363-365`), then calls
   `vkCreateImageView` (`:384-385`). `TextureViewInfo` (`descriptors.cpp:668-735`) set
   `view.usage = eStorage` at `:688`.
6. The BC6H image itself was created in `Image::Image` (`image.cpp:1290-1338`) with
   `create.usage = ImageUsageFlags(...)` (`:1312`), which omitted `eStorage` after the failed
   probe. `ImageCreateFlags` (`image.cpp:219-241`) may still include
   `eBlockTexelViewCompatible` when the base-usage probe succeeds; this is why the driver can
   accept a size-compatible uncompressed view.

Related shape tests: `ValidateStorageImageResource` (`imageView.h:142-172`) and
`ValidateStorageTexture` (`descriptors.cpp:472-518`) accept this resource (raw format 107 is
Uint, the descriptor/shader encoding is valid). The only block-storage guard is the warning in
`ValidateStorageColorView`; it does not redirect the binding. Note also that the warning flag is
process-wide, so after the first BC6H warning, the later BC3 alias hits are silent.

## 3. Log evidence

Candidate runs (paths relative to the temp artifact directory; names identify the run):

- `%TEMP%/ufc6_smoke_fixcand/jogar.log:889-895` — hard-EXIT build: same `extent differs`
  line, then `unsupported block-compressed storage image: image_format=143 view_format=107
  swizzle=0xfac (the image was created without VK_IMAGE_USAGE_STORAGE_BIT; ...)`. This proves
  the game really reaches the storage path (not merely descriptor introspection).
- `%TEMP%/ufc6_smoke_fixcand2/jogar.log:912-919, 930, 1043, 1059, 1068` — warning at line 913,
  with 64x64→256x256 alias lookups #1 through #512 at `0x1199800000`; no `failed to create
  image view`, `unsupported storage texture`, or Vulkan validation/Error line. The run completed
  with `GAME SMOKE PASS` and 0 Error/Fatal lines (see `smoke_fixcand2_console.txt`).
- `%TEMP%/ufc6_smoke_dof_final/jogar.log:933-940, 960, 1069, 1074, 1086` — same warning at
  line 934, same repeated lookup pattern; smoke passed with 0 Error/Fatal.
- Later BC3 aliases in the same warning logs, with no warning because of the one-shot flag:
  - fixcand2 `:2672-2673, 2679-2680`: `addr=0x12a0240000` / `0x12acc60000`,
    `req=32x32 cached=128x128 binding=1 fmt=107/137 tile=9/9 -> keep`.
  - dof_final `:2711-2712, 2717-2718`: `addr=0x12a1830000` / `0x12a6b60000`, same
    `107/137` 32x32→128x128 storage alias.
- `run/tex1.log:1369,1470` (older lab run) reports the same guest address
  `0x1199800000` refreshed as both `64x64` and `256x256` (`from gpu` percentages 27% and 31%),
  confirming that the two extents are used at the same address across runs, not a one-off log.
- Old warning is unrelated: `run/tex1.log:671-672,690` and `run/attr1.log:670-671` show
  `Warning: format Bc5UnormBlock does not support storage access...` immediately followed by
  512x512 BC5 (`fmt=141`) diagnostics, 10 levels, and a CPU refresh at `0x11a021d000`. Those
  BC5 images are sampled/transfer only; no storage binding appears for them. That was the
  creation-time false positive described in `docs/TEXTURE-READBACK-ANALYSIS.md:18-60`.

The warning logs do not contain a shader hash or slot, so the exact guest compute shader/
dispatch cannot be named from existing logs. The `binding=1` enum (`textureCache.h:47`:
`Texture, Storage, RenderTarget, DepthTarget, VideoOut`), `resource.written=true`, and the
successive storage lookups make it a real write-capable descriptor, not an unused sampled slot.

## 4. What happens when the image lacks `eStorage`

Runtime format capabilities on the RX 5700 XT / AMD 26.12.1, as reported by
`vulkaninfo --show-formats`:

- The BC1..BC7 optimal-tiling group has sampled, blit-src, linear-filter, transfer-src/dst and
  `STORAGE_READ_WITHOUT_FORMAT`, but **no `STORAGE_IMAGE_BIT`**.
- The `R32G32B32A32_UINT` group has `STORAGE_IMAGE_BIT` (and read/write-without-format).
- Accordingly, the BC6H + storage probe used by `ImageUsageFlags` fails and the BC6H image is
  created without storage usage.

Vulkan validity consequences for the created view:

- **Violated:** `VUID-VkImageViewCreateInfo-pNext-02662` (local `validusage.json:29065-29066`):
  when `VkImageViewUsageCreateInfo` is chained, its `usage` must not contain bits absent from
  the image's `VkImageCreateInfo::usage`. The view requests `eStorage`; the image has no
  `eStorage`.
- **Would pass for the view format:** `VUID-VkImageViewCreateInfo-usage-02275`
  (`validusage.json:28800-28801`) requires the resultant view format features to include
  `STORAGE_IMAGE_BIT`; format 107 has it. This is why the failure is specifically the image's
  missing usage bit, not the raw view format.
- Block-texel compatibility also requires the image's `eBlockTexelViewCompatible` flag and
  size-compatible uncompressed view format (`VUID-VkImageViewCreateInfo-image-01583`,
  `validusage.json:28905-28906`), and, for uncompressed block views, `levelCount=1`
  (`...-image-07072`, `:28910-28911`) and generally `layerCount=1` unless maintenance6's
  multi-layer property is enabled (`...-image-09487`, `:28915-28916`). The warning logs do not
  show a failure of those checks on this driver; dynamic-mip storage views with more than one
  level would add a separate issue.

**AMDVLK behavior observed:** the warning candidates continued for thousands of frames with no
`failed to create image view` (which `Image::FindView` would have made fatal) and no validation
layer active. So AMDVLK accepted the invalid usage and descriptor. That is not proof that the
shader stores actually land in the sampled BC6H surface; it only rules out an immediate view-
creation failure. The emulator has no code branch that discards this storage binding, so any
loss is in the driver/undefined-usage layer, not an intentional emulator drop.

## 5. Impact: hair/skin/attr or benign?

- The warning's `0x1199800000` BC6H 256x256 resource is not either of the old BC5 512x512
  addresses (`0x11a021d000`, `0x11a03a9000`). Its exact asset is not identified
  in the logs; 256x256 BC6H is an HDR/float compressed texture and could be lighting, probe or
  a runtime-compressed effect resource, not a direct hair/skin base map.
- The BC3 128x128 → 32x32 RGBA32_UINT storage aliases are more general and could include
  diffuse/alpha textures (which can be hair/skin-related), but the logs carry no asset names.
  They are additional affected resources, not proven benign.
- Conclusion: **not a benign unused binding**. It is real, repeated storage traffic; the exact
  visual symptom is unproven because no dump/readback isolates this address.

## 6. Concrete minimal fix

### 6.1 First try the legal capability path (smallest change)

`VkPhysicalDeviceImageFormatProperties` currently has no view-format hint. Before falling back:

1. Probe with `vkGetPhysicalDeviceImageFormatProperties2` using
   `VkPhysicalDeviceImageFormatInfo2` for the BC format plus
   `VkImageFormatListCreateInfo` containing the actual uncompressed size-compatible view format
   (at least `R32G32B32A32_UINT`, possibly the other 128-bit classes) and the
   `eBlockTexelViewCompatible` flag.
2. If (and only if) that probe succeeds, add `eStorage` and the same
   `VkImageFormatListCreateInfo` to the real `VkImageCreateInfo`; keep the existing exact
   per-format probe as the gate.
3. If AMDVLK still returns `eErrorFormatNotSupported` for compressed-image storage, do **not**
   force `eStorage`; use 6.2. Forcing a usage the driver's image-format query rejects turns a
   known invalid view into an unverified image creation and can fail on other drivers.

### 6.2 Fallback (recommended concrete fix)

Treat the block-view storage request as a separate raw storage image, not as a compatible view
of the BC image:

- In `TextureCache::ResolveOverlap` (`textureCache.cpp:1771-1783`), do not return a cached
  block image when `binding == BindingType::Storage`, the cached image is block-compressed
  without `eStorage`, and the request is an uncompressed size-compatible block view. Return no
  match so `FindImage` inserts the requested raw image (`textureCache.cpp:3569-3571`). That raw
  image has its own correct storage usage (e.g. 64x64 RGBA32_UINT for 256x256 BC6H; 32x32 for
  128x128 BC3).
- Reuse the existing equal-layout alias machinery for this narrow pair. `EqualLayout`
  (`textureCache.cpp:5092-5097`) already compares tile mode, bytes-per-block, samples, type and
  mip pitch; the keep path proves the 256x256 BC6H/64x64 raw `BlockExtent` match (both 64x64),
  and 16-byte blocks match. `RefreshImage` already calls `SyncAliases` (`:3123-3131`);
  `PublishImage` (`:5150-5205`) can download the raw storage image into guest memory and mark
  the overlapping BC image buffer-modified, so its next sampled use uploads the new blocks.
- Important: global `AliasSyncEnabled()` is currently off by default (`:5066-5073`). Enable
  publication/sync only for equal-layout block↔raw pairs (or gate it behind a new A/B switch
  default-on after tests), not globally, to avoid the historical alias-sync haze.
- If alias sync is too risky or costly for hot paths, implement the same semantics explicitly
  with a raw-block staging buffer around the dispatch: copy BC blocks into a raw storage image
  before a read/partial write, bind the raw storage image, then copy raw blocks back into the
  BC image and mark it GPU-modified. Reuse the existing tiler/buffer copy path; this is more
  code but avoids cache-alias interactions.
- Finally, restore a hard failure (or fallback redirection) in `ValidateStorageColorView`
  (`imageView.h:125-140`) for any remaining block-storage request that cannot be proxied. Do
  not keep the silent one-shot warning for a binding that still creates an invalid `eStorage`
  view. If warnings remain during rollout, key them by format+address/shader so the later BC3
  hits are not hidden, and log the fallback rather than claiming the write may render.

Why not “safe ignore”: the binding is reached by real code, repeated every frame, and the
hard-EXIT build proves it is not dead. A passing smoke run under a driver that ignores usage
validation does not establish that the writes were applied or remain correct across drivers.

## 7. Validation plan (no game launch until offline checks pass)

1. **Capability table/probe:** record `vulkaninfo --show-formats` (already confirms BC lacks
   `STORAGE_IMAGE_BIT`, RGBA32_UINT has it) and run an offline probe for the format-list variant
   in 6.1. Keep the result in the audit/logs.
2. **Offline GPU tests** (existing Vulkan test harness pattern in `tests/`, not the game):
   - Create BC6H 256x256 and BC3 128x128 images whose storage probe fails; bind 64x64/32x32
     RGBA32_UINT storage views, dispatch a known pattern, sample the BC image and read it back
     with a raw `vkCmdCopyImageToBuffer`; verify the 16-byte block payloads.
   - Cover write-only, read-modify-write, mip level 0 and a non-zero selected level, and array
     layers if reachable; verify `levelCount=1` for uncompressed block views.
   - Run with Khronos validation layers enabled: the current implementation should report
     `VUID-VkImageViewCreateInfo-pNext-02662` at view creation; the fixed path must produce
     zero VUID errors and no `failed to create image view`.
3. **Runtime A/B** after the offline test passes, using the existing debug switches:
   `KYTY_DEBUG_BC_STORAGE=1`, `KYTY_DEBUG_BC_ALIAS=1`, `KYTY_DEBUG_ALIAS_LOG=<n>`,
   `KYTY_DEBUG_REFRESH_STATS=1`, `KYTY_DEBUG_IMAGE_CHURN=1`, plus the new block-proxy gate.
   Confirm:
   - No `block-compressed storage image ...` warning and no view-creation failure.
   - `0x1199800000` (and the BC3 alias addresses) appear as separate raw 64x64/32x32 images with
     alias publication events; use `KYTY_DEBUG_DUMP_IMAGES`/texture diagnostics to inspect the
     BC image after the guest write.
   - Old BC5 sampled/CPU-refreshed images (`0x11a021d000`, `0x11a03a9000`) remain unchanged and
     warning-free.
   - Compare smoke pass, screenshots/visual guard, fps/frame time and image-memory churn against
     the current candidate; roll back the block-proxy gate if the cost or alias effects regress.

## 8. Documentation correction

`docs/BC5-HDR-COLOR-FIX.md:478-480` says the game “legitimately creates a BC7/BC5 storage view on
a non-storage image (format=143 view=107)” and that the warning matches benign legacy behavior.
That is inaccurate: `143` is BC6H_UFLOAT and `107` is RGBA32_UINT; the guest request is a
block-texel-view storage request, but the host image genuinely lacks storage usage. The hard
`EXIT` was downgraded to a one-shot warning without implementing the `TEXTURE-READBACK-ANALYSIS.md`
§1.2/§1.3 redirect that the warning implies. The warning being non-fatal does not make the
binding valid, and the smoke pass only shows AMDVLK tolerated it.


## Applied fix (2026-12-23)
- `docs/BC6H-STORAGE-FIX.md`: BC6H storage views now redirect to a separate raw RGBA32_UINT mirror with pair-only sync; smoke shows `raw-storage-alias`, no warning, 0 errors, ~58 fps tutorial.
