# Additional third-party notices and items to verify

This file supplements `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` and
`fsr/LICENSE-AMD-FidelityFX.txt` for components that are shipped in, or used to build, this
package and are not yet covered by a tracked notice file. It records what is present and what
still has to be verified/added. It grants no license and does not reproduce license texts that
are not already in this repository.

Scope: the files in this working folder that `tools/build-release.py` lists in `PAYLOAD`, plus
the tracked sources referenced below. Not independently audited here: the published GitHub
Release ZIP asset, binary code-signature validity, or upstream availability over the network.

## 1. MinGW-w64 winpthreads runtime (`libwinpthread-1.dll`)

- **Shipped:** `libwinpthread-1.dll` at the repository root (236,544 bytes in this working
  folder; gitignored, listed in `tools/build-release.py` `PAYLOAD`, therefore included in the
  Release ZIP). Strings identify it as a MinGW-w64 runtime component
  (`Mingw-w64 runtime failure:`). Import/reference strings for `libwinpthread-1.dll` are
  present in the shipped `kyty_emulator.exe` and `ufc6_menu_config.exe`.
- **Not shipped:** `ufc6_pthread_original.dll` is no longer listed in
  `tools/build-release.py` `PAYLOAD` and is removed from the Release ZIP, matching the
  statement in `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` that the original winpthreads DLL
  is not distributed. A gitignored local copy may still exist in the working folder; it is not
  part of the release.
- **License to verify/add:** winpthreads is published by the MinGW-w64 project
  (https://www.mingw-w64.org/, source at https://github.com/mingw-w64/mingw-w64). No
  winpthreads/mingw-w64 license or notice text is tracked in this repository. Check the exact
  license and attribution terms that apply to this runtime build, and add the upstream
  license/notice text (or required statement) to the package before redistribution if
  required. This section is not a substitute for that text.

## 2. Microsoft Visual C++ redistributable runtime DLLs

- **Shipped:** `msvcp140.dll`, `msvcp140_atomic_wait.dll`, `msvcp140_codecvt_ids.dll`,
  `vcruntime140.dll` and `vcruntime140_1.dll` at the repository root (gitignored, listed in
  `tools/build-release.py` `PAYLOAD` / included in the Release ZIP). Strings show Microsoft
  Corporation publisher/signature data. Reference strings for `msvcp140` / `vcruntime140`
  appear in the shipped `kyty_emulator.exe` and `ufc6_menu_icons.exe`.
- **License to verify/add:** redistribution of these runtime files is governed by Microsoft's
  Visual Studio / Visual C++ redistributable license terms (see
  https://visualstudio.microsoft.com/license-terms/ and the Microsoft Visual Studio
  redistributable terms linked there). No Microsoft license or redistribution notice text is
  tracked in this repository. Verify that distributing these files in this package is
  permitted under those terms for the Visual Studio/MSC version they came from, and add
  whatever Microsoft notice/license text those terms require before redistribution.

## 3. Khronos Vulkan-Headers (build-time dependency of the RDNA1 layer)

- **Used to compile:** `rdna1/ufc6_barycentric_layer.cpp` includes `<vulkan/vulkan.h>` and
  `<vulkan/vk_layer.h>`, and its build comment references `-I<vulkan-headers>/include`.
  Upstream project: Khronos Vulkan-Headers, https://github.com/KhronosGroup/Vulkan-Headers.
- **Not bundled:** the Khronos Vulkan-Headers are not tracked in this repository and not
  included in the Release ZIP; the prebuilt `rdna1/ufc6_barycentric_layer.dll` is shipped
  instead. `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` mentions `vendor/vulkan-headers`
  (header revision 368, Apache-2.0/MIT) for the separate Parsectagon project; that path does
  not exist in this repository.
- **License to verify/add:** Khronos Vulkan-Headers are published under Apache-2.0 and/or MIT
  terms (check the exact terms and copyright notices for the header revision used). Because
  only the compiled layer DLL, not the headers, is distributed, confirm whether a notice
  obligation applies; if it does, add the upstream Apache-2.0/MIT license and notice text from
  the Khronos Vulkan-Headers repository and record the header revision used for the build.

## 4. Parsectagon overlay (upstream source only; not mirrored here)

- **Upstream project:** Parsectagon overlay 0.9.97 by thyaguster (GPL-2.0) —
  https://github.com/thyaguster/ufc6-parsectagon-overlay
- **In this repository:** `LICENSE-Parsectagon-Overlay.txt` (GPL-2.0 text),
  `CHANGES-Parsectagon-Overlay.txt`, the 7-file diff
  `parsectagon-overlay-kyty-changes.patch`, `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md`, and
  compiled overlay binaries in the Release ZIP `PAYLOAD` (including `version.dll`).
- **Not mirrored here:** the full Parsectagon overlay source tree is not included in this
  repository or its Release ZIP; corresponding source for the overlay is the upstream project
  above. The upstream commit/tag for version 0.9.97 is not pinned in this repository — verify
  the upstream repository and that revision remain publicly available and record the exact
  revision. Also verify the source/license coverage of the compiled helper binaries in the
  `PAYLOAD`, and note that `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` was copied from the
  upstream project and references paths not present here (see `docs/LEGAL-AUDIT.md` §4.1).

## 5. Game files and DLSS

- **Not included:** this repository and its Release ZIP contain no UFC 6 game files
  (`eboot.bin`, `.pkg`, `.cas`, firmware, keys or other game dump data). The `dlss/` folder
  contains only the placeholder `PUT nvngx_dlss.dll HERE.txt`; no NVIDIA DLSS/Streamline
  binaries (`nvngx_dlss.dll`, `nvngx_dlssg.dll`, `sl.*.dll`, etc.) are shipped. Users must
  supply their own legally obtained game dump and any optional NVIDIA files.

## 6. Status of this notice

- Sections 1–3 are **not yet covered** by tracked license/notice text in this repository.
  Nothing in this file is a license grant or a replacement for the upstream/Microsoft license
  texts.
- This file is not in `tools/build-release.py` `PAYLOAD`; it enters the Release ZIP only via
  `git ls-files` after being committed. Rebuild the Release ZIP, refresh `SHA256SUMS.txt` and
  re-check the published ZIP contents after committing.
