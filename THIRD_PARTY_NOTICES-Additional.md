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

> **Update 2026-12-23 (local notice/legal pass):** current local hashes, forwarder/bridge
> findings, Parsectagon helper-binary status and the pending external items were re-checked
> against the repository only (no network verification in this pass). Sections 1, 3, 4, 5, 6,
> 7, 8 and 10 were updated where facts changed; anything still requiring an external
> permission, license confirmation or legal decision is marked **PENDING** below rather than
> being treated as cleared. Nothing in this file is a license grant or legal advice.

## 1. MinGW-w64 winpthreads runtime (`libwinpthread-1.dll`)

- **Shipped:** `libwinpthread-1.dll` at the repository root (236,544 bytes; SHA-256
  `2e5a66b30d73b968c5066c1d7123eb713d29ae28ffb9a9905521a6241f4dcdb3`; gitignored,
  listed in `tools/build-release.py` `PAYLOAD`, therefore included in the Release ZIP).
- **It is a bridge/forwarder, not a stock winpthreads DLL:** the PE export table has 135
  exports and every one is a forwarder to `ufc6_pthread_original.<name>` (e.g.
  `ufc6_pthread_original.pthread_create`). Strings include `Mingw-w64 runtime failure:`,
  `libwinpthread-1.dll` and `libwinpthread-1.pdb`; there is no `GCC:` identification
  string, no version resource and no Authenticode signature. The actual pthread
  implementation is the user-supplied original DLL, which this package does not ship.
  Import/reference strings for `libwinpthread-1.dll` are present in the shipped
  `kyty_emulator.exe` and `ufc6_menu_config.exe`. The bridge's own source/license is not
  tracked in this repository; `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` describes the
  upstream overlay bridge, and `docs/PARSECTAGON-UPGRADE.md` records this local DLL as a
  forwarder. **PENDING (external/source verification):** record the bridge source/terms
  and which MinGW-w64/winpthreads build supplied it if exact attribution is required.
- **Not shipped:** the original `ufc6_pthread_original.dll` (90,084 bytes locally;
  SHA-256 `78ebbc1480d62098aa66307db2ff139abc07c137bc188f5b73bf7b131492932c`) is not
  listed in `tools/build-release.py` `PAYLOAD` and is forbidden by `tools/release.py`, so
  it is not in the Release ZIP, matching the statement in
  `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` that the original winpthreads DLL is not
  distributed. A gitignored local copy remains in this working folder only.
- **License (verified upstream 2026-12-21):** winpthreads is a library inside the
  MinGW-w64 project (https://www.mingw-w64.org/, source at
  https://github.com/mingw-w64/mingw-w64, directory
  `mingw-w64-libraries/winpthreads`). The top-level mingw-w64 `COPYING` is the Zope Public
  License 2.1 except for parts marked otherwise, but the winpthreads library has its own
  `COPYING`: an MIT-style permission notice (`Copyright (c) 2011 mingw-w64 project`) plus a
  BSD-3-Clause notice for parts derived from Lockless Inc.'s "Posix Threads library for
  Microsoft Windows" (`(C) 2010 Lockless Inc.`). Individual source files also carry
  MIT-style headers (e.g. `thread.c`: `Copyright (c) 2011-2016, 2026 mingw-w64 project`).
  The upstream winpthreads `COPYING` text, fetched 2026-12-21 from
  https://raw.githubusercontent.com/mingw-w64/mingw-w64/master/mingw-w64-libraries/winpthreads/COPYING,
  is reproduced below for the user-supplied original winpthreads runtime and any
  winpthreads-derived code. **License notice text is present; provenance/revision
  confirmation remains open as above.**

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
  shipped `kyty_emulator.exe` and `ufc6_menu_icons.exe`; the `ufc6_menu_icons.exe` PyInstaller
  bundle also has `VCRUNTIME140.dll` / `VCRUNTIME140_1.dll` TOC entries (see §4). Local SHA-256:
  `msvcp140.dll` `0f885b509a685d2bbfa652fed26b5fb31d88fbdab0a978c641d1c7b8aa460aa9`;
  `msvcp140_atomic_wait.dll` `640b2aefced484d0368eea5bdd06addd0658a3a70a49256e560d6923b404a479`;
  `msvcp140_codecvt_ids.dll` `f2069a52880ec885ee7f0511186100eb7fada0411a2b4948fafea7735b878a18`;
  `vcruntime140.dll` `d5e4d9a3e835fa679450145d6a7d94e36573a509317111904d9b3712c30d9066`;
  `vcruntime140_1.dll` `1f2d41c4aa5db0bc33ebf7b66d72943a817d7ce6cbe880502a9403823633093f`.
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
  reproduced here). **Status: terms summary and EULA link are present; PENDING (maintainer/legal
  confirmation):** verify that the package maintainer built or obtained these files as a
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
  `rdna1/ufc6_barycentric_layer.dll` (SHA-256
  `8d9b50d06c0190e2d15a8de2f4eca63d705e152c719e9252edfeef0122cf1d9e`) is not recorded; the
  source build comment in `rdna1/ufc6_barycentric_layer.cpp` shows only
  `clang -shared ... -I<vulkan-headers>/include` (source SHA-256
  `64e5458e8afb12decf503afcde15fb173e5592ae7938bd05d57305e2a48fdd17`).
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
  not the headers. **Status: upstream Apache-2.0/MIT texts and copyright lines are present in
  this notice; PENDING (maintainer/legal):** record the header revision used for the build,
  decide which offered license (Apache-2.0 or MIT) was relied on given the GPL-2.0-only layer
  source, and confirm whether any Apache-2.0/MIT notice obligation applies to the compiled
  DLL. Do not treat the presence of these texts as a completed notice determination.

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

## 4. Parsectagon overlay and shipped helper binaries — upstream source only; provenance pending

- **Upstream project:** Parsectagon overlay 0.9.97 by thyaguster (GPL-2.0) —
  https://github.com/thyaguster/ufc6-parsectagon-overlay. The public repository was checked on
  2026-12-21: it is public, active, and its GitHub license metadata is `GPL-2.0`
  (`GNU General Public License v2.0`). A tag `v0.9.97` was observed at commit
  `6a63c4b12afcecded3fbce03427c117afcd7847f` (release "v0.9.97 — Fight Night Update",
  published 2026-12-07). That revision is recorded as an **upstream reference observation**,
  not as a proven exact source pin: no branch/tag/commit pointer is tracked in this
  repository, and `CHANGES-Parsectagon-Overlay.txt` says this package was rebuilt on
  2026-12-09 with later edits through 2026-12-11. Clean applicability of
  `parsectagon-overlay-kyty-changes.patch` to that tag snapshot and the exact build source of
  the local helpers are **not verified**.
- **Upstream acknowledgement:** the upstream v0.9.98 release notes (2026-12-17) credit "the
  KytyPS5-UFC6 project for the launcher-switch integration and its Fight speed shortcut
  changes", i.e. the kind of changes listed in `CHANGES-Parsectagon-Overlay.txt` were later
  taken upstream.
- **In this repository:** `LICENSE-Parsectagon-Overlay.txt` (GPL-2.0 text),
  `CHANGES-Parsectagon-Overlay.txt`, the 7-file diff
  `parsectagon-overlay-kyty-changes.patch`, `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md`, and
  compiled overlay binaries in the Release ZIP `PAYLOAD`. `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md`
  was adapted from the upstream notice and now has a scope note stating that upstream paths
  (`src/assets`, `vendor/...`, `runtime-licenses/`, `patcher_core.py`) are not present here.
- **Not mirrored here:** the full Parsectagon overlay source tree is not included in this
  repository or its Release ZIP; the upstream project above is the corresponding-source
  reference for the GPL-2.0 overlay. **PENDING (external/source):** pin the verified upstream
  revision and mirror or attach the matching source for the local changes/helpers before
  redistribution; confirm the upstream tag/release remains available.
- **Local helper binaries — verified hashes and provenance status (from
  `docs/PARSECTAGON-UPGRADE.md` and local SHA-256):**

  | File | Size (B) | Local SHA-256 | Provenance / notice status |
  |---|---|---|---|
  | `version.dll` | 1,705,984 | `4bc7674690eb937899043a419a921c25051108fb10c5df6551952aa49d4224ac` | Local build strings `Overlay build 0.9.97.`, `KytyPS5-UFC6.`; per `CHANGES` rebuilt 0.9.97 with the local diff. Differs from upstream 0.9.100; no upstream 0.9.97 manifest match recorded. Source/license coverage of local rebuild unverified. |
  | `winmm.dll` | 227,840 | `9c9c83630e1976463f413ca7843c53757927dc411a85e2259be66c66c53a99ec` | Upstream overlay startup bridge/proxy; differs from upstream 0.9.100; local build source not documented here. |
  | `ufc6_menu_layer.dll` | 299,520 | `37ed52dd9dda90d8860f43f2a1672cd3af530880b0d42b703157c35125328fdc` | Differs from upstream 0.9.100; local build source not documented here; pairs with `ufc6_menu_layer.json` (377 B, SHA-256 `f6ecd912285675f8e6c96fc65688dea8a6f50e307d33c3450e91367efdb1385f`, identical to upstream 0.9.100 `dist/ufc6_menu_layer.json`, layer name `VK_LAYER_UFC6_quit_menu`). |
  | `ufc6_menu_config.exe` | 144,896 | `c4bf17b28cc7170bdf4200c240f8251b266f248c9f062b693b4e8b6e67a9cf66` | Custom Kyty-patched rebuild per `docs/PARSECTAGON-UPGRADE.md`; contains two .NET/test-fixture wide strings `C:\Users\PrivateName\...` marked "must never be included" / "Unrelated private-game-content" (non-personal test literals, not real user paths). Source not tracked here. |
  | `ufc6_menu_icons.exe` | 32,892,079 | `522a38274488e045bf793a1e0e5e6a93e1ef8bf756db4bc948d07d035af6db5c` | Local hash matches upstream v0.9.97 icons helper per `docs/PARSECTAGON-UPGRADE.md`. It is a PyInstaller bundle (strings include `PyInstaller`, `python314.dll`, `python3.dll`, Pillow/`PIL` modules, Tcl/Tk, and TOC entries `runtime-licenses\Pillow-LICENSE.txt`, `PyInstaller.txt`, `Python-Additional-Notices.txt`, `Python.txt`, `Tcl-Tk.txt`, `THIRD-PARTY-NOTICES.md`). Those loose notice files are **not present** in this repository or ZIP; upstream notice refers to `vendor/xbox-icons/THIRD-PARTY-NOTICES.md` and `runtime-licenses/`. **PENDING:** include the required bundled-runtime notices or withhold/replace this helper. |
  | `ufc6_menu_restart.exe` | 269,824 | `47f0b0f4c62ef6f522958f0ef4a34e518403c2c3803a7087d8d87a5e914b7acd` | Differs from upstream 0.9.100; contains PDB name `ufc6_menu_restart.pdb` (not a user path); local build source not documented here. |

- **Overall Parsectagon status: PENDING (external/upstream + legal).** For the GPL-2.0 overlay
  and helper binaries: (a) the full upstream source is not mirrored here and the local
  helper rebuilds are not proven to match a pinned upstream snapshot; (b) notice coverage for
  the helper binaries (especially the PyInstaller/CPython/Pillow/Tcl-Tk bundle inside
  `ufc6_menu_icons.exe` and the custom `ufc6_menu_config.exe`/`version.dll` rebuilds) is
  incomplete; (c) artwork permission for `parsectagon.png` is unverified (§8). Recommendation:
  **withhold/remove the affected helper binaries and `parsectagon.png` from redistribution
  until the upstream revision/source correspondence and third-party notices are confirmed**
  (or obtain documented permission), then rebuild the rules/notices. Do not describe these
  binaries as verified corresponding source.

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
  (SHA-256 `a0532bf4b8fb9df3fee122dea822957e2d309414208bada8b6ce03542dfff05e`) is ignored in Git
  by `.gitignore` rule `/fsr/`, so it is not in the public Git repository and reaches the
  Release ZIP only because `tools/build-release.py` walks `fsr` from `PAYLOAD`. A **tracked root
  mirror** was added in this pass as `LICENSE-AMD-FidelityFX.txt` (byte-identical, same
  SHA-256); the `.gitignore` rule was not edited in this pass (`fsr/*.dll` narrowing is still
  recommended). (e) Version labels: `README.txt` "FSR SDK 2.4.0" matches the upstream release;
  `README.md`'s "FSR 3.1.6 + 2.3.4" are effect versions included in FSR SDK 2.4.0 (upstream
  GPUOpen/FFX API documentation describes the upscaler DLL as providing AMD FSR Upscaling 4.1.2
  with FSR 3.1.6 and 2.3.4, and the framegeneration DLL as providing AMD FSR Frame Generation
  4.0.2/4.0.0 Swapchain with FSR Frame Generation 3.1.6/3.1.7; the loader is documented only
  as a small loader DLL with no effect code, and its 1.0.2 version comes from the binary's
  file version, not AMD docs); the license header lists loader 1.0.2 and upscaler 4.1.2
  (framegeneration 4.0.2 listed in the appended inventory note); `CHANGELOG.md` uses the
  generic "AMD FidelityFX SDK runtime". (f) Current repository wording: `README.md` line 65
  says the framegeneration DLL is "shipped but not used because FG is disabled", matching
  `docs/KNOWN_ISSUES.md`; `README.txt` still lists "FSR frame generation" under "Not included"
  (line ~151), which is ambiguous given the DLL is in `PAYLOAD` — clarify that wording when
  edits are permitted (not changed in this pass).
- **Overall AMD status: NOTICE/INVENTORY PRESENT; PENDING (external AMD/legal confirmation +
  maintainer payload decision).** The MIT text in `fsr/LICENSE-AMD-FidelityFX.txt` / root
  `LICENSE-AMD-FidelityFX.txt` and §5 inventory identify all three DLLs and their upstream
  v2.4.0 match, but the governing-terms caveat above is unresolved. Recommendation:
  **withhold/remove `fsr/amd_fidelityfx_framegeneration_vk.dll` from the release payload
  until AMD's governing terms are confirmed and a runtime need is demonstrated (frame
  generation is documented disabled), or, if kept, include the full upstream
  `docs/license.md` binary-redistribution terms and `3rdpartynotice.md`.**

## 6. PORTHEON and community memory-patch JSONs — licensing pending

- **In this repository / payload:** `portheon-patch.json` (name `PORTHEON`, id `PPSA23566`,
  version `01.006.000`, credits `["PORTHEON"]`), `ufc6-visual-01.004.json`,
  `ufc6-visual-01.004.performance.json` and `ufc6-visual-01.004.quality08.json` (credits
  `REA/Ghidra + portheon 01.006 analog ports (01.004 byte-verified)`),
  `ufc6-cheats-01.004.json` and `ufc6-perf-01.004.json` (credits `Kyty 2P session`).
  `README.txt` credits PORTHEON by XAndromedaXR, Danteh3-lab and Gabo-111.
- **Repository-documented origin of the cheats (not a license grant):** `docs/UPSTREAM-RADAR.md`
  §5.2 and summary items identify `Danteh3-lab/kytyps5-2player-patch`
  (https://github.com/Danteh3-lab/kytyps5-2player-patch; GitHub license metadata observed as
  `GPL-2.0` on 2026-12-21) as the upstream source of the 01.004 cheat options
  ("Real-time game speed v3", "No crowd", "No crowd + no crowd animation", "Unlock all
  fighters") and as the source of known 01.004/01.005 pace addresses ported into
  `src/loader/gamePatch.cpp`. No copy of that project's GPL-2.0 license text or corresponding
  source is tracked in this repository, and the JSONs are not byte-identical redistributions of
  the upstream file; treat this as attribution/verification context only. **PENDING:** confirm
  the license/notice obligation and provenance for the derived `ufc6-cheats-01.004.json` (and
  the pace data in the source patch), and include any required license/notice/source.
- **Status: unknown / pending (external permission or removal).** No license, permission or
  notice file from PORTHEON, XAndromedaXR or the other credited authors is present in this
  repository for `portheon-patch.json`, the `ufc6-visual-01.004*.json` presets or the other
  derived 01.004 memory-patch data. Nothing in this file claims or implies permission to
  redistribute them. Obtain and record permission/license, or **remove/withhold the affected
  files**, before redistribution. These are byte-level patches for game executable offsets
  derived from reverse engineering; review them under the project's own distribution criteria
  (no legal conclusion is drawn here).

## 7. Optimized shaders and `shader_map.json` — provenance pending

- **In the local payload:** `shaders/` contains 45 `.spv` + 45 `.meta` files (gitignored,
  included in `PAYLOAD`); the `.meta` comments describe rewrites of PS5 shaders for 64-lane
  waves (and subgroup/feature guards). `shader_map.json` (2,023,648 bytes; SHA-256
  `222cd1e95534569cedcf7ac1d4627a8455ed5ede982b2be917e57bd1f8eee24e`; gitignored, in
  `PAYLOAD`) contains game CAS paths/offsets/sizes, shader hashes/digests and a `meta_b64`
  metadata field (see `docs/LEGAL-AUDIT.md` §4.5); the earlier audit found no raw executable
  or shader code bytes in its schema.
- **Lab notes found in the repository (not a license):** `docs/REPLACEMENT-UPGRADES.md` and
  `docs/SHADER-RUNTIME-B.md` document that lab sources lived in an external source clone
  (`ufc6/lab/study*/...`, `lab/amd-audit/replace-amd2`, `lab/study16`, `study17`, `study20`),
  were recompiled with glslang 16.7.0 (`glslang.exe --target-env vulkan1.3 -V`), and record
  per-file hashes; e.g. five `.spv` upgrades (`0df40019`, `0e9d8b7f`, `a31f7bf9`, `df673177`,
  `eaa2e431`) and hand-written post-FX GLSL (`eb327e4a`). That lab source tree, the rewrite
  scripts and compiler tooling are **not tracked** in this repository, and `shader_map.json`
  holds game CAS layout/digests/metadata rather than shader source.
- **Status: PENDING (provenance/rights; external source or removal).** No shader source,
  rewrite scripts/compiler tooling or license statement for `shaders/` or `shader_map.json`
  is tracked in Git (`source/README.md` only mentions glslang 16.7 as optional for shader
  tooling). The rights/provenance for redistributing modified SPIR-V shader binaries derived
  from the game's shaders, and for `shader_map.json`, are not documented or licensed here. No
  license text is invented for these files. Confirm corresponding source/rebuild path,
  permission/rights and whether shipping them is intended; **withhold/remove them from
  redistribution until provenance/rights are resolved or documented**, or publish the
  corresponding source/rebuild path and any permission.

## 8. Screenshots, game imagery, artwork and names

- **Game screenshots:** `docs/media/` contains **14 tracked WebP images** plus
  `docs/media/README.md` showing UFC 6 gameplay, menus/settings, captures and cinematics:
  `fight.webp`, `settings.webp`, `cinematic.webp`, `cinematic-action.webp`,
  `amd-prs-fight.webp`, `amd-prs-tutorial.webp`, `fidelity-baseline-tutorial.webp`,
  `fidelity-postfx-tutorial.webp`, `fidelity-shadows-i2-tutorial.webp`,
  `hair-glintfix.webp`, `hair-skinfixed.webp`, `pr-test-cinematic.webp`,
  `pr-test-fight.webp` and `pr-test-tutorial.webp`. They are in the public Git repository,
  are included in the Release ZIP via `git ls-files`, and are embedded/linked in `README.md`
  and other docs. They depict UFC 6 game imagery, characters, UI and trademarks and are
  **not** covered by the project's GPL-2.0 license; no permission, license or release from EA
  or other rights holders is recorded in this repository. **PENDING:** verify the position
  for including them, obtain permission, or replace/withhold them with non-game imagery.
- **Parsectagon artwork:** `parsectagon.png` (6,574 bytes; SHA-256
  `9d2e1e294c3cc345bd20e72380f9c8cd64ed772a6938c67a59d7cbe51294f0cb`; gitignored, in `PAYLOAD`)
  is described in `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` as lobby artwork from the
  companion Parsectagon lobby project; the same hash appears as `installer/assets/overlay.png`
  in the upstream 0.9.100 release ZIP per `docs/PARSECTAGON-UPGRADE.md`. No separate license
  or permission statement for this artwork is tracked here. **PENDING (external permission):**
  obtain documented permission/license or **withhold/replace `parsectagon.png`** before
  redistribution; do not assume GPL-2.0 covers this artwork.
- **Names / branding:** JSON `name` fields use "EA SPORTS UFC 6" and "PORTHEON". Non-affiliation
  statements are present in `README.md` (lines 16 and 121: "Unofficial community
  project"/"Unofficial and unaffiliated"), `README.txt`, `SECURITY.md` and
  `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md`. A non-affiliation statement is **not** a
  trademark license or permission for game imagery; trademark/naming review remains
  **PENDING** before commercial redistribution.

## 9. Game files and DLSS

- **Not included:** this repository and its Release ZIP contain no UFC 6 game files
  (`eboot.bin`, `.pkg`, `.cas`, firmware, keys or other game dump data). The `dlss/` folder
  contains only the placeholder `PUT nvngx_dlss.dll HERE.txt`; no NVIDIA DLSS/Streamline
  binaries (`nvngx_dlss.dll`, `nvngx_dlssg.dll`, `sl.*.dll`, etc.) are shipped. Users must
  supply their own legally obtained game dump and any optional NVIDIA files.

## 10. Status of this notice (updated 2026-12-23)

**Notice text / links present in this repository (re-checked; no external confirmation claimed):**
- **Winpthreads (§1):** upstream winpthreads `COPYING` text (MIT + Lockless BSD-3-Clause parts)
  is reproduced. The shipped `libwinpthread-1.dll` is a 135-export forwarder to
  `ufc6_pthread_original.*`; the original winpthreads DLL is not shipped and is forbidden in
  the release ZIP. Bridge source/terms and the exact original winpthreads revision remain
  unrecorded — verify if exact attribution is required.
- **Microsoft Visual C++ runtime (§2):** versions, SHA-256 hashes, signatures and the
  Microsoft Learn redistributable rules are summarized; the Visual C++ Runtime EULA is linked,
  not reproduced. Confirmation that the maintainer is a licensed Visual Studio user, the files
  are unmodified copies, and any notice requirement remains **PENDING (maintainer/legal)**.
- **Khronos Vulkan-Headers (§3):** upstream Apache-2.0 and MIT texts and copyright lines are
  reproduced for reference; the headers are not redistributed. Header revision used to build
  `rdna1/ufc6_barycentric_layer.dll`, license election (Apache-2.0 or MIT) and whether a
  notice obligation applies to the compiled DLL remain **PENDING (maintainer/legal)**.
- **AMD FidelityFX (§5):** all three DLLs are verified byte-identical to upstream FSR SDK
  v2.4.0 signedbin and listed under AMD's MIT text in upstream `docs/license.md`. The
  `fsr/LICENSE-AMD-FidelityFX.txt` MIT text + inventory note (and its tracked root mirror
  `LICENSE-AMD-FidelityFX.txt`) identify all three DLLs and the caveat that the upstream
  default binary-only redistribution section may also govern. **PENDING (external AMD/legal):**
  confirm governing terms and whether upstream `docs/license.md` binary-redistribution terms
  and/or `3rdpartynotice.md` must accompany the DLLs; decide/recommend withholding
  `amd_fidelityfx_framegeneration_vk.dll` while frame generation is disabled.

**Items still requiring external permission, source/notice verification or legal decision:**
- **Parsectagon overlay and helper binaries (§4):** upstream repository is public GPL-2.0 and
  tag `v0.9.97` observed at `6a63c4b1...`; full source is not mirrored here and the local
  helper binaries (except `ufc6_menu_icons.exe`, whose hash matches upstream v0.9.97 per
  `docs/PARSECTAGON-UPGRADE.md`) are not proven to match a pinned upstream snapshot.
  `ufc6_menu_icons.exe` is a PyInstaller bundle whose runtime notices are not shipped as loose
  files. **Recommendation: withhold/remove the affected helper binaries until source/notice
  correspondence is verified, or obtain permission/documentation.**
- **Parsectagon artwork (§8):** `parsectagon.png` has no recorded license/permission; it
  matches upstream artwork by hash. **PENDING (external permission); withhold/replace unless
  documented permission is obtained.**
- **PORTHEON / community JSONs (§6):** no license/permission file for `portheon-patch.json`,
  derived `ufc6-visual-01.004*.json` or `ufc6-perf-01.004.json`; `ufc6-cheats-01.004.json`
  attribution/provenance from `Danteh3-lab/kytyps5-2player-patch` (GPL-2.0 metadata observed)
  needs license/notice/source confirmation. **PENDING; obtain permission/license or
  remove/withhold affected files.**
- **Shaders / `shader_map.json` (§7):** lab notes document original lab paths/hashes but no
  shader source, rewrite scripts/tooling or license is tracked; rights to derived SPIR-V and
  `shader_map.json` are undocumented. **PENDING; withhold/remove or document
  provenance/rights and corresponding source/rebuild path.**
- **Screenshots / names (§8):** 14 `docs/media/*.webp` captures have no recorded
  permission/license and are not covered by GPL-2.0; disclaimers exist in `README.md`,
  `README.txt`, `SECURITY.md` and `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` but are not
  trademark/imagery permissions. **PENDING.**

**Verification/release mechanics:** `THIRD_PARTY_NOTICES-Additional.md` and
`THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` are Git-tracked and enter the Release ZIP via
`git ls-files`; `LICENSE-AMD-FidelityFX.txt` is a new tracked root mirror (same bytes as
`fsr/LICENSE-AMD-FidelityFX.txt`, which remains ignored because of `/fsr/` in `.gitignore`).
Rebuild the Release ZIP, refresh `SHA256SUMS.txt` and re-check the published ZIP contents
after committing. Nothing in this file is a license grant, a legal opinion, legal clearance
or a replacement for the upstream/Microsoft license texts; see `docs/LEGAL-AUDIT.md` §10 and
`docs/LEGAL-FINAL.md` for the consolidated status and pending actions.
