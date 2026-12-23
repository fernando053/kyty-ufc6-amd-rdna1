# Legal / compliance audit — UFC 6 KytyPS5 AMD RDNA1 package

Scope: factual inventory of the repository and the local extracted runtime payload against the
project's own licensing/notice statements. This document lists what is present, missing,
contradictory or still to verify; it draws no legal conclusions.

- **Audited repository state (2026-12-21 snapshot):** Git HEAD `4753a57` ("ci: initialize PowerShell parser error variable"),
  44 tracked files before the new wrapper/docs, version `v1.3.5-AMD-RDNA1` (`version.txt`). See
  `CHANGELOG.md` and the current-state notes below for changes since this audit (HEAD advanced; the
  source patch and payload were updated on 2026-12-23).
- Audited runtime payload: the gitignored files present in the working folder, which match the
  `PAYLOAD` list in `tools/build-release.py`.
- Not independently audited: the published GitHub Release ZIP asset (not downloaded or hashed in
  this pass), binary code-signature validity, or upstream GitHub availability/reproducibility
  (no network verification done here).
- **Update 2026-12-23 (§10 below):** a final local notice/legal pass re-checked the repository
  files, binary path strings and helper-binary provenance status. §10 supersedes every earlier
  "remaining/pending/verify" list in this document where they differ; earlier sections are kept
  as audit history. Consolidated actions/status are also in `docs/LEGAL-FINAL.md`.

Status legend: **OK (present)** · **GAP** (missing/unclear) · **CONTRADICTION** (statements conflict)
· **VERIFY** (fact to check before/after publication).

## 1. Summary

| Area | Status | Key fact |
|---|---|---|
| GPL-2.0 emulator source | OK + VERIFY | Full 52-file patch tracked (`source/kytyps5-ufc6-rdna1.patch`; 2,718 insertions(+), 209 deletions(-) at the 2026-12-23 state), base/patched commit hashes documented; base/patched trees and submodule pins not hosted here |
| Release binary cleanliness | RESOLVED in §8 + VERIFY | Originally: `kyty_emulator.exe` embedded 214 source-path strings with a local user profile (`C:\Users\<local-user>\...`) while CHANGELOG said no personal/local paths were included. §8 records an in-place overwrite to generic `C:\CI\build\agent...` paths and 0 `C:\Users\` strings; re-verify after any rebuild — see §9 |
| RDNA1 Vulkan layer source | OK (partly resolved) | Complete `rdna1/ufc6_barycentric_layer.cpp` + `.def` + `.json` tracked; SPDX GPL-2.0-only header added (see §8); Khronos Vulkan headers not in repo although notice references `vendor/vulkan-headers`; upstream Apache-2.0 OR MIT texts/copyright lines added to `THIRD_PARTY_NOTICES-Additional.md` §3, header revision used still unrecorded — see §9 |
| Parsectagon overlay | GAP + CONTRADICTION | GPL-2.0 notice + 7-file patch tracked, but overlay full source is not in this repo or the release PAYLOAD; notice claims source is supplied here; binary `version.dll` (0.9.97) and helper binaries are in PAYLOAD; upstream public GPL-2.0 repo confirmed 2026-12-21 and tag `v0.9.97` exists (commit observed, not pinned in repo) — see §9 |
| AMD FidelityFX | MOSTLY RESOLVED + VERIFY | Three AMD DLLs in `fsr/` are byte-identical to upstream FSR SDK v2.4.0 signedbin (Git blob SHA-1 match); upstream `docs/license.md` lists all three signedbin paths under MIT text, though the same file's default section is a binary-only redistribution notice — confirm which terms govern; inventory note appended without changing AMD's text; `3rdpartynotice.md`, framegeneration DLL shipping decision and Git tracking of the license file remain verify — see §9 |
| Winpthreads | RESOLVED (payload + notice) + VERIFY | `ufc6_pthread_original.dll` removed from PAYLOAD (local gitignored copy only); `libwinpthread-1.dll` stays; upstream winpthreads COPYING (MIT + Lockless BSD-3-Clause parts) reproduced in `THIRD_PARTY_NOTICES-Additional.md` §1; shipped DLL's revision/toolchain is not identifiable from the binary — see §9 |
| MSVC runtime DLLs | TERMS LINKED + VERIFY | `msvcp140*.dll` / `vcruntime140*.dll` (14.44.35211.0, Microsoft-signed) in PAYLOAD; redistributable terms summarized and linked (EULA not reproduced) in `THIRD_PARTY_NOTICES-Additional.md` §2; verify licensed Visual Studio build and any notice requirement — see §9 |
| PORTHEON / game patches | GAP + VERIFY | `portheon-patch.json` + 4 memory-patch JSONs tracked with PORTHEON/REA/Kyty credits; no PORTHEON license or permission file in repo |
| Optimized shaders / shader map | PENDING + VERIFY | 45 `.spv` + 45 `.meta` (44 original pairs + third `5429ea1e` interface `f3bbb940ab64083b`; gitignored, in PAYLOAD) describe rewritten PS5 shaders; no shader build sources/scripts tracked; `shader_map.json` has CAS paths/offsets/hashes + base64 metadata; provenance/rights and rebuild path still undocumented (noted in `THIRD_PARTY_NOTICES-Additional.md` §7) — see §9 |
| Game files / DLSS absence | OK (local) | No `eboot.bin`, `.pkg`, `.cas`, firmware, keys, `nvngx_dlss.dll`, `nvngx_dlssg.dll`, Streamline or MFGUnlocker found; `dlss/` is placeholder-only |
| Screenshots / artwork / names | VERIFY + PENDING | 14 UFC 6 gameplay captures under `docs/media/` (+ `docs/media/README.md`), `parsectagon.png`, and "EA SPORTS UFC 6" names in JSON; no permission recorded for game imagery/artwork (noted in `THIRD_PARTY_NOTICES-Additional.md` §8); non-affiliation disclaimers now exist in `README.md` (added after this audit), `README.txt`, `SECURITY.md` and overlay notice — see §9 |

## 2. GPL-2.0 emulator source availability

Present:
- `LICENSE.txt` and `LICENSE-Parsectagon-Overlay.txt` are byte-identical copies of the GNU GPL
  v2 text (338 lines). Both contain only the standard FSF license text; no project-specific
  copyright holder, program name or author line appears in either file.
- `source/kytyps5-ufc6-rdna1.patch` is tracked and, at audit time, applied as a 42-file delta
  (`git apply --stat`: **42 files changed, 1287 insertions(+), 79 deletions(-)**); the current
  patch (2026-12-23) is 52 files, 2,718 insertions(+), 209 deletions(-), SHA-256
  `f8ede35a57db893fa1a5fdc9292f73d2f32e71fe3f50b154e46d129e90af8c29` (the intermediate
  50-file / 2,451-insertion state was `d37fa62f…50d5`). It contains
  41 modified files plus 1 new file (`src/graphics/host_gpu/renderer/pipeline/pipelinePreloadStats.h`) at
  that snapshot (now also `tests/ResourceMaterializationTests.cpp` and `src/loader/gamePatch.cpp`);
  it also modifies existing `ufc6/launcher/{launch.c,launch.h,make_release.py,ui.cpp}` files
  (not new files).
- `source/README.md` documents the upstream base and patched commit:
  - upstream: `https://github.com/Womack1127/KytyPS5-UFC6` commit
    `5a09ff29d6ecac072c028e9270c2e247c8cf3e7e` (v1.3.5-testing3 base);
  - patched tree: commit `afe6e52` per current `source/README.md`
    (the intermediate 50-file tree was `e6f7b413…`; at audit time it was
    `dbe90d01c2ea9e83bb231df9da4ba70b6b73742d`, 42 files, ~1287 insertions;
    current patch stats are in `source/README.md`/`git apply --stat`);
  - rebuild notes and `source/build.ps1` (CMake + Ninja/VS, clang-cl, Qt 6.8.3, Git submodules;
    build date 2026-12-19/21).
- `README.md` repeats the base/patched hashes and states the patch is the full delta against
  upstream.
- `docs/RDNA1-ADAPTATION.diff` was a separate earlier standalone RDNA1 shader-profile delta
  (8 files, +180/-30); it **was removed** (see §8) and only `source/kytyps5-ufc6-rdna1.patch` is
  shipped. No base commit is recorded for the earlier diff.

Flags:
- **VERIFY**: the upstream base commit and its git submodules must remain publicly retrievable
  for the patch to be a usable corresponding-source reference; nothing in this repo pins the
  submodule commits separately (relies on the upstream commit tree).
- **VERIFY**: the patched tree commit `dbe90d01...` (historical snapshot) / current `afe6e52` (intermediate `e6f7b413...`) is cited only as a hash; no branch, tag, fork
  URL or tarball in this repo points to it. Confirm it is publicly reachable or publish it.
- **VERIFY**: reproducibility of the released `kyty_emulator.exe` from the base + patch with
  `source/build.ps1` (toolchain versions are described in `source/README.md`, not machine-locked).
- **GAP**: no SPDX/license header in `rdna1/ufc6_barycentric_layer.cpp`, `source/build.ps1`,
  `jogar.ps1`, `precarregar-cache.ps1` or other scripts; licensing is asserted at repo level by
  `README.md` / `source/README.md` and root `LICENSE.txt`.
- `source/README.md` notes image-release/idle texture-cache changes "ported from upstream PRs
  #2551/#1395"; no separate third-party license/notice is attached to those changes (assumed to
  be upstream-project code, but PR origin is not linked).

### 2.1 Contradiction: local paths embedded in `kyty_emulator.exe`

- At audit time the release payload binary `kyty_emulator.exe` (35,173,376 bytes, gitignored, included via
  `tools/build-release.py` PAYLOAD) contained **214** strings with the absolute build path
  `C:\Users\<local-user>\Desktop\ufc6rel\...` (e.g.
  `<build-root>\src\graphics\...` and
  `...\build\kyty-v135\_deps\opus-src\...`). That build embedded a real local user name/path;
  it was sanitized in place (§8) and later replaced by the current root payload
  `kyty_emulator.exe` = 35,234,816 B, SHA-256
  `217e5461d00e7041244208fb040cc4e2581fbb0dfa868ea006761176f19b835c` (the intermediate rebuilt
  payload was 35,228,160 B, `d05e01c7…`; the intermediate sanitized AMD-PR build was 35,219,968 B,
  `488624ce…`; see `docs/UPSTREAM-AMD-INTEGRATION.md`).
- `CHANGELOG.md` v1.3.5 says "Distribution cleanup: removed ... local machine paths" and
  "No game files, firmware or personal paths are included"; `SECURITY.md` asks reporters to flag
  "packaging mistakes (accidental local paths ...)". The binary contradicts those statements.
- Checked other payload binaries for `C:\Users\`: `UFC6-Launcher.exe` contains 9 wide demo/Public test literals (no personal identity); 0 hits in `ufc6_menu_layer.dll`, `ufc6_menu_config.exe`, `ufc6_menu_icons.exe`, `ufc6_menu_restart.exe`, `version.dll`, `winmm.dll`, `rdna1/ufc6_barycentric_layer.dll`, `ufc6_pthread_original.dll`.
  `ufc6_menu_restart.exe` contains the PDB name `ufc6_menu_restart.pdb` (not a user path).
- Checked tracked text/script/config files: no personal paths found; `source/build.ps1` contains
  only standard Visual Studio BuildTools paths (`C:\Program Files (x86)\Microsoft Visual
  Studio\2022\BuildTools\...`).

## 3. RDNA1 Vulkan layer source

- Full source is tracked: `rdna1/ufc6_barycentric_layer.cpp` (1,759 lines),
  `rdna1/ufc6_barycentric_layer.def`, `rdna1/ufc6_barycentric_layer.json`. The DLL
  (`rdna1/ufc6_barycentric_layer.dll`) is gitignored and included in the release PAYLOAD.
- The `.cpp` header contains a build command referencing external Vulkan headers
  (`-I<vulkan-headers>/include`), and the file includes `<vulkan/vulkan.h>` and
  `<vulkan/vk_layer.h>`. The Khronos Vulkan-Headers themselves are not in this repo.
- ~~**GAP**: the `.cpp` has no SPDX/license/copyright header~~ — resolved in §8 (`SPDX-License-Identifier:
  GPL-2.0-only` + neutral project note added). No separate notice for Khronos
  Vulkan-Headers is in this repo even though `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md`
  describes `vendor/vulkan-headers` (Apache-2.0/MIT, header revision 368) — that directory is
  absent here. Verify whether the compiled DLL or its source distribution triggers a notice
  obligation for the Vulkan headers, and add the notice if applicable (tracked in
  `THIRD_PARTY_NOTICES-Additional.md` §3 and §8).
- Layer manifest `rdna1/ufc6_barycentric_layer.json` (layer name `VK_LAYER_UFC6_barycentric`) is
  tracked; the DLL is loaded via `VK_LAYER_PATH` set by `jogar.ps1`/`precarregar-cache.ps1`.

## 4. Third-party components and notices

### 4.1 Parsectagon overlay (thyaguster, GPL-2.0)

Present:
- `LICENSE-Parsectagon-Overlay.txt` is the GPL-2.0 text (identical to `LICENSE.txt`).
- `CHANGES-Parsectagon-Overlay.txt`: "Parsectagon overlay 0.9.97 by thyaguster (GPL-2.0),
  https://github.com/thyaguster/ufc6-parsectagon-overlay", rebuilt 2026-12-09 with listed
  changes; "All other files are his, unchanged."
- `parsectagon-overlay-kyty-changes.patch`: 7-file diff (+75/-12) touching
  `src/engine_compat.h`, `src/overlay_bootstrap.h`, `src/photo_cage.h`, `src/photo_mode.c`,
  `src/progression_notice.c`, `src/quit_menu.c`, `src/replay_controls.c`.
- `parsectagon.png` (6,574 bytes) is in the release PAYLOAD; the notice says lobby artwork comes
  from the companion Parsectagon lobby project.
- The payload contains `version.dll` (1,705,984 bytes), whose strings include
  `Overlay build 0.9.97.` and Parsectagon overlay/preset messages.

Flags:
- **CONTRADICTION/GAP**: `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` says the overlay
  installer, overlay, controller hooks and verification fixtures "are supplied as source in
  this repository and in the full release ZIP". The lightweight repo contains only the 7-file
  diff, and `tools/build-release.py` PAYLOAD includes only `parsectagon-overlay-kyty-changes.patch`
  and `parsectagon.png` (no overlay `src/` tree). The GPL-2.0 overlay source is therefore not
  supplied in this repo/ZIP; it relies on the public upstream project being available.
- **GAP**: the exact upstream commit/tag for overlay `0.9.97` is not recorded (only the version
  number and repo URL), and patch applicability to that upstream snapshot is not documented.
- **GAP**: `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` is copied from the overlay project and
  references paths not present in this repo: `LICENSE`, `vendor/vulkan-headers/...`,
  `vendor/xbox-icons/...`, `runtime-licenses/`, `src/assets/...`, `patcher_core.py`; it also
  mentions CPython/PyInstaller bundling and Kenney Input Prompts (CC0) artwork. Verify whether
  any of those components are compiled into the binaries actually shipped here (especially
  `ufc6_menu_config.exe`, a .NET assembly with strings `UFC6OverlaySetup`,
  `UFC 6 Parsectagon Overlay Updates`, `BuildParsectagonTab`), and whether their notices are
  distributed in the release ZIP.
- **GAP**: helper binaries in the release PAYLOAD are not covered by tracked source or by the
  emulator patch: `ufc6_menu_layer.dll`, `ufc6_menu_config.exe`, `ufc6_menu_icons.exe`,
  `ufc6_menu_restart.exe`, `winmm.dll`, `version.dll` (only `ufc6_menu_layer.json` and the
  overlay diff are tracked). Confirm where each helper's source lives (upstream Womack base,
  overlay project, or elsewhere), its license, and that corresponding source/notices are
  available. `README.md` lists these only as "Helpers".
- **VERIFY**: `parsectagon.png` (companion lobby artwork) has no separate license/permission
  statement in this repo beyond the GPL-2.0 overlay notice; confirm the artwork's license.

### 4.2 AMD FidelityFX runtime (`fsr/`)

Present:
- `fsr/amd_fidelityfx_loader_vk.dll` (39,184 B), `fsr/amd_fidelityfx_upscaler_vk.dll`
  (36,135,696 B), `fsr/amd_fidelityfx_framegeneration_vk.dll` (36,806,928 B); AMD strings and
  FidelityFX version/driver notification imports are present. `fsr/` is gitignored and included
  in the release PAYLOAD; `fsr/LICENSE-AMD-FidelityFX.txt` is inside the gitignored `fsr/`
  folder (untracked in Git; ships only via `PAYLOAD` — corrected in §9).
- `fsr/LICENSE-AMD-FidelityFX.txt` is an MIT-style permission notice ("Copyright (C) 2024
  Advanced Micro Devices, Inc.") whose header says:
  `amd_fidelityfx_loader_vk.dll 1.0.2, amd_fidelityfx_upscaler_vk.dll 4.1.2), signed by Advanced
  Micro Devices, unmodified. Used for PS5 Pro + FSR.`

Flags:
- **VERIFY**: the license header lists only the loader and upscaler, not
  `amd_fidelityfx_framegeneration_vk.dll` (which is shipped in the same folder and PAYLOAD);
  confirm the MIT notice covers all three DLLs and whether the full AMD FidelityFX SDK license /
  third-party notices file should also be included.
- **VERIFY**: version labels differ across files at audit time: license header says loader 1.0.2 / upscaler
  4.1.2; the then-`README.md` said "AMD FidelityFX SDK 2.4.0 Vulkan runtime (FSR 3.1.6 + 2.3.4)";
  the then-`README.txt` said "AMD FidelityFX (FSR SDK 2.4.0)"; `CHANGELOG.md` says "AMD FidelityFX SDK
  runtime". Current `README.md`/`README.txt` describe `fsr/` as the AMD FidelityFX runtime and point
  to `fsr/LICENSE-AMD-FidelityFX.txt`. Check actual DLL file versions and align notices/docs.
- **VERIFY**: `amd_fidelityfx_framegeneration_vk.dll` is distributed even though `README.md`
  says FSR frame generation was "tested and reverted — not viable on this GPU" and
  `KNOWN_ISSUES.md` says FSR frame generation is disabled. Confirm whether the DLL is needed by
  the shipped configuration and whether its inclusion is intentional.

### 4.3 Winpthreads and MSVC runtime DLLs

Present in the release PAYLOAD (all gitignored in the lightweight repo):
- `ufc6_pthread_original.dll` (90,084 B; strings include
  `GCC: (MinGW-W64 x86_64-posix-seh, built by Brecht Sanders) 10.2.0`, `Mingw-w64 runtime
  failure`, `libgcc_s_dw2-1.dll`), `libwinpthread-1.dll`, `msvcp140.dll`,
  `msvcp140_atomic_wait.dll`, `msvcp140_codecvt_ids.dll`, `vcruntime140.dll`,
  `vcruntime140_1.dll`.

Flags:
- **CONTRADICTION**: `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` states: "The original
  winpthreads DLL is not distributed. Setup verifies the user's installed original, preserves
  its bytes under `ufc6_pthread_original.dll`, and restores it on uninstall." However
  `tools/build-release.py` includes `ufc6_pthread_original.dll` in the Release ZIP PAYLOAD, and
  the file is present in the working folder as a third-party MinGW-w64 build. Resolve whether
  that file should ship, or correct the notice/build script.
- **GAP**: no winpthreads / mingw-w64 license or notice text in the repo (for either
  `libwinpthread-1.dll` or `ufc6_pthread_original.dll`). Confirm applicable license and include
  notice as required.
- **VERIFY**: Microsoft Visual C++ runtime DLLs are redistributed in the PAYLOAD with no
  Microsoft license/redistribution notice in the repo; verify the Visual Studio redistributable
  terms and whether a notice is required for this bundle.

### 4.4 PORTHEON and game memory-patch JSONs

Present:
- `portheon-patch.json` (8,970 B; `name: PORTHEON`, `id: PPSA23566`, `version: 01.006.000`,
  `credits: ["PORTHEON"]`, 34 memory-patch mods with `offset`/`off`/`on` byte pairs).
- `ufc6-visual-01.004.json` and `ufc6-visual-01.004.performance.json` (21 mods each;
  `name: EA SPORTS UFC 6`, `version: 01.004.000`, credits
  `REA/Ghidra + portheon 01.006 analog ports (01.004 byte-verified)`).
- `ufc6-cheats-01.004.json` (4 mods, credits `Kyty 2P session`) and
  `ufc6-perf-01.004.json` (2 mods, credits `Kyty 2P session`).
- At audit time `README.txt` was the upstream launcher help (then 113 lines); the current
  `README.txt` is the 117-line community-build overview (PPSA23566 01.004.000, AMD RDNA1) and
  matches the package scope; no stale upstream 01.006/DLSS/Trinity help text remains. The
  historical audit credit quotes below (PS5 Pro DLSS patches, two fight cheats, "holds no game
  code") referred to that older README.txt; current `README.txt` credits Womack1127/KytyPS5-UFC6,
  PORTHEON by XAndromedaXR, Gabo-111, thyaguster and AMD FidelityFX (lines ~108-112), and carries
  the non-affiliation disclaimer at lines 4-7. `shader_map.json` contains no raw game code, only
  layout/digests/metadata.

Flags:
- **GAP**: no license, permission or notice file for PORTHEON's `portheon-patch.json` or for
  the derived 01.004 memory-patch JSONs / fight-cheat addresses in this repo. Confirm
  redistribution permission/license.
- **VERIFY**: the JSONs contain byte-level patches for `eboot.bin` offsets derived from
  reverse engineering of the game executable and from the two-player patch research. Review
  with the project's own distribution criteria; no legal conclusion is made here.
- **VERIFY**: `ufc6-cheats-01.004.json` is present in the repo/PAYLOAD (cheat mods); confirm it
  is intentionally shipped and covered by docs/notices. `KNOWN_ISSUES.md` notes it patches only
  01.004.000 RVAs.

### 4.5 Optimized shaders and `shader_map.json`

Present:
- `shaders/`: at audit time 44 `.spv` + 44 `.meta` files in the local payload (gitignored; included in
  PAYLOAD); now 45 pairs (44 original + third `5429ea1e` interface `f3bbb940ab64083b`). `.meta` comments describe them as rewrites of PS5 shaders, e.g.
  `# PS5 original is native wave32 ...` and
  `# REWRITE: 64x1x1 wave-size agnostic (removes 4x128 const arrays, swz[4], 3044-line main, ...)`.
  `README.md` at audit time said "44 optimized SPIR-V + `.meta` pairs for 64-lane waves"; it now says
  45 pairs (44 original + third interface).
- `shader_map.json` (2,023,648 B, gitignored and included in the release PAYLOAD): `format_version` 1,
  `journal_version` 10; 1,393 `blobs` entries with game CAS paths
  (`Data/Ps5/superbundlelayout/ufc_installpackage_*/cas_*.cas`), offsets, sizes and segment
  ranges; 1,774 `records` with shader hashes, code digests/sizes, stage/wave size and a
  `meta_b64` metadata field. No raw executable or shader code bytes were found in the JSON
  schema (only references/digests/sizes and base64 metadata), consistent with `README.txt`'s
  "holds no game code", but it does contain game file layout/hashes.

Flags:
- **VERIFY**: provenance/rights for redistributing modified SPIR-V shader binaries derived from
  the game's shaders; no shader source, rewrite scripts or build tooling for `shaders/` are
  tracked in Git (`source/README.md` only mentions glslang as optional for shader tooling).
  Confirm corresponding source/rebuild path and rights.
- **VERIFY**: `shader_map.json` content (game CAS paths/offsets/hashes and base64 metadata)
  should be reviewed under the same criteria; confirm it includes no game code/bytes and that
  shipping it is intended.

## 5. Game files, DLSS and other third-party content

Verified absent from the working folder (search excluding `.git`/`.crush`):
- No `eboot.bin`, `.pkg`, `.cas`, firmware, keys or other PPSA23566 game dump files.
  `game-dir.txt` is gitignored and absent.
- `dlss/` contains only `PUT nvngx_dlss.dll HERE.txt` (placeholder text describing optional
  user-supplied NVIDIA DLSS/Streamline files). No `nvngx_dlss.dll`, `nvngx_dlssg.dll`,
  `sl.*.dll`, `NvLowLatencyVk.dll` or `MFGUnlocker.dll` found anywhere.
- `tools/build-release.py` PAYLOAD includes the `dlss` directory, i.e. only that placeholder
  file ships. No NVIDIA binaries are in the PAYLOAD list.
- `README.md` ("Not included / not enabled: game dumps or firmware, NVIDIA `nvngx_dlss.dll`...")
  and `SECURITY.md` match these findings for the local payload. The GitHub Release asset itself
  was not downloaded/verified in this pass (**VERIFY** after publication).

Other content flags:
- `docs/media/` contains 14 tracked WebP images plus `docs/media/README.md` (see §10 and
  `THIRD_PARTY_NOTICES-Additional.md` §8 for the file list) showing UFC 6 gameplay/settings/
  cinematics/captures, and they are included in the release ZIP via `git ls-files`. These are
  game imagery (not game binaries); confirm permission/fair-use position and any attribution.
- JSON `name` fields use "EA SPORTS UFC 6" and "PORTHEON"; `README.txt`, `README.md`,
  `SECURITY.md` and `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` include non-affiliation
  statements for EA/Sony/PORTHEON/KytyPS5/Microsoft. Review trademark usage in release/README
  text if needed.
- `README.txt` is now the 117-line community-build overview (PPSA23566 01.004.000, AMD RDNA1) and
  matches the package scope; no stale upstream 01.006/DLSS/PS5 Pro/Cheats help text remains (this
  was the older upstream launcher help at audit time).

## 6. Build/distribution mechanics relevant to compliance

- `tools/build-release.py` builds the Release ZIP from `git ls-files` (tracked files) plus the
  hard-coded `PAYLOAD` list (`UFC6-Launcher.exe`, `kyty_emulator.exe`, `ufc6_menu_*.exe`,
  `ufc6_menu_layer.dll/json`, `ufc6_pthread_original.dll`, `version.dll`, `winmm.dll`,
  `libwinpthread-1.dll`, MSVC runtime DLLs, `parsectagon-overlay-kyty-changes.patch`,
  `parsectagon.png`, `shader_map.json`, `shaders`, `fsr`, `dlss`,
  `rdna1/ufc6_barycentric_layer.dll`). It writes `dist/kyty-ufc6-amd-rdna1-v1.3.5-AMD-RDNA1.zip`
  and `dist/SHA256SUMS.txt`.
- **VERIFY/PENDING**: `tools/build-release.py` uses `git ls-files`, so the new untracked files
  from this task (`Iniciar-UFC6-AMD.cmd`, `docs/UX-GUIDE.md`, `docs/LEGAL-AUDIT.md`) will not be
  in a Release ZIP until they are committed and the ZIP is rebuilt. (No commit/push was done in
  this task.)
- **VERIFY**: `.gitignore` excludes the release payload from Git (`/kyty_emulator.exe`, `/*.dll`,
  `/fsr/`, `/shaders/`, `/dlss/`, `/UFC6-Launcher.exe`, `/ufc6_menu_*`, `/shader_map.json`,
  `/parsectagon.png`, `/rdna1/*.dll`, `/dist/`); confirm the public Git repo does not track any
  payload binaries (currently 44 tracked files, none of the listed binaries).
- `CHANGELOG.md` says "Release ZIP/sha256 refreshed with the new files" (Unreleased section);
  confirm the actual Release asset is refreshed after any source/license changes.

## 7. Pending items to verify before/after publication

Before the next publication:
1. Rebuild `kyty_emulator.exe` from a neutral build path (or strip debug/source path strings) to
   remove the embedded local user profile path, then regenerate the Release ZIP and SHA-256.
2. Confirm upstream base `5a09ff29...` and its submodules remain public; publish or provide a
   link/tarball for the patched tree (current `source/README.md`: `afe6e52`; intermediate
   `e6f7b413...`; snapshot was `dbe90d01...`); verify `git apply` + `source/build.ps1` reproduce
   the release binary.
3. Resolve the Parsectagon notice mismatch: correct `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md`
   paths/claims, pin upstream overlay commit/tag for 0.9.97, make full overlay source available
   (or point to it clearly in repo and Release ZIP), and verify source/license coverage for
   `version.dll`, `winmm.dll`, `ufc6_menu_layer.dll`, `ufc6_menu_config.exe`,
   `ufc6_menu_icons.exe`, `ufc6_menu_restart.exe`. Confirm artwork license for `parsectagon.png`.
4. Verify all three FSR DLL versions and confirm the AMD MIT license text covers
   `amd_fidelityfx_framegeneration_vk.dll`; align README/CHANGELOG/license-header version labels
   and include any additional AMD notice required.
5. Resolve the winpthreads contradiction (`ufc6_pthread_original.dll` in Release PAYLOAD vs
   "not distributed" notice); include applicable winpthreads/mingw-w64 license notice; verify
   MSVC runtime redistribution rights/notice.
6. Obtain/record permission or license for `portheon-patch.json` and derived 01.004 memory-patch
   data; review shader SPIR-V provenance/rights and `shader_map.json` contents; review the
   cheat JSON, screenshots, and use of "EA SPORTS UFC 6"/PORTHEON names.
7. Add a license/SPDX header to `rdna1/ufc6_barycentric_layer.cpp` (optional but consistent with
   GPL-2.0 project code) and confirm Khronos Vulkan-Headers notice requirements for the layer.
8. Commit the new wrapper/docs, rebuild the Release ZIP, update `SHA256SUMS.txt` and release
   notes, and confirm Release assets contain no game files/DLSS and no personal paths.

After publication:
- Download and inspect the actual Release ZIP and `SHA256SUMS.txt` (verify contents match this
  audit, the binary build-path issue is fixed, and all new license/notice text is included).
- Re-check upstream links/commit availability and any external source pointers used for GPL
  compliance; update this audit's facts if files or licenses change.

## Follow-up resolutions (2026-12-21, applied after this audit)

- **Local paths in `kyty_emulator.exe` — RESOLVED:** all 214 embedded source/build path strings were overwritten in-place (equal length) with generic `C:\CI\build\agent...`; binary size unchanged, no original user-name or game-path strings remain. Re-verify hashes when rebuilding from source; source builds may embed builder paths unless stripped.
- **Winpthreads contradiction — RESOLVED:** `ufc6_pthread_original.dll` was removed from `tools/build-release.py` PAYLOAD and from the Release ZIP; `libwinpthread-1.dll` stays as the normal MinGW runtime dependency (add its license text before redistribution if required).
- **AMD FidelityFX wording — IMPROVED:** README now avoids claiming a single SDK version, lists loader/upscaler/framegeneration and points to `fsr/LICENSE-AMD-FidelityFX.txt`; the shipped license text does not mention framegeneration separately — verify with AMD before commercial redistribution.
- **Stale RDNA1 diff — RESOLVED:** `docs/RDNA1-ADAPTATION.diff` removed; README/roadmap point to `source/kytyps5-ufc6-rdna1.patch` + `rdna1/ufc6_barycentric_layer.cpp`.
- **Reproducibility — VERIFIED:** `source/BUILD-VERIFICATION.md` records clean patch apply to upstream `5a09ff2`, exact tree match, and successful clean emulator build (clang-cl/Ninja). `source/build.ps1` fixed to import vcvars and make Qt optional.
- **Still pending:** Parsectagon overlay full source is upstream `thyaguster/ufc6-parsectagon-overlay` (linked in README) not mirrored here; compiled helper binaries notices; PORTHEON/community patch licensing/permission; Vulkan-Headers/Microsoft runtime notices; SPIR-V build scripts for `shaders/`; launcher fork `E:\Games` defaults (non-personal) and Qt launcher rebuild. (Superseded/extended by §8 below.)

## 8. Resolved / remaining (updated 2026-12-21, notices pass)

This section supersedes the "Still pending" line of the follow-up above where they differ and
points to the new root notice file `THIRD_PARTY_NOTICES-Additional.md`.

### Resolved / verified in this pass

- **Sanitized release binary (audit-time snapshot):** `kyty_emulator.exe` (35,173,376 bytes, same size after the
  in-place overwrite) then had **0** `C:\Users\` strings; the former build paths read
  `C:\CI\build\agent____________\...` (generic CI-style path). Re-check after any rebuild:
  source builds can re-embed builder paths unless stripped. Current root payload (2026-12-23):
  35,234,816 B, SHA-256 `217e5461d00e7041244208fb040cc4e2581fbb0dfa868ea006761176f19b835c`
  (intermediate rebuilt payload: 35,228,160 B, `d05e01c7…`; intermediate sanitized AMD-PR build:
  35,219,968 B, `488624ce…`); current `UFC6-Launcher.exe`: 516,608 B, SHA-256
  `7a217b99f1dcb93e0ebb5872bf4651f65c9344841b5f9d4932407242191ad853`.
- **Winpthreads payload contradiction:** `ufc6_pthread_original.dll` is no longer in
  `tools/build-release.py` `PAYLOAD` (so it is not in the rebuilt Release ZIP), matching the
  "not distributed" notice wording. `libwinpthread-1.dll` remains as the shipped MinGW-w64
  runtime dependency (referenced by `kyty_emulator.exe` and `ufc6_menu_config.exe`). The old
  gitignored `ufc6_pthread_original.dll` file still exists in this working folder only; it is
  untracked and not part of the payload list.
- **GPL source reproducibility:** `source/BUILD-VERIFICATION.md` records a clean
  `git apply` of `source/kytyps5-ufc6-rdna1.patch` on public upstream
  `Womack1127/KytyPS5-UFC6` commit `5a09ff29d6ecac072c028e9270c2e247c8cf3e7e`, producing a tree
  identical to the then-patched commit `dbe90d01c2ea9e83bb231df9da4ba70b6b73742d` (current
  `source/README.md`: current `afe6e52`; intermediate `e6f7b413995362b7dace9700a588ff83a7cd2ee8`), plus a successful
  clean `kyty_emulator` build with clang-cl/Ninja (launcher disabled). `ufc6/launcher` built
  separately with MSVC `cl`; the Qt launcher target was not built (Qt 6.8 not installed).
- **Stale diff removed:** `docs/RDNA1-ADAPTATION.diff` deleted; README/roadmap/source docs now
  point to `source/kytyps5-ufc6-rdna1.patch` + `rdna1/ufc6_barycentric_layer.cpp`.
- **Layer license header:** `rdna1/ufc6_barycentric_layer.cpp` now starts with
  `// SPDX-License-Identifier: GPL-2.0-only` and a short ownership-neutral project note
  (comment-only change, no code change).
- **Additional notices file created:** root `THIRD_PARTY_NOTICES-Additional.md` covers the
  shipped MinGW-w64 winpthreads DLL (`libwinpthread-1.dll`; notes `ufc6_pthread_original.dll`
  is no longer distributed), the Microsoft Visual C++ runtime DLLs (`msvcp140*.dll`,
  `vcruntime140*.dll`, subject to Microsoft's redistributable terms), the Khronos
  Vulkan-Headers used to compile the layer (Apache-2.0/MIT; headers not bundled), the
  Parsectagon upstream repository link with the note that the full overlay source is not
  mirrored here, and the statement that game files and DLSS binaries are not included. It
  links to upstream/Microsoft terms and states what still must be verified/added; it does not
  fabricate license text.

### Remaining items (not resolved by this pass)

- **License/notice text to verify and add:**
  - MinGW-w64 winpthreads (`libwinpthread-1.dll`): confirm the applicable upstream license
    and add the required license/notice text (`THIRD_PARTY_NOTICES-Additional.md` §1).
  - Microsoft Visual C++ runtime DLLs: verify redistribution under Microsoft's terms and add
    the required Microsoft notice/license text (`THIRD_PARTY_NOTICES-Additional.md` §2).
  - Khronos Vulkan-Headers: confirm whether a notice is required for the compiled layer DLL;
    if so, add the upstream Apache-2.0/MIT text and record the header revision
    (`THIRD_PARTY_NOTICES-Additional.md` §3).
- **AMD FidelityFX (`fsr/`):** `fsr/LICENSE-AMD-FidelityFX.txt` names only loader 1.0.2 and
  upscaler 4.1.2 while `amd_fidelityfx_framegeneration_vk.dll` is also shipped (documented
  as disabled/not used). Confirm the MIT text covers the framegeneration DLL, decide whether
  it should ship, and align version labels across README/CHANGELOG/license header.
- **Parsectagon overlay:** full source remains upstream only
  (`https://github.com/thyaguster/ufc6-parsectagon-overlay`), not mirrored in this repo or the
  ZIP; the upstream commit/tag for 0.9.97 is not pinned; the upstream-copied notice references
  paths absent here (`LICENSE`, `vendor/...`, `runtime-licenses/`); source/license coverage
  for the compiled helper binaries (`version.dll`, `winmm.dll`, `ufc6_menu_layer.dll`,
  `ufc6_menu_config.exe`, `ufc6_menu_icons.exe`, `ufc6_menu_restart.exe`) is unverified;
  artwork permission for `parsectagon.png` is unverified.
- **PORTHEON / community patch data:** permission/license for `portheon-patch.json` and the
  derived 01.004 memory-patch JSONs; provenance/rights and rebuild scripts for `shaders/`
  SPIR-V; review of `shader_map.json`, `ufc6-cheats-01.004.json`, screenshots and use of
  "EA SPORTS UFC 6"/PORTHEON names.
- **Launcher/build gaps:** `E:\Games\...` defaults introduced by the launcher patch, Qt 6.8
  launcher target not rebuilt/verified; `README.txt` no longer describes upstream features
  not present in this package (fixed after the audit).
- **Release mechanics:** `THIRD_PARTY_NOTICES-Additional.md` and the edits to
  `docs/LEGAL-AUDIT.md` / `rdna1/ufc6_barycentric_layer.cpp` are uncommitted working-tree
  changes; because `tools/build-release.py` uses `git ls-files`, the new notices file enters
  the Release ZIP only after commit. Then rebuild the ZIP, refresh `SHA256SUMS.txt` and
  release notes, and verify the published asset (no game files/DLSS, no personal paths,
  notice files present).

## 9. Notices completion pass (updated 2026-12-21, network-verified upstream terms)

This section supersedes §8 and the summary table where they differ. Upstream sources were
consulted over the network on 2026-12-21 (MinGW-w64 winpthreads `COPYING`; Khronos
Vulkan-Headers `LICENSE.md`, `LICENSES/*`, header files; Microsoft Learn Visual Studio 2022
redistribution page and the Visual Studio License Directory; AMD FidelityFX-SDK `v2.4.0`
`docs/license.md`, `3rdpartynotice.md`, signedbin blob IDs and release notes; GitHub API for
`thyaguster/ufc6-parsectagon-overlay` repo metadata, tags and releases). This remains a
factual inventory, not legal clearance; verify items below are still open.

### Resolved / verified in this pass

- **Winpthreads license text added:** the upstream winpthreads `COPYING` (MIT-style notice
  `Copyright (c) 2011 mingw-w64 project`, plus a BSD-3-Clause notice for parts derived from
  Lockless Inc. `(C) 2010 Lockless Inc.`) is reproduced in
  `THIRD_PARTY_NOTICES-Additional.md` §1. Note the top-level mingw-w64 `COPYING` (ZPL 2.1)
  is not the winpthreads license; winpthreads has its own `COPYING`. The shipped
  `libwinpthread-1.dll` (236,544 B) is unsigned, has no version resource and no compiler
  identification string, so its exact revision/toolchain cannot be determined from the
  binary (the removed `ufc6_pthread_original.dll` had shown GCC 10.2.0 built by Brecht
  Sanders). Provenance/revision remains **VERIFY**.
- **Microsoft VC++ runtime terms linked and summarized:** the five DLLs are
  FileVersion/ProductVersion `14.44.35211.0`, Company `Microsoft Corporation`, with `Valid`
  Authenticode signatures (`Microsoft Windows` for four; `Microsoft Windows Software
  Compatibility Publisher` for `msvcp140_atomic_wait.dll`). `THIRD_PARTY_NOTICES-Additional.md`
  §2 now summarizes the Microsoft Learn "Distributable Code for Visual Studio 2022" rules
  for `VC\redist` (unmodified copies with your program, no modification, `debug_nonredist`
  excluded, limited to licensed Visual Studio users) and links the applicable "Microsoft
  Visual C++ Runtime 2015-2022 Software" EULA at
  https://visualstudio.microsoft.com/vs2022-cruntime/ (via
  https://visualstudio.microsoft.com/license-terms/). The EULA is not reproduced. Verify
  licensed-toolchain provenance and any notice requirement remains **VERIFY**.
- **Khronos Vulkan-Headers license identified and texts added:** upstream `LICENSE.md`
  (`Copyright 2015-2026 The Khronos Group Inc.`) states files are `Apache-2.0` or `MIT` and
  that MIT files also fall under Apache-2.0, e.g. `SPDX-License-Identifier: Apache-2.0 OR
  MIT` (`vulkan.h`: Khronos 2015-2026; `vk_layer.h`: Khronos/Valve/LunarG 2015-2023). Full
  upstream `LICENSES/Apache-2.0.txt` and `LICENSES/MIT.txt` texts are reproduced in
  `THIRD_PARTY_NOTICES-Additional.md` §3. The headers are still not redistributed (only the
  compiled `rdna1/ufc6_barycentric_layer.dll` ships); whether a notice obligation applies
  to the compiled DLL, and the header revision used to build it, remain **VERIFY**.
- **AMD FidelityFX coverage resolved to upstream v2.4.0:** all three local DLLs have Git blob
  SHA-1 values identical to the GitHub API blob IDs for
  `Kits/FidelityFX/signedbin/amd_fidelityfx_{loader,upscaler,framegeneration}_vk.dll` at
  tag `v2.4.0` of `GPUOpen-LibrariesAndSDKs/FidelityFX-SDK` (release published 2026-10-28),
  i.e. byte-identical copies; file versions are loader 1.0.2.4555, upscaler 4.1.2.4555,
  framegeneration 4.0.2.4555, all Authenticode `Valid` by AMD. Upstream `docs/license.md` at
  `v2.4.0` explicitly lists those three signedbin DLLs in its second section's MIT-license
  file list (`Copyright (C) Advanced Micro Devices, Inc.`), so that MIT text is the license
  AMD's document lists for those paths. However, the same document's default first section
  ("The following license applies to all files except as noted below.") is a stricter
  binary-form-only redistribution license (no reverse engineering/decompilation/disassembly;
  reproduce copyright, permission and disclaimers; US$10 liability cap), and the second
  section is headed "These source files" while listing signed binaries — so which terms
  govern the DLLs should be confirmed, not assumed. A factual inventory note was appended to
  `fsr/LICENSE-AMD-FidelityFX.txt` (below a clear end-of-notice marker; AMD's text unchanged)
  naming framegeneration 4.0.2 and the upstream match;
  `THIRD_PARTY_NOTICES-Additional.md` §5 records sizes, versions, hashes, links, the
  binary-redistribution text/`3rdpartynotice.md`, GPUOpen's DLL content descriptions
  (upscaler 4.1.2 also provides FSR 3.1.6/2.3.4; framegeneration 4.0.2 also provides FG
  Swapchain 4.0.0 and FG 3.1.6/Swapchain 3.1.7; loader has no effect code and its 1.0.2
  version is from the binary) and the remaining verify items (framegeneration DLL shipping
  decision, version labels).
- **Correction — `fsr/LICENSE-AMD-FidelityFX.txt` is not tracked in Git:** rule `/fsr/` in
  `.gitignore` ignores the whole folder, so the license file is untracked (contrary to §4.2)
  and appears only in the Release ZIP because `tools/build-release.py` walks `fsr` from
  `PAYLOAD`. Consider changing the ignore rule to `/fsr/*.dll` so the notice is tracked in
  Git.
- **Parsectagon upstream link/revision:** the upstream repository is public and GitHub
  reports its license as GPL-2.0. A tag `v0.9.97` exists at commit
  `6a63c4b12afcecded3fbce03427c117afcd7847f` (observed via GitHub API 2026-12-21; release
  `v0.9.97` published 2026-12-07). This revision is **not pinned in this repository**, was
  not checked for clean applicability of `parsectagon-overlay-kyty-changes.patch`, and the
  full overlay source is still not mirrored here. Upstream `v0.9.98` release notes credit the
  KytyPS5-UFC6 project for the launcher-switch integration and Fight speed shortcut changes.
  `THIRD_PARTY_NOTICES-Additional.md` §4 records these facts and the remaining verification
  items.
- **PORTHEON / community patch JSONs, SPIR-V shaders, screenshots documented as pending:**
  `THIRD_PARTY_NOTICES-Additional.md` §6 (PORTHEON/REA/Kyty memory-patch JSONs — no
  license/permission found; keep pending), §7 (45 `.spv`/`.meta` — 44 original + third 5429
  interface — + `shader_map.json` — no
  shader sources/build scripts/license; provenance pending) and §8 (14 `docs/media/*.webp`
  UFC 6 gameplay captures and `parsectagon.png` — no permission recorded; not covered by
  GPL-2.0; naming/trademark review pending) now record these items without inventing terms.
- **Correction — disclaimers:** at audit time `README.md` did not contain a non-affiliation
  statement (`README.txt`, `SECURITY.md`, `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` did);
  `README.md` now contains non-affiliation/demo-media disclaimers (added after this audit;
  lines 14-16 and 118-122), so `README.md`, `README.txt`, `SECURITY.md` and the overlay notice
  all carry them.

### Remaining items (not resolved by this pass)

- **Winpthreads:** record which MinGW-w64/winpthreads build supplied `libwinpthread-1.dll`
  and confirm it is unmodified; keep the added license text with the package.
- **Microsoft VC++ runtime:** verify the package maintainer's Visual Studio licensing basis
  for redistributing the five DLLs from `VC\redist`, confirm the files are unmodified, and
  confirm whether any notice beyond the EULA is required (EULA not reproduced here).
- **Khronos Vulkan-Headers:** record the header revision used to build
  `rdna1/ufc6_barycentric_layer.dll`, confirm which offered license (Apache-2.0 or MIT) was
  relied on given the GPL-2.0-only layer source, and decide whether the compiled DLL
  triggers a notice obligation.
- **AMD FidelityFX:** confirm whether the upstream binary-redistribution text and/or
  `3rdpartynotice.md` must accompany the three signed DLLs; confirm the copyright-line/year
  difference between the tracked notice (`© 2024`) and upstream `docs/license.md`; decide
  whether `amd_fidelityfx_framegeneration_vk.dll` should keep shipping while frame
  generation is disabled; align README/CHANGELOG/license-header version labels and consider
  tracking `fsr/LICENSE-AMD-FidelityFX.txt` in Git.
- **Parsectagon overlay:** full source remains upstream only, not mirrored in this repo or
  the ZIP; pin and document the exact upstream revision (tag `v0.9.97` observed at
  `6a63c4b1...`, applicability untested); correct the upstream-copied notice's paths/claims;
  verify source/license coverage for the compiled helper binaries (`version.dll`, `winmm.dll`,
  `ufc6_menu_layer.dll`, `ufc6_menu_config.exe`, `ufc6_menu_icons.exe`,
  `ufc6_menu_restart.exe`); verify artwork permission for `parsectagon.png`.
- **PORTHEON / community patch data:** permission/license for `portheon-patch.json` and the
  derived 01.004 memory-patch JSONs; review of `ufc6-cheats-01.004.json`.
- **Shaders and shader map:** provenance/rights and rebuild scripts/sources for `shaders/`
  SPIR-V; review of `shader_map.json` (game CAS paths/offsets/hashes/metadata).
- **Screenshots/imagery/names:** permission or replacement for the 14 `docs/media/*.webp`
  gameplay captures; trademark/naming review for "EA SPORTS UFC 6"/PORTHEON; the non-affiliation
  statement in `README.md` is now present (added after this audit).
- **Other open items carried forward:** `E:\Games\...` defaults introduced by the launcher
  patch, Qt 6.8 launcher target not rebuilt/verified. (Resolved since the audit: `README.txt`
  no longer describes upstream features, and the stale `docs/RDNA1-ADAPTATION.diff`
  reference in `README.md` was replaced by `source/kytyps5-ufc6-rdna1.patch`/`rdna1/`.)
- **Release mechanics:** this pass edited only `THIRD_PARTY_NOTICES-Additional.md`,
  `docs/LEGAL-AUDIT.md` and `fsr/LICENSE-AMD-FidelityFX.txt`; no commit/push was done. The
  two Markdown files are tracked working-tree changes; the `fsr/` license file is untracked
  (ignored) and ships only via `PAYLOAD`. Commit, rebuild the Release ZIP, refresh
  `SHA256SUMS.txt`, and verify the published asset contains the notice files and no game
  files/DLSS/personal paths. Re-check upstream links/terms before publication; nothing in
  this audit is a legal clearance.


## Final QA release note (2026-12-23)
- Launcher binaries contain 9 wide `C:\Users\` demo/Public test literals (no personal identity); emulator contains 0. Remote tag `v1.3.5-AMD-RDNA1` still points to older divergent commit; release assets match `main` `11f258a` and `SHA256SUMS.txt`. See `docs/FINAL-QA-RELEASE.md`.

## 10. Final legal/notice pass (2026-12-23, local verification; supersedes earlier pending lists)

Starting state: Git HEAD `4fc3eb5` ("Keep source snapshot as release asset only"), clean working
tree. This pass edited only notice/legal documents plus added root `LICENSE-AMD-FidelityFX.txt`
(mirror of `fsr/LICENSE-AMD-FidelityFX.txt`) and `docs/LEGAL-FINAL.md`; no source/payload/binary/
config edit, no commit/push, no game launch, no network verification. This remains a factual
inventory, not legal advice or clearance.

### 10.1 Repository/payload facts re-verified in this pass

- `source/kytyps5-ufc6-rdna1.patch`: 52 files changed, 2,718 insertions(+), 209 deletions(-),
  SHA-256 `f8ede35a57db893fa1a5fdc9292f73d2f32e71fe3f50b154e46d129e90af8c29`; `source/README.md`
  records patched tree commit `edfe931434ceec9b2757a61f0c69f0879d3beae2` / tree
  `afe6e52c989f2d54aff61f1e3c39eeca1d743d85` and release snapshot asset
  `kytyps5-ufc6-rdna1-source-edfe9314.tar.gz`. The tar.gz is **not tracked in this repository**
  (removed from Git by `4fc3eb5`; release-asset availability was not re-verified here).
- Root payload hashes re-verified: `kyty_emulator.exe` 35,234,816 B SHA-256
  `217e5461d00e7041244208fb040cc4e2581fbb0dfa868ea006761176f19b835c`; `UFC6-Launcher.exe`
  516,608 B SHA-256 `7a217b99f1dcb93e0ebb5872bf4651f65c9344841b5f9d4932407242191ad853`;
  `rdna1/ufc6_barycentric_layer.dll` SHA-256
  `8d9b50d06c0190e2d15a8de2f4eca63d705e152c719e9252edfeef0122cf1d9e`;
  `rdna1/ufc6_barycentric_layer.cpp` SHA-256
  `64e5458e8afb12decf503afcde15fb173e5592ae7938bd05d57305e2a48fdd17`.
- `LICENSE.txt` and `LICENSE-Parsectagon-Overlay.txt` are identical GPL-2.0 texts (18,429 B,
  SHA-256 `11c4a8b414a534365f02da7dad9dc3e471d35b15ed31df9d4006fb2a144c4443`).
  `fsr/LICENSE-AMD-FidelityFX.txt` is 2,397 B SHA-256
  `a0532bf4b8fb9df3fee122dea822957e2d309414208bada8b6ce03542dfff05e`, still ignored by
  `.gitignore` rule `/fsr/`; new tracked root mirror `LICENSE-AMD-FidelityFX.txt` is
  byte-identical (same SHA-256).
- Payload path scan (ASCII and UTF-16LE, excluding `.git`/`.crush`/`tmp`): `E:\Games` = 0 hits
  in `UFC6-Launcher.exe`, `kyty_emulator.exe` and the scanned helper/layer DLLs, and absent from
  the current source patch. Wide `C:\Users\` hits: `UFC6-Launcher.exe` 9 (8 `C:\Users\Demo\...`
  + 1 `C:\Users\Public...` test/demo literals), `ufc6_menu_config.exe` **2** wide
  `C:\Users\PrivateName\...` strings that are explicit upstream test fixtures ("must never be
  included" / "Unrelated private-game-content"), `kyty_emulator.exe` 0, and 0 in
  `ufc6_menu_icons.exe`, `ufc6_menu_restart.exe`, `ufc6_menu_layer.dll`, `version.dll`,
  `winmm.dll`, `rdna1/ufc6_barycentric_layer.dll`. No real personal path or identity found;
  the earlier audit had not recorded the two `ufc6_menu_config.exe` fixture strings.
- `shaders/` has 45 `.spv` + 45 `.meta`; `shader_map.json` 2,023,648 B SHA-256
  `222cd1e95534569cedcf7ac1d4627a8455ed5ede982b2be917e57bd1f8eee24e`.
- `python tools/validate_repo.py` exit 0 (`repo checks ok`) and `python tools/smoke_check.py`
  exit 0 (5/5 passed; 52 file diffs in source patch) after the notice/doc edits.

### 10.2 Status by §7 checklist item

| Item | Current status | Evidence / references | Remaining action |
|---|---|---|---|
| **AMD FidelityFX framegeneration DLL / license labels** | **NOTICE + INVENTORY PRESENT; PENDING external/legal + payload decision** | Three DLLs are byte-identical to upstream FSR SDK v2.4.0 signedbin; loader 1.0.2.4555, upscaler 4.1.2.4555, framegeneration 4.0.2.4555; MIT text in `fsr/LICENSE-AMD-FidelityFX.txt` and root mirror names all three via inventory note; upstream `docs/license.md` lists all three under MIT but has conflicting binary-only default section. `README.md:65` says framegeneration DLL is shipped but unused (FG disabled); `README.txt` ~line 151 lists "FSR frame generation" under "Not included". | Confirm with AMD which terms govern the three DLLs and whether upstream binary-redistribution text/`3rdpartynotice.md` must accompany them. **Recommendation: withhold/remove `fsr/amd_fidelityfx_framegeneration_vk.dll` from PAYLOAD** while frame generation is disabled until confirmed/needed; if kept include full upstream terms. Clarify `README.txt` wording (README not edited in this pass). |
| **Parsectagon helper binaries, upstream pin, artwork** | **NOTICE UPDATED; PENDING external/upstream (recommend withhold/replace)** | Upstream public GPL-2.0 repo; tag `v0.9.97` observed at `6a63c4b12afcecded3fbce03427c117afcd7847f`; local helper hashes/provenance table in `THIRD_PARTY_NOTICES-Additional.md` §4; only `ufc6_menu_icons.exe` (`522a3827...`) matches upstream v0.9.97 per `docs/PARSECTAGON-UPGRADE.md`; `version.dll`, `winmm.dll`, `ufc6_menu_layer.dll`, `ufc6_menu_config.exe`, `ufc6_menu_restart.exe` differ/local rebuilds with no pinned source; `ufc6_menu_icons.exe` is a PyInstaller bundle with `runtime-licenses\...` TOC entries but loose notices (`THIRD-PARTY-NOTICES.md`, `runtime-licenses/`) are absent; `parsectagon.png` hash `9d2e1e29...` matches upstream artwork and has no recorded permission. `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` now scopes upstream-only paths. | Pin verified upstream source/revision and mirror/attach matching source + required third-party notices, or obtain permission; **withhold/remove unverified helper binaries and `parsectagon.png` from redistribution** until resolved. Artwork permission is external (do not assume GPL-2.0 covers it). |
| **PORTHEON/community JSON permission, shader SPIR-V provenance, `shader_map.json`, screenshots, naming** | **PENDING external permission/rights** | `portheon-patch.json` credits PORTHEON, no license/permission file; `ufc6-visual-01.004*.json` credits REA/Ghidra + portheon analog ports, no license; `ufc6-cheats-01.004.json` / `ufc6-perf-01.004.json` credit Kyty 2P session; `docs/UPSTREAM-RADAR.md` identifies `Danteh3-lab/kytyps5-2player-patch` (GPL-2.0 metadata observed) as cheats/pace origin (attribution added in notice §6, not a license copy). Shaders: lab notes reference external `ufc6/lab` sources/glslang 16.7.0 but no shader source/scripts/license tracked; `shader_map.json` has game CAS metadata. 14 tracked `docs/media/*.webp` screenshots listed in notice §8; non-affiliation now in `README.md`, `README.txt`, `SECURITY.md`, overlay notice. | Obtain permission/license and publish corresponding source/rebuild path or **remove/withhold the affected files**; confirm Danteh3-lab GPL-2.0 notice/source obligations for derived cheats; review trademarks/naming; do not represent disclaimers as permission. |
| **MinGW-w64 winpthreads + MSVC runtime notices** | **NOTICE TEXT/LINKS PRESENT; winpthreads bridge provenance + MSVC licensing basis PENDING** | `THIRD_PARTY_NOTICES-Additional.md` §1 reproduces winpthreads COPYING (MIT + Lockless BSD-3-Clause); shipped `libwinpthread-1.dll` (236,544 B SHA-256 `2e5a66b3...`) is a 135-export forwarder to `ufc6_pthread_original.*` (original not shipped, local copy 90,084 B `78ebbc14...` forbidden in ZIP). §2 lists five MSVC DLLs 14.44.35211.0, SHA-256 hashes, signatures, Microsoft Learn rules and EULA link (EULA not reproduced). | Verify/record bridge source/terms and original winpthreads revision if exact attribution required; confirm maintainer's licensed Visual Studio basis, unmodified copies and any notice requirement for the five MSVC DLLs. |
| **Khronos Vulkan-Headers notice** | **TEXTS PRESENT; header revision/license election/obligation PENDING** | §3 reproduces upstream Apache-2.0 and MIT texts and copyright lines; headers are not redistributed; build comment shows only `clang ... -I<vulkan-headers>/include`; layer DLL/source hashes in §10.1; `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` upstream `vendor/vulkan-headers` path is not present. | Record exact header revision used to build the layer, decide which offered license was relied on, and obtain legal decision on notice obligation for the compiled DLL. |
| **Launcher defaults / Qt target** | **DEFAULTS VERIFIED; Qt target PENDING/unverified** | Current patch has no `E:\Games`; `LaunchDetectDefaultPaths` probes `%USERPROFILE%\Games\UFC 6` and leaves empty if absent; `C:\Users\Demo\...`/`C:\Users\Public` literals remain in source patch/binary only as demo/test data; `ufc6_menu_config.exe` has 2 `C:\Users\PrivateName\...` test fixtures. `source/BUILD-VERIFICATION.md` and `source/README.md`: Qt 6.8.3 `src/launcher` target was not built (Qt SDK absent); shipped `UFC6-Launcher.exe` is the `ufc6/launcher` build. `source/README.md:45` still refers to hardcoded `E:\Games` in upstream fork (stale vs current patch). | Optional cleanup: replace demo/test literals with generic placeholders and fix stale `source/README.md` wording; either build/verify the optional Qt `src/launcher` target with Qt 6.8.3 or mark/document it as unverified/not shipped. |
| **Final legal review of notices/claims** | **TECHNICAL PASS DONE; EXTERNAL LEGAL REVIEW PENDING** | `THIRD_PARTY_NOTICES-Additional.md`, `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md`, `docs/RELEASE-CHECKLIST.md` §7, this §10, `docs/LEGAL-FINAL.md`. | Maintainer/legal review of the open external items above and any final wording; no legal clearance is asserted here. |

### 10.3 Changed in this pass

- `THIRD_PARTY_NOTICES-Additional.md`: current hash/forwarder facts (§1), MSVC hash/status (§2),
  Khronos status (§3), Parsectagon pin/helper table/PyInstaller notice gap/recommendation (§4),
  AMD root mirror/framegeneration recommendation/status (§5), PORTHEON/Danteh3-lab attribution
  and pending status (§6), shader lab-notes detail and pending status (§7), 14-image list,
  updated disclaimers/artwork pending status (§8), consolidated §10.
- `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md`: added local scope note; clarified upstream-only
  paths, source availability/pin observation, local forwarder/bridge, PyInstaller helper notice
  gap and artwork permission status.
- `LICENSE-AMD-FidelityFX.txt`: new tracked root mirror of `fsr/LICENSE-AMD-FidelityFX.txt`.
- `docs/RELEASE-CHECKLIST.md`: §7 status/checkboxes updated; §6 source-snapshot asset wording
  aligned with current `source/README.md`.
- `docs/LEGAL-FINAL.md`: concise final report of verified facts, changes and pending external
  actions.
- Deliberately left untouched: `README.md`/`README.txt`/`source/README.md` (stale framegen /
  `E:\Games` wording noted above), `.gitignore`, `tools/build-release.py`, `tools/release.py`,
  payload binaries/DLLs/JSONs/shaders, `fsr/LICENSE-AMD-FidelityFX.txt` content itself (root
  mirror added instead), game/media files. Release ZIP was not rebuilt (commit/tag/upload were
  out of scope); rebuild and re-verify after these notice edits are committed.
