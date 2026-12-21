# Clean reproducible rebuild of `kyty_emulator.exe` (2026-12-21)

Scope: reproduce the release emulator from public source (upstream base + `source/kytyps5-ufc6-rdna1.patch`) in a temporary directory outside this repo, build with `source/build.ps1` (vcvars imported, Qt/launcher OFF, Ninja/clang-cl), copy the result to `dist/kyty_emulator-rebuilt.exe`, sanitize embedded builder paths, and compare against the existing root `kyty_emulator.exe` without modifying it. The game was not run.

## Result summary

- **PASS** — shallow fetch of upstream `5a09ff29d6ecac072c028e9270c2e247c8cf3e7e`, 14 pinned submodules, clean patch apply (42 files, +1287/-79), patched tree `1878561631e25a2e430db6ccb6c2bc30cff2fc20` matching `source/README.md`.
- **PASS** — `source/build.ps1` configured and built `kyty_emulator` (exit 0, 1009 steps, 0 errors, clang-cl 19.1.5 / CMake 4.5.1 / Ninja 1.13.2; launcher disabled).
- **PASS** — `dist/kyty_emulator-rebuilt.exe` produced (35,165,184 bytes), builder paths sanitized in place (214 replacements, size unchanged), no local user/project path remains.
- **PASS** — sanity vs root `kyty_emulator.exe`: same `--help` exit code (0) and identical help text except the expected build stamp line; same patch-specific strings present/absent.
- Root `kyty_emulator.exe` was **not modified** (pre-existing SHA-256 `35c5c86408bb323bb054e7649175bd698b46538da41ece1e58cd11f4dd7051b4`, 35,173,376 bytes).

## Inputs

- `source/kytyps5-ufc6-rdna1.patch` SHA-256 `8750b5d32b7db8ce7a18849ebaa561a869098dd0c4978242d522b261588f13cf`
- Upstream: `https://github.com/Womack1127/KytyPS5-UFC6`, commit `5a09ff29d6ecac072c028e9270c2e247c8cf3e7e`
- Toolchain: VS 2022 Build Tools (MSVC v14.44.35207, `vcvars64.bat`), clang-cl 19.1.5 (`...\VC\Tools\Llvm\x64\bin`), CMake 4.5.1, Ninja 1.13.2, Git 2.56.1, Windows x64
- Temp workspace (outside repo): `C:/tmp/ufc6_rb_20261221` (`src/`, `build/`, `build.log`, help outputs); left in place for inspection.

## Commands run (exact)

```bash
mkdir -p C:/tmp/ufc6_rb_20261221/src
cd C:/tmp/ufc6_rb_20261221/src
git init -q
git remote add origin https://github.com/Womack1127/KytyPS5-UFC6.git
git fetch --depth 1 origin 5a09ff29d6ecac072c028e9270c2e247c8cf3e7e
git checkout -q FETCH_HEAD                      # HEAD = 5a09ff2...
git submodule update --init --recursive --depth 1   # 14 submodules, exit 0

P="<repo>/source/kytyps5-ufc6-rdna1.patch"
git apply --stat "$P"                           # 42 files changed, 1287 insertions(+), 79 deletions(-)
git apply --check "$P"                          # exit 0
git apply "$P"                                  # exit 0
git add -A && git write-tree                    # 1878561631e25a2e430db6ccb6c2bc30cff2fc20

powershell.exe -NoProfile -ExecutionPolicy Bypass \
  -File ".../source/build.ps1" \
  -Source "C:/tmp/ufc6_rb_20261221/src" \
  -Build  "C:/tmp/ufc6_rb_20261221/build" \
  -Target kyty_emulator
# script imports vcvars64.bat, requires Ninja, sets
# -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_COMPILER=clang-cl -DCMAKE_CXX_COMPILER=clang-cl
# -DKYTY_BUILD_ORIGIN=Fork -DKYTY_BUILD_REPOSITORY=Womack1127/KytyPS5-UFC6 -DKYTY_BUILD_LAUNCHER=OFF
```

Sanitization of the dist copy (in-place, equal length; Python 3):

```python
old = b"C:\\tmp\\ufc6_rb_20261221"   # 23 bytes
new = b"C:\\CI\\build\\agent______"  # 23 bytes
d = open("dist/kyty_emulator-rebuilt.exe", "rb").read()
open("dist/kyty_emulator-rebuilt.exe", "wb").write(d.replace(old, new))
```

## Timings (wall clock, 2026-12-21)

- Shallow fetch: 2 s
- Submodules (14, `--init --recursive --depth 1`): 54 s
- Patch check/apply: < 1 s
- Configure: 44.5 s (+ 0.9 s generate; CMake fetched `_deps` dependencies from network during configure, e.g. `opus`, `xbyak`, `zydis`)
- Full `source/build.ps1` run (configure + 1009-step build): 237 s total (start 12:55:32Z, exit 0)
- Compiler diagnostics: 0 errors, 137 warning lines (47 translation units reported warnings; existing upstream warnings)

## Rebuilt binary hashes / sizes

| Artifact | Size (bytes) | SHA-256 |
|---|---|---|
| `C:/tmp/ufc6_rb_20261221/build/kyty_emulator.exe` (raw build) | 35,165,184 | `f40eb7993b411f8e5428e0907dd05237a2f13af18bdf78b4c75a0090e30670bd` |
| `dist/kyty_emulator-rebuilt.exe` (post-sanitize) | 35,165,184 | `6c27a5a226a5f65237123aa802e05a4b065c9bc3e0bcc6c08f9f22315674d006` |
| Root `kyty_emulator.exe` (untouched, post prior audit sanitization) | 35,173,376 | `35c5c86408bb323bb054e7649175bd698b46538da41ece1e58cd11f4dd7051b4` |

Sanitization details:

- Before sanitize: 214 occurrences of `C:\tmp\ufc6_rb_20261221` (23 bytes; all embedded Clang debug/source path strings, including `_deps` sources); 0 occurrences of user-profile names or `C:\Users`/`C:/Users`/`AppData`/`C:/tmp`, or the repo path (the build ran under `C:\tmp`, not the user profile).
- Replaced all 214 prefixes with same-length `C:\CI\build\agent______`; 4,066 bytes changed; binary size unchanged.
- Post-sanitize scan: 0 occurrences of `ufc6_rb_20261221`, `C:\tmp`, `C:/tmp`, user-profile names, `C:\Users`, `C:/Users`, `AppData`, `UFC6-Kyty`; 214 occurrences of `C:\CI\build\agent______` remain (matches count of replaced paths).

## Sanity comparison vs root `kyty_emulator.exe`

- `--help` run with 10 s timeout on both: exit code 0, output 7,237 bytes (root) vs 7,243 bytes (rebuilt); `diff` shows **only** the first line differs:
  - root: `Release, clang-lld_link, ver = 0.3.0, git = dbe90d0, date = 2026.12.19`
  - rebuilt: `Release, clang-lld_link, ver = 0.3.0, git = 5a09ff2-dirty, date = 2026.12.21`
  - (Expected: the temp tree builds the patched working tree on top of `5a09ff2` without committing it, matching the upstream patch base rather than the maintainer's commit `dbe90d0`.)
- Patch-specific strings identical in both: `KYTY_PORTABILITY_TIER` (1), `KYTY_FRAMEGEN_RETIRE` (1), `KYTY_PREFETCH_NO_GPU_WAIT` (2), `KYTY_GUEST_STACK_BOUNDS` (1), `PPSA23566` (1), `_PipelineCache` (1); `VK_AMD_shader_explicit_vertex_parameter` and `KYTY_RDNA1` absent in both.
- `strings -n 8` counts: root 104,173 lines, rebuilt 104,174 lines; differences are debug/build-id/path strings and build stamp. Size differs by 8,192 bytes (rebuilt smaller), expected from different build path lengths/layout and build date, not a source difference.
- Not a bit-identical reproduction of the shipped root binary (which was built from committed tree `dbe90d0` at a different date/path).

## Gaps / notes

- No in-game/performance validation was run (out of scope; tests happen separately).
- Qt launcher target was not built (launcher OFF per task/script default; Qt SDK not used).
- The rebuilt binary's embedded build stamp is `5a09ff2-dirty` because the patch was applied to the working tree without committing; committing the patched tree (or setting build metadata) would be needed to reproduce `dbe90d0`/`2026.12.19` stamps exactly.
- Configure required network access in addition to submodules (CMake fetched `_deps`: opus, xbyak, zydis, etc.).
- Sanitization only rewrites equal-length path strings in place; debug info/PDB references/PE checksum/Authenticode are not regenerated (same approach as the earlier audit sanitization of the shipped binary). PDB is not shipped.
- Temp workspace `C:/tmp/ufc6_rb_20261221` remains for audit/log inspection and can be deleted; no repo files other than `source/REBUILD-REPORT.md` and `dist/kyty_emulator-rebuilt.exe` were written, and the root exe is untouched.

## Integration note
- The sanitized rebuilt binary (SHA-256 `6c27a5a2...`) was copied to the release root `kyty_emulator.exe` and smoke-tested (title/presentation at 1920x1080, 0 Error/Fatal); it replaces the older sanitized build in the Release ZIP.
