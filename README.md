# UFC 6 on AMD RDNA1 — KytyPS5 build (RX 5700 XT)

[![Release](https://img.shields.io/github/v/release/fernando053/kyty-ufc6-amd-rdna1?label=release&color=brightgreen)](https://github.com/fernando053/kyty-ufc6-amd-rdna1/releases/latest)
[![License: GPL-2.0](https://img.shields.io/badge/license-GPL--2.0-blue)](LICENSE.txt)
[![GPU: RX 5700 XT / RDNA1](https://img.shields.io/badge/GPU-RX%205700%20XT%20%2F%20RDNA1-red)](source/kytyps5-ufc6-rdna1.patch)
[![Game version: 01.004.000](https://img.shields.io/badge/game-01.004.000-orange)](#requirements)
[![BYO dump](https://img.shields.io/badge/game%20files-not%20included-lightgrey)](#requirements)

**Run UFC 6 (PPSA23566, update 01.004.000) on Windows with an AMD RDNA1 GPU through KytyPS5.**
This package adds the Vulkan RDNA1 barycentric layer, AMD wave64-optimized shaders, FSR 3.1.6, and tuned gameplay patches that let an RX 5700 XT run the game at 1080p output without the stock driver crashes.

<img src="docs/media/cinematic.webp" alt="UFC 6 cinematic running on RX 5700 XT via KytyPS5" width="100%">

> **No game files, firmware or keys are included.** You need your own legally obtained PS5 dump; this project never provides or links to game files, firmware, keys or piracy resources.
>
> **Unofficial community project.** Not affiliated with, sponsored by or endorsed by EA Sports, Electronic Arts, Take-Two Interactive, Sony Interactive Entertainment, UFC or AMD. All product names, trademarks, logos and game imagery belong to their respective owners. Screenshots in `docs/media/` are gameplay captures used for documentation only (see the demo media note below).

> **This Git repo is intentionally lightweight:** scripts, configs, docs, layer source and the GPL emulator source patch are tracked here; runtime binaries, `fsr/`, `shaders/` and `shader_map.json` live in the **Release ZIP** (the `dist/`/runtime files are ignored by Git).

## Download and quick start

1. **[Download the latest release ZIP](https://github.com/fernando053/kyty-ufc6-amd-rdna1/releases/latest)** (`kyty-ufc6-amd-rdna1-v1.3.5-AMD-RDNA1.zip`) and extract it to a new folder — do not run from inside the ZIP.
2. Launch with **`UFC6-Launcher.exe`** or **`Iniciar-UFC6-AMD.cmd`** — both are valid primary entries and apply the tuned AMD profile (`KYTY_PORTABILITY_FORCE=1`, FSR 3.1.6, DCE plan roots, safe skips `939730bf775eaf46,4136896e866848ff`). The rebuilt launcher applies this profile natively with the 0.7 visual patch (`ufc6-visual-01.004.json`) as default and offers an **AMD visual quality** selector under Settings > Graphics (`0.7 Default`, `0.5 Fast`, experimental `0.8 Sharp`; it falls back to 0.7 if the chosen file is missing). The wrapper (`Iniciar-UFC6-AMD.cmd` / `jogar.ps1`) applies the same AMD profile, accepts `-Quality 0.7|0.5|0.8` and extra options, and accepts a dragged/selected game folder (the folder containing `eboot.bin`, **PPSA23566 01.004.000**); you can also run `jogar.cmd -Quality 0.7`. `Otimizar-Jogar.cmd` is an optional one-click helper that checks the system/patches, offers cache prewarm and launches (0.7 default, 0.5 or experimental 0.8).
3. Optional: run `precarregar-cache.cmd -Quality 0.7` once before playing to warm the shader/pipeline cache with the same profile.
4. Game-folder fallback order for `jogar.ps1`: `-Game` > `game-dir.txt` > launcher registry `launch.path_game` > nearby `PPSA23566-app0`.

Check the SHA-256 in `SHA256SUMS.txt` inside the release assets if you want to verify the download.

## Screenshots (RX 5700 XT, 1920×1080 output)

> **Demo media note:** These images are illustrative gameplay captures from earlier test runs, not benchmark evidence. Overlay values baked into older captures can be stale: `fight.webp` is an older capture that shows ~43 fps. Current measured results on the test RX 5700 XT are **59.5 fps median / 60.0 mean** in tutorial fights with the default `0.7` + `KYTY_PORTABILITY_FORCE=1` (menus ~60, intro ~56), and **~49–53 fps** for the experimental `0.8` preset (one tutorial run, not default). See [Performance measured](#performance-measured) for current numbers and [`docs/media/README.md`](docs/media/README.md) for capture context and the replacement policy.

<table>
  <tr>
    <td width="50%"><img src="docs/media/fight.webp" alt="UFC 6 tutorial fight with FPS overlay"><br><sub>Tutorial fight — 1344×756 render + FSR 3.1.6, FPS overlay visible (older capture, ~43 fps; see demo media note)</sub></td>
    <td width="50%"><img src="docs/media/cinematic-action.webp" alt="UFC 6 cinematic action scene"><br><sub>Intro cinematic — in-engine render at 1080p output</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/media/settings.webp" alt="UFC 6 pause / settings screen"><br><sub>Settings menu — 60 fps cap (older demo capture; post-fx is restored in the current presets)</sub></td>
    <td width="50%"><img src="docs/media/cinematic.webp" alt="UFC 6 cinematic fighter"><br><sub>Cinematic lighting — RDNA1 barycentric layer active</sub></td>
  </tr>
</table>

## Performance measured

Tested on **Radeon RX 5700 XT (RDNA1, gfx1010), amdvlk 26.12.1, Ryzen 5 5600, 16 GB**, 1920×1080 output with 1344×756 internal render scale and FSR 3.1.6 (current shipped RCAS sharpness 0.0 / film grain off; the A/B figures below were measured before the 2026-12-22 sharpness/grain mitigation, whose fps impact is negligible because the FSR path is mostly inactive in the base TAAU route):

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
| **AMD shaders** | `shaders/`: 45 optimized SPIR-V + `.meta` pairs (the 44 original pairs plus the third `5429ea1e` interface `f3bbb940ab64083b`) for 64-lane waves (don’t mix with NVIDIA/main-build sets). |
| **Emulator fixes** | `kyty_emulator.exe` includes the image-release/clean-read fallback and SRT DCE plan-roots handling that remove the white-hair/flicker artifacts in fights. |
| **Visual config** | `ufc6-visual-01.004.json`: dynamic resolution off; filmic pass/vignette/lens dirt/motion blur restored; **film grain off**; **shadows High quarter + `KYTY_SHADOW_INTERVAL=2`**; depth of field restored; no crowd + crowd animation; real-time pace v3; render scale 0.7. |
| **Runtime config** | `jogar.ps1`: FSR 3.1.6 sharpness 0.0 (RCAS disabled), FXAA off, safe compute shader skips (`939730bf775eaf46, 4136896e866848ff`), DCE roots, barrier-narrowing opt-out, shadow interval 2. |
| **FSR runtime** | `fsr/`: AMD FidelityFX runtime DLLs (loader/upscaler for FSR 3.1.6 + 2.3.4, plus the framegeneration DLL which is shipped but not used because FG is disabled). License text is `fsr/LICENSE-AMD-FidelityFX.txt`; check component notices before redistribution. |
| **Helpers** | `UFC6-Launcher.exe` (rebuilt; applies the tuned AMD profile and `ufc6-visual-01.004.json` natively), `ufc6_menu_*.exe`, `ufc6_menu_layer.dll/json`, `precarregar-cache`, `jogar`. |

**Not included / not enabled:** game dumps or firmware, NVIDIA `nvngx_dlss.dll`, PS5 Pro/Trinity mode, or FSR frame generation (tested and reverted — not viable on this GPU).

## Source, GPL and reproducibility

- **Emulator changes:** `source/kytyps5-ufc6-rdna1.patch` is the full 50-file delta of `kyty_emulator.exe` against public upstream `Womack1127/KytyPS5-UFC6` commit `5a09ff29d6ecac072c028e9270c2e247c8cf3e7e` (`git apply --stat`: 2451 insertions(+), 191 deletions(-); patch SHA-256 `d37fa62ff9b1f3f980d2f602513658bf2ad638c7f465cca6eedbe5f9869a50d5`); patched tree commit `e6f7b413995362b7dace9700a588ff83a7cd2ee8` per `source/README.md`. Build instructions and helper script: `source/README.md`, `source/build.ps1`.
- **Vulkan layer:** full source in `rdna1/ufc6_barycentric_layer.cpp` (+ manifest/def).
- **Parsectagon overlay:** upstream project `thyaguster/ufc6-parsectagon-overlay` (v0.9.97); this repo ships the diff/notices and compiled overlay helpers, not the full overlay source tree.
- **License:** project code GPL-2.0 (`LICENSE.txt`); Parsectagon overlay notices and AMD FidelityFX license are included; additional component notes are in `THIRD_PARTY_NOTICES-Additional.md`. Runtime files in the Release ZIP correspond to tracked configs/scripts in this repo plus the source patch above.

## Diagnostics, benchmarks and contributing

- Summarize any launch log: `python tools/bench.py _Logs/jogar_YYYYMMDD_HHMMSS.log` (prints fps, busy/gap, p50/p95, game-time; `--selftest` for local validation).
- Run local validation: **`Validar-Repositorio.cmd`** (or `tools/validate_all.ps1`), which runs `release.py --validate-only`, PowerShell AST parsing and `game_smoke.ps1` dry-run — no GitHub Actions/billing needed. Individual tests: `python tools/smoke_check.py`, `python tools/test_launchers.py`.
- Collect GPU/driver/env/logs into a zip: `powershell -File tools/diagnose.ps1`; review before sharing (no game files/keys).
- Verify patch offsets against your own 01.004 `eboot.bin` before playing: `python tools/verify-patches.py <game-folder>` (warns on mismatches; `--strict` fails).
- Double-click entries: `UFC6-Launcher.exe` (native AMD profile + Settings > Graphics > AMD visual quality selector 0.7/0.5/0.8), `Iniciar-UFC6-AMD.cmd` (prompts 0.7/0.5 and forwards optional game path; use `jogar.ps1 -Quality 0.8` for experimental 0.8/extra options), or `Otimizar-Jogar.cmd` (one-click system/patch checks, optional prewarm and launch; see `docs/OPTIMIZER.md`); more in `docs/UX-GUIDE.md`.
- Issue forms: `.github/ISSUE_TEMPLATE/` bug and performance reports. GitHub Actions workflows are archived in `docs/ci-disabled/` (account billing lock); use `Validar-Repositorio.cmd` locally instead (see `docs/ci-disabled/README.md`).
- Docs: [Performance A/B results](docs/PERF-AB-RESULTS.md) · [Intro A/B](docs/PERF-INTRO-AB.md) · [Fidelity A/B](docs/FIDELITY-AB.md) · [Fidelity plan](docs/FIDELITY-MAX-PLAN.md) · [Hair analysis](docs/HAIR-FIDELITY-ANALYSIS.md) · [Hair f3bbb fix](docs/HAIR-F3BBB-FIX.md) · [Render analysis](docs/REA-RENDER-ANALYSIS.md) · [Texture/readback](docs/TEXTURE-READBACK-ANALYSIS.md) · [Live validation](docs/LIVE-VALIDATION.md) · [PR import test](docs/PR-IMPORT-TEST.md) · [Upstream AMD integration](docs/UPSTREAM-AMD-INTEGRATION.md) · [Parsectagon upgrade](docs/PARSECTAGON-UPGRADE.md) · [Upstream radar](docs/UPSTREAM-RADAR.md) · [Release checklist](docs/RELEASE-CHECKLIST.md) · [CI-disabled/local validation](docs/ci-disabled/README.md) · [UX guide](docs/UX-GUIDE.md) · [Known issues](docs/KNOWN_ISSUES.md) · [FAQ](docs/FAQ.md) · [Performance next steps](docs/PERFORMANCE-NEXT.md) · [Roadmap](docs/ROADMAP.md) · [Legal audit](docs/LEGAL-AUDIT.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Community posts](docs/COMMUNITY_POSTS.md) · [Media notes](docs/media/README.md) · [Changelog](CHANGELOG.md).

## Requirements

- Your own legally obtained **UFC 6 PS5 dump**: `PPSA23566`, update **01.004.000**, folder containing `eboot.bin`.
- Windows 10/11 x64.
- Vulkan-capable AMD RDNA1 driver (AMD proprietary / amdvlk).
- The launcher and `jogar.ps1` expect a 1920×1080 display; fullscreen is used.

## Tuning and troubleshooting

- **Sharper vs faster:** pick `0.7` (default, sharper), `0.5` (softer, faster; `ufc6-visual-01.004.performance.json`) or experimental `0.8` (`ufc6-visual-01.004.quality08.json`) in the launcher's Settings > Graphics > AMD visual quality selector, with `Iniciar-UFC6-AMD.cmd`/`Otimizar-Jogar.cmd` (`0.7`/`0.5`), or with `powershell -File jogar.ps1 -Quality 0.7|0.5|0.8`. Experimental `0.8` uses the original 0.8 scale; in one tutorial run it measured ~49–53 fps (busy ~15 ms, higher gap) vs ~59.5 at 0.7, so 0.7 remains default. You can also edit the constant in the JSON (`3333333F` = 0.7, `0000003F` = 0.5). Keep dynamic resolution off.
- **Launcher options:** `jogar.ps1 -Game <path>` overrides `game-dir.txt`/registry; `-DryRun` prints the command without launching; `-ForceClose` closes a stale `kyty_emulator.exe` first (never touches other apps).
- **Stuck on the intro / title screen:** make sure only **one** `kyty_emulator.exe` is running. Do not add experimental shader skips beyond `939730bf775eaf46,4136896e866848ff` — extra intro skips freeze the transition to the title screen. Close stale instances before launching again.
- **“Launcher does nothing”:** an old emulator instance is probably still running or the game folder is missing `eboot.bin`; kill `kyty_emulator.exe`, check the folder, and set the path in the launcher.
- **White hair / flickering textures in fights:** use the shipped `jogar.ps1` and `ufc6-visual-01.004.json` unchanged; they include the read fallback and DCE roots. Skipping the hair/lighting compute shaders (`5429ea1e`, `0df40019`) causes white hair by design — don’t skip them. The shipped `5429ea1e` replacements already include the 2026-12-23 white-glint/R-lobe attenuation (`out_glint * 0.25`, `out_r0 * 0.5`) for all three interfaces (including `f3bbb940ab64083b`) and the fixed `r20b-fixed` skin shaders (`2398a94b`/`72122c80`); do not replace them with older files.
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
- **Release/test automation:** `tools/release.py`, `tools/game_smoke.ps1`, `tools/replays/smoke.txt`, `docs/RELEASE-CHECKLIST.md`, and local validation via `Validar-Repositorio.cmd` / `tools/validate_all.ps1` (GitHub Actions is disabled; workflows are archived in `docs/ci-disabled/`).

## Legal and disclaimers

- **Unofficial and unaffiliated.** This is an independent community project. It is not affiliated with, sponsored by or endorsed by EA Sports, Electronic Arts, Take-Two Interactive, Sony Interactive Entertainment, UFC or AMD. All product names, trademarks, logos and game imagery belong to their respective owners; the project is independent of the upstream KytyPS5/UFC 6 projects beyond the credits and licenses noted below.
- **Demo media / screenshots.** Images under `docs/media/` are gameplay captures of UFC 6 running through KytyPS5, included to document this build. They are illustrative, not benchmark evidence or endorsements: some overlay values reflect earlier runs (for example `fight.webp` is an older ~43 fps capture), while current measured numbers are listed under [Performance measured](#performance-measured). See [`docs/media/README.md`](docs/media/README.md).
- **Bring your own dump.** You must use your own legally obtained PS5 dump of UFC 6 (`PPSA23566`, update `01.004.000`). No game files, firmware, keys or PSN credentials are included, and the project does not provide, host or link to them or to piracy resources. Never upload game dumps, keys or firmware in issues, logs or community posts.
- **Sharing logs and diagnostics.** Logs, analyzer output and ZIP bundles may contain local paths; review and redact personal information before posting. `tools/diagnose.ps1` prints a reminder to review the ZIP, and the optional `tools/flight_recorder.py` builds a redacted issue bundle.
- **No warranty.** The software is provided "as is", without warranty of any kind. Use at your own risk and back up saves or important files. Only run binaries from the official release page.

## Credits and license

- Upstream KytyPS5 UFC 6 fork: **Womack1127/KytyPS5-UFC6** (v1.3.5-testing3 base) and the KytyPS5 community.
- RDNA1 layer, shader set, configs and build fixes: this repository (source-side emulator changes are in `source/kytyps5-ufc6-rdna1.patch` with build notes in `source/README.md`).
- Parsectagon overlay diff/notices: `LICENSE-Parsectagon-Overlay.txt`, `CHANGES-Parsectagon-Overlay.txt`, `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md`.
- AMD FidelityFX runtime: `fsr/LICENSE-AMD-FidelityFX.txt`.
- Project code: **GPL-2.0** (`LICENSE.txt`).

See [`CHANGELOG.md`](CHANGELOG.md) for the release notes and [`docs/COMMUNITY_POSTS.md`](docs/COMMUNITY_POSTS.md) for the community launch drafts.
