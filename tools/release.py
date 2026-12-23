#!/usr/bin/env python3
"""Maintainer release helper for the lightweight UFC6-Kyty repository.

Standard library only.  Typical local release run (from the repository root)::

    python tools/release.py --require-clean

What this does
--------------
1. Optionally checks that the Git working tree is clean (``--require-clean``).
2. Runs the local validation suite:
   ``tools/validate_repo.py``, ``tools/smoke_check.py``,
   ``tools/test_launchers.py``, ``tools/verify-patches.py --selftest`` and
   ``tools/bench.py --selftest``.
3. Invokes ``tools/build-release.py`` to build the runtime Release ZIP from
   Git-tracked files plus the local payload binaries (payload is never
   committed to Git, so this cannot run on a plain GitHub checkout).
4. Verifies the ZIP: required runtime/config/source files are present,
   forbidden game files / payload leftovers are absent, and text entries do
   not contain local user-profile paths.  Large binaries are checked by
   name and size only (no exhaustive binary string scan).
5. Prints the SHA-256 and checks it against ``dist/SHA256SUMS.txt``.
6. Only when ``--upload <tag>`` is passed explicitly, runs
   ``gh release upload <tag> <zip> <SHA256SUMS.txt> --clobber``.

The helper never edits source files; its only write is the build output in
``dist/`` produced by ``tools/build-release.py``.  ``--validate-only`` runs
the validation suite without building a ZIP (safe on CI checkouts).
"""
from __future__ import annotations

import argparse
import hashlib
import locale
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOP_PREFIX_STEM = "kyty-ufc6-amd-rdna1"
EXPECTED_ZIP_NAME = "kyty-ufc6-amd-rdna1-v1.3.5-AMD-RDNA1.zip"

VALIDATIONS = (
    ("validate_repo", ["tools/validate_repo.py"]),
    ("smoke_check", ["tools/smoke_check.py"]),
    ("test_launchers", ["tools/test_launchers.py"]),
    ("verify-patches --selftest", ["tools/verify-patches.py", "--selftest"]),
    ("bench --selftest", ["tools/bench.py", "--selftest"]),
)

# Files that must be present inside the Release ZIP (paths relative to the
# archive's single top-level folder).
REQUIRED_REL_FILES = (
    # Runtime executables / helpers
    "kyty_emulator.exe",
    "UFC6-Launcher.exe",
    "ufc6_menu_config.exe",
    "ufc6_menu_icons.exe",
    "ufc6_menu_restart.exe",
    "ufc6_menu_layer.dll",
    "ufc6_menu_layer.json",
    "version.dll",
    "winmm.dll",
    # Runtime DLL dependencies
    "libwinpthread-1.dll",
    "msvcp140.dll",
    "msvcp140_atomic_wait.dll",
    "msvcp140_codecvt_ids.dll",
    "vcruntime140.dll",
    "vcruntime140_1.dll",
    # Overlay / configs / launchers
    "parsectagon-overlay-kyty-changes.patch",
    "parsectagon.png",
    "shader_map.json",
    "portheon-patch.json",
    "ufc6-perf-01.004.json",
    "ufc6-cheats-01.004.json",
    "ufc6-visual-01.004.json",
    "ufc6-visual-01.004.performance.json",
    "ufc6-visual-01.004.quality08.json",
    "ufc6-visual-01.004.quality09.json",
    "ufc6-visual-01.004.quality10.json",
    "jogar.ps1",
    "jogar.cmd",
    "precarregar-cache.ps1",
    "precarregar-cache.cmd",
    "Iniciar-UFC6-AMD.cmd",
    # RDNA1 layer
    "rdna1/ufc6_barycentric_layer.dll",
    "rdna1/ufc6_barycentric_layer.json",
    "rdna1/ufc6_barycentric_layer.cpp",
    # FSR runtime / license
    "fsr/LICENSE-AMD-FidelityFX.txt",
    "fsr/amd_fidelityfx_loader_vk.dll",
    "fsr/amd_fidelityfx_upscaler_vk.dll",
    "fsr/amd_fidelityfx_framegeneration_vk.dll",
    # Source / docs / notices / tools
    "source/kytyps5-ufc6-rdna1.patch",
    "source/README.md",
    "source/BUILD-VERIFICATION.md",
    "source/build.ps1",
    "docs/media/fight.webp",
    "LICENSE.txt",
    "LICENSE-Parsectagon-Overlay.txt",
    "THIRD_PARTY_NOTICES-Additional.md",
    "THIRD_PARTY_NOTICES-Parsectagon-Overlay.md",
    "CHANGELOG.md",
    "README.md",
    "tools/bench.py",
    "tools/validate_repo.py",
    "tools/smoke_check.py",
    "tools/verify-patches.py",
    "tools/test_launchers.py",
    "tools/build-release.py",
    "tools/diagnose.ps1",
)

# Runtime/game artifacts that must never be shipped in the Release ZIP.
FORBIDDEN_BASENAMES = {
    "eboot.bin",
    "eboot.bin.sig",
    "param.sfo",
    "game-dir.txt",
    "ufc6_pthread_original.dll",
    "nvngx_dlss.dll",
    "nvngx_dlssg.dll",
    "nvngx_dlssd.dll",
}
FORBIDDEN_SUFFIXES = (
    ".bin",
    ".pfs",
    ".ffpfs",
    ".pkg",
    ".iso",
    ".img",
    ".exfat",
    ".ucas",
    ".utoc",
    ".pak",
    ".key",
    ".dmp",
    ".log",
    ".sav",
)
FORBIDDEN_SEGMENTS = {
    "sce_sys",
    "PPSA23566-app0",
    "_Logs",
    "_PipelineCache",
    "_SaveData",
    "_TempData",
    "_Textures",
    "_ProShaders",
    "_DownloadData",
    "_Diagnostics",
    "_Reports",
    "dist",
}

# Text-like files are scanned for accidental local user-profile paths.
TEXT_EXTENSIONS = {
    ".md",
    ".txt",
    ".json",
    ".ps1",
    ".cmd",
    ".py",
    ".yml",
    ".yaml",
    ".patch",
    ".diff",
    ".cpp",
    ".h",
    ".def",
}
TEXT_SCAN_LIMIT = 2_500_000  # skip huge non-text blobs; binaries are name/size checked
ALLOWED_USER_SEGMENTS = {"demo", "public", "default", "user", "<local-user>"}
USER_PATH_RE = re.compile(
    r"[A-Za-z]:[\\/]+Users[\\/]+([^\\/\s\"'<>:`*?|]+)", re.IGNORECASE
)


def _decode(data: bytes) -> str:
    for enc in ("utf-8", locale.getpreferredencoding(False) or "utf-8", "cp1252"):
        if not enc:
            continue
        try:
            return data.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", "replace")


def _run(cmd, capture=True):
    """Run a command from the repo root, returning (returncode, output)."""
    printable = " ".join(str(part) for part in cmd)
    print(f"+ {printable}", flush=True)
    proc = subprocess.run(
        [str(part) for part in cmd],
        cwd=str(ROOT),
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.STDOUT if capture else None,
        check=False,
    )
    output = _decode(proc.stdout) if capture and proc.stdout else ""
    return proc.returncode, output


def check_working_tree(require_clean):
    rc, out = _run(["git", "status", "--porcelain"])
    if rc != 0:
        print("[FAIL] git status failed; cannot determine working tree state.")
        return False, out
    lines = [line for line in out.splitlines() if line.strip()]
    if not lines:
        print("[OK] working tree clean")
        return True, out
    print("Working tree has uncommitted/untracked changes:")
    for line in lines:
        print(f"  {line}")
    if require_clean:
        print("[FAIL] --require-clean was requested but the working tree is dirty.")
        return False, out
    print(
        "[WARN] build-release.py packages Git-tracked files only; untracked files "
        "(e.g. new tools/docs) are not in the ZIP. Commit before publishing or "
        "pass --require-clean."
    )
    return True, out


def run_validations():
    for label, rel_cmd in VALIDATIONS:
        print(f"\n=== validation: {label} ===", flush=True)
        cmd = [sys.executable] + [str(ROOT / part) if part.endswith(".py") else part for part in rel_cmd]
        rc, out = _run(cmd)
        if out.strip():
            for line in out.rstrip().splitlines():
                print(f"  {line}")
        if rc != 0:
            print(f"[FAIL] {label} exited with code {rc}")
            return False
        print(f"[OK] {label}")
    print("\n[OK] all local validations passed")
    return True


def build_release():
    print("\n=== build release ZIP ===", flush=True)
    rc, out = _run([sys.executable, str(ROOT / "tools" / "build-release.py")])
    if out.strip():
        print(out.rstrip())
    if rc != 0:
        print(f"[FAIL] tools/build-release.py exited with code {rc}")
        return None
    match = re.search(r"^(.*?\.zip)\s+\(", out, re.MULTILINE)
    zip_path = Path(match.group(1).strip()) if match else ROOT / "dist" / EXPECTED_ZIP_NAME
    if not zip_path.is_absolute():
        zip_path = ROOT / zip_path
    if not zip_path.is_file():
        fallback = ROOT / "dist" / EXPECTED_ZIP_NAME
        if fallback.is_file():
            zip_path = fallback
        else:
            print(f"[FAIL] built ZIP not found: {zip_path}")
            return None
    print(f"[OK] built {zip_path} ({zip_path.stat().st_size / 1e6:.1f} MB)")
    return zip_path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _current_identities():
    """Local profile/account names worth flagging if they leak into text files."""
    generic = {
        "user",
        "runner",
        "runneradmin",
        "demo",
        "public",
        "default",
        "root",
        "administrator",
    }
    names = []
    candidates = []
    try:
        candidates.append(Path.home().name)
    except Exception:
        pass
    for env_name in ("USERNAME", "USER", "USERPROFILE"):
        value = os.environ.get(env_name)
        if value:
            candidates.append(Path(value).name if env_name == "USERPROFILE" else value)
    seen = set()
    for name in candidates:
        key = name.strip().lower()
        if len(key) < 5 or key in generic or key in seen:
            continue
        seen.add(key)
        names.append(key)
    return names


def _forbidden_reasons(rel: str):
    reasons = []
    low = rel.lower()
    base = low.rsplit("/", 1)[-1]
    if base in FORBIDDEN_BASENAMES:
        reasons.append(f"forbidden file name {base}")
    for suffix in FORBIDDEN_SUFFIXES:
        if low.endswith(suffix):
            reasons.append(f"forbidden suffix {suffix}")
            break
    for segment in low.split("/"):
        if segment in {s.lower() for s in FORBIDDEN_SEGMENTS}:
            reasons.append(f"forbidden directory {segment}")
            break
    if base.startswith("nvngx_dlss"):
        reasons.append("DLSS runtime placeholder must not ship")
    return reasons


def _scan_text_entry(rel: str, text: str, identities, errors):
    seen = set()
    for match in USER_PATH_RE.finditer(text):
        segment = match.group(1).rstrip(".").lower()
        if segment in ALLOWED_USER_SEGMENTS:
            continue
        line_no = text.count("\n", 0, match.start()) + 1
        key = (line_no, segment)
        if key in seen:
            continue
        seen.add(key)
        errors.append(
            f"personal/user-profile path in {rel}:{line_no} "
            f"(segment {match.group(1)!r})"
        )
    low = text.lower()
    for token in identities:
        idx = low.find(token)
        if idx < 0:
            continue
        line_no = text.count("\n", 0, idx) + 1
        errors.append(f"local account/profile name appears in {rel}:{line_no}")


def verify_zip(zip_path: Path):
    print(f"\n=== verify ZIP: {zip_path.name} ===", flush=True)
    errors = []
    warnings = []
    if not zip_path.is_file():
        print(f"[FAIL] ZIP missing: {zip_path}")
        return False
    digest = sha256_file(zip_path)
    try:
        archive = zipfile.ZipFile(zip_path, "r")
    except (zipfile.BadZipFile, OSError) as exc:
        print(f"[FAIL] cannot open ZIP: {exc}")
        return False

    with archive:
        infos = archive.infolist()
        if not infos:
            errors.append("ZIP contains no entries")
        names = [info.filename for info in infos]
        if len(names) != len(set(names)):
            errors.append("ZIP contains duplicate entry names")

        # Determine the single top-level folder (build-release prefixes the
        # versioned folder name, e.g. kyty-ufc6-amd-rdna1-v1.3.5-AMD-RDNA1/).
        top_dirs = set()
        for info in infos:
            name = info.filename.replace("\\", "/")
            if "\\" in info.filename:
                errors.append(f"non-portable backslash in ZIP entry {info.filename!r}")
            if name.startswith("/") or re.match(r"^[A-Za-z]:", name):
                errors.append(f"absolute path in ZIP entry {info.filename!r}")
                continue
            if ".." in name.split("/"):
                errors.append(f"path traversal in ZIP entry {info.filename!r}")
                continue
            if info.is_dir():
                continue
            if "/" not in name:
                errors.append(f"ZIP entry outside a top-level folder: {info.filename!r}")
                continue
            top_dirs.add(name.split("/", 1)[0])
        if len(top_dirs) != 1:
            errors.append(
                "ZIP must have exactly one top-level folder, found: "
                + (", ".join(sorted(top_dirs)) or "<none>")
            )
            top_prefix = TOP_PREFIX_STEM + "/"
        else:
            top_dir = next(iter(top_dirs))
            if not (top_dir == TOP_PREFIX_STEM or top_dir.startswith(TOP_PREFIX_STEM + "-")):
                errors.append(
                    f"unexpected ZIP top-level folder {top_dir!r} "
                    f"(expected {TOP_PREFIX_STEM} or {TOP_PREFIX_STEM}-<version>)"
                )
            top_prefix = top_dir + "/"
            print(f"top folder: {top_prefix}")

        rels = set()
        identities = _current_identities()
        text_scanned = 0
        total_uncompressed = 0
        for info in infos:
            name = info.filename.replace("\\", "/")
            total_uncompressed += info.file_size
            if info.is_dir():
                continue
            if "\\" in info.filename or name.startswith("/") or re.match(r"^[A-Za-z]:", name):
                continue
            if ".." in name.split("/"):
                continue
            if not name.startswith(top_prefix):
                errors.append(f"entry outside top folder {top_prefix!r}: {info.filename}")
                continue
            rel = name[len(top_prefix):]
            if not rel:
                continue
            rels.add(rel)
            reasons = _forbidden_reasons(rel)
            if reasons:
                errors.append(f"forbidden content {rel}: {'; '.join(reasons)}")
            base = rel.rsplit("/", 1)[-1]
            suffix = Path(rel).suffix.lower()
            if suffix in TEXT_EXTENSIONS or base.lower() == ".gitignore":
                if info.file_size > TEXT_SCAN_LIMIT:
                    warnings.append(
                        f"skipped large text file {rel} ({info.file_size} bytes)"
                    )
                    continue
                try:
                    raw = archive.read(info)
                except (zipfile.BadZipFile, RuntimeError, OSError) as exc:
                    errors.append(f"cannot read {rel}: {exc}")
                    continue
                text_scanned += 1
                _scan_text_entry(rel, raw.decode("utf-8-sig", "replace"), identities, errors)

        # Required files and runtime directory contents.
        for rel in REQUIRED_REL_FILES:
            if rel not in rels:
                errors.append(f"missing required ZIP file: {rel}")
        missing_sizes = []
        for rel in REQUIRED_REL_FILES:
            if rel in rels:
                info = archive.getinfo(top_prefix + rel)
                if info.file_size <= 0:
                    missing_sizes.append(rel)
        if missing_sizes:
            errors.append("required files are empty: " + ", ".join(sorted(missing_sizes)))

        shaders_spv = sorted(r for r in rels if r.startswith("shaders/") and r.lower().endswith(".spv"))
        shaders_meta = sorted(r for r in rels if r.startswith("shaders/") and r.lower().endswith(".meta"))
        if not shaders_spv:
            errors.append("no shaders/*.spv files in ZIP")
        elif len(shaders_spv) != len(shaders_meta):
            errors.append(
                f"shaders spv/meta count mismatch: {len(shaders_spv)} spv vs {len(shaders_meta)} meta"
            )
        fsr_entries = [r for r in rels if r.startswith("fsr/")]
        dlss_entries = [r for r in rels if r.startswith("dlss/")]
        if not fsr_entries:
            errors.append("no fsr/ runtime files in ZIP")
        if not dlss_entries:
            errors.append("dlss/ directory is empty/missing in ZIP")

        # Basic binary sanity without reading/scanning them.
        for bin_rel in (
            "kyty_emulator.exe",
            "UFC6-Launcher.exe",
            "ufc6_menu_icons.exe",
            "rdna1/ufc6_barycentric_layer.dll",
        ):
            if bin_rel in rels:
                size = archive.getinfo(top_prefix + bin_rel).file_size
                if size < 1024:
                    errors.append(f"{bin_rel} is suspiciously small ({size} bytes)")

    for warning in warnings:
        print(f"[WARN] {warning}")
    print(
        f"entries={len(rels)} files, uncompressed={total_uncompressed / 1e6:.1f} MB, "
        f"text_scanned={text_scanned} (binaries checked by name/size only)"
    )
    print(f"shaders: {len(shaders_spv)} spv / {len(shaders_meta)} meta; "
          f"fsr files: {len(fsr_entries)}; dlss files: {len(dlss_entries)}")
    if errors:
        for error in errors:
            print(f"[FAIL] {error}")
    else:
        print("[OK] required runtime/config/source files present")
        print("[OK] no forbidden game files, payload leftovers, or personal paths detected")

    # SHA256SUMS.txt emitted by build-release.py must match.
    sums_path = zip_path.parent / "SHA256SUMS.txt"
    if not sums_path.is_file():
        errors.append(f"missing checksum file: {sums_path}")
    else:
        sums_text = sums_path.read_text(encoding="utf-8-sig", errors="replace")
        match = any(
            line.strip().lower().startswith(digest)
            and zip_path.name in line
            for line in sums_text.splitlines()
        )
        if match:
            print(f"[OK] {sums_path.name} matches SHA-256")
        else:
            errors.append(
                f"{sums_path} does not contain the expected SHA-256 for {zip_path.name}"
            )

    print(f"SHA-256 {digest}  {zip_path.name}")
    print(f"ZIP path: {zip_path}")
    return not errors


def upload_release(tag: str, zip_path: Path):
    sums_path = zip_path.parent / "SHA256SUMS.txt"
    if not sums_path.is_file():
        print(f"[FAIL] cannot upload: missing {sums_path}")
        return False
    cmd = [
        "gh",
        "release",
        "upload",
        tag,
        str(zip_path),
        str(sums_path),
        "--clobber",
    ]
    print("\n=== upload release assets ===", flush=True)
    rc, out = _run(cmd, capture=False)
    if rc != 0:
        print(f"[FAIL] gh release upload exited with code {rc}")
        return False
    print(f"[OK] uploaded {zip_path.name} and {sums_path.name} to release {tag}")
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Validate the repo, build and verify the local runtime Release ZIP, "
            "print its SHA-256, and optionally upload it with gh."
        )
    )
    parser.add_argument(
        "--require-clean",
        action="store_true",
        help="fail if git status shows modified or untracked files",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="run local validations and exit without building a ZIP (CI-safe)",
    )
    parser.add_argument(
        "--skip-tests",
        action="store_true",
        help="skip local validation commands (debugging only; not for releases)",
    )
    parser.add_argument(
        "--upload",
        metavar="TAG",
        help=(
            "after verification, run: gh release upload TAG <zip> SHA256SUMS.txt "
            "--clobber (never run unless this option is passed)"
        ),
    )
    args = parser.parse_args(argv)

    print(f"repo: {ROOT}")
    clean_ok, _ = check_working_tree(args.require_clean)
    if not clean_ok:
        return 1

    if args.validate_only:
        if not run_validations():
            return 1
        print("\nValidation suite passed (--validate-only: no ZIP built, nothing uploaded).")
        return 0

    if args.skip_tests:
        print("[WARN] --skip-tests: skipping local validation commands (debug only).")
    else:
        if not run_validations():
            return 1

    zip_path = build_release()
    if zip_path is None:
        return 1
    if not verify_zip(zip_path):
        return 1

    if args.upload:
        if not args.upload.strip():
            print("[FAIL] --upload needs a non-empty release tag")
            return 1
        if not upload_release(args.upload, zip_path):
            return 1
    else:
        print("\nUpload not requested; no GitHub release was modified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
