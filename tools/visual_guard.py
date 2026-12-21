#!/usr/bin/env python3
"""Heuristic visual guard for a burst of screenshots (anti-white-hair / flicker).

Requires Pillow (PIL) for image processing; everything else is Python stdlib:
  python -m pip install pillow

Usage
-----
  python tools/visual_guard.py --frames <dir-or-glob> [--json] [--fail-on-anomaly]
  python tools/visual_guard.py --sequence <dir-or-glob> --baseline-dir <dir-or-glob>
  python tools/visual_guard.py --selftest

What it does
------------
* Discovers a burst of frames from a directory (images directly inside, or
  recursively if the directory has none directly), an image file or a glob.
  Frames are sorted in natural filename order (shot_020s.png < shot_045s.png <
  shot_100s.png).  This matches the `shots/shot_<NNN>s.png` captures produced by
  `tools/game_smoke.ps1 -RunGame` under `-ArtifactsDir`.
* Per frame computes a "bright low-saturation" pixel mask:
      min(R,G,B) >= --hair-brightness (default 200) AND
      max(R,G,B) - min(R,G,B) <= --hair-saturation (default 32)
  and reports the ratio (a) over the whole frame and (b) over a central-upper
  "hair-ish" crop configured as normalized fractions with --hair-crop
  (default "0.25,0.05,0.75,0.55", left,top,right,bottom).
* Flags white-hair anomalies when the crop ratio exceeds --hair-threshold
  (default 0.18) or the whole-frame ratio exceeds --hair-whole-threshold
  (default 0.50).  With --baseline-dir, also flags frames whose crop/whole
  ratio exceeds the baseline median plus a margin (--baseline-margin default
  0.05, --baseline-whole-margin default 0.10).
* Between consecutive frames computes changed-pixel ratio (pixels whose max
  RGB channel delta exceeds --pixel-delta, default 24) and mean absolute diff
  (0-255).  Flags flicker spikes when a pair is a robust outlier among the
  burst's own consecutive diffs (median + k*MAD and relative factor, with an
  absolute floor) or exceeds a threshold derived from the baseline sequence.
* --baseline-dir compares against a reference set of frames (same discovery
  rules).  One baseline frame compares hair ratios only; two or more baseline
  frames also provide temporal diff statistics for baseline-derived flicker
  checks.
* --json prints a machine-readable report; --fail-on-anomaly makes the process
  exit 1 when any anomaly is found (otherwise anomalies are reported with exit
  0).  Exit 2 = error, including missing Pillow.

Heuristic and limits (definitive=false)
---------------------------------------
This tool is NOT face/head/hair detection and NOT a definitive test.  The
"white-hair" signal is only a ratio of bright, low-saturation pixels and can
give false positives (white uniforms, UI, lights, bright backgrounds) and
false negatives (dark/grey hair, tinted artifacts).  A white patch that stays
in all frames is flagged per frame, while a single isolated frame with a large
change is reported as a flicker spike as well.  The generated smoke captures
are usually seconds apart (`shot_020s.png`, `shot_045s.png`), which is not a
true high-rate burst: pass closely spaced seconds to `-ScreenshotSeconds` (for
example `-ScreenshotSeconds 20,21,22,23,24,25`; duplicate seconds are
deduplicated) so consecutive frames are close enough for temporal/flicker
comparisons.  Robust self-outlier detection needs at least 3 consecutive
comparable pairs and a majority of stable pairs;
when flicker affects most pairs, compare against a same-scene baseline burst
because a uniformly flickering burst has no internal outlier.  Baseline frames
should come from the same scene, resolution, capture method and interval.
Consistent captures require the same resolution across compared frames;
consecutive frames with different sizes are reported as dimension_mismatch and
skipped for temporal diff.
"""
from __future__ import annotations

import argparse
import glob as glob_mod
import io
import json
import math
import re
import statistics
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

TOOL_NAME = "tools/visual_guard.py"
SCHEMA = 1

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff"}

DEFAULT_HAIR_CROP = "0.25,0.05,0.75,0.55"
DEFAULT_HAIR_BRIGHTNESS = 200
DEFAULT_HAIR_SATURATION = 32
DEFAULT_HAIR_THRESHOLD = 0.18
DEFAULT_HAIR_WHOLE_THRESHOLD = 0.50
DEFAULT_PIXEL_DELTA = 24

DEFAULT_FLICKER_K = 4.0
DEFAULT_FLICKER_REL_FACTOR = 2.5
DEFAULT_FLICKER_MIN_CHANGED = 0.02
DEFAULT_FLICKER_MIN_MEAN = 1.0

DEFAULT_BASELINE_HAIR_MARGIN = 0.05
DEFAULT_BASELINE_WHOLE_MARGIN = 0.10

MIN_SELF_OUTLIER_PAIRS = 3

HAIR_NOTE = (
    "Heuristic only: counts pixels with min(R,G,B) >= hair_brightness_min and "
    "max(R,G,B) - min(R,G,B) <= hair_saturation_max over the whole frame and a "
    "central-upper crop. It does NOT detect faces, heads or hair and is NOT "
    "definitive (definitive=false); white uniforms, UI, lighting or pale "
    "backgrounds can cause false positives and dark/grey/tinted hair artifacts "
    "can be missed. Confirm flagged frames visually."
)
FLICKER_NOTE = (
    "Flicker spikes are consecutive-frame pixel-diff outliers (changed-pixel ratio "
    "and mean abs diff vs the burst median/MAD, with absolute floors) or pairs "
    "exceeding thresholds derived from the baseline sequence. An isolated altered "
    "frame raises both adjacent pairs. Uniform flicker across the whole burst is "
    "only detected when --baseline-dir provides comparable reference pairs; few "
    "pairs or heavy normal motion limit sensitivity. This is not definitive."
)
BASELINE_NOTE = (
    "Baseline comparison uses baseline medians for hair ratios (plus margins) and, "
    "when the baseline has at least one comparable consecutive pair, baseline "
    "temporal-diff statistics for flicker thresholds. Baseline frames should be "
    "captured from the same scene, resolution, capture method and interval."
)
PATH_NOTE = (
    "Output sanitizes paths: analyzed frames appear as <frames>/... and baseline "
    "frames as <baseline>/...; full local paths are never printed."
)


class VisualGuardError(Exception):
    """Expected user-facing error (missing Pillow, bad input, unreadable image)."""


# ---------------------------------------------------------------------------
# Pillow loading
# ---------------------------------------------------------------------------
def _load_pil():
    try:
        from PIL import Image, ImageChops, ImageStat
    except Exception as exc:  # ImportError or broken install
        raise VisualGuardError(
            "Pillow (PIL) is required for tools/visual_guard.py. "
            "Install it with: python -m pip install pillow"
        ) from exc
    return Image, ImageChops, ImageStat


# ---------------------------------------------------------------------------
# Paths, labels and frame discovery
# ---------------------------------------------------------------------------
def _natural_key(text: str):
    parts = re.split(r"(\d+)", str(text).lower())
    key = []
    for part in parts:
        if part.isdigit():
            key.append((0, int(part)))
        else:
            key.append((1, part))
    return key


def _resolved(path) -> Path:
    try:
        return Path(path).resolve()
    except OSError:
        return Path(path).absolute()


def _label_for(path, root, token: str) -> str:
    p = _resolved(path)
    if root is not None:
        try:
            rel = p.relative_to(_resolved(root))
            rel_posix = rel.as_posix()
            if rel_posix and rel_posix != ".":
                return f"{token}/{rel_posix}"
        except (ValueError, OSError):
            pass
    name = p.name or "<frame>"
    return f"{token}/{name}"


def _glob_base_dir(pattern: str):
    magic = [pattern.find(ch) for ch in "*?[" if ch in pattern]
    if not magic:
        return None
    idx = min(magic)
    prefix = pattern[:idx]
    cut = max(prefix.rfind("/"), prefix.rfind("\\"))
    base = prefix[:cut] if cut >= 0 else "."
    if not base:
        base = "/" if prefix.startswith(("/", "\\")) else "."
    base_path = Path(base).expanduser()
    try:
        return base_path if base_path.is_dir() else None
    except OSError:
        return None


def discover_frames(spec, option_name: str, token: str):
    """Return [(path, sanitized_label), ...] in natural filename order."""
    text = str(spec).strip() if spec is not None else ""
    if not text:
        raise VisualGuardError(f"empty input for --{option_name}")

    entries = []
    root = None
    if any(ch in text for ch in "*?["):
        try:
            raw = glob_mod.glob(text, recursive=True)
        except (OSError, re.error):
            raw = []
        entries = [
            Path(match)
            for match in raw
            if Path(match).is_file() and Path(match).suffix.lower() in IMAGE_SUFFIXES
        ]
        root = _glob_base_dir(text)
    else:
        candidate = Path(text).expanduser()
        try:
            is_dir = candidate.is_dir()
            is_file = candidate.is_file()
        except OSError:
            is_dir = is_file = False
        if is_dir:
            root = candidate
            try:
                entries = [
                    q
                    for q in candidate.iterdir()
                    if q.is_file() and q.suffix.lower() in IMAGE_SUFFIXES
                ]
                if not entries:
                    entries = [
                        q
                        for q in candidate.rglob("*")
                        if q.is_file() and q.suffix.lower() in IMAGE_SUFFIXES
                    ]
            except OSError:
                entries = []
        elif is_file:
            root = candidate.parent
            entries = [candidate]

    if not entries:
        raise VisualGuardError(
            f"no image frames matched --{option_name} input; provide a directory, "
            "an image file, or a glob such as shots/*.png "
            "(supported: png, jpg, jpeg, bmp, webp, tif, tiff)"
        )

    labelled = []
    seen = set()
    for path in entries:
        key = str(_resolved(path)).lower()
        if key in seen:
            continue
        seen.add(key)
        labelled.append((path, _label_for(path, root, token)))
    labelled.sort(key=lambda item: _natural_key(item[1]))
    return labelled


# ---------------------------------------------------------------------------
# Parameter validation
# ---------------------------------------------------------------------------
def _validate_number(name: str, value, low: float, high: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise VisualGuardError(f"{name} must be a number between {low:g} and {high:g}") from exc
    if not math.isfinite(number) or not (low <= number <= high):
        raise VisualGuardError(
            f"{name} must be between {low:g} and {high:g} (got {number:g})"
        )
    return number


def _validate_int(name: str, value, low: int, high: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise VisualGuardError(f"{name} must be an integer between {low} and {high}") from exc
    if not (low <= number <= high):
        raise VisualGuardError(f"{name} must be between {low} and {high} (got {number})")
    return number


def _parse_crop_fractions(spec):
    parts = [part.strip() for part in str(spec).split(",")]
    if len(parts) != 4:
        raise VisualGuardError(
            "--hair-crop expects 4 comma-separated fractions: left,top,right,bottom "
            "(e.g. 0.25,0.05,0.75,0.55)"
        )
    try:
        left, top, right, bottom = (float(part) for part in parts)
    except ValueError as exc:
        raise VisualGuardError(
            "--hair-crop expects 4 numeric fractions: left,top,right,bottom "
            "(e.g. 0.25,0.05,0.75,0.55)"
        ) from exc
    values = (left, top, right, bottom)
    if not all(math.isfinite(v) for v in values):
        raise VisualGuardError(
            "--hair-crop fractions must be finite numbers (e.g. 0.25,0.05,0.75,0.55)"
        )
    if not (0.0 <= left < right <= 1.0 and 0.0 <= top < bottom <= 1.0):
        raise VisualGuardError(
            "--hair-crop must satisfy 0 <= left < right <= 1 and 0 <= top < bottom <= 1 "
            "(e.g. 0.25,0.05,0.75,0.55)"
        )
    return left, top, right, bottom


def _normalize_params(args) -> dict:
    crop = _parse_crop_fractions(args.hair_crop)
    left, top, right, bottom = crop
    params = {
        "crop_fractions": crop,
        "hair_crop_spec": f"{left:g},{top:g},{right:g},{bottom:g}",
        "hair_brightness": _validate_int("--hair-brightness", args.hair_brightness, 0, 255),
        "hair_saturation": _validate_int("--hair-saturation", args.hair_saturation, 0, 255),
        "hair_threshold": _validate_number("--hair-threshold", args.hair_threshold, 0.0, 1.0),
        "hair_whole_threshold": _validate_number(
            "--hair-whole-threshold", args.hair_whole_threshold, 0.0, 1.0
        ),
        "pixel_delta": _validate_int("--pixel-delta", args.pixel_delta, 0, 255),
        "flicker_k": _validate_number("--flicker-k", args.flicker_k, 0.0, 100.0),
        "flicker_rel_factor": _validate_number(
            "--flicker-rel-factor", args.flicker_rel_factor, 1.0, 100.0
        ),
        "flicker_min_changed": _validate_number(
            "--flicker-min-changed", args.flicker_min_changed, 0.0, 1.0
        ),
        "flicker_min_mean": _validate_number(
            "--flicker-min-mean", args.flicker_min_mean, 0.0, 255.0
        ),
        "baseline_hair_margin": _validate_number(
            "--baseline-margin", args.baseline_margin, 0.0, 1.0
        ),
        "baseline_whole_margin": _validate_number(
            "--baseline-whole-margin", args.baseline_whole_margin, 0.0, 1.0
        ),
    }
    return params


def _public_parameters(params: dict) -> dict:
    left, top, right, bottom = params["crop_fractions"]
    return {
        "pixel_delta": params["pixel_delta"],
        "hair_crop_fractions": {
            "left": round(left, 6),
            "top": round(top, 6),
            "right": round(right, 6),
            "bottom": round(bottom, 6),
        },
        "hair_crop_spec": params["hair_crop_spec"],
        "hair_brightness_min": params["hair_brightness"],
        "hair_saturation_max": params["hair_saturation"],
        "hair_crop_threshold": round(params["hair_threshold"], 6),
        "hair_whole_threshold": round(params["hair_whole_threshold"], 6),
        "flicker_k": params["flicker_k"],
        "flicker_rel_factor": params["flicker_rel_factor"],
        "flicker_min_changed_pixel_ratio": params["flicker_min_changed"],
        "flicker_min_mean_abs_diff": params["flicker_min_mean"],
        "baseline_crop_margin": round(params["baseline_hair_margin"], 6),
        "baseline_whole_margin": round(params["baseline_whole_margin"], 6),
        "self_outlier_min_pairs": MIN_SELF_OUTLIER_PAIRS,
    }


# ---------------------------------------------------------------------------
# Image metrics
# ---------------------------------------------------------------------------
_GE_LUT_CACHE: dict = {}
_LE_LUT_CACHE: dict = {}
_GT_LUT_CACHE: dict = {}


def _ge_lut(value: int):
    lut = _GE_LUT_CACHE.get(value)
    if lut is None:
        lut = [255 if v >= value else 0 for v in range(256)]
        _GE_LUT_CACHE[value] = lut
    return lut


def _le_lut(value: int):
    lut = _LE_LUT_CACHE.get(value)
    if lut is None:
        lut = [255 if v <= value else 0 for v in range(256)]
        _LE_LUT_CACHE[value] = lut
    return lut


def _gt_lut(value: int):
    lut = _GT_LUT_CACHE.get(value)
    if lut is None:
        lut = [255 if v > value else 0 for v in range(256)]
        _GT_LUT_CACHE[value] = lut
    return lut


def _open_rgb(path, label: str):
    Image, _, _ = _load_pil()
    p = Path(path)
    if not p.is_file():
        raise VisualGuardError(f"frame not found: {label}")
    try:
        with Image.open(p) as im:
            im.load()
            # Flatten transparency over black so captures compare consistently.
            if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
                rgba = im.convert("RGBA")
                flat = Image.new("RGB", rgba.size, (0, 0, 0))
                flat.paste(rgba, mask=rgba.getchannel("A"))
                return flat
            return im.convert("RGB")
    except Exception as exc:
        # Do not include the raw Pillow message: it can embed the full local path.
        raise VisualGuardError(
            f"could not read frame {label} ({exc.__class__.__name__}); "
            "file is unreadable or not a supported image"
        ) from exc


def _crop_box(fracs, width: int, height: int):
    left, top, right, bottom = fracs
    x0 = max(0, min(width - 1, int(round(left * width))))
    y0 = max(0, min(height - 1, int(round(top * height))))
    x1 = max(1, min(width, int(round(right * width))))
    y1 = max(1, min(height, int(round(bottom * height))))
    if x1 <= x0 or y1 <= y0:
        raise VisualGuardError(
            f"--hair-crop is empty for a {width}x{height} frame"
        )
    return x0, y0, x1, y1


def _bright_low_sat_mask(img, brightness_min: int, saturation_max: int):
    _, ImageChops, _ = _load_pil()
    r, g, b = img.split()
    min_ch = ImageChops.darker(ImageChops.darker(r, g), b)
    max_ch = ImageChops.lighter(ImageChops.lighter(r, g), b)
    spread = ImageChops.subtract(max_ch, min_ch)
    bright = min_ch.point(_ge_lut(brightness_min), mode="L")
    low_sat = spread.point(_le_lut(saturation_max), mode="L")
    return ImageChops.darker(bright, low_sat)


def _frame_metrics(img, params: dict) -> dict:
    width, height = img.size
    x0, y0, x1, y1 = _crop_box(params["crop_fractions"], width, height)
    mask = _bright_low_sat_mask(
        img, params["hair_brightness"], params["hair_saturation"]
    )

    whole_pixels = int(mask.histogram()[255])
    whole_total = width * height
    crop_pixels = int(mask.crop((x0, y0, x1, y1)).histogram()[255])
    crop_total = (x1 - x0) * (y1 - y0)

    return {
        "resolution": {"width": width, "height": height},
        "crop_pixels": {
            "x0": x0,
            "y0": y0,
            "x1": x1,
            "y1": y1,
            "width": x1 - x0,
            "height": y1 - y0,
        },
        "hair_crop_bright_low_sat_pixels": crop_pixels,
        "hair_crop_total_pixels": crop_total,
        "hair_crop_ratio": (crop_pixels / crop_total) if crop_total else 0.0,
        "hair_whole_bright_low_sat_pixels": whole_pixels,
        "hair_whole_total_pixels": whole_total,
        "hair_whole_ratio": (whole_pixels / whole_total) if whole_total else 0.0,
    }


def _temporal_pair(prev_img, cur_img, prev_record: dict, cur_record: dict, pair_index: int, pixel_delta: int) -> dict:
    base = {
        "index": pair_index,
        "from": prev_record["name"],
        "to": cur_record["name"],
    }
    if prev_img.size != cur_img.size:
        base.update(
            {
                "comparable": False,
                "incomparable_reason": "resolution_mismatch",
                "from_resolution": prev_record["resolution"],
                "to_resolution": cur_record["resolution"],
                "changed_pixels": None,
                "total_pixels": None,
                "changed_pixel_ratio": None,
                "mean_abs_diff": None,
                "mean_abs_diff_normalized": None,
            }
        )
        return base

    _, ImageChops, ImageStat = _load_pil()
    width, height = prev_img.size
    total = width * height

    diff = ImageChops.difference(prev_img, cur_img)
    stat = ImageStat.Stat(diff)
    mean_abs = sum(stat.mean) / 3.0

    dr, dg, db = diff.split()
    max_delta = ImageChops.lighter(ImageChops.lighter(dr, dg), db)
    changed_mask = max_delta.point(_gt_lut(pixel_delta), mode="L")
    changed_pixels = int(changed_mask.histogram()[255])

    base.update(
        {
            "comparable": True,
            "changed_pixels": changed_pixels,
            "total_pixels": total,
            "changed_pixel_ratio": (changed_pixels / total) if total else 0.0,
            "mean_abs_diff": mean_abs,
            "mean_abs_diff_normalized": mean_abs / 255.0,
        }
    )
    return base


def _scan_frames(labelled, params: dict):
    """Load frames one by one, returning raw metrics records and raw pair records."""
    records = []
    pairs = []
    prev_img = None
    prev_record = None
    for index, (path, label) in enumerate(labelled):
        img = _open_rgb(path, label)
        metrics = _frame_metrics(img, params)
        record = {
            "index": index,
            "name": label,
            "metrics": metrics,
            "resolution": metrics["resolution"],
        }
        if prev_record is not None:
            pair = _temporal_pair(
                prev_img, img, prev_record, record, len(pairs), params["pixel_delta"]
            )
            pairs.append(pair)
        records.append(record)
        prev_img = img
        prev_record = record
    return records, pairs


# ---------------------------------------------------------------------------
# Statistics and evaluation
# ---------------------------------------------------------------------------
def _stats(values):
    if not values:
        return None
    ordered = sorted(values)
    count = len(ordered)
    median = statistics.median(ordered)
    mean = statistics.fmean(ordered)
    deviations = [abs(v - median) for v in ordered]
    mad = statistics.median(deviations)
    return {
        "count": count,
        "mean": mean,
        "median": median,
        "min": ordered[0],
        "max": ordered[-1],
        "mad": mad,
        "robust_sigma": mad * 1.4826,
    }


def _thresholds_from_stats(stats_block, params: dict) -> dict:
    k = params["flicker_k"]
    rel = params["flicker_rel_factor"]

    changed_stats = stats_block["changed_pixel_ratio"]
    mean_stats = stats_block["mean_abs_diff"]

    changed_median = changed_stats["median"]
    changed_threshold = max(
        changed_median + k * changed_stats["robust_sigma"],
        changed_median * rel,
        params["flicker_min_changed"],
    )
    mean_median = mean_stats["median"]
    mean_threshold = max(
        mean_median + k * mean_stats["robust_sigma"],
        mean_median * rel,
        params["flicker_min_mean"],
    )
    return {
        "changed_pixel_ratio": changed_threshold,
        "mean_abs_diff": mean_threshold,
    }


def _baseline_summary(records, pairs) -> dict:
    crop_values = [record["metrics"]["hair_crop_ratio"] for record in records]
    whole_values = [record["metrics"]["hair_whole_ratio"] for record in records]
    comparable = [pair for pair in pairs if pair["comparable"]]
    temporal = None
    if comparable:
        temporal = {
            "pair_count": len(pairs),
            "comparable_pair_count": len(comparable),
            "stats": {
                "changed_pixel_ratio": _stats(
                    [pair["changed_pixel_ratio"] for pair in comparable]
                ),
                "mean_abs_diff": _stats([pair["mean_abs_diff"] for pair in comparable]),
            },
        }
    return {
        "frame_count": len(records),
        "hair_crop_ratio": _stats(crop_values),
        "hair_whole_ratio": _stats(whole_values),
        "temporal": temporal,
    }


def _evaluate_hair(metrics: dict, params: dict, baseline) -> dict:
    crop_ratio = metrics["hair_crop_ratio"]
    whole_ratio = metrics["hair_whole_ratio"]

    reasons = []
    absolute_crop = crop_ratio > params["hair_threshold"]
    absolute_whole = whole_ratio > params["hair_whole_threshold"]
    if absolute_crop:
        reasons.append("crop_ratio_above_threshold")
    if absolute_whole:
        reasons.append("whole_ratio_above_threshold")

    baseline_data = None
    baseline_crop_flag = None
    baseline_whole_flag = None
    if baseline is not None:
        base_crop = baseline["hair_crop_ratio"]["median"]
        base_whole = baseline["hair_whole_ratio"]["median"]
        crop_delta = crop_ratio - base_crop
        whole_delta = whole_ratio - base_whole
        baseline_crop_flag = crop_delta > params["baseline_hair_margin"]
        baseline_whole_flag = whole_delta > params["baseline_whole_margin"]
        if baseline_crop_flag:
            reasons.append("crop_ratio_above_baseline")
        if baseline_whole_flag:
            reasons.append("whole_ratio_above_baseline")
        baseline_data = {
            "crop_median": base_crop,
            "whole_median": base_whole,
            "crop_delta": crop_delta,
            "whole_delta": whole_delta,
            "crop_threshold": base_crop + params["baseline_hair_margin"],
            "whole_threshold": base_whole + params["baseline_whole_margin"],
        }

    return {
        "crop_ratio": crop_ratio,
        "whole_ratio": whole_ratio,
        "absolute_flag": bool(absolute_crop or absolute_whole),
        "baseline_flag": (
            bool(baseline_crop_flag or baseline_whole_flag)
            if baseline is not None
            else None
        ),
        "baseline": baseline_data,
        "flagged": bool(reasons),
        "reasons": reasons,
    }


def _evaluate_temporal(pairs, baseline, params: dict) -> dict:
    comparable = [pair for pair in pairs if pair["comparable"]]
    candidate_stats = {
        "changed_pixel_ratio": _stats(
            [pair["changed_pixel_ratio"] for pair in comparable]
        ),
        "mean_abs_diff": _stats([pair["mean_abs_diff"] for pair in comparable]),
    }

    self_enabled = len(comparable) >= MIN_SELF_OUTLIER_PAIRS
    self_thresholds = (
        _thresholds_from_stats(candidate_stats, params) if self_enabled else None
    )

    baseline_thresholds = None
    if baseline is not None and baseline.get("temporal"):
        baseline_thresholds = _thresholds_from_stats(
            baseline["temporal"]["stats"], params
        )

    for pair in pairs:
        pair["flicker_spike"] = False
        pair["self_outlier"] = False
        pair["baseline_outlier"] = None
        pair["flicker_reasons"] = []
        if not pair["comparable"]:
            continue

        reasons = []
        self_outlier = False
        if self_thresholds is not None:
            if pair["changed_pixel_ratio"] > self_thresholds["changed_pixel_ratio"]:
                reasons.append("changed_pixel_ratio_self_outlier")
                self_outlier = True
            if pair["mean_abs_diff"] > self_thresholds["mean_abs_diff"]:
                reasons.append("mean_abs_diff_self_outlier")
                self_outlier = True

        baseline_outlier = None
        if baseline_thresholds is not None:
            baseline_outlier = False
            if pair["changed_pixel_ratio"] > baseline_thresholds["changed_pixel_ratio"]:
                reasons.append("changed_pixel_ratio_baseline_outlier")
                baseline_outlier = True
            if pair["mean_abs_diff"] > baseline_thresholds["mean_abs_diff"]:
                reasons.append("mean_abs_diff_baseline_outlier")
                baseline_outlier = True

        pair["self_outlier"] = self_outlier
        pair["baseline_outlier"] = baseline_outlier
        pair["flicker_reasons"] = reasons
        pair["flicker_spike"] = bool(reasons)

    return {
        "stats": candidate_stats,
        "self_enabled": self_enabled,
        "self_thresholds": self_thresholds,
        "baseline_thresholds": baseline_thresholds,
    }


# ---------------------------------------------------------------------------
# Serialization (rounded, path-sanitized)
# ---------------------------------------------------------------------------
def _r(value, digits: int = 5):
    if value is None:
        return None
    return round(float(value), digits)


def _round_stats(stats, digits: int = 5):
    if stats is None:
        return None
    out = {}
    for key, value in stats.items():
        if isinstance(value, float):
            out[key] = _r(value, digits)
        else:
            out[key] = value
    return out


def _serialize_thresholds(thresholds):
    if thresholds is None:
        return None
    return {
        "changed_pixel_ratio": _r(thresholds["changed_pixel_ratio"], 5),
        "mean_abs_diff": _r(thresholds["mean_abs_diff"], 3),
    }


def _serialize_baseline(records, summary_raw: dict) -> dict:
    temporal_raw = summary_raw["temporal"]
    temporal_out = None
    if temporal_raw is not None:
        temporal_out = {
            "consecutive_pair_count": temporal_raw["pair_count"],
            "comparable_pair_count": temporal_raw["comparable_pair_count"],
            "stats": {
                "changed_pixel_ratio": _round_stats(
                    temporal_raw["stats"]["changed_pixel_ratio"], 5
                ),
                "mean_abs_diff": _round_stats(
                    temporal_raw["stats"]["mean_abs_diff"], 3
                ),
            },
        }
    return {
        "frame_count": summary_raw["frame_count"],
        "frames": [record["name"] for record in records],
        "hair_crop_ratio": _round_stats(summary_raw["hair_crop_ratio"], 5),
        "hair_whole_ratio": _round_stats(summary_raw["hair_whole_ratio"], 5),
        "temporal": temporal_out,
    }


def _serialize_frame(record: dict, params: dict) -> dict:
    metrics = record["metrics"]
    hair = record["hair"]
    baseline_raw = hair["baseline"]
    baseline_out = None
    if baseline_raw is not None:
        baseline_out = {
            "crop_median": _r(baseline_raw["crop_median"], 5),
            "whole_median": _r(baseline_raw["whole_median"], 5),
            "crop_delta": _r(baseline_raw["crop_delta"], 5),
            "whole_delta": _r(baseline_raw["whole_delta"], 5),
            "crop_margin": _r(params["baseline_hair_margin"], 5),
            "whole_margin": _r(params["baseline_whole_margin"], 5),
            "crop_threshold": _r(baseline_raw["crop_threshold"], 5),
            "whole_threshold": _r(baseline_raw["whole_threshold"], 5),
        }

    return {
        "index": record["index"],
        "name": record["name"],
        "resolution": record["resolution"],
        "crop_pixels": metrics["crop_pixels"],
        "hair": {
            "criterion": (
                "min(R,G,B) >= hair_brightness_min AND "
                "max(R,G,B) - min(R,G,B) <= hair_saturation_max"
            ),
            "definitive": False,
            "brightness_min": params["hair_brightness"],
            "saturation_max": params["hair_saturation"],
            "crop_bright_low_sat_pixels": metrics["hair_crop_bright_low_sat_pixels"],
            "crop_total_pixels": metrics["hair_crop_total_pixels"],
            "crop_ratio": _r(metrics["hair_crop_ratio"], 5),
            "crop_threshold": _r(params["hair_threshold"], 5),
            "whole_bright_low_sat_pixels": metrics["hair_whole_bright_low_sat_pixels"],
            "whole_total_pixels": metrics["hair_whole_total_pixels"],
            "whole_ratio": _r(metrics["hair_whole_ratio"], 5),
            "whole_threshold": _r(params["hair_whole_threshold"], 5),
            "absolute_flag": hair["absolute_flag"],
            "baseline_flag": hair["baseline_flag"],
            "baseline": baseline_out,
            "flagged": hair["flagged"],
            "reasons": list(hair["reasons"]),
        },
    }


def _serialize_pair(pair: dict) -> dict:
    out = {
        "index": pair["index"],
        "from": pair["from"],
        "to": pair["to"],
        "comparable": pair["comparable"],
        "flicker_spike": pair["flicker_spike"],
        "self_outlier": pair["self_outlier"],
        "baseline_outlier": pair["baseline_outlier"],
        "flicker_reasons": list(pair["flicker_reasons"]),
    }
    if not pair["comparable"]:
        out.update(
            {
                "incomparable_reason": pair["incomparable_reason"],
                "from_resolution": pair["from_resolution"],
                "to_resolution": pair["to_resolution"],
                "changed_pixels": None,
                "total_pixels": None,
                "changed_pixel_ratio": None,
                "mean_abs_diff": None,
                "mean_abs_diff_normalized": None,
            }
        )
    else:
        out.update(
            {
                "changed_pixels": pair["changed_pixels"],
                "total_pixels": pair["total_pixels"],
                "changed_pixel_ratio": _r(pair["changed_pixel_ratio"], 5),
                "mean_abs_diff": _r(pair["mean_abs_diff"], 3),
                "mean_abs_diff_normalized": _r(pair["mean_abs_diff_normalized"], 5),
            }
        )
    return out


# ---------------------------------------------------------------------------
# Analysis entry point
# ---------------------------------------------------------------------------
def analyze_sequence(frames_spec, baseline_spec, params: dict) -> dict:
    frame_entries = discover_frames(frames_spec, "frames", "<frames>")
    baseline_entries = None
    if baseline_spec is not None and str(baseline_spec).strip():
        baseline_entries = discover_frames(baseline_spec, "baseline-dir", "<baseline>")

    frame_records, frame_pairs = _scan_frames(frame_entries, params)

    baseline_summary_raw = None
    baseline_out = None
    if baseline_entries is not None:
        baseline_records, baseline_pairs = _scan_frames(baseline_entries, params)
        baseline_summary_raw = _baseline_summary(baseline_records, baseline_pairs)
        baseline_out = _serialize_baseline(baseline_records, baseline_summary_raw)

    for record in frame_records:
        record["hair"] = _evaluate_hair(record["metrics"], params, baseline_summary_raw)

    temporal_eval = _evaluate_temporal(frame_pairs, baseline_summary_raw, params)

    anomalies = []
    for record in frame_records:
        hair = record["hair"]
        if hair["flagged"]:
            anomalies.append(
                {
                    "type": "white_hair_heuristic",
                    "frame_index": record["index"],
                    "frame": record["name"],
                    "crop_ratio": _r(hair["crop_ratio"], 5),
                    "whole_ratio": _r(hair["whole_ratio"], 5),
                    "crop_threshold": _r(params["hair_threshold"], 5),
                    "whole_threshold": _r(params["hair_whole_threshold"], 5),
                    "absolute_flag": hair["absolute_flag"],
                    "baseline_flag": hair["baseline_flag"],
                    "reasons": list(hair["reasons"]),
                    "definitive": False,
                }
            )

    dimension_mismatches = 0
    for pair in frame_pairs:
        if not pair["comparable"]:
            dimension_mismatches += 1
            anomalies.append(
                {
                    "type": "dimension_mismatch",
                    "pair_index": pair["index"],
                    "from": pair["from"],
                    "to": pair["to"],
                    "from_resolution": pair["from_resolution"],
                    "to_resolution": pair["to_resolution"],
                    "detail": "consecutive frames differ in size; temporal diff skipped",
                    "definitive": False,
                }
            )
        elif pair["flicker_spike"]:
            anomalies.append(
                {
                    "type": "flicker_spike",
                    "pair_index": pair["index"],
                    "from": pair["from"],
                    "to": pair["to"],
                    "changed_pixel_ratio": _r(pair["changed_pixel_ratio"], 5),
                    "mean_abs_diff": _r(pair["mean_abs_diff"], 3),
                    "self_outlier": pair["self_outlier"],
                    "baseline_outlier": pair["baseline_outlier"],
                    "reasons": list(pair["flicker_reasons"]),
                    "definitive": False,
                }
            )

    comparable_pairs = [pair for pair in frame_pairs if pair["comparable"]]
    stats = temporal_eval["stats"]
    self_reason = None
    if not temporal_eval["self_enabled"]:
        self_reason = (
            f"needs at least {MIN_SELF_OUTLIER_PAIRS} comparable consecutive pairs "
            f"(got {len(comparable_pairs)})"
        )

    frame_flags = sum(1 for record in frame_records if record["hair"]["flagged"])
    spike_count = sum(1 for pair in frame_pairs if pair.get("flicker_spike"))

    result = {
        "schema": SCHEMA,
        "tool": TOOL_NAME,
        "mode": "sequence",
        "definitive": False,
        "heuristic_only": True,
        "heuristics": [
            "white_hair_heuristic: ratio of bright low-saturation pixels (whole frame + central-upper crop)",
            "temporal_diff_flicker: consecutive-frame changed-pixel ratio and mean abs diff outliers",
        ],
        "parameters": _public_parameters(params),
        "inputs": {
            "frame_count": len(frame_records),
            "baseline_frame_count": len(baseline_entries) if baseline_entries else 0,
            "baseline_provided": baseline_entries is not None,
        },
        "baseline": baseline_out,
        "frames": [_serialize_frame(record, params) for record in frame_records],
        "temporal": {
            "consecutive_pair_count": len(frame_pairs),
            "comparable_pair_count": len(comparable_pairs),
            "self_outlier_test": {
                "enabled": temporal_eval["self_enabled"],
                "min_pairs": MIN_SELF_OUTLIER_PAIRS,
                "comparable_pair_count": len(comparable_pairs),
                "reason": self_reason,
            },
            "stats": {
                "changed_pixel_ratio": _round_stats(
                    stats["changed_pixel_ratio"], 5
                ),
                "mean_abs_diff": _round_stats(stats["mean_abs_diff"], 3),
            },
            "thresholds": {
                "self": _serialize_thresholds(temporal_eval["self_thresholds"]),
                "baseline": _serialize_thresholds(temporal_eval["baseline_thresholds"]),
            },
            "pairs": [_serialize_pair(pair) for pair in frame_pairs],
            "spike_pair_indices": [
                pair["index"] for pair in frame_pairs if pair.get("flicker_spike")
            ],
        },
        "anomalies": anomalies,
        "anomaly_count": len(anomalies),
        "checks": {
            "white_hair_flags": frame_flags,
            "flicker_spikes": spike_count,
            "dimension_mismatches": dimension_mismatches,
        },
        "passed": len(anomalies) == 0,
        "verdict": "no_anomaly" if not anomalies else "anomaly",
        "notes": [HAIR_NOTE, FLICKER_NOTE, BASELINE_NOTE, PATH_NOTE],
    }
    return result


# ---------------------------------------------------------------------------
# Human-readable output
# ---------------------------------------------------------------------------
def _format_anomaly(anomaly: dict) -> str:
    kind = anomaly["type"]
    if kind == "white_hair_heuristic":
        return (
            f"white_hair_heuristic [{anomaly['frame_index']}] {anomaly['frame']}: "
            f"{', '.join(anomaly['reasons'])} "
            f"(crop={anomaly['crop_ratio']:.5f} threshold={anomaly['crop_threshold']:g}; "
            f"whole={anomaly['whole_ratio']:.5f} threshold={anomaly['whole_threshold']:g})"
        )
    if kind == "flicker_spike":
        return (
            f"flicker_spike [{anomaly['pair_index']}] {anomaly['from']} -> {anomaly['to']}: "
            f"{', '.join(anomaly['reasons'])} "
            f"(changed={anomaly['changed_pixel_ratio']:.5f}, "
            f"mean_abs={anomaly['mean_abs_diff']:.3f})"
        )
    if kind == "dimension_mismatch":
        fr = anomaly["from_resolution"]
        tr = anomaly["to_resolution"]
        return (
            f"dimension_mismatch [{anomaly['pair_index']}] {anomaly['from']} -> "
            f"{anomaly['to']}: {fr['width']}x{fr['height']} vs {tr['width']}x{tr['height']}"
        )
    return str(kind)


def format_text(result: dict) -> str:
    params = result["parameters"]
    inputs = result["inputs"]
    lines = [
        "Visual guard: heuristic white-hair / flicker analysis "
        "(definitive=false; NOT face/hair detection; verify frames visually)",
        f"  frames: {inputs['frame_count']} from <frames>; "
        + (
            f"baseline: {inputs['baseline_frame_count']} reference frame(s) from <baseline>"
            if inputs["baseline_provided"]
            else "baseline: none"
        ),
        f"  bright low-saturation criterion: min(R,G,B) >= {params['hair_brightness_min']} "
        f"AND max(R,G,B) - min(R,G,B) <= {params['hair_saturation_max']}",
        f"  hair crop fractions (left,top,right,bottom): {params['hair_crop_spec']}; "
        f"thresholds: crop > {params['hair_crop_threshold']:g}, "
        f"whole > {params['hair_whole_threshold']:g}",
    ]
    if result["baseline"] is not None:
        base = result["baseline"]
        lines.append(
            f"  baseline medians: crop={base['hair_crop_ratio']['median']:.5f}, "
            f"whole={base['hair_whole_ratio']['median']:.5f}; margins: "
            f"crop={params['baseline_crop_margin']:g}, "
            f"whole={params['baseline_whole_margin']:g}"
        )

    lines.append("  frames:")
    for frame in result["frames"]:
        hair = frame["hair"]
        status = "ok"
        if hair["flagged"]:
            status = "WHITE-HAIR FLAG (" + ", ".join(hair["reasons"]) + ")"
        res = frame["resolution"]
        lines.append(
            f"    [{frame['index']}] {frame['name']} {res['width']}x{res['height']} "
            f"crop={hair['crop_ratio']:.5f} whole={hair['whole_ratio']:.5f} {status}"
        )

    temporal = result["temporal"]
    lines.append(
        f"  temporal consecutive-frame diff (pixel delta > {params['pixel_delta']}): "
        f"{temporal['comparable_pair_count']} comparable / "
        f"{temporal['consecutive_pair_count']} pair(s)"
    )
    for pair in temporal["pairs"]:
        if not pair["comparable"]:
            lines.append(
                f"    [{pair['index']}] {pair['from']} -> {pair['to']} "
                "INCOMPARABLE (resolution mismatch)"
            )
            continue
        status = "ok"
        if pair["flicker_spike"]:
            status = "FLICKER SPIKE (" + ", ".join(pair["flicker_reasons"]) + ")"
        lines.append(
            f"    [{pair['index']}] {pair['from']} -> {pair['to']} "
            f"changed={pair['changed_pixel_ratio']:.5f} "
            f"mean_abs={pair['mean_abs_diff']:.3f} {status}"
        )

    changed_stats = temporal["stats"]["changed_pixel_ratio"]
    mean_stats = temporal["stats"]["mean_abs_diff"]
    if changed_stats is not None and mean_stats is not None:
        lines.append(
            f"  temporal stats: changed_pixel_ratio median={changed_stats['median']:.5f} "
            f"max={changed_stats['max']:.5f}; mean_abs_diff "
            f"median={mean_stats['median']:.3f} max={mean_stats['max']:.3f}"
        )
    self_thresholds = temporal["thresholds"]["self"]
    if self_thresholds is not None:
        lines.append(
            f"  self-outlier thresholds: changed_pixel_ratio > "
            f"{self_thresholds['changed_pixel_ratio']:g}, mean_abs_diff > "
            f"{self_thresholds['mean_abs_diff']:g}"
        )
    elif temporal["self_outlier_test"]["reason"]:
        lines.append(f"  self-outlier test: {temporal['self_outlier_test']['reason']}")
    baseline_thresholds = temporal["thresholds"]["baseline"]
    if baseline_thresholds is not None:
        lines.append(
            f"  baseline-derived thresholds: changed_pixel_ratio > "
            f"{baseline_thresholds['changed_pixel_ratio']:g}, mean_abs_diff > "
            f"{baseline_thresholds['mean_abs_diff']:g}"
        )

    lines.append(f"  anomalies: {result['anomaly_count']}")
    for anomaly in result["anomalies"]:
        lines.append("    - " + _format_anomaly(anomaly))

    verdict = "ANOMALY" if result["verdict"] == "anomaly" else "NO ANOMALY"
    lines.append(f"  verdict: {verdict} (heuristic; definitive=false)")
    lines.append(
        "  note: heuristic only, not definitive; confirm flagged frames visually. "
        "Output labels are sanitized (<frames>/..., <baseline>/...)."
    )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Self-test (synthetic Pillow frames)
# ---------------------------------------------------------------------------
def selftest() -> int:
    Image, _, _ = _load_pil()
    import random

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)

        def run_cli(argv):
            out_buf = io.StringIO()
            err_buf = io.StringIO()
            with redirect_stdout(out_buf), redirect_stderr(err_buf):
                rc = main(argv)
            return rc, out_buf.getvalue(), err_buf.getvalue()

        def make_scene():
            rnd = random.Random(1234)
            img = Image.new("RGB", (160, 120), (38, 48, 66))
            # Non-bright saturated texture blocks: never counted as bright low-sat.
            for i in range(10):
                x = (i * 29 + 7) % (160 - 12)
                y = (i * 19 + 11) % (120 - 12)
                color = (130 + rnd.randrange(65), 45 + rnd.randrange(40), 30 + rnd.randrange(30))
                img.paste(color, (x, y, x + 8, y + 8))
            return img

        def normal_frame(base_img, i):
            img = base_img.copy()
            x = 10 + (i * 12) % (160 - 24)
            img.paste((150, 60, 35), (x, 95, x + 4, 99))
            return img

        def white_hair_frame(base_img):
            img = base_img.copy()
            # 40x30 = 1200 px inside the default crop (40,6)-(120,66), total 4800 px.
            img.paste((246, 246, 246), (60, 15, 100, 45))
            return img

        def flicker_frame(base_img):
            img = base_img.copy()
            # 80x60 = 4800 px magenta: saturated (spread 190 > 32), not bright (min 40 < 200).
            img.paste((230, 40, 230), (20, 30, 100, 90))
            return img

        base = make_scene()

        # --- 1. Normal burst: stable, low motion, no hair pixels ----------
        normal_dir = tmp / "normal"
        normal_dir.mkdir()
        for i in range(6):
            normal_frame(base, i).save(normal_dir / f"shot_{i * 5:03d}s.png")

        rc, out, err = run_cli(["--frames", str(normal_dir), "--fail-on-anomaly"])
        assert rc == 0, (rc, out, err)
        assert "NO ANOMALY" in out and "definitive=false" in out.lower(), out
        assert td not in out and td not in err and str(normal_dir) not in out

        rc, out, err = run_cli(
            ["--frames", str(normal_dir), "--json", "--fail-on-anomaly"]
        )
        assert rc == 0, (rc, out, err)
        assert td not in out and str(normal_dir) not in out
        normal = json.loads(out)
        assert normal["definitive"] is False
        assert normal["passed"] is True and normal["verdict"] == "no_anomaly"
        assert normal["anomaly_count"] == 0 and normal["anomalies"] == []
        assert normal["inputs"]["frame_count"] == 6
        assert normal["inputs"]["baseline_provided"] is False
        assert normal["baseline"] is None
        assert len(normal["frames"]) == 6
        assert len(normal["temporal"]["pairs"]) == 5
        assert all(f["name"].startswith("<frames>/") for f in normal["frames"])
        assert all(f["hair"]["flagged"] is False for f in normal["frames"])
        assert normal["frames"][0]["hair"]["crop_ratio"] == 0.0
        assert normal["frames"][0]["hair"]["whole_ratio"] == 0.0
        assert normal["frames"][0]["hair"]["brightness_min"] == 200
        assert normal["frames"][0]["hair"]["saturation_max"] == 32
        assert normal["temporal"]["self_outlier_test"]["enabled"] is True
        assert normal["temporal"]["spike_pair_indices"] == []
        assert normal["temporal"]["thresholds"]["baseline"] is None
        assert all(p["flicker_spike"] is False for p in normal["temporal"]["pairs"])
        assert normal["parameters"]["hair_crop_spec"] == "0.25,0.05,0.75,0.55"

        # Alias --sequence behaves the same.
        rc, out, _ = run_cli(["--sequence", str(normal_dir), "--json"])
        assert rc == 0 and json.loads(out)["inputs"]["frame_count"] == 6

        # --- 2. Glob input + natural ordering ------------------------------
        order_dir = tmp / "order"
        order_dir.mkdir()
        for name in ("shot_100s.png", "shot_020s.png", "shot_045s.png"):
            base.save(order_dir / name)
        rc, out, err = run_cli(
            ["--frames", str(order_dir / "*.png"), "--json", "--fail-on-anomaly"]
        )
        assert rc == 0, (rc, out, err)
        parsed = json.loads(out)
        assert [f["name"] for f in parsed["frames"]] == [
            "<frames>/shot_020s.png",
            "<frames>/shot_045s.png",
            "<frames>/shot_100s.png",
        ], parsed["frames"]
        assert td not in out and str(order_dir) not in out

        # --- 3. White-hair-like sequence (persistent bright pale patch) ---
        white_dir = tmp / "white"
        white_dir.mkdir()
        white_img = white_hair_frame(base)
        for i in range(2):
            img = white_img.copy()
            img.paste((150, 60, 35), (10 + i * 5, 95, 14 + i * 5, 99))
            img.save(white_dir / f"shot_{i:03d}.png")

        rc, out, err = run_cli(["--frames", str(white_dir), "--json"])
        assert rc == 0, (rc, out, err)  # anomalies alone do not fail without flag
        assert td not in out
        white = json.loads(out)
        assert white["definitive"] is False
        assert white["verdict"] == "anomaly" and white["passed"] is False
        assert white["anomaly_count"] == 2, white["anomalies"]
        assert all(a["type"] == "white_hair_heuristic" for a in white["anomalies"])
        assert white["temporal"]["spike_pair_indices"] == []
        hair0 = white["frames"][0]["hair"]
        assert hair0["crop_bright_low_sat_pixels"] == 1200, hair0
        assert hair0["crop_total_pixels"] == 4800, hair0
        assert abs(hair0["crop_ratio"] - 0.25) < 1e-6, hair0
        assert abs(hair0["whole_ratio"] - 0.0625) < 1e-6, hair0
        assert hair0["absolute_flag"] is True
        assert hair0["baseline_flag"] is None
        assert hair0["flagged"] is True
        assert hair0["reasons"] == ["crop_ratio_above_threshold"], hair0["reasons"]
        assert hair0["definitive"] is False

        rc, out, _ = run_cli(
            ["--frames", str(white_dir), "--json", "--fail-on-anomaly"]
        )
        assert rc == 1 and json.loads(out)["anomaly_count"] == 2
        rc, out, _ = run_cli(["--frames", str(white_dir), "--fail-on-anomaly"])
        assert rc == 1 and "WHITE-HAIR FLAG" in out
        assert td not in out

        # Single-frame burst: white-hair flag still works, temporal test disabled.
        single_dir = tmp / "single"
        single_dir.mkdir()
        white_img.save(single_dir / "shot.png")
        rc, out, err = run_cli(
            ["--frames", str(single_dir), "--json", "--fail-on-anomaly"]
        )
        assert rc == 1, (rc, out, err)
        single = json.loads(out)
        assert single["inputs"]["frame_count"] == 1
        assert single["temporal"]["consecutive_pair_count"] == 0
        assert single["temporal"]["self_outlier_test"]["enabled"] is False
        assert single["temporal"]["thresholds"]["self"] is None
        assert single["anomaly_count"] == 1
        assert single["anomalies"][0]["type"] == "white_hair_heuristic"

        # Configurable thresholds/crop/brightness.
        rc, out, _ = run_cli(
            [
                "--frames", str(single_dir),
                "--json", "--fail-on-anomaly", "--hair-threshold", "0.3",
            ]
        )
        assert rc == 0 and json.loads(out)["anomaly_count"] == 0
        rc, out, _ = run_cli(
            [
                "--frames", str(single_dir),
                "--json", "--fail-on-anomaly",
                "--hair-crop", "0,0,1,1", "--hair-whole-threshold", "0.05",
            ]
        )
        assert rc == 1
        custom = json.loads(out)
        assert custom["frames"][0]["hair"]["reasons"] == ["whole_ratio_above_threshold"], custom["frames"][0]["hair"]
        rc, out, _ = run_cli(
            [
                "--frames", str(single_dir),
                "--json", "--fail-on-anomaly", "--hair-brightness", "250",
            ]
        )
        assert rc == 0
        assert json.loads(out)["frames"][0]["hair"]["crop_ratio"] == 0.0

        # --- 4. Flickering sequence: isolated altered frame ---------------
        flick_dir = tmp / "flicker"
        flick_dir.mkdir()
        for i in range(7):
            img = flicker_frame(base) if i == 3 else normal_frame(base, i)
            img.save(flick_dir / f"shot_{i:03d}.png")

        rc, out, err = run_cli(["--frames", str(flick_dir), "--json"])
        assert rc == 0, (rc, out, err)
        flick_ok = json.loads(out)
        assert flick_ok["anomaly_count"] == 2  # reported, but exit 0 without flag

        rc, out, err = run_cli(
            ["--frames", str(flick_dir), "--json", "--fail-on-anomaly"]
        )
        assert rc == 1, (rc, out, err)
        assert td not in out
        flick = json.loads(out)
        assert flick["definitive"] is False
        assert flick["temporal"]["spike_pair_indices"] == [2, 3], flick["temporal"]
        assert all(a["type"] == "flicker_spike" for a in flick["anomalies"])
        assert len(flick["anomalies"]) == 2
        pair2 = flick["temporal"]["pairs"][2]
        assert pair2["flicker_spike"] is True and pair2["self_outlier"] is True
        assert pair2["baseline_outlier"] is None
        assert "changed_pixel_ratio_self_outlier" in pair2["flicker_reasons"], pair2
        assert "mean_abs_diff_self_outlier" in pair2["flicker_reasons"], pair2
        assert flick["temporal"]["pairs"][0]["flicker_spike"] is False
        assert all(f["hair"]["flagged"] is False for f in flick["frames"])

        # --- 5. Baseline comparison: hair margin (below absolute threshold) -
        baseline_dir = tmp / "baseline"
        baseline_dir.mkdir()
        for i in range(4):
            normal_frame(base, i).save(baseline_dir / f"shot_{i:03d}.png")

        mild_dir = tmp / "mild"
        mild_dir.mkdir()
        mild = base.copy()
        # 20x16 = 320 px in default crop: ratio 320/4800 = 0.0667 > margin 0.05
        # but below absolute crop threshold 0.18; whole 320/19200 = 0.0167.
        mild.paste((212, 212, 212), (50, 20, 70, 36))
        mild.save(mild_dir / "shot.png")

        rc, out, err = run_cli(
            [
                "--frames", str(mild_dir),
                "--baseline-dir", str(baseline_dir),
                "--json", "--fail-on-anomaly",
            ]
        )
        assert rc == 1, (rc, out, err)
        assert td not in out and str(baseline_dir) not in out
        mild_result = json.loads(out)
        assert mild_result["baseline"]["frame_count"] == 4
        assert mild_result["baseline"]["frames"][0].startswith("<baseline>/")
        assert mild_result["baseline"]["hair_crop_ratio"]["median"] == 0.0
        assert mild_result["baseline"]["temporal"] is not None
        mild_hair = mild_result["frames"][0]["hair"]
        assert mild_hair["absolute_flag"] is False, mild_hair
        assert mild_hair["baseline_flag"] is True, mild_hair
        assert mild_hair["flagged"] is True
        assert mild_hair["reasons"] == ["crop_ratio_above_baseline"], mild_hair["reasons"]
        assert mild_result["anomalies"][0]["type"] == "white_hair_heuristic"
        assert all(a["reasons"] == ["crop_ratio_above_baseline"] for a in mild_result["anomalies"])

        # Larger margin suppresses the baseline flag.
        rc, out, _ = run_cli(
            [
                "--frames", str(mild_dir),
                "--baseline-dir", str(baseline_dir),
                "--baseline-margin", "0.1",
                "--json", "--fail-on-anomaly",
            ]
        )
        assert rc == 0 and json.loads(out)["anomaly_count"] == 0

        # Same burst as baseline: no anomalies.
        rc, out, err = run_cli(
            [
                "--frames", str(baseline_dir),
                "--baseline-dir", str(baseline_dir),
                "--json", "--fail-on-anomaly",
            ]
        )
        assert rc == 0, (rc, out, err)
        assert json.loads(out)["anomaly_count"] == 0

        # Single baseline frame: hair comparison only, no baseline temporal check.
        single_base = tmp / "single_base"
        single_base.mkdir()
        base.save(single_base / "shot.png")
        rc, out, _ = run_cli(
            [
                "--frames", str(mild_dir),
                "--baseline-dir", str(single_base),
                "--json", "--fail-on-anomaly",
            ]
        )
        assert rc == 1
        single_base_result = json.loads(out)
        assert single_base_result["baseline"]["frame_count"] == 1
        assert single_base_result["baseline"]["temporal"] is None
        assert single_base_result["temporal"]["thresholds"]["baseline"] is None
        assert single_base_result["frames"][0]["hair"]["baseline_flag"] is True

        # --- 6. Uniform flicker: caught only via baseline temporal stats ---
        uniform_dir = tmp / "uniform"
        uniform_dir.mkdir()
        for i in range(4):
            img = normal_frame(base, i) if i % 2 == 0 else flicker_frame(base)
            img.save(uniform_dir / f"shot_{i:03d}.png")

        rc, out, _ = run_cli(["--frames", str(uniform_dir), "--json"])
        uniform_alone = json.loads(out)
        assert rc == 0 and uniform_alone["anomaly_count"] == 0  # uniform diff has no self outlier
        assert uniform_alone["temporal"]["self_outlier_test"]["enabled"] is True

        rc, out, err = run_cli(
            [
                "--frames", str(uniform_dir),
                "--baseline-dir", str(baseline_dir),
                "--json", "--fail-on-anomaly",
            ]
        )
        assert rc == 1, (rc, out, err)
        uniform = json.loads(out)
        assert uniform["temporal"]["spike_pair_indices"] == [0, 1, 2], uniform["temporal"]
        for pair in uniform["temporal"]["pairs"]:
            assert pair["comparable"] is True
            assert pair["self_outlier"] is False, pair
            assert pair["baseline_outlier"] is True, pair
            assert pair["flicker_spike"] is True, pair
            assert "changed_pixel_ratio_baseline_outlier" in pair["flicker_reasons"], pair
        assert all(a["type"] == "flicker_spike" for a in uniform["anomalies"])

        # --- 7. Dimension mismatch between consecutive frames --------------
        mismatch_dir = tmp / "mismatch"
        mismatch_dir.mkdir()
        base.save(mismatch_dir / "a.png")
        base.resize((80, 60)).save(mismatch_dir / "b.png")
        rc, out, err = run_cli(
            ["--frames", str(mismatch_dir), "--json", "--fail-on-anomaly"]
        )
        assert rc == 1, (rc, out, err)
        mismatch = json.loads(out)
        assert mismatch["temporal"]["pairs"][0]["comparable"] is False
        assert mismatch["temporal"]["pairs"][0]["incomparable_reason"] == "resolution_mismatch"
        assert any(a["type"] == "dimension_mismatch" for a in mismatch["anomalies"])
        assert td not in out

        # --- 8. Error paths, sanitized, exit 2 ----------------------------
        bad_dir = tmp / "bad"
        bad_dir.mkdir()
        (bad_dir / "broken.png").write_text("not an image", encoding="utf-8")
        rc, out, err = run_cli(["--frames", str(bad_dir), "--json"])
        assert rc == 2 and "error:" in err, (rc, out, err)
        assert td not in err and str(bad_dir) not in err
        assert "<frames>/broken.png" in err, err

        rc, out, err = run_cli(["--frames", str(tmp / "does_not_exist")])
        assert rc == 2 and "error:" in err and td not in err

        rc, _, err = run_cli(["--frames", str(normal_dir), "--baseline-dir", str(tmp / "nope")])
        assert rc == 2 and "error:" in err and td not in err

        rc, _, err = run_cli(["--frames", str(normal_dir), "--hair-crop", "1,2,3"])
        assert rc == 2 and "error:" in err and td not in err
        rc, _, err = run_cli(["--frames", str(normal_dir), "--hair-crop", "0.8,0.1,0.2,0.5"])
        assert rc == 2 and "error:" in err and td not in err
        rc, _, err = run_cli(["--frames", str(normal_dir), "--hair-threshold", "1.5"])
        assert rc == 2 and "error:" in err
        rc, _, err = run_cli(["--frames", str(normal_dir), "--hair-brightness", "300"])
        assert rc == 2 and "error:" in err
        rc, _, err = run_cli(["--frames", str(normal_dir), "--flicker-k", "-1"])
        assert rc == 2 and "error:" in err
        rc, _, err = run_cli([])
        assert rc == 2 and "error:" in err

        # Missing Pillow: simulate an unavailable PIL module and expect exit 2.
        missing = object()
        saved_pil = sys.modules.get("PIL", missing)
        sys.modules["PIL"] = None  # type: ignore[assignment]
        try:
            rc, out, err = run_cli(["--frames", str(normal_dir), "--json"])
        finally:
            if saved_pil is missing:
                sys.modules.pop("PIL", None)
            else:
                sys.modules["PIL"] = saved_pil
        assert rc == 2 and "Pillow" in err and td not in err, (rc, out, err)

    print("visual_guard selftest ok")
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="visual_guard.py",
        description=(
            "Heuristic white-hair/flicker guard for a burst of screenshots "
            "(NOT definitive; verify flagged frames visually)."
        ),
        epilog=(
            "Exit codes: 0 = analysis completed (anomalies are reported but only fail the "
            "process with --fail-on-anomaly), 1 = anomalies found with --fail-on-anomaly, "
            "2 = error (bad input, unreadable image, or missing Pillow). "
            "Requires Pillow: python -m pip install pillow."
        ),
    )
    parser.add_argument(
        "--frames", "--sequence",
        dest="frames",
        metavar="DIR_OR_GLOB",
        help=(
            "burst of screenshots: a directory (direct images, or recursive if none direct), "
            "an image file, or a glob such as shots/*.png; natural filename order"
        ),
    )
    parser.add_argument(
        "--baseline-dir",
        metavar="DIR_OR_GLOB",
        help=(
            "optional reference set of frames (same input rules) for hair-ratio baseline "
            "medians and, with 2+ frames, temporal-diff thresholds"
        ),
    )
    parser.add_argument(
        "--json", action="store_true", help="print machine-readable JSON instead of text"
    )
    parser.add_argument(
        "--fail-on-anomaly",
        action="store_true",
        help="exit 1 when any anomaly is reported (default: report anomalies with exit 0)",
    )
    parser.add_argument(
        "--selftest", action="store_true", help="run synthetic Pillow self-test"
    )
    parser.add_argument(
        "--hair-crop",
        default=DEFAULT_HAIR_CROP,
        metavar="L,T,R,B",
        help=(
            "normalized central-upper crop fractions left,top,right,bottom "
            f"(default {DEFAULT_HAIR_CROP})"
        ),
    )
    parser.add_argument(
        "--hair-brightness",
        type=int,
        default=DEFAULT_HAIR_BRIGHTNESS,
        help=f"min(R,G,B) for a bright pixel, 0-255 (default {DEFAULT_HAIR_BRIGHTNESS})",
    )
    parser.add_argument(
        "--hair-saturation",
        type=int,
        default=DEFAULT_HAIR_SATURATION,
        help=(
            "max(R,G,B)-min(R,G,B) for a low-saturation pixel, 0-255 "
            f"(default {DEFAULT_HAIR_SATURATION})"
        ),
    )
    parser.add_argument(
        "--hair-threshold",
        type=float,
        default=DEFAULT_HAIR_THRESHOLD,
        help=f"crop bright-low-saturation ratio threshold (default {DEFAULT_HAIR_THRESHOLD})",
    )
    parser.add_argument(
        "--hair-whole-threshold",
        type=float,
        default=DEFAULT_HAIR_WHOLE_THRESHOLD,
        help=(
            "whole-frame bright-low-saturation ratio threshold "
            f"(default {DEFAULT_HAIR_WHOLE_THRESHOLD})"
        ),
    )
    parser.add_argument(
        "--pixel-delta",
        type=int,
        default=DEFAULT_PIXEL_DELTA,
        help=(
            "max RGB channel delta counted as unchanged per pixel for temporal "
            f"changed-pixel ratio, 0-255 (default {DEFAULT_PIXEL_DELTA})"
        ),
    )
    parser.add_argument(
        "--flicker-k",
        type=float,
        default=DEFAULT_FLICKER_K,
        help=(
            "robust outlier multiplier on MAD*1.4826 for temporal flicker spikes "
            f"(default {DEFAULT_FLICKER_K})"
        ),
    )
    parser.add_argument(
        "--flicker-rel-factor",
        type=float,
        default=DEFAULT_FLICKER_REL_FACTOR,
        help=(
            "minimum outlier multiple of the median temporal diff "
            f"(default {DEFAULT_FLICKER_REL_FACTOR})"
        ),
    )
    parser.add_argument(
        "--flicker-min-changed",
        type=float,
        default=DEFAULT_FLICKER_MIN_CHANGED,
        help=(
            "absolute floor for changed-pixel-ratio flicker threshold, 0-1 "
            f"(default {DEFAULT_FLICKER_MIN_CHANGED})"
        ),
    )
    parser.add_argument(
        "--flicker-min-mean",
        type=float,
        default=DEFAULT_FLICKER_MIN_MEAN,
        help=(
            "absolute floor for mean-abs-diff flicker threshold, 0-255 "
            f"(default {DEFAULT_FLICKER_MIN_MEAN})"
        ),
    )
    parser.add_argument(
        "--baseline-margin",
        type=float,
        default=DEFAULT_BASELINE_HAIR_MARGIN,
        help=(
            "absolute crop-ratio margin above the baseline median before flagging, 0-1 "
            f"(default {DEFAULT_BASELINE_HAIR_MARGIN})"
        ),
    )
    parser.add_argument(
        "--baseline-whole-margin",
        type=float,
        default=DEFAULT_BASELINE_WHOLE_MARGIN,
        help=(
            "absolute whole-frame ratio margin above the baseline median before flagging, 0-1 "
            f"(default {DEFAULT_BASELINE_WHOLE_MARGIN})"
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.selftest:
            try:
                return selftest()
            except AssertionError as exc:
                print(f"selftest failed: {exc}", file=sys.stderr)
                return 1
        if not args.frames:
            parser.print_usage(sys.stderr)
            print(
                "error: provide --frames <dir-or-glob> (alias: --sequence <dir-or-glob>) "
                "or --selftest",
                file=sys.stderr,
            )
            return 2

        _load_pil()
        params = _normalize_params(args)
        result = analyze_sequence(args.frames, args.baseline_dir, params)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(format_text(result))
        if args.fail_on_anomaly and result["anomaly_count"] > 0:
            return 1
        return 0
    except VisualGuardError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
