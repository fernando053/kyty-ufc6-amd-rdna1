# FRAME-METRICS — visual/performance regression harness

`tools/frame_metrics.py` is a standalone, read-only harness for repeatable visual and
performance regression checks around UFC6 KytyPS5 captures and logs. It never launches the
game, edits inputs, changes `jogar.ps1`/presets or downloads anything; it only reads files
and writes reports to paths explicitly passed with `--out`.

Files added by this harness (existing files were not modified):

| File | Purpose |
| --- | --- |
| `tools/frame_metrics.py` | CLI: `compare`, `log`, `gate`, `replay`, `--selftest` |
| `tools/replays/replay_hold_skip.txt` | deterministic hold-to-skip replay fixture (68 lines) |
| `tools/frame_metrics_thresholds.example.json` | illustrative gate threshold config (tune per scene) |
| `docs/FRAME-METRICS.md` | this document |

Existing related tools remain authoritative and unchanged:

- `tools/game_smoke.ps1` — dry-run by default; with `-RunGame -Game <folder>` captures
  PrintWindow screenshots and copies the log.
- `tools/bench.py` — drain-stats summary; `frame_metrics log` uses the same regex shapes.
- `tools/flight_recorder.py` — anonymized log/screenshot bundling.
- `tools/smoke_check.py` / `tools/validate_repo.py` — repository invariants.
- `tools/visual_regression.py` / `tools/visual_guard.py` — existing pair/burst visual checks.

## Requirements and exit codes

- Python 3.10+ (tested with Python 3.14.5 on Windows). Standard library only for `replay`,
  `log`, `gate` and `--selftest` (the selftest's image section is skipped when Pillow is absent).
- Pillow is required for `compare` (imported lazily): `python -m pip install pillow`. If it
  is missing, `compare` exits `2` with installation instructions; `log`/`replay` still work.
- `numpy` is optional: when present, `compare` uses a numpy backend; otherwise it falls back
  to an equivalent Pillow-only backend (`--backend auto|numpy|pillow`, default `auto`).
- Exit codes: `0` success/pass; `1` gate threshold failure, `log` found neither MVFG stats
  nor drain-stats intervals, or `replay --check` mismatch; `2` usage/input/dependency error.
- Reports omit absolute filesystem paths and print `null` (never invented values) for
  metrics that cannot be computed. A metric with a reason is accompanied by
  `"available": false`/`"reason"` or a null field.

## Deterministic hold-to-skip replay

The skip prompt is **hold-to-skip** (Cross held continuously; threshold 1.25 s with a 1 s
cooldown, see `docs/SKIP-INTRO-DEEP.md`). Short taps (0.12 s) cannot trigger it. The
fixture `tools/replays/replay_hold_skip.txt` keeps the verified menu route prefix through
53.52 s and then holds Cross (`4000`) for **4.0 s** in the windows 55–59, 64–68, 74–78,
84–88 and 94–98 s, with Up (`10`) at 62 s and 72 s and a final release at 98.5 s. The
fixture SHA-256 is
`aafdccff400a2fb654cfd178dee4d760ac5befacbcaf7cd8a9ceb7e4f0399dfe`.

Important details:

- Replay line format is `<time> <buttons> 128 128 128 128 0 0` as accepted by
  `tools/game_smoke.ps1`. Button masks in the hold section are literal hex strings
  (`4000` Cross, `10` Up); do not rewrite them as decimal. The menu prefix keeps the
  existing `16384`/`16` tokens from the prior route fixture.
- Replay `t=0` is start-file creation; in `game_smoke.ps1` that is `StartDelaySeconds`
  (default 15 s) after the emulator is detected. Keep that timing when moving the file.
- The fixture is also available in `%TEMP%\ufc6_skip_test\replay_hold_skip.txt` on the
  machine that prepared the route. `frame_metrics replay` can emit/verify either copy:

```bash
python tools/frame_metrics.py replay --check tools/replays/replay_hold_skip.txt
python tools/frame_metrics.py replay --out "%TEMP%/ufc6_skip_test/replay_hold_skip.txt"
python tools/frame_metrics.py replay > "%TEMP%/replay_hold_skip.txt"
```

`game_smoke.ps1` already accepts `-Replay`, so no edit is required to use the fixture:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\game_smoke.ps1 `
  -RunGame -Game <folder-containing-eboot.bin> -Quality 0.7 `
  -Replay tools\replays\replay_hold_skip.txt `
  -DurationSeconds 120 -ScreenshotSeconds 60,65,70,75,80,85,90,95,100,105,110 `
  -ArtifactsDir <temp>\capture-current
```

Use the same replay, `-Quality`, screenshot seconds and output resolution for baseline and
candidate runs. Screenshots land in `<ArtifactsDir>\shots\shot_NNNs.png` and the log is
copied to `<ArtifactsDir>\jogar.log`. `ScreenshotSeconds` are elapsed wall seconds from
emulator detection, so replay `t=55` corresponds to about wall 70 s with the default 15 s
start delay. PrintWindow can return black/grey if the window is occluded, minimized or
transitioning; inspect captures before trusting a diff.

The replay reaches the tutorial HUD early with the shipped bootflow patches (per
`docs/SKIP-INTRO-DEEP.md`); timings can shift with host speed/scene, so verify with logs and
captures rather than assuming an exact wall time. No game launch was performed while
building this harness.

## `compare` — image metrics

```bash
python tools/frame_metrics.py compare --reference <ref-dir-or-glob> \
  --current <cur-dir-or-glob> --out report.json --out report.md
```

Options: `--pixel-delta N` (default 24, channel delta counted as changed), `--edge-threshold F`
(default 16.0 edge magnitude for the ghosting proxy), `--ghost-edge-fraction F` (default 0.5),
`--hud-crop L,T,R,B` (repeatable or `;`-separated; defaults `0.0,0.75,1.0,1.0` bottom band and
`0.0,0.0,1.0,0.12` top band), `--backend auto|numpy|pillow`, `--json`, repeatable `--out`
(`.json` and/or `.md`). Inputs can be a directory (direct images, else recursive), a single
image, or an image glob; extensions `.png .jpg .jpeg .bmp .webp .tif .tiff`.
RGBA/LA captures are flattened over black.

Pairing is deterministic: images are sorted in natural filename order and paired by index
between reference and current. Extra files are reported as `unmatched_reference` /
`unmatched_current`; size-mismatched pairs are reported as `skipped` with
`reason: "dimension_mismatch"` rather than compared. Use the same count/order/scene on both
sides. Examples:

```bash
# fixture/baseline screenshots vs current screenshots
python tools/frame_metrics.py compare --reference <temp>\baseline\shots \
  --current <ArtifactsDir>\shots --out <temp>\compare.json --out <temp>\compare.md

# MVFG-generated frames vs real frames (or two capture modes): aligned same-scene pairs
python tools/frame_metrics.py compare --reference <real-frames-dir> \
  --current <mvfg-generated-frames-dir> --out <temp>\mvfg_compare.json
```

`game_smoke.ps1` captures presented output, not internal MVFG generated buffers. For the
MVFG-generated-vs-real comparison, feed directories of aligned real and generated frames
from the same scene/times (or compare real-mode vs `KYTY_FRAME_GENERATOR=mvfg` captures from
the same replay route); open-loop screenshot timing is not frame-exact, so inspect pairs
visually. The log side (`log`) measures presented MVFG FPS/gaps; `compare` measures pixels.

### Metric definitions (all heuristics, `definitive=false`)

Per pair (same dimensions, RGB 0–255, luma = Pillow `L` conversion = ITU-R 601-2):

| Block | Fields | Definition |
| --- | --- | --- |
| `diff` | `mean_abs_diff`, `mean_abs_diff_normalized`, `changed_pixels`, `changed_pixel_ratio` | Mean absolute RGB channel difference (0–255 and normalized by 255); pixels whose max channel delta > `--pixel-delta` (ratio over total pixels). |
| `diff` (luma/chroma) | `luma_mae`, `luma_mae_normalized`, `chroma_mae`, `chroma_mae_normalized`, `chroma_changed_pixels`, `chroma_changed_ratio` | Mean absolute luma difference; chroma is Cb/Cr from Pillow `YCbCr`, mean absolute chroma error averaged over Cb/Cr; chroma-changed pixels use max delta > `--pixel-delta`. |
| `luma` | `reference`/`current` stats: `mean`, `mean_normalized`, `std`, `std_normalized`, `p01..p99`; `mean_delta`, `mean_delta_normalized`, `mean_delta_abs`, `std_delta` | Histogram moments and nearest-rank percentiles of luma (p-values in 0–255); normalized fields divide by 255. |
| `chroma` | `reference`/`current`: `saturation_mean` (HSV S/255), `chroma_std` = sqrt(var(Cb)+var(Cr))/255, `cb_mean`, `cr_mean`; deltas `saturation_mean_delta`, `chroma_std_delta`, `cb_mean_delta`, `cr_mean_delta` | Chroma/color statistics from Pillow `HSV`/`YCbCr`; no semantic color naming is invented. |
| `edge` | `reference_sharpness`, `current_sharpness`, `sharpness_ratio`, `sharpness_delta` | Edge sharpness = mean over interior pixels of `max(|L[y,x+1]-L[y,x]|, |L[y+1,x]-L[y,x]|)` (0–255). Ratio = current/reference; lower means softer. |
| `ghosting` | `available`, `reason`, `reference_edge_pixels`, `ghosting_ratio`, `ghosting_edge_residual`, `edge_retention` | Proxy only on aligned pairs: reference edge mask = edge magnitude > `--edge-threshold`. `ghosting_ratio` = fraction of reference edge pixels where current edge < `--ghost-edge-fraction` × reference edge (edge loss/smear proxy); `ghosting_edge_residual` = mean abs luma difference on that mask (0–255); `edge_retention` = mean current/reference edge magnitude on the mask. Null with `reason` when the reference has no edges above threshold or image < 2 px. |
| `hud` | `changed_pixel_ratio`, `mean_abs_diff`, `mean_abs_diff_normalized`, `crops[]` | Same diff statistics computed separately inside each `--hud-crop` normalized rectangle (luma means and delta normalized also reported per crop). Summary fields are the **worst (maximum)** across configured crops. This is a region difference, not HUD detection. |
| `sequence` | `reference`, `current`, `comparison` | Temporal flicker between consecutive files in each input's natural order: per-pair `luma_mae`, `rgb_mae`, `changed_pixel_ratio`; summary `median_luma_mae`, `mean_luma_mae`, `max_luma_mae`, `p95_luma_mae`, `max_changed_pixel_ratio`, `flicker_spikes` (robust outlier test: threshold `max(median + 4*1.4826*MAD, median*2.5, floor 1.0 for luma / 0.02 for changed ratio)`, enabled only with >= 3 comparable consecutive pairs). `comparison` has current-reference deltas/ratios. Null when fewer than 2 frames or pairs; no implied flicker from a single pair. |

Aggregate `aggregate` fields take worst-case values across compared pairs (max for error/
difference ratios, min for sharpness ratio) plus means, unmatched lists and
`dimension_mismatch_pairs`. Reports include `"definitive": false` and a limitations list.

Limitations: image metrics are pixel statistics/heuristics, not face/hair/artifact detectors;
pairs must be same scene/resolution/capture method; sparse screenshots (e.g. 20 s vs 45 s)
measure scene changes, not flicker; capture close-spaced frames or a burst for temporal
checks; ghosting is invalid on misaligned/motion frames; HUD crops are user-defined regions;
PrintWindow black frames can compare "equal" (inspect captures). Use
`tools/visual_regression.py`/`visual_guard.py` for their existing checks; no tool result is a
release guarantee by itself.

## `log` — MVFG and bench.py-compatible performance parsing

```bash
python tools/frame_metrics.py log --log _Logs/jogar_YYYYMMDD_HHMMSS.log \
  --out <temp>\log.json --out <temp>\log.md
```

Standard library only. Parses every line starting `MVFG:` and aggregates per-second stats
lines of the form:

```text
MVFG: <W>x<H> render -> <W>x<H> out, mode 2x: N real N generated N presented N resets N dropped | shown S fps (real R + gen G) paced | gaps ms: shown M (dev D, min-max, <12ms A, >25ms B), real Rm (dev Rd), gen Gm (dev Gd), gen->real GR, real->gen RG, pauses P
```

Fields written under `mvfg` (null when unavailable, never estimated):

- `window_count`, `mode`, `render`, `out`, `pace_counts` (`paced`/`unpaced`).
- `fps.shown` / `fps.total` (the measured presentation rate `S`, aliased as total),
  `fps.real` (`R`), `fps.gen` (`G`): each series has `median`, `mean`, `min`, `max`,
  `latest` across log windows.
- `gaps_ms`: `shown_mean_median`, `shown_mean_latest`, `shown_min_latest`,
  `shown_max_latest`, `shown_dev_median`, `short_lt12ms_total`, `long_gt25ms_total`,
  `short_gap_ratio`, `long_gap_ratio`, `pauses_total`, `real_mean_median`,
  `gen_mean_median`, `gen_to_real_median`, `real_to_gen_median`.
- `frames`: totals of `real`, `generated`, `presented`, `resets`, `dropped` fields.
- `events`: first `MVFG: on ...`/`off ...` lines, `pacer` state (`on`/`off`), optional
  `context`, lines with `BEFORE real frame`, `warnings`, and `failed`/`no storage` lines
  (`failed_count`); `unparsed_stats_count`/`unparsed_stats` list any stats-like line that
  did not match (so nothing is silently invented).
- `windows`: raw parsed per-second rows including `line` numbers.

`bench` mirrors `tools/bench.py`: `bench.rows` parses each `drain-stats:` line and the next
`frame-times` line with the same regex shapes (`frames`, `fps`, `presents`, `gpu-busy`,
`gpu-gap`, `p50`, `p95`, `p99`, `max`, `>=25ms` count/total/percent, `game-time<=%`).
`bench.summary.median_fps`/`max_fps` use bench.py's hot-interval rule (`fps >= 30`, fallback
to all intervals when none reach 30, upper-median indexing on even counts); `latest_fps`,
`all_median_fps`, `busy_ms_median`, `gap_ms_median`, `p50_ms_median`, `p95_ms_median`
(medians across all parsed intervals), `game_time_pct_min`, and `hot_fallback_all` are
also reported. `errors` applies the broad `error|fatal|materialize fail` regex (first 20
lines shown); `warnings` counts `warn`/`warning` lines. No metrics are emitted for absent
lines; if neither MVFG stats nor drain intervals are found, the command writes an honest
report and exits `1`.

## `gate` — thresholds config

```bash
python tools/frame_metrics.py gate --config tools/frame_metrics_thresholds.example.json \
  --report <temp>\compare.json --log-report <temp>\log.json --out <temp>\gate.json
# raw log is also accepted instead of --log-report:
python tools/frame_metrics.py gate --config thresholds.json --report compare.json --log jogar.log
```

Configuration is JSON with optional top-level `schema` (must be `1`), `name`, `description`,
`allow_unavailable` (default `false`), `compare` and `log` objects. As a shorthand, threshold
keys may also appear at the top level and are routed to the matching section by name; unknown
keys are errors (exit `2`). At least one section/check is required; supply `--report` for
`compare` checks and `--log`/`--log-report` for `log` checks (a JSON `--log` file that is a
`log` report is accepted too). See
`tools/frame_metrics_thresholds.example.json` for a complete illustrative config. Compare
thresholds apply to **worst-case** `aggregate`/`sequence` values; log thresholds apply to
measured summaries. `max_*` checks require `value <= threshold`; `min_*` require
`value >= threshold`.

| Compare key | Report path |
| --- | --- |
| `max_mean_abs_diff`, `max_mean_abs_diff_normalized` | `aggregate.max_mean_abs_diff*` |
| `max_changed_pixel_ratio` | `aggregate.max_changed_pixel_ratio` |
| `max_luma_mae`, `max_luma_mae_normalized` | `aggregate.max_luma_mae*` |
| `max_chroma_mae`, `max_chroma_mae_normalized`, `max_chroma_changed_ratio` | `aggregate.max_chroma_*` |
| `min_edge_sharpness_ratio` | `aggregate.min_edge_sharpness_ratio` |
| `max_ghosting_ratio`, `max_ghosting_edge_residual` | `aggregate.max_ghosting_*` |
| `max_hud_changed_pixel_ratio`, `max_hud_mean_abs_diff`, `max_hud_mean_abs_diff_normalized` | `aggregate.max_hud_*` |
| `max_luma_mean_delta_abs`, `max_luma_std_delta_abs`, `max_saturation_mean_delta_abs`, `max_chroma_std_delta_abs` | corresponding `aggregate.max_*_delta_abs` |
| `min_compared_pairs`, `max_skipped_pairs` | `aggregate.compared_pairs`, `aggregate.skipped_pairs` |
| `require_equal_counts` (boolean) | true only when no unmatched files and no skipped (e.g. dimension mismatch) pairs |
| `max_flicker_luma_mae`, `max_flicker_changed_pixel_ratio` | `sequence.current.max_*` |
| `max_flicker_luma_mae_delta` | `sequence.comparison.max_luma_mae_delta` |

| Log key | Report path |
| --- | --- |
| `min_mvfg_windows`, `min_mvfg_shown_fps`, `min_mvfg_real_fps`, `min_mvfg_gen_fps`, `min_mvfg_total_fps` | `mvfg.window_count`, `mvfg.fps.{shown,real,gen,total}.median` |
| `max_mvfg_long_gap_ratio`, `max_mvfg_long_gaps_total`, `max_mvfg_dropped_total`, `max_mvfg_resets_total` | `mvfg.gaps_ms.long_gap_ratio`, `mvfg.gaps_ms.long_gt25ms_total`, `mvfg.frames.dropped_total`, `mvfg.frames.resets_total` |
| `max_mvfg_failed_lines`, `max_mvfg_unparsed_stats_lines` | `mvfg.failed_count`, `mvfg.unparsed_stats_count` |
| `max_error_lines` | `errors.count` |
| `min_bench_intervals`, `min_bench_median_fps`, `min_bench_max_fps` | `bench.summary.intervals`, `.median_fps`, `.max_fps` |
| `max_bench_busy_ms`, `max_bench_gap_ms`, `max_bench_p95_ms` | `bench.summary.busy_ms_median`, `.gap_ms_median`, `.p95_ms_median` |
| `min_bench_game_time_pct` | `bench.summary.game_time_pct_min` |

Unavailable metrics (`null`, e.g. flicker threshold on a single-frame compare or no MVFG
stats) fail the check with reason `metric_unavailable` unless `allow_unavailable` is `true`
(then the check is reported as `unavailable_allowed`, not silently treated as measured).
Gate output is JSON/Markdown with `passed`, `verdict`, `checks[]` (value, op, threshold,
status, reason), `failures[]` and sanitized input basenames; exit `0` pass, `1` fail, `2`
config/input error.

## Integration suggestions (not applied to existing files)

These are optional follow-ups; no existing script was edited, no commit/push was made and no
game was launched.

1. **`tools/validate_all.ps1` / `tools/release.py`** — add a selftest validation entry, for
   example in `release.py`'s `VALIDATIONS` tuple:
   `("frame_metrics --selftest", ["tools/frame_metrics.py", "--selftest"])`, and add
   `tools/frame_metrics.py`, `tools/frame_metrics_thresholds.example.json` and
   `tools/replays/replay_hold_skip.txt` to `REQUIRED_REL_FILES` if/when the tool should be
   included in the Release ZIP. `validate_all.ps1` calls `release.py --validate-only`, so it
   inherits the check. The selftest uses temp dirs, launches no game and passes without
   Pillow (image checks skipped), so it should not break existing validations.
2. **`tools/smoke_check.py`** — optionally add a fixture invariant that
   `tools/replays/replay_hold_skip.txt` exists and matches the deterministic replay (e.g.
   `python tools/frame_metrics.py replay --check tools/replays/replay_hold_skip.txt`), or
   check its SHA-256. Do not add gameplay/payload checks that require binaries.
3. **`tools/game_smoke.ps1`** — keep current default behavior/exit codes unchanged. Add an
   optional switch such as `-MetricsConfig <thresholds.json>` (and optional
   `-MetricsReference <dir>`); after the existing `jogar.log` copy and bench.py step, invoke:
   - `python tools/frame_metrics.py compare --reference <baseline-shots> --current <shotsDir> --out <ArtifactsDir>\frame_metrics.json --out <ArtifactsDir>\frame_metrics.md`
   - `python tools/frame_metrics.py log --log <ArtifactsDir>\jogar.log --out <ArtifactsDir>\frame_log.json`
   - `python tools/frame_metrics.py gate --config <thresholds.json> --report <ArtifactsDir>\frame_metrics.json --log-report <ArtifactsDir>\frame_log.json`
   Only let the optional metrics gate affect the smoke exit code when `-MetricsConfig` is
   passed, so existing dry-run/CI tests keep working. Existing `-Replay` already accepts
   `tools\replays\replay_hold_skip.txt`; the default replay need not change.
4. **Capture/baseline workflow** — use `tools/game_smoke.ps1` with the hold-to-skip replay
   for a current run, store approved baseline shots outside the repository (e.g. `%TEMP%`),
   compare with `frame_metrics compare`, archive the log with `frame_metrics log` (or
   `flight_recorder.py bundle` for sharing), and gate only thresholds tuned to the same
   scene/resolution/capture method. Do not commit generated report JSON/Markdown into the
   repository root (`validate_repo.py` parses every JSON file; reports belong in `%TEMP%`
   or an untracked folder).

## Selftest

```bash
python tools/frame_metrics.py --selftest
```

The selftest uses only temp dirs and synthetic data; it checks:

- deterministic replay fixture text/hash, 4 s Cross hold windows (55–59, 64–68, 74–78,
  84–88, 94–98 s), final release, `replay --out/--check` and mismatch exit `1`;
- synthetic MVFG stats line parsing (shown/real/gen FPS, total alias, gaps, counters,
  warnings/failed/unparsed, errors), bench drain-stats summary and parity with
  `tools/bench.py`'s parser when present; `log --out` JSON/Markdown and no-metrics exit `1`;
- synthetic image comparisons: identical pair zero diff, degraded pair (blur/brightness/
  desaturation/HUD change) showing luma/chroma/edge/ghosting/HUD movement, dimension
  mismatch skipped, numpy-vs-Pillow backend parity when numpy exists, temporal flicker
  with an injected flash and null flicker for single-frame inputs, `compare --out` JSON/
  Markdown with no temp-path leakage, error exit `2`;
- gate pass/fail/unavailable/allow_unavailable/unknown-config checks, `require_equal_counts`
  rejecting skipped pairs, and raw `--log` input; CLI error codes;
- a child process with `PIL` and `numpy` imports blocked verifying `log` still works and
  `compare` exits `2` gracefully.

Expected final line: `frame_metrics selftest ok` (exit `0`).
