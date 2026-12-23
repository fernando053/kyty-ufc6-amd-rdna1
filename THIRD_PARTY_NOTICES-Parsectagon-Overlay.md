# Credits and third-party notices

> **Scope of this file in this package (2026-12-23):** This notice is adapted from the upstream Parsectagon overlay project (`thyaguster/ufc6-parsectagon-overlay`, GPL-2.0-only). Paths such as `src/assets`, `vendor/vulkan-headers`, `vendor/xbox-icons`, `runtime-licenses/` and `patcher_core.py` describe the upstream overlay source/package layout and are **not present in this repository or in the release ZIP**. This package ships the overlay diff (`parsectagon-overlay-kyty-changes.patch`), `CHANGES-Parsectagon-Overlay.txt`, `LICENSE-Parsectagon-Overlay.txt`, `parsectagon.png` and compiled helper binaries; current hashes, provenance status and pending items are in `THIRD_PARTY_NOTICES-Additional.md` §4/§8 and `docs/LEGAL-AUDIT.md` §10.

UFC 6 Actions Overlay is released under **GPL-2.0-only**; see [LICENSE](LICENSE.txt) (`LICENSE-Parsectagon-Overlay.txt` is the same GPL-2.0 text). Upstream corresponding source: https://github.com/thyaguster/ufc6-parsectagon-overlay (GPL-2.0-only). The upstream tag `v0.9.97` was observed on 2026-12-21 at commit `6a63c4b12afcecded3fbce03427c117afcd7847f`; that tag/commit is recorded here as an observed upstream reference only and is **not verified** as the exact source of the local rebuild. The full upstream overlay source tree is **not mirrored** in this repository or in the release ZIP; local `CHANGES-Parsectagon-Overlay.txt` says the bundled v0.9.97 overlay was rebuilt with the listed changes from upstream 0.9.97 source. Obtain the upstream source for corresponding-source review; see `docs/PARSECTAGON-UPGRADE.md` and `THIRD_PARTY_NOTICES-Additional.md` §4.

## Vulkan headers

The upstream overlay project's bundled headers under `vendor/vulkan-headers/include` come from [Khronos Vulkan-Headers](https://github.com/KhronosGroup/Vulkan-Headers), header revision 368. Their original copyright/SPDX notices are retained there. See upstream `vendor/vulkan-headers/LICENSE.md` and `vendor/vulkan-headers/LICENSES` for Apache-2.0 and MIT terms. Those paths are **not present in this repository**. This package's own RDNA1 layer separately uses Khronos Vulkan-Headers at build time; see `THIRD_PARTY_NOTICES-Additional.md` §3 for the upstream texts reproduced here.

## Compatibility research

- [KytyPS5](https://github.com/KytyPS5/KytyPS5) provided public upstream reference material. The upstream overlay mod does not distribute the emulator, launcher, or the user's game executable. This package distributes its own rebuilt emulator/launcher/helpers as described in `README.md` and `THIRD_PARTY_NOTICES-Additional.md`.
- The public [KytyPS5 two-player patch](https://github.com/Danteh3-lab/kytyps5-2player-patch) independently documents the supported `3309ab23f` engine and its controller function locations. That project is a research reference; its binary is not bundled in this release.
- The Windows setup uses the system .NET Framework. The Vulkan layer uses the game's existing Vulkan loader. The upstream overlay release does not redistribute either runtime.

This is an unofficial community tool, not affiliated with EA, Sony, Microsoft, PORTHEON, Khronos, or the KytyPS5 project. The license covers the tool, not UFC 6 or other third-party content.

## User-provided threading runtime

The startup bridge declares API forwarders for the engine's `libwinpthread-1.dll`. In this package, the shipped `libwinpthread-1.dll` is itself a 135-export forwarder to `ufc6_pthread_original.*` (see `THIRD_PARTY_NOTICES-Additional.md` §1). The original winpthreads DLL is not distributed. Setup verifies the user's installed original, preserves its bytes under `ufc6_pthread_original.dll`, and restores it on uninstall. Forwarder tests from the upstream project use a tiny source-built stand-in; it contains no original runtime or game bytes.

## UFC 6 Xbox Controller Icons

The asset-free `patcher_core.py` and version profile under `vendor/xbox-icons` come from [thyaguster/ufc6-xbox-icons](https://github.com/thyaguster/ufc6-xbox-icons), v1.0.1. They retain their MIT license and notices. Replacement artwork is generated exclusively from the user's own game files. No game assets or restore backups are distributed. The helper bundles CPython and PyInstaller; see `vendor/xbox-icons/THIRD-PARTY-NOTICES.md` and `runtime-licenses/` for the complete runtime terms. **Those loose files are not present in this repository or ZIP;** the shipped `ufc6_menu_icons.exe` is a PyInstaller bundle whose embedded TOC names `runtime-licenses\...` and `THIRD-PARTY-NOTICES.md` (see `THIRD_PARTY_NOTICES-Additional.md` §4 for that open notice item).

## Controller prompt artwork

The SVG artwork under `src/assets/controller-prompts` is a selected subset of [Kenney Input Prompts 1.5A](https://kenney.nl/assets/input-prompts), distributed under Creative Commons Zero (CC0); the original license is included in that upstream directory. The exact authored paths are compiled into `src/controller_artwork_data.h` by `src/generate_controller_artwork.py` and drawn as vectors. White face-button artwork is tinted to the overlay's Xbox/PlayStation prompt colors; authored direction highlights are preserved. No game artwork is bundled for these overlay prompts. **These upstream source paths are not present in this repository or ZIP.**

## Parsectagon room artwork

The lobby logo, arena backdrop, and six fighter portrait presets under `src/assets` are copied from the companion Parsectagon lobby project (upstream overlay layout); the native overlay embeds reduced versions via `src/generate_lobby_brand.py` and `src/generate_lobby_poster.py`. These are lobby artwork, not UFC 6 game assets. **No separate license or permission for this artwork is recorded in this repository.** The shipped `parsectagon.png` (6,574 bytes; SHA-256 `9d2e1e294c3cc345bd20e72380f9c8cd64ed772a6938c67a59d7cbe51294f0cb`) matches the artwork in upstream 0.9.100 `installer/assets/overlay.png` by hash; its permission status is pending. See `THIRD_PARTY_NOTICES-Additional.md` §8.
