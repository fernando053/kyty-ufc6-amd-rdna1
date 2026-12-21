#!/usr/bin/env python3
"""Port UFC6 memory patch JSON entries to a different game update eboot.bin.

The 01.004 patch JSONs describe each memory edit with an ``offset`` (RVA),
an ``off`` hex string (expected original bytes) and an ``on`` hex string
(replacement bytes).  For the 01.004 eboots the first PT_LOAD maps RVA 0 to
file offset 0x4000, so::

    file_offset = RVA + 0x4000
    RVA         = file_offset - 0x4000

This tool searches a target eboot for each ``off`` byte pattern instead of
trusting the old RVA.  That makes patches survive code movement between game
updates.  A unique match gets a new RVA/file offset; ambiguous matches can be
disambiguated with neighboring context bytes taken from the source eboot
(``--source-eboot`` + ``--context N``, default 8 bytes before and after).

Usage:
    python tools/port_patches.py port --patch JSON --target-eboot FILE \
        [--source-eboot FILE] [--context N] [--out JSON] [--report JSON] \
        [--strict]
    python tools/port_patches.py validate --patch JSON --eboot FILE \
        [--report JSON] [--strict]
    python tools/port_patches.py --selftest

Exit codes:
    0  port/validate completed (non-strict mode allows unresolved entries)
    1  unreadable/malformed input, no patch memory entries, output write
       error, or --strict found unresolved/mismatched entries
    2  bad command line (argparse)

Output is sanitized: reports and console errors only mention input basenames,
never absolute host paths.  The JSON report is printed to stdout (or written
with --report); the ported patch JSON is only written when --out is given.
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import io
import json
import mmap
import os
import sys
import tempfile
from pathlib import Path

# First PT_LOAD mapping used by the 01.004 eboots: RVA 0 maps to file 0x4000.
RVA_TO_FILE_BIAS = 0x4000

DEFAULT_CONTEXT_BYTES = 8
DEFAULT_MAX_CANDIDATES = 16

PORT_STATUSES = (
    "unique",
    "ambiguous",
    "not_found",
    "context_mismatch",
    "source_mismatch",
    "out_of_range",
    "invalid",
)

VALIDATE_STATUSES = ("matched", "mismatched", "out_of_range", "invalid")


# ---------------------------------------------------------------------------
# Parsing and small helpers
# ---------------------------------------------------------------------------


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


def safe_label(value):
    """Return a sanitized basename for display/report output."""
    try:
        raw = str(value).strip()
        if not raw:
            return "<input>"
        text = os.path.basename(os.path.normpath(raw))
    except (TypeError, ValueError):
        text = ""
    if text in ("", ".", os.sep):
        return "<input>"
    return text


def same_path(left, right):
    """Case-aware path comparison without requiring the paths to exist."""
    try:
        a = os.path.normcase(str(Path(left).resolve()))
        b = os.path.normcase(str(Path(right).resolve()))
    except OSError:
        return False
    return a == b


def format_offset_like(original, rva):
    """Format a new RVA using the original offset's style (0x/case/width)."""
    if isinstance(original, bool) or not isinstance(original, (str, int)):
        return f"0x{rva:x}"
    if isinstance(original, int):
        # Preserve integer offsets as integers for schema compatibility.
        return rva
    text = original.strip()
    prefix = ""
    body = text
    if text[:2].lower() == "0x":
        prefix = text[:2]
        body = text[2:]
    body_clean = body.replace("_", "")
    width = len(body_clean)
    upper = any(ch in "ABCDEF" for ch in body_clean)
    if not width:
        digits = format(rva, "X" if upper else "x")
    elif upper:
        digits = format(rva, f"0{width}X")
    else:
        digits = format(rva, f"0{width}x")
    return f"{prefix}{digits}"


def resolve_eboot(target):
    """Resolve a game folder or explicit eboot path to an eboot file path."""
    path = Path(target)
    if path.is_file():
        return path
    if path.is_dir():
        for candidate in (
            path / "eboot.bin",
            path / "PPSA23566-app0" / "eboot.bin",
        ):
            if candidate.is_file():
                return candidate
        raise FileNotFoundError(
            f"eboot.bin not found in {safe_label(path)} "
            "(checked eboot.bin and PPSA23566-app0/eboot.bin)"
        )
    raise FileNotFoundError(f"path not found: {safe_label(path)}")


def load_patch(path):
    """Load and sanity-check a patch JSON file."""
    with open(path, "r", encoding="utf-8-sig") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("top-level JSON value must be an object")
    if not isinstance(data.get("mods"), list):
        raise ValueError("missing or invalid 'mods' list")
    return data


def mod_display_name(mod):
    name = mod.get("name") if isinstance(mod, dict) else None
    if not isinstance(name, str) or not name:
        return "(unnamed)"
    return name


@contextlib.contextmanager
def open_readonly_view(path):
    """Open a read-only bytes/mmap view of an eboot (sanitized errors)."""
    label = safe_label(path)
    try:
        handle = open(path, "rb")
    except OSError as exc:
        raise OSError(
            f"cannot read {label}: {exc.strerror or 'I/O error'}"
        ) from exc
    try:
        size = os.fstat(handle.fileno()).st_size
        if size == 0:
            yield b""
            return
        mapping = mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ)
        try:
            yield mapping
        finally:
            mapping.close()
    finally:
        handle.close()


def write_json_file(path, data):
    """Write JSON atomically enough for CLI use, with sanitized errors."""
    label = safe_label(path)
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    try:
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    except OSError as exc:
        raise OSError(
            f"cannot write {label}: {exc.strerror or 'I/O error'}"
        ) from exc


def emit_report(report, report_path=None, stream=None):
    if stream is None:
        stream = sys.stdout
    if report_path:
        write_json_file(report_path, report)
    else:
        print(json.dumps(report, indent=2, ensure_ascii=False), file=stream)


# ---------------------------------------------------------------------------
# Pattern search and candidate resolution
# ---------------------------------------------------------------------------


def scan_pattern(data, pattern, max_candidates, prefix=None, suffix=None):
    """Find every occurrence of ``pattern`` in ``data``.

    Matches before RVA_TO_FILE_BIAS cannot be mapped to an RVA and are counted
    separately.  Only the first ``max_candidates`` samples are retained, but
    total/context counts cover the whole eboot.
    """
    size = len(data)
    plen = len(pattern)
    context_active = prefix is not None or suffix is not None
    prefix = prefix or b""
    suffix = suffix or b""
    total_mapped = 0
    unmapped = 0
    context_matches = 0
    all_samples = []
    context_samples = []
    pos = 0
    find = data.find
    while True:
        idx = find(pattern, pos)
        if idx < 0:
            break
        if idx < RVA_TO_FILE_BIAS:
            unmapped += 1
        else:
            total_mapped += 1
            context_match = None
            if context_active:
                context_match = False
                if (
                    idx >= len(prefix)
                    and idx + plen + len(suffix) <= size
                    and (
                        not prefix or bytes(data[idx - len(prefix) : idx]) == prefix
                    )
                    and (
                        not suffix
                        or bytes(data[idx + plen : idx + plen + len(suffix)]) == suffix
                    )
                ):
                    context_match = True
                if context_match:
                    context_matches += 1
                    if len(context_samples) < max_candidates:
                        context_samples.append((idx, True))
            if len(all_samples) < max_candidates:
                all_samples.append((idx, context_match))
        pos = idx + 1
    return {
        "total": total_mapped,
        "unmapped": unmapped,
        "context_matches": context_matches if context_active else None,
        "all_samples": all_samples,
        "context_samples": context_samples,
        "context_active": context_active,
    }


def build_candidate(
    data,
    file_offset,
    pattern,
    original_offset,
    context_active,
    prefix=None,
    suffix=None,
    context_match=None,
):
    """Build a report candidate dict and validate its bytes in the target."""
    plen = len(pattern)
    size = len(data)
    rva = file_offset - RVA_TO_FILE_BIAS
    valid = (
        file_offset >= RVA_TO_FILE_BIAS
        and file_offset + plen <= size
        and bytes(data[file_offset : file_offset + plen]) == pattern
    )
    cm = context_match
    if cm is None and context_active:
        prefix = prefix or b""
        suffix = suffix or b""
        cm = (
            file_offset >= len(prefix)
            and file_offset + plen + len(suffix) <= size
            and (not prefix or bytes(data[file_offset - len(prefix) : file_offset]) == prefix)
            and (
                not suffix
                or bytes(data[file_offset + plen : file_offset + plen + len(suffix)]) == suffix
            )
        )
    return {
        "file_offset": file_offset,
        "file_offset_hex": f"0x{file_offset:x}",
        "rva": rva if rva >= 0 else None,
        "rva_hex": f"0x{rva:x}" if rva >= 0 else None,
        "offset": format_offset_like(original_offset, rva) if rva >= 0 else None,
        "bytes_valid": bool(valid),
        "context_match": cm,
    }


def resolve_port_entry(
    target_data,
    source_data,
    mod_name,
    mod_index,
    entry_index,
    entry,
    context_bytes,
    max_candidates,
    context_enabled,
):
    """Resolve one patch memory entry against the target eboot."""
    report = {
        "mod": mod_name,
        "mod_index": mod_index,
        "entry_index": entry_index,
        "status": "invalid",
        "source_offset": None,
        "source_rva": None,
        "source_file_offset": None,
        "pattern_bytes": None,
        "resolved_by": None,
        "context_applied": False,
        "match_count": 0,
        "unmapped_match_count": 0,
        "context_match_count": None,
        "candidate": None,
        "candidates": [],
        "ported_offset": None,
        "detail": "",
    }
    if not isinstance(entry, dict):
        report["detail"] = "memory entry is not an object"
        return report

    raw_offset = entry.get("offset")
    if isinstance(raw_offset, (str, int)) and not isinstance(raw_offset, bool):
        report["source_offset"] = raw_offset
    try:
        source_rva = parse_rva(raw_offset)
    except ValueError as exc:
        report["detail"] = f"bad offset: {exc}"
        return report
    report["source_rva"] = source_rva
    source_file_offset = source_rva + RVA_TO_FILE_BIAS
    report["source_file_offset"] = source_file_offset

    try:
        pattern = parse_hex_bytes(entry.get("off"))
    except ValueError as exc:
        report["detail"] = f"bad off hex: {exc}"
        return report
    report["pattern_bytes"] = len(pattern)

    # Optional source context extraction/validation.
    prefix = None
    suffix = None
    context_active = False
    source_error_status = None
    source_error_detail = ""
    if context_enabled and source_data is not None:
        source_size = len(source_data)
        if source_file_offset < 0 or source_file_offset + len(pattern) > source_size:
            source_error_status = "out_of_range"
            source_error_detail = (
                f"source range 0x{source_file_offset:x}+{len(pattern)} is outside "
                f"source eboot ({source_size} bytes)"
            )
        else:
            source_actual = bytes(
                source_data[source_file_offset : source_file_offset + len(pattern)]
            )
            if source_actual != pattern:
                source_error_status = "source_mismatch"
                source_error_detail = (
                    "source eboot bytes at mapped source offset do not match entry off"
                )
            else:
                context_active = True
                prefix = bytes(
                    source_data[
                        max(0, source_file_offset - context_bytes) : source_file_offset
                    ]
                )
                suffix_end = min(
                    source_size, source_file_offset + len(pattern) + context_bytes
                )
                suffix = bytes(
                    source_data[source_file_offset + len(pattern) : suffix_end]
                )
    report["context_applied"] = context_active

    scan = scan_pattern(
        target_data,
        pattern,
        max_candidates,
        prefix if context_active else None,
        suffix if context_active else None,
    )
    report["match_count"] = scan["total"]
    report["unmapped_match_count"] = scan["unmapped"]
    report["context_match_count"] = scan["context_matches"] if context_active else None

    def make_candidate(idx, cm):
        return build_candidate(
            target_data,
            idx,
            pattern,
            raw_offset,
            context_active,
            prefix,
            suffix,
            cm,
        )

    if context_active and scan["context_samples"]:
        sample_pairs = scan["context_samples"]
    else:
        sample_pairs = scan["all_samples"]
    candidates = [make_candidate(idx, cm) for idx, cm in sample_pairs]
    report["candidates"] = candidates

    status = "invalid"
    detail = ""
    resolved_by = None
    chosen = None

    if source_error_status:
        status = source_error_status
        detail = source_error_detail
        if scan["total"] == 0:
            detail += "; off pattern not found in target eboot"
        elif scan["total"] == 1:
            detail += (
                "; off pattern occurs once in target eboot but source context "
                "is required before porting"
            )
        else:
            detail += f"; off pattern occurs {scan['total']} times in target eboot"
    elif scan["total"] == 0:
        status = "not_found"
        detail = "off pattern not found in target eboot"
        if scan["unmapped"]:
            detail += (
                f" ({scan['unmapped']} match(es) before first PT_LOAD bias "
                f"0x{RVA_TO_FILE_BIAS:x} ignored)"
            )
    elif not context_active and scan["total"] == 1:
        status = "unique"
        resolved_by = "pattern"
        chosen = candidates[0] if candidates else make_candidate(
            scan["all_samples"][0][0], None
        )
        detail = "unique off pattern match"
        if scan["unmapped"]:
            detail += (
                f" ({scan['unmapped']} match(es) before first PT_LOAD bias "
                f"0x{RVA_TO_FILE_BIAS:x} ignored)"
            )
    elif context_active:
        cm_count = scan["context_matches"] or 0
        if cm_count == 1:
            status = "unique"
            resolved_by = "context"
            chosen = candidates[0]
            detail = (
                f"disambiguated to a single match with {context_bytes}-byte "
                "source context"
            )
            if scan["total"] > 1:
                detail = f"off pattern occurred {scan['total']} times; " + detail
        elif cm_count == 0:
            status = "context_mismatch"
            detail = (
                f"off pattern found {scan['total']} time(s) but none matched "
                f"{context_bytes}-byte source context"
            )
        else:
            status = "ambiguous"
            detail = (
                f"{cm_count} candidate(s) matched {context_bytes}-byte source "
                "context (need exactly one)"
            )
    else:
        status = "ambiguous"
        detail = (
            f"off pattern matched {scan['total']} locations; pass --source-eboot "
            "(with --context N) to disambiguate"
        )

    if status == "unique" and chosen is not None and not chosen.get("bytes_valid"):
        status = "invalid"
        resolved_by = None
        chosen = None
        detail = "candidate bytes failed target validation"

    report["status"] = status
    report["detail"] = detail
    report["resolved_by"] = resolved_by
    report["candidate"] = chosen
    if chosen is not None and chosen.get("rva") is not None:
        report["ported_offset"] = format_offset_like(raw_offset, chosen["rva"])
    return report


# ---------------------------------------------------------------------------
# Port command
# ---------------------------------------------------------------------------


def build_port_result(
    patch,
    target_data,
    source_data,
    patch_label,
    target_label,
    source_label,
    context_bytes,
    max_candidates,
    context_requested,
    strict,
):
    context_enabled = source_data is not None and context_bytes > 0
    entries = []
    mod_reports = []
    ported_mods = []

    for mod_index, mod in enumerate(patch.get("mods", [])):
        if not isinstance(mod, dict):
            continue
        name = mod_display_name(mod)
        memory = mod.get("memory")
        if not isinstance(memory, list) or not memory:
            ported_mods.append(copy.deepcopy(mod))
            mod_reports.append(
                {
                    "index": mod_index,
                    "name": name,
                    "status": "ported",
                    "entries": 0,
                    "unique": 0,
                    "reason": "no memory entries",
                }
            )
            continue
        mod_entry_reports = []
        for entry_index, entry in enumerate(memory):
            entry_report = resolve_port_entry(
                target_data,
                source_data,
                name,
                mod_index,
                entry_index,
                entry,
                context_bytes,
                max_candidates,
                context_enabled,
            )
            entries.append(entry_report)
            mod_entry_reports.append(entry_report)
        unique_count = sum(
            1 for item in mod_entry_reports if item["status"] == "unique"
        )
        if unique_count == len(mod_entry_reports):
            mod_copy = copy.deepcopy(mod)
            for item in mod_entry_reports:
                memory_entry = mod_copy["memory"][item["entry_index"]]
                if isinstance(memory_entry, dict):
                    memory_entry["offset"] = item["ported_offset"]
            ported_mods.append(mod_copy)
            mod_reports.append(
                {
                    "index": mod_index,
                    "name": name,
                    "status": "ported",
                    "entries": len(mod_entry_reports),
                    "unique": unique_count,
                    "reason": "",
                }
            )
        else:
            unresolved = len(mod_entry_reports) - unique_count
            mod_reports.append(
                {
                    "index": mod_index,
                    "name": name,
                    "status": "omitted",
                    "entries": len(mod_entry_reports),
                    "unique": unique_count,
                    "reason": (
                        f"{unresolved} unresolved memory entry(ies); mod omitted "
                        "from ported patch"
                    ),
                }
            )

    counts = {status: 0 for status in PORT_STATUSES}
    for item in entries:
        counts[item["status"]] += 1
    counts["entries"] = len(entries)
    counts["resolved"] = counts["unique"]
    counts["unresolved"] = len(entries) - counts["unique"]
    counts["mods"] = len(mod_reports)
    counts["ported_mods"] = sum(
        1 for item in mod_reports if item["status"] == "ported"
    )
    counts["omitted_mods"] = sum(
        1 for item in mod_reports if item["status"] == "omitted"
    )

    if not entries:
        overall = "failed"
    elif counts["unresolved"] == 0:
        overall = "ok"
    elif counts["unique"] > 0:
        overall = "partial"
    else:
        overall = "unresolved"

    report = {
        "tool": "port_patches.py",
        "mode": "port",
        "status": overall,
        "strict": bool(strict),
        "patch": patch_label,
        "target_eboot": target_label,
        "source_eboot": source_label,
        "rva_to_file_bias": RVA_TO_FILE_BIAS,
        "context_requested": context_requested,
        "context_bytes": context_bytes if context_enabled else 0,
        "max_candidates": max_candidates,
        "counts": counts,
        "mods": mod_reports,
        "entries": entries,
    }

    ported_patch = copy.deepcopy(patch)
    ported_patch["mods"] = ported_mods
    return report, ported_patch


def cmd_port(args):
    target_path = None
    source_path = None
    try:
        target_path = resolve_eboot(args.target_eboot)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    if args.source_eboot:
        try:
            source_path = resolve_eboot(args.source_eboot)
        except FileNotFoundError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1

    patch_path = Path(args.patch)
    try:
        patch = load_patch(patch_path)
    except OSError as exc:
        print(
            f"ERROR: failed to read patch {safe_label(patch_path)}: "
            f"{exc.strerror or 'I/O error'}",
            file=sys.stderr,
        )
        return 1
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        print(
            f"ERROR: failed to parse patch {safe_label(patch_path)}: {exc}",
            file=sys.stderr,
        )
        return 1

    # Never let an output overwrite an input file.
    inputs = [(patch_path, "patch"), (target_path, "target eboot")]
    if source_path is not None:
        inputs.append((source_path, "source eboot"))
    for output_path, kind in ((args.out, "--out"), (args.report, "--report")):
        if not output_path:
            continue
        for input_path, input_kind in inputs:
            if same_path(output_path, input_path):
                print(
                    f"ERROR: refusing to overwrite input {input_kind} with {kind}",
                    file=sys.stderr,
                )
                return 1
    if args.out and args.report and same_path(args.out, args.report):
        print("ERROR: --out and --report must be different files", file=sys.stderr)
        return 1

    patch_label = safe_label(patch_path)
    target_label = safe_label(target_path)
    source_label = safe_label(source_path) if source_path is not None else None

    try:
        with contextlib.ExitStack() as stack:
            target_data = stack.enter_context(open_readonly_view(target_path))
            source_data = None
            if source_path is not None:
                source_data = stack.enter_context(open_readonly_view(source_path))
            report, ported_patch = build_port_result(
                patch,
                target_data,
                source_data,
                patch_label,
                target_label,
                source_label,
                args.context,
                args.max_candidates,
                args.context,
                args.strict,
            )
    except OSError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if report["counts"]["entries"] == 0:
        print("ERROR: no patch memory entries found", file=sys.stderr)
        return 1

    if args.out:
        try:
            write_json_file(args.out, ported_patch)
        except OSError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
    try:
        emit_report(report, args.report)
    except OSError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.strict and report["counts"]["unresolved"] > 0:
        return 1
    return 0


# ---------------------------------------------------------------------------
# Validate command
# ---------------------------------------------------------------------------


def check_validate_entry(
    eboot_data, eboot_size, mod_name, mod_index, entry_index, entry
):
    report = {
        "mod": mod_name,
        "mod_index": mod_index,
        "entry_index": entry_index,
        "status": "invalid",
        "rva": None,
        "rva_hex": None,
        "file_offset": None,
        "file_offset_hex": None,
        "expected": None,
        "actual": None,
        "detail": "",
    }
    if not isinstance(entry, dict):
        report["detail"] = "memory entry is not an object"
        return report
    try:
        rva = parse_rva(entry.get("offset"))
    except ValueError as exc:
        report["detail"] = f"bad offset: {exc}"
        return report
    report["rva"] = rva
    report["rva_hex"] = f"0x{rva:x}"
    try:
        expected = parse_hex_bytes(entry.get("off"))
    except ValueError as exc:
        report["detail"] = f"bad off hex: {exc}"
        return report
    report["expected"] = expected.hex().upper()

    file_offset = rva + RVA_TO_FILE_BIAS
    report["file_offset"] = file_offset
    report["file_offset_hex"] = f"0x{file_offset:x}"
    if file_offset < 0 or file_offset + len(expected) > eboot_size:
        report["status"] = "out_of_range"
        report["detail"] = (
            f"file range 0x{file_offset:x}+{len(expected)} is outside "
            f"eboot ({eboot_size} bytes)"
        )
        return report

    actual = bytes(eboot_data[file_offset : file_offset + len(expected)])
    report["actual"] = actual.hex().upper()
    if actual == expected:
        report["status"] = "matched"
    else:
        report["status"] = "mismatched"
        report["detail"] = "byte mismatch"
    return report


def build_validate_result(patch, eboot_data, patch_label, eboot_label, strict):
    eboot_size = len(eboot_data)
    entries = []
    for mod_index, mod in enumerate(patch.get("mods", [])):
        if not isinstance(mod, dict):
            continue
        name = mod_display_name(mod)
        memory = mod.get("memory")
        if not isinstance(memory, list):
            continue
        for entry_index, entry in enumerate(memory):
            entries.append(
                check_validate_entry(
                    eboot_data,
                    eboot_size,
                    name,
                    mod_index,
                    entry_index,
                    entry,
                )
            )

    counts = {status: 0 for status in VALIDATE_STATUSES}
    for item in entries:
        counts[item["status"]] += 1
    counts["entries"] = len(entries)
    if not entries:
        overall = "failed"
    elif counts["matched"] == len(entries):
        overall = "ok"
    else:
        overall = "failed"

    report = {
        "tool": "port_patches.py",
        "mode": "validate",
        "status": overall,
        "strict": bool(strict),
        "patch": patch_label,
        "eboot": eboot_label,
        "rva_to_file_bias": RVA_TO_FILE_BIAS,
        "counts": counts,
        "entries": entries,
    }
    return report


def cmd_validate(args):
    try:
        eboot_path = resolve_eboot(args.eboot)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    patch_path = Path(args.patch)
    try:
        patch = load_patch(patch_path)
    except OSError as exc:
        print(
            f"ERROR: failed to read patch {safe_label(patch_path)}: "
            f"{exc.strerror or 'I/O error'}",
            file=sys.stderr,
        )
        return 1
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        print(
            f"ERROR: failed to parse patch {safe_label(patch_path)}: {exc}",
            file=sys.stderr,
        )
        return 1

    for input_path, input_kind in (
        (patch_path, "patch"),
        (eboot_path, "eboot"),
    ):
        if args.report and same_path(args.report, input_path):
            print(
                f"ERROR: refusing to overwrite input {input_kind} with --report",
                file=sys.stderr,
            )
            return 1

    try:
        with open_readonly_view(eboot_path) as eboot_data:
            report = build_validate_result(
                patch,
                eboot_data,
                safe_label(patch_path),
                safe_label(eboot_path),
                args.strict,
            )
    except OSError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if report["counts"]["entries"] == 0:
        print("ERROR: no patch memory entries found", file=sys.stderr)
        return 1

    try:
        emit_report(report, args.report)
    except OSError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    counts = report["counts"]
    if args.strict and (
        counts["mismatched"] or counts["out_of_range"] or counts["invalid"]
    ):
        return 1
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _nonnegative_int(value):
    try:
        number = int(value, 0)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer: {value!r}") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must be >= 0")
    return number


def _positive_int(value):
    number = _nonnegative_int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("value must be >= 1")
    return number


def build_parser():
    parser = argparse.ArgumentParser(
        prog="port_patches.py",
        description=(
            "Port UFC6 memory patch JSON entries to another game update "
            "eboot.bin by searching each off byte pattern in the target. "
            f"RVA offsets use the 01.004 first PT_LOAD bias: "
            f"file_offset = RVA + 0x{RVA_TO_FILE_BIAS:x}."
        ),
    )
    parser.add_argument(
        "--selftest",
        action="store_true",
        help="run self-test with temporary synthetic eboots/patches, then exit",
    )
    subparsers = parser.add_subparsers(dest="command")

    port = subparsers.add_parser(
        "port",
        help="port a patch JSON to a target eboot",
        description=(
            "Search the target eboot for each memory entry's off pattern and "
            "write a JSON report (stdout or --report). With --out, write a "
            "ported patch containing only mods whose entries all resolved."
        ),
    )
    port.add_argument("--patch", required=True, metavar="JSON", help="source patch JSON")
    port.add_argument(
        "--target-eboot",
        required=True,
        metavar="FILE",
        help="target eboot.bin (or game folder containing it)",
    )
    port.add_argument(
        "--source-eboot",
        metavar="FILE",
        help=(
            "source eboot.bin matching the patch; supplies neighbor context "
            "bytes to validate/disambiguate matches"
        ),
    )
    port.add_argument(
        "--context",
        type=_nonnegative_int,
        default=DEFAULT_CONTEXT_BYTES,
        metavar="N",
        help=(
            "bytes before/after off to require from the source eboot "
            f"(default: {DEFAULT_CONTEXT_BYTES}; 0 disables context)"
        ),
    )
    port.add_argument(
        "--max-candidates",
        type=_positive_int,
        default=DEFAULT_MAX_CANDIDATES,
        metavar="N",
        help=(
            "maximum candidate locations listed per entry in the report "
            f"(default: {DEFAULT_MAX_CANDIDATES})"
        ),
    )
    port.add_argument(
        "--out",
        metavar="JSON",
        help="write the ported patch JSON (resolved mods only) to this path",
    )
    port.add_argument(
        "--report",
        metavar="JSON",
        help="write the JSON report to this path instead of stdout",
    )
    port.add_argument(
        "--strict",
        action="store_true",
        help="exit nonzero if any entry is unresolved",
    )

    validate = subparsers.add_parser(
        "validate",
        help="validate patch JSON entries against an eboot",
        description=(
            "Verify each memory entry's off bytes at RVA + "
            f"0x{RVA_TO_FILE_BIAS:x} in the given eboot and print a JSON report."
        ),
    )
    validate.add_argument(
        "--patch", required=True, metavar="JSON", help="patch JSON to validate"
    )
    validate.add_argument(
        "--eboot",
        required=True,
        metavar="FILE",
        help="eboot.bin to validate against (or game folder containing it)",
    )
    validate.add_argument(
        "--report",
        metavar="JSON",
        help="write the JSON report to this path instead of stdout",
    )
    validate.add_argument(
        "--strict",
        action="store_true",
        help="exit nonzero if any entry mismatches or cannot be checked",
    )
    return parser


def _run_cli(argv):
    """Run main while capturing stdout/stderr (used by the selftest)."""
    out = io.StringIO()
    err = io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(argv)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 2
    return code, out.getvalue(), err.getvalue()


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.selftest:
        return run_selftest()
    if args.command == "port":
        return cmd_port(args)
    if args.command == "validate":
        return cmd_validate(args)
    parser.error("a command is required (port or validate) unless --selftest is used")
    return 2


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------


def run_selftest():
    """Exercise unique/ambiguous/not-found/context/mismatch/validate paths."""
    assert format_offset_like("0x04A14A45", 0x04B14A45) == "0x04B14A45"
    assert format_offset_like("0x3bd5891", 0x3C00001) == "0x3c00001"
    assert format_offset_like("0x00035156", 0x35156) == "0x00035156"
    assert format_offset_like(0x12340, 0x16340) == 0x16340
    assert safe_label("example/dir/secret/eboot.bin") == "eboot.bin"
    assert safe_label("") == "<input>"

    with tempfile.TemporaryDirectory(prefix="port-patches-selftest-") as tmp:
        root = Path(tmp)
        size = 0x30000
        filler = b"\x5a"
        source_data = bytearray(filler * size)
        target_data = bytearray(filler * size)
        source_data[:4] = b"\x7fELF"
        target_data[:4] = b"\x7fELF"

        def put(buf, file_offset, payload):
            buf[file_offset : file_offset + len(payload)] = payload

        def put_with_context(buf, pattern_offset, pattern, prefix, suffix):
            put(buf, pattern_offset, pattern)
            if prefix:
                put(buf, pattern_offset - len(prefix), prefix)
            if suffix:
                put(buf, pattern_offset + len(pattern), suffix)

        unique_pattern = bytes.fromhex("DEADBEEF00112233")
        ambiguous_pattern = bytes.fromhex("A1B2C3D4")
        not_found_pattern = bytes.fromhex("0011FFEEDDCCBBAA")
        context_pattern = bytes.fromhex("CAFEBABE")
        mismatch_pattern = bytes.fromhex("FEEDFACE")
        source_mismatch_pattern = bytes.fromhex("ABCDEF01")
        context_prefix = bytes.fromhex("0102030405060708")
        context_suffix = bytes.fromhex("1112131415161718")
        other_prefix = bytes.fromhex("A0A1A2A3A4A5A6A7")
        other_suffix = bytes.fromhex("B0B1B2B3B4B5B6B7")
        mismatch_source_prefix = bytes.fromhex("2122232425262728")
        mismatch_source_suffix = bytes.fromhex("3132333435363738")
        mismatch_target_prefix = bytes.fromhex("4142434445464748")
        mismatch_target_suffix = bytes.fromhex("5152535455565758")

        # Source eboot (01.004): placements at RVA + 0x4000.
        # unique: RVA 0x12340 -> file 0x16340.
        put(source_data, 0x12340 + 0x4000, unique_pattern)
        # not-found pattern exists at source, but not in target.
        put(source_data, 0x12000 + 0x4000, not_found_pattern)
        # ambiguous: RVA 0x18000 -> file 0x1C000, plain filler context.
        put(source_data, 0x18000 + 0x4000, ambiguous_pattern)
        # context-disambiguated: RVA 0x1B000 -> file 0x1F000.
        put_with_context(
            source_data,
            0x1B000 + 0x4000,
            context_pattern,
            context_prefix,
            context_suffix,
        )
        # context-mismatch: RVA 0x1C000 -> file 0x20000.
        put_with_context(
            source_data,
            0x1C000 + 0x4000,
            mismatch_pattern,
            mismatch_source_prefix,
            mismatch_source_suffix,
        )
        # source-mismatch: RVA 0x1D000 -> file 0x21000 left as filler,
        # so the source bytes do not match ABCDEF01.

        # Target eboot (new update): same patterns at different RVAs.
        # unique: file 0x1A340 -> RVA 0x16340.
        put(target_data, 0x1A340, unique_pattern)
        # ambiguous: file 0x1C100 and 0x1C200 -> RVA 0x18100 / 0x18200.
        put(target_data, 0x1C100, ambiguous_pattern)
        put(target_data, 0x1C200, ambiguous_pattern)
        # context-disambiguated: two hits; only file 0x1E000 matches source
        # neighbors -> RVA 0x1A000.
        put_with_context(
            target_data,
            0x1D000,
            context_pattern,
            other_prefix,
            other_suffix,
        )
        put_with_context(
            target_data,
            0x1E000,
            context_pattern,
            context_prefix,
            context_suffix,
        )
        # context-mismatch: one hit at file 0x21000 -> RVA 0x1D000, but
        # neighbors differ from source.
        put_with_context(
            target_data,
            0x21000,
            mismatch_pattern,
            mismatch_target_prefix,
            mismatch_target_suffix,
        )
        # source-mismatch: unique in target at file 0x22000 -> RVA 0x1E000.
        put(target_data, 0x22000, source_mismatch_pattern)

        source_path = root / "source-eboot.bin"
        target_path = root / "target-eboot.bin"
        source_path.write_bytes(source_data)
        target_path.write_bytes(target_data)

        port_patch = {
            "name": "Fake Game",
            "id": "FAKE00001",
            "process": "eboot.bin",
            "version": "01.004.000",
            "credits": ["port selftest"],
            "mods": [
                {
                    "name": "unique",
                    "type": "checkbox",
                    "enabled": True,
                    "memory": [
                        {
                            "offset": "0x12340",
                            "off": "DEADBEEF00112233",
                            "on": "EEEEEEEEEEEEEEEE",
                        }
                    ],
                },
                {
                    "name": "ambiguous",
                    "type": "checkbox",
                    "enabled": True,
                    "memory": [
                        {"offset": "0x18000", "off": "A1B2C3D4", "on": "90909090"}
                    ],
                },
                {
                    "name": "context-disambiguated",
                    "type": "checkbox",
                    "enabled": True,
                    "memory": [
                        {"offset": "0x1B000", "off": "CAFEBABE", "on": "90909090"}
                    ],
                },
                {
                    "name": "not-found",
                    "type": "checkbox",
                    "enabled": False,
                    "memory": [
                        {
                            "offset": "0x12000",
                            "off": "0011FFEEDDCCBBAA",
                            "on": "9090909090909090",
                        }
                    ],
                },
                {
                    "name": "context-mismatch",
                    "type": "checkbox",
                    "enabled": True,
                    "memory": [
                        {"offset": "0x1C000", "off": "FEEDFACE", "on": "90909090"}
                    ],
                },
                {
                    "name": "source-mismatch",
                    "type": "checkbox",
                    "enabled": True,
                    "memory": [
                        {"offset": "0x1D000", "off": "ABCDEF01", "on": "90909090"}
                    ],
                },
            ],
        }
        port_patch_path = root / "port-patch.json"
        # utf-8-sig exercises BOM tolerance in load_patch.
        port_patch_path.write_text(
            json.dumps(port_patch), encoding="utf-8-sig"
        )

        # ---- port without source: pattern-only unique/ambiguous/not-found ----
        out_patch = root / "ported.json"
        out_report = root / "report.json"
        code, stdout, stderr = _run_cli(
            [
                "port",
                "--patch",
                str(port_patch_path),
                "--target-eboot",
                str(target_path),
                "--out",
                str(out_patch),
                "--report",
                str(out_report),
            ]
        )
        assert code == 0, (code, stderr)
        assert stdout == "", stdout
        report_text = out_report.read_text(encoding="utf-8")
        assert str(root) not in report_text, "report leaked a host path"
        report = json.loads(report_text)
        assert report["tool"] == "port_patches.py"
        assert report["mode"] == "port"
        assert report["status"] == "partial"
        assert report["patch"] == "port-patch.json"
        assert report["target_eboot"] == "target-eboot.bin"
        assert report["source_eboot"] is None
        assert report["context_bytes"] == 0
        counts = report["counts"]
        assert counts["entries"] == 6, counts
        assert counts["unique"] == 3, counts
        assert counts["ambiguous"] == 2, counts
        assert counts["not_found"] == 1, counts
        assert counts["context_mismatch"] == 0, counts
        assert counts["source_mismatch"] == 0, counts
        assert counts["resolved"] == 3, counts
        assert counts["unresolved"] == 3, counts
        assert counts["mods"] == 6, counts
        assert counts["ported_mods"] == 3, counts
        assert counts["omitted_mods"] == 3, counts
        statuses = {e["mod"]: e["status"] for e in report["entries"]}
        assert statuses == {
            "unique": "unique",
            "ambiguous": "ambiguous",
            "context-disambiguated": "ambiguous",
            "not-found": "not_found",
            "context-mismatch": "unique",
            "source-mismatch": "unique",
        }, statuses

        entries_by_mod = {e["mod"]: e for e in report["entries"]}
        ambiguous_entry = entries_by_mod["ambiguous"]
        assert ambiguous_entry["match_count"] == 2, ambiguous_entry
        assert len(ambiguous_entry["candidates"]) == 2, ambiguous_entry
        assert ambiguous_entry["candidate"] is None
        assert all(c["bytes_valid"] for c in ambiguous_entry["candidates"])
        unique_entry = entries_by_mod["unique"]
        assert unique_entry["resolved_by"] == "pattern"
        assert unique_entry["candidate"]["rva"] == 0x16340
        assert unique_entry["candidate"]["file_offset"] == 0x1A340
        assert unique_entry["candidate"]["bytes_valid"] is True
        assert unique_entry["ported_offset"] == "0x16340"
        not_found_entry = entries_by_mod["not-found"]
        assert not_found_entry["match_count"] == 0
        assert not_found_entry["candidates"] == []

        ported = json.loads(out_patch.read_text(encoding="utf-8"))
        assert ported["name"] == "Fake Game"
        assert ported["id"] == "FAKE00001"
        assert ported["process"] == "eboot.bin"
        assert ported["version"] == "01.004.000"
        assert ported["credits"] == ["port selftest"]
        assert [m["name"] for m in ported["mods"]] == [
            "unique",
            "context-mismatch",
            "source-mismatch",
        ], ported["mods"]
        ported_by_name = {m["name"]: m for m in ported["mods"]}
        unique_mem = ported_by_name["unique"]["memory"][0]
        assert unique_mem["offset"] == "0x16340"
        assert unique_mem["off"] == "DEADBEEF00112233"
        assert unique_mem["on"] == "EEEEEEEEEEEEEEEE"
        assert ported_by_name["unique"]["enabled"] is True
        assert ported_by_name["context-mismatch"]["memory"][0]["offset"] == "0x1D000"
        assert ported_by_name["source-mismatch"]["memory"][0]["offset"] == "0x1E000"

        # Strict mode fails while entries remain unresolved.
        code, stdout, stderr = _run_cli(
            [
                "port",
                "--patch",
                str(port_patch_path),
                "--target-eboot",
                str(target_path),
                "--strict",
            ]
        )
        assert code == 1, (code, stderr)
        assert str(root) not in stdout and str(root) not in stderr
        assert json.loads(stdout)["counts"]["unresolved"] == 3

        # Candidate list is capped while match_count remains exact.
        code, stdout, _ = _run_cli(
            [
                "port",
                "--patch",
                str(port_patch_path),
                "--target-eboot",
                str(target_path),
                "--max-candidates",
                "1",
            ]
        )
        assert code == 0
        capped = json.loads(stdout)
        capped_ambiguous = next(
            e for e in capped["entries"] if e["mod"] == "ambiguous"
        )
        assert capped_ambiguous["match_count"] == 2
        assert len(capped_ambiguous["candidates"]) == 1

        # ---- port with source eboot: context disambiguation ----
        out_patch_ctx = root / "ported-context.json"
        code, stdout, stderr = _run_cli(
            [
                "port",
                "--patch",
                str(port_patch_path),
                "--target-eboot",
                str(target_path),
                "--source-eboot",
                str(source_path),
                "--out",
                str(out_patch_ctx),
            ]
        )
        assert code == 0, (code, stderr)
        report_ctx = json.loads(stdout)
        assert str(root) not in stdout
        assert report_ctx["source_eboot"] == "source-eboot.bin"
        assert report_ctx["context_requested"] == 8
        assert report_ctx["context_bytes"] == 8
        counts_ctx = report_ctx["counts"]
        assert counts_ctx["entries"] == 6, counts_ctx
        assert counts_ctx["unique"] == 2, counts_ctx
        assert counts_ctx["ambiguous"] == 1, counts_ctx
        assert counts_ctx["not_found"] == 1, counts_ctx
        assert counts_ctx["context_mismatch"] == 1, counts_ctx
        assert counts_ctx["source_mismatch"] == 1, counts_ctx
        assert counts_ctx["resolved"] == 2, counts_ctx
        assert counts_ctx["unresolved"] == 4, counts_ctx
        assert counts_ctx["ported_mods"] == 2, counts_ctx
        assert counts_ctx["omitted_mods"] == 4, counts_ctx
        assert report_ctx["status"] == "partial"
        ctx_entries = {e["mod"]: e for e in report_ctx["entries"]}
        assert ctx_entries["unique"]["status"] == "unique"
        assert ctx_entries["unique"]["resolved_by"] == "context"
        assert ctx_entries["unique"]["context_match_count"] == 1
        assert ctx_entries["ambiguous"]["status"] == "ambiguous"
        assert ctx_entries["ambiguous"]["context_match_count"] == 2
        context_entry = ctx_entries["context-disambiguated"]
        assert context_entry["status"] == "unique", context_entry
        assert context_entry["resolved_by"] == "context"
        assert context_entry["match_count"] == 2
        assert context_entry["context_match_count"] == 1
        assert context_entry["candidate"]["rva"] == 0x1A000
        assert context_entry["candidate"]["file_offset"] == 0x1E000
        assert context_entry["candidate"]["context_match"] is True
        assert context_entry["ported_offset"] == "0x1A000"
        assert len(context_entry["candidates"]) == 1
        assert (
            ctx_entries["context-mismatch"]["status"] == "context_mismatch"
        ), ctx_entries["context-mismatch"]
        assert ctx_entries["context-mismatch"]["candidate"] is None
        assert ctx_entries["context-mismatch"]["context_match_count"] == 0
        assert ctx_entries["not-found"]["status"] == "not_found"
        assert ctx_entries["not-found"]["match_count"] == 0
        assert ctx_entries["source-mismatch"]["status"] == "source_mismatch"
        assert ctx_entries["source-mismatch"]["match_count"] == 1
        assert ctx_entries["source-mismatch"]["candidate"] is None

        ported_ctx = json.loads(out_patch_ctx.read_text(encoding="utf-8"))
        assert [m["name"] for m in ported_ctx["mods"]] == [
            "unique",
            "context-disambiguated",
        ], ported_ctx["mods"]
        assert ported_ctx["mods"][0]["memory"][0]["offset"] == "0x16340"
        assert ported_ctx["mods"][1]["memory"][0]["offset"] == "0x1A000"
        assert ported_ctx["name"] == "Fake Game"
        assert ported_ctx["version"] == "01.004.000"

        code, _, _ = _run_cli(
            [
                "port",
                "--patch",
                str(port_patch_path),
                "--target-eboot",
                str(target_path),
                "--source-eboot",
                str(source_path),
                "--strict",
            ]
        )
        assert code == 1, "strict context port should fail on unresolved entries"

        # --context 0 disables context even when --source-eboot is given.
        code, stdout, _ = _run_cli(
            [
                "port",
                "--patch",
                str(port_patch_path),
                "--target-eboot",
                str(target_path),
                "--source-eboot",
                str(source_path),
                "--context",
                "0",
            ]
        )
        assert code == 0
        no_context = json.loads(stdout)
        assert no_context["context_bytes"] == 0
        assert no_context["counts"]["unique"] == 3
        assert no_context["counts"]["ambiguous"] == 2
        assert no_context["counts"]["source_mismatch"] == 0

        # ---- all-unique patch passes --strict and writes a clean patch ----
        clean_port_patch = {
            "name": "Clean Fake",
            "id": "CLEAN0001",
            "process": "eboot.bin",
            "version": "01.004.000",
            "credits": [],
            "mods": [
                {
                    "name": "unique",
                    "type": "checkbox",
                    "enabled": True,
                    "memory": [
                        {
                            "offset": "0x12340",
                            "off": "DEADBEEF00112233",
                            "on": "EEEEEEEEEEEEEEEE",
                        }
                    ],
                }
            ],
        }
        clean_port_path = root / "clean-port-patch.json"
        clean_port_path.write_text(json.dumps(clean_port_patch), encoding="utf-8")
        out_clean = root / "clean-ported.json"
        code, stdout, stderr = _run_cli(
            [
                "port",
                "--patch",
                str(clean_port_path),
                "--target-eboot",
                str(target_path),
                "--strict",
                "--out",
                str(out_clean),
            ]
        )
        assert code == 0, (code, stderr)
        clean_report = json.loads(stdout)
        assert clean_report["status"] == "ok"
        assert clean_report["counts"]["ported_mods"] == 1
        assert json.loads(out_clean.read_text(encoding="utf-8"))["mods"][0][
            "memory"
        ][0]["offset"] == "0x16340"

        # ---- error paths and output sanitization ----
        original_patch_text = port_patch_path.read_text(encoding="utf-8-sig")
        code, _, stderr = _run_cli(
            [
                "port",
                "--patch",
                str(port_patch_path),
                "--target-eboot",
                str(target_path),
                "--out",
                str(port_patch_path),
            ]
        )
        assert code == 1 and "refusing to overwrite" in stderr, stderr
        assert port_patch_path.read_text(encoding="utf-8-sig") == original_patch_text

        missing_eboot = root / "missing-eboot.bin"
        code, _, stderr = _run_cli(
            [
                "port",
                "--patch",
                str(port_patch_path),
                "--target-eboot",
                str(missing_eboot),
            ]
        )
        assert code == 1
        assert "missing-eboot.bin" in stderr
        assert str(root) not in stderr, stderr

        bad_json = root / "bad.json"
        bad_json.write_text("{not json", encoding="utf-8")
        code, _, stderr = _run_cli(
            [
                "port",
                "--patch",
                str(bad_json),
                "--target-eboot",
                str(target_path),
            ]
        )
        assert code == 1 and str(root) not in stderr

        empty_patch = root / "empty.json"
        empty_patch.write_text(json.dumps({"mods": []}), encoding="utf-8")
        code, _, stderr = _run_cli(
            [
                "port",
                "--patch",
                str(empty_patch),
                "--target-eboot",
                str(target_path),
            ]
        )
        assert code == 1 and "no patch memory entries" in stderr

        # ---- validate command ----
        validate_patch = {
            "name": "Validate Fake",
            "id": "VAL00001",
            "process": "eboot.bin",
            "version": "01.004.000",
            "credits": [],
            "mods": [
                {
                    "name": "good",
                    "type": "checkbox",
                    "enabled": True,
                    "memory": [
                        {
                            "offset": "0x16340",
                            "off": "DEADBEEF00112233",
                            "on": "EEEEEEEEEEEEEEEE",
                        }
                    ],
                },
                {
                    "name": "bad",
                    "type": "checkbox",
                    "enabled": True,
                    "memory": [
                        {
                            "offset": "0x12340",
                            "off": "DEADBEEF00112233",
                            "on": "EEEEEEEEEEEEEEEE",
                        }
                    ],
                },
                {
                    "name": "past-end",
                    "type": "checkbox",
                    "enabled": True,
                    "memory": [{"offset": "0x2FFFF", "off": "00", "on": "00"}],
                },
                {
                    "name": "invalid-rva",
                    "type": "checkbox",
                    "enabled": True,
                    "memory": [{"offset": "not-hex", "off": "00", "on": "00"}],
                },
                {
                    "name": "invalid-off",
                    "type": "checkbox",
                    "enabled": True,
                    "memory": [{"offset": "0x12340", "off": "xyz", "on": "00"}],
                },
            ],
        }
        validate_path = root / "validate-patch.json"
        validate_path.write_text(json.dumps(validate_patch), encoding="utf-8")
        code, stdout, stderr = _run_cli(
            [
                "validate",
                "--patch",
                str(validate_path),
                "--eboot",
                str(target_path),
            ]
        )
        assert code == 0, (code, stderr)
        validate_report = json.loads(stdout)
        assert str(root) not in stdout
        assert validate_report["mode"] == "validate"
        assert validate_report["patch"] == "validate-patch.json"
        assert validate_report["eboot"] == "target-eboot.bin"
        assert validate_report["status"] == "failed"
        vcounts = validate_report["counts"]
        assert vcounts["entries"] == 5, vcounts
        assert vcounts["matched"] == 1, vcounts
        assert vcounts["mismatched"] == 1, vcounts
        assert vcounts["out_of_range"] == 1, vcounts
        assert vcounts["invalid"] == 2, vcounts
        assert [e["status"] for e in validate_report["entries"]] == [
            "matched",
            "mismatched",
            "out_of_range",
            "invalid",
            "invalid",
        ], validate_report["entries"]
        assert validate_report["entries"][0]["rva_hex"] == "0x16340"
        assert validate_report["entries"][0]["file_offset_hex"] == "0x1a340"
        assert (
            validate_report["entries"][0]["expected"] == "DEADBEEF00112233"
        )
        assert (
            validate_report["entries"][0]["actual"] == "DEADBEEF00112233"
        )
        assert validate_report["entries"][1]["actual"] == "5A" * 8

        code, _, stderr = _run_cli(
            [
                "validate",
                "--patch",
                str(validate_path),
                "--eboot",
                str(target_path),
                "--strict",
            ]
        )
        assert code == 1, "strict validate should fail on mismatches"

        clean_validate_patch = {
            "name": "Clean Validate",
            "mods": [
                {
                    "name": "good",
                    "memory": [
                        {
                            "offset": "0x16340",
                            "off": "DEADBEEF00112233",
                            "on": "EEEEEEEEEEEEEEEE",
                        }
                    ],
                }
            ],
        }
        clean_validate_path = root / "clean-validate.json"
        clean_validate_path.write_text(
            json.dumps(clean_validate_patch), encoding="utf-8"
        )
        validate_report_path = root / "validate-report.json"
        code, stdout, stderr = _run_cli(
            [
                "validate",
                "--patch",
                str(clean_validate_path),
                "--eboot",
                str(target_path),
                "--strict",
                "--report",
                str(validate_report_path),
            ]
        )
        assert code == 0, (code, stderr)
        assert stdout == ""
        saved_validate = json.loads(
            validate_report_path.read_text(encoding="utf-8")
        )
        assert saved_validate["status"] == "ok"
        assert saved_validate["counts"]["matched"] == 1

        code, _, stderr = _run_cli(
            [
                "validate",
                "--patch",
                str(clean_validate_path),
                "--eboot",
                str(missing_eboot),
            ]
        )
        assert code == 1 and str(root) not in stderr

        # No arguments except --selftest must error with argparse usage.
        code, _, _ = _run_cli([])
        assert code == 2, "missing command should exit with argparse code 2"

    print("selftest ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
