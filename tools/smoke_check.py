#!/usr/bin/env python3
"""Smoke-check key invariants of the lightweight UFC6-Kyty repository.

Standard library only.  Run from anywhere::

    python tools/smoke_check.py

Checked invariants
------------------
1. No runtime payload binaries or payload paths are tracked in Git
   (``kyty_emulator.exe``, ``UFC6-Launcher.exe``, DLLs, ``shaders/``,
   ``fsr/``, ``dlss/``, ``shader_map.json``, ``dist/``, etc.).
2. The safe shader-skip list (``KYTY_PRO_SKIP_SHADERS``) in the PowerShell
   launchers contains only the two approved hashes
   ``939730bf775eaf46,4136896e866848ff``.
3. ``ufc6-visual-01.004.performance.json`` differs from
   ``ufc6-visual-01.004.json`` only in the render-scale constant
   (``3333333F`` -> ``0000003F``) and its descriptive mod name.
4. ``README.md`` contains the GitHub release/download link.
5. ``source/kytyps5-ufc6-rdna1.patch`` exists and is a real unified diff
   covering the emulator sources.

Exit code 0 when every invariant holds, 1 otherwise.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

APPROVED_SKIP_HASHES = ("939730bf775eaf46", "4136896e866848ff")
VISUAL_BASE = "ufc6-visual-01.004.json"
VISUAL_PERF = "ufc6-visual-01.004.performance.json"
BASE_RENDER_SCALE_ON = "3333333F"
PERF_RENDER_SCALE_ON = "0000003F"
README_RELEASE_URL = (
    "https://github.com/fernando053/kyty-ufc6-amd-rdna1/releases/latest"
)
SOURCE_PATCH = "source/kytyps5-ufc6-rdna1.patch"

# Payload/runtime artifacts that must never be committed to the lightweight repo.
FORBIDDEN_TRACKED_SUFFIXES = (
    ".exe",
    ".dll",
    ".spv",
    ".zip",
    ".7z",
    ".rar",
    ".iso",
    ".pkg",
    ".cas",
)
FORBIDDEN_TRACKED_PREFIXES = (
    "shaders/",
    "fsr/",
    "dlss/",
    "dist/",
    "_Logs/",
    "_Reports/",
    "_PipelineCache/",
    "_SaveData/",
    "_TempData/",
    "_Textures/",
    "_ProShaders/",
    "_Diagnostics/",
    "_DownloadData/",
)
FORBIDDEN_TRACKED_EXACT = {
    "shader_map.json",
    "parsectagon.png",
    "game-dir.txt",
}

SKIP_ASSIGN_RE = re.compile(
    r"KYTY_PRO_SKIP_SHADERS\s*=\s*['\"]([^'\"]*)['\"]"
)


def tracked_files():
    """Return the list of Git-tracked paths (relative, '/' separators)."""
    try:
        proc = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
    except OSError as exc:
        raise AssertionError(f"cannot run git: {exc}") from exc
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", "replace").strip()
        raise AssertionError(f"git ls-files failed: {err}")
    entries = proc.stdout.decode("utf-8", "replace").split("\0")
    return [entry.replace("\\", "/") for entry in entries if entry]


def check_no_payload_in_git():
    files = tracked_files()
    if not files:
        raise AssertionError("git ls-files returned no tracked files")
    bad = []
    for path in files:
        lowered = path.lower()
        if lowered in FORBIDDEN_TRACKED_EXACT:
            bad.append(path)
        elif any(lowered.endswith(suffix) for suffix in FORBIDDEN_TRACKED_SUFFIXES):
            bad.append(path)
        elif any(lowered.startswith(prefix.lower()) for prefix in FORBIDDEN_TRACKED_PREFIXES):
            bad.append(path)
    if bad:
        raise AssertionError(
            "runtime payload tracked in Git: " + ", ".join(sorted(bad))
        )
    return f"{len(files)} tracked files, none are runtime payload"


def check_safe_skip_list():
    candidates = sorted(
        p for p in ROOT.rglob("*.ps1")
        if ".git" not in p.parts
    )
    if not candidates:
        raise AssertionError("no PowerShell scripts found to inspect")
    matches = []
    for path in candidates:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        for raw in SKIP_ASSIGN_RE.findall(text):
            hashes = [item.strip().lower() for item in raw.split(",") if item.strip()]
            matches.append((path, hashes))
    if not matches:
        raise AssertionError(
            "no KYTY_PRO_SKIP_SHADERS assignment found in PowerShell scripts"
        )
    for path, hashes in matches:
        rel = path.relative_to(ROOT).as_posix()
        if len(hashes) != 2 or set(hashes) != set(APPROVED_SKIP_HASHES):
            raise AssertionError(
                f"{rel}: KYTY_PRO_SKIP_SHADERS={hashes!r}; expected only "
                f"{list(APPROVED_SKIP_HASHES)!r}"
            )
    rels = sorted({path.relative_to(ROOT).as_posix() for path, _ in matches})
    return (
        f"{len(matches)} assignment(s) in {', '.join(rels)} use only "
        f"{','.join(APPROVED_SKIP_HASHES)}"
    )


def _leaf_diffs(left, right, path=()):
    """Return leaf-level differences between two JSON values."""
    if type(left) is not type(right):
        return [(path, left, right)]
    if isinstance(left, dict):
        diffs = []
        for key in sorted(set(left) | set(right)):
            if key not in left:
                diffs.append((path + (key,), "<missing>", right[key]))
            elif key not in right:
                diffs.append((path + (key,), left[key], "<missing>"))
            else:
                diffs.extend(_leaf_diffs(left[key], right[key], path + (key,)))
        return diffs
    if isinstance(left, list):
        if len(left) != len(right):
            return [(path + ("<len>",), len(left), len(right))]
        diffs = []
        for index, (l_item, r_item) in enumerate(zip(left, right)):
            diffs.extend(_leaf_diffs(l_item, r_item, path + (index,)))
        return diffs
    if left != right:
        return [(path, left, right)]
    return []


def check_performance_json_diff():
    base_path = ROOT / VISUAL_BASE
    perf_path = ROOT / VISUAL_PERF
    for path in (base_path, perf_path):
        if not path.is_file():
            raise AssertionError(f"missing {path.name}")
    base = json.loads(base_path.read_text(encoding="utf-8-sig"))
    perf = json.loads(perf_path.read_text(encoding="utf-8-sig"))

    diffs = _leaf_diffs(base, perf)
    if not diffs:
        raise AssertionError("performance JSON is identical to the default JSON")

    on_diffs = [d for d in diffs if d[0] and d[0][-1] == "on"]
    name_diffs = [d for d in diffs if d[0] and d[0][-1] == "name"]
    # The performance preset intentionally keeps quarter shadows while the default
    # preset uses full-resolution shadows for better visual quality.
    shadow_diffs = []
    other_diffs = []
    for d in diffs:
        path = d[0] or ()
        if path and path[-1] == "enabled" and len(path) >= 2 and isinstance(path[1], int):
            mod = perf.get("mods", [])[path[1]] if path[0] == "mods" else None
            if isinstance(mod, dict) and "Shadows quarter" in str(mod.get("name", "")):
                shadow_diffs.append(d)
                continue
        if path and path[-1] not in ("on", "name"):
            other_diffs.append(d)
    if other_diffs:
        rendered = ", ".join("/".join(map(str, p)) for p, _, _ in other_diffs)
        raise AssertionError(
            "performance JSON has unexpected non-render-scale differences: "
            + rendered
        )
    if len(on_diffs) != 1:
        raise AssertionError(
            f"expected exactly one 'on' constant difference, found {len(on_diffs)}"
        )
    on_path, on_left, on_right = on_diffs[0]
    if on_left != BASE_RENDER_SCALE_ON or on_right != PERF_RENDER_SCALE_ON:
        raise AssertionError(
            f"render-scale constant diff is {on_left!r} -> {on_right!r}; "
            f"expected {BASE_RENDER_SCALE_ON!r} -> {PERF_RENDER_SCALE_ON!r}"
        )
    if len(name_diffs) > 1:
        raise AssertionError(
            f"expected at most one descriptive 'name' difference, found {len(name_diffs)}"
        )
    if name_diffs:
        name_path, name_left, name_right = name_diffs[0]
        if "0.7" not in str(name_left) or "0.5" not in str(name_right):
            raise AssertionError(
                f"unexpected render-scale mod name diff: {name_left!r} -> {name_right!r}"
            )
        if on_path[:2] != name_path[:2]:
            raise AssertionError(
                "render-scale constant and mod name differences are in different mods"
            )
    return (
        f"only render-scale constant differs ({on_left} -> {on_right}) "
        "plus its mod label"
    )


def check_readme_release_link():
    readme_path = ROOT / "README.md"
    if not readme_path.is_file():
        raise AssertionError("missing README.md")
    text = readme_path.read_text(encoding="utf-8-sig", errors="replace")
    if README_RELEASE_URL not in text:
        raise AssertionError(f"README.md is missing release link {README_RELEASE_URL}")
    if "download" not in text.lower():
        raise AssertionError("README.md has no download instructions")
    if ".zip" not in text.lower():
        raise AssertionError("README.md does not mention the release ZIP")
    return f"README.md links to {README_RELEASE_URL} and mentions the release ZIP"


def check_source_patch():
    patch_path = ROOT / SOURCE_PATCH
    if not patch_path.is_file():
        raise AssertionError(f"missing {SOURCE_PATCH}")
    data = patch_path.read_text(encoding="utf-8", errors="replace")
    if len(data) < 10_000:
        raise AssertionError(
            f"{SOURCE_PATCH} is suspiciously small ({len(data)} chars)"
        )
    if "diff --git " not in data or "\n--- " not in data or "\n+++ " not in data:
        raise AssertionError(f"{SOURCE_PATCH} is not a unified git diff")
    for marker in ("ResourceMaterialization.cpp", "pipelineCache.cpp"):
        if marker not in data:
            raise AssertionError(f"{SOURCE_PATCH} does not touch {marker}")
    file_count = len(re.findall(r"^diff --git ", data, flags=re.MULTILINE))
    return f"{SOURCE_PATCH}: {file_count} file diffs, {len(data)} chars"


def check_extra_quality_presets():
    """quality09/quality10 must be copies of default with only the last constant mod changed."""
    base_path = ROOT / VISUAL_BASE
    base = json.loads(base_path.read_text(encoding="utf-8-sig"))
    details = []
    for filename, expected_name, expected_on in (
        ("ufc6-visual-01.004.quality09.json",
         "Render scale constant 0.9 (experimental)", "6666663F"),
        ("ufc6-visual-01.004.quality10.json",
         "Render scale constant 1.0 (native 1080p)", "0000803F"),
    ):
        path = ROOT / filename
        if not path.is_file():
            raise AssertionError(f"missing {filename}")
        extra = json.loads(path.read_text(encoding="utf-8-sig"))
        diffs = _leaf_diffs(base, extra)
        if len(diffs) != 2:
            rendered = ", ".join("/".join(map(str, d[0])) for d in diffs)
            raise AssertionError(f"{filename}: expected only name/on diffs, found {rendered}")
        by_path = {d[0]: d for d in diffs}
        idx = next(i for i, m in enumerate(base["mods"])
                   if m.get("name") == "Render scale constant 0.7")
        name_path = ("mods", idx, "name")
        on_path = ("mods", idx, "memory", 0, "on")
        if name_path not in by_path or on_path not in by_path:
            raise AssertionError(f"{filename}: diffs are not in the render-scale constant mod: {diffs}")
        if by_path[name_path][1] != "Render scale constant 0.7" or by_path[name_path][2] != expected_name:
            raise AssertionError(f"{filename}: unexpected mod name change {by_path[name_path][1:]!r}")
        if by_path[on_path][1] != "3333333F" or by_path[on_path][2] != expected_on:
            raise AssertionError(f"{filename}: unexpected constant change {by_path[on_path][1:]!r}")
        mod = extra["mods"][idx]
        if mod.get("enabled") is not True or mod.get("memory", [{}])[0].get("offset") != "0x94E3138":
            raise AssertionError(f"{filename}: constant mod must stay enabled at 0x94E3138")
        retarget = next((m for m in extra["mods"]
                         if m.get("name") == "Render scale fixed 0.5 (retarget 08 -> 0x94E3138)"), None)
        if retarget is None or not retarget.get("enabled"):
            raise AssertionError(f"{filename}: render-scale retarget must stay enabled")
        details.append(f"{filename} ({expected_on})")
    return "extra presets match default except constant: " + ", ".join(details)


CHECKS = (
    ("no payload binaries tracked in Git", check_no_payload_in_git),
    ("safe skip list has only the two approved hashes", check_safe_skip_list),
    ("performance JSON differs only in render-scale constant", check_performance_json_diff),
    ("quality09/quality10 differ only in render-scale constant", check_extra_quality_presets),
    ("README has download/release link", check_readme_release_link),
    ("source patch exists", check_source_patch),
)


def main():
    failures = 0
    for label, func in CHECKS:
        try:
            detail = func()
        except (AssertionError, OSError, ValueError, json.JSONDecodeError) as exc:
            failures += 1
            print(f"[FAIL] {label}: {exc}")
        else:
            print(f"[PASS] {label}: {detail}")
    print(f"smoke check: {len(CHECKS) - failures}/{len(CHECKS)} passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
