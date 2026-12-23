# Release checklist (local maintainer build)

The full release ZIP includes runtime payload binaries/directories that are intentionally **not**
tracked in Git (`UFC6-Launcher.exe`, `kyty_emulator.exe`, helper exes/DLLs, `shaders/`, `fsr/`,
`dlss/`, `shader_map.json`, `rdna1/*.dll`, etc.). Therefore it must be built from a maintainer
folder that has both the Git checkout and the payload, not on a plain GitHub runner.

`tools/release.py` automates the local validation, build, verification and optional upload steps.
Do not commit generated files under `dist/`.

## 1. Prepare the tree

- [ ] Work from the maintainer payload folder (`<repo>`). Confirm `git remote -v` points to the
      intended repository and `version.txt` matches the release tag.
- [ ] Commit all source/config/doc/notice changes first. `tools/build-release.py` packages only
      `git ls-files` plus the payload list, so new untracked files are **not** in the ZIP.
- [ ] Confirm `_launcher-patch.json`, game dumps, logs and caches stay untracked/ignored
      (`git status --short` clean after committing; runtime payload remains ignored).

## 2. Run the local validation suite

```powershell
python tools/release.py --validate-only
```

This runs, from the repo root, and must all exit `0`:

- [ ] `python tools/validate_repo.py` — JSON files and release metadata/dirs present.
- [ ] `python tools/smoke_check.py` — no runtime payload tracked in Git, safe shader skip list,
      performance JSON diff, README release link, source patch present.
- [ ] `python tools/test_launchers.py` — launcher dry-run/safety tests.
- [ ] `python tools/verify-patches.py --selftest`
- [ ] `python tools/bench.py --selftest`

Optional game smoke/regression test (requires your own extracted runtime folder and a game folder
containing `eboot.bin`; only closes kyty it starts, and cleans runtime logs/temp):

```powershell
# no-run validation (safe on Git checkouts without payload):
powershell -NoProfile -ExecutionPolicy Bypass -File tools/game_smoke.ps1
# dry-run with explicit game folder:
powershell -NoProfile -ExecutionPolicy Bypass -File tools/game_smoke.ps1 -Game <game-folder> -DryRun
# actual smoke/regression run (launches jogar.ps1 -Quality 0.7 with a temp Cross/Up replay):
powershell -NoProfile -ExecutionPolicy Bypass -File tools/game_smoke.ps1 -Game <game-folder> -RunGame
# add -DurationSeconds 245 to cover the intro/tutorial route instead of the 60 s default
```

The harness requires `-Game` for `-RunGame`, captures screenshots via a temp PrintWindow helper,
summarizes `_Logs` drain-stats with `tools/bench.py` plus its own regex, requires 0
Error/Fatal/materialize-failed lines, and reports median/max fps.

## 3. Rebuild and sanitize the emulator (when source/emulator changes)

- [ ] Apply `source/kytyps5-ufc6-rdna1.patch` to public upstream
      `Womack1127/KytyPS5-UFC6` base commit `5a09ff29d6ecac072c028e9270c2e247c8cf3e7e` and build
      with `source/build.ps1` (see `source/README.md`, `source/BUILD-VERIFICATION.md`).
- [ ] Re-export the full patch after any source change:
      `git diff` against the base must update `source/kytyps5-ufc6-rdna1.patch`; update the
      patched-tree commit in `source/README.md` and verification notes.
- [ ] **Sanitize build paths:** build from a neutral path or strip debug/source path strings so
      `kyty_emulator.exe` contains no local user profile path (`C:\Users\<name>`) or private
      build folder. Re-check with a quick string grep before packaging; see
      `source/REBUILD-REPORT.md` for prior sanitization notes.
- [ ] Confirm the payload contains no game files/keys and no `nvngx_dlss.dll`; `dlss/` keeps only
      its placeholder notice. Re-check `ufc6_pthread_original.dll` is not in the ZIP.

## 4. Update patch, notices and docs

- [ ] Regenerate `source/kytyps5-ufc6-rdna1.patch` if source changed; keep it tracked.
- [ ] Update `CHANGELOG.md`, `README.md`, `version.txt` and any affected docs/FAQ/known-issues.
- [ ] Review and update `THIRD_PARTY_NOTICES-Additional.md`,
      `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md`, `CHANGES-Parsectagon-Overlay.txt`,
      `LICENSE-Parsectagon-Overlay.txt` and runtime license files (`fsr/LICENSE-AMD-FidelityFX.txt`).
- [ ] Re-check `docs/LEGAL-AUDIT.md` §7/§8 before publishing; address or explicitly carry forward
      pending legal items (see §7 below).
- [ ] Commit all changes before building (see step 1).

## 5. Build and verify the Release ZIP

```powershell
python tools/release.py --require-clean
```

`--require-clean` fails on a dirty tree. The helper runs all validations, calls
`tools/build-release.py`, verifies the ZIP and prints the SHA-256. Expected outputs:

- [ ] `dist/kyty-ufc6-amd-rdna1-v1.3.5-AMD-RDNA1.zip`
- [ ] `dist/SHA256SUMS.txt` (matches the printed SHA-256 and ZIP name)
- [ ] ZIP verification checks required runtime/config/source files (including `shaders/` 45
      `.spv`/45 `.meta` — 44 original + third `5429ea1e` interface `f3bbb940ab64083b` — `fsr/`, `dlss/`, RDNA1 layer, launchers, configs, notices, source patch).
- [ ] ZIP verification reports no forbidden game files (e.g. `eboot.bin`, `param.sfo`, `.pfs`,
      `.pkg`, `sce_sys/`, `PPSA23566-app0/`), no logs/caches, no `ufc6_pthread_original.dll` /
      `nvngx_dlss*.dll`, and no personal user-profile paths in text files (binaries are checked by
      name/size only, not exhaustively scanned).

## 6. Upload and verify release assets

- [ ] Create/push the release tag (e.g. `git tag v1.3.5-AMD-RDNA1 && git push origin <tag>`).
      GitHub Actions is disabled (account billing lock; workflows are archived in
      `docs/ci-disabled/`). Run `Validar-Repositorio.cmd` (or `tools/validate_all.ps1`) /
      `python tools/release.py --validate-only` locally; attach the **source snapshot**
      `kyty-ufc6-source-<tag>.zip` + `SHA256SUMS-source.txt` manually if needed (with a note that
      the full runtime ZIP is local-only). The archived workflow never builds the payload ZIP.
- [ ] Upload the runtime ZIP and checksum from the validated local build:

  ```powershell
  python tools/release.py --require-clean --upload <tag>
  # equivalent manual command:
  gh release upload <tag> dist/kyty-ufc6-amd-rdna1-v1.3.5-AMD-RDNA1.zip dist/SHA256SUMS.txt --clobber
  ```

  `--upload` is opt-in; without it `tools/release.py` only prints the SHA-256 and never contacts
  GitHub.
- [ ] After upload, download both assets from the GitHub Release page and verify:
      `SHA256SUMS.txt` matches the downloaded ZIP hash; the source snapshot asset is clearly a
      source-only archive.
- [ ] Extract the downloaded ZIP into a fresh folder and verify:
      - required runtime files present, `jogar.ps1 -DryRun -Game <game-folder>` works;
      - no `eboot.bin`/game dump files/keys, no DLLs that should not ship;
      - text configs/scripts have no personal paths; runtime smoke test passes if feasible
        (`powershell -File tools/game_smoke.ps1 -Game <game-folder> -DryRun` / `-RunGame`).
- [ ] Update release notes/CHANGELOG if asset names or hashes are listed.

## 7. Legal pending items (do not silently skip)

Tracked in `docs/LEGAL-AUDIT.md` §7–§8; resolve or explicitly list as known pending before
redistribution:

- [ ] AMD FidelityFX license text/version labels cover all shipped DLLs, including
      `amd_fidelityfx_framegeneration_vk.dll` (or stop shipping it), and align README/notices.
- [ ] Parsectagon overlay: pin upstream commit/tag, verify source/license coverage for shipped
      helper binaries (`version.dll`, `winmm.dll`, `ufc6_menu_*.exe`, `ufc6_menu_layer.dll`),
      and confirm artwork permission for `parsectagon.png`.
- [ ] PORTHEON/community memory-patch JSON permission/license and provenance of `shaders/`
      SPIR-V + build scripts, `shader_map.json`, cheat JSONs, screenshots, and naming/trademark
      usage.
- [ ] MinGW-w64 winpthreads notice/license (`libwinpthread-1.dll`) and Microsoft Visual C++
      runtime redistributable terms/notices for `msvcp140*.dll` / `vcruntime140*.dll`.
- [ ] Khronos Vulkan-Headers notice requirement for the compiled barycentric layer.
- [ ] Launcher fork defaults (`E:\Games\...`, generic demo user path) and unbuilt/unverified Qt
      launcher target.
- [ ] Final legal review of notices/claims in README, CHANGELOG and `docs/LEGAL-AUDIT.md`.
