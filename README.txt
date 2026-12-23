UFC 6 on AMD RDNA1 - KytyPS5 community build (v1.3.5-AMD-RDNA1)
================================================================

Unofficial community project. Not affiliated with, sponsored by or endorsed by
EA Sports, Electronic Arts, Take-Two Interactive, Sony Interactive Entertainment,
UFC or AMD. All product names, trademarks, logos and game imagery belong to their
respective owners.

WHAT THIS IS
------------
A portable Windows build that runs UFC 6 (PS5 title PPSA23566, update 01.004.000)
on AMD RDNA1 GPUs (RX 5600/5700/5700 XT family) through KytyPS5. It adds:
- a Vulkan layer that translates fragment-shader barycentrics from KHR to
  VK_AMD_shader_explicit_vertex_parameter for AMD drivers;
- 45 precompiled 64-lane wave shaders (44 original + the third 5429ea1e interface f3bbb940ab64083b) with .meta feature/subgroup guards, including five verified upgrades (0df40019, 0e9d8b7f, a31f7bf9, df673177, eaa2e431) and tightened guards (46328ab4/7defe0f5/7646d6f0 min 4, ba78160c min 32);
- FSR 3.1.6 upscaling with fixed render-scale presets 0.7 (default), 0.5 (faster,
  softer) and 0.8 (experimental, sharper);
- a tuned portability profile (KYTY_PORTABILITY_FORCE=1, DCE plan roots, safe
  shader skips 939730bf775eaf46,4136896e866848ff) applied natively by the rebuilt
  launcher and by the wrapper scripts.
Full details, measured performance and source links are in README.md and docs/.

BRING YOUR OWN GAME DUMP
------------------------
No game files, firmware, keys or PSN credentials are included. This project does
not provide or link to game files or piracy resources. You must use your own
legally obtained PS5 dump of UFC 6 (PPSA23566, update 01.004.000) in a folder
containing eboot.bin.

QUICK START
-----------
1. Download the runtime ZIP from the GitHub Release (not GitHub's Code > Download
   ZIP, which only contains scripts, configs and source) and extract it with
   Extract All into a new folder. Keep all files together.
2. Double-click UFC6-Launcher.exe, click CHOOSE GAME, select the folder with
   eboot.bin, then click PLAY.
   The rebuilt launcher applies the AMD profile natively and hides/disables the
   unvalidated HDR toggle (it never passes --hdr). Its Settings > Graphics > AMD
   visual quality selector offers:
     0.7 Default (sharper, recommended)
     0.5 Fast    (softer, faster)
     0.8 Sharp   (experimental; falls back to 0.7 if the preset file is missing)
3. Alternatives:
   - Iniciar-UFC6-AMD.cmd: prompts for 0.7/0.5 and accepts a dragged/selected game
     folder; forwards options to jogar.ps1.
   - Otimizar-Jogar.cmd: one-click Optimize & Play helper (checks GPU/driver,
     runtime files and patches, offers optional cache prewarm, then launches).
   - precarregar-cache.cmd: optional one-time shader/pipeline cache prewarm.
4. First launch compiles pipelines and may stutter; warm the cache with
   precarregar-cache.cmd for smoother later runs.

Requirements: Windows 10/11 x64, AVX2 CPU, AMD RDNA1 GPU with a Vulkan driver
exposing VK_AMD_shader_explicit_vertex_parameter (verified: RX 5700 XT, amdvlk
26.12.1), and a 1920x1080 fullscreen display.

CURRENT MEASURED PERFORMANCE (RX 5700 XT, amdvlk 26.12.1, 1920x1080 output)
---------------------------------------------------------------------------
- Menus/title: ~60 fps (60 Hz cap)
- Intro cinematic: ~56 fps (CPU submission-gap bound; FORCE does not change it)
- Tutorial/fight, default 0.7 + KYTY_PORTABILITY_FORCE=1: ~59.5 fps median /
  60.0 fps mean; A/B vs 0.7 without FORCE: 43.8 -> 59.5 fps median, gpu-busy
  21.35 -> 15.45 ms/frame, p95 35 -> 19 ms, 0 Error/Fatal.
- Experimental 0.8: ~49-53 fps in one tutorial run (heavier; not default).
- 0.5 is softer/faster and was not benchmarked separately.
Other GPUs/drivers are untested; host load and cold caches can move numbers a few
percent. Full data: docs/PERF-AB-RESULTS.md.

CURRENT BUILD NOTES (2026-12-23)
--------------------------------
- Launcher HDR guard: UFC6-Launcher.exe hides/disables the HDR toggle, ignores any
  saved launch.hdr and never passes --hdr (raw HDR passthrough is unvalidated; no
  HDR-to-SDR tonemap or HDR metadata). Keep SDR output. See docs/HDR-SDR-COLOR-AUDIT.md
  and docs/LAUNCHER-HDR-GUARD.md.
- Visual presets restore depth of field (No depth of field disabled), filmic pass,
  vignette, lens dirt and motion blur, and use High quarter shadows +
  KYTY_SHADOW_INTERVAL=2; film grain and dynamic resolution are off.
- BC6H raw-storage views use a separate raw RGBA32_UINT mirror by default
  (KYTY_BC_STORAGE_ALIAS, default on; leave it on); the block-storage warning is gone.
  See docs/BC6H-STORAGE-FIX.md and docs/BC5-VIEW-AUDIT.md.
- Intro gap probes T1 (KYTY_GPU_IDLE_KICK=1) and T2 (label-flush 500 us) showed no
  gain and were left off/reverted; keep the defaults (docs/LABEL-FLUSH-ENV.md).
- Shader holds/upgrades: docs/REPLACEMENT-UPGRADES.md and docs/SHADER-RUNTIME-B.md.

DEMO MEDIA / SCREENSHOTS
------------------------
The images under docs/media/ are illustrative gameplay captures used for
documentation only, not benchmark evidence. Some overlay values in older captures
may be stale (fight.webp is an older ~43 fps capture); see docs/media/README.md
for capture context and replacement policy.

TOOLS (optional, included with the package)
-------------------------------------------
- Otimizar-Jogar.cmd / tools/optimize_play.ps1: one-click checks + optional
  prewarm + launch.
- tools/bench.py, tools/bench_card.py: summarize launch logs and shareable cards.
- tools/visual_guard.py, tools/visual_regression.py: heuristic white-hair/flicker
  and screenshot comparison triage (not definitive).
- tools/ufcprofile.py + profiles/*.ufcprofile.json: community profile validation,
  dry-run apply and leaderboard.
- tools/companion_server.py, tools/flight_recorder.py: local-only 127.0.0.1
  telemetry dashboard and anonymized issue ZIP bundle.
- tools/port_patches.py, tools/shader_ab.py, tools/creator_card.py: patch porting,
  shader A/B lab and comparison cards.
Docs: docs/OPTIMIZER.md, BENCHMARK.md, VISUAL-GUARD.md, UFCPROFILE.md,
COMPANION.md, PATCH-PORTING.md, SHADER-AB.md, SITE-INSTALLER.md, FAQ.md,
KNOWN_ISSUES.md, UX-GUIDE.md, FIDELITY-AB.md, FIDELITY-MAX-PLAN.md,
HAIR-FIDELITY-ANALYSIS.md, HAIR-F3BBB-FIX.md, REA-RENDER-ANALYSIS.md,
TEXTURE-READBACK-ANALYSIS.md, LIVE-VALIDATION.md, RELEASE-CHECKLIST.md,
PERF-INTRO-AB.md, PR-IMPORT-TEST.md, UPSTREAM-AMD-INTEGRATION.md,
PARSECTAGON-UPGRADE.md, UPSTREAM-RADAR.md, BC6H-STORAGE-FIX.md, BC5-VIEW-AUDIT.md,
LABEL-FLUSH-ENV.md, HDR-SDR-COLOR-AUDIT.md, LAUNCHER-HDR-GUARD.md,
REPLACEMENT-UPGRADES.md, SHADER-RUNTIME-B.md, GUEST-4A1E1FE.md and ci-disabled/README.md.

TROUBLESHOOTING
---------------
- Check the log in _Logs/ and run: python tools/bench.py _Logs/jogar_*.log
- Game window does nothing: close stale kyty_emulator.exe (only one instance at a
  time) and confirm the chosen folder contains eboot.bin.
- Stuck on intro/title: use the shipped scripts/presets unchanged; extra intro
  shader skips freeze the title transition.
- White hair / pale skin / flicker in fights: keep hair (5429ea1e) and SSS
  (0df40019) compute shaders enabled and use the shipped config. The shipped
  5429ea1e shaders already attenuate the white glint (x0.25) and R lobe (x0.5)
  for all three interfaces (incl. f3bbb940ab64083b), and the fixed r20b-fixed
  skin shaders (2398a94b/72122c80) are included; do not replace them with older
  files. The set also includes five verified upgrades (0df40019, 0e9d8b7f,
  a31f7bf9, df673177, eaa2e431) with .meta guards; leave KYTY_BC_STORAGE_ALIAS
  at its default (on).
- Low fps: run precarregar-cache.cmd, close GPU-heavy apps, or try 0.5.
- Logs/ZIPs may contain local paths: review and redact before sharing. Never
  upload game dumps, firmware, keys or credentials.

LICENSE AND CREDITS
-------------------
- Current verified build (2026-12-23): kyty_emulator.exe 35,234,816 B, SHA-256
  217e5461d00e7041244208fb040cc4e2581fbb0dfa868ea006761176f19b835c; UFC6-Launcher.exe
  516,608 B, SHA-256
  7a217b99f1dcb93e0ebb5872bf4651f65c9344841b5f9d4932407242191ad853 (--selftest OK).
  Source patch 52 files, 2,718 insertions(+), 209 deletions(-), SHA-256
  f8ede35a57db893fa1a5fdc9292f73d2f32e71fe3f50b154e46d129e90af8c29; patched tree
  commit edfe9314 (source/README.md). Release ZIP SHA-256: verify against the release asset's attached SHA256SUMS.txt (hashes are updated on upload).
- Project code: GPL-2.0 (LICENSE.txt). Emulator delta source:
  source/kytyps5-ufc6-rdna1.patch; Vulkan layer source:
  rdna1/ufc6_barycentric_layer.cpp.
- Upstream: Womack1127/KytyPS5-UFC6 (KytyPS5 by InoriRus and contributors),
  PORTHEON by XAndromedaXR, Gabo-111, thyaguster (Parsectagon overlay, GPL-2.0),
  AMD FidelityFX runtime (LICENSE-AMD-FidelityFX.txt in fsr/).
- Additional third-party notices: THIRD_PARTY_NOTICES-Additional.md,
  THIRD_PARTY_NOTICES-Parsectagon-Overlay.md, LICENSE-Parsectagon-Overlay.txt.
- Not included: game dumps/firmware, NVIDIA DLSS/Streamline files, PS5 Pro/Trinity
  mode, FSR frame generation.

See README.md and the docs/ folder for full setup, performance, legal and source
details.
