# Demo media — screenshot context and replacement policy

This folder holds illustrative gameplay captures used by `README.md` and the docs. They
are **not** benchmark evidence, marketing assets or endorsements.

## Files and context

| File | Context |
| --- | --- |
| `fight.webp` | Tutorial fight capture showing the in-game FPS overlay; demonstrates the 1344×756 internal render (0.7 scale) upscaled with FSR 3.1.6. **Older capture:** the overlay reflects an earlier run (~43 fps), not the current default measurement. |
| `cinematic.webp` | Cinematic lighting capture used as the README hero image; shows the RDNA1 barycentric layer rendering in-engine at 1920×1080 output. |
| `cinematic-action.webp` | Intro cinematic action capture at 1920×1080 output. |
| `settings.webp` | Pause/settings screen capture (60 fps cap, post-processing effects disabled as described in the README caption at capture time). |

All four are gameplay imagery from UFC 6 (PS5 title `PPSA23566`, update `01.004.000`)
running on the RX 5700 XT / KytyPS5 RDNA1 build. Game imagery, names and trademarks belong
to their respective owners; these files are included for documentation of this community
project only. The project is unofficial and not affiliated with or endorsed by EA Sports,
Electronic Arts, Take-Two Interactive, Sony Interactive Entertainment or UFC.

## What the images do and do not show

- **Illustrative only.** Settings, scenes and overlay values may reflect earlier builds or
  test runs. A screenshot is not proof of current performance or correctness.
- **Current measured numbers (RX 5700 XT, amdvlk 26.12.1, 1920×1080 output):**
  - Default 0.7 + `KYTY_PORTABILITY_FORCE=1`: **~59.5 fps median / 60.0 mean** in tutorial
    fights; menus ~60; intro ~56 (CPU-bound).
  - Experimental 0.8: **~49–53 fps** in one tutorial run (not default).
  - 0.5: softer/faster, not separately benchmarked.
- `fight.webp` specifically predates the 0.7 + FORCE default measurement and shows ~43 fps
  in its overlay; treat it as a look-and-feel reference only. See
  [`../PERF-AB-RESULTS.md`](../PERF-AB-RESULTS.md) for the A/B data.

## Replacement policy

1. **Only replace with real captures** from a current build/run of the same scene. Do not
   fabricate, edit overlay numbers, upscale fake screenshots, or substitute promotional /
   stock artwork.
2. **Prefer clean captures:** 16:9, no personal information (desktop, taskbar, usernames,
   chat notifications, file paths, serial keys), no game files or save data visible beyond
   normal gameplay HUD, and no piracy-related overlays.
3. **Update the docs with the image:** if an overlay value or scene changes, update the
   README caption, the demo media note in `README.md`, this file and any site copy that
   mentions it. If the current build changes default settings or performance, either
   re-capture or keep the old image with a clear "older capture" note.
4. **Keep it light:** WebP or PNG, reasonably compressed (the current set is ~45–150 KB
   each), committed under `docs/media/` with relative links from `README.md`. No external
   image hosts or trackers.
5. **Attribution/permission caveat:** game imagery is copyrighted; if permission or a
   replacement is required, swap in an owned/authorized capture that still respects the
   rules above rather than adding unlicensed artwork.

No new images were added in this documentation pass; the existing captures were kept and
labelled honestly.
