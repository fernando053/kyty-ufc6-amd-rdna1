# Intro gap and Crowd/Swarm worker: deep static analysis

Scope: static analysis of the shipped release image and the matching source clone; no build, game launch,
source/payload edit, `.crush` access or commit was made for this document. Only this file was added to
`REPO`; working scripts/disassembly dumps were kept under `%TEMP%/crowd_an`.

Evidence sources:

- Flat image `%TEMP%/eboot-flat.bin` (179,175,516 bytes), checked byte for byte against original
  `PPSA23566-app0/eboot.bin` at file offset `RVA + 0x4000` for every address cited below. Flat index
  equals guest RVA in the code/data ranges analysed. Python 3 + Capstone 5.0.7 were used for the
  disassembly; no REA MCP or Ghidra decompilation was used.
- ELF relocation table from the original `eboot.bin` was parsed only to resolve the indirect tables
  `0x9af9e00` (mainPassJob case table) and `0x9af9e90` (Swarm job vtable), which are zero in the flat file
  because they are `R_X86_64_RELATIVE` entries.
- Source clone: `<source-clone>`, current tree
  `8a79352` (clean except pre-existing untracked launcher `.obj/.res`). Line numbers below are from that
  tree.
- Existing smoke logs: `%TEMP%/ufc6_smoke_pump/jogar.log` (baseline, 26 drain rows),
  `%TEMP%/ufc6_smoke_kick/jogar.log` (T1 `KYTY_GPU_IDLE_KICK=1`) and
  `%TEMP%/ufc6_smoke_flush500/jogar.log` (T2 `KYTY_LABEL_FLUSH_INTERVAL_US=500`). All three have zero
  `Error`/`Fatal` lines and complete normally.

## 0. Bottom line

- The Swarm/Crowd constructor `0x4a1e4b0` and component initializer `0x4a0a0b0` are fully mapped below.
  `0x4a0a0b0` registers three live things around the `0xea0`-byte Crowd state: `crowdCullJob` phase
  (`0x4a21370`), `mainPassJob` phase (`0x4a0ad20`, a 9-case jump-table dispatcher), and a
  `dispatcherWorker` job at `state+0xd78` (worker callback `0x4a0ac90`).
- The worker path `0x4a0ac90 -> 0x4a1dd90 -> 0x4a1e160` is **not patched** by the shipped crowd option
  (which changes only five phase callbacks and `0x4a1e9a0`). `0x4a1e160` packs each `0x120`-byte record
  into `0x48` bytes with nine qword stores; the first store is the logged fault PC `0x4a1e1fe`.
- Measured cost of that path's guest write faults in the baseline 260 s smoke (intervals 11-18):
  **7,585-7,795 faults per 10 s = 13.8-13.9 faults/frame**, fault-site handler time **0.31-0.51 ms/frame**
  aggregated on a Job thread, plus `tick-wait guest-write-fault` **0.16-0.18 ms/frame**. It is absent from
  the tutorial top-8 fault rows. This is real but small relative to the intro gap (4.3 ms/frame) and
  Thread_Gpu idle (~4 ms/frame in `docs/INTRO-GAP-NEXT.md`). The packer's instruction CPU time is not in
  the logs and is not measured here.
- There is **no visibility/mode guard** in `0x4a1dd90` or `0x4a1e160` that would allow "skip only
  non-visible records". Descriptor bytes `+0x00/+0x08/+0x18` select source/evaluation/copy-back modes;
  `state+0xe70` selects output layout (`1` = `0x4a1e160` 0x48-byte records, `0` = `0x3bf7200` 0x20-byte
  output, other = no output). Every clamped record is packed when `state+0xe70 == 1`.
- The only minimal guest candidate is one byte: **`0x04A1E160: 45 -> C3`** (skip the packer body only,
  keeping `0x4a1dd90` state/evaluation/distance-cache updates). It is still **unproven safe** because the
  consumer of the `0x48`-byte output buffers is not mapped and no crowd-disabled visual A/B exists. It
  must stay scratch-only until the A/B matrix in §5 passes. `0x04A0AC90: 55 -> C3` and `0x04A0AD20` /
  `0x04A21370` skips are broader/riskier; do not ship them.
- T1/T2 remain negative. New log decomposition of the T2 500-us run shows why: it reduced the average
  `R_RELEASE_MEM` bubble from ~2 ms to ~0.82-1.19 ms but increased its count from ~1.0 to ~3.6-4.3 per
  frame, so total `R_RELEASE_MEM` gap/frame rose from ~2.0 to ~3.5-4.35 ms and tutorial regressed.
  Lowering the gate only splits bubbles and adds submits; it is not a fix.
- Producer-side is now the supported direction. The source clone pins `Thread_Gpu` to physical core 1 and
  the draw speculator to core 2 as `TIME_CRITICAL` (`main.cpp:410-411`, `threadSampler.cpp:1196-1256`);
  in the smoke logs this leaves 8 logical / 4 physical cores for all guest Job threads, submit, present
  and other threads (`gpu-core: ... others 10`, `spec-core: ... others 8`). The next env-only discriminator
  is `KYTY_SPEC_CORE=99` (disables the speculator reservation, freeing a core for producers) together with
  the never-captured `KYTY_THREAD_CPU_LOG=1 KYTY_FRAME_LOG=1` diagnostics. No source change is needed for
  that test.

## 1. Guest code map

### 1.1 `0x4a1e4b0` — Swarm job constructor

- Prologue `55 48 89 e5 ... sub rsp,0x68`; `rdi` = job object, `rsi`/`rdx`/`rcx` arguments. It installs
  vtable `0x9af9e90` at `[rdi]` (`0x4a1e4e4`), links the object into global list at `0xb2a8990`, stores
  `rsi` at `[job+0x18]`, `rdx`/`rcx` at `[job+0x348]`/`[job+0x350]`, zeroes `job+0x320` (external scene /
  runtime object) and `job+0x330` (Crowd state), then registers eight phases with
  `0x3078b30(phase, name)` and `0x3078e40(phase, callback)`:

| Job offset | Phase name | Callback thunk | Body / effect | Shipped crowd patch |
|---|---|---|---|---|
| `+0x60` | `crowdFillAnim` | `0x4a1e9a0` | virtual call `[[rdi+0x320] vtable+0x38]`, arg `dword [rsi+0x6280]` | `0x4a1e9a0` `48 -> C3` (ret) |
| `+0xb8` | `crowdFillBuffers` | `0x4a1e9c0` | `jmp 0x4a14a00` | `0x4a14a45` `0F 84 -> 90 E9` to `0x4a14d92` |
| `+0x110` | `crowdTerrainCull` | `0x4a1e9e0` | inline map lookup + `jmp 0x4eb6170` | none |
| `+0x168` | `crowdIndirectLght` | `0x4a1ea70` | `jmp 0x4a15340` | `0x4a1540b` `0F 84 -> 90 E9` to `0x4a15564` |
| `+0x1c0` | `crowdCullDrawVw` | `0x4a1ea80` | `jmp 0x4a15750` | `0x4a1581c` `0F 84 -> 90 E9` to `0x4a159cd` |
| `+0x2c8` | `crowdEsResolveShaderInstances` | `0x4a1ea90` | `jmp 0x4a174f0` | none |
| `+0x218` | `crowdEsCullBatchPerView` | `0x4a1eaa0` | `jmp 0x4a17250` | `0x4a1731c` `0F 84 -> 90 E9` to `0x4a174c2` |
| `+0x270` | `crowdEsDrawBatchPerView` | `0x4a1eab0` | already `C3` (ret) in original image | none |

- Phase IDs (from word `[0xa1b722c]`) are stored in the job at `+0x94`, `+0xec`, `+0x144`, `+0x19c`,
  `+0x1f4`, `+0x2fc`, `+0x24c`, `+0x2a4` corresponding to the table order above.
- After phase registration it allocates the `0xea0`-byte Crowd state (`0x10b0d70(0xea0)` at `0x4a1e8de`),
  stores it at `[job+0x330]` (`0x4a1e946`) and calls `0x4a0a0b0(state, allocator, &{job,0x4a1eac0},
  &{job,0x4a1eae0}, rdx_arg, rcx_arg)`. If byte `[0xb2a23e9] == 1`, it also writes
  `state+0xb38 = job`, `state+0xb40 = 0x4a1eb00`, `state+0xb48 = 0`. The `0x4a1eac0/ae0/b00` functions are
  virtual-call trampolines to `[rdi+0x320]` virtual slots `+0x40/+0x50/+0x58`.
- Vtable `0x9af9e90` entries resolved from the original ELF relocations:
  `+0x00 4a1eb20` (destructor, calls `0x4a0ad30` state cleanup then frees state), `+0x08 4a1ebf0`,
  `+0x10 4a1ec30`, `+0x18 4a1ec40`, `+0x20 4a210a0`, `+0x28 4a210c0`, `+0x30 4a1ec20` (`[rdi+0x320]=rsi`),
  `+0x38 4a23ad0`, `+0x40 4a1f170`, `+0x48 4a1f290`, `+0x50 4a1f2b0`, `+0x58 4a1f6a0`, `+0x60 4a20180`,
  `+0x68 4a20450`, `+0x70 4a20ce0`, `+0x78 4a20d20`, `+0x80 4a23ae0`, `+0x88 4a23af0`, `+0x90 4a23b00`,
  `+0xa8 4a23430`, `+0xb0 4a23470`, `+0xb8 4a23660`.
- The constructor's only direct caller is `0x4ac480d` (`call 0x4a1e4b0`); `0x4a0a0b0` has only this
  caller (`0x4a1e93a`). No other direct call, rip-relative lea or flat absolute pointer to `0x4a0ac90`
  exists in the image; its registration is indirect via `0x4a0a3a3 lea rsi,[rip+0x8e6]`.

### 1.2 `0x4a0a0b0` — Crowd state and job registration

Arguments: `rdi` = `0xea0` state, `rsi` = allocator/owner (stored `[state+0]`), `rdx`/`rcx` = two
`{job, callback}` pairs (copied to `state+0xb08`/`+0xb10` and `+0xb20`/`+0xb28`), `r8` = scene/view
pointer (`state+0xc40`), `r9` = second context (`state+0xc48`).

- `state+0x08 = 0x14f83d0(0xbe700e23)` (`0x4a0a0f0-0f5`, repeated at `0x4a0a386`). `0x14f83d0` is a
  hash-map lookup of a global singleton by 32-bit id; `0x4a0a3bd` passes the same pointer as the job
  context to `0x14ed6d0`. The exact semantics of the `0xbe700e23` object outside Crowd are not mapped.
- Property/string references resolved in the function: `applyJitterScale`, `attendanceLevel`,
  `enlightenEnable`, `directionalIrradianceRgbEnable`, `lightmapIrradiance`, `lightmapDirection`,
  `lightmapDirectionG`, `lightmapDirectionB`, `skyVisibilityTexture`, `crowdProbeEncoding`,
  `brightnessScale`, `propBoneIndexArray`, `propOffsetMatrix`, `propBonePoseMatrix`, `outdoorLightDir`
  (`0x4a0a710..0x4a0a8f0`). These confirm the component ownership; they are not a visibility test for the
  packer.
- Objects created and stored in the state:
  - `state+0xcd0`: `0x150`-byte object via `0x4a06510`; its `+0x130` points to a `0x600`-byte object
    that binds further property names and calls `0x4a24650`. When `state+0xe18 != 0`, `0x4a06760` is
    called with this object and writes `[+0x5f8] = state+0xe18`, registering buffer descriptors through
    `0x4a04fd0` at object offsets `+0x48,+0xe8,+0x188,+0x408,+0x4a8` and conditionally `+0x548`.
  - `state+0xcc8`: `0x10` wrapper + `0x40` object.
  - `state+0xcd8`: `0x18` wrapper + `0x130` object via `0x4a073b0`.
  - `state+0xce0`: `0x18` wrapper + `0x298` object via `0x4a096a0`.
  - `state+0xcf0`: `0x58` object built from scene fields (`scene+0x6c` byte, `scene+0x54` float,
    two constants from `0x95d56b8/0x95d56b4`, `+0x50=0`).
  - `state+0xcc0`: `0xa8` object (`0x4a0a680`) with an embedded phase at `+0x50` named `crowdCullJob`
    (`0x4a0a6ad`), callback `0x4a21370` (`0x4a0a6fa`); phase id at `+0x84`.
  - `state+0xd20`: phase named `mainPassJob` (`0x4a0a915`), callback `0x4a0ad20` (`0x4a0a97a`);
    `[state+0xd50]=0x44`, `[state+0xd54]=phase id`.
  - `state+0xd78`: `dispatcherWorker` job via
    `0x14ed6d0(rdi=state+0xd78, rsi=0x4a0ac90, rdx=allocator, rcx=singleton, r8d=count-1, r9d=0)`
    (`0x4a0a3b3-0x4a0a3bd`). `count` comes from `0x307c640` on `[0xa1b7218]`, i.e. `dword [[0xa1b7218]+0x2a4]`.
    `0x14ed5b0` allocates a `0x880`-byte worker object (`[job+0x18]`) via `0x10b1210`, sets its callback
    `[worker+8] = 0x4a0ac90`, stores `0xbe700e23` singleton in `[job+0x78]`, callback `[job+0x80]`, and
    constructs the embedded phase at `[job+0x20]` named `dispatcherWorker` with callback `0x14ed710`.
- `state+0xe70` (layout flag for `0x4a1dd90`) is set from `dword [scene+0x2c]` at `0x4a0ac6d` only on the
  paths `0x3bf1450() != 3` (`0x4a0ac63`) or `0x3bf1450()==3 && 0x3befea0() < 2` (`0x4a0ac6d`). When
  `0x3bf1450()==3 && 0x3befea0() >= 2`, control falls from `0x4a0a9b3` into the `0x4a0a9b9` path and does
  **not** store `state+0xe70` in this function; what initializes it there is not established here.
- `state+0xe18 = dword [scene+0x14]`, `state+0xe48 = byte [scene+0x79]`,
  `state+0xe4c = (byte [scene+0x2a]==1) ? (byte [scene+0x3e]^1) : 0`. `state+0xe68` receives the
  refcounted result of `0x14e05b0([0xa1b7218], "Crowd")` if it changes (`0x4a0aa35-0x4a0aa74`).

### 1.3 `0x4a0ac90` — `dispatcherWorker` callback

- Signature as used by the registered thunks: `rdi` is the job payload/descriptor-array holder, `rsi` is 0
  in the `0x14ed710` path, `rdx` is the phase slot index and `rcx` is the `0x880` worker object.
- Loop: `0x14eee50` -> `0x14eed10` (work-stealing slot / chunk pool, `lock xadd`/`cmpxchg` on
  `worker+slot*0x40`) produces an index into a `0x30`-byte descriptor array at `[rdi]`. For each index:
  `rcx = [rdi]`; `rax = index*0x30`; `rsi = rcx + index*0x30`; `rdi = [rcx + index*0x30 + 0x20]` (the
  `0xea0` Crowd state) and `call 0x4a1dd90`. It repeats until `0x14eee50` returns false. The canary check
  and return are at `0x4a0acfe..0x4a0ad16`.
- The descriptor layout read by `0x4a1dd90` is: `+0x00` byte mode, `+0x04` dword count, `+0x08` byte
  temp-source flag, `+0x0c` dword start, `+0x10` qword position array, `+0x18` byte copy-back flag,
  `+0x20` qword Crowd state, `+0x28` qword output buffer. The array length and descriptor contents are
  runtime data; the producer was not mapped statically.

### 1.4 `0x4a1dd90` — per-descriptor driver

- Reads descriptor fields, initializes a temporary allocation helper (`0x10b3750`), and if byte `+0x08 == 1`
  obtains a temporary `count*0x120`-byte buffer via `0x10b3160` (released by `0x10b3860` at exit); otherwise
  the source record base is `[state+0xaa8] + start*0x120`.
- Count clamp: `limit = dword [[state+0xc58]+0x10]`; `edx = start + count`;
  `r14d = (edx <= limit) ? count : limit - start`; `r13d = start`.
- Reads mask word `word [[state+0xc40]+0x6a]` (`scene` word).
- Mode byte `+0x00 != 0`: loops over `count` records at `0x120` stride with 16-byte positions at
  `[desc+0x10] + start*16`; computes squared distance between source position and cached position in
  `[state+0xac8]`; threshold is float `[[0xb1151e8]+0x29c]`. For records farther than the threshold it
  calls `0x7512f00`, then copies the 16-byte position into `[state+0xac8]`. Records inside the threshold
  are left in the source buffer. The cached position array is indexed by record index.
- Mode byte `+0x00 == 0`: calls `0x7512f00` once for all `count` records from the position array; if byte
  `+0x18 != 0`, copies `count*16` position bytes into `[state+0xac8]` via `0x7ed7080` (memcpy).
- Output branch on `dword [state+0xe70]`:
  - `1` (`0x4a1df90 -> 0x4a1e0ff`): calls `0x4a1e160(rsi=source base, rdx=[desc+0x28], rcx=start,
    r8d=clamped count, r9d=1)` at `0x4a1e11d`.
  - `0`: per-record loop calling `0x3bf7200`, writing `0x20` bytes per record at
    `output + start*0x20` (`0x4a1dfae..0x4a1e0f7`).
  - other: no output write.
- The function performs a stack-canary check at `0x4a1e12e..0x4a1e14f`; there is no visibility or
  "non-visible record" branch in it.

### 1.5 `0x4a1e160` — packed-output writer

- Frameless leaf (`test r8d,r8d; je 0x4a1e4a0`), no calls, no stack. It receives `rsi` = source record
  base, `rdx` = output buffer, `rcx` = start, `r8d` = count, `r9d` = source stride selector.
- Address math: `rcx = rdx + start*0x48`; `rsi += 0x110` bias; source stride = `r9d * 0x120` (always called
  with `r9d=1`, so stride `0x120`).
- Per record: reads 18 `float4`s = two halves of 9 `float4`s (`record+0x00..0x80` and
  `record+0x90..0x110`), adds corresponding halves, then converts each 4-float sum into four 16-bit lanes
  using `vpsrld 16/13`, masks at `0x94d1d9c` (`0x00007fff`) and `0x94d0706` (`0x8000bf73`),
  `vpackssdw/vpackusdw`, shift/or, `vpcmpgtw` against word `0x37ff` at `0x95d5a40`, XOR with
  `0x4000400040004000`, and masks the result. The operation is a bit-level 16-bit packing, not a standard
  FP16 conversion instruction sequence.
- Writes 9 qwords (`0x48` bytes) per record to `output + start*0x48 + i*0x48`, then advances `rcx += 0x48`
  and `rsi += stride`. Store sites: `0x4a1e1fe`, `0x4a1e24f`, `0x4a1e2a1`, `0x4a1e2f3`, `0x4a1e345`,
  `0x4a1e397`, `0x4a1e3e9`, `0x4a1e43b`, `0x4a1e48f`. Only the first store (`0x4a1e1fe`, `mov [rcx],r9`)
  appears as the logged write-fault PC; the other eight stores target the same output block.
- If `r8d == 0`, the function returns immediately. There is no per-record predicate, no visible/culled
  flag, and no state+0xe70 check inside the function (the caller selected this branch).

### 1.6 `0x4a21370` — `crowdCullJob` callback

- Entry takes `rdi` = cull context, `rsi` = atomic work counter. It atomically claims `0x400` (1024)
  items with `lock xadd dword [rsi], 0x400` and stops when the claimed start is at or beyond
  `dword [rdi+0xe8]`.
- Context layout observed: `[rdi]` -> structure with `[+0]`/`[+8]` begin/end pointers of 12-byte items
  (each item: dword `start`, dword `count`, byte flag at `+9`, other bytes); `[rdi+8]` -> structure whose
  `[0]` points to 32-byte bounding boxes (two `xmm` points per item); `rdi+0x20..+0x90` = 8 `xmmword`
  matrix/transform data; `[rdi+0xd0]` -> object whose `+0x20` is a `lock xadd` result counter;
  `[rdi+0xd8]` -> output array of 8-byte entries; `[rdi+0xe8]` = total item limit.
- Per item: tests whether item range intersects the claimed chunk; if byte `+9 == 1`, transforms the
  32-byte bounding box with the context matrices and performs a frustum/plane-style visibility test
  (`vmaxps`/`vcmpnleps`/`vtestps`); for visible items (or items with flag != 1) it builds a small range
  record and calls `0x4a22650(rdi=context, rsi=&local range, rdx=0)`. After finishing the chunk it adds the
  local output count to `[[context+0xd0]+0x20]` and copies the 8-byte entries into
  `[context+0xd8] + offset*8` with `0x7ed7000`. No draw or dispatch call is made in this callback; it only
  produces cull output records.

### 1.7 `0x4a0ad20` — `mainPassJob` dispatcher and its nine handlers

- `0x4a0ad20: mov eax,edx; lea rcx,[rip+...] -> 0x9af9e00; jmp qword ptr [rcx+rax*8]`. The resolved table
  entries are:

| `edx` | Handler | Notes from disassembly |
|---:|---|---|
| 0 | `0x4a183d0` | reads `[rsi+8]` count and `[rsi]` base; loops `r12` records; sources `[rsi+0x10..0x50]`; writes word and float weights at `+0x1800/+0x3000/+0x4800` in `0x7b28`-byte elements |
| 1 | `0x4a18540` | same shape; adds source pointer `+0x20` to the `+0x30/+0x38/+0x40/+0x50` set |
| 2 | `0x4a186c0` | adds `+0x58` pointer to the case-1 set |
| 3 | `0x4a18830` | uses the `+0x20/+0x30/+0x38/+0x40/+0x50/+0x58` set |
| 4 | `0x4a189e0` | uses `+0x30/+0x38/+0x40/+0x50/+0x68/+0x70` sources |
| 5 | `0x4a18bd0` | case-4 set plus `+0x20` |
| 6 | `0x4a18de0` | uses `+0x30/+0x38/+0x40/+0x50/+0x58/+0x68/+0x70` |
| 7 | `0x4a18fe0` | case-6 set plus `+0x20` |
| 8 | `0x4a191f0` | shorter loop; uses `[rsi+0x30/+0x38/+0x40/+0x50]` and `[r8+0x20]` indirection |

- Common structure: `rsi` points to a pass-parameter struct (fields at `+0x00..+0x70`, count at
  `[[rsi+8]+0x20]`, flags at `[rsi+0x60]`); `rdx = [rsi]` points to a large element array with stride
  `0x7b28`; `rdi` (low 32 bits) is a base index/offset added to per-item indices; byte `+0x7a08` in the big
  element indexes a byte table; outputs are written into `+0x1800` (word), `+0x3000` (word) and `+0x4800`
  (float) areas of the element, with sentinel `0xff` skipping items. The handlers are leaf loops: no
  `call` instructions in `0x4a183d0..0x4a193a2`; they do not issue draws or dispatches.
- The large `0x7b28`-byte element layout is initialized elsewhere (`0x4a0f3a0` initializes a fresh
  allocation with zero/`0x7f7fffff` sentinels at `+0x17d0`, `+0x2fe8`, `+0x47e8`, `+0x77d0`, etc.;
  `0x4a2cc80` copies/moves such elements). The relationship between these elements and the packed output
  buffers of `0x4a1e160` is not statically resolved.

### 1.8 Unpatched phase bodies still registered

- **`crowdTerrainCull` (`0x4a1e9e0`)**: reads `rcx = [rdi+0x330]` (Crowd state), `esi = dword [rsi]`;
  binary-searches the sorted container at `state+0x10..+0x18` (entries stride `0x58`); tests
  `word [entry+0x50] & word [[state+0xc40]+0x6a]`; on a hit tail-jumps to `0x4eb6170` with
  `rdi=[entry+0x28]`. `0x4eb6170` iterates `dword [rdi]` entries of `0x150` bytes and builds/updates job
  data; no direct draw call is present in the callback itself. This phase is not covered by the shipped
  crowd patch.
- **`crowdEsResolveShaderInstances` (`0x4a174f0`, thunk `0x4a1ea90`)**: `rdi` = Crowd state; `rsi` is a
  scene/render argument (`[rsi+0x6284]` count, records stride `0x628`, fields `+0x618/+0x61c`); for each
  active record it calls `0x4a0f910` on the map at `state+0x588`, then calls `0x3c10ef0`, `0x47283d0`,
  `0x495e840`, `0x3d117a0`, `0x4728310`; it builds/uses `cullJobs` and the `Swarm:FallbackKey` string
  (`0x9219a9e`). It contains no direct draw or dispatch call, only CPU container/work building. It is also
  not covered by the shipped crowd patch.

### 1.9 Job graph and hot paths

```
0x4ac480d -> 0x4a1e4b0 (Swarm job)
   |-- phases crowdFillAnim (ret), crowdFillBuffers*, crowdIndirectLght*, crowdCullDrawVw*,
   |   crowdEsCullBatchPerView* (patched early-out), crowdEsDrawBatchPerView (already ret)
   |-- crowdTerrainCull -> 0x4eb6170 (live)
   |-- crowdEsResolveShaderInstances -> CPU map/cull-job builder (live)
   `-- 0x4a0a0b0 (Crowd state 0xea0)
        |-- crowdCullJob (state+0xcc0 embedded phase) -> 0x4a21370
        |      -> 0x4a22650 (append visible ranges) -> output at context+0xd8
        |-- mainPassJob (state+0xd20) -> 0x4a0ad20 -> case 0..8 handlers (leaf CPU loops)
        `-- dispatcherWorker (state+0xd78, 0x14ed6d0)
               -> 0x880 worker object allocated by 0x14ed5b0 (pointer in job+0x18)
               -> callback 0x4a0ac90 -> descriptor array [job context]
                    -> 0x4a1dd90(state, desc[index]) -> 0x7512f00 / 0x3bf7200 / 0x4a1e160
```

The exact ABI by which the generic phase runner passes its owner/payload to callbacks was not fully
traced (the callbacks read different register layouts, e.g. `0x4a1e9c0` expects the Swarm job in `rdi`
while `0x4a0ad20` uses `edi` as an index and `0x4a21370` expects a cull context in `rdi`). The direct
registrations, callbacks and the data each body reads are established above; the generic runner itself
remains outside this static map.

## 2. CPU/fault cost versus visual contribution

### 2.1 Measured fault cost in the baseline intro (pump log)

Per 10 s interval; `faults` are the `fault-site write pc=0x000904a1e1fe` row(s); `ms/f` is divided by
frames in that interval:

| Iv | frames | fps | R_RELEASE_MEM gap (ms/f) | unattributed `-` gap (ms/f) | 1e1fe faults/10s | faults/frame | fault ms/f | `guest-write-fault` tick-wait ms/f |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 8 | 527 | 52.7 | 2.285 | 2.211 | 7315 | 13.88 | 0.495 | 0.20 |
| 9 | 535 | 53.5 | 2.186 | 2.078 | 7422 | 13.87 | 0.448 | 0.20 |
| 10 | 549 | 54.9 | 2.148 | 1.968 | 7632 | 13.90 | 0.396 | 0.18 |
| 11 | 554 | 55.4 | 2.045 | 2.135 | 7696 | 13.89 | 0.356 | 0.17 |
| 12 | 557 | 55.7 | 2.032 | 2.109 | 7735 | 13.89 | 0.418 | 0.16 |
| 13 | 556 | 55.6 | 2.084 | 2.088 | 7719 | 13.88 | 0.363 | 0.16 |
| 14 | 560 | 56.0 | 1.962 | 2.099 | 7775 | 13.88 | 0.309 | 0.17 |
| 15 | 548 | 54.8 | 1.983 | 2.188 | 7585 | 13.84 | 0.513 | 0.18 |
| 16 | 561 | 56.1 | 2.037 | 2.034 | 7791 | 13.89 | 0.351 | 0.17 |
| 17 | 553 | 55.3 | 2.098 | 2.093 | 7709 | 13.94 | 0.465 | 0.16 |
| 18 | 562 | 56.2 | 2.041 | 2.004 | 7795 | 13.87 | 0.387 | 0.17 |

- Fault count is essentially constant at **13.8-14.0 per frame** across both baseline and T1/T2 runs
  (T1: 13.97-14.1/f; T2: 13.3-13.4/f), i.e. it scales with frames, not with fps or gap. The tutorial
  rows (23-26) have no `0x904a1e1fe` row in the top-8 fault sites; the same fault PCs in the tutorial are
  other Job threads' faults.
- Fault handling is the emulator `RenderContext::HandleFault` write path: invalidation of buffer/texture
  caches, `BufferCache::ExpandWriteFault`, tracker update and `RecordFaultSite` timing
  (`SRC/src/graphics/host_gpu/renderer/renderContext.cpp:63-134`). `BufferCache::ExpandWriteFault`
  defaults to a **16-page / 64 KiB** window (`KYTY_FAULT_AHEAD_PAGES`, default 16;
  `bufferCache.cpp:1022-1032`, `bufferCache.h:77`, `memoryTracker.cpp:201+`). With the default window
  active, 14 faults/frame means the packer writes into at least 14 distinct 64 KiB-aligned protection
  windows per frame (or the same block is re-protected mid-frame). If those blocks were densely filled,
  14 × 64 KiB = 896 KiB of output at 72 bytes/record would correspond to roughly 12.7k records/frame;
  the actual descriptor count may be lower if the blocks are sparse or shared. This is an order-of-magnitude
  bound from the protection window, not a measured record count.
- Measured fault-site handler CPU: **0.31-0.51 ms/frame** in baseline, **0.42-0.60 ms/frame** in T1 and
  **0.35-0.71 ms/frame** in T2. `tick-wait guest-write-fault` is separately **0.16-0.23 ms/frame** in
  these logs. The packer's own instruction time (loop over records, 18 float4 loads/two-half adds, nine
  packed stores per record) is not in these logs; it would need `KYTY_THREAD_CPU_LOG`/`fl` or a targeted
  timing run to bound. Even if the packer were several times its fault cost, removing it would not by
  itself close a 4.3 ms gap; it could only reduce the producer-side tail if Job threads are critical.
- T1 and T2 do not change the fault count; T2's higher fps-order slowdown is in the render/submit path,
  not in the crowd fault path.

### 2.2 Visual contribution (what is and is not established)

- Direct visible crowd draws are dispatched through the phase callbacks; the shipped crowd patch has
  already turned five of eight phase bodies into early exits, and `crowdEsDrawBatchPerView` is `ret` in the
  original image. The mapped paths in this document (`0x4a0ac90`, `0x4a1dd90`, `0x4a1e160`, `0x4a21370`,
  `0x4a0ad20` handlers, `0x4a1e9e0`, `0x4a174f0`) contain **no draw or dispatch call**; they perform CPU
  data preparation/culling/index packing only.
- Their outputs are not proven unused. `0x4a1e160` writes to runtime output buffers at descriptor `+0x28`;
  `0x4a0ad20` writes into `0x7b28`-byte per-element render data; `0x4a21370`/`0x4a22650` produce visible
  range lists; `0x4a1e9e0` and `0x4a174f0` build further cull/job data. Which GPU buffer or later phase
  consumes each output was not traced. Therefore the visual contribution of the residual unpatched work
  is **unproven**, not zero, and no claim should be made that skipping it is visually free.
- No published run compares draw counts in this route with the shipped crowd mod disabled; the lab
  crowd-on vs crowd-off measurement (+~1,350 draws/frame, ~-4.3 fps in a 1440p fight,
  `docs/INTRO-GAP-ANALYSIS.md` §3.7) is a different route/build. That does not establish how many residual
  crowd draws exist in the shipped intro. The intro's 1,400 draws/frame is unchanged by the crowd worker
  patches being considered here; the 4.3 ms gap is not primarily a draw-count gap.

## 3. Patch and experiment assessment

### 3.1 Guest patch candidates (exact bytes verified in flat image and original eboot)

All offsets are guest RVAs in `eboot.bin` (`flat index` = RVA); the corresponding file offset is
`RVA + 0x4000`. Bytes at each site were checked against original `eboot.bin`. Scratch-test only; never
edit `ufc6-visual-01.004.json`/`ufc6-perf-01.004.json` or payload for an experiment.

| Candidate | Offset | Original -> proposed | Effect | Risk / verdict |
|---|---:|---|---|---|
| A. skip packer only | `0x04A1E160` | `45 -> C3` | returns before loop; preserves all of `0x4a1dd90` (count clamp, `0x7512f00`, distance cache `state+0xac8`, copy-back) | primary minimal candidate; output buffers `+0x28` stay stale/unwritten; consumer not mapped; scratch A/B only |
| B. skip whole worker | `0x04A0AC90` | `55 -> C3` | skips descriptor loop and all `0x4a1dd90` state updates | broader than A, risk to live crowd/terrain state; not recommended without A proof |
| C. skip terrain cull phase | `0x04A1E9E0` | `48 -> C3` | skips lookup + `0x4eb6170` | unpatched live phase; visual consumer not mapped; separate scratch diagnostic |
| D. skip resolve-shader phase | `0x04A1EA90` | `48 -> C3` | skips `0x4a174f0` call (or `0x04A174F0: 55 -> C3` at body) | unpatched live phase; builds cull jobs; not recommended without proof |
| E. skip mainPassJob | `0x04A0AD20` | `89 -> C3` | skips all 9 packing handlers | high risk; no direct draw in body but writes large render data; diagnostic only |
| F. skip crowdCullJob | `0x04A21370` | `55 -> C3` | skips parallel cull output | risk of stale/missing visible ranges; diagnostic only |
| G. skip `crowdEsDrawBatchPerView` | `0x04A1EAB0` | already `C3` | original no-op | no-op |

Notes on unsafe/unsupported ideas:

- **"Skip only non-visible / certain mode":** no such guard exists in `0x4a1dd90`/`0x4a1e160`. The
  descriptor `+0x00` byte chooses full evaluation versus distance-threshold updates but both paths pack;
  `+0x08` chooses temporary source allocation; `+0x18` chooses position copy-back; `state+0xe70` selects
  output layout, not visibility. Adding a visibility check would require a new guest patch with knowledge
  of the producer/consumer and is not supported by this analysis.
- **Flip `state+0xe70`:** forcing `0` changes the output layout to `0x20` bytes/element via `0x3bf7200`,
  not a skip; unsafe for consumers.
- **Reduce work descriptor count:** the descriptor array and count are runtime data behind `[rdi]` in
  `0x4a0ac90`; the array producer is not mapped, and `0x307c640([0xa1b7218])-1` passed to `0x14ed6d0` is a
  worker/slot count, not a proven descriptor count. Do not hardcode a clamp.
- **Async:** the worker is already dispatched as a job callback on guest Job threads and uses
  `0x14eee50`/`0x14eed10` work-stealing slots; moving it to host async would change guest-visible state
  ordering and is outside a safe byte patch.
- **Emulator-side fault window:** `KYTY_FAULT_AHEAD_PAGES=32` or `64` is supported by the existing
  `ExpandWriteFault` code (power of two, up to 1024 pages) and could reduce the 14 faults/frame if the
  14 blocks are adjacent; it marks larger windows CPU-dirty and can increase upload MiB, so test with the
  `upload MiB/frame` and `fault-site` counters. No code edit is needed.

### 3.2 A/B test matrix (for a later run; none run for this document)

Common protocol (same as `docs/INTRO-GAP-NEXT.md`): fresh working directory outside `REPO`, identical
copy of warm `_PipelineCache` per arm, 260 s smoke / 240 s replay route, shipped `jogar.ps1`
environment/args unless an arm names an override, interleaved A/B/A/B (two pairs minimum), same host-load
window, no `KYTY_DEBUG_AB`, zero `Error`/`Fatal`/hang, visual samples for intro/tutorial/fight per
`docs/LIVE-VALIDATION.md` (`tools/visual_guard.py` or screenshots). Scratch visual JSONs are copied
outside the release repo; for scratch runs use the same argument mechanism as a `--game-patch`/visual
variant and never overwrite the shipped JSON or payload.

| Arm | Change | Purpose |
|---|---|---|
| A0 | baseline shipped config | reference for warm-cache/host drift |
| P1 | scratch crowd JSON + `{"off":"45","offset":"0x04A1E160","on":"C3"}` | test primary packer-only skip |
| P2 | P1 + `{"off":"48","offset":"0x04A1E9E0","on":"C3"}` + `{"off":"48","offset":"0x04A1EA90","on":"C3"}` | bound residual unpatched phases; only after P1 shows no visual failure |
| P3 | scratch `{"off":"55","offset":"0x04A0AC90","on":"C3"}` (optional) | upper bound of whole worker; diagnostic only |
| S1 | env only: `KYTY_SPEC_CORE=99` (keep GPU core 1) | free physical core 2 for guest producers; no visual change |
| S2 | env only: `KYTY_GPU_CORE=99` + `KYTY_SPEC_CORE=99` | diagnostic unconstrained scheduling; expected Thread_Gpu risk |
| S3 | env only: `KYTY_SUBMIT_CORE=3` (optional) | test submit-thread placement, one core cost |
| D1 | `KYTY_THREAD_CPU_LOG=1 KYTY_FRAME_LOG=1` on baseline + winner | per-5-s thread CPU (`Thread_Gpu`, Job*, submit, present) and per-frame `fl` cycles; required before trusting any producer-side attribution |
| F1 | env only: `KYTY_FAULT_AHEAD_PAGES=32` and `64` (after A0/P1) | test whether fault count/frame drops and whether upload cost rises |

Metrics to record per window: intro 8-18 and 11-18 (steady), pre-fight 19-22, tutorial 23-26, and a
playable fight if available. Report median/mean fps, p50/p95/p99, `>=25 ms` share, `gpu-busy`, `gpu-gap`,
`R_RELEASE_MEM` bubbles count/avg/ms per frame, `unattributed -` bubbles, `R_WAIT_FLIP_DONE`, submits/frame,
`submit` ms/frame, `queue-lock-wait`, `gpu-thread-idle`/`fl` idle, `tick-wait guest-read-fault` and
`guest-write-fault`, `fault-site write pc=0x000904a1e1fe` count and ms/frame, draw/dispatch counts,
`write-faults/frame`, `upload MiB/frame` and `thread-cpu 5s` rows. Keep `FSR inputs:`/`unmap-wait`/`Error`/
`Fatal`/hang scans.

Pass criteria for P1/P2/P3: an intro improvement outside existing 3-5 fps drift and same direction in
both pairs (mean/median +>=2 fps or >=0.8 ms gap reduction or >=1/3 reduction in `>=25 ms` share), no
tutorial/pre-fight/fight regression beyond ~1 fps / ~0.5 ms, zero errors/hangs, and **no visible change**
in cinematic crowd/props, shadows, tutorial HUD, or fight crowd/shadow/hair frames. If P1 changes any
visual or game state, discard it; if P1 passes only by dropping crowd/props, treat it as a visual-off
change, not a no-loss optimization. For S1/S3, the same fps/gap criteria and zero regression; for S1
there is no visual change expected. For F1, require fault count/ms reduction without upload/fps regression.

## 4. Label flush and producer-side hypotheses after T1/T2

### 4.1 What T1/T2 actually changed

- **T1 (`KYTY_GPU_IDLE_KICK=1`)**: the source clone marks `KYTY_GPU_IDLE_KICK` in
  `GpuIdleKickEnabled()` (`graphicsRun.cpp:2064-2075`) and uses it in `FlushSlice` (`:2077-2097`) and
  mid-submission dispatch paths. The T1 log (`ufc6_smoke_kick`, marker `gpu-idle-kick: ON`) has
  `unattributed -` bubbles unchanged at ~8.3/frame and 2.2-2.6 ms/frame; it adds a new
  `DISPATCH_INDIRECT` bubble class (~0.3-0.4/frame, 0.14-0.22 ms/frame) and submits/frame ~12.7 versus
  ~12.4 baseline. `R_RELEASE_MEM` remains ~1.0/frame at ~2.2 ms/frame. The log also ends up ~51-53 fps
  in this run (baseline pump log 55-56), though run-to-run drift is documented; either way no gap
  reduction mechanism is present. Leave off.
- **T2 (`KYTY_LABEL_FLUSH_INTERVAL_US=500`)**:

  Source gates in `graphicsRun.cpp:944-989` (`ExecuteBufferFlushIfIdle`, `ExecuteBufferFlushForInterrupt`)
  only flush when `MicrosSinceSubmit() >= Config::GetLabelFlushIntervalUs()`. In the surviving
  `ufc6_smoke_flush500` log with marker `label-flush-interval: 500 us`, steady intro decomposition is:

| Window | Baseline pump log | T2 flush500 log |
|---|---:|---:|
| `R_RELEASE_MEM` bubbles/frame (Iv 11-18) | ~0.98-1.08 | ~3.58-4.30 |
| `R_RELEASE_MEM` avg bubble | ~1.93-2.13 ms | ~0.82-1.19 ms |
| `R_RELEASE_MEM` ms/frame | ~1.96-2.10 | ~3.50-4.35 |
| `unattributed -` ms/frame | ~2.00-2.19 | ~1.04-1.96 |
| `R_WAIT_FLIP_DONE` ms/frame | ~0.13-0.23 | ~0.25-0.75 |
| submits/frame | ~12.4-12.6 | ~13.8-14.0 |
| intro 8-18 fps mean / gap mean | 55.11 fps / 4.38 ms | 48.66 fps / 5.64 ms |
| tutorial 23-26 fps mean | 58.67 fps | ~52-54 fps |

  The existing T2 summary in `docs/LABEL-FLUSH-ENV.md` reports ~54.6 fps / 3.35 ms gap vs ~56.0 / 3.46;
  the surviving log is worse than that summary, likely a different/drifted run. Both agree on the
  decision: the 500-us override is not an improvement and was reverted. The mechanism is clear: the gate
  is binding but lowering it splits one ~2 ms label bubble per frame into ~4 shorter bubbles plus extra
  submit/revalidation work; total `R_RELEASE_MEM` gap/frame rises. The ~0.85-1 ms average bubble at a
  500-us gate is also well above 500 us, so gate timing alone is not the whole wait.

- Together T1/T2 rule out both emulator-side slice-deferral and label-interval tuning as the intro fix.
  The remaining unexplained components are producer/guest cadence: `gpu-gap` 4.32 ms/frame, Thread_Gpu
  idle ~3.96 ms/frame waiting for guest submissions (1.78 waits × 2.25 ms, `docs/INTRO-GAP-NEXT.md` §2.3),
  and guest Job-thread waits (`guest-read-fault` tick-wait ~0.53 ms/frame plus the crowd write-fault path
  above). The T1/T2 logs did **not** capture `KYTY_THREAD_CPU_LOG` or `KYTY_FRAME_LOG` (`fl`/`thread-cpu`
  absent), so they cannot distinguish guest CPU saturation from guest-side waits.

### 4.2 Source clone scheduling facts relevant to producer-side

In the current `8a79352` clone:

- Title profile defaults (`src/main.cpp:410-411`):
  `KYTY_GPU_CORE=1`, `KYTY_SPEC_CORE=2` (set only if the environment does not already define them).
  `KYTY_SUBMIT_CORE` has no default at `commandScheduler.cpp:1410`.
- `ReserveCoreForCurrentThread` (`threadSampler.cpp:1196-1261`) maps `CoreIndex` from Windows CPU sets,
  refuses duplicates, sets the process default CPU set to all non-reserved cores (`SetProcessDefaultCpuSets`),
  restricts the calling thread with `SetThreadSelectedCpuSets`, asks other processes off reserved cores via
  `CoreKeeper`, and raises the thread to `THREAD_PRIORITY_TIME_CRITICAL` (`:1254`). If the requested core
  number is `>= cores.size()`, the function returns at the `core >= cores.size()` check without reserving
  anything. `CoreKeeper` (`coreKeeper.h`) only changes other processes' default CPU sets.
- The smoke logs confirm the resulting topology: `gpu-core: core 1 reserved (cpu set 258 of 2, others 10)`
  and `spec-core: core 2 reserved (cpu set 260 of 2, others 8)` -> 12 logical CPUs (6 physical cores),
  with GPU and speculator each taking both SMT siblings of a core; all guest threads, submit, present,
  audio and other host threads share the remaining 8 logical CPUs across 4 physical cores. `Thread_Gpu`
  also waits on `m_work_available` with `Wait`/`WaitFor` (`graphicsRun.cpp:1782-1868`) when no guest command
  is queued.
- Guest pthreads are created in `kernel/pthread.cpp`: `PthreadAttrInit` defaults guest priority 700;
  `PthreadAttrSetschedparam`/`PthreadSetprio` map guest priority <=478 to host `+2`, >=733 to `-2`, else 0
  (`pthread.cpp:2186-2210`, `3535-3565`) and store the exact guest value; `RunThread` sets the host thread
  name (`Profiler::SetThreadName`, `:3255`) but does not call `SetThreadPriority`; `PthreadYield` is
  `SwitchToThread()`/`Sleep(0)` (`:510-516`, `:3666-3668`). Thus the guest Job threads are not pinned by
  `CoreKeeper` and run on the 8 remaining logical CPUs at normal host priority while `Thread_Gpu` is
  time-critical on its reserved core.
- Relevant shipped switches remain: `KYTY_SLICE_FLUSH_DEFER=1` (`main.cpp:372`), `KYTY_EOP_IRQ_AT_CP=1`
  (`main.cpp:424`), `KYTY_GPU_CORE=1`, `KYTY_SPEC_CORE=2`, `KYTY_SUBMIT_MIN_INTERVAL_US=1000` (jogar/profile),
  and `KYTY_LATE_UPLOAD_JOIN=1`. `KYTY_LABEL_FLUSH_INTERVAL_US` is not in the current source tree
  (`emulatorConfig.cpp:255-257` returns the configured value; the T2 override was reverted).

### 4.3 Next discriminator (no source change)

1. **Measure producer threads first:** run the baseline route with
   `KYTY_THREAD_CPU_LOG=1 KYTY_FRAME_LOG=1` (with the existing `--drain-stats 10`). Capture
   `thread-cpu 5s: ... | Thread_Gpu=...% ... Job*=...% ...` and `fl` per-frame rows
   (`performanceOverlay.cpp:193-262`, `drainStats.h:196`). This settles whether Job/guest threads saturate
   the remaining cores and whether tail frames correlate with guest CPU, `gpu-thread-idle`, or label
   flushes. It is the prerequisite for any producer-side conclusion.
2. **Core-scheduling A/B (env only):** compare baseline (`KYTY_GPU_CORE=1`, `KYTY_SPEC_CORE=2`) against
   **`KYTY_SPEC_CORE=99`** (the `core >= cores.size()` no-reserve path; frees physical core 2 for guest
   producers, keeps GPU core 1 isolated). Optional arms: `KYTY_SUBMIT_CORE=3`, and diagnostic
   `KYTY_GPU_CORE=99 KYTY_SPEC_CORE=99`. Use interleaved A/B/A/B, same metrics as §3.2 plus
   `thread-cpu`; pass only with intro improvement outside drift, no tutorial/fight regression, zero
   errors/hangs, and no visual change.
3. **Optional high-interval check only if diagnostics show the label gate still matters:** use the
   existing CLI `--label-flush-interval-us 3000` or `4000` in a scratch launch (not `jogar.ps1` default;
   the 500-us run was negative, and higher values were never tested). Do not promote without the same
   pass criteria.
4. **Crowd scratch patch A/B:** run P1 (packer-only ret) with the same diagnostics; the expected upside is
   bounded by the measured ~0.31-0.71 ms/frame fault handler plus packer CPU, and the risk is unproven
   output/visual dependence. Do not ship a guest patch if `thread-cpu`/`fl` shows the intro gap is not
   producer-side or if P1 does not move fps/p95 with clean visuals.

## 5. Open unknowns / non-claims

- The runtime producer of the `0x30`-byte descriptors (descriptor count, output buffer addresses, per-call
  record counts) was not mapped. The 14-fault/frame observation and dense-estimate are bounds, not a
  measured record count.
- The GPU/CPU consumer of the `0x48`-byte output from `0x4a1e160`, and of the outputs of `0x4a21370`,
  `0x4a0ad20`, `0x4a1e9e0` and `0x4a174f0`, was not traced. "Residual crowd work is visually free" is
  not established.
- The generic phase/job runner's callback ABI and the exact meaning of the `0xbe700e23` singleton and
  the `0x3bf1450`/`0x3befea0` platform checks were not fully resolved; statements about `state+0xe70`
  cover only stores visible in `0x4a0a0b0`.
- No packer instruction-time measurement, no crowd-mod-disabled draw-count run, and no T1/T2
  `thread-cpu`/`fl` capture exists in the logs analysed here. The T2 summary numbers and the surviving
  `ufc6_smoke_flush500` log differ in magnitude; both are negative for the 500-us change.
- No patched build or gameplay run was performed for this document; all patch/A-B items are proposals
  with exact static addresses/bytes, not tested results.
