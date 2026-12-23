# BC6H block-image storage view fix (format 143 / view 107)

Date: 2026-12-23. Scope: source-clone implementation work + this document only. No build, game
launch, commit or push was done; the source clone has the edits listed below uncommitted for the
main agent to build and smoke-test.

**Status update (2026-12-23):** implemented and shipped in the current root `kyty_emulator.exe`
(35,234,816 B, SHA-256
`217e5461d00e7041244208fb040cc4e2581fbb0dfa868ea006761176f19b835c`); `KYTY_BC_STORAGE_ALIAS`
defaults on and the 260 s smoke result is recorded in "Build/runtime verification" below.

## 1. Feasibility result

**The single-image path does not exist on the target driver (AMDVLK 26.12.1 / RX 5700 XT).** The
BC6H image cannot legally be created with `VK_IMAGE_USAGE_STORAGE_BIT` on this device:

- The current per-format probe in `image.cpp` (`ImageUsageFlags` + `ImageCreateFlags`) already
  passes `eMutableFormat | eExtendedUsage | eBlockTexelViewCompatible` to
  `vkGetPhysicalDeviceImageFormatProperties`, which is the capability-aware create path. It fails
  for BC6H (`RecordBlockStorageUnavailable(143)`), while it **succeeds for BC3** (format 137): BC3
  has alpha, so AMDVLK's `Formats::GetExtendedFeatureFlags` includes the 128-bit alpha class
  (`R32G32B32A32_UINT/SINT/SFLOAT`, which have `STORAGE_IMAGE_BIT`).
- AMDVLK computes extended-usage features in `xgl/icd/api/vk_formats.cpp` with a size-compatibility
  alpha rule: for a block format it skips uncompressed formats whose alpha presence differs.
  BC6H is a three-component (no-alpha) format, so `R32G32B32A32_UINT` is skipped; the remaining
  128-bit non-alpha candidates (`R64G64_*`) have empty optimal-tiling features on this GPU
  (`vulkaninfo --show-formats`: linear/optimal `None`, buffer vertex only). `vkGetPhysicalDeviceImageFormatProperties2`
  therefore returns `VK_ERROR_FORMAT_NOT_SUPPORTED` for BC6H + storage, even with
  `VkImageFormatListCreateInfo` in `VkPhysicalDeviceImageFormatInfo2::pNext` (AMDVLK ignores the
  format list in its extended-feature computation).
- Consequently forcing `VK_IMAGE_USAGE_STORAGE_BIT` on BC6H would fail the spec's image-creation
  limits (`imageCreateMaxMipLevels/...` poison when the query fails, VUID 02251) and AMDVLK drops
  the storage bit from PAL usage in `Image::ConvertImageCreateInfo` anyway, because its
  `EXTENDED_USAGE` PAL-usage intersection uses the base format's own format features. There is no
  valid one-image `BC6H + eStorage + uncompressed view` configuration on this driver.
- The BC3 128x128 -> 32x32 RGBA32_UINT alias in the same logs is not affected the same way: the
  BC3 probe succeeds, so its image is created with storage usage + extended usage + block-texel
  view flags. That path is left unchanged.

## 2. Log evidence correction (important for implementation)

The actual `extent differs` lines in `%TEMP%/ufc6_smoke_fixcand2/jogar.log:912-1068` are:

```
req=64x64 cached=256x256 binding=1 fmt=107/143 tile=5/5
size=0x9a000/0xb58000 -> keep     (also 0xb0000, 0xc6000, 0xf2000, 0x160000, 0x226000, 0x3b2000, 0x2c000)
```

- `tile=5` is `kStandard4KB`, not tile 9.
- `0x16000` is one 256x256 BC6H **or** 64x64 RGBA32_UINT layer's 9-level mip chain (same 16-byte
  block grid: 64x64 blocks/elements at level 0, 4KB tiling padding included). The cached BC6H image
  is `0xb58000 = 0x16000 * 132`: a 132-layer array, not a single 2D image. The storage T#s cover
  `0x16000 * k` for `k = 2..43` (the first request has 7 layers): they are layer subranges of the
  same array (T# `Depth`/`BaseArray` fields), with `data.address` always `0x1199800000`.
- Therefore a simple "insert a raw image with the request's own extent/layers" fallback would
  create a different raw image per layer count and split the surface. The implementation below
  instead creates **one** raw mirror image sized like the cached block image (same guest range,
  levels and layers) and lets every storage subrange resolve to it.

## 3. Implemented fallback (source clone, uncommitted)

Files changed (only these five; no other repo files touched):

- `src/graphics/host_gpu/renderer/image/image.h`
  - `Image::storage_unavailable_block` (block image whose `ImageUsageFlags` lacks storage).
  - `Image::block_alias_sync` (image is part of a block/raw storage alias pair).
- `src/graphics/host_gpu/renderer/image/image.cpp`
  - Set `storage_unavailable_block` from the `ImageUsageFlags` probe result (`!eStorage` on a block
    format) in `Image::Image`.
  - Added `ReportBlockStorageViewWarning`: once per `(image_format, view_format)` pair (fixed
    32-entry set, no per-call allocation), with accurate wording: the host image has no
    `VK_IMAGE_USAGE_STORAGE_BIT`; an `eStorage` view violates
    `VUID-VkImageViewCreateInfo-pNext-02662` and guest writes are undefined; fallback disabled or
    layout unsupported. This replaces the old process-wide one-shot warning that hid later hits.
  - Updated the `RecordBlockStorageUnavailable` comment (it now feeds the redirect, not a hard
    failure).
- `src/graphics/host_gpu/renderer/image/imageView.h`
  - `ValidateStorageColorView` calls `ReportBlockStorageViewWarning`; removed the inline
    `std::atomic`/`printf` warning and the now-unneeded `<atomic>`/`<cstdio>` includes.
- `src/graphics/host_gpu/renderer/cache/textureCache.cpp` / `.h`
  - **`BlockStorageAliasEnabled()`**: `KYTY_BC_STORAGE_ALIAS` environment kill switch; default on,
    `=0` restores the previous behavior. All new logic is gated by it.
  - **`BlockStorageAliasPublishable`**: information-only equivalent of `CanPublish` (no depth,
    stencil, HTile, single-sampled, `VideoOutCompression::Uncompressed`).
  - **`BlockStorageAliasPair(a, b)`**: true only for a block format whose probed storage failed
    (`IsBlockFormatStorageUnavailable`) plus an uncompressed request with the same tile mode,
    bytes/block, sample count, type, base guest address, b ≠ block, raw guest range <= block range,
    equal mip-level count, and equal per-level offset/pitch/height and **per-layer** size
    (`mip_layout[l].size / layers`), plus `EqualLayout` and equal `BlockExtent`. This preserves the
    existing `EqualLayout` filter and excludes all other overlapping images (HTile/compressed,
    depth/stencil, multisampled, volume, non-matching layouts).
  - **`BlockStorageAliasRawInfo(raw, block)`**: synthesizes the full mirror image info: raw format,
    extent, pitch and tile mode, but the block image's guest range, `levels` and `layers`; metadata
    is cleared; mip layout is recomputed for the raw format over all block levels/layers (same
    per-layer layout as the block image).
  - **`ResolveOverlap`**: for a `BindingType::Storage` request whose cached image is a block image
    with unavailable storage and whose layout pair matches, the extent log now says
    `-> raw-storage-alias` and `ResolveOverlap` returns no match instead of returning the block
    image. It also sets `cached.block_alias_sync`, and `alias_sync` for retirement now includes
    `cached.block_alias_sync` so a flagged pair's latest write is published before retirement.
  - **`FindImage`**: after a miss, for a storage request over a block storage-unavailable image,
    inserts `BlockStorageAliasRawInfo` (one full mirror) instead of the request-shaped raw image.
    `AssociateBlockStorageAliases(result)` then marks both images and logs once (max 16) a
    `bc-storage-alias: guest=... raw=... layers=... block=... layers=...` line.
  - **`AssociateBlockStorageAliases`**: under `m_lock`, scans the uncommitted range, pairs a new
    image with any block/raw counterpart, sets both `block_alias_sync`, logs, and bumps
    `g_image_clean_epoch`.
  - **`SyncAliases`**: runs when global `KYTY_ALIAS_SYNC` is on **or** the image is
    `block_alias_sync`/`storage_unavailable_block`. In pair-only mode it only accepts candidates
    passing `BlockStorageAliasPair`, sets both flags, and publishes newer raw writers (same
    sort-by-stamp, download path as global alias sync). `alone_generation` stays stale for an
    aliased pair, so it keeps being synchronized.
  - **`PublishImage`**: in pair-only mode its "older" recursion and overlap-propagation loops only
    touch `BlockStorageAliasPair` images, so publishing a raw mirror marks only its block image
    `MarkBufferModified` (the block image uploads from the shared buffer on the next sampled bind,
    via the existing `RefreshImage`->`InitializeImage` path). Global behavior is unchanged when
    `KYTY_ALIAS_SYNC=1`.
  - **`IsTextureClean`**: considers `block_alias_sync`/`storage_unavailable_block` in the
    `alone_generation` check, so storage view reuse (`IsStorageCurrent`) and sampled texture/group
    reuse do not skip `FindTexture`/`SyncAliases`/`CommitGpuWrite` while a pair exists. A block
    image with no raw counterpart still sets `alone_generation` normally after the first
    (no-op) sync, so it does not stay permanently unclean.
  - Warning path: because the storage binding now receives the separate raw image
    (`image->info.pixel_format = 107`), `ValidateStorageColorView` no longer sees a block image and
    emits no warning for the fixed case. If the pair does not match (levels/layers or metadata
    differ, or `KYTY_BC_STORAGE_ALIAS=0`), the old behavior and the now-accurate per-format-pair
    warning remain.

## 4. Risks and limits

- **Correctness depends on the mirror's layout matching the block image.** The redirect is only
  taken when `BlockStorageAliasPair` proves tile mode, 16-byte block/texel, same levels, and
  identical per-level/per-layer layout. Observed 256x256 BC6H (tile 5, 9 levels) vs 64x64
  `R32G32B32A32_UINT` (tile 5, 9 levels) satisfy this; if a request has a different level count
  (possible because the 4KB mip tail makes levels 4..11 share the same `0x16000` total), the pair
  is refused and the old warning path runs.
- **Cost:** the mirror is the full array (observed 11.6 MiB, 132 layers). The first raw storage
  bind uploads it from guest memory; each sampled-block bind after a raw write publishes the full
  mirror into the buffer and re-uploads the full block image. On the RX 5700 XT copy/tile cost is
  expected to be small relative to the frame, but it is extra GPU work on a hot path; monitor
  `image-publish` (with `KYTY_DEBUG_IMAGE_CHURN=1`), frame time and memory churn. `KYTY_BC_STORAGE_ALIAS=0`
  disables it for A/B or rollback.
- **Cache interactions:** pair-only mode deliberately does not enable global `KYTY_ALIAS_SYNC`
  (which is off by default for the title haze reason). Only images passing the strict pair check
  participate, and `PublishImage`'s overlap propagation is restricted to the pair when global mode
  is off. The existing alias-sync/GC caveat remains: if a raw mirror is GPU-written and then
  becomes idle long enough for GC to free it before the block image is sampled, GC's
  `DownloadImageMemory` writes guest memory but does not itself mark overlapping block images
  buffer-modified; this is the same limitation as global alias sync and is not newly introduced.
  The raw mirror is touched by storage binds and normally synced on the next sampled block bind.
- **No metadata/stencil/depth/volume/compressed paths:** those pairs are rejected and keep the
  old behavior. BC3 (storage probe succeeds) is not redirected and keeps its existing legal image
  with storage usage.
- **Verification limit:** this environment had no build/launch. Compile-ability was checked by
  source inspection only; types/headers (`tile.h` via textureCache.cpp, `image.h`, `imageView.h`)
  and lock assumptions (all new cache helpers run under `m_lock`, `IsBlockFormatStorageUnavailable`
  uses its own mutex) were checked manually. The main agent must build and run the smoke.

## 5. Validation plan

1. Build the source clone; expect no new warnings/errors in the five changed files.
2. Smoke run (default, i.e. `KYTY_BC_STORAGE_ALIAS` unset):
   - 0 `Error`/`Fatal` lines; no `failed to create image view`; no
     `Warning: block-compressed storage image format=143 view=107`.
   - Expect `TextureCache: extent differs ... addr=0x1199800000 ... -> raw-storage-alias`
     (where it previously said `-> keep`) and one
     `bc-storage-alias: guest=0x0000001199800000 raw=64x64 fmt=107 layers=132 block=256x256 fmt=143 layers=132 tile=5 levels=...`.
   - With `KYTY_DEBUG_ALIAS_LOG=8` expect `alias-sync ... <- ... fmt=107 ... unpublished` lines
     showing the raw mirror publishing before the block image is sampled.
   - Check memory: `KYTY_DEBUG_IMAGE_CHURN=1` for image-publish rates and no runaway image churn;
     `KYTY_DEBUG_REFRESH_STATS=1` if needed.
3. Negative/rollback run: `KYTY_BC_STORAGE_ALIAS=0` (optionally with validation layers) should
   reproduce the old `raw=... -> keep` warning path, proving the switch restores prior behavior.
4. Visual guard: compare smoke screenshots/hair/skin appearance against the current candidate with
   the fallback on vs `KYTY_BC_STORAGE_ALIAS=0`; confirm the 256x256 BC6H surface at `0x1199800000`
   (and the BC3 aliases at `0x12a0240000`/`0x12acc60000`) render unchanged or improve, with no new
   haze from pair-only sync.
5. Optional Khronos validation layer run: confirm the
   `VUID-VkImageViewCreateInfo-pNext-02662` warning/error from the old path is gone when the
   fallback is active.


## Build/runtime verification (2026-12-23)
- Built candidate and ran 260s smoke: GAME SMOKE PASS, 0 Error/Fatal, no block-compressed storage warning, log shows `raw-storage-alias` and `bc-storage-alias: guest=0x1199800000 raw=64x64 fmt=107 layers=132 block=256x256 fmt=143 layers=132 tile=5 levels=7`; tutorial 57.9-58.8 fps, clean screenshots.
