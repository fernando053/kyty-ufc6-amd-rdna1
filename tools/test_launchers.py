#!/usr/bin/env python3
"""Hermetic smoke/regression tests for the UFC6 launcher scripts.

The tests copy ``jogar.ps1``, ``precarregar-cache.ps1`` and
``Iniciar-UFC6-AMD.cmd`` into temporary directories with dummy runtime
files/directories and an empty stub ``eboot.bin``, then invoke them with
``-DryRun`` (or on error paths) so the real ``kyty_emulator.exe`` is never
launched and no real process is ever killed.  The interactive ``.cmd``
quality prompt is tested against a harmless stub ``jogar.ps1`` because the
real ``-DryRun`` path deliberately skips the prompt.

Coverage
--------
* ``jogar.ps1``: missing runtime payload error, invalid game path error,
  missing visual patch error, invalid ``-Quality`` value rejection,
  ``-DryRun`` default quality 0.7 selecting ``ufc6-visual-01.004.json``,
  ``-DryRun -Quality 0.5`` selecting the performance JSON.
* ``-Profile`` support in both launcher scripts: valid shipped profile
  dry-run (0.7 defaults and 0.5 fast profile, showing profile path, quality,
  patch and env override count), missing profile file rejection, tampered
  profile rejection (unsafe non-``KYTY_*`` env key such as ``PATH``, bad
  approved shader-skip value, tampered ``patch_files`` SHA-256), and
  rejection of ``-Profile`` combined with a non-default ``-Quality``.
* ``precarregar-cache.ps1``: missing runtime payload error, invalid game
  path / game folder without ``eboot.bin`` errors, ``-DryRun`` stub launch
  command (default and performance presets, custom replay threads).
* ``Iniciar-UFC6-AMD.cmd``: missing runtime instructions (exit 1),
  argument passthrough for ``0.5`` and alias ``7``, named options
  ``-Quality``/``-Game``/``-DryRun``, invalid ``-Quality`` rejection,
  ``-Help`` usage, interactive quality choice (``2`` and default Enter),
  ``-DryRun`` without a quality argument defaulting to 0.7 without prompting,
  and the release download link printed on missing runtime.
* Static safety checks: the ``kyty_emulator`` process guard exists in both
  PowerShell scripts (exit code 2), ``-ForceClose``/``Stop-Process`` is only
  reachable in ``jogar.ps1`` when explicitly requested, and the ``.cmd``
  wrapper never kills processes itself.

Not covered live (by design)
----------------------------
* Actually starting ``kyty_emulator.exe`` (no payload in the lightweight
  repo; dry run exits before launch).
* Killing a real running emulator via ``-ForceClose`` / the exit-code-2
  process guard; if a real ``kyty_emulator`` process is already present the
  runtime tests are skipped instead of touching it.

Standard library only.  Run with::

    python tools/test_launchers.py
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IS_WINDOWS = os.name == "nt"
POWERSHELL = shutil.which("powershell") or shutil.which("pwsh")
TIMEOUT = 90

SCRIPT_NAMES = ("jogar.ps1", "precarregar-cache.ps1", "Iniciar-UFC6-AMD.cmd")
VISUAL_NAMES = (
    "ufc6-visual-01.004.json",
    "ufc6-visual-01.004.performance.json",
    "ufc6-visual-01.004.quality08.json",
    "ufc6-visual-01.004.quality09.json",
    "ufc6-visual-01.004.quality10.json",
)
DEFAULT_PRESET = "ufc6-visual-01.004.json"
PERF_PRESET = "ufc6-visual-01.004.performance.json"
Q08_PRESET = "ufc6-visual-01.004.quality08.json"
Q09_PRESET = "ufc6-visual-01.004.quality09.json"
Q10_PRESET = "ufc6-visual-01.004.quality10.json"
PROFILE_NAMES = (
    "default-07.ufcprofile.json",
    "fast-05.ufcprofile.json",
    "quality-09.ufcprofile.json",
    "quality-10.ufcprofile.json",
)
DEFAULT_PROFILE = "default-07.ufcprofile.json"
FAST_PROFILE = "fast-05.ufcprofile.json"
Q09_PROFILE = "quality-09.ufcprofile.json"
Q10_PROFILE = "quality-10.ufcprofile.json"
PROFILE_ENV_COUNT = 75

# Harmless stand-in for jogar.ps1 used only to exercise the .cmd argument /
# interactive parsing without launching anything.
STUB_JOGAR_PS1 = """param(
    [string]$Game = '',
    [string]$Quality = '0.7',
    [switch]$DryRun,
    [switch]$ForceClose
)
Write-Host "STUB-JOGAR quality=$Quality game=$Game dryrun=$($DryRun.IsPresent) forceclose=$($ForceClose.IsPresent)"
exit 0
"""


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _decode(data):
    if not data:
        return ""
    encodings = ("utf-8", "mbcs" if IS_WINDOWS else "latin-1", "cp1252", "latin-1")
    for encoding in encodings:
        try:
            return data.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("latin-1", "replace")


def _norm(text):
    return str(text).replace("\\", "/").lower()


def assert_true(condition, message):
    if not condition:
        raise AssertionError(message)


def assert_in(haystack, needle, label="output"):
    if _norm(needle) not in _norm(haystack):
        raise AssertionError(
            f"expected {label} to contain {needle!r}; got:\n{haystack[-2000:]}"
        )


def assert_not_in(haystack, needle, label="output"):
    if _norm(needle) in _norm(haystack):
        raise AssertionError(
            f"expected {label} not to contain {needle!r}; got:\n{haystack[-2000:]}"
        )


def assert_regex(haystack, pattern, label="output"):
    if not re.search(pattern, _norm(haystack), flags=re.MULTILINE):
        raise AssertionError(
            f"expected {label} to match /{pattern}/; got:\n{haystack[-2000:]}"
        )


def assert_no_logs(root):
    log_dir = Path(root) / "_Logs"
    logs = list(log_dir.glob("*.log*")) if log_dir.is_dir() else []
    assert_true(not logs, f"unexpected log files written during dry run: {logs}")


def assert_dryrun_preset(out, quality, expected_preset, unexpected_preset):
    """Check a jogar.ps1 -DryRun output selected the expected visual JSON."""
    assert_in(out, f"DRY RUN: qualidade={quality}")
    assert_in(out, expected_preset)
    assert_not_in(out, unexpected_preset)
    assert_regex(
        out,
        r"--game-patch\s+\"?[^\r\n]*" + re.escape(expected_preset.lower()),
    )


def run_ps_script(script, args, cwd=None, timeout=TIMEOUT):
    cmd = [
        POWERSHELL,
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(script),
        *[str(arg) for arg in args],
    ]
    proc = subprocess.run(
        cmd,
        cwd=str(cwd or Path(script).parent),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
    )
    return proc.returncode, _decode(proc.stdout) + _decode(proc.stderr)


def run_ps_command(expression, timeout=30):
    cmd = [POWERSHELL, "-NoProfile", "-NonInteractive", "-Command", expression]
    proc = subprocess.run(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
    )
    return proc.returncode, _decode(proc.stdout).strip()


def emulator_process_count():
    """Return the number of running kyty_emulator processes, or None."""
    if not POWERSHELL:
        return None
    try:
        code, out = run_ps_command(
            "@(Get-Process kyty_emulator -ErrorAction SilentlyContinue).Count"
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if code != 0 or not out:
        return None
    try:
        return int(out.splitlines()[-1].strip())
    except (ValueError, IndexError):
        return None


def _cmd_quote(value):
    text = str(value)
    if not text:
        return '""'
    if any(ch in text for ch in ' \t"&|<>^()'):
        return '"' + text.replace('"', '""') + '"'
    return text


def run_cmd_script(script, args=(), cwd=None, stdin_data=None, timeout=TIMEOUT):
    if not IS_WINDOWS:
        raise RuntimeError("cmd.exe tests require Windows")
    inner = '"' + str(script) + '"'
    if args:
        inner += " " + " ".join(_cmd_quote(arg) for arg in args)
    cmdline = 'cmd.exe /d /s /c "' + inner + '"'
    kwargs = dict(
        cwd=str(cwd or Path(script).parent),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
    )
    if stdin_data is None:
        kwargs["stdin"] = subprocess.DEVNULL
    else:
        kwargs["input"] = (
            stdin_data
            if isinstance(stdin_data, bytes)
            else str(stdin_data).encode("ascii", "replace")
        )
    proc = subprocess.run(cmdline, **kwargs)
    return proc.returncode, _decode(proc.stdout) + _decode(proc.stderr)


def build_stub_tree(root, runtime=True, visual=True, perf_support=True, game_eboot=True):
    """Create a fake extracted-release folder with stub runtime files."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    for name in SCRIPT_NAMES:
        shutil.copyfile(ROOT / name, root / name)
    if runtime:
        # Empty stub file: executable never runs because tests use -DryRun.
        (root / "kyty_emulator.exe").write_bytes(b"")
        (root / "rdna1").mkdir()
        shutil.copyfile(
            ROOT / "rdna1" / "ufc6_barycentric_layer.json",
            root / "rdna1" / "ufc6_barycentric_layer.json",
        )
        (root / "shaders").mkdir()
        (root / "fsr").mkdir()
        (root / "shader_map.json").write_text("{}", encoding="utf-8")
    if perf_support:
        shutil.copyfile(
            ROOT / "ufc6-perf-01.004.json", root / "ufc6-perf-01.004.json"
        )

    if visual:
        for name in VISUAL_NAMES:
            shutil.copyfile(ROOT / name, root / name)
    # Profile support: copy the validator and the shipped example profiles so
    # -Profile can run `tools/ufcprofile.py validate --check-files --root <temp>`.
    tool_dir = root / "tools"
    tool_dir.mkdir(exist_ok=True)
    shutil.copyfile(ROOT / "tools" / "ufcprofile.py", tool_dir / "ufcprofile.py")
    profile_dir = root / "profiles"
    profile_dir.mkdir(exist_ok=True)
    for name in PROFILE_NAMES:
        shutil.copyfile(ROOT / "profiles" / name, profile_dir / name)
    game = root / "stub-game"

    game.mkdir()
    if game_eboot:
        (game / "eboot.bin").write_bytes(b"\x7fELF-stub")
    return game


def build_cmd_stub_tree(root):
    """Fake extracted folder whose jogar.ps1 only echoes its arguments."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "Iniciar-UFC6-AMD.cmd", root / "Iniciar-UFC6-AMD.cmd")
    (root / "kyty_emulator.exe").write_bytes(b"")
    (root / "jogar.ps1").write_text(STUB_JOGAR_PS1, encoding="ascii")
    return root


# ---------------------------------------------------------------------------
# runtime tests: jogar.ps1
# ---------------------------------------------------------------------------

def test_jogar_missing_payload_error(tmp):
    root = Path(tmp)
    game = build_stub_tree(root, runtime=False, visual=True)
    rc, out = run_ps_script(root / "jogar.ps1", ["-Game", str(game), "-DryRun"])
    assert_true(rc == 1, f"expected exit 1 for missing payload, got {rc}\n{out}")
    assert_in(out, "Faltam ficheiros de runtime")
    assert_in(out, "kyty_emulator.exe")
    assert_not_in(out, "DRY RUN")
    assert_no_logs(root)


def test_jogar_invalid_game_path(tmp):
    root = Path(tmp)
    build_stub_tree(root)
    missing = root / "no-such-game"
    rc, out = run_ps_script(root / "jogar.ps1", ["-Game", str(missing), "-DryRun"])
    assert_true(rc == 1, f"expected exit 1 for missing game dir, got {rc}\n{out}")
    assert_in(out, "Pasta do jogo nao encontrada")
    assert_not_in(out, "DRY RUN")


def test_jogar_dryrun_default_quality_07(tmp):
    root = Path(tmp)
    game = build_stub_tree(root)
    rc, out = run_ps_script(root / "jogar.ps1", ["-Game", str(game), "-DryRun"])
    assert_true(rc == 0, f"expected dry-run exit 0, got {rc}\n{out}")
    assert_dryrun_preset(out, "0.7", DEFAULT_PRESET, PERF_PRESET)
    assert_regex(out, r"--game\s+\"?[^\r\n]*stub-game")
    assert_no_logs(root)


def test_jogar_dryrun_quality_05_selects_performance(tmp):
    root = Path(tmp)
    game = build_stub_tree(root)
    rc, out = run_ps_script(
        root / "jogar.ps1",
        ["-Quality", "0.5", "-Game", str(game), "-DryRun"],
    )
    assert_true(rc == 0, f"expected dry-run exit 0, got {rc}\n{out}")
    assert_dryrun_preset(out, "0.5", PERF_PRESET, DEFAULT_PRESET)
    assert_regex(out, r"--game\s+\"?[^\r\n]*stub-game")
    assert_no_logs(root)


def test_jogar_dryrun_quality_09_selects_quality09(tmp):
    root = Path(tmp)
    game = build_stub_tree(root)
    rc, out = run_ps_script(
        root / "jogar.ps1",
        ["-Quality", "0.9", "-Game", str(game), "-DryRun"],
    )
    assert_true(rc == 0, f"expected dry-run exit 0, got {rc}\n{out}")
    assert_dryrun_preset(out, "0.9", Q09_PRESET, DEFAULT_PRESET)
    assert_no_logs(root)


def test_jogar_dryrun_quality_10_selects_quality10(tmp):
    root = Path(tmp)
    game = build_stub_tree(root)
    rc, out = run_ps_script(
        root / "jogar.ps1",
        ["-Quality", "1.0", "-Game", str(game), "-DryRun"],
    )
    assert_true(rc == 0, f"expected dry-run exit 0, got {rc}\n{out}")
    assert_dryrun_preset(out, "1.0", Q10_PRESET, DEFAULT_PRESET)
    assert_no_logs(root)


def test_jogar_invalid_quality_rejected(tmp):
    root = Path(tmp)
    game = build_stub_tree(root)
    rc, out = run_ps_script(
        root / "jogar.ps1",
        ["-Quality", "0.6", "-Game", str(game), "-DryRun"],
    )
    assert_true(rc != 0, f"expected nonzero exit for invalid quality, got 0\n{out}")
    assert_not_in(out, "DRY RUN")


def test_jogar_missing_visual_patch_error(tmp):
    root = Path(tmp)
    game = build_stub_tree(root, runtime=True, visual=False)
    rc, out = run_ps_script(root / "jogar.ps1", ["-Game", str(game), "-DryRun"])
    assert_true(rc == 1, f"expected exit 1 for missing visual patch, got {rc}\n{out}")
    assert_in(out, "Patch visual em falta")
    assert_not_in(out, "DRY RUN")


def write_profile_variant(root, name, mutate):
    """Copy the shipped default-07 profile to *root/profiles/name* after *mutate*."""
    src = Path(root) / "profiles" / DEFAULT_PROFILE
    data = json.loads(src.read_text(encoding="utf-8"))
    mutate(data)
    dest = Path(root) / "profiles" / name
    dest.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return dest


def assert_profile_dryrun(out, profile_name, quality, patch_name, env_count):
    assert_in(out, "DRY RUN")
    assert_in(out, f"qualidade={quality}")
    assert_regex(
        out,
        r"perfil:\s+[^\r\n]*" + re.escape(profile_name.lower())
        + r"[^\r\n]*qualidade=" + re.escape(quality)
        + r"[^\r\n]*patch=[^\r\n]*" + re.escape(patch_name.lower())
        + r"[^\r\n]*env=" + str(env_count),
    )


def test_jogar_dryrun_profile_default_07(tmp):
    root = Path(tmp)
    game = build_stub_tree(root)
    profile = root / "profiles" / DEFAULT_PROFILE
    rc, out = run_ps_script(
        root / "jogar.ps1",
        ["-Profile", str(profile), "-Game", str(game), "-DryRun"],
    )
    assert_true(rc == 0, f"expected profile dry-run exit 0, got {rc}\n{out}")
    assert_dryrun_preset(out, "0.7", DEFAULT_PRESET, PERF_PRESET)
    assert_profile_dryrun(out, DEFAULT_PROFILE, "0.7", DEFAULT_PRESET, PROFILE_ENV_COUNT)
    assert_no_logs(root)


def test_jogar_dryrun_profile_fast_05(tmp):
    root = Path(tmp)
    game = build_stub_tree(root)
    profile = root / "profiles" / FAST_PROFILE
    rc, out = run_ps_script(
        root / "jogar.ps1",
        ["-Profile", str(profile), "-Game", str(game), "-DryRun"],
    )
    assert_true(rc == 0, f"expected profile dry-run exit 0, got {rc}\n{out}")
    assert_dryrun_preset(out, "0.5", PERF_PRESET, DEFAULT_PRESET)
    assert_profile_dryrun(out, FAST_PROFILE, "0.5", PERF_PRESET, PROFILE_ENV_COUNT)
    assert_no_logs(root)


def test_jogar_dryrun_profile_quality_09(tmp):
    root = Path(tmp)
    game = build_stub_tree(root)
    profile = root / "profiles" / Q09_PROFILE
    rc, out = run_ps_script(
        root / "jogar.ps1",
        ["-Profile", str(profile), "-Game", str(game), "-DryRun"],
    )
    assert_true(rc == 0, f"expected profile dry-run exit 0, got {rc}\n{out}")
    assert_dryrun_preset(out, "0.9", Q09_PRESET, DEFAULT_PRESET)
    assert_profile_dryrun(out, Q09_PROFILE, "0.9", Q09_PRESET, PROFILE_ENV_COUNT)
    assert_no_logs(root)


def test_jogar_dryrun_profile_quality_10(tmp):
    root = Path(tmp)
    game = build_stub_tree(root)
    profile = root / "profiles" / Q10_PROFILE
    rc, out = run_ps_script(
        root / "jogar.ps1",
        ["-Profile", str(profile), "-Game", str(game), "-DryRun"],
    )
    assert_true(rc == 0, f"expected profile dry-run exit 0, got {rc}\n{out}")
    assert_dryrun_preset(out, "1.0", Q10_PRESET, DEFAULT_PRESET)
    assert_profile_dryrun(out, Q10_PROFILE, "1.0", Q10_PRESET, PROFILE_ENV_COUNT)
    assert_no_logs(root)


def test_jogar_profile_missing_file_rejected(tmp):
    root = Path(tmp)
    game = build_stub_tree(root)
    missing = root / "profiles" / "missing.ufcprofile.json"
    rc, out = run_ps_script(
        root / "jogar.ps1", ["-Profile", str(missing), "-Game", str(game), "-DryRun"]
    )
    assert_true(rc == 1, f"expected exit 1 for missing profile, got {rc}\n{out}")
    assert_in(out, "Perfil nao encontrado")
    assert_not_in(out, "DRY RUN")


def test_jogar_profile_tampered_env_key_rejected(tmp):
    root = Path(tmp)
    game = build_stub_tree(root)
    profile = write_profile_variant(
        root,
        "unsafe.ufcprofile.json",
        lambda data: data["env"].__setitem__("PATH", "C:\\evil"),
    )
    rc, out = run_ps_script(
        root / "jogar.ps1", ["-Profile", str(profile), "-Game", str(game), "-DryRun"]
    )
    assert_true(rc == 1, f"expected exit 1 for unsafe env key, got {rc}\n{out}")
    assert_in(out, "Perfil .ufcprofile invalido")
    assert_in(out, "PATH")
    assert_not_in(out, "DRY RUN")
    assert_no_logs(root)


def test_jogar_profile_tampered_patch_hash_rejected(tmp):
    root = Path(tmp)
    game = build_stub_tree(root)

    def tamper(data):
        data["patch_files"][DEFAULT_PRESET] = "0" * 64

    profile = write_profile_variant(root, "tampered.ufcprofile.json", tamper)
    rc, out = run_ps_script(
        root / "jogar.ps1", ["-Profile", str(profile), "-Game", str(game), "-DryRun"]
    )
    assert_true(rc == 1, f"expected exit 1 for tampered patch hash, got {rc}\n{out}")
    assert_in(out, "Perfil .ufcprofile invalido")
    assert_in(out, "sha256 mismatch")
    assert_not_in(out, "DRY RUN")
    assert_no_logs(root)


def test_jogar_profile_quality_conflict_rejected(tmp):
    root = Path(tmp)
    game = build_stub_tree(root)
    profile = root / "profiles" / DEFAULT_PROFILE
    rc, out = run_ps_script(
        root / "jogar.ps1",
        ["-Profile", str(profile), "-Quality", "0.5", "-Game", str(game), "-DryRun"],
    )
    assert_true(rc == 1, f"expected exit 1 for -Profile/-Quality conflict, got {rc}\n{out}")
    assert_in(out, "nao podem ser combinados")
    assert_not_in(out, "DRY RUN")


# ---------------------------------------------------------------------------
# runtime tests: precarregar-cache.ps1
# ---------------------------------------------------------------------------

def test_precarregar_missing_payload_error(tmp):
    root = Path(tmp)
    game = build_stub_tree(root, runtime=False, visual=False)
    rc, out = run_ps_script(
        root / "precarregar-cache.ps1", ["-Game", str(game), "-DryRun"]
    )
    assert_true(rc == 1, f"expected exit 1 for missing payload, got {rc}\n{out}")
    assert_in(out, "Falta kyty_emulator.exe na pasta")
    assert_not_in(out, "DRY RUN")


def test_precarregar_invalid_game_path(tmp):
    root = Path(tmp)
    build_stub_tree(root, visual=False)
    missing = root / "no-such-game"
    rc, out = run_ps_script(
        root / "precarregar-cache.ps1", ["-Game", str(missing), "-DryRun"]
    )
    assert_true(rc == 1, f"expected exit 1 for missing game dir, got {rc}\n{out}")
    assert_in(out, "Pasta do jogo nao encontrada (eboot.bin)")
    assert_not_in(out, "DRY RUN")


def test_precarregar_game_without_eboot_error(tmp):
    root = Path(tmp)
    game = build_stub_tree(root, visual=False, game_eboot=False)
    rc, out = run_ps_script(
        root / "precarregar-cache.ps1", ["-Game", str(game), "-DryRun"]
    )
    assert_true(rc == 1, f"expected exit 1 for game without eboot, got {rc}\n{out}")
    assert_in(out, "Pasta do jogo nao encontrada (eboot.bin)")
    assert_not_in(out, "DRY RUN")


def test_precarregar_dryrun_default_preset(tmp):
    root = Path(tmp)
    game = build_stub_tree(root)
    rc, out = run_ps_script(
        root / "precarregar-cache.ps1",
        ["-Game", str(game), "-DryRun", "-ReplayThreads", "4"],
    )
    assert_true(rc == 0, f"expected dry-run exit 0, got {rc}\n{out}")
    assert_in(out, "DRY RUN: game=")
    assert_regex(out, r"--game\s+\"?[^\r\n]*stub-game")
    assert_in(out, "--pipeline-compile-threads-replay 4")
    assert_in(out, "qualidade=0.7")
    assert_in(out, "patch=")
    assert_in(out, DEFAULT_PRESET)
    assert_not_in(out, PERF_PRESET)
    assert_regex(
        out,
        r"--game-patch\s+\"?[^\r\n]*" + re.escape(DEFAULT_PRESET.lower()),
    )
    assert_no_logs(root)


def test_precarregar_dryrun_quality_05_preset(tmp):
    root = Path(tmp)
    game = build_stub_tree(root)
    rc, out = run_ps_script(
        root / "precarregar-cache.ps1",
        ["-Quality", "0.5", "-Game", str(game), "-DryRun"],
    )
    assert_true(rc == 0, f"expected dry-run exit 0, got {rc}\n{out}")
    assert_in(out, "DRY RUN: game=")
    assert_in(out, "qualidade=0.5")
    assert_in(out, PERF_PRESET)
    assert_not_in(out, DEFAULT_PRESET)
    assert_regex(
        out,
        r"--game-patch\s+\"?[^\r\n]*" + re.escape(PERF_PRESET.lower()),
    )
    assert_no_logs(root)


def test_precarregar_dryrun_quality_10_preset(tmp):
    root = Path(tmp)
    game = build_stub_tree(root)
    rc, out = run_ps_script(
        root / "precarregar-cache.ps1",
        ["-Quality", "1.0", "-Game", str(game), "-DryRun"],
    )
    assert_true(rc == 0, f"expected dry-run exit 0, got {rc}\n{out}")
    assert_in(out, "DRY RUN: game=")
    assert_in(out, "qualidade=1.0")
    assert_in(out, Q10_PRESET)
    assert_not_in(out, DEFAULT_PRESET)
    assert_regex(
        out,
        r"--game-patch\s+\"?[^\r\n]*" + re.escape(Q10_PRESET.lower()),
    )
    assert_no_logs(root)


def test_precarregar_dryrun_profile_fast_05(tmp):
    root = Path(tmp)
    game = build_stub_tree(root)
    profile = root / "profiles" / FAST_PROFILE
    rc, out = run_ps_script(
        root / "precarregar-cache.ps1",
        ["-Profile", str(profile), "-Game", str(game), "-DryRun", "-ReplayThreads", "4"],
    )
    assert_true(rc == 0, f"expected profile dry-run exit 0, got {rc}\n{out}")
    assert_in(out, "DRY RUN: game=")
    assert_in(out, "qualidade=0.5")
    assert_in(out, PERF_PRESET)
    assert_not_in(out, DEFAULT_PRESET)
    assert_in(out, "--pipeline-compile-threads-replay 4")
    assert_regex(
        out,
        r"--game-patch\s+\"?[^\r\n]*" + re.escape(PERF_PRESET.lower()),
    )
    assert_profile_dryrun(out, FAST_PROFILE, "0.5", PERF_PRESET, PROFILE_ENV_COUNT)
    assert_no_logs(root)


def test_precarregar_profile_invalid_rejected(tmp):
    root = Path(tmp)
    game = build_stub_tree(root)
    profile = write_profile_variant(
        root,
        "bad-value.ufcprofile.json",
        lambda data: data["env"].__setitem__("KYTY_PRO_SKIP_SHADERS", "5429ea1e11111111"),
    )
    rc, out = run_ps_script(
        root / "precarregar-cache.ps1",
        ["-Profile", str(profile), "-Game", str(game), "-DryRun"],
    )
    assert_true(rc == 1, f"expected exit 1 for invalid profile, got {rc}\n{out}")
    assert_in(out, "Perfil .ufcprofile invalido")
    assert_not_in(out, "DRY RUN")
    assert_no_logs(root)


def test_precarregar_profile_missing_file_rejected(tmp):
    root = Path(tmp)
    game = build_stub_tree(root)
    missing = root / "profiles" / "missing.ufcprofile.json"
    rc, out = run_ps_script(
        root / "precarregar-cache.ps1",
        ["-Profile", str(missing), "-Game", str(game), "-DryRun"],
    )
    assert_true(rc == 1, f"expected exit 1 for missing profile, got {rc}\n{out}")
    assert_in(out, "Perfil nao encontrado")
    assert_not_in(out, "DRY RUN")


def test_precarregar_profile_quality_conflict_rejected(tmp):
    root = Path(tmp)
    game = build_stub_tree(root)
    profile = root / "profiles" / FAST_PROFILE
    rc, out = run_ps_script(
        root / "precarregar-cache.ps1",
        ["-Profile", str(profile), "-Quality", "0.8", "-Game", str(game), "-DryRun"],
    )
    assert_true(rc == 1, f"expected exit 1 for -Profile/-Quality conflict, got {rc}\n{out}")
    assert_in(out, "nao podem ser combinados")
    assert_not_in(out, "DRY RUN")


# ---------------------------------------------------------------------------
# runtime tests: Iniciar-UFC6-AMD.cmd
# ---------------------------------------------------------------------------

def test_cmd_missing_runtime_message(tmp):
    root = Path(tmp)
    cmd_path = root / "Iniciar-UFC6-AMD.cmd"
    shutil.copyfile(ROOT / "Iniciar-UFC6-AMD.cmd", cmd_path)
    rc, out = run_cmd_script(cmd_path, cwd=root)
    assert_true(rc == 1, f"expected exit 1 for missing runtime, got {rc}\n{out}")
    assert_in(out, "[ERROR] Runtime files are missing")
    assert_in(out, "releases/latest")
    assert_in(out, "kyty-ufc6-amd-rdna1")


def test_cmd_passthrough_quality_05(tmp):
    root = Path(tmp)
    game = build_stub_tree(root)
    rc, out = run_cmd_script(
        root / "Iniciar-UFC6-AMD.cmd", ["0.5", str(game), "-DryRun"]
    )
    assert_true(rc == 0, f"expected cmd wrapper exit 0, got {rc}\n{out}")
    assert_in(out, "Starting with quality 0.5")
    assert_dryrun_preset(out, "0.5", PERF_PRESET, DEFAULT_PRESET)
    assert_no_logs(root)


def test_cmd_passthrough_quality_alias_7(tmp):
    root = Path(tmp)
    game = build_stub_tree(root)
    rc, out = run_cmd_script(
        root / "Iniciar-UFC6-AMD.cmd", ["7", str(game), "-DryRun"]
    )
    assert_true(rc == 0, f"expected cmd wrapper exit 0, got {rc}\n{out}")
    assert_in(out, "Starting with quality 0.7")
    assert_dryrun_preset(out, "0.7", DEFAULT_PRESET, PERF_PRESET)
    assert_no_logs(root)


def test_cmd_passthrough_quality_09_and_10(tmp):
    for token, quality, preset in (("0.9", "0.9", Q09_PRESET), ("1.0", "1.0", Q10_PRESET)):
        root = Path(tmp) / ("case-" + token)
        game = build_stub_tree(root)
        rc, out = run_cmd_script(
            root / "Iniciar-UFC6-AMD.cmd", [token, str(game), "-DryRun"]
        )
        assert_true(rc == 0, f"expected cmd wrapper exit 0 for {token}, got {rc}\n{out}")
        assert_in(out, f"Starting with quality {quality}")
        assert_dryrun_preset(out, quality, preset, DEFAULT_PRESET)
        assert_no_logs(root)


def test_cmd_named_options_dryrun_05(tmp):
    root = Path(tmp)
    game = build_stub_tree(root)
    rc, out = run_cmd_script(
        root / "Iniciar-UFC6-AMD.cmd",
        ["-Quality", "0.5", "-Game", str(game), "-DryRun"],
    )
    assert_true(rc == 0, f"expected cmd wrapper exit 0, got {rc}\n{out}")
    assert_in(out, "Starting with quality 0.5")
    assert_dryrun_preset(out, "0.5", PERF_PRESET, DEFAULT_PRESET)
    assert_no_logs(root)


def test_cmd_dryrun_without_quality_defaults_07_no_prompt(tmp):
    root = Path(tmp)
    game = build_stub_tree(root)
    rc, out = run_cmd_script(
        root / "Iniciar-UFC6-AMD.cmd", [str(game), "-DryRun"]
    )
    assert_true(rc == 0, f"expected cmd wrapper exit 0, got {rc}\n{out}")
    assert_in(out, "Starting with quality 0.7")
    assert_dryrun_preset(out, "0.7", DEFAULT_PRESET, PERF_PRESET)
    assert_not_in(out, "Choose quality")
    assert_no_logs(root)


def test_cmd_invalid_quality_option_rejected(tmp):
    root = build_cmd_stub_tree(tmp)
    rc, out = run_cmd_script(
        root / "Iniciar-UFC6-AMD.cmd", ["-Quality", "0.6"]
    )
    assert_true(rc == 1, f"expected exit 1 for invalid quality, got {rc}\n{out}")
    assert_in(out, "Invalid quality")
    assert_not_in(out, "STUB-JOGAR")


def test_cmd_help_usage_exits_zero(tmp):
    root = build_cmd_stub_tree(tmp)
    rc, out = run_cmd_script(root / "Iniciar-UFC6-AMD.cmd", ["-Help"])
    assert_true(rc == 0, f"expected exit 0 for -Help, got {rc}\n{out}")
    assert_in(out, "Uso / Usage")
    assert_in(out, "-DryRun")
    assert_not_in(out, "STUB-JOGAR")


def test_cmd_interactive_choice_2_selects_05(tmp):
    root = build_cmd_stub_tree(tmp)
    rc, out = run_cmd_script(
        root / "Iniciar-UFC6-AMD.cmd",
        ["stub-game"],
        stdin_data=b"2\r\n",
    )
    assert_true(rc == 0, f"expected cmd interactive exit 0, got {rc}\n{out}")
    assert_in(out, "Starting with quality 0.5")
    assert_in(out, PERF_PRESET)
    assert_in(out, "STUB-JOGAR quality=0.5")
    assert_in(out, "dryrun=False")
    assert_in(out, "forceclose=False")


def test_cmd_interactive_default_enter_selects_07(tmp):
    root = build_cmd_stub_tree(tmp)
    rc, out = run_cmd_script(
        root / "Iniciar-UFC6-AMD.cmd",
        ["stub-game"],
        stdin_data=b"\r\n",
    )
    assert_true(rc == 0, f"expected cmd interactive exit 0, got {rc}\n{out}")
    assert_in(out, "Starting with quality 0.7")
    assert_in(out, "STUB-JOGAR quality=0.7")
    assert_in(out, "forceclose=False")


# ---------------------------------------------------------------------------
# static safety tests (run on every platform, no process is ever touched)
# ---------------------------------------------------------------------------

def test_static_jogar_process_guard():
    text = (ROOT / "jogar.ps1").read_text(encoding="utf-8-sig")
    assert_in(text, "Get-Process kyty_emulator")
    assert_in(text, "Ja existe um kyty_emulator.exe aberto")
    assert_in(text, "exit 2")
    assert_in(text, "if ($ForceClose)")
    hits = re.findall(r"[^\r\n]*Stop-Process[^\r\n]*", text)
    assert_true(len(hits) == 1, f"expected one Stop-Process line, found {len(hits)}")
    assert_true(
        re.search(
            r"if\s*\(\$ForceClose\)\s*\{[^}]*Stop-Process", text, re.DOTALL
        )
        is not None,
        "Stop-Process must be guarded by if ($ForceClose)",
    )


def test_static_precarregar_process_guard():
    text = (ROOT / "precarregar-cache.ps1").read_text(encoding="utf-8-sig")
    assert_in(text, "Get-Process kyty_emulator")
    assert_in(text, "Fecha o kyty_emulator.exe antes de precarregar o cache.")
    assert_in(text, "exit 2")
    assert_true(
        "Stop-Process" not in text,
        "precarregar-cache.ps1 must not kill processes",
    )


def test_static_cmd_never_kills():
    text = (ROOT / "Iniciar-UFC6-AMD.cmd").read_text(encoding="utf-8-sig")
    lowered = text.lower()
    assert_true("taskkill" not in lowered, "Iniciar-UFC6-AMD.cmd must not use taskkill")
    assert_true(
        "stop-process" not in lowered,
        "Iniciar-UFC6-AMD.cmd must not call Stop-Process",
    )
    assert_in(text, "never closes or kills processes by itself")


def test_static_quality_json_mapping():
    jogar = (ROOT / "jogar.ps1").read_text(encoding="utf-8-sig")
    pre = (ROOT / "precarregar-cache.ps1").read_text(encoding="utf-8-sig")
    for text in (jogar, pre):
        assert_in(text, PERF_PRESET)
        assert_in(text, DEFAULT_PRESET)
        assert_in(text, Q09_PRESET)
        assert_in(text, Q10_PRESET)
        assert_in(text, "$Quality -eq '0.5'")
    for name in VISUAL_NAMES + (
        "ufc6-perf-01.004.json",
        "jogar.ps1",
        "precarregar-cache.ps1",
        "Iniciar-UFC6-AMD.cmd",
    ):
        assert_true((ROOT / name).is_file(), f"missing launcher support file {name}")


STATIC_TESTS = (
    ("static_jogar_process_guard", test_static_jogar_process_guard),
    ("static_precarregar_process_guard", test_static_precarregar_process_guard),
    ("static_cmd_never_kills", test_static_cmd_never_kills),
    ("static_quality_json_mapping", test_static_quality_json_mapping),
)

RUNTIME_TESTS = (
    ("jogar_missing_payload_error", test_jogar_missing_payload_error),
    ("jogar_invalid_game_path", test_jogar_invalid_game_path),
    ("jogar_dryrun_default_quality_07", test_jogar_dryrun_default_quality_07),
    (
        "jogar_dryrun_quality_05_selects_performance",
        test_jogar_dryrun_quality_05_selects_performance,
    ),
    ("jogar_dryrun_quality_09_selects_quality09", test_jogar_dryrun_quality_09_selects_quality09),
    ("jogar_dryrun_quality_10_selects_quality10", test_jogar_dryrun_quality_10_selects_quality10),
    ("jogar_invalid_quality_rejected", test_jogar_invalid_quality_rejected),
    ("jogar_missing_visual_patch_error", test_jogar_missing_visual_patch_error),
    ("jogar_dryrun_profile_default_07", test_jogar_dryrun_profile_default_07),
    ("jogar_dryrun_profile_fast_05", test_jogar_dryrun_profile_fast_05),
    ("jogar_dryrun_profile_quality_09", test_jogar_dryrun_profile_quality_09),
    ("jogar_dryrun_profile_quality_10", test_jogar_dryrun_profile_quality_10),
    ("jogar_profile_missing_file_rejected", test_jogar_profile_missing_file_rejected),
    ("jogar_profile_tampered_env_key_rejected", test_jogar_profile_tampered_env_key_rejected),
    ("jogar_profile_tampered_patch_hash_rejected", test_jogar_profile_tampered_patch_hash_rejected),
    ("jogar_profile_quality_conflict_rejected", test_jogar_profile_quality_conflict_rejected),
    ("precarregar_missing_payload_error", test_precarregar_missing_payload_error),
    ("precarregar_invalid_game_path", test_precarregar_invalid_game_path),
    ("precarregar_game_without_eboot_error", test_precarregar_game_without_eboot_error),
    ("precarregar_dryrun_default_preset", test_precarregar_dryrun_default_preset),
    ("precarregar_dryrun_quality_05_preset", test_precarregar_dryrun_quality_05_preset),
    ("precarregar_dryrun_quality_10_preset", test_precarregar_dryrun_quality_10_preset),
    ("precarregar_dryrun_profile_fast_05", test_precarregar_dryrun_profile_fast_05),
    ("precarregar_profile_invalid_rejected", test_precarregar_profile_invalid_rejected),
    ("precarregar_profile_missing_file_rejected", test_precarregar_profile_missing_file_rejected),
    ("precarregar_profile_quality_conflict_rejected", test_precarregar_profile_quality_conflict_rejected),
    ("cmd_missing_runtime_message", test_cmd_missing_runtime_message),
    ("cmd_passthrough_quality_05", test_cmd_passthrough_quality_05),
    ("cmd_passthrough_quality_alias_7", test_cmd_passthrough_quality_alias_7),
    ("cmd_passthrough_quality_09_and_10", test_cmd_passthrough_quality_09_and_10),
    ("cmd_named_options_dryrun_05", test_cmd_named_options_dryrun_05),
    (
        "cmd_dryrun_without_quality_defaults_07_no_prompt",
        test_cmd_dryrun_without_quality_defaults_07_no_prompt,
    ),
    ("cmd_invalid_quality_option_rejected", test_cmd_invalid_quality_option_rejected),
    ("cmd_help_usage_exits_zero", test_cmd_help_usage_exits_zero),
    ("cmd_interactive_choice_2_selects_05", test_cmd_interactive_choice_2_selects_05),
    (
        "cmd_interactive_default_enter_selects_07",
        test_cmd_interactive_default_enter_selects_07,
    ),
)


def _run_one(name, func, tmp=None):
    try:
        if tmp is None:
            func()
        else:
            func(tmp)
    except AssertionError as exc:
        print(f"[FAIL] {name}: {exc}")
        return False
    except subprocess.TimeoutExpired as exc:
        print(f"[FAIL] {name}: timed out after {exc.timeout}s")
        return False
    except Exception as exc:  # noqa: BLE001 - report harness/env errors clearly
        print(f"[FAIL] {name}: unexpected {type(exc).__name__}: {exc}")
        return False
    print(f"[PASS] {name}")
    return True


def main():
    failures = 0

    for name, func in STATIC_TESTS:
        if not _run_one(name, func):
            failures += 1

    runtime_skip_reason = None
    if not IS_WINDOWS:
        runtime_skip_reason = "runtime tests require Windows (powershell.exe + cmd.exe)"
    elif not POWERSHELL:
        runtime_skip_reason = "PowerShell executable not found on PATH"
    else:
        running = emulator_process_count()
        if running is None:
            runtime_skip_reason = "could not determine whether kyty_emulator is running"
        elif running > 0:
            runtime_skip_reason = (
                f"kyty_emulator is already running ({running} process(es)); "
                "skipping runtime tests instead of touching it"
            )

    skips = 0
    if runtime_skip_reason:
        for name, _ in RUNTIME_TESTS:
            print(f"[SKIP] {name}: {runtime_skip_reason}")
            skips += 1
    else:
        for name, func in RUNTIME_TESTS:
            with tempfile.TemporaryDirectory(
                prefix="ufc6-launcher-", ignore_cleanup_errors=True
            ) as tmp:
                if not _run_one(name, func, tmp):
                    failures += 1

    total = len(STATIC_TESTS) + len(RUNTIME_TESTS)
    passed = total - failures - skips
    print(f"launcher tests: {passed} passed, {failures} failed, {skips} skipped")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
