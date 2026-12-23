# Texture / BC6H / BC5 pipeline, filtering and readback deep analysis

Date: 2026-12-23. Scope: read-only deep analysis of the release docs, the source clone
`<source-clone>` (HEAD `8a79352`,
including local commits `80253d7` "sync BC6H block views through raw storage aliases" and
`e6f7b41` "harden SRT/materialization readback, unmap write-back and BC storage probing"), and
existing logs under `<user>/Desktop/ufc6rel/run` and
`<user>/AppData/Local/Temp/ufc6_smoke_*`.

**Applied implementation (2026-12-23):** the P1/P2 fixes from §6 (I1, I2, I3, I4) and the
safe narrow `PublishImage`/block-upload path (I5) are now applied in the source clone working
tree (base HEAD `d10343a`, uncommitted, no build/launch). Files changed in the clone:
`src/graphics/host_gpu/renderer/cache/textureCache.cpp`,
`src/graphics/host_gpu/renderer/cache/textureCache.h`,
`src/graphics/host_gpu/renderer/image/image.h`; see "Applied implementation result" at the end.
This document and its original line refs below were written from the earlier `8a79352`
snapshot; the fixed code's line numbers shifted (use the diff summary at the end). No build,
game launch, commit or push was performed, and no `.crush`/payload file was touched. The only
file written in the release repository is this document.

Existing logs used:

- `<user>/AppData/Local/Temp/ufc6_smoke_bc6h/jogar.log`
  (2026-12-23 13:48-13:52, BC6H alias build): `raw-storage-alias` at 1434, `bc-storage-alias`
  at 1435, further sizes at 1436-1441, 1506, 1570, 1576, 1587; 0 `Warning`, 0 `Error`/`Fatal`,
  0 `failed to create image view` (whole-log grep).
- `.../ufc6_smoke_final2/jogar.log`, `.../ufc6_smoke_hold2/jogar.log`,
  `.../ufc6_smoke_hold32/jogar.log`, `.../ufc6_smoke_flush500/jogar.log`,
  `.../ufc6_smoke_shaderup/jogar.log`: same `bc-storage-alias` line at 939/938/953/1598/945
  respectively; 0 `Warning`/`Error`/`Fatal` each. None of these logs has
  `KYTY_DEBUG_ALIAS_LOG`, `KYTY_DEBUG_IMAGE_CHURN`, or `KYTY_DEBUG_REFRESH_STATS` output, so
  they do not contain publish/sync counts.
- Lab logs `<user>/Desktop/ufc6rel/run/tex1.log`,
  `run/attr1.log`, and `run/texdump/tex_11a021d000_512x512.txt` (older Dec 9 lab runs, not
  the current build).

---

## 1. Verified BC6H storage-alias pipeline

### 1.1 Formats, address and layout

| Fact | Evidence |
|---|---|
| Guest BC6H UFloat (`179`) -> host `VK_FORMAT_BC6H_UFLOAT_BLOCK` (`143`) | `src/graphics/host_gpu/vulkanCommon.cpp:145-148`, `src/graphics/guest_gpu/gpu_defs.h:437-438` |
| Raw storage view format `107` = `VK_FORMAT_R32G32B32A32_UINT` | `vulkanCommon.cpp:137-150`, `descriptors.cpp:968-974` |
| Cached block image: `256x256`, format `143`, 132 layers, 7 mip levels, tile `5`, size `0xb58000` | `ufc6_smoke_bc6h/jogar.log:1434-1435`; matches docs/BC6H-STORAGE-FIX.md §2 |
| Raw mirror: `64x64`, format `107`, 132 layers, tile `5`, 7 levels, same guest range | log:1435; `BlockStorageAliasRawInfo` `textureCache.cpp:157-176` |
| Per-layer size `0x16000`; `0xb58000 / 0x16000 = 132` layers | `BlockStorageAliasPair` checks per-layer per-level size equality (`textureCache.cpp:137-147`); smoke sizes `0x9a000`(7 layers), `0xb0000`(8), `0xc6000`(9), `0xf2000`(11), `0x160000`(16), `0x226000`(25), `0x3b2000`(43), `0x2c000`(2) all divide by `0x16000` |
| Both formats have 16-byte blocks/texels; BC6H 4x4 blocks and raw 64x64 texels share the same 64x64 element grid, 64-element padded pitch and 16-byte element tiling | `BlockExtent()` `imageInfo.h:103-106`; `PopulateTextureMipLayout` `descriptors.cpp:553-592`; `BlockStorageAliasPair` `textureCache.cpp:148-151`; dump metadata `tex_11a021d000_512x512.txt` shows 4x4 texel block, 16 B/block, tile 5, `first_tail_level 4` |

Consequence: for the observed resource, guest memory bytes are laid out identically for the
BC6H sampled image and the uncompressed raw mirror (same tile mode, same 16-byte element,
same per-layer mip offsets and padded pitch/height). This is why syncing through the guest
memory buffer is byte-correct for this pair; it is not a general property of arbitrary
formats.

### 1.2 Mapping and lookup flow (what the code actually does)

1. `DescribeTexture` (`descriptors.cpp:796-1028`) builds the storage request:
   `pixel_format=107`, `view_format=107`, extent `64x64`, `resources.levels = max_mip+1 = 7`,
   `resources.layers = descriptor.Depth()+1` (`descriptors.cpp:838, 855-860, 1019`). For
   a 2D array the view's `base_layer = BaseArray5` and
   `layer_count = Depth+1 - base_layer` (`TextureViewInfo` `descriptors.cpp:668-733`).
   Thus the storage T#s are layer subranges of the cached 132-layer block image; their
   `data.address` stays `0x1199800000` because the whole block range is under 4 GiB
   (`layer_offset` path `descriptors.cpp:893-910` is not taken).
2. `FindImage` (`textureCache.cpp:3494-3875`) finds the cached block image. `SameBacking`
   fails because the request size is smaller (`0x9a000` vs `0xb58000`). `ResolveOverlap`
   (`textureCache.cpp:1758-1931`) reaches the storage-alias branch at 1855-1873:
   `BlockStorageAliasPair(cached.info, requested)` is true, the extent log says
   `raw-storage-alias`, `cached.block_alias_sync = true`, and it returns no match.
3. `FindImage`'s miss path (`textureCache.cpp:3675-3691`) scans overlapping images for a
   block counterpart, builds `insert_info = BlockStorageAliasRawInfo(raw request, block)`
   (one full mirror: block range, 132 layers, 7 levels, raw format/extent/tile), inserts it,
   then `AssociateBlockStorageAliases` (`textureCache.cpp:5246-5292`) marks both sides
   `block_alias_sync` and logs the one `bc-storage-alias` line.
4. Later storage lookups for other layer counts (`0x2c000..0x3b2000`) hit the raw mirror
   through `ResolveOverlap`'s format-alias branch (`textureCache.cpp:1877-1889`:
   `requested.pixel_format == cached.info.pixel_format`, `requested.data.size <=
   cached.info.data.size`, `FormatsCompatible(107,107)`), returning the same raw mirror id
   with the request's own `view_info` (base layer/level, layer/level count). The log shows
   every different request size ending in `raw-storage-alias`, not a new mirror per size.
5. `BlockStorageAliasPair` (`textureCache.cpp:118-152`) requires: different block/non-block
   kinds, `IsBlockFormatStorageUnavailable(block.pixel_format)`, both publishable, non-volume,
   nonzero levels/layers, equal level counts, same address, `raw.data.size <= block.data.size`,
   equal per-level offset/pitch/height and per-layer size, equal `BlockExtent`, and
   `EqualLayout` (tile mode, 16 bytes/block, samples, type, first-level pitch and address).
   It does not require equal layer counts, which is why layer subranges pair with the full
   mirror. `BlockStorageAliasRawInfo` recomputes `mip_layout` with `TileGetTextureSize` for
   the raw format and multiplies per-level size by 132 layers; this matches the block
   `TileGetTextureSize` layout (verified by the fact that the smoke run paired and reused
   the mirror; not verified by a dump of every level).

### 1.3 Host images, views and storage validity

- The block BC6H image is created without `eStorage`; `storage_unavailable_block` is set in
  `Image::Image` when the format probe excluded storage (`image.cpp:1340-1342`,
  `ImageUsageFlags` `image.cpp:249-282`). This matches docs/BC5-VIEW-AUDIT.md and
  docs/BC6H-STORAGE-FIX.md.
- The raw mirror is a normal `R32G32B32A32_UINT` image; its `ImageUsageFlags` adds
  `eStorage` for non-block single-sampled formats (`image.cpp:278-280`), so the
  `eStorage` view created for the storage binding is valid.
- `ValidateStorageColorView` (`imageView.h:130-139`) warns per `(image format, view format)`
  pair if the bound image is an unavailable block format. In the BC6H-alias smoke log there
  is no such warning because the binding resolves to the raw image (`pixel_format=107`);
  the old warning path remains for unmatched pairs or `KYTY_BC_STORAGE_ALIAS=0`.
- The BC3 aliases at `0x12a7780000` / `0x12ac140000` (`req=32x32 cached=128x128 binding=1
  fmt=107/137 tile=9/9 ... -> keep`, smoke log:3291-3297) remain on the cached block-image
  path because BC3's storage probe succeeded (BC3 has alpha, so AMDVLK's extended-usage
  feature list includes an alpha 128-bit class). This path is left unchanged by `80253d7`;
  no `block-compressed storage image` warning appears for it, consistent with storage usage
  being present. I did not verify from a dump that the BC3 image was created with
  `eBlockTexelViewCompatible`/`eStorage` beyond the absence of the warning and successful
  runs.

### 1.4 Pair synchronization, ordering and stamps

- `CommitGpuWrite` (`textureCache.cpp:4635-4646`) sets `write_stamp = ++m_write_clock`,
  `unpublished_write = true`, `MarkGpuModified()`; `FindTexture` for a storage binding calls
  `MarkGpuModified` before `RefreshImage`, then `CommitGpuWrite` after it
  (`textureCache.cpp:4481-4506`).
- `SyncAliases` (`textureCache.cpp:5386-5459`) runs from `RefreshImage` before the image's
  upload (`textureCache.cpp:3236-3237`). In pair-only mode (`KYTY_ALIAS_SYNC` off, default)
  it is gated by `alias.block_alias_sync` / `storage_unavailable_block`, requires
  `BlockStorageAliasPair`, marks both sides, collects aliases with
  `unpublished_write && SafeToDownload()` where the current image does not itself have a
  newer unpublished write, sorts writers by `write_stamp` ascending, and calls
  `PublishImage(writer)`.
- `PublishImage` (`textureCache.cpp:5323-5381`) recursively publishes older overlapping
  writers first, then calls `BuildDownload` and `DownloadImage` into a buffer obtained with
  `ObtainBuffer(range, size, true)`. It clears the writer's `unpublished_write`/GPU-modified
  only when `stamp <= m_bindings_begin_stamp` (`textureCache.cpp:5359-5362`, set by
  `BeginBindings` at draw/dispatch start: `renderDraw.cpp:6352`,
  `renderCompute.cpp:2450, 3166`). For each equal-layout pair alias that is not newer than
  the published stamp, it clears its unpublished/GPU flags and calls
  `alias.MarkBufferModified()` (`textureCache.cpp:5363-5380`), so the block image's next
  `RefreshImage` uploads the published bytes.
- Both images remain permanently non-clean while paired: `IsTextureClean`
  (`textureCache.cpp:4026-4044`) rejects `block_alias_sync`/`storage_unavailable_block`
  images whenever `alone_generation != RangeGeneration(...)`, and `SyncAliases` only
  assigns `alone_generation` when no alias remains (`textureCache.cpp:5425-5427`). This is
  intentional to catch raw writes, but it also forces re-resolution of both images and
  `FindTexture`/`SyncAliases` on every bind (performance finding P1-4 below).
- `NewerWriteOver` (`textureCache.cpp:5297-5321`) checks `m_buffer_write_pages` and
  overlapping image `write_stamp`. `OnBufferGpuWrite` only fills `m_buffer_write_pages` when
  `AliasSyncEnabled()` is true (`textureCache.cpp:3192-3201`), which is false in the shipped
  pair-only mode.

---

## 2. Lost-write / flicker audit (guest writes, metadata, GC/free ordering)

Verified safe for the normal observed order (block image exists, sampled binds and storage
binds alternate):

- Same-layout block/raw mapping, per-layer/level layout, view base layer/count, and the
  `publish -> mark buffer modified -> RefreshImage upload` path are correct for the
  observed 0x1199800000 resource.
- Pair rejection covers depth, stencil, multisampled, volume and `VideoOutCompression !=
  Uncompressed`, and metadata kind `Htile` (`BlockStorageAliasPublishable`,
  `textureCache.cpp:101-107`). DCC/Cmask metadata is not rejected (finding C below).
- `PublishImage` clears a writer only for older/equal bindings; a write committed during
  the current dispatch's binding phase (`stamp > m_bindings_begin_stamp`) stays
  unpublished/GPU-modified and is re-published on the next sampled block use.
- `DownloadImageMemory`/`FreeImage` wait for pending downloads before deleting
  (`FreeImage` waits at `textureCache.cpp:1182-1202`), and `FreeImage` clears
  GPU-modified before `DeleteImage` (which otherwise EXITs at `textureCache.cpp:1049-1051`).

### A. P1 correctness: single-side free/GC of a pair loses the other side's synchronization

`CollectGarbage` (`textureCache.cpp:6419-6551`) and `ReleaseIdleImages`
(`textureCache.cpp:904-961`) can free one image of the pair independently: the raw mirror
is touched by storage binds while the block image may be idle, or the block image may be
bound/sampled while the raw mirror is idle. If a GPU-modified raw mirror is reclaimed:

1. `DownloadImageMemory` (`textureCache.cpp:5119-5184`) tiles the raw mirror into a
   staging buffer and schedules `WriteBacking(range.address, ...)` in a priority callback;
   it does **not** touch `m_buffer_modified` or `unpublished_write` of the overlapping block
   image.
2. `FreeImage` clears the raw mirror's GPU-modified flag and deletes it. The block image
   remains clean except for `alone_generation` vs the range generation.
3. On the next block sample, `FindTexture` → `RefreshImage` → `SyncAliases` finds no raw
   alias, sets `alone_generation = generation` (`textureCache.cpp:5425-5427`), and
   `RefreshImage` sees `IsBufferModified() == false` and `IsCpuDirty() == false`, so it
   does not upload anything. The block image keeps stale BC6H contents even though guest
   memory received the newer raw blocks.

`ReleaseIdleImages` is reachable on image-creation failure (`InsertImage`
`textureCache.cpp:802-814`), and `CollectGarbage` is reachable on normal pressure GC and
`FindImage` pressure GC (`textureCache.cpp:3663-3673`). `ProcessDownloadImages`
(`textureCache.cpp:6554-6593`) is gated by `m_readback_linear_images` and non-tiled images,
so it does not currently enroll the tiled mirror, but the same gap would apply if that
option changes.

Related ordering gap: `ReleaseIdleImages` and `CollectGarbage` do not sort multiple
GPU-modified images in a reclaim batch by `write_stamp` before scheduling
`DownloadImageMemory` (unlike `UnmapMemory`, `textureCache.cpp:6146-6159`). For the pair,
usually only the raw mirror is GPU-modified, but if both become GPU-modified and are
released together, guest-memory writebacks can land out of order.

Note on buffer visibility: `DownloadImageMemory` writes the guest *backing* via
`LibKernel::Memory::WriteBacking` (`textureCache.cpp:5174-5176`, `kernel/memory.cpp:1257`
and `memoryAddressSpace.inc:169-205`) and does not invalidate the buffer cache's cached
buffer. Simply setting `MarkBufferModified()` on the block image after a backing-only
download is therefore not enough if a buffer-cache buffer holds that range; the safe fix
is to publish through `PublishImage` (which uses `ObtainBuffer(..., true)` and the buffer
cache's GPU-write tracking) before freeing, or to explicitly synchronize the buffer cache
for the range.

### B. P1 correctness: `ExpandImage`/cross-format `CopyImage` if the block image is recreated or arrives after the raw image

`ResolveOverlap` has an earlier branch for a block request over a non-block cached image:
`if (requested.IsBlock() && !cached.info.IsBlock()) return {ExpandImage(requested, cached_id)};`
(`textureCache.cpp:1803-1805`). This runs before the storage-alias branch and applies to:

- raw storage binding seen before the first sampled BC6H bind (raw request-shaped image
  exists), then the sampled block request arrives; or
- block image freed by GC/`ReleaseIdleImages` while the raw mirror remains, then block
  sampled again.

`ExpandImage` (`textureCache.cpp:1933-1953`) calls `InitializeImage(block)` (uploads block
from guest memory, which is stale with respect to any native unpublished raw write), then
`CopyImage(block, raw)` because `MipOf` returns `-1` (formats differ). `CopyImage`
(`textureCache.cpp:1523-1566`) treats formats with equal `vk::blockSize` as `direct_copy`
and calls `Image::CopyImage` (`image.cpp:911-987`) → `vkCmdCopyImage` between a 64x64
`R32G32B32A32_UINT` image and a 256x256 BC6H image. `Image::CopyImage` computes copy
extents from `min(source.extent, destination.extent) >> level` = 64x64 pixels, not 64x64
BC6H blocks (the block-texel view dimensions are 64x64 elements for a 256x256 BC6H image).
Whether AMDVLK treats that copy as a valid block-texel copy of all 64x64 elements or as a
64x64-pixel / 16x16-block copy (or rejects it) is unverified; this path was not exercised
in the observed logs (the block image existed before the first storage bind in
`ufc6_smoke_bc6h/jogar.log:1434-1435`). It is a latent corruption/device-error risk, and it
also adds a full guest upload + copy on recreation.

### C. P2 correctness: DCC/Cmask metadata is not excluded from pair formation

`BlockStorageAliasPublishable` (`textureCache.cpp:101-107`) tests
`metadata.kind != ImageMetadataKind::Htile` and `metadata.compression == Uncompressed`, not
`!HasMetadata()`. `DescribeTexture` can set `metadata.kind = Dcc` for a 2D T# with
`MetaCompress` (`descriptors.cpp:976-1000`) while `metadata.compression` remains its
default `Uncompressed`; `ImageOps::Validate` (`image.cpp:1280-1302`) permits Dcc/Cmask with
Uncompressed. A block image in that state could be paired; `PublishImage`/`SyncAliases`
would then treat it as an ordinary uncompressed image and ignore its DCC/CMASK metadata
state (and `BlockStorageAliasRawInfo` clears metadata on the raw side). The BC6H block
image's actual metadata state is not visible in the smoke logs; add the strict check below.

### D. P2/edge: pair-only `OnBufferGpuWrite` ordering

With `KYTY_ALIAS_SYNC` off, `OnBufferGpuWrite` does not record `m_buffer_write_pages`
(`textureCache.cpp:3192-3201`), so `NewerWriteOver` (used by `retire()`,
`textureCache.cpp:1775-1779`) cannot see a newer GPU *buffer* write over the shared range.
If the game writes 0x1199800000 through a buffer path after the raw mirror's last write and
the raw mirror is then retired by overlap replacement, `PublishImage(raw)` may overwrite
that newer guest-buffer data with older mirrored content. No such buffer write is visible
in the collected smoke logs (there is no write-range log enabled), so this is a targeted
gap rather than a proven symptom.

### E. P2: `PublishImage` can publish a pre-draw snapshot in the same draw (safe but extra work)

When a draw/dispatch has both a sampled block binding and a storage raw binding resolved
before it executes, `CommitGpuWrite(raw)` sets `stamp > m_bindings_begin_stamp`. The block
binding's `SyncAliases` then publishes the raw image's pre-draw GPU contents to the guest
buffer and marks the block buffer-modified, while leaving the raw `unpublished_write` set
(`textureCache.cpp:5359-5362`, 5376-5379). The draw's actual raw write is published later;
the block image uploads the pre-draw snapshot in the meantime. This is coherent for the
same draw (the raw write happens after sampling), but it can double-sync; a dirty-range/
counter check should verify whether it occurs in the fight path.

---

## 3. BC5 hair/attribute textures (512x512, 10 mips): CPU refresh vs GPU readbacks

### 3.1 Existing evidence (old lab run; not current build)

`run/texdump/tex_11a021d000_512x512.txt`:
`address 75701014528` = `0x11a021d000`, width/height 512, guest_format 177 (BC5 UNorm),
host_format 141 (`BC5_UNORM`), tile_mode 5, levels 10, layers 1, samples 1, pitch 512,
bytes_per_block 16, `first_tail_level 4`, slice_stride 352256, block 16x16, texel 4x4,
view_base 0, view_levels 10; mip 0..9 dimensions `512x512 ... 1x1`, tail levels 4..9 packed
in the 4 KiB tail block.

`run/tex1.log`:
- 671: old process-wide `Warning: format Bc5UnormBlock does not support storage access...`
  (this old warning is unrelated to a storage binding; see docs/BC5-HDR-COLOR-FIX.md);
- 672-684: `texture-diag: addr=0x11a021d000 512x512 fmt=141 levels=10 base=0
  view_levels=10 mips=0`, `chain=10/10 view=0+10 layout=ok claimed=352256 alloc=352256`;
- 690: `texture refresh (cpu write) 0x11a021d000 512x512x1 Bc5UnormBlock tiled, 344 KiB`.

`run/attr1.log`: same pattern at 670 (`Warning: format Bc5UnormBlock...`), 671-684
(`addr=0x11a03a9000 512x512 fmt=141 levels=10 ...`), no GPU-refresh or storage line for
that address.

`run/tex1.log:1369,1470` (historical pre-alias build) reports the BC6H address
`0x1199800000` as `64x64 ... 29.2/s 27% from gpu` and `256x256 ... 5.7/s 31% from gpu`,
confirming that address is refreshed in both shapes; it does not identify the asset and is
not a measurement of the new mirror publish.

Conclusion from available logs: in the old lab runs the BC5 hair/attribute images were
created and refreshed from guest memory by **CPU writes**, not GPU image readbacks; no
BC5 storage binding or GPU-buffer-write refresh was logged. The current smoke logs have no
`Warning: format Bc5UnormBlock` (the old warning was removed) and no refresh diagnostics
enabled, so they cannot prove current BC5 refresh counts; this is an evidence limitation,
not a claim that BC5 readbacks never happen.

### 3.2 Current code path analysis

- A sampled BC5 binding (`BindingType::Texture`) in `FindTexture` does not call
  `MarkGpuModified`/`CommitGpuWrite`; it only refreshes when CPU/page-tracked dirty or
  buffer-modified (`RefreshImage` `textureCache.cpp:3229-3260`). Thus BC5 hair/attr
  textures normally upload from guest memory (CPU refresh).
- `TrackImageDownload` enrolls only when `m_readback_linear_images` is enabled and the
  image is non-tiled (`textureCache.cpp:1342-1349`); `--readback-linear-images` defaults
  false (docs/TEXTURE-READBACK-ANALYSIS.md §2.2). BC5 tile 5 images are tiled and are not
  enrolled in `m_download_images`; `ProcessDownloadImages` (`textureCache.cpp:6554-6593`)
  does nothing for them.
- `DownloadImageMemory` is used for GPU-modified images (`BuildDownload` rejects
  compression/metadata cases, samples != 1, etc., `textureCache.cpp:2030-2048`), and for
  tiled images uses the shared tiler (`DownloadImage` `textureCache.cpp:5000-5001`). The
  10-level tail layout has explicit tail handling in `TextureBuildGpuTileInfos`
  (`textureCommon.cpp:365-371`) and the tiler shaders (`tiler.cpp:469-474`,
  `src/graphics/host_gpu/shaders/gpu_tiler_common.inc:54-55`), so a CPU upload should
  cover all 10 levels including the shared tail.
- The current BC5 mapping is direct (`kBc5UNorm`/`kBc5SNorm` -> `eBc5UnormBlock`/
  `eBc5SnormBlock`, `vulkanCommon.cpp:145-146`); no decode stage or emulator gamma is
  applied. Filtering for BC5 uses the same guest S# sampler conversion discussed in §4.

Verification to run later (not done; no game launch): enable
`KYTY_DEBUG_REFRESH_STATS=1`, `KYTY_DEBUG_IMAGE_DOWNLOADS=1`,
`KYTY_DEBUG_IMAGE_REFRESH=min:<hex>` and `KYTY_DEBUG_REFRESH_STATS` or dump the current BC5
addresses with `KYTY_DEBUG_DUMP_IMAGES=<address>` to confirm 0% GPU-sourced refreshes and
no image downloads. If any BC5 refresh shows `gpu buffer write` or `from gpu`, inspect the
writer before blaming BC5 readback.

---

## 4. Sampler / filtering audit

Source: `src/graphics/host_gpu/renderer/cache/samplerCache.cpp`;
`src/graphics/shader/shaderBindings.h:132-166`; `gpu_defs.h:270-296`.

| Item | Code | Finding |
|---|---|---|
| Default anisotropy | `samplerCache.cpp:25-47, 166-204` | `max_anisotropy = 16.0f`; guest `SamplerAnisoRatio` kOne/Two/Four/Eight/Sixteen -> 1/2/4/8/16, reserved 5-7 -> 16, then clamped to `min(guest, max_anisotropy)`. No launcher/profile log contains `KYTY_MAX_ANISOTROPY` or `KYTY_TEXTURE_LOD_BIAS`; smoke logs have no `Texture quality:` line, so shipped defaults are already **16x aniso, LOD bias 0**. |
| LOD bias | `samplerCache.cpp:268-276` | Guest 14-bit two's-complement bias decoded as `((raw ^ 0x2000) - 0x2000)/256`, clamped to device `maxSamplerLodBias`; optional `KYTY_TEXTURE_LOD_BIAS` is 0..4 and added only to aniso samplers. Default is 0; negative bias is intentionally not offered. |
| Mip filter / min-max LOD | `samplerCache.cpp:206-212, 261-264, 281-282` | `kNone` forces min=max=0 and nearest mip; `kPoint` nearest, `kLinear` linear; `MinLod`/`MaxLod` are 12-bit /256. Matches the decoded fields; no sign/width bug found. |
| Filter mapping | `samplerCache.cpp:170-190` | `kPoint`/`kAnisoPoint` -> nearest; `kBilinear`/`kAnisoLinear` -> linear; anisotropy enabled when either filter is aniso. |
| Reduction mode | `samplerCache.cpp:299-312`; `vulkanWindow.cpp:68-78` | `FilterMode 1/2` maps to `VK_SAMPLER_REDUCTION_MODE_MIN/MAX`; Vulkan 1.2 `samplerFilterMinmax` is requested unconditionally in `RequiredVulkan12Features`. No `sampler min/max reduction` log lines appeared in `ufc6_smoke_bc6h/jogar.log`, so mode 1/2 was not observed in the tutorial sample. |
| Point-integer sampling | `ResourceMaterialization.cpp:157-165, 2230`; `shaderBindings.h:165-175`; `descriptors.cpp:1325-1330` | `force_point_filtering` is set only for `SamplerClass::PointInteger` (Sint, or Uint with a conversion format). `SetPointFiltering` clears mag/min and sets mip to point; its `1u << 24` write is the unused ZFilter bits and is harmless. It does not force point filtering for BC5/float samplers. |
| Unused S# fields | `shaderBindings.h:141-163` | `PerfMip`, `PerfZ`, `AnisoThreshold`, `AnisoBias`, `PointPreclamp`, `AnisoOverride`, `LodBiasSec`, `DisableCubeWrap`, `DisableDegamma`, `BlendZeroPrt` are decoded but not applied. This is a potential fidelity gap on exotic samplers, not proven relevant to hair/attr; do not guess semantics. |
| Hair/attr forcing | — | No evidence in the current logs or source that hair/attr samplers are forced point/bilinear by the emulator. Globally forcing linear/aniso would change deliberate point sampling (UI, integer, shadow/gather paths) and is not justified without a sampler dump. |

Filtering conclusion: **16x anisotropy and LOD bias 0 are already the shipped behavior;
there is no sharper default knob in the code** (`KYTY_TEXTURE_LOD_BIAS` is clamped to
≥0). The useful next step is a diagnostic sampler histogram, not a blind override:
add an env-gated (`KYTY_DEBUG_SAMPLER_STATS=1`) aggregation in
`SamplerCache::FindOrCreateSampler` keyed by `(shader/descriptor source if available,
image format or guest format, mag/min/mip filter, MaxAnisoRatio, LodBias, MinLod, MaxLod,
FilterMode, PointPreclamp, AnisoOverride, AnisoBias, LodBiasSec)` and print every 5 s
like `sampler-group`. Only if the histogram shows hair/attr shaders using non-aniso or
low-ratio samplers should a scoped override (shader hash or guest format) be considered;
that would be a visual-intent change requiring A/B and a rollback switch.

---

## 5. Readback queues and resource materialization (texture side)

- `ReadbackQueue` (`src/graphics/host_gpu/renderer/cache/readbackQueue.h:24-130`) is used
  only by `BufferCache` (`bufferCache.cpp:927, 1145, 1691-1695`) for guest buffer readbacks
  on the transfer-only queue; it has no image-readback call site. Image GPU writes are
  downloaded either by `TextureCache::DownloadImageMemory` (staging buffer +
  `DeferPriorityOperation` + `WriteBacking`, `textureCache.cpp:5119-5184`) or by
  `PublishImage` (tiled into the guest buffer cache, `textureCache.cpp:5323-5381`). Fixes
  for the BC6H pair must therefore target those two paths, not `ReadbackQueue`.
- `ResourceMaterialization.cpp` exact-read fallback is gated to `GuestGpu::IsGpuThread()`
  and disabled while capturing reads (`ResourceMaterialization.cpp:41-75, 274-297,
  1438-1475, 1515-1530`), matching docs/READBACK-FIX.md. It prevents the speculation
  thread from adopting raw guest bytes for dirty descriptor/table pages; no stale-descriptor
  path was found here. It does not affect image sampling/upload semantics.

---

## 6. Concrete improvement list (code refs + diff outline + validation)

Priority order: P1 correctness, then P2 targeted correctness, then P1/P2 performance.

### I1 (P1 correctness) — propagate pair publication before single-side free

Problem: finding A above (`CollectGarbage` / `ReleaseIdleImages` free one side after
`DownloadImageMemory` without notifying the pair).

Diff outline (`textureCache.cpp`):
- Add a helper near `PublishImage`, e.g.
  `bool TextureCache::PublishPairBeforeRetirement(ImageId id)`:
  - if `!m_slot_images[id].block_alias_sync` and no pair overlap, return false;
  - if `!m_scheduler.Active()` or current command invalid, return false;
  - call `PublishImage(id)` (already handles `unpublished_write`, `CanPublish`,
    `SafeToDownload`, buffer cache publication and `MarkBufferModified()` on pair aliases).
- `CollectGarbage` (`textureCache.cpp:6491-6501`): for GPU-modified candidates that are
  pair images, first try `PublishPairBeforeRetirement(id)`; if it succeeds, the raw bytes are
  in the guest buffer and the block image is marked buffer-modified; then allow
  `DownloadImageMemory`/retirement as today (or skip `DownloadImageMemory` for the raw side
  if `PublishImage` already cleared it when `stamp <= m_bindings_begin_stamp`). If
  publication is not possible, skip reclaiming that candidate this pass rather than
  dropping the only synchronization.
- `ReleaseIdleImages` (`textureCache.cpp:927-943`): same try-publish-first policy; only
  fall back to `DownloadImageMemory` for non-paired images, or if a paired image cannot be
  published, skip it (`continue`) so `InsertImage` can try another candidate.
- `UnmapMemory` (`textureCache.cpp:6118-6196`): the range is being unmapped; both images
  over the range are collected and freed. Still route paired GPU-modified images through
  `PublishImage` first when possible, or explicitly mark any surviving overlapping pair
  alias after the download wait. If a block/raw pair straddles the unmapped range (only one
  side in range), never free the GPU-modified side without publication.
- Guard against lock/wait issues: `PublishImage` already runs under `m_lock` from
  `SyncAliases`, and `ObtainBuffer` only touches `OnBufferGpuWrite` (no `m_lock`). Do not
  call it from a deferred priority callback.
- Optional: in `ReleaseIdleImages`/`CollectGarbage`, sort GPU-modified reclaim candidates
  by `write_stamp` ascending before downloading/publishing (same rule as
  `UnmapMemory` lines 6146-6159).

Validation: offline test with a BC6H/raw pair, write raw via compute, force block idle,
trigger `CollectGarbage`/`ReleaseIdleImages`, then sample block and compare against raw
bytes; verify 0 errors and visual match. Smoke A/B with `KYTY_DEBUG_ALIAS_LOG=32`,
`KYTY_DEBUG_IMAGE_CHURN=1`, `KYTY_DEBUG_IMAGE_DOWNLOADS=1`, plus
`KYTY_BC_STORAGE_ALIAS=0` control.

### I2 (P1 correctness) — stop `ExpandImage`/cross-format `CopyImage` for raw/block pair

Diff outline (`textureCache.cpp`):
- In `ResolveOverlap`, before line 1803
  (`requested.IsBlock() && !cached.info.IsBlock()`), test
  `BlockStorageAliasPair(requested, cached.info)`; when true, return `{}` (no match)
  instead of `ExpandImage(...)`. `FindImage`'s miss path will insert the block image and
  `AssociateBlockStorageAliases` will pair it with the existing raw image; the following
  `RefreshImage(block)` → `SyncAliases(block)` publishes any newer raw writes into the
  guest buffer before the block upload.
- Also handle the raw-first prefix case: if the existing raw image has fewer layers than
  the new block image (`raw.resources.layers < block.resources.layers`), either
  (a) keep it as a prefix pair only if all pair checks pass, or preferably (b) after
  inserting the block, replace the prefix raw image with a full `BlockStorageAliasRawInfo`
  mirror (or create the full mirror on the next storage request) so only one full mirror
  is synced. Do not call `CopyImage` across raw/block formats.
- In `CopyImage` (`textureCache.cpp:1523-1566`), restrict `direct_copy` to equal formats
  for block-compressed images unless an offline GPU test proves `vkCmdCopyImage` block-texel
  copy semantics with the current `Image::CopyImage` extents; otherwise force the
  buffer-mediated path or refuse.

Validation: offline GPU tests in `ShaderRecompilerComputeTests`-style harness:
(1) create storage raw before block, dispatch raw write, sample block → exact bytes;
(2) create block, let GC free it while raw stays, sample block again → no `Error`,
`failed to create image view`, or invalid-copy usage; (3) same with `KYTY_BC_STORAGE_ALIAS=0`
to confirm old path. Then smoke visual guard.

### I3 (P2 correctness) — reject any metadata / unknown layout in pair formation

Diff outline (`textureCache.cpp:104-107`):
```cpp
bool BlockStorageAliasPublishable(const ImageInfo& info) {
    return !info.IsDepth() && !info.HasStencil() && !info.HasMetadata() &&
           info.samples == 1 &&
           info.metadata.compression == VideoOutCompression::Uncompressed;
}
```
`HasMetadata()` covers Htile, Dcc and Cmask. This matches the documented contract
("no depth, stencil, HTile, single-sampled, uncompressed" and metadata cleared on the
mirror) and prevents sync from bypassing DCC/CMASK state. Keep `KYTY_BC_STORAGE_ALIAS=0`
as fallback. Test with an image with Dcc metadata + `KYTY_DEBUG_BC_STORAGE=1` and with
the normal BC6H smoke.

### I4 (P2 correctness) — record buffer writes for pair retirement ordering

Diff outline (`textureCache.cpp:3192-3201`): track `m_buffer_write_pages` when
`AliasSyncEnabled() || BlockStorageAliasEnabled()` (or add a cheap
`m_block_alias_images` counter and only pay the map update while any pair image exists;
decrement on unregister/erase). Then `NewerWriteOver` sees newer GPU buffer writes in
pair-only mode and `retire()` will not publish an older mirror over newer guest data.
Test with a buffer write over the shared range after a raw write, then overlap-replace
the raw image and verify latest bytes win.

### I5 (P1 performance) — avoid full-array mirror publish/upload; track dirty subresources

Observed cost drivers:
- `PublishImage(raw)` (`textureCache.cpp:5348-5356`) calls `BuildDownload` for the full
  132-layer mirror and `DownloadImage` (`4966-5002`) tiles/detiles the full `0xb58000`
  (11.6 MiB) into the guest buffer.
- It marks the block image fully buffer-modified (`5379`). The next block `RefreshImage`
  (`3229-3260`) cannot use `UploadImageRanges` because that rejects `info.IsBlock()`
  (`textureCache.cpp:2217-2222`), so `UploadImage` (`2051-2210`) detiles/uploads the full
  11.6 MiB again.
- Because `IsTextureClean` (`4026-4044`) never becomes true while paired, every storage
  bind resolves `FindTexture` and calls `CommitGpuWrite` (`4481-4506`), marking the raw
  mirror unpublished with a new stamp even when the block is sampled from a small layer
  range. If storage and block binds both repeat each frame, the full 11.6 MiB readback +
  full 11.6 MiB upload can occur repeatedly; the observed smoke logs do not have
  `KYTY_DEBUG_ALIAS_LOG`/`KYTY_DEBUG_IMAGE_CHURN` output, so the actual publish rate is
  unmeasured.

Diff outline (phased):
1. Add dirty subresource state to `Image` (`image.h` near `block_alias_sync`
   `image.h:468-471`), e.g. `uint32_t alias_dirty_level_mask = 0;` and
   `std::array<uint64_t, 3> alias_dirty_layers {}; bool alias_dirty_all = false;` (only
   used while paired; set `all` for copies/unknown, overlay layer range for a storage bind).
2. In `FindTexture` storage branch (`textureCache.cpp:4481-4506`), before
   `CommitGpuWrite(image)`, call a helper recording `desc.view_info` (levels
   `base_level..+level_count`, layers `base_layer..+layer_count`) on the image; cap to
   `info.resources`; set `alias_dirty_all` if levels/layers overflow the mask or the view
   is not a tracked pair side.
3. In `PublishImage` (`5323-5381`), when `image.alias_dirty_all` is false and the image
   is a raw storage mirror, filter the `ImageDownload`'s `regions`/`tiles` to those matching
   the dirty level/layer predicate. `TextureBuildGpuTileInfos` creates one tile per region
   for non-volume images (`textureCommon.cpp:317-374`), so zip-filtering both spans is
   sufficient; preserve `bufferOffset`/`linear_offset` values (only omit copies) and pass
   the full destination buffer/offset/size to `DownloadImage`. Clear the dirty mask after
   a successful publish.
4. When marking the block alias (`5379`), instead of whole `MarkBufferModified()`, compute
   the guest byte ranges from the same dirty level/layer set using the block's
   `mip_layout[level].offset` and `mip_layout[level].size / layers` and call
   `MarkBufferModifiedRange(...)` per contiguous range. If `alias_dirty_all` or levels/
   layers are unknown, keep whole `MarkBufferModified()`.
5. Extend the tiled upload path for block images:
   - either allow `UploadImageRanges` to process multi-level/layer tiled images by selecting
     `transfer.regions`/`tiles` that intersect `BufferModifiedRanges()` and calling
     `m_tiler.Detile` + `image.Upload` on the filtered spans;
   - or add an overload of `UploadImage` that accepts those filtered spans.
   `TextureTransfer::regions` and `TextureBuildGpuTileInfos` tiles are one-to-one for
   non-volume tiled images; filter both together and keep linear offsets so scratch layout
   stays valid.
6. Clear `alias_dirty_*` only after the block upload succeeds; on any failure/fallback,
   clear to `all` so the next publish/upload is conservative and full.

Expected saving: storage T# views are single-level (`view_levels=1` for non-Dynamic
storage, `descriptors.cpp:808-815`) and layer ranges in the smoke log are 2..43 layers
(`0x2c000..0x3b2000`); only that level/layer slice needs readback and block re-upload
rather than all 132 layers x 7 levels. Keep a kill switch (extend `KYTY_BC_STORAGE_ALIAS`
or add `KYTY_BC_ALIAS_NARROW=0`) for A/B.

Validation: unit/GPU test writes one layer/level, checks published bytes equal raw image
for that range and block sample matches; smoke A/B comparing full-mirror vs narrow path:
0 errors, no visual diff in hair/skin/lighting, fps/frame time and `image-publish` bytes
(from `KYTY_DEBUG_IMAGE_CHURN=1`) reduced. Do not ship if any layer range is missed.

### I6 (P2 performance, optional) — pair clean tracking to avoid per-bind re-resolution

Instead of keeping `alone_generation` stale forever for paired images, add a
`block_alias_clean` flag/epoch:
- When `CommitGpuWrite` marks one side (storage raw write, or render/copy target), clear
  the other pair side's clean flag (or bump a pair epoch) under `m_lock`.
- After `RefreshImage` completes the upload/sync for the block image and its pair has no
  newer unpublished write, mark the block clean for descriptor/view reuse; storage binds
  still call `FindTexture` as required before their dispatch may write.
- `IsTextureClean` then returns true for a settled pair until another GPU write, CPU write
  or buffer write invalidates it. This restores `StorageReuseEnabled` / `ViewMemo` and draw
  template hits for settled frames while preserving the pre-write `CommitGpuWrite` order.
- Risk: any missed write path that doesn't clear the pair clean flag becomes a stale
  texture. Cover all `CommitGpuWrite`/`MarkGpuWritten`/copy call sites and keep
  `KYTY_BC_STORAGE_ALIAS=0` and a new `KYTY_BC_ALIAS_CLEAN=0` A/B switch.

### I7 (P3 performance, needs capability test) — direct GPU-side raw -> block copy

`ImageCreateFlags` already probes `eBlockTexelViewCompatible` for block formats
(`image.cpp:220-241`), and `CopyImage` currently treats equal-block-size formats as
`direct_copy` (`textureCache.cpp:1533-1540`). If an offline Vulkan test proves
`vkCmdCopyImage` (or a compute copy) from a `64x64x132` `R32G32B32A32_UINT` image to the
`256x256x132` BC6H image copies all 64x64 blocks per layer/level byte-exactly on AMDVLK
26.12.1, `PublishImage`/`SyncAliases` could copy raw → block on the GPU instead of the
guest-memory round trip. Caveats:
- Guest memory must still become coherent for any CPU/other-image reader of
  `0x1199800000`; only skip the guest-memory publish if the game never reads that range
  outside these two images, or retain a lazy publish on guest access.
- The copy extent arithmetic in `Image::CopyImage` (`image.cpp:934-946`) is currently in
  pixels (`min(source.extent, destination.extent)`), which is likely wrong for an
  uncompressed-to-compressed block-texel copy; an offline test must verify all mips/layers
  and validation layers (`VUID-vkCmdCopyImage-*`) before this is enabled.
- Keep the staging path as default until both correctness and fps A/B pass.

### Filtering changes

- Do **not** lower anisotropy from 16 or add positive LOD bias; defaults are already
  max-fidelity (`KYTY_MAX_ANISOTROPY` unset -> 16, `KYTY_TEXTURE_LOD_BIAS` unset -> 0;
  verified from `samplerCache.cpp:25-47` and absent launcher/profile env).
- Do **not** force linear/anisotropic filtering globally for hair/attr without a sampler
  dump; add the `KYTY_DEBUG_SAMPLER_STATS=1` histogram described in §4 first. If the
  histogram shows a specific hair/attr shader using kPoint/kBilinear while the asset is
  meant to be filtered, add a hash-scoped override with an env allowlist and A/B it with
  the hair/skin ROI captures.

---

## 7. Validation plan (no game launch in this task)

1. **Static/build**: compile the source clone with the proposed edits; check `git diff
   --check`; run existing offline tests:
   `shader_recompiler_compute_tests --image-overlap-only`, `--image-view-only`,
   `--image-transition-only`, `--storage-sampled-only`, `--image-rebind-only`; plus
   `resource_materialization_tests` and `resource_tracking_tests`.
2. **New offline GPU tests** (before any live run):
   - Pair write-loss: raw storage dispatch writes a known block pattern across layers/levels;
     free raw via GC/ReleaseIdleImages path; sample BC6H and read back → exact match.
   - Ordering: raw-first then block; block GC then block sampled; block newer write then
     raw older write; `NewerWriteOver` buffer-write case.
   - Narrow publish: write one layer/level, verify both published buffer bytes and block
     sample for untouched layers/mips remain unchanged.
   - Metadata/HTile/stencil/DCC pair rejection tests.
   - If I7 attempted: byte-exact 7-level/132-layer copy test + Khronos validation layers
     (expect 0 VUID errors; the old BC6H storage-view VUID 02662 should be absent).
3. **Smoke A/B** (when runs are allowed, with and without `KYTY_BC_STORAGE_ALIAS=0`):
   - Env: `KYTY_DEBUG_ALIAS_LOG=32`, `KYTY_DEBUG_IMAGE_CHURN=1`,
     `KYTY_DEBUG_REFRESH_STATS=1`, `KYTY_DEBUG_IMAGE_DOWNLOADS=1`,
     `KYTY_DEBUG_IMAGE_REFRESH=min:<hex>` (address `0x1199800000` if stable),
     `KYTY_DEBUG_SAMPLER_STATS=1` if added.
   - Require: 0 `Error`/`Fatal`, no `failed to create image view`, no block-storage
     warning, no `materialize-failed`; alias log shows raw writers published before block
     sampling and no stuck `unpublished` raw writer after a sampled block bind; frame
     p50/p95 and fps compare within noise or improve; `image-publish` MiB/s and
     `texture refresh` bytes drop with I5; zero changes to hair/skin/lighting ROIs and
     `visual_guard` on tutorial/fight shots.
   - Compare `KYTY_BC_STORAGE_ALIAS=0` control (old invalid-view/warning path) and, if
     I5 has a switch, narrow vs full mirror.
4. **BC5 verification run** (when allowed): `KYTY_DEBUG_REFRESH_STATS=1`,
   `KYTY_DEBUG_IMAGE_DOWNLOADS=1`, and dump the current 512x512 10-mip BC5 addresses; expect
   CPU-sourced refresh only and no `image-download` for them; check 10 mips/tail layout and
   hair/attr visual quality.

## 8. Limitations

- No build, launch, or hardware test was performed; all runtime behavior claims are from
  existing smoke/lab logs and static source reading.
- The current smoke logs do not have alias-publish or refresh diagnostics enabled, so the
  exact mirror publish frequency and cost in the current build are unmeasured; the cost
  analysis is from code paths and image sizes.
- `0x1199800000`'s asset identity (lighting/probe/compressed light field) is not proven
  by logs; the BC6H/raw layout identity is proven for the observed pair, not for arbitrary
  future addresses.
- The BC3 alias path (`0x12a7780000`/`0x12ac140000`) was not exercised by a dump in this
  analysis; only its log behavior and absence of warnings were checked.
- Cross-format `vkCmdCopyImage`/block-texel copy behavior and the exact `BlockTexelView`
  flag state on the BC6H image require an offline driver test.


---

## 9. Applied implementation result (2026-12-23, source clone working tree)

Scope: source clone `C:/Users/Fernando Vasconcelos/Desktop/ufc6rel/src/KytyPS5-UFC6-v135`
base HEAD `d10343a6638948ed6e0b339c05d95939465475da`, tree clean before edits except
pre-existing untracked launcher object/res files. No build, game launch, commit or push was
run; compile-ability was checked by source/diff inspection only. Release repo touched only
this document.

### 9.1 Files, hashes and diff size

| File (source clone) | Change | Working-tree SHA-256 |
|---|---|---:|
| `src/graphics/host_gpu/renderer/cache/textureCache.cpp` | +324/-17 | `f5bb1bfab2a6d27502b1cf75c17d3fbb36bbab4e5160b68461d26496ffd90c5b` |
| `src/graphics/host_gpu/renderer/cache/textureCache.h` | +11/-1 | `a5e0f7c1a1b56c12ffbfc54c4c475faebb9de73afd7c24698bd155338b0ae5ce` |
| `src/graphics/host_gpu/renderer/image/image.h` | +6/-0 | `b3094565f83ca6511149d68585ade9ce23171bdbf05c099408e912ec1ab9d33e` |

`git diff` SHA-256: `06d5f1f2c79287979e2455ae1c1cd6b42db5340d4bbee7ce35d8d52ae9b4a1a0`
(`git diff --numstat`: 341 insertions, 18 deletions across the three files).

### 9.2 Implemented fixes

1. **I1 — P1 pair publication before retirement** (`textureCache.cpp`):
   - Added `TextureCache::IsBlockStorageAliasSide(ImageId)` (flag or layout match) and
     `TextureCache::PublishPairBeforeRetirement(ImageId)` (requires registered pair side,
     not bound/target, `write_stamp <= m_bindings_begin_stamp`, `SafeToDownload`, no
     stencil/metadata, active valid command, `!NewerWriteOver`; calls `PublishImage` and
     returns true only when the image is no longer GPU-modified).
   - `ReleaseIdleImages` and `CollectGarbage` now route GPU-modified pair sides through
     `PublishPairBeforeRetirement` instead of `DownloadImageMemory`; if publication is not
     possible the candidate is left for a later pass rather than freed with stale peer data.
     Non-pair images keep the existing `DownloadImageMemory` path.
   - `PublishImage` already marks the surviving alias buffer-modified (now narrowed when
     possible, see item 5), so the surviving block/raw image uploads the published bytes.
   - `UnmapMemory` was intentionally left unchanged: unmapping a range frees every image
     overlapping it (both pair sides), and its sorted write-back path remains as before.

2. **I2 — P1 no cross-format ExpandImage/CopyImage when a block request finds a raw image**
   (`textureCache.cpp` `ResolveOverlap`):
   - Before the generic `requested.IsBlock() && !cached.info.IsBlock()` ExpandImage branch,
     if `BlockStorageAliasPair(requested, cached.info)` holds (raw-first ordering, or block
     image reclaimed while raw remains), set `m_block_alias_seen`, mark
     `cached.block_alias_sync`, and return no match (`{}`).
   - `FindImage` then inserts a fresh block image at its own size and
     `AssociateBlockStorageAliases` pairs it with the raw image; `RefreshImage`'s
     `SyncAliases` publishes any newer raw writes before the new block image uploads.
   - `BlockStorageAliasPair` additionally requires equal color transforms, so a pair cannot
     mix a BGRA-swapped/10-11-11 raw format with an untransformed block image.

3. **I3 — P2 metadata rejection** (`textureCache.cpp` `BlockStorageAliasPublishable`):
   - Replaced `metadata.kind != ImageMetadataKind::Htile` with `!info.HasMetadata()`
     (excludes HTile, DCC and CMASK metadata). Depth, stencil, multisampled and compressed
     filters remain. If the observed BC6H block image unexpectedly carries DCC/CMASK
     metadata, pairing is now refused (conservative old path; smoke should confirm the
     `bc-storage-alias` line still appears).

4. **I4 — P2 pair-only buffer-write page tracking** (`textureCache.h`,
   `textureCache.cpp`):
   - Added `std::atomic<bool> m_block_alias_seen {false}` set when a pair is associated,
     rejected through the storage-alias redirect, or paired in `SyncAliases`.
   - `OnBufferGpuWrite` now records `m_buffer_write_pages` when `AliasSyncEnabled()` **or**
     `BlockStorageAliasEnabled() && m_block_alias_seen`; `NewerWriteOver` therefore sees
     newer GPU buffer writes to the shared range in pair-only mode. The map is not touched
     before any pair has been seen.

5. **I5 — narrow dirty level/layer mirror sync** (`image.h`, `textureCache.cpp`):
   - New per-image fields `alias_dirty_level_mask` (16 mips), `alias_dirty_layers`
     (4 x uint64 = 256 layers), `alias_dirty_all`.
   - `FindTexture` Storage branch records `desc.view_info` subresources before
     `MarkGpuModified`/`CommitGpuWrite`; `CommitGpuWrite(image, keep_alias_dirty)` keeps
     the recorded mask for the storage path and widens to `alias_dirty_all` for other write
     paths (`CopyImage`, `CopyImageMip` also set `alias_dirty_all` on pair destinations).
   - `PublishImage`: when dirty masks are present, not `alias_dirty_all`, and the download
     transfer has one tile per region, it filters `texture.regions`/`texture.tiles` to
     matching mip/layer tiles, tiles only that subset, and marks the alias with coarse
     per-level byte intervals (at most 16, staying under `MaxBufferRanges = 16`), instead of
     marking the whole image. Dirty state is cleared only when the publisher's stamp is
     `<= m_bindings_begin_stamp` (fully published); in-flight writes keep their mask for
     the next publication. Unknown/empty/all-dirty state keeps the full publication path.
   - `UploadImageRanges`: block images that are pair sides (`block_alias_sync`) with
     multi-level/layer tiled transfers now select `regions`/`tiles` intersecting
     `BufferModifiedRanges()` and detile/upload only those tiles; non-pair/legacy block
     images still return false and take the full `UploadImage` path. This runs only when
     the existing `allow_ranges` condition (`KYTY_GPU_WRITE_RANGES` or
     `KYTY_IMAGE_REFRESH_NARROW`) is enabled; if disabled, full block upload is used.
   - Expected effect: a storage view covering one level and `k` layers publishes/uploads
     those layers' tile slices (plus per-layer gaps from the coarse intervals) instead of
     all 132 layers x 7 levels; worst-case/all-dirty still behaves as before.

### 9.3 Risks and validation still required

- **No build was run.** Compile-ability was reviewed manually (types/includes: `<array>`,
  `<atomic>`, `vk::blockSize` via existing `<vulkan/vulkan_format_traits.hpp>`, existing
  `TileManager::Detile`/`Image::Upload` signatures, `CommitGpuWrite` default argument).
  Build and run the offline tests first.
- **I3 risk:** if the real BC6H block image has DCC/CMASK metadata, `!HasMetadata()` will
  disable pairing. Check smoke logs for `bc-storage-alias` / absence of
  `block-compressed storage image` warnings; if it stops pairing, inspect the block T#
  metadata state before deciding whether an exception is safe.
- **I1 risk:** `PublishPairBeforeRetirement` requires a valid current command buffer and
  `write_stamp <= m_bindings_begin_stamp`; in `TickFrame`/no-command GC contexts pair
  candidates are skipped (not lost), so memory pressure reclaim may delay one or more
  passes. `NewerWriteOver` can also skip a candidate when a newer buffer/image write
  exists; that is intentional to avoid overwriting newer guest bytes. No live ordering
  test has been run.
- **I5 risk:** narrow selection assumes one tile per region for non-volume tiled transfers
  and that `tile.tiled_offset/tiled_size` map to the same guest bytes for both pair sides
  (guaranteed by `BlockStorageAliasPair` for the observed BC6H/raw layout). Any mismatch
  (tail levels, views with multiple levels/layers, pair formed late) falls back to full
  publish/upload; in-flight (`stamp > begin`) publishes keep their mask and re-publish.
  Watch for `image-refresh-narrow verify` differences if enabling
  `KYTY_VERIFY_IMAGE_REFRESH_NARROW=1` (block path sets `narrowed_by_new=false` so the
  existing mip-0 verifier is not invoked for block images).
- **I4 risk:** once any block/raw pair is seen, `OnBufferGpuWrite` tracks 64 KiB pages for
  the rest of the process (same map behavior as global alias sync; possible map growth).
  A buffer write that happened before the pair was first seen is not stamped; this is a
  narrow startup/ordering edge. `PublishImage` itself calls
  `ObtainBuffer(range.address, range.size, true)`, so after a pair is seen the publish also
  stamps the whole image range as a GPU buffer write (bookkeeping/readback protection for
  the whole range remains; only the tiler copies/upload regions are narrowed).
- **Raw-first / prefix-layer pair:** I2 prevents the cross-format copy and creates/pairs a
  block image, but if the first raw image was a smaller prefix array, later larger storage
  requests may create an additional full mirror alongside it; both pair with the block
  image (existing pair semantics). Verify no stale-writer ordering regression in smoke or
  follow up with a single-mirror replacement if observed.

### 9.4 Recommended validation sequence

1. Build; run `git diff --check`; run existing offline image tests
   (`shader_recompiler_compute_tests --image-overlap-only`, `--image-view-only`,
   `--storage-sampled-only`) and add tests for: pair GC/Release reclaim, raw-first block
   request (no cross-format copy), metadata pair rejection, narrow one-layer/one-level
   publish + block refresh.
2. Smoke A/B with `KYTY_DEBUG_ALIAS_LOG=32`, `KYTY_DEBUG_IMAGE_CHURN=1`,
   `KYTY_DEBUG_REFRESH_STATS=1`, `KYTY_DEBUG_IMAGE_DOWNLOADS=1`, plus
   `KYTY_BC_STORAGE_ALIAS=0` control: require 0 `Error`/`Fatal`, no
   `block-compressed storage image` warning, `bc-storage-alias` still logged, no stale
   BC6H/lighting/hair regression, and lower publish/upload bytes for narrow views.
3. If I5 shows any visual or verification difference, disable narrow paths first
   (`KYTY_IMAGE_REFRESH_NARROW` unset / `KYTY_BC_STORAGE_ALIAS` fallback) before touching
   the correctness fixes.
