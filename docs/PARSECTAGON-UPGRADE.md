# Parsectagon overlay upgrade evaluation: 0.9.97 → 0.9.100

Evaluation date: 2026-12-21. Read-only review of upstream `thyaguster/ufc6-parsectagon-overlay`
and the local bundled overlay. No payload was changed, no binary was executed, and no game was
launched.

## Recommendation

**Upgrade the bundled overlay to upstream v0.9.100** (tag commit
`6eac7923ed47579f0f52c51f9ee03babb4d46a49`), replacing the local 0.9.97 overlay helper binaries
as a set from the upstream `UFC6-Parsectagon-Overlay-0.9.100.zip` release, and **drop the obsolete
7-file Kyty patch** (`parsectagon-overlay-kyty-changes.patch`). Upstream v0.9.98+ now contains the
KytyPS5-UFC6 support that the local patch was written for, plus significant fixes (menu thread,
rebindable keys, reliability/security fixes, debug log).

One caveat was verified statically: our bundled emulator is based on Womack's
`v1.3.5-testing3` (per `source/README.md`), newer than v1.3.4-AMD that upstream's Kyty support
was checked against. Upstream 0.9.100 finds our controller hooks, but its player-slot routing
detector does not match this build's changed compare operand. The overlay still navigates by
controller with the default `ControllerAccess=Either` setting; only the optional
"Player 1 Only" restriction and native player-slot/startup-probe identity are affected. An
optional follow-up local diff can add the `39 D0` routing variant if that matters.

**Status (2026-12-23):** this is still a recommendation — the 0.9.100 upgrade has not been applied;
the bundled overlay remains v0.9.97 (`version.dll` = 1,705,984 B, SHA-256 `4bc76746…`), and
`README.md`/`version.txt` still describe the v0.9.97 bundle.

## Exact upstream references

- Repository: https://github.com/thyaguster/ufc6-parsectagon-overlay (GPL-2.0-only, default `main`)
- Latest inspected release: https://github.com/thyaguster/ufc6-parsectagon-overlay/releases/tag/v0.9.100
- v0.9.100 commit: https://github.com/thyaguster/ufc6-parsectagon-overlay/commit/6eac7923ed47579f0f52c51f9ee03babb4d46a49
  (published 2026-12-17T23:47:55Z; annotated tag object `ec2b788355603de05375a988bfc9585f1ed9667f`;
  commit/tag are **unsigned**, GitHub verification `unsigned`/`false`)
- v0.9.100 release assets:
  - `UFC6-Parsectagon-Overlay-0.9.100.zip` — 75,311,114 bytes,
    SHA-256 `d83b5f4a74787ab04f2c8cfca71c076bb37083d61d7835944ca9904ac8ca141a`
    (matches GitHub asset digest and release `SHA256SUMS.txt`)
  - `UFC6-Parsectagon-Overlay-Setup-0.9.100.exe` — 31,659,008 bytes,
    SHA-256 `48f78751b6d786ba3c2d0d3295a215b1bb10b2a15086cabc46b207c6bd3df656`
- Prior release: https://github.com/thyaguster/ufc6-parsectagon-overlay/releases/tag/v0.9.97
  — commit `6a63c4b12afcecded3fbce03427c117afcd7847f`, 2026-12-07
- Intermediate releases:
  - v0.9.98: https://github.com/thyaguster/ufc6-parsectagon-overlay/releases/tag/v0.9.98
    — commit `4193a296e60dcee5b3ac6a05e15a85c944a545da`
  - v0.9.99: https://github.com/thyaguster/ufc6-parsectagon-overlay/releases/tag/v0.9.99
    — commit `6aa1bb53b3bd8235beb7896933d834dba2b435f7`
- Diff range 0.9.97 → 0.9.100: https://github.com/thyaguster/ufc6-parsectagon-overlay/compare/v0.9.97...v0.9.100
  (75 commits ahead, 100+ files changed)
- Key Kyty support commit:
  https://github.com/thyaguster/ufc6-parsectagon-overlay/commit/771f2e0d664525311c942145124182e2fd2681e7
  (“Support KytyPS5-UFC6 and update the overlay it bundles”, 2026-12-15)
- Debug log release commit message / CHANGELOG v0.9.100; GitHub CI workflow
  `.github/workflows/build.yml` (builds/tests UFC 6, UFC 4, UFC 3 on `windows-2025`).

## What changed 0.9.97 → 0.9.100 relevant to KytyPS5-UFC6 / UFC 6 / AMD

### v0.9.98 (2026-12-17) — KytyPS5-UFC6 support and broad fixes

- **KytyPS5-UFC6 support built in** (commit `771f2e0d`):
  - Installer recognizes a KytyPS5-UFC6 folder by `kyty_emulator.exe` + `UFC6-Launcher.exe`,
    replaces the fork's older bundled overlay, keeps backups, never downgrades a newer copy,
    never replaces unrelated mods' files.
  - `src/kyty_fork.h`: host detected as `kyty_emulator*` plus `UFC6-Launcher.exe` beside it or
    `KYTY_PARSECTAGON` in the environment. Overlay stays **off** (no Vulkan layer, hotkeys,
    controller hooks) unless `KYTY_PARSECTAGON=1`. This matches the local launcher's
    “Online mode (Parsectagon)” switch.
  - No Vulkan implicit-layer registry entry is written when the host is KytyPS5-UFC6; the
    in-process bootstrap uses `VK_ADD_LAYER_PATH` / `VK_INSTANCE_LAYERS` instead.
  - `src/engine_compat.h` + `src/kyty_fork.h`: profile 4, controller functions located by
    scanning executable sections (button/axis/disconnect prologues), plus a player-routing scan
    to identify player 1 and player 2. Commit message says verified against KytyPS5-UFC6 v1.3,
    v1.3.2, v1.3.3, v1.3.4 and v1.3.4-AMD.
  - Fight speed default in KytyPS5-UFC6 is **F12** (F2 is the launcher/engine performance
    overlay), implemented as the default for the rebindable Fight speed binding in
    `src/overlay_preferences.c` and `installer/Configurator.cs`.
  - All 7 local patch areas are now covered upstream: `engine_compat.h`/`kyty_fork.h`,
  `overlay_bootstrap.h`, `quit_menu.c` (profile 4 hooks, audio-session mute, F12 default,
    Kyty no-registry rule, early overlay-off in `DllMain`), `photo_cage.h`, `photo_mode.c`,
  `progression_notice.c`, `replay_controls.c` all include profile 4 checks.
- **Menu drawn on its own thread**; navigating the menu no longer blocks game frames.
- **Rebindable quick keys** (including controller combos) and key migration; Settings > Keybinds
  and Configurator expose Fight speed, live camera, HUD toggle, FPV keys, etc.
- **16-color keyboard/mouse icon packs** (mostly cosmetic).
- **Reliability/security fixes**: atomic settings save; overlay log rotation (2 MB + `.old`);
  bounded live-tuning rescans and memory-safe scanner; fight-report upload retry/backoff with
  HTTPS-only key handling; “Reset settings” resets live tuning; Photo Mode key conflicts fixed
  (F9 leave, F4 glass, Shift+F4 panel style); “Open Favorites first” fix; fight reports now list
  active overlay options and uploaded modified fights are marked.
- Build/packaging: release ZIP drops screenshots, smaller icon helper, `package.ps1` writes
  `release/SHA256SUMS.txt`, `build.ps1 -Test` covers all games, GitHub CI added.

### v0.9.99 (2026-12-17)

- Fixes controller input reaching the game's menus while the overlay is open on Southpaw 0.4.12.
- Parsectagon account page returns to its origin (lobby or Settings).
- CI builds/tests with the online lobby; version comes only from `src/overlay_version.h`.

### v0.9.100 (2026-12-17)

- **Optional debug log, off by default**: enable via `DebugLog=1` under `[Menu]` in
  `ufc6-quit-menu.ini` or Configurator > **Support report...**; writes
  `ufc6-overlay-debug.log` beside the game (bounded ~4 MB; program names, windows, loaded
  modules, graphics/controller state; no keys/launch args/folder paths per release notes).
- Unrecognized emulator logs name, version, file hash and controller functions found.
- Support reports work for KytyPS5-UFC6, Southpaw and other emulator folders containing the
  overlay and include the debug log.
- Confirmed in the official `dist/version.dll` binary: strings `Overlay build 0.9.100.`,
  `KytyPS5-UFC6`, `KytyPS5-UFC6; player slots unknown.`.

## Local vs upstream file comparison (SHA-256)

Local bundled files inspected without modification:

| File | Local size / SHA-256 | Upstream 0.9.100 ZIP file / SHA-256 | Notes |
| :--- | :--- | :--- | :--- |
| `version.dll` | 1,705,984 / `4bc7674690eb937899043a419a921c25051108fb10c5df6551952aa49d4224ac` | `dist/version.dll` 1,747,968 / `cbc03c5749a1cff017c5f993ae34f82310defb31ea08462f23f0fe52b4ddafe5` | Local strings: `Overlay build 0.9.97.`, `KytyPS5-UFC6.`; upstream: `Overlay build 0.9.100.` |
| `ufc6_menu_layer.dll` | 299,520 / `37ed52dd9dda90d8860f43f2a1672cd3af530880b0d42b703157c35125328fdc` | `dist/ufc6_menu_layer.dll` 304,640 / `c3ed25a30acb9e7afde04a2d5586b1de80f3e750ce4dfa29a29214c83cacc54e` | Replace as a set with JSON |
| `ufc6_menu_layer.json` | 377 / `f6ecd912285675f8e6c96fc65688dea8a6f50e307d33c3450e91367efdb1385f` | `dist/ufc6_menu_layer.json` 377 / `f6ecd912285675f8e6c96fc65688dea8a6f50e307d33c3450e91367efdb1385f` | **Identical**; layer name `VK_LAYER_UFC6_quit_menu` unchanged |
| `ufc6_menu_config.exe` | 144,896 / `c4bf17b28cc7170bdf4200c240f8251b266f248c9f062b693b4e8b6e67a9cf66` | `dist/ufc6_menu_config.exe` 152,064 / `0b67753a927a23ba4cae4133a8d60f8a3d1aed254d360579035282b0f7480b26` | Local is custom Kyty-patched rebuild |
| `ufc6_menu_icons.exe` | 32,892,079 / `522a38274488e045bf793a1e0e5e6a93e1ef8bf756db4bc948d07d035af6db5c` | `dist/ufc6_menu_icons.exe` 16,607,120 / `9e15ce353d0b4366cb8d0f87c940b53316f8c29ad98d3abebc442362ecb4ad66` | Local hash equals upstream v0.9.97 icons helper; upstream 0.9.100 is smaller |
| `ufc6_menu_restart.exe` | 269,824 / `47f0b0f4c62ef6f522958f0ef4a34e518403c2c3803a7087d8d87a5e914b7acd` | `dist/ufc6_menu_restart.exe` 270,848 / `5be190591d1776dd130468c348223be6ae4d2520bd7c54e69e9229d4cb03757a` | Rebuild differs from upstream manifest |
| `winmm.dll` | 227,840 / `9c9c83630e1976463f413ca7843c53757927dc411a85e2259be66c66c53a99ec` | `dist/winmm.dll` 227,840 / `6155516a20389b01e689e5b7f8732cc541b493af5753ca3bc864225dfb71c9d9` | Startup bridge/proxy; replace as a set |
| `libwinpthread-1.dll` | 236,544 / `2e5a66b30d73b968c5066c1d7123eb713d29ae28ffb9a9905521a6241f4dcdb3` | `dist/libwinpthread-1.dll` 236,544 / `baaa0e48fb6f8ded2201c5b26363d56971e5b4292450aacc4dfb80f3031c01f6` | Forwarder bridge to `ufc6_pthread_original.dll`; local original hash `78ebbc1480d62098aa66307db2ff139abc07c137bc188f5b73bf7b131492932c` matches upstream expected original |
| `parsectagon.png` | 6,574 / `9d2e1e294c3cc345bd20e72380f9c8cd64ed772a6938c67a59d7cbe51294f0cb` | Not in release ZIP root; `installer/assets/overlay.png` is 6,574 / `9d2e1e294c3cc345bd20e72380f9c8cd64ed772a6938c67a59d7cbe51294f0cb` | **Identical artwork**; keep `parsectagon.png` because our launcher references that filename |
| `LICENSE-Parsectagon-Overlay.txt` | 18,429 / `11c4a8b414a534365f02da7dad9dc3e471d35b15ed31df9d4006fb2a144c4443` | Release ZIP `LICENSE` 18,429 / `11c4a8b414a534365f02da7dad9dc3e471d35b15ed31df9d4006fb2a144c4443` | GPL-2.0; local file is byte-identical to upstream release ZIP LICENSE (CRLF form) |
| `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` | 3,438 / `70f3acd7ee8e1df6d587a946cff3549e1d6993fe1f6b021d1acf42921b024474` | Release ZIP `THIRD_PARTY_NOTICES.md` 3,438 / `70f3acd7ee8e1df6d587a946cff3549e1d6993fe1f6b021d1acf42921b024474` | **Byte-identical** to upstream release ZIP notice |

Upstream release ZIP contents verified: 473 file entries; single root
`UFC6-Parsectagon-Overlay-0.9.100/`; `dist/` contains the 8 runtime helper binaries above,
`src/` tree contains 134 `.c`/`.h` source files plus `build.ps1`, `package.ps1`, `LICENSE`,
`THIRD_PARTY_NOTICES.md`, `installer/`, `ufc4/`, `ufc3/`. Upstream repo `LICENSE` is GPL-2.0-only;
SPDX headers in source (`kyty_fork.h`, etc.) are `GPL-2.0-only`.

## Kyty / emulator compatibility findings (static)

Bundled emulator facts:

- `version.txt`: `v1.3.5-AMD-RDNA1 (Womack v1.3.5-testing3 base)`.
- `source/README.md`: base `Womack1127/KytyPS5-UFC6` commit
  `5a09ff29d6ecac072c028e9270c2e247c8cf3e7e` (v1.3.5-testing3 snapshot); current patched tree
  commit in `source/README.md` is `afe6e52` (`e6f7b413…` was an intermediate 50-file state and
  `b5a48ca…` the evaluation-time commit; the patch now has 52 files / 2,718 insertions(+),
  209 deletions(-)).
- Emulator imports `WINMM.dll`, `VERSION.dll`, `libwinpthread-1.dll`; all overlay bridge files
  are present with the expected names.

Static byte-pattern checks on bundled `kyty_emulator.exe` (PE `.text`, 0x6c9... range):

1. **Local 0.9.97 Kyty patch** was written for the older local profiles and searches for the
   `... ECB D0 00 00 00`-style button/axis prologues from `UFC 6.exe` (same as profile 1).
   Simulating that scan over `.text` yields **0** valid button/axis/disconnect groups. The local
   `version.dll` contains those `D0` patterns and the string `Controller hooks installed for
   KytyPS5-UFC6.`, but the current emulator does not contain a matching triple. This means the
   local 0.9.97-patched overlay likely cannot install controller hooks on the currently bundled
   v1.3.5-AMD emulator. (Static analysis only; no runtime launch performed.)
2. **Upstream 0.9.100** searches for Kyty profile-4 prologues ending `... ECB D8 00 00 00 ...`.
   Simulating `src/engine_compat.h` at tag v0.9.100 finds exactly **1** unique
   button/axis/disconnect group in `.text` (RVAs `0x6c5a00` button, `0x6c5cb0` axis,
   `0x6c5720` disconnect). Therefore upstream should install the controller hooks.
3. **Player-slot routing mismatch**: upstream `engine_kyty_players()` expects the routing
   function bytes `... 39 C2 0F 84 ...` (compare edx,eax). The bundled emulator has three
   routing-like functions in `.text` (RVAs `0x6c9300`, `0x6c9340`, `0x6c9380`) using
   `... 39 D0 0F 84 ...` (compare eax,edx; semantically the same compare with reversed
   operands, from the newer v1.3.5 base). The upstream scan finds no routing match, so the
   official binary should log `Controller hooks installed for KytyPS5-UFC6; player slots unknown.`
   and `engine_kyty_layout().first == 0`, making `refresh_native_players()` return early.
   - Default `ControllerAccess=Either` (`first_player_only=0`) means
     `menu_controller_allowed()` returns true for any player, so normal controller navigation
     through the installed native hooks should still work.
   - If the user selects **Player 1 Only** (`ControllerAccess=Player1`), native-hook input is
     filtered out when player identity is unknown (raw XInput slot 1 still maps to player 1).
   - Startup-probe/native player-1 identity and two-player slot attribution are also degraded.
   - Optional follow-up: add the `39 D0` compare variant to `engine_kyty_players()` in a local
     patch and publish that diff under GPL-2.0; otherwise document the limitation.

Kyty launcher switch compatibility:

- Upstream `kyty_fork_host()` returns true when the executable leaf starts with
  `kyty_emulator` and either `KYTY_PARSECTAGON` exists in the environment or
  `UFC6-Launcher.exe` exists beside it. Our repo has `UFC6-Launcher.exe`; its strings include
  `Online mode (Parsectagon)`, `KYTY_PARSECTAGON`, `launcher-env.txt`, and the layers JSON path.
- Therefore upstream `kyty_fork_overlay_off()` follows our launcher's Online mode:
  `KYTY_PARSECTAGON=1` enables the overlay; unset/other disables layer, hotkeys and controller
  hooks for `kyty_emulator*.exe`.
- Upstream skips implicit Vulkan layer registry registration for any Kyty fork host; this
  preserves the local “do not register layer globally” intent.
- F12 fight-speed default is selected by `kyty_fork_host()` in `overlay_preferences.c` and by
  `UFC6-Launcher.exe` detection in `Configurator.cs`.

## Local 7-file Kyty patch disposition

`parsectagon-overlay-kyty-changes.patch` (+75/-12 across 7 files) is **superseded** by upstream
0.9.98+:

| Local patch file | Upstream 0.9.100 equivalent |
| :--- | :--- |
| `src/engine_compat.h` | Profile 4 Kyty host detection, D8 signature scan, controller hook RVAs, player-routing scan (`src/engine_compat.h`, `src/kyty_fork.h`) |
| `src/overlay_bootstrap.h` | `kyty_fork_overlay_off()` early return; same env var and layer loading |
| `src/quit_menu.c` | Profile 4 hooks/audio-mute/F12 default, no Kyty registry entry, `DllMain` early return when overlay off |
| `src/photo_cage.h` | `profile!=4` allowance present |
| `src/photo_mode.c` | `profile!=4` allowances present (3 hook sites) |
| `src/progression_notice.c` | `profile==4` / `profile!=4` checks present |
| `src/replay_controls.c` | `profile!=4` allowance present |

Do not apply the old patch to 0.9.100: `quit_menu.c` was refactored/split (`menu_shortcuts.h`,
`menu_layouts_draw.h`, etc.) and the patch targets old lines/structures. If any local behavior
is still needed (e.g., the `39 D0` routing fix above), create a new minimal diff against the
pinned v0.9.100 tag and publish it with corresponding source.

## Build / source / license feasibility

- **License**: overlay is **GPL-2.0-only**. Local `LICENSE.txt` and
  `LICENSE-Parsectagon-Overlay.txt` are already the GPL-2.0 text and match upstream release ZIP
  LICENSE hash `11c4a8...`; local `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md` is byte-identical
  to upstream 0.9.100 notice. No license conflict with this repo's GPL-2.0 project license.
- **Source availability**: upstream `v0.9.100` public repo and release ZIP include full
  corresponding source (134 `.c`/`.h` files under `src/`, plus build scripts and third-party
  notices). That resolves the current GPL gap for the overlay binaries **only if** we make the
  corresponding source available from our release too (or include it in our source/release
  payload). Our current notice says source is supplied in our repo/ZIP, which is still false
  until we mirror or attach the upstream source archive (and any local patch). Recommended:
  include a source archive or `source/parsectagon-overlay/` tree pinned to tag v0.9.100 commit
  `6eac7923...` (or attach the official source ZIP/tarball as a release asset) and record the
  exact commit/tag in `THIRD_PARTY_NOTICES-Additional.md` and `docs/LEGAL-AUDIT.md`.
- **Third-party components**: upstream notice requires retaining notices for Vulkan-Headers
  (revision 368, Apache-2.0/MIT), `vendor/xbox-icons` (MIT v1.0.1, CPython/PyInstaller runtime
  licenses), Kenney Input Prompts 1.5A (CC0), and lobby artwork (`src/assets` from companion
  Parsectagon project). Upstream source tree contains those license files; if we redistribute
  upstream binaries/helpers, we should ensure the corresponding notice files accompany the
  release package (our repo currently references paths not present locally; clarify or ship
  the required `LICENSE`s/notices). `parsectagon.png` remains lobby artwork with the same
  pending explicit license/permission question; upgrade does not solve that item.
- **Build feasibility**: upstream `build.ps1` uses PowerShell 7 + `python` +
  `pip install --target .tools ziglang==0.17.1` (Zig 0.17.1, target `x86_64-windows-gnu`) and
  `requirements-build.txt` (Python 3.14 in CI), plus `package.ps1` for the installer/ZIP.
  GitHub Actions `.github/workflows/build.yml` builds/tests all three games on
  `windows-2025`. Our environment can reproduce by installing those pinned tools in a temp
  checkout; the workflow itself notes rebuilt EXEs are not bit-for-bit deterministic, so
  either ship the official release ZIP (verifiable by SHA-256/source) or build our own from
  the pinned tag and publish our hashes/source. No MSVC/Qt build is needed for the overlay
  (that requirement belongs to the separate `source/kytyps5-ufc6-rdna1.patch` emulator build).

## Risks and open items

1. **Static-only verification / newer emulator base**: upstream tested Kyty v1.3..v1.3.4-AMD;
   our emulator is v1.3.5-testing3-based. Hooks signature matched, player routing did not.
   Must runtime-test after upgrade (controller menu navigation, Player 1 Only, 2P prompts,
   F10/F12, Photo/Replay/FPV features) before shipping.
2. **Binary trust**: upstream tag/commit and binaries are **not Authenticode-signed**
   (PE certificate table empty in local and official `version.dll`); tag commit is unsigned.
   Local 0.9.97 rebuilt binaries also have no upstream provenance (only `ufc6_menu_icons.exe`
   matches upstream v0.9.97 manifest hash; config/layer/version/restart/bridges differ).
   Mitigate by verifying release SHA-256 against `SHA256SUMS.txt`/GitHub digest, comparing
   hashes to `dist/release.json`, optionally building from pinned source.
3. **Runtime bridge packaging**: upstream `libwinpthread-1.dll` forwards to
   `ufc6_pthread_original.dll`; our release tooling currently forbids shipping
   `ufc6_pthread_original.dll` (`tools/release.py`) and `tools/build-release.py` does not
   include it. The local repo has `ufc6_pthread_original.dll` (hash matches upstream expected
   original) and local `libwinpthread-1.dll` is already a forwarder. Verify deployment on a
   clean extracted package: the original must be preserved/created before replacing
   `libwinpthread-1.dll`; update installer/docs if not already handled. Also replace
   `winmm.dll`, `version.dll`, `ufc6_menu_layer.dll`, JSON, config, icons, restart as one
   consistent 0.9.100 set rather than mixing local 0.9.97 binaries with new files.
4. **Launcher env coupling**: upstream Kyty behavior depends on our launcher continuing to set
   `KYTY_PARSECTAGON=1` only when Online mode is enabled. Any future launcher rebuild must keep
   `UFC6-Launcher.exe` beside `kyty_emulator.exe` or set the env variable; otherwise upstream
   `kyty_fork_host()` returns false and the overlay may load in offline mode or not skip the
   registry entry. Verify local launcher behavior after upgrade (no game launch was done here).
5. **Behavior changes for users**: new quick-key system (defaults F12 for Fight speed in Kyty,
   F2 only for other Kyty builds; existing user `ufc6-quit-menu.ini` key values may be
   migrated/kept), menu thread, modified-fight report tagging, and debug log opt-in. Check
   existing INI compatibility.
6. **Legal/packaging follow-up**: update notice/audit/tooling; keep exact upstream tag/commit
   pinned; source archive must be attached/mirrored for GPL-2.0 compliance; artwork permission
   for `parsectagon.png` remains open.

## Verification steps (already performed / to repeat)

Performed read-only in this evaluation:

- Upstream API/release/tag/commit/compare, license, CHANGELOG, README, notice, build scripts,
  `src/` selected files (`kyty_fork.h`, `engine_compat.h`, `overlay_bootstrap.h`,
  `quit_menu.c`, `photo_cage.h`, `photo_mode.c`, `progression_notice.c`,
  `replay_controls.c`, `overlay_preferences.c`, `menu_state.h`).
- Downloaded official `UFC6-Parsectagon-Overlay-0.9.100.zip` to a temporary location outside
  the repo, verified size and SHA-256 `d83b5f4a...` against GitHub digest and
  `SHA256SUMS.txt`, listed 473 entries, confirmed embedded `src/version/overlay_version.h`
  says `0.9.100`, checked key binary hashes and strings (`Overlay build 0.9.100.`,
  `KytyPS5-UFC6; player slots unknown.`), then deleted the temporary archive.
- Computed local SHA-256/strings/PE import checks and simulated local/upstream Kyty byte scans
  on `kyty_emulator.exe`; no binaries were executed or modified.

Recommended check before release after upgrade:

1. `Get-FileHash` on downloaded ZIP equals
   `d83b5f4a74787ab04f2c8cfca71c076bb37083d61d7835944ca9904ac8ca141a`; optionally verify
   `SHA256SUMS.txt` signature/hash.
2. Compare copied files to 0.9.100 hashes in the table above; verify no old local 0.9.97
   `version.dll` remains (`Overlay build 0.9.100.` string present).
3. Check root `ufc6_menu_layer.json` equals upstream `dist/ufc6_menu_layer.json` and
   `parsectagon.png` remains present (hash matches upstream `installer/assets/overlay.png`).
4. Confirm `UFC6-Launcher.exe` + `kyty_emulator.exe` detection in upstream Installer/Configurator
   (`IsKytyFork`) and Online mode env behavior on a copied test folder.
5. Runtime smoke test in an approved launch session: backup INI/overlay files; launch from
   `Iniciar-UFC6-AMD.cmd` or launcher; with Online mode Off verify overlay does not appear;
   with Online mode On press F10, navigate with controller, check F12 fight speed, test
   Photo/Replay/FPV options; enable `DebugLog=1`, inspect `ufc6-overlay-debug.log`, check
   logs for `Controller hooks installed for KytyPS5-UFC6` and whether `player slots unknown`
   occurs; verify no `VK_LAYER_UFC6_quit_menu` entry under HKCU/HKLM
   `SOFTWARE\Khronos\Vulkan\ImplicitLayers`; run `Support report...` and verify support report
   includes Kyty folder and debug log.
6. If Player 1 Only / 2P behavior is required, implement and separately verify a minimal
   routing-pattern update (`39 D0` variant) against the pinned v0.9.100 source and publish the
   diff.

## Step-by-step if upgrading later

1. Pin upstream release in docs: tag `v0.9.100`, commit
   `6eac7923ed47579f0f52c51f9ee03babb4d46a49`, ZIP SHA-256 `d83b5f4a...`; download
   `UFC6-Parsectagon-Overlay-0.9.100.zip` and `SHA256SUMS.txt` and verify hashes.
2. Back up local overlay files and user config (`ufc6-quit-menu.ini`), and confirm
   `ufc6_pthread_original.dll` exists beside the game/emulator before replacing
   `libwinpthread-1.dll`.
3. Copy from `UFC6-Parsectagon-Overlay-0.9.100/dist/`: `version.dll`, `winmm.dll`,
   `ufc6_menu_layer.dll`, `ufc6_menu_layer.json`, `ufc6_menu_config.exe`,
   `ufc6_menu_icons.exe`, `ufc6_menu_restart.exe`, `libwinpthread-1.dll` over the repo payload.
   Keep `parsectagon.png` (identical to upstream artwork). Do not copy `ufc4/`/`ufc3/` helper
   trees unless intentionally adding UFC 4/3 support.
4. Remove/mark obsolete `parsectagon-overlay-kyty-changes.patch` and update
   `CHANGES-Parsectagon-Overlay.txt` to describe upstream v0.9.100 + any new local diff. If
   keeping a local diff, generate it cleanly against tag v0.9.100 and include its source in the
   downloadable corresponding source.
5. Update docs/tooling references: `README.md` (v0.9.97 line), `THIRD_PARTY_NOTICES-Additional.md`
   §4 and artwork §8, `docs/LEGAL-AUDIT.md`, `docs/UPSTREAM-RADAR.md`, `CHANGELOG.md`;
   update `tools/release.py`, `tools/build-release.py`, `tools/smoke_check.py` for changed
   files/patch presence; add upstream corresponding source archive or mirror path and record
   exact pinned tag/commit; retain GPL-2.0/third-party license files.
6. Run repo validation (`python tools/validate_repo.py`, `python tools/smoke_check.py`,
   `python tools/test_launchers.py`, release build helper) and regenerate release ZIP/SHA-256.
7. Perform the runtime verification checklist above in an approved launch session; only then
   publish. Rollback is restoring saved 0.9.97 payload files and INI.
