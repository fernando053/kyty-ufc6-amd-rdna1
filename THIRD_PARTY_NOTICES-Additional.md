# Additional third-party notices and items to verify

This file supplements `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` and
`fsr/LICENSE-AMD-FidelityFX.txt` for components that are shipped in, or used to build, this
package. It records what is present, quotes or links the upstream terms that were verified on
2026-12-21, and lists what still has to be verified. It grants no license, is not legal advice
and is not a legal clearance of any component.

Scope: the files in this working folder that `tools/build-release.py` lists in `PAYLOAD`, plus
the tracked sources referenced below. Not independently audited here: the published GitHub
Release ZIP asset (not downloaded or hashed in this pass), or the trust chains behind the
code signatures (the local Authenticode status of the files named below was checked with
`Get-AuthenticodeSignature`). Upstream pages and repositories were consulted over the network
on 2026-12-21; re-check links and terms before each release.

## 1. MinGW-w64 winpthreads runtime (`libwinpthread-1.dll`)

- **Shipped:** `libwinpthread-1.dll` at the repository root (236,544 bytes in this working
  folder; gitignored, listed in `tools/build-release.py` `PAYLOAD`, therefore included in the
  Release ZIP). Strings identify it as a MinGW-w64 runtime component
  (`Mingw-w64 runtime failure:`, `libwinpthread-1.dll`, `libwinpthread-1.pdb`).
  Import/reference strings for `libwinpthread-1.dll` are present in the shipped
  `kyty_emulator.exe` and `ufc6_menu_config.exe`.
- **Version/source not identifiable from the binary:** unlike the old gitignored
  `ufc6_pthread_original.dll` (which carried `GCC: (MinGW-W64 x86_64-posix-seh, built by
  Brecht Sanders) 10.2.0`), the shipped `libwinpthread-1.dll` has no version resource, no
  compiler/GCC identification string and no Authenticode signature. Its exact winpthreads
  revision and toolchain build are not recorded in this repository; record the provenance
  (which MinGW-w64/toolchain build it came from) if exact revision attribution is required.
- **Not shipped:** `ufc6_pthread_original.dll` is no longer listed in
  `tools/build-release.py` `PAYLOAD` and is removed from the Release ZIP, matching the
  statement in `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` that the original winpthreads DLL
  is not distributed. A gitignored local copy may still exist in the working folder; it is not
  part of the release.
- **License (verified upstream):** winpthreads is a library inside the MinGW-w64 project
  (https://www.mingw-w64.org/, source at https://github.com/mingw-w64/mingw-w64, directory
  `mingw-w64-libraries/winpthreads`). The top-level mingw-w64 `COPYING` is the Zope Public
  License 2.1 except for parts marked otherwise, but the winpthreads library has its own
  `COPYING`: an MIT-style permission notice (`Copyright (c) 2011 mingw-w64 project`) plus a
  BSD-3-Clause notice for parts derived from Lockless Inc.'s "Posix Threads library for
  Microsoft Windows" (`(C) 2010 Lockless Inc.`). Individual source files also carry
  MIT-style headers (e.g. `thread.c`: `Copyright (c) 2011-2016, 2026 mingw-w64 project`).
  The upstream winpthreads `COPYING` text, fetched 2026-12-21 from
  https://raw.githubusercontent.com/mingw-w64/mingw-w64/master/mingw-w64-libraries/winpthreads/COPYING,
  is reproduced below. Verify that the shipped DLL is an unmodified winpthreads build from a
  compatible revision before relying on this notice.

```
Copyright (c) 2011 mingw-w64 project

Permission is hereby granted, free of charge, to any person obtaining a
copy of this software and associated documentation files (the "Software"),
to deal in the Software without restriction, including without limitation
the rights to use, copy, modify, merge, publish, distribute, sublicense,
and/or sell copies of the Software, and to permit persons to whom the
Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING
FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
DEALINGS IN THE SOFTWARE.


/*
 * Parts of this library are derived by:
 *
 * Posix Threads library for Microsoft Windows
 *
 * Use at own risk, there is no implied warranty to this code.
 * It uses undocumented features of Microsoft Windows that can change
 * at any time in the future.
 *
 * (C) 2010 Lockless Inc.
 * All rights reserved.
 *
 * Redistribution and use in source and binary forms, with or without modification,
 * are permitted provided that the following conditions are met:
 *
 *
 *  * Redistributions of source code must retain the above copyright notice,
 *    this list of conditions and the following disclaimer.
 *  * Redistributions in binary form must reproduce the above copyright notice,
 *    this list of conditions and the following disclaimer in the documentation
 *    and/or other materials provided with the distribution.
 *  * Neither the name of Lockless Inc. nor the names of its contributors may be
 *    used to endorse or promote products derived from this software without
 *    specific prior written permission.
 *
 * THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AN
 * ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
 * WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED.
 * IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT,
 * INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING,
 * BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
 * DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF
 * LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE
 * OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED
 * OF THE POSSIBILITY OF SUCH DAMAGE.
 */
```

## 2. Microsoft Visual C++ redistributable runtime DLLs

- **Shipped:** `msvcp140.dll`, `msvcp140_atomic_wait.dll`, `msvcp140_codecvt_ids.dll`,
  `vcruntime140.dll` and `vcruntime140_1.dll` at the repository root (gitignored, listed in
  `tools/build-release.py` `PAYLOAD` / included in the Release ZIP). Local file metadata:
  FileVersion/ProductVersion `14.44.35211.0`, Company `Microsoft Corporation`, Product
  `Microsoft Visual Studio`, Description `Microsoft C Runtime Library`; all five have a
  `Valid` Authenticode signature (`CN=Microsoft Windows, O=Microsoft Corporation` for four,
  `CN=Microsoft Windows Software Compatibility Publisher, O=Microsoft Corporation` for
  `msvcp140_atomic_wait.dll`). Reference strings for `msvcp140` / `vcruntime140` appear in the
  shipped `kyty_emulator.exe` and `ufc6_menu_icons.exe`.
- **Terms summary (not the full EULA):** redistribution of these runtime files is governed by
  Microsoft's Visual Studio / Visual C++ redistributable license terms. Microsoft's
  "Distributable Code for Visual Studio 2022" page
  (https://learn.microsoft.com/en-us/visualstudio/releases/2022/redistribution, last updated
  2025-11-11 per the page) lists under "Visual C++ Runtime Files": subject to the License
  Terms for the software, you may copy and distribute with your program any of the files
  within `[VisualStudioFolder]\VC\redist` and its subfolders except as noted, unmodified; you
  may not modify these files; the `debug_nonredist` folders may not be distributed; and
  distribution of the Visual C++ Runtime Redistributable package, merge modules and
  individual binaries obtained from the Visual C++ Redistributable download pages is limited
  to licensed Visual Studio users and subject to its license terms.
- **License terms link:** the Visual Studio License Directory
  (https://visualstudio.microsoft.com/license-terms/) links "Microsoft Visual C++ Runtime
  2015-2022 Software" at https://visualstudio.microsoft.com/vs2022-cruntime/ (the EULA is not
  reproduced here). Verify that the package maintainer built or obtained these files as a
  licensed Visual Studio user, that the files are unmodified copies of the redistributable
  runtime, and what notice (if any) the License Terms require. That Distributable Code list
  does not itself specify a separate third-party notice text.

## 3. Khronos Vulkan-Headers (build-time dependency of the RDNA1 layer)

- **Used to compile:** `rdna1/ufc6_barycentric_layer.cpp` includes `<vulkan/vulkan.h>` and
  `<vulkan/vk_layer.h>`, and its build comment references `-I<vulkan-headers>/include`.
  Upstream project: Khronos Vulkan-Headers, https://github.com/KhronosGroup/Vulkan-Headers.
- **Not bundled:** the Khronos Vulkan-Headers are not tracked in this repository and not
  included in the Release ZIP; the prebuilt `rdna1/ufc6_barycentric_layer.dll` is shipped
  instead. `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` mentions `vendor/vulkan-headers`
  (header revision 368, Apache-2.0/MIT) for the separate Parsectagon project; that path does
  not exist in this repository. The header revision actually used to build
  `rdna1/ufc6_barycentric_layer.dll` is not recorded.
- **License (verified upstream, 2026-12-21):** the upstream `LICENSE.md`
  (https://github.com/KhronosGroup/Vulkan-Headers/blob/main/LICENSE.md) states
  `Copyright 2015-2026 The Khronos Group Inc.` and that files in the repository fall under
  `Apache-2.0` or `MIT`, with MIT-licensed files also falling under `Apache-2.0`
  (`SPDX-License-Identifier: Apache-2.0 OR MIT`). File headers checked upstream:
  - `include/vulkan/vulkan.h`: `Copyright 2015-2026 The Khronos Group Inc.`,
    `SPDX-License-Identifier: Apache-2.0 OR MIT`.
  - `include/vulkan/vk_layer.h`: `Copyright 2015-2023 The Khronos Group Inc.`,
    `Copyright 2015-2023 Valve Corporation`, `Copyright 2015-2023 LunarG, Inc.`,
    `SPDX-License-Identifier: Apache-2.0 OR MIT`.
- **License texts (upstream `LICENSES/Apache-2.0.txt` and `LICENSES/MIT.txt`, fetched
  2026-12-21):** reproduced below for reference. Only the compiled layer DLL is distributed,
  not the headers. Verify whether any Apache-2.0/MIT notice obligation applies to the compiled
  DLL; record the header revision used for the build and which offered license (Apache-2.0 or
  MIT) was relied on (the layer source itself is GPL-2.0-only).

```
                                 Apache License
                           Version 2.0, January 2004
                        http://www.apache.org/licenses/

   TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION

   1. Definitions.

      "License" shall mean the terms and conditions for use, reproduction,
      and distribution as defined by Sections 1 through 9 of this document.

      "Licensor" shall mean the copyright owner or entity authorized by
      the copyright owner that is granting the License.

      "Legal Entity" shall mean the union of the acting entity and all
      other entities that control, are controlled by, or are under common
      control with that entity. For the purposes of this definition,
      "control" means (i) the power, direct or indirect, to cause the
      direction or management of such entity, whether by contract or
      otherwise, or (ii) ownership of fifty percent (50%) or more of the
      outstanding shares, or (iii) beneficial ownership of such entity.

      "You" (or "Your") shall mean an individual or Legal Entity
      exercising permissions granted by this License.

      "Source" form shall mean the preferred form for making modifications,
      including but not limited to software source code, documentation
      source, and configuration files.

      "Object" form shall mean any form resulting from mechanical
      transformation or translation of a Source form, including but
      not limited to compiled object code, generated documentation,
      and conversions to other media types.

      "Work" shall mean the work of authorship, whether in Source or
      Object form, made available under the License, as indicated by a
      copyright notice that is included in or attached to the work
      (an example is provided in the Appendix below).

      "Derivative Works" shall mean any work, whether in Source or Object
      form, that is based on (or derived from) the Work and for which the
      editorial revisions, annotations, elaborations, or other modifications
      represent, as a whole, an original work of authorship. For the purposes
      of this License, Derivative Works shall not include works that remain
      separable from, or merely link (or bind by name) to the interfaces of,
      the Work and Derivative Works thereof.

      "Contribution" shall mean any work of authorship, including
      the original version of the Work and any modifications or additions
      to that Work or Derivative Works thereof, that is intentionally
      submitted to Licensor for inclusion in the Work by the copyright owner
      or by an individual or Legal Entity authorized to submit on behalf of
      the copyright owner. For the purposes of this definition, "submitted"
      means any form of electronic, verbal, or written communication sent
      to the Licensor or its representatives, including but not limited to
      communication on electronic mailing lists, source code control systems,
      and issue tracking systems that are managed by, or on behalf of, the
      Licensor for the purpose of discussing and improving the Work, but
      excluding communication that is conspicuously marked or otherwise
      designated in writing by the copyright owner as "Not a Contribution."

      "Contributor" shall mean Licensor and any individual or Legal Entity
      on behalf of whom a Contribution has been received by Licensor and
      subsequently incorporated within the Work.

   2. Grant of Copyright License. Subject to the terms and conditions of
      this License, each Contributor hereby grants to You a perpetual,
      worldwide, non-exclusive, no-charge, royalty-free, irrevocable
      copyright license to reproduce, prepare Derivative Works of,
      publicly display, publicly perform, sublicense, and distribute the
      Work and such Derivative Works in Source or Object form.

   3. Grant of Patent License. Subject to the terms and conditions of
      this License, each Contributor hereby grants to You a perpetual,
      worldwide, non-exclusive, no-charge, royalty-free, irrevocable
      (except as stated in this section) patent license to make, have made,
      use, offer to sell, sell, import, and otherwise transfer the Work,
      where such license applies only to those patent claims licensable
      by such Contributor that are necessarily infringed by their
      Contribution(s) alone or by combination of their Contribution(s)
      with the Work to which such Contribution(s) was submitted. If You
      institute patent litigation against any entity (including a
      cross-claim or counterclaim in a lawsuit) alleging that the Work
      or a Contribution incorporated within the Work constitutes direct
      or contributory patent infringement, then any patent licenses
      granted to You under this License for that Work shall terminate
      as of the date such litigation is filed.

   4. Redistribution. You may reproduce and distribute copies of the
      Work or Derivative Works thereof in any medium, with or without
      modifications, and in Source or Object form, provided that You
      meet the following conditions:

      (a) You must give any other recipients of the Work or
          Derivative Works a copy of this License; and

      (b) You must cause any modified files to carry prominent notices
          stating that You changed the files; and

      (c) You must retain, in the Source form of any Derivative Works
          that You distribute, all copyright, patent, trademark, and
          attribution notices from the Source form of the Work,
          excluding those notices that do not pertain to any part of
          the Derivative Works; and

      (d) If the Work includes a "NOTICE" text file as part of its
          distribution, then any Derivative Works that You distribute must
          include a readable copy of the attribution notices contained
          within such NOTICE file, excluding those notices that do not
          pertain to any part of the Derivative Works, in at least one
          of the following places: within a NOTICE text file distributed
          as part of the Derivative Works; within the Source form or
          documentation, if provided along with the Derivative Works; or,
          within a display generated by the Derivative Works, if and
          wherever such third-party notices normally appear. The contents
          of the NOTICE file are for informational purposes only and
          do not modify the License. You may add Your own attribution
          notices within Derivative Works that You distribute, alongside
          or as an addendum to the NOTICE text from the Work, provided
          that such additional attribution notices cannot be construed
          as modifying the License.

      You may add Your own copyright statement to Your modifications and
      may provide additional or different license terms and conditions
      for use, reproduction, or distribution of Your modifications, or
      for any such Derivative Works as a whole, provided Your use,
      reproduction, and distribution of the Work otherwise complies with
      the conditions stated in this License.

   5. Submission of Contributions. Unless You explicitly state otherwise,
      any Contribution intentionally submitted for inclusion in the Work
      by You to the Licensor shall be under the terms and conditions of
      this License, without any additional terms or conditions.
      Notwithstanding the above, nothing herein shall supersede or modify
      the terms of any separate license agreement you may have executed
      with Licensor regarding such Contributions.

   6. Trademarks. This License does not grant permission to use the trade
      names, trademarks, service marks, or product names of the Licensor,
      except as required for reasonable and customary use in describing the
      origin of the Work and reproducing the content of the NOTICE file.

   7. Disclaimer of Warranty. Unless required by applicable law or
      agreed to in writing, Licensor provides the Work (and each
      Contributor provides its Contributions) on an "AS IS" BASIS,
      WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or
      implied, including, without limitation, any warranties or conditions
      of TITLE, NON-INFRINGEMENT, MERCHANTABILITY, or FITNESS FOR A
      PARTICULAR PURPOSE. You are solely responsible for determining the
      appropriateness of using or redistributing the Work and assume any
      risks associated with Your exercise of permissions under this License.

   8. Limitation of Liability. In no event and under no legal theory,
      whether in tort (including negligence), contract, or otherwise,
      unless required by applicable law (such as deliberate and grossly
      negligent acts) or agreed to in writing, shall any Contributor be
      liable to You for damages, including any direct, indirect, special,
      incidental, or consequential damages of any character arising as a
      result of this License or out of the use or inability to use the
      Work (including but not limited to damages for loss of goodwill,
      work stoppage, computer failure or malfunction, or any and all
      other commercial damages or losses), even if such Contributor
      has been advised of the possibility of such damages.

   9. Accepting Warranty or Additional Liability. While redistributing
      the Work or Derivative Works thereof, You may choose to offer,
      and charge a fee for, acceptance of support, warranty, indemnity,
      or other liability obligations and/or rights consistent with this
      License. However, in accepting such obligations, You may act only
      on Your own behalf and on Your sole responsibility, not on behalf
      of any other Contributor, and only if You agree to indemnify,
      defend, and hold each Contributor harmless for any liability
      incurred by, or claims asserted against, such Contributor by reason
      of your accepting any such warranty or additional liability.

   END OF TERMS AND CONDITIONS

   APPENDIX: How to apply the Apache License to your work.

      To apply the Apache License to your work, attach the following
      boilerplate notice, with the fields enclosed by brackets "[]"
      replaced with your own identifying information. (Don't include
      the brackets!)  The text should be enclosed in the appropriate
      comment syntax for the file format. We also recommend that a
      file or class name and description of purpose be included on the
      same "printed page" as the copyright notice for easier
      identification within third-party archives.

   Copyright [yyyy] [name of copyright owner]

   Licensed under the Apache License, Version 2.0 (the "License");
   you may not use this file except in compliance with the License.
   You may obtain a copy of the License at

       http://www.apache.org/licenses/LICENSE-2.0

   Unless required by applicable law or agreed to in writing, software
   distributed under the License is distributed on an "AS IS" BASIS,
   WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
   See the License for the specific language governing permissions and
   limitations under the License.
```

```
MIT License

Copyright (c) 2015-2023 The Khronos Group Inc.

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
```

## 4. Parsectagon overlay (upstream source only; not mirrored here)

- **Upstream project:** Parsectagon overlay 0.9.97 by thyaguster (GPL-2.0) —
  https://github.com/thyaguster/ufc6-parsectagon-overlay. The public repository was checked on
  2026-12-21: it is public, active, and its GitHub license metadata is `GPL-2.0`
  (`GNU General Public License v2.0`).
- **Upstream revision observation (not pinned in this repository):** on 2026-12-21 the GitHub
  API listed a tag `v0.9.97` pointing to commit
  `6a63c4b12afcecded3fbce03427c117afcd7847f`, with a release "v0.9.97 — Fight Night Update"
  published 2026-12-07. This is an observation only; the repository does not pin any upstream
  commit, and `CHANGES-Parsectagon-Overlay.txt` says this package was rebuilt on 2026-12-09
  with later edits through 2026-12-11. Whether `parsectagon-overlay-kyty-changes.patch`
  applies cleanly to that tag snapshot, and whether the shipped `version.dll` was built from
  it, has not been verified. Do not treat the observed commit as the exact source of the
  shipped binary without checking.
- **Upstream acknowledgement:** the upstream v0.9.98 release notes (2026-12-17) credit "the
  KytyPS5-UFC6 project for the launcher-switch integration and its Fight speed shortcut
  changes", i.e. the kind of changes listed in `CHANGES-Parsectagon-Overlay.txt` were later
  taken upstream.
- **In this repository:** `LICENSE-Parsectagon-Overlay.txt` (GPL-2.0 text),
  `CHANGES-Parsectagon-Overlay.txt`, the 7-file diff
  `parsectagon-overlay-kyty-changes.patch`, `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md`, and
  compiled overlay binaries in the Release ZIP `PAYLOAD` (including `version.dll`).
- **Not mirrored here:** the full Parsectagon overlay source tree is not included in this
  repository or its Release ZIP; corresponding source for the overlay is the upstream project
  above. The upstream commit/tag for version 0.9.97 is not pinned in this repository — verify
  the upstream repository, tag/commit and release assets remain publicly available and record
  the exact revision. Also verify the source/license coverage of the compiled helper binaries
  in the `PAYLOAD` (`version.dll`, `winmm.dll`, `ufc6_menu_layer.dll`, `ufc6_menu_config.exe`,
  `ufc6_menu_icons.exe`, `ufc6_menu_restart.exe`; upstream release notes mention names such as
  `version.dll`, `winmm.dll`, `ufc6_menu_config.exe` and `ufc6_menu_icons.exe`, but the exact
  build provenance of the files shipped here is not documented), and note that
  `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` was copied from the upstream project and
  references paths not present here (see `docs/LEGAL-AUDIT.md` §4.1). Artwork permission for
  `parsectagon.png` is unverified (see §8 below).

## 5. AMD FidelityFX runtime (`fsr/`) — inventory and license coverage

- **Shipped (all in `fsr/`, gitignored and included in the Release ZIP through the `fsr`
  entry in `tools/build-release.py` `PAYLOAD`):**

  | File | Size (B) | FileVersion | Product / Description | Authenticode | Git blob SHA-1 | SHA-256 |
  |---|---|---|---|---|---|---|
  | `amd_fidelityfx_loader_vk.dll` | 39,184 | 1.0.2.4555 | AMD FidelityFX / AMD FidelityFX (Vulkan) Loader Library | Valid, AMD | `fb9877780927cd41ee0a25d5cd9314da118ddd27` | `38A56A01FB3565C0757D9F5C1E4E69DE4B65E5F2E5769B323B200DC1F142BAB9` |
  | `amd_fidelityfx_upscaler_vk.dll` | 36,135,696 | 4.1.2.4555 | AMD FidelityFX Upscaler / AMD FidelityFX (Vulkan) Upscaler Library | Valid, AMD | `9e2fade37c51fc2fd6323218bf3d736969e9dd2a` | `4A7E895AF6E0B615D40A84D59EB8C2B1054AD91CDD0C739567940270D51BDAB7` |
  | `amd_fidelityfx_framegeneration_vk.dll` | 36,806,928 | 4.0.2.4555 | AMD FidelityFX Frame Generation / AMD FidelityFX (Vulkan) Frame Generation Library | Valid, AMD | `ed7b4c7552821bed77b2839129a8c19514781835` | `D002DABFF8C5E71EAA715FC99438CD4DC81230262A7897B16BC402EFEC3498B4` |

- **Upstream identity verified (2026-12-21):** all three local Git blob SHA-1 values match
  byte-for-byte the blob IDs reported by the GitHub API for
  `Kits/FidelityFX/signedbin/{amd_fidelityfx_loader_vk,amd_fidelityfx_upscaler_vk,amd_fidelityfx_framegeneration_vk}.dll`
  in AMD's `GPUOpen-LibrariesAndSDKs/FidelityFX-SDK` at tag `v2.4.0` (release "FSR SDK
  v2.4.0", published 2026-10-28; https://github.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/releases/tag/v2.4.0).
  The local DLLs are therefore unmodified copies of the FSR SDK v2.4.0 Vulkan signed
  binaries. No license file is inside upstream `Kits/FidelityFX/signedbin/` itself; the
  license/notice files are at the package/repository root and under `Kits/FidelityFX/docs/`.
- **License coverage (verified upstream, with caveat):** AMD's `docs/license.md` at tag
  `v2.4.0`
  (https://github.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/blob/v2.4.0/docs/license.md)
  and the copy next to the DLLs' tree, `Kits/FidelityFX/docs/license.md`, have two sections:
  - First section ("The following license applies to all files except as noted below."):
    a binary-form-only redistribution license (`Copyright (C) Advanced Micro Devices, Inc.`;
    in the Kits copy: `Copyright (C)  Advanced Micro Devices, Inc. All rights reserved.`) —
    binary form only, no reverse engineering/decompilation/disassembly, redistributions must
    reproduce the copyright notice, permission notice and the disclaimers, with all-caps
    disclaimers and a US$10 liability cap.
  - Second section ("These source files ... are subject to the following license:"): an MIT
    text (`Copyright (C) Advanced Micro Devices, Inc.`). Despite the "source files" heading,
    its file list explicitly names
    `Kits\FidelityFX\signedbin\amd_fidelityfx_loader_vk.dll`,
    `Kits\FidelityFX\signedbin\amd_fidelityfx_framegeneration_vk.dll` and
    `Kits\FidelityFX\signedbin\amd_fidelityfx_upscaler_vk.dll` — the exact three files
    shipped here. The MIT text in `fsr/LICENSE-AMD-FidelityFX.txt` is therefore the license
    text that AMD's own license file lists for those three paths. Because the document's
    default first section is a stricter binary-only redistribution notice while the second
    section is headed "source files" yet lists signed binaries, confirm with AMD which terms
    govern the DLLs and whether the full upstream `docs/license.md` text (including the
    disclaimers) and `3rdpartynotice.md` must accompany them; do not treat the MIT listing as
    a settled interpretation. That file's existing header line names only the loader 1.0.2
    and upscaler 4.1.2; a factual inventory note was appended below AMD's notice (without
    changing AMD's notice text) to name the framegeneration 4.0.2 DLL as well.
- **Notes to verify:** (a) the tracked MIT-style notice carries `Copyright © 2024 Advanced
  Micro Devices, Inc.`, whereas upstream `docs/license.md` uses `Copyright (C) Advanced Micro
  Devices, Inc.` (Kits copy adds "All rights reserved.") and `3rdpartynotice.md` ends with
  `© 2022-2026 Advanced Micro Devices, Inc. All rights reserved.` — all are AMD copyright
  notices; verify no notice is missing. (b) Upstream `docs/license.md` also contains the
  binary-redistribution terms/disclaimers quoted above, and upstream has a `3rdpartynotice.md`
  ("Third Party Licensing for AMD FSR™ SDK 2.4.0 - \"Redstone\"") listing third-party
  components used by SDK tooling/samples (vcpkg, DirectX 12 Agility SDK, Vulkan, dxheaders,
  DXC, ImGui, nlohmann json, Microsoft PIX, stb, vectormath). This package ships only the
  three signed DLLs; confirm whether the binary-redistribution text or `3rdpartynotice.md`
  must also accompany them. (c)
  `amd_fidelityfx_framegeneration_vk.dll` is shipped even though `README.md` says FSR frame
  generation was "tested and reverted — not viable on this GPU" and `KNOWN_ISSUES.md` says FSR
  frame generation is disabled; confirm whether the DLL is needed by the shipped
  configuration and whether its inclusion is intentional. (d) `fsr/LICENSE-AMD-FidelityFX.txt`
  is ignored in Git by `.gitignore` rule `/fsr/` (the earlier audit statement that it is
  tracked was incorrect): it is not in the public Git repository and reaches the Release ZIP
  only because `tools/build-release.py` walks the whole `fsr` folder. Consider narrowing the
  ignore rule to `/fsr/*.dll` so the notice is tracked in Git. (e) Version labels:
  `README.txt` "FSR SDK 2.4.0" matches the upstream release; `README.md`'s "FSR 3.1.6 + 2.3.4"
  are effect versions included in FSR SDK 2.4.0 (upstream GPUOpen/FFX API documentation
  describes the upscaler DLL as providing AMD FSR Upscaling 4.1.2 with FSR 3.1.6 and 2.3.4,
  and the framegeneration DLL as providing AMD FSR Frame Generation 4.0.2/4.0.0 Swapchain
  with FSR Frame Generation 3.1.6/3.1.7; the loader is documented only as a small loader DLL
  with no effect code, and its 1.0.2 version comes from the binary's file version, not AMD
  docs); the license header lists loader 1.0.2 and upscaler 4.1.2 (framegeneration 4.0.2 now
  listed in the appended inventory note); `CHANGELOG.md` uses the generic "AMD FidelityFX SDK
  runtime".

## 6. PORTHEON and community memory-patch JSONs — licensing pending

- **In this repository / payload:** `portheon-patch.json` (name `PORTHEON`, id `PPSA23566`,
  version `01.006.000`, credits `["PORTHEON"]`), `ufc6-visual-01.004.json`,
  `ufc6-visual-01.004.performance.json` (credits `REA/Ghidra + portheon 01.006 analog ports
  (01.004 byte-verified)`), `ufc6-cheats-01.004.json` and `ufc6-perf-01.004.json` (credits
  `Kyty 2P session`). `README.txt` credits PORTHEON by XAndromedaXR, Danteh3-lab and
  Gabo-111.
- **Status: unknown / pending.** No license, permission or notice file from PORTHEON,
  XAndromedaXR or the other credited authors is present in this repository for these patch
  JSONs or for the derived 01.004 memory-patch data. Nothing in this file claims or implies
  permission to redistribute them. Obtain and record permission/license, or remove the
  affected files, before redistribution. These are byte-level patches for game executable
  offsets derived from reverse engineering; review them under the project's own distribution
  criteria (no legal conclusion is drawn here).

## 7. Optimized shaders and `shader_map.json` — provenance pending

- **In the local payload:** `shaders/` contains 45 `.spv` + 45 `.meta` files (gitignored,
  included in `PAYLOAD`); the `.meta` comments describe rewrites of PS5 shaders for 64-lane
  waves. `shader_map.json` (gitignored, in `PAYLOAD`) contains game CAS paths/offsets/sizes,
  shader hashes/digests and a `meta_b64` metadata field (see `docs/LEGAL-AUDIT.md` §4.5); the
  earlier audit found no raw executable or shader code bytes in its schema.
- **Status: pending / verify.** No shader source, rewrite scripts/compiler tooling or license
  statement for `shaders/` is tracked in Git (`source/README.md` only mentions glslang 16.7 as
  optional for shader tooling). The rights/provenance for redistributing modified SPIR-V
  shader binaries derived from the game's shaders, and for `shader_map.json`, are not
  documented here. No license text is invented for these files. Confirm corresponding
  source/rebuild path, permission/rights and whether shipping them is intended.

## 8. Screenshots, game imagery, artwork and names

- **Game screenshots:** `docs/media/` contains four tracked WebP images showing UFC 6
  gameplay, menus/settings and cinematics (`fight.webp`, `settings.webp`, `cinematic.webp`,
  `cinematic-action.webp`; ~265 KB total). They are in the public Git repository, are included
  in the Release ZIP via `git ls-files`, and are embedded in `README.md`. They depict UFC 6
  game imagery, characters, UI and trademarks and are **not** covered by the project's GPL-2.0
  license; no permission, license or release from EA or other rights holders is recorded in
  this repository. Verify the position for including them or replace them with non-game
  imagery.
- **Parsectagon artwork:** `parsectagon.png` (6,574 bytes; gitignored, in `PAYLOAD`) is
  described in `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` as lobby artwork from the
  companion Parsectagon lobby project. No separate license or permission statement for this
  artwork is tracked here — verify.
- **Names / branding:** JSON `name` fields use "EA SPORTS UFC 6" and "PORTHEON". Non-affiliation
  statements exist in `README.txt` ("Not affiliated with Sony, EA, PORTHEON or the KytyPS5
  developers."), `SECURITY.md` and `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md`; `README.md`
  does not currently contain a non-affiliation statement. Trademark/naming usage should be
  reviewed before publication.

## 9. Game files and DLSS

- **Not included:** this repository and its Release ZIP contain no UFC 6 game files
  (`eboot.bin`, `.pkg`, `.cas`, firmware, keys or other game dump data). The `dlss/` folder
  contains only the placeholder `PUT nvngx_dlss.dll HERE.txt`; no NVIDIA DLSS/Streamline
  binaries (`nvngx_dlss.dll`, `nvngx_dlssg.dll`, `sl.*.dll`, etc.) are shipped. Users must
  supply their own legally obtained game dump and any optional NVIDIA files.

## 10. Status of this notice

- Winpthreads: upstream winpthreads `COPYING` text (MIT + Lockless BSD-3-Clause parts) is
  reproduced in §1; the shipped DLL's toolchain/revision remains unrecorded — verify.
- Khronos Vulkan-Headers: upstream Apache-2.0 and MIT texts and copyright lines are
  reproduced in §3 for reference; only the compiled layer DLL ships, and whether a notice is
  required for it (plus the header revision used) remains to be verified.
- Microsoft Visual C++ runtime: terms are summarized and linked in §2 (EULA not reproduced);
  verify compliance with the Visual Studio/VC++ license terms and any notice requirement.
- AMD FidelityFX: all three DLLs are verified byte-identical to upstream FSR SDK v2.4.0
  signedbin and listed under AMD's MIT text in upstream `docs/license.md`; see §5 for
  remaining verification items (binary-redistribution terms / `3rdpartynotice.md`,
  framegeneration DLL shipping decision, version labels).
- Parsectagon (§4), PORTHEON/community patch JSONs (§6), SPIR-V shaders and `shader_map.json`
  (§7), and screenshots/`parsectagon.png`/names (§8) remain pending/verify as described
  above.
- Nothing in this file is a license grant, a legal opinion or a replacement for the
  upstream/Microsoft license texts. This file is not in `tools/build-release.py` `PAYLOAD`;
  it enters the Release ZIP only via `git ls-files` after being committed. Rebuild the Release
  ZIP, refresh `SHA256SUMS.txt` and re-check the published ZIP contents after committing.
