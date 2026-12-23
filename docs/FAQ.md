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
`jogar.ps1 -Quality 0.7` (default, sharper: 1344×756 + FSR), `jogar.ps1 -Quality 0.5`
(960×540 + FSR, softer, faster), or experimental `-Quality 0.8` (`quality08.json`, 1536×864;
~49–53 fps in one tutorial run, not default), `-Quality 0.9` (`quality09.json`, 1728×972) and
`-Quality 1.0` (`quality10.json`, native 1920×1080). The 0.9/1.0 presets are experimental and
not yet runtime-measured; expect lower fps than 0.8. They target the 1920×1080 output via
FSR 3.1.6 (RCAS sharpness 0.0, sharpening disabled). All five presets restore depth of field
(`No depth of field` disabled), keep film grain off, full shadows (performance keeps High
quarter) and skip-intro mods. The launcher selector remains 0.7/0.5/0.8; use `jogar.ps1` or
the `quality-09`/`quality-10` profiles for 0.9/1.0.

**Why did my game freeze on the intro/title?**
Usually a stale emulator instance, or experimental shader-skip lists beyond
`939730bf775eaf46,4136896e866848ff`. Close emulators and launch with the shipped `jogar.ps1`;
never skip `0df40019`/`5429ea1e` (those will cause pale skin/white hair).

**Why is hair white or textures flickering?**
Use the shipped config/patch and emulator from the same release. White hair in our tests appeared
when skipping the hair compute `5429ea1e` or missing the read-fallback fix; both are fixed in the
current release. The shipped set includes five verified shader upgrades (`0df40019`, `0e9d8b7f`,
`a31f7bf9`, `df673177`, `eaa2e431`) with feature `.meta` guards, tightened subgroup guards
(`46328ab4`/`7defe0f5`/`7646d6f0` min 4, `ba78160c` min 32), and the BC6H raw-storage alias mirror
(`KYTY_BC_STORAGE_ALIAS`, default on — leave it on; see `docs/BC6H-STORAGE-FIX.md`). Attach a log
and GPU/driver version in an issue.

**Is HDR supported?**
Not yet. The launcher hides/disables the HDR toggle and never passes `--hdr`; raw `--hdr` is PQ
passthrough with no HDR→SDR tonemap, no HDR metadata and no Windows HDR check, and is unvalidated
on this GPU/display. Keep SDR. See `docs/HDR-SDR-COLOR-AUDIT.md` and `docs/LAUNCHER-HDR-GUARD.md`.

**Is depth of field on?**
Yes — all three shipped presets restore depth of field (`No depth of field` disabled). The Stage 3
A/B was neutral (tutorial 55.6 vs 55.3 fps, 0 errors). Leave it restored unless you run your own
A/B.

**Did the intro-gap experiments ship?**
No. `KYTY_GPU_IDLE_KICK=1` (T1) and the label-flush env override (T2, 500 us) did not improve intro
fps in 260 s smokes and were left off/reverted; keep the default 2000 us flush interval. See
`docs/INTRO-GAP-NEXT.md` and `docs/LABEL-FLUSH-ENV.md`.

**Is NVIDIA/DLSS supported here?**
No. `dlss/` is only a placeholder; NVIDIA users should use the main Womack/KytyPS5 build. This
release is specifically for AMD RDNA1 drivers exposing `VK_AMD_shader_explicit_vertex_parameter`.

**Where is the source?**
Emulator changes are in `source/kytyps5-ufc6-rdna1.patch` (current 52 files, 2,718 insertions(+),
209 deletions(-), patched tree `d2db8a0c`; with rebuild notes in `source/README.md`); the Vulkan
layer source is in `rdna1/`. The GPL-2.0 license applies to project code; third-party notices are
in the root files and `fsr/`.

**Hair white/flicker (5429ea1e + skin shaders):** the white crown was the view-dependent Marschner glint/R lobe amplified by aliasing at 0.7, not a missing texture. The shipped `5429ea1e35018eb5` replacements now attenuate `out_glint * 0.25` and `out_r0 * 0.5` for all three runtime interfaces (including `f3bbb940ab64083b`), and the fixed `r20b-fixed` skin shaders `2398a94b`/`72122c80` replace the old quarantined versions. Film grain is off (`No film grain` enabled) and FSR sharpness is 0.0 (RCAS mostly inert in the base TAAU route). Smoke captures show dark/normal hair and skin, 0 errors, ~55–60 fps in the tutorial; details in `docs/HAIR-FIDELITY-ANALYSIS.md` and `docs/HAIR-F3BBB-FIX.md`.

**Current build details:** 45 shader pairs with `.meta` guards (`docs/REPLACEMENT-UPGRADES.md`, `docs/SHADER-RUNTIME-B.md`), BC6H raw-storage alias (`docs/BC6H-STORAGE-FIX.md`, `docs/BC5-VIEW-AUDIT.md`), HDR guard (`docs/LAUNCHER-HDR-GUARD.md`, `docs/HDR-SDR-COLOR-AUDIT.md`), intro label-flush override (`docs/LABEL-FLUSH-ENV.md`) and guest 4A1E1FE analysis (`docs/GUEST-4A1E1FE.md`).