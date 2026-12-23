# Guest write-fault PC `0x904a1e1fe` (RVA `0x4a1e1fe`, flat `0x4a1e1fe`)

Scope: static analysis only. No source or payload file was changed; this is the only file written.
No game launch, runtime trace or REA MCP was used. `eboot-flat.bin` is `%TEMP%/eboot-flat.bin`;
`eboot.bin` is the original PPSA23566 01.004 guest image. All addresses below are guest RVAs
(guest PC `0x904a1e1fe` = guest base `0x900000000` + RVA `0x4a1e1fe`), unless marked as flat
indexes. Analysis used Python 3 + Capstone 5.0.7.

## 1. Mapping validation

- Flat image size is 179,175,516 bytes and equals original `eboot.bin[0x4000:]` byte for byte
  (original size 179,191,900). The program headers have PT_LOAD 0: `offset 0x4000`, `vaddr 0`,
  `filesz = memsz = 0x7ed862c` (`R-X`), so for this target
  `flat_index = file_offset - 0x4000 = RVA`.
- RVA `0x4a1e1fe` is inside PT_LOAD 0. The corresponding original file offset is `0x4a221fe`
  (`0x4a1e1fe + 0x4000`), and bytes there are `4c 89 09`, identical to the flat image.
- All bytes cited below were read from the flat image and match the original `eboot.bin` at
  file offset `RVA + 0x4000`.

## 2. Bottom line

`0x4a1e1fe` is the first store in a small leaf SIMD packing helper at **`0x4a1e160`**
(`0x340` bytes, `ret` at `0x4a1e4a0`):

```
04a1e1f8: 48 31 c7     xor rdi, rax
04a1e1fb: 49 21 f9     and r9, rdi
04a1e1fe: 4c 89 09     mov qword ptr [rcx], r9      <== logged write-fault PC
04a1e201: c5 f8 10 9e 00 ff ff ff   vmovups xmm3, xmmword ptr [rsi - 0x100]
```

The helper is called only from a larger function at **`0x4a1dd90`** (`0x3bf` bytes, standard
prologue `55 48 89 e5 41 57 41 56 41 55 41 54 53 48 81 ec b8 00 00 00`, `ret` at `0x4a1e14f`):
the call is `0x4a1e11d: e8 3e 00 00 00` (`call 0x4a1e160`). `0x4a1dd90` has only one caller,
`0x4a0ace7` (`e8 a4 30 01 00`) inside **`0x4a0ac90`**.

`0x4a0ac90` is a **worker-job callback of the Crowd/Swarm subsystem**, not one of the eight
Swarm phase callbacks listed in `docs/EBOOT-REA-DEEP.md` §5.1/§5.2. It is registered by the Crowd
component-state initializer `0x4a0a0b0` (called from the Swarm job constructor `0x4a1e4b0` at
`0x4a1e93a`) via the job/task framework `0x14ed6d0`. It remains active with the shipped
"No crowd + no crowd animation" visual patch because that patch only changes five phase callbacks
and the `0x4a1e9a0` thunk; it does not touch this worker or its packer.

Classification: **crowd (Swarm) update-job data packing for rendering/instance buffers** — not
physics and not streaming; it is in the same Crowd component that owns prop-bone/probe strings,
but its exact consumer and whether its input is animation pose data are not established by this
static analysis.

## 3. Call chain and evidence

```
0x4ac480d  call 0x4a1e4b0            (Swarm/Crowd job constructor; only direct caller)
   0x4a1e4b0 ...                     register 8 Crowd phases (docs/EBOOT-REA-DEEP.md §5.1)
   0x4a1e93a  call 0x4a0a0b0         (Crowd ECS/runtime component initializer)
      0x4a0a3a3  lea rsi, [rip+0x8e6]       ; rsi = 0x4a0ac90
      0x4a0a3aa  mov rdi, r13                ; job = state+0xd78
      0x4a0a3ad  mov rdx, r12                ; allocator
      0x4a0a3b0  mov rcx, r14                ; 0xbe700e23 context object
      0x4a0a3b3  xor r9d, r9d
      0x4a0a3bd  call 0x14ed6d0              ; job setup; 0x14ed5b0 stores rsi at [job+0x80]
0x14ed5b0                            ; stores callback rsi=0x4a0ac90 at [job+0x80] (0x14ed678)
0x4a0ac90  (guest Job threads)       ; worker callback (0x86 bytes, ret at 0x4a0ad16)
   0x4a0ace7  call 0x4a1dd90
0x4a1dd90                            ; per-descriptor crowd data update
   0x4a1e11d  call 0x4a1e160
0x4a1e160                            ; packed-output writer
   0x4a1e1fe  mov qword ptr [rcx], r9   ; logged write-fault PC
```

### 3.1 `0x4a0ac90` is registered by the Crowd component initializer

`0x4a0a0b0` (flat `0x4a0a0b0`, `0xbb2` bytes, `ret` at `0x4a0ac62`) has only one direct caller:
`0x4a1e93a: e8 71 b7 fe ff` inside constructor `0x4a1e4b0` (which itself has only one direct
caller, `0x4ac480d`). Its code/string references identify it unambiguously:

| Ref site | Target | String / meaning |
|---|---|---|
| `0x4a0a6ad` `lea rsi,[rip+0x498fb36]` | `0x939a1ea` | `crowdCullJob` |
| `0x4a0a6fa` `lea rsi,[rip+0x16c6f]` | `0x4a21370` | callback stored by `0x3078e40` for `crowdCullJob` |
| `0x4a0a915` `lea rsi,[rip+0x4a40c53]` | `0x944b56f` | `mainPassJob` |
| `0x4a0a97a` `lea rsi,[rip+0x39f]` | `0x4a0ad20` | callback stored by `0x3078e40` for `mainPassJob` |
| `0x4a0aa22` `lea rsi,[rip+0x47f22a9]` | `0x91fccd2` | `crowdUpdateLightProbesJob` |
| `0x4a0aa35` `lea rsi,[rip+0x47f2022]` | `0x91fca5e` | `Crowd` |
| same string table (adjacent, not proven referenced here) | `0x939a210` | `EcsSwarmShapeRuntimeComponent` |
| `0x4a0a87d` / `0x4a0a89b` / `0x4a0a8b9` | `0x92e85a5` / `0x939a1b8` / `0x939a1c9` | `propBoneIndexArray` / `propOffsetMatrix` / `propBonePoseMatrix` |
| `0x4a0a801`/`0x4a0a81f`/`0x4a0a844` | `0x932367e` / `0x94c35e8` / `0x944b55c` | `lightmapDirectionB` / `skyVisibilityTexture` / `crowdProbeEncoding` |

Thus `0x4a0a0b0` initializes the Crowd state object (`0xea0` bytes allocated at `0x4a1e8de`,
stored at `[job+0x330]`) and registers two more phase callbacks inside it (`crowdCullJob` ->
`0x4a21370`, `mainPassJob` -> `0x4a0ad20`) plus the worker job at `state+0xd78` whose callback is
`0x4a0ac90`.

The worker registration:

```
04a0a334: xor r15d, r15d
...
04a0a356: lea r13, [rbx + 0xd78]        ; embedded job object
...
04a0a386: call 0x14f83d0                ; allocate context object (0xbe700e23)
04a0a38b: mov r14, rax
04a0a39a: call 0x307c640                ; query count (r8d = rax - 1)
04a0a3a3: lea rsi, [rip + 0x8e6]        ; rsi = 0x4a0ac90
04a0a3aa: mov rdi, r13                  ; job = state + 0xd78
04a0a3ad: mov rdx, r12                  ; allocator
04a0a3b0: mov rcx, r14                  ; context object
04a0a3b3: xor r9d, r9d
04a0a3bd: call 0x14ed6d0
```

`0x14ed6d0` calls `0x14ed5b0`, which stores its second argument (`0x4a0ac90`) at
`[job+0x80]` (`0x14ed678: mov [r15+0x80], r12`, with `r12 = rsi` from `0x14ed5cb`). The only
rip-relative code reference to `0x4a0ac90` in the flat image is the `lea` at `0x4a0a3a3`; there
is no direct call, absolute pointer or vtable pointer to it in the flat file. (Pointers in BSS
tables can be runtime-initialized and are not visible in the flat image; the registration above
is the direct one.)

### 3.2 `0x4a0ac90` dispatch loop

`0x4a0ac90` takes the job context in `rdi`, and `rdx`/`rcx` as scheduler arguments. It loops
claiming chunk indices through `0x14eee50` -> `0x14eed10` (lock/xadd work-stealing chunk pool).
Each index addresses a `0x30`-byte descriptor in the array at `[rdi]`:

```
04a0acd0: mov eax, [rbp - 0x34]        ; index from 0x14eee50
04a0acd3: mov rcx, [r15]               ; descriptor array base
04a0acd6: lea rax, [rax + rax*2]       ; index * 3
04a0acda: shl rax, 4                   ; index * 0x30
04a0acde: mov rdi, [rcx + rax + 0x20]  ; descriptor->state (0xea0-byte Crowd state)
04a0ace3: lea rsi, [rcx + rax]         ; descriptor
04a0ace7: call 0x4a1dd90
```

The descriptor fields used by `0x4a1dd90` are: `[+0x00]` byte mode, `[+0x04]` dword count,
`[+0x08]` byte temp-buffer mode, `[+0x0c]` dword start index, `[+0x10]` qword source position
array, `[+0x18]` byte copy-back flag, `[+0x20]` qword Crowd state, `[+0x28]` qword output buffer.
The descriptor contents are produced at runtime; the static image does not contain the task's
instance counts.

### 3.3 `0x4a1dd90` per-descriptor work and the branch to the packer

With `rdi` = Crowd state and `rsi` = descriptor, `0x4a1dd90`:

1. Reads descriptor fields and clamps the count:
   `r14d = min(descriptor->count, [[state+0xc58]+0x10] - start)` (fallback to `count` when
   `start+count <= [[state+0xc58]+0x10]`), `r13d = descriptor->start`, `r15d = descriptor->count`.
2. Reads mask word `[ [state+0xc40] + 0x6a ]` (the same Crowd scene/context pointer `+0xc40`
   used by the crowd phases in `docs/EBOOT-REA-DEEP.md` §5.2).
3. If descriptor byte `[+0x00] != 0`, runs a distance-threshold loop comparing source positions
   (base record array `[state+0xaa8]`, or a temporary allocation when descriptor byte `[+0x08] == 1`)
   against the position array at `[state+0xac8]` (`0x7512f00`/`0x7ed7080`; threshold from runtime
   global pointer `[0xb1151e8]` -> `[obj+0x29c]` at `0x4a1de7f..0x4a1deaf`); for each record past
   the threshold it calls `0x7512f00` and writes the source position into `[state+0xac8]`.
   If descriptor byte `[+0x00] == 0`, it calls `0x7512f00` for all `count` records and, when
   descriptor byte `[+0x18]` is set, copies 16-byte positions into `[state+0xac8]` (`memcpy` at
   `0x7ed7080`, `0x4a1df3c..0x4a1df7b`).
4. Reads `eax = dword [state+0xe70]` at `0x4a1df87`:
   - `eax == 1` (`0x4a1df90: je 0x4a1e0ff`): calls `0x4a1e160` with
     `rsi = source record array`, `rdx = descriptor->output`, `rcx = start`, `r8d = count`,
     `r9d = 1`.
   - `eax == 0` and count != 0: runs a per-record loop calling `0x3bf7200` and writing
     `0x20` bytes per element to `output + start*0x20` (`0x4a1dfae..0x4a1e0f7`), a different
     output layout.
   - `eax` other than 0/1: no packing call.

`state+0xe70` is set at `0x4a0ac6d` from `[[state+0xc40]+0x2c]` (only on the `0x4a0ac63` path,
after `0x3bf1450() != 3`); it is not an emulator setting and is read from the Crowd scene data.

### 3.4 `0x4a1e160`: the exact writes

`0x4a1e160` is a frameless leaf function (`test r8d,r8d; je 0x4a1e4a0`; no stack, no calls):

```
04a1e184: lea ecx, [rcx + rcx*8]     ; start * 9
04a1e17b: vpbroadcastw xmm2, ...     ; 16-bit compare threshold from 0x95d5a3a
04a1e187: movabs rax, 0x4000400040004000
04a1e191: add rsi, 0x110             ; bias so offsets below are [record + 0x00..0x110]
04a1e198: lea rcx, [rdx + rcx*8]     ; output + start * 0x48
04a1e19c: mov edx, r9d
04a1e19f: shl rdx, 5
04a1e1a3: lea rdx, [rdx + rdx*8]     ; r9d * 0x120 = source record stride
04a1e1b0: loop over r8d records:
    vmovups xmm3, [rsi-0x110]        ; record + 0x00 + 0x10*i
    vaddps  xmm3, xmm3, [rsi-0x80]   ; + record + 0x90 + 0x10*i
    ... vpsrld/vpand/vpackssdw/vpackusdw/vpsllw/vpor/vpcmpgtw ...
    vmovq   rdi, xmm3
    vmovq   r9, xmm4
    xor     rdi, rax
    and     r9, rdi
    mov     [rcx + 8*i], r9          ; i = 0..8; i=0 is 0x4a1e1fe
    ...
    mov     [rcx + 0x40], r9         ; i=8 at 0x4a1e48f
    add rcx, 0x48
    add rsi, rdx                     ; next 0x120-byte source record
    dec r8d
    jne 0x4a1e1b0
04a1e4a0: ret
```

Exact store sites in the helper:

| RVA | Bytes | Instruction |
|---|---|---|
| `0x4a1e1fe` | `4c 89 09` | `mov qword ptr [rcx], r9` (**logged PC**) |
| `0x4a1e24f` | `4c 89 49 08` | `mov qword ptr [rcx + 8], r9` |
| `0x4a1e2a1` | `4c 89 49 10` | `mov qword ptr [rcx + 0x10], r9` |
| `0x4a1e2f3` | `4c 89 49 18` | `mov qword ptr [rcx + 0x18], r9` |
| `0x4a1e345` | `4c 89 49 20` | `mov qword ptr [rcx + 0x20], r9` |
| `0x4a1e397` | `4c 89 49 28` | `mov qword ptr [rcx + 0x28], r9` |
| `0x4a1e3e9` | `4c 89 49 30` | `mov qword ptr [rcx + 0x30], r9` |
| `0x4a1e43b` | `4c 89 49 38` | `mov qword ptr [rcx + 0x38], r9` |
| `0x4a1e48f` | `4c 89 49 40` | `mov qword ptr [rcx + 0x40], r9` |

Per source record the helper reads 18 `float4`s (two groups of 9, at record offsets
`0x00..0x80` and `0x90..0x110`), adds corresponding groups, bit-slices/packs each 4-float sum
into 4 x 16-bit lanes with a compare/mask and the `0x4000400040004000` XOR bias, and writes
9 qwords = `0x48` bytes. The first store of each `0x48`-byte output block is the faulting store
at `0x4a1e1fe`; the following 8 stores fall in the same `0x48`-byte block and are not the reported PC.
The destination pointer comes from descriptor `[+0x28]`; it is a runtime buffer address, not a
static location. The fact that stores at `0x4a1e1fe` take guest write faults means the destination
pages are tracked/write-protected by the emulator's guest write-fault accounting; this is the
expected source of `tick-wait guest-write-fault` / `fault-site write pc=0x904a1e1fe`. The exact
host protection/coherency code is outside this guest-only analysis.

## 4. Crowd / phase mapping and classification

- **Which subsystem:** Crowd/Swarm. `0x4a0a0b0` is reached only from the Swarm constructor
  `0x4a1e4b0`; it initializes the `0xea0`-byte Crowd state, registers `crowdCullJob` and
  `mainPassJob`, references `crowdUpdateLightProbesJob` and `Crowd` (the surrounding string table
  also contains `EcsSwarmShapeRuntimeComponent`),
  `propBoneIndexArray`, `propOffsetMatrix`, `propBonePoseMatrix`, lightmap/probe attributes, and
  installs `0x4a0ac90` as the worker callback for the job at `state+0xd78`.
- **Relation to the known phases:** it is **not** inside any of the eight phase callbacks in
  `docs/EBOOT-REA-DEEP.md` §5.1 (`0x4a1e9a0/9c0/9e0/a70/a80/a90/aa0/ab0`) nor inside their bodies
  (`0x4a14a00`, `0x4a15340`, `0x4a15750`, `0x4a17250`, `0x4a174f0`, `0x4a1e9e0`). It is a separate
  live worker job created by the same constructor. The shipped crowd patch (`0x04A14A45`,
  `0x04A1540B`, `0x04A1581C`, `0x04A1731C`, `0x04A1E9A0`) does not patch `0x4a0ac90`,
  `0x4a1dd90` or `0x4a1e160`.
- **Why it stays active under "No crowd + no crowd animation":** the shipped mod only NOP/JMPs
  four phase branch guards and changes `0x4a1e9a0` to `ret`; the Crowd component's worker job and
  its `0x4a0ac90 -> 0x4a1dd90 -> 0x4a1e160` path are outside that patch. This is an additional
  live Crowd path beyond the two already noted as unpatched
  (`crowdTerrainCull` `0x4a1e9e0` and `crowdEsResolveShaderInstances` `0x4a174f0`).
- **Not physics:** no rigid-body, collision, scene-query, motion or physics-like calls; the code
  is a per-record arithmetic packing loop plus a 16-byte position copy/distance filter.
- **Not streaming:** no file, asset, network, transfer or readback string/call in this path; work
  is supplied by in-memory descriptors and writes a fixed-stride output buffer.
- **Animation/transform packing:** input records are `0x120` bytes = 18 `float4`s; output is
  `0x48` bytes = 9 qwords of 4 x 16-bit packed lanes per element (or `0x20` bytes/element in the
  `state+0xe70 == 0` path). The same component names prop-offset/prop-bone-pose matrices and
  probe/lightmap attributes, so this is best described as **Crowd prop/instance transform or
  pose-buffer packing for rendering**, not as a gameplay/physics update. Whether the 18
  `float4`s are two pose/matrix halves or something else is inferred from layout and component
  strings; no runtime consumer was mapped.

## 5. Why the fault is intro-heavy

`docs/INTRO-GAP-NEXT.md` §3.4 reports `pc=0x904a1e1fe` on `Job1/Job2/Job4/Job5/Job6`:
7,315-7,795 write faults per 10 s in every intro interval 8-18, 5,202-6,044 in pre-fight 19-21,
and absent from the tutorial top-8 rows (23-26); 173-281 ms per 10 s = 0.31-0.51 ms/frame
aggregated, 0.022-0.048 ms per fault. The function is called once per processed descriptor (each
call writes `count * 0x48` bytes in mode 1, starting at `output + start*0x48`), so the fault PC is
consistent with one fault per output block/page group per call while the intro has many active
Crowd/prop work items. This static analysis cannot count descriptors or test whether the tutorial
simply has fewer Crowd items or lower per-item counts; it only establishes the code and its
Crowd ownership.

## 6. Patch/switch assessment

- **Existing switch:** no emulator `KYTY_*` switch in the repo patch/evidence or shipped visual patch targets
  `0x4a0ac90`, `0x4a1dd90` or `0x4a1e160`. The shipped visual/performance/quality JSONs contain
  `0x04A1E9A0` in this address neighborhood but no patch for these three functions. The emulator
  fault-tracking env switches (`KYTY_FAULT_SCAN_ON_FLIP`, `KYTY_FAULT_SCAN_GPU_FLIP`,
  `KYTY_UNMAP_*`, etc.) govern when/which dirty ranges are processed, not whether this guest store
  is tracked; nothing in the repo evidence shows they would remove this PC's write-fault wait.
- **Skip the whole worker:** changing the first byte of `0x4a0ac90` from `55` to `c3` (`ret`)
  would make every job callback return immediately. That removes the packer path and its
  write-fault wait, but also skips the descriptor distance-filter and position copies into
  `[state+0xac8]` in `0x4a1dd90`. Those values are Crowd state potentially read by live Crowd
  phases/consumers; stale data may cause missing/corrupt crowd/prop rendering, or worse if any
  game-side consumer expects them. Not safe without a full visual/gameplay validation; not a
  proven no-op.
- **Skip only the packer:** changing `0x4a1e160` from `45` to `c3` would keep `0x4a1dd90`'s state
  updates but leave the `0x48`-byte output blocks unwritten for every mode-1 call. That is more
  surgical for the fault PC only if the output buffer is not required when crowd drawing is
  disabled; this is not established. If any live draw or indirect job reads those buffers, stale
  or uninitialized transforms can corrupt Crowd geometry or cause GPU-side failures. Not safe
  without validation.
- **Flip the layout flag:** forcing `[state+0xe70] = 0` selects a different output layout
  (`0x20` bytes/element via `0x3bf7200` instead of `0x48` bytes/element via `0x4a1e160`). The
  consumer format depends on this flag; flipping it cannot be safe.
- **Size of any benefit:** the directly measured write-fault wait attributed to this PC is
  ~0.31-0.51 ms/frame aggregated over guest threads (or `tick-wait guest-write-fault`
  0.16-0.18 ms/frame) in the steady intro, plus unmeasured guest CPU time inside `0x4a1e160`.
  The intro gap is `gpu-gap` 4.32 ms/frame and Thread_Gpu idle 3.96 ms/frame; removing this path
  alone cannot close the gap unless the packer CPU is much larger than its fault wait, which this
  log/static analysis does not establish. Do not trade the other intro work (`T2`,
  `--label-flush-interval-us`) for this patch.

## 7. Safe next test

1. Keep the existing `docs/INTRO-GAP-NEXT.md` T2 test as the primary discriminator; do not ship a
   guest patch from this analysis.
2. If the `0x904a1e1fe` cost needs to be bounded, use a **scratch-only visual JSON** (never
   `ufc6-visual-01.004.json` in the repo, never the payload) with one byte at `0x04A1E160`
   changed `45 -> C3` (`ret`), and separately a scratch variant with `0x04A0AC90` `55 -> C3`.
   Run the standard 240 s replay (fresh working dir, warm cache per arm, same args/env as
   `jogar.ps1`, interleaved A/B/A/B) and check:
   - `fault-site write pc=0x904a1e1fe` rows vanish (or drop >90%), and `tick-wait
     guest-write-fault` / `write-faults/frame` drop in intro intervals 11-18;
   - any intro fps / `gpu-gap` / `gpu-thread-idle` change (expected <=0.5 ms/frame from the
     measured fault component unless packer CPU dominates) and no tutorial/pre-fight regression;
   - zero Error/Fatal, no new `slow-wait`, correct intro/cinematic and tutorial visuals
     (crowd/prop geometry, shadows, HUD) and a normal playable fight/tutorial segment;
   - if either visual or gameplay validation fails, discard the scratch variant immediately.
3. For a non-invasive check of Crowd dependence (no code patch), compare a scratch visual variant
   with the shipped Crowd patch disabled (crowd restored) against the shipped config on the same
   route; if the `0x904a1e1fe` fault count rises with Crowd restored, that confirms the Crowd
   population dependence without shipping any new guest patch.

## 8. Remaining uncertainties

- The runtime producer of the `0x30`-byte descriptors (work counts and output buffer
  addresses), the exact layout/semantics of the 18 `float4` inputs and 16-bit output, and the
  GPU/CPU consumer of the output buffer were not traced (`0x4a06760` is called during component
  init with scene/state parameters and is a likely setup path, but its output was not mapped).
- The meaning of the `state+0xe70` scene flag (`[scene+0xc40]+0x2c`) and the `0x3bf1450()`
  platform check was not identified beyond the branch.
- BSS-resident runtime pointer tables (including any runtime-initialized vtable entries) are
  zero in the flat image and cannot be checked statically; only direct calls, rip-relative
  references and absolute file-backed pointer scans were used.
- No runtime measurements beyond those already recorded in `docs/INTRO-GAP-NEXT.md` were taken;
  all time/rate figures in §5 are citations to that document.
