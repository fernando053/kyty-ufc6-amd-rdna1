# Final QA audit — v1.3.5-AMD-RDNA1 (2026-12-23)

Read-only audit of the working tree (`main` at `74d5a1219bcadf8f43f5d7cec0df673141e6fd5a`, tracking
`origin/main`) and GitHub release `v1.3.5-AMD-RDNA1`. No source, script, payload or `.crush` files
were modified; no game was launched; no commit or push was made. The only file created is this
report. The tracked tree was clean at audit start (`git status --porcelain` empty;
`git ls-remote origin refs/heads/main` = `74d5a1219bcadf8f43f5d7cec0df673141e6fd5a`).

## Verdict / check matrix

| Check | Result | Notes |
|---|---|---|
| `python tools/validate_repo.py` | **PASS** | exit 0, all 11 JSON files `json ok`, `repo checks ok` |
| `python tools/smoke_check.py` | **PASS** | exit 0, 5/5 passed |
| `python tools/test_launchers.py` | **PASS (partial)** | exit 0; 4 passed, 0 failed, 30 skipped because `kyty_emulator` was running (main smoke) |
| `python tools/ufcprofile.py --selftest` | **PASS** | exit 0, `ufcprofile selftest ok` |
| Profiles `--check-files` (both) | **PASS** | exit 0 for `default-07` and `fast-05` |
| `python tools/shader_ab.py --selftest` | **PASS** | exit 0, `selftest ok (118 checks)` |
| All 45 shader pairs (`validate --spv --meta`) | **PASS** | 45/45 exit 0, 0 meta warnings, 45+45 files, no orphans |
| `UFC6CHEATS_TESTKEY=1 ./UFC6-Launcher.exe --selftest` | **PASS** | exit 0; GUI-subsystem binary emits 0 bytes stdout/stderr (exit code is the signal) |
| `tools/validate_all.ps1` (no game) | **PASS** | exit 0, `ALL VALIDATION CHECKS PASSED`; test_launchers had the same 30 skips |
| Source patch stats/SHA vs `source/README.md` and docs | **PASS** | 52 files, 2,718 insertions(+), 209 deletions(-), SHA-256 `f8ede35a…`; tree `afe6e52` reference unresolved publicly (see risks) |
| Root payload hashes | **PASS** | all match README/CHANGELOG/checklist/profile hashes (table below) |
| Docs relative links | **FAIL (minor)** | 1 broken link: `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` `[LICENSE](LICENSE)` |
| Docs privacy grep | **PASS** | no real personal name/profile path; only public repo handle, sanitized placeholders and Demo/Public test literals |
| Release ZIP integrity vs assets / `SHA256SUMS.txt` | **PASS** | downloaded ZIP = `b5f86c1c…`, equals GitHub asset digest, `SHA256SUMS.txt` and release-note expected hash; all 245 entries match working tree |
| Release ZIP SHA in repo docs | **FAIL** | five files cite stale `6709f06f…`; the ZIP itself also contains those stale docs |
| `git status` clean | **PASS at start** | empty before audit; after writing this report only `?? docs/FINAL-QA.md` is present |

## Detailed evidence

### 1. Python validation and selftests

- `python tools/validate_repo.py`: exit 0.
  `json ok` for `portheon-patch.json`, `shader_map.json`, `ufc6-cheats-01.004.json`,
  `ufc6-perf-01.004.json`, `ufc6-visual-01.004.json`,
  `ufc6-visual-01.004.performance.json`, `ufc6-visual-01.004.quality08.json`,
  `ufc6_menu_layer.json`, `profiles/default-07.ufcprofile.json`,
  `profiles/fast-05.ufcprofile.json`, `rdna1/ufc6_barycentric_layer.json`; `repo checks ok`.
- `python tools/smoke_check.py`: exit 0, `smoke check: 5/5 passed`:
  - no payload binaries tracked in Git: 133 tracked files, none runtime payload;
  - safe skip list has only the two approved hashes: 2 assignments in `jogar.ps1` and
    `precarregar-cache.ps1` use only `939730bf775eaf46,4136896e866848ff`;
  - performance JSON differs only in render-scale constant (`3333333F` -> `0000003F`) plus mod label;
  - README has download/release link;
  - source patch exists: `52 file diffs, 245368 chars`.
- `python tools/test_launchers.py`: exit 0, `launcher tests: 4 passed, 0 failed, 30 skipped`.
  Passed static tests: `static_jogar_process_guard`, `static_precarregar_process_guard`,
  `static_cmd_never_kills`, `static_quality_json_mapping`. Every runtime test was skipped with
  `kyty_emulator is already running (1 process(es)); skipping runtime tests instead of touching it`
  because the separate final smoke was running.
- `python tools/ufcprofile.py --selftest`: exit 0, `ufcprofile selftest ok`.
- Profile validation:
  - `default-07.ufcprofile.json`: exit 0,
    `OK default-07.ufcprofile.json: name=default-07 quality=0.7 visual_patch=ufc6-visual-01.004.json env=75 patch_files=1 profile_sha256=556d4d6ed412a3522258b75e19045dd591da6e9486c74840f02cec9740d9c48e`
  - `fast-05.ufcprofile.json`: exit 0,
    `OK fast-05.ufcprofile.json: name=fast-05 quality=0.5 visual_patch=ufc6-visual-01.004.performance.json env=75 patch_files=1 profile_sha256=7c4559f310316f34989eb5984945e3d5dacdcce39e89267f446919466d432557`
- `python tools/shader_ab.py --selftest`: exit 0;
  `list ok`, `validate ok`, `prepare ok`, `rollback.ps1 restore ok`, `prepare variants ok`,
  `compare ok`, `plan ok`, `selftest ok (118 checks)`.

### 2. Shader pairs (45)

- `tools/shader_ab.py list`: `pairs=45 (shaders/*.spv + paired .meta)`.
- `shaders/`: 90 files = 45 `.spv` + 45 `.meta`, 0 orphan pairs.
- Validated every pair with
  `python tools/shader_ab.py validate --spv shaders/<pair>.spv --meta shaders/<pair>.meta`:
  `pass=45 fail=0 total=45`; every output had `RESULT: OK` and `meta warnings: none`.
  Validation is the tool's documented shallow check (magic, version, `OpEntryPoint`, meta summary).
- Aggregate hash: `cd shaders && sha256sum * | sha256sum` =
  `e568c50beb5ad36f515f543a9682f116e15ab4f9c9402e9e803330515db20861`.
- The third `5429ea1e35018eb5` interface is present and valid:
  `shaders/5429ea1e35018eb5_iface_f3bbb940ab64083b.spv` 491,004 B,
  SHA-256 `e01c45574a52b1ad7bee4b0c84c0220d53459fa3f801df381858ac83fd6ee63c`;
  its `.meta` has `min_subgroup=1 max_subgroup=128 features=bda,float_controls_f32`.

### 3. Launcher self-test

- `UFC6CHEATS_TESTKEY=1 ./UFC6-Launcher.exe --selftest`: exit 0; stdout 0 bytes, stderr 0 bytes.
  This is consistent with `docs/LIVE-VALIDATION.md` (GUI-subsystem exe returns no stdout).
  The internal PASS lines are not observable; only the exit code can be checked.
- Binary marker spot check: wide `--selftest`, `UFC6CHEATS_TESTKEY`, `ufc6-visual-01.004.performance.json`,
  `--hdr`, `UFC6-Kyty-Launcher`; ASCII `amd_quality`; ASCII/wide `E:\Games` absent.

### 4. `tools/validate_all.ps1` (no game)

- Exit 0. Key output:
  - `+ git status --porcelain` -> `[OK] working tree clean`;
  - `validate_repo`, `smoke_check`, `test_launchers` -> `[OK]` (test_launchers again 4 passed, 30 skipped);
  - `verify-patches --selftest` -> `selftest ok`, `[OK]`;
  - `bench --selftest` -> `selftest ok`, `[OK]`;
  - `[OK] all local validations passed`;
  - `Validation suite passed (--validate-only: no ZIP built, nothing uploaded).`;
  - `PowerShell AST parse ok`; `[OK] runtime payload files present`;
  - `[OK] replay: temp replay: ... (103 non-empty lines)`;
  - `DRY RUN: no game will be launched`;
  - `game_smoke dry-run ok`; `ALL VALIDATION CHECKS PASSED`.
- Also run separately (all exit 0): `python tools/visual_guard.py --selftest`,
  `python tools/verify-patches.py --selftest`, `python tools/bench.py --selftest`,
  `python tools/port_patches.py --selftest`.

### 5. Source patch vs docs

- `git apply --stat source/kytyps5-ufc6-rdna1.patch` tail:
  `52 files changed, 2718 insertions(+), 209 deletions(-)`.
  Direct parse: files=52, insertions=2718, deletions=209; size 245,370 bytes;
  SHA-256 `f8ede35a57db893fa1a5fdc9292f73d2f32e71fe3f50b154e46d129e90af8c29`.
- Matches `source/README.md` (`52 files`, base `5a09ff29d6ecac072c028e9270c2e247c8cf3e7e`,
  patched tree `afe6e52`), `README.md:72`, `README.txt:139-141`, `CHANGELOG.md:20-22`,
  `docs/RELEASE-CHECKLIST.md:62-63`, `docs/LEGAL-AUDIT.md:44-45`,
  `docs/UPSTREAM-RADAR.md:7`, `docs/COMMUNITY_POSTS.md:61-62`, `docs/FAQ.md:57-58`.
- Public upstream base commit `5a09ff29d6ecac072c028e9270c2e247c8cf3e7e` resolves via GitHub API
  (`README: update status with current measurements`).
- Patched tree commit `afe6e52` does **not** resolve in public
  `Womack1127/KytyPS5-UFC6` (HTTP 422) or in the repository owner's `KytyPS5-UFC6` fork
  (HTTP 404); it is
  documented only as a hash in `source/README.md` and docs.

### 6. Root payload hashes (working tree)

| File | Size (B) | SHA-256 |
|---|---:|---|
| `kyty_emulator.exe` | 35,234,816 | `217e5461d00e7041244208fb040cc4e2581fbb0dfa868ea006761176f19b835c` |
| `UFC6-Launcher.exe` | 516,608 | `7a217b99f1dcb93e0ebb5872bf4651f65c9344841b5f9d4932407242191ad853` |
| `ufc6-visual-01.004.json` | 8,563 | `04aaa1775f8bbe34f0a551e43514dea14d3dab7bc61287abe96fa98eb9c7183b` |
| `ufc6-visual-01.004.performance.json` | 8,577 | `281fb98b4ca133a91d4af73d3e0db244ce2e78c75ecc52417ed50fc9689ff6db` |
| `ufc6-visual-01.004.quality08.json` | 8,581 | `878528612d097345037db873248f08db38027556216e8b26f373fa4a993e0806` |
| `ufc6-cheats-01.004.json` | 3,713 | `5241bed6f6fcf68e39948aa95230313e63c3616f07c1496156ef6ab926245d67` |
| `ufc6-perf-01.004.json` | 1,800 | `9febace9e60ee785205adefbd811e554a46d924311c16970db39ee9d85f867e9` |
| `version.txt` | 48 | `af0794d0fd8a2c2737d1ffb546a5b568d5e3f46d0705bf413e65fe1c6c3fa4ef` |
| `source/kytyps5-ufc6-rdna1.patch` | 245,370 | `f8ede35a57db893fa1a5fdc9292f73d2f32e71fe3f50b154e46d129e90af8c29` |
| `rdna1/ufc6_barycentric_layer.dll` | 255,488 | `8d9b50d06c0190e2d15a8de2f4eca63d705e152c719e9252edfeef0122cf1d9e` |

`version.txt` content: `v1.3.5-AMD-RDNA1 (Womack v1.3.5-testing3 base)`.
Visual preset `mods` state: `No depth of field` disabled (DOF restored), `No film grain` enabled
(grain off), `No motion blur` / `filmic pass` / `vignette` / `lens dirt` disabled (effects restored),
High quarter shadows enabled in all three presets; render-scale constants are `3333333F` (0.7),
`0000003F` (0.5, performance) and `CDCC4C3F` original (0.8 preset). Hashes match
`README.md:73`, `CHANGELOG.md:6-17`, `README.txt:136-142`, `docs/RELEASE-CHECKLIST.md:105-117`,
`docs/COMMUNITY_POSTS.md:72-74` and `docs/UFCPROFILE.md:56-64`.

### 7. Docs relative links and privacy

- Markdown relative links outside fenced/inline code across tracked `docs/**/*.md` and root `*.md`:
  58 files, 80 links checked, **1 broken**:
  - `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md:3`: `[LICENSE](LICENSE)` points to a non-existent
    root `LICENSE` (root has `LICENSE.txt` and `LICENSE-Parsectagon-Overlay.txt`).
  - Apparent other hits were code/backtick examples inside `docs/DOCS-AUDIT.md` and are not live links.
- HTML local `href`/`src` in `docs/site/`: all local links resolve; regex hits on inline
  `data:image/svg+xml` favicons are false positives.
- `docs/site/` GitHub `blob/main` links: 0 point to missing local files.
- Privacy grep over tracked files and release ZIP text files: no real personal username or local
  user-profile path. Hits are limited to the public GitHub owner handle in repo/release URLs,
  sanitized placeholders (`<user>`, `<local-user>`, `...`) and test/demo literals
  (user-profile-root `/Demo/...`, `/Public` and `/PrivateName` test literals in a config fixture).
  `kyty_emulator.exe` has 0 user-profile path strings; both binaries have 0 occurrences of the
  maintainer name.
- Minor stale wording: `docs/LEGAL-AUDIT.md:96` says `0 hits in UFC6-Launcher.exe` for user-profile
  paths, but the current launcher contains 9 wide occurrences, all user-profile-root `Public` or
  `Demo` self-test/demo paths (no personal identity).

### 8. GitHub release assets vs local checksums (downloaded & verified)

`gh release view v1.3.5-AMD-RDNA1`: non-draft, non-prerelease, name `v1.3.5 AMD RDNA1 (RX 5700 XT)`,
published `2026-12-21T12:10:59Z`, updated `2026-12-23T14:54:49Z`, `target_commitish=main`.

| Asset | Size (B) | GitHub digest / SHA-256 | Uploaded |
|---|---:|---|---|
| `kyty-ufc6-amd-rdna1-v1.3.5-AMD-RDNA1.zip` | 100,964,530 | `b5f86c1c40bc57665f9492238e03b3109b2488fff0124c335d439ae473dedc59` | 2026-12-23T14:54:33Z (updated 14:54:47Z) |
| `SHA256SUMS.txt` | 108 | `77440ecdccdb5840bf2add00dc061cead9810f22ce368ea5f2c2f460b196a642` | 2026-12-23T14:54:35Z |

- `SHA256SUMS.txt` content:
  `b5f86c1c40bc57665f9492238e03b3109b2488fff0124c335d439ae473dedc59  kyty-ufc6-amd-rdna1-v1.3.5-AMD-RDNA1.zip`.
- Downloaded ZIP to a temp directory outside the repo:
  actual SHA-256 = `b5f86c1c40bc57665f9492238e03b3109b2488fff0124c335d439ae473dedc59`,
  size = 100,964,530 B. Matches the asset digest, `SHA256SUMS.txt` and the release body's
  `expected ZIP SHA-256: b5f86c1c…`.
- ZIP contents: 245 file entries under top-level
  `kyty-ufc6-amd-rdna1-v1.3.5-AMD-RDNA1/`. Compared byte-by-byte against the working tree:
  **0 missing, 0 differing, 0 extra** (133 tracked files + payload). Key entries:
  - `kyty_emulator.exe` 35,234,816 B `217e5461…835c` (matches local);
  - `UFC6-Launcher.exe` 516,608 B `7a217b99…d853` (matches local);
  - all three visual JSONs match local hashes above;
  - `source/kytyps5-ufc6-rdna1.patch` 245,370 B `f8ede35a…8c29` (matches local);
  - `rdna1/ufc6_barycentric_layer.dll` 255,488 B `8d9b50d0…1d9e` (matches local);
  - `version.txt` matches local; `shaders/` has 45 `.spv` + 45 `.meta` and matches local;
  - `README.md`, `CHANGELOG.md`, `docs/RELEASE-CHECKLIST.md`, `source/README.md` match local.
- Forbidden-content scan: no `eboot.bin`/`param.sfo`/`.pfs`/`.pkg`/`sce_sys`/`PPSA23566-app0`, no logs,
  no `ufc6_pthread_original.dll`, no `nvngx_dlss*.dll`; only the intended placeholder
  `dlss/PUT nvngx_dlss.dll HERE.txt`.
- **FAIL — stale ZIP hash in repo docs:** `README.md:73`, `README.txt:142`,
  `CHANGELOG.md:10`, `docs/RELEASE-CHECKLIST.md:118` and `docs/COMMUNITY_POSTS.md:74` state the
  Release ZIP SHA-256 as
  `6709f06f6cb59d361bc9e47ffccee1d4087c04954b1f298f90c2e00656473fbf`.
  The published/downloaded asset is `b5f86c1c40bc57665f9492238e03b3109b2488fff0124c335d439ae473dedc59`.
  `b5f86c1c` appears 0 times in tracked docs. The ZIP itself contains the same stale `6709f06f…`
  strings in its README/CHANGELOG/RELEASE-CHECKLIST copies.
- Local `dist/` directory and local `dist/SHA256SUMS.txt` do not exist in this checkout; the
  comparison above used the downloaded release `SHA256SUMS.txt` asset.
- **Tag mismatch risk:** remote tag `refs/tags/v1.3.5-AMD-RDNA1` points to
  `6a6d7dc73d333f91bb86de632232c308b02479e7` (`Document release download, changelog and community
  launch posts`, 2026-12-21), 41 commits behind `HEAD`/`origin/main` (`74d5a12…`, 2026-12-23).
  The refreshed assets match `main` (`74d5a12…`), not the tag; an auto-generated source archive for
  that tag would be an older tree.

## Residual stale claims, bugs and risks

1. **Release ZIP checksum mismatch (release-doc blocker):** docs and ZIP-contained docs cite
   `6709f06f…73fbf`; live asset + `SHA256SUMS.txt` + release notes are `b5f86c1c…dc59`.
2. **Stale shader count in notice:** `THIRD_PARTY_NOTICES-Additional.md:508` says `shaders/`
   contains `44 .spv + 44 .meta`; actual payload is 45 + 45. (`CHANGELOG.md:66` also says 44 but is
   inside the historical v1.3.5 entry.)
3. **Broken relative link:** `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md:3` `[LICENSE](LICENSE)`
   has no matching `LICENSE` file.
4. **Unresolvable patched tree commit:** `source/README.md` references `afe6e52`; public
   `Womack1127/KytyPS5-UFC6` returns HTTP 422 for that SHA and the repository owner's
   `KytyPS5-UFC6` fork returns 404. Base commit `5a09ff29…` is public and resolves. Corresponding-source verification for the
   patch remains incomplete without the patched tree.
5. **Release tag is 41 commits behind main:** tag ref is `6a6d7dc…` (2026-12-21); published assets
   match `main` `74d5a12…` (2026-12-23).
6. **Stale literal claim in legal audit:** `docs/LEGAL-AUDIT.md:96` says 0 user-profile path hits in
   `UFC6-Launcher.exe`; current binary has 9 wide test/demo occurrences (user-profile-root
   `Public` and `Demo` paths), no personal identity.
7. **Test coverage gaps this session:** 30/34 `test_launchers.py` runtime checks were skipped
   because the emulator was running; `UFC6-Launcher.exe --selftest` is exit-code-only (no visible
   PASS lines); shader validation is shallow header/meta validation, not runtime GPU proof
   (`docs/REPLACEMENT-INTEGRITY.md`, `docs/SHADER-RUNTIME-B.md` still list untraceable/hold
   candidates such as `5f131363`, `683ae5d7`, `7646d6f0`, `935361a7`/`d50a4cc1`, `ba78160c`).
8. **Legal/provenance items still pending** (`docs/RELEASE-CHECKLIST.md` §7, `docs/LEGAL-AUDIT.md`):
   shader SPIR-V corresponding source/rebuild path, PORTHEON/community patch JSON permission,
   Parsectagon helper binaries/artwork permission, AMD FidelityFX framegeneration DLL shipping and
   notice alignment, Khronos Vulkan-Headers and VC++ runtime notices.
9. **No source-snapshot asset on release:** only the runtime ZIP and `SHA256SUMS.txt` are attached;
   the source snapshot asset mentioned as optional in the checklist is not published (the patch is
   in Git, but the patched tree commit is not publicly resolvable).

## Top follow-ups

1. Fix the Release ZIP SHA in `README.md`, `README.txt`, `CHANGELOG.md`,
   `docs/RELEASE-CHECKLIST.md` and `docs/COMMUNITY_POSTS.md` to the live `b5f86c1c…dc59` (and, if a
   new ZIP is built, refresh `SHA256SUMS.txt` and release assets together).
2. Fix `THIRD_PARTY_NOTICES-Additional.md` 44→45 shader pairs and the
   `[LICENSE](LICENSE)` link in `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` (point to
   `LICENSE.txt` or `LICENSE-Parsectagon-Overlay.txt`).
3. Publish or pin the patched tree (`afe6e52`) and ensure base `5a09ff29…` + patch reproduces the
   shipped `kyty_emulator.exe` source state; reconcile the `v1.3.5-AMD-RDNA1` tag with current main.
4. Re-run `python tools/test_launchers.py` after the separate game smoke finishes so the 30 runtime
   checks execute; consider making launcher selftest output observable and correcting the
   `docs/LEGAL-AUDIT.md` "0 hits" wording to say no personal paths (demo/Public literals only).
5. Resolve or explicitly accept the pending legal/provenance items before redistribution.


## Remediation (2026-12-23)
- Docs no longer hardcode the self-referential release ZIP hash; they point to the release asset `SHA256SUMS.txt`, which is updated at upload. Notices count fixed to 45+45 and Parsectagon `[LICENSE](LICENSE.txt)` fixed. Release ZIP rebuilt and uploaded after these fixes.
