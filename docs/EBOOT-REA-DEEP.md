# Guest `eboot` render functions — deep static analysis

Scope: PPSA23566 01.004 guest `eboot.bin` (ELF64, truncated section header table) render
settings, dynamic resolution, post effects, shadows, DOF and crowd job. This follows
`docs/REA-RENDER-ANALYSIS.md` with function-level disassembly evidence.

## 0. Method, address mapping and limits

- REA MCP was **not exposed** in this session (`mcp 'REA' not available`). No REA/Ghidra
  decompilation is claimed here.
- Analysis was done with Python 3.14 + Capstone 5.0.7 against the flat image made from the
  original `eboot.bin` bytes at file offset `0x4000` (`eboot-flat.bin`, 179,175,516 bytes).
- ELF program headers from the original `eboot.bin` were used to validate the flat mapping:
  the executable/data segments containing every address analyzed here satisfy
  `flat_index = p_offset - 0x4000 = p_vaddr` (PT_LOAD 0: vaddr `0..0x7ed862c`; PT_LOAD 1:
  vaddr `0x7edc000..0x97a4ea4`; PT_LOAD 3: vaddr `0x97a0000..0x9d310f0`).
  Segment 7 has `memsz 0x18fcb30` at vaddr `0x9d34000`, so its BSS tail
  (`0x9e337c0..0xb630b30`) is **not file-backed**; runtime-initialized globals in that range
  are referenced only by address below and their initial flat bytes were not treated as data.
- All enabled byte patterns in `ufc6-visual-01.004.json` were checked against the flat image;
  every pattern matches exactly. The disabled legacy "Render scale fixed 0.8 (NAO TESTADO)"
  entry does not match the current image and is not used.
- Patch JSON `offset` is the start of the raw byte-match pattern, not always an instruction
  boundary (e.g. `0x3bd5891`, `0x1b453d6`). Actual changed bytes are listed explicitly.
- Function starts from the earlier prologue scan are +4 bytes into the standard
  `push rbp; mov rbp,rsp` prologue. True starts in this file are `0x3bd55a0`, `0x3ca9a60`,
  `0x79fc600`, `0x1b44ea0`, `0x4a14a00`, `0x4a1e4b0`. `0x4a1e9a0` is a separate thunk after the
  `0x4a1e4b0` constructor, not inside it.
- No game launch, runtime trace, or GPU timing was performed. Performance statements are
  either code-path facts (no extra dispatch in a branch) or citations to existing repo A/B
  docs; they are not new measurements.

---

## 1. Render-settings snapshot: `0x1b44ea0`

This large function copies per-preset configuration from a config object (`r14`) into the
runtime render-settings singleton (pointer loaded from global qword `[0xa21f798]`) and
several other singletons (`[0xa21f7a8]`, `[0xa21f798]`). It is the common source for render
scale, DOF and the five shadow slots patched by the visual JSON.

### 1.1 Preset index and switch tables

- Preset selector: `dword [rax + 0x1c]`; `esi = [rax+0x1c]`, `ebx = esi - 1`, valid range
  `ebx <= 0x11` (18 cases, `esi = 1..18`).
- Switches are `movsxd rdx,[table + rbx*4]; add rdx,table; jmp rdx` with 32-bit relative
  tables. Tables used here:
  - render scale: `0x95345f4`
  - shadow group 1 (`[settings+0x474]`): `0x95348c4`
  - shadow group 2 ("Low", `[settings+0x4b0]`): `0x953490c`; second stage `0x9534954`
  - shadow group 3 ("Medium", `[settings+0x6d4]`): `0x953499c`; second stage `0x95349e4`
  - shadow group 4 ("High", `[settings+0x5d0]`): `0x9534a2c`; second stage `0x9534a74`
  - shadow group 5 ("Ultra", `[settings+0x74c]`): `0x9534abc`; second stage `0x9534b04`
- Every visual patch that targets a mode targets **case 12** (`ebx = 12`, `esi = 13`):
  render scale case target `0x1b453de`; shadow group 2 `0x1b46ad4`; group 3 `0x1b46c6d`;
  group 4 `0x1b46e06`; group 5 `0x1b46f9f`. The 0.7 render scale is observed to work in
  existing runs, consistent with case 12 being the active mode index.

### 1.2 Render scale and render-scale retarget

- Selected scale path (case 12): `0x1b453de vmovaps xmm12,xmm0;
  0x1b453e2 lea rdx,[r14+0x380]; 0x1b453e9 vmovaps xmm2,xmm14;
  0x1b453ed jmp 0x1b454e4`. At `0x1b45569`: `vmovss xmm1,[rdx]`.
  So original source for this mode is the per-preset float `[r14+0x380]`.
- Patch `Render scale fixed 0.5 (retarget 08 -> 0x94E3138)` starts at pattern `0x1b453d6`
  (mid-instruction) and changes `0x1b453e2..0x1b453e8`:
  `49 8d 96 80 03 00 00` (`lea rdx,[r14+0x380]`) ->
  `48 8d 15 4f dd 99 07` (`lea rdx,[rip+0x799dd4f]` -> absolute `0x94e3138`).
- Static value at `0x94e3138`: `cd cc 4c 3f` = float `0.8f` (`0x3f4ccccd`).
  Patch `Render scale constant 0.7` changes `0x94e3138` bytes `cd cc 4c 3f` ->
  `33 33 33 3f` = `0.7f`. Performance preset writes `00 00 00 3f` = `0.5f`.
- Result storage at `0x1b4586e`: `vmovss [rax+0x1a4],xmm1` (the chosen render scale read by
  the dynamic-resolution function in §2). `0x1b45876/0x1b4587e` also write
  `[rax+0x108] = [rax+0xb0] = xmm12`, where `xmm12 = xmm0 = [r14+0x488]` before the switch
  (source load `0x1b452a9 vmovss xmm0,[r14+0x488]`).
- The retarget changes only the mode-12 branch. If another `[settings+0x1c]` index is active,
  the retarget and the `0x94e3138` constant do not affect this scale selection.

### 1.3 Depth of field (DOF)

- Original at `0x1b4518f`: `41 8b 8e 08 07 00 00` = `mov ecx,dword ptr [r14+0x708]`.
- Next instructions:
  - `0x1b45196 mov rdx,[rip+0x86da60b]` (loads runtime singleton pointer from `0xa21f7a8`)
  - `0x1b4519d mov dword ptr [rdx+0x208], ecx`
- Patch `No depth of field (01.004)` at pattern `0x1b4518f`:
  `41 8b 8e 08 07 00 00` -> `b9 00 00 00 00 66 90`
  (`mov ecx,0; nop`) = 7 bytes. Net effect: DOF parameter at `[settings_ptr+0x208]` is
  always `0.0f`; the rest of the snapshot function still runs.

### 1.4 Shadow / resolution slots and shadow-quarter math

Five parallel integer slots are written to the runtime settings object with these exact
defaults and mode-12 source fields:

| JSON label | store instruction | slot | fallback default | mode-12 field | source-level fallback field |
|---|---|---|---|---|---|
| (unpatched group 1) | `0x1b46a3b` | `[settings+0x474]` | `0x100` | `r14+0x650` (second stage `0x1b47704`) | not traced (unpatched) |
| Low | `0x1b46bd4` | `[settings+0x4b0]` | `0x100` | `r14+0x6a0` at `0x1b46ad4` | `[r14+0x668]` via `rcx` |
| Medium | `0x1b46d6d` | `[settings+0x6d4]` | `0x200` | `r14+0x330` at `0x1b46c6d` | `[r14+0x2f8]` via `rcx` |
| High | `0x1b46f06` | `[settings+0x5d0]` | `0x400` | `r14+0x510` (`0x1b46e06`; second stage `0x1b4772e` reloads `[r14+0x510]`) | `[r14+0x4d8]` via `rcx` |
| Ultra | `0x1b470af` | `[settings+0x74c]` | `0x800` | `r14+0x3d0` at `0x1b46f9f` | `[r14+0x398]` via `rcx` |

Original flow for each group: if the mode-selected dword is non-negative, the second switch
loads that value and stores it; if negative, the fallback loads the group base dword
(`[rcx]`), and if that is negative the default (`0x100/0x100/0x200/0x400/0x800`) is used.
`0x1b46e06..0x1b46f06` is the High path; `0x1b46efa` is its fallback.

Shipped `Shadows quarter (01.004): High (mode 12)` at pattern start `0x1b46e06`, changed
bytes at `0x1b46e06..0x1b46e17`:
- `0x1b46e06`: `49 8d 96 10 05 00 00` (`lea rdx,[r14+0x510]`) ->
  `41 8b 96 10 05 00 00` (`mov edx,[r14+0x510]`)
- `0x1b46e0d`: `83 3a 00; 0f 89 b4 00 00 00; e9 df 00 00 00` (cmp/jns/jmp) ->
  `c1 fa 02` (`sar edx,2`); `0f 88 e4 00 00 00` (`js fallback 0x1b46efa`);
  `e9 e8 00 00 00` (`jmp 0x1b46f03`, the `cmovns` in the patched fallback block).
- Patched result for non-negative mode value: `slot = (int32)[r14+0x510] >> 2` (arithmetic
  shift, i.e. floor divide by 4); sign of the shifted value routes negative to fallback.
- Fallback patch at `0x1b46efa` changes
  `8b 11; b9 00 04 00 00; 85 d2; 0f 49 ca; 89 88 d0 05 00 00` ->
  `8b 11; 31 c9; b5 01; c1 fa 02; 0f 49 ca; 89 88 d0 05 00 00`:
  `edx = [rcx]` (`rcx = r14+0x4d8`), `ecx = 0x100`, `edx >>= 2`, `ecx = (edx >= 0 ? edx : 0x100)`,
  `[settings+0x5d0] = ecx`. So the fallback default is quartered from `0x400` to `0x100`.
- Other pairs (disabled) use the identical shape with per-group defaults quartered:
  Low fallback `0x40` (was `0x100`), Medium `0x80` (was `0x200`), Ultra `0x200` (was `0x800`).
- Because the code stores 5 parallel slots and only the High pair is enabled in the shipped
  JSON, only `[settings+0x5d0]` is quartered; `[settings+0x474/+0x4b0/+0x6d4/+0x74c]`
  remain as configured. Existing renderer code reads several of these slots
  (`0x79fc2ed` reads `[r13+0x4b0]`, `0x79fc37e` reads `[r13+0x474]`, `0x79fc3f9` reads
  `[r13+0x74c]`) confirming they are consumed picture settings, consistent with the
  "Shadows quarter" naming.

---

## 2. Dynamic-resolution controller: `0x3bd55a0`

This per-frame function updates render-resolution state stored at `[rbx+0x1488..]` and
creates/tears down helper objects. It calls virtual methods on the view/device context
(`[r14] +0xa0/+0xa8` return width/height; `[rsi]+0x48` receives packed dimensions).

### 2.1 Threshold and gate logic

- Reads `c = [settings+0x1a4]` at `0x3bd562e` (render scale written in §1.2) into
  `[rbp-0x2bc]`; reads `d = [settings+0x108]` at `0x3bd566d`.
- Computes threshold at `0x3bd5659..0x3bd5680`:
  - `xmm1 = c * 0.9f` using constant `0x94d07ac` = `66 66 66 3f` (`0.9f`);
  - `vcmpless xmm2, d, 0`; `vblendvps xmm0, d, xmm1, xmm2`:
    `t = (d <= 0.0f) ? 0.9f * c : d`;
  - stores `t` at `[rbp-0x2b8]`.
- At `0x3bd588f..0x3bd58a3` compares `c > t` (`vucomiss xmm0,[rbp-0x2b8]; seta r15b`)
  and stores boolean `[rbp-0x2c0]=r15b`.
- Additional gates before and after:
  - `[settings+0x22a] == 1` required at `0x3bd5865`; otherwise `r15d=0`.
  - virtual call at `0x3bd587f` on object from global `0xb1119e8`, then
    `cmp byte [rax+0x57],1` at `0x3bd5885`; otherwise zero.
  - `r15b` is later ANDed with the input-changed byte `[rbp-0x258]` and a
    `xmm1 != xmm0` compare (`0x3bd5b59..0x3bd5b83`), then stored as the final low byte
    `[rbp-0x2c0]`.
- Patch `Dynamic resolution off` pattern start `0x3bd5891`; changed bytes:
  `0x3bd589f: 41 0f 97 c7` (`seta r15b`) -> `0x3bd589f: 41 b7 00 90`
  (`mov r15b,0; nop`; byte diffs at `0x3bd58a0..0x3bd58a2`). `r15b` is now always `0`.

### 2.2 Effect of the forced boolean

- State block `[rbp-0x2c0..]` is copied at `0x3bd5c15` and written to `[rbx+0x1488]`
  (`0x3bd5c38`) and `[rbx+0x14a4]` (`0x3bd5c40`). `0x3bd5c51` sets changed flag `r15b` if
  the 64 bytes differ from the previous state.
- `0x3bd5c55: cmp byte [rbx+0x1488],1; jne 0x3bd6091`. With the patch forcing the low byte
  to 0, execution always takes `0x3bd6091`: it releases `[rbx+0x14d0]` and `[rbx+0x14d8]`
  and zeroes `[rbx+0x14e0]`, and never enters the create/update block
  `0x3bd5c6b..0x3bd5e2d` (which calls `0x3dc9180`, `0x3dc9110`, `0x3dcff00`, `0x3dc8a60`).
  Thus the dynamic-resolution helper/state update fits "dynamic resolution off".
- With the patch absent, when `c > t` (and gates pass) the state byte is 1 and the block
  builds a new resolution object at `[rbx+0x14d0]` / `[rbx+0x14d8]` using
  `[rbx+0x14b0]`, `[rbx+0x14bc]`, `[rbx+0x14c0]`, etc.

### 2.3 Resolution math in the same function

- Dimensions: view width/height read via virtual `+0xa0`/`+0xa8` at `0x3bd580f/0x3bd5824`
  into `[rbp-0x2a8]`/`[rbp-0x2a4]`, then packed into `rdx` and passed to
  `[rsi vtable+0x48]` at `0x3bd5a6e`.
- Scale application at `0x3bd59c7..0x3bd5a4d`:
  `dim = (int)(dim * scale + 0.5f)`, then `(dim + 3) & ~3` (constants: `0.5f` at
  `0x94d1074`, `3` at `0x94d1194`, mask `0xfffffffc` at `0x94d2528`). The `vcvttps2dq`
  path with `vsubps 2^31` and sign mask handles negative inputs.
- Clamp logic at `0x3bd5b00..0x3bd5b2a`: if a query-struct value `[rbp-0x250] > 0`,
  `scale = min(value, 1.0f)` (constant `1.0f` at `0x94d0798`), else `scale = 1.0f`.
  If `[rbp-0x254] > 0`, minimum ratio `max(ratio, [rbp-0x254])` at `0x3bd5af4`.
- Other constants used by this function: `0x94d069c` = `0x4f000000` (2^31 float for signed
  conversion), `0x94e2320` = `0.001f` (loaded into `[rbp-0x258]` at `0x3bd5f80`),
  `0x94d0688` = `1000.0f` (two `/1000` conversions at `0x3bd5fcf` and `0x3bd6002` for
  timing fields `[settings+0xc8]` and `[settings+0x1dc]`).
- `[settings+0x80]` if zero uses default `0x40`, else its value; stored into the copied
  state (`0x3bd56a3..0x3bd5765`).

---

## 3. Final-post pass parameters: `0x3ca9a60`

Function strings: `FinalPostMainRc2` (`0x9183392`), `Rc2::Vector::data` (`0x9408621`),
`[BeginRenderPass]` (`0x93af82c`). It gathers post parameters from objects pointed to by
the frame/render context (`r14` is the context; `[r14+0x2b48]` is a shared feature-flags
object). Both patched blocks are **parameter/flag setup only**, not extra draw/dispatch
calls.

### 3.1 Vignette (`0x3caa35c..0x3caa4c1`)

- Gate: `rcx = [r14+0x2c28]`; `0x3caa36c cmp byte [rcx+0x54],1; jne 0x3caa4c1`;
  then `rax = [r14+0x2b48]`; `0x3caa37d cmp byte [rax+0x369],1; jne 0x3caa4c1`.
- On pass: sets `[rbp-0x1e1]=1`; copies from vignette object:
  `[rcx+0x28] -> [rbp-0x1b0]`, `[rcx+0x38] -> [rbp-0x1a8]`, `[rcx+0x48] -> [rbp-0x1a0]`,
  builds vector `[rcx]` with `[rcx+0x0c] * [rcx+0x40]` into `[rbp-0x190]`,
  copies `[rcx+0x20] -> [rbp-0x180]`, `[rcx+0x44] -> ...`.
- Overrides from shared flags object: `[B+0x2bc]` vs sentinel `-1.0f` (`0xbf800000` at
  `0x94d0da0`) at `0x3caa481..0x3caa495` updates `[rbp-0x1a0]`; `[B+0x40]` vs `-1.0f` at
  `0x3caa49d..0x3caa4bd` copies 16 bytes `[B+0x40]` into `[rbp-0x190]`.
- Patch `No film effects: vignette` starts `0x3caa36c`; changed byte `0x3caa383: 01->02`
  in `cmp byte [rax+0x369],1`. With the feature byte being boolean 1, the second gate
  fails and the whole vignette block is skipped (defaults remain).

### 3.2 Film grain (`0x3caa4c1..0x3caa830`)

- Gate: `rax = [r14+0x2c30]`; `0x3caa4d1 cmp byte [rax+0x38],1; jne 0x3caa830`;
  then `rax = [r14+0x2b48]`; `0x3caa4e2 cmp byte [rax+0x36c],1; jne 0x3caa830`.
- On pass: reads one-byte latch `[0xb116f80]`; if nonzero:
  - grain vector components from `[B+0x180]` and `[B+0x184]` with sentinel `-1.0f`
    (`0x94d0da0`) falling back to `[C+0x18]` / `[C+0x1c]`;
  - resolution-ratio scaling at `0x3caa590..0x3caa5e7` (`[obj+4]` ratios, sentinel paths);
  - if `[B+0x33c] != 0`, if `[B+0x33c] != -1` or `[C+0x39] == 1`, builds frame-varying
    offsets via calls `0x14e82b0` (twice, global `0xb116f70`) and `0x14e81a0` (twice),
    applying sign masks (constant `0x80000000` at `0x94d1384`);
  - final grain scalar vector from `[B+0x20]`, `[B+0x24]`, `[B+0x28]` with `-1.0f` fallback
    to `[C+0x0]`, `[C+0x4]`, `[C+0x8]`; multiplies by `(1.0f - [r14+0x2bb0])` at
    `0x3caa77c..0x3caa79a`, then by constant `0.4f` at `0x94d22a0` (`cd cc cc 3e`) at
    `0x3caa7cc..0x3caa7dd`;
  - flags `[C+0x3c] == 1` sets `[rbp-0x1df]=1` and copies vector `[C+0x20],[C+0x2c],[C+0x30]`
    with a min/max (`0x3caa7e5..0x3caa81d`); `[C+0x3b] == 1` copies `[C+0x28]` to
    `[rbp-0x114]` (`0x3caa81d..0x3caa82d`).
- Patch `No film grain` starts `0x3caa4d1`; changed byte **`0x3caa4e8: 01->02`** in
  `cmp byte [rax+0x36c],1`. This skips grain parameter setup when the shared feature byte is
  1. (The earlier doc's "compare constant 01→02" is directionally right; the actual changed
  immediate is at `0x3caa4e8`, on the second/shared gate, not the object gate `0x3caa4d1`.)

---

## 4. View/post-effect parameter gathering: `0x79fc600`

This function builds a per-frame post/view state block on its stack. The three patched
effects are boolean/parameter handoffs; no new render pass is created in these branches.

### 4.1 Motion blur (`0x79fd74f..0x79fd784`)

- `rdx = [rbp-0x130]` (render/view object); `0x79fd74f: cmp byte [rdx+0xbc4e6],1; jne
  0x79fd784`.
- `0x79fd758: cmp byte [r13+0x258],1; jne 0x79fd782`;
  `0x79fd762: cmp byte [r13+0x285],0; mov al,1; jne 0x79fd784`;
  then `0x79fd76e..0x79fd77c` checks byte `[ [rbp-0x138]+0x2091 ] == 0`; if nonzero goes to
  `0x79fd782 xor eax,eax`; else `je 0x79fdb07` with `al=1`.
- Result flag stored at `0x79fd784 mov [rbp-0xe8],al` (enabled/active indicator).
- Patch `No motion blur` starts `0x79fd74f`; changed byte **`0x79fd75f: 01->02`** in
  `cmp byte [r13+0x258],1`; with byte=1 the `jne` goes to `0x79fd782`, clearing `al`
  (`[rbp-0xe8]=0`). Disabled in shipped JSON (motion blur restored).

### 4.2 Filmic pass (`0x79fdca0..0x79fdd4a`)

- `0x79fdca0: cmp byte [r13+0x7b9],1; jne 0x79fdd48`;
  if equal, `0x79fdcae: 0f b6 83 89 00 00 00` = `movzx eax, byte [rbx+0x89]`;
  `0x79fdcb5 jmp 0x79fdd4a`; `0x79fdd51 mov [rbp-0xd3],al`.
- `rbx` is fetched from a per-frame object array by index read from global `[0xb5296b0]`
  (`0x79fdc87..0x79fdcc5`); if null, a 0xa0-byte object is allocated/zeroed with vtable
  `0x9ce56d0`.
- Patch `No film effects: filmic pass` starts `0x79fdca0`; changed bytes
  `0x79fdcae..0x79fdcb2`: `0f b6 83 89 00 00 00` -> `31 c0 0f 1f 44 00 00`
  (`movzx eax,[rbx+0x89]` -> `xor eax,eax; nop dword [rax+rax]`). `al` is always 0, so
  `[rbp-0xd3]=0` when the `[r13+0x7b9]==1` gate is taken.

### 4.3 Lens dirt (`0x79fec8d..0x79feca9`)

- Original: `0x79fec8d mov rdi,r13; 0x79fec90 mov rsi,r14;
  0x79fec93 41 0f b6 85 b3 07 00 00` (`movzx eax, byte [r13+0x7b3]`);
  `0x79fec9b mov rdx,rbx; 0x79fec9e mov [rbp-0xbf],al; 0x79feca4 call 0x76c8e20;
  0x79feca9 cmp eax,3`.
- Patch `No film effects: lens dirt` starts `0x79fec8d`; changed bytes
  `0x79fec93..0x79fec98`: `41 0f b6 85 b3 07 00 00` ->
  `31 c0 66 0f 1f 44 00 00` (`xor eax,eax; nop word [rax+rax]`). The local lens-dirt
  flag `[rbp-0xbf]` becomes 0 before the `0x76c8e20` call; the call itself is still made.
  Downstream `cmp eax,3` / `sete` selects the brightness/vector source (`0x79fecb2..0x79fed24`).

---

## 5. Crowd job ("Swarm") — constructor `0x4a1e4b0` and callbacks

### 5.1 Job construction and phase table (`0x4a1e4b0..0x4a1e990`)

- Standard prologue at `0x4a1e4b0` (`55 48 89 e5`), frame size `0x68`; stores args:
  `rdx -> [rbp-0x68]`, `rcx -> [rbp-0x70]`; `rbx=rdi` job, `r14=rsi`.
- Installs vtable pointer `0x9af9e90` at `[rdi]` (`0x4a1e4e4`) and links the job into a
  global list (`0xb2a8990`).
- Zeroes/temporarily clears pointers at `[rbx+0x320]`, `[rbx+0x330]`; sets
  `[rbx+0x348]=rdx`, `[rbx+0x350]=rcx`; reads word `[0xa1b722c]` and stores phase IDs into
  `[rbx+0x94/+0xec/+0x144/+0x19c/+0x1f4/+0x2fc/+0x24c/+0x2a4]`.
- Registers eight phases by calling `0x3078b30(phase_ptr, name)` then
  `0x3078e40(phase_ptr, callback)` (`0x4a1e787..0x4a1e8d5`). Exact mapping:

| Phase name (string addr) | Phase object | Callback | Callback body | Patched? |
|---|---|---|---|---|
| `crowdFillAnim` (`0x939a1dc`) | `rbx+0x60` | `0x4a1e9a0` | virtual dispatch `[[rdi+0x320]->vtable+0x38]`, arg `dword [rsi+0x6280]` | **yes:** `0x4a1e9a0 48->c3` (`ret` at thunk entry) |
| `crowdFillBuffers` (`0x9410709`) | `rbx+0xb8` | `0x4a1e9c0` | `jmp 0x4a14a00` (passes `rsi=[rdi+0x320]`, `rdi=[rdi+0x330]`) | **yes:** `0x4a14a45` |
| `crowdTerrainCull` (`0x93b7961`) | `rbx+0x110` | `0x4a1e9e0` | inline body | no |
| `crowdIndirectLght` (`0x912dcec`) | `rbx+0x168` | `0x4a1ea70` | `jmp 0x4a15340` | **yes:** `0x4a1540b` |
| `crowdCullDrawVw` (`0x93f297e`) | `rbx+0x1c0` | `0x4a1ea80` | `jmp 0x4a15750` | **yes:** `0x4a1581c` |
| `crowdEsResolveShaderInstances` (`0x937c773`) | `rbx+0x2c8` | `0x4a1ea90` | `jmp 0x4a174f0` | no |
| `crowdEsCullBatchPerView` (`0x91c2ff3`) | `rbx+0x218` | `0x4a1eaa0` | `jmp 0x4a17250` | **yes:** `0x4a1731c` |
| `crowdEsDrawBatchPerView` (`0x91dfdc6`) | `rbx+0x270` | `0x4a1eab0` | plain `ret` (already no-op) | no |

- After registration it allocates a `0xea0`-byte state object (`mov edi,0xea0; call 0x10b0d70`
  at `0x4a1e8de`), stores it at `[rbx+0x330]` (`0x4a1e946`), and calls `0x4a0a0b0` with
  callbacks `0x4a1eac0` (virtual `+0x40`), `0x4a1eae0` (virtual `+0x50`), `0x4a1eb00`
  (virtual `+0x58`). If global byte `[0xb2a23e9]==1`, writes `[state+0xb40]=0x4a1eb00`,
  `[state+0xb48]=0`, `[state+0xb38]=rbx` (`0x4a1e952..0x4a1e96b`).
- Note: `0x4a1e9a0` is **not** part of `0x4a1e4b0`; it is the `crowdFillAnim` callback thunk.
  Its patch `ret` returns immediately (leaves RAX as supplied; original forwarded the
  virtual method's return value).

### 5.2 Branch patches in crowd bodies

All four body patches turn a conditional early-out into an unconditional one:
- Original at each site: `0f 84 <rel32>` (`je epilogue`) testing `dword [rdi+0xe18] == 0`.
- Patched bytes: `90 e9 <rel32>` (`nop; jmp epilogue`). Because `nop` is 1 byte and
  `jmp rel32` is 5 bytes starting one byte later, both have the same next-instruction address
  as the original 6-byte `je`, so the original displacement reaches the same epilogue.

| Patch offset | Function body | Phase | Epilogue target |
|---|---|---|---|
| `0x4a14a45` | `0x4a14a00` (frame `0x78`) | `crowdFillBuffers` | `0x4a14d92` |
| `0x4a1540b` | `0x4a15340` (frame `0x38`) | `crowdIndirectLght` | `0x4a15564` |
| `0x4a1581c` | `0x4a15750` (frame `0x18`) | `crowdCullDrawVw` | `0x4a159cd` |
| `0x4a1731c` | `0x4a17250` (frame `0x18`) | `crowdEsCullBatchPerView` | `0x4a174c2` |

Body logic observed before/after the guard:
- **`crowdFillBuffers` (`0x4a14a00`)** — prefix checks `[rdi+0xc40]`, `[rdi+0xc48]`,
  `[rdi+0xe18]`, `[rdi+0xc50]`, `[rdi+0xc58]`, `[rdi+0xc70]/[+0xc78]` or byte `[+0x89]`,
  `[+0xca0]`, `[+0xca8]`, `[+0xc60]`, `[+0xc68]`, byte `[+0x4e0]==1`, dword `[+0x4d4]!=0`,
  dword `[+0x4d0]!=0`, `[rcx+0x10]!=0`. Main path uses state bytes
  `[+0xe20..+0xe4b]`, calls `0x4a14e10` when `[+0xe20]==1`, then calls
  `0x14e7e40`, `0x4a04d60`, `0x14e82b0` (fills pairs of bytes), virtual `+0x210`, and
  `0x4a12d50`/`0x4a15240`/`0x4a138b0`. The patch jumps to `0x4a14d92` before the state
  machine/body; only prologue + pointer checks still run.
- **`crowdIndirectLght` (`0x4a15340`)** — performs a sorted-container search over nodes of
  size `0x58` comparing key `dword [rsi]` against `[rax+0x0]`; checks
  `[rdi+0xc40]`, bitmask `word [[rdi+0xc40]+0x6a] & word [entry+0x50]`, `[rdi+0xc48]`,
  `[rdi+0xe18]`, `[rdi+0xc50]`, `[rdi+0xc58]`, `[rdi+0xc70]/[+0xc78]`/byte `[+0x89]`,
  `[+0xca0]`, `[+0xca8]`, `[+0xc60]`, `[+0xc68]`, then `dword [rax+0x50]==4` and
  `[rcx+0x10]`. Main path calls `0x4a04d60` (flags `4 | (count > 0 ? 1 : 0)`, base
  `0x408 + [rax+0x130]`), `0x7512620`, `0x7512890`, `0x1b35c70`, then virtual `+0x210`
  and clears bit 1 of byte `[rbx+0x468]`. Patch jumps to `0x4a15564`; the sorted search
  prefix still executes.
- **`crowdCullDrawVw` (`0x4a15750`) and `crowdEsCullBatchPerView` (`0x4a17250`)** — shared
  structure: lookup by key `dword [rsi]` in container `[rdi+0x10..0x18]` (nodes `0x58`),
  mask test `word [[rdi+0xc40]+0x6a] & word [entry+0x50]`, pointer/flag checks as above,
  plus byte `[rdi+0x4e0]==1`, dword `[rdi+0x4d4]!=0`, dword `[rdi+0x4d0]!=0`,
  dword `[rax+0x10]!=0`. Then it calls `0x4a0f910` with `&[rdi+0x588]` and a key struct,
  searches vector `[rdi+0x98..0xa0]` (element stride `0x10`), clears dword
  `[entry+0x20]=0`, loops `i < [rdi+0x4d4]` over records at `[entry]+i*0x7b28` calling
  `0x4a17c30`. Both then call `0x4a159f0` and `0x4a16240`; `crowdCullDrawVw` additionally
  calls `0x4a16d50`. Patch jumps to `0x4a159cd` / `0x4a174c2` after the search prefix.
- **Not patched — `crowdTerrainCull` (`0x4a1e9e0`)** — map lookup by `dword [rsi]`, then
  mask test `word [entry+0x50] & word [[rdi+0x330]+0xc40+0x6a]`; on pass tail-calls
  `0x4eb6170` with `rdi=[entry+0x28]`.
- **Not patched — `crowdEsResolveShaderInstances` (`0x4a174f0`)** — iterates entries
  starting around `[rbx+0x61c]` (stride/counts guarded by word arrays at `+0x7800`/
  `+0x3000`, record comparisons), calls `0x3c10ef0`, `0x47283d0`, `0x495e840`,
  `0x3d117a0`, and uses string `Swarm:FallbackKey` (`0x9219a9e` at `0x4a17bcc`) plus
  `cullJobs` (`0x944b4f4`). It remains active with the shipped crowd mod.
- **`crowdEsDrawBatchPerView`** callback `0x4a1eab0` is already `c3` (`ret`) in the
  original image.

---

## 6. Option → what it actually controls

| Visual JSON option | Guest control | Exact effect in code |
|---|---|---|
| Dynamic resolution off | `0x3bd589f` `seta r15b` -> `mov r15b,0; nop` | forces dynamic-res state flag to 0; skips create/update block at `0x3bd5c6b..0x3bd5e2d`, tears down `+0x14d0/+0x14d8` |
| Render scale constant 0.7 | `0x94e3138` 0.8f -> 0.7f | value selected by mode-12 case after retarget; stored `[settings+0x1a4]` |
| Render scale retarget | `0x1b453e2` `lea rdx,[r14+0x380]` -> `lea rdx,[0x94e3138]` | changes mode-12 scale source from preset field to global constant |
| No depth of field | `0x1b4518f` `mov ecx,[r14+0x708]` -> `mov ecx,0` | `[settings_ptr+0x208]` DOF parameter forced 0 |
| Shadows quarter High pair | `0x1b46e06` / `0x1b46efa` | stores `([r14+0x510] >> 2)` into `[settings+0x5d0]`; fallback `([r14+0x4d8] >> 2)` min `0x100` |
| No motion blur | `0x79fd75f` imm 1->2 in `cmp [r13+0x258],1` | skips motion-blur enable path, result flag `[rbp-0xe8]=0` |
| No film grain | `0x3caa4e8` imm 1->2 in `cmp [rax+0x36c],1` | skips grain parameter setup block (`0x3caa4ef..0x3caa830`) |
| No filmic pass | `0x79fdcae` `movzx eax,[rbx+0x89]` -> `xor eax,eax` | filmic value `[rbp-0xd3]=0` when gate `[r13+0x7b9]==1` |
| No vignette | `0x3caa383` imm 1->2 in `cmp [rax+0x369],1` | skips vignette parameter block (`0x3caa38a..0x3caa4c1`) |
| No lens dirt | `0x79fec93` byte load `[r13+0x7b3]` -> 0 | local `[rbp-0xbf]=0` before `0x76c8e20`; call still executes |
| No crowd + no crowd animation | 4 branch patches + `0x4a1e9a0` `ret` | disables `crowdFillAnim`, `crowdFillBuffers`, `crowdIndirectLght`, `crowdCullDrawVw`, `crowdEsCullBatchPerView`; terrain cull, resolve-shader-instances remain; draw-batch callback already `ret` |

---

## 7. Safe fidelity / no-fps-loss opportunities and caveats

1. **Restore the five film/post-fx mods (vignette, filmic, lens dirt, motion blur, film
   grain)** — code shows each disabled branch only gates parameter/flag copies in the same
   existing pass; no extra draw/dispatch is added inside these blocks. Existing
   `docs/FIDELITY-AB.md` measured restoring all five as `+0.70 fps` (noise) on the tutorial
   HUD. Film grain is the only one with visible extra parameter work (two `0x14e82b0` and two
   `0x14e81a0` calls when `[B+0x33c]`), still CPU-side setup. With shipped FSR sharpness
   `0.0` (RCAS off) this is the first candidate to verify on hair; keep it off if hair
   sparkle returns.
2. **DOF is parameter-only at this site** (`[r14+0x708] -> [settings_ptr+0x208]`), but
   unlike the film effects it feeds a depth blur that can be GPU-expensive. Code does not
   establish zero cost; keep as a measured A/B candidate only.
3. **Dynamic resolution off is not a fidelity/no-loss candidate**; it is a stability
   choice. Its thresholds are exactly `c > (d <= 0 ? 0.9*c : d)` plus the `+0x22a` and
   `+0x57` gates. Re-enabling it would trade sharpness for fps under load; not measured here.
4. **Shadows:** only `[settings+0x5d0]` is quartered by the shipped High pair; other slot
   pairs are disabled. Do not describe the pair as reducing every shadow slot. Full-res or
   interval 1 shadows are not free (existing A/B: interval 1 about `-3.9 fps`; interval 2
   `-1.6..-2.5 fps` vs warm baseline). If the active preset ever changes away from mode 12,
   the quartering patches become inert; the mode-12 assumption should be re-checked.
5. **Crowd:** the shipped patch disables 5 of 8 registered phases. `crowdTerrainCull`
   (`0x4a1e9e0`) and `crowdEsResolveShaderInstances` (`0x4a174f0`) are still live, so
   "crowd off" is not a complete no-op; if profiling still shows crowd cost, those phases
   are the remaining targets. Restoring crowd is not no-fps-loss. Also, B/C/D still execute
   their sorted-container lookup prefix before the forced branch; moving the branch to the
   function entry would save a little more CPU but changes patch shape and was not tested.
6. **No new code change is proposed here.** All active byte patterns in
   `ufc6-visual-01.004.json` match the original flat image; the doc above identifies three
   existing-documentation corrections worth keeping in mind: the film-grain changed immediate is `0x3caa4e8`
   (shared feature gate), the DOF register is `r14` not `rsi`, and `0x4a1e9a0` is a separate
   `crowdFillAnim` thunk rather than an early `ret` inside `0x4a1e4b0`.

---

## 8. Coverage / evidence gaps

- REA MCP unavailable; no Ghidra decompilation or REA evidence IDs were produced.
- Runtime singleton pointers (`[0xa21f798]`, `[0xa21f7a8]`, `[0xb5296b0]`, RNG state
  `[0xb116f70]`, job phase IDs `[0xa1b722c]`, etc.) live in BSS and are initialized at
  runtime; their runtime values/object types were not read.
- Semantics of the five shadow slots beyond their store/read usage and JSON labels
  ("Low/Medium/High/Ultra", quartering) are inferred from surrounding code and naming, not
  from runtime observation.
- No gameplay run was performed; fps statements above are citations to existing docs, not
  new measurements.
