#!/usr/bin/env python3
"""Summarize Kyty drain-stats intervals from a jogar/precarregar log.

Usage: python tools/bench.py _Logs/jogar_YYYYMMDD_HHMMSS.log [--all]
"""
import re, sys

DRAIN = re.compile(r"frames=(\d+)\s+\(([\d.]+)/s\)\s+presents=(\d+).*?gpu-busy n=\d+ [\d.]+ms \(([\d.]+)ms/frame\).*?gpu-gap n=\d+ [\d.]+ms \(([\d.]+)ms/frame\)")
FRAME = re.compile(r"p50=(\d+)ms\s+p95=(\d+)ms.*?game-time<=(\d+)%")

def parse(lines):
    rows = []
    for i, line in enumerate(lines):
        if not line.startswith("drain-stats"):
            continue
        m = DRAIN.search(line)
        if not m:
            continue
        fps, busy, gap = float(m.group(2)), float(m.group(4)), float(m.group(5))
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        p = FRAME.search(nxt)
        p50, p95, gt = (int(p.group(1)), int(p.group(2)), int(p.group(3))) if p else (0, 0, 0)
        rows.append({"fps": fps, "busy": busy, "gap": gap, "p50": p50, "p95": p95, "gt": gt})
    return rows

def summarize(rows, show_all=False):
    if not rows:
        print("No drain-stats intervals found.")
        return 1
    hot = [r for r in rows if r["fps"] >= 30] or rows
    tail = hot if show_all else hot[-6:]
    print(f"{'fps':>6} {'busy ms':>8} {'gap ms':>7} {'p50':>4} {'p95':>4} {'game%':>6}")
    for r in tail:
        print(f"{r['fps']:6.1f} {r['busy']:8.2f} {r['gap']:7.2f} {r['p50']:4d} {r['p95']:4d} {r['gt']:6d}")
    fps = sorted(r["fps"] for r in hot)
    print(f"intervals={len(hot)} median_fps={fps[len(fps)//2]:.1f} max_fps={fps[-1]:.1f}")
    return 0

def selftest():
    sample = [
        "drain-stats: 10.0s frames=600 (60.0/s) presents=600 | full-drain n=0 0.0ms (0.00ms/frame) | tick-wait n=1 0.0ms (0.00ms/frame) | gpu-busy n=1 100.0ms (10.00ms/frame) | gpu-gap n=1 50.0ms (5.00ms/frame)",
        "p50=16ms p95=19ms p99=25ms game-time<=99% tick-wait 0.1ms/frame",
    ]
    r = parse(sample)
    assert len(r) == 1 and r[0]["fps"] == 60.0 and r[0]["p50"] == 16
    print("selftest ok")

if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest(); sys.exit(0)
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(2)
    path = sys.argv[1]
    lines = open(path, "rb").read().decode("utf-8-sig", "ignore").splitlines()
    sys.exit(summarize(parse(lines), "--all" in sys.argv))
