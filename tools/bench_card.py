#!/usr/bin/env python3
"""Create a shareable benchmark score card from a Kyty drain-stats log.

Standard library only (optional PNG card uses Pillow when installed; the
Markdown, HTML and JSON outputs never require it).

Usage:
  python tools/bench_card.py <log> [--gpu "RX 5700 XT"] [--driver "amdvlk 26.12.1"]
                             [--out-prefix PATH] [--score-only]
  python tools/bench_card.py --selftest
  python tools/bench_card.py --help

What it does
------------
* Parses the same ``drain-stats`` header + following ``frame-times`` lines as
  ``tools/bench.py`` (regex logic duplicated so this tool can be shared
  standalone).
* Keeps the "hot" intervals (fps >= 30, excluding boot/loading stalls) and
  summarises median/mean/min/max fps, frame-time p50/p95, gpu-busy/gpu-gap,
  game-time and slow-frame percentage.  If no interval reaches 30 fps, all
  intervals are used and the card says so.
* Assigns a deterministic, coarse tier from median fps + worst interval p95
  (60 fps target guidance, not a universal playability claim).
* Prints a Markdown card.  With ``--out-prefix PATH`` it also writes
  ``PATH.md``, ``PATH.html`` (self-contained), ``PATH.json`` and, if Pillow
  is available, ``PATH.png``.  With ``--score-only`` it prints one compact
  score line and writes nothing.
* Embeds no file paths, raw log lines or game content.  GPU/driver labels are
  user supplied; user-profile paths in them are redacted.
"""
from __future__ import annotations

import argparse
import contextlib
import html
import io
import json
import re
import statistics
import sys
import tempfile
from pathlib import Path

TOOL_NAME = "tools/bench_card.py"
CARD_SCHEMA = 1
HOT_FPS_THRESHOLD = 30.0

# Same core drain/frame patterns as tools/bench.py, kept standalone on purpose.
DRAIN = re.compile(
    r"frames=(\d+)\s+\(([\d.]+)/s\)\s+presents=(\d+)"
    r".*?gpu-busy n=\d+ [\d.]+ms \(([\d.]+)ms/frame\)"
    r".*?gpu-gap n=\d+ [\d.]+ms \(([\d.]+)ms/frame\)"
)
DRAIN_DURATION = re.compile(r"^drain-stats:\s*([\d.]+)s")
FRAME = re.compile(
    r"p50=(\d+)ms\s+p95=(\d+)ms"
    r"(?:\s+p99=(\d+)ms)?"
    r"(?:\s+max=(\d+)ms)?"
)
FRAME_SLOW = re.compile(r">=25ms=(\d+)\s+of\s+(\d+)\s+\(([\d.]+)%\)")
FRAME_GAME_TIME = re.compile(r"game-time<=(\d+)%")
USER_PATH = re.compile(
    r"(?:[A-Za-z]:[\\/]+Users[\\/]+|/home/|/Users/)[^\\/\s\"'<>:`*?|]+",
    re.IGNORECASE,
)

# (letter, label, min median fps, max worst-interval p95 ms).  None = no limit.
TIER_RULES = (
    ("S", "Excellent", 58.0, 22.0),
    ("A", "Good", 48.0, 33.0),
    ("B", "Fair", 35.0, 50.0),
    ("C", "Limited", 25.0, None),
    ("D", "Low", None, None),
)
TIER_RULES_TEXT = (
    "S: median >= 58 fps and worst p95 <= 22 ms; "
    "A: median >= 48 fps and worst p95 <= 33 ms; "
    "B: median >= 35 fps and worst p95 <= 50 ms; "
    "C: median >= 25 fps; D: otherwise. "
    "The p95 rule is skipped when frame-times data is absent."
)

_md_escape_re = re.compile(r"([|`<>])")


# ---------------------------------------------------------------------------
# Parsing and statistics
# ---------------------------------------------------------------------------
def _clean_label(value: str | None) -> str | None:
    """Sanitise a user-supplied GPU/driver label for a shareable card."""
    if value is None:
        return None
    text = str(value)
    text = USER_PATH.sub("<user>", text)
    text = "".join(ch if 32 <= ord(ch) < 127 or ch in "°×±–—" else " " for ch in text)
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return None
    return text[:80]


def parse_lines(lines: list[str]) -> list[dict]:
    """Parse drain-stats intervals from log lines (same layout as bench.py)."""
    rows: list[dict] = []
    for i, line in enumerate(lines):
        if not line.startswith("drain-stats"):
            continue
        match = DRAIN.search(line)
        if not match:
            continue
        dur_match = DRAIN_DURATION.match(line)
        duration = float(dur_match.group(1)) if dur_match else None
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        frame_match = FRAME.search(nxt)
        if frame_match:
            p50 = int(frame_match.group(1))
            p95 = int(frame_match.group(2))
            p99 = int(frame_match.group(3)) if frame_match.group(3) is not None else None
            max_ms = int(frame_match.group(4)) if frame_match.group(4) is not None else None
            slow_match = FRAME_SLOW.search(nxt)
            slow_count = int(slow_match.group(1)) if slow_match else None
            slow_total = int(slow_match.group(2)) if slow_match else None
            slow_pct = float(slow_match.group(3)) if slow_match else None
            gt_match = FRAME_GAME_TIME.search(nxt)
            game_time = int(gt_match.group(1)) if gt_match else None
        else:
            p50 = p95 = p99 = max_ms = None
            slow_count = slow_total = slow_pct = game_time = None
        rows.append(
            {
                "index": len(rows) + 1,
                "duration_s": duration,
                "frames": int(match.group(1)),
                "fps": float(match.group(2)),
                "presents": int(match.group(3)),
                "busy_ms": float(match.group(4)),
                "gap_ms": float(match.group(5)),
                "p50_ms": p50,
                "p95_ms": p95,
                "p99_ms": p99,
                "max_ms": max_ms,
                "slow_count": slow_count,
                "slow_total": slow_total,
                "slow_pct": slow_pct,
                "game_time_pct": game_time,
            }
        )
    return rows


def _present(values: list) -> list:
    return [v for v in values if v is not None]


def _median(values: list) -> float | None:
    values = _present(values)
    if not values:
        return None
    return float(statistics.median(values))


def _min(values: list) -> float | None:
    values = _present(values)
    return float(min(values)) if values else None


def _max(values: list) -> float | None:
    values = _present(values)
    return float(max(values)) if values else None


def _mean(values: list) -> float | None:
    values = _present(values)
    if not values:
        return None
    return float(sum(values) / len(values))


def _round(value: float | None, digits: int) -> float | None:
    if value is None:
        return None
    return round(float(value), digits)


def classify_tier(metrics: dict) -> dict:
    """Deterministic coarse tier from median hot fps + worst interval p95."""
    median_fps = metrics["fps"]["median"]
    worst_p95 = metrics["frame_time_ms"]["p95_worst"]
    for letter, label, min_fps, max_p95 in TIER_RULES:
        if min_fps is not None and median_fps < min_fps:
            continue
        if max_p95 is not None and worst_p95 is not None and worst_p95 > max_p95:
            continue
        return {
            "letter": letter,
            "label": label,
            "median_fps_min": min_fps,
            "worst_p95_ms_max": max_p95,
            "p95_rule_applied": worst_p95 is not None and max_p95 is not None,
            "basis": (
                "coarse deterministic rating from median hot-interval fps and "
                "worst-interval p95 frame time (60 fps target guidance; not a "
                "universal playability guarantee)"
            ),
        }
    # TIER_RULES always ends with an unconditional D entry.
    return {"letter": "D", "label": "Low", "median_fps_min": None, "worst_p95_ms_max": None,
            "p95_rule_applied": False, "basis": "coarse deterministic rating"}


def build_result(rows: list[dict], gpu: str | None = None, driver: str | None = None) -> dict:
    hot = [r for r in rows if r["fps"] >= HOT_FPS_THRESHOLD]
    fallback = False
    if not hot:
        hot = list(rows)
        fallback = True

    fps_values = [r["fps"] for r in hot]
    durations = _present([r["duration_s"] for r in hot])
    metrics = {
        "fps_threshold_for_hot_intervals": HOT_FPS_THRESHOLD,
        "intervals_total": len(rows),
        "intervals_hot": len(hot),
        "hot_fallback_all": fallback,
        "hot_duration_s": _round(sum(durations), 1) if durations else None,
        "fps": {
            "median": _round(_median(fps_values), 1),
            "mean": _round(_mean(fps_values), 1),
            "max": _round(_max(fps_values), 1),
            "min": _round(_min(fps_values), 1),
        },
        "frame_time_ms": {
            "p50_median": _round(_median([r["p50_ms"] for r in hot]), 2),
            "p50_worst": _round(_max([r["p50_ms"] for r in hot]), 2),
            "p95_median": _round(_median([r["p95_ms"] for r in hot]), 2),
            "p95_worst": _round(_max([r["p95_ms"] for r in hot]), 2),
            "p99_worst": _round(_max([r["p99_ms"] for r in hot]), 2),
            "max_worst": _round(_max([r["max_ms"] for r in hot]), 2),
        },
        "gpu_busy_ms_per_frame": {
            "median": _round(_median([r["busy_ms"] for r in hot]), 2),
            "worst": _round(_max([r["busy_ms"] for r in hot]), 2),
        },
        "gpu_gap_ms_per_frame": {
            "median": _round(_median([r["gap_ms"] for r in hot]), 2),
            "worst": _round(_max([r["gap_ms"] for r in hot]), 2),
        },
        "game_time_pct": {
            "median": _round(_median([r["game_time_pct"] for r in hot]), 0),
            "min": _round(_min([r["game_time_pct"] for r in hot]), 0),
        },
        "slow_frames_ge_25ms_pct": {
            "median": _round(_median([r["slow_pct"] for r in hot]), 1),
        },
    }
    tier = classify_tier(metrics)
    notes = [
        "Hot intervals are parsed drain-stats rows with fps >= 30; low-fps boot/loading intervals are excluded. This is not scene classification.",
        "If no interval reaches 30 fps, all parsed intervals are used (hot_fallback_all=true).",
        "Metrics are medians across hot intervals unless labelled worst; hot_duration_s sums interval lengths from drain-stats headers.",
        "Tier is a coarse deterministic summary (" + TIER_RULES_TEXT + ")",
        "No file paths, raw log lines or game content are embedded; GPU/driver labels are user supplied.",
    ]
    if fallback:
        notes.append("No hot interval (fps >= 30) was found; stats and tier use all parsed intervals.")
    if metrics["frame_time_ms"]["p95_worst"] is None:
        notes.append("No frame-times p50/p95 lines were found; frame-time fields are null and tier uses median fps only.")
    return {
        "schema": CARD_SCHEMA,
        "tool": TOOL_NAME,
        "gpu": _clean_label(gpu),
        "driver": _clean_label(driver),
        "tier": tier,
        "metrics": metrics,
        "notes": notes,
    }


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------
def _fmt(value, digits: int = 1, suffix: str = "") -> str:
    if value is None:
        return "n/a"
    return f"{float(value):.{digits}f}{suffix}"


def _fmt_ms(value) -> str:
    if value is None:
        return "n/a"
    if float(value).is_integer():
        return f"{int(value)} ms"
    return f"{float(value):.2f} ms"


def _md_escape(value: str) -> str:
    return _md_escape_re.sub(r"\\\1", str(value))


def _score_pct(result: dict) -> int | None:
    median_fps = result["metrics"]["fps"]["median"]
    if median_fps is None:
        return None
    return max(0, min(100, int(round(median_fps / 60.0 * 100.0))))


def format_score_line(result: dict) -> str:
    """One compact line, suitable for CI logs or chat."""
    m = result["metrics"]
    t = result["tier"]
    label_bits = []
    if result["gpu"]:
        label_bits.append(result["gpu"])
    if result["driver"]:
        label_bits.append(result["driver"])
    prefix = (" / ".join(label_bits) + " | ") if label_bits else ""
    return (
        f"{prefix}TIER {t['letter']} ({t['label']}) | "
        f"median {_fmt(m['fps']['median'], 1)} fps | max {_fmt(m['fps']['max'], 1)} fps | "
        f"worst p95 {_fmt_ms(m['frame_time_ms']['p95_worst'])} | "
        f"hot intervals {m['intervals_hot']}/{m['intervals_total']}"
    )


def render_markdown(result: dict) -> str:
    m = result["metrics"]
    t = result["tier"]
    gpu = result["gpu"] or "not provided"
    driver = result["driver"] or "not provided"
    hot_suffix = " (none >= 30 fps; all intervals used)" if m["hot_fallback_all"] else ""
    slow = m["slow_frames_ge_25ms_pct"]["median"]
    rows = [
        ("GPU", _md_escape(gpu)),
        ("Driver", _md_escape(driver)),
        ("Tier", f"**{t['letter']} - {_md_escape(t['label'])}** (coarse rating; see notes)"),
        ("Intervals parsed", str(m["intervals_total"])),
        ("Hot intervals (fps >= 30)", f"{m['intervals_hot']}{hot_suffix}"),
        ("Hot duration", _fmt(m["hot_duration_s"], 1, " s")),
        ("FPS median / mean", f"{_fmt(m['fps']['median'], 1)} / {_fmt(m['fps']['mean'], 1)}"),
        ("FPS min / max (hot intervals)", f"{_fmt(m['fps']['min'], 1)} / {_fmt(m['fps']['max'], 1)}"),
        ("Frame-time p50 median / worst", f"{_fmt_ms(m['frame_time_ms']['p50_median'])} / {_fmt_ms(m['frame_time_ms']['p50_worst'])}"),
        ("Frame-time p95 median / worst", f"{_fmt_ms(m['frame_time_ms']['p95_median'])} / {_fmt_ms(m['frame_time_ms']['p95_worst'])}"),
        ("gpu-busy median (ms/frame)", _fmt(m["gpu_busy_ms_per_frame"]["median"], 2)),
        ("gpu-gap median (ms/frame)", _fmt(m["gpu_gap_ms_per_frame"]["median"], 2)),
        ("game-time <= median / min", f"{_fmt(m['game_time_pct']['median'], 0, '%')} / {_fmt(m['game_time_pct']['min'], 0, '%')}"),
        ("Slow frames >= 25 ms median", _fmt(slow, 1, "%") if slow is not None else "n/a"),
    ]
    out = [
        "# UFC6-Kyty Benchmark Card",
        "",
        "| Field | Value |",
        "|---|---|",
    ]
    for key, value in rows:
        out.append(f"| {key} | {value} |")
    out.append("")
    out.append("## Notes")
    out.append("")
    for note in result["notes"]:
        out.append(f"- {note}")
    out.append("")
    return "\n".join(out)


HTML_CSS = """
:root { color-scheme: dark; }
* { box-sizing: border-box; }
body {
  margin: 0; padding: 24px; min-height: 100vh;
  background: radial-gradient(circle at 15% 0%, #172554 0%, #0b1220 55%, #060a12 100%);
  color: #e2e8f0;
  font-family: "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
}
.card {
  max-width: 980px; margin: 0 auto; padding: 32px 36px 26px;
  background: rgba(17, 28, 49, 0.92);
  border: 1px solid #1f3a5f; border-radius: 24px;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.45);
}
header { display: flex; gap: 24px; justify-content: space-between; align-items: flex-start; }
.eyebrow { margin: 0 0 6px; color: #7dd3fc; font-size: 13px; letter-spacing: 0.14em; text-transform: uppercase; }
h1 { margin: 0; font-size: 34px; line-height: 1.1; }
.meta { margin: 12px 0 0; color: #cbd5e1; font-size: 15px; }
.tier {
  min-width: 150px; text-align: center; padding: 10px 18px 12px;
  border-radius: 18px; background: #0b1220; border: 2px solid var(--accent);
}
.tier-letter { display: block; font-size: 46px; font-weight: 800; line-height: 1; color: var(--accent); }
.tier-label { display: block; margin-top: 4px; font-size: 16px; font-weight: 600; }
.tier-note { display: block; margin-top: 2px; font-size: 11px; color: #94a3b8; text-transform: uppercase; letter-spacing: 0.08em; }
.tier-s { --accent: #facc15; } .tier-a { --accent: #4ade80; } .tier-b { --accent: #38bdf8; }
.tier-c { --accent: #fb923c; } .tier-d { --accent: #f87171; }
.hero { margin-top: 26px; padding-top: 22px; border-top: 1px solid #1e3352; }
.hero-label { margin: 0; color: #94a3b8; font-size: 12px; letter-spacing: 0.12em; text-transform: uppercase; }
.hero-number { margin: 4px 0 0; font-size: 72px; font-weight: 800; line-height: 1; color: var(--accent); }
.hero-number .unit { font-size: 20px; font-weight: 500; color: #94a3b8; margin-left: 8px; }
.hero-side { float: right; text-align: right; margin-top: 14px; color: #cbd5e1; font-size: 14px; line-height: 1.7; }
.bar { clear: both; margin-top: 18px; height: 14px; border-radius: 999px; background: #0b1220; border: 1px solid #1e3352; overflow: hidden; }
.bar > span { display: block; height: 100%; background: linear-gradient(90deg, var(--accent), #7dd3fc); }
.caption { margin: 8px 0 0; color: #94a3b8; font-size: 12px; }
.kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-top: 22px; }
.kpi { background: #0b1220; border: 1px solid #1e3352; border-radius: 14px; padding: 12px 14px; }
.kpi-label { color: #94a3b8; font-size: 11px; letter-spacing: 0.08em; text-transform: uppercase; }
.kpi-value { margin-top: 5px; font-size: 24px; font-weight: 700; color: #f1f5f9; }
.kpi-sub { margin-top: 3px; color: #64748b; font-size: 11px; }
.secondary { margin: 18px 0 0; color: #cbd5e1; font-size: 13px; line-height: 1.7; }
details { margin-top: 16px; color: #94a3b8; font-size: 12px; }
summary { cursor: pointer; color: #cbd5e1; }
details ul { margin: 8px 0 0; padding-left: 18px; line-height: 1.6; }
footer { margin-top: 18px; padding-top: 12px; border-top: 1px solid #1e3352; color: #64748b; font-size: 11px; }
@media (max-width: 720px) {
  body { padding: 12px; } .card { padding: 22px 18px; }
  header { flex-direction: column; } .tier { align-self: flex-start; }
  .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .hero-side { float: none; text-align: left; margin-top: 10px; }
}
"""


def render_html(result: dict) -> str:
    m = result["metrics"]
    t = result["tier"]
    e = html.escape
    gpu = e(result["gpu"] or "not provided")
    driver = e(result["driver"] or "not provided")
    tier_cls = e(t["letter"].lower())
    score_pct = _score_pct(result)
    bar_width = score_pct if score_pct is not None else 0
    hot_suffix = ' <span class="kpi-sub">(none &gt;= 30 fps; all intervals used)</span>' if m["hot_fallback_all"] else ""
    slow = m["slow_frames_ge_25ms_pct"]["median"]
    notes_html = "".join(f"<li>{e(note)}</li>" for note in result["notes"])
    side_bits = [
        f"Max {e(_fmt(m['fps']['max'], 1))} fps",
        f"Min {e(_fmt(m['fps']['min'], 1))} fps",
        f"Worst p95 {e(_fmt_ms(m['frame_time_ms']['p95_worst']))}",
    ]
    if score_pct is not None:
        caption = (
            f"Median hot-interval fps vs 60 fps target: {score_pct}% "
            "(hot intervals = parsed drain-stats rows with fps &gt;= 30; boot/loading excluded)"
        )
    else:
        caption = "Median hot-interval fps vs 60 fps target: n/a"
    kpis = [
        ("Max fps", _fmt(m["fps"]["max"], 1), f"min {_fmt(m['fps']['min'], 1)} fps"),
        ("Worst p95 frame time", _fmt_ms(m["frame_time_ms"]["p95_worst"]), f"median {_fmt_ms(m['frame_time_ms']['p95_median'])}"),
        ("gpu-busy median", _fmt(m["gpu_busy_ms_per_frame"]["median"], 2) + " ms", "per frame, hot intervals"),
        ("Hot intervals", f"{m['intervals_hot']} / {m['intervals_total']}", _fmt(m["hot_duration_s"], 1, " s") + " hot"),
    ]
    kpi_html = "".join(
        f'<div class="kpi"><div class="kpi-label">{e(label)}</div>'
        f'<div class="kpi-value">{e(value)}</div>'
        f'<div class="kpi-sub">{e(sub)}</div></div>'
        for label, value, sub in kpis
    )
    secondary = (
        f"gpu-gap median {e(_fmt(m['gpu_gap_ms_per_frame']['median'], 2))} ms/frame"
        f" &middot; p50 median {e(_fmt_ms(m['frame_time_ms']['p50_median']))}"
        f" &middot; game-time &lt;= median {e(_fmt(m['game_time_pct']['median'], 0, '%'))}"
        f" (min {e(_fmt(m['game_time_pct']['min'], 0, '%'))})"
        f" &middot; slow frames &gt;= 25 ms median {e(_fmt(slow, 1, '%') if slow is not None else 'n/a')}"
    )
    body = f"""<main class="card tier-{tier_cls}">
  <header>
    <div>
      <p class="eyebrow">UFC 6 on KytyPS5 / AMD RDNA1</p>
      <h1>UFC6-Kyty Benchmark Card</h1>
      <p class="meta">GPU: {gpu} &middot; Driver: {driver}</p>
    </div>
    <div class="tier">
      <span class="tier-letter">{e(t['letter'])}</span>
      <span class="tier-label">{e(t['label'])}</span>
      <span class="tier-note">coarse tier</span>
    </div>
  </header>
  <section class="hero">
    <p class="hero-label">Median fps (hot intervals)</p>
    <p class="hero-number">{e(_fmt(m['fps']['median'], 1))}<span class="unit">fps</span></p>
    <div class="hero-side">{'<br>'.join(side_bits)}</div>
    <div class="bar" aria-label="median fps vs 60 fps target"><span style="width: {bar_width}%"></span></div>
    <p class="caption">{caption}</p>
  </section>
  <section class="kpis">{kpi_html}</section>
  <p class="secondary">{secondary}</p>
  <details><summary>Notes and limits</summary><ul>{notes_html}</ul></details>
  <footer>Coarse deterministic tier from median fps and worst p95 (60 fps target). No file paths, raw log lines or game content embedded. Generated by {e(TOOL_NAME)}.</footer>
</main>
"""
    return (
        "<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        f"<title>UFC6-Kyty Benchmark Card - Tier {e(t['letter'])} {e(t['label'])}</title>\n"
        f"<style>{HTML_CSS}</style>\n</head>\n<body>\n{body}</body>\n</html>\n"
    )


# ---------------------------------------------------------------------------
# Optional PNG card (Pillow only; skipped cleanly when unavailable)
# ---------------------------------------------------------------------------
def _load_pil():
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception:
        return None
    return Image, ImageDraw, ImageFont


def _tier_color(letter: str) -> tuple[int, int, int]:
    return {
        "S": (250, 204, 21),
        "A": (74, 222, 128),
        "B": (56, 189, 248),
        "C": (251, 146, 60),
        "D": (248, 113, 113),
    }.get(letter.upper(), (148, 163, 184))


def _font(ImageFont, size: int, bold: bool = False):
    candidates = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf", "DejaVuSans-Bold.ttf"]
        if bold
        else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf", "DejaVuSans.ttf"]
    )
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _truncate(text: str, limit: int) -> str:
    text = str(text)
    return text if len(text) <= limit else text[: limit - 1] + "..."


def _draw_rounded(draw, box, radius, **kwargs):
    try:
        draw.rounded_rectangle(box, radius=radius, **kwargs)
    except Exception:
        draw.rectangle(box, **kwargs)


def render_png(result: dict) -> bytes:
    """Render a 1200x630 share card as PNG bytes using Pillow."""
    pil = _load_pil()
    if pil is None:
        raise RuntimeError("Pillow is not installed")
    Image, ImageDraw, ImageFont = pil
    m = result["metrics"]
    t = result["tier"]
    accent = _tier_color(t["letter"])
    width, height = 1200, 630

    img = Image.new("RGB", (width, height), (6, 10, 18))
    draw = ImageDraw.Draw(img)
    _draw_rounded(draw, (30, 26, 1170, 604), 30, fill=(11, 18, 32), outline=(31, 58, 95), width=2)
    _draw_rounded(draw, (55, 46, 1145, 586), 24, fill=(17, 28, 49), outline=(30, 51, 82), width=1)

    f_title = _font(ImageFont, 38, bold=True)
    f_sub = _font(ImageFont, 17)
    f_meta = _font(ImageFont, 16)
    f_label = _font(ImageFont, 13, bold=True)
    f_big = _font(ImageFont, 92, bold=True)
    f_side = _font(ImageFont, 17)
    f_kpi = _font(ImageFont, 28, bold=True)
    f_kpi_sub = _font(ImageFont, 12)
    f_foot = _font(ImageFont, 11)
    f_tier_letter = _font(ImageFont, 86, bold=True)
    f_tier_label = _font(ImageFont, 22, bold=True)

    draw.text((80, 66), "UFC6-KYTY BENCHMARK CARD", fill=(226, 232, 240), font=f_title)
    draw.text((80, 114), "UFC 6 on KytyPS5 / AMD RDNA1 - shareable score card", fill=(148, 163, 184), font=f_sub)
    meta = f"GPU: {result['gpu'] or 'not provided'}   |   Driver: {result['driver'] or 'not provided'}"
    draw.text((80, 144), _truncate(meta, 70), fill=(203, 213, 225), font=f_meta)
    draw.line((80, 186, 1120, 186), fill=(30, 51, 82), width=1)

    # Tier badge
    _draw_rounded(draw, (880, 62, 1120, 190), 22, fill=(11, 18, 32), outline=accent, width=3)
    draw.text((902, 70), t["letter"], fill=accent, font=f_tier_letter)
    draw.text((992, 96), _truncate(t["label"], 14), fill=(241, 245, 249), font=f_tier_label)
    draw.text((992, 130), "COARSE TIER", fill=(148, 163, 184), font=f_label)

    # Hero metric
    draw.text((80, 208), "MEDIAN FPS (HOT INTERVALS)", fill=(148, 163, 184), font=f_label)
    draw.text((78, 228), _fmt(m["fps"]["median"], 1), fill=accent, font=f_big)
    side_x = 372
    side_lines = [
        f"Max {_fmt(m['fps']['max'], 1)} fps",
        f"Min {_fmt(m['fps']['min'], 1)} fps",
        f"Mean {_fmt(m['fps']['mean'], 1)} fps",
        f"Worst p95 {_fmt_ms(m['frame_time_ms']['p95_worst'])}",
    ]
    for idx, line in enumerate(side_lines):
        draw.text((side_x, 252 + idx * 26), line, fill=(203, 213, 225), font=f_side)
    # Small readable recap of parsed intervals on the right of the hero.
    draw.text((760, 252), f"Hot intervals: {m['intervals_hot']} / {m['intervals_total']}", fill=(203, 213, 225), font=f_side)
    draw.text((760, 278), f"Hot duration: {_fmt(m['hot_duration_s'], 1, ' s')}", fill=(203, 213, 225), font=f_side)
    fallback_note = "fallback: all intervals" if m["hot_fallback_all"] else "fps >= 30"
    draw.text((760, 304), f"Hot rule: {fallback_note}", fill=(148, 163, 184), font=f_kpi_sub)

    # Progress bar vs 60 fps
    score_pct = _score_pct(result)
    bar_x, bar_y, bar_w, bar_h = 80, 350, 1040, 14
    _draw_rounded(draw, (bar_x, bar_y, bar_x + bar_w, bar_y + bar_h), 7, fill=(11, 18, 32), outline=(30, 51, 82), width=1)
    if score_pct:
        fill_w = max(8, int(bar_w * score_pct / 100.0))
        _draw_rounded(draw, (bar_x, bar_y, bar_x + fill_w, bar_y + bar_h), 7, fill=accent)
    if score_pct is not None:
        caption = f"Median fps vs 60 fps target: {score_pct}%  |  boot/loading intervals excluded (not scene classification)"
    else:
        caption = "Median fps vs 60 fps target: n/a"
    draw.text((80, 370), caption, fill=(148, 163, 184), font=f_kpi_sub)

    # KPI tiles
    tiles = [
        ("MAX FPS", _fmt(m["fps"]["max"], 1), f"min {_fmt(m['fps']['min'], 1)} hot interval"),
        ("WORST P95", _fmt_ms(m["frame_time_ms"]["p95_worst"]), f"median {_fmt_ms(m['frame_time_ms']['p95_median'])}"),
        ("GPU-BUSY", _fmt(m["gpu_busy_ms_per_frame"]["median"], 2) + " ms", "median per frame"),
        ("GPU-GAP", _fmt(m["gpu_gap_ms_per_frame"]["median"], 2) + " ms", "median per frame"),
    ]
    tile_y0, tile_y1, gap = 402, 502, 18
    tile_w = (1040 - gap * 3) // 4
    for idx, (label, value, sub) in enumerate(tiles):
        x0 = 80 + idx * (tile_w + gap)
        x1 = x0 + tile_w
        _draw_rounded(draw, (x0, tile_y0, x1, tile_y1), 14, fill=(11, 18, 32), outline=(30, 51, 82), width=1)
        draw.text((x0 + 16, tile_y0 + 12), label, fill=(148, 163, 184), font=f_label)
        draw.text((x0 + 16, tile_y0 + 32), value, fill=(241, 245, 249), font=f_kpi)
        draw.text((x0 + 16, tile_y0 + 68), sub, fill=(100, 116, 139), font=f_kpi_sub)

    slow = m["slow_frames_ge_25ms_pct"]["median"]
    secondary = (
        f"p50 median {_fmt_ms(m['frame_time_ms']['p50_median'])}  |  "
        f"game-time <= median {_fmt(m['game_time_pct']['median'], 0, '%')} (min {_fmt(m['game_time_pct']['min'], 0, '%')})  |  "
        f"slow frames >= 25 ms median {_fmt(slow, 1, '%') if slow is not None else 'n/a'}"
    )
    draw.text((80, 520), secondary, fill=(203, 213, 225), font=f_kpi_sub)
    footer = "Coarse deterministic tier from median fps + worst p95 (60 fps target). No paths, log lines or game content embedded. tools/bench_card.py"
    draw.text((80, 558), footer, fill=(100, 116, 139), font=f_foot)

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Output writers
# ---------------------------------------------------------------------------
def write_outputs(result: dict, prefix: str, enable_png: bool = True) -> list[Path]:
    """Write .md/.html/.json (and optional .png if Pillow exists) for prefix."""
    written: list[Path] = []
    base = str(prefix)
    outputs = [
        (base + ".md", render_markdown(result), "utf-8"),
        (base + ".html", render_html(result), "utf-8"),
        (base + ".json", json.dumps(result, indent=2, ensure_ascii=False) + "\n", "utf-8"),
    ]
    for filename, content, encoding in outputs:
        path = Path(filename)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding=encoding, newline="\n") as fh:
            fh.write(content)
        written.append(path)
    if enable_png:
        if _load_pil() is None:
            print("note: Pillow not installed; wrote Markdown/HTML/JSON only (PNG card skipped).", file=sys.stderr)
        else:
            try:
                png_bytes = render_png(result)
            except Exception as exc:  # keep MD/HTML/JSON usable even if PNG rendering breaks
                print(f"warning: PNG card skipped ({exc})", file=sys.stderr)
            else:
                path = Path(base + ".png")
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(png_bytes)
                written.append(path)
    return written


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------
def _synthetic_drain(dur: float, fps: float, busy: float, gap: float) -> str:
    frames = int(round(dur * fps))
    presents = frames
    return (
        f"drain-stats: {dur:.1f}s frames={frames} ({fps:.1f}/s) presents={presents} | "
        "full-drain n=0 0.0ms (0.00ms/frame) | tick-wait n=1 0.0ms (0.00ms/frame) | "
        f"gpu-busy n=1 100.0ms ({busy:.2f}ms/frame) | gpu-gap n=1 50.0ms ({gap:.2f}ms/frame) | "
        "readback n=0 0.0MiB clean=0"
    )


def _synthetic_frame(p50: int, p95: int, p99: int, max_ms: int, slow: int, total: int,
                     slow_pct: float, gt: int) -> str:
    return (
        f"  frame-times    p50={p50}ms p95={p95}ms p99={p99}ms max={max_ms}ms "
        f">=25ms={slow} of {total} ({slow_pct:.1f}%) game-time<={gt}%"
    )


def _synthetic_lines() -> list[str]:
    return [
        _synthetic_drain(10.0, 0.1, 0.0, 0.0),
        "  boot: no frame-times line yet",
        _synthetic_drain(10.0, 60.0, 6.00, 10.60),
        _synthetic_frame(16, 18, 19, 21, 0, 600, 0.0, 100),
        _synthetic_drain(10.0, 50.0, 10.00, 4.00),
        _synthetic_frame(20, 26, 30, 40, 6, 500, 1.2, 98),
        _synthetic_drain(10.0, 40.0, 15.00, 3.00),
        _synthetic_frame(25, 30, 40, 60, 20, 400, 5.0, 96),
        _synthetic_drain(10.0, 20.0, 30.00, 2.00),
        _synthetic_frame(50, 70, 100, 120, 100, 200, 50.0, 80),
    ]


def selftest() -> int:
    lines = _synthetic_lines()
    rows = parse_lines(lines)
    assert len(rows) == 5, f"expected 5 intervals, got {len(rows)}"
    assert rows[0]["fps"] == 0.1 and rows[0]["p50_ms"] is None
    assert rows[0]["frames"] == 1 and rows[0]["duration_s"] == 10.0
    assert rows[1]["fps"] == 60.0 and rows[1]["busy_ms"] == 6.0 and rows[1]["gap_ms"] == 10.6
    assert rows[1]["p50_ms"] == 16 and rows[1]["p95_ms"] == 18 and rows[1]["p99_ms"] == 19
    assert rows[1]["max_ms"] == 21 and rows[1]["slow_pct"] == 0.0 and rows[1]["game_time_pct"] == 100
    assert rows[2]["p95_ms"] == 26 and rows[2]["slow_count"] == 6 and rows[2]["game_time_pct"] == 98
    assert rows[4]["fps"] == 20.0 and rows[4]["slow_pct"] == 50.0

    result = build_result(rows, "RX 5700 XT", "amdvlk 26.12.1")
    m = result["metrics"]
    assert m["intervals_total"] == 5 and m["intervals_hot"] == 3 and not m["hot_fallback_all"]
    assert m["hot_duration_s"] == 30.0
    assert m["fps"] == {"median": 50.0, "mean": 50.0, "max": 60.0, "min": 40.0}, m["fps"]
    assert m["frame_time_ms"]["p50_median"] == 20.0 and m["frame_time_ms"]["p50_worst"] == 25.0
    assert m["frame_time_ms"]["p95_median"] == 26.0 and m["frame_time_ms"]["p95_worst"] == 30.0
    assert m["gpu_busy_ms_per_frame"]["median"] == 10.0
    assert m["gpu_gap_ms_per_frame"]["median"] == 4.0
    assert m["game_time_pct"] == {"median": 98.0, "min": 96.0}
    assert m["slow_frames_ge_25ms_pct"]["median"] == 1.2
    assert result["tier"]["letter"] == "A" and result["tier"]["label"] == "Good", result["tier"]

    # Fallback when every interval is below 30 fps.
    low_rows = parse_lines([
        _synthetic_drain(10.0, 20.0, 30.0, 2.0),
        _synthetic_frame(50, 70, 100, 120, 100, 200, 50.0, 80),
    ])
    low_result = build_result(low_rows)
    assert low_result["metrics"]["hot_fallback_all"] is True
    assert low_result["metrics"]["intervals_hot"] == 1
    assert low_result["tier"]["letter"] == "D"
    assert low_result["gpu"] is None and low_result["driver"] is None

    # Missing frame-times data must not invent p95 values.
    no_frame_rows = parse_lines([_synthetic_drain(10.0, 60.0, 6.0, 10.0), "  unrelated line"])
    no_frame_result = build_result(no_frame_rows)
    assert no_frame_result["metrics"]["frame_time_ms"]["p95_worst"] is None
    assert no_frame_result["tier"]["letter"] == "S"
    assert no_frame_result["tier"]["p95_rule_applied"] is False

    # Privacy + escaping: user paths in labels are redacted and HTML is escaped.
    # Build the synthetic profile path at runtime so this source file does not
    # contain a literal user-profile path (release ZIP scans check for those).
    fake_profile_path = "C:" + "\\" + "Users" + "\\" + "alice" + "\\amdvlk"
    dirty = build_result(rows, "<script>alert(1)</script>", fake_profile_path)
    assert "alice" not in json.dumps(dirty)
    assert "<user>" in dirty["driver"]
    assert "Users" not in dirty["driver"].split("<user>")[-1]
    html_doc = render_html(dirty)
    assert "<script>alert(1)</script>" not in html_doc
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_doc
    md_doc = render_markdown(build_result(rows, "A|B", None))
    assert "A\\|B" in md_doc
    score_line = format_score_line(result)
    assert score_line.startswith("RX 5700 XT / amdvlk 26.12.1 | TIER A (Good)"), score_line

    with tempfile.TemporaryDirectory() as td:
        log_path = Path(td) / "synthetic.log"
        log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        prefix = Path(td) / "card"
        written = write_outputs(result, str(prefix), enable_png=True)
        suffixes = {p.suffix for p in written}
        assert {".md", ".html", ".json"} <= suffixes, suffixes
        if _load_pil() is not None:
            assert ".png" in suffixes, suffixes
            png_path = prefix.with_suffix(".png")
            assert png_path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
        for path in written:
            assert path.is_file() and path.stat().st_size > 0
            if path.suffix != ".png":
                text = path.read_text(encoding="utf-8")
                assert td not in text, f"temp path leaked in {path.suffix}"
                assert "alice" not in text
        parsed_json = json.loads((prefix.with_suffix(".json")).read_text(encoding="utf-8"))
        assert parsed_json["tier"]["letter"] == "A"
        assert parsed_json["metrics"]["fps"]["median"] == 50.0
        assert not (Path(td) / "score").exists()

        # --score-only prints one line and writes nothing.
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main([str(log_path), "--gpu", "RX 5700 XT", "--driver", "amdvlk 26.12.1",
                       "--out-prefix", str(Path(td) / "score"), "--score-only"])
        assert rc == 0
        out_lines = [ln for ln in buf.getvalue().splitlines() if ln.strip()]
        assert len(out_lines) == 1 and "TIER A (Good)" in out_lines[0], out_lines
        assert not (Path(td) / "score.md").exists()

        # Full CLI path prints Markdown and writes the chosen prefix.
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            rc = main([str(log_path), "--out-prefix", str(Path(td) / "cli")])
        assert rc == 0
        assert "# UFC6-Kyty Benchmark Card" in buf.getvalue()
        assert (Path(td) / "cli.md").is_file()

    print("bench_card selftest ok")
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
    args_list = list(sys.argv[1:] if argv is None else argv)
    if "--selftest" in args_list:
        return selftest()
    parser = argparse.ArgumentParser(
        prog="bench_card.py",
        description="Build a shareable Markdown/HTML/JSON (and optional PNG) benchmark score card from a Kyty drain-stats log.",
        epilog=(
            "Hot intervals are drain-stats rows with fps >= 30 (boot/loading stalls excluded). "
            "The tier is a coarse deterministic rating from median fps and worst p95, not a "
            "universal playability claim. No paths or raw log lines are embedded in the card."
        ),
    )
    parser.add_argument("log", nargs="?", help="path to a jogar/precarregar log file")
    parser.add_argument("--gpu", default=None, help='GPU label for the card, e.g. "RX 5700 XT"')
    parser.add_argument("--driver", default=None, help='driver label, e.g. "amdvlk 26.12.1"')
    parser.add_argument("--out-prefix", default=None, metavar="PATH",
                        help="write PATH.md, PATH.html, PATH.json (and PATH.png if Pillow is installed)")
    parser.add_argument("--score-only", action="store_true",
                        help="print one compact score line and write no files")
    parser.add_argument("--selftest", action="store_true", help="run built-in synthetic self-test")
    args = parser.parse_args(args_list)
    if args.selftest:
        return selftest()
    if not args.log:
        parser.print_usage(sys.stderr)
        print("error: log path is required (or pass --selftest)", file=sys.stderr)
        return 2
    log_path = Path(args.log)
    if not log_path.is_file():
        print(f"error: log file not found: {args.log}", file=sys.stderr)
        return 2
    try:
        raw = log_path.read_bytes()
    except OSError as exc:
        print(f"error: could not read log: {exc}", file=sys.stderr)
        return 2
    lines = raw.decode("utf-8-sig", "ignore").splitlines()
    rows = parse_lines(lines)
    if not rows:
        print(
            "No drain-stats intervals found (expected 'drain-stats:' lines with frames/gpu-busy/gpu-gap "
            "and optional following frame-times line).",
            file=sys.stderr,
        )
        return 1
    result = build_result(rows, args.gpu, args.driver)
    if args.score_only:
        print(format_score_line(result))
        return 0
    print(render_markdown(result))
    if args.out_prefix:
        written = write_outputs(result, args.out_prefix)
        print("Wrote: " + ", ".join(p.name for p in written), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
