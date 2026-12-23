# Known issues

- **Intro cinematic is CPU-bound on this setup.** On RX 5700 XT the cinematic usually sits around
  43–57 fps depending on scene/host load; menus stay at 60. Extra compute skips tested for the intro
  froze the transition to the title screen and were reverted. Do not add them.
- **Fight fps depends on render scale.** With `KYTY_PORTABILITY_FORCE=1` (default in `jogar.ps1`)
  and 0.7 scale + FSR 3.1.6 (sharpness 0.0), tutorial median is ~59.5 fps (from 43.8 without FORCE);
  mixed host load/scenes can still vary. `jogar.ps1 -Quality 0.5` is softer/faster.
- **Tested on one GPU/driver family:** RX 5700 XT, amdvlk 26.12.1 (Windows). RX 5600/5700/5700 XT
  reports with logs are welcome; NVIDIA instructions belong to the upstream Womack build.
- **Only game update 01.004.000 RVAs are patched** in `ufc6-visual-01.004.json` and the perf/cheat
  files. Other game versions will skip unmatched cheats.
- **Cold cache / host GPU load**: first launch after deleting `_PipelineCache` must compile shaders;
  close GPU-heavy apps for stable fps. Run `precarregar-cache.cmd` once after updates.
- **No game files / no keys**: the project never provides PPSA23566 dumps or firmware.
- **PS5 Pro/Trinity mode and FSR frame generation are disabled**: tested and reverted as not viable
  on RDNA1 (slow-motion/artifacts or PSSR cost).
- **One emulator instance at a time.** A stale `kyty_emulator.exe` blocks/confuses new launches;
  `jogar.ps1 -ForceClose` closes only the emulator (never browsers).

- **Hair white/flicker fix:** shipped `5429ea1e` replacements attenuate the white Marschner glint (x0.25) and R lobe (x0.5) for all three interfaces (`ebc6`, `e2f8`, `f3bbb`); fixed `r20b-fixed` skin shaders `2398a94b`/`72122c80` replace the old quarantined versions; film grain is off. Smoke: 0 errors, ~55-60 fps tutorial, hair/skin normal.
- **HDR is not validated:** the launcher hides/disables the HDR toggle and never passes `--hdr`. Raw `--hdr` is HDR10/PQ passthrough with no HDR→SDR tonemap, no HDR metadata and no Windows/display HDR check; it can show washed/flat PQ on SDR. Keep SDR; see `docs/HDR-SDR-COLOR-AUDIT.md` and `docs/LAUNCHER-HDR-GUARD.md`.
- **Depth of field is restored:** all three presets have `No depth of field` disabled. The Stage 3 A/B was neutral in the tutorial (55.6 vs 55.3 fps, 0 errors, clean menus/brightness); it is not a guarantee on other scenes/hosts.
- **Intro gap probes negative:** T1 `KYTY_GPU_IDLE_KICK=1` gave no intro gain and stays off; T2 `KYTY_LABEL_FLUSH_INTERVAL_US=500` was slower (~54.6 vs ~56.0 fps intro; tutorial ~52–56 vs ~58) and was reverted. Keep the default 2000 us; see `docs/LABEL-FLUSH-ENV.md`.
- **Shader holds/upgrades:** five verified upgrades (`0df40019`, `0e9d8b7f`, `a31f7bf9`, `df673177`, `eaa2e431`) are shipped; remaining risky/needs-runtime candidates are held per `docs/SHADER-RUNTIME-B.md`. BC6H storage views use the raw `RGBA32_UINT` alias mirror (`KYTY_BC_STORAGE_ALIAS`, default on); leave it on to avoid the block-storage warning (`docs/BC6H-STORAGE-FIX.md`).