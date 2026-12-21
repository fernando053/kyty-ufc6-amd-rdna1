#!/usr/bin/env python3
"""Visual regression and heuristic bright-region check for UFC6-Kyty captures.

Requires Pillow (PIL) for image processing:
  python -m pip install pillow

Usage:
  python tools/visual_regression.py --baseline A.png --candidate B.png [--threshold 0.08] [--json]
  python tools/visual_regression.py --hair-check IMG [--json]
  python tools/visual_regression.py --selftest

Compare mode
------------
Compares two same-size RGB captures pixel by pixel and reports:
* mean_abs_diff / mean_abs_diff_normalized (average per-channel absolute delta);
* changed_pixel_ratio (fraction of pixels whose max RGB channel delta exceeds
  --pixel-delta, default 24 of 255).
``--threshold`` (default 0.08) is the maximum allowed value for BOTH
changed_pixel_ratio and mean_abs_diff_normalized.  Exit code 0 = pass,
1 = regression, 2 = error.  This is pixel statistics only: it catches broad
or localized pixel changes, not whether a change is acceptable, and it does
not detect motion, flicker or geometry issues.

--hair-check IMG (heuristic bright-region check)
-----------------------------------------------
Measures the ratio of "bright low-saturation" pixels: pixels where
min(R,G,B) >= --hair-brightness (default 200) and
max(R,G,B) - min(R,G,B) <= --hair-saturation (default 32).  It reports that
ratio over the whole frame and over a central-upper crop (default
--hair-crop "0.25,0.05,0.75,0.55", normalized left,top,right,bottom).
If either ratio is above its threshold (--hair-threshold 0.18 for the crop,
--hair-whole-threshold 0.50 for the whole frame) the image is flagged for
human review (exit 1; 0 = no flag, 2 = error).

This is a HEURISTIC ONLY.  It does not detect faces, heads or hair, and it is
not a definitive test for white-hair or any other artifact: bright uniforms,
UI, lighting and white/grey backgrounds can trigger false positives.  Inspect
flagged frames manually.
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import tempfile
from pathlib import Path

TOOL_NAME = "tools/visual_regression.py"
SCHEMA = 1

DEFAULT_THRESHOLD = 0.08
DEFAULT_PIXEL_DELTA = 24

DEFAULT_HAIR_CROP = "0.25,0.05,0.75,0.55"
DEFAULT_HAIR_BRIGHTNESS = 200
DEFAULT_HAIR_SATURATION = 32
DEFAULT_HAIR_THRESHOLD = 0.18
DEFAULT_HAIR_WHOLE_THRESHOLD = 0.50

COMPARE_NOTE = (
    "Pixel comparison only: catches broad or localized pixel changes between two same-size "
    "RGB captures; it cannot judge whether a change is acceptable and does not detect "
    "motion/flicker. Capture both frames at the same resolution, quality and scene time."
)
CHANGED_NOTE = (
    "changed_pixel_ratio is the fraction of pixels whose maximum RGB channel delta exceeds "
    "pixel_delta. passed requires changed_pixel_ratio <= threshold AND "
    "mean_abs_diff_normalized <= threshold."
)
HAIR_NOTE = (
    "Heuristic only: counts pixels with min(R,G,B) >= brightness_min and "
    "max(R,G,B) - min(R,G,B) <= saturation_max. It does NOT detect faces, heads or hair and "
    "is NOT definitive; bright uniforms, UI, lighting or pale backgrounds can cause false "
    "positives. Confirm flagged frames visually."
)


class VisualToolError(Exception):
    """Expected user-facing error (missing Pillow, unreadable image, bad args)."""


def _load_pil():
    try:
        from PIL import Image, ImageChops, ImageStat
    except Exception as exc:  # ImportError or broken install
        raise VisualToolError(
            "Pillow (PIL) is required for tools/visual_regression.py. "
            "Install it with: python -m pip install pillow"
        ) from exc
    return Image, ImageChops, ImageStat


def _open_rgb(path: str):
    Image, _, _ = _load_pil()
    p = Path(path)
    if not p.is_file():
        raise VisualToolError(f"image not found: {path}")
    try:
        with Image.open(p) as im:
            im.load()
            # Flatten transparency over black so RGBA/LA captures compare consistently.
            if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
                rgba = im.convert("RGBA")
                flat = Image.new("RGB", rgba.size, (0, 0, 0))
                flat.paste(rgba, mask=rgba.getchannel("A"))
                return flat
            return im.convert("RGB")
    except Exception as exc:
        raise VisualToolError(f"could not read image {path}: {exc}") from exc


# ---------------------------------------------------------------------------
# Image comparison
# ---------------------------------------------------------------------------
def compare_images(
    baseline: str,
    candidate: str,
    threshold: float = DEFAULT_THRESHOLD,
    pixel_delta: int = DEFAULT_PIXEL_DELTA,
) -> dict:
    """Compare two same-size images; returns a JSON-serializable result dict."""
    if not (0.0 <= float(threshold) <= 1.0):
        raise VisualToolError(f"--threshold must be between 0 and 1 (got {threshold})")
    if not (0 <= int(pixel_delta) <= 255):
        raise VisualToolError(f"--pixel-delta must be between 0 and 255 (got {pixel_delta})")
    threshold = float(threshold)
    pixel_delta = int(pixel_delta)

    _, ImageChops, ImageStat = _load_pil()
    a = _open_rgb(baseline)
    b = _open_rgb(candidate)
    if a.size != b.size:
        raise VisualToolError(
            f"image dimensions differ: baseline {a.width}x{a.height} vs "
            f"candidate {b.width}x{b.height}; capture both at the same resolution"
        )
    width, height = a.size
    total_pixels = width * height

    diff = ImageChops.difference(a, b)
    stat = ImageStat.Stat(diff)
    mean_abs_diff = sum(stat.mean) / 3.0
    mean_abs_diff_norm = mean_abs_diff / 255.0

    dr, dg, db = diff.split()
    max_delta = ImageChops.lighter(ImageChops.lighter(dr, dg), db)
    changed_mask = max_delta.point(lambda v: 255 if v > pixel_delta else 0, mode="L")
    changed_pixels = int(changed_mask.histogram()[255])
    changed_ratio = changed_pixels / total_pixels if total_pixels else 0.0

    changed_ok = changed_ratio <= threshold
    mean_ok = mean_abs_diff_norm <= threshold
    passed = changed_ok and mean_ok
    return {
        "schema": SCHEMA,
        "tool": TOOL_NAME,
        "mode": "compare",
        "resolution": {"width": width, "height": height},
        "mean_abs_diff": round(mean_abs_diff, 3),
        "mean_abs_diff_normalized": round(mean_abs_diff_norm, 5),
        "changed_pixels": changed_pixels,
        "total_pixels": total_pixels,
        "changed_pixel_ratio": round(changed_ratio, 5),
        "pixel_delta": pixel_delta,
        "threshold": threshold,
        "checks": {
            "changed_pixel_ratio_ok": changed_ok,
            "mean_abs_diff_ok": mean_ok,
        },
        "passed": passed,
        "verdict": "pass" if passed else "regression",
        "notes": [COMPARE_NOTE, CHANGED_NOTE],
    }


# ---------------------------------------------------------------------------
# Heuristic bright low-saturation ("hair") check
# ---------------------------------------------------------------------------
def parse_crop(spec: str, width: int, height: int) -> tuple[int, int, int, int]:
    """Parse normalized 'left,top,right,bottom' fractions into a pixel box."""
    parts = [part.strip() for part in str(spec).split(",")]
    if len(parts) != 4:
        raise VisualToolError(
            "--hair-crop expects 4 comma-separated fractions: left,top,right,bottom "
            "(e.g. 0.25,0.05,0.75,0.55)"
        )
    try:
        left, top, right, bottom = (float(part) for part in parts)
    except ValueError as exc:
        raise VisualToolError(f"invalid --hair-crop values: {spec!r}") from exc
    if not (0.0 <= left < right <= 1.0 and 0.0 <= top < bottom <= 1.0):
        raise VisualToolError(
            "--hair-crop must satisfy 0 <= left < right <= 1 and 0 <= top < bottom <= 1 "
            f"(got {spec!r})"
        )
    x0 = max(0, min(width - 1, int(round(left * width))))
    y0 = max(0, min(height - 1, int(round(top * height))))
    x1 = max(1, min(width, int(round(right * width))))
    y1 = max(1, min(height, int(round(bottom * height))))
    if x1 <= x0 or y1 <= y0:
        raise VisualToolError(f"--hair-crop is empty for a {width}x{height} image (got {spec!r})")
    return x0, y0, x1, y1


def _bright_low_sat_counts(img, brightness_min: int, saturation_max: int):
    """Return (matching pixel count, total pixel count) using PIL channel masks."""
    _, ImageChops, _ = _load_pil()
    r, g, b = img.split()
    min_ch = ImageChops.darker(ImageChops.darker(r, g), b)
    max_ch = ImageChops.lighter(ImageChops.lighter(r, g), b)
    spread = ImageChops.subtract(max_ch, min_ch)
    bright = min_ch.point(lambda v: 255 if v >= brightness_min else 0, mode="L")
    low_sat = spread.point(lambda v: 255 if v <= saturation_max else 0, mode="L")
    mask = ImageChops.darker(bright, low_sat)
    pixel_count = int(mask.histogram()[255])
    return pixel_count, img.width * img.height


def hair_check(
    image_path: str,
    crop_spec: str = DEFAULT_HAIR_CROP,
    brightness_min: int = DEFAULT_HAIR_BRIGHTNESS,
    saturation_max: int = DEFAULT_HAIR_SATURATION,
    crop_threshold: float = DEFAULT_HAIR_THRESHOLD,
    whole_threshold: float = DEFAULT_HAIR_WHOLE_THRESHOLD,
) -> dict:
    """Heuristic ratio of bright low-saturation pixels (crop + whole frame)."""
    if not (0 <= int(brightness_min) <= 255):
        raise VisualToolError(f"--hair-brightness must be between 0 and 255 (got {brightness_min})")
    if not (0 <= int(saturation_max) <= 255):
        raise VisualToolError(f"--hair-saturation must be between 0 and 255 (got {saturation_max})")
    if not (0.0 <= float(crop_threshold) <= 1.0):
        raise VisualToolError(f"--hair-threshold must be between 0 and 1 (got {crop_threshold})")
    if not (0.0 <= float(whole_threshold) <= 1.0):
        raise VisualToolError(f"--hair-whole-threshold must be between 0 and 1 (got {whole_threshold})")
    brightness_min = int(brightness_min)
    saturation_max = int(saturation_max)
    crop_threshold = float(crop_threshold)
    whole_threshold = float(whole_threshold)

    img = _open_rgb(image_path)
    width, height = img.size
    x0, y0, x1, y1 = parse_crop(crop_spec, width, height)
    crop_img = img.crop((x0, y0, x1, y1))

    crop_pixels, crop_total = _bright_low_sat_counts(crop_img, brightness_min, saturation_max)
    whole_pixels, whole_total = _bright_low_sat_counts(img, brightness_min, saturation_max)
    crop_ratio = crop_pixels / crop_total if crop_total else 0.0
    whole_ratio = whole_pixels / whole_total if whole_total else 0.0
    flagged = crop_ratio > crop_threshold or whole_ratio > whole_threshold
    return {
        "schema": SCHEMA,
        "tool": TOOL_NAME,
        "mode": "hair_check",
        "heuristic": "bright low-saturation pixel ratio (central-upper crop and whole frame)",
        "definitive": False,
        "resolution": {"width": width, "height": height},
        "brightness_min": brightness_min,
        "saturation_max": saturation_max,
        "crop_fractions": {
            "left": round(x0 / width, 4),
            "top": round(y0 / height, 4),
            "right": round(x1 / width, 4),
            "bottom": round(y1 / height, 4),
        },
        "crop_requested": str(crop_spec),
        "crop_pixels": {
            "x0": x0, "y0": y0, "x1": x1, "y1": y1,
            "width": x1 - x0, "height": y1 - y0,
        },
        "crop_bright_low_saturation_pixels": crop_pixels,
        "crop_total_pixels": crop_total,
        "crop_bright_low_saturation_ratio": round(crop_ratio, 5),
        "whole_bright_low_saturation_pixels": whole_pixels,
        "whole_total_pixels": whole_total,
        "whole_bright_low_saturation_ratio": round(whole_ratio, 5),
        "crop_threshold": crop_threshold,
        "whole_threshold": whole_threshold,
        "flagged": flagged,
        "verdict": "review" if flagged else "no_flag",
        "notes": [HAIR_NOTE],
    }


# ---------------------------------------------------------------------------
# Human-readable output
# ---------------------------------------------------------------------------
def format_compare_text(result: dict) -> str:
    res = result["resolution"]
    return "\n".join([
        f"Visual comparison ({res['width']}x{res['height']}, RGB pixel statistics):",
        f"  mean abs diff: {result['mean_abs_diff']:.3f} / 255 "
        f"({result['mean_abs_diff_normalized']:.5f} normalized)",
        f"  changed pixels: {result['changed_pixels']} / {result['total_pixels']} "
        f"({result['changed_pixel_ratio'] * 100:.2f}%) with max channel delta > {result['pixel_delta']}",
        f"  threshold: changed_pixel_ratio and mean_abs_diff_normalized <= {result['threshold']} "
        f"(changed: {'ok' if result['checks']['changed_pixel_ratio_ok'] else 'FAIL'}, "
        f"mean: {'ok' if result['checks']['mean_abs_diff_ok'] else 'FAIL'})",
        f"  verdict: {'PASS' if result['passed'] else 'REGRESSION'}",
        "  note: pixel statistics only; not a semantic visual check (no motion/flicker detection).",
    ])


def format_hair_text(result: dict) -> str:
    res = result["resolution"]
    crop = result["crop_pixels"]
    return "\n".join([
        "Heuristic bright low-saturation region check (NOT face/head/hair detection; NOT definitive):",
        f"  resolution: {res['width']}x{res['height']}",
        f"  criterion: min(R,G,B) >= {result['brightness_min']} AND "
        f"max(R,G,B) - min(R,G,B) <= {result['saturation_max']}",
        f"  central-upper crop ({crop['x0']},{crop['y0']})-({crop['x1']},{crop['y1']}) px, "
        f"{crop['width']}x{crop['height']}): "
        f"{result['crop_bright_low_saturation_pixels']} / {result['crop_total_pixels']} "
        f"({result['crop_bright_low_saturation_ratio'] * 100:.2f}%) "
        f"[threshold {result['crop_threshold'] * 100:.1f}%]",
        f"  whole frame: {result['whole_bright_low_saturation_pixels']} / "
        f"{result['whole_total_pixels']} ({result['whole_bright_low_saturation_ratio'] * 100:.2f}%) "
        f"[threshold {result['whole_threshold'] * 100:.1f}%]",
        f"  verdict: {'REVIEW FLAG (heuristic)' if result['flagged'] else 'no bright low-saturation flag'}",
        "  note: may be hair, clothing, UI or lighting; confirm the frame visually. Not definitive.",
    ])


# ---------------------------------------------------------------------------
# Self-test (synthetic Pillow images)
# ---------------------------------------------------------------------------
def selftest() -> int:
    Image, _, _ = _load_pil()  # raises VisualToolError if Pillow is absent
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)

        # --- compare mode helpers -----------------------------------------
        base_img = Image.new("RGB", (100, 100), (20, 30, 40))
        base = tmp / "base.png"
        same = tmp / "same.png"
        small = tmp / "small.png"
        big = tmp / "big.png"
        tiny = tmp / "tiny.png"
        base_img.save(base)
        base_img.save(same)

        # 10x10 white patch = 100 / 10000 = 1% changed pixels.
        small_img = base_img.copy()
        small_img.paste((255, 255, 255), (0, 0, 10, 10))
        small_img.save(small)
        # 50x50 pale patch = 2500 / 10000 = 25% changed pixels.
        big_img = base_img.copy()
        big_img.paste((200, 200, 200), (0, 0, 50, 50))
        big_img.save(big)
        # 50x50 change of +10 per channel (below default pixel_delta 24).
        tiny_img = base_img.copy()
        tiny_img.paste((30, 40, 50), (0, 0, 50, 50))
        tiny_img.save(tiny)

        r_same = compare_images(str(base), str(same))
        assert r_same["mean_abs_diff"] == 0.0 and r_same["changed_pixels"] == 0
        assert r_same["changed_pixel_ratio"] == 0.0 and r_same["passed"] is True
        assert r_same["verdict"] == "pass"

        r_small = compare_images(str(base), str(small), threshold=0.08, pixel_delta=24)
        assert r_small["changed_pixels"] == 100, r_small
        assert abs(r_small["changed_pixel_ratio"] - 0.01) < 1e-6, r_small
        assert abs(r_small["mean_abs_diff"] - 2.25) < 0.01, r_small  # ((235+225+215)/3) * 0.01
        assert r_small["passed"] is True and r_small["verdict"] == "pass"

        r_small_fail = compare_images(str(base), str(small), threshold=0.005)
        assert r_small_fail["passed"] is False and r_small_fail["verdict"] == "regression"

        r_big = compare_images(str(base), str(big), threshold=0.08)
        assert abs(r_big["changed_pixel_ratio"] - 0.25) < 1e-6, r_big
        assert r_big["checks"]["changed_pixel_ratio_ok"] is False
        assert r_big["passed"] is False and r_big["verdict"] == "regression"

        r_tiny = compare_images(str(base), str(tiny), threshold=0.08, pixel_delta=24)
        assert r_tiny["changed_pixels"] == 0, r_tiny
        assert abs(r_tiny["mean_abs_diff"] - 2.5) < 0.01, r_tiny  # 25% area * 10 levels
        assert r_tiny["passed"] is True  # mean normalized ~0.0098 <= 0.08

        r_tiny_delta = compare_images(str(base), str(tiny), threshold=0.08, pixel_delta=5)
        assert r_tiny_delta["changed_pixels"] == 2500, r_tiny_delta
        assert r_tiny_delta["passed"] is False

        # Mean-diff threshold alone can fail even when pixel_delta hides every pixel.
        r_mean_fail = compare_images(str(base), str(tiny), threshold=0.005, pixel_delta=24)
        assert r_mean_fail["changed_pixels"] == 0
        assert r_mean_fail["checks"]["mean_abs_diff_ok"] is False
        assert r_mean_fail["passed"] is False

        small_size = tmp / "smallsize.png"
        Image.new("RGB", (50, 50), (0, 0, 0)).save(small_size)
        try:
            compare_images(str(base), str(small_size))
            raise AssertionError("expected dimension mismatch error")
        except VisualToolError as exc:
            assert "dimensions differ" in str(exc), str(exc)

        # --- heuristic bright-region check --------------------------------
        dark_path = tmp / "dark.png"
        Image.new("RGB", (100, 100), (10, 10, 10)).save(dark_path)
        h_dark = hair_check(str(dark_path))
        assert h_dark["crop_bright_low_saturation_pixels"] == 0
        assert h_dark["whole_bright_low_saturation_pixels"] == 0
        assert h_dark["flagged"] is False and h_dark["verdict"] == "no_flag"
        assert h_dark["definitive"] is False

        # Bright but slightly saturated (spread 35 > 32): excluded by default,
        # included when saturation_max is raised to 40.
        sat_path = tmp / "sat.png"
        Image.new("RGB", (100, 100), (255, 220, 220)).save(sat_path)
        h_sat = hair_check(str(sat_path))
        assert h_sat["whole_bright_low_saturation_pixels"] == 0, h_sat
        assert h_sat["flagged"] is False
        h_sat2 = hair_check(str(sat_path), saturation_max=40)
        assert h_sat2["whole_bright_low_saturation_pixels"] == 10000, h_sat2
        assert h_sat2["flagged"] is True  # whole ratio 1.0 > 0.50

        # White patch inside the default central-upper crop: 40x40 inside
        # (25,5)-(75,55) = 1600/2500 = 0.64, and 1600/10000 = 0.16 overall.
        white_path = tmp / "white.png"
        white_img = Image.new("RGB", (100, 100), (15, 15, 20))
        white_img.paste((250, 250, 250), (30, 10, 70, 50))
        white_img.save(white_path)
        h_white = hair_check(str(white_path))
        assert h_white["crop_total_pixels"] == 2500, h_white
        assert h_white["crop_bright_low_saturation_pixels"] == 1600, h_white
        assert abs(h_white["crop_bright_low_saturation_ratio"] - 0.64) < 1e-6
        assert h_white["whole_bright_low_saturation_pixels"] == 1600
        assert abs(h_white["whole_bright_low_saturation_ratio"] - 0.16) < 1e-6
        assert h_white["flagged"] is True and h_white["verdict"] == "review"
        assert h_white["definitive"] is False

        h_white_ok = hair_check(str(white_path), crop_threshold=0.9, whole_threshold=0.9)
        assert h_white_ok["flagged"] is False and h_white_ok["verdict"] == "no_flag"

        h_white_whole = hair_check(
            str(white_path), crop_spec="0,0,1,1", crop_threshold=0.9, whole_threshold=0.9
        )
        assert h_white_whole["crop_total_pixels"] == 10000
        assert h_white_whole["crop_bright_low_saturation_pixels"] == 1600

        try:
            parse_crop("1,2,3", 100, 100)
            raise AssertionError("expected crop parse error")
        except VisualToolError:
            pass
        try:
            hair_check(str(dark_path), crop_spec="0.8,0.1,0.2,0.5")
            raise AssertionError("expected inverted crop error")
        except VisualToolError:
            pass

        # --- CLI paths, JSON, exit codes, no path leaks -------------------
        def run_cli(argv):
            buf = io.StringIO()
            err = io.StringIO()
            from contextlib import redirect_stderr, redirect_stdout
            with redirect_stdout(buf), redirect_stderr(err):
                rc = main(argv)
            return rc, buf.getvalue(), err.getvalue()

        rc, out, _ = run_cli(["--baseline", str(base), "--candidate", str(same)])
        assert rc == 0 and "PASS" in out and td not in out, (rc, out)
        rc, out, _ = run_cli(["--baseline", str(base), "--candidate", str(big), "--threshold", "0.08"])
        assert rc == 1 and "REGRESSION" in out, (rc, out)
        rc, out, _ = run_cli(["--baseline", str(base), "--candidate", str(big),
                              "--threshold", "0.08", "--json"])
        assert rc == 1 and td not in out, (rc, out)
        parsed = json.loads(out)
        assert parsed["mode"] == "compare" and parsed["passed"] is False
        assert parsed["changed_pixels"] == 2500

        rc, out, _ = run_cli(["--hair-check", str(white_path), "--json"])
        assert rc == 1 and td not in out, (rc, out)
        parsed_h = json.loads(out)
        assert parsed_h["mode"] == "hair_check" and parsed_h["flagged"] is True
        assert parsed_h["definitive"] is False
        rc, out, _ = run_cli(["--hair-check", str(dark_path)])
        assert rc == 0 and "not definitive" in out.lower(), (rc, out)
        rc, out, _ = run_cli(["--hair-check", str(white_path), "--hair-threshold", "0.9",
                              "--hair-whole-threshold", "0.9", "--json"])
        assert rc == 0 and json.loads(out)["flagged"] is False

        rc, out, err = run_cli([])
        assert rc == 2 and "error:" in err, (rc, out, err)
        rc, out, err = run_cli(["--baseline", str(base), "--candidate", str(big),
                                "--hair-check", str(dark_path)])
        assert rc == 2 and "error:" in err, (rc, out, err)
        rc, out, err = run_cli(["--baseline", str(base)])
        assert rc == 2 and "error:" in err, (rc, out, err)

    print("visual_regression selftest ok")
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass
    parser = argparse.ArgumentParser(
        prog="visual_regression.py",
        description=(
            "Compare two same-size captures with pixel statistics (mean abs diff, changed pixel ratio) "
            "or run a heuristic bright low-saturation region check (not face/hair detection)."
        ),
        epilog=(
            "Compare exits 0=pass, 1=regression, 2=error. --hair-check exits 0=no flag, "
            "1=review flag, 2=error. Requires Pillow: python -m pip install pillow."
        ),
    )
    parser.add_argument("--baseline", metavar="A.png", help="baseline capture (compare mode)")
    parser.add_argument("--candidate", metavar="B.png", help="candidate capture (compare mode)")
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD,
                        help="max allowed changed_pixel_ratio and mean_abs_diff_normalized (default 0.08)")
    parser.add_argument("--pixel-delta", type=int, default=DEFAULT_PIXEL_DELTA,
                        help="max RGB channel delta counted as unchanged per pixel (0-255, default 24)")
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    parser.add_argument("--hair-check", metavar="IMG",
                        help="heuristic bright low-saturation check on one image (not definitive)")
    parser.add_argument("--hair-crop", default=DEFAULT_HAIR_CROP, metavar="L,T,R,B",
                        help="normalized central-upper crop fractions (default 0.25,0.05,0.75,0.55)")
    parser.add_argument("--hair-brightness", type=int, default=DEFAULT_HAIR_BRIGHTNESS,
                        help="min(R,G,B) for a bright pixel, 0-255 (default 200)")
    parser.add_argument("--hair-saturation", type=int, default=DEFAULT_HAIR_SATURATION,
                        help="max(R,G,B)-min(R,G,B) for a low-saturation pixel, 0-255 (default 32)")
    parser.add_argument("--hair-threshold", type=float, default=DEFAULT_HAIR_THRESHOLD,
                        help="crop bright low-saturation ratio review threshold (default 0.18)")
    parser.add_argument("--hair-whole-threshold", type=float, default=DEFAULT_HAIR_WHOLE_THRESHOLD,
                        help="whole-frame bright low-saturation ratio review threshold (default 0.50)")
    parser.add_argument("--selftest", action="store_true", help="run synthetic Pillow self-test")
    args = parser.parse_args(argv)

    if args.selftest:
        try:
            return selftest()
        except VisualToolError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2

    if args.hair_check:
        if args.baseline or args.candidate:
            parser.print_usage(sys.stderr)
            print("error: use either --hair-check IMG or --baseline/--candidate, not both", file=sys.stderr)
            return 2
    elif not (args.baseline and args.candidate):
        parser.print_usage(sys.stderr)
        print("error: provide --baseline A.png --candidate B.png, or --hair-check IMG", file=sys.stderr)
        return 2

    try:
        _load_pil()
        if args.hair_check:
            result = hair_check(
                args.hair_check,
                crop_spec=args.hair_crop,
                brightness_min=args.hair_brightness,
                saturation_max=args.hair_saturation,
                crop_threshold=args.hair_threshold,
                whole_threshold=args.hair_whole_threshold,
            )
            print(json.dumps(result, indent=2) if args.json else format_hair_text(result))
            return 1 if result["flagged"] else 0
        result = compare_images(
            args.baseline, args.candidate, threshold=args.threshold, pixel_delta=args.pixel_delta
        )
        print(json.dumps(result, indent=2) if args.json else format_compare_text(result))
        return 0 if result["passed"] else 1
    except VisualToolError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
