#!/usr/bin/env python3
"""Visual/performance regression metrics for UFC6-Kyty captures and logs.

Read-only analysis tool for the lightweight UFC6-Kyty repository.  It never
starts the game, edits inputs or downloads anything; it only reads images/logs
and writes reports to paths explicitly passed with ``--out``.

Capabilities
------------
* ``compare`` - pair screenshots/frames (fixture vs current, or real frames vs
  MVFG-generated frames) and report luma, chroma, edge sharpness, ghosting
  proxy, HUD-region difference, and temporal flicker between consecutive
  frames.  Requires Pillow; uses numpy when available and falls back to a
  Pillow-only backend.  Image metrics are heuristics/pixel statistics, never
  semantic/definitive judgments.
* ``log`` - parse Kyty logs: MVFG per-second stats (``MVFG: ... shown ... fps
  ... gaps ms: ...``), drain-stats/frame-times using the same logic as
  ``tools/bench.py``, MVFG lifecycle/warning/failed lines, and Error/Fatal
  lines.  Standard library only.
* ``gate`` - evaluate thresholds from a JSON config against a ``compare``
  report and/or a ``log`` report (raw log is also accepted).
* ``replay`` - write/check the deterministic hold-to-skip replay fixture
  (Cross held 4 s in 55-59, 64-68, 74-78, 84-88 and 94-98 s windows, final
  release at 98.5 s).  Standard library only.
* ``--selftest`` - synthetic tests for replay, log parsing (including
  bench.py parity), image metrics/flicker, gate checks, and no-Pillow/no-numpy
  graceful fallback.

Usage
-----
    python tools/frame_metrics.py compare --reference DIR --current DIR \\
        --out report.json --out report.md
    python tools/frame_metrics.py log --log _Logs/jogar_YYYYMMDD_HHMMSS.log \\
        --out log.json
    python tools/frame_metrics.py gate --config tools/frame_metrics_thresholds.example.json \\
        --report report.json --log-report log.json --out gate.json
    python tools/frame_metrics.py replay --check tools/replays/replay_hold_skip.txt
    python tools/frame_metrics.py --selftest

Exit codes: 0 success/pass, 1 gate failure or ``log`` found no metrics or
replay mismatch, 2 usage/input error (including missing Pillow for image
compare).  Reports omit absolute filesystem paths and contain ``null`` (never
invented values) when a metric cannot be computed.  See docs/FRAME-METRICS.md.
"""
from __future__ import annotations

import argparse
import contextlib
import glob
import hashlib
import io
import json
import math
import os
import re
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

TOOL_NAME = "tools/frame_metrics.py"
SCHEMA = 1

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff"}

DEFAULT_PIXEL_DELTA = 24
DEFAULT_EDGE_THRESHOLD = 16.0
DEFAULT_GHOST_EDGE_FRACTION = 0.5
DEFAULT_HUD_CROPS = ("0.0,0.75,1.0,1.0", "0.0,0.0,1.0,0.12")
DEFAULT_FLICKER_K = 4.0
DEFAULT_FLICKER_REL_FACTOR = 2.5
DEFAULT_FLICKER_MIN_LUMA = 1.0
DEFAULT_FLICKER_MIN_CHANGED = 0.02
HOT_FPS_THRESHOLD = 30.0

REPLAY_FORMAT_RE = re.compile(r"^\d+(?:\.\d+)?\s+\d+\s+128\s+128\s+128\s+128\s+0\s+0$")

# Deterministic hold-to-skip route (same prefix as readme_replay.txt through
# 53.52 s, then 4 s Cross holds; button masks are literal hex strings, so
# 4000/10 must not be rewritten in decimal).  Mirrors
# tools/replays/replay_hold_skip.txt.
HOLD_SKIP_REPLAY_LINES = (
    "0.000 0 128 128 128 128 0 0",
    "12.000 16384 128 128 128 128 0 0",
    "12.120 0 128 128 128 128 0 0",
    "13.800 16384 128 128 128 128 0 0",
    "13.920 0 128 128 128 128 0 0",
    "15.600 16384 128 128 128 128 0 0",
    "15.720 0 128 128 128 128 0 0",
    "17.400 16384 128 128 128 128 0 0",
    "17.520 0 128 128 128 128 0 0",
    "19.200 16384 128 128 128 128 0 0",
    "19.320 0 128 128 128 128 0 0",
    "21.000 16384 128 128 128 128 0 0",
    "21.120 0 128 128 128 128 0 0",
    "22.800 16384 128 128 128 128 0 0",
    "22.920 0 128 128 128 128 0 0",
    "24.600 16384 128 128 128 128 0 0",
    "24.720 0 128 128 128 128 0 0",
    "26.400 16384 128 128 128 128 0 0",
    "26.520 0 128 128 128 128 0 0",
    "28.200 16384 128 128 128 128 0 0",
    "28.320 0 128 128 128 128 0 0",
    "30.000 16384 128 128 128 128 0 0",
    "30.120 0 128 128 128 128 0 0",
    "31.800 16384 128 128 128 128 0 0",
    "31.920 0 128 128 128 128 0 0",
    "33.600 16384 128 128 128 128 0 0",
    "33.720 0 128 128 128 128 0 0",
    "35.400 16384 128 128 128 128 0 0",
    "35.520 0 128 128 128 128 0 0",
    "37.200 16384 128 128 128 128 0 0",
    "37.320 0 128 128 128 128 0 0",
    "39.000 16384 128 128 128 128 0 0",
    "39.120 0 128 128 128 128 0 0",
    "40.800 16384 128 128 128 128 0 0",
    "40.920 0 128 128 128 128 0 0",
    "42.000 16 128 128 128 128 0 0",
    "42.120 0 128 128 128 128 0 0",
    "42.600 16384 128 128 128 128 0 0",
    "42.720 0 128 128 128 128 0 0",
    "44.400 16384 128 128 128 128 0 0",
    "44.520 0 128 128 128 128 0 0",
    "46.200 16384 128 128 128 128 0 0",
    "46.320 0 128 128 128 128 0 0",
    "48.000 16384 128 128 128 128 0 0",
    "48.120 0 128 128 128 128 0 0",
    "49.800 16384 128 128 128 128 0 0",
    "49.920 0 128 128 128 128 0 0",
    "51.600 16384 128 128 128 128 0 0",
    "51.720 0 128 128 128 128 0 0",
    "52.000 16 128 128 128 128 0 0",
    "52.120 0 128 128 128 128 0 0",
    "53.400 16384 128 128 128 128 0 0",
    "53.520 0 128 128 128 128 0 0",
    "55.000 4000 128 128 128 128 0 0",
    "59.000 0 128 128 128 128 0 0",
    "62.000 10 128 128 128 128 0 0",
    "62.120 0 128 128 128 128 0 0",
    "64.000 4000 128 128 128 128 0 0",
    "68.000 0 128 128 128 128 0 0",
    "72.000 10 128 128 128 128 0 0",
    "72.120 0 128 128 128 128 0 0",
    "74.000 4000 128 128 128 128 0 0",
    "78.000 0 128 128 128 128 0 0",
    "84.000 4000 128 128 128 128 0 0",
    "88.000 0 128 128 128 128 0 0",
    "94.000 4000 128 128 128 128 0 0",
    "98.000 0 128 128 128 128 0 0",
    "98.500 0 128 128 128 128 0 0",
)

IMAGE_LIMITATIONS = [
    "Image metrics are pixel statistics/heuristics, not semantic judgments; "
    "confirm flagged frames visually and never treat them as definitive.",
    "Pairing is by natural filename order; both sets must be the same scene, "
    "resolution, capture method and route timing for meaningful deltas.",
    "Flicker is the temporal difference between consecutive files in a sequence; "
    "scene cuts, camera motion or non-consecutive screenshots appear as flicker.",
    "Ghosting is an edge-retention/residual proxy on aligned same-scene pairs; "
    "motion, camera cuts or misalignment invalidate it and it is not a semantic "
    "generated-vs-real detector.",
    "HUD differences are measured only inside the configured --hud-crop "
    "rectangles (default bottom 25% band and top 12% band); they are not HUD "
    "detection and other UI layouts need explicit crops.",
    "Unavailable metrics are reported as JSON null with a reason, never as zero.",
    "PrintWindow captures can be black/grey if occluded or minimized; inspect "
    "captures before trusting a diff (black vs black would look identical).",
]

LOG_LIMITATIONS = [
    "Metrics are copied/aggregated only from lines present in the log; absent "
    "metrics are null, never estimated.",
    "MVFG per-second stats are open-loop 1 s windows from the host log; they "
    "describe presented output, not internal generated-buffer image quality.",
    "drain-stats/frame-times parsing mirrors tools/bench.py (hot intervals use "
    "fps >= 30 with fallback to all intervals), so numbers should match bench.py.",
]


class FrameMetricsError(Exception):
    """Expected user-facing error (bad input, missing dependency, etc.)."""


# ---------------------------------------------------------------------------
# Optional dependencies
# ---------------------------------------------------------------------------
def _load_pil():
    try:
        from PIL import Image, ImageChops, ImageStat
    except Exception as exc:  # ImportError or broken install
        raise FrameMetricsError(
            "Pillow (PIL) is required for image metrics. Install it with: "
            "python -m pip install pillow"
        ) from exc
    return Image, ImageChops, ImageStat


def _load_numpy():
    try:
        import numpy as np
        return np
    except Exception:
        return None


_NP = _load_numpy()


def _resolve_backend(backend: str) -> str:
    if backend == "auto":
        return "numpy" if _NP is not None else "pillow"
    if backend == "numpy":
        if _NP is None:
            raise FrameMetricsError(
                "--backend numpy requested but numpy is not installed; use "
                "--backend auto or --backend pillow"
            )
        return "numpy"
    if backend == "pillow":
        return "pillow"
    raise FrameMetricsError(
        f"invalid --backend {backend!r} (expected auto, numpy or pillow)"
    )


# ---------------------------------------------------------------------------
# Small numeric helpers
# ---------------------------------------------------------------------------
def _round(value, digits=6):
    if value is None:
        return None
    return round(float(value), digits)


def _hist_mean(hist, total):
    if total <= 0:
        return None
    return sum(i * count for i, count in enumerate(hist)) / float(total)


def _hist_moments(hist, total):
    """Return (mean, population stddev) from a 0..255 histogram."""
    if total <= 0:
        return None, None
    s = sum(i * count for i, count in enumerate(hist))
    s2 = sum(i * i * count for i, count in enumerate(hist))
    mean = s / float(total)
    var = max(0.0, s2 / float(total) - mean * mean)
    return mean, math.sqrt(var)


def _percentile_from_hist(hist, total, pct):
    """Nearest-rank percentile from a 0..255 histogram."""
    if total <= 0:
        return None
    target = (float(pct) / 100.0) * total
    cumulative = 0
    for value, count in enumerate(hist):
        cumulative += count
        if cumulative >= target:
            return value
    return 255


def _percentile_sorted(values, pct):
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = max(1, int(math.ceil((float(pct) / 100.0) * len(ordered))))
    return ordered[min(len(ordered) - 1, rank - 1)]


def _robust_threshold(values, k=DEFAULT_FLICKER_K,
                      rel_factor=DEFAULT_FLICKER_REL_FACTOR, floor=0.0):
    if len(values) < 3:
        return None
    med = statistics.median(values)
    mad = statistics.median([abs(v - med) for v in values])
    threshold = max(med + k * 1.4826 * mad, med * rel_factor, floor)
    return {"median": _round(med, 6), "mad": _round(mad, 6),
            "threshold": _round(threshold, 6)}


def _natural_key(text: str):
    return [int(part) if part.isdigit() else part.lower()
            for part in re.split(r"(\d+)", text)]


# ---------------------------------------------------------------------------
# Replay fixture handling
# ---------------------------------------------------------------------------
def expected_replay_text() -> str:
    return "\n".join(HOLD_SKIP_REPLAY_LINES) + "\n"


def replay_sha256() -> str:
    return hashlib.sha256(expected_replay_text().encode("ascii")).hexdigest()


def lint_replay_text(text: str) -> dict:
    """Validate replay format/timing and summarize Cross hold windows."""
    raw_lines = [line.strip() for line in text.replace("\r\n", "\n").split("\n")]
    lines = [line for line in raw_lines if line]
    errors = []
    if not lines:
        raise FrameMetricsError("replay is empty")
    entries = []
    prev_time = None
    for number, line in enumerate(lines, 1):
        if not REPLAY_FORMAT_RE.match(line):
            errors.append(f"line {number}: expected '<time> <buttons> 128 128 128 128 0 0'")
            continue
        parts = line.split()
        try:
            t = float(parts[0])
        except ValueError:
            errors.append(f"line {number}: invalid time")
            continue
        if prev_time is not None and t <= prev_time:
            errors.append(f"line {number}: time {t:g} is not strictly increasing")
        prev_time = t
        entries.append((t, parts[1], line))
    if errors:
        raise FrameMetricsError("invalid replay: " + "; ".join(errors[:5]))
    holds = []
    i = 0
    while i < len(entries):
        t, buttons, _ = entries[i]
        if buttons == "4000":
            start = t
            j = i + 1
            while j < len(entries) and entries[j][1] == "4000":
                j += 1
            if j < len(entries):
                end = entries[j][0]
                holds.append({"start": round(start, 3), "end": round(end, 3),
                              "duration": round(end - start, 3),
                              "buttons": "4000"})
                i = j
                continue
            holds.append({"start": round(start, 3), "end": None,
                          "duration": None, "buttons": "4000"})
            break
        i += 1
    final = entries[-1]
    return {
        "line_count": len(lines),
        "first_time": round(entries[0][0], 3),
        "last_time": round(final[0], 3),
        "final_buttons": final[1],
        "final_line_ok": final[1] == "0",
        "button_tokens": sorted({buttons for _, buttons, _ in entries}),
        "cross_holds": holds,
        "max_hold_duration": max((h["duration"] or 0.0 for h in holds), default=0.0),
        "sha256": hashlib.sha256(("\n".join(lines) + "\n").encode("ascii")).hexdigest(),
    }


def replay_report(path: str | None = None) -> dict:
    expected = expected_replay_text()
    info = lint_replay_text(expected)
    info["expected_line_count"] = len(HOLD_SKIP_REPLAY_LINES)
    info["expected_sha256"] = replay_sha256()
    info["matches_expected"] = None
    if path is not None:
        p = Path(path)
        if not p.is_file():
            raise FrameMetricsError(f"replay file not found: {p.name}")
        actual = p.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
        info["matches_expected"] = actual == expected
        info["input_line_count"] = len([ln for ln in actual.split("\n") if ln.strip()])
    return info


# ---------------------------------------------------------------------------
# Image discovery / loading
# ---------------------------------------------------------------------------
def discover_images(spec: str):
    """Return ordered list of (Path, display_name) for a file, dir or glob."""
    raw = str(spec)
    path = Path(raw)
    if path.exists():
        if path.is_file():
            if path.suffix.lower() not in IMAGE_SUFFIXES:
                raise FrameMetricsError(
                    f"unsupported image extension: {path.suffix or '(none)'}; "
                    "allowed: " + ", ".join(sorted(IMAGE_SUFFIXES))
                )
            return [(path, path.name)]
        if path.is_dir():
            direct = sorted(
                (c for c in path.iterdir()
                 if c.is_file() and not c.is_symlink()
                 and c.suffix.lower() in IMAGE_SUFFIXES),
                key=lambda c: _natural_key(c.name),
            )
            if direct:
                return [(c, c.name) for c in direct]
            recursive = sorted(
                (c for c in path.rglob("*")
                 if c.is_file() and not c.is_symlink()
                 and c.suffix.lower() in IMAGE_SUFFIXES
                 and ".git" not in c.parts),
                key=lambda c: _natural_key(c.relative_to(path).as_posix()),
            )
            if recursive:
                return [(c, c.relative_to(path).as_posix()) for c in recursive]
            raise FrameMetricsError(f"no images found in directory: {path.name}")
    if any(ch in raw for ch in "*?["):
        matched = glob.glob(raw, recursive=True)
        files = sorted(
            {Path(m) for m in matched
             if Path(m).is_file() and not Path(m).is_symlink()
             and Path(m).suffix.lower() in IMAGE_SUFFIXES},
            key=lambda p: _natural_key(p.as_posix()),
        )
        if files:
            counts = {}
            for f in files:
                counts[f.name] = counts.get(f.name, 0) + 1
            items = []
            for f in files:
                display = f.name
                if counts.get(f.name, 0) > 1:
                    display = f.parent.name + "/" + f.name
                items.append((f, display))
            return items
        raise FrameMetricsError("no images matched the given glob pattern")
    raise FrameMetricsError(f"input path not found: {path.name}")


def _open_rgb(path: Path):
    Image, _, _ = _load_pil()
    if not path.is_file():
        raise FrameMetricsError(f"image not found: {path.name}")
    try:
        with Image.open(path) as im:
            im.load()
            if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
                rgba = im.convert("RGBA")
                flat = Image.new("RGB", rgba.size, (0, 0, 0))
                flat.paste(rgba, mask=rgba.getchannel("A"))
                return flat
            return im.convert("RGB")
    except FrameMetricsError:
        raise
    except Exception as exc:
        raise FrameMetricsError(f"could not read image {path.name}: {exc}") from exc


class LoadedFrame:
    """Pillow images + optional numpy arrays for one RGB frame."""

    def __init__(self, path: Path, backend: str):
        self.path = Path(path)
        self.backend = backend
        self.rgb = _open_rgb(self.path)
        self.width, self.height = self.rgb.size
        self.luma_img = self.rgb.convert("L")
        ycbcr = self.rgb.convert("YCbCr")
        self.cb_img = ycbcr.getchannel(1)
        self.cr_img = ycbcr.getchannel(2)
        self.sat_img = self.rgb.convert("HSV").getchannel(1)
        self._stats = None
        self._edge = None
        self._rgb_arr = None
        self._luma_arr = None
        self._cb_arr = None
        self._cr_arr = None
        if backend == "numpy":
            if _NP is None:
                raise FrameMetricsError("numpy backend unavailable")
            self._rgb_arr = _NP.asarray(self.rgb, dtype=_NP.uint8)
            self._luma_arr = _NP.asarray(self.luma_img, dtype=_NP.uint8)
            self._cb_arr = _NP.asarray(self.cb_img, dtype=_NP.uint8)
            self._cr_arr = _NP.asarray(self.cr_img, dtype=_NP.uint8)


def _empty_series():
    return {"median": None, "mean": None, "min": None, "max": None, "latest": None}


def _series(values):
    vals = [float(v) for v in values if v is not None]
    if not vals:
        return _empty_series()
    return {
        "median": _round(statistics.median(vals), 4),
        "mean": _round(statistics.mean(vals), 4),
        "min": _round(min(vals), 4),
        "max": _round(max(vals), 4),
        "latest": _round(vals[-1], 4),
    }


def frame_stats(frame: LoadedFrame) -> dict:
    if frame._stats is not None:
        return frame._stats
    total = frame.width * frame.height
    luma_hist = frame.luma_img.histogram()
    l_mean, l_std = _hist_moments(luma_hist, total)
    luma = {
        "mean": _round(l_mean, 4),
        "mean_normalized": _round(l_mean / 255.0, 6),
        "std": _round(l_std, 4),
        "std_normalized": _round(l_std / 255.0, 6),
    }
    for pct in (1, 5, 50, 95, 99):
        luma[f"p{pct:02d}"] = _percentile_from_hist(luma_hist, total, pct)
    rgb_means = []
    for channel_img in frame.rgb.split():
        mean, _std = _hist_moments(channel_img.histogram(), total)
        rgb_means.append(mean)
    cb_mean, cb_std = _hist_moments(frame.cb_img.histogram(), total)
    cr_mean, cr_std = _hist_moments(frame.cr_img.histogram(), total)
    sat_mean, _sat_std = _hist_moments(frame.sat_img.histogram(), total)
    stats = {
        "luma": luma,
        "rgb": {
            "r_mean": _round(rgb_means[0], 4),
            "g_mean": _round(rgb_means[1], 4),
            "b_mean": _round(rgb_means[2], 4),
            "warm_r_minus_b_normalized": _round((rgb_means[0] - rgb_means[2]) / 255.0, 6),
        },
        "chroma": {
            "saturation_mean": _round(sat_mean / 255.0, 6),
            "chroma_std": _round(math.sqrt(cb_std * cb_std + cr_std * cr_std) / 255.0, 6),
            "cb_mean": _round(cb_mean, 4),
            "cr_mean": _round(cr_mean, 4),
        },
    }
    frame._stats = stats
    return stats


# ---------------------------------------------------------------------------
# Pixel difference, edge, ghosting, HUD metrics
# ---------------------------------------------------------------------------
def _pair_diff_stats(ref: LoadedFrame, cur: LoadedFrame, pixel_delta: int) -> dict:
    total = ref.width * ref.height
    if total <= 0:
        raise FrameMetricsError("image has zero pixels")
    if ref.backend == "numpy":
        np = _NP
        d = np.abs(cur._rgb_arr.astype(np.int16) - ref._rgb_arr.astype(np.int16))
        mean_abs = float(d.mean())
        changed = int((d.max(axis=2) > pixel_delta).sum())
        dl = np.abs(cur._luma_arr.astype(np.int16) - ref._luma_arr.astype(np.int16))
        luma_mae = float(dl.mean())
        dcb = np.abs(cur._cb_arr.astype(np.int16) - ref._cb_arr.astype(np.int16))
        dcr = np.abs(cur._cr_arr.astype(np.int16) - ref._cr_arr.astype(np.int16))
        chroma_mae = (float(dcb.mean()) + float(dcr.mean())) / 2.0
        chroma_changed = int((np.maximum(dcb, dcr) > pixel_delta).sum())
    else:
        _, ImageChops, ImageStat = _load_pil()
        diff = ImageChops.difference(ref.rgb, cur.rgb)
        mean_abs = float(sum(ImageStat.Stat(diff).mean) / 3.0)
        dr, dg, db = diff.split()
        max_delta = ImageChops.lighter(ImageChops.lighter(dr, dg), db)
        changed_mask = max_delta.point(
            lambda v: 255 if v > pixel_delta else 0, mode="L"
        )
        changed = int(changed_mask.histogram()[255])
        luma_diff = ImageChops.difference(ref.luma_img, cur.luma_img)
        luma_mae = _hist_mean(luma_diff.histogram(), total)
        dcb = ImageChops.difference(ref.cb_img, cur.cb_img)
        dcr = ImageChops.difference(ref.cr_img, cur.cr_img)
        chroma_mae = (_hist_mean(dcb.histogram(), total) +
                      _hist_mean(dcr.histogram(), total)) / 2.0
        chroma_max = ImageChops.lighter(dcb, dcr)
        chroma_mask = chroma_max.point(
            lambda v: 255 if v > pixel_delta else 0, mode="L"
        )
        chroma_changed = int(chroma_mask.histogram()[255])
    return {
        "mean_abs_diff": _round(mean_abs, 4),
        "mean_abs_diff_normalized": _round(mean_abs / 255.0, 6),
        "changed_pixels": changed,
        "total_pixels": total,
        "changed_pixel_ratio": _round(changed / float(total), 6),
        "luma_mae": _round(luma_mae, 4),
        "luma_mae_normalized": _round(luma_mae / 255.0, 6),
        "chroma_mae": _round(chroma_mae, 4),
        "chroma_mae_normalized": _round(chroma_mae / 255.0, 6),
        "chroma_changed_pixels": chroma_changed,
        "chroma_changed_ratio": _round(chroma_changed / float(total), 6),
    }


def _frame_edge(frame: LoadedFrame) -> dict:
    if frame._edge is not None:
        return frame._edge
    if frame.width < 2 or frame.height < 2:
        frame._edge = {"available": False, "reason": "image_too_small",
                       "sharpness": None}
        return frame._edge
    w, h = frame.width, frame.height
    interior = (w - 1) * (h - 1)
    if frame.backend == "numpy":
        np = _NP
        luma = frame._luma_arr
        base = luma[:-1, :-1].astype(np.int16)
        right = np.abs(luma[:-1, 1:].astype(np.int16) - base)
        down = np.abs(luma[1:, :-1].astype(np.int16) - base)
        edge = np.maximum(right, down).astype(np.uint8)
        frame._edge = {
            "available": True, "np": edge,
            "sharpness": float(edge.mean()),
            "interior_pixels": interior,
        }
    else:
        _, ImageChops, _ = _load_pil()
        base = frame.luma_img.crop((0, 0, w - 1, h - 1))
        right = frame.luma_img.crop((1, 0, w, h - 1))
        down = frame.luma_img.crop((0, 1, w - 1, h))
        edge = ImageChops.lighter(
            ImageChops.difference(base, right),
            ImageChops.difference(base, down),
        )
        frame._edge = {
            "available": True, "pil": edge,
            "sharpness": _hist_mean(edge.histogram(), interior),
            "interior_pixels": interior,
        }
    return frame._edge


def _edge_metrics(ref: LoadedFrame, cur: LoadedFrame) -> dict:
    re = _frame_edge(ref)
    ce = _frame_edge(cur)
    if not re["available"] or not ce["available"]:
        return {"reference_sharpness": None, "current_sharpness": None,
                "sharpness_ratio": None, "sharpness_delta": None,
                "reason": "image_too_small"}
    ref_s = float(re["sharpness"])
    cur_s = float(ce["sharpness"])
    ratio = (cur_s / ref_s) if ref_s > 0 else None
    return {
        "reference_sharpness": _round(ref_s, 4),
        "current_sharpness": _round(cur_s, 4),
        "sharpness_ratio": _round(ratio, 6),
        "sharpness_delta": _round(cur_s - ref_s, 4),
        "reason": None,
    }


def _ghosting_metrics(ref: LoadedFrame, cur: LoadedFrame,
                      edge_threshold: float, ghost_edge_fraction: float) -> dict:
    re = _frame_edge(ref)
    ce = _frame_edge(cur)
    base = {
        "available": False,
        "reason": None,
        "edge_threshold": edge_threshold,
        "ghost_edge_fraction": ghost_edge_fraction,
        "reference_edge_pixels": 0,
        "reference_edge_total": 0,
        "ghosting_ratio": None,
        "ghosting_edge_residual": None,
        "edge_retention": None,
    }
    if not re["available"] or not ce["available"]:
        base["reason"] = "image_too_small"
        return base
    w, h = ref.width, ref.height
    total_edge = (w - 1) * (h - 1)
    if ref.backend == "numpy":
        np = _NP
        ref_e = re["np"].astype(np.int16)
        cur_e = ce["np"].astype(np.int16)
        mask = ref_e.astype(np.float64) > float(edge_threshold)
        ref_count = int(mask.sum())
        base["reference_edge_pixels"] = ref_count
        base["reference_edge_total"] = total_edge
        if ref_count == 0:
            base["reason"] = "no_reference_edges_above_threshold"
            return base
        ref_vals = ref_e[mask].astype(np.float64)
        cur_vals = cur_e[mask].astype(np.float64)
        loss = float((cur_vals < ghost_edge_fraction * ref_vals).mean())
        luma_ref = ref._luma_arr[:-1, :-1].astype(np.int16)
        luma_cur = cur._luma_arr[:-1, :-1].astype(np.int16)
        luma_delta = np.abs(luma_cur - luma_ref).astype(np.float64)
        residual = float(luma_delta[mask].mean())
        ref_mean = float(ref_vals.mean())
        retention = float(cur_vals.mean() / ref_mean) if ref_mean > 0 else None
    else:
        _, ImageChops, _ = _load_pil()
        ref_e = re["pil"]
        cur_e = ce["pil"]
        mask = ref_e.point(
            lambda v: 255 if v > edge_threshold else 0, mode="L"
        )
        ref_count = int(mask.histogram()[255])
        base["reference_edge_pixels"] = ref_count
        base["reference_edge_total"] = total_edge
        if ref_count == 0:
            base["reason"] = "no_reference_edges_above_threshold"
            return base
        if abs(ghost_edge_fraction - 0.5) < 1e-12:
            scaled = cur_e.point(lambda v: min(255, v * 2), mode="L")
        elif ghost_edge_fraction > 0:
            scale = 1.0 / ghost_edge_fraction
            scaled = cur_e.point(
                lambda v: min(255, int(round(v * scale))), mode="L"
            )
        else:
            scaled = cur_e.point(lambda v: 255 if v > 0 else 0, mode="L")
        loss_image = ImageChops.subtract(ref_e, scaled)
        loss_mask = loss_image.point(
            lambda v: 255 if v > 0 else 0, mode="L"
        )
        both = ImageChops.darker(mask, loss_mask)
        loss = both.histogram()[255] / float(ref_count)
        luma_diff = ImageChops.difference(
            ref.luma_img.crop((0, 0, w - 1, h - 1)),
            cur.luma_img.crop((0, 0, w - 1, h - 1)),
        )
        masked_luma = ImageChops.multiply(luma_diff, mask)
        residual = (sum(i * c for i, c in enumerate(masked_luma.histogram()))
                    / float(ref_count))
        ref_masked = ImageChops.multiply(ref_e, mask)
        cur_masked = ImageChops.multiply(cur_e, mask)
        ref_mean = (sum(i * c for i, c in enumerate(ref_masked.histogram()))
                    / float(ref_count))
        cur_mean = (sum(i * c for i, c in enumerate(cur_masked.histogram()))
                    / float(ref_count))
        retention = (cur_mean / ref_mean) if ref_mean > 0 else None
    base.update({
        "available": True,
        "reason": None,
        "ghosting_ratio": _round(loss, 6),
        "ghosting_edge_residual": _round(residual, 4),
        "edge_retention": _round(retention, 6),
    })
    return base


def _parse_hud_crops(specs) -> list[tuple[str, tuple[float, float, float, float]]]:
    raw_specs = list(specs) if specs else list(DEFAULT_HUD_CROPS)
    parsed = []
    for spec in raw_specs:
        for part in str(spec).split(";"):
            part = part.strip()
            if not part:
                continue
            values = [v.strip() for v in part.split(",")]
            if len(values) != 4:
                raise FrameMetricsError(
                    f"--hud-crop expects 4 comma-separated fractions "
                    f"left,top,right,bottom (got {part!r})"
                )
            try:
                left, top, right, bottom = (float(v) for v in values)
            except ValueError as exc:
                raise FrameMetricsError(f"invalid --hud-crop values: {part!r}") from exc
            if not (0.0 <= left < right <= 1.0 and 0.0 <= top < bottom <= 1.0):
                raise FrameMetricsError(
                    "--hud-crop must satisfy 0 <= left < right <= 1 and "
                    f"0 <= top < bottom <= 1 (got {part!r})"
                )
            parsed.append((f"{left:g},{top:g},{right:g},{bottom:g}",
                           (left, top, right, bottom)))
    if not parsed:
        raise FrameMetricsError("--hud-crop produced no valid regions")
    return parsed


def _box_pixels(box, width: int, height: int):
    left, top, right, bottom = box
    x0 = max(0, min(width - 1, int(round(left * width))))
    y0 = max(0, min(height - 1, int(round(top * height))))
    x1 = max(1, min(width, int(round(right * width))))
    y1 = max(1, min(height, int(round(bottom * height))))
    if x1 <= x0 or y1 <= y0:
        raise FrameMetricsError(
            f"HUD crop {box} is empty for a {width}x{height} image"
        )
    return x0, y0, x1, y1


def _hud_metrics(ref: LoadedFrame, cur: LoadedFrame, crops, pixel_delta: int) -> dict:
    results = []
    for spec, box in crops:
        x0, y0, x1, y1 = _box_pixels(box, ref.width, ref.height)
        area = (x1 - x0) * (y1 - y0)
        if ref.backend == "numpy":
            np = _NP
            rd = ref._rgb_arr[y0:y1, x0:x1].astype(np.int16)
            cd = cur._rgb_arr[y0:y1, x0:x1].astype(np.int16)
            d = np.abs(cd - rd)
            mae = float(d.mean())
            changed = int((d.max(axis=2) > pixel_delta).sum())
        else:
            _, ImageChops, ImageStat = _load_pil()
            diff = ImageChops.difference(
                ref.rgb.crop((x0, y0, x1, y1)),
                cur.rgb.crop((x0, y0, x1, y1)),
            )
            mae = float(sum(ImageStat.Stat(diff).mean) / 3.0)
            dr, dg, db = diff.split()
            maxd = ImageChops.lighter(ImageChops.lighter(dr, dg), db)
            changed = int(maxd.point(
                lambda v: 255 if v > pixel_delta else 0, mode="L"
            ).histogram()[255])
        ref_luma, _ = _hist_moments(
            ref.luma_img.crop((x0, y0, x1, y1)).histogram(), area
        )
        cur_luma, _ = _hist_moments(
            cur.luma_img.crop((x0, y0, x1, y1)).histogram(), area
        )
        results.append({
            "crop": spec,
            "pixels": {"x0": x0, "y0": y0, "x1": x1, "y1": y1},
            "changed_pixels": changed,
            "changed_pixel_ratio": _round(changed / float(area), 6),
            "mean_abs_diff": _round(mae, 4),
            "mean_abs_diff_normalized": _round(mae / 255.0, 6),
            "luma_mean_reference_normalized": _round(ref_luma / 255.0, 6),
            "luma_mean_current_normalized": _round(cur_luma / 255.0, 6),
            "luma_mean_delta_normalized": _round((cur_luma - ref_luma) / 255.0, 6),
        })
    worst_changed = max((c["changed_pixel_ratio"] for c in results), default=None)
    worst_mae = max((c["mean_abs_diff"] for c in results), default=None)
    worst_norm = max((c["mean_abs_diff_normalized"] for c in results), default=None)
    return {
        "changed_pixel_ratio": _round(worst_changed, 6),
        "mean_abs_diff": _round(worst_mae, 4),
        "mean_abs_diff_normalized": _round(worst_norm, 6),
        "crops": results,
    }


def _compare_pair(ref: LoadedFrame, cur: LoadedFrame, pixel_delta: int,
                  edge_threshold: float, ghost_edge_fraction: float,
                  hud_crops) -> dict:
    if ref.width != cur.width or ref.height != cur.height:
        return {
            "skipped": True,
            "reason": "dimension_mismatch",
            "reference_size": {"width": ref.width, "height": ref.height},
            "current_size": {"width": cur.width, "height": cur.height},
        }
    ref_stats = frame_stats(ref)
    cur_stats = frame_stats(cur)
    diff = _pair_diff_stats(ref, cur, pixel_delta)
    ref_luma, cur_luma = ref_stats["luma"], cur_stats["luma"]
    ref_chroma, cur_chroma = ref_stats["chroma"], cur_stats["chroma"]
    luma_block = {
        "reference": ref_luma,
        "current": cur_luma,
        "mean_delta": _round(cur_luma["mean"] - ref_luma["mean"], 4),
        "mean_delta_normalized": _round(
            (cur_luma["mean"] - ref_luma["mean"]) / 255.0, 6
        ),
        "mean_delta_abs": _round(abs(cur_luma["mean"] - ref_luma["mean"]), 4),
        "std_delta": _round(cur_luma["std"] - ref_luma["std"], 4),
    }
    chroma_block = {
        "reference": ref_chroma,
        "current": cur_chroma,
        "saturation_mean_delta": _round(
            cur_chroma["saturation_mean"] - ref_chroma["saturation_mean"], 6
        ),
        "chroma_std_delta": _round(
            cur_chroma["chroma_std"] - ref_chroma["chroma_std"], 6
        ),
        "cb_mean_delta": _round(cur_chroma["cb_mean"] - ref_chroma["cb_mean"], 4),
        "cr_mean_delta": _round(cur_chroma["cr_mean"] - ref_chroma["cr_mean"], 4),
    }
    return {
        "skipped": False,
        "reason": None,
        "diff": {**diff, "pixel_delta": pixel_delta},
        "luma": luma_block,
        "chroma": chroma_block,
        "edge": _edge_metrics(ref, cur),
        "ghosting": _ghosting_metrics(
            ref, cur, edge_threshold, ghost_edge_fraction
        ),
        "hud": _hud_metrics(ref, cur, hud_crops, pixel_delta),
    }


# ---------------------------------------------------------------------------
# Sequence flicker metrics
# ---------------------------------------------------------------------------
def _sequence_flicker(items, backend: str, pixel_delta: int) -> dict:
    frame_count = len(items)
    base = {
        "frame_count": frame_count,
        "pair_count": 0,
        "skipped_pairs": 0,
        "median_luma_mae": None,
        "mean_luma_mae": None,
        "max_luma_mae": None,
        "p95_luma_mae": None,
        "max_changed_pixel_ratio": None,
        "median_changed_pixel_ratio": None,
        "flicker_spikes": {
            "enabled": False,
            "count": None,
            "reason": "requires at least 2 frames (consecutive pairs)",
        },
        "pairs": [],
        "skipped": [],
        "note": (
            "Temporal differences between consecutive files in natural order; "
            "motion/scene cuts appear here too. Capture close-spaced frames "
            "from the same scene for flicker checks."
        ),
    }
    if frame_count < 2:
        return base
    pairs = []
    skipped = []
    previous = None
    previous_display = None
    for path, display in items:
        current = LoadedFrame(path, backend)
        if previous is not None:
            if (previous.width != current.width or
                    previous.height != current.height):
                skipped.append({
                    "from": previous_display,
                    "to": display,
                    "reason": "dimension_mismatch",
                })
            else:
                d = _pair_diff_stats(previous, current, pixel_delta)
                pairs.append({
                    "from": previous_display,
                    "to": display,
                    "luma_mae": d["luma_mae"],
                    "luma_mae_normalized": d["luma_mae_normalized"],
                    "rgb_mae": d["mean_abs_diff"],
                    "rgb_mae_normalized": d["mean_abs_diff_normalized"],
                    "changed_pixel_ratio": d["changed_pixel_ratio"],
                })
        previous = current
        previous_display = display
    base["pairs"] = pairs
    base["skipped"] = skipped
    base["pair_count"] = len(pairs)
    base["skipped_pairs"] = len(skipped)
    if not pairs:
        base["flicker_spikes"]["reason"] = "no comparable consecutive pairs"
        return base
    luma_values = [p["luma_mae"] for p in pairs]
    changed_values = [p["changed_pixel_ratio"] for p in pairs]
    base.update({
        "median_luma_mae": _round(statistics.median(luma_values), 4),
        "mean_luma_mae": _round(statistics.mean(luma_values), 4),
        "max_luma_mae": _round(max(luma_values), 4),
        "p95_luma_mae": _round(_percentile_sorted(luma_values, 95), 4),
        "max_changed_pixel_ratio": _round(max(changed_values), 6),
        "median_changed_pixel_ratio": _round(statistics.median(changed_values), 6),
    })
    if len(pairs) < 3:
        base["flicker_spikes"]["reason"] = (
            "requires at least 3 consecutive comparable pairs"
        )
        return base
    luma_test = _robust_threshold(
        luma_values, k=DEFAULT_FLICKER_K,
        rel_factor=DEFAULT_FLICKER_REL_FACTOR,
        floor=DEFAULT_FLICKER_MIN_LUMA,
    )
    changed_test = _robust_threshold(
        changed_values, k=DEFAULT_FLICKER_K,
        rel_factor=DEFAULT_FLICKER_REL_FACTOR,
        floor=DEFAULT_FLICKER_MIN_CHANGED,
    )
    luma_spikes = [i for i, v in enumerate(luma_values)
                   if luma_test and v > luma_test["threshold"]]
    changed_spikes = [i for i, v in enumerate(changed_values)
                      if changed_test and v > changed_test["threshold"]]
    base["flicker_spikes"] = {
        "enabled": True,
        "reason": None,
        "luma_test": luma_test,
        "changed_pixel_ratio_test": changed_test,
        "luma_spike_pairs": luma_spikes,
        "changed_pixel_ratio_spike_pairs": changed_spikes,
        "count": len(set(luma_spikes) | set(changed_spikes)),
    }
    return base


# ---------------------------------------------------------------------------
# compare report
# ---------------------------------------------------------------------------
def _max_or_none(values):
    vals = [v for v in values if v is not None]
    return _round(max(vals), 6) if vals else None


def _mean_or_none(values):
    vals = [v for v in values if v is not None]
    return _round(statistics.mean(vals), 6) if vals else None


def _min_or_none(values):
    vals = [v for v in values if v is not None]
    return _round(min(vals), 6) if vals else None


def run_compare(reference_items, current_items, backend="auto",
                pixel_delta=DEFAULT_PIXEL_DELTA,
                edge_threshold=DEFAULT_EDGE_THRESHOLD,
                ghost_edge_fraction=DEFAULT_GHOST_EDGE_FRACTION,
                hud_crops=None) -> dict:
    if not reference_items:
        raise FrameMetricsError("reference input contains no images")
    if not current_items:
        raise FrameMetricsError("current input contains no images")
    if not (0 <= int(pixel_delta) <= 255):
        raise FrameMetricsError(
            f"--pixel-delta must be between 0 and 255 (got {pixel_delta})"
        )
    if not (0.0 <= float(edge_threshold) <= 255.0):
        raise FrameMetricsError(
            f"--edge-threshold must be between 0 and 255 (got {edge_threshold})"
        )
    if not (0.0 < float(ghost_edge_fraction) <= 1.0):
        raise FrameMetricsError(
            "--ghost-edge-fraction must be greater than 0 and <= 1 "
            f"(got {ghost_edge_fraction})"
        )
    pixel_delta = int(pixel_delta)
    edge_threshold = float(edge_threshold)
    ghost_edge_fraction = float(ghost_edge_fraction)
    crops = _parse_hud_crops(hud_crops)
    resolved_backend = _resolve_backend(backend)

    pair_count = min(len(reference_items), len(current_items))
    pairs = []
    for index in range(pair_count):
        ref_path, ref_display = reference_items[index]
        cur_path, cur_display = current_items[index]
        ref = LoadedFrame(ref_path, resolved_backend)
        cur = LoadedFrame(cur_path, resolved_backend)
        entry = {
            "reference": ref_display,
            "current": cur_display,
            "reference_size": {"width": ref.width, "height": ref.height},
            "current_size": {"width": cur.width, "height": cur.height},
        }
        entry.update(_compare_pair(
            ref, cur, pixel_delta, edge_threshold, ghost_edge_fraction, crops
        ))
        pairs.append(entry)
    compared = [p for p in pairs if not p.get("skipped")]
    skipped_pairs = [p for p in pairs if p.get("skipped")]

    def agg_values(getter):
        return [getter(p) for p in compared]

    luma_mean_deltas = agg_values(lambda p: p["luma"]["mean_delta"])
    luma_std_deltas = agg_values(lambda p: p["luma"]["std_delta"])
    sat_deltas = agg_values(lambda p: p["chroma"]["saturation_mean_delta"])
    chroma_std_deltas = agg_values(lambda p: p["chroma"]["chroma_std_delta"])
    aggregate = {
        "pair_count": len(pairs),
        "compared_pairs": len(compared),
        "skipped_pairs": len(skipped_pairs),
        "max_mean_abs_diff": _max_or_none(
            agg_values(lambda p: p["diff"]["mean_abs_diff"])
        ),
        "max_mean_abs_diff_normalized": _max_or_none(
            agg_values(lambda p: p["diff"]["mean_abs_diff_normalized"])
        ),
        "mean_mean_abs_diff_normalized": _mean_or_none(
            agg_values(lambda p: p["diff"]["mean_abs_diff_normalized"])
        ),
        "max_changed_pixel_ratio": _max_or_none(
            agg_values(lambda p: p["diff"]["changed_pixel_ratio"])
        ),
        "mean_changed_pixel_ratio": _mean_or_none(
            agg_values(lambda p: p["diff"]["changed_pixel_ratio"])
        ),
        "max_luma_mae": _max_or_none(agg_values(lambda p: p["diff"]["luma_mae"])),
        "max_luma_mae_normalized": _max_or_none(
            agg_values(lambda p: p["diff"]["luma_mae_normalized"])
        ),
        "max_chroma_mae": _max_or_none(
            agg_values(lambda p: p["diff"]["chroma_mae"])
        ),
        "max_chroma_mae_normalized": _max_or_none(
            agg_values(lambda p: p["diff"]["chroma_mae_normalized"])
        ),
        "max_chroma_changed_ratio": _max_or_none(
            agg_values(lambda p: p["diff"]["chroma_changed_ratio"])
        ),
        "min_edge_sharpness_ratio": _min_or_none(
            agg_values(lambda p: p["edge"]["sharpness_ratio"])
        ),
        "mean_edge_sharpness_ratio": _mean_or_none(
            agg_values(lambda p: p["edge"]["sharpness_ratio"])
        ),
        "max_ghosting_ratio": _max_or_none(
            agg_values(lambda p: p["ghosting"]["ghosting_ratio"])
        ),
        "max_ghosting_edge_residual": _max_or_none(
            agg_values(lambda p: p["ghosting"]["ghosting_edge_residual"])
        ),
        "max_hud_changed_pixel_ratio": _max_or_none(
            agg_values(lambda p: p["hud"]["changed_pixel_ratio"])
        ),
        "max_hud_mean_abs_diff": _max_or_none(
            agg_values(lambda p: p["hud"]["mean_abs_diff"])
        ),
        "max_hud_mean_abs_diff_normalized": _max_or_none(
            agg_values(lambda p: p["hud"]["mean_abs_diff_normalized"])
        ),
        "max_luma_mean_delta_abs": _max_or_none(abs(v) for v in luma_mean_deltas),
        "max_luma_std_delta_abs": _max_or_none(abs(v) for v in luma_std_deltas),
        "max_saturation_mean_delta_abs": _max_or_none(abs(v) for v in sat_deltas),
        "max_chroma_std_delta_abs": _max_or_none(abs(v) for v in chroma_std_deltas),
        "unmatched_reference": [d for _p, d in reference_items[pair_count:]],
        "unmatched_current": [d for _p, d in current_items[pair_count:]],
        "dimension_mismatch_pairs": [
            {"reference": p.get("reference"), "current": p.get("current"),
             "reason": p.get("reason")}
            for p in skipped_pairs
        ],
    }
    ref_flicker = _sequence_flicker(reference_items, resolved_backend, pixel_delta)
    cur_flicker = _sequence_flicker(current_items, resolved_backend, pixel_delta)
    flicker_comparison = {
        "max_luma_mae_delta": (
            _round(cur_flicker["max_luma_mae"] - ref_flicker["max_luma_mae"], 4)
            if cur_flicker["max_luma_mae"] is not None
            and ref_flicker["max_luma_mae"] is not None else None
        ),
        "max_luma_mae_ratio": (
            _round(cur_flicker["max_luma_mae"] / ref_flicker["max_luma_mae"], 6)
            if cur_flicker["max_luma_mae"] is not None
            and ref_flicker["max_luma_mae"] not in (None, 0) else None
        ),
        "max_changed_pixel_ratio_delta": (
            _round(cur_flicker["max_changed_pixel_ratio"]
                   - ref_flicker["max_changed_pixel_ratio"], 6)
            if cur_flicker["max_changed_pixel_ratio"] is not None
            and ref_flicker["max_changed_pixel_ratio"] is not None else None
        ),
        "median_luma_mae_delta": (
            _round(cur_flicker["median_luma_mae"]
                   - ref_flicker["median_luma_mae"], 4)
            if cur_flicker["median_luma_mae"] is not None
            and ref_flicker["median_luma_mae"] is not None else None
        ),
    }
    report = {
        "schema": SCHEMA,
        "tool": TOOL_NAME,
        "mode": "compare",
        "definitive": False,
        "inputs": {
            "reference": [{"file": d} for _p, d in reference_items],
            "current": [{"file": d} for _p, d in current_items],
            "reference_count": len(reference_items),
            "current_count": len(current_items),
        },
        "options": {
            "backend": resolved_backend,
            "pixel_delta": pixel_delta,
            "edge_threshold": edge_threshold,
            "ghost_edge_fraction": ghost_edge_fraction,
            "hud_crops": [spec for spec, _box in crops],
        },
        "pairs": pairs,
        "aggregate": aggregate,
        "sequence": {
            "reference": ref_flicker,
            "current": cur_flicker,
            "comparison": flicker_comparison,
        },
        "limitations": IMAGE_LIMITATIONS,
    }
    return report


def compare_inputs(reference_spec: str, current_spec: str, **options) -> dict:
    reference_items = discover_images(reference_spec)
    current_items = discover_images(current_spec)
    return run_compare(reference_items, current_items, **options)


# ---------------------------------------------------------------------------
# Log parsing (MVFG + drain-stats/bench.py)
# ---------------------------------------------------------------------------
DRAIN_RE = re.compile(
    r"frames=(\d+)\s+\(([\d.]+)/s\)\s+presents=(\d+)"
    r".*?gpu-busy n=\d+ [\d.]+ms \(([\d.]+)ms/frame\)"
    r".*?gpu-gap n=\d+ [\d.]+ms \(([\d.]+)ms/frame\)"
)
DRAIN_DURATION_RE = re.compile(r"^drain-stats:\s*([\d.]+)s")
FRAME_RE = re.compile(
    r"p50=(\d+)ms\s+p95=(\d+)ms(?:\s+p99=(\d+)ms)?(?:\s+max=(\d+)ms)?"
)
FRAME_SLOW_RE = re.compile(r">=25ms=(\d+)\s+of\s+(\d+)\s+\(([\d.]+)%\)")
FRAME_GAME_TIME_RE = re.compile(r"game-time<=(\d+)%")
ERROR_RE = re.compile(
    r"\b(error|fatal)\b|materializ\w*[\s_-]*fail|fail\w*\s+to\s+materializ",
    re.IGNORECASE,
)
WARNING_RE = re.compile(r"\bwarn(?:ing)?\b", re.IGNORECASE)
MVFG_STATS_RE = re.compile(
    r"^MVFG:\s*(?P<render_w>\d+)x(?P<render_h>\d+)\s+render\s*->\s*"
    r"(?P<out_w>\d+)x(?P<out_h>\d+)\s+out,\s*mode\s+(?P<mode>\d+x):\s*"
    r"(?P<real_frames>\d+)\s+real\s+(?P<gen_frames>\d+)\s+generated\s+"
    r"(?P<presented>\d+)\s+presented\s+(?P<resets>\d+)\s+resets\s+"
    r"(?P<dropped>\d+)\s+dropped\s*\|\s*shown\s+(?P<shown_fps>[\d.]+)\s+fps"
    r"\s*\(real\s+(?P<real_fps>[\d.]+)\s*\+\s*gen\s+(?P<gen_fps>[\d.]+)\)"
    r"\s*(?P<pace>paced|unpaced)?\s*\|\s*gaps\s+ms:\s*(?P<gaps>.*)$"
)
MVFG_GAP_SHOWN_RE = re.compile(
    r"shown\s+([\d.]+)\s*\(dev\s+([\d.]+),\s*([\d.]+)-([\d.]+),"
    r"\s*<12ms\s+(\d+),\s*>25ms\s+(\d+)\)"
)
MVFG_GAP_REAL_RE = re.compile(r"\breal\s+([\d.]+)\s*\(dev\s+([\d.]+)\)")
MVFG_GAP_GEN_RE = re.compile(r"\bgen\s+([\d.]+)\s*\(dev\s+([\d.]+)\)")
MVFG_GAP_GEN_REAL_RE = re.compile(r"gen->real\s+([\d.]+)")
MVFG_GAP_REAL_GEN_RE = re.compile(r"real->gen\s+([\d.]+)")
MVFG_GAP_PAUSES_RE = re.compile(r"\bpauses\s+(\d+)")
ERROR_LINE_LIMIT = 20


def _parse_mvfg_gaps(gaps_text: str) -> dict:
    out = {
        "shown_mean": None, "shown_dev": None, "shown_min": None,
        "shown_max": None, "short_lt12ms": None, "long_gt25ms": None,
        "real_mean": None, "real_dev": None,
        "gen_mean": None, "gen_dev": None,
        "gen_to_real": None, "real_to_gen": None, "pauses": None,
    }
    m = MVFG_GAP_SHOWN_RE.search(gaps_text)
    if m:
        out.update({
            "shown_mean": float(m.group(1)),
            "shown_dev": float(m.group(2)),
            "shown_min": float(m.group(3)),
            "shown_max": float(m.group(4)),
            "short_lt12ms": int(m.group(5)),
            "long_gt25ms": int(m.group(6)),
        })
    m = MVFG_GAP_REAL_RE.search(gaps_text)
    if m:
        out["real_mean"] = float(m.group(1))
        out["real_dev"] = float(m.group(2))
    m = MVFG_GAP_GEN_RE.search(gaps_text)
    if m:
        out["gen_mean"] = float(m.group(1))
        out["gen_dev"] = float(m.group(2))
    m = MVFG_GAP_GEN_REAL_RE.search(gaps_text)
    if m:
        out["gen_to_real"] = float(m.group(1))
    m = MVFG_GAP_REAL_GEN_RE.search(gaps_text)
    if m:
        out["real_to_gen"] = float(m.group(1))
    m = MVFG_GAP_PAUSES_RE.search(gaps_text)
    if m:
        out["pauses"] = int(m.group(1))
    return out


def _parse_mvfg_stats_line(line: str):
    match = MVFG_STATS_RE.match(line)
    if not match:
        return None
    gaps = _parse_mvfg_gaps(match.group("gaps"))
    return {
        "render": [int(match.group("render_w")), int(match.group("render_h"))],
        "out": [int(match.group("out_w")), int(match.group("out_h"))],
        "mode": match.group("mode"),
        "real_frames": int(match.group("real_frames")),
        "generated_frames": int(match.group("gen_frames")),
        "presented": int(match.group("presented")),
        "resets": int(match.group("resets")),
        "dropped": int(match.group("dropped")),
        "shown_fps": float(match.group("shown_fps")),
        "real_fps": float(match.group("real_fps")),
        "gen_fps": float(match.group("gen_fps")),
        "total_fps": float(match.group("shown_fps")),
        "pace": match.group("pace"),
        "gaps": gaps,
    }


def _parse_drain_rows(lines: list[str]) -> list[dict]:
    rows = []
    for index, raw_line in enumerate(lines):
        line = raw_line.rstrip("\r\n")
        if not line.startswith("drain-stats"):
            continue
        match = DRAIN_RE.search(line)
        if not match:
            continue
        duration_match = DRAIN_DURATION_RE.match(line)
        duration = float(duration_match.group(1)) if duration_match else None
        nxt = lines[index + 1] if index + 1 < len(lines) else ""
        frame = FRAME_RE.search(nxt)
        p50 = p95 = p99 = max_ms = None
        slow_count = slow_total = slow_pct = game_time = None
        if frame:
            p50 = int(frame.group(1))
            p95 = int(frame.group(2))
            p99 = int(frame.group(3)) if frame.group(3) is not None else None
            max_ms = int(frame.group(4)) if frame.group(4) is not None else None
            slow = FRAME_SLOW_RE.search(nxt)
            if slow:
                slow_count = int(slow.group(1))
                slow_total = int(slow.group(2))
                slow_pct = float(slow.group(3))
            gt = FRAME_GAME_TIME_RE.search(nxt)
            if gt:
                game_time = int(gt.group(1))
        rows.append({
            "interval": len(rows) + 1,
            "duration_s": duration,
            "frames": int(match.group(1)),
            "fps": float(match.group(2)),
            "presents": int(match.group(3)),
            "gpu_busy_ms": float(match.group(4)),
            "gpu_gap_ms": float(match.group(5)),
            "p50_ms": p50,
            "p95_ms": p95,
            "p99_ms": p99,
            "max_ms": max_ms,
            "slow_count": slow_count,
            "slow_total": slow_total,
            "slow_pct": slow_pct,
            "game_time_pct": game_time,
        })
    return rows


def _bench_summary(rows: list[dict]) -> dict:
    if not rows:
        return {
            "available": False,
            "intervals": 0,
            "hot_intervals": 0,
            "hot_fallback_all": None,
            "median_fps": None,
            "max_fps": None,
            "latest_fps": None,
            "all_median_fps": None,
            "busy_ms_median": None,
            "gap_ms_median": None,
            "p50_ms_median": None,
            "p95_ms_median": None,
            "game_time_pct_min": None,
            "note": "no drain-stats intervals found",
        }
    hot = [r for r in rows if r["fps"] >= HOT_FPS_THRESHOLD]
    fallback = not hot
    if fallback:
        hot = list(rows)
    hot_sorted = sorted(r["fps"] for r in hot)
    # bench.py uses sorted_fps[len(sorted_fps)//2] (upper median on even count).
    bench_median = hot_sorted[len(hot_sorted) // 2]
    all_vals = sorted(r["fps"] for r in rows)
    p50_vals = [r["p50_ms"] for r in rows if r["p50_ms"] is not None]
    p95_vals = [r["p95_ms"] for r in rows if r["p95_ms"] is not None]
    gt_vals = [r["game_time_pct"] for r in rows if r["game_time_pct"] is not None]
    return {
        "available": True,
        "intervals": len(rows),
        "hot_intervals": len(hot),
        "hot_fallback_all": fallback,
        "median_fps": _round(bench_median, 4),
        "max_fps": _round(max(hot_sorted), 4),
        "latest_fps": _round(rows[-1]["fps"], 4),
        "all_median_fps": _round(statistics.median(all_vals), 4),
        "busy_ms_median": _round(statistics.median(r["gpu_busy_ms"] for r in rows), 4),
        "gap_ms_median": _round(statistics.median(r["gpu_gap_ms"] for r in rows), 4),
        "p50_ms_median": _round(statistics.median(p50_vals), 4) if p50_vals else None,
        "p95_ms_median": _round(statistics.median(p95_vals), 4) if p95_vals else None,
        "game_time_pct_min": min(gt_vals) if gt_vals else None,
        "note": (
            "median_fps/max_fps mirror tools/bench.py hot intervals "
            "(fps >= 30; fallback to all intervals when none reach 30)."
        ),
    }


def parse_log_lines(lines: list[str], log_name: str = "") -> dict:
    windows = []
    unparsed_stats = []
    events = {
        "enabled": None,
        "disabled": None,
        "pacer": None,
        "context": None,
        "first_generated_before_real": [],
        "warnings": [],
        "failed": [],
    }
    mfg_line_count = 0
    errors = []
    warning_lines = []
    for index, raw_line in enumerate(lines):
        line = raw_line.rstrip("\r\n")
        line_no = index + 1
        if line.startswith("MVFG:"):
            mfg_line_count += 1
            if re.match(r"^MVFG:\s*on\b", line):
                if events["enabled"] is None:
                    events["enabled"] = line[:300]
            elif re.match(r"^MVFG:\s*off\b", line):
                if events["disabled"] is None:
                    events["disabled"] = line[:300]
            pacer_match = re.match(r"^MVFG:\s*present pacer\s+(on|off)\b", line)
            if pacer_match and events["pacer"] is None:
                events["pacer"] = pacer_match.group(1)
            if re.match(r"^MVFG:\s*context\b", line) and events["context"] is None:
                events["context"] = line[:300]
            if "BEFORE real frame" in line:
                if len(events["first_generated_before_real"]) < 10:
                    events["first_generated_before_real"].append({
                        "line": line_no, "text": line[:300]
                    })
            if re.match(r"^MVFG:\s*warning:", line):
                if len(events["warnings"]) < 50:
                    events["warnings"].append({"line": line_no, "text": line[:300]})
            if re.match(r"^MVFG:\s*(?:failed|no storage)", line):
                if len(events["failed"]) < 50:
                    events["failed"].append({"line": line_no, "text": line[:300]})
            stats = _parse_mvfg_stats_line(line)
            if stats is not None:
                stats["line"] = line_no
                windows.append(stats)
            elif (" render -> " in line and " shown " in line and " fps" in line
                  and "gaps ms:" in line):
                if len(unparsed_stats) < 20:
                    unparsed_stats.append({"line": line_no, "text": line[:300]})
        if ERROR_RE.search(line):
            if len(errors) < ERROR_LINE_LIMIT:
                errors.append({"line": line_no, "text": line[:300]})
        if WARNING_RE.search(line):
            if len(warning_lines) < ERROR_LINE_LIMIT:
                warning_lines.append({"line": line_no, "text": line[:300]})
    error_count = sum(1 for raw_line in lines if ERROR_RE.search(raw_line))
    warning_count = sum(1 for raw_line in lines if WARNING_RE.search(raw_line))
    drain_rows = _parse_drain_rows(lines)
    bench_summary = _bench_summary(drain_rows)
    if windows:
        shown_series = _series(w["shown_fps"] for w in windows)
        real_series = _series(w["real_fps"] for w in windows)
        gen_series = _series(w["gen_fps"] for w in windows)
        total_series = _series(w["total_fps"] for w in windows)

        def gap_total(key):
            values = [w["gaps"].get(key) for w in windows
                      if w["gaps"].get(key) is not None]
            return sum(values) if values else None

        short_total = gap_total("short_lt12ms")
        long_total = gap_total("long_gt25ms")
        gap_denom = ((short_total or 0) + (long_total or 0)
                     if short_total is not None or long_total is not None else None)
        long_ratio = (_round(long_total / float(gap_denom), 6)
                      if long_total is not None and gap_denom else None)
        short_ratio = (_round(short_total / float(gap_denom), 6)
                       if short_total is not None and gap_denom else None)
        gaps_ms = {
            "shown_mean_median": _round(statistics.median(
                [w["gaps"]["shown_mean"] for w in windows
                 if w["gaps"]["shown_mean"] is not None]
            ), 4) if any(w["gaps"]["shown_mean"] is not None for w in windows) else None,
            "shown_mean_latest": _round(windows[-1]["gaps"]["shown_mean"], 4)
            if windows[-1]["gaps"]["shown_mean"] is not None else None,
            "shown_min_latest": _round(windows[-1]["gaps"]["shown_min"], 4)
            if windows[-1]["gaps"]["shown_min"] is not None else None,
            "shown_max_latest": _round(windows[-1]["gaps"]["shown_max"], 4)
            if windows[-1]["gaps"]["shown_max"] is not None else None,
            "shown_dev_median": _round(statistics.median(
                [w["gaps"]["shown_dev"] for w in windows
                 if w["gaps"]["shown_dev"] is not None]
            ), 4) if any(w["gaps"]["shown_dev"] is not None for w in windows) else None,
            "short_lt12ms_total": short_total,
            "long_gt25ms_total": long_total,
            "short_gap_ratio": short_ratio,
            "long_gap_ratio": long_ratio,
            "pauses_total": gap_total("pauses"),
            "real_mean_median": _round(statistics.median(
                [w["gaps"]["real_mean"] for w in windows
                 if w["gaps"]["real_mean"] is not None]
            ), 4) if any(w["gaps"]["real_mean"] is not None for w in windows) else None,
            "gen_mean_median": _round(statistics.median(
                [w["gaps"]["gen_mean"] for w in windows
                 if w["gaps"]["gen_mean"] is not None]
            ), 4) if any(w["gaps"]["gen_mean"] is not None for w in windows) else None,
            "gen_to_real_median": _round(statistics.median(
                [w["gaps"]["gen_to_real"] for w in windows
                 if w["gaps"]["gen_to_real"] is not None]
            ), 4) if any(w["gaps"]["gen_to_real"] is not None for w in windows) else None,
            "real_to_gen_median": _round(statistics.median(
                [w["gaps"]["real_to_gen"] for w in windows
                 if w["gaps"]["real_to_gen"] is not None]
            ), 4) if any(w["gaps"]["real_to_gen"] is not None for w in windows) else None,
        }
        mvfg = {
            "available": True,
            "window_count": len(windows),
            "mode": windows[-1]["mode"],
            "render": windows[-1]["render"],
            "out": windows[-1]["out"],
            "pace_counts": {
                "paced": sum(1 for w in windows if w["pace"] == "paced"),
                "unpaced": sum(1 for w in windows if w["pace"] == "unpaced"),
            },
            "fps": {
                "shown": shown_series,
                "real": real_series,
                "gen": gen_series,
                "total": total_series,
            },
            "gaps_ms": gaps_ms,
            "frames": {
                "real_total": sum(w["real_frames"] for w in windows),
                "generated_total": sum(w["generated_frames"] for w in windows),
                "presented_total": sum(w["presented"] for w in windows),
                "resets_total": sum(w["resets"] for w in windows),
                "dropped_total": sum(w["dropped"] for w in windows),
            },
            "failed_count": len(events["failed"]),
            "unparsed_stats_count": len(unparsed_stats),
            "events": events,
            "unparsed_stats": unparsed_stats,
            "windows": windows,
            "note": (
                "total_fps is the log's measured shown presentation rate "
                "(real + generated presents); gaps are measured between "
                "successful presents. Per-second rows are raw log windows "
                "aggregated here (median/mean/min/max/latest)."
            ),
        }
    else:
        mvfg = {
            "available": False,
            "window_count": 0,
            "mode": None,
            "render": None,
            "out": None,
            "pace_counts": {"paced": 0, "unpaced": 0},
            "fps": {
                "shown": _empty_series(), "real": _empty_series(),
                "gen": _empty_series(), "total": _empty_series(),
            },
            "gaps_ms": {
                "shown_mean_median": None, "shown_mean_latest": None,
                "shown_min_latest": None, "shown_max_latest": None,
                "shown_dev_median": None, "short_lt12ms_total": None,
                "long_gt25ms_total": None, "short_gap_ratio": None,
                "long_gap_ratio": None, "pauses_total": None,
                "real_mean_median": None, "gen_mean_median": None,
                "gen_to_real_median": None, "real_to_gen_median": None,
            },
            "frames": {
                "real_total": None, "generated_total": None,
                "presented_total": None, "resets_total": None,
                "dropped_total": None,
            },
            "failed_count": len(events["failed"]),
            "unparsed_stats_count": len(unparsed_stats),
            "events": events,
            "unparsed_stats": unparsed_stats,
            "windows": [],
            "note": "no MVFG per-second stats lines found; metrics are null",
        }
    return {
        "schema": SCHEMA,
        "tool": TOOL_NAME,
        "mode": "log",
        "log_name": log_name,
        "line_count": len(lines),
        "mvfg_line_count": mfg_line_count,
        "mvfg": mvfg,
        "bench": {
            "rows": drain_rows,
            "summary": bench_summary,
            "note": (
                "drain-stats/frame-times parsing uses the same regex shapes as "
                "tools/bench.py; no values are invented for missing rows."
            ),
        },
        "errors": {
            "count": error_count,
            "shown_count": len(errors),
            "materialize_or_error_regex": ERROR_RE.pattern,
            "lines": errors,
        },
        "warnings": {
            "count": warning_count,
            "shown_count": len(warning_lines),
            "lines": warning_lines,
        },
        "limitations": LOG_LIMITATIONS,
    }


def parse_log_file(path: str) -> dict:
    p = Path(path)
    if not p.is_file():
        raise FrameMetricsError(f"log file not found: {p.name}")
    try:
        text = p.read_text(encoding="utf-8-sig", errors="replace")
    except OSError as exc:
        raise FrameMetricsError(f"could not read log file {p.name}: {exc}") from exc
    return parse_log_lines(text.splitlines(), log_name=p.name)


# ---------------------------------------------------------------------------
# Gate configs and evaluation
# ---------------------------------------------------------------------------
COMPARE_GATE_SPECS = {
    "max_mean_abs_diff": ("<=", ("aggregate", "max_mean_abs_diff")),
    "max_mean_abs_diff_normalized": ("<=", ("aggregate", "max_mean_abs_diff_normalized")),
    "max_changed_pixel_ratio": ("<=", ("aggregate", "max_changed_pixel_ratio")),
    "max_luma_mae": ("<=", ("aggregate", "max_luma_mae")),
    "max_luma_mae_normalized": ("<=", ("aggregate", "max_luma_mae_normalized")),
    "max_chroma_mae": ("<=", ("aggregate", "max_chroma_mae")),
    "max_chroma_mae_normalized": ("<=", ("aggregate", "max_chroma_mae_normalized")),
    "max_chroma_changed_ratio": ("<=", ("aggregate", "max_chroma_changed_ratio")),
    "min_edge_sharpness_ratio": (">=", ("aggregate", "min_edge_sharpness_ratio")),
    "max_ghosting_ratio": ("<=", ("aggregate", "max_ghosting_ratio")),
    "max_ghosting_edge_residual": ("<=", ("aggregate", "max_ghosting_edge_residual")),
    "max_hud_changed_pixel_ratio": ("<=", ("aggregate", "max_hud_changed_pixel_ratio")),
    "max_hud_mean_abs_diff": ("<=", ("aggregate", "max_hud_mean_abs_diff")),
    "max_hud_mean_abs_diff_normalized": (
        "<=", ("aggregate", "max_hud_mean_abs_diff_normalized")
    ),
    "max_luma_mean_delta_abs": ("<=", ("aggregate", "max_luma_mean_delta_abs")),
    "max_luma_std_delta_abs": ("<=", ("aggregate", "max_luma_std_delta_abs")),
    "max_saturation_mean_delta_abs": (
        "<=", ("aggregate", "max_saturation_mean_delta_abs")
    ),
    "max_chroma_std_delta_abs": ("<=", ("aggregate", "max_chroma_std_delta_abs")),
    "min_compared_pairs": (">=", ("aggregate", "compared_pairs")),
    "max_skipped_pairs": ("<=", ("aggregate", "skipped_pairs")),
    "max_flicker_luma_mae": ("<=", ("sequence", "current", "max_luma_mae")),
    "max_flicker_changed_pixel_ratio": (
        "<=", ("sequence", "current", "max_changed_pixel_ratio")
    ),
    "max_flicker_luma_mae_delta": (
        "<=", ("sequence", "comparison", "max_luma_mae_delta")
    ),
    "require_equal_counts": ("bool_true", ("aggregate", "unmatched_reference")),
}

LOG_GATE_SPECS = {
    "min_mvfg_windows": (">=", ("mvfg", "window_count")),
    "min_mvfg_shown_fps": (">=", ("mvfg", "fps", "shown", "median")),
    "min_mvfg_real_fps": (">=", ("mvfg", "fps", "real", "median")),
    "min_mvfg_gen_fps": (">=", ("mvfg", "fps", "gen", "median")),
    "min_mvfg_total_fps": (">=", ("mvfg", "fps", "total", "median")),
    "max_mvfg_long_gap_ratio": ("<=", ("mvfg", "gaps_ms", "long_gap_ratio")),
    "max_mvfg_long_gaps_total": ("<=", ("mvfg", "gaps_ms", "long_gt25ms_total")),
    "max_mvfg_dropped_total": ("<=", ("mvfg", "frames", "dropped_total")),
    "max_mvfg_resets_total": ("<=", ("mvfg", "frames", "resets_total")),
    "max_mvfg_failed_lines": ("<=", ("mvfg", "failed_count")),
    "max_mvfg_unparsed_stats_lines": ("<=", ("mvfg", "unparsed_stats_count")),
    "max_error_lines": ("<=", ("errors", "count")),
    "min_bench_intervals": (">=", ("bench", "summary", "intervals")),
    "min_bench_median_fps": (">=", ("bench", "summary", "median_fps")),
    "min_bench_max_fps": (">=", ("bench", "summary", "max_fps")),
    "max_bench_busy_ms": ("<=", ("bench", "summary", "busy_ms_median")),
    "max_bench_gap_ms": ("<=", ("bench", "summary", "gap_ms_median")),
    "max_bench_p95_ms": ("<=", ("bench", "summary", "p95_ms_median")),
    "min_bench_game_time_pct": (">=", ("bench", "summary", "game_time_pct_min")),
}


def _get_path(root, path):
    current = root
    for key in path:
        if isinstance(current, dict) and key in current:
            current = current[key]
        else:
            return None
    return current


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def load_gate_config(path: str) -> dict:
    p = Path(path)
    if not p.is_file():
        raise FrameMetricsError(f"gate config not found: {p.name}")
    try:
        config = json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        raise FrameMetricsError(f"could not parse gate config {p.name}: {exc}") from exc
    if not isinstance(config, dict):
        raise FrameMetricsError("gate config must be a JSON object")
    allowed_top = {"schema", "name", "description", "allow_unavailable",
                   "compare", "log"}
    # Accept a flat shorthand too: metrics keys may sit at the top level and
    # are routed to their compare/log section by name.
    flat_compare = {k: v for k, v in config.items() if k in COMPARE_GATE_SPECS}
    flat_log = {k: v for k, v in config.items() if k in LOG_GATE_SPECS}
    allowed_top |= set(flat_compare) | set(flat_log)
    unknown_top = sorted(set(config) - allowed_top)
    if unknown_top:
        raise FrameMetricsError(
            "unknown gate config key(s): " + ", ".join(unknown_top)
        )
    if flat_compare:
        section = config.setdefault("compare", {})
        if not isinstance(section, dict):
            raise FrameMetricsError("gate config 'compare' must be an object")
        for key, value in flat_compare.items():
            section.setdefault(key, value)
    if flat_log:
        section = config.setdefault("log", {})
        if not isinstance(section, dict):
            raise FrameMetricsError("gate config 'log' must be an object")
        for key, value in flat_log.items():
            section.setdefault(key, value)
    if "schema" in config and config["schema"] != 1:
        raise FrameMetricsError(
            f"unsupported gate config schema: {config['schema']!r} (expected 1)"
        )
    if "name" in config and not isinstance(config["name"], str):
        raise FrameMetricsError("gate config 'name' must be a string")
    if "allow_unavailable" in config and not isinstance(config["allow_unavailable"], bool):
        raise FrameMetricsError("gate config 'allow_unavailable' must be true/false")
    if "compare" in config and not isinstance(config["compare"], dict):
        raise FrameMetricsError("gate config 'compare' must be an object")
    if "log" in config and not isinstance(config["log"], dict):
        raise FrameMetricsError("gate config 'log' must be an object")
    for section, specs in (("compare", COMPARE_GATE_SPECS),
                           ("log", LOG_GATE_SPECS)):
        values = config.get(section, {})
        for key, value in values.items():
            if key not in specs:
                raise FrameMetricsError(
                    f"unknown {section} threshold {key!r}; allowed: "
                    + ", ".join(sorted(specs))
                )
            op = specs[key][0]
            if op == "bool_true":
                if not isinstance(value, bool):
                    raise FrameMetricsError(
                        f"{section} threshold {key!r} must be true/false"
                    )
            else:
                if not _is_number(value):
                    raise FrameMetricsError(
                        f"{section} threshold {key!r} must be a number"
                    )
    config["_path_name"] = p.name
    return config


def _evaluate_gate(config: dict, compare_report=None, log_report=None) -> dict:
    allow_unavailable = bool(config.get("allow_unavailable", False))
    checks = []
    failures = []

    def add_check(check_id, section, metric_path, op, threshold, value,
                  unavailable_override=False):
        rendered_path = ".".join(str(p) for p in metric_path)
        check = {
            "id": check_id,
            "section": section,
            "metric": rendered_path,
            "op": op,
            "threshold": threshold,
            "value": value,
            "status": "pass",
            "passed": True,
            "reason": None,
        }
        if op == "bool_true":
            check["value"] = bool(value)
            if value is True:
                check["expected"] = True
            else:
                check["status"] = "fail"
                check["passed"] = False
                check["reason"] = "condition_false"
        elif value is None:
            if allow_unavailable or unavailable_override:
                check["status"] = "unavailable_allowed"
                check["passed"] = True
                check["unavailable"] = True
                check["reason"] = "metric_unavailable_allowed"
            else:
                check["status"] = "unavailable"
                check["passed"] = False
                check["unavailable"] = True
                check["reason"] = "metric_unavailable"
        else:
            try:
                numeric = float(value)
                limit = float(threshold)
                ok = numeric >= limit if op == ">=" else numeric <= limit
            except (TypeError, ValueError):
                ok = False
                check["reason"] = "non_numeric_value"
            if ok:
                check["status"] = "pass"
                check["passed"] = True
            else:
                check["status"] = "fail"
                check["passed"] = False
                check["reason"] = check["reason"] or "threshold_exceeded"
        checks.append(check)
        if not check["passed"]:
            failures.append(check)

    compare_cfg = config.get("compare", {}) or {}
    log_cfg = config.get("log", {}) or {}
    if not compare_cfg and not log_cfg:
        raise FrameMetricsError("gate config has no compare or log thresholds")
    if compare_cfg:
        if compare_report is None:
            raise FrameMetricsError(
                "gate config has compare thresholds but no --report was provided"
            )
        if not isinstance(compare_report, dict) or compare_report.get("mode") != "compare":
            raise FrameMetricsError("--report is not a compare report")
        for key in sorted(compare_cfg):
            threshold = compare_cfg[key]
            op, path = COMPARE_GATE_SPECS[key]
            if key == "require_equal_counts":
                agg = compare_report.get("aggregate", {})
                value = (
                    not agg.get("unmatched_reference")
                    and not agg.get("unmatched_current")
                    and not agg.get("skipped_pairs")
                )
                add_check(f"compare.{key}", "compare", ("aggregate",
                          "equal_counts_and_no_skipped_pairs"), "bool_true",
                          threshold, value)
            else:
                value = _get_path(compare_report, path)
                add_check(f"compare.{key}", "compare", path, op, threshold, value)
    if log_cfg:
        if log_report is None:
            raise FrameMetricsError(
                "gate config has log thresholds but no --log/--log-report was provided"
            )
        if not isinstance(log_report, dict) or log_report.get("mode") != "log":
            raise FrameMetricsError("log report is not a log report")
        for key in sorted(log_cfg):
            threshold = log_cfg[key]
            op, path = LOG_GATE_SPECS[key]
            value = _get_path(log_report, path)
            add_check(f"log.{key}", "log", path, op, threshold, value)

    passed = not failures
    result = {
        "schema": SCHEMA,
        "tool": TOOL_NAME,
        "mode": "gate",
        "config_name": config.get("_path_name"),
        "config_name_declared": config.get("name"),
        "allow_unavailable": allow_unavailable,
        "passed": passed,
        "verdict": "pass" if passed else "fail",
        "check_count": len(checks),
        "passed_count": sum(1 for c in checks if c["passed"]),
        "failed_count": len(failures),
        "unavailable_count": sum(1 for c in checks if c.get("unavailable")),
        "checks": checks,
        "failures": failures,
        "inputs": {
            "compare_report": compare_report.get("mode") if compare_report else None,
            "log_report": log_report.get("mode") if log_report else None,
        },
        "note": (
            "Checks evaluate worst-case aggregate metrics; unavailable metrics "
            "fail the gate unless allow_unavailable is true."
        ),
    }
    return result


def run_gate(config_path: str, report_path: str | None,
             log_path: str | None, log_report_path: str | None) -> dict:
    config = load_gate_config(config_path)
    compare_report = None
    log_report = None
    if report_path:
        p = Path(report_path)
        if not p.is_file():
            raise FrameMetricsError(f"compare report not found: {p.name}")
        try:
            compare_report = json.loads(p.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            raise FrameMetricsError(
                f"could not parse compare report {p.name}: {exc}"
            ) from exc
    if log_path and log_report_path:
        raise FrameMetricsError("use either --log or --log-report, not both")
    if log_report_path:
        p = Path(log_report_path)
        if not p.is_file():
            raise FrameMetricsError(f"log report not found: {p.name}")
        try:
            log_report = json.loads(p.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            raise FrameMetricsError(
                f"could not parse log report {p.name}: {exc}"
            ) from exc
    elif log_path:
        p_log = Path(log_path)
        if p_log.suffix.lower() == ".json":
            try:
                candidate = json.loads(p_log.read_text(encoding="utf-8-sig"))
            except Exception as exc:
                raise FrameMetricsError(
                    f"could not parse log report {p_log.name}: {exc}"
                ) from exc
            if isinstance(candidate, dict) and candidate.get("mode") == "log":
                log_report = candidate
            else:
                raise FrameMetricsError(
                    f"--log JSON file {p_log.name} is not a frame_metrics log report"
                )
        else:
            log_report = parse_log_file(log_path)
    result = _evaluate_gate(config, compare_report, log_report)
    result["inputs"].update({
        "config_file": Path(config_path).name,
        "report_file": Path(report_path).name if report_path else None,
        "log_file": (Path(log_report_path).name if log_report_path
                     else Path(log_path).name if log_path else None),
    })
    return result


# ---------------------------------------------------------------------------
# Human / Markdown formatting
# ---------------------------------------------------------------------------
def _fmt(value, digits=4):
    if value is None:
        return "n/a"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def _md_escape(value) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def format_compare_text(report: dict) -> str:
    agg = report["aggregate"]
    seq = report["sequence"]
    comp = seq["comparison"]
    lines = [
        "frame_metrics compare (heuristic; definitive=false)",
        f"pairs: total={agg['pair_count']} compared={agg['compared_pairs']} "
        f"skipped={agg['skipped_pairs']} "
        f"unmatched_ref={len(agg['unmatched_reference'])} "
        f"unmatched_cur={len(agg['unmatched_current'])} "
        f"backend={report['options']['backend']}",
        f"diff: max_mean_abs_diff_norm={_fmt(agg['max_mean_abs_diff_normalized'], 6)} "
        f"max_changed_pixel_ratio={_fmt(agg['max_changed_pixel_ratio'], 6)}",
        f"luma/chroma: max_luma_mean_delta_abs={_fmt(agg['max_luma_mean_delta_abs'])} "
        f"max_chroma_mae_norm={_fmt(agg['max_chroma_mae_normalized'], 6)} "
        f"max_saturation_mean_delta_abs={_fmt(agg['max_saturation_mean_delta_abs'], 6)}",
        f"edge/ghost/hud: min_edge_sharpness_ratio={_fmt(agg['min_edge_sharpness_ratio'], 6)} "
        f"max_ghosting_ratio={_fmt(agg['max_ghosting_ratio'], 6)} "
        f"max_hud_changed_pixel_ratio={_fmt(agg['max_hud_changed_pixel_ratio'], 6)}",
        f"flicker: current_max_luma_mae={_fmt(seq['current']['max_luma_mae'])} "
        f"reference_max_luma_mae={_fmt(seq['reference']['max_luma_mae'])} "
        f"delta={_fmt(comp['max_luma_mae_delta'])}",
    ]
    if agg["unmatched_reference"]:
        lines.append("unmatched reference: " + ", ".join(agg["unmatched_reference"][:5]))
    if agg["unmatched_current"]:
        lines.append("unmatched current: " + ", ".join(agg["unmatched_current"][:5]))
    lines.append("note: image metrics are heuristics; inspect captures before acting.")
    return "\n".join(lines)


def format_log_text(report: dict) -> str:
    mvfg = report["mvfg"]
    bench = report["bench"]["summary"]
    lines = [f"frame_metrics log: {report['log_name'] or '(log)'} lines={report['line_count']}"]
    if not mvfg["available"]:
        lines.append("MVFG stats: unavailable (no per-second MVFG stats lines found)")
    else:
        fps = mvfg["fps"]
        gaps = mvfg["gaps_ms"]
        lines.extend([
            f"MVFG stats: windows={mvfg['window_count']} mode={mvfg['mode']} "
            f"render={mvfg['render'][0]}x{mvfg['render'][1]} "
            f"out={mvfg['out'][0]}x{mvfg['out'][1]}",
            f"MVFG fps median/latest: shown(total)={_fmt(fps['shown']['median'])}"
            f"/{_fmt(fps['shown']['latest'])} real={_fmt(fps['real']['median'])}"
            f"/{_fmt(fps['real']['latest'])} gen={_fmt(fps['gen']['median'])}"
            f"/{_fmt(fps['gen']['latest'])}",
            f"MVFG gaps ms: shown_mean_median={_fmt(gaps['shown_mean_median'])} "
            f"long_gt25ms={_fmt(gaps['long_gt25ms_total'])} "
            f"short_lt12ms={_fmt(gaps['short_lt12ms_total'])} "
            f"long_ratio={_fmt(gaps['long_gap_ratio'], 6)} "
            f"pauses={_fmt(gaps['pauses_total'])}",
            f"MVFG frames: real={mvfg['frames']['real_total']} "
            f"generated={mvfg['frames']['generated_total']} "
            f"presented={mvfg['frames']['presented_total']} "
            f"resets={mvfg['frames']['resets_total']} "
            f"dropped={mvfg['frames']['dropped_total']}",
        ])
    if not bench["available"]:
        lines.append("bench drain-stats: unavailable (no drain-stats intervals found)")
    else:
        lines.append(
            f"bench drain-stats: intervals={bench['intervals']} "
            f"hot={bench['hot_intervals']} fallback_all={_fmt(bench['hot_fallback_all'])} "
            f"median_fps={_fmt(bench['median_fps'])} max_fps={_fmt(bench['max_fps'])} "
            f"busy_ms_median={_fmt(bench['busy_ms_median'])} "
            f"gap_ms_median={_fmt(bench['gap_ms_median'])} "
            f"p50/p95_median={_fmt(bench['p50_ms_median'], 1)}/{_fmt(bench['p95_ms_median'], 1)}"
        )
    lines.append(
        f"errors={report['errors']['count']} warnings={report['warnings']['count']} "
        f"mvfg_failed={mvfg['failed_count']} "
        f"mvfg_unparsed_stats={mvfg['unparsed_stats_count']}"
    )
    return "\n".join(lines)


def format_gate_text(result: dict) -> str:
    lines = [f"frame_metrics gate: {'PASS' if result['passed'] else 'FAIL'} "
             f"checks={result['passed_count']}/{result['check_count']} "
             f"failed={result['failed_count']} unavailable={result['unavailable_count']}"]
    for check in result["checks"]:
        status = check["status"].upper()
        lines.append(
            f"  [{status}] {check['id']}: value={_fmt(check['value'])} "
            f"{check['op']} threshold={check['threshold']}"
            + (f" ({check['reason']})" if check.get("reason") else "")
        )
    return "\n".join(lines)


def format_replay_text(info: dict) -> str:
    lines = [
        "frame_metrics replay (hold-to-skip)",
        f"lines={info['line_count']} time={info['first_time']}-{info['last_time']} "
        f"sha256={info['sha256']}",
        "cross_holds=" + (", ".join(
            f"{h['start']}-{h['end']}s ({h['duration']}s)"
            for h in info["cross_holds"] if h.get("duration") is not None
        ) or "none"),
    ]
    if info.get("matches_expected") is not None:
        lines.append("matches_expected=" + ("true" if info["matches_expected"] else "false"))
    return "\n".join(lines)


def _format_compare_markdown(report: dict) -> str:
    agg = report["aggregate"]
    seq = report["sequence"]
    lines = [
        "# Frame metrics compare report",
        "",
        "Heuristic pixel statistics (`definitive=false`). Confirm flagged frames visually.",
        "",
        f"- Backend: `{report['options']['backend']}`",
        f"- Pixel delta: `{report['options']['pixel_delta']}`",
        f"- Edge threshold: `{report['options']['edge_threshold']}`",
        f"- Ghost edge fraction: `{report['options']['ghost_edge_fraction']}`",
        f"- HUD crops: `{', '.join(report['options']['hud_crops'])}`",
        f"- Pairs: `{agg['pair_count']}` total, `{agg['compared_pairs']}` compared, "
        f"`{agg['skipped_pairs']}` skipped",
        f"- Unmatched reference: `{len(agg['unmatched_reference'])}`; "
        f"unmatched current: `{len(agg['unmatched_current'])}`",
        "",
        "## Aggregate (worst case across compared pairs)",
        "",
        "| Metric | Value |",
        "| --- | ---: |",
        f"| max mean abs diff (0-255) | {_fmt(agg['max_mean_abs_diff'])} |",
        f"| max mean abs diff normalized | {_fmt(agg['max_mean_abs_diff_normalized'], 6)} |",
        f"| max changed pixel ratio | {_fmt(agg['max_changed_pixel_ratio'], 6)} |",
        f"| max luma MAE normalized | {_fmt(agg['max_luma_mae_normalized'], 6)} |",
        f"| max chroma MAE normalized | {_fmt(agg['max_chroma_mae_normalized'], 6)} |",
        f"| max chroma changed ratio | {_fmt(agg['max_chroma_changed_ratio'], 6)} |",
        f"| min edge sharpness ratio | {_fmt(agg['min_edge_sharpness_ratio'], 6)} |",
        f"| max ghosting ratio (edge loss) | {_fmt(agg['max_ghosting_ratio'], 6)} |",
        f"| max ghosting edge residual (0-255) | {_fmt(agg['max_ghosting_edge_residual'])} |",
        f"| max HUD changed pixel ratio | {_fmt(agg['max_hud_changed_pixel_ratio'], 6)} |",
        f"| max HUD mean abs diff normalized | {_fmt(agg['max_hud_mean_abs_diff_normalized'], 6)} |",
        f"| max luma mean delta abs (0-255) | {_fmt(agg['max_luma_mean_delta_abs'])} |",
        f"| max luma std delta abs (0-255) | {_fmt(agg['max_luma_std_delta_abs'])} |",
        f"| max saturation mean delta abs | {_fmt(agg['max_saturation_mean_delta_abs'], 6)} |",
        f"| max chroma std delta abs | {_fmt(agg['max_chroma_std_delta_abs'], 6)} |",
        "",
        "## Flicker (consecutive frames in natural order)",
        "",
        "| Sequence | frames | pairs | median luma MAE | max luma MAE | max changed ratio | spikes |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for label in ("reference", "current"):
        s = seq[label]
        spike_count = s["flicker_spikes"].get("count")
        lines.append(
            f"| {label} | {s['frame_count']} | {s['pair_count']} | "
            f"{_fmt(s['median_luma_mae'])} | {_fmt(s['max_luma_mae'])} | "
            f"{_fmt(s['max_changed_pixel_ratio'], 6)} | {_fmt(spike_count)} |"
        )
    comp = seq["comparison"]
    lines.extend([
        "",
        f"- Current - reference max luma MAE: `{_fmt(comp['max_luma_mae_delta'])}`",
        f"- Current - reference max changed pixel ratio: "
        f"`{_fmt(comp['max_changed_pixel_ratio_delta'], 6)}`",
        "",
        "## Pairs",
        "",
        "| Reference | Current | mean diff norm | changed ratio | luma dmean | chroma MAE norm | edge ratio | ghost ratio | HUD changed |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for pair in report["pairs"]:
        if pair.get("skipped"):
            lines.append(
                f"| {_md_escape(pair['reference'])} | {_md_escape(pair['current'])} | "
                f"skipped ({_md_escape(pair.get('reason'))}) | | | | | | |"
            )
            continue
        lines.append(
            f"| {_md_escape(pair['reference'])} | {_md_escape(pair['current'])} | "
            f"{_fmt(pair['diff']['mean_abs_diff_normalized'], 6)} | "
            f"{_fmt(pair['diff']['changed_pixel_ratio'], 6)} | "
            f"{_fmt(pair['luma']['mean_delta'])} | "
            f"{_fmt(pair['diff']['chroma_mae_normalized'], 6)} | "
            f"{_fmt(pair['edge']['sharpness_ratio'], 6)} | "
            f"{_fmt(pair['ghosting']['ghosting_ratio'], 6)} | "
            f"{_fmt(pair['hud']['changed_pixel_ratio'], 6)} |"
        )
    lines.extend(["", "## Limitations", ""])
    lines.extend(f"- {note}" for note in report["limitations"])
    lines.append("")
    return "\n".join(lines)


def _format_log_markdown(report: dict) -> str:
    mvfg = report["mvfg"]
    bench = report["bench"]
    summary = bench["summary"]
    lines = [
        "# Frame metrics log report",
        "",
        f"- Log: `{report['log_name'] or '(log)'}`",
        f"- Lines: `{report['line_count']}`; MVFG lines: `{report['mvfg_line_count']}`",
        f"- Errors: `{report['errors']['count']}`; warnings: `{report['warnings']['count']}`",
        f"- MVFG failed lines: `{mvfg['failed_count']}`; unparsed MVFG stats lines: "
        f"`{mvfg['unparsed_stats_count']}`",
        "",
        "## MVFG per-second stats",
        "",
    ]
    if not mvfg["available"]:
        lines.append("MVFG stats unavailable: no per-second `MVFG:` stats lines found.")
    else:
        fps = mvfg["fps"]
        gaps = mvfg["gaps_ms"]
        frames = mvfg["frames"]
        lines.extend([
            f"- Windows: `{mvfg['window_count']}`; mode `{mvfg['mode']}`; "
            f"render `{mvfg['render'][0]}x{mvfg['render'][1]}` -> "
            f"out `{mvfg['out'][0]}x{mvfg['out'][1]}`",
            "",
            "| FPS series | median | mean | min | max | latest |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        ])
        for key in ("shown", "real", "gen", "total"):
            s = fps[key]
            lines.append(
                f"| {key} | {_fmt(s['median'])} | {_fmt(s['mean'])} | "
                f"{_fmt(s['min'])} | {_fmt(s['max'])} | {_fmt(s['latest'])} |"
            )
        lines.extend([
            "",
            "| Gap / frame metric | Value |",
            "| --- | ---: |",
            f"| shown gap mean median (ms) | {_fmt(gaps['shown_mean_median'])} |",
            f"| short gaps <12ms total | {_fmt(gaps['short_lt12ms_total'])} |",
            f"| long gaps >25ms total | {_fmt(gaps['long_gt25ms_total'])} |",
            f"| long gap ratio | {_fmt(gaps['long_gap_ratio'], 6)} |",
            f"| pauses total | {_fmt(gaps['pauses_total'])} |",
            f"| real frames total | {_fmt(frames['real_total'])} |",
            f"| generated frames total | {_fmt(frames['generated_total'])} |",
            f"| presented total | {_fmt(frames['presented_total'])} |",
            f"| resets total | {_fmt(frames['resets_total'])} |",
            f"| dropped total | {_fmt(frames['dropped_total'])} |",
        ])
    lines.extend([
        "",
        "## Drain stats (bench.py-compatible)",
        "",
    ])
    if not summary["available"]:
        lines.append("drain-stats unavailable: no intervals found.")
    else:
        lines.extend([
            f"- Intervals: `{summary['intervals']}`; hot `{summary['hot_intervals']}`; "
            f"fallback_all `{_fmt(summary['hot_fallback_all'])}`",
            f"- Hot median FPS `{_fmt(summary['median_fps'])}`; max FPS "
            f"`{_fmt(summary['max_fps'])}`; latest FPS `{_fmt(summary['latest_fps'])}`",
            f"- gpu-busy median `{_fmt(summary['busy_ms_median'])}` ms/frame; "
            f"gpu-gap median `{_fmt(summary['gap_ms_median'])}` ms/frame",
            f"- frame-times p50/p95 medians: `{_fmt(summary['p50_ms_median'], 1)}` / "
            f"`{_fmt(summary['p95_ms_median'], 1)}` ms",
        ])
    if report["errors"]["lines"]:
        lines.extend(["", "## Error/Fatal lines (first entries)", ""])
        for entry in report["errors"]["lines"][:10]:
            lines.append(f"- line {entry['line']}: `{_md_escape(entry['text'])}`")
    if mvfg["events"]["failed"]:
        lines.extend(["", "## MVFG failed lines", ""])
        for entry in mvfg["events"]["failed"][:10]:
            lines.append(f"- line {entry['line']}: `{_md_escape(entry['text'])}`")
    if mvfg["events"]["warnings"]:
        lines.extend(["", "## MVFG warnings", ""])
        for entry in mvfg["events"]["warnings"][:10]:
            lines.append(f"- line {entry['line']}: `{_md_escape(entry['text'])}`")
    lines.extend(["", "## Limitations", ""])
    lines.extend(f"- {note}" for note in report["limitations"])
    lines.append("")
    return "\n".join(lines)


def _format_gate_markdown(result: dict) -> str:
    lines = [
        "# Frame metrics gate report",
        "",
        f"**Verdict: {'PASS' if result['passed'] else 'FAIL'}** "
        f"({result['passed_count']}/{result['check_count']} checks passed, "
        f"{result['failed_count']} failed, {result['unavailable_count']} unavailable)",
        "",
        f"- Config: `{result['config_name']}`"
        + (f" ({result['config_name_declared']})"
           if result.get("config_name_declared") else ""),
        f"- allow_unavailable: `{_fmt(result['allow_unavailable'])}`",
        "",
        "| Check | Status | Value | Rule | Reason |",
        "| --- | --- | ---: | --- | --- |",
    ]
    for check in result["checks"]:
        lines.append(
            f"| {_md_escape(check['id'])} | {check['status']} | "
            f"{_fmt(check['value'])} | {check['op']} {check['threshold']} | "
            f"{_md_escape(check['reason'] or '')} |"
        )
    if result["failures"]:
        lines.extend(["", "## Failures", ""])
        for check in result["failures"]:
            lines.append(
                f"- `{check['id']}`: value `{_fmt(check['value'])}` "
                f"{check['op']} `{check['threshold']}` ({check['reason']})"
            )
    lines.extend(["", f"_{result['note']}_", ""])
    return "\n".join(lines)


def format_markdown(report: dict) -> str:
    mode = report.get("mode")
    if mode == "compare":
        return _format_compare_markdown(report)
    if mode == "log":
        return _format_log_markdown(report)
    if mode == "gate":
        return _format_gate_markdown(report)
    if mode == "replay":
        return "# Frame metrics replay report\n\n```json\n" + json.dumps(
            report, indent=2
        ) + "\n```\n"
    return "# Frame metrics report\n\n```json\n" + json.dumps(report, indent=2) + "\n```\n"


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------
def write_outputs(report: dict, out_paths) -> list[str]:
    written = []
    for raw in out_paths or []:
        out = Path(raw)
        suffix = out.suffix.lower()
        if suffix == ".json":
            payload = json.dumps(report, indent=2) + "\n"
        elif suffix in (".md", ".markdown"):
            payload = format_markdown(report)
        else:
            raise FrameMetricsError(
                "--out path must end with .json or .md "
                f"(got {out.name})"
            )
        try:
            if out.parent and not out.parent.exists():
                out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(payload, encoding="utf-8", newline="\n")
        except OSError as exc:
            raise FrameMetricsError(f"could not write output {out.name}: {exc}") from exc
        written.append(out.name)
    return written


def _emit(report: dict, text_formatter, args) -> int:
    if getattr(args, "out", None):
        written = write_outputs(report, args.out)
        if not getattr(args, "json", False):
            sys.stdout.write(text_formatter(report) + "\n")
            for name in written:
                print(f"wrote {name}")
            return 0
    if getattr(args, "json", False):
        print(json.dumps(report, indent=2))
    else:
        print(text_formatter(report))
    return 0


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------
def selftest() -> int:
    print("frame_metrics selftest: "
          f"numpy={'yes' if _NP is not None else 'no'}, pillow="
          + ("yes" if _pillow_available() else "no"))
    fixture = Path(__file__).resolve().parent / "replays" / "replay_hold_skip.txt"

    def run_cli(argv):
        out_buf = io.StringIO()
        err_buf = io.StringIO()
        with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
            rc = main(argv)
        return rc, out_buf.getvalue(), err_buf.getvalue()

    # --- replay fixture + lint ---
    expected = expected_replay_text()
    assert fixture.is_file(), f"missing replay fixture: {fixture.name}"
    actual_fixture = fixture.read_text(encoding="utf-8").replace("\r\n", "\n")
    assert actual_fixture == expected, "replay_hold_skip.txt differs from embedded route"
    info = lint_replay_text(expected)
    assert info["line_count"] == 68, info
    assert info["first_time"] == 0.0 and info["last_time"] == 98.5, info
    assert info["final_line_ok"] is True, info
    assert info["sha256"] == replay_sha256(), info
    hold_windows = [(h["start"], h["end"]) for h in info["cross_holds"]]
    assert hold_windows == [(55.0, 59.0), (64.0, 68.0), (74.0, 78.0),
                            (84.0, 88.0), (94.0, 98.0)], hold_windows
    assert all(h["duration"] == 4.0 for h in info["cross_holds"]), info["cross_holds"]
    assert info["max_hold_duration"] >= 1.25, info
    assert "4000" in info["button_tokens"] and "10" in info["button_tokens"]

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        replay_out = tmp / "replay.txt"
        rc, out, err = run_cli(["replay", "--out", str(replay_out), "--json"])
        assert rc == 0, (rc, out, err)
        assert replay_out.read_text(encoding="utf-8") == expected
        rc, out, err = run_cli(["replay", "--check", str(replay_out), "--json"])
        assert rc == 0, (rc, out, err)
        bad_replay = tmp / "bad_replay.txt"
        bad_replay.write_text(expected.replace("55.000 4000", "55.000 0", 1),
                              encoding="utf-8")
        rc, out, err = run_cli(["replay", "--check", str(bad_replay)])
        assert rc == 1, (rc, out, err)

        # --- log parsing with synthetic MVFG + drain-stats lines ---
        log_lines = [
            "MVFG: on, mode 2 (KYTY_FRAME_GENERATOR=mvfg)",
            "MVFG: present pacer on (even spacing of generated/real presents)",
            "MVFG: infrastructure ready (9 compute pipelines, presentation R8G8B8A8Unorm)",
            "MVFG: warning: CommitPresentation without motion capture resources",
            "MVFG: 1920x1080 render -> 1920x1080 out, mode 2x: 103 real 103 generated "
            "103 presented 1 resets 0 dropped | shown 203.9 fps (real 102.0 + gen 102.0) "
            "paced | gaps ms: shown 4.9 (dev 0.9, 0.7-17.2, <12ms 201, >25ms 0), "
            "real 9.6 (dev 1.1), gen 9.8 (dev 1.0), gen->real 5.5, real->gen 4.3, pauses 1",
            "MVFG: first generated frame scheduled BEFORE real frame (swapchain image 4, "
            "1920x1080, token 113)",
            "MVFG: 1920x1080 render -> 1920x1080 out, mode 2x: 97 real 98 generated "
            "97 presented 0 resets 0 dropped | shown 195.0 fps (real 97.0 + gen 98.0) "
            "unpaced | gaps ms: shown 5.1 (dev 1.2, 0.9-30.2, <12ms 194, >25ms 3), "
            "real 10.2 (dev 1.5), gen 10.2 (dev 1.2), gen->real 5.6, real->gen 4.6, pauses 0",
            "MVFG: failed to create linear sampler",
            "drain-stats: 10.0s frames=600 (60.0/s) presents=600 | full-drain n=0 0.0ms "
            "(0.00ms/frame) | tick-wait n=1 0.0ms (0.00ms/frame) | gpu-busy n=1 100.0ms "
            "(10.00ms/frame) | gpu-gap n=1 50.0ms (5.00ms/frame)",
            "  frame-times    p50=16ms p95=19ms p99=25ms max=30ms >=25ms=2 of 600 "
            "(0.3%) game-time<=99%",
            "drain-stats: 10.0s frames=500 (50.0/s) presents=500 | full-drain n=0 0.0ms "
            "(0.00ms/frame) | tick-wait n=1 0.0ms (0.00ms/frame) | gpu-busy n=1 120.0ms "
            "(12.00ms/frame) | gpu-gap n=1 70.0ms (7.00ms/frame)",
            "  frame-times    p50=20ms p95=27ms p99=35ms max=40ms >=25ms=6 of 500 "
            "(1.2%) game-time<=97%",
            "Error: synthetic failure for selftest",
            "plain footer line",
        ]
        log_path = tmp / "selftest.log"
        log_path.write_text("\n".join(log_lines) + "\n", encoding="utf-8")
        log_rep = parse_log_file(str(log_path))
        assert log_rep["mode"] == "log" and log_rep["line_count"] == len(log_lines)
        mvfg = log_rep["mvfg"]
        assert mvfg["available"] is True and mvfg["window_count"] == 2, mvfg
        assert mvfg["mode"] == "2x" and mvfg["render"] == [1920, 1080]
        assert mvfg["out"] == [1920, 1080]
        assert mvfg["pace_counts"] == {"paced": 1, "unpaced": 1}
        assert mvfg["fps"]["shown"]["median"] == 199.45, mvfg["fps"]["shown"]
        assert mvfg["fps"]["shown"]["min"] == 195.0
        assert mvfg["fps"]["shown"]["max"] == 203.9
        assert mvfg["fps"]["shown"]["latest"] == 195.0
        assert mvfg["fps"]["total"]["median"] == 199.45
        assert mvfg["fps"]["real"]["median"] == 99.5, mvfg["fps"]["real"]
        assert mvfg["fps"]["gen"]["median"] == 100.0, mvfg["fps"]["gen"]
        assert mvfg["frames"] == {
            "real_total": 200, "generated_total": 201,
            "presented_total": 200, "resets_total": 1, "dropped_total": 0,
        }, mvfg["frames"]
        gaps = mvfg["gaps_ms"]
        assert gaps["short_lt12ms_total"] == 395, gaps
        assert gaps["long_gt25ms_total"] == 3, gaps
        assert gaps["pauses_total"] == 1, gaps
        assert abs(gaps["long_gap_ratio"] - round(3 / 398, 6)) < 1e-9, gaps
        assert gaps["shown_mean_median"] == 5.0, gaps
        assert mvfg["failed_count"] == 1, mvfg["failed_count"]
        assert len(mvfg["events"]["warnings"]) == 1
        assert len(mvfg["events"]["first_generated_before_real"]) == 1
        assert mvfg["events"]["pacer"] == "on"
        assert mvfg["events"]["enabled"] and "mode 2" in mvfg["events"]["enabled"]
        assert mvfg["unparsed_stats_count"] == 0
        bench = log_rep["bench"]
        assert bench["summary"]["available"] is True
        assert bench["summary"]["intervals"] == 2
        assert bench["summary"]["hot_intervals"] == 2
        assert bench["summary"]["hot_fallback_all"] is False
        assert bench["summary"]["median_fps"] == 60.0, bench["summary"]
        assert bench["summary"]["max_fps"] == 60.0
        assert bench["summary"]["busy_ms_median"] == 11.0
        assert bench["summary"]["gap_ms_median"] == 6.0
        assert bench["summary"]["p50_ms_median"] == 18.0
        assert bench["summary"]["p95_ms_median"] == 23.0
        assert bench["summary"]["game_time_pct_min"] == 97
        assert log_rep["errors"]["count"] == 1
        assert log_rep["errors"]["lines"][0]["line"] == len(log_lines) - 1
        # bench.py parity (optional import of sibling tool; skipped if absent)
        bench_path = Path(__file__).resolve().parent / "bench.py"
        if bench_path.is_file():
            import importlib.util
            spec = importlib.util.spec_from_file_location("ufc6_bench_ref", bench_path)
            bench_mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(bench_mod)
            bench_rows = bench_mod.parse(log_lines)
            assert len(bench_rows) == 2
            assert bench_rows[0]["fps"] == 60.0
            assert bench_rows[0]["busy"] == 10.0 and bench_rows[0]["gap"] == 5.0
            assert bench_rows[0]["p50"] == 16 and bench_rows[0]["p95"] == 19
            assert bench_rows[0]["gt"] == 99
            assert bench_rows[1]["fps"] == 50.0
            assert bench_rows[1]["p50"] == 20 and bench_rows[1]["p95"] == 27
            assert bench_rows[1]["gt"] == 97
        assert parse_log_lines(["no metrics here"], "empty.log")["mvfg"]["available"] is False
        assert parse_log_lines(["no metrics here"], "empty.log")["bench"]["summary"]["available"] is False
        rc, out, err = run_cli(["log", "--log", str(log_path), "--out",
                                str(tmp / "log.json"), "--out",
                                str(tmp / "log.md"), "--json"])
        assert rc == 0, (rc, out, err)
        assert json.loads((tmp / "log.json").read_text(encoding="utf-8"))["mode"] == "log"
        assert "# Frame metrics log report" in (tmp / "log.md").read_text(encoding="utf-8")
        (tmp / "empty.log").write_text("no metrics here\n", encoding="utf-8")
        rc, out, err = run_cli(["log", "--log", str(tmp / "empty.log"), "--json"])
        assert rc == 1, (rc, out, err)

        # --- image metrics / flicker / gate if Pillow is present ---
        have_pil = _pillow_available()
        if have_pil:
            Image, ImageChops, ImageStat = _load_pil()
            from PIL import ImageEnhance, ImageFilter

            def make_scene():
                img = Image.new("RGB", (96, 64), (60, 70, 90))
                blocks = [
                    (180, 110, 80), (90, 160, 100), (120, 120, 200),
                    (220, 210, 190), (40, 40, 40), (200, 160, 60),
                ]
                for i, color in enumerate(blocks):
                    x = 4 + i * 14
                    y = 8 + (i % 3) * 8
                    img.paste(color, (x, y, x + 10, y + 10))
                img.paste((250, 250, 250), (20, 52, 76, 58))  # HUD band
                return img

            def degraded(img):
                out = ImageEnhance.Color(img).enhance(0.55)
                out = ImageEnhance.Brightness(out).enhance(1.18)
                out = out.filter(ImageFilter.GaussianBlur(radius=3.0))
                out.paste((30, 30, 30), (20, 52, 76, 58))
                return out

            def shifted(img, dx):
                out = Image.new("RGB", img.size, (0, 0, 0))
                out.paste(img, (dx, 0))
                return out

            base = make_scene()
            same = base.copy()
            diff = degraded(base)
            ref_dir = tmp / "ref"
            cur_dir = tmp / "cur"
            ref_dir.mkdir()
            cur_dir.mkdir()
            ref_files = []
            cur_files = []
            for i, (r_img, c_img) in enumerate([(base, same), (base, diff)]):
                rp = ref_dir / f"shot_{i:03d}s.png"
                cp = cur_dir / f"shot_{i:03d}s.png"
                r_img.save(rp)
                c_img.save(cp)
                ref_files.append((rp, rp.name))
                cur_files.append((cp, cp.name))

            identical = run_compare([ref_files[0]], [cur_files[0]])
            p0 = identical["pairs"][0]
            assert p0["skipped"] is False
            assert p0["diff"]["mean_abs_diff"] == 0.0
            assert p0["diff"]["changed_pixel_ratio"] == 0.0
            assert p0["edge"]["sharpness_ratio"] == 1.0
            assert p0["ghosting"]["ghosting_ratio"] == 0.0
            assert p0["ghosting"]["ghosting_edge_residual"] == 0.0
            assert p0["hud"]["changed_pixel_ratio"] == 0.0
            assert identical["sequence"]["comparison"]["max_luma_mae_delta"] is None
            assert identical["sequence"]["current"]["max_luma_mae"] is None

            degraded_rep = run_compare([ref_files[0]], [cur_files[1]])
            p1 = degraded_rep["pairs"][0]
            assert p1["diff"]["mean_abs_diff"] > 0.0, p1["diff"]
            assert p1["diff"]["changed_pixel_ratio"] > 0.0, p1["diff"]
            assert p1["luma"]["mean_delta_abs"] > 0.0, p1["luma"]
            assert abs(p1["chroma"]["saturation_mean_delta"]) > 0.001, p1["chroma"]
            assert p1["edge"]["sharpness_ratio"] < 1.0, p1["edge"]
            assert p1["ghosting"]["ghosting_ratio"] > 0.0, p1["ghosting"]
            assert p1["ghosting"]["ghosting_edge_residual"] > 0.0, p1["ghosting"]
            assert p1["hud"]["changed_pixel_ratio"] > 0.0, p1["hud"]
            assert degraded_rep["aggregate"]["compared_pairs"] == 1

            # Backend parity (numpy vs pillow) when numpy exists.
            if _NP is not None:
                nd_rep = run_compare([ref_files[0]], [cur_files[1]], backend="numpy")
                pl_rep = run_compare([ref_files[0]], [cur_files[1]], backend="pillow")
                npair = nd_rep["pairs"][0]
                ppair = pl_rep["pairs"][0]
                assert abs(npair["diff"]["mean_abs_diff"]
                           - ppair["diff"]["mean_abs_diff"]) < 1e-3, (npair, ppair)
                assert abs(npair["edge"]["current_sharpness"]
                           - ppair["edge"]["current_sharpness"]) < 1e-3
                assert abs(npair["ghosting"]["ghosting_ratio"]
                           - ppair["ghosting"]["ghosting_ratio"]) < 1e-4
                assert abs(npair["hud"]["changed_pixel_ratio"]
                           - ppair["hud"]["changed_pixel_ratio"]) < 1e-5

            # Dimension mismatch pair skipped, not fabricated.
            small = tmp / "small.png"
            base.resize((48, 32)).save(small)
            mismatch = run_compare(ref_files, [(cur_files[0][0], cur_files[0][1]),
                                               (small, "small.png")])
            assert len(mismatch["pairs"]) == 2
            assert mismatch["pairs"][1]["skipped"] is True
            assert mismatch["pairs"][1]["reason"] == "dimension_mismatch"
            assert mismatch["aggregate"]["compared_pairs"] == 1
            assert mismatch["aggregate"]["skipped_pairs"] == 1
            assert mismatch["aggregate"]["max_changed_pixel_ratio"] == 0.0
            # equal-count gate check catches mismatch
            cfg_equal = {
                "compare": {"require_equal_counts": True},
            }
            (tmp / "eq_bad.json").write_text(json.dumps(cfg_equal), encoding="utf-8")
            (tmp / "mismatch_report.json").write_text(
                json.dumps(mismatch), encoding="utf-8"
            )
            rc, out, err = run_cli(["gate", "--config", str(tmp / "eq_bad.json"),
                                    "--report", str(tmp / "mismatch_report.json"),
                                    "--json"])
            assert rc == 1, (rc, out, err)

            # Sequence flicker: current has one bright flash; spikes detected.
            ref_seq_dir = tmp / "seq_ref"
            cur_seq_dir = tmp / "seq_cur"
            ref_seq_dir.mkdir()
            cur_seq_dir.mkdir()
            seq_ref_items = []
            seq_cur_items = []
            for i in range(6):
                r_img = shifted(base, i % 2)
                c_img = shifted(base, i % 2)
                if i == 3:
                    c_img = c_img.copy()
                    c_img.paste((245, 245, 245), (0, 0, 96, 64))
                rp = ref_seq_dir / f"frame_{i:03d}.png"
                cp = cur_seq_dir / f"frame_{i:03d}.png"
                r_img.save(rp)
                c_img.save(cp)
                seq_ref_items.append((rp, rp.name))
                seq_cur_items.append((cp, cp.name))
            seq_rep = run_compare(seq_ref_items, seq_cur_items)
            cur_flick = seq_rep["sequence"]["current"]
            ref_flick = seq_rep["sequence"]["reference"]
            assert cur_flick["pair_count"] == 5 and ref_flick["pair_count"] == 5
            assert cur_flick["max_luma_mae"] > ref_flick["max_luma_mae"], (
                cur_flick, ref_flick
            )
            assert cur_flick["flicker_spikes"]["enabled"] is True, cur_flick
            assert cur_flick["flicker_spikes"]["count"] >= 1, cur_flick
            # one-frame report has null flicker (no fabricated temporal metrics)
            assert degraded_rep["sequence"]["current"]["flicker_spikes"]["enabled"] is False
            assert degraded_rep["sequence"]["current"]["max_luma_mae"] is None

            compare_out_json = tmp / "compare.json"
            compare_out_md = tmp / "compare.md"
            stdout_buf, stderr_buf = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout_buf), contextlib.redirect_stderr(stderr_buf):
                rc = main(["compare", "--reference", str(cur_dir),
                           "--current", str(cur_dir), "--out",
                           str(compare_out_json), "--out", str(compare_out_md),
                           "--json"])
            assert rc == 0, (rc, stdout_buf.getvalue(), stderr_buf.getvalue())
            cli_report = json.loads(stdout_buf.getvalue())
            assert cli_report["mode"] == "compare"
            assert cli_report["definitive"] is False
            assert cli_report["pairs"][0]["diff"]["mean_abs_diff"] == 0.0
            md_text = compare_out_md.read_text(encoding="utf-8")
            assert "# Frame metrics compare report" in md_text
            assert "Limitations" in md_text
            assert str(tmp) not in stdout_buf.getvalue(), "selftest path leaked"
            json_text = compare_out_json.read_text(encoding="utf-8")
            assert str(tmp) not in json_text, "selftest path leaked"
            assert str(tmp) not in md_text, "selftest path leaked"
            # CLI error codes
            stdout_buf, stderr_buf = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout_buf), contextlib.redirect_stderr(stderr_buf):
                rc = main(["compare", "--reference", str(tmp / "missing"),
                           "--current", str(cur_dir)])
            assert rc == 2, rc
            stdout_buf, stderr_buf = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout_buf), contextlib.redirect_stderr(stderr_buf):
                rc = main(["compare", "--reference", str(ref_dir),
                           "--current", str(cur_dir), "--backend", "pillow",
                           "--json"])
            assert rc == 0, rc

            compare_json_path = tmp / "compare_deg.json"
            compare_json_path.write_text(json.dumps(degraded_rep), encoding="utf-8")
            log_json_path = tmp / "log_report.json"
            log_json_path.write_text(json.dumps(log_rep), encoding="utf-8")

            # Gate pass
            pass_cfg = {
                "schema": 1,
                "name": "selftest-pass",
                "compare": {
                    "max_mean_abs_diff_normalized": 1.0,
                    "max_changed_pixel_ratio": 1.0,
                    "min_edge_sharpness_ratio": 0.01,
                    "max_ghosting_ratio": 1.0,
                    "max_hud_changed_pixel_ratio": 1.0,
                    "min_compared_pairs": 1,
                },
                "log": {
                    "min_mvfg_windows": 1,
                    "min_mvfg_shown_fps": 100.0,
                    "min_mvfg_real_fps": 50.0,
                    "min_mvfg_gen_fps": 50.0,
                    "max_error_lines": 1,
                    "max_mvfg_failed_lines": 1,
                    "min_bench_median_fps": 45.0,
                    "max_bench_busy_ms": 20.0,
                },
            }
            pass_cfg_path = tmp / "pass_cfg.json"
            pass_cfg_path.write_text(json.dumps(pass_cfg), encoding="utf-8")
            gate_json = tmp / "gate.json"
            gate_md = tmp / "gate.md"
            rc, out, err = run_cli(["gate", "--config", str(pass_cfg_path),
                                    "--report", str(compare_json_path),
                                    "--log-report", str(log_json_path),
                                    "--out", str(gate_json), "--out", str(gate_md),
                                    "--json"])
            assert rc == 0, (rc, out, err)
            gate_rep = json.loads(gate_json.read_text(encoding="utf-8"))
            assert gate_rep["passed"] is True, gate_rep
            assert gate_rep["failed_count"] == 0
            assert gate_rep["check_count"] == len(pass_cfg["compare"]) + len(pass_cfg["log"])
            assert "# Frame metrics gate report" in gate_md.read_text(encoding="utf-8")
            assert str(tmp) not in gate_json.read_text(encoding="utf-8")
            # Gate fail (compare + log)
            fail_cfg = {
                "compare": {"max_mean_abs_diff_normalized": 0.000001},
                "log": {"max_error_lines": 0},
            }
            fail_cfg_path = tmp / "fail_cfg.json"
            fail_cfg_path.write_text(json.dumps(fail_cfg), encoding="utf-8")
            rc, out, err = run_cli(["gate", "--config", str(fail_cfg_path),
                                    "--report", str(compare_json_path),
                                    "--log", str(log_path), "--json"])
            assert rc == 1, (rc, out, err)
            # Unavailable metric fails unless allow_unavailable; tolerate no
            # report path by using a one-frame compare.
            one_rep = run_compare([ref_files[0]], [cur_files[1]])
            one_path = tmp / "one.json"
            one_path.write_text(json.dumps(one_rep), encoding="utf-8")
            unavailable_cfg = {
                "compare": {"max_flicker_luma_mae": 5.0},
            }
            unavailable_cfg_path = tmp / "unavailable.json"
            unavailable_cfg_path.write_text(json.dumps(unavailable_cfg), encoding="utf-8")
            rc, out, err = run_cli(["gate", "--config", str(unavailable_cfg_path),
                                    "--report", str(one_path), "--json"])
            assert rc == 1, (rc, out, err)
            allowed_cfg = {
                "allow_unavailable": True,
                "compare": {"max_flicker_luma_mae": 5.0},
            }
            allowed_cfg_path = tmp / "allowed.json"
            allowed_cfg_path.write_text(json.dumps(allowed_cfg), encoding="utf-8")
            rc, out, err = run_cli(["gate", "--config", str(allowed_cfg_path),
                                    "--report", str(one_path), "--json"])
            assert rc == 0, (rc, out, err)
            # Config errors -> 2
            bad_cfg_path = tmp / "bad.json"
            bad_cfg_path.write_text(json.dumps({"compare": {"bogus_key": 1}}),
                                    encoding="utf-8")
            rc, out, err = run_cli(["gate", "--config", str(bad_cfg_path),
                                    "--report", str(one_path), "--json"])
            assert rc == 2, (rc, out, err)
            rc, out, err = run_cli(["gate", "--config", str(unavailable_cfg_path),
                                    "--json"])
            assert rc == 2, (rc, out, err)
        else:
            print("selftest: Pillow missing; skipping image/gate image checks")
            rc, out, err = run_cli(["compare", "--reference", str(tmp),
                                    "--current", str(tmp)])
            assert rc == 2, (rc, out, err)

        # --- graceful fallback: no PIL / no numpy subprocess ---
        no_dep_log = tmp / "nodep.log"
        no_dep_log.write_text(log_lines[0] + "\n", encoding="utf-8")
        code = "\n".join([
            "import sys, importlib.util",
            "class Block:",
            "    def find_spec(self, fullname, path=None, target=None):",
            "        if fullname.split('.')[0] in ('PIL', 'numpy'):",
            "            raise ImportError('blocked ' + fullname)",
            "        return None",
            "sys.meta_path.insert(0, Block())",
            f"spec = importlib.util.spec_from_file_location('fm', {str(Path(__file__).resolve())!r})",
            "mod = importlib.util.module_from_spec(spec)",
            "spec.loader.exec_module(mod)",
            "assert mod._NP is None",
            f"rc_log = mod.main(['log', '--log', {str(log_path)!r}, '--json'])",
            f"rc_cmp = mod.main(['compare', '--reference', {str(tmp)!r}, '--current', {str(tmp)!r}])",
            "raise SystemExit(0 if (rc_log == 0 and rc_cmp == 2) else 9)",
        ]) + "\n"
        proc = subprocess.run(
            [sys.executable, "-c", code],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, timeout=120, check=False,
        )
        assert proc.returncode == 0, (proc.returncode, proc.stdout, proc.stderr)

        # --- log CLI error ---
        rc, out, err = run_cli(["log", "--log", str(tmp / "nope.log")])
        assert rc == 2, (rc, out, err)

    print("frame_metrics selftest ok")
    return 0


def _pillow_available() -> bool:
    try:
        _load_pil()
        return True
    except FrameMetricsError:
        return False


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _add_out_args(parser):
    parser.add_argument(
        "--out", action="append", default=[], metavar="PATH",
        help="write a report file; repeatable, extension .json or .md",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="print the machine-readable JSON report to stdout",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tools/frame_metrics.py",
        description=(
            "Read-only visual/performance regression metrics for UFC6-Kyty "
            "screenshots and logs (heuristic image metrics; measured log stats)."
        ),
        epilog=(
            "Examples:\n"
            "  python tools/frame_metrics.py compare --reference DIR --current DIR "
            "--out report.json --out report.md\n"
            "  python tools/frame_metrics.py log --log _Logs/jogar_YYYYMMDD_HHMMSS.log "
            "--out log.json\n"
            "  python tools/frame_metrics.py gate --config thresholds.json "
            "--report report.json --log-report log.json\n"
            "  python tools/frame_metrics.py replay --check tools/replays/replay_hold_skip.txt\n"
            "  python tools/frame_metrics.py --selftest\n"
            "Exit codes: 0 ok/pass, 1 gate fail/no log metrics/replay mismatch, 2 error."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--selftest", action="store_true",
                        help="run synthetic self-tests")
    sub = parser.add_subparsers(dest="command")

    compare = sub.add_parser("compare", help="compare fixture/current or real/generated frames")
    compare.add_argument("--reference", required=True, metavar="PATH",
                         help="reference directory, image file or image glob")
    compare.add_argument("--current", required=True, metavar="PATH",
                         help="current directory, image file or image glob")
    compare.add_argument("--pixel-delta", type=int, default=DEFAULT_PIXEL_DELTA,
                         metavar="N",
                         help=f"max channel delta counted unchanged (default {DEFAULT_PIXEL_DELTA})")
    compare.add_argument("--edge-threshold", type=float, default=DEFAULT_EDGE_THRESHOLD,
                         metavar="F",
                         help="edge magnitude (> threshold) for ghosting proxy "
                              f"(default {DEFAULT_EDGE_THRESHOLD})")
    compare.add_argument("--ghost-edge-fraction", type=float,
                         default=DEFAULT_GHOST_EDGE_FRACTION, metavar="F",
                         help="current edge < F * reference edge counts as loss "
                              f"(default {DEFAULT_GHOST_EDGE_FRACTION})")
    compare.add_argument("--hud-crop", action="append", default=None, metavar="L,T,R,B",
                         help="normalized HUD crop; repeatable or ';'-separated "
                              f"(default {';'.join(DEFAULT_HUD_CROPS)})")
    compare.add_argument("--backend", choices=("auto", "numpy", "pillow"),
                         default="auto", help="image metrics backend (default auto)")
    _add_out_args(compare)

    log = sub.add_parser("log", help="parse MVFG and drain-stats/frame-times from a log")
    log.add_argument("--log", required=True, metavar="FILE", help="Kyty/jogar log file")
    _add_out_args(log)

    gate = sub.add_parser("gate", help="check threshold config against reports/log")
    gate.add_argument("--config", required=True, metavar="FILE",
                      help="JSON thresholds config")
    gate.add_argument("--report", metavar="FILE",
                      help="compare report JSON from 'compare --out report.json'")
    gate.add_argument("--log-report", metavar="FILE",
                      help="log report JSON from 'log --out log.json'")
    gate.add_argument("--log", metavar="FILE",
                      help="raw log file (alternative to --log-report)")
    _add_out_args(gate)

    replay = sub.add_parser("replay", help="emit or verify the deterministic hold-to-skip replay")
    replay.add_argument("--out", metavar="PATH",
                        help="write the deterministic replay text to PATH")
    replay.add_argument("--check", metavar="PATH",
                        help="verify PATH matches the deterministic replay (exit 1 on mismatch)")
    replay.add_argument("--json", action="store_true",
                        help="print a JSON summary instead of text")
    return parser


def cmd_replay(args) -> int:
    expected = expected_replay_text()
    wrote = None
    if args.out:
        out = Path(args.out)
        try:
            if out.parent and not out.parent.exists():
                out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(expected, encoding="ascii", newline="\n")
        except OSError as exc:
            raise FrameMetricsError(f"could not write replay {out.name}: {exc}") from exc
        wrote = out.name
    info = replay_report(args.check if args.check else None)
    if args.out:
        info["wrote"] = wrote
    if not args.out and not args.check:
        if args.json:
            info["content"] = expected
            print(json.dumps(info, indent=2))
        else:
            sys.stdout.write(expected)
        return 0
    if args.json:
        print(json.dumps(info, indent=2))
    else:
        sys.stdout.write(format_replay_text(info) + "\n")
        if wrote:
            print(f"wrote {wrote}")
    if args.check and info.get("matches_expected") is not True:
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.selftest or args.command == "selftest":
            try:
                return selftest()
            except AssertionError as exc:
                print(f"selftest failed: {exc}", file=sys.stderr)
                return 1
            except FrameMetricsError as exc:
                print(f"selftest error: {exc}", file=sys.stderr)
                return 2
        if args.command is None:
            parser.print_usage(sys.stderr)
            print("error: provide a subcommand (compare, log, gate, replay) "
                  "or --selftest", file=sys.stderr)
            return 2
        if args.command == "replay":
            return cmd_replay(args)
        if args.command == "compare":
            _load_pil()  # clear dependency error before discovering/writing
            report = compare_inputs(
                args.reference, args.current,
                backend=args.backend,
                pixel_delta=args.pixel_delta,
                edge_threshold=args.edge_threshold,
                ghost_edge_fraction=args.ghost_edge_fraction,
                hud_crops=args.hud_crop,
            )
            return _emit(report, format_compare_text, args)
        if args.command == "log":
            report = parse_log_file(args.log)
            if (not report["mvfg"]["available"]
                    and not report["bench"]["summary"]["available"]):
                # still report honestly; exit 1 signals no metrics were parsed
                _emit(report, format_log_text, args)
                return 1
            return _emit(report, format_log_text, args)
        if args.command == "gate":
            result = run_gate(args.config, args.report, args.log,
                              args.log_report)
            _emit(result, format_gate_text, args)
            return 0 if result["passed"] else 1
        parser.print_usage(sys.stderr)
        return 2
    except FrameMetricsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
