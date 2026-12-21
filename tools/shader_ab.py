#!/usr/bin/env python3
"""Safe shader A/B laboratory helper for candidate SPIR-V replacements.

Standard library only.  Run from anywhere:

    python tools/shader_ab.py list [--json]
    python tools/shader_ab.py validate --spv FILE --meta FILE
    python tools/shader_ab.py prepare --hash HASH --candidate FILE [--iface IFACE] [--workdir DIR] [--copy]
    python tools/shader_ab.py compare --baseline-log FILE --candidate-log FILE [--json] [--visual-ok [NOTE]]
    python tools/shader_ab.py plan --hash HASH [--iface IFACE] [--workdir DIR]
    python tools/shader_ab.py --selftest

Safety model
------------
* `list`, `validate`, `compare` and `plan` are read-only.
* `prepare` never writes inside the repository (in particular never inside
  `<repo>/shaders`).  It creates a scratch directory outside the repository
  containing `shader-replace/` (the value for `KYTY_SHADER_REPLACE`),
  `manifest.json`, `backup/`, `rollback.ps1`, `rollback.sh` and
  `ROLLBACK.txt`.
* `compare` only produces a keep/reject suggestion; it is a heuristic, not a
  correctness or visual proof.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHADERS_DIR = ROOT / "shaders"

SPIRV_MAGIC = 0x07230203
SPIRV_MAGIC_SWAPPED = 0x03022307
SPIRV_MAX_MINOR = 6
OP_ENTRY_POINT = 15
OP_CAPABILITY = 17
OP_MEMORY_MODEL = 14
EXEC_MODELS = {
    0: "Vertex",
    1: "TessellationControl",
    2: "TessellationEvaluation",
    3: "Geometry",
    4: "Fragment",
    5: "GLCompute",
    6: "Kernel",
}

STEM_RE = re.compile(r"^(?P<base>[0-9a-fA-F]+)_iface_(?P<iface>[0-9a-fA-F]+)$")

# Same shapes as tools/bench.py and tools/game_smoke.ps1 so results stay comparable.
DRAIN_RE = re.compile(
    r"frames=(\d+)\s+\(([\d.]+)/s\)\s+presents=(\d+).*?"
    r"gpu-busy n=\d+ [\d.]+ms \(([\d.]+)ms/frame\).*?"
    r"gpu-gap n=\d+ [\d.]+ms \(([\d.]+)ms/frame\)"
)
FRAME_RE = re.compile(r"p50=([\d.]+)ms\s+p95=([\d.]+)ms.*?game-time<=([\d.]+)%")
ERROR_RE = re.compile(
    r"\b(error|fatal)\b|materializ\w*[\s_-]*fail|fail\w*\s+to\s+materializ",
    re.IGNORECASE,
)


class ToolError(Exception):
    """User-facing error (exit code 1)."""


# ---------------------------------------------------------------------------
# generic helpers
# ---------------------------------------------------------------------------

def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_text_lf(path: Path, text: str) -> None:
    """Write UTF-8 text with LF line endings on every platform."""
    path.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))


def is_within(child: Path, parent: Path) -> bool:
    try:
        Path(child).resolve().relative_to(Path(parent).resolve())
        return True
    except ValueError:
        return False


def split_stem(stem: str):
    match = STEM_RE.match(stem)
    if match:
        return match.group("base").lower(), match.group("iface").lower()
    return stem.lower(), None


def fmt_number(value, digits: int = 1, signed: bool = False) -> str:
    if value is None:
        return "n/a"
    pattern = f"{{:+.{digits}f}}" if signed else f"{{:.{digits}f}}"
    return pattern.format(float(value))


def fmt_ms(value) -> str:
    if value is None:
        return "n/a"
    rounded = round(float(value), 2)
    if abs(rounded - round(rounded)) < 1e-9:
        return f"{int(round(rounded))}ms"
    return f"{rounded:.2f}ms"


# ---------------------------------------------------------------------------
# shader inventory / meta / SPIR-V
# ---------------------------------------------------------------------------

def discover_shaders():
    if not SHADERS_DIR.is_dir():
        raise ToolError(
            f"shaders directory not found: {SHADERS_DIR}. "
            "Extract the release payload next to the tools directory first."
        )
    spvs = sorted(SHADERS_DIR.glob("*.spv"))
    metas = {p.stem: p for p in SHADERS_DIR.glob("*.meta")}
    rows = []
    for spv in spvs:
        base, iface = split_stem(spv.stem)
        meta = metas.get(spv.stem)
        rows.append(
            {
                "stem": spv.stem,
                "base": base,
                "iface": iface,
                "spv": spv,
                "meta": meta,
                "spv_name": spv.name,
                "meta_name": meta.name if meta else None,
            }
        )
    spv_stems = {row["stem"] for row in rows}
    orphans = sorted(metas[stem].name for stem in metas if stem not in spv_stems)
    return rows, orphans


def parse_meta(path: Path):
    path = Path(path)
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    comments = []
    values = {}
    warnings = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            comments.append(line.lstrip("#").strip())
            continue
        if "=" not in line:
            warnings.append(f"line {lineno}: expected key=value, ignored: {line[:80]}")
            continue
        key, value = line.split("=", 1)
        key = key.strip().lower()
        value = value.strip()
        if not key:
            warnings.append(f"line {lineno}: empty key, ignored")
            continue
        values[key] = value
    return {
        "path": path,
        "comments": comments,
        "values": values,
        "warnings": warnings,
        "sha256": sha256_file(path),
        "size": path.stat().st_size,
    }


def meta_summary(meta) -> str:
    if not meta:
        return "(missing)"
    values = meta["values"]
    order = ["required_subgroup", "min_subgroup", "max_subgroup", "features", "iface"]
    parts = []
    for key in order:
        if key in values:
            parts.append(f"{key}={values[key]}")
    for key in sorted(set(values) - set(order)):
        parts.append(f"{key}={values[key]}")
    return " ".join(parts) if parts else "(no key=value fields)"


def meta_warnings(meta) -> list:
    warnings = list(meta["warnings"])
    for key in ("required_subgroup", "min_subgroup", "max_subgroup"):
        if key in meta["values"]:
            try:
                int(meta["values"][key])
            except ValueError:
                warnings.append(f"{key} is not an integer: {meta['values'][key]!r}")
    return warnings


def inspect_spirv(path: Path):
    """Shallow SPIR-V check: header fields, size and OpEntryPoint presence.

    Deliberately does not validate capabilities, types, functions or memory
    model semantics (that is the emulator/offline validator's job).
    """
    path = Path(path)
    data = path.read_bytes()
    info = {
        "path": path,
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "magic": None,
        "endian": None,
        "version": None,
        "major": None,
        "minor": None,
        "generator": None,
        "bound": None,
        "schema": None,
        "capabilities": [],
        "memory_models": [],
        "entry_points": [],
        "instructions": 0,
        "errors": [],
    }
    if len(data) < 20:
        info["errors"].append(f"file too small for a SPIR-V header ({len(data)} bytes)")
        return info
    first = int.from_bytes(data[0:4], "little")
    if first == SPIRV_MAGIC:
        endian = "little"
        magic = SPIRV_MAGIC
    elif first == SPIRV_MAGIC_SWAPPED:
        endian = "big"
        magic = SPIRV_MAGIC
    else:
        info["errors"].append(
            f"bad SPIR-V magic 0x{first:08x} (expected 0x{SPIRV_MAGIC:08x})"
        )
        return info
    info["endian"] = endian
    info["magic"] = magic

    def word(index: int) -> int:
        offset = index * 4
        return int.from_bytes(data[offset:offset + 4], endian)

    info["version"] = word(1)
    major = (info["version"] >> 16) & 0xFF
    minor = (info["version"] >> 8) & 0xFF
    info["major"] = major
    info["minor"] = minor
    if (info["version"] & 0xFF0000FF) != 0:
        info["errors"].append(
            f"malformed SPIR-V version word 0x{info['version']:08x} (reserved bits set)"
        )
    if major != 1 or minor > SPIRV_MAX_MINOR:
        info["errors"].append(
            f"unsupported SPIR-V version {major}.{minor} "
            f"(expected 1.0-1.{SPIRV_MAX_MINOR})"
        )
    info["generator"] = word(2)
    info["bound"] = word(3)
    info["schema"] = word(4)
    if info["schema"] != 0:
        info["errors"].append(f"unexpected schema word {info['schema']} (expected 0)")

    if len(data) % 4 != 0:
        info["errors"].append(f"file size {len(data)} is not a multiple of 4")
        info["errors"].append("no OpEntryPoint found (instruction stream not scanned)")
        return info

    total_words = len(data) // 4
    index = 5
    malformed = None
    while index < total_words:
        first_word = word(index)
        word_count = first_word >> 16
        opcode = first_word & 0xFFFF
        if word_count == 0:
            malformed = f"zero word count at instruction word {index}"
            break
        if index + word_count > total_words:
            malformed = (
                f"instruction at word {index} (opcode {opcode}, wc={word_count}) "
                "overruns the file"
            )
            break
        info["instructions"] += 1
        if opcode == OP_ENTRY_POINT:
            if word_count < 4:
                malformed = f"OpEntryPoint at word {index} is too short (wc={word_count})"
                break
            model = word(index + 1)
            entry_id = word(index + 2)
            name_bytes = data[(index + 3) * 4:(index + word_count) * 4]
            name = name_bytes.split(b"\x00", 1)[0].decode("utf-8", "replace")
            info["entry_points"].append(
                {
                    "name": name,
                    "model": model,
                    "model_name": EXEC_MODELS.get(model, f"Unknown({model})"),
                    "id": entry_id,
                }
            )
        elif opcode == OP_CAPABILITY and word_count >= 2:
            info["capabilities"].append(word(index + 1))
        elif opcode == OP_MEMORY_MODEL and word_count >= 3:
            info["memory_models"].append((word(index + 1), word(index + 2)))
        index += word_count

    if malformed:
        info["errors"].append(malformed)
    else:
        if not info["entry_points"]:
            info["errors"].append("no OpEntryPoint instruction found")
        for entry in info["entry_points"]:
            if not entry["name"]:
                info["errors"].append(
                    f"OpEntryPoint id={entry['id']} has an empty name"
                )
    return info


# ---------------------------------------------------------------------------
# shader resolution (base hash + optional interface fingerprint)
# ---------------------------------------------------------------------------

def resolve_shader(rows, hash_arg: str, iface_arg=None):
    raw = (hash_arg or "").strip().lower()
    if raw.endswith(".spv"):
        raw = raw[:-4]
    if not raw:
        raise ToolError("--hash must not be empty")

    direct = [row for row in rows if row["stem"].lower() == raw]
    if direct:
        candidates = direct
    else:
        candidates = [row for row in rows if row["base"] == raw]
        if not candidates:
            candidates = [row for row in rows if row["base"].startswith(raw)]
        if not candidates:
            iface_matches = [
                row for row in rows if row["iface"] and row["iface"] == raw
            ]
            if len(iface_matches) == 1:
                candidates = iface_matches
            elif len(iface_matches) > 1:
                listing = ", ".join(
                    f"{row['stem']}.spv ({row['base']})" for row in iface_matches
                )
                raise ToolError(
                    f"--hash {hash_arg!r} matches an interface fingerprint shared by "
                    f"{len(iface_matches)} shaders ({listing}); pass a guest base hash "
                    "and --iface <iface> instead"
                )

    if not candidates:
        raise ToolError(
            f"no shader in shaders/ matches --hash {hash_arg!r}"
        )

    if iface_arg:
        want = iface_arg.strip().lower()
        if want.endswith(".spv") or want.endswith(".meta"):
            want = want.rsplit(".", 1)[0]
        if want.startswith("iface_"):
            want = want[len("iface_"):]
        filtered = []
        for row in candidates:
            row_iface = row["iface"] or ""
            if row_iface == want or row_iface.startswith(want):
                filtered.append(row)
        if not filtered:
            available = ", ".join(
                sorted({row["iface"] or "(none)" for row in candidates})
            )
            raise ToolError(
                f"--iface {iface_arg!r} does not match the candidate variants for "
                f"{hash_arg!r}; available iface: {available}"
            )
        candidates = filtered

    if len(candidates) == 1:
        return candidates[0]

    # Ambiguous: distinguish "two interface variants of one guest hash" from
    # "short hash matching several guest hashes".
    bases = {row["base"] for row in candidates}
    listing = "\n".join(
        f"  shaders/{row['spv_name']}  base={row['base']}  iface={row['iface']}"
        for row in candidates[:12]
    )
    if len(bases) == 1:
        raise ToolError(
            f"hash {candidates[0]['base']} has {len(candidates)} interface variants; "
            "pass --iface <iface>:\n" + listing
        )
    raise ToolError(
        f"--hash {hash_arg!r} is ambiguous ({len(candidates)} matches); "
        "pass a longer hash and, if needed, --iface:\n" + listing
    )


# ---------------------------------------------------------------------------
# command: list
# ---------------------------------------------------------------------------

def cmd_list(args) -> int:
    rows, orphans = discover_shaders()
    records = []
    for row in rows:
        meta = parse_meta(row["meta"]) if row["meta"] else None
        records.append(
            {
                "base": row["base"],
                "iface": row["iface"],
                "spv": f"shaders/{row['spv_name']}",
                "spv_size": row["spv"].stat().st_size,
                "spv_sha256": sha256_file(row["spv"]),
                "meta": f"shaders/{row['meta_name']}" if row["meta"] else None,
                "meta_sha256": meta["sha256"] if meta else None,
                "meta_summary": meta_summary(meta),
                "meta_present": bool(meta),
            }
        )
    if args.json:
        print(
            json.dumps(
                {
                    "shader_pairs": len(records),
                    "shaders": records,
                    "orphan_meta": orphans,
                },
                indent=2,
            )
        )
        return 0
    if not records:
        print("No shaders/*.spv files found in shaders/.")
        return 0
    lines = [f"pairs={len(records)} (shaders/*.spv + paired .meta)"]
    for record in records:
        lines.append(
            f"{record['spv']}  size={record['spv_size']}  "
            f"sha256={record['spv_sha256']}"
        )
        if record["meta"]:
            lines.append(
                f"  meta: {record['meta']}  sha256={record['meta_sha256']}  "
                f"[{record['meta_summary']}]"
            )
        else:
            lines.append("  meta: (missing)")
    if orphans:
        lines.append(
            f"WARNING: {len(orphans)} orphan .meta without .spv: {', '.join(orphans)}"
        )
    print("\n".join(lines))
    return 0


# ---------------------------------------------------------------------------
# command: validate
# ---------------------------------------------------------------------------

def cmd_validate(args) -> int:
    spv_path = Path(args.spv).expanduser()
    meta_path = Path(args.meta).expanduser()
    errors = []
    if not spv_path.is_file():
        errors.append(f"SPIR-V file not found: {spv_path}")
    if not meta_path.is_file():
        errors.append(f"meta file not found: {meta_path}")

    info = None
    if spv_path.is_file():
        info = inspect_spirv(spv_path)
        errors.extend(info["errors"])

    meta = None
    warnings = []
    if meta_path.is_file():
        meta = parse_meta(meta_path)
        warnings = meta_warnings(meta)

    if info is not None:
        print(f"SPIR-V: {spv_path}")
        print(f"  size: {info['size']} bytes")
        print(f"  sha256: {info['sha256']}")
        if info["magic"] is not None:
            print(f"  magic: 0x{info['magic']:08x} ({info['endian']}-endian)")
            print(
                f"  version: {info['major']}.{info['minor']} "
                f"(0x{info['version']:08x})"
            )
            print(f"  generator: 0x{info['generator']:08x}")
            print(f"  id bound: {info['bound']}")
            print(f"  schema: {info['schema']}")
            print(f"  instructions scanned: {info['instructions']}")
            if info["capabilities"]:
                print(
                    "  capabilities: "
                    + ", ".join(str(cap) for cap in info["capabilities"])
                )
            if info["memory_models"]:
                print(
                    "  memory models: "
                    + ", ".join(f"{a},{b}" for a, b in info["memory_models"])
                )
            if info["entry_points"]:
                entries = ", ".join(
                    f"{entry['name'] or '(empty)'} [{entry['model_name']}, id={entry['id']}]"
                    for entry in info["entry_points"]
                )
                print(f"  entry points: {entries}")
            else:
                print("  entry points: (none)")

    if meta is not None:
        print(f"Meta: {meta_path}")
        print(f"  size: {meta['size']} bytes")
        print(f"  sha256: {meta['sha256']}")
        if meta["comments"]:
            print(f"  comments ({len(meta['comments'])}):")
            for comment in meta["comments"]:
                print(f"    - {comment}")
        if meta["values"]:
            for key in sorted(meta["values"]):
                print(f"  {key}: {meta['values'][key]}")
        else:
            print("  key=value fields: (none)")
        print(f"  summary: {meta_summary(meta)}")
        if warnings:
            print(f"  meta warnings ({len(warnings)}):")
            for warning in warnings:
                print(f"    - {warning}")
        else:
            print("  meta warnings: none")

    if errors:
        print("RESULT: INVALID")
        for error in errors:
            print(f"ERROR: {error}")
        return 1
    print("RESULT: OK (shallow check: magic, version and OpEntryPoint only)")
    return 0


# ---------------------------------------------------------------------------
# command: prepare
# ---------------------------------------------------------------------------

def _place_link_or_copy(src: Path, dst: Path, force_copy: bool) -> str:
    if not force_copy:
        try:
            os.symlink(str(src), str(dst))
            return "symlink"
        except (OSError, NotImplementedError):
            pass
    shutil.copy2(src, dst)
    return "copy"


ROLLBACK_PS1 = r"""# Rollback helper generated by tools/shader_ab.py.
# `prepare` never modifies <repo>\shaders; this script only restores files if
# you manually copied the candidate into the repository shaders folder.
param(
    [string]$Repo = '',
    [switch]$Restore,
    [switch]$Delete
)
$ErrorActionPreference = 'Stop'
$work = $PSScriptRoot
$manifestPath = Join-Path $work 'manifest.json'
if (-not (Test-Path -LiteralPath $manifestPath -PathType Leaf)) {
    Write-Host ('[FAIL] manifest.json not found in ' + $work)
    exit 2
}
$m = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
$spvName = [string]$m.target.spv_name
$metaName = [string]$m.target.meta_name
$origSpvHash = ([string]$m.target.original_spv_sha256).ToLowerInvariant()
$origMetaHash = ([string]$m.target.original_meta_sha256).ToLowerInvariant()

function Get-Sha256([string]$Path) {
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

if ($Restore) {
    if ([string]::IsNullOrWhiteSpace($Repo)) {
        Write-Host 'Usage: powershell -NoProfile -ExecutionPolicy Bypass -File rollback.ps1 -Restore -Repo <repo-root>'
        exit 2
    }
    $repoPath = (Resolve-Path -LiteralPath $Repo).Path
    $shadersDir = Join-Path $repoPath 'shaders'
    if (-not (Test-Path -LiteralPath $shadersDir -PathType Container)) {
        Write-Host ('[FAIL] shaders folder not found: ' + $shadersDir)
        exit 2
    }
    $backupDir = Join-Path $work 'backup'
    $pairs = @(
        @{ Name = $spvName; Hash = $origSpvHash },
        @{ Name = $metaName; Hash = $origMetaHash }
    )
    foreach ($pair in $pairs) {
        $src = Join-Path $backupDir $pair.Name
        if (-not (Test-Path -LiteralPath $src -PathType Leaf)) {
            Write-Host ('[FAIL] backup missing: ' + $src)
            exit 1
        }
        if ((Get-Sha256 $src) -ne $pair.Hash) {
            Write-Host ('[FAIL] backup hash mismatch: ' + $src)
            exit 1
        }
    }
    foreach ($pair in $pairs) {
        $src = Join-Path $backupDir $pair.Name
        $dst = Join-Path $shadersDir $pair.Name
        Copy-Item -LiteralPath $src -Destination $dst -Force
        $got = Get-Sha256 $dst
        if ($got -ne $pair.Hash) {
            Write-Host ('[FAIL] restored hash mismatch: ' + $dst)
            exit 1
        }
        Write-Host ('[OK] restored ' + $pair.Name + ' sha256=' + $got)
    }
    Write-Host 'Rollback restore complete; repo shaders match the original hashes.'
}
else {
    Write-Host 'prepare did not modify <repo>\shaders; nothing to restore by default.'
    Write-Host ('To stop using the candidate, delete/ignore ' + (Join-Path $work 'shader-replace') + ' and launch normally (jogar.ps1 uses <repo>\shaders).')
    Write-Host ('If you manually copied the candidate into <repo>\shaders, run: powershell -NoProfile -ExecutionPolicy Bypass -File "' + $PSCommandPath + '" -Restore -Repo <repo-root>')
}

if ($Delete) {
    foreach ($sub in @('shader-replace', 'backup')) {
        $p = Join-Path $work $sub
        if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p -Recurse -Force }
    }
    foreach ($name in @('manifest.json', 'ROLLBACK.txt', 'rollback.sh')) {
        $p = Join-Path $work $name
        if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p -Force }
    }
    Write-Host ('Removed temporary files under ' + $work + ' (delete the folder itself if empty).')
}
"""

ROLLBACK_SH_TEMPLATE = r"""#!/usr/bin/env bash
# Rollback helper generated by tools/shader_ab.py.
# `prepare` never modifies <repo>/shaders; this script restores files only if
# you manually copied the candidate into the repository shaders folder.
set -euo pipefail
WORK="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SPV_NAME='@@SPV_NAME@@'
META_NAME='@@META_NAME@@'
ORIG_SPV_SHA256='@@ORIG_SPV_SHA256@@'
ORIG_META_SHA256='@@ORIG_META_SHA256@@'

sha256_file() {
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum "$1" | cut -d' ' -f1
    else
        shasum -a 256 "$1" | cut -d' ' -f1
    fi
}

if [ "${1:-}" = "--restore" ]; then
    REPO="${2:-}"
    if [ -z "$REPO" ] || [ ! -d "$REPO/shaders" ]; then
        echo "Usage: bash rollback.sh --restore <repo-root>   (folder containing shaders/)"
        exit 2
    fi
    for pair in "$SPV_NAME:$ORIG_SPV_SHA256" "$META_NAME:$ORIG_META_SHA256"; do
        name="${pair%%:*}"
        want="${pair#*:}"
        src="$WORK/backup/$name"
        if [ ! -f "$src" ]; then echo "[FAIL] backup missing: $src"; exit 1; fi
        got="$(sha256_file "$src")"
        if [ "$got" != "$want" ]; then echo "[FAIL] backup hash mismatch: $src"; exit 1; fi
    done
    for pair in "$SPV_NAME:$ORIG_SPV_SHA256" "$META_NAME:$ORIG_META_SHA256"; do
        name="${pair%%:*}"
        want="${pair#*:}"
        cp -f "$WORK/backup/$name" "$REPO/shaders/$name"
        got="$(sha256_file "$REPO/shaders/$name")"
        if [ "$got" != "$want" ]; then echo "[FAIL] restored hash mismatch: $REPO/shaders/$name"; exit 1; fi
        echo "[OK] restored $name sha256=$got"
    done
    echo "Rollback restore complete; repo shaders match the original hashes."
elif [ "${1:-}" = "--delete" ]; then
    rm -rf "$WORK/shader-replace" "$WORK/backup"
    rm -f "$WORK/manifest.json" "$WORK/ROLLBACK.txt" "$WORK/rollback.sh"
    echo "Removed temporary files under $WORK (delete the folder itself if empty)."
else
    echo "prepare did not modify <repo>/shaders; nothing to restore by default."
    echo "To stop using the candidate: delete/ignore $WORK/shader-replace and launch normally."
    echo "If you manually copied the candidate into <repo>/shaders, run:"
    echo "  bash \"$WORK/rollback.sh\" --restore <repo-root>"
    echo "To remove the scratch files: bash \"$WORK/rollback.sh\" --delete"
fi
"""

ROLLBACK_TXT_TEMPLATE = """Shader A/B temporary directory rollback
=======================================

`prepare` did NOT modify <repo>/shaders.  This folder is a scratch directory
outside the repository.

Target shader:
  stem:                  @@STEM@@
  guest hash:            @@BASE@@
  interface fingerprint: @@IFACE@@
  original .spv:         shaders/@@SPV_NAME@@
  original .meta:        shaders/@@META_NAME@@

Recorded SHA-256:
  original .spv:         @@ORIG_SPV_SHA256@@
  original .meta:        @@ORIG_META_SHA256@@
  candidate .spv:        @@CAND_SHA256@@
  candidate .meta:       @@CAND_META_SHA256@@
  candidate meta origin: @@META_ORIGIN@@

1) Normal undo (repository shaders/ was never changed)
   - Stop the emulator/game.
   - Launch normally (jogar.ps1 points KYTY_SHADER_REPLACE at <repo>\\shaders).
   - Optionally delete this scratch folder, or run:
       powershell -NoProfile -ExecutionPolicy Bypass -File "<this folder>\\rollback.ps1" -Delete
       bash "<this folder>/rollback.sh" --delete

2) If you manually copied the candidate into <repo>/shaders
   - Stop the emulator/game.
   - Restore the backup pair and verify the original hashes:
       powershell -NoProfile -ExecutionPolicy Bypass -File "<this folder>\\rollback.ps1" -Restore -Repo "<repo root>"
       bash "<this folder>/rollback.sh" --restore "<repo root>"
   - The script refuses to restore if backup/ is missing or its hash differs
     from the original SHA-256 values recorded above.

3) Files in this scratch folder
   - shader-replace\\        value for KYTY_SHADER_REPLACE (all pairs + candidate)
   - manifest.json         original/candidate hashes and per-file methods
   - backup\\               copies of the original target .spv and .meta
   - rollback.ps1/.sh      restore/delete helpers
"""


def cmd_prepare(args) -> int:
    rows, _ = discover_shaders()
    target = resolve_shader(rows, args.hash, args.iface)
    if target["meta"] is None:
        raise ToolError(
            f"target shader has no paired .meta: shaders/{target['spv_name']}"
        )

    candidate = Path(args.candidate).expanduser()
    if not candidate.is_file():
        raise ToolError(f"candidate SPIR-V not found: {candidate}")
    cand_info = inspect_spirv(candidate)
    if cand_info["errors"]:
        print(f"Candidate SPIR-V failed validation: {candidate}")
        for error in cand_info["errors"]:
            print(f"ERROR: {error}")
        raise ToolError("refusing to prepare with an invalid candidate SPIR-V")

    meta_path = None
    meta_origin = None
    if args.meta:
        meta_path = Path(args.meta).expanduser()
        if not meta_path.is_file():
            raise ToolError(f"candidate meta not found: {meta_path}")
        meta_origin = "explicit --meta"
    else:
        sibling = candidate.with_suffix(".meta")
        if sibling.is_file():
            meta_path = sibling
            meta_origin = "candidate sidecar"
        else:
            meta_path = target["meta"]
            meta_origin = "original repo meta"
    meta_info = parse_meta(meta_path)

    meta_iface = meta_info["values"].get("iface")
    if meta_iface and target["iface"]:
        meta_iface_norm = meta_iface.strip().lower()
        target_iface = target["iface"]
        if not (
            meta_iface_norm == target_iface
            or target_iface.startswith(meta_iface_norm)
            or meta_iface_norm.startswith(target_iface)
        ):
            raise ToolError(
                f"meta iface={meta_iface} does not match target iface {target_iface}"
            )

    # Work directory: outside the repo, empty or new.
    if args.workdir:
        workdir = Path(args.workdir).expanduser().resolve()
        if is_within(workdir, ROOT):
            raise ToolError(
                f"workdir must be outside the repository (repo untouched): {workdir}"
            )
        if workdir.exists():
            if not workdir.is_dir():
                raise ToolError(f"workdir is not a directory: {workdir}")
            if any(workdir.iterdir()):
                raise ToolError(
                    f"workdir is not empty (refusing to overwrite): {workdir}"
                )
        else:
            workdir.mkdir(parents=True, exist_ok=True)
    else:
        workdir = Path(tempfile.mkdtemp(prefix="kyty-shader-ab-")).resolve()
        if is_within(workdir, ROOT):
            raise ToolError(
                f"system temp resolved inside the repository ({workdir}); "
                "pass --workdir outside the repo"
            )

    replace_dir = workdir / "shader-replace"
    backup_dir = workdir / "backup"
    replace_dir.mkdir(parents=True, exist_ok=False)
    backup_dir.mkdir(parents=True, exist_ok=False)

    orig_spv_sha = sha256_file(target["spv"])
    orig_meta_sha = sha256_file(target["meta"])
    cand_sha = cand_info["sha256"]
    cand_meta_sha = meta_info["sha256"]

    backup_spv = backup_dir / target["spv_name"]
    backup_meta = backup_dir / target["meta_name"]
    shutil.copy2(target["spv"], backup_spv)
    shutil.copy2(target["meta"], backup_meta)
    if sha256_file(backup_spv) != orig_spv_sha or sha256_file(backup_meta) != orig_meta_sha:
        raise ToolError("internal error: backup hash mismatch after copy")

    force_copy = bool(args.copy)
    method_counts = {"symlink": 0, "copy": 0}
    files = []
    missing_meta = []
    for row in rows:
        if row["stem"] == target["stem"]:
            continue
        dst_spv = replace_dir / row["spv_name"]
        method = _place_link_or_copy(row["spv"], dst_spv, force_copy)
        method_counts[method] += 1
        files.append(
            {
                "name": row["spv_name"],
                "type": "spv",
                "role": "original",
                "source": f"shaders/{row['spv_name']}",
                "sha256": sha256_file(row["spv"]),
                "size": row["spv"].stat().st_size,
                "method": method,
            }
        )
        if row["meta"] is not None:
            dst_meta = replace_dir / row["meta_name"]
            method = _place_link_or_copy(row["meta"], dst_meta, force_copy)
            method_counts[method] += 1
            files.append(
                {
                    "name": row["meta_name"],
                    "type": "meta",
                    "role": "original",
                    "source": f"shaders/{row['meta_name']}",
                    "sha256": sha256_file(row["meta"]),
                    "size": row["meta"].stat().st_size,
                    "method": method,
                }
            )
        else:
            missing_meta.append(row["spv_name"])

    # Candidate pair is always a real copy of the supplied bytes.
    dst_cand_spv = replace_dir / target["spv_name"]
    dst_cand_meta = replace_dir / target["meta_name"]
    if dst_cand_spv.exists() or dst_cand_meta.exists():
        raise ToolError("internal error: candidate destination already exists")
    shutil.copy2(candidate, dst_cand_spv)
    shutil.copy2(meta_path, dst_cand_meta)
    if sha256_file(dst_cand_spv) != cand_sha:
        raise ToolError("internal error: candidate copy hash mismatch")
    if sha256_file(dst_cand_meta) != cand_meta_sha:
        raise ToolError("internal error: candidate meta copy hash mismatch")
    meta_source = (
        f"shaders/{target['meta_name']}"
        if meta_path.resolve() == target["meta"].resolve()
        else "candidate-sidecar"
    )
    files.append(
        {
            "name": target["spv_name"],
            "type": "spv",
            "role": "candidate",
            "source": "candidate",
            "sha256": cand_sha,
            "size": cand_info["size"],
            "method": "copy",
        }
    )
    files.append(
        {
            "name": target["meta_name"],
            "type": "meta",
            "role": "candidate",
            "source": meta_source,
            "sha256": cand_meta_sha,
            "size": meta_info["size"],
            "method": "copy",
        }
    )

    manifest = {
        "schema": 1,
        "tool": "tools/shader_ab.py",
        "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "repo_shaders": "shaders",
        "replace_dir": "shader-replace",
        "target": {
            "guest_hash": target["base"],
            "iface": target["iface"],
            "stem": target["stem"],
            "spv_name": target["spv_name"],
            "meta_name": target["meta_name"],
            "original_spv": f"shaders/{target['spv_name']}",
            "original_meta": f"shaders/{target['meta_name']}",
            "original_spv_sha256": orig_spv_sha,
            "original_meta_sha256": orig_meta_sha,
            "candidate_sha256": cand_sha,
            "candidate_size": cand_info["size"],
            "candidate_meta_sha256": cand_meta_sha,
            "candidate_meta_origin": meta_origin,
            "candidate_meta_values": meta_info["values"],
            "candidate_meta_comments": meta_info["comments"],
        },
        "files": files,
        "backup": {
            "spv": f"backup/{target['spv_name']}",
            "meta": f"backup/{target['meta_name']}",
        },
        "rollback": {
            "ps1": "rollback.ps1",
            "sh": "rollback.sh",
            "instructions": "ROLLBACK.txt",
        },
        "notes": [
            "Repository shaders/ was not modified by prepare.",
            "shader-replace/ is the value for KYTY_SHADER_REPLACE; launch with a direct "
            "emulator command or a temporary launcher copy outside the repo (jogar.ps1 "
            "overwrites KYTY_SHADER_REPLACE).",
        ],
    }
    write_text_lf(workdir / "manifest.json", json.dumps(manifest, indent=2) + "\n")
    write_text_lf(workdir / "rollback.ps1", ROLLBACK_PS1)
    sh_script = (
        ROLLBACK_SH_TEMPLATE.replace("@@SPV_NAME@@", target["spv_name"])
        .replace("@@META_NAME@@", target["meta_name"])
        .replace("@@ORIG_SPV_SHA256@@", orig_spv_sha)
        .replace("@@ORIG_META_SHA256@@", orig_meta_sha)
    )
    write_text_lf(workdir / "rollback.sh", sh_script)
    rollback_txt = (
        ROLLBACK_TXT_TEMPLATE.replace("@@STEM@@", target["stem"])
        .replace("@@BASE@@", target["base"])
        .replace("@@IFACE@@", target["iface"] or "-")
        .replace("@@SPV_NAME@@", target["spv_name"])
        .replace("@@META_NAME@@", target["meta_name"])
        .replace("@@ORIG_SPV_SHA256@@", orig_spv_sha)
        .replace("@@ORIG_META_SHA256@@", orig_meta_sha)
        .replace("@@CAND_SHA256@@", cand_sha)
        .replace("@@CAND_META_SHA256@@", cand_meta_sha)
        .replace("@@META_ORIGIN@@", meta_origin)
    )
    write_text_lf(workdir / "ROLLBACK.txt", rollback_txt)

    print(f"Prepared shader A/B scratch directory: {workdir}")
    print(f"  KYTY_SHADER_REPLACE: {replace_dir}")
    print(f"  target: shaders/{target['spv_name']}")
    print(f"  guest hash: {target['base']}  iface: {target['iface'] or '-'}")
    print(f"  original spv sha256:  {orig_spv_sha}")
    print(f"  candidate spv sha256: {cand_sha}")
    if orig_spv_sha == cand_sha:
        print("  WARNING: candidate is byte-identical to the shipped shader (A/A run).")
    print(f"  original meta sha256: {orig_meta_sha}")
    print(f"  candidate meta sha256: {cand_meta_sha} ({meta_origin}: {meta_path.name})")
    print(f"  prepared pairs: {len(rows)} (1 candidate + {len(rows) - 1} original)")
    print(
        f"  methods: symlink={method_counts['symlink']} copy={method_counts['copy']}"
    )
    print(f"  manifest: {workdir / 'manifest.json'}")
    print(f"  rollback: {workdir / 'rollback.ps1'} (and rollback.sh, ROLLBACK.txt)")
    if meta_warnings(meta_info):
        for warning in meta_warnings(meta_info):
            print(f"  meta warning: {warning}")
    if missing_meta:
        print(
            "  WARNING: shaders without paired .meta were copied as .spv only: "
            + ", ".join(missing_meta)
        )
    print("  repository shaders/ was NOT modified.")
    print("  Next: run the emulator with the temp dir (see `plan`), confirm the")
    print("  `shader-replace:` log line, check visuals, then run `compare`.")
    return 0


# ---------------------------------------------------------------------------
# command: compare
# ---------------------------------------------------------------------------

def parse_log(path: Path):
    path = Path(path)
    lines = path.read_bytes().decode("utf-8-sig", "replace").splitlines()
    rows = []
    errors = []
    for index, line in enumerate(lines):
        if line.startswith("drain-stats"):
            match = DRAIN_RE.search(line)
            if not match:
                continue
            fps = float(match.group(2))
            busy = float(match.group(4))
            gap = float(match.group(5))
            nxt = lines[index + 1] if index + 1 < len(lines) else ""
            frame = FRAME_RE.search(nxt)
            if frame:
                p50 = float(frame.group(1))
                p95 = float(frame.group(2))
                game_time = float(frame.group(3))
            else:
                p50 = p95 = game_time = None
            rows.append(
                {
                    "fps": fps,
                    "busy": busy,
                    "gap": gap,
                    "p50": p50,
                    "p95": p95,
                    "game_time": game_time,
                    "line": index + 1,
                }
            )
        if ERROR_RE.search(line):
            errors.append({"line": index + 1, "text": line.strip()[:240]})
    return rows, errors


def _median(values):
    values = [value for value in values if value is not None]
    if not values:
        return None
    return float(statistics.median(values))


def summarize_log(rows, errors):
    fps_values = [row["fps"] for row in rows]
    p50_values = [row["p50"] for row in rows if row["p50"] is not None]
    p95_values = [row["p95"] for row in rows if row["p95"] is not None]
    busy_values = [row["busy"] for row in rows]
    gap_values = [row["gap"] for row in rows]
    return {
        "intervals": len(rows),
        "median_fps": round(_median(fps_values), 3) if fps_values else None,
        "max_fps": round(max(fps_values), 3) if fps_values else None,
        "p50_ms": round(_median(p50_values), 3) if p50_values else None,
        "p95_ms": round(_median(p95_values), 3) if p95_values else None,
        "p95_ms_max": round(max(p95_values), 3) if p95_values else None,
        "gpu_busy_ms": round(_median(busy_values), 3) if busy_values else None,
        "gpu_gap_ms": round(_median(gap_values), 3) if gap_values else None,
        "errors": len(errors),
        "error_samples": errors[:20],
    }


def _delta(candidate, baseline):
    if candidate is None or baseline is None:
        return None
    return round(float(candidate) - float(baseline), 3)


def cmd_compare(args) -> int:
    baseline_path = Path(args.baseline_log).expanduser()
    candidate_path = Path(args.candidate_log).expanduser()
    for label, path in (("baseline", baseline_path), ("candidate", candidate_path)):
        if not path.is_file():
            raise ToolError(f"{label} log not found: {path}")

    base_rows, base_errors = parse_log(baseline_path)
    cand_rows, cand_errors = parse_log(candidate_path)
    base = summarize_log(base_rows, base_errors)
    cand = summarize_log(cand_rows, cand_errors)
    base["log"] = str(baseline_path)
    cand["log"] = str(candidate_path)

    delta = {
        "median_fps": _delta(cand["median_fps"], base["median_fps"]),
        "max_fps": _delta(cand["max_fps"], base["max_fps"]),
        "p50_ms": _delta(cand["p50_ms"], base["p50_ms"]),
        "p95_ms": _delta(cand["p95_ms"], base["p95_ms"]),
        "gpu_busy_ms": _delta(cand["gpu_busy_ms"], base["gpu_busy_ms"]),
        "gpu_gap_ms": _delta(cand["gpu_gap_ms"], base["gpu_gap_ms"]),
    }

    visual_ok = args.visual_ok is not None
    visual_note = args.visual_ok if visual_ok else None
    reasons = []
    warnings = []

    ok = True
    if base["errors"] or cand["errors"]:
        ok = False
        reasons.append(
            "Error/Fatal/materialize-failed lines present "
            f"(baseline={base['errors']}, candidate={cand['errors']})"
        )
    if base["intervals"] == 0 or cand["intervals"] == 0:
        ok = False
        reasons.append(
            "missing drain-stats intervals "
            f"(baseline={base['intervals']}, candidate={cand['intervals']})"
        )

    delta_fps = delta["median_fps"]
    if ok:
        if delta_fps is not None and delta_fps >= 1.0:
            reasons.append(
                f"median fps delta {fmt_number(delta_fps, 1, signed=True)} >= +1.0 "
                "and no Error/Fatal/materialize-failed lines"
            )
        elif visual_ok:
            reasons.append(
                "--visual-ok supplied "
                f"(median fps delta {fmt_number(delta_fps, 1, signed=True)} < +1.0) "
                "and no Error/Fatal/materialize-failed lines"
            )
        else:
            ok = False
            reasons.append(
                f"median fps delta {fmt_number(delta_fps, 1, signed=True)} < +1.0 "
                "and no --visual-ok supplied"
            )
    elif delta_fps is not None and delta_fps >= 1.0:
        reasons.append(
            "median fps delta is "
            f"{fmt_number(delta_fps, 1, signed=True)} but the run was rejected above"
        )

    if base["intervals"] and base["intervals"] < 3:
        warnings.append(f"baseline has only {base['intervals']} drain-stats interval(s)")
    if cand["intervals"] and cand["intervals"] < 3:
        warnings.append(
            f"candidate has only {cand['intervals']} drain-stats interval(s)"
        )
    if base["errors"] and not cand["errors"]:
        warnings.append("baseline log itself contains error/fatal lines")

    suggestion = "keep" if ok else "reject"
    result = {
        "baseline": base,
        "candidate": cand,
        "delta": delta,
        "visual_ok": visual_ok,
        "visual_note": visual_note,
        "suggestion": suggestion,
        "reasons": reasons,
        "warnings": warnings,
    }

    if args.json:
        print(json.dumps(result, indent=2))
        return 0

    def line_for(label, stats):
        errors = stats["errors"]
        print(
            f"{label:<9}: intervals={stats['intervals']} "
            f"median_fps={fmt_number(stats['median_fps'], 1)} "
            f"max_fps={fmt_number(stats['max_fps'], 1)} "
            f"p50={fmt_ms(stats['p50_ms'])} p95={fmt_ms(stats['p95_ms'])} "
            f"(max p95={fmt_ms(stats['p95_ms_max'])}) "
            f"busy={fmt_number(stats['gpu_busy_ms'], 2)}ms/frame "
            f"gap={fmt_number(stats['gpu_gap_ms'], 2)}ms/frame "
            f"errors={errors}"
        )

    line_for("baseline", base)
    line_for("candidate", cand)
    print(
        "delta    : "
        f"median_fps={fmt_number(delta['median_fps'], 1, signed=True)} "
        f"max_fps={fmt_number(delta['max_fps'], 1, signed=True)} "
        f"p50={fmt_number(delta['p50_ms'], 2, signed=True)}ms "
        f"p95={fmt_number(delta['p95_ms'], 2, signed=True)}ms "
        f"busy={fmt_number(delta['gpu_busy_ms'], 2, signed=True)}ms/frame "
        f"gap={fmt_number(delta['gpu_gap_ms'], 2, signed=True)}ms/frame"
    )
    if visual_ok:
        print(f"visual_ok: yes ({visual_note})")
    else:
        print("visual_ok: no")
    print(f"errors   : baseline={base['errors']} candidate={cand['errors']}")
    for label, stats in (("baseline", base), ("candidate", cand)):
        for sample in stats["error_samples"][:5]:
            print(f"  {label} line {sample['line']}: {sample['text']}")
    for warning in warnings:
        print(f"warning  : {warning}")
    print(f"suggestion: {suggestion.upper()}")
    for reason in reasons:
        print(f"  - {reason}")
    return 0


# ---------------------------------------------------------------------------
# command: plan
# ---------------------------------------------------------------------------

def cmd_plan(args) -> int:
    rows, _ = discover_shaders()
    target = resolve_shader(rows, args.hash, args.iface)
    meta = parse_meta(target["meta"]) if target["meta"] else None
    temp_dir = (
        str(Path(args.workdir).expanduser()) if args.workdir else "<temp>"
    )
    repo = str(ROOT)
    iface = target["iface"] or "<iface>"
    base = target["base"]
    stem = target["stem"]
    hash_for_cmd = base
    iface_flag = f" --iface {iface}" if target["iface"] else ""
    replace_dir_display = f"{temp_dir}\\shader-replace"
    replace_dir_ps = f"<temp>\\shader-replace" if not args.workdir else replace_dir_display

    print(f"Shader A/B plan: {stem}")
    print(f"  matched: shaders/{target['spv_name']}")
    print(f"  meta   : {meta_summary(meta)}")
    print(f"  original spv sha256: {sha256_file(target['spv'])}")
    print()
    print("Why a special launch is required:")
    print("  jogar.ps1 overrides KYTY_SHADER_REPLACE with `$env:KYTY_SHADER_REPLACE = Join-Path $root 'shaders'`")
    print("  (precarregar-cache.ps1 does the same), so exporting KYTY_SHADER_REPLACE before")
    print("  running jogar.ps1 is overwritten. Do NOT edit the shipped jogar.ps1 or other")
    print("  release files blindly; use a temporary copy outside the repo or a direct")
    print("  kyty_emulator.exe command.")
    print()
    print("1) Validate a candidate (shallow header/entry-point check + meta summary):")
    print(
        "   python tools/shader_ab.py validate --spv <candidate.spv> "
        "--meta <candidate.meta>"
    )
    print()
    print("2) Prepare the scratch replacement directory (repo shaders/ stays untouched):")
    print(
        f"   python tools/shader_ab.py prepare --hash {hash_for_cmd}{iface_flag} "
        f"--candidate <candidate.spv> --workdir \"{temp_dir}\""
    )
    print("   (creates <temp>\\shader-replace\\, manifest.json, backup\\, rollback.ps1,")
    print("    rollback.sh and ROLLBACK.txt; if the candidate has a sibling .meta it is")
    print("    used, otherwise the original .meta is kept)")
    print()
    print("3) Baseline run (shipped shaders, no A/B):")
    print(
        f"   powershell -NoProfile -ExecutionPolicy Bypass -File \"{repo}\\jogar.ps1\" "
        "-Game \"<game-folder>\""
    )
    print("   Then copy the new \"<repo>\\_Logs\\jogar_<stamp>.log\" to")
    print(f"   \"{temp_dir}\\baseline.log\" (move it out of _Logs afterwards).")
    print()
    print(f"4) Candidate run with KYTY_SHADER_REPLACE={replace_dir_ps}")
    print()
    print("   Option A (recommended): temporary launcher copy outside the repo; keeps the")
    print("   same env/args as jogar.ps1 and only changes $root and KYTY_SHADER_REPLACE:")
    print("   ```powershell")
    print(f"   $temp = '{temp_dir}'")
    print(f"   $repo = '{repo}'")
    print("   New-Item -ItemType Directory -Path $temp -Force | Out-Null")
    print("   Copy-Item -LiteralPath (Join-Path $repo 'jogar.ps1') -Destination (Join-Path $temp 'jogar-ab.ps1') -Force")
    print("   $t = Get-Content -LiteralPath (Join-Path $temp 'jogar-ab.ps1') -Raw")
    print("   $t = $t.Replace('$root = $PSScriptRoot', \"`$root = '$repo'\")")
    print("   $t = $t.Replace(\"`$env:KYTY_SHADER_REPLACE = Join-Path `$root 'shaders'\", \"`$env:KYTY_SHADER_REPLACE = '$(Join-Path $temp 'shader-replace')'\")")
    print("   Set-Content -LiteralPath (Join-Path $temp 'jogar-ab.ps1') -Value $t -Encoding UTF8")
    print("   powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $temp 'jogar-ab.ps1') -Game '<game-folder>'")
    print("   ```")
    print("   Note: the temp copy still writes its log to <repo>\\_Logs\\jogar_<stamp>.log;")
    print(f"   copy it to \"{temp_dir}\\candidate.log\" and remove the extra _Logs file.")
    print()
    print("   Option B (advanced): direct emulator command. You must replicate the full")
    print("   env block of jogar.ps1 (VK_LAYER_PATH, KYTY_FSR_*, KYTY_SHADER_MAP*,")
    print("   KYTY_PORTABILITY_*, the switch lists, the visual patch, ...); use the same")
    print("   method for baseline and candidate or the A/B is not comparable:")
    print("   ```powershell")
    print(f"   $env:VK_LAYER_PATH = '{repo}\\rdna1'")
    print(f"   $env:KYTY_SHADER_REPLACE = '{replace_dir_ps}'")
    print(f"   $env:KYTY_FSR_DIR = '{repo}\\fsr'; $env:KYTY_FSR_VERSION = '3'; $env:KYTY_FSR_SHARPNESS = '1.0'")
    print(f"   $env:KYTY_SHADER_MAP = '{repo}\\shader_map.json'; $env:KYTY_SHADER_MAP_ROOT = '<game-folder>'")
    print("   # ... set the remaining jogar.ps1 env switches ...")
    print(f"   & '{repo}\\kyty_emulator.exe' --game '<game-folder>' --screen-width 1920 --screen-height 1080 --fullscreen --present-mode Mailbox --fxaa false --dualsense-fix --no-splash --perf-overlay true --gpu-frames-ahead 1 --async-pipelines true --shader-precompile true --vblank-frequency 120 --drain-stats 10 --skip-notice-screen true --gpu-timestamp-scale 50 --game-patch '{repo}\\ufc6-visual-01.004.json'")
    print("   ```")
    print()
    print("5) Confirm the candidate actually ran in the candidate log:")
    print(f"   Select-String -Path \"{temp_dir}\\candidate.log\" -Pattern 'shader-replace: {base}'")
    print("   `shader-replace: ... (exact|iface) -> ...` = replacement ran;")
    print("   `kept: no valid replacement` or `skipped (...)` = it did NOT run; fix the")
    print("   key/meta before trusting any measurement.")
    print()
    print("6) Check visuals (hair/skin/lighting; white-hair risk) and compare:")
    print(
        f"   python tools/shader_ab.py compare --baseline-log \"{temp_dir}\\baseline.log\" "
        f"--candidate-log \"{temp_dir}\\candidate.log\" [--json] [--visual-ok \"note\"]"
    )
    print("   Add --visual-ok only after actually checking screenshots/gameplay.")
    print()
    print("7) Rollback: the repo shaders/ folder was never changed; delete the scratch")
    print(f"   directory or run \"{temp_dir}\\rollback.ps1\" (optionally -Delete).")
    return 0


# ---------------------------------------------------------------------------
# selftest
# ---------------------------------------------------------------------------

def _build_spirv(
    magic=SPIRV_MAGIC,
    version=0x00010600,
    generator=0x0008000B,
    bound=16,
    schema=0,
    entries=(("main", 5, 7),),
    include_entry=True,
    endian="little",
):
    words = [magic, version, generator, bound, schema]
    words += [(2 << 16) | OP_CAPABILITY, 1]  # OpCapability Shader
    words += [(3 << 16) | OP_MEMORY_MODEL, 0, 1]  # Logical, GLSL450
    if include_entry:
        for name, model, entry_id in entries:
            name_bytes = name.encode("utf-8") + b"\x00"
            while len(name_bytes) % 4:
                name_bytes += b"\x00"
            name_words = len(name_bytes) // 4
            word_count = 3 + name_words
            words.append((word_count << 16) | OP_ENTRY_POINT)
            words.append(model)
            words.append(entry_id)
            for offset in range(0, len(name_bytes), 4):
                words.append(int.from_bytes(name_bytes[offset:offset + 4], endian))
    data = bytearray()
    for word in words:
        data += int(word).to_bytes(4, endian)
    return bytes(data)


def _run_cmd(tool: Path, args, cwd=None):
    return subprocess.run(
        [sys.executable, str(tool)] + [str(arg) for arg in args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(cwd) if cwd else None,
        timeout=120,
    )


def _drain_line(seconds=10.0, frames=600, fps=60.0, busy=10.0, gap=5.0):
    presents = frames
    return (
        f"drain-stats: {seconds:.1f}s frames={frames} ({fps:.1f}/s) presents={presents} "
        "| full-drain n=0 0.0ms (0.00ms/frame) | tick-wait n=1 0.0ms (0.00ms/frame) "
        f"| gpu-busy n=1 {busy * 10:.1f}ms ({busy:.2f}ms/frame) "
        f"| gpu-gap n=1 {gap * 10:.1f}ms ({gap:.2f}ms/frame)"
    )


def _frame_line(p50=16, p95=19, game_time=99):
    return (
        f"p50={p50}ms p95={p95}ms p99=25ms game-time<={game_time}% "
        "tick-wait 0.1ms/frame"
    )


def _make_log(intervals, extra_lines=()):
    lines = ["[info] synthetic log for shader_ab selftest"]
    for index, (fps, p50, p95, busy, gap) in enumerate(intervals):
        lines.append(_drain_line(seconds=10.0, frames=int(fps * 10), fps=fps, busy=busy, gap=gap))
        lines.append(_frame_line(p50=p50, p95=p95))
    lines.extend(extra_lines)
    return "\n".join(lines) + "\n"


def run_selftest() -> int:
    checks = 0

    def check(condition, message):
        nonlocal checks
        if not condition:
            raise AssertionError(message)
        checks += 1

    try:
        with tempfile.TemporaryDirectory(prefix="shader-ab-selftest-") as td:
            base = Path(td)
            fake_repo = base / "repo"
            shaders = fake_repo / "shaders"
            tools_dir = fake_repo / "tools"
            shaders.mkdir(parents=True)
            tools_dir.mkdir(parents=True)
            tool_src = Path(__file__).resolve()
            tool = tools_dir / "shader_ab.py"
            shutil.copy2(tool_src, tool)

            # Synthetic shader pairs: normal + duplicate guest hash with two ifaces.
            a_stem = "aaaaaaaaaaaaaaaa_iface_1111111111111111"
            b1_stem = "bbbbbbbbbbbbbbbb_iface_2222222222222222"
            b2_stem = "bbbbbbbbbbbbbbbb_iface_3333333333333333"
            c_stem = "cccccccccccccccc_iface_4444444444444444"
            spv_a = _build_spirv(generator=0x0008000B, entries=(("main", 4, 7),))
            spv_b1 = _build_spirv(generator=0x0008000C, entries=(("main", 5, 9),))
            spv_b2 = _build_spirv(generator=0x0008000D, entries=(("main", 5, 11),))
            spv_c = _build_spirv(generator=0x0008000E, entries=(("main", 0, 5),))
            fixture = {
                a_stem: (spv_a, "# normal shader pair\nmin_subgroup=1\nmax_subgroup=128\n"),
                b1_stem: (spv_b1, "# variant A\nrequired_subgroup=32\n"),
                b2_stem: (spv_b2, "# variant B\nrequired_subgroup=64\n"),
                c_stem: (spv_c, "# wave-size agnostic\nmin_subgroup=1\nmax_subgroup=128\nfeatures=fp16\n"),
            }
            for stem, (spv_bytes, meta_text) in fixture.items():
                (shaders / f"{stem}.spv").write_bytes(spv_bytes)
                write_text_lf(shaders / f"{stem}.meta", meta_text)

            original_hashes = {
                p.name: sha256_file(p) for p in shaders.iterdir() if p.is_file()
            }

            # --- list ---
            result = _run_cmd(tool, ["list"], cwd=base)
            check(result.returncode == 0, f"list failed: {result.stderr}")
            for stem, (spv_bytes, _) in fixture.items():
                check(f"shaders/{stem}.spv" in result.stdout, f"list missing {stem}.spv")
                check(f"shaders/{stem}.meta" in result.stdout, f"list missing {stem}.meta")
                check(
                    hashlib.sha256(spv_bytes).hexdigest() in result.stdout,
                    f"list missing spv sha256 for {stem}",
                )
            result_json = _run_cmd(tool, ["list", "--json"], cwd=base)
            check(result_json.returncode == 0, "list --json failed")
            listed = json.loads(result_json.stdout)
            check(listed["shader_pairs"] == 4, "list --json pair count")
            check(
                {item["spv_sha256"] for item in listed["shaders"]}
                == {hashlib.sha256(v[0]).hexdigest() for v in fixture.values()},
                "list --json spv hashes",
            )
            print("[selftest] list ok")

            # --- validate ---
            valid_spv = base / "valid.spv"
            valid_meta = base / "valid.meta"
            valid_spv.write_bytes(spv_b2)
            write_text_lf(valid_meta, "# candidate meta\nrequired_subgroup=64\nfeatures=bda,fp16\n")
            result = _run_cmd(tool, ["validate", "--spv", valid_spv, "--meta", valid_meta], cwd=base)
            check(result.returncode == 0, f"validate valid failed: {result.stdout}\n{result.stderr}")
            check("RESULT: OK" in result.stdout, "validate OK marker")
            check("0x07230203" in result.stdout, "validate magic reported")
            check("1.6" in result.stdout, "validate version reported")
            check("entry points: main" in result.stdout, "validate entry point reported")
            check("required_subgroup" in result.stdout, "validate meta summary")
            check("features" in result.stdout, "validate meta features")

            big_endian_spv = base / "big.spv"
            big_endian_spv.write_bytes(_build_spirv(endian="big"))
            result = _run_cmd(tool, ["validate", "--spv", big_endian_spv, "--meta", valid_meta], cwd=base)
            check(result.returncode == 0, "validate big-endian SPIR-V should pass")
            check("big-endian" in result.stdout, "big-endian endianness reported")

            bad_magic = base / "bad_magic.spv"
            bad_magic.write_bytes(b"NOTSPV" + b"\x00" * 24)
            result = _run_cmd(tool, ["validate", "--spv", bad_magic, "--meta", valid_meta], cwd=base)
            check(result.returncode == 1 and "magic" in result.stdout.lower(), "bad magic rejected")

            bad_version = base / "bad_version.spv"
            bad_version.write_bytes(_build_spirv(version=0x00010900))
            result = _run_cmd(tool, ["validate", "--spv", bad_version, "--meta", valid_meta], cwd=base)
            check(result.returncode == 1 and "version" in result.stdout.lower(), "bad version rejected")

            no_entry = base / "no_entry.spv"
            no_entry.write_bytes(_build_spirv(include_entry=False))
            result = _run_cmd(tool, ["validate", "--spv", no_entry, "--meta", valid_meta], cwd=base)
            check(result.returncode == 1 and "OpEntryPoint" in result.stdout, "missing entry point rejected")

            truncated = base / "truncated.spv"
            truncated.write_bytes(spv_a[:16])
            result = _run_cmd(tool, ["validate", "--spv", truncated, "--meta", valid_meta], cwd=base)
            check(result.returncode == 1, "truncated SPIR-V rejected")
            print("[selftest] validate ok")

            # --- prepare ---
            cand_dir = base / "cand"
            cand_dir.mkdir()
            candidate = cand_dir / "candidate.spv"
            candidate_bytes = _build_spirv(generator=0x000A000B, entries=(("main", 5, 21),))
            candidate.write_bytes(candidate_bytes)
            candidate_meta_bytes = b"# candidate sidecar meta\nmin_subgroup=1\nmax_subgroup=128\n"
            write_text_lf(cand_dir / "candidate.meta", candidate_meta_bytes.decode("utf-8"))

            # ambiguous hash without --iface
            wd_amb = base / "wd_amb"
            result = _run_cmd(
                tool,
                ["prepare", "--hash", "bbbbbbbbbbbbbbbb", "--candidate", candidate, "--workdir", wd_amb],
                cwd=base,
            )
            check(result.returncode != 0, "prepare ambiguous hash should fail")
            combined = (result.stdout + result.stderr).lower()
            check("iface" in combined, "prepare ambiguity mentions --iface")
            check("2222222222222222" in combined and "3333333333333333" in combined, "prepare lists variants")
            check(not wd_amb.exists(), "prepare ambiguity must not create workdir")

            # wrong iface
            wd_wrong = base / "wd_wrong"
            result = _run_cmd(
                tool,
                ["prepare", "--hash", "bbbbbbbbbbbbbbbb", "--iface", "ffffffffffffffff",
                 "--candidate", candidate, "--workdir", wd_wrong],
                cwd=base,
            )
            check(result.returncode != 0 and not wd_wrong.exists(), "wrong iface rejected before workdir")

            # invalid candidate refused
            wd_bad = base / "wd_bad"
            result = _run_cmd(
                tool,
                ["prepare", "--hash", a_stem, "--candidate", bad_magic, "--workdir", wd_bad],
                cwd=base,
            )
            check(result.returncode != 0 and not wd_bad.exists(), "invalid candidate refused")

            # workdir inside repo refused
            wd_in_repo = fake_repo / "scratch"
            result = _run_cmd(
                tool,
                ["prepare", "--hash", a_stem, "--candidate", candidate, "--workdir", wd_in_repo],
                cwd=base,
            )
            check(result.returncode != 0 and not wd_in_repo.exists(), "workdir inside repo refused")

            # valid prepare with explicit iface, candidate sidecar meta
            wd_ok = base / "wd_ok"
            result = _run_cmd(
                tool,
                ["prepare", "--hash", "bbbbbbbbbbbbbbbb", "--iface", "3333333333333333",
                 "--candidate", candidate, "--workdir", wd_ok],
                cwd=base,
            )
            check(result.returncode == 0, f"prepare failed: {result.stdout}\n{result.stderr}")
            replace_dir = wd_ok / "shader-replace"
            check(replace_dir.is_dir(), "shader-replace created")
            check(len(list(replace_dir.glob("*.spv"))) == 4, "all 4 spv present")
            check(len(list(replace_dir.glob("*.meta"))) == 4, "all 4 meta present")
            target_spv_name = f"{b2_stem}.spv"
            target_meta_name = f"{b2_stem}.meta"
            check((replace_dir / target_spv_name).read_bytes() == candidate_bytes, "candidate swapped in")
            check((replace_dir / target_meta_name).read_bytes() == candidate_meta_bytes, "candidate meta used")
            for stem, (spv_bytes, meta_text) in fixture.items():
                if stem == b2_stem:
                    continue
                check((replace_dir / f"{stem}.spv").read_bytes() == spv_bytes, f"original spv preserved {stem}")
                check((replace_dir / f"{stem}.meta").read_text(encoding="utf-8") == meta_text, f"original meta preserved {stem}")
            check((wd_ok / "manifest.json").is_file(), "manifest written")
            manifest_text = (wd_ok / "manifest.json").read_text(encoding="utf-8")
            manifest = json.loads(manifest_text)
            check(manifest["target"]["guest_hash"] == "bbbbbbbbbbbbbbbb", "manifest guest hash")
            check(manifest["target"]["iface"] == "3333333333333333", "manifest iface")
            check(manifest["target"]["candidate_sha256"] == hashlib.sha256(candidate_bytes).hexdigest(), "manifest candidate hash")
            check(manifest["target"]["original_spv_sha256"] == hashlib.sha256(spv_b2).hexdigest(), "manifest original hash")
            check(manifest["target"]["candidate_meta_origin"] == "candidate sidecar", "manifest meta origin")
            check(len(manifest["files"]) == 8, "manifest file count")
            check((wd_ok / "rollback.ps1").is_file(), "rollback.ps1 written")
            check((wd_ok / "rollback.sh").is_file(), "rollback.sh written")
            check((wd_ok / "ROLLBACK.txt").is_file(), "ROLLBACK.txt written")
            check((wd_ok / "rollback.sh").read_bytes().find(b"\r\n") == -1, "rollback.sh uses LF")
            check((wd_ok / "backup" / target_spv_name).read_bytes() == spv_b2, "backup spv")
            check((wd_ok / "backup" / target_meta_name).read_bytes() == fixture[b2_stem][1].encode(), "backup meta")
            check(str(fake_repo) not in manifest_text, "manifest has no repo absolute path")
            check(str(Path.home()) not in manifest_text, "manifest has no personal home path")
            # repo untouched
            after_hashes = {
                p.name: sha256_file(p) for p in shaders.iterdir() if p.is_file()
            }
            check(after_hashes == original_hashes, "repo shaders unchanged after prepare")
            print("[selftest] prepare ok")

            # prepare with --copy, no candidate sidecar -> original meta kept
            no_sidecar_dir = base / "nosidecar"
            no_sidecar_dir.mkdir()
            candidate2 = no_sidecar_dir / "candidate2.spv"
            candidate2.write_bytes(candidate_bytes)
            wd_copy = base / "wd_copy"
            result = _run_cmd(
                tool,
                ["prepare", "--hash", "aaaaaaaaaaaaaaaa", "--candidate", candidate2,
                 "--workdir", wd_copy, "--copy"],
                cwd=base,
            )
            check(result.returncode == 0, f"prepare --copy failed: {result.stdout}\n{result.stderr}")
            manifest_copy = json.loads((wd_copy / "manifest.json").read_text(encoding="utf-8"))
            check(all(item["method"] == "copy" for item in manifest_copy["files"]), "--copy uses copies only")
            check(manifest_copy["target"]["candidate_meta_origin"] == "original repo meta", "original meta fallback")
            check(
                (wd_copy / "shader-replace" / f"{a_stem}.meta").read_bytes()
                == fixture[a_stem][1].encode(),
                "original meta copied when no sidecar",
            )
            check(
                (wd_copy / "shader-replace" / f"{a_stem}.spv").read_bytes() == candidate_bytes,
                "candidate spv swapped with --copy",
            )

            # non-empty workdir refused
            result = _run_cmd(
                tool,
                ["prepare", "--hash", a_stem, "--candidate", candidate2, "--workdir", wd_copy],
                cwd=base,
            )
            check(result.returncode != 0, "non-empty workdir refused")
            check(
                (wd_copy / "shader-replace" / f"{a_stem}.spv").read_bytes() == candidate_bytes,
                "refused prepare leaves existing workdir intact",
            )

            # rollback.ps1 restore test (Windows PowerShell only, synthetic repo only)
            if os.name == "nt" and shutil.which("powershell"):
                target_spv = shaders / target_spv_name
                target_meta = shaders / target_meta_name
                target_spv.write_bytes(candidate_bytes)
                target_meta.write_bytes(candidate_meta_bytes)
                rb = subprocess.run(
                    [
                        "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                        "-File", str(wd_ok / "rollback.ps1"), "-Restore",
                        "-Repo", str(fake_repo),
                    ],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=120,
                )
                check(rb.returncode == 0, f"rollback.ps1 failed: {rb.stdout}\n{rb.stderr}")
                check(target_spv.read_bytes() == spv_b2, "rollback restored original spv")
                check(target_meta.read_bytes() == fixture[b2_stem][1].encode(), "rollback restored original meta")
                print("[selftest] rollback.ps1 restore ok")
            else:
                print("[selftest] rollback.ps1 execution skipped (no Windows PowerShell)")
            print("[selftest] prepare variants ok")

            # --- compare ---
            baseline_log = base / "baseline.log"
            candidate_keep_log = base / "candidate_keep.log"
            baseline_log.write_text(
                _make_log([(60.0, 16, 19, 10.0, 5.0), (60.0, 16, 19, 10.0, 5.0), (62.0, 15, 18, 9.0, 5.5)]),
                encoding="utf-8",
            )
            candidate_keep_log.write_text(
                _make_log([(62.0, 15, 18, 9.5, 4.5), (63.0, 14, 17, 9.0, 4.5), (64.0, 14, 17, 8.8, 4.2)]),
                encoding="utf-8",
            )
            result = _run_cmd(tool, ["compare", "--baseline-log", baseline_log, "--candidate-log", candidate_keep_log], cwd=base)
            check(result.returncode == 0, f"compare keep failed: {result.stderr}")
            check("suggestion: KEEP" in result.stdout, "compare keep suggestion")
            check("median_fps=63.0" in result.stdout, "compare candidate median fps")
            check("errors=0" in result.stdout, "compare error count")

            result_json = _run_cmd(
                tool,
                ["compare", "--baseline-log", baseline_log, "--candidate-log", candidate_keep_log, "--json"],
                cwd=base,
            )
            check(result_json.returncode == 0, "compare --json failed")
            report = json.loads(result_json.stdout)
            check(report["suggestion"] == "keep", "json keep suggestion")
            check(report["baseline"]["intervals"] == 3, "json baseline intervals")
            check(report["baseline"]["median_fps"] == 60.0, "json baseline median")
            check(report["baseline"]["max_fps"] == 62.0, "json baseline max")
            check(report["baseline"]["p50_ms"] == 16.0, "json baseline p50")
            check(report["baseline"]["p95_ms"] == 19.0, "json baseline p95")
            check(report["baseline"]["gpu_busy_ms"] == 10.0, "json baseline busy")
            check(report["baseline"]["gpu_gap_ms"] == 5.0, "json baseline gap")
            check(report["candidate"]["median_fps"] == 63.0, "json candidate median")
            check(report["delta"]["median_fps"] == 3.0, "json delta fps")
            check(report["visual_ok"] is False, "json visual_ok false")

            # candidate errors -> reject despite fps gain
            candidate_err_log = base / "candidate_err.log"
            candidate_err_log.write_text(
                _make_log(
                    [(70.0, 12, 14, 7.0, 3.0)],
                    extra_lines=[
                        "Error: pipeline creation failed for test",
                        "Fatal: shader replacement crashed",
                        "materialize failed for 5429ea1e35018eb5",
                    ],
                ),
                encoding="utf-8",
            )
            result_json = _run_cmd(
                tool,
                ["compare", "--baseline-log", baseline_log, "--candidate-log", candidate_err_log,
                 "--json", "--visual-ok"],
                cwd=base,
            )
            report = json.loads(result_json.stdout)
            check(report["suggestion"] == "reject", "errors reject even with fps gain and visual-ok")
            check(report["candidate"]["errors"] == 3, f"error count expected 3 got {report['candidate']['errors']}")
            check(report["visual_ok"] is True, "json visual_ok true")

            # materialize-to pattern
            mat_log = base / "mat.log"
            mat_log.write_text(
                _make_log([(70.0, 12, 14, 7.0, 3.0)], extra_lines=["failed to materialize shader"]),
                encoding="utf-8",
            )
            report = json.loads(
                _run_cmd(tool, ["compare", "--baseline-log", baseline_log, "--candidate-log", mat_log, "--json"], cwd=base).stdout
            )
            check(report["candidate"]["errors"] == 1 and report["suggestion"] == "reject", "fail to materialize detected")

            # baseline errors also reject
            baseline_err_log = base / "baseline_err.log"
            baseline_err_log.write_text(
                _make_log([(60.0, 16, 19, 10.0, 5.0)], extra_lines=["ERROR: baseline noisy line"]),
                encoding="utf-8",
            )
            report = json.loads(
                _run_cmd(tool, ["compare", "--baseline-log", baseline_err_log, "--candidate-log", candidate_keep_log, "--json"], cwd=base).stdout
            )
            check(report["baseline"]["errors"] == 1 and report["suggestion"] == "reject", "baseline errors reject")

            # low delta -> reject without visual-ok, keep with visual-ok
            candidate_low_log = base / "candidate_low.log"
            candidate_low_log.write_text(
                _make_log([(60.4, 16, 19, 9.9, 5.0), (60.6, 16, 19, 9.9, 5.0), (60.5, 16, 19, 9.9, 5.0)]),
                encoding="utf-8",
            )
            report = json.loads(
                _run_cmd(tool, ["compare", "--baseline-log", baseline_log, "--candidate-log", candidate_low_log, "--json"], cwd=base).stdout
            )
            check(report["delta"]["median_fps"] == 0.5, f"expected +0.5 delta, got {report['delta']['median_fps']}")
            check(report["suggestion"] == "reject", "low delta without visual-ok rejects")
            report = json.loads(
                _run_cmd(
                    tool,
                    ["compare", "--baseline-log", baseline_log, "--candidate-log", candidate_low_log,
                     "--json", "--visual-ok"],
                    cwd=base,
                ).stdout
            )
            check(report["suggestion"] == "keep" and report["visual_ok"] is True, "visual-ok keeps low delta")
            result = _run_cmd(
                tool,
                ["compare", "--baseline-log", baseline_log, "--candidate-log", candidate_low_log,
                 "--visual-ok", "hair and skin checked in screenshots"],
                cwd=base,
            )
            check("suggestion: KEEP" in result.stdout and "hair and skin checked" in result.stdout, "visual-ok note shown")

            # no intervals -> reject
            empty_log = base / "empty.log"
            empty_log.write_text("[info] no drain stats here\n", encoding="utf-8")
            result = _run_cmd(tool, ["compare", "--baseline-log", baseline_log, "--candidate-log", empty_log], cwd=base)
            check(result.returncode == 0, "compare with empty log still reports")
            check("suggestion: REJECT" in result.stdout, "no intervals rejects")

            # missing file -> error
            result = _run_cmd(tool, ["compare", "--baseline-log", base / "nope.log", "--candidate-log", baseline_log], cwd=base)
            check(result.returncode != 0, "missing log rejected")
            print("[selftest] compare ok")

            # --- plan ---
            result = _run_cmd(tool, ["plan", "--hash", "aaaaaaaaaaaaaaaa"], cwd=base)
            check(result.returncode == 0, f"plan failed: {result.stderr}")
            for token in ("KYTY_SHADER_REPLACE", "jogar.ps1", "overrides", "shader-replace",
                          "prepare", "compare", "rollback", "a" * 16):
                check(token in result.stdout or token in result.stdout.lower(), f"plan missing {token}")
            check("KYTY_SHADER_REPLACE = '<temp>" in result.stdout, "plan shows temp replace dir")

            wd_plan = base / "plan_wd"
            result = _run_cmd(tool, ["plan", "--hash", "bbbbbbbbbbbbbbbb", "--iface", "3333333333333333",
                                     "--workdir", wd_plan], cwd=base)
            check(result.returncode == 0, "plan variant failed")
            check(str(wd_plan / "shader-replace") in result.stdout, "plan uses given workdir")
            check("bbbbbbbbbbbbbbbb_iface_3333333333333333" in result.stdout, "plan target stem")

            result = _run_cmd(tool, ["plan", "--hash", "bbbbbbbbbbbbbbbb"], cwd=base)
            check(result.returncode != 0, "ambiguous plan fails")
            combined = (result.stdout + result.stderr).lower()
            check("iface" in combined, "ambiguous plan mentions --iface")

            result = _run_cmd(tool, ["plan", "--hash", "ffffffffffffffff"], cwd=base)
            check(result.returncode != 0, "unknown hash rejected")
            print("[selftest] plan ok")
    except AssertionError as exc:
        print(f"selftest FAILED: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # pragma: no cover - defensive
        print(f"selftest ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(f"selftest ok ({checks} checks)")
    return 0


# ---------------------------------------------------------------------------
# argparse
# ---------------------------------------------------------------------------

def build_parser():
    parser = argparse.ArgumentParser(
        prog="shader_ab.py",
        description=(
            "Safe shader A/B laboratory helper for candidate SPIR-V replacements. "
            "Never modifies repository shaders/."
        ),
        epilog=(
            "Examples:\n"
            "  python tools/shader_ab.py list\n"
            "  python tools/shader_ab.py validate --spv candidate.spv --meta candidate.meta\n"
            "  python tools/shader_ab.py prepare --hash <guesthash> --iface <iface> "
            "--candidate candidate.spv --workdir <temp-outside-repo>\n"
            "  python tools/shader_ab.py compare --baseline-log base.log "
            "--candidate-log cand.log [--json] [--visual-ok]\n"
            "  python tools/shader_ab.py plan --hash <guesthash>\n"
            "  python tools/shader_ab.py --selftest\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="list shaders/*.spv pairs with SHA-256")
    p_list.add_argument("--json", action="store_true", help="machine-readable output")
    p_list.set_defaults(func=cmd_list)

    p_validate = sub.add_parser(
        "validate", help="shallow SPIR-V header/entry-point check + meta summary"
    )
    p_validate.add_argument("--spv", required=True, help="candidate .spv file")
    p_validate.add_argument("--meta", required=True, help="candidate .meta file")
    p_validate.set_defaults(func=cmd_validate)

    p_prepare = sub.add_parser(
        "prepare",
        help="create a temp shader-replace dir with the candidate swapped in",
    )
    p_prepare.add_argument("--hash", required=True, help="guest hash (or shorter unique prefix)")
    p_prepare.add_argument(
        "--candidate", required=True, help="candidate .spv file to swap in"
    )
    p_prepare.add_argument(
        "--iface",
        default=None,
        help="interface fingerprint (required when the guest hash has variants)",
    )
    p_prepare.add_argument(
        "--workdir",
        default=None,
        help="empty/new scratch directory outside the repo (default: new system temp dir)",
    )
    p_prepare.add_argument(
        "--meta",
        default=None,
        help="candidate .meta (default: sibling <candidate>.meta, else original .meta)",
    )
    p_prepare.add_argument(
        "--copy",
        action="store_true",
        help="copy files instead of trying symlinks first",
    )
    p_prepare.set_defaults(func=cmd_prepare)

    p_compare = sub.add_parser(
        "compare", help="compare drain-stats metrics and suggest keep/reject"
    )
    p_compare.add_argument("--baseline-log", required=True, help="baseline log file")
    p_compare.add_argument("--candidate-log", required=True, help="candidate log file")
    p_compare.add_argument("--json", action="store_true", help="machine-readable output")
    p_compare.add_argument(
        "--visual-ok",
        nargs="?",
        const="manual visual check marked OK via --visual-ok",
        default=None,
        metavar="NOTE",
        help="declare that the visual check passed (optional note)",
    )
    p_compare.set_defaults(func=cmd_compare)

    p_plan = sub.add_parser(
        "plan", help="print how to run and compare a candidate with a temp replace dir"
    )
    p_plan.add_argument("--hash", required=True, help="guest hash (or shorter unique prefix)")
    p_plan.add_argument(
        "--iface",
        default=None,
        help="interface fingerprint (required when the guest hash has variants)",
    )
    p_plan.add_argument(
        "--workdir",
        default=None,
        help="planned scratch directory outside the repo (default: <temp>)",
    )
    p_plan.set_defaults(func=cmd_plan)

    return parser


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "--selftest":
        if len(argv) > 1:
            print("--selftest takes no other arguments", file=sys.stderr)
            return 2
        return run_selftest()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except ToolError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except BrokenPipeError:
        return 1


if __name__ == "__main__":
    sys.exit(main())
