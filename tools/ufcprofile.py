#!/usr/bin/env python3
"""UFC6 community profile format (.ufcprofile) validator, creator and helper.

Standard library only.  The tool never launches the game, never edits
``jogar.ps1`` or other repository files, and never writes anything except the
single output file explicitly requested by ``create --out FILE``.

Usage:
  python tools/ufcprofile.py validate FILE [--root DIR] [--check-files]
                                           [--allow-experimental] [--json]
  python tools/ufcprofile.py create --name NAME --quality 0.5|0.7|0.8|0.9|1.0
                                    --out FILE [--author TEXT]
                                    [--description TEXT] [--target-gpu TEXT]
                                    [--license TEXT] [--created YYYY-MM-DD]
                                    [--root DIR] [--force]
  python tools/ufcprofile.py apply --profile FILE --dry-run [--game PATH]
                                   [--root DIR] [--allow-experimental]
                                   [--no-verify-files]
  python tools/ufcprofile.py apply --profile FILE --print-env
                                   [--root DIR] [--allow-experimental]
                                   [--no-verify-files]
  python tools/ufcprofile.py leaderboard --input results.jsonl [--json]
  python tools/ufcprofile.py --selftest

See docs/UFCPROFILE.md for the schema, allowlist, checksum and security model.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime
import hashlib
import io
import json
import math
import re
import statistics
import sys
import tempfile
from pathlib import Path

TOOL_NAME = "tools/ufcprofile.py"
SCHEMA_ID = "ufcprofile/v1"
GAME_VERSION = "01.004.000"

APPROVED_SKIP_SHADERS = ("939730bf775eaf46", "4136896e866848ff")
APPROVED_SKIP_VALUE = "939730bf775eaf46,4136896e866848ff"

QUALITY_VISUAL_PATCH = {
    0.5: "ufc6-visual-01.004.performance.json",
    0.7: "ufc6-visual-01.004.json",
    0.8: "ufc6-visual-01.004.quality08.json",
    0.9: "ufc6-visual-01.004.quality09.json",
    1.0: "ufc6-visual-01.004.quality10.json",
}
SHIPPED_PATCHES = set(QUALITY_VISUAL_PATCH.values())

# Render-scale mod names / "on" constants checked by jogar.ps1 Test-VisualPreset.
QUALITY_SCALE_MOD = {
    0.5: ("Render scale constant 0.5 (performance)", "0000003F"),
    0.7: ("Render scale constant 0.7", "3333333F"),
    0.8: ("Render scale constant 0.8 (original value)", "CDCC4C3F"),
    0.9: ("Render scale constant 0.9 (experimental)", "6666663F"),
    1.0: ("Render scale constant 1.0 (native 1080p)", "0000803F"),
}

# Expected SHA-256 of the shipped visual patches (used only when the patch file
# is not present under the selected root, e.g. creating a profile elsewhere).
KNOWN_PATCH_SHA256 = {
    "ufc6-visual-01.004.json": "1fb8272979c73b952ba68c91fae36bdaeea0029414d373d867ad58d3bf3adc52",
    "ufc6-visual-01.004.performance.json": "7debbbb0b6d3de7c8a854cb8741a2865bd75bb5dd933df1e4b78224dc2e8276b",
    "ufc6-visual-01.004.quality08.json": "f7716b6c8f3c9c861c0f2a304bd5659df170147293e96944273729347db4605f",
    "ufc6-visual-01.004.quality09.json": "f086aac6370cb59aef64fc0196e183dbb6a43d642446199b59f28e83f7043a7f",
    "ufc6-visual-01.004.quality10.json": "1badfd800cb6110f04b56d64ccd376f48765829e399e766b13198a1576ca4d4f",
}

# Safe env allowlist, derived from the tuning block in jogar.ps1.
ENV_DIRECT = {
    "KYTY_TRINITY_MODE": "1",
    "KYTY_PORTABILITY_TIER": "default",
    "KYTY_PORTABILITY_FORCE": "1",
    "KYTY_DCE_PLAN_ROOTS": "1",
    "KYTY_DCE_PLAN_ROOTS_HASHES": "47e9336dc80f381f,a8faef16ddd2db27",
    "KYTY_VIDEO_OUT_FHD": "1",
    "KYTY_BDA_ZERO_PAGE": "0",
    "KYTY_PRO_SKIP_SHADERS": APPROVED_SKIP_VALUE,
    "KYTY_SUBMIT_MIN_INTERVAL_US": "1000",
    "KYTY_UNMAP_DRAIN_NEEDED": "3",
    "KYTY_SHADOW_INTERVAL": "1",
    "KYTY_GC_DIRTY_INTERVAL": "30",
    "KYTY_FSR_VERSION": "3",
    "KYTY_FSR_SHARPNESS": "0.0",
}

ENV_ON_SWITCHES = (
    "KYTY_READBACK_QUEUE", "KYTY_UNMAP_SKIP_DRAIN", "KYTY_STAGING_DEVICE",
    "KYTY_COMPUTE_CHAIN", "KYTY_CHAIN_IMAGE_SKIP", "KYTY_SAMPLE_GENERAL",
    "KYTY_INDIRECT_IN_CHAIN", "KYTY_LATER_ACCESS", "KYTY_GPU_WRITE_RANGES",
    "KYTY_DEFER_DIRTY_READS", "KYTY_GPU_DIRTY_TRACK", "KYTY_LABEL_JOIN_UPLOADS",
    "KYTY_INDIRECT_THREADS_GPU", "KYTY_WRITE_DATA_BACKED", "KYTY_UNIFORM_BUFFERS",
    "KYTY_WAVE64_PROJECTION", "KYTY_HALF_UNIFORM", "KYTY_VB_IB_CACHE",
    "KYTY_DYNAMIC_STATE_CHAIN", "KYTY_WRITE_DATA_SPLIT", "KYTY_FILL_BATCH",
    "KYTY_THREADCOUNT_MERGE", "KYTY_THREADCOUNT_CPU", "KYTY_BVH8_WIDE_LOAD",
    "KYTY_BVH8_FAST_SORT", "KYTY_BVH8_FAST_STACK", "KYTY_THREADCOUNT_BATCH",
    "KYTY_THREADCOUNT_BATCH_TRUST_CHAIN", "KYTY_CROSS_BUFFER_CACHE",
    "KYTY_REFRESH_FAST", "KYTY_SAMPLER_GROUP", "KYTY_STAGE_RECORD_FAST",
    "KYTY_CROSS_BUFFER_CACHE_V2", "KYTY_VB_IB_CACHE_V2", "KYTY_STATS_THROTTLE",
    "KYTY_DEPTH_STENCIL_REUSE", "KYTY_SAMPLE_DEPTH_CLEAN", "KYTY_DEPTH_EPOCH_EXACT",
    "KYTY_TRANSIT_INLINE", "KYTY_SKIP_SAME_REGS", "KYTY_REFRESH_ADOPT_FAST",
    "KYTY_COMPUTE_FAST_PATH", "KYTY_DETILE_DIRECT", "KYTY_DESC_POOL_PREALLOC",
    "KYTY_LATE_UPLOAD_JOIN", "KYTY_REBIND_TIGHT", "KYTY_IMAGE_REFRESH_NARROW",
    "KYTY_GPU_READ_QUEUE", "KYTY_CORE_KEEP_OTHERS", "KYTY_SORT_PREFETCH",
)

ENV_OFF_SWITCHES = (
    "KYTY_GLOBAL_BARRIER_LITE", "KYTY_SHADER_BARRIER_NARROW",
    "KYTY_UPLOAD_BATCH_NARROW", "KYTY_FILL_BATCH_NARROW",
    "KYTY_TILER_BARRIER_NARROW", "KYTY_UPSCALER_BARRIER_NARROW",
)

ENV_TWO_SWITCHES = (
    "KYTY_PM4_FAST_REGS", "KYTY_DRAW_LEAN", "KYTY_COMPUTE_ADOPT_FAST",
    "KYTY_BIND_PLAN", "KYTY_GPU_MARK_SKIP",
)

ENV_ALLOWLIST = (
    set(ENV_DIRECT)
    | set(ENV_ON_SWITCHES)
    | set(ENV_OFF_SWITCHES)
    | set(ENV_TWO_SWITCHES)
)

# Launcher-managed path variables: fixed by jogar.ps1 / the launcher, never
# overridable from a community profile.
ENV_PATH_KEYS = {
    "KYTY_SHADER_REPLACE", "KYTY_FSR_DIR", "KYTY_SHADER_MAP",
    "KYTY_SHADER_MAP_ROOT", "KYTY_DLSS_DIR",
}

DEFAULT_ENV = dict(ENV_DIRECT)
for _key in ENV_ON_SWITCHES:
    DEFAULT_ENV[_key] = "1"
for _key in ENV_OFF_SWITCHES:
    DEFAULT_ENV[_key] = "0"
for _key in ENV_TWO_SWITCHES:
    DEFAULT_ENV[_key] = "2"
del _key

QUALITY_DESCRIPTIONS = {
    0.5: "Performance profile for AMD RDNA1: render scale 0.5 visual patch with the tuned jogar.ps1 AMD environment.",
    0.7: "Default profile for AMD RDNA1: render scale 0.7 visual patch with the tuned jogar.ps1 AMD environment.",
    0.8: "Experimental profile for AMD RDNA1: render scale 0.8 (original) visual patch with the tuned jogar.ps1 AMD environment.",
    0.9: "Experimental profile for AMD RDNA1: render scale 0.9 visual patch with the tuned jogar.ps1 AMD environment.",
    1.0: "Experimental profile for AMD RDNA1: render scale 1.0 (native 1080p) visual patch with the tuned jogar.ps1 AMD environment.",
}

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
KYTY_KEY_RE = re.compile(r"^KYTY_[A-Z0-9_]+$")
ENV_VALUE_RE = re.compile(r"^[A-Za-z0-9_,.\-]{1,128}$")
HEX16_LIST_RE = re.compile(r"^[0-9a-fA-F]{16}(,[0-9a-fA-F]{16}){0,31}$")
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SAFE_SEGMENT_RE = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9._-]*$")
PERSONAL_PATH_RE = re.compile(
    r"(?:[A-Za-z]:[\\/]+Users[\\/]+|/home/|/Users/)[^\\/\s\"'<>:`*?|]+",
    re.IGNORECASE,
)

TOP_KEYS = {"schema", "metadata", "render", "env", "patch_files"}
META_KEYS = {"name", "author", "description", "target_gpu", "game_version", "created", "license"}
RENDER_KEYS = {"quality", "visual_patch"}
LEADERBOARD_KEYS = {
    "schema", "profile", "gpu", "driver", "quality", "route", "game_version",
    "median_fps", "p95_ms", "notes",
}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _no_dup_pairs(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON key {key!r}")
        obj[key] = value
    return obj


def load_json_text(text: str):
    return json.loads(text, object_pairs_hook=_no_dup_pairs)


def default_root() -> Path:
    return Path(__file__).resolve().parent.parent


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _has_control(value: str) -> bool:
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in value)


def _has_personal_path(value: str) -> bool:
    return bool(PERSONAL_PATH_RE.search(value))


def is_safe_relpath(value) -> bool:
    if not isinstance(value, str) or not value or len(value) > 160:
        return False
    if value.startswith(("/", "\\")) or "\\" in value or ":" in value:
        return False
    parts = value.split("/")
    for part in parts:
        if not SAFE_SEGMENT_RE.match(part) or ".." in part:
            return False
    return True


def is_safe_patch_filename(value) -> bool:
    return (
        isinstance(value, str)
        and "/" not in value
        and is_safe_relpath(value)
        and value.endswith(".json")
        and len(value) <= 128
    )


def _req_text(obj, key, max_len, errors, warnings, *, allow_empty=False, path="metadata"):
    value = obj.get(key)
    if not isinstance(value, str):
        errors.append(f"{path}.{key}: required string")
        return None
    if not value.strip() and not allow_empty:
        errors.append(f"{path}.{key}: must not be empty")
        return None
    if len(value) > max_len:
        errors.append(f"{path}.{key}: too long (max {max_len} characters)")
        return None
    if _has_control(value):
        errors.append(f"{path}.{key}: control characters/newlines are not allowed")
        return None
    if _has_personal_path(value):
        errors.append(f"{path}.{key}: personal filesystem paths are not allowed")
        return None
    return value


def _opt_text(obj, key, max_len, errors, warnings, *, path="metadata"):
    if key not in obj:
        return None
    return _req_text(obj, key, max_len, errors, warnings, path=path)


# ---------------------------------------------------------------------------
# Profile validation
# ---------------------------------------------------------------------------
def validate_profile(data, allow_experimental: bool = False):
    """Validate a parsed profile object. Returns (errors, warnings)."""
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(data, dict):
        return ["profile root must be a JSON object"], warnings

    for key in data:
        if key not in TOP_KEYS:
            errors.append(f"unknown top-level key {key!r}")
    if data.get("schema") != SCHEMA_ID:
        errors.append(f"schema must be {SCHEMA_ID!r} (got {data.get('schema')!r})")

    # ---- metadata ---------------------------------------------------------
    meta = data.get("metadata")
    if not isinstance(meta, dict):
        errors.append("metadata must be an object")
    else:
        for key in meta:
            if key not in META_KEYS:
                errors.append(f"metadata: unknown key {key!r}")
        name = _req_text(meta, "name", 64, errors, warnings)
        if name is not None and not NAME_RE.match(name):
            errors.append("metadata.name: must match [A-Za-z0-9][A-Za-z0-9._-]{0,63}")
        _opt_text(meta, "author", 80, errors, warnings)
        _req_text(meta, "description", 500, errors, warnings)
        target = _req_text(meta, "target_gpu", 120, errors, warnings)
        if target is not None and "rdna1" not in target.lower():
            warnings.append("metadata.target_gpu: does not mention RDNA1 (this package targets AMD RDNA1)")
        gv = _req_text(meta, "game_version", 32, errors, warnings)
        if gv is not None and gv != GAME_VERSION:
            errors.append(f"metadata.game_version: must be {GAME_VERSION!r} (got {gv!r})")
        created = _req_text(meta, "created", 10, errors, warnings)
        if created is not None:
            if not DATE_RE.match(created):
                errors.append("metadata.created: must be YYYY-MM-DD")
            else:
                try:
                    datetime.date.fromisoformat(created)
                except ValueError:
                    errors.append(f"metadata.created: invalid calendar date {created!r}")
        _req_text(meta, "license", 64, errors, warnings)

    # ---- render -----------------------------------------------------------
    render = data.get("render")
    quality = None
    visual_patch = None
    if not isinstance(render, dict):
        errors.append("render must be an object")
    else:
        for key in render:
            if key not in RENDER_KEYS:
                errors.append(f"render: unknown key {key!r}")
        q = render.get("quality")
        if isinstance(q, bool) or not isinstance(q, (int, float)):
            errors.append("render.quality: must be a number (0.5, 0.7, 0.8, 0.9 or 1.0)")
        else:
            q = float(q)
            if q not in QUALITY_VISUAL_PATCH:
                errors.append(f"render.quality: must be 0.5, 0.7, 0.8, 0.9 or 1.0 (got {q!r})")
            else:
                quality = q
        vp = render.get("visual_patch")
        if not is_safe_patch_filename(vp):
            errors.append(
                "render.visual_patch: must be a plain .json filename "
                "(no directories, drive letters or '..')"
            )
        else:
            visual_patch = vp
            if vp in SHIPPED_PATCHES and quality is not None:
                expected = QUALITY_VISUAL_PATCH[quality]
                if vp != expected:
                    errors.append(
                        f"render.visual_patch: {vp!r} does not match quality {quality:g} "
                        f"(expected {expected!r})"
                    )

    # ---- env --------------------------------------------------------------
    env = data.get("env", {})
    if not isinstance(env, dict):
        errors.append("env must be an object mapping KYTY_* keys to string values")
        env = {}
    else:
        if len(env) > 128:
            errors.append("env: too many overrides (max 128)")
        for key, value in env.items():
            if not isinstance(key, str):
                errors.append("env: keys must be strings")
                continue
            if key not in ENV_ALLOWLIST:
                if key in ENV_PATH_KEYS:
                    errors.append(
                        f"env.{key}: launcher-managed path variable; profiles may not override it"
                    )
                elif key == "KYTY_DEBUG_SKIP_SHADERS":
                    errors.append(
                        "env.KYTY_DEBUG_SKIP_SHADERS: debug shader skipping is not allowed in profiles"
                    )
                elif not KYTY_KEY_RE.match(key):
                    errors.append(
                        f"env.{key}: only KYTY_* keys are allowed; unsafe/unknown variables "
                        "(PATH, LD_PRELOAD, VK_LAYER_PATH, ...) are rejected"
                    )
                else:
                    errors.append(f"env.{key}: not in the safe allowlist")
                continue
            if not isinstance(value, str):
                errors.append(f"env.{key}: value must be a string")
                continue
            if not value:
                errors.append(f"env.{key}: empty value not allowed (omit the key to keep the default)")
                continue
            if not ENV_VALUE_RE.match(value):
                errors.append(
                    f"env.{key}: value must match [A-Za-z0-9_,.-]{{1,128}} "
                    "(no spaces, quotes, $, ;, backticks, pipes or newlines)"
                )
                continue
            if _has_personal_path(value):
                errors.append(f"env.{key}: personal filesystem paths are not allowed")
                continue
            if key == "KYTY_PRO_SKIP_SHADERS":
                parts = value.lower().split(",")
                if len(parts) == 2 and set(parts) == set(APPROVED_SKIP_SHADERS):
                    pass
                elif allow_experimental and HEX16_LIST_RE.match(value):
                    warnings.append(
                        "env.KYTY_PRO_SKIP_SHADERS: experimental shader skip list allowed by "
                        f"--allow-experimental (approved pair is {APPROVED_SKIP_VALUE})"
                    )
                else:
                    errors.append(
                        "env.KYTY_PRO_SKIP_SHADERS: only the approved pair "
                        f"{APPROVED_SKIP_VALUE} is allowed (use --allow-experimental for other "
                        "comma-separated 16-hex lists)"
                    )
            elif key == "KYTY_DCE_PLAN_ROOTS_HASHES":
                if not HEX16_LIST_RE.match(value):
                    errors.append(
                        "env.KYTY_DCE_PLAN_ROOTS_HASHES: must be comma-separated 16-hex shader hashes"
                    )

    # ---- patch_files ------------------------------------------------------
    pf = data.get("patch_files", {})
    if not isinstance(pf, dict):
        errors.append("patch_files must be an object mapping relative paths to sha256 hex")
        pf = {}
    else:
        if len(pf) > 64:
            errors.append("patch_files: too many entries (max 64)")
        for rel, digest in pf.items():
            if not is_safe_relpath(rel):
                errors.append(
                    f"patch_files[{rel!r}]: path must be relative with safe segments "
                    "(no '..', backslashes, drive letters or leading '/')"
                )
                continue
            if _has_personal_path(rel):
                errors.append(f"patch_files[{rel!r}]: personal filesystem paths are not allowed")
                continue
            if not isinstance(digest, str) or not SHA256_RE.match(digest):
                errors.append(f"patch_files[{rel}]: sha256 must be 64 hex characters")
        if visual_patch is not None and visual_patch not in SHIPPED_PATCHES:
            if visual_patch not in pf:
                errors.append(
                    f"render.visual_patch {visual_patch!r}: custom visual patch must be listed "
                    "in patch_files with its sha256"
                )

    return errors, warnings


def check_visual_patch_content(path: Path, quality, shipped: bool, errors, warnings):
    try:
        data = load_json_text(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        errors.append(f"visual patch {path.name!r}: not valid JSON ({exc})")
        return
    if not isinstance(data, dict):
        errors.append(f"visual patch {path.name!r}: root must be a JSON object")
        return
    if data.get("id") and data.get("id") != "PPSA23566":
        warnings.append(
            f"visual patch {path.name!r}: id is {data.get('id')!r} (expected 'PPSA23566')"
        )
    if quality not in QUALITY_SCALE_MOD:
        return
    expected_name, expected_on = QUALITY_SCALE_MOD[quality]
    mods = data.get("mods")
    if not isinstance(mods, list):
        warnings.append(f"visual patch {path.name!r}: no mods list to verify render scale")
        return
    mod = next(
        (m for m in mods if isinstance(m, dict) and m.get("name") == expected_name), None
    )
    if mod is None:
        msg = f"visual patch {path.name!r}: mod {expected_name!r} not found"
        if shipped:
            errors.append(msg)
        else:
            warnings.append(msg)
        return
    if not mod.get("enabled") and quality != 0.8:
        errors.append(f"visual patch {path.name!r}: mod {expected_name!r} is disabled")
    memory = mod.get("memory")
    on_value = None
    if isinstance(memory, list) and memory and isinstance(memory[0], dict):
        on_value = memory[0].get("on")
    if isinstance(on_value, str) and on_value.upper() != expected_on.upper():
        errors.append(
            f"visual patch {path.name!r}: mod {expected_name!r} has on={on_value!r}, "
            f"expected {expected_on!r} for quality {quality:g}"
        )


def check_files(profile: dict, root: Path, errors, warnings):
    """Verify patch_files hashes and the visual patch under *root*."""
    root = root.resolve()
    pf = profile.get("patch_files")
    if not isinstance(pf, dict):
        pf = {}
    render = profile.get("render") if isinstance(profile.get("render"), dict) else {}
    visual_patch = render.get("visual_patch")

    for rel, expected in pf.items():
        if not is_safe_relpath(rel) or not isinstance(expected, str) or not SHA256_RE.match(expected):
            continue  # already reported by validate_profile
        candidate = root / rel
        try:
            resolved = candidate.resolve()
            resolved.relative_to(root)
        except (OSError, ValueError):
            errors.append(f"patch_files[{rel}]: path escapes the root directory")
            continue
        if not candidate.is_file():
            errors.append(f"patch_files[{rel}]: file not found under root")
            continue
        actual = sha256_file(candidate)
        if actual.lower() != expected.lower():
            errors.append(
                f"patch_files[{rel}]: sha256 mismatch (expected {expected.lower()}, got {actual})"
            )

    if isinstance(visual_patch, str) and is_safe_patch_filename(visual_patch):
        candidate = root / visual_patch
        if not candidate.is_file():
            errors.append(f"render.visual_patch {visual_patch!r}: file not found under root")
        else:
            if visual_patch not in pf:
                warnings.append(
                    f"render.visual_patch {visual_patch!r}: no expected sha256 in patch_files"
                )
            check_visual_patch_content(
                candidate,
                render.get("quality"),
                visual_patch in SHIPPED_PATCHES,
                errors,
                warnings,
            )


# ---------------------------------------------------------------------------
# CLI commands
# ---------------------------------------------------------------------------
def _read_bytes(path: Path):
    try:
        return path.read_bytes(), None
    except OSError as exc:
        return None, f"cannot read {path}: {exc}"


def cmd_validate(args) -> int:
    path = Path(args.file)
    raw, read_err = _read_bytes(path)
    if read_err:
        print(f"ERROR: {read_err}", file=sys.stderr)
        return 2
    digest = hashlib.sha256(raw).hexdigest()
    errors: list[str] = []
    warnings: list[str] = []
    data = None
    try:
        data = load_json_text(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError) as exc:
        errors.append(f"invalid JSON: {exc}")
    if data is not None:
        e, w = validate_profile(data, args.allow_experimental)
        errors += e
        warnings += w
        if not errors and args.check_files:
            root = Path(args.root).resolve() if args.root else default_root()
            if not root.is_dir():
                print(f"ERROR: root is not a directory: {root}", file=sys.stderr)
                return 2
            check_files(data, root, errors, warnings)

    ok = not errors
    summary = {
        "ok": ok,
        "file": path.name,
        "profile_sha256": digest,
        "name": None,
        "quality": None,
        "visual_patch": None,
        "env_keys": 0,
        "patch_files": 0,
        "warnings": warnings,
        "errors": errors,
    }
    if isinstance(data, dict):
        meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
        render = data.get("render") if isinstance(data.get("render"), dict) else {}
        env = data.get("env") if isinstance(data.get("env"), dict) else {}
        pf = data.get("patch_files") if isinstance(data.get("patch_files"), dict) else {}
        summary.update({
            "name": meta.get("name"),
            "quality": render.get("quality"),
            "visual_patch": render.get("visual_patch"),
            "env_keys": len(env),
            "patch_files": len(pf),
        })
    if args.json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    else:
        for w in warnings:
            print(f"WARNING: {w}", file=sys.stderr)
        if ok:
            print(
                f"OK {path.name}: name={summary['name']} quality={summary['quality']} "
                f"visual_patch={summary['visual_patch']} env={summary['env_keys']} "
                f"patch_files={summary['patch_files']} profile_sha256={digest}"
            )
        else:
            for e in errors:
                print(f"ERROR: {e}", file=sys.stderr)
    return 0 if ok else 1


def build_profile(name, quality, *, author=None, description=None, target_gpu=None,
                  license_text=None, created=None, root=None):
    """Build a v1 profile dict with the tuned defaults for *quality*."""
    root = Path(root).resolve() if root else default_root()
    visual_patch = QUALITY_VISUAL_PATCH[quality]
    patch_path = root / visual_patch
    if patch_path.is_file():
        digest = sha256_file(patch_path)
    else:
        digest = KNOWN_PATCH_SHA256[visual_patch]
    metadata = {"name": name}
    if author is not None:
        metadata["author"] = author
    metadata.update({
        "description": description if description is not None else QUALITY_DESCRIPTIONS[quality],
        "target_gpu": target_gpu if target_gpu is not None else "AMD RDNA1 (RX 5600/5700)",
        "game_version": GAME_VERSION,
        "created": created if created is not None else datetime.date.today().isoformat(),
        "license": license_text if license_text is not None else "GPL-2.0-or-later",
    })
    return {
        "schema": SCHEMA_ID,
        "metadata": metadata,
        "render": {"quality": quality, "visual_patch": visual_patch},
        "env": dict(sorted(DEFAULT_ENV.items())),
        "patch_files": {visual_patch: digest},
    }


def cmd_create(args) -> int:
    quality = float(args.quality)
    profile = build_profile(
        args.name,
        quality,
        author=args.author,
        description=args.description,
        target_gpu=args.target_gpu,
        license_text=args.license,
        created=args.created,
        root=args.root,
    )
    errors, warnings = validate_profile(profile)
    if errors:
        for e in errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return 1
    for w in warnings:
        print(f"WARNING: {w}", file=sys.stderr)

    out = Path(args.out)
    if out.exists() and not args.force:
        print(f"ERROR: {out} already exists (use --force to overwrite)", file=sys.stderr)
        return 2
    if out.is_dir():
        print(f"ERROR: {out} is a directory", file=sys.stderr)
        return 2
    text = json.dumps(profile, indent=2, ensure_ascii=False) + "\n"
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    except OSError as exc:
        print(f"ERROR: cannot write {out}: {exc}", file=sys.stderr)
        return 2
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    print(
        f"created {out}: name={profile['metadata']['name']} quality={quality:g} "
        f"visual_patch={profile['render']['visual_patch']} sha256={digest}"
    )
    return 0


def _ps_single_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def cmd_apply(args) -> int:
    if args.dry_run and args.print_env:
        print("ERROR: choose either --dry-run or --print-env, not both", file=sys.stderr)
        return 2
    if not args.dry_run and not args.print_env:
        print(
            "ERROR: apply is read-only: use --dry-run to print the env + jogar.ps1 command "
            "or --print-env for launcher-env.txt lines. This tool never launches the game, "
            "never edits jogar.ps1 and never writes files.",
            file=sys.stderr,
        )
        return 2

    path = Path(args.profile)
    raw, read_err = _read_bytes(path)
    if read_err:
        print(f"ERROR: {read_err}", file=sys.stderr)
        return 2
    try:
        data = load_json_text(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError) as exc:
        print(f"ERROR: invalid JSON: {exc}", file=sys.stderr)
        return 1
    errors, warnings = validate_profile(data, args.allow_experimental)
    if not errors and not args.no_verify_files:
        root = Path(args.root).resolve() if args.root else default_root()
        if not root.is_dir():
            print(f"ERROR: root is not a directory: {root}", file=sys.stderr)
            return 2
        check_files(data, root, errors, warnings)
    if errors:
        for e in errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return 1
    for w in warnings:
        print(f"WARNING: {w}", file=sys.stderr)

    meta = data["metadata"]
    render = data["render"]
    env = data.get("env", {})
    quality = float(render["quality"])
    visual_patch = render["visual_patch"]
    digest = hashlib.sha256(raw).hexdigest()

    if args.print_env:
        for key in sorted(env):
            print(f"{key}={env[key]}")
        return 0

    game = args.game if args.game is not None else "<game-folder>"
    if _has_control(game) or len(game) > 1024:
        print("ERROR: --game must be a single-line path without control characters", file=sys.stderr)
        return 2

    lines = [
        f"# UFC6 community profile: {meta['name']} (schema {SCHEMA_ID})",
        f"# quality: {quality:g} | visual patch: {visual_patch}",
        f"# profile sha256: {digest}",
    ]
    diff_keys = sorted(k for k, v in env.items() if DEFAULT_ENV.get(k) != v)
    if diff_keys:
        lines.append(
            "# NOTE: jogar.ps1 applies its built-in AMD env block unconditionally and will "
            "overwrite these differing overrides: " + ", ".join(diff_keys)
        )
        lines.append(
            "#       Use --print-env for launcher-env.txt (UFC6-Launcher.exe test hook) or "
            "test manually; this tool never edits jogar.ps1."
        )
    if visual_patch not in SHIPPED_PATCHES:
        lines.append(
            f"# NOTE: custom visual_patch {visual_patch!r} is not selected by jogar.ps1 -Quality; "
            "jogar.ps1 only maps 0.5/0.7/0.8/0.9/1.0 to the shipped patches."
        )
    for key in sorted(env):
        lines.append(f"$env:{key} = '{env[key]}'")
    lines.append(
        "powershell -NoProfile -ExecutionPolicy Bypass -File jogar.ps1 "
        f"-Quality {quality:.1f} -Game {_ps_single_quote(game)}"
    )
    print("\n".join(lines))
    return 0


# ---------------------------------------------------------------------------
# Leaderboard
# ---------------------------------------------------------------------------
def _clean_label(value: str, max_len: int = 80) -> str:
    cleaned = "".join(ch for ch in value if ord(ch) >= 32 and ord(ch) != 127).strip()
    cleaned = PERSONAL_PATH_RE.sub("<user>", cleaned)
    return cleaned[:max_len]


def _finite_number(value, field, line_no, errors, *, required=False):
    if value is None:
        if required:
            errors.append(f"line {line_no}: {field} is required")
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        errors.append(f"line {line_no}: {field} must be a number")
        return None
    number = float(value)
    if not math.isfinite(number) or number <= 0 or number > 1000:
        errors.append(f"line {line_no}: {field} must be a finite number in (0, 1000]")
        return None
    return number


def parse_results_text(text: str):
    """Parse JSONL leaderboard results. Returns (rows, errors)."""
    rows: list[dict] = []
    errors: list[str] = []
    for line_no, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            item = load_json_text(stripped)
        except ValueError as exc:
            errors.append(f"line {line_no}: invalid JSON ({exc})")
            continue
        if not isinstance(item, dict):
            errors.append(f"line {line_no}: each line must be a JSON object")
            continue
        line_errors: list[str] = []
        for key in item:
            if key not in LEADERBOARD_KEYS:
                line_errors.append(f"line {line_no}: unknown field {key!r}")
        if "schema" in item:
            schema = item["schema"]
            if isinstance(schema, bool) or schema != 1:
                line_errors.append(f"line {line_no}: schema must be 1")
        profile = item.get("profile")
        if not isinstance(profile, str) or not NAME_RE.match(profile):
            line_errors.append(
                f"line {line_no}: profile must match [A-Za-z0-9][A-Za-z0-9._-]{{0,63}}"
            )
        median_fps = _finite_number(item.get("median_fps"), "median_fps", line_no, line_errors, required=True)
        p95_ms = _finite_number(item.get("p95_ms"), "p95_ms", line_no, line_errors)
        quality = item.get("quality")
        if quality is not None:
            if isinstance(quality, bool) or not isinstance(quality, (int, float)) or float(quality) not in QUALITY_VISUAL_PATCH:
                line_errors.append(f"line {line_no}: quality must be 0.5, 0.7, 0.8, 0.9 or 1.0")
        labels = {}
        for key, max_len in (("gpu", 80), ("driver", 80), ("route", 80), ("notes", 200)):
            value = item.get(key)
            if value is None:
                labels[key] = None
            elif not isinstance(value, str):
                line_errors.append(f"line {line_no}: {key} must be a string")
            elif _has_control(value):
                line_errors.append(f"line {line_no}: {key} contains control characters")
            elif len(value) > 500:
                line_errors.append(f"line {line_no}: {key} is too long (max 500 characters)")
            else:
                labels[key] = _clean_label(value, max_len)
        gv = item.get("game_version")
        if gv is not None and (not isinstance(gv, str) or len(gv) > 32 or _has_control(gv)):
            line_errors.append(f"line {line_no}: game_version must be a short string")
        if line_errors:
            errors.extend(line_errors)
            continue
        rows.append({
            "profile": profile,
            "median_fps": median_fps,
            "p95_ms": p95_ms,
            "quality": float(quality) if quality is not None else None,
            "gpu": labels["gpu"],
            "driver": labels["driver"],
            "route": labels["route"],
            "notes": labels["notes"],
            "game_version": gv,
        })
    return rows, errors


def build_leaderboard(rows: list[dict]):
    groups: dict[str, list[dict]] = {}
    for row in rows:
        groups.setdefault(row["profile"], []).append(row)
    entries = []
    missing_p95_runs = 0
    for profile, items in groups.items():
        fps_values = [r["median_fps"] for r in items]
        p95_values = [r["p95_ms"] for r in items if r["p95_ms"] is not None]
        missing_p95_runs += len(items) - len(p95_values)
        entries.append({
            "profile": profile,
            "runs": len(items),
            "median_fps": round(statistics.median(fps_values), 1),
            "p95_ms": round(statistics.median(p95_values), 2) if p95_values else None,
            "worst_p95_ms": round(max(p95_values), 2) if p95_values else None,
            "p95_runs": len(p95_values),
            "gpus": sorted({r["gpu"] for r in items if r["gpu"]}),
            "routes": sorted({r["route"] for r in items if r["route"]}),
        })
    entries.sort(
        key=lambda e: (
            -e["median_fps"],
            e["p95_ms"] if e["p95_ms"] is not None else float("inf"),
            e["profile"],
        )
    )
    for index, entry in enumerate(entries, 1):
        entry["rank"] = index
    ranking = [
        {
            "rank": e["rank"],
            "profile": e["profile"],
            "runs": e["runs"],
            "median_fps": e["median_fps"],
            "p95_ms": e["p95_ms"],
            "worst_p95_ms": e["worst_p95_ms"],
            "p95_runs": e["p95_runs"],
            "gpus": e["gpus"],
            "routes": e["routes"],
        }
        for e in entries
    ]
    notes = [
        "median_fps is the median of each run's median_fps; p95_ms is the median of runs' "
        "p95_ms; worst_p95_ms is the max p95_ms across runs.",
        "Ranked by median_fps descending, then p95_ms ascending (runs without p95 sort last); "
        "remaining ties sort by profile name.",
        "Only comparable with the same GPU, driver, route, duration, cache state and game "
        "version; this is a coarse summary, not a universal performance guarantee.",
    ]
    if missing_p95_runs:
        notes.append(
            f"{missing_p95_runs} run(s) had no p95_ms and were ignored for the p95 columns."
        )
    return ranking, notes


def _md_cell(value) -> str:
    if value is None or value == "":
        return "-"
    return str(value).replace("|", "\\|").replace("\n", " ")


def cmd_leaderboard(args) -> int:
    path = Path(args.input)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"ERROR: cannot read {path}: {exc}", file=sys.stderr)
        return 2
    rows, errors = parse_results_text(text)
    if errors:
        for e in errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return 1
    if not rows:
        print("ERROR: no benchmark results found in input", file=sys.stderr)
        return 1
    ranking, notes = build_leaderboard(rows)
    result = {
        "schema": 1,
        "tool": TOOL_NAME,
        "rows": len(rows),
        "ranking": ranking,
        "notes": notes,
    }
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    print("| # | Profile | Runs | Median fps | p95 ms | Worst p95 ms | GPU | Route |")
    print("|---:|---|---:|---:|---:|---:|---|---|")
    for entry in ranking:
        gpus = "; ".join(entry["gpus"]) if entry["gpus"] else None
        routes = "; ".join(entry["routes"]) if entry["routes"] else None
        print(
            f"| {entry['rank']} | {_md_cell(entry['profile'])} | {entry['runs']} | "
            f"{entry['median_fps']:.1f} | {_md_cell(entry['p95_ms'])} | "
            f"{_md_cell(entry['worst_p95_ms'])} | {_md_cell(gpus)} | {_md_cell(routes)} |"
        )
    print()
    for note in notes:
        print(f"Note: {note}")
    return 0


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------
def _run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main(argv)
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 2
    return code, out.getvalue(), err.getvalue()


def selftest() -> int:
    # ---- allowlist / defaults invariants ---------------------------------
    assert set(DEFAULT_ENV) == ENV_ALLOWLIST
    assert len(DEFAULT_ENV) == 75, len(DEFAULT_ENV)
    for key in DEFAULT_ENV:
        assert KYTY_KEY_RE.match(key)
        assert ENV_VALUE_RE.match(DEFAULT_ENV[key]), (key, DEFAULT_ENV[key])
    for unsafe in ("PATH", "LD_PRELOAD", "LD_LIBRARY_PATH", "VK_LAYER_PATH",
                   "PYTHONPATH", "KYTY_FSR_DIR", "KYTY_DEBUG_SKIP_SHADERS", "KYTY_FOO"):
        assert unsafe not in ENV_ALLOWLIST
    assert DEFAULT_ENV["KYTY_PRO_SKIP_SHADERS"] == APPROVED_SKIP_VALUE

    with tempfile.TemporaryDirectory(prefix="ufcprofile_selftest_") as td:
        tmp = Path(td)
        root = tmp / "root"
        root.mkdir()
        patch07 = {
            "id": "PPSA23566",
            "mods": [{
                "name": "Render scale constant 0.7",
                "type": "checkbox",
                "enabled": True,
                "memory": [{"off": "CDCC4C3F", "on": "3333333F", "offset": "0x94E3138"}],
            }],
        }
        patch05 = {
            "id": "PPSA23566",
            "mods": [{
                "name": "Render scale constant 0.5 (performance)",
                "type": "checkbox",
                "enabled": True,
                "memory": [{"off": "CDCC4C3F", "on": "0000003F", "offset": "0x94E3138"}],
            }],
        }
        patch09 = {
            "id": "PPSA23566",
            "mods": [{
                "name": "Render scale constant 0.9 (experimental)",
                "type": "checkbox",
                "enabled": True,
                "memory": [{"off": "CDCC4C3F", "on": "6666663F", "offset": "0x94E3138"}],
            }],
        }
        patch10 = {
            "id": "PPSA23566",
            "mods": [{
                "name": "Render scale constant 1.0 (native 1080p)",
                "type": "checkbox",
                "enabled": True,
                "memory": [{"off": "CDCC4C3F", "on": "0000803F", "offset": "0x94E3138"}],
            }],
        }
        for q, patch in ((0.7, patch07), (0.5, patch05), (0.9, patch09), (1.0, patch10)):
            (root / QUALITY_VISUAL_PATCH[q]).write_text(json.dumps(patch), encoding="utf-8")

        profiles = tmp / "profiles"
        p07 = profiles / "default-07.ufcprofile.json"
        p05 = profiles / "fast-05.ufcprofile.json"
        p09 = profiles / "quality-09.ufcprofile.json"
        p10 = profiles / "quality-10.ufcprofile.json"
        for name, quality, out in (("default-07", "0.7", p07), ("fast-05", "0.5", p05),
                                   ("quality-09", "0.9", p09), ("quality-10", "1.0", p10)):
            code, out_text, err_text = _run_cli([
                "create", "--name", name, "--quality", quality, "--out", str(out),
                "--root", str(root), "--created", "2026-12-21",
                "--author", "selftest", "--license", "MIT",
            ])
            assert code == 0, (code, out_text, err_text)
            assert out.is_file()
            content = out.read_text(encoding="utf-8")
            assert td not in content and "Users" not in content and "selftest_selftest" not in content
            code, out_text, err_text = _run_cli([
                "validate", str(out), "--root", str(root), "--check-files",
            ])
            assert code == 0, (code, out_text, err_text)
            assert f"OK {name}" in out_text, out_text

        # create refuses overwrite without --force, allows with --force
        code, _, err_text = _run_cli([
            "create", "--name", "default-07", "--quality", "0.7", "--out", str(p07),
            "--root", str(root), "--created", "2026-12-21",
        ])
        assert code == 2 and "already exists" in err_text, (code, err_text)
        code, _, err_text = _run_cli([
            "create", "--name", "default-07", "--quality", "0.7", "--out", str(p07),
            "--root", str(root), "--created", "2026-12-21", "--force",
        ])
        assert code == 0, (code, err_text)

        base = load_json_text(p07.read_text(encoding="utf-8"))
        assert base["render"]["quality"] == 0.7
        assert base["render"]["visual_patch"] == QUALITY_VISUAL_PATCH[0.7]
        assert base["env"] == DEFAULT_ENV
        assert base["patch_files"][QUALITY_VISUAL_PATCH[0.7]] == sha256_file(root / QUALITY_VISUAL_PATCH[0.7])
        base05 = load_json_text(p05.read_text(encoding="utf-8"))
        assert base05["render"]["quality"] == 0.5
        assert base05["render"]["visual_patch"] == QUALITY_VISUAL_PATCH[0.5]
        base09 = load_json_text(p09.read_text(encoding="utf-8"))
        assert base09["render"]["quality"] == 0.9
        assert base09["render"]["visual_patch"] == QUALITY_VISUAL_PATCH[0.9]
        base10 = load_json_text(p10.read_text(encoding="utf-8"))
        assert base10["render"]["quality"] == 1.0
        assert base10["render"]["visual_patch"] == QUALITY_VISUAL_PATCH[1.0]
        assert "\"quality\": 1.0" in p10.read_text(encoding="utf-8")

        def mutate(fn, *, allow_experimental=False):
            obj = json.loads(json.dumps(base))
            fn(obj)
            return validate_profile(obj, allow_experimental)

        def expect_error(fn, needle=None, *, allow_experimental=False):
            e, _ = mutate(fn, allow_experimental=allow_experimental)
            assert e, f"expected error for {fn}"
            if needle:
                assert any(needle in msg for msg in e), (needle, e)

        # base is valid (author omitted is optional too)
        e, w = validate_profile(base)
        assert not e, e
        e, _ = mutate(lambda o: o["metadata"].pop("author", None))
        assert not e, e

        # schema / structure
        expect_error(lambda o: o.update(schema="ufcprofile/v2"), "schema")
        expect_error(lambda o: o.update(extra=1), "unknown top-level")
        expect_error(lambda o: o["metadata"].pop("description"), "description")
        expect_error(lambda o: o["metadata"].update(game_version="01.005.000"), "game_version")
        expect_error(lambda o: o["metadata"].update(created="2026-13-40"), "created")
        expect_error(lambda o: o["metadata"].update(created="2026-2-3"), "created")
        expect_error(lambda o: o["metadata"].update(description="C:\\Users\\Alice\\secret"), "personal")
        expect_error(lambda o: o["metadata"].update(author="/home/bob"), "personal")
        expect_error(lambda o: o["metadata"].update(name="../evil"), "metadata.name")
        e, w = mutate(lambda o: o["metadata"].update(target_gpu="Generic GPU"))
        assert not e and any("RDNA1" in msg for msg in w), (e, w)

        # render
        expect_error(lambda o: o["render"].update(quality=0.6), "render.quality")
        expect_error(lambda o: o["render"].update(quality=True), "render.quality")
        expect_error(lambda o: o["render"].update(visual_patch=QUALITY_VISUAL_PATCH[0.5]), "does not match quality")
        expect_error(lambda o: o["render"].update(visual_patch="../evil.json"), "visual_patch")
        expect_error(lambda o: o["render"].update(visual_patch="sub/patch.json"), "visual_patch")
        expect_error(lambda o: o["render"].update(visual_patch="C:\\evil.json"), "visual_patch")
        expect_error(lambda o: o["render"].update(visual_patch="evil.exe"), "visual_patch")
        expect_error(lambda o: o["render"].update(visual_patch="custom.json"), "custom visual patch")
        e, _ = mutate(lambda o: (o["render"].update(visual_patch="custom.json"),
                                  o["patch_files"].update({"custom.json": "0" * 64})))
        assert not e, e

        # env allowlist
        for bad_key in ("PATH", "LD_PRELOAD", "VK_LAYER_PATH", "KYTY_FOO",
                        "KYTY_FSR_DIR", "KYTY_DEBUG_SKIP_SHADERS"):
            expect_error(lambda o, k=bad_key: o["env"].update({k: "1"}), bad_key)
        for bad_val in ("1;calc", "$(x)", "a b", "", "a|b", "a`b", "x\ny"):
            expect_error(lambda o, v=bad_val: o["env"].update({"KYTY_TRINITY_MODE": v}), "KYTY_TRINITY_MODE")
        expect_error(lambda o: o["env"].update({"KYTY_TRINITY_MODE": 0}), "value must be a string")

        # approved / experimental shader skip
        e, _ = mutate(lambda o: o["env"].update({"KYTY_PRO_SKIP_SHADERS": APPROVED_SKIP_VALUE}))
        assert not e, e
        e, _ = mutate(lambda o: o["env"].update({"KYTY_PRO_SKIP_SHADERS": "4136896e866848ff,939730bf775eaf46"}))
        assert not e, e
        expect_error(lambda o: o["env"].update({"KYTY_PRO_SKIP_SHADERS": "939730bf775eaf46"}), "KYTY_PRO_SKIP_SHADERS")
        expect_error(lambda o: o["env"].update({"KYTY_PRO_SKIP_SHADERS": "deadbeefdeadbeef,4136896e866848ff"}), "KYTY_PRO_SKIP_SHADERS")
        expect_error(lambda o: o["env"].update({"KYTY_PRO_SKIP_SHADERS": "939730bf775eaf46,4136896e866848ff,deadbeefdeadbeef"}), "KYTY_PRO_SKIP_SHADERS")
        e, w = mutate(lambda o: o["env"].update({"KYTY_PRO_SKIP_SHADERS": "deadbeefdeadbeef"}), allow_experimental=True)
        assert not e and any("experimental" in msg for msg in w), (e, w)
        expect_error(lambda o: o["env"].update({"KYTY_PRO_SKIP_SHADERS": "zzzz"}), "KYTY_PRO_SKIP_SHADERS", allow_experimental=True)
        expect_error(lambda o: o["env"].update({"KYTY_DCE_PLAN_ROOTS_HASHES": "nothex"}), "KYTY_DCE_PLAN_ROOTS_HASHES")

        # patch_files
        expect_error(lambda o: o["patch_files"].update({QUALITY_VISUAL_PATCH[0.7]: "xyz"}), "sha256")
        expect_error(lambda o: o["patch_files"].update({"../evil.json": "0" * 64}), "patch_files")
        expect_error(lambda o: o["patch_files"].update({"C:\\evil.json": "0" * 64}), "patch_files")

        # duplicate JSON keys
        try:
            load_json_text('{"schema": "ufcprofile/v1", "schema": "ufcprofile/v1"}')
            raise AssertionError("duplicate key accepted")
        except ValueError as exc:
            assert "duplicate" in str(exc)

        # ---- apply: never writes, --dry-run / --print-env -----------------
        before = sorted(p.name for p in tmp.rglob("*"))
        code, out_text, err_text = _run_cli(["apply", "--profile", str(p07), "--root", str(root)])
        assert code == 2 and "read-only" in err_text, (code, out_text, err_text)

        code, out_text, err_text = _run_cli([
            "apply", "--profile", str(p07), "--root", str(root), "--dry-run",
        ])
        assert code == 0, (code, out_text, err_text)
        assert "$env:KYTY_PRO_SKIP_SHADERS = '939730bf775eaf46,4136896e866848ff'" in out_text
        assert "$env:KYTY_PORTABILITY_FORCE = '1'" in out_text
        assert "-File jogar.ps1 -Quality 0.7 -Game '<game-folder>'" in out_text
        assert QUALITY_VISUAL_PATCH[0.7] in out_text
        assert "profile sha256:" in out_text
        assert "NOTE:" not in out_text  # default profile matches jogar.ps1 env exactly
        for pfile, qtext, patch_name in ((p09, "0.9", QUALITY_VISUAL_PATCH[0.9]),
                                         (p10, "1.0", QUALITY_VISUAL_PATCH[1.0])):
            code, out_text, err_text = _run_cli([
                "apply", "--profile", str(pfile), "--root", str(root), "--dry-run",
            ])
            assert code == 0, (code, out_text, err_text)
            assert f"-Quality {qtext} -Game '<game-folder>'" in out_text, out_text
            assert patch_name in out_text

        code, out_text, err_text = _run_cli([
            "apply", "--profile", str(p07), "--root", str(root), "--dry-run",
            "--game", "D:\\Jogos\\It's here",
        ])
        assert code == 0, (code, out_text, err_text)
        assert "-Game 'D:\\Jogos\\It''s here'" in out_text

        code, out_text, err_text = _run_cli([
            "apply", "--profile", str(p07), "--root", str(root), "--print-env",
        ])
        assert code == 0, (code, out_text, err_text)
        env_lines = [ln for ln in out_text.splitlines() if ln.strip()]
        assert len(env_lines) == len(DEFAULT_ENV), len(env_lines)
        assert "KYTY_PRO_SKIP_SHADERS=939730bf775eaf46,4136896e866848ff" in env_lines
        assert all(re.match(r"^KYTY_[A-Z0-9_]+=[A-Za-z0-9_,.-]+$", ln) for ln in env_lines)
        assert "$env:" not in out_text and "jogar.ps1" not in out_text

        code, _, err_text = _run_cli([
            "apply", "--profile", str(p07), "--root", str(root), "--dry-run", "--print-env",
        ])
        assert code == 2, (code, err_text)

        # apply did not write or modify any file
        after = sorted(p.name for p in tmp.rglob("*"))
        assert before == after, (before, after)

        # differing env override gets an honest NOTE
        diff_profile = json.loads(json.dumps(base))
        diff_profile["env"]["KYTY_PORTABILITY_FORCE"] = "0"
        diff_path = tmp / "diff.ufcprofile.json"
        diff_path.write_text(json.dumps(diff_profile), encoding="utf-8")
        code, out_text, err_text = _run_cli([
            "apply", "--profile", str(diff_path), "--root", str(root), "--dry-run",
        ])
        assert code == 0, (code, out_text, err_text)
        assert "NOTE:" in out_text and "KYTY_PORTABILITY_FORCE" in out_text

        # custom visual patch requires checksum and apply warns it is not jogar-selected
        custom_patch = {
            "id": "PPSA23566",
            "mods": [{
                "name": "Render scale constant 0.7",
                "enabled": True,
                "memory": [{"off": "CDCC4C3F", "on": "3333333F"}],
            }],
        }
        (root / "custom.json").write_text(json.dumps(custom_patch), encoding="utf-8")
        custom_profile = json.loads(json.dumps(base))
        custom_profile["render"]["visual_patch"] = "custom.json"
        custom_profile["patch_files"] = {"custom.json": sha256_file(root / "custom.json")}
        custom_path = tmp / "custom.ufcprofile.json"
        custom_path.write_text(json.dumps(custom_profile), encoding="utf-8")
        code, out_text, err_text = _run_cli([
            "apply", "--profile", str(custom_path), "--root", str(root), "--dry-run",
        ])
        assert code == 0, (code, out_text, err_text)
        assert "custom visual_patch" in out_text

        # tampered patch file -> hash mismatch error
        (root / QUALITY_VISUAL_PATCH[0.7]).write_text(json.dumps(patch07) + " ", encoding="utf-8")
        code, _, err_text = _run_cli([
            "apply", "--profile", str(p07), "--root", str(root), "--dry-run",
        ])
        assert code == 1 and "sha256 mismatch" in err_text, (code, err_text)
        code, _, err_text = _run_cli([
            "validate", str(p07), "--root", str(root), "--check-files",
        ])
        assert code == 1 and "sha256 mismatch" in err_text, (code, err_text)
        (root / QUALITY_VISUAL_PATCH[0.7]).write_text(json.dumps(patch07), encoding="utf-8")

        # wrong render-scale value in patch content -> error even if hash matches
        bad_patch = json.loads(json.dumps(patch07))
        bad_patch["mods"][0]["memory"][0]["on"] = "0000003F"
        (root / QUALITY_VISUAL_PATCH[0.7]).write_text(json.dumps(bad_patch), encoding="utf-8")
        bad_profile = json.loads(json.dumps(base))
        bad_profile["patch_files"][QUALITY_VISUAL_PATCH[0.7]] = sha256_file(root / QUALITY_VISUAL_PATCH[0.7])
        bad_path = tmp / "badscale.ufcprofile.json"
        bad_path.write_text(json.dumps(bad_profile), encoding="utf-8")
        code, _, err_text = _run_cli([
            "validate", str(bad_path), "--root", str(root), "--check-files",
        ])
        assert code == 1 and "expected '3333333F'" in err_text, (code, err_text)
        (root / QUALITY_VISUAL_PATCH[0.7]).write_text(json.dumps(patch07), encoding="utf-8")

        # 0.9/1.0 constants require enabled mods and exact byte values
        for q, patch_obj, wrong_on, label in (
            (0.9, patch09, "3333333F", "0.9 experimental"),
            (1.0, patch10, "6666663F", "1.0 native"),
        ):
            bad = json.loads(json.dumps(patch_obj))
            bad["mods"][0]["memory"][0]["on"] = wrong_on
            (root / QUALITY_VISUAL_PATCH[q]).write_text(json.dumps(bad), encoding="utf-8")
            badp = json.loads(json.dumps(base09 if q == 0.9 else base10))
            badp["patch_files"][QUALITY_VISUAL_PATCH[q]] = sha256_file(root / QUALITY_VISUAL_PATCH[q])
            badfile = tmp / f"badscale-{q:.1f}.ufcprofile.json"
            badfile.write_text(json.dumps(badp), encoding="utf-8")
            code, _, err_text = _run_cli([
                "validate", str(badfile), "--root", str(root), "--check-files",
            ])
            assert code == 1 and QUALITY_SCALE_MOD[q][1] in err_text, (q, code, err_text)
            bad = json.loads(json.dumps(patch_obj))
            bad["mods"][0]["enabled"] = False
            (root / QUALITY_VISUAL_PATCH[q]).write_text(json.dumps(bad), encoding="utf-8")
            badp = json.loads(json.dumps(base09 if q == 0.9 else base10))
            badp["patch_files"][QUALITY_VISUAL_PATCH[q]] = sha256_file(root / QUALITY_VISUAL_PATCH[q])
            badfile.write_text(json.dumps(badp), encoding="utf-8")
            code, _, err_text = _run_cli([
                "validate", str(badfile), "--root", str(root), "--check-files",
            ])
            assert code == 1 and "is disabled" in err_text, (q, code, err_text)
            (root / QUALITY_VISUAL_PATCH[q]).write_text(json.dumps(patch_obj), encoding="utf-8")

        # ---- leaderboard ---------------------------------------------------
        results = tmp / "results.jsonl"
        results.write_text("\n".join([
            json.dumps({"schema": 1, "profile": "fast-05", "median_fps": 61.0, "p95_ms": 22.0,
                        "gpu": "RX 5700 XT", "route": "tutorial"}),
            json.dumps({"profile": "default-07", "median_fps": 59.5, "p95_ms": 19.0,
                        "gpu": "RX 5700 XT", "route": "tutorial"}),
            json.dumps({"profile": "default-07", "median_fps": 58.5, "p95_ms": 21.0,
                        "gpu": "RX 5700 XT", "route": "tutorial"}),
            json.dumps({"profile": "experimental-08", "median_fps": 51.0, "p95_ms": 30.0}),
            json.dumps({"profile": "tie-a", "median_fps": 55.0, "p95_ms": 25.0}),
            json.dumps({"profile": "tie-b", "median_fps": 55.0, "p95_ms": 20.0}),
            json.dumps({"profile": "nop95", "median_fps": 55.0}),
            json.dumps({"profile": "privacy", "median_fps": 50.0, "p95_ms": 30.0,
                        "gpu": "C:\\Users\\Alice\\PC", "route": "/home/bob/run"}),
            "",
        ]), encoding="utf-8")
        code, out_text, err_text = _run_cli(["leaderboard", "--input", str(results), "--json"])
        assert code == 0, (code, out_text, err_text)
        board = json.loads(out_text)
        assert board["schema"] == 1 and board["tool"] == TOOL_NAME and board["rows"] == 8
        names = [e["profile"] for e in board["ranking"]]
        assert names == ["fast-05", "default-07", "tie-b", "tie-a", "nop95",
                         "experimental-08", "privacy"], names
        by_name = {e["profile"]: e for e in board["ranking"]}
        assert by_name["default-07"]["runs"] == 2
        assert by_name["default-07"]["median_fps"] == 59.0
        assert by_name["default-07"]["p95_ms"] == 20.0
        assert by_name["default-07"]["worst_p95_ms"] == 21.0
        assert by_name["nop95"]["p95_ms"] is None and by_name["nop95"]["worst_p95_ms"] is None
        assert by_name["privacy"]["gpus"] and by_name["privacy"]["gpus"][0].startswith("<user>")
        assert by_name["privacy"]["routes"] and by_name["privacy"]["routes"][0].startswith("<user>")
        assert "Alice" not in out_text and "bob" not in out_text
        assert [e["rank"] for e in board["ranking"]] == list(range(1, 8))

        code, out_text, err_text = _run_cli(["rank", "--results", str(results)])
        assert code == 0, (code, out_text, err_text)
        assert "| # | Profile | Runs | Median fps | p95 ms | Worst p95 ms | GPU | Route |" in out_text
        assert "| 1 | fast-05 | 1 | 61.0 | 22.0 | 22.0 | RX 5700 XT | tutorial |" in out_text
        assert "| 2 | default-07 | 2 | 59.0 | 20.0 | 21.0 | RX 5700 XT | tutorial |" in out_text
        assert "Alice" not in out_text and "bob" not in out_text

        bad_results = tmp / "bad.jsonl"
        bad_results.write_text("\n".join([
            json.dumps({"profile": "../evil", "median_fps": 50.0}),
            json.dumps({"profile": "ok", "median_fps": "fast"}),
            json.dumps({"profile": "ok", "median_fps": 50.0, "unknown": 1}),
            json.dumps({"profile": "ok", "median_fps": 50.0, "p95_ms": -1}),
        ]) + "\n", encoding="utf-8")
        code, _, err_text = _run_cli(["leaderboard", "--input", str(bad_results)])
        assert code == 1 and "line 1" in err_text and "line 2" in err_text
        assert "line 3" in err_text and "line 4" in err_text

        empty_results = tmp / "empty.jsonl"
        empty_results.write_text("\n", encoding="utf-8")
        code, _, err_text = _run_cli(["leaderboard", "--input", str(empty_results)])
        assert code == 1 and "no benchmark results" in err_text
        code, _, _ = _run_cli(["leaderboard", "--input", str(tmp / "missing.jsonl")])
        assert code == 2

    print("ufcprofile selftest ok")
    return 0


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def build_parser():
    parser = argparse.ArgumentParser(
        prog=TOOL_NAME,
        description="Validate, create and apply UFC6 community profiles (.ufcprofile) and rank benchmark results.",
        epilog=(
            "apply is read-only: --dry-run prints the env lines + jogar.ps1 command; "
            "--print-env prints launcher-env.txt-compatible KEY=VALUE lines. "
            "No command launches the game or modifies repository files."
        ),
    )
    parser.add_argument("--selftest", action="store_true", help="run built-in synthetic tests and exit")
    sub = parser.add_subparsers(dest="command")

    v = sub.add_parser("validate", help="validate a .ufcprofile.json file")
    v.add_argument("file")
    v.add_argument("--root", default=None, help="root directory for --check-files (default: repo root)")
    v.add_argument("--check-files", action="store_true", help="verify patch_files hashes and visual patch content")
    v.add_argument("--allow-experimental", action="store_true", help="allow non-approved 16-hex KYTY_PRO_SKIP_SHADERS lists")
    v.add_argument("--json", action="store_true", help="print a JSON summary")

    c = sub.add_parser("create", help="create a v1 profile from the tuned defaults")
    c.add_argument("--name", required=True)
    c.add_argument("--quality", required=True, type=float, choices=[0.5, 0.7, 0.8, 0.9, 1.0])
    c.add_argument("--out", required=True, help="output .ufcprofile.json path")
    c.add_argument("--author", default=None)
    c.add_argument("--description", default=None)
    c.add_argument("--target-gpu", default=None)
    c.add_argument("--license", default=None)
    c.add_argument("--created", default=None, help="YYYY-MM-DD (default: today)")
    c.add_argument("--root", default=None, help="root used to hash the visual patch (default: repo root)")
    c.add_argument("--force", action="store_true", help="overwrite an existing output file")

    a = sub.add_parser("apply", help="print env/launch info for a profile (read-only)")
    a.add_argument("--profile", required=True)
    a.add_argument("--dry-run", action="store_true", help="print env lines and the jogar.ps1 command")
    a.add_argument("--print-env", action="store_true", help="print launcher-env.txt-compatible KEY=VALUE lines")
    a.add_argument("--game", default=None, help="game folder for the jogar.ps1 command (default: <game-folder>)")
    a.add_argument("--root", default=None, help="root used to verify patch files (default: repo root)")
    a.add_argument("--allow-experimental", action="store_true", help="allow non-approved 16-hex KYTY_PRO_SKIP_SHADERS lists")
    a.add_argument("--no-verify-files", action="store_true", help="skip patch file/hash verification")

    lb = sub.add_parser("leaderboard", aliases=["rank"], help="rank benchmark results JSONL by median fps / p95")
    lb.add_argument("--input", "--results", dest="input", required=True, help="results JSONL file")
    lb.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    if not args.command:
        parser.print_help()
        return 2
    if args.command == "validate":
        return cmd_validate(args)
    if args.command == "create":
        return cmd_create(args)
    if args.command == "apply":
        return cmd_apply(args)
    if args.command in ("leaderboard", "rank"):
        return cmd_leaderboard(args)
    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
