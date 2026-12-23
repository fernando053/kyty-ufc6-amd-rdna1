# Launcher HDR guard (audit recommendation R1)

Date: 2026-12-23.

Scope: hide/disable the launcher HDR toggle until HDR output is validated, following
`docs/HDR-SDR-COLOR-AUDIT.md` (R1/R0).

**Status update (2026-12-23):** the guarded build is now shipped as the root
`UFC6-Launcher.exe` — 516,608 B, SHA-256
`7a217b99f1dcb93e0ebb5872bf4651f65c9344841b5f9d4932407242191ad853`; HDR toggle
hidden/disabled, saved `launch.hdr` ignored/forced off, `--hdr` stripped, `--selftest` passes.
The `4e5394ea…` hash recorded below was the pre-guard root launcher at the time of the change. The launcher's HDR toggle was the normal user path that
passed `--hdr`; the audit found `--hdr` is PQ passthrough with no SDR tonemap, no HDR metadata
(`vkSetHdrMetadataEXT` never called) and no OS/Windows HDR check, so `launch.hdr = 1` could expose
washed PQ-on-SDR output. No pixel-path or emulator source was changed.

## Files changed

Source clone (`<source-clone>`, HEAD `80253d7`):

- `ufc6/launcher/launch.c`
- `ufc6/launcher/launch.h`
- `ufc6/launcher/DESIGN.md`

Release repository (`<repo>`):

- `docs/LAUNCHER-HDR-GUARD.md` (this file)
- `dist/UFC6-Launcher-hdrguard.exe` (candidate build; repo root `UFC6-Launcher.exe` not overwritten)

No commit or push was made. No game was launched. `.crush` and payload files were not touched.

## Before change (evidence)

`ufc6/launcher/launch.c` (HEAD `80253d7`):

- Option table `LOPTS[LO_HDR]`: id `"hdr"`, `LTAB_DISPLAY`, `LK_TOGGLE`, default `0`, currently only
  an `Experimental` badge (`sure = 0`), note "Enable HDR10 presentation when supported by your
  display and Windows." The UI row came from `DrawSettingRow`, which is only filtered by
  `LaunchOptHidden()` (`ui.cpp` settings loops). `LaunchOptHidden()` in the public build returned
  true only for `LO_ENGINE` and `LO_X20`; in the private build it returned 0 for everything.
- `LaunchLoad()` read `launch.hdr` from `HKCU\Software\UFC6-Kyty-Launcher` (or `-test` with
  `UFC6CHEATS_TESTKEY`) and kept a saved `1`.
- `LaunchSave()` wrote any value for `LO_HDR`.
- `BuildCommandLine()` appended ` --hdr` when `v[LO_HDR]` was nonzero:
  `PRESENT_NAMES[v[LO_PRESENT]], v[LO_HDR] ? L" --hdr" : L"", gpuArg,`.

`ui.cpp` uses `LaunchOptHidden(i)` for both the normal tab loop (`ui.cpp:935`) and the Advanced
loop (`ui.cpp:924`), and hitboxes (`AddHot`) are only registered inside `DrawSettingRow`. There is
no other `LO_HDR` reference in `ui.cpp`.

## After change (guard)

Defense in depth; the option index and registry id are preserved so no other option/preset index
shifts:

1. `LaunchOptHidden(LO_HDR)` returns `1` unconditionally (public and private builds). The Display
   tab no longer draws the HDR row and registers no toggle hitbox; the settings report also omits
   it because it uses the same helper.
2. `LOPTS[LO_HDR]` keeps id `"hdr"`, tab Display, kind toggle, default `0`; note now says
   "Disabled: experimental passthrough only (no SDR tonemap or HDR metadata); kept hidden until
   validated."
3. `LaunchLoad()` forces `v[LO_HDR] = 0` after registry/default loading in every build, so an
   existing saved `launch.hdr = 1` is ignored.
4. `LaunchSave(LO_HDR, ...)` forces the stored value to `0`, so the setting cannot be re-enabled
   through the backend.
5. `BuildCommandLine()` no longer includes any `--hdr` token. Even if a caller hands it an array
   with `v[LO_HDR] = 1`, the emulator command cannot receive `--hdr`.
6. `LaunchAutoSettings()` already set `v[LO_HDR] = 0` (unchanged). All graphics presets, shadow
   quality, crowd/FXAA/FSR/DLSS, profile paths, and other options are unchanged; `LaunchSave` only
   special-cases `LO_HDR`.
7. `LaunchSelfTest()` updated: step 4 still sets `tv[LO_HDR] = 1` but now asserts the command line
   does **not** contain `--hdr`; a new guard block asserts `id == "hdr"`, `def == 0`,
   `LaunchOptHidden(LO_HDR) == 1`, that a registry `launch.hdr = 1` is loaded as `0`, and that
   `LaunchSave(LO_HDR, 1)` writes `0` (restores/cleans the test-key value afterward). New failure
   codes: `9056` (option metadata/hidden), `9057` (saved/loaded value not forced off).

`ui.cpp` did not need a source change; its existing `LaunchOptHidden()` filtering removes the row
and all interaction with it. `launch.h` only updates the `LaunchOptHidden` comment.

## Exact source diff

```diff
diff --git a/ufc6/launcher/DESIGN.md b/ufc6/launcher/DESIGN.md
@@ -26,7 +26,7 @@
 | Display | VSync / Present mode | `present` | `--present-mode Mailbox\|Fifo\|Immediate` | **Yes** | `[verified]` `emulator_help.txt:23` |
-| Display | HDR10 output | `hdr` | `--hdr` | **Yes** | `[verified]` `emulator_help.txt:27` |
+| Display | HDR10 output (hidden/disabled) | `hdr` | none — `--hdr` is never passed; saved `launch.hdr` is ignored/forced off | Yes | R1 HDR guard (`docs/LAUNCHER-HDR-GUARD.md`); PQ passthrough has no SDR tonemap or HDR metadata |
 | Display | GPU adapter | `gpu` | `--gpu <index>` (omitted on Auto) | **Yes** | `[verified]` `emulator_help.txt:25`; DXGI-to-Vulkan index order is `[guess]` |

diff --git a/ufc6/launcher/launch.c b/ufc6/launcher/launch.c
@@ -90,7 +90,7 @@ const LaunchOpt LOPTS[NLOPTS] = {
     { "hdr", L"HDR10 output",
-      L"Enable HDR10 presentation when supported by your display and Windows.",
+      L"Disabled: experimental passthrough only (no SDR tonemap or HDR metadata); kept hidden until validated.",
       NULL, LTAB_DISPLAY, LK_TOGGLE, 0, 0, 0, 1, 1, 0, { 0 } },

@@ -230,9 +230,11 @@ static const wchar_t *Key(void)
-/* options the public build does not show: one engine build ships, and the X20 helper is a separate project */
+/* options the launcher does not show: HDR is disabled until validated; in the public build one engine
+   build ships and the X20 helper is a separate project */
 int LaunchOptHidden(int opt)
 {
+    if (opt == LO_HDR) return 1;   /* HDR guard: --hdr is passthrough-only (no SDR tonemap, no HDR metadata) */
 #ifdef UFC6_PUBLIC
     return opt == LO_ENGINE || opt == LO_X20;

@@ -461,6 +463,7 @@ void LaunchLoad(int *v, LaunchConfig *cfg)
     v[LO_X20] = 0;
 #endif
+    v[LO_HDR] = 0;      /* HDR guard: ignore any saved launch.hdr until HDR output is validated */
 }

@@ -482,6 +485,7 @@ void LaunchSave(int opt, int value)
 {
     if (opt < 0 || opt >= NLOPTS) return;
+    if (opt == LO_HDR) value = 0;   /* HDR guard: keep the HDR setting off */
     wchar_t name[64];

@@ -1004,7 +1008,7 @@ static void BuildCommandLine(const int *v, const LaunchConfig *cfg, const wchar_
-        L" --present-mode %s%s%s"
+        L" --present-mode %s%s"
         L" --fxaa %s"
@@ -1014,7 +1018,7 @@ static void BuildCommandLine(const int *v, const LaunchConfig *cfg, const wchar_
-        PRESENT_NAMES[v[LO_PRESENT]], v[LO_HDR] ? L" --hdr" : L"", gpuArg,
+        PRESENT_NAMES[v[LO_PRESENT]], gpuArg,   /* HDR guard: never pass --hdr */

@@ -2028,14 +2032,14 @@ int LaunchSelfTest(void)
-    tv[LO_WINDOW] = 1; tv[LO_WINSIZE] = 3; tv[LO_PRESENT] = 1; tv[LO_HDR] = 1; tv[LO_GPU] = 2;
+    tv[LO_WINDOW] = 1; tv[LO_WINSIZE] = 3; tv[LO_PRESENT] = 1; tv[LO_HDR] = 1; tv[LO_GPU] = 2;   /* HDR 1 must still be ignored */
@@
-        !wcsstr(cmd, L"--present-mode Fifo") || !wcsstr(cmd, L"--hdr") || !wcsstr(cmd, L"--gpu 1") ||
+        !wcsstr(cmd, L"--present-mode Fifo") || wcsstr(cmd, L"--hdr") || !wcsstr(cmd, L"--gpu 1") ||

@@ -2063,6 +2067,25 @@ int LaunchSelfTest(void)
     if (strcmp(LOPTS[LO_CRASHREP].id, "crash_report") || LOPTS[LO_CRASHREP].def != 0 || LOPTS[LO_CRASHREP].tab != LTAB_ADVANCED) return 9048;   /* costs FPS: off */
+    {   /* HDR guard: hidden option, saved launch.hdr ignored/forced off, never saved on */
+        if (strcmp(LOPTS[LO_HDR].id, "hdr") || LOPTS[LO_HDR].def != 0 || !LaunchOptHidden(LO_HDR)) return 9056;
+        DWORD oldHdr = 0, afterHdr = 1;
+        int hadHdr = RegReadDword(L"launch.hdr", &oldHdr);
+        RegWriteDword(L"launch.hdr", 1);
+        int hv[NLOPTS]; LaunchLoad(hv, NULL);
+        int loadedHdr = hv[LO_HDR];
+        LaunchSave(LO_HDR, 1);
+        RegReadDword(L"launch.hdr", &afterHdr);
+        if (hadHdr) RegWriteDword(L"launch.hdr", oldHdr);
+        else {
+            HKEY hk;
+            if (!RegCreateKeyExW(HKEY_CURRENT_USER, Key(), 0, NULL, 0, KEY_SET_VALUE, NULL, &hk, NULL)) {
+                RegDeleteValueW(hk, L"launch.hdr");
+                RegCloseKey(hk);
+            }
+        }
+        if (loadedHdr != 0 || afterHdr != 0) return 9057;
+    }

diff --git a/ufc6/launcher/launch.h b/ufc6/launcher/launch.h
@@ -207,7 +207,7 @@
-int  LaunchOptHidden(int opt);       /* 1 = not shown in this build (public build: engine choice, X20) */
+int  LaunchOptHidden(int opt);       /* 1 = not shown in this build (always HDR; public build: engine choice, X20) */
```

(Above is the semantic diff; see `git diff -- ufc6/launcher` in the source clone for exact context
lines. `git diff --check` reported no whitespace errors.)

## Build

MSVC BuildTools 2022 (`C:/Program Files (x86)/Microsoft Visual Studio/2022/BuildTools/VC/Auxiliary/Build/vcvars64.bat`)
and Windows SDK are present. The launcher build is the existing public build script:

```bat
cd /d <user>\Desktop\ufc6rel\src\KytyPS5-UFC6-v135\ufc6\launcher
cmd.exe /c build.cmd
```

`build.cmd` runs `rc /nologo app.rc` then compiles `core.c launch.c ui.cpp app.res` with
`/DUFC6_PUBLIC /O2 /W3 /MT /DUNICODE /D_UNICODE` to `UFC6-Launcher.exe` in the source clone's
`ufc6/launcher` folder. Build exited `0` with no compiler warnings/errors.

Candidate copied to the release repo (repo root `UFC6-Launcher.exe` was **not** overwritten):

```
dist/UFC6-Launcher-hdrguard.exe   516608 bytes
sha256 7a217b99f1dcb93e0ebb5872bf4651f65c9344841b5f9d4932407242191ad853
```

Repo root baseline `UFC6-Launcher.exe` remains:

```
sha256 4e5394ea1b8b42f6d7b9b29ff5e0e3b736f6f07795c8cb7a5397c0e16f6ebfef
```

## Validation performed

- `UFC6CHEATS_TESTKEY=1 ./UFC6-Launcher.exe --selftest` (source-clone build): **exit code 0**.
- `UFC6CHEATS_TESTKEY=1 dist/UFC6-Launcher-hdrguard.exe --selftest` (copied candidate): **exit code 0**.
  - This includes `CoreSelfTest`, all existing `LaunchSelfTest` checks (patch/render-scale,
    presets, auto settings, FSR/AMD quality fallback, path validation, X20 defaults, command-line
    builder, GPU/core-keep checks), plus the new HDR guard checks.
- Selftest step 4 passes a profile with `v[LO_HDR] = 1` and verifies the built command text has
  **no** `--hdr` while all other flags (`--present-mode Fifo`, `--gpu 1`, `--fxaa true`, audio,
  controller, language, name, trophy, async, frames-ahead, shader-precompile) are unchanged.
- Selftest guard block verifies registry `launch.hdr = 1` loads as `0` and `LaunchSave(LO_HDR, 1)`
  stores `0`; test-key value was cleaned up (`reg query HKCU\Software\UFC6-Kyty-Launcher-test /v
  launch.hdr` reports not found).
- No game was launched; no runtime screenshot/HDR hardware test was performed (out of scope and
  prohibited by the task). `ui.cpp` was not edited; hiding relies on the pre-existing
  `LaunchOptHidden()` filter verified in source.

## Limits / follow-up

- This is a launcher-side guard only. Running the emulator directly with `--hdr` remains possible;
  the emulator-side R1 items in `docs/HDR-SDR-COLOR-AUDIT.md` (diagnostic logging in
  `SelectFormat`/`VideoOutGetOutputStatus`, state-driven PQ-on-SDR warning, help labeling) were not
  applied because only `ufc6/launcher/**` and this doc were in scope.
- `--hdr`/`launch.hdr` should stay disabled until HDR validation on an HDR10 display passes (or an
  HDR→SDR fallback tonemap and HDR metadata are implemented and validated).
- To re-enable after validation, revert the `LO_HDR` guards in `LaunchOptHidden`, `LaunchLoad`,
  `LaunchSave`, `BuildCommandLine`, and the corresponding selftest expectations.
