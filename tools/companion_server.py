#!/usr/bin/env python3
"""Local companion telemetry server for UFC6-Kyty (read-only, loopback only).

Standard library only.  Serves a self-contained dark dashboard and JSON
endpoints on 127.0.0.1 (default port 8765):

  GET /              self-contained HTML dashboard (no external assets/JS libs)
  GET /api/stats     parsed snapshot of the newest _Logs/jogar_*.log
  GET /api/health    lightweight health/status JSON

The server only reads log files (opened with FILE_SHARE_READ |
FILE_SHARE_WRITE | FILE_SHARE_DELETE on Windows, like the launcher scripts)
and never starts, stops, signals or controls any game/emulator process.
Personal paths in exposed fields are redacted (<user>, <repo>, <desktop>).

Usage:
  python tools/companion_server.py
  python tools/companion_server.py --port 8765 --log-dir _Logs
  python tools/companion_server.py --once
  python tools/companion_server.py --selftest

Options:
  --port N        TCP port on 127.0.0.1 (default 8765; 0 picks a free port)
  --log-dir DIR   folder containing jogar_*.log (default <repo>/_Logs)
  --bind ADDR     loopback only: 127.0.0.1 (default) or localhost
  --once          print one JSON snapshot and exit (for tests/scripts)
  --selftest      run the built-in synthetic log + HTTP self-test
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import statistics
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

TOOL_NAME = "tools/companion_server.py"
TOOL_VERSION = "1.0.0"
SCHEMA = 1
LOOPBACK = "127.0.0.1"
DEFAULT_PORT = 8765
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LOG_DIR = ROOT / "_Logs"
LOG_GLOB = "jogar_*.log"
MAX_LOG_READ = 16 * 1024 * 1024  # read the whole log up to 16 MiB, else tail
DRAIN_HISTORY = 30
ERROR_SAMPLE_COUNT = 5
SAMPLE_MAX_CHARS = 300
POLL_HINT_MS = 2000

# ---------------------------------------------------------------------------
# Log parsing (same shapes as tools/bench.py / tools/bench_card.py)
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

# Same heuristic as tools/game_smoke.ps1 and tools/shader_ab.py.
ERROR_RE = re.compile(
    r"\b(error|fatal)\b|materializ\w*[\s_-]*fail|fail\w*\s+to\s+materializ",
    re.IGNORECASE,
)
WARNING_RE = re.compile(r"\bwarn(?:ing)?\b", re.IGNORECASE)

# Profile / quality / visual patch detection from log lines (best effort).
TITLE_PROFILE_RE = re.compile(r"Title profile\s+([A-Za-z0-9._-]+)")
PORTABILITY_RE = re.compile(r"KYTY_PORTABILITY_TIER\s*[:=]\s*([A-Za-z0-9._-]+)")
AMD_PROFILE_RE = re.compile(r"\b(?:AMD|RDNA1)\s+(?:tuned\s+)?profile\b", re.IGNORECASE)
QUALITY_RE = re.compile(r"(?i)\b(?:quality|render[\s_-]?scale)\s*[:=]\s*(0?\.\d+|1\.0)")
RENDER_SCALE_CONST_RE = re.compile(r"Render scale constant\s+(0?\.\d+|1\.0)")
PATCH_FILE_RE = re.compile(
    r"(?i)([A-Za-z0-9_.-]*(?:ufc6-visual|portheon-patch|_launcher-patch)[A-Za-z0-9_.-]*\.json)"
)
GAME_PATCH_ARG_RE = re.compile(r"(?i)--game-patch\s+(?:\"([^\"]+)\"|'([^']+)'|(\S+))")
PATCH_QUALITY = (
    (".performance.", "0.5"),
    (".quality08.", "0.8"),
    (".quality09.", "0.9"),
    (".quality10.", "1.0"),
)
VISUAL_PATCH_QUALITY = {
    "ufc6-visual-01.004.performance.json": "0.5",
    "ufc6-visual-01.004.json": "0.7",
    "ufc6-visual-01.004.quality08.json": "0.8",
    "ufc6-visual-01.004.quality09.json": "0.9",
    "ufc6-visual-01.004.quality10.json": "1.0",
}


# ---------------------------------------------------------------------------
# Shared read + redaction helpers
# ---------------------------------------------------------------------------
def _read_windows_shared(path: Path, max_bytes: int | None) -> bytes:
    """Read a file with FILE_SHARE_READ|WRITE|DELETE (like the PS scripts)."""
    import ctypes
    from ctypes import wintypes

    GENERIC_READ = 0x80000000
    FILE_SHARE_READ = 0x00000001
    FILE_SHARE_WRITE = 0x00000002
    FILE_SHARE_DELETE = 0x00000004
    OPEN_EXISTING = 3
    FILE_ATTRIBUTE_NORMAL = 0x80
    FILE_BEGIN = 0
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    CreateFileW = kernel32.CreateFileW
    CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    ]
    CreateFileW.restype = ctypes.c_void_p
    GetFileSizeEx = kernel32.GetFileSizeEx
    GetFileSizeEx.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_longlong)]
    GetFileSizeEx.restype = wintypes.BOOL
    SetFilePointerEx = kernel32.SetFilePointerEx
    SetFilePointerEx.argtypes = [
        wintypes.HANDLE, ctypes.c_longlong,
        ctypes.POINTER(ctypes.c_longlong), wintypes.DWORD,
    ]
    SetFilePointerEx.restype = wintypes.BOOL
    ReadFile = kernel32.ReadFile
    ReadFile.argtypes = [
        wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID,
    ]
    ReadFile.restype = wintypes.BOOL
    CloseHandle = kernel32.CloseHandle
    CloseHandle.argtypes = [wintypes.HANDLE]
    CloseHandle.restype = wintypes.BOOL

    handle = CreateFileW(
        str(path),
        GENERIC_READ,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
        None,
        OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL,
        None,
    )
    if not handle or handle == INVALID_HANDLE_VALUE:
        raise OSError(ctypes.get_last_error(), "CreateFileW failed")
    try:
        size = ctypes.c_longlong(0)
        if not GetFileSizeEx(handle, ctypes.byref(size)):
            raise OSError(ctypes.get_last_error(), "GetFileSizeEx failed")
        total = int(size.value)
        start = 0
        if max_bytes is not None and total > max_bytes:
            start = total - max_bytes
        if start:
            new_pos = ctypes.c_longlong(0)
            if not SetFilePointerEx(handle, start, ctypes.byref(new_pos), FILE_BEGIN):
                raise OSError(ctypes.get_last_error(), "SetFilePointerEx failed")
        remaining = total - start
        chunks = []
        while remaining > 0:
            to_read = min(remaining, 1024 * 1024)
            buf = ctypes.create_string_buffer(to_read)
            read = wintypes.DWORD(0)
            if not ReadFile(handle, buf, to_read, ctypes.byref(read), None):
                raise OSError(ctypes.get_last_error(), "ReadFile failed")
            if read.value == 0:
                break
            chunks.append(buf.raw[: read.value])
            remaining -= read.value
        return b"".join(chunks)
    finally:
        CloseHandle(handle)


def read_file_shared(path: Path, max_bytes: int | None = None) -> bytes:
    """Read bytes (optionally the last max_bytes), sharing access on Windows."""
    path = Path(path)
    if os.name == "nt":
        try:
            return _read_windows_shared(path, max_bytes)
        except OSError:
            pass  # fall back to plain open (also shared by default in CPython)
    with open(path, "rb") as handle:
        if max_bytes is not None:
            handle.seek(0, os.SEEK_END)
            size = handle.tell()
            handle.seek(max(0, size - max_bytes), os.SEEK_SET)
        return handle.read()


def decode_log_bytes(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16", "replace")
        except Exception:
            pass
    return data.decode("utf-8-sig", "replace")


def _repo_variants() -> list[str]:
    variants: set[str] = set()
    for base in (ROOT, ROOT.resolve()):
        text = str(base).rstrip("\\/")
        if len(text) < 4:
            continue
        variants.add(text)
        variants.add(text.replace("\\", "/"))
        variants.add(text.replace("/", "\\"))
    return sorted(variants, key=len, reverse=True)


_REPO_PATTERNS = [
    re.compile(re.escape(value), re.IGNORECASE) for value in _repo_variants()
]
# Usernames may contain spaces; match lazily up to the next slash/quote/end.
WIN_USER_RE = re.compile(
    r"(?i)([A-Za-z]:[\\/]+Users[\\/]+)([^\\/:*?\"<>|\r\n]+?)"
    r"(?=[\\/]|$|[\"'<>|,;:)])"
)
WIN_DESKTOP_RE = re.compile(
    r"(?i)([A-Za-z]:[\\/]+Users[\\/]+(?:<user>|[^\\/\r\n]+?)[\\/]+Desktop)"
    r"(?:[\\/][^\s\"'<>|]*)?"
)
GENERIC_WIN_DESKTOP_RE = re.compile(
    r"(?i)(?:[A-Za-z]:[\\/]+)[^\s\"'<>|]*?[\\/]+Desktop(?:[\\/][^\s\"'<>|]*)?"
)
UNIX_DESKTOP_RE = re.compile(
    r"(?i)(?:/home/|/Users/)(?:<user>|[^/\s\"'<>]+)/Desktop(?:/[^\s\"'<>|]*)?"
)
UNIX_USER_RE = re.compile(r"(?i)(/home/|/Users/)([^/\s\"'<>]+)")


def sanitize_text(value, max_len: int = SAMPLE_MAX_CHARS) -> str | None:
    """Remove control chars and redact personal/repo/desktop paths."""
    if value is None:
        return None
    text = str(value).replace("\r", " ").replace("\n", " ").replace("\t", " ")
    text = "".join(ch if (ord(ch) >= 32 and ch != "\x7f") else " " for ch in text)
    for pattern in _REPO_PATTERNS:
        text = pattern.sub("<repo>", text)
    text = WIN_USER_RE.sub(r"\1<user>", text)
    text = WIN_DESKTOP_RE.sub("<desktop>", text)
    text = UNIX_DESKTOP_RE.sub("<desktop>", text)
    text = UNIX_USER_RE.sub(r"\1<user>", text)
    text = GENERIC_WIN_DESKTOP_RE.sub("<desktop>", text)
    text = re.sub(r"\s+", " ", text).strip()
    if max_len and len(text) > max_len:
        text = text[: max_len - 3].rstrip() + "..."
    return text


def _basename_any_sep(value: str) -> str:
    return re.split(r"[\\/]", value.strip().strip("\"'"))[-1]


# ---------------------------------------------------------------------------
# Parsing and snapshot building
# ---------------------------------------------------------------------------
def find_newest_log(log_dir: Path) -> Path | None:
    """Return the newest jogar_*.log in log_dir (by mtime_ns, then name)."""
    best: tuple[int, str] | None = None
    best_path: Path | None = None
    try:
        entries = list(Path(log_dir).glob(LOG_GLOB))
    except OSError:
        return None
    for entry in entries:
        try:
            if not entry.is_file():
                continue
            st = entry.stat()
        except OSError:
            continue
        key = (st.st_mtime_ns, entry.name)
        if best is None or key > best:
            best = key
            best_path = entry
    return best_path


def parse_drain_rows(lines: list[str]) -> list[dict]:
    rows: list[dict] = []
    for index, line in enumerate(lines):
        if not line.startswith("drain-stats"):
            continue
        match = DRAIN_RE.search(line)
        if not match:
            continue
        dur = DRAIN_DURATION_RE.match(line)
        duration = float(dur.group(1)) if dur else None
        nxt = lines[index + 1] if index + 1 < len(lines) else ""
        frame = FRAME_RE.search(nxt)
        if frame:
            p50 = int(frame.group(1))
            p95 = int(frame.group(2))
            p99 = int(frame.group(3)) if frame.group(3) is not None else None
            max_ms = int(frame.group(4)) if frame.group(4) is not None else None
            slow = FRAME_SLOW_RE.search(nxt)
            slow_count = int(slow.group(1)) if slow else None
            slow_total = int(slow.group(2)) if slow else None
            slow_pct = float(slow.group(3)) if slow else None
            gt = FRAME_GAME_TIME_RE.search(nxt)
            game_time = int(gt.group(1)) if gt else None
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
            }
        )
    return rows


def detect_metadata(lines: list[str]) -> dict:
    """Best-effort detection of profile / quality / visual patch names."""
    title_profile = None
    portability_tier = None
    amd_profile = False
    explicit_quality = None
    render_scale_quality = None
    patches: list[str] = []

    for line in lines:
        if title_profile is None:
            m = TITLE_PROFILE_RE.search(line)
            if m:
                title_profile = sanitize_text(m.group(1), 60)
        if portability_tier is None:
            m = PORTABILITY_RE.search(line)
            if m:
                portability_tier = sanitize_text(m.group(1), 60)
        if not amd_profile and AMD_PROFILE_RE.search(line):
            amd_profile = True
        if explicit_quality is None:
            m = QUALITY_RE.search(line)
            if m:
                explicit_quality = m.group(1)
        if render_scale_quality is None:
            m = RENDER_SCALE_CONST_RE.search(line)
            if m:
                render_scale_quality = m.group(1)
        for m in PATCH_FILE_RE.finditer(line):
            name = sanitize_text(m.group(1), 120)
            if name and name not in patches:
                patches.append(name)
        m = GAME_PATCH_ARG_RE.search(line)
        if m:
            raw = m.group(1) or m.group(2) or m.group(3) or ""
            name = sanitize_text(_basename_any_sep(raw), 120)
            if name and name not in patches and name.lower().endswith(".json"):
                patches.append(name)

    quality = explicit_quality or render_scale_quality
    if quality is None:
        for name in patches:
            lowered = name.lower()
            for needle, value in PATCH_QUALITY:
                if needle in lowered:
                    quality = value
                    break
            if quality is not None:
                break
            if lowered in VISUAL_PATCH_QUALITY:
                quality = VISUAL_PATCH_QUALITY[lowered]
                break

    profile = title_profile or portability_tier
    if profile is None and amd_profile:
        profile = "AMD RDNA1"

    return {
        "profile": sanitize_text(profile, 60) if profile else None,
        "title_profile": title_profile,
        "portability_tier": portability_tier,
        "quality": sanitize_text(quality, 20) if quality else None,
        "patch": sanitize_text(patches[-1], 120) if patches else None,
        "patches": patches[:8],
    }


def _iso_utc(timestamp: float | None = None) -> str:
    if timestamp is None:
        moment = _dt.datetime.now(_dt.timezone.utc)
    else:
        moment = _dt.datetime.fromtimestamp(timestamp, _dt.timezone.utc)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _round(value, digits: int = 2):
    return round(float(value), digits) if value is not None else None


def build_snapshot(
    log_dir: Path | str = DEFAULT_LOG_DIR,
    *,
    bind: str = LOOPBACK,
    port: int = DEFAULT_PORT,
    started_monotonic: float | None = None,
) -> dict:
    """Build the /api/stats JSON snapshot from the newest jogar_*.log."""
    started = started_monotonic if started_monotonic is not None else time.monotonic()
    uptime = round(max(0.0, time.monotonic() - started), 2)
    log_dir = Path(log_dir)

    snapshot: dict = {
        "schema": SCHEMA,
        "tool": TOOL_NAME,
        "tool_version": TOOL_VERSION,
        "generated_utc": _iso_utc(),
        "read_only": True,
        "server": {
            "bind": bind,
            "port": port,
            "uptime_s": uptime,
            "poll_hint_ms": POLL_HINT_MS,
        },
        "uptime_s": uptime,
        "log": {
            "found": False,
            "file": None,
            "size_bytes": None,
            "modified_utc": None,
            "age_s": None,
            "truncated": False,
            "lines": 0,
            "read_error": None,
        },
        "log_dir_exists": log_dir.is_dir(),
        # Flat convenience fields (latest drain-stats interval + counters).
        "fps": None,
        "gpu_busy_ms": None,
        "gpu_gap_ms": None,
        "p50_ms": None,
        "p95_ms": None,
        "p99_ms": None,
        "max_ms": None,
        "game_time_pct": None,
        "slow_pct": None,
        "errors": 0,
        "warnings": 0,
        "error_samples": [],
        "interval_count": 0,
        "profile": None,
        "title_profile": None,
        "portability_tier": None,
        "quality": None,
        "patch": None,
        "patches": [],
        "latest": None,
        "intervals": [],
        "summary": {
            "intervals": 0,
            "median_fps": None,
            "max_fps": None,
            "median_p50_ms": None,
            "median_p95_ms": None,
            "median_gpu_busy_ms": None,
            "median_gpu_gap_ms": None,
        },
        "redaction": "personal paths replaced with <user>, <repo> or <desktop>",
    }

    log_path = find_newest_log(log_dir)
    if log_path is None:
        return snapshot

    try:
        st = log_path.stat()
    except OSError as exc:
        snapshot["log"]["found"] = True
        snapshot["log"]["file"] = sanitize_text(log_path.name, 120)
        snapshot["log"]["read_error"] = sanitize_text(str(exc), 120)
        return snapshot

    size = int(st.st_size)
    truncated = size > MAX_LOG_READ
    read_error = None
    try:
        data = read_file_shared(log_path, MAX_LOG_READ)
    except OSError as exc:
        data = b""
        read_error = sanitize_text(str(exc), 120)

    text = decode_log_bytes(data)
    if truncated:
        newline = text.find("\n")
        if newline >= 0:
            text = text[newline + 1:]
    lines = text.splitlines()

    rows = parse_drain_rows(lines)
    latest_row = rows[-1] if rows else None

    error_count = 0
    warning_count = 0
    error_samples: list[str] = []
    for line in lines:
        if ERROR_RE.search(line):
            error_count += 1
            sample = sanitize_text(line, SAMPLE_MAX_CHARS)
            if sample:
                error_samples.append(sample)
                if len(error_samples) > ERROR_SAMPLE_COUNT:
                    error_samples.pop(0)
        elif WARNING_RE.search(line):
            warning_count += 1

    detected = detect_metadata(lines)

    fps_values = [row["fps"] for row in rows]
    p50_values = [row["p50_ms"] for row in rows if row["p50_ms"] is not None]
    p95_values = [row["p95_ms"] for row in rows if row["p95_ms"] is not None]
    busy_values = [row["gpu_busy_ms"] for row in rows]
    gap_values = [row["gpu_gap_ms"] for row in rows]

    snapshot["log"] = {
        "found": True,
        "file": sanitize_text(log_path.name, 120),
        "size_bytes": size,
        "modified_utc": _iso_utc(st.st_mtime),
        "age_s": round(max(0.0, time.time() - st.st_mtime), 1),
        "truncated": truncated,
        "lines": len(lines),
        "read_error": read_error,
    }
    snapshot["log_dir_exists"] = True
    snapshot["errors"] = error_count
    snapshot["warnings"] = warning_count
    snapshot["error_samples"] = error_samples
    snapshot["interval_count"] = len(rows)
    snapshot["profile"] = detected["profile"]
    snapshot["title_profile"] = detected["title_profile"]
    snapshot["portability_tier"] = detected["portability_tier"]
    snapshot["quality"] = detected["quality"]
    snapshot["patch"] = detected["patch"]
    snapshot["patches"] = detected["patches"]
    snapshot["latest"] = latest_row
    snapshot["intervals"] = rows[-DRAIN_HISTORY:]
    snapshot["summary"] = {
        "intervals": len(rows),
        "median_fps": _round(statistics.median(fps_values)) if fps_values else None,
        "max_fps": _round(max(fps_values)) if fps_values else None,
        "median_p50_ms": _round(statistics.median(p50_values)) if p50_values else None,
        "median_p95_ms": _round(statistics.median(p95_values)) if p95_values else None,
        "median_gpu_busy_ms": _round(statistics.median(busy_values)) if busy_values else None,
        "median_gpu_gap_ms": _round(statistics.median(gap_values)) if gap_values else None,
    }
    if latest_row is not None:
        snapshot["fps"] = _round(latest_row["fps"])
        snapshot["gpu_busy_ms"] = _round(latest_row["gpu_busy_ms"])
        snapshot["gpu_gap_ms"] = _round(latest_row["gpu_gap_ms"])
        snapshot["p50_ms"] = latest_row["p50_ms"]
        snapshot["p95_ms"] = latest_row["p95_ms"]
        snapshot["p99_ms"] = latest_row["p99_ms"]
        snapshot["max_ms"] = latest_row["max_ms"]
        snapshot["game_time_pct"] = latest_row["game_time_pct"]
        snapshot["slow_pct"] = latest_row["slow_pct"]
    return snapshot


def build_health(
    log_dir: Path | str = DEFAULT_LOG_DIR,
    *,
    bind: str = LOOPBACK,
    port: int = DEFAULT_PORT,
    started_monotonic: float | None = None,
) -> dict:
    started = started_monotonic if started_monotonic is not None else time.monotonic()
    log_path = find_newest_log(Path(log_dir))
    age = None
    if log_path is not None:
        try:
            age = round(max(0.0, time.time() - log_path.stat().st_mtime), 1)
        except OSError:
            age = None
    return {
        "ok": True,
        "status": "ok",
        "tool": TOOL_NAME,
        "tool_version": TOOL_VERSION,
        "schema": SCHEMA,
        "time_utc": _iso_utc(),
        "uptime_s": round(max(0.0, time.monotonic() - started), 2),
        "bind": bind,
        "port": port,
        "read_only": True,
        "log_found": log_path is not None,
        "log_file": sanitize_text(log_path.name, 120) if log_path else None,
        "log_age_s": age,
    }


# ---------------------------------------------------------------------------
# Self-contained dashboard (dark theme, no external assets/JS libraries)
# ---------------------------------------------------------------------------
DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark">
<title>UFC6-Kyty Companion</title>
<style>
:root {
  --bg: #0a0f14;
  --panel: #111922;
  --panel-2: #0d141b;
  --border: #1e2a36;
  --text: #e6edf3;
  --muted: #8b9bb0;
  --accent: #4cc2ff;
  --good: #6fe3a1;
  --warn: #ffbd5c;
  --bad: #ff7b72;
  --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace;
  --sans: system-ui, -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
}
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body {
  background: var(--bg);
  color: var(--text);
  font-family: var(--sans);
  line-height: 1.45;
  min-height: 100vh;
}
.wrap { max-width: 1180px; margin: 0 auto; padding: 20px 16px 40px; }
header {
  display: flex; flex-wrap: wrap; gap: 12px 20px;
  align-items: center; justify-content: space-between;
  margin-bottom: 18px;
}
.brand h1 { font-size: 1.3rem; margin: 0; letter-spacing: .01em; }
.brand p { margin: 4px 0 0; color: var(--muted); font-size: .82rem; }
.status-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.pill {
  display: inline-flex; align-items: center; gap: 7px;
  border: 1px solid var(--border); background: var(--panel);
  border-radius: 999px; padding: 5px 12px; font-size: .78rem;
  font-family: var(--mono); color: var(--muted); white-space: nowrap;
}
.dot { width: 9px; height: 9px; border-radius: 50%; background: var(--muted); }
.pill.live { color: var(--good); border-color: #1f4a35; }
.pill.live .dot { background: var(--good); box-shadow: 0 0 8px var(--good); }
.pill.offline { color: var(--bad); border-color: #4a2424; }
.pill.offline .dot { background: var(--bad); }
.grid {
  display: grid; gap: 12px;
  grid-template-columns: repeat(auto-fit, minmax(155px, 1fr));
}
.card {
  background: linear-gradient(180deg, var(--panel), var(--panel-2));
  border: 1px solid var(--border); border-radius: 12px;
  padding: 14px 15px; min-width: 0;
}
.card .label {
  color: var(--muted); font-size: .72rem; text-transform: uppercase;
  letter-spacing: .07em; margin-bottom: 6px; white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis;
}
.card .value {
  font-family: var(--mono); font-size: 1.45rem; font-weight: 600;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.card .value small { font-size: .72rem; color: var(--muted); font-weight: 400; }
.card.hero .value { font-size: 2rem; color: var(--accent); }
.card.good .value { color: var(--good); }
.card.bad .value { color: var(--bad); }
.sub { color: var(--muted); font-size: .76rem; margin-top: 4px; font-family: var(--mono); }
.section { margin-top: 18px; }
.section-title {
  font-size: .8rem; text-transform: uppercase; letter-spacing: .08em;
  color: var(--muted); margin: 0 0 8px 2px;
}
.panel {
  background: var(--panel); border: 1px solid var(--border);
  border-radius: 12px; padding: 14px 15px;
}
.meta-grid {
  display: grid; gap: 10px 18px;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
}
.meta-item { min-width: 0; }
.meta-item .k { color: var(--muted); font-size: .72rem; text-transform: uppercase; letter-spacing: .06em; }
.meta-item .v {
  font-family: var(--mono); font-size: .9rem; margin-top: 2px;
  overflow-wrap: anywhere;
}
canvas {
  width: 100%; height: 190px; display: block;
  background: var(--panel-2); border: 1px solid var(--border);
  border-radius: 10px;
}
.table-wrap { overflow-x: auto; border: 1px solid var(--border); border-radius: 10px; }
table { border-collapse: collapse; width: 100%; font-family: var(--mono); font-size: .82rem; }
th, td { padding: 7px 10px; text-align: right; white-space: nowrap; }
th { color: var(--muted); font-weight: 500; background: var(--panel-2); font-size: .72rem; text-transform: uppercase; letter-spacing: .05em; }
th:first-child, td:first-child { text-align: left; }
tbody tr + tr td { border-top: 1px solid var(--border); }
tbody tr:last-child td { color: var(--text); }
tbody tr:last-child { background: rgba(76, 194, 255, .06); }
.empty { color: var(--muted); font-family: var(--mono); font-size: .82rem; padding: 12px 4px; }
ul.samples { margin: 0; padding-left: 18px; font-family: var(--mono); font-size: .8rem; color: var(--warn); }
ul.samples li { margin: 5px 0; overflow-wrap: anywhere; }
footer { margin-top: 22px; color: var(--muted); font-size: .76rem; line-height: 1.6; }
@media (max-width: 620px) {
  .wrap { padding: 14px 10px 30px; }
  .brand h1 { font-size: 1.12rem; }
  .card .value { font-size: 1.25rem; }
  .card.hero .value { font-size: 1.7rem; }
  .grid { grid-template-columns: repeat(auto-fit, minmax(135px, 1fr)); gap: 9px; }
  .card { padding: 11px 12px; }
  canvas { height: 150px; }
}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="brand">
      <h1>UFC6-Kyty Companion</h1>
      <p>Local read-only telemetry &middot; loopback 127.0.0.1 only &middot; no external assets</p>
    </div>
    <div class="status-row">
      <span id="status" class="pill"><span class="dot"></span><span id="statusText">connecting</span></span>
      <span class="pill">updated <span id="updated">&ndash;</span></span>
      <span class="pill">uptime <span id="uptime">&ndash;</span></span>
    </div>
  </header>

  <div class="grid">
    <div class="card hero">
      <div class="label">FPS (latest interval)</div>
      <div class="value" id="fps">&ndash;</div>
      <div class="sub" id="fpsSub">waiting for drain-stats</div>
    </div>
    <div class="card">
      <div class="label">GPU busy</div>
      <div class="value" id="busy">&ndash;</div>
      <div class="sub">ms / frame</div>
    </div>
    <div class="card">
      <div class="label">GPU gap</div>
      <div class="value" id="gap">&ndash;</div>
      <div class="sub">ms / frame</div>
    </div>
    <div class="card">
      <div class="label">Frame time p50 / p95</div>
      <div class="value" id="frametimes">&ndash;</div>
      <div class="sub" id="slowSub">&ndash;</div>
    </div>
    <div class="card">
      <div class="label">Game time</div>
      <div class="value" id="gametime">&ndash;</div>
      <div class="sub">game-time &le; target</div>
    </div>
    <div class="card" id="errorsCard">
      <div class="label">Errors (heuristic)</div>
      <div class="value" id="errors">&ndash;</div>
      <div class="sub" id="warningsSub">&ndash;</div>
    </div>
    <div class="card">
      <div class="label">Intervals</div>
      <div class="value" id="intervals">&ndash;</div>
      <div class="sub" id="medianSub">&ndash;</div>
    </div>
    <div class="card">
      <div class="label">Log age</div>
      <div class="value" id="logage">&ndash;</div>
      <div class="sub" id="logSub">no log</div>
    </div>
  </div>

  <div class="section">
    <h2 class="section-title">Session details</h2>
    <div class="panel">
      <div class="meta-grid">
        <div class="meta-item"><div class="k">Log file</div><div class="v" id="logfile">&ndash;</div></div>
        <div class="meta-item"><div class="k">Profile</div><div class="v" id="profile">&ndash;</div></div>
        <div class="meta-item"><div class="k">Quality</div><div class="v" id="quality">&ndash;</div></div>
        <div class="meta-item"><div class="k">Visual patch</div><div class="v" id="patch">&ndash;</div></div>
        <div class="meta-item"><div class="k">Title profile</div><div class="v" id="titleProfile">&ndash;</div></div>
        <div class="meta-item"><div class="k">Log size / lines</div><div class="v" id="logsize">&ndash;</div></div>
      </div>
    </div>
  </div>

  <div class="section">
    <h2 class="section-title">FPS timeline (recent drain-stats intervals)</h2>
    <div class="panel">
      <canvas id="chart" width="1100" height="190"></canvas>
      <div id="chartEmpty" class="empty">Waiting for drain-stats intervals in the newest jogar_*.log...</div>
    </div>
  </div>

  <div class="section">
    <h2 class="section-title">Recent intervals</h2>
    <div class="panel">
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>#</th><th>fps</th><th>busy ms</th><th>gap ms</th>
              <th>p50</th><th>p95</th><th>game %</th><th>frames</th>
            </tr>
          </thead>
          <tbody id="rows"></tbody>
        </table>
      </div>
      <div id="tableEmpty" class="empty">No intervals parsed yet.</div>
    </div>
  </div>

  <div class="section" id="samplesSection" style="display:none">
    <h2 class="section-title">Recent error/fatal lines (redacted)</h2>
    <div class="panel"><ul class="samples" id="samples"></ul></div>
  </div>

  <footer>
    Read-only local dashboard served by <code>tools/companion_server.py</code> on 127.0.0.1.
    It only reads the newest <code>_Logs/jogar_*.log</code> and never starts, stops or controls
    the game/emulator. Personal paths are replaced with <code>&lt;user&gt;</code>,
    <code>&lt;repo&gt;</code> or <code>&lt;desktop&gt;</code>. Auto-refresh every 2 s.
  </footer>
</div>
<script>
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var lastIntervals = [];

  function fmt(value, digits, suffix) {
    if (value === null || value === undefined || isNaN(Number(value))) return "\u2013";
    var text = Number(value).toFixed(digits === undefined ? 1 : digits);
    return suffix ? text + suffix : text;
  }
  function text(id, value) {
    var el = $(id);
    if (el) el.textContent = (value === null || value === undefined || value === "") ? "\u2013" : String(value);
  }
  function clockAge(seconds) {
    if (seconds === null || seconds === undefined || isNaN(Number(seconds))) return "\u2013";
    var s = Math.max(0, Math.floor(Number(seconds)));
    if (s < 60) return s + "s";
    var m = Math.floor(s / 60);
    if (m < 60) return m + "m " + (s % 60) + "s";
    var h = Math.floor(m / 60);
    if (h < 24) return h + "h " + (m % 60) + "m";
    return Math.floor(h / 24) + "d " + (h % 24) + "h";
  }
  function status(state, label) {
    var pill = $("status");
    pill.className = "pill " + state;
    $("statusText").textContent = label;
  }
  function renderTable(intervals) {
    var tbody = $("rows");
    tbody.textContent = "";
    var empty = $("tableEmpty");
    if (!intervals || intervals.length === 0) {
      empty.style.display = "block";
      return;
    }
    empty.style.display = "none";
    var tail = intervals.slice(-12).reverse();
    tail.forEach(function (row) {
      var tr = document.createElement("tr");
      var cells = [
        String(row.index),
        fmt(row.fps, 1),
        fmt(row.gpu_busy_ms, 2),
        fmt(row.gpu_gap_ms, 2),
        row.p50_ms === null || row.p50_ms === undefined ? "\u2013" : row.p50_ms + "ms",
        row.p95_ms === null || row.p95_ms === undefined ? "\u2013" : row.p95_ms + "ms",
        row.game_time_pct === null || row.game_time_pct === undefined ? "\u2013" : row.game_time_pct + "%",
        row.frames === null || row.frames === undefined ? "\u2013" : String(row.frames)
      ];
      cells.forEach(function (value) {
        var td = document.createElement("td");
        td.textContent = value;
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });
  }
  function drawChart(intervals) {
    var canvas = $("chart");
    var ctx = canvas.getContext("2d");
    var empty = $("chartEmpty");
    if (!intervals || intervals.length === 0) {
      empty.style.display = "block";
      canvas.style.display = "none";
      return;
    }
    empty.style.display = "none";
    canvas.style.display = "block";
    var dpr = window.devicePixelRatio || 1;
    var cssW = canvas.clientWidth || 800;
    var cssH = canvas.clientHeight || 190;
    if (canvas.width !== Math.round(cssW * dpr) || canvas.height !== Math.round(cssH * dpr)) {
      canvas.width = Math.round(cssW * dpr);
      canvas.height = Math.round(cssH * dpr);
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, cssW, cssH);
    var padL = 38, padR = 12, padT = 14, padB = 24;
    var plotW = Math.max(10, cssW - padL - padR);
    var plotH = Math.max(10, cssH - padT - padB);
    var fpsValues = intervals.map(function (r) { return Number(r.fps) || 0; });
    var maxFps = Math.max(60, Math.ceil(Math.max.apply(null, fpsValues) / 10) * 10);
    var minFps = 0;
    ctx.strokeStyle = "#1e2a36";
    ctx.fillStyle = "#8b9bb0";
    ctx.lineWidth = 1;
    ctx.font = "10px ui-monospace, Consolas, monospace";
    for (var g = 0; g <= 4; g++) {
      var y = padT + plotH * (g / 4);
      var val = Math.round(maxFps - (maxFps - minFps) * (g / 4));
      ctx.beginPath();
      ctx.moveTo(padL, y);
      ctx.lineTo(padL + plotW, y);
      ctx.stroke();
      ctx.fillText(String(val), 4, y + 3);
    }
    if (fpsValues.length === 1) {
      fpsValues = [fpsValues[0], fpsValues[0]];
    }
    var step = plotW / Math.max(1, fpsValues.length - 1);
    function xy(i, v) {
      var x = padL + step * i;
      var norm = (Math.max(minFps, Math.min(maxFps, v)) - minFps) / (maxFps - minFps);
      return [x, padT + plotH * (1 - norm)];
    }
    var grad = ctx.createLinearGradient(0, padT, 0, padT + plotH);
    grad.addColorStop(0, "rgba(76, 194, 255, 0.28)");
    grad.addColorStop(1, "rgba(76, 194, 255, 0.00)");
    ctx.beginPath();
    fpsValues.forEach(function (v, i) {
      var p = xy(i, v);
      if (i === 0) ctx.moveTo(p[0], p[1]); else ctx.lineTo(p[0], p[1]);
    });
    var last = xy(fpsValues.length - 1, fpsValues[fpsValues.length - 1]);
    ctx.lineTo(last[0], padT + plotH);
    ctx.lineTo(padL, padT + plotH);
    ctx.closePath();
    ctx.fillStyle = grad;
    ctx.fill();
    ctx.beginPath();
    fpsValues.forEach(function (v, i) {
      var p = xy(i, v);
      if (i === 0) ctx.moveTo(p[0], p[1]); else ctx.lineTo(p[0], p[1]);
    });
    ctx.strokeStyle = "#4cc2ff";
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.fillStyle = "#4cc2ff";
    fpsValues.forEach(function (v, i) {
      var p = xy(i, v);
      ctx.beginPath();
      ctx.arc(p[0], p[1], 2.4, 0, Math.PI * 2);
      ctx.fill();
    });
    ctx.fillStyle = "#8b9bb0";
    ctx.fillText("interval " + intervals[0].index + " \u2192 " + intervals[intervals.length - 1].index, padL, cssH - 6);
  }
  function render(data) {
    status("live", "live");
    $("updated").textContent = new Date().toLocaleTimeString();
    text("uptime", clockAge(data.uptime_s));
    text("fps", fmt(data.fps, 1));
    text("busy", fmt(data.gpu_busy_ms, 2));
    text("gap", fmt(data.gpu_gap_ms, 2));
    text("frametimes", (data.p50_ms === null || data.p50_ms === undefined ? "\u2013" : data.p50_ms + "ms") +
      " / " + (data.p95_ms === null || data.p95_ms === undefined ? "\u2013" : data.p95_ms + "ms"));
    text("slowSub", data.slow_pct === null || data.slow_pct === undefined ? "\u2013" : ">=25ms " + fmt(data.slow_pct, 1, "%"));
    text("gametime", data.game_time_pct === null || data.game_time_pct === undefined ? "\u2013" : data.game_time_pct + "%");
    text("errors", data.errors);
    text("warningsSub", (data.warnings === undefined ? 0 : data.warnings) + " warnings");
    var errorsCard = $("errorsCard");
    errorsCard.className = "card" + ((data.errors || 0) > 0 ? " bad" : "");
    var intervals = data.intervals || [];
    lastIntervals = intervals;
    text("intervals", data.interval_count);
    text("medianSub", data.summary && data.summary.median_fps !== null && data.summary.median_fps !== undefined
      ? "median " + fmt(data.summary.median_fps, 1) + " fps" : "\u2013");
    var fpsSub = [];
    if (data.latest && data.latest.duration_s !== null && data.latest.duration_s !== undefined) {
      fpsSub.push(fmt(data.latest.duration_s, 0) + "s window");
    }
    if (data.latest && data.latest.index) fpsSub.push("interval #" + data.latest.index);
    text("fpsSub", fpsSub.length ? fpsSub.join(" \u00b7 ") : "waiting for drain-stats");
    text("logage", clockAge(data.log && data.log.age_s));
    text("logSub", data.log && data.log.found ? (data.log.truncated ? "tail only" : fmt((data.log.size_bytes || 0) / 1048576, 2, " MiB")) : "no log");
    text("logfile", data.log && data.log.found ? data.log.file : "not found");
    text("profile", data.profile);
    text("quality", data.quality);
    text("patch", data.patch);
    text("titleProfile", data.title_profile);
    text("logsize", data.log && data.log.found ? fmt((data.log.size_bytes || 0) / 1048576, 2, " MiB") + " / " + data.log.lines + " lines" : "\u2013");
    renderTable(intervals);
    drawChart(intervals);
    var samples = data.error_samples || [];
    var section = $("samplesSection");
    var list = $("samples");
    list.textContent = "";
    if (samples.length) {
      section.style.display = "block";
      samples.forEach(function (sample) {
        var li = document.createElement("li");
        li.textContent = sample;
        list.appendChild(li);
      });
    } else {
      section.style.display = "none";
    }
  }
  function refresh() {
    fetch("/api/stats", { cache: "no-store" })
      .then(function (res) {
        if (!res.ok) throw new Error("HTTP " + res.status);
        return res.json();
      })
      .then(render)
      .catch(function () {
        status("offline", "server offline");
      });
  }
  window.addEventListener("resize", function () { drawChart(lastIntervals); });
  refresh();
  setInterval(refresh, 2000);
})();
</script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# HTTP server (loopback only, read-only)
# ---------------------------------------------------------------------------
class CompanionHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"

    def __init__(self, server_address, handler_class, *, log_dir, bind, verbose=False):
        self.log_dir = Path(log_dir)
        self.bind_addr = bind
        self.verbose = verbose
        self.started_monotonic = time.monotonic()
        super().__init__(server_address, handler_class)


class CompanionHandler(BaseHTTPRequestHandler):
    server_version = "UFC6Companion/" + TOOL_VERSION
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # noqa: A002 - stdlib signature
        if getattr(self.server, "verbose", False):
            sys.stderr.write("[companion] " + (fmt % args) + "\n")

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        if content_type.startswith("text/html"):
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; style-src 'unsafe-inline'; "
                "script-src 'unsafe-inline'; connect-src 'self'; "
                "img-src data:; base-uri 'none'; form-action 'none'; "
                "frame-ancestors 'none'",
            )
        self.end_headers()
        if self.command != "HEAD" and body:
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

    def _json(self, status: int, payload: dict) -> None:
        body = (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _method_not_allowed(self) -> None:
        self.close_connection = True
        body = b'{"error":"method_not_allowed","detail":"read-only GET/HEAD only"}\n'
        self.send_response(405)
        self.send_header("Allow", "GET, HEAD")
        self.send_header("Connection", "close")
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

    def _handle(self) -> None:
        path = urlparse(self.path).path
        server = self.server
        addr = server.server_address
        port = int(addr[1]) if isinstance(addr, tuple) else DEFAULT_PORT
        if path in ("/", "/index.html"):
            self._send(200, DASHBOARD_HTML.encode("utf-8"), "text/html; charset=utf-8")
        elif path == "/api/stats":
            snapshot = build_snapshot(
                server.log_dir,
                bind=server.bind_addr,
                port=port,
                started_monotonic=server.started_monotonic,
            )
            self._json(200, snapshot)
        elif path == "/api/health":
            health = build_health(
                server.log_dir,
                bind=server.bind_addr,
                port=port,
                started_monotonic=server.started_monotonic,
            )
            self._json(200, health)
        elif path == "/favicon.ico":
            self._send(204, b"", "image/x-icon")
        else:
            self._json(404, {"error": "not_found", "paths": ["/", "/api/stats", "/api/health"]})

    def do_GET(self):  # noqa: N802 - stdlib naming
        self._handle()

    def do_HEAD(self):  # noqa: N802
        self._handle()

    def do_POST(self):  # noqa: N802
        self._method_not_allowed()

    def do_PUT(self):  # noqa: N802
        self._method_not_allowed()

    def do_DELETE(self):  # noqa: N802
        self._method_not_allowed()

    def do_PATCH(self):  # noqa: N802
        self._method_not_allowed()

    def do_OPTIONS(self):  # noqa: N802
        self._method_not_allowed()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def validate_bind(value: str) -> str:
    text = str(value).strip().lower()
    if text in ("127.0.0.1", "localhost"):
        return LOOPBACK
    raise argparse.ArgumentTypeError(
        "only loopback binding is allowed (127.0.0.1 or localhost); got %r" % value
    )


def parse_port(value: str) -> int:
    try:
        port = int(str(value).strip(), 10)
    except ValueError:
        raise argparse.ArgumentTypeError("port must be an integer between 0 and 65535") from None
    if not (0 <= port <= 65535):
        raise argparse.ArgumentTypeError("port must be between 0 and 65535")
    return port


def _synthetic_drain(duration_s: float, fps: float, busy_ms: float, gap_ms: float) -> str:
    frames = max(1, int(round(fps * duration_s)))
    return (
        f"drain-stats: {duration_s:.1f}s frames={frames} ({fps:.1f}/s) presents={frames} | "
        f"full-drain n=0 0.0ms (0.00ms/frame) | tick-wait n=1 0.0ms (0.00ms/frame) | "
        f"gpu-busy n=1 {busy_ms * frames:.1f}ms ({busy_ms:.2f}ms/frame) | "
        f"gpu-gap n=1 {gap_ms * frames:.1f}ms ({gap_ms:.2f}ms/frame)"
    )


def _synthetic_frame(p50: int, p95: int, p99: int, max_ms: int,
                     slow_count: int, total: int, slow_pct: float, game_time: int) -> str:
    return (
        f"  frame-times    p50={p50}ms p95={p95}ms p99={p99}ms max={max_ms}ms "
        f">=25ms={slow_count} of {total} ({slow_pct:.1f}%) game-time<={game_time}%"
    )


def selftest() -> int:
    import contextlib
    import io
    import tempfile
    import threading
    import urllib.error
    import urllib.request

    # Sanitizer checks (fake names built at runtime; usernames may contain spaces).
    fake_user = "Test" + " User"
    fake_home = "C:" + "\\" + "Users" + "\\" + fake_user
    fake_docs = fake_home + "\\Documents\\save.dat"
    fake_desktop = fake_home + "\\Desktop\\shots\\personal.png"
    fake_unix = "/ho" + "me/" + "testuser" + "/notes.txt"

    cleaned_docs = sanitize_text("open " + fake_docs + " failed")
    assert cleaned_docs == "open C:\\Users\\<user>\\Documents\\save.dat failed", cleaned_docs
    assert fake_user not in cleaned_docs
    cleaned_desktop = sanitize_text("open " + fake_desktop + " failed")
    assert cleaned_desktop == "open <desktop> failed", cleaned_desktop
    assert fake_user not in cleaned_desktop
    cleaned_unix = sanitize_text("open " + fake_unix + " failed")
    assert cleaned_unix == "open /home/<user>/notes.txt failed", cleaned_unix
    cleaned_repo = sanitize_text("file at " + str(ROOT) + "\\_Logs\\jogar_x.log")
    assert cleaned_repo == "file at <repo>\\_Logs\\jogar_x.log", cleaned_repo
    assert str(ROOT).lower() not in cleaned_repo.lower()

    # Bind/port validation.
    assert validate_bind("127.0.0.1") == LOOPBACK
    assert validate_bind("localhost") == LOOPBACK
    for bad in ("0.0.0.0", "192.168.1.10", "::", "::1", "example.com"):
        try:
            validate_bind(bad)
        except argparse.ArgumentTypeError:
            pass
        else:
            raise AssertionError(f"bind {bad!r} should be rejected")
    assert parse_port("8765") == 8765 and parse_port("0") == 0
    for bad_port in ("-1", "65536", "abc"):
        try:
            parse_port(bad_port)
        except argparse.ArgumentTypeError:
            pass
        else:
            raise AssertionError(f"port {bad_port!r} should be rejected")

    with tempfile.TemporaryDirectory() as td:
        log_dir = Path(td) / "_Logs"
        log_dir.mkdir()
        older = log_dir / "jogar_20200101_000000.log"
        older.write_text(
            _synthetic_drain(10.0, 1.0, 1.0, 1.0) + "\n"
            + _synthetic_frame(900, 990, 999, 1000, 9, 10, 90.0, 10) + "\n",
            encoding="utf-8",
        )
        newer = log_dir / "jogar_20261221_150000.log"
        patch_path = (
            fake_home + "\\Desktop\\UFC6-Kyty-v1.3.4-AMD\\ufc6-visual-01.004.performance.json"
        )
        synthetic_lines = [
            "Title profile PPSA23566: compute chain, 60 fps limit, present when ready, gpu-timestamp-scale 50",
            "KYTY_PORTABILITY_TIER=default",
            f"--game-patch {patch_path}",
            "Cheat file sets gpu-timestamp-scale 50",
            "Successfully applied cheat: Render scale constant 0.5 (performance)",
            _synthetic_drain(10.0, 60.0, 10.0, 5.0),
            _synthetic_frame(16, 19, 25, 30, 1, 600, 0.2, 99),
            "shader-replace: 939730bf775eaf46 skipped (exact): unsupported",
            _synthetic_drain(10.0, 50.0, 12.5, 7.5),
            _synthetic_frame(20, 27, 35, 40, 6, 500, 1.2, 97),
            f"ERROR: failed to read {fake_docs}",
            f"ERROR: missing file {ROOT}\\_Logs\\jogar_x.log",
            "Warning: skipping shader 0x939730bf775eaf46: unsupported",
            "INFO: benign line",
        ]
        newer.write_text("\n".join(synthetic_lines) + "\n", encoding="utf-8")
        os.utime(older, (time.time() - 3600, time.time() - 3600))
        os.utime(newer, (time.time(), time.time()))

        snap = build_snapshot(log_dir, bind=LOOPBACK, port=0)
        raw_json = json.dumps(snap, ensure_ascii=False)
        assert snap["log"]["found"] is True
        assert snap["log"]["file"] == "jogar_20261221_150000.log"
        assert snap["fps"] == 50.0 and snap["gpu_busy_ms"] == 12.5 and snap["gpu_gap_ms"] == 7.5
        assert snap["p50_ms"] == 20 and snap["p95_ms"] == 27 and snap["game_time_pct"] == 97
        assert snap["errors"] == 2 and snap["warnings"] == 1
        assert snap["interval_count"] == 2 and len(snap["intervals"]) == 2
        assert snap["profile"] == "PPSA23566"
        assert snap["title_profile"] == "PPSA23566"
        assert snap["portability_tier"] == "default"
        assert snap["quality"] == "0.5"
        assert snap["patch"] == "ufc6-visual-01.004.performance.json"
        assert isinstance(snap["uptime_s"], (int, float)) and snap["uptime_s"] >= 0
        assert snap["read_only"] is True
        assert fake_user not in raw_json, "personal username leaked"
        assert str(ROOT).lower() not in raw_json.lower(), "repo path leaked"
        assert td not in raw_json, "temp path leaked"
        samples = snap["error_samples"]
        assert len(samples) == 2
        assert any("C:\\Users\\<user>\\Documents\\save.dat" in sample for sample in samples), samples
        assert any("<repo>" in sample for sample in samples), samples

        # Missing log directory should not crash and should report found=false.
        empty_snap = build_snapshot(Path(td) / "does-not-exist")
        assert empty_snap["log"]["found"] is False and empty_snap["fps"] is None

        # Exercise the real HTTP server on an ephemeral loopback port.
        httpd = CompanionHTTPServer(
            (LOOPBACK, 0), CompanionHandler, log_dir=log_dir, bind=LOOPBACK
        )
        port = httpd.server_address[1]
        thread = threading.Thread(
            target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
        )
        thread.start()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            base = f"http://127.0.0.1:{port}"
            with opener.open(base + "/api/health", timeout=5) as resp:
                assert resp.status == 200
                assert "application/json" in resp.headers.get("Content-Type", "")
                health = json.loads(resp.read().decode("utf-8"))
            assert health["ok"] is True and health["log_found"] is True
            assert health["bind"] == "127.0.0.1" and health["read_only"] is True

            with opener.open(base + "/api/stats", timeout=5) as resp:
                assert resp.status == 200
                stats = json.loads(resp.read().decode("utf-8"))
            assert stats["fps"] == 50.0 and stats["errors"] == 2
            assert stats["patch"] == "ufc6-visual-01.004.performance.json"
            stats_raw = json.dumps(stats, ensure_ascii=False)
            assert fake_user not in stats_raw and str(ROOT).lower() not in stats_raw.lower()

            with opener.open(base + "/", timeout=5) as resp:
                assert resp.status == 200
                assert "text/html" in resp.headers.get("Content-Type", "")
                csp = resp.headers.get("Content-Security-Policy", "")
                assert "default-src 'none'" in csp or "default-src" in csp
                body = resp.read().decode("utf-8")
            assert "<!DOCTYPE html>" in body
            assert "UFC6-Kyty Companion" in body
            assert "<canvas" in body
            assert "http://" not in body and "https://" not in body
            assert "<script src" not in body.lower() and "<link" not in body.lower()
            assert "fetch(\"/api/stats\"" in body

            try:
                opener.open(base + "/nope", timeout=5)
                raise AssertionError("unknown path should return 404")
            except urllib.error.HTTPError as exc:
                assert exc.code == 404

            req = urllib.request.Request(
                base + "/api/stats", data=b"{}", method="POST",
                headers={"Content-Type": "application/json"},
            )
            try:
                opener.open(req, timeout=5)
                raise AssertionError("POST should return 405")
            except urllib.error.HTTPError as exc:
                assert exc.code == 405
                assert "GET" in (exc.headers.get("Allow") or "")
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=5)

        # --once CLI path prints exactly one JSON document and exits 0.
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            rc = main(["--once", "--log-dir", str(log_dir), "--port", "0"])
        assert rc == 0, rc
        once = json.loads(buf.getvalue())
        assert once["fps"] == 50.0 and once["log"]["found"] is True
        assert fake_user not in buf.getvalue() and str(ROOT).lower() not in buf.getvalue().lower()

    print("companion_server selftest ok")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="companion_server.py",
        description="Local read-only companion telemetry dashboard for UFC6-Kyty logs "
        "(bound to 127.0.0.1 only).",
    )
    parser.add_argument("--port", type=parse_port, default=DEFAULT_PORT,
                        help="TCP port on 127.0.0.1 (default 8765; 0 picks a free port)")
    parser.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR), metavar="DIR",
                        help="folder containing jogar_*.log (default <repo>/_Logs)")
    parser.add_argument("--bind", type=validate_bind, default=LOOPBACK, metavar="ADDR",
                        help="loopback only: 127.0.0.1 (default) or localhost")
    parser.add_argument("--once", action="store_true",
                        help="print one JSON snapshot and exit")
    parser.add_argument("--selftest", action="store_true",
                        help="run the built-in synthetic log + HTTP self-test")
    parser.add_argument("--verbose", action="store_true",
                        help="print HTTP access logs to stderr")
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    if args.once:
        snapshot = build_snapshot(args.log_dir, bind=args.bind, port=args.port)
        print(json.dumps(snapshot, indent=2, ensure_ascii=False))
        return 0
    try:
        httpd = CompanionHTTPServer(
            (args.bind, args.port),
            CompanionHandler,
            log_dir=args.log_dir,
            bind=args.bind,
            verbose=args.verbose,
        )
    except OSError as exc:
        print(f"error: cannot bind {args.bind}:{args.port}: {exc}", file=sys.stderr)
        return 1
    actual_port = httpd.server_address[1]
    print("UFC6-Kyty companion telemetry server (read-only, loopback only)", flush=True)
    print(f"  dashboard: http://{args.bind}:{actual_port}/", flush=True)
    print(f"  stats:     http://{args.bind}:{actual_port}/api/stats", flush=True)
    print(f"  health:    http://{args.bind}:{actual_port}/api/health", flush=True)
    print(f"  log dir:   {args.log_dir}", flush=True)
    print("  Press Ctrl+C to stop. It never starts, stops or controls game processes.", flush=True)
    try:
        httpd.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("\nStopping companion server.")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
