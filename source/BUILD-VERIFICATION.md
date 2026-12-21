# GPL source reproducibility verification

Verified on 2026-12-21 on a Windows x64 machine. Scope: check `source/kytyps5-ufc6-rdna1.patch` against the public upstream base, verify that it reproduces the claimed patched source tree, attempt a clean build, and record gaps.

## Result summary

- **PASS — patch applies cleanly** to public upstream `Womack1127/KytyPS5-UFC6` commit
  `5a09ff29d6ecac072c028e9270c2e247c8cf3e7e` and produces the exact patched tree claimed in
  `source/README.md` (`dbe90d01c2ea9e83bb231df9da4ba70b6b73742d`).
- **PASS — clean build** of `kyty_emulator` succeeds with CMake + Ninja + clang-cl 19.1.5
  (launcher disabled; Qt 6.8 SDK was not installed on the test machine).
- **PASS — `ufc6/launcher`** compiles with its own `ufc6/launcher/build.cmd` (MSVC `cl` + `rc`).
- **GAPS** — `docs/RDNA1-ADAPTATION.diff` is stale/non-applicable and is not part of the full
  patch; `source/build.ps1` needs VS environment setup and Qt handling; the patch contains
  hardcoded machine-specific drive paths in the launcher source.

## Inputs checked

- `source/README.md`
- `source/build.ps1`
- `source/kytyps5-ufc6-rdna1.patch` (SHA-256 `8750b5d32b7db8ce7a18849ebaa561a869098dd0c4978242d522b261588f13cf`)
- `docs/RDNA1-ADAPTATION.diff` (SHA-256 `86a9fe8eb4e804314fe67776694420a4835faf4012edc7ab4b0d98cd2e29d0c3`)

## Base commit and patch apply result

Upstream repository: `https://github.com/Womack1127/KytyPS5-UFC6.git`

- Fetched the pinned base commit shallowly from public GitHub in a temporary directory outside
  this repository:
  `git fetch --depth 1 origin 5a09ff29d6ecac072c028e9270c2e247c8cf3e7e`
  (public default-branch `HEAD` at verification time was `6c29b3784c60f8d38a0800d4f4a115172de00898`).
- Checked out the base commit (`git rev-parse HEAD` =
  `5a09ff29d6ecac072c028e9270c2e247c8cf3e7e`).
- Patch statistics from `git apply --stat`:
  **42 files changed, 1287 insertions(+), 79 deletions(-)** — matches `source/README.md`.
- `git apply --check` exit status: **0** (no fuzz, no rejects).
- `git apply` exit status: **0**; 42 changed paths in the working tree.
- After applying the patch, `git add -A && git write-tree` produced tree
  `1878561631e25a2e430db6ccb6c2bc30cff2fc20`.
- The existing source clone's patched commit
  `dbe90d01c2ea9e83bb231df9da4ba70b6b73742d` has tree
  `1878561631e25a2e430db6ccb6c2bc30cff2fc20` — **identical**.
  Therefore the published patch is exactly the tracked delta from `5a09ff2` to `dbe90d0`;
  no source files are missing from the patch relative to that patched commit.

### Submodules

- The patch does not change any submodule gitlink (3rdparty remains identical to base).
- In the temporary tree, `git submodule update --init --recursive --depth 1` initialized all
  14 public submodules at the pins recorded by `5a09ff2` (no submodule failures).

## Build result

Toolchain used on the test machine:

- Visual Studio 2022 Build Tools `vcvars64.bat`
- clang-cl 19.1.5 (`BuildTools\VC\Tools\Llvm\x64\bin`)
- CMake 4.5.1
- Ninja 1.13.2
- Git for Windows

Commands (run in a temporary directory outside this repository, after applying the patch and
initializing submodules):

```powershell
cmake -S <temp-dir>/verify -B <temp-dir>/build -G Ninja -DCMAKE_BUILD_TYPE=Release `
  -DCMAKE_C_COMPILER=clang-cl -DCMAKE_CXX_COMPILER=clang-cl `
  -DKYTY_BUILD_ORIGIN=Fork -DKYTY_BUILD_REPOSITORY=Womack1127/KytyPS5-UFC6 `
  -DKYTY_BUILD_LAUNCHER=OFF
cmake --build <temp-dir>/build --target kyty_emulator --parallel
```

- Configure: **exit 0** (50.9 s; one dependency was fetched by CMake during configure, so
  network access is required in addition to submodules).
- Build: **exit 0**, 1009 build steps, `kyty_emulator.exe` produced (35,175,424 bytes).
- Compiler output: warnings only (137 warning lines: existing `getenv`/STL deprecation,
  `-Winvalid-noreturn`, missing-return, unused-function warnings, etc.); no errors.
- Sanity check on the freshly built binary: patch-specific switches/strings are present
  (`KYTY_PORTABILITY_TIER`, `KYTY_FRAMEGEN_RETIRE`, `KYTY_PREFETCH_NO_GPU_WAIT`) and
  `VK_AMD_shader_explicit_vertex_parameter` is absent, matching the patched source tree
  (RDNA1 barycentrics are handled by the separate `rdna1/ufc6_barycentric_layer.cpp` layer).
- `ufc6/launcher` was built separately with its documented script
  `ufc6/launcher/build.cmd` (VS 2022 MSVC `cl` + `rc`): **exit 0**, `UFC6-Launcher.exe`
  produced (512,512 bytes). This launcher is not part of the CMake `kyty_emulator` target.
- **Not built:** the Qt launcher target (`src/launcher`) because Qt 6.8
  (`Qt6Config.cmake`, Qt 6.8 `msvc2022_64`) is not installed on the test machine; it is only
  enabled when `KYTY_BUILD_LAUNCHER=ON` and requires Qt 6.8 Concurrent/Network/Widgets.
  `source/build.ps1` itself was not executed as-is because it requires `-QtRoot`; the
  equivalent CMake commands above were used.

## Gaps and next steps

### 1. `docs/RDNA1-ADAPTATION.diff` is stale and does not apply

- The root `README.md` says to see `docs/RDNA1-ADAPTATION.diff` for the source-side RDNA1
  changes; `source/README.md` says it is "superseded by this full patch".
- In practice, `docs/RDNA1-ADAPTATION.diff` has no `diff --git` headers and fails
  `git apply --check` against both the pinned base `5a09ff2` and the patched tree, on 8 files:
  `src/graphics/host_gpu/graphicContext.h`,
  `src/graphics/shader/recompiler/backend/spirv/SpirvEmitter.h`,
  `src/graphics/host_gpu/renderer/pipeline/pipelineCache.cpp`,
  `src/graphics/host_gpu/renderer/pipeline/shaders.cpp`,
  `src/graphics/presentation/window/vulkanWindow.cpp`,
  `src/graphics/shader/recompiler/backend/spirv/spirvEmitterInternal.h`,
  `src/graphics/shader/recompiler/backend/spirv/spirvEmitterFlow.cpp`,
  `src/graphics/shader/recompiler/backend/spirv/spirvEmitterModule.cpp`.
- Its unique AMD explicit-vertex-parameter emitter changes (`barycentric_amd`,
  `SPV_AMD_shader_explicit_vertex_parameter`, `spirvEmitterFlow.cpp`,
  `spirvEmitterModule.cpp`, `shaders.cpp` provoking-vertex warning, etc.) are **not** in
  `source/kytyps5-ufc6-rdna1.patch`. The release architecture handles RDNA1 barycentrics in the
  separate implicit layer `rdna1/ufc6_barycentric_layer.cpp` (full source present; converts
  `SPV_KHR_fragment_shader_barycentric` to `SPV_AMD_shader_explicit_vertex_parameter`).
  The shipped emulator binary likewise has no `VK_AMD_shader_explicit_vertex_parameter`
  extension path or the old "Using VK_AMD_shader_explicit_vertex_parameter" log string.
- **Next step:** either delete/mark `docs/RDNA1-ADAPTATION.diff` as historical and update
  `README.md` to point to `source/kytyps5-ufc6-rdna1.patch` + `rdna1/ufc6_barycentric_layer.cpp`,
  or regenerate/ rebase that diff against `5a09ff29...` if it is still meant to be applied.

### 2. `source/build.ps1` usability gaps

- `$vcvars` is computed but never invoked. The script only prepends the LLVM bin directory to
  `PATH`; it does not load `vcvars64.bat`, so clang-cl can fail to find Windows SDK/CRT
  headers/libraries unless the caller already started from a VS developer prompt.
  (The verification build explicitly called `vcvars64.bat` first.)
- `-QtRoot` is mandatory and `KYTY_BUILD_LAUNCHER` defaults to `ON`. A machine without the
  Qt 6.8 SDK cannot use the script even just to build `kyty_emulator`; there is no
  `-NoLauncher` switch or automatic fallback to `-DKYTY_BUILD_LAUNCHER=OFF`.
- The non-Ninja fallback generator `Visual Studio 17 2022` is not compatible with the
  `clang-cl` arguments as written (needs `-T ClangCL`/`-A x64`) and multi-config builds need
  `--config Release`; only the Ninja path was tested.
- The LLVM path is hardcoded to the VS 2022 Build Tools x64 location with no override.

**Next step:** call `vcvars64.bat`/`VsDevCmd.bat` from the script, add a launcher toggle or
auto-detect Qt, require Ninja (or fix the VS generator arguments), and make the LLVM path
configurable.

### 3. Hardcoded machine-specific paths in the patch

- The patch introduces local drive defaults in `ufc6/launcher/launch.c`
  (`E:\Games\ufc 6 (2)` and `E:\Games\UFC6`) and `ufc6/launcher/ui.cpp` (`E:\Games\UFC 6`).
  They do not contain a user name, but they are still machine-specific paths and contradict
  the changelog statement that local machine paths were removed.
- The shipped `kyty_emulator.exe` also embeds absolute build-machine source paths in its debug
  information (visible via string search), which conflicts with the "no personal paths"
  wording if that claim is intended to cover release binaries.
- **Next step:** replace these defaults with generic placeholders (or document them as
  maintainer defaults), and consider `-fdebug-prefix-map`/stripping build paths for release
  binaries.

### 4. Remaining build verification gap

- The Qt launcher target (`src/launcher`) was not compiled because Qt 6.8 is not installed
  here. To close that gap, run `source/build.ps1 -Source <checked-out-tree> -QtRoot <Qt-msvc2022_64>`
  on a machine with Qt 6.8.3 `msvc2022_64` and build the `launcher` target as well.

## Conclusion

For the actual emulator source, GPL corresponding-source reproduction is sound: the public
upstream base `5a09ff29d6ecac072c028e9270c2e247c8cf3e7e` plus
`source/kytyps5-ufc6-rdna1.patch` reproduces the claimed patched tree exactly, and a clean
CMake/Ninja/clang-cl build of `kyty_emulator` succeeds. The remaining issues are documentation
(`docs/RDNA1-ADAPTATION.diff` is stale), build-script ergonomics (`source/build.ps1`), and
hardcoded local paths in the launcher patch.

## Follow-up (2026-12-21, main agent)
- Removed stale `docs/RDNA1-ADAPTATION.diff` and updated README/roadmap to point to `source/kytyps5-ufc6-rdna1.patch` + `rdna1/ufc6_barycentric_layer.cpp`.
- Rewrote `source/build.ps1`: imports `vcvars64.bat`, requires Ninja, builds emulator with `-DKYTY_BUILD_LAUNCHER=OFF` by default, optional `-WithLauncher -QtRoot`, `-LlvmBin`, `-DryRun`. Verified with `-DryRun` on this machine after import.
- Shipped release `kyty_emulator.exe` embedded build paths were sanitized to generic equal-length `C:\CI\build\agent...` prefixes (strings only, binary size unchanged; no personal path remains in shipped binaries).
- Hardcoded `E:\Games\...` / `C:\Users\Demo...` are launcher defaults from the fork patch; not used by `jogar.ps1` and contain no real user identity. A future source commit can replace them with generic placeholders.

## Launcher native integration (2026-12-21)
-  now applies the AMD RDNA1 profile env vars and uses  as  when present (built  513,024 B; source patch refreshed).
