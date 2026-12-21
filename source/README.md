# Source for the AMD RDNA1 emulator changes (GPL-2.0)

`kytyps5-ufc6-rdna1.patch` is the complete delta of `kyty_emulator.exe` relative to the
public Womack1127/KytyPS5-UFC6 `test-1.3.5` snapshot used as the base.

- Upstream base: `https://github.com/Womack1127/KytyPS5-UFC6` commit
  `5a09ff29d6ecac072c028e9270c2e247c8cf3e7e` (v1.3.5-testing3 base).
- Patched tree commit: `dbe90d01c2ea9e83bb231df9da4ba70b6b73742d` (42 files, ~1287 insertions).

The patch includes:
- image release/idle texture cache changes ported from upstream PRs #2551/#1395;
- graphics + shader journal/preload (`_PipelineCache/PPSA23566.shaders` / `.gfx`) and in-game
  preload counters;
- RDNA1 portability profile option for PPSA23566 and the clean/ordinary read fallback in
  `ResourceMaterialization.cpp` that fixes fight flicker/white hair;
- `ufc6/` launcher integration used by the release helpers.

The Vulkan implicit layer (`ufc6_barycentric_layer`) source is directly in `../rdna1/`
(no patch needed). `../docs/RDNA1-ADAPTATION.diff` is the earlier standalone RDNA1 shader-profile
delta and is superseded by this full patch.

## Rebuild on Windows x64

Requirements: VS 2022 Build Tools with clang-cl 19.x, CMake 4.x + Ninja, Python, Git,
Qt 6.8.3 `msvc2022_64`, glslang 16.7 (optional for shader tooling), and the repo submodules.

```powershell
git clone https://github.com/Womack1127/KytyPS5-UFC6.git k
cd k
git checkout 5a09ff29d6ecac072c028e9270c2e247c8cf3e7e
git submodule update --init --recursive
git apply --stat ../source/kytyps5-ufc6-rdna1.patch   # inspect
git apply ../source/kytyps5-ufc6-rdna1.patch
# then configure/build with clang-cl + Ninja + Qt:
#   cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release \
#     -DCMAKE_C_COMPILER=clang-cl -DCMAKE_CXX_COMPILER=clang-cl \
#     -DCMAKE_PREFIX_PATH=<Qt6>/lib/cmake -DKYTY_BUILD_ORIGIN=Fork \
#     -DKYTY_BUILD_REPOSITORY=Womack1127/KytyPS5-UFC6
#   cmake --build build --target kyty_emulator --parallel
```

`source/build.ps1 -Source <checked-out-tree> -QtRoot <Qt-msvc2022_64>` automates the configure/build
using LLVM's clang-cl from Build Tools; adjust paths if your toolchain differs. The release ZIP's
`kyty_emulator.exe` was produced from this patched tree on 2026-12-19/21.

License: GPL-2.0, same as the upstream project (`../LICENSE.txt`). If you redistribute the binary,
these sources/patch + the public upstream base satisfy the corresponding-source requirement.
