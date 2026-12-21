# Known issues

- **Intro cinematic is CPU-bound on this setup.** On RX 5700 XT the cinematic usually sits around
  43–57 fps depending on scene/host load; menus stay at 60. Extra compute skips tested for the intro
  froze the transition to the title screen and were reverted. Do not add them.
- **Fight fps depends on render scale.** The shipped 0.7 scale + FSR 3.1.6 sharpness 1.0 gives the
  sharpest configuration tested, ~43–52 fps in the tutorial/fight under mixed host load. Use
  `jogar.ps1 -Quality 0.5` for a softer but faster image.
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
