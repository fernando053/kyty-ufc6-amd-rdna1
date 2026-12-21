#!/usr/bin/env python3
"""Verify UFC6 memory patch JSON entries against a game eboot.bin.

Each memory entry in the patch JSONs has an ``offset`` (RVA) and an ``off``
hex string describing the expected original bytes.  These 01.004 patches use
the first PT_LOAD mapping, so the file offset is::

    file_offset = RVA + 0x4000

Usage:
    python tools/verify-patches.py <game-folder-or-eboot> [options]
    python tools/verify-patches.py --selftest

Exit codes:
    0  all patch files parsed and checked; mismatches are warnings unless
       --strict is given
    1  eboot missing/unreadable, patch JSON parse/IO error, or no patch
       entries found (with --strict, also any mismatch/out-of-range/invalid
       entry)
    2  bad command line (argparse)
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path

# First PT_LOAD mapping used by the 01.004 eboots: RVA 0 maps to file 0x4000.
RVA_TO_FILE_BIAS = 0x4000

# Patch JSON files tracked at the repository root.
DEFAULT_PATCH_NAMES = (
    "portheon-patch.json",
    "ufc6-visual-01.004.json",
    "ufc6-cheats-01.004.json",
    "ufc6-perf-01.004.json",
)


def parse_rva(value):
    """Parse a patch ``offset`` field (hex string such as ``0x3bd5891``)."""
    if isinstance(value, bool):
        raise ValueError("offset must be a hex string or integer")
    if isinstance(value, int):
        if value < 0:
            raise ValueError("offset must be non-negative")
        return value
    if not isinstance(value, str):
        raise ValueError("offset must be a hex string or integer")
    text = value.strip().replace("_", "")
    if not text:
        raise ValueError("empty offset")
    try:
        rva = int(text, 16)
    except ValueError as exc:
        raise ValueError(f"invalid hex offset {value!r}") from exc
    if rva < 0:
        raise ValueError("offset must be non-negative")
    return rva


def parse_hex_bytes(value):
    """Parse an ``off``/``on`` hex string into bytes."""
    if not isinstance(value, str):
        raise ValueError("hex value must be a string")
    text = "".join(value.split()).replace("_", "")
    if text[:2].lower() == "0x":
        text = text[2:]
    if not text:
        raise ValueError("empty hex value")
    if len(text) % 2:
        raise ValueError(f"hex value has odd length ({len(text)} nibbles)")
    try:
        return bytes.fromhex(text)
    except ValueError as exc:
        raise ValueError(f"invalid hex value {value!r}") from exc


def resolve_eboot(target):
    """Resolve a game folder or explicit eboot path to an eboot file path."""
    path = Path(target)
    if path.is_file():
        return path
    if path.is_dir():
        candidates = (
            path / "eboot.bin",
            path / "PPSA23566-app0" / "eboot.bin",
        )
        for candidate in candidates:
            if candidate.is_file():
                return candidate
        raise FileNotFoundError(
            f"eboot.bin not found in {path} "
            "(checked eboot.bin and PPSA23566-app0/eboot.bin)"
        )
    raise FileNotFoundError(f"path not found: {path}")


def load_patch(path):
    """Load and sanity-check a patch JSON file."""
    with open(path, "r", encoding="utf-8-sig") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("top-level JSON value must be an object")
    if not isinstance(data.get("mods"), list):
        raise ValueError("missing or invalid 'mods' list")
    return data


def iter_memory_entries(patch):
    """Yield ``(mod_name, memory_entry)`` for every memory table entry."""
    for mod in patch.get("mods", []):
        if not isinstance(mod, dict):
            continue
        name = mod.get("name")
        if not isinstance(name, str) or not name:
            name = "(unnamed)"
        memory = mod.get("memory")
        if not isinstance(memory, list):
            continue
        for entry in memory:
            yield name, entry


def check_entry(handle, eboot_size, mod_name, entry):
    """Verify one memory entry against an already-open eboot handle."""
    result = {
        "mod": mod_name,
        "status": "invalid",
        "rva": None,
        "file_offset": None,
        "expected": None,
        "actual": None,
        "detail": "",
    }
    if not isinstance(entry, dict):
        result["detail"] = "memory entry is not an object"
        return result
    try:
        rva = parse_rva(entry.get("offset"))
    except ValueError as exc:
        result["detail"] = f"bad offset: {exc}"
        return result
    result["rva"] = rva
    try:
        expected = parse_hex_bytes(entry.get("off"))
    except ValueError as exc:
        result["detail"] = f"bad off hex: {exc}"
        return result
    result["expected"] = expected

    file_offset = rva + RVA_TO_FILE_BIAS
    result["file_offset"] = file_offset
    if file_offset < 0 or file_offset + len(expected) > eboot_size:
        result["status"] = "out_of_range"
        result["detail"] = (
            f"file range 0x{file_offset:x}+{len(expected)} is outside "
            f"eboot ({eboot_size} bytes)"
        )
        return result

    handle.seek(file_offset)
    actual = handle.read(len(expected))
    result["actual"] = actual
    if actual == expected:
        result["status"] = "matched"
    else:
        result["status"] = "mismatched"
        result["detail"] = "byte mismatch"
    return result


def _short_hex(data, verbose=False, limit=24):
    if data is None:
        return "<unreadable>"
    text = data.hex().upper()
    if not verbose and len(data) > limit:
        text = text[: limit * 2] + "..."
    return text


def run_verification(eboot_path, loaded_patches, strict=False, verbose=False, out=None):
    """Check loaded patches against ``eboot_path``.

    Returns ``(exit_code, summary)``.  ``loaded_patches`` is a list of
    ``(label, patch_dict)`` pairs.
    """
    if out is None:
        out = sys.stdout

    summary = {
        "patches": len(loaded_patches),
        "entries": 0,
        "matched": 0,
        "mismatched": 0,
        "out_of_range": 0,
        "invalid": 0,
    }

    try:
        handle = open(eboot_path, "rb")
    except OSError as exc:
        print(f"ERROR: cannot read eboot {eboot_path}: {exc}", file=out)
        return 1, summary

    with handle:
        handle.seek(0, os.SEEK_END)
        eboot_size = handle.tell()
        print(
            f"Verifying {len(loaded_patches)} patch file(s) against {eboot_path} "
            f"({eboot_size} bytes; file offset = RVA + 0x{RVA_TO_FILE_BIAS:x})",
            file=out,
        )

        for label, patch in loaded_patches:
            counts = {
                "matched": 0,
                "mismatched": 0,
                "out_of_range": 0,
                "invalid": 0,
            }
            details = []
            for mod_name, entry in iter_memory_entries(patch):
                result = check_entry(handle, eboot_size, mod_name, entry)
                status = result["status"]
                counts[status] += 1
                summary["entries"] += 1
                summary[status] += 1
                if status == "matched":
                    continue
                rva_text = (
                    f"0x{result['rva']:x}" if result["rva"] is not None else "?"
                )
                file_text = (
                    f"0x{result['file_offset']:x}"
                    if result["file_offset"] is not None
                    else "?"
                )
                if status == "mismatched":
                    details.append(
                        f"  MISMATCH mod [{mod_name}] RVA {rva_text} "
                        f"(file {file_text}): expected "
                        f"{_short_hex(result['expected'], verbose)} got "
                        f"{_short_hex(result['actual'], verbose)}"
                    )
                elif status == "out_of_range":
                    details.append(
                        f"  OUT-OF-RANGE mod [{mod_name}] RVA {rva_text} "
                        f"(file {file_text}): {result['detail']}"
                    )
                else:
                    details.append(
                        f"  INVALID mod [{mod_name}]: {result['detail']}"
                    )

            total = sum(counts.values())
            print(
                f"{label}: {total} entries, {counts['matched']} matched, "
                f"{counts['mismatched']} mismatched, "
                f"{counts['out_of_range']} out-of-range, "
                f"{counts['invalid']} invalid",
                file=out,
            )
            for line in details:
                print(line, file=out)

    print(
        f"Summary: {summary['patches']} patch file(s), {summary['entries']} entries: "
        f"{summary['matched']} matched, {summary['mismatched']} mismatched, "
        f"{summary['out_of_range']} out-of-range, {summary['invalid']} invalid",
        file=out,
    )

    exit_code = 0
    if summary["entries"] == 0:
        print("ERROR: no patch memory entries found", file=out)
        exit_code = 1
    elif strict and (
        summary["mismatched"] or summary["out_of_range"] or summary["invalid"]
    ):
        print(
            "FAILED: strict mode requires every entry to match the eboot",
            file=out,
        )
        exit_code = 1
    elif summary["mismatched"] or summary["out_of_range"] or summary["invalid"]:
        print(
            "WARNING: non-matching entries found "
            "(non-strict mode; pass --strict to fail)",
            file=out,
        )
    return exit_code, summary


def _default_patch_roots():
    script_root = Path(__file__).resolve().parent.parent
    roots = [script_root]
    try:
        cwd = Path.cwd()
        if cwd.resolve() != script_root:
            roots.append(cwd)
    except OSError:
        pass
    return roots


def find_default_patches():
    """Find the default patch JSON files in the repo root or cwd."""
    found = []
    seen = set()
    roots = _default_patch_roots()
    for name in DEFAULT_PATCH_NAMES:
        for root in roots:
            candidate = root / name
            if candidate.is_file():
                key = str(candidate.resolve())
                if key not in seen:
                    seen.add(key)
                    found.append(candidate)
                break
    return found


def build_parser():
    parser = argparse.ArgumentParser(
        prog="verify-patches.py",
        description=(
            "Verify patch JSON memory entries against a UFC6 eboot.bin. "
            "RVA offsets are mapped to file offsets with the fixed bias "
            f"0x{RVA_TO_FILE_BIAS:x} (file = RVA + 0x{RVA_TO_FILE_BIAS:x})."
        ),
    )
    parser.add_argument(
        "target",
        nargs="?",
        metavar="GAME_FOLDER_OR_EBOOT",
        help=(
            "game folder containing eboot.bin (or PPSA23566-app0/eboot.bin) "
            "or path to eboot.bin"
        ),
    )
    parser.add_argument(
        "--patch",
        action="append",
        metavar="FILE",
        help=(
            "patch JSON file to verify (repeatable; default: "
            + ", ".join(DEFAULT_PATCH_NAMES)
            + ")"
        ),
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help=(
            "exit nonzero if any entry mismatches or cannot be checked "
            "(default: treat non-matching entries as warnings)"
        ),
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="show full expected/actual hex bytes for mismatches",
    )
    parser.add_argument(
        "--selftest",
        action="store_true",
        help="run self-test with a temporary fake eboot and patches, then exit",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.selftest:
        return run_selftest()

    if not args.target:
        parser.error("GAME_FOLDER_OR_EBOOT is required unless --selftest is used")

    try:
        eboot_path = resolve_eboot(args.target)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.patch:
        patch_paths = [Path(p) for p in args.patch]
    else:
        patch_paths = find_default_patches()
        if not patch_paths:
            names = ", ".join(DEFAULT_PATCH_NAMES)
            print(
                f"ERROR: no patch files found (looked for {names} in the "
                "repository root and current directory)",
                file=sys.stderr,
            )
            return 1

    loaded = []
    had_error = False
    for path in patch_paths:
        try:
            patch = load_patch(path)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            print(f"ERROR: failed to parse patch {path}: {exc}", file=sys.stderr)
            had_error = True
            continue
        loaded.append((path.name, patch))

    if had_error:
        return 1
    if not loaded:
        print("ERROR: no patch files could be loaded", file=sys.stderr)
        return 1

    exit_code, _summary = run_verification(
        eboot_path,
        loaded,
        strict=args.strict,
        verbose=args.verbose,
    )
    return exit_code


def _quiet_main(argv):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(
        io.StringIO()
    ):
        return main(argv)


def run_selftest():
    """Exercise parsing/mapping/summary logic with a fake temporary eboot."""
    with tempfile.TemporaryDirectory(prefix="verify-patches-") as tmp:
        root = Path(tmp)
        eboot = root / "eboot.bin"

        data = bytearray(0x20000)
        data[:4] = b"\x7fELF"
        good_rva = 0x12340
        good_off = bytes.fromhex("DEADBEEF00112233")
        good_file_offset = good_rva + RVA_TO_FILE_BIAS
        assert good_file_offset + len(good_off) <= len(data)
        data[good_file_offset : good_file_offset + len(good_off)] = good_off
        eboot.write_bytes(data)

        mixed_patch = {
            "name": "fake",
            "mods": [
                {
                    "name": "good",
                    "memory": [
                        {"offset": "0x12340", "off": "deadbeef00112233", "on": "00"}
                    ],
                },
                {
                    "name": "bad",
                    "memory": [
                        {"offset": "0x12340", "off": "cafebabe00112233", "on": "00"}
                    ],
                },
                {
                    "name": "past-end",
                    "memory": [{"offset": "0x1ffff", "off": "00", "on": "00"}],
                },
                {
                    "name": "invalid-rva",
                    "memory": [{"offset": "not-hex", "off": "00", "on": "00"}],
                },
                {
                    "name": "invalid-off",
                    "memory": [{"offset": "0x12340", "off": "xyz", "on": "00"}],
                },
            ],
        }
        clean_patch = {
            "mods": [
                {
                    "name": "clean",
                    "memory": [
                        {"offset": "0x12340", "off": "DEADBEEF00112233", "on": "00"}
                    ],
                }
            ]
        }

        mixed_path = root / "fake-patch.json"
        # utf-8-sig exercises BOM tolerance in load_patch.
        mixed_path.write_text(json.dumps(mixed_patch), encoding="utf-8-sig")
        loaded_mixed = [(mixed_path.name, load_patch(mixed_path))]

        code, summary = run_verification(
            eboot, loaded_mixed, strict=False, out=io.StringIO()
        )
        assert code == 0, code
        assert summary["entries"] == 5, summary
        assert summary["matched"] == 1, summary
        assert summary["mismatched"] == 1, summary
        assert summary["out_of_range"] == 1, summary
        assert summary["invalid"] == 2, summary

        code, _ = run_verification(
            eboot, loaded_mixed, strict=True, out=io.StringIO()
        )
        assert code == 1, "strict mode should fail on mismatches"

        clean_path = root / "clean-patch.json"
        clean_path.write_text(json.dumps(clean_patch), encoding="utf-8")
        loaded_clean = [(clean_path.name, load_patch(clean_path))]
        code, summary = run_verification(
            eboot, loaded_clean, strict=True, out=io.StringIO()
        )
        assert code == 0, code
        assert summary["matched"] == 1, summary

        # Directory resolution and error paths.
        assert resolve_eboot(root) == eboot
        try:
            resolve_eboot(root / "does-not-exist")
        except FileNotFoundError:
            pass
        else:
            raise AssertionError("missing path should raise FileNotFoundError")

        bad_json = root / "bad.json"
        bad_json.write_text("{not json", encoding="utf-8")
        try:
            load_patch(bad_json)
        except json.JSONDecodeError:
            pass
        else:
            raise AssertionError("malformed JSON should raise")

        empty_patch = root / "empty.json"
        empty_patch.write_text(json.dumps({"mods": []}), encoding="utf-8")

        assert _quiet_main([str(root / "missing-eboot.bin")]) == 1
        assert _quiet_main(["--patch", str(root / "missing.json"), str(eboot)]) == 1
        assert _quiet_main(["--patch", str(bad_json), str(eboot)]) == 1
        assert _quiet_main(["--patch", str(empty_patch), str(eboot)]) == 1
        assert _quiet_main(["--patch", str(mixed_path), str(eboot)]) == 0
        assert _quiet_main(["--patch", str(mixed_path), "--strict", str(eboot)]) == 1
        assert (
            _quiet_main(
                ["--patch", str(clean_path), "--strict", str(eboot)]
            )
            == 0
        )

    print("selftest ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
