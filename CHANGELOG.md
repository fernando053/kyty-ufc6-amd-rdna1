# Changelog

## Experimental 0.9/1.0 render-scale presets and profiles (2026-12-23)

- Added `ufc6-visual-01.004.quality09.json` (render scale 0.9, 1728x972; `on=6666663F`,
  SHA-256 `ec65b311aad3322da4588c83a1376fdf09da19f1a1fd19f3c14f1b95f32c372a`) and `ufc6-visual-01.004.quality10.json` (render scale 1.0 native
  1920x1080; `on=0000803F`, SHA-256 `f69542507081ddd47dfe88d31b588e92c0349578c81146419aa42477454d2a2e`). Both are byte copies of the current default
  preset (full shadows, DOF restored, film grain off, skip-intro mods on, dynamic resolution
  off, retarget enabled) with only the render-scale constant mod changed; enabled `off` patterns
  match the 01.004 flat image. Experimental/unmeasured in-game; default remains 0.7.
- Integrated `-Quality 0.9|1.0` in `jogar.ps1`, `precarregar-cache.ps1`, `Iniciar-UFC6-AMD.cmd`,
  `Otimizar-Jogar.cmd`, `tools/ufcprofile.py` (`QUALITY_*` maps, `KNOWN_PATCH_SHA256`,
  `create --quality`, `apply` prints `-Quality 1.0` correctly, `--selftest`), and ancillary
  tools (`tools/game_smoke.ps1`, `tools/optimize_play.ps1`, `tools/companion_server.py`,
  `tools/flight_recorder.py`, `tools/release.py`, `Instalar-UFC6-AMD.ps1`,
  `tools/validate_repo.py`).
- Added `profiles/quality-09.ufcprofile.json` (SHA-256
  `b54d1228a40da08de2e33c870a08310a3d98b79a229b8a8e8d96cce2c06ea62c`) and
  `profiles/quality-10.ufcprofile.json` (SHA-256
  `ff1991ce5ebf18c293d965832b8bb44acd7f4e838bf8f029f9773b702cf26230`), both validated with
  `tools/ufcprofile.py validate --check-files`; `tools/smoke_check.py` and
  `tools/test_launchers.py` cover the new presets/profiles/qualities.
- `UFC6-Launcher.exe` (and `source/kytyps5-ufc6-rdna1.patch`) was **not** rebuilt: the external
  launcher source exists (`../ufc6rel/src/KytyPS5-UFC6-v135/ufc6/launcher`) but MSVC Build Tools
  `vcvars64.bat` is not installed on this host. Its selector remains 0.7/0.5/0.8; 0.9/1.0 are
  available through the scripts, wrappers and profiles. See `docs/RENDERSCALE-DEEP.md` §8.5.
- Docs updated: `docs/RENDERSCALE-DEEP.md` (applied state and hashes), `docs/UFCPROFILE.md`,
  `docs/OPTIMIZER.md`, `docs/UX-GUIDE.md`, `docs/FAQ.md`, `README.md`.

## Final docs sync + current payload (2026-12-23)

- Current verified root payload: `kyty_emulator.exe` = 35,234,816 B, SHA-256
  `91e0fca4255ed53a8c1bb7ed1705af0cc3011aae39a45a2e7ba55ef667dfa157` (includes the BC6H
  raw-storage alias fallback); `UFC6-Launcher.exe` = 517,120 B, SHA-256
  `87de273f6847b869d7a103ac53a4184c8160e2fc3dd1488c55d6323b79cdb220` (HDR toggle
  hidden/disabled, `--hdr` stripped, `--selftest` passes). Release ZIP SHA-256
  See the release asset `SHA256SUMS.txt` for the current ZIP hash (verified at upload).
  Earlier hashes in the entries below (`6c27a5a2…`, `488624ce…`, `d05e01c7…`,
  `4e5394ea…`) are historical.
- Current visual presets (all restore depth of field, `No depth of field` disabled;
  film grain off; filmic pass/vignette/lens dirt/motion blur restored; full shadows
  (quarter mods OFF; `performance` keeps High quarter) + `KYTY_SHADOW_INTERVAL=1`; skip-intro
  mods ON): `ufc6-visual-01.004.json` SHA-256
  `7e32cb9094d5baa79d943cc7128c3af3c3187492b966e16ce77d295933c98685`,
  `ufc6-visual-01.004.performance.json` `899f493dfc5dc192875dd783fafbc9c85854f4a7a44f56d22587163655a5dbd2`,
  `ufc6-visual-01.004.quality08.json` `a4cf714ca54616c9370d2f5900a41ad076c84cc06e06271fedc915ebb0c2484a`,
  `ufc6-visual-01.004.quality09.json` `ec65b311aad3322da4588c83a1376fdf09da19f1a1fd19f3c14f1b95f32c372a`,
  `ufc6-visual-01.004.quality10.json` `f69542507081ddd47dfe88d31b588e92c0349578c81146419aa42477454d2a2e`.
  Profiles and `tools/ufcprofile.py` hashes match them.
- `source/kytyps5-ufc6-rdna1.patch` is now 52 files, 2,718 insertions(+), 209
  deletions(-), SHA-256 `f8ede35a57db893fa1a5fdc9292f73d2f32e71fe3f50b154e46d129e90af8c29`;
  `source/README.md` records patched tree `d2db8a0c` (the earlier 50-file / `e6f7b41`
  state is historical).
- Shader set: 45 `.spv`/`.meta` pairs with feature/subgroup guards; five upgraded
  shaders (`0df40019`, `0e9d8b7f`, `a31f7bf9`, `df673177`, `eaa2e431`); subgroup
  metadata tightened (`46328ab4`/`7defe0f5`/`7646d6f0` min 4, `ba78160c` min 32);
  remaining holds documented in `docs/SHADER-RUNTIME-B.md`.
- Intro gap probes negative and not shipped: T1 `KYTY_GPU_IDLE_KICK=1` (no fps/gap
  gain) and T2 `KYTY_LABEL_FLUSH_INTERVAL_US=500` (~54.6 vs ~56.0 fps intro, ~52-56
  vs ~58 tutorial; reverted, keep default 2000 us). See `docs/INTRO-GAP-NEXT.md` and
  `docs/LABEL-FLUSH-ENV.md`.
- Added docs: `BC6H-STORAGE-FIX`, `BC5-VIEW-AUDIT`, `LABEL-FLUSH-ENV`,
  `HDR-SDR-COLOR-AUDIT`, `LAUNCHER-HDR-GUARD`, `REPLACEMENT-UPGRADES`,
  `SHADER-RUNTIME-B`, `GUEST-4A1E1FE`; README/FAQ/UX/site/community/checklist/
  profile docs and historical snapshot notes synced (DOF restored, HDR guard,
  BC6H alias, shader upgrades/guards, current patch stats/tree and hashes).

## Unreleased - repository/tooling improvements (2026-12-21)

- Git repo now lightweight: binaries/DLLs/FSR/shaders moved out of Git history into the Release ZIP; payload ignored locally (`tools/build-release.py` builds the ZIP).
- Published complete GPL emulator delta `source/kytyps5-ufc6-rdna1.patch` with rebuild notes/build helper, base/patched commit hashes.
- `jogar.ps1`: `-Game`, `-Quality 0.5|0.7`, `-DryRun`, `-ForceClose`, single-instance guard, runtime payload checks and `_Logs` auto-creation; performance preset JSON added.
- `precarregar-cache.ps1`: payload/process checks and `-DryRun`.
- Added CI (`.github/workflows/validate.yml`; workflows were later moved to `docs/ci-disabled/` because GitHub Actions is billing-blocked, and validation now runs locally via `Validar-Repositorio.cmd` / `tools/validate_all.ps1`), issue templates, `tools/bench.py`, `tools/diagnose.ps1`, `tools/build-release.py`.
- Added docs: KNOWN_ISSUES, FAQ, ROADMAP, CONTRIBUTING, SECURITY.
- Added `Iniciar-UFC6-AMD.cmd`, `docs/UX-GUIDE.md`, `docs/LEGAL-AUDIT.md`, `docs/PERFORMANCE-NEXT.md`, `tools/verify-patches.py`, `source/BUILD-VERIFICATION.md`.
- Clean patch verification: upstream base + patch reproduces the exact patched tree and builds cleanly with clang-cl/Ninja/Qt-less launcher disabled; launcher Qt build optional.
- Sanitized 214 embedded build-path strings in `kyty_emulator.exe`; removed stale `docs/RDNA1-ADAPTATION.diff`; removed `ufc6_pthread_original.dll` from release payload to match third-party notices.
- Release ZIP/sha256 refreshed with the new files.
- Release payload `kyty_emulator.exe` switched to the clean rebuild from upstream+patch, sanitized (`6c27a5a226a5f65237123aa802e05a4b065c9bc3e0bcc6c08f9f22315674d006`, 35,165,184 B), smoke-tested to title with 0 errors. README now makes `Iniciar-UFC6-AMD.cmd` the primary launch (stock launcher does not apply the AMD visual profile).
- Added experimental `-Quality 0.8` preset (`ufc6-visual-01.004.quality08.json`, original 0.8 constant; measured ~49–53 fps in one replay run -> not default).
- **Performance:** `KYTY_PORTABILITY_FORCE=1` enabled by default in `jogar.ps1`/`precarregar-cache.ps1` after interleaved A/B (`docs/PERF-AB-RESULTS.md`): tutorial median 43.8 → 59.5 fps, gpu-busy 21.35 → 15.45 ms/frame, p95 35 → 19 ms, 0 Error/Fatal. Intro unchanged (~56 fps, CPU gap bound).
- `precarregar-cache.ps1` now mirrors the tuned gameplay profile (`TRINITY_MODE=0`, FSR 3.1.6, safe skips, DCE roots, quality presets); `jogar.ps1` auto-resolves the game folder and validates presets; `Iniciar-UFC6-AMD.cmd` supports named/positional options and `-Help`.
- Added hermetic launcher/smoke tests (29 checks) and CI steps (now run locally via `Validar-Repositorio.cmd` / `tools/validate_all.ps1` because GitHub Actions is disabled); added `source/REBUILD-REPORT.md` (clean rebuild artifact + hash), SPDX header in the layer, and `THIRD_PARTY_NOTICES-Additional.md`.

## v1.3.5-AMD-RDNA1 (2026-12-21)

First public GitHub release of the AMD/RDNA1 UFC 6 package (PPSA23566, game update 01.004.000).

### Included
- `kyty_emulator.exe` built with the local image-release/read fallback and SRT materialization fixes
  (fixes hair/skin flicker in fights) and the DCE plan-roots handling for the missing-shorts shaders.
- `rdna1/ufc6_barycentric_layer` (source, DLL, manifest): translates
  `SPV_KHR_fragment_shader_barycentric` to `SPV_AMD_shader_explicit_vertex_parameter` for AMD RDNA1
  drivers, and protects against the FSR frame-generation draw-without-bind crash.
- Precompiled AMD 64-lane shader set in `shaders/` (44 `.spv` + `.meta` pairs).
- AMD FidelityFX SDK runtime in `fsr/`; `dlss/` left as a placeholder for user-supplied binaries.
- `ufc6-visual-01.004.json` patches: dynamic resolution off, no motion blur, no film grain,
  no filmic pass, no vignette, no lens dirt, no depth of field, no crowd + no crowd animation,
  real-time pace v3, render scale fixed 0.7.
- `jogar.ps1`: FSR 3.1.6 sharpness 1.0, FXAA off, safe compute shader skips
  (`939730bf775eaf46,4136896e866848ff`), DCE plan roots, barrier-narrowing opt-out, shadow interval 0.
- `precarregar-cache.ps1`: prewarm shader/pipeline cache script for AMD.
- `portheon-patch.json`, `ufc6-cheats-01.004.json`, `ufc6-perf-01.004.json`, `shader_map.json`.
- Distribution cleanup: removed runtime caches/logs/saves, experimental backups, analysis dumps and
  local machine paths; added `.gitignore` and this changelog.

### Verified
- RX 5700 XT / amdvlk 26.12.1, 1920x1080 fullscreen, 60 fps menus, ~57 fps intro, ~48-52 fps fight at
  0.7 render scale; 0 `Error/Fatal/materialize-failed` in clean validation runs.
- No game files, firmware or personal paths are included.

### Third-party
See `LICENSE.txt`, `LICENSE-Parsectagon-Overlay.txt`, `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md`
and `fsr/LICENSE-AMD-FidelityFX.txt`.

## Creative tooling wave (2026-12-21)
- Added Optimize & Play helper (`Otimizar-Jogar.cmd`, `tools/optimize_play.ps1`), benchmark score card (`tools/bench_card.py`), visual regression/hair heuristic (`tools/visual_regression.py`), static site under `docs/site/`, portable installer/updater (`Instalar-UFC6-AMD.*`), creator cards (`tools/creator_card.py`), shader A/B lab (`tools/shader_ab.py`), release/smoke automation (`tools/release.py`, `tools/game_smoke.ps1`, `docs/RELEASE-CHECKLIST.md`) and native launcher stage patches (generic paths, no template patch when visual exists, AMD quality selector 0.7/0.5/0.8).
- Docs: OPTIMIZER, BENCHMARK, SHADER-AB, SITE-INSTALLER, launcher reports; expanded third-party notices + legal audit; README/UX-GUIDE refreshed.

## Innovative tools wave
- Added visual guard (white-hair/flicker heuristics), patch portability engine, `.ufcprofile` community profile validator/leaderboard with sample profiles, loopback companion telemetry server and anonymized flight recorder; all with selftests and PT/EN docs.

## Upstream AMD integration (2026-12-21)
- Adopted Womack v1.3.6 gamePatch KnownPace/GameSpeedLine and AMD shader fixes PR #2893/#2873; candidate smoke PASS 0 errors (55.7 fps median cold cache). Source patch updated; launcher UI 0.7/0.5/0.8 and PR/overlay audit docs added.

## Fidelity pass (2026-12-21)
- Restored PS5-style post effects (filmic pass, vignette, lens dirt, motion blur, film grain) and dynamic shadows (Full shadows + `KYTY_SHADOW_INTERVAL=1`); measured tutorial ~55.4-56.0 fps vs 57.7-57.9 warm baseline, 0 errors; details docs/FIDELITY-AB.md.

## Hair white/flicker fix (2026-12-22)
- Replaced the faulty 5429ea1e hair-lighting compute rewrite with the verified cloud-16 cube-swap shader (agnostic subgroup metadata); tutorial hair is dark/normal, no white crown/flicker; smoke 0 Error/Fatal, ~50-55 fps cold-host vs ~53-57 before.

## Hair sparkle/flicker mitigation
- Set FSR sharpness to 0.0 and re-enabled No film grain across scripts/launcher/profiles/visual presets to remove white specular sparkle/flicker on hair without fps loss.

## Hair crown + skin shader fix (2026-12-23)
- Attenuated the white glint (0.25) and R lobe (0.5) in 5429ea1e hair lighting (both shipped interfaces) after REA/lab analysis; tutorial captures now show normal dark hair and no white flicker sheen (55.4 fps median, 0 errors).
- Replaced old quarantined skin shaders 2398a94b/72122c80 with fixed r20b-fixed builds (glslang); loaded cleanly, no black skin, same fps.

## REA/readback/skin/hair integration (2026-12-23)
- Added third 5429ea1e interface f3bbb940ab64083b; all three interfaces load (no kept line).
- Hardened ResourceMaterialization clean-read fallback (GPU-thread-only, mapped-range validation, capture-safe, exact fallback on block prefetch) and gated unmap image write-back (KYTY_UNMAP_IMAGE_DOWNLOAD) for GPU-written images.
- Replaced false-positive BC storage exit with per-format probes + non-fatal warning; validated gamma/HDR diagnostics.
- Smoke PASS: 0 Error/Fatal, tutorial 59.5-59.6 fps, visual_guard 0; hair dark/normal, fixed skin shaders loaded.

## Payload and source refresh (2026-12-23)
- Adopted the sanitized AMD-PR emulator build (`488624ce87f542b0d1d01b5b060356885d38d36125252b46420d89ae7535be3b`, 35,219,968 B; see `docs/UPSTREAM-AMD-INTEGRATION.md`) and then shipped the rebuilt payload from the updated source: root `kyty_emulator.exe` = 35,228,160 B, SHA-256 `d05e01c770f79aa3056b8663f6914bf2d89d2881efb941164be4057b862f3bed`; `UFC6-Launcher.exe` = 516,608 B, SHA-256 `4e5394ea1b8b42f6d7b9b29ff5e0e3b736f6f07795c8cb7a5397c0e16f6ebfef`.
- `source/kytyps5-ufc6-rdna1.patch` is now 50 files, 2451 insertions(+), 191 deletions(-), SHA-256 `d37fa62ff9b1f3f980d2f602513658bf2ad638c7f465cca6eedbe5f9869a50d5`; `source/README.md` records patched tree `e6f7b413995362b7dace9700a588ff83a7cd2ee8` (its "42 files" note still predates the latest patch).
- Docs audit corrections applied across README/README.txt/docs/site (stale hashes, historical snapshots, CI-disabled wording, 45 shader pairs, dead links, hair/skin/sharpness/shadow claims).

## DOF restored + docs audit cleanup (2026-12-23)
- Restored depth of field (`No depth of field` disabled) in all three visual presets after neutral A/B (tutorial 55.6 vs 55.3 fps, 0 errors, clean menus/brightness); profile/ufcprofile hashes updated.
- Applied docs audit cleanup (50-file patch stats, current payload hashes, 45 shader pairs, three 5429 interfaces, fixed skin shaders, filme grain off, SHADOW_INTERVAL=2, local validation replacing archived Actions, dead links/privacy).

## BC6H storage alias fallback (2026-12-23)
- BC6H_UFLOAT_BLOCK storage views now redirect to a separate raw RGBA32_UINT mirror with guarded pair sync (`KYTY_BC_STORAGE_ALIAS`, default on); removes invalid-usage warning/potential dropped writes. Smoke: 0 errors, ~58 fps tutorial, clean visuals.

## Launcher HDR guard + shader upgrades (2026-12-23)
- Launcher hides/disables the unvalidated HDR toggle and strips --hdr from command lines; rebuilt and --selftest passes.
- Five same-interface lab-verified shader upgrades (0df40019, 0e9d8b7f, a31f7bf9, df673177, eaa2e431) loaded cleanly in 260s smoke (0 errors, ~58-60 fps tutorial).

## ZM-perf ports + hair dark-preserve + skip patches (2026-12-23)
- Adopted zstd pipeline-cache compression (28.2MB→7.9MB) and BDA dirty-range fallback filter from KytyPS5-zm-perf analysis; source commit d2db8a0c67ea18146db1f7669e8b91ab70727450.
- Adopted hair_dark_preserve variants across 3 interfaces; skip-intro bootflow patches added to presets (title/brightness/cinematic shortened; brightness stays -0%).

## 0.9/1.0 presets + BC6H alias correctness + hold-to-skip (2026-12-23)
- Added render scale 0.9/1.0 presets and profiles (scripts/wrappers/ufcprofile); launcher keeps 0.5/0.7/0.8.
- Applied BC6H alias P1/P2 correctness fixes + narrow sync; smoke shows raw-storage-alias and 0 errors.
- Hold-to-skip verified: holding Cross >1.25s at prompt skips opening cinematic; test route reaches tutorial at ~100s; brightness stays -0%.

## Native 1080p + crowd + FSR Frame Generation 2x (2026-12-23)
- Default scripts now use render scale 1.0 (native 1920x1080), crowd restored and Pro/PSSR2 + FSR FG 2x enabled (`KYTY_TRINITY_MODE=1`, `KYTY_FRAMEGEN_DIR=fsr`).
- Fixed FG slow motion: when FG is requested, Pace v3 cap is raised from 2 to 5 1/60 steps (33.3→83.3 ms/frame) so real-time speed holds down to 12 fps; FSR optical flow uses optional async compute queue. Logs verify async queue, pace cap 2→5, FG real 27 / generated 27 / presented 54, 0 errors.
- All presets now keep crowd enabled (No crowd patches disabled); visual hashes and profiles updated.

## MVFG 2x (motion-vector frame generation) + measured FPS (2026-12-24)
- Added built-in Vulkan MVFG 2x generator (`KYTY_FRAME_GENERATOR=mvfg`, `KYTY_MVFG_MODE=2|3|4`, default mvfg 2x) using depth/motion vectors captured at PSSR2 and the final presented VideoOut picture, 6-output ring, pre-real presentation, overlay/HUD composition, correct colour container, safe resize retirement. AMD FSR FG remains fallback (`KYTY_FRAME_GENERATOR=fsr`).
- Performance overlay now shows measured MVFG presented FPS from successful vkQueuePresentKHR calls only (e.g. `25 fps | MVFG 50 fps`), plus Frames table rows; no derived estimates. Verified in fight: real 25/generated 25/presented 25, 0 errors, clean HUD/post-FX.

## MVFG quality fixes, even pacer, honest FPS, crowd hook and launcher (2026-12-24)
- MVFG quality: 64-bit scatter key (full depth band), B/A motion disagreement rejection, thin foreground passing guard, sharp sampling/near1, NaN/huge motion sanitization, off-frame fallback, pairing diagnostics; opt-out tokens `nobvis,noamv,nopass,nosharp,near1`.
- Pacing: production-anchored even pacer (25 real + 25 gen = 50 shown, gaps ~20 ms, dev ~1 ms), +2 swapchain images and 4 ms generated acquire timeout; verified log 0 pauses/0 errors.
- Overlay: real FPS + measured MVFG generated FPS + total from actual presents (`FPS 19 | MVFG gen 21 | total 44`).
- Crowd: opt-in built-in attendance scale hook (`KYTY_CROWD_PERF=1` / `KYTY_CROWD_SCALE=0.75`, default off) using CrowdCullDynamicState AttendanceLevel at 0x4a0a946; no quality-loss default.
- Launcher: default native 1080p + crowd + MVFG 2x, selector off/FSR/MVFG 2x/3x/4x, `--fg` override; new binary `4090333c3a7b0cef409429184c7bb0f984249f4c77c68804b50f2c7d001a4e83`.
- Tools/docs: `tools/frame_metrics.py` regression harness + replay hold-skip, docs MVFG-FORMATS/QUALITY, FRAME-METRICS, FRAME-PROFILE-1080P, CROWD-PERF, VRAM-STUTTER-AUDIT, LAUNCHER-MVFG.
