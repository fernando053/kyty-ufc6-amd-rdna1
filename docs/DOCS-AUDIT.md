# Documentation audit — stale/contradictory claims after the 2026-12-22/23 fixes

> **Historical audit snapshot (2026-12-23, taken before integration commit 7af6630 and the docs-correction commit).** The findings below are preserved as reported; corrections were subsequently applied across the docs. Ground-truth values have since advanced further: the source patch is now **52 files / 2,718 insertions(+), 209 deletions(-)** (SHA-256 `f8ede35a57db893fa1a5fdc9292f73d2f32e71fe3f50b154e46d129e90af8c29`), `source/README.md` records patched tree `afe6e52`, the root `kyty_emulator.exe` is now **35,234,816 B** (SHA-256 `217e5461d00e7041244208fb040cc4e2581fbb0dfa868ea006761176f19b835c`), `UFC6-Launcher.exe` is **516,608 B** (SHA-256 `7a217b99f1dcb93e0ebb5872bf4651f65c9344841b5f9d4932407242191ad853`, HDR toggle hidden/disabled), and visual presets restore depth of field (`No depth of field` disabled; current hashes `04aaa177…7183b` / `281fb98b…ff6db` / `87852861…e0806`). The intermediate 50-file / 2,451-insertion patch (`d37fa62f…`, tree `e6f7b413…`), `35,228,160 B` / `d05e01c7…` root and `4e5394ea…` launcher were themselves superseded; values cited inside the audit body (`42`/`48 files`, `2187`, `488624ce…`, `554b8f65…`, `e61ec195…`/`631dfedb…`/`d587b8f8…`) are audit-time or intermediate snapshots.

Scope: read-only audit of the listed current-facing docs (`README.md`, `README.txt`, `docs/FAQ.md`,
`docs/KNOWN_ISSUES.md`, `docs/UX-GUIDE.md`, `docs/COMMUNITY_POSTS.md`, `docs/site/*.html`,
`docs/OPTIMIZER.md`, `docs/BENCHMARK.md`, `docs/UFCPROFILE.md`, `docs/RELEASE-CHECKLIST.md`,
`docs/LEGAL-AUDIT.md`, `docs/PERF-AB-RESULTS.md`, `docs/FIDELITY-AB.md`,
`docs/FIDELITY-MAX-PLAN.md`, `docs/HAIR-FIDELITY-ANALYSIS.md`, `docs/REA-RENDER-ANALYSIS.md`,
`docs/TEXTURE-READBACK-ANALYSIS.md`, `docs/PR-IMPORT-TEST.md`, `docs/UPSTREAM-AMD-INTEGRATION.md`,
`docs/PARSECTAGON-UPGRADE.md`, `docs/LIVE-VALIDATION.md`, `docs/PERF-INTRO-AB.md`,
`docs/UPSTREAM-RADAR.md`, `docs/ci-disabled/README.md`). No repo files were edited.

## 0. Verified ground truth used for comparisons

- Runtime scripts: `jogar.ps1:196` / `precarregar-cache.ps1:170` set
  `KYTY_FSR_SHARPNESS = '0.0'`; `jogar.ps1:218` / `precarregar-cache.ps1:188` set
  `KYTY_SHADOW_INTERVAL = '2'`; `KYTY_PORTABILITY_FORCE = '1'` in both.
- Launcher/patch: `source/kytyps5-ufc6-rdna1.patch` lines 3654–3655 set
  `Env(L"KYTY_SHADOW_INTERVAL", L"2")` and `Env(L"KYTY_FSR_SHARPNESS", L"0.0")`;
  `UFC6-Launcher.exe` contains UTF-16 `KYTY_SHADOW_INTERVAL` at `0x591a8`,
  `0.0` at `0x591d8`, `KYTY_FSR_SHARPNESS` at `0x591e0` (matches `docs/REA-RENDER-ANALYSIS.md:22`).
- Profiles/tools: `profiles/default-07.ufcprofile.json` and `fast-05.ufcprofile.json` both set
  `"KYTY_FSR_SHARPNESS": "0.0"` (line 40) and `"KYTY_SHADOW_INTERVAL": "2"` (line 67);
  `tools/ufcprofile.py` `ENV_DIRECT` defaults are `"KYTY_SHADOW_INTERVAL": "2"` (line 83) and
  `"KYTY_FSR_SHARPNESS": "0.0"` (line 86); `KNOWN_PATCH_SHA256` matches the current JSONs
  (`e61ec195…`, `631dfedb…`, `d587b8f8…`).
- Visual JSONs (`ufc6-visual-01.004*.json`): dynamic resolution off, film grain off (`No film grain`
  enabled), filmic pass/vignette/lens dirt/motion blur restored, `Shadows quarter (01.004): High`
  mode-12 + fallback enabled, DOF off, crowd off, scale 0.7/0.5/0.8 per preset.
- Shaders: `shaders/5429ea1e35018eb5_iface_ebc6bb5a670c5b1c.spv` = 490,816 B,
  MD5 `f58f192218dcad058bc31e83825b3a09`; `..._e2f8c63357d4d37f.spv` = 490,828 B,
  MD5 `b00d5423bda474507288c34e5e7e5917` (attenuated glint/R builds, not the old bit-exact
  cloud-16 files `c4860d48…`/`2980a74c…`). A third interface
  `shaders/5429ea1e35018eb5_iface_f3bbb940ab64083b.{spv,meta}` was added during this audit
  (12:21; 491,004 B, SHA-256 `e01c45574a52b1ad7bee4b0c84c0220d53459fa3f801df381858ac83fd6ee63c`,
  MD5 `f3c3077f0502d0115b5c2b0d5e7ea577`, meta `min_subgroup=1/max_subgroup=128`). Fixed skin
  shaders: `2398a94b…spv` = 127,440 B, MD5 `c993025ec30e8671b360e119ae240bbe`;
  `72122c80…spv` = 162,424 B, MD5 `e9de8a5e1198cd6b8dd9d0f4c667f1fa`.
- Current payload: `kyty_emulator.exe` = 35,219,968 B, SHA-256
  `488624ce87f542b0d1d01b5b060356885d38d36125252b46420d89ae7535be3b` (the sanitized AMD-PR
  candidate build documented in `docs/UPSTREAM-AMD-INTEGRATION.md:98`).
  `UFC6-Launcher.exe` = 516,608 B, SHA-256
  `4e5394ea1b8b42f6d7b9b29ff5e0e3b736f6f07795c8cb7a5397c0e16f6ebfef`.
- Source delta: `source/kytyps5-ufc6-rdna1.patch` is 48 files, 2,187 insertions(+), 140
  deletions(-) (`git apply --stat`), SHA-256 `c5914e8a…bf670`; `source/README.md:7` current
  patched-tree commit is `554b8f65b9933bcca1f1d95a8b4b54d54686e606` (note: source/README still says
  “42 files”, which is itself stale vs the patch).
- Workflows: `.github/workflows/` no longer exists; `validate.yml` and `release-source.yml` are in
  `docs/ci-disabled/`; local validation via `Validar-Repositorio.cmd` → `tools/validate_all.ps1`
  exists and matches `docs/ci-disabled/README.md`.

---

## 1. P0 — User-facing docs (README / FAQ / KNOWN_ISSUES / UX / site / community)

### README.md

| Location | Problem | Suggested replacement / action |
|---|---|---|
| `README.md:46` | States the tested config used `RCAS sharpness 0.0` but immediately says “measured before the sharpness/grain mitigation” — contradictory (the A/B was measured at sharpness 1.0/grain on). | Replace the parenthetical with: `(current shipped RCAS sharpness 0.0 / film grain off; the A/B numbers below were measured before the sharpness/grain mitigation, whose fps impact is negligible)` |
| `README.md:39` | Screenshot caption says `no post-fx blur`, but motion blur/post-fx are restored in the shipped presets; caption is stale for current config. | `Settings menu — 60 fps cap (older demo capture)` (or add “pre-restore demo capture”). |
| `README.md:72` | Old delta stats/hash: `42-file / ~1287-line` and patched tree `dbe90d01…`; current patch is 48 files / 2,187 insertions / 140 deletions and current `source/README.md` patched tree is `554b8f65b9933bcca1f1d95a8b4b54d54686e606`. | Replace with: `` `source/kytyps5-ufc6-rdna1.patch` is the full 48-file / ~2187-line delta …; patched tree commit `554b8f65b9933bcca1f1d95a8b4b54d54686e606` `` (and fix `source/README.md:7` “42 files” to 48). |
| `README.md:84` | Claims active GitHub Actions: `CI .github/workflows/validate.yml checks JSON, PowerShell syntax … on pushes/PRs`. Workflows were moved to `docs/ci-disabled/` because Actions is billing-blocked. | Replace with: `Issue forms: .github/ISSUE_TEMPLATE/ bug and performance reports; GitHub Actions is disabled (billing lock; workflows preserved in docs/ci-disabled/), so validate locally with Validar-Repositorio.cmd / tools/validate_all.ps1 (see docs/ci-disabled/README.md).` |
| `README.md:114` | `plus CI release-source workflow` — workflow is disabled/archived. | Replace with: `` `tools/release.py`, `tools/game_smoke.ps1`, `tools/replays/smoke.txt`, `docs/RELEASE-CHECKLIST.md`, and local validation via `Validar-Repositorio.cmd` / `tools/validate_all.ps1` (CI workflows archived in `docs/ci-disabled/`). `` |
| `README.md:127` | Broken backtick path `docs/RDNA1-ADAPTATION.diff` (file removed; CHANGELOG line 13 says removed; LEGAL-AUDIT marks resolved). | Replace with: `RDNA1 layer, shader set, configs and build fixes: this repository (source changes: source/kytyps5-ufc6-rdna1.patch; layer source: rdna1/ufc6_barycentric_layer.cpp).` |
| `README.md:85` | Docs list omits the new docs: FIDELITY-AB, FIDELITY-MAX-PLAN, HAIR-FIDELITY-ANALYSIS, REA-RENDER-ANALYSIS, TEXTURE-READBACK-ANALYSIS, LIVE-VALIDATION, PERF-INTRO-AB, PR-IMPORT-TEST, UPSTREAM-AMD-INTEGRATION, PARSECTAGON-UPGRADE, UPSTREAM-RADAR, ci-disabled/README.md. | Extend the line, e.g. append: `· [Intro A/B](docs/PERF-INTRO-AB.md) · [Fidelity A/B](docs/FIDELITY-AB.md) · [Fidelity plan](docs/FIDELITY-MAX-PLAN.md) · [Hair analysis](docs/HAIR-FIDELITY-ANALYSIS.md) · [Render analysis](docs/REA-RENDER-ANALYSIS.md) · [Texture/readback](docs/TEXTURE-READBACK-ANALYSIS.md) · [Live validation](docs/LIVE-VALIDATION.md) · [PR import test](docs/PR-IMPORT-TEST.md) · [Upstream AMD integration](docs/UPSTREAM-AMD-INTEGRATION.md) · [Parsectagon upgrade](docs/PARSECTAGON-UPGRADE.md) · [Upstream radar](docs/UPSTREAM-RADAR.md) · [Release checklist](docs/RELEASE-CHECKLIST.md) · [CI-disabled/local validation](docs/ci-disabled/README.md)`. |
| `README.md:100` | Only says skipping hair/lighting compute causes white hair; doesn’t mention the shipped fixed 5429 attenuation / fixed skin shaders. Not false, but user-facing gap after the 2026-12-23 fix. | Add: `The shipped 5429ea1e replacement already includes the white-glint/R-lobe attenuation (0.25/0.5) and the fixed skin shaders (2398a94b/72122c80, r20b-fixed); do not replace them with older files.` |
| `README.md:79` | Minor CI wording in `--selftest for CI`. | Optional: `--selftest for local validation`. |

### docs/FAQ.md

| Location | Problem | Suggested replacement / action |
|---|---|---|
| `docs/FAQ.md:41` | Directly contradicted by line 45 and by the shipped files: says the shipped `5429ea1e…spv` are the “bit-exact cloud-16 verified replacement”; current shipped SPVs are the attenuated glint/R builds (MD5 f58f1922…/b00d5423…, sizes 490,816/490,828). | Replace with: `The newer wave-size-agnostic rewrite of the hair-lighting compute 5429ea1e produced a pale/white crown and temporal flicker on RDNA1. The shipped shaders/5429ea1e35018eb5_iface_*.spv are the cloud-16 cube-swap builds with the white Marschner glint term (out_glint * 0.25) and R lobe (out_r0 * 0.5) attenuated, min_subgroup=1/max_subgroup=128, no forced wave32; tutorial captures show dark/normal hair and ~55.4 fps median. Do not reintroduce the older rewritten 5429 SPIR-V.` |
| `docs/FAQ.md:43` | Stale sentence: “If the gray/white crown persists, the hair-lighting replacement 5429ea1e is still under investigation (see docs/HAIR-FIDELITY-ANALYSIS.md when available).” Fix was applied 2026-12-23 (line 45), and the doc exists. | Replace the final sentence with: `The 2026-12-23 glint/R attenuation and fixed skin shaders (2398a94b/72122c80, r20b-fixed) resolve the remaining crown; see the entry below and [docs/HAIR-FIDELITY-ANALYSIS.md](HAIR-FIDELITY-ANALYSIS.md).` |

### docs/KNOWN_ISSUES.md

| Location | Problem | Suggested replacement / action |
|---|---|---|
| `docs/KNOWN_ISSUES.md:21` | Says shipped `5429ea1e` is the “verified cloud-16 bit-exact shader”; stale after the 2026-12-23 glint/R attenuation and fixed skin shaders. | Replace with: `- **Hair white/flicker fix (2026-12-23):** the shipped 5429ea1e replacement uses the verified cloud-16 cube-swap source with wave-size-agnostic metadata (min_subgroup=1/max_subgroup=128) and attenuated white glint (out_glint * 0.25) / R lobe (out_r0 * 0.5) for both interfaces; fixed skin shaders 2398a94b/72122c80 (r20b-fixed) are shipped too. Do not reintroduce the earlier rewrite or older skin binaries.` |

### docs/COMMUNITY_POSTS.md

| Location | Problem | Suggested replacement / action |
|---|---|---|
| `docs/COMMUNITY_POSTS.md:72` | Reddit r/emulation draft says `tuned visual patches (post-fx off, dynamic res off)` — post-fx (filmic/vignette/lens dirt/motion blur) are restored; only film grain is off. | Replace with: `> tuned visual patches (film grain off; filmic/vignette/lens dirt/motion blur restored, High quarter shadows, dynamic res off) and a cache-prewarm script.` |
| `docs/COMMUNITY_POSTS.md:172` | YouTube/Shorts draft repeats `tuned visual patches (post-fx off, dynamic resolution off)`. | Replace with: `> FSR 3.1.6 sharpness 0.0 and tuned visual patches (film grain off; filmic/vignette/lens dirt/motion blur restored, High quarter shadows, dynamic resolution off).` |
| `docs/COMMUNITY_POSTS.md:43-44` | “What’s included” doesn’t state current visual config; optional update to avoid reuse of “post-fx off” phrasing. | Optional addition: `Visual presets: film grain off, filmic/vignette/lens dirt/motion blur restored, High quarter shadows + KYTY_SHADOW_INTERVAL=2, dynamic resolution/DOF/crowd off.` |

### docs/site/*.html

| Location | Problem | Suggested replacement / action |
|---|---|---|
| `docs/site/index.html:137` | Says all presets `disable dynamic resolution, motion blur, film grain, vignette, depth of field, lens dirt and crowd rendering.` Motion blur/vignette/lens dirt are restored; filmic pass and shadows also missing/wrong. | Replace paragraph with: `<p><code>ufc6-visual-01.004.json</code> is the sharper 0.7 default; <code>.performance.json</code> is the softer, faster 0.5; <code>.quality08.json</code> is the experimental 0.8. All disable dynamic resolution, film grain, depth of field and crowd rendering; restore filmic pass, vignette, lens dirt, motion blur and High quarter shadows; and set the fixed render scale for the chosen preset.</p>` |
| `docs/site/compat.html:253` | `Sharpness 1.0.` — stale (current shipped sharpness is 0.0 / RCAS disabled). | Replace cell with: `<td>Sharpness 0.0 (RCAS disabled). Presets: 0.7 (1344&times;756), 0.5 (960&times;540), experimental 0.8 (1536&times;864) &rarr; 1920&times;1080.</td>` |
| `docs/site/how-it-works.html:84` | `source/kytyps5-ufc6-rdna1.patch (42 files, ~1287 lines)` — current patch is 48 files, 2,187 insertions(+), 140 deletions(-). | Replace with: `… (48 files, ~2187 insertions) against upstream …` |
| `docs/site/how-it-works.html:337` | Same stale `42 files, ~1287 insertions` and old patched tree `dbe90d01…`. | Replace with: `… 48 files, ~2187 insertions against upstream Womack1127/KytyPS5-UFC6 commit 5a09ff29d6ecac072c028e9270c2e247c8cf3e7e (v1.3.5-testing3 base; patched tree 554b8f65b9933bcca1f1d95a8b4b54d54686e606). …` |
| `docs/site/index.html:215-218` | Docs links omit FAQ/FIDELITY-AB/HAIR-FIDELITY-ANALYSIS/LIVE-VALIDATION/RELEASE-CHECKLIST/ci-disabled; site has no links to the hair/fidelity docs at all. | Optional add links: `docs/FAQ.md`, `docs/FIDELITY-AB.md`, `docs/HAIR-FIDELITY-ANALYSIS.md`, `docs/LIVE-VALIDATION.md`, `docs/RELEASE-CHECKLIST.md`, `docs/ci-disabled/README.md`. |

### docs/UX-GUIDE.md and README.txt

- `docs/UX-GUIDE.md`: no stale/contradictory claims found for the recent fixes — line 143/348 already say
  `FSR 3.1.6 sharpness 0.0`, film grain off, `High quarter shadows (`KYTY_SHADOW_INTERVAL=2`)`, and line
  202/406 correctly says not to skip `5429ea1e`/`0df40019`. Optional gaps: line 10 only links
  FAQ/KNOWN_ISSUES (add `HAIR-FIDELITY-ANALYSIS.md`/`FIDELITY-AB.md`/`RELEASE-CHECKLIST.md`/`ci-disabled/README.md`);
  line 202/406 could note the shipped 5429/skin shaders already include the 2026-12-23 fixes.
- `README.txt`: no stale fix-related numbers found. Line 97-98 says keep `5429ea1e`/`0df40019` enabled
  (still correct) but could add “shipped 5429ea1e is the attenuated glint/R build; fixed skin shaders
  2398a94b/72122c80 are included”. Lines 87-88 docs list omits FAQ, KNOWN_ISSUES, UX-GUIDE and all new
  docs; add them (same list as README.md:85).

---

## 2. P1 — Analysis / report docs with stale claims

### docs/FIDELITY-AB.md

| Location | Problem | Suggested replacement / action |
|---|---|---|
| `docs/FIDELITY-AB.md:14-15` | Present-tense stale claim: “The shipped `ufc6-visual-01.004.json` disables motion blur, film grain, the post-fx film pass, vignette and lens dirt, and `jogar.ps1` sets `KYTY_SHADOW_INTERVAL=0`”. This is the pre-fidelity baseline, not current shipped state; contradicts line 2 and current JSON/scripts. | Replace with: `At the time of this A/B (2026-12-22), the baseline ufc6-visual-01.004.json disabled motion blur, film grain, the post-fx film pass, vignette and lens dirt, and jogar.ps1 set KYTY_SHADOW_INTERVAL=0 (shadow atlas never drawn).` |
| `docs/FIDELITY-AB.md:134-148` | “Recommended exact changes” still recommends `No film grain` `enabled: false` (restores film grain) and reads as current; shipped config intentionally keeps grain off (`No film grain` enabled) after commit 5f71e88. | Add at line 136: `**Historical recommendation (partly superseded):** the shipped config restores motion blur/filmic/vignette/lens dirt and High quarter shadows at KYTY_SHADOW_INTERVAL=2, but keeps No film grain enabled (grain OFF) as the hair-sparkle mitigation (commit 5f71e88).` Keep the film-grain row only as the tested alternative. |

### docs/FIDELITY-MAX-PLAN.md

| Location | Problem | Suggested replacement / action |
|---|---|---|
| `docs/FIDELITY-MAX-PLAN.md:11` | `(source of truth, not the stale README text)` — README was refreshed in commit 03aa671; no longer stale. | Change to `(source of truth; verified against current scripts/configs)` |
| `docs/FIDELITY-MAX-PLAN.md:29` | Broken path `tools/PERF-AB-RESULTS.md`; actual file is `docs/PERF-AB-RESULTS.md`. | Replace `tools/PERF-AB-RESULTS.md` with `docs/PERF-AB-RESULTS.md`. |
| `docs/FIDELITY-MAX-PLAN.md:144` | Describes `5429ea1e` as only “cube-swap (2 iface files)”; shipped files now also have glint/R attenuation. | Update note: `attenuated cloud-16 cube-swap (glint*0.25/R*0.5; MD5 f58f1922…/b00d5423…); do not skip; do not reintroduce old rewrite.` |
| `docs/FIDELITY-MAX-PLAN.md:145` | Skin watch item cites old MD5s `1dc8975c…`, `ea047d0d…` (cloud-18d risk). Current fixed r20b-fixed builds are `c993025e…` (2398a94b) and `e9de8a5e…` (72122c80), no black-skin risk observed. | Replace with: `fixed r20b-fixed builds shipped (MD5 c993025ec30e8671b360e119ae240bbe / e9de8a5e1198cd6b8dd9d0f4c667f1fa); black-patch risk removed; verify shader-replace: hits and skin in menu/select/fight.` |
| `docs/FIDELITY-MAX-PLAN.md:151-156` | Section 1.4 says README/FAQ/UX-GUIDE/KNOWN_ISSUES/COMMUNITY_POSTS “still say FSR sharpness 1.0, KYTY_SHADOW_INTERVAL=0, and film grain restored” and `FAQ.md:43` has empty values — false after commits 03aa671/3bccaed. | Replace bullet with: `Documentation drift was fixed in commits 03aa671/3bccaed: README/FAQ/UX-GUIDE/KNOWN_ISSUES/COMMUNITY_POSTS now state sharpness 0.0, shadow interval 2, and grain off. docs/FIDELITY-AB.md line 2 marks its sharpness-1.0/grain-on captures as historical.` |
| `docs/FIDELITY-MAX-PLAN.md:159-161` | Claims `tools/ufcprofile.py` still defaults `KYTY_FSR_SHARPNESS=1.0`, `KYTY_SHADOW_INTERVAL=0` and `KNOWN_PATCH_SHA256` mismatch; all now fixed (`0.0`, `2`, hashes `e61ec195…`/`631dfedb…`/`d587b8f8…`). | Replace with: `tools/ufcprofile.py ENV_DIRECT now defaults KYTY_FSR_SHARPNESS=0.0 and KYTY_SHADOW_INTERVAL=2, and KNOWN_PATCH_SHA256 matches the current visual JSONs (e61ec195… / 631dfedb… / d587b8f8…); profiles/default-07 patch_files matches.` |
| `docs/FIDELITY-MAX-PLAN.md:162-165` | Says `docs/REA-RENDER-ANALYSIS.md was not found in <repo>`; the file exists (added in 03aa671) and is now part of the repo. | Replace with: `docs/REA-RENDER-ANALYSIS.md now exists (added 2026-12-23) and should be included with docs/TEXTURE-READBACK-ANALYSIS.md in the analysis baseline.` |
| `docs/FIDELITY-MAX-PLAN.md:427` | “the historical black-skin SPV risk and stale docs remain watch items” — both addressed (fixed skin shaders; docs refreshed). | Update to: `hair/skin SPVs now use the fixed 2026-12-23 builds and the stale docs were refreshed; keep the shader-replace/skin checks as regressions.` |

### docs/REA-RENDER-ANALYSIS.md

| Location | Problem | Suggested replacement / action |
|---|---|---|
| `docs/REA-RENDER-ANALYSIS.md:281` | Calls shipped `5429ea1e` “current verified cloud-16 cube-swap replacement per FAQ/CHANGELOG” — incomplete after 2026-12-23; shipped files also attenuate glint/R. | Update to: `wave-size agnostic; attenuated cloud-16 cube-swap replacement (glint*0.25/R*0.5; MD5 f58f1922…/b00d5423…) per CHANGELOG/HAIR-FIDELITY-ANALYSIS; older rewrite caused white crown/flicker.` |
| `docs/REA-RENDER-ANALYSIS.md:356-362` | “Stale docs / allowlist” bullet is now false: README/README.txt/FAQ/KNOWN_ISSUES/COMMUNITY_POSTS state 0.0/2; `tools/ufcprofile.py:83-86` now defaults `"0.0"`/`"2"`; FAQ:43 is not empty. | Replace bullet with: `**Docs/profile alignment (resolved 2026-12-23):** jogar.ps1:196, precarregar-cache.ps1:170, UFC6-Launcher.exe (0.0 at 0x591d8), profiles/*.ufcprofile.json and tools/ufcprofile.py ENV_DIRECT now use KYTY_FSR_SHARPNESS=0.0 and KYTY_SHADOW_INTERVAL="2"; current docs state 0.0/2 and grain off (docs/FIDELITY-AB.md line 2 notes its captures used 1.0/grain ON). Treat scripts + launcher binary as source of truth.` |
| `docs/REA-RENDER-ANALYSIS.md:436-437` | “`tools/ufcprofile.py:83` still defaults the allowlist value to `"0"` — stale vs scripts.” Fixed in commit 3bccaed. | Replace with: `` `tools/ufcprofile.py:83` now defaults `KYTY_SHADOW_INTERVAL` to `"2"` (matched to scripts). `` |
| `docs/REA-RENDER-ANALYSIS.md:565-567` | Hair evidence item 2 says current `5429ea1e` SPVs are only the verified cloud-16 cube-swap replacement; missing the 2026-12-23 glint/R attenuation and fixed skin shaders. | Replace item 2 with: `Old wave-agnostic 5429ea1e rewrite produced pale/white crown + temporal flicker; current 5429ea1e35018eb5_iface_*.spv are the attenuated cloud-16 builds (out_glint * 0.25, out_r0 * 0.5; MD5 f58f1922…/b00d5423…, min_subgroup=1/max_subgroup=128), and fixed skin shaders 2398a94b/72122c80 (r20b-fixed) are shipped (CHANGELOG/HAIR-FIDELITY-ANALYSIS).` |
| `docs/REA-RENDER-ANALYSIS.md:573` | “the hair color itself is fixed by 1–4” — attenuation is an additional fix; item 5 covers FSR/grain, not hair-color attenuation. | Change to `the hair color is fixed by 1–4 plus the 2026-12-23 glint/R attenuation and fixed skin shaders.` |
| `docs/REA-RENDER-ANALYSIS.md:590` | Table says `2 (scripts); docs/profile stale` — docs and profiles now aligned. | Change to `2 (scripts, launcher, profiles, docs)`. |
| `docs/REA-RENDER-ANALYSIS.md:616-621` | P0 “Fix shipped config/doc drift” claims README/FAQ/etc still say 1.0, `ufcprofile.py` defaults 0/1.0, FAQ:43 empty; all fixed. | Replace item 2 with: `2. **P0 — Documentation/profile drift (RESOLVED 2026-12-23, commits 03aa671/3bccaed).** Scripts/launcher/profiles and docs now use KYTY_FSR_SHARPNESS=0.0 and KYTY_SHADOW_INTERVAL=2; tools/ufcprofile.py defaults 0.0/2 and KNOWN_PATCH_SHA256 matches the shipped JSONs. Keep it aligned in future changes.` |
| `docs/REA-RENDER-ANALYSIS.md:628-629` | Requires `5429ea1e` files to be “the verified cloud-16 pair” only; now they are the attenuated builds. | Change to: `5429ea1e files must be the attenuated cloud-16 pair (glint*0.25/R*0.5; MD5 f58f1922…/b00d5423…, min_subgroup=1, max_subgroup=128), not the old rewrite; fixed skin shaders 2398a94b/72122c80 (r20b-fixed) must be present.` |
| `docs/REA-RENDER-ANALYSIS.md:691` | Open unknowns says “the 5429ea1e cloud-16 pair are accepted” — update wording to attenuated pair. | Replace with `… whether 0df40019/2ef93a49 required_subgroup=64 and the attenuated 5429ea1e cloud-16 pair are accepted …` |

### docs/HAIR-FIDELITY-ANALYSIS.md

This doc was added with the fix commit; its analysis sections are pre-fix snapshots and are now partly contradicted by the “Applied result” at line 356.

| Location | Problem | Suggested replacement / action |
|---|---|---|
| `docs/HAIR-FIDELITY-ANALYSIS.md:12-18,89-107,231-233` | Says the repo ships only two 5429 interfaces and that the third `f3bbb940ab64083b` is missing / “kept: no valid replacement”; the third interface has now been added (`shaders/5429ea1e35018eb5_iface_f3bbb940ab64083b.{spv,meta}`, 491,004 B; see `docs/HAIR-F3BBB-FIX.md`). | Replace the “missing third interface” section with: `Third interface f3bbb940ab64083b added 2026-12-23 (491,004 B; SHA-256 e01c4557…6ee63c); see docs/HAIR-F3BBB-FIX.md. The earlier kept/log-line observations are historical.` Update TL;DR item 1/5 accordingly. |
| `docs/HAIR-FIDELITY-ANALYSIS.md:24-25` | Says “The current root is the old verified 490 KB cloud-16 shader (both interface variants reproduced bit-exactly…)”; current shipped files are the attenuated 490,816/490,828 B builds (plus the new f3bbb 491,004 B build). | Replace with: `Before the 2026-12-23 fix the root was the old verified 490 KB cloud-16 shader (c4860d48…/2980a74c…); the current shipped files are the attenuated builds in the Applied result below (490,816/490,828 B; MD5 f58f1922…/b00d5423…) plus the f3bbb interface added later.` |
| `docs/HAIR-FIDELITY-ANALYSIS.md:26-32` | Present-tense “white/gray crown is still visible in every captured configuration … after the 17:27 fix”; superseded by Applied result line 357 (dark/normal hair, no white specks). | Prefix: `Pre-fix evidence (historical; superseded by the 2026-12-23 Applied result):` or update to state current captures show normal dark hair. |
| `docs/HAIR-FIDELITY-ANALYSIS.md:43-44` | Table lists old sizes/MD5s (`490 776`/`c4860d48…`, `490 788`/`2980a74c…`) as what is in `shaders/` today; current files are 490,816/490,828 B, MD5 `f58f192218dcad058bc31e83825b3a09` (ebc6) and `b00d5423bda474507288c34e5e7e5917` (e2f8), plus `f3bbb…spv` = 491,004 B MD5 `f3c3077f0502d0115b5c2b0d5e7ea577`. | Update the two rows with current sizes/MD5s and add the f3bbb row; note they are “attenuated cloud-16 (glint 0.25/R 0.5) per Applied result; pre-fix hashes were c4860d48…/2980a74c…”. |
| `docs/HAIR-FIDELITY-ANALYSIS.md:50-56` | Build recipe says the recipe yields `c4860d48…/490 776 B` and `2980a74c…/490 788 B`; the current `lab/study16/5429ea1e35018eb5.comp` was edited for attenuation, so those outputs are the old unattenuated build. | Add note: `These hashes/sizes are for the pre-fix unattenuated comp; with out_glint*0.25/out_r0*0.5 the outputs are 490,816/490,828 B with MD5 f58f1922…/b00d5423… (Applied result).` |
| `docs/HAIR-FIDELITY-ANALYSIS.md:292-294` | “Recommended order: A, then B…” — final applied result only did B (both glint and R); f3bbb (Option A) was added separately during this audit (12:21). | Replace with: `Applied 2026-12-23: Option B with out_glint * 0.25 and out_r0 * 0.5 (shipped interfaces) and the f3bbb interface added (see docs/HAIR-F3BBB-FIX.md).` |
| `docs/HAIR-FIDELITY-ANALYSIS.md:307-312` | Validation requires all three iface lines (`ebc6`, `e2f8`, `f3bbb`) and no `kept` line; now all three files exist (f3bbb added 12:21), so update the doc to note the current three-file state rather than a future Option A. | Replace with: `… require all three iface lines (ebc6, e2f8, f3bbb — all three are now shipped) and no kept: line for 5429.` |

### docs/UPSTREAM-AMD-INTEGRATION.md, docs/PR-IMPORT-TEST.md, docs/LIVE-VALIDATION.md

| Location | Problem | Suggested replacement / action |
|---|---|---|
| `docs/UPSTREAM-AMD-INTEGRATION.md:8,99,117` | Says root `kyty_emulator.exe` was restored byte-identical to `6c27a5a2…74d006` / 35,165,184 B. Current root is the sanitized AMD-PR candidate `488624ce87f542b0d1d01b5b060356885d38d36125252b46420d89ae7535be3b`, 35,219,968 B (same as line 98 `dist/kyty_emulator-amd-prs.exe`). | Update these lines to record the historical state and the current root: e.g. line 8 `… temporarily swapped with the AMD-PR build (488624ce…); root now contains that sanitized build (35,219,968 B)`, and line 99 label `Original root before adoption`. |
| `docs/UPSTREAM-AMD-INTEGRATION.md:163-165` | Recommendation still says keep `integration/amd-prs-bundle` as candidate and validate `dist/kyty_emulator-amd-prs.exe` before release against the “v1.3.4 root”; the candidate hash is now the root payload and source patch was updated (b2790fc/source README 554b8f65). | Replace with: `Adopted: root kyty_emulator.exe is the sanitized AMD-PR build 488624ce… (35,219,968 B); source patch/source README updated (554b8f65…). Keep integration/amd-prs-bundle as the commit chain; port #2899 only if an ID-only draw path is added.` |
| `docs/UPSTREAM-AMD-INTEGRATION.md:77-82` | Lists only three branch commits (`02beadf`, `7ea21e5`, `a83f946`); branch has since advanced to `554b8f65` (launcher sharpness 0.0 / later fixes per `source/README.md`). | Append: `Branch head since advanced to 554b8f65b9933bcca1f1d95a8b4b54d54686e606 (includes launcher FSR sharpness 0.0).` |
| `docs/PR-IMPORT-TEST.md:95-96,170` | Records root `kyty_emulator.exe` as `6c27a5a2…` / 35,165,184 B and backup as identical; current root is `488624ce…` / 35,219,968 B. `dist/kyty_emulator-pr2799-2798.exe` is not present now. | Add historical note before table: `2026-12-21 test baseline: root was 6c27a5a2… (35,165,184 B); it was later replaced by the AMD-PR build 488624ce… (35,219,968 B, see docs/UPSTREAM-AMD-INTEGRATION.md).` Keep table as historical evidence. |
| `docs/LIVE-VALIDATION.md:86-88` | Launcher artifact hash `6231e1a3…` matches `source/LAUNCHER-UI-REPORT.md`, but current `UFC6-Launcher.exe` is SHA-256 `4e5394ea1b8b42f6d7b9b29ff5e0e3b736f6f07795c8cb7a5397c0e16f6ebfef` (516,608 B). | Update to current hash or add note: `Validated launcher build was 6231e1a3…; rebuilt current launcher is 4e5394ea… (includes FSR sharpness 0.0).` |
| `docs/LIVE-VALIDATION.md:186` | Root exe row says 35,165,184 / `6c27a5a2…`; current root is 35,219,968 / `488624ce87f542b0d1d01b5b060356885d38d36125252b46420d89ae7535be3b`. | Update row to current payload and mark old 35,165,184/`6c27a5a2…` as historical backup reference. |

### docs/UFCPROFILE.md

| Location | Problem | Suggested replacement / action |
|---|---|---|
| `docs/UFCPROFILE.md:40` | Example author `UFC6-Kyty-v1.3.4-AMD contributors` retains old v1.3.4 naming while release is `v1.3.5-AMD-RDNA1` (same string is in `profiles/*.json` metadata, outside this doc audit). | Replace with `"author": "UFC6-Kyty-v1.3.5-AMD-RDNA1 contributors"` (and update sample profiles’ author string). |
| `docs/UFCPROFILE.md:56` | Example `patch_files` SHA-256 `5a091318…` is stale; current `ufc6-visual-01.004.json` is `e61ec195785d6b54d04e34f9ffa7214655b5b360463e30d7b0c2283a3b7466fa`. | Replace hash with `e61ec195785d6b54d04e34f9ffa7214655b5b360463e30d7b0c2283a3b7466fa`. |

### docs/PARSECTAGON-UPGRADE.md

| Location | Problem | Suggested replacement / action |
|---|---|---|
| `docs/PARSECTAGON-UPGRADE.md:38-39,137-138` | Quotes `source/README.md` patched tree commit as `b5a48ca16b43087abcf6b7a3b8fa0ecf25f48d10`; current `source/README.md` says `554b8f65b9933bcca1f1d95a8b4b54d54686e606` (and patch is 48 files, not 42). | Replace `b5a48ca16b43087abcf6b7a3b8fa0ecf25f48d10` with `554b8f65b9933bcca1f1d95a8b4b54d54686e606` in both places. Optionally add a status note that the 0.9.100 upgrade recommendation is still not applied (bundle remains v0.9.97 per README/version.dll). |

### docs/UPSTREAM-RADAR.md

| Location | Problem | Suggested replacement / action |
|---|---|---|
| `docs/UPSTREAM-RADAR.md:46` | Says patch is “42 arquivos” / “39 de 42”; current patch is 48 files (2,187 insertions) per `git apply --stat`. | Update to `48 arquivos` (and recompute overlap counts), or add a status note at line 3: `Atualização pós-b2790fc: patch = 48 arquivos`. Lines 13/35/149/251/276 also carry the stale 42-file/39-of-42 counts. |
| `docs/UPSTREAM-RADAR.md:47` | Says local patch does **not** contain `KnownPace`/`0x7ED8640`/`Game speed meter` from Womack `gamePatch.cpp`; commit b2790fc adopted `src/loader/gamePatch.cpp` with KnownPace/GameSpeedLine and patch file list includes `src/loader/gamePatch.cpp`. | Replace with: `Verificado por grep: o patch local agora contém src/loader/gamePatch.cpp com KnownPace/GameSpeedLine (cherry-pick Womack v1.3.6 em b2790fc); continua sem AssociateStencil/ClearMeta/stencil_ids (#2798/#2799 — equivalências locais em docs/PR-IMPORT-TEST.md).` |
| `docs/UPSTREAM-RADAR.md:25,249` | Lists “Sincronizar com Womack v1.3.6 / cherry-pick gamePatch.cpp” as a next action; already done in b2790fc (and line 249 says “nosso patch não toca esse arquivo”, now false). | Mark action as done: `Feito em b2790fc: gamePatch.cpp KnownPace/GameSpeedLine cherry-pick aplicado; restam apenas etapas B/C (multi-thread/own-queue) se desejado.` and update line 249 to note `gamePatch.cpp` is now modified by our patch. |

### docs/RELEASE-CHECKLIST.md

| Location | Problem | Suggested replacement / action |
|---|---|---|
| `docs/RELEASE-CHECKLIST.md:99-101` | References `.github/workflows/release-source.yml` validating on tags and attaching source snapshot; workflow is in `docs/ci-disabled/` and Actions is disabled. | Replace with: `GitHub Actions is disabled (billing lock; workflows archived in docs/ci-disabled/). Run Validar-Repositorio.cmd (or tools/validate_all.ps1) / python tools/release.py --validate-only locally; attach the source snapshot kyty-ufc6-source-<tag>.zip + SHA256SUMS-source.txt manually if needed. It never builds the payload ZIP.` |

### docs/PERF-INTRO-AB.md

| Location | Problem | Suggested replacement / action |
|---|---|---|
| `docs/PERF-INTRO-AB.md:53` | Lists `KYTY_SHADOW_INTERVAL=0` as shipped default recorded for every run; that was true for the 2026-12-21 runs, but current shipped default is 2 (fidelity pass). | Change to: `` `KYTY_SHADOW_INTERVAL=0` (at A/B time; current shipped default is `2`, see docs/FIDELITY-AB.md) ``. |

### docs/LEGAL-AUDIT.md

This audit is a 2026-12-21 snapshot and many statements were superseded by later commits. Grouped findings with exact locations:

| Location | Problem | Suggested replacement / action |
|---|---|---|
| `docs/LEGAL-AUDIT.md:7-8` | Snapshot HEAD `4753a57` / 44 tracked files; repo HEAD is now `3bad268` and has many more tracked docs/tools. | Label as snapshot or update: `Audited repository state (2026-12-21 snapshot): HEAD 4753a57; see CHANGELOG for changes since.` |
| `docs/LEGAL-AUDIT.md:22,40-41,48,61,307,363` | 42-file / 1,287-insertion delta and patched tree `dbe90d01…`; current patch is 48 files / 2,187 insertions(+)/140 deletions(-), patched tree `554b8f65…` per `source/README.md`. | Replace stats and hash with current values (`48 files, 2187 insertions(+), 140 deletions(-)`; `554b8f65b9933bcca1f1d95a8b4b54d54686e606`), or add a superseding note pointing at `source/README.md`/`git apply --stat`. |
| `docs/LEGAL-AUDIT.md:53-55` | Says `docs/RDNA1-ADAPTATION.diff` “retained in the repo”; file is absent and lines 339/366 say removed/resolved. | Replace with: `docs/RDNA1-ADAPTATION.diff was removed (see §8); only source/kytyps5-ufc6-rdna1.patch is shipped.` |
| `docs/LEGAL-AUDIT.md:32` | “4 UFC 6 gameplay screenshots under docs/media” and “disclaimers … not README.md”; current `docs/media/` has 14 `.webp` captures (+README.md), and README.md has non-affiliation/demo disclaimers at lines 14-16/118-122. | Update to `14 gameplay captures under docs/media/` and `disclaimers exist in README.md, README.txt, SECURITY.md and overlay notice`. |
| `docs/LEGAL-AUDIT.md:74,350` | Cites old payload `35,173,376` bytes/old build paths; current root payload is 35,219,968 B SHA-256 `488624ce…` (sanitized AMD-PR build). | Add current payload note: `Current release root kyty_emulator.exe: 35,219,968 B, SHA-256 488624ce87f542b0d1d01b5b060356885d38d36125252b46420d89ae7535be3b (sanitized; see UPSTREAM-AMD-INTEGRATION.md).` |
| `docs/LEGAL-AUDIT.md:172-173` | Says `README.md` says “AMD FidelityFX SDK 2.4.0…” and `README.txt` says “AMD FidelityFX (FSR SDK 2.4.0)”; current README.md/README.txt no longer contain those labels. | Replace with current wording references (`README.md` lines 65/129 and `README.txt` line 110 describe `fsr/` runtime + `LICENSE-AMD-FidelityFX.txt`). |
| `docs/LEGAL-AUDIT.md:212-215,241` | Quotes old upstream README.txt credits (“the PS5 Pro DLSS patches, two fight cheats…”, exact non-affiliation quote, “holds no game code”); current README.txt is the 117-line community build README with different credit text (lines 108-112) and disclaimer (lines 4-7). | Update to current README.txt wording or cite the overlay/notice files instead; remove quotes not present in current README.txt. |
| `docs/LEGAL-AUDIT.md:276-279` | Says `README.txt` is “upstream launcher help, 113 lines” describing 01.006/DLSS/PS5 Pro/Cheats; current `README.txt` is 117 lines, community-build overview, no such features. | Replace with: `README.txt is the current 117-line community-build overview (PPSA23566 01.004.000, AMD RDNA1) and matches the package scope; no stale upstream 01.006/DLSS/Trinity help text remains.` (also line 407-408). |
| `docs/LEGAL-AUDIT.md:498-500` | “Correction — disclaimers: README.md does not currently contain a non-affiliation statement”; README.md now has disclaimers (lines 14-16, 118-122). | Update: `README.md now contains non-affiliation/demo-media disclaimers (added after this audit); README.txt/SECURITY.md/overlay notice also do.` |
| `docs/LEGAL-AUDIT.md:493-496,529-535` | Says four `docs/media/*.webp` captures and “consider adding a non-affiliation statement to README.md”; now 14 captures and README.md has disclaimers. Line 533 says README.txt still describes upstream features (false now). | Update counts to 14 captures; mark non-affiliation done; remove “README.txt still describes upstream features”; keep the valid pending note that README.md still has the stale `docs/RDNA1-ADAPTATION.diff` reference (see README.md:127). |

### docs/PR-IMPORT-TEST.md (non-hash items)

- No stale fix claims otherwise; it records a 2026-12-21 cold-cache smoke and correctly notes the root
  hash at that time. Add the historical note above for lines 95-96/170; optionally update line 177
  repo label `UFC6-Kyty-v1.3.4-AMD` to `UFC6-Kyty-v1.3.5-AMD-RDNA1` if the directory name is no longer
  intended.

### docs/TEXTURE-READBACK-ANALYSIS.md

| Location | Problem | Suggested replacement / action |
|---|---|---|
| `docs/TEXTURE-READBACK-ANALYSIS.md:89-92` | References `docs/KNOWN_ISSUES.md:21` and `CHANGELOG.md:65-69` for the hair replacement and FSR mitigation; `KNOWN_ISSUES.md:21` is the stale “bit-exact” wording and neither mentions the 2026-12-23 glint/R attenuation or fixed skin shaders. | Update the sentence after fixing `KNOWN_ISSUES.md:21`: add `the 2026-12-23 glint/R attenuation and fixed skin shaders (2398a94b/72122c80, r20b-fixed) are documented in CHANGELOG.md:71-73 and docs/HAIR-FIDELITY-ANALYSIS.md`. |

### docs/OPTIMIZER.md, docs/BENCHMARK.md, docs/PERF-AB-RESULTS.md, docs/ci-disabled/README.md

- No stale claims found related to the recent fixes; `docs/ci-disabled/README.md` matches the actual
  `Validar-Repositorio.cmd`/`tools/validate_all.ps1` behavior and archived workflow files.
- `docs/PERF-AB-RESULTS.md:3` cites the historical measurement commit `85997d8`; it is clearly framed
  as measured results and does not claim current payload hash/state (optional historical note only).
- `docs/OPTIMIZER.md` and `docs/BENCHMARK.md` contain no sharpness/shadow/grain/hair/CI claims that
  conflict with current files.

---

## 3. Personal paths / privacy

- **Untracked docs (not in the requested list, but real local user paths):**
  - `docs/BC5-HDR-COLOR-FIX.md:7,9,413` contains `<source-clone>`
    and `<repo>`. Replace with `<source-clone>` and
    `<repo>` placeholders (and `<user>/...` in the cmake command at line 413).
  - `docs/READBACK-FIX.md:4` contains `<source-clone>`.
    Replace with `<source-clone>`.
  - `docs/HAIR-F3BBB-FIX.md:31,126` contains `<source-clone>/...`.
    Replace with `<source-clone>/...`.
  - These files (`BC5-HDR-COLOR-FIX.md`, `READBACK-FIX.md`, `HAIR-F3BBB-FIX.md`, plus
    `INTRO-GAP-ANALYSIS.md`, which has no real user path) show as untracked (`??`) in `git status`
    and are not in the requested doc list; do not commit them until paths are sanitized. They were
    created/changed during this audit by concurrent work; note that `shaders/…f3bbb…` also appeared
    during the audit and should be reflected in `HAIR-FIDELITY-ANALYSIS.md`/CHANGELOG before release.
- No real personal paths in the requested user-facing docs beyond public GitHub owner `fernando053`
  and deliberate placeholders (`C:\Users\<user>`, `C:\Users\...`). `docs/LEGAL-AUDIT.md` mentions old
  build paths only as audit evidence (`C:\Users\<local-user>...` placeholder form).

## 4. Broken links / missing new-doc links

- `README.md:127` — `docs/RDNA1-ADAPTATION.diff` does not exist (also flagged by LEGAL-AUDIT:534).
  Replace with `source/kytyps5-ufc6-rdna1.patch` / `rdna1/ufc6_barycentric_layer.cpp` (see table above).
- `docs/FIDELITY-MAX-PLAN.md:29` — `tools/PERF-AB-RESULTS.md` is a wrong path; use `docs/PERF-AB-RESULTS.md`.
- All Markdown relative links in the requested docs and all internal `docs/site/*.html` links resolve
  to existing local files (checked with a link script); all GitHub `blob/main/...` targets used by the
  site exist locally.
- Missing new-doc links:
  - `README.md:85` — missing 11 new docs (list in P0 table).
  - `README.txt:87-88` — only lists 7 older tool docs; missing FAQ/KNOWN_ISSUES/UX-GUIDE and the new
    docs (`FIDELITY-AB`, `HAIR-FIDELITY-ANALYSIS`, `LIVE-VALIDATION`, `RELEASE-CHECKLIST`,
    `ci-disabled/README.md` at minimum).
  - `docs/UX-GUIDE.md:10` — only FAQ/KNOWN_ISSUES; add HAIR/FIDELITY-AB/RELEASE-CHECKLIST/ci-disabled links.
  - `docs/site/index.html:215-218` — only PERF-AB/KNOWN/ROADMAP; consider adding FAQ/FIDELITY-AB/
    HAIR-FIDELITY-ANALYSIS/LIVE-VALIDATION/RELEASE-CHECKLIST/ci-disabled.
  - `docs/site/compat.html` / `docs/site/how-it-works.html` — no links to HAIR/FIDELITY/LIVE docs;
    optional addition in their docs/links sections.

## 5. Extra out-of-scope observations (context for parent)

- `source/README.md:7` itself still says “42 files” although `source/kytyps5-ufc6-rdna1.patch` is 48
  files (2,187 insertions, 140 deletions); `source/BUILD-VERIFICATION.md`, `source/REBUILD-REPORT.md`,
  and `docs/PERFORMANCE-NEXT.md:19` still reference the old `dbe90d0…` patched tree / old patch hash.
- `CHANGELOG.md:15` still records the older release payload hash `6c27a5a2…` (35,165,184 B); current
  root payload is `488624ce…` (35,219,968 B). Consider adding a new changelog entry for the adopted
  AMD-PR build so the changelog matches the Release ZIP.
- `profiles/default-07.ufcprofile.json:5` and `profiles/fast-05.ufcprofile.json:5` use author
  `UFC6-Kyty-v1.3.4-AMD contributors`; consider updating to v1.3.5-AMD-RDNA1 naming.
- `docs/SITE-INSTALLER.md` still mentions “CI” parser checks (lines 177/357); update to local
  `Validar-Repositorio.cmd` wording if desired.
