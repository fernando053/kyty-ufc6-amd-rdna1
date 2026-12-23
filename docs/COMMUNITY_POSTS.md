# Community launch kit

Copy/paste drafts for announcing the release. Keep the tone technical and honest: this
build was only verified on **Radeon RX 5700 XT + amdvlk 26.12.1** (Ryzen 5 5600, 16 GB,
Windows 10/11 x64, 1920×1080 fullscreen). Other RDNA1 cards are wanted, not confirmed.

## Ground rules (read before posting anywhere)

- **No piracy, no dump links, ever.** Never upload, request or link game dumps, `eboot.bin`,
  firmware, keys, PSN credentials or "where to download" resources. Every post says bring
  your own legally obtained PS5 dump of UFC 6 (`PPSA23566`, update `01.004.000`). The project
  ships no game files.
- **Check each community's self-promotion and emulation rules first.** Many franchise and
  platform subreddits ban emulation or piracy-adjacent posts; ask mods or skip that venue if
  rules are unclear. Disclose that you maintain the project when posting.
- **Keep numbers current and limited to what was measured.** Do not claim other GPUs or
  drivers were verified, do not invent 0.5 fps numbers, and note that 0.8 is experimental.
- **Demo media is illustrative.** The repo screenshots are gameplay captures for
  documentation, and `fight.webp` is an older ~43 fps capture. Use the current measured
  numbers below in posts, not the overlay in that old image.
- **Review logs/diagnostics before sharing.** Logs and ZIPs may contain local paths; remove
  personal info before posting and never attach dumps or keys.

## Current facts to use in any post

- **Release:** `v1.3.5-AMD-RDNA1`
  - Repo: https://github.com/fernando053/kyty-ufc6-amd-rdna1
  - Release ZIP: https://github.com/fernando053/kyty-ufc6-amd-rdna1/releases/latest
  - Game support: `PPSA23566`, update `01.004.000` only (your own legally obtained dump).
- **Verified host:** Radeon RX 5700 XT (RDNA1, gfx1010), amdvlk 26.12.1, Ryzen 5 5600,
  16 GB RAM, Windows 10/11 x64, 1920×1080 fullscreen output, FSR 3.1.6 sharpness 0.0.
- **Performance with default `KYTY_PORTABILITY_FORCE=1` (0.7 preset):**
  - Tutorial fights: **59.5 fps median / 60.0 fps mean** (A/B without FORCE: 43.8 median /
    41.6 mean; gpu-busy 21.35 → 15.45 ms/frame; p95 35 → 19 ms; 0 Error/Fatal).
  - Menus/title: ~60 fps (60 Hz cap). Intro cinematic: **~56 fps** (CPU submission-gap bound;
    FORCE does not change it). Pre-fight transitions can dip to ~43 fps.
  - Experimental 0.8 preset: **~49–53 fps in one tutorial run** (heavier, not default).
  - 0.5 preset: softer image, lower render load; not separately benchmarked in the A/B logs.
- **What's included:**
  - RDNA1 Vulkan layer (KHR fragment-shader barycentrics → AMD explicit vertex parameter),
    source in `rdna1/`.
  - 45 precompiled 64-lane wave shaders (44 original + the third 5429ea1e interface) + `shader_map.json`,
    with per-pair `.meta` feature/subgroup guards and five verified upgrades (0df40019, 0e9d8b7f,
    a31f7bf9, df673177, eaa2e431); subgroup guards tightened on 46328ab4/7defe0f5/7646d6f0 (min 4)
    and ba78160c (min 32).
  - Visual presets: film grain off; filmic pass/vignette/lens dirt/motion blur and depth of field
    restored (`No depth of field` disabled); High quarter shadows + `KYTY_SHADOW_INTERVAL=2`;
    dynamic resolution and crowd off; render scale 0.7/0.5/0.8 per preset.
  - BC6H raw-storage alias fallback (`KYTY_BC_STORAGE_ALIAS`, default on: raw `RGBA32_UINT` mirror;
    the block-storage warning is gone).
  - FSR 3.1.6 upscaling and three visual presets (0.7 default, 0.5 fast/soft, 0.8
    experimental). FSR frame generation and PS5 Pro/Trinity mode are disabled.
  - Rebuilt `UFC6-Launcher.exe`: applies the tuned AMD profile natively, hides/disables the
    unvalidated HDR toggle (it never passes `--hdr`; keep SDR) and exposes Settings > Graphics >
    **AMD visual quality** selector (`0.7 Default`, `0.5 Fast`, `0.8 Sharp` experimental; falls
    back to 0.7 if the chosen file is missing).
  - Wrapper `Iniciar-UFC6-AMD.cmd` / `jogar.ps1` (same profile, `-Quality 0.7|0.5|0.8`,
    `-Game`, `-DryRun`, `-ForceClose`), one-click `Otimizar-Jogar.cmd` (system/patch checks,
    optional prewarm, launch; default 0.7), and `precarregar-cache.cmd` cache prewarm.
  - Portable maintenance helper `Instalar-UFC6-AMD.cmd` and source deltas:
    `source/kytyps5-ufc6-rdna1.patch` (GPL-2.0 emulator delta; 52 files, 2,718 insertions(+),
    209 deletions(-), patched tree `afe6e52`) and `rdna1/` layer source.
  - Bonus tools: log summarizer/bench cards (`tools/bench.py`, `tools/bench_card.py`),
    visual guard/regression (`tools/visual_guard.py`, `tools/visual_regression.py`),
    community profiles (`tools/ufcprofile.py`, `profiles/`), local companion dashboard +
    anonymized flight recorder (`tools/companion_server.py`, `tools/flight_recorder.py`),
    patch porting (`tools/port_patches.py`), shader A/B lab (`tools/shader_ab.py`).
- **Not included:** game files, firmware, keys, PSN credentials, NVIDIA `nvngx_dlss.dll` or
  Streamline files, HDR10 output (unvalidated; launcher toggle hidden/disabled). No game files
  are ever distributed or linked.
- **Current release artifacts (2026-12-23):** `kyty_emulator.exe` 35,234,816 B SHA-256
  `217e5461d00e7041244208fb040cc4e2581fbb0dfa868ea006761176f19b835c`; `UFC6-Launcher.exe`
  516,608 B SHA-256 `7a217b99f1dcb93e0ebb5872bf4651f65c9344841b5f9d4932407242191ad853`;
  Release ZIP SHA-256 `6709f06f6cb59d361bc9e47ffccee1d4087c04954b1f298f90c2e00656473fbf`.

## Reddit — r/emulation (technical post)

**Title:** `KytyPS5 UFC 6 on AMD RDNA1 (RX 5700 XT): Vulkan barycentric layer, 45 wave64 shaders, FSR 3.1.6`

**Body:**

> I packaged my RDNA1 work for UFC 6 (PPSA23566, 01.004.000) on KytyPS5. The shipped
> emulator path needed `VK_KHR_fragment_shader_barycentric`, which the AMD proprietary
> driver does not expose, so I added an implicit Vulkan layer that rewrites those SPIR-V
> modules to `VK_AMD_shader_explicit_vertex_parameter` (plus narrow amdvlk driver guards).
> The package also includes 45 precompiled 64-lane wave shaders (44 original + third 5429 interface), FSR 3.1.6 sharpness 0.0,
> tuned visual patches (filmic/vignette/lens dirt/motion blur restored, film grain off, dynamic res off) and a cache-prewarm script.
>
> Tested on RX 5700 XT + amdvlk 26.12.1, Ryzen 5 5600, 16 GB, 1920×1080 fullscreen:
> - Default 0.7 preset + `KYTY_PORTABILITY_FORCE=1` (applied by the launcher/wrappers):
>   **~59.5 fps median / 60.0 mean** in tutorial fights (A/B without FORCE: 43.8 median),
>   menus ~60 fps, intro ~56 fps (CPU-bound; FORCE doesn't change it).
> - Experimental 0.8 preset: ~49–53 fps in one tutorial run (not default).
> - 0.5 preset: softer/faster option, not separately benchmarked.
>
> The rebuilt `UFC6-Launcher.exe` applies the AMD profile natively and has a Settings >
> Graphics > AMD visual quality selector (0.7/0.5/0.8). `Iniciar-UFC6-AMD.cmd`/`jogar.ps1`
> do the same with `-Quality`, and `Otimizar-Jogar.cmd` is a one-click check/prewarm/launch
> helper.
>
> BYO legally obtained dump; no game files or firmware are in the repo or release.
> Release: https://github.com/fernando053/kyty-ufc6-amd-rdna1/releases/latest
> Feedback/issues with logs (reviewed for personal paths) welcome, especially RX
> 5600/5700/5700 XT results. Screenshots in the repo are illustrative; the old `fight.webp`
> overlay shows an earlier ~43 fps run, not the current numbers.

**Notes:** r/emulation rules usually allow technical emulator/plugin releases but not piracy
or dump requests; use the right flair and answer "where do I get the game" with "own legal
dump" — never post links or offers.

## Reddit — r/AMD (showcase/tech)

**Title:** `UFC 6 at 1080p on a 2019 RX 5700 XT (RDNA1) via KytyPS5, custom Vulkan layer + FSR 3.1.6`

**Body:**

> Hobby project for RDNA1 owners: the emulator path for UFC 6 required
> `VK_KHR_fragment_shader_barycentric`, which the AMD driver doesn't expose. I wrote an
> implicit Vulkan layer that rewrites those SPIR-V modules to
> `VK_AMD_shader_explicit_vertex_parameter`, added 45 AMD 64-lane optimized shaders (44 original + third 5429 interface) and
> tuned the settings (0.7 render scale + FSR 3.1.6 sharpness 0.0).
>
> Measured on an RX 5700 XT + amdvlk 26.12.1 at 1920×1080 output: menus ~60 fps, intro
> ~56 fps (CPU-bound), tutorial fights **~59.5 fps median / 60.0 mean** with the default
> `KYTY_PORTABILITY_FORCE=1` profile. Experimental 0.8 preset measured ~49–53 fps in one
> run; 0.5 is the softer/faster option (not separately benchmarked).
>
> The rebuilt launcher applies the AMD profile natively and includes an AMD visual quality
> selector (0.7 default / 0.5 fast / 0.8 experimental). There's also a `jogar.ps1` wrapper
> and a one-click `Otimizar-Jogar.cmd` helper (system/patch checks, optional cache prewarm,
> launch). Source, release and GPL emulator delta:
> https://github.com/fernando053/kyty-ufc6-amd-rdna1
> No game files are included; bring your own legally obtained dump. It's an unofficial
> community project, not affiliated with AMD, EA Sports, Take-Two or Sony. Other RDNA1
> results welcome.

## Reddit — r/UFC (rules caution)

**Title:** `UFC 6 running on PC on an RX 5700 XT via an unofficial KytyPS5 RDNA1 build (no game files)`

**Body:**

> Mods: this is an unofficial community emulation project, not a commercial port — please
> remove it if it breaks subreddit rules; I checked the rules and am happy to take it down.
>
> It's the KytyPS5 emulator running UFC 6 with a custom AMD Vulkan layer, 64-lane optimized
> shaders and FSR 3.1.6. On an RX 5700 XT I get ~60 fps menus, ~56 fps intro and ~59.5 fps
> median / 60 mean in tutorial fights at 1080p output with the default 0.7 profile; the
> experimental 0.8 preset measured ~49–53 fps in one run. The launcher applies the AMD
> profile natively and has a 0.7/0.5/0.8 visual quality selector; there are also wrapper and
> one-click `Otimizar-Jogar.cmd` helpers.
>
> No game files, keys or firmware are included or linked — you need your own legally
> obtained PS5 dump of UFC 6 (PPSA23566, update 01.004.000). Project and details:
> https://github.com/fernando053/kyty-ufc6-amd-rdna1
> Not affiliated with EA Sports, Take-Two, Sony or UFC.

**Notes:** many franchise subreddits ban emulation/piracy talk outright. Check the rules,
message the mods first, or post only in a general gaming/PC thread if rules are unclear.
Never mention, request or link dump sources.

## X / Twitter (short post)

**Short version (fits the 280-character limit):**

> UFC 6 at 1080p on a 2019 RX 5700 XT (RDNA1) via KytyPS5: Vulkan layer, 45 wave64 shaders, FSR 3.1.6. ~59.5 median/60 mean fps fights, ~56 intro, 60 menus. Launcher+wrapper+Otimizar-Jogar. BYO dump, no game files: https://github.com/fernando053/kyty-ufc6-amd-rdna1 #UFC6 #AMD

**Longer version (Threads/Mastodon/X Premium):**

> UFC 6 (PS5, update 01.004.000) running at 1080p on a 2019 AMD RX 5700 XT (RDNA1) via
> KytyPS5. Added a Vulkan barycentric layer that rewrites KHR barycentrics to AMD explicit
> vertex parameters, 45 wave64 optimized shaders (44 original + third 5429 interface), FSR 3.1.6 and tuned visual presets.
> Default 0.7 + FORCE: ~59.5 fps median / 60 mean in fights, ~56 intro, 60 menus.
> Experimental 0.8: ~49–53 fps in one run. Rebuilt launcher applies the AMD profile natively
> with a 0.7/0.5/0.8 visual quality selector; wrapper and one-click Otimizar-Jogar helper
> included. BYO legally obtained dump; no game files distributed. Not affiliated with EA
> Sports, Take-Two, Sony or UFC.
> https://github.com/fernando053/kyty-ufc6-amd-rdna1
> #UFC6 #AMD #RDNA1 #RX5700XT #KytyPS5 #Emulation #FSR

## YouTube / Shorts description

> **UFC 6 on PC on a 2019 RX 5700 XT (RDNA1) via KytyPS5 — RDNA1 community build**
>
> Running UFC 6 (PS5, update 01.004.000) at 1920×1080 output through KytyPS5 with a custom
> Vulkan barycentric layer (KHR → AMD explicit vertex parameter), 45 AMD 64-lane shaders
> (44 + third 5429 interface), FSR 3.1.6 sharpness 0.0 and tuned visual patches (film grain off;
> filmic/vignette/lens dirt/motion blur restored, High quarter shadows, dynamic resolution off).
>
> Settings shown: default 0.7 render scale + KYTY_PORTABILITY_FORCE=1, 60 Hz cap. Measured
> on RX 5700 XT + amdvlk 26.12.1: menus ~60 fps, intro ~56 fps (CPU-bound), tutorial fights
> ~59.5 fps median / 60.0 mean. Experimental 0.8 preset measured ~49–53 fps in one run;
> 0.5 is the softer/faster option (not separately benchmarked).
>
> The rebuilt launcher applies the AMD profile natively and has an AMD visual quality
> selector (0.7 Default / 0.5 Fast / 0.8 Sharp experimental). Wrapper `Iniciar-UFC6-AMD.cmd`
> / `jogar.ps1` and one-click `Otimizar-Jogar.cmd` are included.
>
> Own legally obtained game dump required — no game files, firmware or keys are included or
> linked. Unofficial community project; not affiliated with or endorsed by EA Sports,
> Electronic Arts, Take-Two Interactive, Sony Interactive Entertainment or UFC. Gameplay
> footage/imagery is used for documentation; overlay values in older clips may differ from
> current measurements.
>
> Project + release: https://github.com/fernando053/kyty-ufc6-amd-rdna1
> Chapters: 0:00 intro / 0:20 launcher & settings / 0:40 fight / 1:00 notes

## Discord / forum blurb

> **UFC 6 on AMD RDNA1 (KytyPS5) — public release for RX 5600/5700/5700 XT**
> RDNA1 build with a Vulkan barycentric layer (KHR → AMD explicit vertex parameter), 45
> AMD 64-lane shaders (44 original + third 5429 interface), FSR 3.1.6 and visual presets (0.7 default / 0.5 faster-softer / 0.8
> experimental). On RX 5700 XT + amdvlk 26.12.1 at 1080p output: ~60 fps menus, ~56 fps
> intro, ~59.5 fps median / 60.0 mean in tutorial fights with default 0.7 +
> `KYTY_PORTABILITY_FORCE=1`; experimental 0.8 measured ~49–53 fps in one tutorial run.
> The rebuilt `UFC6-Launcher.exe` applies the AMD profile natively with an AMD visual quality
> selector (0.7/0.5/0.8); wrapper `Iniciar-UFC6-AMD.cmd`/`jogar.ps1` and one-click
> `Otimizar-Jogar.cmd` (checks + optional cache prewarm + launch) are included. Bonus tools
> for logs, bench cards, visual guard, community profiles and anonymized issue bundles are
> in `tools/`.
> Bring your own legally obtained 01.004.000 dump; no game files are distributed or linked.
> Repo/release: https://github.com/fernando053/kyty-ufc6-amd-rdna1
> Logs/issues for other RDNA1 cards welcome (review logs for personal paths first).
> Unofficial community project; not affiliated with EA Sports, Take-Two, Sony or UFC.

## Suggested posting order

1. Confirm the GitHub Release asset is live and matches the latest build so every link has
   the ZIP, changelog and source patch.
2. Post **r/emulation** first (technical audience), then **r/AMD** with a screenshot/clip
   or the honest perf summary, then **X/Shorts**.
3. Only post to **r/UFC** (or other franchise communities) after checking rules/asking mods
   — treat removal as expected and never argue or repost if mods decline.
4. Reply with concrete details (render scale, FSR, FORCE, layer, RDNA1 limitation), correct
   any stale numbers from early drafts, and ask for RX 5600/5700/5700 XT logs.
5. Update README/FAQ with recurring answers; keep every reply free of piracy/dump links.
