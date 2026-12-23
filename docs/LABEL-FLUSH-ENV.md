# Label-flush interval environment override (T2 enablement)

Date: 2026-12-23. Scope: source-clone patch only (uncommitted, on top of `80253d7`); no build, game
launch, payload, `.crush` or commit change was made for this document. `REPO` = this release
repository; `SRC` = `<source-clone>`. Paths
written `src/...` are relative to `SRC`; `jogar.ps1` and `docs/...` are relative to `REPO`.

Purpose: let test **T2** from `docs/INTRO-GAP-NEXT.md` (`--label-flush-interval-us` 500 vs 2000 vs
4000) run through `jogar.ps1` without adding a new CLI argument, by reading an environment override
of the runtime label-flush interval.

## 0. Bottom line

- `KYTY_LABEL_FLUSH_INTERVAL_US=<us>` overrides the runtime label-flush interval once, inside
  `Config::GetLabelFlushIntervalUs()`, which is the only accessor used by the two gates
  (`src/graphics/guest_gpu/graphicsRun.cpp:950-952` `BufferFlushIfGpuIdle` and `:970-980`
  `ExecuteBufferFlushForInterrupt`).
- Default stays **2000** (`src/common/emulatorConfig.h:111`); unset, empty or `0` keeps the
  configured value (CLI `--label-flush-interval-us` or default). CLI parsing, help text, `jogar.ps1`
  and payload are untouched.
- Valid override range: **0..1000000** (decimal u32; `0` means "no override"). Non-numeric, negative
  or `> 1000000` is ignored with a single warning line.
- One console line is printed on first use: `label-flush-interval: 500 us
  (KYTY_LABEL_FLUSH_INTERVAL_US)`. The line is captured in the `jogar.ps1` log.
- Single-file diff, 27 lines added and 1 removed in `SRC/src/common/emulatorConfig.cpp` (see §2).

## 1. Behavior and range

| `KYTY_LABEL_FLUSH_INTERVAL_US` | Result | Log line (once) |
|---|---|---|
| unset | configured value (default 2000 or CLI) | none |
| empty (PowerShell `$env:X=''` removes it) | configured value | none |
| `0` | configured value | none |
| `1`..`1000000` | that value overrides the configured value | `label-flush-interval: <n> us (KYTY_LABEL_FLUSH_INTERVAL_US)` |
| non-numeric, negative, malformed, `> 1000000` | configured value (override ignored) | `label-flush-interval: ignoring KYTY_LABEL_FLUSH_INTERVAL_US=<text> (expected 0-1000000, 0 keeps the configured value)` |

Notes:

- Parsing uses `std::from_chars` on the full string (same parser family as the CLI in `src/main.cpp`),
  accepts decimal digits only, so whitespace/sign/trailing text is rejected.
- The lookup and parse happen once per process in a function-local `static const` inside
  `Config::GetLabelFlushIntervalUs()`; the hot path is a cached `uint32_t` compare and branch. Both
  `BufferFlushIfGpuIdle` and `ExecuteBufferFlushForInterrupt` (including the `KYTY_CMD_SPLIT` worker
  path, which runs the same functions) see the override without further edits.
- `KYTY_LABEL_FLUSH_INTERVAL_US` does not match the share-build diagnostic patterns in
  `src/common/switches.h` (`KYTY_DEBUG_*`, `KYTY_VERIFY_*`, `*_STATS`, `*_LOG`, `KYTY_TRACE_*`), so it
  behaves like `KYTY_GPU_IDLE_KICK` in a `KYTY_SHARE_BUILD` build (hashed lookup, still available).
- CLI `--label-flush-interval-us` still parses and stores into `ConfigOptions`
  (`src/main.cpp:808-817`, bound 0..100000); when the env var is unset/empty/`0`, that value (or the
  default 2000) is returned unchanged. When the env var is a valid non-zero value, it wins over the
  CLI value (the override is applied at the accessor, after CLI/profile parsing).
- Unit tests that set `ConfigOptions::label_flush_interval_us` directly (e.g.
  `tests/ShaderRecompilerComputeTests.cpp`) are unaffected whenever the env var is unset; set it in
  the shell only for the A/B runs.
- Cost/risk: no allocations, no payload/cache/profile changes, no new thread or lock. The only
  observable change without the env var is zero (one static initialization on first gate call
  returning the configured value).

## 2. Exact diff

Source clone `<source-clone>`, uncommitted
against `80253d7` (`ufc6/launcher/*.obj` / `app.res` are pre-existing untracked build artifacts and
are not part of this change):

```diff
diff --git a/src/common/emulatorConfig.cpp b/src/common/emulatorConfig.cpp
index d335481..a774b6c 100644
--- a/src/common/emulatorConfig.cpp
+++ b/src/common/emulatorConfig.cpp
@@ -5,6 +5,8 @@
 
 #include <algorithm>
 #include <atomic>
+#include <charconv>
+#include <cstdio>
 #include <cstdlib>
 #include <cstring>
 #include <memory>
@@ -253,7 +255,31 @@ uint32_t GetGpuFramesAhead() {
 
 
 uint32_t GetLabelFlushIntervalUs() {
-	return g_config->label_flush_interval_us;
+	// KYTY_LABEL_FLUSH_INTERVAL_US=<us>: test override of --label-flush-interval-us, so a launch
+	// script can run the intro label-flush A/B without a new command-line option. Unset, empty or
+	// 0 keeps the configured value; valid overrides are 1..1000000, anything else is ignored.
+	static const uint32_t env_override = []() -> uint32_t {
+		const char* text = KYTY_GETENV("KYTY_LABEL_FLUSH_INTERVAL_US");
+		if (text == nullptr || text[0] == '\0') {
+			return 0u;
+		}
+		const size_t length = std::strlen(text);
+		uint32_t     value  = 0;
+		auto [end, error]   = std::from_chars(text, text + length, value);
+		if (error != std::errc {} || end != text + length || value > 1000000) {
+			std::printf("label-flush-interval: ignoring KYTY_LABEL_FLUSH_INTERVAL_US=%s "
+			            "(expected 0-1000000, 0 keeps the configured value)\n",
+			            text);
+			std::fflush(stdout);
+			return 0u;
+		}
+		if (value != 0) {
+			std::printf("label-flush-interval: %u us (KYTY_LABEL_FLUSH_INTERVAL_US)\n", value);
+			std::fflush(stdout);
+		}
+		return value;
+	}();
+	return env_override != 0 ? env_override : g_config->label_flush_interval_us;
 }
 
 // A runtime change from the settings panel; 0 means the configured value.
```

No other tracked file changed in `SRC`; `REPO` has only this new document (untracked).

## 3. Validation plan (T2 through `jogar.ps1`)

No build or run was performed for this patch. The steps below are for the follow-up verification on a
build that includes it.

### 3.1 Launch arms (no new CLI arg)

`jogar.ps1` sets its own shipped `KYTY_*` environment (lines 189-246) and does not remove
`KYTY_LABEL_FLUSH_INTERVAL_US`; it passes `--drain-stats 10` (lines 293-297). The env var is
inherited by `kyty_emulator.exe`.

Use the same warm-cache/fresh working directory setup as the T1 smoke and keep `jogar.ps1` otherwise
unchanged. Clear the variable between arms:

```powershell
# Baseline arm: default 2000, no override marker expected.
Remove-Item Env:\KYTY_LABEL_FLUSH_INTERVAL_US -ErrorAction SilentlyContinue
$env:KYTY_THREAD_CPU_LOG = '1'; $env:KYTY_FRAME_LOG = '1'   # T2 diagnostics
.\jogar.ps1

# 500 us arm.
$env:KYTY_LABEL_FLUSH_INTERVAL_US = '500'
.\jogar.ps1

# Optional 4000 us arm.
$env:KYTY_LABEL_FLUSH_INTERVAL_US = '4000'
.\jogar.ps1

# Cleanup after the runs.
Remove-Item Env:\KYTY_LABEL_FLUSH_INTERVAL_US -ErrorAction SilentlyContinue
```

Run each arm to the **260 s smoke** end (same duration as the T1 result in
`docs/INTRO-GAP-NEXT.md`); the existing `--drain-stats 10` gives 10 s rows for the intro
(intervals 11-18), pre-fight (19-22) and tutorial (23-26). If `KYTY_THREAD_CPU_LOG=1` /
`KYTY_FRAME_LOG=1` are too noisy for the first pass, run the fps/gap comparison without them and
repeat the winning arm with them per T2.

### 3.2 Log checks

- 500 arm log contains exactly one `label-flush-interval: 500 us (KYTY_LABEL_FLUSH_INTERVAL_US)`
  line; 4000 arm the matching `4000 us` line; unset baseline has **no** `label-flush-interval:` line.
- Existing startup/preset markers unchanged (e.g. `gpu-idle-kick` not enabled, `portability: ...
  force=1`, visual preset applied).
- Zero `Error`/`Fatal` lines; clean exit / `GAME SMOKE PASS`; no hang. Log path is
  `_Logs/jogar_<stamp>.log`.
- Optional edge smoke (short boot is enough): `KYTY_LABEL_FLUSH_INTERVAL_US=0`, empty/unset and
  `abc` / `1000001` behave as the table in §1 (no marker for 0/unset; one `ignoring ...` line and
  default fps/gap for invalid text).

### 3.3 Metrics to compare (500 vs 2000, optional 4000)

From the `drain-stats` rows per 10 s interval:

- Steady intro (intervals 11-18): `gpu-gap unattributed R_RELEASE_MEM` count/frame, ms/frame and
  average bubble; total `gpu-gap`; `gpu-busy`; `submit` ms/frame; submits/frame; `queue-lock-wait`;
  fps mean/median; `frame-times` p95/p99 and `>=25 ms` share.
- Regression windows: pre-fight (19-22) and tutorial (23-26) fps, `gpu-gap`, p95, `>=25 ms`.
- With diagnostics: `thread-cpu` 5 s rows (`Thread_Gpu`, submit thread, guest threads) and `fl`
  per-frame rows (cycles/idle) as described in `docs/INTRO-GAP-NEXT.md` §4 T2.

Interpretation (from `docs/INTRO-GAP-NEXT.md` §4 T2):

- **Gate binds:** at 500 the `R_RELEASE_MEM` bubble avg falls toward ~0.5-0.7 ms and its ms/frame
  falls `>= 1.0 ms` with submits/frame rising; at 4000 bubble avg/ms-per-frame rise. A 500 arm with
  `submit` ms/frame `<= +0.3` and no tutorial regression, intro fps `+>= 2` in both pairs, would be
  the first intro-positive setting (a default/`jogar.ps1` change would be a separate change).
- **Guest starvation:** bubble avg stays ~2 ms at 500 and 4000 (only attribution/submit count may
  move) and `thread-cpu` shows saturated guest threads; then no flush knob closes the intro gap.
- Benchmark baseline expectation for the unset 2000 arm is the documented steady intro in
  `docs/INTRO-GAP-NEXT.md` §2.1 (intervals 11-18: 55.3-56.2 fps, `gpu-busy` 13.57-13.82 ms,
  `gpu-gap` 4.23-4.43 ms, p95 24-26 ms, `>=25 ms` 4.6-7.2%). The unset arm must stay in that range
  (manifesting no regression to the default 2000) and must not print the override marker.

### 3.4 Pass criteria (T2 smoke)

- Zero `Error`/`Fatal` lines in all arms; clean 260 s completion.
- Unset (2000) arm reproduces the documented intro baseline within run-to-run drift and has no
  override log line.
- 500/4000 arms show the expected direction (or non-movement) from §3.3 with no tutorial/pre-fight
  regression beyond 0.5 fps / 0.3 ms `gpu-gap`.
- Visuals: sample intro and tutorial frames (e.g. `tools/visual_guard.py` per
  `docs/LIVE-VALIDATION.md`, or screenshots) and confirm no missing UI/label bubbles, no black or
  garbled frames, and normal tutorial HUD; FPS overlay remains readable.
- Keep the default 2000 in this change; any promotion of 500 requires the separate decision
  described in `docs/INTRO-GAP-NEXT.md`.

### 3.5 Rollback

Unset `KYTY_LABEL_FLUSH_INTERVAL_US` for runtime rollback, or revert the single file
`SRC/src/common/emulatorConfig.cpp`; no cache or payload migration is involved.


## T2 result (2026-12-23)
- Built candidate and tested `KYTY_LABEL_FLUSH_INTERVAL_US=500` in 260s smoke: GAME SMOKE PASS, 0 errors, log `label-flush-interval: 500 us (KYTY_LABEL_FLUSH_INTERVAL_US)`. Steady intro rows were ~54.6 fps / 3.35 ms gap vs baseline ~56.0 fps / 3.46 ms (gap slightly lower but fps lower), tutorial intervals dropped to ~52-56 vs ~58 baseline. No pass criteria met; reverted the env override experiment and restored the verified BC6H binary. (Optional env support can be re-added if a future test needs it.)
