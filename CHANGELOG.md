# Changelog

## Unreleased - repository/tooling improvements (2026-12-21)

- Git repo now lightweight: binaries/DLLs/FSR/shaders moved out of Git history into the Release ZIP; payload ignored locally (`tools/build-release.py` builds the ZIP).
- Published complete GPL emulator delta `source/kytyps5-ufc6-rdna1.patch` with rebuild notes/build helper, base/patched commit hashes.
- `jogar.ps1`: `-Game`, `-Quality 0.5|0.7`, `-DryRun`, `-ForceClose`, single-instance guard, runtime payload checks and `_Logs` auto-creation; performance preset JSON added.
- `precarregar-cache.ps1`: payload/process checks and `-DryRun`.
- Added CI (`.github/workflows/validate.yml`), issue templates, `tools/bench.py`, `tools/diagnose.ps1`, `tools/build-release.py`.
- Added docs: KNOWN_ISSUES, FAQ, ROADMAP, CONTRIBUTING, SECURITY.
- Added `Iniciar-UFC6-AMD.cmd`, `docs/UX-GUIDE.md`, `docs/LEGAL-AUDIT.md`, `docs/PERFORMANCE-NEXT.md`, `tools/verify-patches.py`, `source/BUILD-VERIFICATION.md`.
- Clean patch verification: upstream base + patch reproduces the exact patched tree and builds cleanly with clang-cl/Ninja/Qt-less launcher disabled; launcher Qt build optional.
- Sanitized 214 embedded build-path strings in `kyty_emulator.exe`; removed stale `docs/RDNA1-ADAPTATION.diff`; removed `ufc6_pthread_original.dll` from release payload to match third-party notices.
- Release ZIP/sha256 refreshed with the new files.
- Release payload `kyty_emulator.exe` switched to the clean rebuild from upstream+patch, sanitized (`6c27a5a226a5f65237123aa802e05a4b065c9bc3e0bcc6c08f9f22315674d006`, 35,165,184 B), smoke-tested to title with 0 errors. README now makes `Iniciar-UFC6-AMD.cmd` the primary launch (stock launcher does not apply the AMD visual profile).
- Added experimental `-Quality 0.8` preset (`ufc6-visual-01.004.quality08.json`, original 0.8 constant; measured ~49–53 fps in one replay run -> not default).
- **Performance:** `KYTY_PORTABILITY_FORCE=1` enabled by default in `jogar.ps1`/`precarregar-cache.ps1` after interleaved A/B (`docs/PERF-AB-RESULTS.md`): tutorial median 43.8 → 59.5 fps, gpu-busy 21.35 → 15.45 ms/frame, p95 35 → 19 ms, 0 Error/Fatal. Intro unchanged (~56 fps, CPU gap bound).
- `precarregar-cache.ps1` now mirrors the tuned gameplay profile (`TRINITY_MODE=0`, FSR 3.1.6, safe skips, DCE roots, quality presets); `jogar.ps1` auto-resolves the game folder and validates presets; `Iniciar-UFC6-AMD.cmd` supports named/positional options and `-Help`.
- Added hermetic launcher/smoke tests (29 checks) and CI steps; added `source/REBUILD-REPORT.md` (clean rebuild artifact + hash), SPDX header in the layer, and `THIRD_PARTY_NOTICES-Additional.md`.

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
- Restored PS5-style post effects (filmic pass, vignette, lens dirt, motion blur, film grain) and dynamic shadows (Shadows High quarter + `KYTY_SHADOW_INTERVAL=2`); measured tutorial ~55.4-56.0 fps vs 57.7-57.9 warm baseline, 0 errors; details docs/FIDELITY-AB.md.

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
