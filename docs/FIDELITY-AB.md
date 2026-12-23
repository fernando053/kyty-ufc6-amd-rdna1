# Fidelity restoration A/B: post-fx and shadows on the shipped 0.7 config
> Historical note: measurements below used FSR sharpness 1.0 and film grain enabled. Current shipped defaults are sharpness 0.0 and film grain off (see FAQ/CHANGELOG); the relative A/B conclusions about post-fx and shadow intervals remain informative but the absolute fps may differ on today's host. Depth of field was left off/untested in this A/B and was later restored after a neutral Stage 3 A/B (tutorial 55.6 vs 55.3 fps, 0 errors; see `docs/FIDELITY-MAX-PLAN.md` applied result and CHANGELOG).


Date: 2026-12-22. Machine: AMD Radeon RX 5700 XT, AMD proprietary driver 26.12.1, 12 CPU threads,
`rebar=0`, 1920x1080 fullscreen, render scale 0.7 (1344x756 internal), FSR 3.1.6 sharpness 1.0,
FXAA off. Same release payload and shipped `jogar.ps1` environment as `docs/PERF-AB-RESULTS.md`
(`KYTY_PORTABILITY_FORCE=1`, `tier=default`, DCE roots, approved safe-skip pair, etc.).
Placeholders: `<repo>` = release folder, `<game-folder>` = folder containing `eboot.bin`
(PPSA23566-app0), `<temp>` = scratch outside `<repo>`.

## Question

At the time of this A/B (2026-12-22), the baseline `ufc6-visual-01.004.json` disabled motion blur, film grain, the post-fx film pass, vignette and lens dirt, and `jogar.ps1` set `KYTY_SHADOW_INTERVAL=0` (shadow atlas never drawn).
Can these be restored without losing the shipped tutorial-HUD frame rate? Measured candidates:
restore the five post-fx effects; then restore shadows with the `Shadows quarter (01.004): High`
pair plus `KYTY_SHADOW_INTERVAL=1` and `2`.

## Method

- One prewarm: `precarregar-cache.ps1 -Game <game-folder> -Quality 0.7` created `_PipelineCache`
  (18,115,372-byte `PPSA23566.bin`, 1570 translated shader permutations). The cache was reused
  across all five gameplay runs and not deleted between them.
- Five gameplay runs, 252 s each, using the shipped `<repo>/jogar.ps1 -Game <game-folder>
  -Profile <temp>/<profile>.ufcprofile.json`. Each temp profile was validated with
  `python tools/ufcprofile.py validate <profile> --root <repo> --check-files`; `-Profile` selected
  a temp copy of the visual patch placed untracked in `<repo>` and overrode the allowlisted
  `KYTY_SHADOW_INTERVAL`.
- Replay: `<temp>/readme_replay.txt`, start file created 15 s after emulator detection (open-loop;
  cinematic plays out; tutorial HUD appears around wall 225-240 s). Running directory was `<repo>`
  so all runs shared `_PipelineCache`; runtime directories were removed at the end.
- One 252 s run per config (baseline repeated once, as the last run). `drain-stats 10` rows parsed
  with the `tools/bench.py` regex plus the following `frame-times` line (`p50/p95/game-time`).
  Interval 24 (230-240 s wall) is the clean tutorial-HUD interval in all five runs; interval 23 was
  still transitional in the post-fx and shadow-interval-1 runs; interval 25 contains the 242/248 s
  screenshots and is excluded from the primary comparison.
- Screenshots at 242 s and 248 s (PrintWindow, same method as `<temp>/winshot.ps1`), i.e. outside
  interval 24, checked for tutorial HUD, hair/skin and post-fx/shadows look.

### Runs and configs

| Run | Config | Visual patch | `KYTY_SHADOW_INTERVAL` |
|---|---|---|---|
| `base` | shipped baseline | `ufc6-visual-01.004.json` | 0 |
| `postfx` | restore 5 post-fx effects only | `ufc6-visual-fid-postfx.json`: `No motion blur`, `No film grain`, `No film effects: filmic pass`, `vignette`, `lens dirt` set `enabled=false`; DOF/crowd off, shadows off | 0 |
| `shhigh_i1` | `postfx` + shadows High quarter | `ufc6-visual-fid-shadows-high.json`: same as `postfx` plus `Shadows quarter (01.004): High (mode 12)` and `High (fallback)` set `enabled=true` | 1 |
| `shhigh_i2` | `postfx` + shadows High quarter, cadence 2 | same as `shhigh_i1` | 2 |
| `base2` | shipped baseline repeat (warm cache) | `ufc6-visual-01.004.json` | 0 |

### Cache, shaders and patch logs

| Run | Cache loaded -> saved (bytes) | Translated permutations | Applied cheats | Errors / unresolved stubs / warnings |
|---|---|---|---|---|
| prewarm | empty -> 18,115,372 | 1570 | 11 shipped | 0 / 23 / 1 |
| `base` | 18,115,372 -> 27,523,592 | 1570 | 11 shipped | 0 / 23 / 1 |
| `postfx` | 27,523,592 -> 27,847,048 | 1623 | 6 (no `No motion blur` / `No film grain` / film effects) | 0 / 23 / 1 |
| `shhigh_i1` | 27,847,048 -> 28,159,544 | 1623 | 8 (6 + High mode 12 + High fallback) | 0 / 23 / 1 |
| `shhigh_i2` | 28,159,544 -> 28,261,548 | 1625 | 8 (same High pair) | 0 / 23 / 1 |
| `base2` | 28,261,548 -> 28,297,192 | 1625 | 11 shipped | 0 / 23 / 1 |

All runs logged `portability: ... tier=default force=1 gated=[none] replacements=shaders(44/44)`,
exited without early exit/crash (wrapper exit 0), and had 0 Error/Fatal/materialize-failed lines;
the 23 `Unresolved import stub` lines and the single `Bc5UnormBlock` warning were identical in all
runs. `Successfully applied cheat: ...` lines confirmed the exact enabled patches in every run.

## Results

### Tutorial HUD, interval 24 (230-240 s, no screenshot inside)

| Run | Config | fps | gpu-busy ms | gpu-gap ms | p50 ms | p95 ms | game% |
|---|---|---|---|---|---|---|---|
| `base` | shipped baseline (cold cache) | 52.20 | 15.99 | 3.17 | 18 | 25 | 100 |
| `postfx` | 5 post-fx effects restored | 52.90 | 16.11 | 2.81 | 18 | 23 | 100 |
| `shhigh_i1` | post-fx + High quarter, interval 1 | 49.00 | 16.95 | 3.48 | 19 | 24 | 100 |
| `shhigh_i2` | post-fx + High quarter, interval 2 | 56.00 | 15.72 | 2.14 | 17 | 22 | 100 |
| `base2` | shipped baseline repeat (warm cache) | 57.70 | 16.17 | 1.18 | 17 | 19 | 100 |

Interval 23 -> 24 values show the scene/route timing: `base` 52.3 -> 52.2; `postfx` 43.5 -> 52.9
(interval 23 transitional, p95 42 ms); `shhigh_i1` 44.7 -> 49.0 (transitional); `shhigh_i2`
54.8 -> 56.0 (57.0 at interval 25); `base2` 58.0 -> 57.7 (56.9 at interval 25).
Pooled 23-24 means where interval 23 is already steady: `base` 52.25, `shhigh_i2` 55.40,
`base2` 57.85; pooled 23-25 means: `shhigh_i2` 55.93, `base2` 57.53.

### Supporting scenes and run-to-run drift

| Run | Intro 10-17 fps median / mean | Pre-fight 19-21 fps median |
|---|---|---|
| `base` | 44.0 / 44.0 | 37.8 |
| `postfx` | 45.7 / 45.4 | 31.9 |
| `shhigh_i1` | 40.8 / 41.5 | 31.2 |
| `shhigh_i2` | 51.4 / 51.3 | 36.7 |
| `base2` | 51.1 / 51.3 | 38.6 |

The identical shipped baseline moved from 52.2 fps (first run, cold cache) to 57.7 fps (last run,
warm cache), and the steady-intro level jumped about +10 fps between runs `shhigh_i1` and
`shhigh_i2` across every scene. Host/cache/warm-up drift is therefore of the same order as the
tested effects and must be read alongside every delta below.

### Visual check

- `docs/media/fidelity-baseline-tutorial.webp` — `base2` at 242 s: tutorial HUD, 1344x756 render,
  post effects off, shadows not drawn (`KYTY_SHADOW_INTERVAL=0`); overlay 58 fps / 17.3 ms.
- `docs/media/fidelity-postfx-tutorial.webp` — `postfx` at 242 s: same tutorial HUD with film
  pass/vignette/lens dirt, film grain and motion blur restored; normal hair/skin; overlay
  53 fps / 19.0 ms.
- `docs/media/fidelity-shadows-i2-tutorial.webp` — `shhigh_i2` at 242 s: post-fx restored plus
  shadows High quarter at interval 2; normal hair/skin; overlay 61 fps / 16.4 ms; 4 new shadow/
  scene pipelines at capture versus 0 new pipelines in `base2`.
- Shadow differences in the tutorial camera were subtle (no obvious shadow gaps or artifacts in the
  two sampled frames), and the overlay still showed new pipelines being compiled during the scene
  (`postfx` new 10, `shhigh_i1` new 26, `shhigh_i2` new 4, `base2` new 0 at 242 s). This is a
  sampled check, not a continuous motion/flicker test.

## Interpretation

- **Post-fx restoration is effectively free in the tutorial HUD.** Adjacent first runs `base` ->
  `postfx` gave 52.20 -> 52.90 fps (+0.70, within noise), busy 15.99 -> 16.11 ms, p95 25 -> 23 ms,
  with 53 extra shader permutations (1570 -> 1623). The pre-fight window was lower in `postfx`
  (31.9 vs 37.8 fps median), but route/camera timing differed there (interval 19-21) and the intro
  was slightly higher, so the pre-fight gap cannot be cleanly attributed to the effects.
- **Shadows at interval 1 cost about -4 fps in the tutorial HUD.** Adjacent `postfx` -> `shhigh_i1`:
  52.9 -> 49.0 fps (-3.9), busy +0.84 ms, p95 +1 ms. The same run's intro was also 3.8 fps lower,
  so part of that delta may be host drift; it still exceeds the ~3 fps budget.
- **Shadows at interval 2 are within ~1-2 fps of the warm baseline.** Adjacent `shhigh_i2` ->
  `base2`: interval 24 56.0 vs 57.7 (-1.7 fps); 23-24 mean 55.4 vs 57.85 (-2.45); 23-25 mean
  55.93 vs 57.53 (-1.6). Busy was slightly lower (15.72 vs 16.17 ms) while gap/p95 were slightly
  higher (2.14 vs 1.18 ms; 22 vs 19 ms), consistent with a modest extra pass and 2-frame cadence.
  Compared with the first cold baseline (52.2), the candidate looks faster, but that comparison is
  dominated by cache warming and is not a fair baseline.
- Interval 1 is not recommended when the goal is "no fps loss"; interval 2 is the best tested
  compromise. Interval 4 was not needed once interval 2 met the budget.

## Recommended exact changes

**Historical recommendation (partly superseded):** the shipped config restores motion blur/filmic/vignette/lens dirt and High quarter shadows at `KYTY_SHADOW_INTERVAL=2`, but keeps `No film grain` enabled (grain OFF) as the hair-sparkle mitigation (commit `5f71e88`). The film-grain row below is kept only as the tested alternative.

**Primary recommendation as tested (fidelity restored, ~1-2 fps expected cost vs warm shipped baseline):**
use a copy of `ufc6-visual-01.004.json` with only these `enabled` changes, and set
`KYTY_SHADOW_INTERVAL=2`:

| Mod | Setting |
|---|---|
| `No motion blur` | `enabled: false` (restores motion blur) |
| `No film grain` | `enabled: false` (restores film grain; tested alternative only — shipped config keeps grain off) |
| `No film effects: filmic pass` | `enabled: false` (restores filmic pass) |
| `No film effects: vignette` | `enabled: false` (restores vignette) |
| `No film effects: lens dirt` | `enabled: false` (restores lens dirt) |
| `Shadows quarter (01.004): High (mode 12)` | `enabled: true` |
| `Shadows quarter (01.004): High (fallback)` | `enabled: true` |

Leave every other mod as shipped: keep `No depth of field (01.004)`, `No crowd + no crowd
animation (most FPS)`, `Dynamic resolution off`, `Render scale fixed 0.5 (retarget 08 ->
0x94E3138)`, `Real-time game speed v3 ...` and `Render scale constant 0.7` enabled; leave all
other shadow pairs (Low/Medium/Ultra), `Fight at the PS5 pace (01.004)` and `Render scale fixed
0.8 (NAO TESTADO)` disabled.

Set `KYTY_SHADOW_INTERVAL=2` in the shipped env (it is allowlisted by `tools/ufcprofile.py`, so
the temp `-Profile` route applied it without editing any tracked file). Always pair a non-zero
`KYTY_SHADOW_INTERVAL` with the quarter shadow patch; at interval 0 the atlas stays off.

**Zero-cost conservative option:** restore only the five post-fx effects and leave shadows off
(`KYTY_SHADOW_INTERVAL=0`, shadow mods disabled). This was neutral in the tutorial HUD (+0.7 fps
in adjacent runs) and avoids the ~1-2 fps interval-2 delta.

Expected tutorial HUD fps: candidate interval 2 measured 55.4-56.0 fps at interval 24 vs 57.7-57.9
for the warm shipped baseline (~96-97% of baseline); interval 1 measured 49.0 fps in a slower host
window. At the time of this A/B, DOF was left off and untested (budget of 5 runs), as were crowd
restoration and real fight/action scenes; DOF was subsequently restored after the neutral Stage 3
A/B (55.6 vs 55.3 fps; see `docs/FIDELITY-MAX-PLAN.md` and CHANGELOG).

## Limitations

- **Single run per config, sequential, no interleaving.** Only the baseline was repeated
  (first and last). Cache grew 18.1 -> 28.3 MB and the host drifted upward across the session
  (identical baseline 52.2 -> 57.7 fps; steady intro 40.8 -> 51.4 fps between `shhigh_i1` and
  `shhigh_i2`). Small deltas (<~2 fps) are not statistically robust; the interval-1 cost estimate
  may include host drift.
- **Route only reaches the tutorial HUD (~225-240 s).** No real fight, camera cuts, fast motion,
  or prolonged tutorial soak was captured; shadow cadence artifacts (e.g. 30 Hz shadow lag during
  fast movement) and post-fx cost in combat are unmeasured.
- **Screenshots are sampled** at 242/248 s in interval 25 (excluded from the fps table), using
  PrintWindow; no continuous flicker/grain/motion-blur capture. Shadow differences are visually
  subtle in the tutorial camera.
- **Shadow preset branch unverified from the UI.** Both `High (mode 12)` and `High (fallback)`
  were applied per the log; if the game's active graphics preset uses Ultra/Medium/Low instead,
  the matching quarter pair must be enabled (untested). No `shadow-interval` marker exists in the
  log; the cadence `1/2` is taken from the env and confirmed only indirectly by the fps/pipeline
  changes.
- **Logged pipeline count was still warming** during the tutorial (`new 4`-`26` pipelines at 242 s),
  and the last baseline run logged 1625 translated permutations versus 1570 on the first run.
- **No per-shader/zone data, no FSR/crowd/DOF comparison, no fight timings.** Windows host load was
  not controlled.

## Cleanup

All five `kyty_emulator` processes were owned by these runs and none remained running afterwards;
no `UFC6-Launcher` was running. Temp visual patch copies (`<repo>/ufc6-visual-fid-*.json`), temp
profiles/wrapper/logs in `<temp>`, and all `<repo>` runtime directories (`_PipelineCache`, `_Logs`,
`_SaveData`, `_TempData`, `_Textures`, `_DownloadData`) were removed after the runs. No tracked
script, config, payload or visual JSON was modified. Only `docs/FIDELITY-AB.md` and the three
`docs/media/fidelity-*.webp` captures were added.
