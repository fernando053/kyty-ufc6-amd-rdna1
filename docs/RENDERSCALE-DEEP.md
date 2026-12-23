# Render scale, dynamic resolution and 0.9 / 1.0 presets — deep static analysis

Scope: PPSA23566 01.004 guest `eboot.bin` render-scale selection (`0x1b44ea0`), the
dynamic-resolution controller (`0x3bd55a0`) and the render-scale constant slot (`0x94e3138`),
plus the current visual presets / profiles / scripts / wrappers / launcher quality selector.
The static findings below are unchanged; §7-§9 record the implementation applied in this
repository on 2026-12-23: presets `quality09`/`quality10`, profiles `quality-09`/`quality-10`,
scripts/`ufcprofile.py`/ancillary tools and tests were updated, and the launcher binary/source
was intentionally left at 0.5/0.7/0.8 (no MSVC build tools on this host; see §8.5).

Method and limits
-----------------

- Analysis used Python 3.14 + Capstone 5.0.7 against the flat image of the original
  `eboot.bin` at `%TEMP%\eboot-flat.bin` (179,175,516 bytes; flat index = ELF RVA, because the
  flat image starts at the `0x4000` file bias used by `tools/verify-patches.py`). No REA MCP
  (`REA` server was not exposed in this session) and no Ghidra decompilation is claimed.
- All enabled byte patterns in the five shipped visual JSONs (`default`, `performance`,
  `quality08`, `quality09`, `quality10`) were re-checked against the image. All match at their
  declared `offset`, except the disabled legacy `Render scale fixed 0.8 (NAO TESTADO)` mod
  whose `off` bytes are from another version (not used). Evidence snippets are given with
  addresses; current repo state was also checked against git HEAD (`0c72308` at apply time)
  and the actual JSON files.
- No game launch, runtime trace, GPU timing or screenshot capture was performed. All
  performance numbers below are either existing repo measurements (cited) or clearly marked
  derived projections from pixel counts.
- The external launcher source tree was found at `../ufc6rel/src/KytyPS5-UFC6-v135`
  (`ufc6/launcher/launch.c`, `launch.h`, `build.cmd`); it is outside this repository. The
  released binary in this repository corresponds to that tree (`UFC6-Launcher.exe` 517,120 B,
  SHA-256 `87de273f6847b869d7a103ac53a4184c8160e2fc3dd1488c55d6323b79cdb220`). MSVC Build
  Tools `vcvars64.bat` is absent on this host, so the launcher could not be rebuilt safely;
  its selector remains 0.7/0.5/0.8 and no launcher source/binary/patch edit was made. Details
  are in §8.5.

Current repo state (2026-12-23 after apply, verified from files)
----------------------------------------------------------------

Current visual presets (all keep depth of field restored (`No depth of field` disabled), film
grain off (`No film grain` enabled), filmic/vignette/lens dirt/motion blur restored, dynamic
resolution off, no crowd, real-time game speed v3, and the three `Skip intro` mods at
`0x57305C0` / `0x57305D0` / `0x5730240` enabled; the legacy `Render scale fixed 0.8 (NAO
TESTADO)` mod stays disabled):

| File | Effective render scale | Retarget mod | Constant mod | Shadows | SHA-256 of JSON | Bytes |
| --- | --- | --- | --- | --- | --- | ---: |
| `ufc6-visual-01.004.json` | 0.7 | enabled | `Render scale constant 0.7`, enabled, `3333333F` | all `Shadows quarter` pairs disabled (full shadows) | `7e32cb9094d5baa79d943cc7128c3af3c3187492b966e16ce77d295933c98685` | 9,499 |
| `ufc6-visual-01.004.performance.json` | 0.5 | enabled | `Render scale constant 0.5 (performance)`, enabled, `0000003F` | High mode 12 + High fallback enabled (quartered) | `899f493dfc5dc192875dd783fafbc9c85854f4a7a44f56d22587163655a5dbd2` | 9,511 |
| `ufc6-visual-01.004.quality08.json` | 0.8 | enabled | `Render scale constant 0.8 (original value)`, **disabled**, `on=CDCC4C3F` (= original 0.8) | all `Shadows quarter` pairs disabled (full shadows) | `a4cf714ca54616c9370d2f5900a41ad076c84cc06e06271fedc915ebb0c2484a` | 9,517 |
| **`ufc6-visual-01.004.quality09.json`** | **0.9** | **enabled** | `Render scale constant 0.9 (experimental)`, **enabled**, `6666663F` | all `Shadows quarter` pairs disabled (full shadows) | **`ec65b311aad3322da4588c83a1376fdf09da19f1a1fd19f3c14f1b95f32c372a`** | **9,514** |
| **`ufc6-visual-01.004.quality10.json`** | **1.0** | **enabled** | `Render scale constant 1.0 (native 1080p)`, **enabled**, `0000803F` | all `Shadows quarter` pairs disabled (full shadows) | **`f69542507081ddd47dfe88d31b588e92c0349578c81146419aa42477454d2a2e`** | **9,514** |

The new 0.9/1.0 files are byte copies of the current default JSON with only the final render
scale mod text changed, so they carry every current default mod including the three
`Skip intro` patchers (`31c0c3cc... -> b801000000c3cc...` at `0x57305C0`, `0x57305D0`,
`0x5730240`). Disabled legacy mod `Render scale fixed 0.8 (NAO TESTADO)` remains present and
non-matching on 01.004, as in the default file.

Scripts / profiles / tools / wrappers / launcher as applied:

- `jogar.ps1`: `ValidateSet('0.5','0.7','0.8','0.9','1.0')`; maps `0.9 -> quality09.json`
  and `1.0 -> quality10.json`; `Test-VisualPreset` checks
  `0.9/Render scale constant 0.9 (experimental)/6666663F` and
  `1.0/Render scale constant 1.0 (native 1080p)/0000803F` (both must be enabled; only 0.8
  allows a disabled constant mod). Same quality list in the `-Profile` validator and
  `$shippedPatches`.
- `precarregar-cache.ps1`: mirror of the same `ValidateSet`, profile whitelist, mapping,
  shipped list and constant name/`on` checks.
- `Iniciar-UFC6-AMD.cmd` and `Otimizar-Jogar.cmd`: accept positional/`-Quality` `0.9` and
  `1.0` (aliases `9`/`10`), map to the new preset files and show them in `-Help`; the
  `Iniciar-UFC6-AMD.cmd` interactive prompt keeps its original `[1] 0.7` / `[2] 0.5` choices
  and points to `-Quality 0.8|0.9|1.0` for experimental presets.
- `tools/ufcprofile.py`: quality tables include `0.9`/`1.0` (names/`on` values above),
  `KNOWN_PATCH_SHA256` includes the new hashes, `create --quality` accepts them, and
  `apply --dry-run` prints `-Quality {quality:.1f}` (so 1.0 renders `-Quality 1.0`, not
  `-Quality 1`). `--selftest` covers 0.9/1.0 create/validate/apply and wrong/disabled mods.
- Profiles: `profiles/default-07.ufcprofile.json` (0.7), `profiles/fast-05.ufcprofile.json`
  (0.5, `KYTY_SHADOW_INTERVAL=2`), and new `profiles/quality-09.ufcprofile.json` (0.9,
  SHA-256 `b54d1228a40da08de2e33c870a08310a3d98b79a229b8a8e8d96cce2c06ea62c`) and
  `profiles/quality-10.ufcprofile.json` (1.0, SHA-256
  `ff1991ce5ebf18c293d965832b8bb44acd7f4e838bf8f029f9773b702cf26230`); both copy the
  default-07 env (full shadows, `KYTY_SHADOW_INTERVAL=1`, FSR sharpness 0.0) and use the new
  preset hashes. All four validate with `--check-files`.
- Ancillary maps updated: `tools/companion_server.py` / `tools/flight_recorder.py`
  (`PATCH_QUALITY`/`VISUAL_PATCH_QUALITY` and quality regex for `1.0`),
  `tools/game_smoke.ps1`, `tools/optimize_play.ps1`, `tools/release.py`,
  `Instalar-UFC6-AMD.ps1`, `tools/validate_repo.py`, `docs/UFCPROFILE.md`, `docs/OPTIMIZER.md`,
  `docs/UX-GUIDE.md`, `README.md`, `CHANGELOG.md`.
- `UFC6-Launcher.exe` (source hunk in `source/kytyps5-ufc6-rdna1.patch`, external clone
  `../ufc6rel/src/KytyPS5-UFC6-v135`): **unchanged**; its `AMD visual quality` selector remains
  `0.7 Default` / `0.5 Fast` / `0.8 Sharp` and its `VISUAL_PATCH_NAME[3]` is unchanged. It
  will fall back to 0.7 if its selected file is missing; 0.9/1.0 are available through
  `jogar.ps1`/`precarregar-cache.ps1`/wrappers/profiles. No MSVC compiler is installed here
  to rebuild/selftest a modified launcher, so no untested binary was produced.
- `tools/smoke_check.py` adds the 0.9/1.0 diff invariant (only the render-scale constant mod
  name/`on` differs from default, enabled at `0x94E3138`, retarget enabled).


1. Render-scale selection: `0x1b44ea0` (mode 12 path)
----------------------------------------------------

`0x1b44ea0` is the render-settings snapshot function (frame `sub rsp, 0x378`). Its mode switch
uses `esi = dword [rax+0x1c]`, `ebx = esi - 1`, valid `ebx <= 0x11` (18 cases), table at
`0x95345f4`:

| `ebx` / `esi` | Case address | Source field | Case bytes |
| --- | --- | --- | --- |
| 0 / 1 | `0x1b45376` | `[r14+0x364]` | |
| 1 / 2 | `0x1b4545a` | `[r14+0x368]` | |
| 2 / 3 | `0x1b45406` | `[r14+0x36c]` | |
| 3 / 4 | `0x1b45432` | `[r14+0x370]` | |
| 4 / 5 | `0x1b453ca` | `[r14+0x374]` | |
| 5 / 6 | `0x1b45480` | `[r14+0x378]` | |
| 6 / 7 | `0x1b454a2` | `[r14+0x37c]` | |
| 7 / 8 | `0x1b45446` | `[r14+0x34c]` | |
| 8 / 9 | `0x1b454d5` | `[r14+0x350]` | |
| 9 / 10 | `0x1b453f2` | `[r14+0x354]` | |
| 10 / 11 | `0x1b454c4` | `[r14+0x358]` | |
| 11 / 12 | `0x1b453b6` | `[r14+0x35c]` | |
| **12 / 13** | **`0x1b453de`** | **`[r14+0x380]`** | **`vmovaps xmm12,xmm0; lea rdx,[r14+0x380]; vmovaps xmm2,xmm14; jmp 0x1b454e4`** |
| 13 / 14 | `0x1b45491` | `[r14+0x384]` | |
| 14 / 15 | `0x1b4539e` | `[r14+0x388]` | |
| 15 / 16 | `0x1b4541a` | `[r14+0x38c]` | |
| 16 / 17 | `0x1b45386` | `[r14+0x390]` | |
| 17 / 18 | `0x1b4546b` | `[r14+0x394]` | |
| default (`>0x11`) | `0x1b454b3` | `[r14+0x348]` | |

(The complete table read from `0x95345f4` is: 0→`0x1b45376` (`+0x364`), 1→`0x1b4545a`
(`+0x368`), 2→`0x1b45406` (`+0x36c`), 3→`0x1b45432` (`+0x370`), 4→`0x1b453ca` (`+0x374`),
5→`0x1b45480` (`+0x378`), 6→`0x1b454a2` (`+0x37c`), 7→`0x1b45446` (`+0x34c`),
8→`0x1b454d5` (`+0x350`), 9→`0x1b453f2` (`+0x354`), 10→`0x1b454c4` (`+0x358`),
11→`0x1b453b6` (`+0x35c`), 12→`0x1b453de` (`+0x380`), 13→`0x1b45491` (`+0x384`),
14→`0x1b4539e` (`+0x388`), 15→`0x1b4541a` (`+0x38c`), 16→`0x1b45386` (`+0x390`),
17→`0x1b4546b` (`+0x394`); each case loads its `[r14+...]` float into `rdx` and jumps to
`0x1b454e4`.)

All shipped scale patches target case `ebx=12`/`esi=13`. Existing 0.7/0.8/0.5 runs confirm that
this is the active mode index at runtime (this analysis did not run the game to re-verify it).

Scale value path:

- `0x1b45569: vmovss xmm1, dword ptr [rdx]` loads the selected scale.
- Nothing writes `xmm1` between `0x1b45569` and the store — **no clamp, no min/max, no NaN
  check**.
- `0x1b4586e: vmovss dword ptr [rax+0x1a4], xmm1` writes the render-scale float to the render
  settings singleton `rax` (the same object whose `+0x1a4`, `+0x108` and `+0xb0` fields the
  dynamic-resolution controller reads via guarded global `0x9e319e0`; the snapshot also writes
  shadow/other fields through `[0xa21f798]` / `[0xa21f7a8]`-style guarded globals).
- Same block: `0x1b452a9: vmovss xmm0, [r14+0x488]`; mode 12 copies `xmm0 -> xmm12`; then
  `0x1b45876: [rax+0x108] = xmm12` and `0x1b4587e: [rax+0xb0] = xmm12`. This second float
  (`d`) feeds the dynamic-resolution controller; it is **not** changed by the retarget patch.

Byte-level retarget (mod `Render scale fixed 0.5 (retarget 08 -> 0x94E3138)`, pattern start
`0x1b453d6`):

- Original `0x1b453e2..0x1b453e8`: `49 8D 96 80 03 00 00` = `lea rdx,[r14+0x380]`
- Patched: `48 8D 15 4F DD 99 07` = `lea rdx,[rip+0x799dd4f]`; next RIP = `0x1b453e9`,
  target = `0x1b453e9 + 0x799dd4f = 0x94e3138`.
- Changed bytes: `0x1b453e2 49->48`, `0x1b453e4 96->15`, `0x1b453e5 80->4F`,
  `0x1b453e6 03->DD`, `0x1b453e7 00->99`, `0x1b453e8 00->07` (6 bytes; `0x1b453e3` stays `8D`).

This retarget is **the** mechanism that makes every render-scale preset work; its mod name
still says "fixed 0.5" for historical reasons. If it is disabled, mode 12 goes back to the
runtime config field `[r14+0x380]` and `0x94e3138` is not read at all.

2. What the "Render scale constant" patches really change
----------------------------------------------------------

`0x94e3138` is **not code** and is **not a dedicated render-scale global**. It is the third
float in a 16-byte read-only block:

```
0x94e3130: CD CC CC 3D 00 00 80 3F CD CC 4C 3F 00 00 80 3F
           [0.1f,      1.0f,      0.8f,      1.0f]
```

- A full-image RIP-relative xref scan found **no direct reference to `0x94e3138`** in the
  original image. The only references covering it are 16-byte `vmovups xmm7,[0x94e3130]` at
  `0x136FA54` (constructor `0x136F8A0`) and `0x136FD27` (constructor `0x136FB70`), stored to
  object offset `[rbx+0x1F0]` (so `0x94e3138` becomes `[obj+0x1F8]`).
- `0x136F8A0` is called at `0x1416D9B` while building a `0x340`-byte object; the surrounding
  registration passes ASCII string `0x9268A48` = `ClothDebugRenderer` (the next objects use
  `ClothDebugDrawOptions`, `ClothDebugDrawItems`, ...). The block looks like an RGBA/parameter
  default row (`0.1, 1.0, 0.8, 1.0`), not render-scale state. The vtable pointer `0x98DDD68`
  appears in data at `0xa0D0F48`. So patching `0x94e3138` changes a `ClothDebugRenderer`
  default field; it only affects rendering because the retargeted mode-12 `lea` reads it as
  the scale float. No other normal gameplay path reads that slot.

Exact float formats / patch bytes at `0x94E3138` (little-endian IEEE-754 binary32):

| Value | Hex | Bytes at `0x94E3138` | JSON `off`/`on` | Notes |
| ---: | ---: | --- | --- | --- |
| 0.5 | `0x3F000000` | `00 00 00 3F` | `CDCC4C3F` -> `0000003F` | shipped performance preset |
| 0.7 | `0x3F333333` | `33 33 33 3F` | `CDCC4C3F` -> `3333333F` | shipped default (0.699999988) |
| 0.8 | `0x3F4CCCCD` | `CD CC 4C 3F` | original / `CDCC4C3F` -> `CDCC4C3F` | shipped quality08 (mod disabled, no-op) |
| **0.9** | **`0x3F666666`** | **`66 66 66 3F`** | **`CDCC4C3F` -> `6666663F`** | shipped `quality09`; 0.899999976 |
| **1.0** | **`0x3F800000`** | **`00 00 80 3F`** | **`CDCC4C3F` -> `0000803F`** | shipped `quality10`; exact 1.0 |
| 0.75 (optional) | `0x3F400000` | `00 00 40 3F` | — | 1440x812 after 4-px rounding |
| 0.85 (optional) | `0x3F59999A` | `9A 99 59 3F` | — | 1632x920 |
| 0.95 (optional) | `0x3F733333` | `33 33 73 3F` | — | 1824x1028 after 4-px rounding |

The constant patch `off` pattern `CDCC4C3F` occurs 72 times in the flat image, but the patch
plan's `offset` (`0x94E3138`) anchors it; this is the same mechanism the shipped 0.7 mod uses
and works in existing runs (the emulator's game-patch plan uses the declared RVA/source
address; `tools/verify-patches.py` checks the same RVA+0x4000 mapping in raw `eboot.bin`).
`0x3F800000` occurs 9,346 times in the image; do not use a bare byte search to apply it —
keep `offset: "0x94E3138"`.

Important preset trap: `0x94e3138` originally contains 0.8. The 0.9/1.0 presets **have
its constant mod `enabled: true`**; a disabled mod (like current quality08) leaves 0.8.
Conversely, for an explicit 0.8 preset either enable a no-op `CDCC4C3F -> CDCC4C3F` mod or keep
the current disabled form; both resolve to 0.8 after the enabled retarget.

The legacy mod `Render scale fixed 0.8 (NAO TESTADO)` at `0x1b453d6` is unusable on 01.004:
its `off` bytes do not match the flat image at all (verified mismatch), and its `on` string
also encodes the same retarget `48 8D 15 4F DD 99 07`. Leave it disabled; do not build new
presets from it.

3. Dynamic-resolution controller: `0x3bd55a0`
--------------------------------------------

Function range in flat image: `0x3bd55a0`..`0x3bd6269` (`ret`), next function at `0x3bd6520`;
frame `sub rsp, 0x318`. Settings object pointer is loaded through the guarded global
`0x9e319e0` (guard slot `0x9d42e10`, resolve helper `0x14e0860`, guard expected value
`0x9e319e8`).

### 3.1 Inputs and threshold/gate logic

- `0x3bd562e: vmovss xmm0, [rax+0x1a4]` -> `c = [settings+0x1a4]` (the scale written in §1),
  saved at `[rbp-0x2bc]` (`0x3bd5636`).
- `0x3bd566d: vmovss xmm0, [rax+0x108]` -> `d = [settings+0x108]` (same value as `[+0xb0]`,
  from snapshot `xmm12 = [config+0x488]` for mode 12).
- Threshold at `0x3bd5659..0x3bd5680`:
  - `0x3bd5661: vmulss xmm1, c, [0x94d07ac]` where `0x94d07ac = 66 66 66 3F` = `0.9f`
    (this is the dynamic-res 90% factor, **not** the render scale value; do not patch it for a
    0.9 render-scale preset);
  - `vcmpless`/`vblendvps` at `0x3bd5675`/`0x3bd567a`: `t = (d <= 0.0f) ? 0.9f*c : d`; stored
    at `[rbp-0x2b8]` (`0x3bd5680`).
- Gates: `0x3bd5865: cmp byte [settings+0x22a], 1`; `0x3bd5872..0x3bd5885`: call virtual
  `+0x98` on object from global `0xb1119e8`, then `cmp byte [rax+0x57], 1`; `0x3bd588f..0x3bd589f`:
  `vucomiss c, t; seta r15b` -> boolean `c > t`, stored at `[rbp-0x2c0]`.
- Patch `Dynamic resolution off` at pattern `0x3bd5891`: bytes `0x3bd58a0..0x3bd58a2`
  `0F 97 C7` -> `B7 00 90`, i.e. `41 0F 97 C7` (`seta r15b`) becomes
  `41 B7 00 90` (`mov r15b, 0; nop`). The state byte is therefore always 0.
- State copy at `0x3bd5c15`: 32-byte `[rbp-0x2c0..]` -> `[rbx+0x1488]`, 32-byte
  `[rbp-0x2a4..]` -> `[rbx+0x14a4]`; `0x3bd5c51: setne r15b` if the blocks changed;
  `0x3bd5c55: cmp byte [rbx+0x1488], 1; jne 0x3bd6091`.
  With the patch forcing the low byte to 0, execution always takes `0x3bd6091`: it calls
  `0x3dddb00` on `[rbx+0x14d8]` if non-null, releases `[rbx+0x14d0]` via virtual `+8`, zeroes
  `[rbx+0x14e0]`, and never enters the create/update block `0x3bd5c6b..0x3bd5e2d`
  (`0x3dc9180`, `0x3dc9110`, `0x3dcff00`, `0x3dc8a60`, `0x3dd06f0`, `0x3be2360`).

### 3.2 Fixed-scale dimensions (what actually sizes the frame)

View dimensions are read through virtual calls: object from global `0xb1119e8` -> `+0xb0` ->
`[rax+0x48]` -> `r14`; `[r14]+0xa0` returns width (`0x3bd580f`), `[r14]+0xa8` returns height
(`0x3bd5824`). For 1920x1080 output these are expected to be 1920 and 1080.

At `0x3bd59c7..0x3bd5a53`, for each dimension:

```
uint32 dim  -> double->float conversion via OR+sub 2^52 (0x94d2c70 = 2^52 double)
              qword 0x94d2c70 = 00 00 00 00 00 00 30 43
xmm0 = dim_float * c                 (c broadcast from [rbp-0x2bc], 0x3bd59d9)
xmm0 = xmm0 + 0.5f                   (0x94d1074 = 00 00 00 3F)
int  = trunc_to_int(xmm0)            (vcvttps2dq + 2^31 correction, 0x94d069c = 2^31f
                                      00 00 00 4F, sign mask via vpsrad 31 / vpor)
int  = (int + 3) & ~3                (0x94d1194 = 03 00 00 00, 0x94d2528 = FC FF FF FF)
```

So exact guest formula for each dimension:

```
render_dim = ((int)(dim * c + 0.5f) + 3) & 0xFFFFFFFC
```

The two results are packed as `rdx = width | (height << 32)` (`0x3bd5a4d..0x3bd5a67`) and
passed to virtual `[rsi vtable+0x48]` at `0x3bd5a6e`, where `rsi = [rbx+0xcc8]`. The same
formula is repeated in the no-change branch at `0x3bd5b99..0x3bd5c0d` (there the `+3` comes
from `vpaddd xmm0, xmm0, [0x94dcd00]` = four dwords `3`). No upper or lower clamp is applied
to `c` here.

With `Dynamic resolution off` enabled, `r15b` is forced 0, so the scale used for these
dimensions is exactly `c = [settings+0x1a4]` and the state at `[rbx+0x1488]` is 0.

### 3.3 Dynamic mode (only relevant if the off patch is removed)

When the patch is absent and `c > t` with the gates passing, the state byte is 1 and the
function builds/updates helper objects and dynamic ratios:

- ratio `r = t / c` (`0x3bd5aca: vdivss xmm0, t, [rbp-0x310]` where `[rbp-0x310]` is broadcast
  `c`); if `[rbp-0x254] > 0`, `r = max(r, [rbp-0x254])` (`0x3bd5af4`).
- upper ratio `m = 1.0f`; if `[rbp-0x250] > 0`, `m = min([rbp-0x250], 1.0f)` (`0x3bd5b00..0x3bd5b2a`,
  constant `0x94d0798 = 1.0f`); `xmm1` vs `xmm0` compare at `0x3bd5b60` also gates the final
  `r15b`.
- The local slots used in that block are populated in the helper block at
  `0x3bd5f90..0x3bd604c`: `[rbp-0x250] = [settings+0xb0]` (`0x3bd6044`),
  `[rbp-0x254] = [settings+0x1dc] / 1000.0f` (`0x3bd600a`; `1000.0f` at `0x94d0688`),
  `[rbp-0x258] = [settings+0xc8] / 1000.0f` (`0x3bd5fd7`), plus a 16-byte init from
  `0x94e2320 = [0.001f, 0.0f, 0.0f, -1.0f]` (`0x3bd5f80`).
- Helper calls in the active branch: `0x3dc9180`, `0x3dc9110`, `0x3dcff00`, `0x3dc8a60`,
  `0x7ed7050`, `0x3be2360`; object sizes `0x4a8` and `0x7a8`, state `0x948`; objects at
  `[rbx+0x14d0]`/`[rbx+0x14d8]`/`[rbx+0x14c8]`.
- Other constants in this function: `0x94d069c` 2^31f, `0x94d2c70` 2^52 double, `0x94d1074`
  0.5f, `0x94d1194` 3, `0x94d2528` `0xFFFFFFFC`, `0x94d0798` 1.0f, `0x94e2320` 0.001f/0.0/0.0/-1.0,
  `0x94d0688` 1000.0f, `0x94d07ac` 0.9f; `[settings+0x80]` default `0x40` (`0x3bd56a3..0x3bd5765`).

Implication for 0.9/1.0: keep `Dynamic resolution off` enabled. If it is disabled, 1.0 (and
0.9 when `d <= 0`, because `0.9*c < c`) satisfies `c > t` and would activate the dynamic
path/helper state instead of a fixed scale; the dynamic path has its own 0.9/1.0 clamps above
and was not runtime-analyzed here.

4. Second render-scale consumer: function `0x7c8e270`
----------------------------------------------------

A full scan for float instructions reading `[reg+0x1a4]` after the render-settings pointer was
verified to yield exactly three direct reads tied to the settings singleton (`0x9e319e0`):

- `0x3bd562e` (dynamic-res controller, §3);
- `0x7c8e7f9` and `0x7c8e82a` in function `0x7c8e270` (frame `sub rsp, 0x268`; allocates
  many render/resource sub-buffers via `0x3b72530`/`0x3b727e0`, calls
  `0x3dd0200`/`0x3dd0240`/`0x3dd0210`, `0x79f7570`, and reads settings via guarded global
  `0x9e319e0` at `0x7c8e7c8`/`0x7c8e7f2`/`0x7c8e823`).

Exact code at `0x7c8e7d8..0x7c8e878`:

```
eax = [rbp-0x278]                         ; width or height input
xmm0 = (float)eax
xmm0 = xmm0 * [settings+0x1a4]            ; c
eax = (int)xmm0                           ; vcvttss2si
eax = (eax + 3) & ~3
if (eax < 5) eax = 4                      ; cmp eax,5 ; cmovb eax,4  (min 4 pixels)
... same for [rbp-0x274] (second dimension) at 0x7c8e818..0x7c8e872
```

So the same `(dim*c + rounding) & ~3` sizing applies to these scene/render sub-targets, with
a minimum of 4 pixels. `1.0` simply returns the input dimensions (1920x1080); `0.9` returns
1728x972 for 1920x1080. No upper bound or `c <= 1.0` assertion was found in either consumer.
(Other `[reg+0x1a4]` float accesses in the image belong to unrelated classes; the three above
were tied specifically to the render-settings singleton pointer.)

5. Supported range and 0.9 / 1.0 validity
----------------------------------------

- **Statically supported:** `c` is an unconstrained binary32 float in the traced path. There is
  no range check in `0x1b44ea0` between the mode-12 source read (`0x1b45569`) and the store
  (`0x1b4586e`). Both consumers apply the same positive-dimension formula; the sizing function
  clamps only tiny results to 4 pixels.
- **0.9 and 1.0 are valid IEEE-754 floats and patch bytes:** `0.9f = 6666663F`,
  `1.0f = 0000803F`; applying `CDCC4C3F -> 6666663F` / `0000803F` at `0x94E3138` gives exactly
  `0.899999976` / `1.0` to the guest. No NaN/denormal/assumption issue.
- **No evidence that post-fx/TAAU rejects 0.9 or 1.0:** the guest code we traced consumes only
  the resulting render-target dimensions; at 1.0 the internal render size equals the 1080p
  view/output. The post-fx (`eb327e4a9a3a8d57` uber post shader in the shader layer) and TAAU
  (`37eda09a71af8251`) operate on those render targets; their SPIR-V/shaders are not part of
  this `eboot` analysis, so we cannot prove from static guest code whether TAAU is skipped or
  still runs jitter/accumulation at 1:1, nor whether any post-fx shader has an untested 1.0
  branch. Existing 0.8 data and continuity of the formula are the only evidence of safety;
  **runtime validation is required**.
- **Upper bound:** 1.0 is the highest scale where internal == output. Values >1.0 would
  supersample (render dims > 1920x1080) and have no clamp found, but are untested and outside
  the supported/validated range; do not ship >1.0.
- **Lower bound:** 0.5 is the smallest shipped preset; smaller positive values are
  mathematically accepted by the formula (except the 4-px floor on the sizing path), but not
  validated visually.
- **Rounding limit:** the `+3 & ~3` step means scales that do not land on multiples of 4 can
  round dimensions up by up to 3 px (e.g. 0.95 -> 1824x1028, 0.75 -> 1440x812, 0.85 ->
  1632x920). 0.5, 0.7, 0.8, 0.9 and 1.0 all land on exact multiples of 4 at 1920x1080.

6. Dimensions, native 0.8 vs 1.0 and expected GPU cost
------------------------------------------------------

Computed with float32 multiplication, `+0.5f`, truncation and `+3 & ~3` for 1920x1080 output
(the exact formula of §3.2):

| Scale | Float bytes | Internal resolution | Pixels | Upscale factor | Pixels vs 0.7 | Pixels vs 0.8 |
| ---: | --- | --- | ---: | ---: | ---: | ---: |
| 0.5 | `0000003F` | 960x540 | 518,400 | 2.000x | 0.510x (-49.0%) | 0.391x |
| 0.7 | `3333333F` | 1344x756 | 1,016,064 | 1.4286x | 1.000x | 0.766x |
| 0.8 | `CDCC4C3F` | 1536x864 | 1,327,104 | 1.250x | 1.306x (+30.6%) | 1.000x |
| 0.9 | `6666663F` | 1728x972 | 1,679,616 | 1.111x | 1.653x (+65.3%) | 1.266x (+26.6%) |
| 1.0 | `0000803F` | 1920x1080 | 2,073,600 | 1.000x | 2.041x (+104.1%) | 1.563x (+56.3%) |

- **0.8 "clarity":** 1536x864 upscaled 1.25x is the PS5-base-style scale; 0.8 has 30.6% more
  pixels than 0.7 (so the TAAU reconstruction has less spatial upscaling), and 1.25x vs 1.43x
  linear scale should visibly improve fine text/hair/skin edge definition. No dot-by-dot
  quantitative clarity measurement exists in the repo (only the single-run fps note and the
  0.7 screenshots in `docs/media/`), so treat "sharper than 0.7" as expected + qualitatively
  reported, not measured here.
- **1.0 = native:** 1920x1080 internal equals the 1080p video-out; no spatial upscale is
  needed. It has 56% more pixels than 0.8 and 104% more than 0.7. If the game still runs its
  TAAU/AA accumulation at 1:1, expect an AA image rather than a raw no-AA image; verify
  visually whether TAAU is bypassed or still active (not determined from eboot alone).
- **Expected GPU cost:** fill-rate / bandwidth-bound passes scale with pixel count (~2.04x
  0.7 and ~1.56x 0.8 at 1.0; ~1.65x 0.7 and ~1.27x 0.8 at 0.9). Vertex/geometry, shadow-map
  atlas work (shadow resolution is controlled by the separate shadow slots, not render scale),
  crowd (already disabled) and fixed CPU submission remain roughly constant. Render-target
  memory for scale-sized buffers also increases roughly with pixel count.
- **Existing measurements (cited, not new):** current default 0.7 is documented at ~59.5 fps
  median / 60.0 mean in tutorial fights on the RX 5700 XT / amdvlk 26.12.1, 1080p; 0.8 is
  documented as ~49-53 fps in one tutorial run (not default; older config context; not a
  current full-shadow/interval-1 A/B). There is **no measured 0.9 or 1.0 run** in the repo.
- **Rough projection only:** fitting a simple `T = fixed + k * pixels` model to 0.7 ≈ 59.5 fps
  (16.8 ms) and 0.8 ≈ 49-53 fps (18.9-20.4 ms) gives ~21-25 ms (~41-47 fps) at 0.9 and
  ~24-29 ms (~34-42 fps) at 1.0 on that single-run calibration. This ignores CPU/GPU gap,
  shadows, VRAM pressure and run-to-run drift; it is a planning estimate, not a claim. Both
  0.9 and 1.0 are expected to be clearly below 0.8 in fights on RX 5700 XT; keep 0.7 default.

7. Applied preset files and byte-level patches (2026-12-23)
----------------------------------------------------------

Added at repository root:

- `ufc6-visual-01.004.quality09.json` — 9,514 B, SHA-256
  `ec65b311aad3322da4588c83a1376fdf09da19f1a1fd19f3c14f1b95f32c372a`. Byte copy of current `ufc6-visual-01.004.json`, with the
  last render-scale mod changed to:

```json
{
  "name": "Render scale constant 0.9 (experimental)",
  "type": "checkbox",
  "enabled": true,
  "memory": [
    {
      "offset": "0x94E3138",
      "off": "CDCC4C3F",
      "on": "6666663F"
    }
  ]
}
```

- `ufc6-visual-01.004.quality10.json` — 9,514 B, SHA-256
  `f69542507081ddd47dfe88d31b588e92c0349578c81146419aa42477454d2a2e`. Same copy with:

```json
{
  "name": "Render scale constant 1.0 (native 1080p)",
  "type": "checkbox",
  "enabled": true,
  "memory": [
    {
      "offset": "0x94E3138",
      "off": "CDCC4C3F",
      "on": "0000803F"
    }
  ]
}
```

Copied from the current default, not from the earlier temp candidates: all other mods are
identical to `ufc6-visual-01.004.json`, including `Dynamic resolution off` enabled, the
legacy-named retarget `Render scale fixed 0.5 (retarget 08 -> 0x94E3138)` enabled, `No film
grain` enabled, filmic/vignette/lens dirt/motion blur restored, all `Shadows quarter` pairs
disabled (full shadows), `No depth of field` disabled (DOF on), `No crowd + no crowd
animation` enabled, `Real-time game speed v3` enabled, `Fight at the PS5 pace` disabled,
the legacy `Render scale fixed 0.8 (NAO TESTADO)` disabled, and all three `Skip intro` mods
enabled (`offset` `0x57305C0`, `0x57305D0`, `0x5730240`; `off`
`31c0c3cccccccccccccccccccccccccc` -> `on` `b801000000c3cccccccccccccccccccc`).

Byte-level verification against `%TEMP%\eboot-flat.bin`:

- Retarget mod at `0x1b453d6`: 32-byte `off` matches; applying it changes `0x1b453e2..0x1b453e8`
  to `48 8D 15 4F DD 99 07` -> target `0x94E3138`.
- Constant slot at `0x94E3138`: original `CD CC 4C 3F`; `0.9` bytes `66 66 66 3F` and `1.0`
  bytes `00 00 80 3F` produce `0.899999976` and `1.0`.
- Every enabled `off` pattern in both new files matches the flat image. The only non-matching
  entry is the pre-existing disabled legacy `Render scale fixed 0.8 (NAO TESTADO)` mod, which
  is also non-matching in the shipped default.
- Earlier temp candidates (`%TEMP%\ufc6-renderscale\*.json`, SHA-256 `cf706e53…` /
  `b620ccfb…`) were built before the skip-intro mods were added and were **not** shipped;
  the repository files above are the current-default copies with the final hashes.

8. Applied integration and verification (2026-12-23)
----------------------------------------------------

### 8.1 Visual presets (root)
1. Added `ufc6-visual-01.004.quality09.json` and `ufc6-visual-01.004.quality10.json` as in §7.
2. All enabled `off` patterns verified against `eboot-flat.bin`; full emulator-log confirmation
   is still pending a game run (not performed here). On the real eboot, equivalent check:
   `python tools/verify-patches.py --strict` (or `port_patches.py validate`).
3. Added `tools/smoke_check.py` invariants: both files must differ from default only in the
   render-scale constant mod `name`/`on`; constant/retarget must be enabled.

### 8.2 `jogar.ps1` and `precarregar-cache.ps1` (applied)
- `ValidateSet('0.5','0.7','0.8')` -> `ValidateSet('0.5','0.7','0.8','0.9','1.0')` in both.
- Profile quality allowlist includes `'0.9','1.0'`; `$qualityPatchName` maps
  `'0.9' -> 'ufc6-visual-01.004.quality09.json'`,
  `'1.0' -> 'ufc6-visual-01.004.quality10.json'`; `$shippedPatches` includes both.
- `Test-VisualPreset` checks `Render scale constant 0.9 (experimental)` / `6666663F` and
  `Render scale constant 1.0 (native 1080p)` / `0000803F`; 0.9/1.0 require `enabled: true`
  (only 0.8 retains the disabled exception). `precarregar-cache.ps1` also checks `on`.
- Tested in Windows PowerShell 5.1: `-Quality 1.0` binds as `1.0`; `-Quality 1` fails
  `ValidateSet`, so always pass `1.0`.
- User-facing messages document `0.5/0.7/0.8/0.9/1.0`.

### 8.3 `tools/ufcprofile.py` (applied)
- `QUALITY_VISUAL_PATCH`, `QUALITY_SCALE_MOD`, `KNOWN_PATCH_SHA256`, `QUALITY_DESCRIPTIONS`
  include `0.9`/`1.0`; `create --quality` choices include `0.9, 1.0`; validation/leaderboard
  error texts and helper comments mention `0.5/0.7/0.8/0.9/1.0`.
- `cmd_apply` now prints `-Quality {quality:.1f}` (so 1.0 is not printed as invalid `1`);
  verified via `--selftest`.
- `--selftest` extended with 0.9/1.0 fixtures, create/validate/apply checks, wrong `on` and
  disabled-mod rejection; `python tools/ufcprofile.py --selftest` passes.

### 8.4 Profiles and ancillary tools (applied)
- Added `profiles/quality-09.ufcprofile.json` and `profiles/quality-10.ufcprofile.json`
  (based on current default-07 env, 75 keys, full shadows, skip-intro presets; patch_files
  hashes above). Both pass `validate --check-files`; existing profiles also still pass.
- Updated quality/patch lists in `tools/companion_server.py`,
  `tools/flight_recorder.py`, `tools/game_smoke.ps1`, `tools/optimize_play.ps1`,
  `tools/release.py`, `Instalar-UFC6-AMD.ps1`, `tools/validate_repo.py`.
- Updated `Iniciar-UFC6-AMD.cmd` and `Otimizar-Jogar.cmd` to accept positional/`-Quality`
  `0.9`/`1.0` (and aliases `9`/`10`), `0.8` where missing, map to the new presets, and print
  help; the Iniciar interactive prompt keeps `[1] 0.7` / `[2] 0.5` and notes `-Quality
  0.8|0.9|1.0` for experimental presets.
- Tests updated/passing: `python tools/ufcprofile.py --selftest`,
  `python tools/smoke_check.py` (6/6), `python tools/validate_repo.py`,
  `python tools/test_launchers.py` (40 passed, including 0.9/1.0 dry-run, profile and wrapper
  tests), `tools/verify-patches.py --selftest`, `tools/bench.py --selftest`,
  `tools/companion_server.py --selftest`, `tools/flight_recorder.py --selftest`.

### 8.5 Launcher (`ufc6/launcher`) — not modified
- The external source tree `../ufc6rel/src/KytyPS5-UFC6-v135/ufc6/launcher` exists and matches
  the shipped `UFC6-Launcher.exe` (517,120 B, `87de273f…`), but neither
  `C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\...\vcvars64.bat` nor
  another MSVC `vcvars64.bat` is installed on this host (`cl` not found). `build.cmd` cannot
  run safely, so the launcher source, `source/kytyps5-ufc6-rdna1.patch` and the binary were
  left unchanged.
- Consequently `UFC6-Launcher.exe` still exposes only `0.7 Default`, `0.5 Fast`, `0.8 Sharp`
  and `VISUAL_PATCH_NAME[3]`; scripts/wrappers/profiles support `-Quality 0.9|1.0`. This is the
  documented fallback for this delivery. If MSVC Build Tools become available later, apply the
  earlier plan: append `LQ_QUALITY_09`/`LQ_NATIVE_10` enums (keep 0/1/2 values), `nvals 3 -> 5`
  with labels, `VISUAL_PATCH_NAME[5]`, `q > LQ_NATIVE_10` bound, update checks 9050-9055,
  rebuild `build.cmd`, run `--selftest`, verify UTF-16 strings, and refresh
  `source/kytyps5-ufc6-rdna1.patch` and hashes.

9. Validation matrix, fps and visual quality criteria
------------------------------------------------------

Baseline/host: RX 5700 XT (RDNA1, gfx1010), amdvlk 26.12.1, Windows, 1920x1080 fullscreen,
current `jogar.ps1` env (`KYTY_FSR_VERSION=3`, `KYTY_FSR_SHARPNESS=0.0`, `KYTY_SHADOW_INTERVAL=1`,
`KYTY_PORTABILITY_FORCE=1`, FSR dir/shaders as shipped), warm `_PipelineCache`, `--fxaa false`,
no HDR. Do **not** attribute fixed-scale results while `Dynamic resolution off` is disabled or
`KYTY_SHADOW_INTERVAL`/preset shadows differ between rows; record all env/patch hashes per run.

| Row | Preset | Render scale / internal | Dynamic res | Shadows / DOF / grain | Purpose |
| --- | --- | --- | --- | --- | --- |
| A | `ufc6-visual-01.004.json` | 0.7 / 1344x756 | off | full / on / off | current default baseline |
| B | `ufc6-visual-01.004.quality08.json` | 0.8 / 1536x864 | off | full / on / off | 0.8 clarity reference (current file, constant mod disabled) |
| C | `ufc6-visual-01.004.quality09.json` | 0.9 / 1728x972 | off | full / on / off | applied 0.9 experimental (not yet game-run validated) |
| D | `ufc6-visual-01.004.quality10.json` | 1.0 / 1920x1080 | off | full / on / off | applied 1.0 native experimental (not yet game-run validated) |
| E | optional `quality08` with explicit `CDCC4C3F` constant mod enabled | 0.8 / 1536x864 | off | full / on / off | sanity check that enabled no-op = disabled original |

Functional/patch checks each row:
1. `python tools/verify-patches.py` (or `port_patches.py validate --strict`) against `eboot.bin`
   passes for the preset; every enabled `off` matches and every disabled mod is ignored.
2. Emulator log's game-patch lines report the selected patch file and show the constant mod
   (`Render scale constant 0.9 (experimental)` / `1.0 (native 1080p)`) and the retarget mod
   applied, with no rejected/not-found edit for them; `cheat`/`applied` summary has 0
   Error/Fatal and no crash/early exit.
3. `Dynamic resolution off` is present in the applied list; no dynamic-res helper activity.
4. Optional resolution confirmation: compare known 1920x1080 view with guest/emulator log or
   visual overlay if it reports render size; otherwise use 100% crops (see below).

Performance matrix (per row, same route/scene):
- Use the 252 s replay / tutorial HUD interval-24 method from `docs/FIDELITY-AB.md` (or an
  equivalent fixed fight clip); warm cache; 3 runs per row, report median fps, p95 ms,
  `gpu-busy`/`gpu-gap` (and `game%`) per interval. Record FSR/PSSR activity lines (`FSR:`,
  `FSR inputs:`, `PSSR2:`) to know whether FSR ran.
- Acceptance guidelines (derive from tests below; thresholds are targets, not measurements):
  - A (0.7) must remain the default and must not regress; B (0.8) must reproduce its existing
    ~49-53 fps class or document the current delta.
  - C (0.9): adopt as an experimental option only if it passes functional checks, shows no
    visual regressions, and is judged worthwhile; expect lower fps than B (pixel ratio 1.266).
    If median tutorial-HUD fps falls below ~45 fps or p95 worsens materially, label it
    "experimental, not for 60 fps" and keep it out of default/launcher promotion.
  - D (1.0): treat as manual/benchmark/native only unless it stays above ~40 fps median in
    the same scene with no memory/pipeline issues; expect ~34-42 fps by the rough pixel model.
    Do not make it default. If VRAM pressure/out-of-memory or hitches appear, ship no 1.0
    preset at all and document it as unvalidated.
  - Thresholds are proposals derived from pixel ratios and existing measurements, not new
    measured results; record the actual numbers.

Visual-quality matrix (per row, same camera/time, PNG lossless capture of the game window):
- Capture at least: pause/settings menu text; tutorial HUD text; a close-up hair/skin/glove
  shot; arena ropes/cage mesh and floor logos; a fast-strike frame pair (temporal ghosting).
- Evaluate at 100% crop: text/UI edge sharpness, fine hair/skin aliasing and shimmer,
  specular sparkle, TAAU ghosting/smear on motion, shadow edge softness/artifacts, DOF bokeh
  and vignette behavior, color/contrast consistency (no black/white frames, no missing
  textures), and temporal stability over a burst (flicker/pumping).
- Expected ordering: clarity 0.5 < 0.7 < 0.8 < 0.9 < 1.0, with diminishing returns as the
  upscale factor approaches 1.0 and TAA temporal softness remains; 1.0 must show no upscaling
  artifacts and must not look softer than 0.9. If 1.0 looks no sharper than 0.8 or introduces
  AA/ghosting differences, record that and keep 0.8 as the practical ceiling. Compare against
  existing `docs/media/fidelity-*` captures only with the same scene/conditions.
- Also verify DOF, filmic/vignette/lens dirt/motion blur still work at 0.9/1.0 (no
  resolution-dependent post-fx failure) and that no new shader/pipeline errors appear in the
  log (translated permutation count may increase with new resolutions; allow warm-up).

Rollback rule: if any row fails functional checks, shows post-fx/TAAU artifacts, or causes
instability, keep the shipped 0.7/0.5/0.8 files and the existing scripts unchanged; 0.9/1.0
remain experimental manual/-Quality/profile presets only (not default, not launcher). All new
preset/profile/tool work passed static/script tests listed in §8.4; no game launch was run,
so runtime validation and fps/visual captures remain pending.

10. Open questions / not proven statically
------------------------------------------

- Whether the active game graphics preset is always mode 12 (`esi=13`) across all menus,
  modes and settings changes; existing 0.7/0.8/0.5 runs work, but mode 12 is only confirmed
  indirectly. Other modes (`0..17`) have their own `[config+0x340..0x394]` source fields and
  are not affected by the retarget.
- Whether TAAU (`37eda09a71af8251`) or the uber post shader (`eb327e4a9a3a8d57`) is skipped at
  scale 1.0 or still runs jitter/accumulation, and whether its quality/perf behavior differs at
  1.0; requires runtime trace/visual A/B (and shader/REA analysis of guest GPU commands).
- The exact semantic of `[settings+0x1a4]` consumers reached indirectly through copied settings
  pointers (only the direct reads `0x3bd562e`, `0x7c8e7f9`, `0x7c8e82a` were traced).
- Dynamic-resolution behavior with `c=0.9/1.0` when the off patch is removed (threshold ratio
  clamps above); not validated and not needed for fixed presets.
- Real 0.9/1.0 fps and visual measurements (none exist today); all cost statements above are
  pixel-count calculations or rough projections from the historical 0.7/0.8 notes. The new
  presets are shipped as experimental; the launcher does not yet expose them.
