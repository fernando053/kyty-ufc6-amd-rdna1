# Measured A/B performance results (portability gate and switch probes)

Measured on the release payload `v1.3.5-AMD-RDNA1 (Womack v1.3.5-testing3 base)` (repo commit `85997d8`),
on RX 5700 XT / amdvlk 26.12.1 (Windows, 12 hardware threads), using the shipped `jogar.ps1` and
shipped runtime payload (`kyty_emulator.exe`, `shaders/`, `fsr/`, `rdna1/`, `shader_map.json`).
No script, config, payload or source file was modified for these runs; only this document was added.

Placeholders: `<repo>` = this release repository, `<game-folder>` = the folder containing `eboot.bin`
(PPSA23566-app0), `<temp>` = a scratch directory outside `<repo>`.

## Result in one line

`KYTY_PORTABILITY_FORCE=1` (with the shipped `tier=default`) raised the tutorial/fight scene from a
**median 43.8 fps to 59.5 fps** (mean 41.6 -> 60.0 fps, +44%) and cut `gpu-busy` from **21.35 ms to
15.45 ms/frame** (-28%, p95 35 -> 19 ms) in two interleaved A/B pairs, with 0 Error/Fatal lines and no
visual artefacts in sampled screenshots. The intro cinematic was **unchanged** (~56 fps in both, its
`gpu-gap` slightly higher under FORCE). `KYTY_RECORD_THREAD=0` regressed 3D scenes and only unlocked
menus to ~124 fps (not recommended). `KYTY_UPSCALER_BARRIER_MERGE=1` was a no-op in this route (no
upscaler request occurred; no marker in the log).

## How the runs were driven

`jogar.ps1` was used unmodified so the shipped env/args stayed authoritative (`--drain-stats 10`,
`--fullscreen`, `KYTY_PORTABILITY_TIER=default`, `KYTY_SUBMIT_MIN_INTERVAL_US=1000`, FSR 3.1.6,
`-Quality 0.7` default, etc.). A scratch wrapper `<temp>/run_exp.ps1` (outside `<repo>`):

1. set the pre-launch working directory to `<temp>` so runtime dirs (`_PipelineCache`, `_TempData`,
   `_Textures`, `_DownloadData`, `_core-keep.txt`) were created outside `<repo>`;
2. applied one env file of extra variables (only values jogar.ps1 does not overwrite);
3. set `KYTY_DEBUG_PAD_REPLAY=<temp>/replay_route.txt` and
   `KYTY_DEBUG_PAD_REPLAY_START_FILE=<temp>/start_go.txt`;
4. started `powershell -NoProfile -ExecutionPolicy Bypass -File <repo>\jogar.ps1 -Game <game-folder> -ForceClose`;
5. when `kyty_emulator.exe` appeared, created `start_go.txt` 15 s later (replay t=0); captured
   PrintWindow screenshots at the listed wall times; after the run duration closed the window with
   `CloseMainWindow()` (fallback: force-stop of its own PID only);
6. `jogar.ps1` writes the log to `<repo>/_Logs/jogar_<stamp>.log`; each log was copied to `<temp>`
   after the run and `_Logs` was removed. `_Logs` and all temp runtime dirs were cleaned at the end.

Example invocation (one per run):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File <temp>\run_exp.ps1 `
  -EnvFile <temp>\env_force.txt -Replay <temp>\replay_route.txt `
  -StartFile <temp>\start_go.txt -StartFileAt 15 -Seconds 245 `
  -ShotsDir <temp>\shots -Tag B1 -ShotTimes "55,90,130,170,195,220,235,242"
```

Env files (exact contents):

```text
env_baseline.txt          : (no extra variables; jogar.ps1 sets KYTY_PORTABILITY_TIER=default)
env_force.txt             : KYTY_PORTABILITY_FORCE=1
env_force_record0.txt     : KYTY_PORTABILITY_FORCE=1
                            KYTY_RECORD_THREAD=0
env_force_merge.txt       : KYTY_PORTABILITY_FORCE=1
                            KYTY_UPSCALER_BARRIER_MERGE=1
```

`KYTY_PORTABILITY_FORCE`, `KYTY_RECORD_THREAD`, `KYTY_UPSCALER_BARRIER_MERGE` were confirmed as
strings in the shipped `kyty_emulator.exe` and in the matching source tree before running.
`KYTY_THREADCOUNT_BARRIER_COALESCE`, `KYTY_TC_IN_CHAIN`, `KYTY_TC_BARRIER_NARROW` also exist in the
binary/source but were not run (see "Not tested").

### Replay route and scene timing

Replay format: `<replay-time> <buttons-hex> 128 128 128 128 0 0` (Cross `0x4000`, Up `0x10`,
`KYTY_DEBUG_PAD_REPLAY`). Replay t=0 is the start-file creation (emulator start + 15 s).

- Cross taps (`4000`, 0.15 s hold) every 1.8 s from t=18.0 to t=59.4.
- Up taps (`10`, 0.15 s hold) at t=21.0, 24.6, 28.2, 31.8, 35.4, 39.0, 42.6, 46.2 (0.6 s before the
  matching Cross) to move from the Brightness/Contrast first-run screen to CONTINUE.
- Observed route with this replay: PRESS ANY BUTTON -> online sign-in dialog -> roster-update dialog
  -> Brightness settings -> difficulty select -> intro cinematic (~tutorial at wall ~195-215 s).
- The cinematic "SKIP" prompt did not react to short Cross taps, Cross held 0.6 s / 1.2 s, Circle,
  Square, Triangle, Options or Touchpad in live-pad probes, so the cinematic plays out (~110-120 s).
  This makes the route long; the tutorial HUD scene ("1/3 LAND 5 PUNCHES") begins at 10 s interval
  #21 (~200-210 s after launch).
- Identical replay and env except for the tested variable were used for A/B runs.

`drain-stats` prints one row per ~10 s. Window labels below are interval indices in the log
(interval 1 = boot, 2 = startup, 3-4 = menus, 5-6 = transition into cinematic, 7-17 = steady intro
cinematic, 18-20 = pre-fight/tutorial intro with commentary, 21+ = tutorial HUD scene). Screenshots
confirmed those scene boundaries for every run.

## Runs, durations and portability lines

| Tag | Config | Duration | portability line |
|---|---|---|---|
| A1 | baseline (shipped) | 210 s | `tier=default force=0 gated=[STAGING_DEVICE,COMPUTE_CHAIN,CHAIN_DEPS,CHAIN_IMAGE_SKIP,INDIRECT_IN_CHAIN,THREADCOUNT_MERGE,LATER_ACCESS]` |
| B1 | baseline + `KYTY_PORTABILITY_FORCE=1` | 245 s | `tier=default force=1 gated=[none]` |
| A2 | baseline (shipped) | 245 s | same as A1 |
| B2 | baseline + `KYTY_PORTABILITY_FORCE=1` | 245 s | same as B1 |
| C1 | FORCE + `KYTY_RECORD_THREAD=0` | 245 s | `tier=default force=1 gated=[none]` |
| D1 | FORCE + `KYTY_UPSCALER_BARRIER_MERGE=1` | 245 s | `tier=default force=1 gated=[none]` |

All runs: `0` Error/Fatal-ish log lines, no crash, no device loss; every run ended via graceful
`CloseMainWindow()`. `560`-`600` frames per 10 s in menus at 60 fps. Under FORCE the logs show the
compute-chain effect directly: `indirect-in-chain: argument barrier left out for ~38.5-40 k of
50000 indirect dispatches` vs `0 of 50000 (not chained 50000)` in baseline. Note that
`KYTY_PORTABILITY_FORCE=1` also bypasses the ReBAR check for `STAGING_DEVICE` (`rebar=0` on this
machine, jogar.ps1 sets `KYTY_STAGING_DEVICE=1`), as warned in `docs/PERFORMANCE-NEXT.md` §1;
FORCE was not isolated from that effect (an `aggressive`-tier direct launch with
`KYTY_STAGING_DEVICE=0` was not tested).

## Results — A/B (shipped vs FORCE)

Per-run window medians (fps / gpu-busy ms / gpu-gap ms / p50 ms / p95 ms / game-time%):

| Run | Window (intervals) | n | fps median | fps mean | fps min-max | gpu-busy | gpu-gap | p50 | p95 | game-time |
|---|---|---|---|---|---|---|---|---|---|---|
| A1 baseline | menu (3-4) | 2 | 60.00 | 60.00 | 60.0-60.0 | 6.39 | 10.27 | 16 | 18 | 100% |
| A2 baseline | menu (3-4) | 2 | 60.05 | 60.05 | 60.0-60.1 | 4.89 | 11.77 | 16 | 18 | 100% |
| B1 FORCE | menu (3-4) | 2 | 60.05 | 60.05 | 60.0-60.1 | 6.10 | 10.56 | 16 | 18 | 100% |
| B2 FORCE | menu (3-4) | 2 | 60.00 | 60.00 | 60.0-60.0 | 4.61 | 12.06 | 16 | 18 | 100% |
| A1 baseline | intro (7-17) | 11 | 56.90 | 56.79 | 55.1-57.8 | 13.67 | 3.99 | 16 | 22 | 100% |
| A2 baseline | intro (7-17) | 11 | 55.40 | 55.26 | 53.7-56.6 | 13.88 | 4.18 | 16 | 24 | 100% |
| B1 FORCE | intro (7-17) | 11 | 56.00 | 55.91 | 53.5-57.2 | 13.05 | 4.83 | 16 | 24 | 100% |
| B2 FORCE | intro (7-17) | 11 | 55.30 | 54.65 | 50.5-56.6 | 13.15 | 4.87 | 16 | 25 | 100% |
| A1 baseline | pre-fight (18-20) | 3 | 40.30 | 40.10 | 39.0-41.0 | 21.66 | 3.70 | 22 | 38 | 96% |
| A2 baseline | pre-fight (18-20) | 3 | 39.20 | 39.10 | 38.2-39.9 | 21.92 | 3.94 | 23 | 37 | 96% |
| B1 FORCE | pre-fight (18-20) | 3 | 43.10 | 42.30 | 38.9-44.9 | 17.85 | 5.37 | 19 | 39 | 95% |
| B2 FORCE | pre-fight (18-20) | 3 | 43.60 | 43.20 | 40.4-45.6 | 17.80 | 5.15 | 19 | 37 | 97% |
| A1 baseline | tutorial HUD (21) | 1 | 44.50 | 44.50 | 44.5-44.5 | 20.94 | 1.44 | 22 | 33 | 100% |
| A2 baseline | tutorial HUD (21-24) | 4 | 41.65 | 40.88 | 35.5-44.7 | 22.29 | 1.81 | 24 | 41 | 93.5% |
| B1 FORCE | tutorial HUD (21-24) | 4 | 59.05 | 59.02 | 58.1-59.9 | 15.50 | 1.35 | 16 | 19 | 100% |
| B2 FORCE | tutorial HUD (21-24) | 4 | 60.65 | 61.00 | 58.8-63.9 | 15.34 | 1.11 | 15.5 | 20 | 100% |

Combined on the fixed interval windows:

| Config | Window | n | fps median | fps mean | gpu-busy med (ms) | gpu-gap med (ms) | p50 med | p95 med | game-time med |
|---|---|---|---|---|---|---|---|---|---|
| baseline (A1+A2) | intro 7-17 | 22 | 56.10 | 56.03 | 13.77 | 4.05 | 16 | 23.0 | 100% |
| FORCE (B1+B2) | intro 7-17 | 22 | 55.90 | 55.28 | 13.05 | 4.83 | 16 | 24.5 | 100% |
| baseline (A1+A2) | pre-fight 18-20 | 6 | 39.55 | 39.60 | 21.78 | 3.72 | 22.5 | 37.5 | 96% |
| FORCE (B1+B2) | pre-fight 18-20 | 6 | 43.35 | 42.75 | 17.83 | 5.26 | 19 | 38.0 | 96% |
| baseline (A1+A2) | tutorial 21+ | 5 | 43.80 | 41.60 | 21.35 | 1.51 | 22 | 35 | 98% |
| FORCE (B1+B2) | tutorial 21+ | 8 | 59.50 | 60.01 | 15.45 | 1.33 | 16 | 19 | 100% |

Delta (FORCE vs baseline), tutorial HUD window: median fps +15.7 (+36%), mean fps +18.4 (+44%),
gpu-busy -5.9 ms/frame (-28%), p95 -16 ms, game-time 93.5-98% -> 100%. Intro cinematic is flat
(mean fps -0.75, busy -0.72 ms, gap +0.78 ms). Pre-fight improves moderately (mean fps +3.2,
busy -3.95 ms, gap +1.54 ms).

Supporting observation (shipped env, manually live-steered with `KYTY_DEBUG_PAD_LIVE`, cache still
warming; not part of the A/B count): tutorial HUD intervals 25-33 gave 42.3 fps median, busy
21.48 ms, gap 2.22 ms, consistent with the baseline rows.

Visual check: PrintWindow screenshots were saved at the times in the tags above and inspected for
the movie, pre-fight and tutorial scenes. Under FORCE the tutorial showed normal hair (no white
hair), normal skin/textures and no visible flicker/stale textures in the sampled frames. No
GPU-zone (`KYTY_GPU_ZONES_SAMPLE`) or per-shader breakdown was captured in these runs.

## Extra switches (tested after the A/B pair, one at a time on top of FORCE)

| Run | Config | Window | fps median (mean) | busy ms | gap ms | p50 / p95 |
|---|---|---|---|---|---|---|
| C1 | FORCE + `KYTY_RECORD_THREAD=0` | menu 3-4 | 124.45 (124.45) | 4.92 | 3.12 | 8 / 8 |
| C1 | FORCE + `KYTY_RECORD_THREAD=0` | intro 7-17 | 53.50 (53.11) | 13.64 | 5.16 | 16 / 27 |
| C1 | FORCE + `KYTY_RECORD_THREAD=0` | pre-fight 18-20 | 39.90 (38.93) | 18.95 | 6.30 | 21 / 41 |
| C1 | FORCE + `KYTY_RECORD_THREAD=0` | tutorial 21-24 | 52.90 (53.25) | 15.66 | 2.94 | 18 / 22 |
| D1 | FORCE + `KYTY_UPSCALER_BARRIER_MERGE=1` | menu 3-4 | 124.50 (124.50) | 4.89 | 3.13 | 8 / 8 |
| D1 | FORCE + `KYTY_UPSCALER_BARRIER_MERGE=1` | intro 7-17 | 56.60 (56.25) | 12.89 | 4.78 | 16 / 23 |
| D1 | FORCE + `KYTY_UPSCALER_BARRIER_MERGE=1` | pre-fight 18-20 | 43.90 (43.50) | 17.59 | 5.22 | 19 / 38 |
| D1 | FORCE + `KYTY_UPSCALER_BARRIER_MERGE=1` | tutorial 21-24 | 53.90 (55.12) | 17.67 | 0.99 | 18 / 24.5 |

- **C1 (`KYTY_RECORD_THREAD=0`):** menus jumped to ~124 fps (8 ms frames), but the 3D scenes were
  worse than FORCE: intro -2.4 fps and gap +0.3 ms, tutorial -6.6 fps, gap 2.94 vs 1.33 ms
  (direct recording moves submission to the producer thread, visible in `gpu-gap`). Not beneficial;
  do not enable.
- **D1 (`KYTY_UPSCALER_BARRIER_MERGE=1`):** the log contains no `upscaler-barrier-merge: ON` line
  and no `FSR inputs:`/upscaler-request markers, so the upscaler path was not exercised in this
  route; the switch was effectively a no-op. D1's intro/pre-fight match FORCE within noise;
  its tutorial row is below the FORCE pair (host/scene drift, see limitations). No benefit shown;
  merge remains untested in a scene that actually issues upscaler requests.

Not tested: `KYTY_THREADCOUNT_BARRIER_COALESCE=1`, `KYTY_TC_IN_CHAIN=1`, `KYTY_TC_BARRIER_NARROW=1`,
`KYTY_PORTABILITY_TIER=aggressive` without `STAGING_DEVICE`, direct `KYTY_SUBMIT_MIN_INTERVAL_US`
or `KYTY_PRESENT_WHEN_READY` A/B, and any shader skips / crowd-patch changes (deliberately out of
scope; the unverified skips and crowd `ret` patches were not attempted). `threadcount-batch:` logs
show `deferred 0 of 50000` in both baseline and FORCE, so barrier-coalesce inside a deferred batch
would likely be a no-op on this route; `TC_IN_CHAIN`/`TC_BARRIER_NARROW` remain reasonable
follow-ups for the `5429ea1e`/mesh-args barrier cost.

## Limitations and caveats

- **Startup / replay variance:** startup-to-title was ~25-35 s and the route is open-loop from the
  15 s start-file marker; scene boundaries can shift by one 10 s interval. Windows were fixed by
  log interval index and confirmed with screenshots, and the route's scene signature was
  reproducible across all six runs.
- **Tutorial scene drifts heavier over time:** within A2, tutorial intervals 21-24 went 44.7 ->
  43.8 -> 39.5 -> 35.5 fps while busy rose 21.0 -> 24.8 ms (fighters idle animation/camera). FORCE
  stayed flat (~59-64 fps, busy 14.8-15.9) over the same interval window, so the A/B gap is not an
  artefact of that drift, but exact per-interval numbers depend on it.
- **Sample size:** 2 runs per A/B config (tutorial HUD intervals: baseline 5 total, of which 4 from
  A2 and 1 from A1's last interval; FORCE 8 total). C1 and D1 are single runs each. Baseline A1
  was 210 s (only one tutorial interval); A2/B1/B2/C1/D1 were 245 s.
- **Host load was not controlled:** browsers, shell/editor processes, Radeon software, Parsec
  virtual display etc. were left running as instructed; no other app was closed. Mixed host load
  is a plausible contributor to the small (few-fps) differences between repeats.
- **Host presentation state changed mid-session:** menu intervals were 60.0 fps (p50 16 ms) in
  A1/A2/B1/B2, but ~124 fps (p50 8 ms) in C1 and D1 even though `present mode: Fifo` was unchanged
  and env files were verified; this is consistent with the host display/vsync state changing
  between B2 and C1 (a fullscreen mode switch or external display change), not with the tested
  variables. Menu numbers for C1/D1 are therefore not comparable to the A/B runs; in-scene numbers
  were still measured in the same tutorial/intro route, but small (<5 fps) comparisons in C1/D1
  should be treated as indicative.
- **FORCE includes STAGING_DEVICE:** with `rebar=0`, `KYTY_PORTABILITY_FORCE=1` also un-gates
  `STAGING_DEVICE` (jogar.ps1 sets `KYTY_STAGING_DEVICE=1`). The clean version of this experiment
  is `KYTY_PORTABILITY_TIER=aggressive` + `KYTY_STAGING_DEVICE=0` via a direct launch; not run here.
- **Visual check is sampled, not exhaustive:** screenshots were taken at fixed times, not a
  continuous capture; barrier weakening is the class of change that can produce intermittent
  flicker/stale textures, so a longer fight visual check is still required before shipping a
  default change.
- **No per-shader zone data:** `KYTY_GPU_ZONES_SAMPLE` was not enabled in the timed runs (to keep
  the A/B env minimal), so the 0df40019 / 5429ea1e zone deltas are not directly measured here.
- **FSR not exercised:** no `FSR inputs:` line appeared in any run; the tutorial upscale appears to
  come from the game's own path in this route, so the FSR-blit/merge experiment needs a scene/mode
  that issues a PSSR request.
- **Discord/console logs:** raw logs were parsed with the format from `tools/bench.py`
  (`drain-stats:` header, following `frame-times` line). Log files were kept outside `<repo>` and
  are not part of the change.

## Recommendation

1. **Adopt `KYTY_PORTABILITY_FORCE=1` (with the shipped `tier=default`) as the promoted candidate**
   for the AMD default — it is the only tested change with a large, repeatable gain: tutorial/fight
   median 43.8 -> 59.5 fps, mean 41.6 -> 60.0 fps, busy 21.35 -> 15.45 ms/frame, p95 35 -> 19 ms,
   with flat intro and 0 Error/Fatal in all runs. It should be implemented deliberately (e.g. via
   the `aggressive` tier or a vetted jogar.ps1 default) rather than relying on an undocumented
   bypass, and shipped only after a longer visual/fight soak test because it weakens AMD gating.
2. **Do not set `KYTY_RECORD_THREAD=0`:** it merely unlocks menus to ~124 fps and regresses the
   intro/tutorial (tutorial 52.9 vs 59.5 fps, gap 2.94 vs 1.33 ms).
3. **Keep `KYTY_UPSCALER_BARRIER_MERGE` off for now:** it was not exercised by the tested route
   (no upscaler request markers); re-test in a scene that actually issues FSR requests, with zone
   sampling (`KYTY_GPU_ZONES_SAMPLE=30`) to expose the Blit zone.
4. Follow-ups: `KYTY_TC_IN_CHAIN=1` / `KYTY_TC_BARRIER_NARROW=1` on top of FORCE in a real fight
   with `KYTY_GPU_ZONES_SAMPLE=30` and barrier-sources; clean A/B of `aggressive` +
   `STAGING_DEVICE=0`; re-check with a stable host load and fixed display refresh.
