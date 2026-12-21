# UFC 6 on AMD RDNA1 — KytyPS5 build (RX 5700 XT)

[![Release](https://img.shields.io/github/v/release/fernando053/kyty-ufc6-amd-rdna1?label=release&color=brightgreen)](https://github.com/fernando053/kyty-ufc6-amd-rdna1/releases/latest)
[![License: GPL-2.0](https://img.shields.io/badge/license-GPL--2.0-blue)](LICENSE.txt)
[![GPU: RX 5700 XT / RDNA1](https://img.shields.io/badge/GPU-RX%205700%20XT%20%2F%20RDNA1-red)](source/kytyps5-ufc6-rdna1.patch)
[![Game version: 01.004.000](https://img.shields.io/badge/game-01.004.000-orange)](#requirements)
[![BYO dump](https://img.shields.io/badge/game%20files-not%20included-lightgrey)](#requirements)

**Run UFC 6 (PPSA23566, update 01.004.000) on Windows with an AMD RDNA1 GPU through KytyPS5.**
This package adds the Vulkan RDNA1 barycentric layer, AMD wave64-optimized shaders, FSR 3.1.6, and tuned gameplay patches that let an RX 5700 XT run the game at 1080p output without the stock driver crashes.

<img src="docs/media/cinematic.webp" alt="UFC 6 cinematic running on RX 5700 XT via KytyPS5" width="100%">

> **No game files, firmware or keys are included.** You need your own legally obtained PS5 dump.

> **This Git repo is intentionally lightweight:** scripts, configs, docs, layer source and the GPL emulator source patch are tracked here; runtime binaries, `fsr/`, `shaders/` and `shader_map.json` live in the **Release ZIP** (the `dist/`/runtime files are ignored by Git).

## Download and quick start

1. **[Download the latest release ZIP](https://github.com/fernando053/kyty-ufc6-amd-rdna1/releases/latest)** (`kyty-ufc6-amd-rdna1-v1.3.5-AMD-RDNA1.zip`) and extract it to a new folder — do not run from inside the ZIP.
2. Launch with **`UFC6-Launcher.exe`** or **`Iniciar-UFC6-AMD.cmd`** — both are valid primary entries and apply the tuned AMD profile (`KYTY_PORTABILITY_FORCE=1`, FSR 3.1.6, DCE plan roots, safe skips `939730bf775eaf46,4136896e866848ff`, visual patch `ufc6-visual-01.004.json`). The rebuilt launcher applies this 0.7 profile natively; use the wrapper (`Iniciar-UFC6-AMD.cmd` / `jogar.ps1`) when you want **0.5**, experimental **0.8** (`jogar.ps1 -Quality 0.8`) or extra options. The wrapper accepts a dragged/selected game folder (the folder containing `eboot.bin`, **PPSA23566 01.004.000**) and `-Quality 0.7|0.5`; you can also run `jogar.cmd -Quality 0.7`.
3. Optional: run `precarregar-cache.cmd -Quality 0.7` once before playing to warm the shader/pipeline cache with the same profile.
4. Game-folder fallback order for `jogar.ps1`: `-Game` > `game-dir.txt` > launcher registry `launch.path_game` > nearby `PPSA23566-app0`.

Check the SHA-256 in `SHA256SUMS.txt` inside the release assets if you want to verify the download.

## Screenshots (RX 5700 XT, 1920×1080 output)

<table>
  <tr>
    <td width="50%"><img src="docs/media/fight.webp" alt="UFC 6 tutorial fight with FPS overlay"><br><sub>Tutorial fight — 1344×756 render + FSR 3.1.6, FPS overlay visible</sub></td>
    <td width="50%"><img src="docs/media/cinematic-action.webp" alt="UFC 6 cinematic action scene"><br><sub>Intro cinematic — in-engine render at 1080p output</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/media/settings.webp" alt="UFC 6 pause / settings screen"><br><sub>Settings menu — 60 fps cap, no post-fx blur</sub></td>
    <td width="50%"><img src="docs/media/cinematic.webp" alt="UFC 6 cinematic fighter"><br><sub>Cinematic lighting — RDNA1 barycentric layer active</sub></td>
  </tr>
</table>

## Performance measured

Tested on **Radeon RX 5700 XT (RDNA1, gfx1010), amdvlk 26.12.1, Ryzen 5 5600, 16 GB**, 1920×1080 output with 1344×756 internal render scale and FSR 3.1.6 sharpness 1.0:

| Scene | FPS (typical) | Notes |
|---|---:|---|
| Menus / title | **60.0** | 60 Hz cap, FXAA off |
| Intro cinematic | **~56** | CPU gpu-gap (~4–5 ms) is the remaining limit; extra intro skips freeze title (not used) |
| Tutorial / fight | **~59.5 median / 60 mean** | `0.7` + default `KYTY_PORTABILITY_FORCE=1` (applied by both `UFC6-Launcher.exe` and `jogar.ps1`; A/B: 43.8 → 59.5 fps, gpu-busy 21.35 → 15.45 ms); p95 35 → 19 ms, 0 errors |

Lowering the render scale constant in `ufc6-visual-01.004.json` to `0.5` gets closer to 60 fps in fights with a softer image; `0.7` is the sharper default. The experimental `-Quality 0.8` preset measured ~49–53 fps in one tutorial run (not default). Host GPU load and cold pipeline cache can move the numbers a few percent.

## What this build fixes and includes

| Area | Included |
|---|---|
| **RDNA1 Vulkan layer** | `rdna1/ufc6_barycentric_layer.{cpp,dll,json}`: rewrites `SPV_KHR_fragment_shader_barycentric` to `VK_AMD_shader_explicit_vertex_parameter`, reports the KHR feature without crashing the AMD driver, and guards the FSR frame-generation draw-without-bind crash. |
| **AMD shaders** | `shaders/`: 44 optimized SPIR-V + `.meta` pairs for 64-lane waves (don’t mix with NVIDIA/main-build sets). |
| **Emulator fixes** | `kyty_emulator.exe` includes the image-release/clean-read fallback and SRT DCE plan-roots handling that remove the white-hair/flicker artifacts in fights. |
| **Visual config** | `ufc6-visual-01.004.json`: dynamic resolution off, no motion blur, no film grain, no filmic pass, no vignette, no lens dirt, no depth of field, no crowd + crowd animation, real-time pace v3, render scale 0.7. |
| **Runtime config** | `jogar.ps1`: FSR 3.1.6 sharpness 1.0, FXAA off, safe compute shader skips (`939730bf775eaf46, 4136896e866848ff`), DCE roots, barrier-narrowing opt-out, shadow interval 0. |
| **FSR runtime** | `fsr/`: AMD FidelityFX runtime DLLs (loader/upscaler for FSR 3.1.6 + 2.3.4, plus the framegeneration DLL which is shipped but not used because FG is disabled). License text is `fsr/LICENSE-AMD-FidelityFX.txt`; check component notices before redistribution. |
| **Helpers** | `UFC6-Launcher.exe` (rebuilt; applies the tuned AMD profile and `ufc6-visual-01.004.json` natively), `ufc6_menu_*.exe`, `ufc6_menu_layer.dll/json`, `precarregar-cache`, `jogar`. |

**Not included / not enabled:** game dumps or firmware, NVIDIA `nvngx_dlss.dll`, PS5 Pro/Trinity mode, or FSR frame generation (tested and reverted — not viable on this GPU).

## Source, GPL and reproducibility

- **Emulator changes:** `source/kytyps5-ufc6-rdna1.patch` is the full 42-file / ~1287-line delta of `kyty_emulator.exe` against public upstream `Womack1127/KytyPS5-UFC6` commit `5a09ff29d6ecac072c028e9270c2e247c8cf3e7e`; patched tree commit `dbe90d01c2ea9e83bb231df9da4ba70b6b73742d`. Build instructions and helper script: `source/README.md`, `source/build.ps1`.
- **Vulkan layer:** full source in `rdna1/ufc6_barycentric_layer.cpp` (+ manifest/def).
- **Parsectagon overlay:** upstream project `thyaguster/ufc6-parsectagon-overlay` (v0.9.97); this repo ships the diff/notices and compiled overlay helpers, not the full overlay source tree.
- **License:** project code GPL-2.0 (`LICENSE.txt`); Parsectagon overlay notices and AMD FidelityFX license are included; additional component notes are in `THIRD_PARTY_NOTICES-Additional.md`. Runtime files in the Release ZIP correspond to tracked configs/scripts in this repo plus the source patch above.

## Diagnostics, benchmarks and contributing

- Summarize any launch log: `python tools/bench.py _Logs/jogar_YYYYMMDD_HHMMSS.log` (prints fps, busy/gap, p50/p95, game-time; `--selftest` for CI).
- Run local invariant/launcher tests: `python tools/smoke_check.py` and `python tools/test_launchers.py` (hermetic dry-run tests, 24 checks, no game launch).
- Collect GPU/driver/env/logs into a zip: `powershell -File tools/diagnose.ps1`; review before sharing (no game files/keys).
- Verify patch offsets against your own 01.004 `eboot.bin` before playing: `python tools/verify-patches.py <game-folder>` (warns on mismatches; `--strict` fails).
- Double-click entries: `UFC6-Launcher.exe` (native AMD profile) or `Iniciar-UFC6-AMD.cmd` (prompts 0.7/0.5 and forwards optional game path; use `jogar.ps1` for 0.8 experimental/extra options; see `docs/UX-GUIDE.md`).
- Issue forms: `.github/ISSUE_TEMPLATE/` bug and performance reports; CI `.github/workflows/validate.yml` checks JSON, PowerShell syntax and the benchmark helper on pushes/PRs.
- Docs: [Performance A/B results](docs/PERF-AB-RESULTS.md) · [UX guide](docs/UX-GUIDE.md) · [Known issues](docs/KNOWN_ISSUES.md) · [FAQ](docs/FAQ.md) · [Performance next steps](docs/PERFORMANCE-NEXT.md) · [Roadmap](docs/ROADMAP.md) · [Legal audit](docs/LEGAL-AUDIT.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Community posts](docs/COMMUNITY_POSTS.md) · [Changelog](CHANGELOG.md).

## Requirements

- Your own legally obtained **UFC 6 PS5 dump**: `PPSA23566`, update **01.004.000**, folder containing `eboot.bin`.
- Windows 10/11 x64.
- Vulkan-capable AMD RDNA1 driver (AMD proprietary / amdvlk).
- The launcher and `jogar.ps1` expect a 1920×1080 display; fullscreen is used.

## Tuning and troubleshooting

- **Sharper vs faster:** `powershell -File jogar.ps1 -Quality 0.7` (default, sharper) or `-Quality 0.5` (softer, faster; uses `ufc6-visual-01.004.performance.json`). Experimental `-Quality 0.8` uses the original 0.8 scale (`ufc6-visual-01.004.quality08.json`); in one tutorial run it measured ~49–53 fps (busy ~15 ms, higher gap) vs ~59.5 at 0.7, so 0.7 remains default. You can also edit the constant in the JSON (`3333333F` = 0.7, `0000003F` = 0.5). Keep dynamic resolution off.
- **Launcher options:** `jogar.ps1 -Game <path>` overrides `game-dir.txt`/registry; `-DryRun` prints the command without launching; `-ForceClose` closes a stale `kyty_emulator.exe` first (never touches other apps).
- **Stuck on the intro / title screen:** make sure only **one** `kyty_emulator.exe` is running. Do not add experimental shader skips beyond `939730bf775eaf46,4136896e866848ff` — extra intro skips freeze the transition to the title screen. Close stale instances before launching again.
- **“Launcher does nothing”:** an old emulator instance is probably still running or the game folder is missing `eboot.bin`; kill `kyty_emulator.exe`, check the folder, and set the path in the launcher.
- **White hair / flickering textures in fights:** use the shipped `jogar.ps1` and `ufc6-visual-01.004.json` unchanged; they include the read fallback and DCE roots. Skipping the hair/lighting compute shaders (`5429ea1e`, `0df40019`) causes white hair by design — don’t skip them.
- **Low fps / image too soft:** run `precarregar-cache.cmd` after first install, close other GPU-heavy apps (browsers/OBS), and try render scale 0.5.
- **Logs and cache:** created at runtime in `_Logs/`, `_PipelineCache/`, `_TempData/`, `_SaveData/` and ignored by `.gitignore`. Delete them freely.
- More details: [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) and [docs/FAQ.md](docs/FAQ.md).


## Creative tools and extras

- **One-click optimizer:** `Otimizar-Jogar.cmd` / `tools/optimize_play.ps1` — detects GPU/driver/VRAM/top GPU apps, verifies 01.004 patches, offers optional prewarm, then launches (docs/OPTIMIZER.md).
- **Shareable benchmark card:** `tools/bench_card.py <log> --out-prefix card` (Markdown/HTML/JSON/PNG + tier); **visual regression:** `tools/visual_regression.py --baseline/--candidate` and heuristic `--hair-check` (docs/BENCHMARK.md).
- **Website / compatibility:** static GitHub Pages-ready pages in `docs/site/` (overview, compatibility matrix, how the RDNA1 barycentric layer works).
- **Portable installer/updater:** `Instalar-UFC6-AMD.cmd` (`-CreateShortcut`, `-CleanCaches`, `-CheckUpdate`, `-Uninstall`, `-DryRun`) and **creator comparison cards** `tools/creator_card.py` (docs/SITE-INSTALLER.md).
- **Shader A/B lab:** `tools/shader_ab.py` (validate/prepare/compare with rollback, selftest 118 checks; docs/SHADER-AB.md).
- **Innovative extras:** `tools/visual_guard.py` (temporal flicker/white-hair heuristics, docs/VISUAL-GUARD.md), `tools/port_patches.py` (signature/context patch porting to new eboots, docs/PATCH-PORTING.md), `tools/ufcprofile.py` + `profiles/*.ufcprofile.json` (validated community profiles/leaderboard, docs/UFCPROFILE.md), `tools/companion_server.py` (loopback live telemetry dashboard) and `tools/flight_recorder.py` (redacted issue bundle), docs/COMPANION.md.
- **Release/test automation:** `tools/release.py`, `tools/game_smoke.ps1`, `tools/replays/smoke.txt`, `docs/RELEASE-CHECKLIST.md`, plus CI release-source workflow.

## Credits and license

- Upstream KytyPS5 UFC 6 fork: **Womack1127/KytyPS5-UFC6** (v1.3.5-testing3 base) and the KytyPS5 community.
- RDNA1 layer, shader set, configs and build fixes: this repository (see `docs/RDNA1-ADAPTATION.diff` for the source-side RDNA1 changes).
- Parsectagon overlay diff/notices: `LICENSE-Parsectagon-Overlay.txt`, `CHANGES-Parsectagon-Overlay.txt`, `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md`.
- AMD FidelityFX runtime: `fsr/LICENSE-AMD-FidelityFX.txt`.
- Project code: **GPL-2.0** (`LICENSE.txt`).

See [`CHANGELOG.md`](CHANGELOG.md) for the release notes and [`docs/COMMUNITY_POSTS.md`](docs/COMMUNITY_POSTS.md) for the community launch drafts.
