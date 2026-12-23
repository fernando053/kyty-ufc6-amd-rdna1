# FAQ

**Where do I get the game?**
You don't, from this project. Bring your own legally obtained UFC 6 PS5 dump
(`PPSA23566`, update `01.004.000`, folder containing `eboot.bin`). No game data, firmware or keys
are included or linked.

**Why is the first boot slower?**
Shaders and pipelines compile into `_PipelineCache/`. Run `precarregar-cache.cmd` once (it starts a
preload-only run and saves the cache), then launch normally.

**Why `jogar.cmd` says game folder not found?**
Set the folder in `game-dir.txt` (create it with the full path to the folder containing `eboot.bin`)
or in `HKCU\Software\UFC6-Kyty-Launcher` value `launch.path_game`; `jogar.ps1 -Game <path>` also works.

**How do I choose quality vs FPS?**
`jogar.ps1 -Quality 0.7` (default, sharper: 1344×756 + FSR) or `jogar.ps1 -Quality 0.5`
(960×540 + FSR, softer, faster). Both target the 1920×1080 output via FSR 3.1.6 (RCAS sharpness 0.0, sharpening disabled).

**Why did my game freeze on the intro/title?**
Usually a stale emulator instance, or experimental shader-skip lists beyond
`939730bf775eaf46,4136896e866848ff`. Close emulators and launch with the shipped `jogar.ps1`;
never skip `0df40019`/`5429ea1e` (those will cause pale skin/white hair).

**Why is hair white or textures flickering?**
Use the shipped config/patch and emulator from the same release. White hair in our tests appeared
when skipping the hair compute `5429ea1e` or missing the read-fallback fix; both are fixed in the
current release. Attach a log and GPU/driver version in an issue.

**Is NVIDIA/DLSS supported here?**
No. `dlss/` is only a placeholder; NVIDIA users should use the main Womack/KytyPS5 build. This
release is specifically for AMD RDNA1 drivers exposing `VK_AMD_shader_explicit_vertex_parameter`.

**Where is the source?**
Emulator changes are in `source/kytyps5-ufc6-rdna1.patch` (with rebuild notes); the Vulkan layer
source is in `rdna1/`. The GPL-2.0 license applies to project code; third-party notices are in the
root files and `fsr/`.


**Hair/top-of-head white or flickering (5429ea1e replacement)?**
The newer wave-size-agnostic rewrite of the hair-lighting compute `5429ea1e` produced a pale/white crown and temporal flicker on RDNA1. The shipped `shaders/5429ea1e35018eb5_iface_*.spv` are now the bit-exact cloud-16 verified replacement (cube probe swap, `min_subgroup=1/max_subgroup=128`, no forced wave32); with the same config the left fighter hair renders dark/normal and fps stays near the 0.7 profile range. Do not reintroduce the older rewritten 5429 SPIR-V.

**Hair sparkle/flicker (FSR sharpening):** the FSR RCAS sharpness=1.0 amplified specular sparkle and film-grain noise on fine hair. The shipped profile now uses `KYTY_FSR_SHARPNESS=0.0` and re-enables `No film grain`; this reduces white specks/flicker with no fps cost (slightly softer FSR output). If the gray/white crown persists, the hair-lighting replacement `5429ea1e` is still under investigation (see docs/HAIR-FIDELITY-ANALYSIS.md when available).

**Hair white/flicker fix applied (2026-12-23):** the hair-shading replacement `5429ea1e` now attenuates the white Marschner glint term (`out_glint * 0.25`) and the R lobe (`out_r0 * 0.5`), compiled from the verified cloud-16 source for both shipped interfaces. In-game tutorial captures show the left fighter with dark brown/gray-normal hair (no white crown sheen), 0 errors, ~55.4 fps median cold host. The fixed skin shaders `2398a94b`/`72122c80` (r20b-fixed) are also shipped.
