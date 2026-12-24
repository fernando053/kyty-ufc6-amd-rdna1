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
- [ ] Launcher HDR guard: `UFC6CHEATS_TESTKEY=1 .\UFC6-Launcher.exe --selftest` exits 0 and the
      HDR toggle is hidden/disabled (no `--hdr` is ever passed; saved `launch.hdr` ignored).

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
      patched-tree commit in `source/README.md` and verification notes. Current state
      (2026-12-23): 52 files, 2,718 insertions(+), 209 deletions(-), SHA-256
      `f8ede35a57db893fa1a5fdc9292f73d2f32e71fe3f50b154e46d129e90af8c29`; patched tree `90f0b73c`.
- [ ] Confirm the payload binaries were rebuilt from that source and match: root
      `kyty_emulator.exe` = 35,234,816 B, SHA-256
      `f993b307ad20e52c779e6d12d32c85c4c953447a43cba0bbd0c21a50400c8cd3`; `UFC6-Launcher.exe` =
      516,608 B, SHA-256
      `4090333c3a7b0cef409429184c7bb0f984249f4c77c68804b50f2c7d001a4e83` (HDR guard, `--selftest` ok).
- [ ] **Sanitize build paths:** build from a neutral path or strip debug/source path strings so
      `kyty_emulator.exe` contains no local user profile path (`C:\Users\<name>`) or private
      build folder. Re-check with a quick string grep before packaging; see
      `source/REBUILD-REPORT.md` for prior sanitization notes.
- [ ] Confirm the payload contains no game files/keys and no `nvngx_dlss.dll`; `dlss/` keeps only
      its placeholder notice. Re-check `ufc6_pthread_original.dll` is not in the ZIP.

## 4. Update patch, notices and docs

- [ ] Regenerate `source/kytyps5-ufc6-rdna1.patch` if source changed; keep it tracked.
- [ ] Update `CHANGELOG.md`, `README.md`, `README.txt`, `version.txt` and any affected
      docs/FAQ/UX/site/community/profile/known-issues. Current audit/fix docs:
      `BC6H-STORAGE-FIX`, `BC5-VIEW-AUDIT`, `LABEL-FLUSH-ENV`, `HDR-SDR-COLOR-AUDIT`,
      `LAUNCHER-HDR-GUARD`, `REPLACEMENT-UPGRADES`, `SHADER-RUNTIME-B`, `GUEST-4A1E1FE`
      (plus `DOCS-AUDIT`/`LEGAL-AUDIT`/`LIVE-VALIDATION` marked as historical snapshots).
- [ ] Review and update `THIRD_PARTY_NOTICES-Additional.md`,
      `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md`, `CHANGES-Parsectagon-Overlay.txt`,
      `LICENSE-Parsectagon-Overlay.txt`, `LICENSE-AMD-FidelityFX.txt` (tracked root mirror)
      and runtime license files (`fsr/LICENSE-AMD-FidelityFX.txt`).
- [ ] Re-check `docs/LEGAL-AUDIT.md` §10 and `docs/LEGAL-FINAL.md` before publishing; address
      or explicitly carry forward pending legal items (see §7 below).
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
      `.spv`/45 `.meta` — 44 original + third `5429ea1e` interface `f3bbb940ab64083b`, with
      `.meta` feature/subgroup guards, five upgraded SPVs (0df40019, 0e9d8b7f, a31f7bf9,
      df673177, eaa2e431) and tightened guards on 46328ab4/7defe0f5/7646d6f0 (min 4) and
      ba78160c (min 32) — `fsr/`, `dlss/`, RDNA1 layer, launchers, configs, notices, source patch).
- [ ] Payload/config expectations: root `kyty_emulator.exe` 35,234,816 B SHA-256
      `f993b307ad20e52c779e6d12d32c85c4c953447a43cba0bbd0c21a50400c8cd3`; `UFC6-Launcher.exe`
      517,120 B SHA-256
      `4090333c3a7b0cef409429184c7bb0f984249f4c77c68804b50f2c7d001a4e83` (HDR toggle
      hidden/disabled, no `--hdr`; launcher selector remains 0.7/0.5/0.8, scripts/profiles
      support experimental 0.9/1.0); visual JSONs restore depth of field (`No depth of field`
      disabled), film grain off, filmic/vignette/lens dirt/motion blur restored, full shadows
      (quarter mods OFF; `.performance.json` keeps High quarter) + `KYTY_SHADOW_INTERVAL=1`,
      skip-intro mods on — current hashes
      `7e32cb9094d5baa79d943cc7128c3af3c3187492b966e16ce77d295933c98685` (0.7),
      `899f493dfc5dc192875dd783fafbc9c85854f4a7a44f56d22587163655a5dbd2` (0.5),
      `a4cf714ca54616c9370d2f5900a41ad076c84cc06e06271fedc915ebb0c2484a` (0.8),
      `ec65b311aad3322da4588c83a1376fdf09da19f1a1fd19f3c14f1b95f32c372a` (0.9 experimental),
      `f69542507081ddd47dfe88d31b588e92c0349578c81146419aa42477454d2a2e` (1.0 native experimental);
      `KYTY_BC_STORAGE_ALIAS` default on; intro T1/T2 probes remain off/reverted.
- [ ] Current Release ZIP SHA-256 (2026-12-23): compare the uploaded asset against the release `SHA256SUMS.txt` (hashes are updated on upload; do not hardcode in docs);
      refresh `dist/SHA256SUMS.txt` if anything is rebuilt.
- [ ] ZIP verification reports no forbidden game files (e.g. `eboot.bin`, `param.sfo`, `.pfs`,
      `.pkg`, `sce_sys/`, `PPSA23566-app0/`), no logs/caches, no `ufc6_pthread_original.dll` /
      `nvngx_dlss*.dll`, and no personal user-profile paths in text files (binaries are checked by
      name/size only, not exhaustively scanned).

## 6. Upload and verify release assets

- [ ] Create/push the release tag (e.g. `git tag v1.3.5-AMD-RDNA1 && git push origin <tag>`).
      GitHub Actions is disabled (account billing lock; workflows are archived in
      `docs/ci-disabled/`). Run `Validar-Repositorio.cmd` (or `tools/validate_all.ps1`) /
      `python tools/release.py --validate-only` locally; attach the **source snapshot**
      referenced by current `source/README.md` (`kytyps5-ufc6-rdna1-source-90f0b73c.tar.gz`,
      commit `90f0b73c`, tree `afe6e52c...`) as a release asset if it is not already attached
      and verify its SHA-256; it is not tracked in Git (removed from the tree by `4fc3eb5`).
      The archived workflow never builds the payload ZIP. Update this name if the patched tree
      changes.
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

Status as of 2026-12-23: detailed inventory, hashes and evidence are in `docs/LEGAL-AUDIT.md` §10,
`THIRD_PARTY_NOTICES-Additional.md` (§1–§10) and `docs/LEGAL-FINAL.md`. Notice text/links are in
place for the runtime/header items below and launcher defaults were re-verified; **external
permissions and legal decisions remain open** and must not be represented as cleared.

Notice/link items present (keep these files with the package):
- [x] MinGW-w64 winpthreads notice: upstream `COPYING` (MIT + Lockless BSD-3-Clause parts) is
      in `THIRD_PARTY_NOTICES-Additional.md` §1 for the user-supplied original runtime; the
      shipped `libwinpthread-1.dll` is a 135-export forwarder to `ufc6_pthread_original.*`
      (original not shipped; forbidden in Release ZIP). Record bridge source/terms and original
      revision if exact attribution is required.
- [x] Microsoft Visual C++ runtime: terms summary, EULA link, file list/versions, signatures
      and SHA-256 hashes are in `THIRD_PARTY_NOTICES-Additional.md` §2 (EULA not reproduced).
      Confirm the maintainer's licensed Visual Studio basis and unmodified copies before release.
- [x] Khronos Vulkan-Headers: upstream Apache-2.0 + MIT texts and copyright lines are in
      `THIRD_PARTY_NOTICES-Additional.md` §3; headers are not bundled. Record the header
      revision used to build the layer DLL and obtain the legal decision on any compiled-DLL
      notice obligation / license election.
- [x] Launcher defaults verified: current source patch and `UFC6-Launcher.exe` contain **no**
      `E:\Games`; only generic `C:\Users\Demo\...` / `C:\Users\Public` test/demo literals remain
      (9 wide `C:\Users\` hits in the launcher). `ufc6_menu_config.exe` has 2 wide
      `C:\Users\PrivateName\...` test-fixture strings ("must never be included"); emulator 0.
      No personal paths found.

External permission/license/source items still **PENDING** (obtain, remove/withhold, or carry
as known pending; do not fabricate permission or licenses):
- [ ] **AMD FidelityFX:** license note and inventory identify all three DLLs and their upstream
      v2.4.0 match, including `amd_fidelityfx_framegeneration_vk.dll` (`README.md` says shipped
      but unused; `README.txt` wording "FSR frame generation" under "Not included" needs
      clarification). Upstream MIT listing vs binary-only default section caveat is unresolved.
      **Recommendation: withhold/remove the framegeneration DLL from PAYLOAD while FG is
      disabled**, or confirm AMD's governing terms and include full upstream
      `docs/license.md` binary-redistribution terms + `3rdpartynotice.md` if kept.
- [ ] **Parsectagon overlay:** upstream tag `v0.9.97` observed at `6a63c4b1...` is recorded as a
      reference only; full source is not mirrored; local helper hashes/provenance are in
      `THIRD_PARTY_NOTICES-Additional.md` §4 (only `ufc6_menu_icons.exe` matches upstream
      v0.9.97 per `docs/PARSECTAGON-UPGRADE.md`). `ufc6_menu_icons.exe` is a PyInstaller bundle;
      its `runtime-licenses/` + `THIRD-PARTY-NOTICES.md` are embedded in the bundle, not shipped
      loose. **Recommendation: withhold/remove unverified helper binaries until pinned source
      and third-party notices are provided/verified**; confirm artwork permission for
      `parsectagon.png` (hash matches upstream artwork) — **withhold/replace it unless documented
      permission is obtained**.
- [ ] **PORTHEON/community memory-patch JSONs:** no license/permission file for
      `portheon-patch.json`, `ufc6-visual-01.004*.json` or `ufc6-perf-01.004.json`;
      `ufc6-cheats-01.004.json` attribution to `Danteh3-lab/kytyps5-2player-patch`
      (GPL-2.0 metadata observed in project docs) needs license/notice/source confirmation.
      Obtain permission/license or remove/withhold the affected files.
- [ ] **Shaders / `shader_map.json`:** lab notes document external `ufc6/lab` sources/hashes
      (glslang 16.7.0) but no shader source, rewrite scripts/tooling or license is tracked;
      provenance/rights for the 45 SPIR-V pairs and `shader_map.json` remain unverified.
      Withhold/remove or document provenance/rights and corresponding source/rebuild path.
- [ ] **Screenshots/artwork/names:** 14 tracked `docs/media/*.webp` captures lack recorded
      permission/license and are not covered by GPL-2.0; disclaimers exist in `README.md`,
      `README.txt`, `SECURITY.md` and `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` but are not
      permissions. Obtain permission or replace/withhold; complete trademark/naming review.
- [ ] **Qt launcher target:** optional `src/launcher` target (Qt 6.8.3 `msvc2022_64`) was not
      built/verified; shipped `UFC6-Launcher.exe` is the `ufc6/launcher` build. Build/verify it
      with Qt 6.8.3 or mark/document it as unverified/not shipped; fix stale `source/README.md:45`
      `E:\Games` wording when source/docs edits are allowed.
- [ ] **Final legal review:** technical notice pass is complete, but maintainer/legal review of
      the open external items and final wording remains pending. See `docs/LEGAL-FINAL.md`.
