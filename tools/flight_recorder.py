#!/usr/bin/env python3
"""Anonymized flight-recorder bundle for UFC6-Kyty bug/performance reports.

Standard library only.  Reads one Kyty log and writes a ZIP containing:

  metadata.json          tool/schema/timestamp, OS/GPU info, detected
                         profile/quality/patch, last N drain-stats intervals
                         (timeline + summary), unique error/warning lines,
                         shader skip / shader-replace / patch lines and
                         screenshot metadata
  screenshots/screen_NN  optional screenshots renamed in sorted order
                         (extension preserved, original names dropped)

The raw log is never embedded, nor are game files, firmware or keys.  Paths
in every exposed string are sanitized: Windows user profiles become
C:\\Users\\<user>, the repository becomes <repo>, and Desktop paths become
<desktop>.  Review the ZIP (metadata.json) before attaching it to an issue.

Usage:
  python tools/flight_recorder.py bundle --log _Logs/jogar_YYYYMMDD_HHMMSS.log
  python tools/flight_recorder.py bundle --log FILE --out bundle.zip \
      [--screenshots "shots/*.png"] [--note "what happened"] \
      [--gpu "RX 5700 XT"] [--intervals 12]
  python tools/flight_recorder.py --selftest

Exit codes: 0 ok; 2 usage/validation/read error.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as _dt
import glob
import hashlib
import io
import json
import os
import platform
import re
import statistics
import struct
import sys
import tempfile
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path

TOOL_NAME = "tools/flight_recorder.py"
TOOL_VERSION = "1.0.0"
SCHEMA = 1
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INTERVALS = 12
MAX_INTERVALS = 200
HOT_FPS_THRESHOLD = 30.0

# ---------------------------------------------------------------------------
# Limits (reject oversized inputs instead of silently truncating the bundle)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Limits:
    max_log_bytes: int = 64 * 1024 * 1024
    max_screenshots: int = 10
    max_screenshot_bytes: int = 8 * 1024 * 1024
    max_total_input_bytes: int = 96 * 1024 * 1024
    max_output_bytes: int = 110 * 1024 * 1024
    max_errors: int = 100
    max_warnings: int = 100
    max_shader_patch: int = 80
    max_line_chars: int = 400
    max_note_chars: int = 2000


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

ERROR_RE = re.compile(
    r"\b(error|fatal)\b|materializ\w*[\s_-]*fail|fail\w*\s+to\s+materializ",
    re.IGNORECASE,
)
WARNING_RE = re.compile(r"\bwarn(?:ing)?\b", re.IGNORECASE)
SHADER_PATCH_RE = re.compile(
    r"shader-replace:"
    r"|skip-shader:"
    r"|KYTY_PRO_SKIP_SHADERS"
    r"|KYTY_DEBUG_SKIP_SHADERS"
    r"|skipping shader"
    r"|shader[^\n]*\bskipped\b"
    r"|shader[^\n]*\bkept:\s*no valid replacement"
    r"|\bcheat\b"
    r"|game[- ]patch"
    r"|visual patch"
    r"|portheon-patch|_launcher-patch|ufc6-visual-"
    r"|\bpatch(?:es)?\s+(?:applied|loaded|enabled|found|file)"
    r"|Title profile\s+",
    re.IGNORECASE,
)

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

# Never accept these as a log file (prevents accidentally bundling binaries/keys).
REJECTED_LOG_SUFFIXES = {
    ".exe", ".dll", ".sys", ".bin", ".pkg", ".self", ".elf", ".key", ".pem",
    ".pfx", ".p12", ".spv", ".zip", ".7z", ".rar", ".iso", ".cas", ".pak",
    ".sfo", ".dat", ".dmp", ".img",
}
SCREENSHOT_FORMATS = {
    ".png": "png",
    ".jpg": "jpeg",
    ".jpeg": "jpeg",
    ".webp": "webp",
    ".bmp": "bmp",
    ".gif": "gif",
}


class ToolError(Exception):
    """User-facing error (exit code 2)."""


# ---------------------------------------------------------------------------
# Shared read + redaction (duplicated on purpose; this file is standalone)
# ---------------------------------------------------------------------------
def _read_windows_shared(path: Path, max_bytes: int | None) -> bytes:
    """Read with FILE_SHARE_READ|WRITE|DELETE so a live log can still be read."""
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
        str(path), GENERIC_READ,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
        None, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, None,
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
    path = Path(path)
    if os.name == "nt":
        try:
            return _read_windows_shared(path, max_bytes)
        except OSError:
            pass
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


def sanitize_text(value, max_len: int = 400) -> str | None:
    """Redact personal/repo/desktop paths and strip control characters."""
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
# Parsing helpers
# ---------------------------------------------------------------------------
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


def _collect_unique(lines: list[str], pattern: re.Pattern, max_line_chars: int) -> dict:
    """Collect unique sanitized lines matching pattern, with counts/first line."""
    entries: dict[str, dict] = {}
    occurrences = 0
    for lineno, line in enumerate(lines, 1):
        if not pattern.search(line):
            continue
        text = sanitize_text(line.strip(), max_line_chars)
        if not text:
            continue
        occurrences += 1
        existing = entries.get(text)
        if existing is None:
            entries[text] = {"line": lineno, "count": 1, "text": text}
        else:
            existing["count"] += 1
    return {
        "items": list(entries.values()),
        "unique": len(entries),
        "occurrences": occurrences,
    }


def _drain_summary(rows: list[dict], timeline: list[dict]) -> dict:
    if not rows:
        return {
            "intervals_total": 0,
            "intervals_included": 0,
            "included_first_index": None,
            "included_last_index": None,
            "total_reported_duration_s": None,
            "latest_fps": None,
            "median_fps": None,
            "min_fps": None,
            "max_fps": None,
            "hot_median_fps": None,
            "hot_fallback_all": False,
            "median_gpu_busy_ms": None,
            "median_gpu_gap_ms": None,
            "median_p50_ms": None,
            "median_p95_ms": None,
        }
    fps_values = [r["fps"] for r in rows]
    hot = [r for r in rows if r["fps"] >= HOT_FPS_THRESHOLD]
    hot_fallback = not hot
    if hot_fallback:
        hot = rows
    durations = [r["duration_s"] for r in rows if r["duration_s"] is not None]
    busy = [r["gpu_busy_ms"] for r in rows]
    gap = [r["gpu_gap_ms"] for r in rows]
    p50 = [r["p50_ms"] for r in rows if r["p50_ms"] is not None]
    p95 = [r["p95_ms"] for r in rows if r["p95_ms"] is not None]
    return {
        "intervals_total": len(rows),
        "intervals_included": len(timeline),
        "included_first_index": timeline[0]["index"] if timeline else None,
        "included_last_index": timeline[-1]["index"] if timeline else None,
        "total_reported_duration_s": round(sum(durations), 2) if durations else None,
        "latest_fps": round(rows[-1]["fps"], 2),
        "median_fps": round(float(statistics.median(fps_values)), 2),
        "min_fps": round(min(fps_values), 2),
        "max_fps": round(max(fps_values), 2),
        "hot_median_fps": round(float(statistics.median(r["fps"] for r in hot)), 2),
        "hot_fallback_all": hot_fallback,
        "median_gpu_busy_ms": round(float(statistics.median(busy)), 3),
        "median_gpu_gap_ms": round(float(statistics.median(gap)), 3),
        "median_p50_ms": round(float(statistics.median(p50)), 2) if p50 else None,
        "median_p95_ms": round(float(statistics.median(p95)), 2) if p95 else None,
    }


# ---------------------------------------------------------------------------
# Screenshots and system metadata
# ---------------------------------------------------------------------------
def _image_dimensions(data: bytes, suffix: str) -> tuple[int | None, int | None]:
    """Validate image magic bytes and return (width, height) when cheap."""
    if suffix == ".png":
        if len(data) < 24 or not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ToolError("screenshot is not a valid PNG image")
        if data[12:16] != b"IHDR":
            raise ToolError("PNG screenshot is missing its IHDR header")
        width, height = struct.unpack(">II", data[16:24])
        if width <= 0 or height <= 0:
            raise ToolError("PNG screenshot has invalid dimensions")
        return width, height
    if suffix in (".jpg", ".jpeg"):
        if not data.startswith(b"\xff\xd8\xff"):
            raise ToolError("screenshot is not a valid JPEG image")
        i, n = 2, len(data)
        while i + 9 < n:
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            if i + 4 > n:
                break
            seg_len = int.from_bytes(data[i + 2:i + 4], "big")
            if seg_len < 2:
                break
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                          0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF) and i + 9 <= n:
                return (
                    int.from_bytes(data[i + 7:i + 9], "big"),
                    int.from_bytes(data[i + 5:i + 7], "big"),
                )
            i += 2 + seg_len
        return None, None
    if suffix == ".gif":
        if len(data) < 10 or data[:6] not in (b"GIF87a", b"GIF89a"):
            raise ToolError("screenshot is not a valid GIF image")
        width, height = struct.unpack("<HH", data[6:10])
        return width, height
    if suffix == ".bmp":
        if len(data) < 26 or data[:2] != b"BM":
            raise ToolError("screenshot is not a valid BMP image")
        width = int.from_bytes(data[18:22], "little", signed=True)
        height = int.from_bytes(data[22:26], "little", signed=True)
        return abs(width), abs(height)
    if suffix == ".webp":
        if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
            raise ToolError("screenshot is not a valid WebP image")
        return None, None
    raise ToolError(f"unsupported screenshot format: {suffix}")


def collect_screenshots(patterns: list[str], limits: Limits) -> list[dict]:
    """Expand globs, validate images and return bytes ready for the ZIP."""
    if not patterns:
        return []
    matched: list[Path] = []
    seen: set[str] = set()
    for pattern in patterns:
        try:
            hits = sorted(glob.glob(os.path.expanduser(pattern), recursive=True))
        except (OSError, re.error) as exc:
            raise ToolError(f"invalid screenshot pattern: {exc}") from None
        files = []
        for hit in hits:
            path = Path(hit)
            if path.is_dir():
                continue
            key = str(path.resolve()).lower() if path.exists() else str(path).lower()
            if key in seen:
                continue
            seen.add(key)
            files.append(path)
        if not files:
            raise ToolError(
                "screenshot pattern matched no files: " + _basename_any_sep(pattern)
            )
        matched.extend(files)

    if len(matched) > limits.max_screenshots:
        raise ToolError(
            f"too many screenshots: {len(matched)} matched, limit is "
            f"{limits.max_screenshots} (use --screenshots with a narrower glob)"
        )

    shots: list[dict] = []
    total = 0
    for path in matched:
        suffix = path.suffix.lower()
        if suffix not in SCREENSHOT_FORMATS:
            raise ToolError(
                f"unsupported screenshot extension {path.suffix or '(none)'}; "
                "allowed: " + ", ".join(sorted(SCREENSHOT_FORMATS))
            )
        if path.is_symlink():
            raise ToolError("screenshot symlinks are not accepted")
        if not path.is_file():
            raise ToolError("screenshot is not a regular file")
        try:
            st = path.stat()
        except OSError as exc:
            raise ToolError(f"cannot stat screenshot: {exc}") from None
        if st.st_size <= 0:
            raise ToolError("screenshot is empty")
        if st.st_size > limits.max_screenshot_bytes:
            raise ToolError(
                f"screenshot too large: {st.st_size} bytes, limit is "
                f"{limits.max_screenshot_bytes} bytes"
            )
        total += st.st_size
        if total > limits.max_total_input_bytes:
            raise ToolError(
                f"bundle inputs too large: {total} bytes, limit is "
                f"{limits.max_total_input_bytes} bytes"
            )
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise ToolError(f"cannot read screenshot: {exc}") from None
        width, height = _image_dimensions(data, suffix)
        shots.append(
            {
                "source_path": path,
                "data": data,
                "suffix": suffix,
                "format": SCREENSHOT_FORMATS[suffix],
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "width": width,
                "height": height,
            }
        )
    return shots


def detect_gpu() -> tuple[str | None, str | None]:
    """Best-effort Windows GPU name/driver via the display class registry."""
    if os.name != "nt":
        return None, None
    try:
        import winreg
    except ImportError:
        return None, None
    base = (
        r"SYSTEM\CurrentControlSet\Control\Class"
        r"\{4d36e968-e325-11ce-bfc1-08002be10318}"
    )
    found: list[tuple[str, str | None]] = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as root:
            for idx in range(24):
                try:
                    sub = winreg.EnumKey(root, idx)
                except OSError:
                    break
                if not sub.isdigit():
                    continue
                try:
                    with winreg.OpenKey(root, sub) as key:
                        desc, _ = winreg.QueryValueEx(key, "DriverDesc")
                        driver = None
                        try:
                            driver, _ = winreg.QueryValueEx(key, "DriverVersion")
                        except OSError:
                            pass
                        if isinstance(desc, str) and desc.strip():
                            found.append(
                                (desc.strip(), driver if isinstance(driver, str) else None)
                            )
                except OSError:
                    continue
    except OSError:
        return None, None
    if not found:
        return None, None
    chosen = found[0]
    for desc, driver in found:
        if not desc.lower().startswith("microsoft"):
            chosen = (desc, driver)
            break
    return sanitize_text(chosen[0], 120), sanitize_text(chosen[1], 80)


def collect_system(gpu_arg: str | None) -> dict:
    detected_gpu, detected_driver = detect_gpu()
    gpu = sanitize_text(gpu_arg, 120) if gpu_arg else detected_gpu
    return {
        "os": platform.system() or None,
        "os_release": platform.release() or None,
        "arch": platform.machine() or None,
        "gpu": gpu or None,
        "gpu_driver": detected_driver,
        "python": platform.python_version(),
    }


def _read_release_version() -> str | None:
    try:
        path = ROOT / "version.txt"
        if path.is_file():
            text = path.read_text(encoding="utf-8-sig", errors="replace").strip()
            return sanitize_text(text, 80) if text else None
    except OSError:
        pass
    return None


# ---------------------------------------------------------------------------
# Bundle building
# ---------------------------------------------------------------------------
def analyze_log(text: str, limits: Limits) -> dict:
    lines = text.splitlines()
    rows = parse_drain_rows(lines)
    detected = detect_metadata(lines)
    errors = _collect_unique(lines, ERROR_RE, limits.max_line_chars)
    warnings = _collect_unique(lines, WARNING_RE, limits.max_line_chars)
    shader_patch = _collect_unique(lines, SHADER_PATCH_RE, limits.max_line_chars)
    return {
        "line_count": len(lines),
        "rows": rows,
        "detected": detected,
        "errors": errors,
        "warnings": warnings,
        "shader_patch": shader_patch,
    }


def _cap_items(items: list[dict], limit: int) -> tuple[list[dict], bool]:
    if limit <= 0:
        return [], bool(items)
    return items[:limit], len(items) > limit


def build_metadata(
    analysis: dict,
    *,
    log_bytes: int,
    intervals: int,
    limits: Limits,
    note: str | None = None,
    gpu: str | None = None,
    screenshots: list[dict] | None = None,
    created: _dt.datetime | None = None,
) -> dict:
    created = created or _dt.datetime.now(_dt.timezone.utc)
    rows = analysis["rows"]
    timeline = rows[-intervals:] if intervals > 0 else []
    summary = _drain_summary(rows, timeline)

    error_items, errors_truncated = _cap_items(analysis["errors"]["items"], limits.max_errors)
    warning_items, warnings_truncated = _cap_items(analysis["warnings"]["items"], limits.max_warnings)
    shader_items, shader_truncated = _cap_items(
        analysis["shader_patch"]["items"], limits.max_shader_patch
    )

    shot_meta = []
    for index, shot in enumerate(screenshots or [], 1):
        entry = f"screenshots/screen_{index:02d}{shot['suffix']}"
        shot_meta.append(
            {
                "entry": entry,
                "format": shot["format"],
                "bytes": shot["bytes"],
                "sha256": shot["sha256"],
                "width": shot["width"],
                "height": shot["height"],
            }
        )

    return {
        "schema": SCHEMA,
        "tool": TOOL_NAME,
        "tool_version": TOOL_VERSION,
        "created_utc": created.astimezone(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "note": sanitize_text(note, limits.max_note_chars) if note else None,
        "system": collect_system(gpu),
        "release": {"version": _read_release_version()},
        "detected": analysis["detected"],
        "source": {
            "log_bytes": log_bytes,
            "log_lines": analysis["line_count"],
            "raw_log_included": False,
            "game_files_included": False,
            "keys_included": False,
        },
        "drain_stats": {
            "timeline": timeline,
            "summary": summary,
            "notes": [
                "timeline contains the last N drain-stats intervals in log order",
                "hot_median_fps uses intervals with fps >= 30 (boot/loading heuristic)",
            ],
        },
        "errors": error_items,
        "errors_truncated": errors_truncated,
        "warnings": warning_items,
        "warnings_truncated": warnings_truncated,
        "shader_patch": shader_items,
        "shader_patch_truncated": shader_truncated,
        "counts": {
            "errors_unique": analysis["errors"]["unique"],
            "errors_occurrences": analysis["errors"]["occurrences"],
            "warnings_unique": analysis["warnings"]["unique"],
            "warnings_occurrences": analysis["warnings"]["occurrences"],
            "shader_patch_unique": analysis["shader_patch"]["unique"],
            "shader_patch_occurrences": analysis["shader_patch"]["occurrences"],
        },
        "screenshots": shot_meta,
        "redaction": {
            "applied": True,
            "rules": [
                "Windows user profile paths -> C:\\Users\\<user>",
                "repository paths -> <repo>",
                "Desktop paths -> <desktop>",
                "Unix home paths -> /home/<user> or /Users/<user>",
                "raw log lines are not included; only sanitized unique excerpts",
            ],
        },
        "limits": {
            "max_log_bytes": limits.max_log_bytes,
            "max_screenshots": limits.max_screenshots,
            "max_screenshot_bytes": limits.max_screenshot_bytes,
            "max_total_input_bytes": limits.max_total_input_bytes,
            "max_line_chars": limits.max_line_chars,
        },
    }


def _zip_datetime(moment: _dt.datetime) -> tuple[int, int, int, int, int, int]:
    utc = moment.astimezone(_dt.timezone.utc)
    if utc.year < 1980:
        return (1980, 1, 1, 0, 0, 0)
    return (utc.year, utc.month, utc.day, utc.hour, utc.minute, utc.second)


def build_bundle(
    log_path: Path | str,
    out_path: Path | str,
    *,
    screenshot_patterns: list[str] | None = None,
    note: str | None = None,
    gpu: str | None = None,
    intervals: int = DEFAULT_INTERVALS,
    limits: Limits | None = None,
) -> dict:
    """Validate inputs, build the anonymized ZIP and return a summary dict."""
    limits = limits or Limits()
    log_path = Path(log_path).expanduser()
    out_path = Path(out_path).expanduser()

    if intervals < 1 or intervals > MAX_INTERVALS:
        raise ToolError(f"--intervals must be between 1 and {MAX_INTERVALS}")
    if not log_path.exists():
        raise ToolError("log file not found")
    if log_path.is_dir() or not log_path.is_file():
        raise ToolError("--log must point to a regular file")
    if log_path.is_symlink():
        raise ToolError("log symlinks are not accepted")
    if log_path.suffix.lower() in REJECTED_LOG_SUFFIXES:
        raise ToolError(
            f"refusing to read {log_path.suffix} as a log (game files/keys/binaries are not accepted)"
        )

    try:
        log_stat = log_path.stat()
    except OSError as exc:
        raise ToolError(f"cannot stat log: {exc}") from None
    if log_stat.st_size > limits.max_log_bytes:
        raise ToolError(
            f"log too large: {log_stat.st_size} bytes, limit is "
            f"{limits.max_log_bytes} bytes ({limits.max_log_bytes // (1024 * 1024)} MiB)"
        )
    try:
        log_data = read_file_shared(log_path, limits.max_log_bytes)
    except OSError as exc:
        raise ToolError(f"cannot read log: {exc}") from None
    if len(log_data) > limits.max_log_bytes:
        raise ToolError(
            f"log too large: {len(log_data)} bytes, limit is {limits.max_log_bytes} bytes"
        )
    log_text = decode_log_bytes(log_data)
    analysis = analyze_log(log_text, limits)

    shots = collect_screenshots(screenshot_patterns or [], limits)
    total_input = len(log_data) + sum(shot["bytes"] for shot in shots)
    if total_input > limits.max_total_input_bytes:
        raise ToolError(
            f"bundle inputs too large: {total_input} bytes, limit is "
            f"{limits.max_total_input_bytes} bytes"
        )

    if out_path.exists() and out_path.is_dir():
        raise ToolError("--out must be a ZIP file path, not a directory")
    out_resolved = out_path.resolve()
    protected_paths = [log_path]
    for shot in shots:
        protected_paths.append(shot["source_path"])
    for protected in protected_paths:
        if protected.exists() and protected.resolve() == out_resolved:
            raise ToolError("--out must not overwrite the log or a screenshot")

    created = _dt.datetime.now(_dt.timezone.utc)
    metadata = build_metadata(
        analysis,
        log_bytes=len(log_data),
        intervals=intervals,
        limits=limits,
        note=note,
        gpu=gpu,
        screenshots=shots,
        created=created,
    )
    meta_bytes = (
        json.dumps(metadata, indent=2, ensure_ascii=False) + "\n"
    ).encode("utf-8")

    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ToolError(f"cannot create output folder: {exc}") from None

    tmp_path = None
    try:
        fd, tmp_name = tempfile.mkstemp(
            prefix=out_path.name + ".", suffix=".tmp", dir=str(out_path.parent)
        )
        os.close(fd)
        tmp_path = Path(tmp_name)
        zip_date = _zip_datetime(created)
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            info = zipfile.ZipInfo("metadata.json", date_time=zip_date)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, meta_bytes)
            for index, shot in enumerate(shots, 1):
                entry = f"screenshots/screen_{index:02d}{shot['suffix']}"
                zinfo = zipfile.ZipInfo(entry, date_time=zip_date)
                zinfo.compress_type = zipfile.ZIP_DEFLATED
                zinfo.external_attr = 0o644 << 16
                zf.writestr(zinfo, shot["data"])
        size = tmp_path.stat().st_size
        if size > limits.max_output_bytes:
            raise ToolError(
                f"output ZIP too large: {size} bytes, limit is "
                f"{limits.max_output_bytes} bytes"
            )
        os.replace(tmp_path, out_path)
        tmp_path = None
    except ToolError:
        raise
    except OSError as exc:
        raise ToolError(f"cannot write ZIP: {exc}") from None
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink()
            except OSError:
                pass

    return {
        "out": str(out_path),
        "zip_bytes": out_path.stat().st_size,
        "entries": 1 + len(shots),
        "screenshots": len(shots),
        "metadata": metadata,
    }


def _default_out_path() -> Path:
    stamp = _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%d_%H%M%SZ")
    return Path.cwd() / f"ufc6-flight-recorder_{stamp}.zip"


def cmd_bundle(args) -> int:
    if not args.log:
        raise ToolError("--log FILE is required")
    out_path = Path(args.out).expanduser() if args.out else _default_out_path()
    result = build_bundle(
        args.log,
        out_path,
        screenshot_patterns=args.screenshots or [],
        note=args.note,
        gpu=args.gpu,
        intervals=args.intervals,
    )
    meta = result["metadata"]
    counts = meta["counts"]
    summary = meta["drain_stats"]["summary"]
    print(f"Wrote {result['out']} ({result['zip_bytes']} bytes)")
    print(
        f"  drain-stats intervals: {summary['intervals_included']} of "
        f"{summary['intervals_total']} included"
    )
    print(
        f"  errors: {counts['errors_unique']} unique ({counts['errors_occurrences']} lines); "
        f"warnings: {counts['warnings_unique']} unique ({counts['warnings_occurrences']} lines); "
        f"shader/patch: {counts['shader_patch_unique']} unique"
    )
    print(f"  screenshots: {result['screenshots']} renamed under screenshots/")
    print("  Review metadata.json before uploading; raw log and personal paths are not included.")
    return 0


# ---------------------------------------------------------------------------
# Selftest
# ---------------------------------------------------------------------------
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


def _make_png(width: int = 2, height: int = 1) -> bytes:
    def chunk(tag: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    raw = b"".join(b"\x00" + b"\x00\x00\x00" * width for _ in range(height))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def selftest() -> int:
    fake_user = "Test" + " User"
    fake_home = "C:" + "\\" + "Users" + "\\" + fake_user
    fake_docs = fake_home + "\\Documents\\save.dat"
    fake_desktop = fake_home + "\\Desktop\\shots\\personal.png"
    fake_unix = "/ho" + "me/" + "testuser" + "/notes.txt"
    raw_marker = "raw-log-only-marker-xyz-123"

    # Sanitizer checks (usernames with spaces included).
    assert sanitize_text("open " + fake_docs) == "open C:\\Users\\<user>\\Documents\\save.dat"
    assert fake_user not in sanitize_text("open " + fake_docs + " " + fake_desktop)
    assert sanitize_text("open " + fake_desktop) == "open <desktop>"
    assert sanitize_text("open " + fake_unix) == "open /home/<user>/notes.txt"
    assert sanitize_text("at " + str(ROOT) + "\\shaders\\x.spv") == "at <repo>\\shaders\\x.spv"
    assert str(ROOT).lower() not in sanitize_text("at " + str(ROOT) + "\\a").lower()

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        log_path = root / "jogar_20261221_150000.log"
        log_lines = [
            "Title profile PPSA23566: compute chain, 60 fps limit, present when ready, gpu-timestamp-scale 50",
            f"--game-patch {ROOT}\\ufc6-visual-01.004.json",
            "Cheat file sets gpu-timestamp-scale 50",
            "Successfully applied cheat: Render scale constant 0.7",
            f"shader-replace: 939730bf775eaf46 skipped (exact): unsupported {ROOT}\\shaders\\x.spv",
            "KYTY_PRO_SKIP_SHADERS: skipping shader 0x4136896e866848ff",
            "INFO: " + raw_marker,
            _synthetic_drain(10.0, 50.0, 12.5, 7.5),
            _synthetic_frame(20, 27, 35, 40, 6, 500, 1.2, 97),
            f"ERROR: failed to read {fake_docs}",
            f"ERROR: failed to read {fake_docs}",
            f"FATAL: materialize failed for {ROOT}\\shaders\\foo.spv",
            f"Warning: skipping shader 0x939730bf775eaf46: {fake_desktop}",
            f"Warning: skipping shader 0x939730bf775eaf46: {fake_desktop}",
            "Warning: unrelated warning line",
            _synthetic_drain(10.0, 0.5, 30.0, 2.0),
            _synthetic_frame(50, 70, 100, 120, 100, 200, 50.0, 80),
            "shader-replace: 5429ea1e35018eb5 kept: no valid replacement for translation 1111 (iface 2222)",
            _synthetic_drain(10.0, 42.0, 14.0, 6.0),
            _synthetic_frame(22, 29, 38, 45, 8, 420, 1.9, 96),
        ]
        log_path.write_text("\n".join(log_lines) + "\n", encoding="utf-8")

        shots_dir = root / "shots"
        shots_dir.mkdir()
        png = _make_png(2, 1)
        (shots_dir / "shot_alpha.png").write_bytes(png)
        (shots_dir / "shot_beta.png").write_bytes(png)

        out_zip = root / "bundle.zip"
        note = f"see {fake_desktop} and {fake_docs}"
        gpu = "RX 5700 XT (" + fake_home + ")"
        result = build_bundle(
            log_path,
            out_zip,
            screenshot_patterns=[str(shots_dir / "*.png")],
            note=note,
            gpu=gpu,
            intervals=2,
        )
        assert out_zip.is_file() and out_zip.stat().st_size > 0
        meta = result["metadata"]
        assert meta["tool"] == TOOL_NAME and meta["tool_version"] == TOOL_VERSION
        assert meta["schema"] == SCHEMA and meta["created_utc"].endswith("Z")
        assert meta["system"]["os"] and "RX 5700 XT" in meta["system"]["gpu"]
        assert meta["detected"]["title_profile"] == "PPSA23566"
        assert meta["detected"]["quality"] == "0.7"
        assert meta["detected"]["patch"] == "ufc6-visual-01.004.json"

        drain = meta["drain_stats"]
        assert drain["summary"]["intervals_total"] == 3
        assert drain["summary"]["intervals_included"] == 2
        assert drain["summary"]["included_first_index"] == 2
        assert drain["summary"]["included_last_index"] == 3
        assert [row["fps"] for row in drain["timeline"]] == [0.5, 42.0]
        assert drain["timeline"][1]["p50_ms"] == 22 and drain["timeline"][1]["p95_ms"] == 29
        assert drain["timeline"][1]["game_time_pct"] == 96
        assert drain["summary"]["latest_fps"] == 42.0

        counts = meta["counts"]
        assert counts["errors_unique"] == 2 and counts["errors_occurrences"] == 3
        assert counts["warnings_unique"] == 2 and counts["warnings_occurrences"] == 3
        error_texts = [entry["text"] for entry in meta["errors"]]
        assert any("C:\\Users\\<user>\\Documents\\save.dat" in t for t in error_texts), error_texts
        assert any("<repo>\\shaders\\foo.spv" in t for t in error_texts), error_texts
        dup_error = [e for e in meta["errors"] if "save.dat" in e["text"]]
        assert len(dup_error) == 1 and dup_error[0]["count"] == 2
        warning_texts = [entry["text"] for entry in meta["warnings"]]
        assert any("<desktop>" in t for t in warning_texts), warning_texts
        shader_texts = " | ".join(entry["text"] for entry in meta["shader_patch"])
        assert "shader-replace:" in shader_texts
        assert "KYTY_PRO_SKIP_SHADERS" in shader_texts
        assert "Render scale constant 0.7" in shader_texts
        assert "<repo>" in shader_texts
        assert meta["note"].count("<desktop>") == 1 and "<user>" in meta["note"]
        assert len(meta["screenshots"]) == 2
        assert meta["screenshots"][0]["entry"] == "screenshots/screen_01.png"
        assert meta["screenshots"][0]["width"] == 2 and meta["screenshots"][0]["height"] == 1

        with zipfile.ZipFile(out_zip, "r") as zf:
            names = zf.namelist()
            assert names == [
                "metadata.json",
                "screenshots/screen_01.png",
                "screenshots/screen_02.png",
            ], names
            assert zf.testzip() is None
            raw_zip_bytes = b"".join(zf.read(name) for name in names)
            meta_text = zf.read("metadata.json").decode("utf-8")
            meta_loaded = json.loads(meta_text)
            assert meta_loaded["screenshots"][1]["entry"] == "screenshots/screen_02.png"
            assert zf.read("screenshots/screen_01.png") == png

        assert fake_user not in meta_text, "personal username leaked"
        # JSON escapes backslashes: raw metadata.json has C:\\Users\\<user>.
        assert "C:\\\\Users\\\\<user>" in meta_text, meta_text[:600]
        assert "<repo>" in meta_text and "<desktop>" in meta_text
        assert str(ROOT).lower() not in meta_text.lower(), "repo path leaked"
        assert str(root).lower() not in meta_text.lower(), "temp path leaked"
        assert "shot_alpha.png" not in meta_text and "shot_beta.png" not in meta_text
        assert raw_marker not in meta_text, "raw log line leaked into metadata"
        assert raw_marker.encode() not in raw_zip_bytes, "raw log leaked into zip"

        # ---- rejection / limit checks ----
        def expect_error(callback, label):
            try:
                callback()
            except ToolError:
                return
            raise AssertionError(f"expected ToolError for {label}")

        expect_error(
            lambda: build_bundle(log_path, root / "too-big.zip", intervals=2,
                                 limits=Limits(max_log_bytes=64)),
            "oversized log",
        )
        expect_error(
            lambda: build_bundle(log_path, root / "too-many.zip", intervals=2,
                                 screenshot_patterns=[str(shots_dir / "*.png")],
                                 limits=Limits(max_screenshots=1)),
            "too many screenshots",
        )
        expect_error(
            lambda: build_bundle(log_path, root / "small-shot.zip", intervals=2,
                                 screenshot_patterns=[str(shots_dir / "*.png")],
                                 limits=Limits(max_screenshot_bytes=8)),
            "oversized screenshot",
        )
        fake_png = shots_dir / "not_really.png"
        fake_png.write_bytes(b"this is not an image")
        expect_error(
            lambda: build_bundle(log_path, root / "bad-img.zip", intervals=1,
                                 screenshot_patterns=[str(fake_png)]),
            "invalid image magic",
        )
        fake_key = root / "eboot.bin"
        fake_key.write_bytes(b"\x7fELF" + b"\x00" * 16)
        expect_error(
            lambda: build_bundle(fake_key, root / "key.zip", intervals=1),
            "binary/game file as log",
        )
        expect_error(
            lambda: build_bundle(root / "missing.log", root / "missing.zip"),
            "missing log",
        )
        expect_error(
            lambda: build_bundle(log_path, log_path, intervals=1),
            "output overwrites log",
        )
        expect_error(
            lambda: build_bundle(log_path, root / "zero.zip", intervals=0),
            "invalid intervals",
        )
        expect_error(
            lambda: build_bundle(log_path, root / "none.zip", intervals=1,
                                 screenshot_patterns=[str(root / "nomatch*.png")]),
            "empty screenshot glob",
        )
        assert not (root / "too-big.zip").exists()
        assert not (root / "too-many.zip").exists()

        # ---- CLI path ----
        cli_zip = root / "cli.zip"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            rc = main(["bundle", "--log", str(log_path), "--out", str(cli_zip),
                       "--note", "cli test", "--intervals", "1"])
        assert rc == 0, rc
        assert cli_zip.is_file()
        assert "Wrote " in buf.getvalue()
        with zipfile.ZipFile(cli_zip, "r") as zf:
            assert zf.namelist() == ["metadata.json"]
            cli_meta = json.loads(zf.read("metadata.json").decode("utf-8"))
        assert cli_meta["note"] == "cli test"
        assert len(cli_meta["drain_stats"]["timeline"]) == 1
        assert fake_user not in json.dumps(cli_meta)

    print("flight_recorder selftest ok")
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="flight_recorder.py",
        description="Create anonymized, issue-friendly flight-recorder ZIP bundles "
        "from a UFC6-Kyty log (raw log, game files and keys are never included).",
    )
    parser.add_argument("--selftest", action="store_true",
                        help="run the built-in synthetic log/redaction self-test")
    sub = parser.add_subparsers(dest="command")
    bundle = sub.add_parser(
        "bundle", help="build an anonymized ZIP bundle from a log file"
    )
    bundle.add_argument("--log", default=None, metavar="FILE",
                        help="Kyty log file (e.g. _Logs/jogar_YYYYMMDD_HHMMSS.log)")
    bundle.add_argument("--selftest", action="store_true",
                        help="run the built-in self-test")
    bundle.add_argument("--out", default=None, metavar="ZIP",
                        help="output ZIP path (default: ./ufc6-flight-recorder_<utc>.zip)")
    bundle.add_argument("--screenshots", action="append", default=[], metavar="GLOB",
                        help="screenshot glob to include (repeatable; renamed in the ZIP)")
    bundle.add_argument("--note", default=None, metavar="TEXT",
                        help="short description of what happened (sanitized, max 2000 chars)")
    bundle.add_argument("--gpu", default=None, metavar="TEXT",
                        help="GPU label (default: auto-detect on Windows when possible)")
    bundle.add_argument("--intervals", type=int, default=DEFAULT_INTERVALS, metavar="N",
                        help=f"number of last drain-stats intervals to include "
                             f"(default {DEFAULT_INTERVALS}, max {MAX_INTERVALS})")
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.selftest or getattr(args, "selftest", False):
        return selftest()
    if args.command == "bundle":
        try:
            return cmd_bundle(args)
        except ToolError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        except OSError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    parser.print_help(sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
