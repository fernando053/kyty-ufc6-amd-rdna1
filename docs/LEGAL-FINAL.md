# Final legal/notice status — UFC 6 KytyPS5 AMD RDNA1 package (2026-12-23)

Scope: local notice/legal pass over the repository and ignored payload folder at starting
commit `4fc3eb5` (clean working tree). No source, payload binary, config or `.crush` file was
edited; no commit/push, no game launch, no network verification. This is a factual inventory
and action list, not legal advice or legal clearance.

Consolidated evidence and detail: `docs/LEGAL-AUDIT.md` §10,
`THIRD_PARTY_NOTICES-Additional.md` (§1–§10), `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md`,
`docs/RELEASE-CHECKLIST.md` §7.

## 1. Facts re-verified locally

- Source patch: `source/kytyps5-ufc6-rdna1.patch`, 52 files changed, 2,718 insertions(+),
  209 deletions(-), SHA-256
  `f8ede35a57db893fa1a5fdc9292f73d2f32e71fe3f50b154e46d129e90af8c29`; `source/README.md`
  records patched tree `edfe931434ceec9b2757a61f0c69f0879d3beae2` / tree
  `afe6e52c989f2d54aff61f1e3c39eeca1d743d85`; the referenced source snapshot
  `kytyps5-ufc6-rdna1-source-edfe9314.tar.gz` is not tracked in the repo (release-asset only;
  availability not checked over network).
- Root payload: `kyty_emulator.exe` 35,234,816 B SHA-256
  `217e5461d00e7041244208fb040cc4e2581fbb0dfa868ea006761176f19b835c`;
  `UFC6-Launcher.exe` 516,608 B SHA-256
  `7a217b99f1dcb93e0ebb5872bf4651f65c9344841b5f9d4932407242191ad853`.
- Layer: `rdna1/ufc6_barycentric_layer.dll` SHA-256
  `8d9b50d06c0190e2d15a8de2f4eca63d705e152c719e9252edfeef0122cf1d9e`;
  source `rdna1/ufc6_barycentric_layer.cpp` SHA-256
  `64e5458e8afb12decf503afcde15fb173e5592ae7938bd05d57305e2a48fdd17`.
- `LICENSE.txt` and `LICENSE-Parsectagon-Overlay.txt` are identical GPL-2.0 texts (18,429 B,
  SHA-256 `11c4a8b414a534365f02da7dad9dc3e471d35b15ed31df9d4006fb2a144c4443`).
- `fsr/LICENSE-AMD-FidelityFX.txt` (2,397 B, SHA-256
  `a0532bf4b8fb9df3fee122dea822957e2d309414208bada8b6ce03542dfff05e`) remains ignored by
  `.gitignore` `/fsr/`; new tracked root mirror `LICENSE-AMD-FidelityFX.txt` is byte-identical.
- Payload path scan (ASCII + UTF-16LE): `E:\Games` = 0 hits in `UFC6-Launcher.exe`,
  `kyty_emulator.exe` and scanned helper/layer DLLs, and absent from the current source patch.
  Wide `C:\Users\` hits: `UFC6-Launcher.exe` 9 (8 `C:\Users\Demo\...` + 1 `C:\Users\Public...`
  test/demo literals); `ufc6_menu_config.exe` 2 wide `C:\Users\PrivateName\...` strings that
  are explicit test fixtures ("must never be included" / "Unrelated private-game-content");
  emulator 0; remaining scanned helpers/layer 0. No real personal path found.
- `shaders/`: 45 `.spv` + 45 `.meta`; `shader_map.json` 2,023,648 B SHA-256
  `222cd1e95534569cedcf7ac1d4627a8455ed5ede982b2be917e57bd1f8eee24e`.
- Helper hashes and provenance table are in `THIRD_PARTY_NOTICES-Additional.md` §4 (current
  hashes match `docs/PARSECTAGON-UPGRADE.md`; only `ufc6_menu_icons.exe` `522a3827...` is
  recorded there as matching upstream v0.9.97).
- `libwinpthread-1.dll` (236,544 B, SHA-256 `2e5a66b3...`) has 135 PE export forwarders, all
  to `ufc6_pthread_original.*`; it is a bridge, not a stock winpthreads DLL. The original
  `ufc6_pthread_original.dll` (90,084 B, local SHA-256 `78ebbc14...`) is not in PAYLOAD and
  is forbidden in the release ZIP.
- `ufc6_menu_icons.exe` is a PyInstaller bundle with strings/TOC entries for `python314.dll`,
  `python3.dll`, Pillow/`PIL`, Tcl/Tk, `VCRUNTIME140.dll`, `runtime-licenses\Pillow-LICENSE.txt`,
  `PyInstaller.txt`, `Python-Additional-Notices.txt`, `Python.txt`, `Tcl-Tk.txt` and
  `THIRD-PARTY-NOTICES.md`; those loose notice files are not present in the repo/ZIP.
- Validation after edits: `python tools/validate_repo.py` exit 0; `python tools/smoke_check.py`
  exit 0 (5/5 passed, 52 source-patch file diffs).

## 2. What was changed in this pass

- `THIRD_PARTY_NOTICES-Additional.md`: updated §1 winpthreads bridge/license facts and hashes;
  §2 MSVC hashes/status; §3 Khronos build/DLL hashes and pending legal decision; §4 Parsectagon
  upstream pin observation, helper hash/provenance table, PyInstaller notice gap and
  withhold/replace recommendation; §5 AMD root mirror, framegeneration withholding
  recommendation and wording caveat; §6 PORTHEON/Danteh3-lab attribution and pending status;
  §7 shader lab-notes provenance detail and pending status; §8 14-image list, updated
  disclaimer locations and artwork pending status; §10 consolidated status.
- `THIRD_PARTY_NOTICES-Parsectagon-Overlay.md`: added local scope note marking upstream-only
  paths, clarified upstream source/pin observation, bridge/forwarder and artwork status.
- `LICENSE-AMD-FidelityFX.txt`: new tracked root mirror (same bytes as
  `fsr/LICENSE-AMD-FidelityFX.txt`; AMD text unchanged, package inventory note included).
- `docs/LEGAL-AUDIT.md`: top update pointer, 14-image correction, new §10 final status table.
- `docs/RELEASE-CHECKLIST.md`: §4 notice references, §6 source-snapshot asset wording, §7
  status split into completed notice/link items and open external-permission items.
- `docs/LEGAL-FINAL.md`: this file.

## 3. Notice/link status vs open pending items

Notice/link text is now present in the repository for: winpthreads COPYING (MIT +
Lockless BSD-3-Clause); MSVC runtime rules summary/EULA link/file hashes; Khronos
Apache-2.0 + MIT reference texts; AMD MIT text + all-three-DLL inventory + root tracked
mirror; Parsectagon GPL-2.0 text/notice scope; updated non-affiliation disclaimers already
present in `README.md`, `README.txt`, `SECURITY.md` and the overlay notice.

Still **PENDING — external permission, source/notice verification or legal decision** (do
not represent as cleared; recommendations are to restrict/withhold where permission/source is
missing):
1. **AMD FidelityFX:** confirm which AMD terms govern the signed DLLs (upstream MIT list vs
   default binary-only redistribution section) and whether upstream `docs/license.md`
   binary-redistribution terms and/or `3rdpartynotice.md` must accompany them.
   **Recommendation:** withhold/remove `fsr/amd_fidelityfx_framegeneration_vk.dll` from PAYLOAD
   while frame generation is disabled, unless/until AMD terms are confirmed and a runtime need
   is demonstrated; if kept include the full upstream terms. Clarify `README.txt` "FSR frame
   generation" under "Not included" vs the shipped DLL.
2. **Parsectagon overlay/helpers/artwork:** pin a verified upstream revision and mirror/attach
   matching source and required third-party notices (`ufc6_menu_icons.exe` bundled
   PyInstaller/CPython/Pillow/Tcl-Tk notices; `version.dll`, `winmm.dll`,
   `ufc6_menu_layer.dll`, `ufc6_menu_config.exe`, `ufc6_menu_restart.exe` local rebuild
   source); **recommend withholding/removing unverified helper binaries** until resolved.
   `parsectagon.png` artwork permission is unverified (hash matches upstream artwork);
   **withhold/replace unless documented permission is obtained**.
3. **PORTHEON/community JSONs:** obtain permission/license or remove/withhold
   `portheon-patch.json`, `ufc6-visual-01.004*.json`, `ufc6-cheats-01.004.json`,
   `ufc6-perf-01.004.json`; confirm GPL-2.0 attribution/notice/source obligation for
   `Danteh3-lab/kytyps5-2player-patch`-derived cheats/pace data.
4. **Shaders / `shader_map.json`:** obtain/document rights and corresponding source/rebuild
   path or withhold/remove; lab notes reference external `ufc6/lab` sources/glslang 16.7.0
   but no source/scripts/license are tracked here.
5. **Screenshots/names:** obtain permission or replace/withhold the 14 tracked
   `docs/media/*.webp` captures; complete trademark/naming review (disclaimers are not
   permissions).
6. **Runtime/legal confirmations:** confirm maintainer's licensed Visual Studio basis and
   unmodified status for the five MSVC DLLs; confirm/record the bridge source/terms and
   original winpthreads revision; record the Vulkan header revision used to build the layer
   DLL and obtain the legal decision on compiled-DLL notice obligation / license election.
7. **Qt launcher target:** optional `src/launcher` target (Qt 6.8.3 `msvc2022_64`) remains
   unbuilt/unverified; built/verify it or mark it unverified/not shipped.
8. **Final maintainer/legal review** of the open items and final wording.

## 4. Deliberately left untouched / release mechanics

- Not edited (outside this pass's allowed paths): `README.md`, `README.txt`,
  `source/README.md` (stale `E:\Games` wording at line 45; note its source snapshot asset
  reference), `CHANGELOG.md`, `.gitignore` (`/fsr/` still ignores the fsr license; root mirror
  added instead), `tools/build-release.py`/`tools/release.py`, payload binaries/DLLs/JSONs/
  shaders/media, and `fsr/LICENSE-AMD-FidelityFX.txt` itself.
- The new root `LICENSE-AMD-FidelityFX.txt`, `docs/LEGAL-FINAL.md` and the notice/audit edits
  are working-tree changes; `tools/build-release.py` uses `git ls-files`, so commit them before
  rebuilding the Release ZIP. Rebuild the ZIP, refresh `SHA256SUMS.txt`, verify the published
  asset includes the updated notices and no unintended payload, and re-check upstream links/
  terms before publication.
- Nothing here is a license grant, legal opinion or legal clearance; all external permissions
  above remain unresolved unless separately documented.
