# Upstream Radar — UFC 6 / KytyPS5 / AMD RDNA1

Data da coleta / Collection date: **2026-12-21** (horários da API GitHub em UTC, consultados via `gh` autenticado como `fernando053`).
Escopo: apenas pesquisa documental (GitHub API/CLI). Nenhum arquivo de jogo, chave, firmware ou ROM foi acessado ou incluído.
Este documento separa **fatos verificados hoje** de **hipóteses/especulações** e prioriza integrações acionáveis para este repositório.

> **Atualização pós-coleta (2026-12-23) / Post-collection update:** este documento é um snapshot de 2026-12-21. Depois dele: o patch local passou a ter **52 arquivos** (`git apply --stat`: 2.718 inserções(+), 209 deleções(-); SHA-256 `f8ede35a57db893fa1a5fdc9292f73d2f32e71fe3f50b154e46d129e90af8c29`), o `gamePatch.cpp` com `KnownPace`/`GameSpeedLine` foi adotado no patch local (b2790fc), e `source/README.md` registra a árvore patcheada `afe6e52`. O estado intermédio de 50 arquivos / `e6f7b413…` e os números "42 arquivos"/"39 de 42" abaixo são históricos da coleta.

---

## Sumário executivo (PT)

1. **Upstream `KytyPS5/KytyPS5` está parado desde 2026-12-04 (`d3e325159e`)**, mas recebeu uma grande leva de PRs abertas entre 09 e 21/12/2026 do mesmo autor (`Nawid3333`), várias diretamente ligadas a **UFC 6**, **AMD/RDNA1/RDNA2**, **barycentrics**, **wave32 em subgroup de 64 lanes**, **readback/unmap/drain** e **HTile**. Nenhuma foi mergeada ainda; o `main` público não contém essas correções.
2. **Dois PRs são específicos de UFC 6 e de baixo risco**: **#2799** (perda de clears de HTile → blocos pretos/silhuetas rasgadas nos lutadores) e **#2798** (imagem de profundidade adotada como stencil → saída `slotVector.h` nos menus). São pequenos (+114/-8 e +97/-1) e `mergeable: true`. Nosso patch local **não** os contém.
3. **`Womack1127/KytyPS5-UFC6` avançou além da nossa base (`5a09ff29`, 16/12)**: branches `test-1.3.5` (+2 commits) e `ufc6` (+4 commits, releases **v1.3.5 / v1.3.5.1 / v1.3.6** de 19/12). Traz renderização multi-thread (`drawForker`), fila de present própria, correções de crash do FSR FG na AMD, stack bounds para Windows 11 26H2, e **Pace v3 conhecido para 01.004/01.005** em `gamePatch.cpp` + medidor de game-speed. Porém **39 dos então 42 arquivos patcheados colidem** com o diff dele (hoje o patch local tem 50 arquivos): rebase é trabalhoso; cherry-pick seletivo é mais seguro.
4. **Fork UFC 6 específico**: `fxandrei/KytyPS5-ufc6`, branch `ufc6-perf` (release preview de 19/12, GPL-2.0), baseado no `main` do upstream (não no fork do Womack), com investigação de render 4K, `frameTrace`, coleta de dead-alias textures, diagnóstico de readback/unmap e `docs/ufc6-rendering-investigation.md`. Serve como referência/diagnóstico; não é merge direto.
5. **Ecossistema UFC 6**: overlay Parsectagon atualizado até **v0.9.100** (17/12, GPL-2.0) — nosso pacote traz v0.9.97; cheats `_Patches/PPSA23566.json` do `Danteh3-lab/kytyps5-2player-patch` (GPL-2.0) são a origem do nosso `ufc6-cheats-01.004.json` (Pace v3, no crowd, unlock) e já têm versão 01.005.
6. **RDNA1 / upscalers**: nada novo de FSR que ajude RDNA1 — FidelityFX SDK mais recente é v2.4.0 (28/10, foco em ML "Redstone"/FSR4-class, provavelmente não para RDNA1; não verificado). `OptiScaler`/`AMD-NR` são wrappers D3D11/12 e GPL-3.0, não se aplicam ao swapchain Vulkan do Kyty. `LumeGX-RDNA1` (GPL-3.0, D3D12/Xbox) tem técnicas úteis de RDNA1 (barycentrics em geometry stage, fallback de mesh shaders, hang de leitura nonuniform), mas **licença incompatível** para copiar código em projeto GPL-2.0-only.
7. **Nenhum fork novo de `KytyPS5-UFC6` foi encontrado** (o repo tem `forks_count: 0`; o API de forks retornou vazio). Não localizei repositório/usuário `CarRamRod` nem fork "Saros" via as buscas do GitHub; `Saros` aparece como jogo nos PRs/issues do upstream, não como fork do UFC 6.

### Top 5 integrações (resumo)

| # | Ação | Origem | Esforço | Risco | Licença |
|---|---|---|---|---|---|
| 1 | Portar PRs **#2799 + #2798** (HTile clears / stencil association, ambos "(UFC 6)") | `KytyPS5/KytyPS5` | Baixo (2–4 h cada, inclui rebuild/smoke) | Baixo–Médio (conflito em `textureCache.cpp`, que já patchamos) | GPL-2.0 |
| 2 | Pacote de correções de shader AMD: **#2734** (wave32 em 64 lanes), **#2873** (DPP `quad_perm` via quad ops), **#2880 + #2896** (barreiras do compilador proprietário AMD), **#2893** (I/J interpolados 1x), **#2899** (draw só-ID sem PS) | `KytyPS5/KytyPS5` | Médio (0,5–2 dias por PR) | Médio (conflitos em emitter/flow/program; validar no RDNA1/amdvlk real) | GPL-2.0 |
| 3 | **Feito em b2790fc:** cherry-pick de `gamePatch.cpp` (KnownPace 01.004/01.005 + `GameSpeedLine`) já aplicado; restam apenas etapas B/C (multi-thread/own-queue) se desejado | `Womack1127/KytyPS5-UFC6` | Baixo (gamePatch, feito) a Alto (rebase, 2–4 dias + re-A/B) | Alto no rebase; Baixo no gamePatch | GPL-2.0 |
| 4 | Trio readback/unmap/drain: **#2886** (save GPU-written images antes do unmap), **#2889** (edge pages com read-back ligado), **#2802** (read back buffer sem flush); opcional **#2615** (drenar comandos GPU no FlipQueue) | `KytyPS5/KytyPS5` | Médio | Médio (mexem em `textureCache.cpp`, `renderContext`, `commandScheduler` — já patchados) | GPL-2.0 |
| 5 | Atualizar overlay **v0.9.97 → v0.9.100** e revisar cheats/jogo 01.004 contra `Danteh3-lab` (`_Patches/PPSA23566.json`); opcionalmente adotar ideias de diagnóstico do `fxandrei` (`frameTrace`, `GameSpeedLine`) | `thyaguster/ufc6-parsectagon-overlay`, `Danteh3-lab/kytyps5-2player-patch`, `fxandrei/KytyPS5-ufc6` | Baixo–Médio | Baixo (overlay/cheats); Médio (binários de terceiros → auditar/notices) | GPL-2.0 / GPL-2.0 / GPL-2.0 |

---

## Executive summary (EN)

1. Upstream `KytyPS5/KytyPS5` `main` is unchanged since `d3e325159e` (2026-12-04), but a large batch of open PRs landed 09–21 Dec 2026 by `Nawid3333`, many directly relevant to UFC 6, AMD/RDNA1/RDNA2, barycentrics, wave32-in-64-lane subgroups, readback/unmap/drain, HTile and AMD driver workarounds. None are merged.
2. **PRs #2799 and #2798 are UFC 6-specific, small and `mergeable: true`** (lost HTile clears → black blocks/torn fighter silhouettes; depth image adopted as stencil association → `slotVector.h` exit in menus). They are **not** in our local patch.
3. `Womack1127/KytyPS5-UFC6` is ahead of our base `5a09ff29`: `test-1.3.5` (+2 commits) and `ufc6` (+4 commits, releases v1.3.5/v1.3.5.1/v1.3.6 on 19 Dec). Adds multi-thread draw forking, a dedicated present queue, AMD FSR-FG crash fixes, guest stack bounds, and known Pace v3 rows for game versions 01.004/01.005 plus a game-speed meter. **39 of the 42 patched files at collection time overlap its diff** (the patch now has 52 files), so a full rebase is expensive; cherry-picks are safer.
4. `fxandrei/KytyPS5-ufc6` (`ufc6-perf` branch, Dec 19 preview) is the only actively maintained UFC 6-focused fork found, based on upstream `main` (not Womack's fork), with 4K investigation notes, frame trace, dead-alias texture GC and GPU diagnostics. Useful as reference/diagnostics, not a direct merge.
5. UFC 6 tooling: Parsectagon overlay is now **v0.9.100** (GPL-2.0; we ship v0.9.97); `Danteh3-lab/kytyps5-2player-patch` (GPL-2.0) is the upstream source of the 01.004 cheat JSON (Pace v3 / no crowd / unlock) and has a 01.005 cheat file.
6. FSR/RDNA1: latest FidelityFX SDK is v2.4.0 (2026-10-28), focused on ML "Redstone" tech; unlikely to help RDNA1 (unverified). OptiScaler/AMD-NR are D3D wrappers and GPL-3.0 — not applicable to Kyty's Vulkan swapchain. LumeGX-RDNA1 (GPL-3.0, D3D12) has useful RDNA1 techniques (barycentrics stage, mesh-record fallback, nonuniform-read GPU hang fix) but its license is incompatible for copying code into this GPL-2.0-only repo.
7. No new `KytyPS5-UFC6` forks exist (`forks_count: 0`, forks API empty). No `CarRamRod` user/repo or "Saros" fork was found; "Saros" is a game title in upstream PRs/issues.

---

## 1. Baseline verificado neste repositório (fonte local, sem execução do jogo)

- Base upstream declarada em `source/README.md` e `README.md`: `Womack1127/KytyPS5-UFC6` commit `5a09ff29d6ecac072c028e9270c2e247c8cf3e7e` (2026-12-16, "README: update status with current measurements"); versão local `v1.3.5-AMD-RDNA1` (`version.txt`).
- `source/kytyps5-ufc6-rdna1.patch`: **52 arquivos** no estado atual (eram 50 no estado intermédio e 42 na coleta de 2026-12-21; ver atualização pós-coleta no topo). Inclui (segundo `source/README.md` e verificação por `grep` no patch): mudanças de liberação de imagens idle do cache de texturas (portadas dos PRs #2551/#1395), diário/preload de shaders (`_PipelineCache/PPSA23566.shaders`/`.gfx`), fallback de leitura "clean/ordinary" em `ResourceMaterialization.cpp` (flicker/cabelo branco), perfil de portabilidade RDNA1, integração do launcher `ufc6/` e, desde b2790fc, `src/loader/gamePatch.cpp` com KnownPace/GameSpeedLine; o estado atual inclui ainda a guarda HDR do launcher e o fallback BC6H raw-storage alias.
- Verificado por `grep`: o patch local continua **sem** `AssociateStencil`/`ClearMeta`/`stencil_ids` (correções #2798/#2799 — equivalências locais em docs/PR-IMPORT-TEST.md); porém **agora contém** `src/loader/gamePatch.cpp` com `KnownPace`/`GameSpeedLine` (cherry-pick do Womack v1.3.6 em b2790fc).
- `ufc6-cheats-01.004.json` contém as opções "Real-time game speed v3", "No crowd", "No crowd + no crowd animation" e "Unlock all fighters" — mesmos nomes do `_Patches/PPSA23566.json` do `Danteh3-lab/kytyps5-2player-patch`.
- Plataforma alvo documentada: RX 5700 XT (RDNA1, gfx1010), `amdvlk 26.12.1`, 1920×1080, FSR 3.1.6, render scale 0.7.

## 2. Upstream `KytyPS5/KytyPS5` (verificado 2026-12-21)

Repositório: https://github.com/KytyPS5/KytyPS5 — GPL-2.0, `main`, último push **2026-12-04T01:23:55Z** (release `KytyPS5-2026-12-04-d3e3251`, commit `d3e325159e`). **Nenhum commit novo em `main` desde 04/12.** Forks: 1730; estrelas ~13.1k.

### 2.1 PRs abertos mais relevantes (todos `state: open`, ainda não mergeados)

> Observação: os PRs abaixo foram criados/atualizados entre 09/12 e 21/12/2026, são de autoria principal de `Nawid3333` (vários com testes em `tests/ShaderRecompilerComputeTests.cpp` ou `tests/shaderCfgTests.cpp`), e o campo `mergeable` do GitHub estava `true` na coleta, exceto onde indicado.

#### Específicos de UFC 6 / PPSA23566

| PR | Título | Criado / atualizado | Tamanho | Arquivos-chave | Por que importa |
|---|---|---|---|---|---|
| [#2799](https://github.com/KytyPS5/KytyPS5/pull/2799) | graphics: keep HTile clears while a depth surface is bound in another format (UFC 6) | 13/12 / 13/12 | +114/-8, 2 arquivos | `src/graphics/host_gpu/renderer/cache/textureCache.cpp`, `tests/ShaderRecompilerComputeTests.cpp` | Causa raiz de **blocos pretos/silhuetas rasgadas nos lutadores** no UFC 6 (PPSA23566), reportado em #1743/#2019. Supera #1743 (co-autoria de `0xcrstn`). |
| [#2798](https://github.com/KytyPS5/KytyPS5/pull/2798) | renderer: do not adopt a depth image as a stencil association (UFC 6) | 13/12 / 13/12 | +97/-1, 2 arquivos | `textureCache.cpp`, `tests/ShaderRecompilerComputeTests.cpp` | Corrige a saída `condition (!is_allocated(id)) is true` em `slotVector.h` nos menus do UFC 6 (#1751). `AssociateStencil` deixa de reutilizar imagens de profundidade. |
| [#2551](https://github.com/KytyPS5/KytyPS5/pull/2551) | graphics: release idle images when GPU memory cannot be allocated | 25/11 / 19/12 | — (já portado parcialmente por nós, cf. `source/README.md`) | `textureCache.cpp` | Já citado no nosso patch; continua aberto no upstream. Útil para acompanhar revisões/ajustes posteriores. |
| [#1743](https://github.com/KytyPS5/KytyPS5/pull/1743) | graphics: keep HTile clear state while its depth surface is bound (PPSA23566) | 20/10 | substituído por #2799 | — | Histórico do mesmo bug. |
| [#1751](https://github.com/KytyPS5/KytyPS5/pull/1751) | renderer: do not adopt a depth image as a stencil association | 20/10 | substituído por #2798 | — | Histórico. |
| [#2290](https://github.com/KytyPS5/KytyPS5/pull/2290) | graphics: map RGB9E5 color buffers to a renderable host format | 15/11 | — | — | Menciona PPSA23566 nos metadados; relevante se aparecerem buffers RGB9E5 em cenas específicas. |

Contexto: issue [#2019 — Game Emulation Status Report: UFC® 6](https://github.com/KytyPS5/KytyPS5/issues/2019) (atualizada em 13/12/2026). Em 13/12 `Nawid3333` publicou um build de teste combinando #2799 + #2798 + #2551 + redução de page table (até 767 MiB menos VRAM). O relato mais detalhado é de RX 6750 XT (RDNA2): perda de dispositivo em combate, uso de VRAM ~10–11 GB, recuperações via #2551; não há confirmação pública de teste em RDNA1.

#### Shaders / wave32-64 / compilador AMD / barycentrics

| PR | Título | Criado / atualizado | Tamanho | Arquivos-chave | Por que importa |
|---|---|---|---|---|---|
| [#2734](https://github.com/KytyPS5/KytyPS5/pull/2734) | Shader recompiler: run wave32 shaders correctly in 64-lane host subgroups | 09/12 / 21/12 (5 commits, 8 comentários) | +193/-26, 11 arquivos | `spirvEmitterFlow.cpp`, `spirvEmitterProgram.cpp`, `SpirvEmitter.cpp`, `frontend/translate/Integer.cpp`, `Translate.cpp`, `Translator.h`, `ConstantPropagation.cpp`, `ShaderInfoCollection.cpp`, `tests/shaderCfgTests.cpp` | Em hosts AMD (subgroup 64), shaders wave32 do guest caem em metade 64-lane; `v_mbcnt`, ballots, ReadFirstLane/ReadLane/WriteLane, reduções e `SubgroupLocalInvocationId` ficavam errados. Relevante para nosso conjunto de shaders AMD 64-lane e qualquer shader wave32 do UFC 6. |
| [#2873](https://github.com/KytyPS5/KytyPS5/pull/2873) | shader: read pixel DPP quad_perm lanes through quad operations | 17/12 / 18/12 (4 commits) | +196/-11, 7 arquivos | `spirvEmitterFlow.cpp`, `pipelineCache.cpp`, `vulkanWindow.cpp`, `SpirvEmitter.h`, `Serialize.h` | Drivers AMD excluem invocações helper de ballots; `OpGroupNonUniformQuadBroadcast` corrige derivadas/DPP em bordas de triângulo. Cita issue #2302. |
| [#2880](https://github.com/KytyPS5/KytyPS5/pull/2880) | shader: keep memory fences from joining the workgroup on AMD's RDNA2 compiler | 18/12 / 19/12 | +198/-26, 12 arquivos | `spirvEmitterFlow.cpp`, `spirvEmitterMemory.cpp`, `spirvEmitterMemoryHelpers.cpp`, `vulkanWindow.cpp`, `pipelineCache.cpp`, `graphicContext.h`, testes | No driver Windows AMD de RDNA1/RDNA2 (compilador proprietário, não LLPC), `OpMemoryBarrier` Workgroup+, atomic com Acquire/Release e `OpControlBarrier` Subgroup viram `s_barrier` de workgroup; em código parcial causa deadlock/desalinhamento de barreiras. Checar no nosso log qual compilador o `amdvlk 26.12.1` usa. |
| [#2896](https://github.com/KytyPS5/KytyPS5/pull/2896) | shader: keep the order of one wave's shared memory accesses | 19/12 / 19/12 (2 commits; contém #2880) | +385/-26, 14 arquivos | `spirvEmitterProgram.cpp`, `spirvEmitterFlow.cpp`, `spirvEmitterMemory.cpp`, `pipelineCache.cpp`, testes | Ordena acessos LDS dentro de uma wave (guest executa em lockstep; SPIR-V não garante). Citado como correção de denoiser com artefatos em RE Requiem. |
| [#2893](https://github.com/KytyPS5/KytyPS5/pull/2893) | shader: interpolate the centroid and sample weights once for I and J | 19/12 / 19/12 | +40/-20, 5 arquivos | `spirvEmitterFlow.cpp`, `spirvEmitterInternal.h`, `spirvEmitterProgram.cpp`, testes | Contorna bug #3 do issue #1624 (segundo `interpolateAtCentroid`/`AtSample` de `gl_BaryCoordEXT` retorna componente anterior em driver AMD). Diretamente ligado a barycentrics. |
| [#2899](https://github.com/KytyPS5/KytyPS5/pull/2899) | renderer: run no guest pixel shader in draws that only write the object and primitive ID | 19/12 / 19/12 | +43/-6, 2 arquivos | `pipelineCache.cpp`, testes | Ganho de performance: desenhos que só gravam ID (RT7) executavam PS residual (shader descartando pixels). Referência ao fix de `Crispy81/KytyPS5` commit `5e92f06`. |
| [#2821](https://github.com/KytyPS5/KytyPS5/pull/2821) | shader: declare the vertex Position as invariant | 14/12 / 19/12 | +9/-0, 3 arquivos | `spirvEmitterMesh.cpp`, `spirvEmitterModule.cpp`, testes | Evita fusão FMA diferente entre passes de profundidade; nota que RADV funde e o driver Windows AMD não. Baixo risco. |
| [#2415](https://github.com/KytyPS5/KytyPS5/pull/2415) | shader: derive barycentric x on NVIDIA to avoid a pipeline-compile crash | 19/11 | +28/-5, 4 arquivos; `mergeable: false` | `pipelineCache.cpp`, `SpirvEmitter.h`, `spirvEmitterFlow.cpp`, `Serialize.h` | Específico NVIDIA; citado por ser outro uso de barycentrics (x = 1 - y - z). Baixa prioridade aqui. |
| [#458](https://github.com/KytyPS5/KytyPS5/pull/458) | shader: support the remaining wave32 SAVEEXEC variants | 02/09 / 26/11; `mergeable: false` | +57/-7, 6 arquivos | `frontend/decode/ScalarAluOps.cpp`, `ShaderDecoder.*`, `translate/Control.cpp`, `Scalar.cpp` | Decodifica `s_orn2_saveexec_b32` etc. (Astro Bot). Relevante para wave32/RDNA1 em outros títulos. |
| [#2302](https://github.com/KytyPS5/KytyPS5/pull/2302) | A Game About Digging A Hole: fix crash, GPU hang and grey image on AMD (Windows) | 16/11 / 17/12; `mergeable: false` | +518/-365, 7 arquivos | `pipelineCache.cpp`, `renderDraw.cpp`, `spirvEmitterMesh.cpp`, `spirvEmitterFlow.cpp`, `shader.cpp/h` | Cluster de correções de mesh/`Layer`/indirect no driver AMD Windows (RX 6600 / Adrenalin 26.10.1). Ver também #2915 (mesmo tema, aberto em 21/12). |

#### Readback / unmap / drain / GPU zones / frame pacing / memória

| PR | Título | Criado / atualizado | Tamanho | Arquivos-chave | Por que importa |
|---|---|---|---|---|---|
| [#2886](https://github.com/KytyPS5/KytyPS5/pull/2886) | graphics: save GPU-written images before their memory is unmapped | 19/12 / 19/12 (2 commits) | +158/-12, 6 arquivos | `textureCache.cpp/h`, `image.h`, `renderContext.cpp`, `CMakeLists.txt`, testes | Hoje `TextureCache::UnmapMemory` libera imagens e perde o que a GPU escreveu; próxima mapping vê bytes antigos. Relacionado ao nosso fallback de leitura/`UnmapDrain`. |
| [#2889](https://github.com/KytyPS5/KytyPS5/pull/2889) | texture_cache: check an image's edge pages also with read-back on | 19/12 / 19/12 (4 commits) | +373/-96, 7 arquivos | novo `cache/imageEdges.{cpp,h}`, `textureCache.cpp/h`, `image.{cpp,h}`, testes | Com read-back ligado o hash de edge pages era desligado; escrita da CPU nessas páginas podia se perder. Muito relevante porque usamos fallback de leitura. |
| [#2802](https://github.com/KytyPS5/KytyPS5/pull/2802) | gpu: read back submitted buffer data without a flush | 13/12 / 18/12 (3 commits) | +479/-16, 11 arquivos | `bufferCache.cpp/h`, `streamBuffer.*`, `commandScheduler.cpp/h`, `renderCompute.cpp`, `renderDraw.cpp`, testes | Leituras de páginas escritas pela GPU hoje forçam submit+wait; rastreia intervalos escritos para copiar sem flush. Performance de drains. |
| [#2615](https://github.com/KytyPS5/KytyPS5/pull/2615) | graphics: drain GPU commands while waiting in FlipQueue (cp2077) | 28/11 | +63/-21, 7 arquivos | `graphicsRun.cpp/h`, `renderContext.*`, `sync.cpp`, `videoOut.cpp/h` | Acorda a Thread_Gpu durante espera de VBlank para não atrasar comandos de `UnmapMemory` em até 16,6 ms. Possível ganho no "gap" de CPU/GPU do intro. |
| [#2890](https://github.com/KytyPS5/KytyPS5/pull/2890) | overlay: list the busiest threads on Windows too | 19/12 / 19/12 (2 commits) | +106/-8, 7 arquivos | `hostStats.cpp`, `threads.cpp/h`, `graphicsRun.cpp`, `pthread.cpp`, `runtimeLinker.cpp`, testes | Diagnóstico Windows: lista threads mais ocupadas e nomes (hoje só Linux/macOS). Ajuda a atacar o "intro CPU gap" documentado no nosso `docs/ROADMAP.md`. |
| [#2894](https://github.com/KytyPS5/KytyPS5/pull/2894) | graphics: report a lost device and save the shaders of the unfinished GPU commands | 19/12 | — | — | Diagnóstico de device loss; útil se aparecerem crashes de driver no RDNA1. |
| [#2899](https://github.com/KytyPS5/KytyPS5/pull/2899) | (ver acima) | 19/12 | +43/-6 | `pipelineCache.cpp` | Perf de draw. |
| [#2567](https://github.com/KytyPS5/KytyPS5/pull/2567) | renderer: run compute groups over the host's invocation limit with 32-lane subgroups | 26/11 / 01/12 | +83/-7, 6 arquivos | `pipelineCache.cpp`, `pipeline/shaders.cpp`, `Program.cpp`, `Serialize.h`, `ShaderIR.h`, testes | Overflow de `maxComputeWorkGroupInvocations` (1024 em AMD) com grupos >1024 threads; fallback 32-lane. Pode afetar compute pesado (SSS/hair/crowd) se algum grupo passar do limite. |
| [#2910](https://github.com/KytyPS5/KytyPS5/pull/2910) | graphics: keep HTile words instead of a cleared flag | 20/12 / 20/12 (3 commits) | +1313/-457, 17 arquivos | `textureCache.*`, `blitHelper.*`, `renderCompute.cpp`, `renderDraw.cpp`, novos `gpu_htile.inc`/`gpu_htile_clear.frag` | Correção maior de semântica de HTile (Uncharted/TLOU); pode ser a evolução "correta" de #2799, porém grande e invasiva. |
| [#2888](https://github.com/KytyPS5/KytyPS5/pull/2888), [#2907](https://github.com/KytyPS5/KytyPS5/pull/2907), [#2908](https://github.com/KytyPS5/KytyPS5/pull/2908), [#2909](https://github.com/KytyPS5/KytyPS5/pull/2909), [#2891](https://github.com/KytyPS5/KytyPS5/pull/2891), [#2892](https://github.com/KytyPS5/KytyPS5/pull/2892), [#2885](https://github.com/KytyPS5/KytyPS5/pull/2885), [#2838](https://github.com/KytyPS5/KytyPS5/pull/2838), [#2839](https://github.com/KytyPS5/KytyPS5/pull/2839), [#2833](https://github.com/KytyPS5/KytyPS5/pull/2833), [#2873](https://github.com/KytyPS5/KytyPS5/pull/2873) | Série de correções de `texture_cache`/renderer (HTile evicted, layers, stencil plane, mip chain, overlap, DCC) | 14–20/12 | pequenos/médios | `textureCache.*`, `image*`, `renderContext.*` | Candidatos secundários se aparecerem artefatos específicos; vários citam Saros/Uncharted/TLOU, não UFC. |

Outros PRs abertos recentes de possível interesse futuro: [#2915](https://github.com/KytyPS5/KytyPS5/pull/2915) (mesh `Layer` como Block member, 21/12), [#2882](https://github.com/KytyPS5/KytyPS5/pull/2882)/[#2881](https://github.com/KytyPS5/KytyPS5/pull/2881) (barreiras compute/labels), [#2898](https://github.com/KytyPS5/KytyPS5/pull/2898) (limite de índices em indirect draws), [#2906](https://github.com/KytyPS5/KytyPS5/pull/2906) (nomear shader/recurso não resolvido), [#2875](https://github.com/KytyPS5/KytyPS5/pull/2875) (logar args/driver na inicialização), [#2876](https://github.com/KytyPS5/KytyPS5/pull/2876)/[#2877](https://github.com/KytyPS5/KytyPS5/pull/2877)/[#2878](https://github.com/KytyPS5/KytyPS5/pull/2878) (logs de erro fatais), [#2858](https://github.com/KytyPS5/KytyPS5/pull/2858) (mesh layers), [#2717](https://github.com/KytyPS5/KytyPS5/pull/2717)/[#2716](https://github.com/KytyPS5/KytyPS5/pull/2716)/[#2629](https://github.com/KytyPS5/KytyPS5/pull/2629) (liberar imagens substituídas / streaming de upload / staging ring), [#2899](https://github.com/KytyPS5/KytyPS5/pull/2899) já citado, [#2822](https://github.com/KytyPS5/KytyPS5/pull/2822)/[#2825](https://github.com/KytyPS5/KytyPS5/pull/2825) (acessos stride/buffer), [#2795](https://github.com/KytyPS5/KytyPS5/pull/2795) (SelectForwarding after DCE; medido offline em 235 shaders de Ghost of Yōtei), [#1622](https://github.com/KytyPS5/KytyPS5/pull/1622) (não fundir mul+add), [#2096](https://github.com/KytyPS5/KytyPS5/pull/2096) (min/max/MED3 por bits).

### 2.2 Issues do upstream relevantes para AMD/RDNA1

- [#1624 — AMD Vulkan driver bugs that affect KytyPS5 (Adrenalin 26.8.1 to 26.12.1, reported to AMD)](https://github.com/KytyPS5/KytyPS5/issues/1624) — atualizada em **2026-12-17**; 16 bugs catalogados com reprodutores; 15 ainda presentes em 26.12.1 e reenviados à AMD. Destaques que tocam nosso stack:
  - Bug 3 (iGPU RDNA2 / compilador proprietário): segundo `interpolateAtCentroid`/`AtSample` de `gl_BaryCoordEXT` retorna componente anterior → motiva PR #2893.
  - Bug 6: store sob `!gl_HelperInvocation` com sample shading perde valor por amostra.
  - Bug 7/9/13/15/16: crashes de compilação em `createComputePipelines`/`createGraphicsPipelines` no driver AMD Windows (RDNA2+; RDNA1 pode compartilhar o caminho do compilador proprietário — **não verificado** para gfx1010).
  - Bug 14 (ambos): invocações helper ausentes de `subgroupBallot` → motiva PR #2873 (DPP/quad ops).
  - Observação do issue: "On RDNA1/RDNA2 cards AMD's Windows driver does not use LLPC; its driverInfo reads 'AMD proprietary shader compiler'." (citado no PR #2880).
- [#2019 — UFC 6 status report](https://github.com/KytyPS5/KytyPS5/issues/2019) — ver §2.1.
- [#1447 — Astro's Playroom: `!m_graphics.mesh_shader_enabled` em RX 5700 XT (RDNA1)](https://github.com/KytyPS5/KytyPS5/issues/1447) — aberto; mostra que o upstream ainda depende de mesh shader em alguns títulos (RDNA1 não tem `VK_EXT_mesh_shader` no Windows). UFC 6 funciona no nosso build, então isso é uma lacuna para outros jogos, não para o UFC 6 atual.
- [#1059 — `fragmentShaderBarycentric is not supported`](https://github.com/KytyPS5/KytyPS5/issues/1059) (fechada em 15/11/2026): `main` atual já não rejeita o dispositivo quando `VK_KHR_fragment_shader_barycentric` falta; loga warnings e segue. PR [#959](https://github.com/KytyPS5/KytyPS5/pull/959) ("make fragment shader barycentrics optional", fechado, `mergeable: false`, +143/-54) propunha compilar P0/P10/P20 sem barycentrics — útil como referência para entender por que a layer RDNA1 (`rdna1/ufc6_barycentric_layer`) é necessária no nosso caso (UFC 6 usa barycentrics de verdade e o driver AMD RDNA1 não expõe `SPV_KHR_fragment_shader_barycentric`).
- [#1728 — Can you add support for RDNA 1](https://github.com/KytyPS5/KytyPS5/issues/1728) — aberta, sem resolução.

## 3. `Womack1127/KytyPS5-UFC6` (verificado 2026-12-21)

Repositório: https://github.com/Womack1127/KytyPS5-UFC6 — fork de `KytyPS5/KytyPS5`, GPL-2.0, branch padrão `ufc6`, 7 estrelas, **0 forks**, 0 PRs. Issues: 33 abertas (a maioria relatos `[Problem]`), várias de AMD (ver abaixo).

### 3.1 Branches e commits

| Branch | SHA | Última data | Situação vs nossa base `5a09ff29` |
|---|---|---|---|
| `main` | `09eaab28` | 2026-11-05 | base antiga do upstream `peepoxx/KytyPS5` |
| `test-1.3.5` | `8f756340` | 2026-12-16T22:23Z | +2 commits (`e5ccbfd1`, `8f756340`) |
| `ufc6` | `6c29b378` | 2026-12-19T13:52Z | +4 commits (`7b87a4e9`, `3323388a`, `24db392e`, `6c29b378`) |

Commits desde a nossa base (todos verificados via API):

1. `e5ccbfd1` (16/12 20:26) — "UFC 6 v1.3.5 test build 1: source of the test engine and launcher": GPU read queue on by default; sort prefetch (freeze repair); frame generation: swapchains aposentados destruídos depois, UI image liberada após o swapchain de FG (crash fix); log de vblank/guest clock/game-time por janela (diagnóstico de slow motion); launcher com logs extras em placas AMD e toggle de Crash report mode.
2. `8f756340` (16/12 22:23) — "1.3.5 test2: guest stack bounds while guest code runs (`KYTY_GUEST_STACK_BOUNDS`, default on)": corrige crash no Windows 11 build 26300 (`RtlGuardRestoreContext` com TIB stack bounds 0).
3. `7b87a4e9` (19/12 13:24) — "UFC 6 v1.3.5: multi-thread rendering, fewer hitches, low-lag options, crash fixes" — 78 arquivos; destaques:
   - novo `src/graphics/guest_gpu/command_processor/drawForker.{cpp,h}` (+797/+173) e `forkJoin.h` (+175): dois threads extras preparam parte dos draws (`KYTY_FORK_DRAWS`); `drawSpeculator`, `commandScheduler` (+397/-37), `bufferCache` (+248/-12), `textureCache` (+144/-13), `renderCompute` (+350/-30), `renderDraw` (+146/-37), `pipelineCache` (+86/-9).
   - `src/loader/gamePatch.cpp` (+607/-24): **KnownPace rows para 01.004.000 e 01.005.000** (endereços doadas por `Danteh3-lab/kytyps5-2player-patch`: ex. 01.004 `0x7ED8640`, `0x7ED86C0`, `0x35156`, `0x3517B`, `0x3538F`) aplicadas quando o "Pace v3" do arquivo de cheats não cabe; novo **Game speed meter** (`KYTY_GAME_SPEED`, default on; `GameSpeedLine()`, hooks em `0x14ff390`, imprime `game-speed: game advanced ...%`), aplicável a PPSA23566; loga "Game cheat: Pace v3 from the known ... edits".
   - `frameGen.cpp`: `KYTY_FRAMEGEN_RETIRE` (default on) — contexto FG substituído é destruído 16 frames preparados depois; dois crash fixes de FSR FG na AMD (contexto/UI image).
   - `vulkanWindow.cpp`/`swapchain.cpp`: `KYTY_PRESENT_OWN_QUEUE` / `KYTY_PRESENT_QUEUE_PRIORITY` (fila dedicada para cópia/present; "Faster screen copy" no launcher), com comentário: **untested on AMD**; `KYTY_ASYNC_QUEUE`/`KYTY_HAIR_QUEUE`.
   - `src/kernel/memory.*`, `pthread.cpp`, `memoryAddressSpace.inc`: stack bounds, pthread, afinidade.
   - `src/main.cpp` (+20/-2) e launcher: opções Multi-thread rendering, Faster controller reading (01.006 apenas), Faster screen copy, Extra logs, Crash report mode.
   - README do fork: 58 shader replacements em `ufc6/lab/study5/replace`, `KYTY_SHADER_REPLACE`, frame capture/replay, `host_gpu/portability.*` (tier para AMD/Intel), shader map; números medidos em RTX 3090/Ryzen 7 7800X3D: 54,8 → 56,9 fps, frames >20 ms 12,9% → 5,4%, hitches >25 ms 30 → 11.
4. `3323388a`, `24db392e`, `6c29b378` (19/12): hotfix de crash-loop do launcher após crash; versão 1.3.5.1; bump 1.3.6 "hotfix under a version every 1.3.x launcher's update check sees".

Releases (assets `UFC6-Kyty-v1.3.x.zip` e `-AMD.zip`): v1.3.6 (19/12 13:53), v1.3.5.1 (13:48), v1.3.5 (13:25), v1.3.5-test3 (18/12 01:15), v1.3.5-test2 (16/12 22:24), v1.3.4 (14/12 06:02), v1.3.3-amd-testing2, v1.3.3, v1.3.2, v1.3.1, v1.3, v1.3-amd (10/12), v1.2 (09/12), v1.0 (08/12).
- Nota de release v1.3.5/v1.3.6: "AMD: Multi-thread rendering is untested on Radeon cards; if the game crashes, turn it off first." e "On AMD it may also lift a 30 FPS lock (Faster screen copy, untested)".
- Nota de release v1.3.5-test3 (18/12): "Slow motion on game versions 01.004.000 and 01.005.000 fixed... Thanks to Danteh3-lab for the 01.004/01.005 speed patch addresses."

### 3.2 Sobreposição com nosso patch (risco de rebase)

Compare `5a09ff29...ufc6`: **78 arquivos alterados**, dos quais **39 estavam entre os 42 arquivos do nosso `source/kytyps5-ufc6-rdna1.patch` na coleta** (todos exceto `pipelinePreloadStats.h`, `performanceOverlay.cpp`, `ResourceMaterialization.cpp`; o patch atual tem 50 arquivos). Arquivos em comum incluem `textureCache.cpp/h`, `bufferCache.cpp/h`, `commandScheduler.cpp/h`, `renderCompute.cpp`, `renderDraw.cpp`, `pipelineCache.cpp/h`, `swapchain.cpp`, `videoOut.cpp`, `frameGen.cpp`, `graphicsRun.cpp`, `pthread.cpp`, `main.cpp` e os 4 arquivos de `ufc6/launcher/`. Conclusão: rebase completo sobre v1.3.6 tende a conflitos extensos; cherry-pick de `gamePatch.cpp` (já aplicado em b2790fc; o patch local agora toca esse arquivo) era de baixo risco.

### 3.3 Issues do `KytyPS5-UFC6` relevantes para AMD/RDNA1

- [#17 — RX6700XT PS5 pro mode and fsr crash](https://github.com/Womack1127/KytyPS5-UFC6/issues/17) (18/12, aberta)
- [#19 — Crash in Rx 5500xt](https://github.com/Womack1127/KytyPS5-UFC6/issues/19) (19/12, aberta) — RDNA1 (RX 5500 XT)
- [#20 — v1.3.6 Crash on Startup With FSR Frame Gen On Rx 6700xt](https://github.com/Womack1127/KytyPS5-UFC6/issues/20) (19/12, aberta)
- [#7 — v1.3.3-AMD: Crash in amdvlk64.dll+0xaff2d7 at ComputePipeline id=348 on RX 6800 XT](https://github.com/Womack1127/KytyPS5-UFC6/issues/7) (13/12, aberta; #5 relacionada, fechada)
- [#29 — crash ufc 6 on kyty emulator](https://github.com/Womack1127/KytyPS5-UFC6/issues/29), [#24 — game crash -log attached](https://github.com/Womack1127/KytyPS5-UFC6/issues/24), [#25](https://github.com/Womack1127/KytyPS5-UFC6/issues/25), [#31](https://github.com/Womack1127/KytyPS5-UFC6/issues/31), [#32](https://github.com/Womack1127/KytyPS5-UFC6/issues/32), [#33](https://github.com/Womack1127/KytyPS5-UFC6/issues/33) — relatos recentes (20–21/12) ainda sem triagem detalhada; alguns podem ser AMD/RDNA1.

Não foi possível verificar o conteúdo dos logs anexados (não baixados).

## 4. Forks relevantes (verificado 2026-12-21)

| Repo | Owner | Licença | Último push / commit | Branch / release | Relevância | Notas |
|---|---|---|---|---|---|---|
| [fxandrei/KytyPS5-ufc6](https://github.com/fxandrei/KytyPS5-ufc6) | `fxandrei` | GPL-2.0 (fork de `KytyPS5/KytyPS5`) | 2026-12-19T11:47Z (`902ef459`) | `main` (parado em out/2026), **`ufc6-perf`** (`902ef459`), release `ufc6-v20261219-preview.1` (19/12, Windows + Source ZIP 71 MB + VALIDATION/SHA256) | **Fork mais relevante**: trabalho explícito de UFC 6 4K/perf. Commits `6379705e` (4K WIP: `frameTrace*`, dead-alias texture GC, resolve/readback diagnostics, `KYTY_RESOLVE_MULTI`, `KYTY_READBACK_GUEST_WAIT`, memory gauges, `docs/ufc6-rendering-investigation.md`, `HANDOFF_CURRENT.txt`), `180b90bf` (merge upstream `d3e325159`), `5efa48c2` (preserva fixes 4K + `threadSampler` + hooks de shader), `a3f415ce`, `902ef459`. Release notes: "dynamic-resolution render-target aliases", blocos Vulkan preferidos de 64 MiB, GDS label coherence, matching de HTILE clears pendentes, targeted-unmap ordering, loop guard opt-in; teste: 40,28 fps médios em fight com diagnósticos, alvos de profundidade 3840×2160, `sssConvHorizontal` watchdog e device loss intermitente ainda abertos. | Base é o `main` do upstream (não o fork do Womack), então **não é merge direto** no nosso build; valor em ideias/diagnóstico/perf e possivelmente em patches de baixo nível portáveis (ex.: GC de dead-alias, `frameTrace`, `KYTY_READBACK_GUEST_WAIT`). Código GPL-2.0; confirmar que o Source ZIP corresponde ao binário. |
| [Crispy81/KytyPS5](https://github.com/Crispy81/KytyPS5) | `Crispy81` | GPL-2.0 | 2026-12-21 (pushed), último commit `47e98130` (29/11, restaura fonte pristine + CI) | `main` | Autor do PR #2734 (wave32 em 64 lanes) e do fix HTile de RE Requiem (`1d7bfdbb`); referenciado no PR #2899 pelo commit `5e92f06` (PS residual em draws só-ID). | Sem commits novos em dezembro além de CI; trabalho relevante está nos PRs do upstream. |
| [FZout/KytyPS5-RDNA1-Fix](https://github.com/FZout/KytyPS5-RDNA1-Fix) | `FZout` (citado como `FranzQDH` no issue #1416) | GPL-2.0 | 2026-10-11 | `main`, release V0.1 | Primeiro fix de inicialização para RDNA1 (remover a exigência de `fragmentShaderBarycentric`). | Histórico (out/2026), superado pelo comportamento atual do upstream (device aceito com warning) + nossa layer. |
| [SonicBSV/KytyPS5](https://github.com/SonicBSV/KytyPS5) | `SonicBSV` | GPL-2.0 | 2026-12-08 | PR #1 fechado/merge não feito: "UFC 5/6 on RTX 2080 Super: device-lost clamps, HW profile, FHD video-out report" | Clamps de `CopyImageWithBuffer`/DepthStencilCopy/CopyDepthToColor, retry de extensões opcionais, perfil de hardware (Mailbox, 60 Hz, FHD). | PR fechado sem merge; ideias de clamp de cópias de profundidade/cor (possível relação com device-lost em UFC 6). NVIDIA Turing. |
| [Coder787-source/KytyPlus](https://github.com/Coder787-source/KytyPlus) | `Coder787-source` | GPL-2.0 | 2026-12-21 (`4d7fde43`) | `main` | Fork com presets por jogo (ex.: "Undisputed preset", skip de pipelines DWO, `KYTY_CFG_CLONE_EXITS`, device-fault diagnostics). | Não é foco UFC 6; pode conter ideias genéricas de skip/diagnóstico. |
| [Maksim1000-dev/PulsePS5](https://github.com/Maksim1000-dev/PulsePS5) | `Maksim1000-dev` | não verificado | 2026-12-18 (`f65fb367`, `a7e5823c`) | `main` | "Build missing graphics pipelines off the draw thread" (18/12), "Track indirect buffer stores through a BDA write log", sampler fixes. | Tema alinhado a hitch/pipeline build; não específico de UFC 6. Verificar licença antes de reutilizar. |
| [wololo-wololo/NHL27PC](https://github.com/wololo-wololo/NHL27PC) | `wololo-wololo` | não verificado | 2026-12-18 (pushed), commits de 01/11 | `main` | Fork focado em NHL 27 com "multi-game-capable core"; commits sobre readback de buffers GPU-modificados em janelas de 512 KiB, mesh indireto via task shader, HTile/Hi-Stencil. | Sem commits desde 01/11; relevância baixa. |
| [tumsytlou2/KytyPS5-TLOU2](https://github.com/tumsytlou2/KytyPS5-TLOU2) | `tumsytlou2` | GPL-2.0 (fork) | 2026-12-14 | `main` = upstream `d3e32515` | Sem commits próprios visíveis (espelho do upstream). | Ignorar. |

Forks recentes do upstream (`KytyPS5/KytyPS5`) criados/pushed após 10/12: além dos acima, `mhizos/sweepers`, `tanjirokamado1/KytyPS5`, `SavantEnvs/KytyPS5`, `AlessioMasala7/KytyPS5`, `leo62-glitch/KytyPS5`, `milky2028/KytyPS5`, `gomork/KytyPS5`, `thesetherus/KytyPS5`, `aigors/KytyPS5`, `kleinergoo7/KytyPS5`, `lordra9-svg/KytyPS5`, `Arjun-Sharma-git/kP5`, `dbpiper/KytyPS5`, `rgb-collective/KytyPS5`, `PaN1C27/KytyPS5` — em geral são cópias de PRs em andamento (ex.: `lordra9-svg` = PRs #2868/#2874; `leo62-glitch` = PR #2740; `milky2028` = PRs #2730–#2733), sem foco UFC 6/AMD.

**Não encontrado**: fork de `Womack1127/KytyPS5-UFC6` (API de forks vazio; `forks_count: 0`); usuário/repo `CarRamRod`; fork "Saros". Limitação: buscas cobrem repositórios públicos indexados pelo GitHub via `gh search`/API de forks; um fork privado ou com nome não descritivo não seria encontrado.

## 5. Ecossistema UFC 6 (overlay, cheats, patches) — verificado 2026-12-21

### 5.1 Parsectagon Overlay (`thyaguster/ufc6-parsectagon-overlay`)

- https://github.com/thyaguster/ufc6-parsectagon-overlay — GPL-2.0, repo de overlay Vulkan in-frame para UFC 6 com integração de lobby Parsectagon; também mantém `ufc6-xbox-icons` (MIT) e `ufc-controller-icons-mod` (MIT).
- Últimas releases (API):
  - **v0.9.100** (2026-12-17T23:47Z): Debug log opcional (`DebugLog=1`, `ufc6-overlay-debug.log`), log normal nomeia emulador/versão/hash quando não reconhecido, support reports funcionam para pastas `KytyPS5-UFC6`, Southpaw etc.
  - **v0.9.99** (17/12 16:54Z): corrige input do controle chegando aos menus do jogo no Southpaw 0.4.12; página de conta Parsectagon volta à origem.
  - **v0.9.98** (17/12 03:34Z): **suporte a KytyPS5-UFC6** — o setup substitui o overlay antigo embutido no fork do Womack (com backup); menu desenhado em thread própria; quick keys customizáveis; 16-color keyboard/mouse icon packs; reliability fixes.
  - v0.9.97 (07/12 18:40Z, "Fight Night Update") — versão referenciada no nosso `README.md`/`patches` atuais.
- Commits relevantes: `771f2e0d` "Support KytyPS5-UFC6 and update the overlay it bundles" (15/12), `ea0f5d44` "Draw the menu on its own thread and share one Vulkan layer" (15/12), `4193a296` (v0.9.98), `2f7ffb1b` (v0.9.99), `6eac7923` (v0.9.100).
- Ação: nosso pacote está em v0.9.97; atualizar para v0.9.100 exige novo diff/notices e, se mantermos binários compilados, auditoria de build/hash. O "Debug log" e o suporte nativo a KytyPS5-UFC6 reduziriam atrito de suporte.

### 5.2 Cheats / patch JSON (`Danteh3-lab/kytyps5-2player-patch`)

- https://github.com/Danteh3-lab/kytyps5-2player-patch — GPL-2.0; último push 2026-11-10; sem commits desde então.
- Conteúdo: `_Patches/PPSA23566.json` (cheats para **01.004.000**: Real-time game speed v3, No crowd, Unlock all fighters), `UFC6_CHEAT_NOTES.txt` (endereços, por que, medições), `kyty_2p_patcher.py` (patcher binário com keystone/capstone), `KYTY_2P_PATCH_NOTES.txt`, `kyty_2p_listing.txt`, `README.md`.
- Releases: `v4` (emulador + patch 2 players, 10/11) e `ufc6-cheats-v2` (inclui `PPSA23566_01.005.000.json` com os mesmos cheats em endereços 01.005, **não testado em jogo** segundo o README).
- O patch 2-player é um patch **binário** de um build antigo ("KytyPS5 0.3.0, git `ufc-meta-clear-htile-only-20261026-16-g3309ab23f`", hash `f4025d58...`), não se aplica ao nosso `kyty_emulator.exe` atual; as notas/listagens são referência para reimplementação em fonte. As linhas Pace v3 01.004/01.005 foram incorporadas por Womack ao `gamePatch.cpp` (v1.3.5).
- Nosso `ufc6-cheats-01.004.json` tem as mesmas opções; vale um diff textual contra `_Patches/PPSA23566.json` (v4/cheats-v2) para conferir endereços, bytes e descrições. **Fonte de cheats: confiança limitada** — verificar bytes/origem antes de redistribuir; manter apenas endereços/patches in-memory, sem arquivos de jogo.

### 5.3 Outros

- `thyaguster/ufc6-xbox-icons` (MIT, 15/11): prompts Xbox para **01.006.000** apenas (`PPSA23566 v01.006.000`), patcher offline usando assets do próprio backup. Não cobre 01.004; sem utilidade direta hoje, mas padrão de patcher offline reversível é referência.
- `thyaguster/ufc6-installer` (27/11): instalador de pasta para pacotes UFC 6; sem licença declarada; não relevante (evitar redistribuir).
- `sharpemu/ps5patches` ("Custom game patches for SharpEmu", push 21/12): a consulta à árvore não encontrou entrada `PPSA23566`/`ufc`; repo **sem licença declarada**. Verificar antes de usar.
- Repositórios de metadados de releases de jogos (`overdrive`, `blackbox`, `Padrino-Store`, profiles de dump) foram deliberadamente **excluídos** deste radar por proximidade com distribuição de arquivos de jogo.

## 6. AMD/RDNA1, drivers, FSR e upscalers

| Item | URL / owner | Última atividade | Fatos verificados | Relevância / decisão |
|---|---|---|---|---|
| AMDVLK (open source) | https://github.com/GPUOpen-Drivers/AMDVLK (`GPUOpen-Drivers`, MIT) | último push **2025-09-15** | Repositório sem atividade em dez/2026 (não arquivado, mas parado). | Sem atualizações para integrar. Observação: nosso README cita "amdvlk 26.12.1"; no Windows o componente Vulkan do driver AMD também se chama `amdvlk64.dll` (ver issues #1624 e Womack #7). **Não verificado** neste radar se o binário local é AMDVLK open-source ou o Vulkan do Adrenalin. |
| AMD-Gfx-Drivers (tracker) | https://github.com/GPUOpen-Drivers/AMD-Gfx-Drivers | tracker; open issues 53; sem pushes desde 2024-05 | Buscas por `barycentric`, `RDNA1`, `RX 5700` não retornaram issues. O rastreador efetivo dos bugs AMD Vulkan do Kyty é `KytyPS5/KytyPS5#1624`. | Sem item novo acionável. |
| FidelityFX SDK / FSR | https://github.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK | release **v2.4.0** (2026-10-28), v2.3.0 (24/06), v2.2.0 (23/03), v2.1.x (2026-02) | v2.4.0 atualiza tecnologias ML "Redstone" baseadas em DLL; não há nota de melhoria para RDNA1 no trecho verificado. Nosso pacote usa runtime FSR 3.1.6. | Provável **sem ganho para RDNA1** (FSR4/ML exige hardware mais novo — hipótese não verificada nos assets). Não trocar runtime sem A/B no RX 5700 XT. Ver `docs/ROADMAP.md` (FSR FG 2x já rejeitado como não viável). |
| OptiScaler | https://github.com/optiscaler/OptiScaler (GPL-3.0, 13.8k stars) | push 2026-12-21 | Wrapper D3D11/D3D12 (DLSS2+/XeSS/FSR2+ inputs, FSR-FG/XeFG). | **Não aplicável** ao swapchain Vulkan do Kyty; além disso GPL-3.0 é incompatível para copiar código neste projeto GPL-2.0-only. |
| AMD-NR / OptiScaler forks | `3zwr1/AMD-NR---OptiScaler` (GPL-3.0, push 19/12), `wilsjo2/OptiScaler-DLSSNR-PreSR-Multipass` (GPL-3.0) | dez/2026 | "Neural Rendering / FSR 4 / XeFG" para Radeon; D3D. | Mesma conclusão: não aplicável a RDNA1/Kyty Vulkan. |
| DLSS Enabler | `artur-graniszewski/DLSS-Enabler` (MIT, 19/07) | jul/2026 | D3D12 apenas. | Não aplicável. |
| **LumeGX-RDNA1** | https://github.com/gabztoo/LumeGX-RDNA1 (GPL-3.0, 95 stars) | push 2026-12-21; release 1.0.10 | Camada D3D12 "larp/VIctory" para Xbox Series em RX 5700 XT: **mesh records** (traduz mesh shader para compute + buffer + VS), **barycentrics** (pixel shaders que leem `SV_Barycentrics`/`GetAttributeAtVertex` leem saídas de um geometry stage próprio), **ray query miss/ambient fill**, `LARP_PS_NONUNIFORM_FIRST_LANE` (evita `DXGI_ERROR_DEVICE_HUNG` causado por waterfall loops da AMD em leituras nonuniform; docs/rx5700xt-records-hang.md), workers de pipeline, `docs/plano-2026-12-08-mesh-records.md`. | **Técnicas relevantes para RDNA1**, mas: (a) D3D12, não Vulkan/Kyty; (b) **GPL-3.0**: copiar código para este repo GPL-2.0-only é incompatível — usar só como leitura/ideia. Interesse futuro: fallback de mesh shaders em compute+indexed draw (ver também `KytyPS5#1447` e `AnyPS5#6528`). |
| Outros forks RDNA1 (larp/VIctory) | `kazin1898/Larp-Navi` (GPL-3.0, 20/12), `ihateturtles41sigma/larp-rdna1` (sem licença, 17/12), `OrdinaryJew/Patrick-RDNA1` (GPL-3.0, 21/12), `bit-twins/PengVIn-for-RDNA1` (GPL-3.0, 21/12) | dez/2026 | Ecossistema Xbox/D3D12 em RDNA1; não PS5/Vulkan. | Baixa relevância; mesmas ressalvas de licença/escopo. |

## 7. Ferramentas de engenharia reversa / portabilidade PS5

| Item | URL / owner | Licença | Última atividade | Fatos verificados | Relevância / cautela |
|---|---|---|---|---|---|
| AnyPS5 | https://github.com/boykopovar/AnyPS5 | GPL-2.0 | push 2026-12-21 (`f8eb5066`), 64k stars, 6.2k forks | Camada de tradução/relink de executáveis PS5 (arquitetura diferente do Kyty). Issues ligados a UFC 6: [#6139](https://github.com/boykopovar/AnyPS5/issues/6139) (fechado 29/10: registro de milhares de shaders no boot do UFC 6 01.004.000 mantinha programas decodificados/planos residentes, ~8 GB/min de commit, `bad_alloc` ~570 s; corrigido liberando `RegisteredPreparation::decoded` etc.), [#3339](https://github.com/boykopovar/AnyPS5/issues/3339) (`libSceNpPartner001` stubs EA), [#6336](https://github.com/boykopovar/AnyPS5/issues/6336) (erro de boot). Genéricos: [#7895](https://github.com/boykopovar/AnyPS5/issues/7895) (gargalo do "queue-0 draw committer"; ~25 µs/draw, 88/102 ms por frame; 87,5% dos draws não leem nada escrito nos últimos 16 draws — valida a abordagem de preparar draws fora do thread de GPU), [#6528](https://github.com/boykopovar/AnyPS5/issues/6528) (proposta de rodar mesh-path draws em devices sem mesh shaders via compute + indexed draw; cita explicitamente **RX 5700 XT `mesh=0`**), [#27616](https://github.com/boykopovar/AnyPS5/issues/27616) (image_load em mip base além da cadeia física; Saros). | **Insights úteis** (memória de shaders no boot do UFC 6; paralelismo de preparação de draws; fallback de mesh para RDNA1). Não há importação direta para o Kyty; GPL-2.0 permite estudar. Ferramenta de relink/dump exige arquivos próprios do usuário — não redistribuir nada. |
| SharpEmu | https://github.com/sharpemu/sharpemu (GPL-2.0, 6.8k stars, push 20/12) e `sharpemu/sharpemu-site` (MIT, compat) | GPL-2.0 / MIT | dez/2026 | Outro emulador PS5; `sharpemu/ps5patches` (sem licença) não tinha `PPSA23566` na árvore consultada. Sem issues UFC/RDNA1 encontradas nas buscas (`gh search issues` retornou vazio). | Sem item acionável verificado para UFC 6/AMD. |
| `Danteh3-lab/kytyps5-2player-patch` | ver §5.2 | GPL-2.0 | 10/11 | Script `kyty_2p_patcher.py` (keystone/capstone) com verificação de bytes originais; notas de patch por endereço. | Referência metodológica para patch in-memory (mesma linha do nosso `tools/port_patches.py`), não é ferramenta de RE/signing nova. |
| `PS5-SELF-TO-ELF`, `ps5-dump-forge`, `MkPFS`, `Alembic`, `pkg-to-anyps5` | vários | variadas | out–dez/2026 | Ferramentas de conversão/empacotamento de dumps (SELF→ELF, FPKG/PFS/Kraken, AMPR packs). | **Fora do escopo** deste radar (lidam com arquivos de jogo); não incluídas como recomendação. |
| Ferramentas de assinatura/eboot patching | — | — | — | Nenhuma ferramenta nova de **assinatura** de eboot ou de patch de eboot foi encontrada/validada nas buscas. `tools/port_patches.py` + `verify-patches.py` do nosso repo continuam a via usada para portar offsets entre 01.004/01.005/01.006 (endereços 01.004/01.005 conhecidos estão no `gamePatch.cpp` do Womack v1.3.5). | Não há item novo verificado; qualquer ferramenta de bypass de assinatura/DRM ficaria fora do escopo legal deste projeto. |

## 8. Top 5 integrações priorizadas (recomendação)

### #1 — Portar `KytyPS5/KytyPS5` PRs **#2799 + #2798** (correções UFC 6)
- Links: https://github.com/KytyPS5/KytyPS5/pull/2799 (commit único, `textureCache.cpp` + teste), https://github.com/KytyPS5/KytyPS5/pull/2798 (idem).
- Motivo: são as duas únicas correções abertas com `(UFC 6)` no título e atacam sintomas exatos do jogo (blocos pretos/silhuetas rasgadas; crash `slotVector.h` nos menus). Pequenas, `mergeable: true`, com testes.
- Arquivos: `src/graphics/host_gpu/renderer/cache/textureCache.cpp` (+ testes). Nosso patch também altera `textureCache.cpp/h` (cache de imagens idle), então aplicar manualmente pode exigir ajuste de contexto, mas o diff é local (HTile ownership em `DeleteImage`/substituição de imagem de profundidade; `AssociateStencil` ignora imagens de profundidade).
- Esforço: 2–4 h cada (aplicar, rebuild com `source/build.ps1`, smoke até o título + 1 luta). Risco: baixo–médio. Licença: GPL-2.0 (compatível).
- Validação: comparar logs/artefatos com o baseline atual (flicker/cabelo já tratado pelo fallback de leitura); verificar se o fallback de leitura continua necessário.

### #2 — Pacote de correções de shader AMD/RDNA1 (PRs abertos do upstream)
Ordem sugerida por relação custo/benefício:
1. **#2734** wave32 em subgroups de 64 lanes (https://github.com/KytyPS5/KytyPS5/pull/2734; 5 commits, 11 arquivos; atualizado 21/12) — se o UFC 6 tiver shaders wave32 no conjunto atual, corrige `v_mbcnt`/ballots/readlane; também reduz risco de usar o set 64-lane. Esforço 0,5–1 dia; conflito médio em `spirvEmitterFlow.cpp`/`Program.cpp`/`Translate.cpp`/`ConstantPropagation.cpp` (nosso patch mexe em `spirvEmitterAlu*`, `SpirvEmitter.*`, `Instructions.h`, `Internal.h`).
2. **#2873** DPP `quad_perm` via `OpGroupNonUniformQuadBroadcast` (https://github.com/KytyPS5/KytyPS5/pull/2873; 4 commits, 7 arquivos) — ataca linhas escuras em bordas de triângulo em drivers AMD (helpers fora de ballots; bug 14 do #1624). Verificar primeiro no nosso log se o caminho `DPP quad_perm` aparece nos shaders do UFC 6; se não, baixar prioridade. Esforço 0,5–1 dia.
3. **#2880 + #2896** (o #2896 inclui o #2880; https://github.com/KytyPS5/KytyPS5/pull/2896, +385/-26, 14 arquivos) — workaround para o compilador proprietário AMD de RDNA1/RDNA2 transformar `OpMemoryBarrier`/`OpControlBarrier` Subgroup/atomics em `s_barrier` de workgroup, e preservar ordem LDS por wave. **Confirmar antes** qual compilador o `amdvlk 26.12.1` do RX 5700 XT reporta no header de inicialização (log do Kyty); se for o compilador proprietário, é candidato forte para artefatos/hangs intermitentes. Esforço 1–2 dias.
4. **#2893** interpolar pesos I/J uma única vez (https://github.com/KytyPS5/KytyPS5/pull/2893; +40/-20, 5 arquivos) — barato, alinhado a barycentrics/AMD. Esforço 0,5 dia.
5. **#2899** (draws só-ID sem PS; https://github.com/KytyPS5/KytyPS5/pull/2899; +43/-6, 2 arquivos) — ganho de GPU simples em `pipelineCache.cpp`; avaliar A/B com `tools/bench.py`. Esforço 2–4 h.
- Risco global: médio (recompilador é sensível; sempre rebuild + smoke + A/B com `docs/PERF-AB-RESULTS.md`/`tools/shader_ab.py`). Todos GPL-2.0, `mergeable: true`.

### #3 — Sincronizar com `Womack1127/KytyPS5-UFC6` v1.3.6 (drift da base)
- Situação: base atual `5a09ff29` (16/12) → `ufc6` `6c29b378` (19/12), releases v1.3.5/v1.3.5.1/v1.3.6. Link de comparação: https://github.com/Womack1127/KytyPS5-UFC6/compare/5a09ff29d6ecac072c028e9270c2e247c8cf3e7e...ufc6
- **Feito em b2790fc:** gamePatch.cpp KnownPace/GameSpeedLine cherry-pick aplicado (o patch local agora modifica `src/loader/gamePatch.cpp`); restam apenas etapas B/C (multi-thread/own-queue) se desejado.
- Etapa B (médio risco, A/B obrigatório): commits `e5ccbfd1` (GPU read queue default, sort prefetch, FG retire/UI image) e `8f756340` (guest stack bounds — só relevante se o alvo for Windows 11 26H2; não é o caso documentado hoje, mas é barato de portar). Os arquivos tocados por `e5ccbfd1`/`8f756340` coincidem com os nossos (`frameReplay`, `bufferCache`, `commandScheduler`, `drainStats`, `frameGen`, `pipelineCache`, `renderCompute`, `renderContext`, `renderDraw`, `videoOut`, `swapchain`, `ShaderRecompiler`, `spirvEmitterAlu*`, `pthread.cpp`, launcher) — conflitos prováveis, requer aplicação manual.
- Etapa C (alto esforço, decisão de arquitetura): multi-thread rendering (`drawForker`, `forkJoin.h`, `commandScheduler`, `bufferCache`/`textureCache` lane-aware, `KYTY_FORK_DRAWS`) e `KYTY_PRESENT_OWN_QUEUE`. Womack mediu 54,8 → 56,9 fps e hitches 30 → 11 em RTX 3090; **untested on AMD**; o README do próprio fork diz que o launcher liga por padrão em CPUs com 6+ núcleos. Rebase completo do nosso patch (39/42 arquivos em comum na coleta; 50 arquivos hoje) é 2–4 dias + revalidação de todos os fixes AMD/readback — provavelmente melhor planejar como "upstream sync v2" com testes dedicados, ou portar `drawForker` isoladamente só depois de dominar #1/#2. Licença GPL-2.0.

### #4 — Readback / unmap / drain (#2886, #2889, #2802, opcional #2615)
- Links: https://github.com/KytyPS5/KytyPS5/pull/2886 (+158/-12), https://github.com/KytyPS5/KytyPS5/pull/2889 (+373/-96, nova classe `ImageEdges`), https://github.com/KytyPS5/KytyPS5/pull/2802 (+479/-16), https://github.com/KytyPS5/KytyPS5/pull/2615 (+63/-21).
- Motivo: nosso patch já altera `bufferCache`, `textureCache`, `commandScheduler`, `renderContext` e o fallback de leitura de imagens; #2889 é diretamente relacionado (edge pages com read-back ligado) e #2886 corrige perda de imagens escritas pela GPU no unmap (possível causa de flicker/texturas que "voltam" ao estado antigo). #2802 reduz submits/waits em leituras de buffer; #2615 pode reduzir o gap de submissão no intro/carregamento.
- Esforço: 1–2 dias cada; começar por #2889 (menor risco conceitual para nosso caso) e #2886. Risco médio (mudanças de cache); validar com smoke + visual guard (`tools/visual_guard.py`) + A/B. Licença GPL-2.0.

### #5 — Overlay Parsectagon v0.9.100 + diff de cheats 01.004 (`Danteh3-lab`) — e diagnóstico opcional do fork `fxandrei`
- Overlay: https://github.com/thyaguster/ufc6-parsectagon-overlay/releases/tag/v0.9.100 (GPL-2.0). Atualizar de v0.9.97 → v0.9.100: suporte explícito a KytyPS5-UFC6 no setup (substitui o overlay antigo com backup), debug log, menu em thread própria, novos packs de ícones, correções de confiabilidade. Ação: atualizar `parsectagon-overlay-kyty-changes.patch`, notices (`THIRD_PARTY_NOTICES-Parsectagon-Overlay.md`) e, se aplicável, binários auxiliares (`ufc6_menu_*.exe`, `ufc6_menu_layer.dll`), mantendo auditoria de licença/build (ver `docs/LEGAL-AUDIT.md`). Esforço 2–6 h; risco baixo, mas binários de terceiros exigem checksum/nota.
- Cheats: comparar `ufc6-cheats-01.004.json` com `_Patches/PPSA23566.json` (https://github.com/Danteh3-lab/kytyps5-2player-patch/blob/main/_Patches/PPSA23566.json) e `UFC6_CHEAT_NOTES.txt`; verificar endereços/bytes; avaliar `PPSA23566_01.005.000.json` (release `ufc6-cheats-v2`) apenas como referência futura (nosso alvo é 01.004). Fonte de cheats tem confiança limitada: manter rastreabilidade e não redistribuir binários do repo de terceiros.
- Opcional (diagnóstico): adotar ideias do `fxandrei/KytyPS5-ufc6` `ufc6-perf` (https://github.com/fxandrei/KytyPS5-ufc6/blob/ufc6-perf/docs/ufc6-rendering-investigation.md): `frameTrace` por thread (submits, CP slices, waits, command-buffer times, flips), `KYTY_BDA_STATS`, medidor de memória e "dead-alias texture GC". Não importar código diretamente (base arquitetural diferente; GPL-2.0 permite estudo); priorizar após #1/#2/#4. Também considerar #2890 (lista de threads mais ocupadas no Windows) para atacar o "intro CPU gap" do roadmap.

### Backlog secundário (não entra no top 5)
- #2910 (HTile words, grande e invasivo) se #2799 não bastar e aparecerem artefatos de profundidade/HTile; #2888/#2838/#2839/#2833/#2885/#2907–#2909 conforme sintoma.
- #2567 (grupos compute >1024 invocations em AMD) se aparecer `EXIT_NOT_IMPLEMENTED` em `createComputePipelines`.
- #2802 + #2615 + #2890 como pacote de performance/diagnóstico de CPU.
- `AnyPS5#6528` / `KytyPS5#1447`: fallback de mesh shaders para RDNA1 em outros títulos (fora do UFC 6 atual; projeto de maior porte).
- `LumeGX-RDNA1`: consultar apenas como referência de técnicas RDNA1 (GPL-3.0 — não copiar código).
- `SonicBSV/KytyPS5` PR #1 (clamps de cópias depth/color) como pista para eventual device-lost.

## 9. Fatos verificados vs. hipóteses/limitações

### Verificado hoje (2026-12-21, API/CLI GitHub)
- Datas, SHAs, branches, releases, títulos, tamanhos, `mergeable`, arquivos e trechos de corpo dos PRs/issues/releases citados (obtidos via `gh api`/`gh search`).
- `KytyPS5/KytyPS5`: último push/commit em `main` em 2026-12-04 (`d3e32515`); todos os PRs citados estavam `open` na coleta; nenhum merge após 04/12.
- `Womack1127/KytyPS5-UFC6`: branches/SHAs/releases e diffs `5a09ff29...test-1.3.5` e `5a09ff29...ufc6`; 39/42 arquivos do nosso patch em comum (na coleta de 2026-12-21; patch atual com 52 arquivos); `KnownPace` 01.004/01.005 e `GameSpeedLine` presentes em `7b87a4e9`; `forks_count: 0` e API de forks vazia.
- `fxandrei/KytyPS5-ufc6`: branch `ufc6-perf`, commits e release `ufc6-v20261219-preview.1` com assets e notas.
- Overlay `thyaguster/ufc6-parsectagon-overlay`: releases v0.9.98/0.9.99/0.9.100 e commits correspondentes.
- `Danteh3-lab/kytyps5-2player-patch`: arquivos, README, commits e releases v4/ufc6-cheats-v2.
- `FidelityFX-SDK` v2.4.0 (28/10/2026); `AMDVLK` sem push desde 15/09/2025; `OptiScaler` GPL-3.0/D3D; `LumeGX-RDNA1` GPL-3.0 com descrição de mesh records/barycentrics/hang fix.
- `AnyPS5` issues #6139, #7895, #6528, #27616 (títulos e excertos).
- Nosso baseline local (na coleta de 2026-12-21): arquivos do patch, ausência de `AssociateStencil`/`ClearMeta`/`KnownPace` no patch local; presença dos cheats Pace v3 no JSON 01.004; `version.txt`. (Atualização: `KnownPace`/`GameSpeedLine` foram adotados em b2790fc.)

### Hipóteses / não verificado
- Se o `amdvlk 26.12.1` do RX 5700 XT usa o "AMD proprietary shader compiler" (como descrito no #1624/#2880 para RDNA1/RDNA2 Windows) ou LLPC; e se os bugs 3/14/16 do #1624 se reproduzem em gfx1010. Verificar no log de inicialização (`driverInfo`) e com testes.
- Se os PRs se aplicam sem conflito sobre o nosso patch (não foram aplicados; apenas análise de arquivos sobrepostos).
- Se o UFC 6 (01.004) executa shaders wave32, DPP `quad_perm`, ou grupos compute >1024 invocations; não instrumentado neste radar.
- Se `#2799/#2798` eliminam os sintomas no UFC 6 em RDNA1 (relatos públicos são de RDNA2/RTX; build de teste do Nawid3333 inclui #2551 + page table).
- Compatibilidade de FSR SDK v2.4.0/FSR4-class com RDNA1 (não testado; provavelmente não suportado).
- Conteúdo de logs/anexos de issues do Womack (#17/#19/#20/#24/#25/#29) e se são RDNA1.
- Existência de forks privados ou não indexados de `KytyPS5-UFC6`, usuário `CarRamRod` ou fork "Saros" (buscas públicas não encontraram).
- `Maksim1000-dev/PulsePS5` e `wololo-wololo/NHL27PC`: licenças não confirmadas (não consultadas em detalhe).

## 10. Licenças e confiança

- **GPL-2.0 (compatível com este repo)**: `KytyPS5/KytyPS5`, `Womack1127/KytyPS5-UFC6`, `fxandrei/KytyPS5-ufc6`, `Crispy81/KytyPS5`, `FZout/KytyPS5-RDNA1-Fix`, `SonicBSV/KytyPS5`, `Coder787-source/KytyPlus`, `Danteh3-lab/kytyps5-2player-patch`, `thyaguster/ufc6-parsectagon-overlay`, `boykopovar/AnyPS5`, `sharpemu/sharpemu`.
- **GPL-3.0 (incompatível para copiar código neste repo GPL-2.0-only; usar só como referência/ideia)**: `gabztoo/LumeGX-RDNA1`, `kazin1898/Larp-Navi`, `OrdinaryJew/Patrick-RDNA1`, `bit-twins/PengVIn-for-RDNA1`, `optiscaler/OptiScaler`, `3zwr1/AMD-NR---OptiScaler`, `wilsjo2/OptiScaler-DLSSNR-PreSR-Multipass`.
- **MIT**: `thyaguster/ufc6-xbox-icons`, `sharpemu/sharpemu-site`, `artur-graniszewski/DLSS-Enabler`, `GPUOpen-Drivers/AMDVLK`.
- **Sem licença declarada (evitar reutilização até esclarecer)**: `sharpemu/ps5patches`, `Maksim1000-dev/PulsePS5` (não verificada), `wololo-wololo/NHL27PC` (não verificada), `thyaguster/ufc6-installer`.
- **Binários/cheats de terceiros**: releases do Womack (zips com `kyty_emulator.exe` e launcher), `fxandrei` (Source ZIP + Windows ZIP), setup do overlay (`.exe`), `kyty_2p_patcher.py`/`kyty_emulator_2p.exe`, releases do AnyPS5/SharpEmu. Preferir sempre aplicar patches na fonte e recompilar com `source/build.ps1`; se algum binário for redistribuído, exigir hash/verificação, correspondência com fonte e atualização de `THIRD_PARTY_NOTICES-Additional.md`/`docs/LEGAL-AUDIT.md`. **Cheats/patches in-memory (Pace v3, no crowd, unlock)**: fonte comunitária de confiança limitada; validar bytes/endereços contra o próprio eboot 01.004 e manter apenas dados de patch (sem arquivos de jogo).
- **Sem pirataria**: nenhum link para dumps, ROMs, chaves, firmware ou repositórios de download de jogo foi incluído; repositórios de metadados de releases de jogos foram omitidos de propósito.

## Apêndice — Consultas executadas (2026-12-21)

- `gh api` em: `repos/KytyPS5/KytyPS5` (info, commits, releases), `pulls?state=open&per_page=100` (paginado), `pulls/{2799,2798,2734,2873,2880,2302,458,2821,2896,2910,2893,2899,2886,2889,2890,2802,2615,2415,2567,2795}` e arquivos, `issues/{1624,2019,1447,1059,1728}` e comentários, `pulls/959`.
- `gh api` em: `repos/Womack1127/KytyPS5-UFC6` (info, branches, commits, releases, issues, forks), `compare/5a09ff29...test-1.3.5`, `compare/5a09ff29...ufc6`, commit `7b87a4e9` (diff completo), `contents/README.md?ref=ufc6`.
- `gh api` em: `repos/fxandrei/KytyPS5-ufc6` (branches, commits, compare, releases/assets), `repos/Danteh3-lab/kytyps5-2player-patch` (contents, readme, commits), `repos/thyaguster/ufc6-parsectagon-overlay` (releases, commits, contents), `repos/Crispy81/KytyPS5`, `repos/FZout/KytyPS5-RDNA1-Fix`, `repos/SonicBSV/KytyPS5` (+ PR #1), `repos/Coder787-source/KytyPlus`, `repos/Maksim1000-dev/PulsePS5`, `repos/tumsytlou2/KytyPS5-TLOU2`, `repos/gabztoo/LumeGX-RDNA1` (README/commits), `repos/boykopovar/AnyPS5` (commits/issues `{6139,6336,6528,7895}`), `repos/sharpemu/ps5patches`, `repos/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK` (releases), `repos/GPUOpen-Drivers/AMDVLK`, `repos/GPUOpen-Drivers/AMD-Gfx-Drivers`.
- `gh search repos`: `kyty`, `UFC 6`, `kyty ufc`, `PPSA23566`, `KytyPS5-UFC6`, `Southpaw PS5`, `UFC 5 kyty`, `UFC 6 emulator`, `UFC 6 performance`, `rdna1`, `barycentric vulkan`, `FSR RDNA1`, `OptiScaler`, `fsr3 vulkan`, `dlss enabler`, `amdvlk`, `PS5 eboot`, `PS5 ELF patcher`, `UFC6 cheats`, `UFC 6 trainer`, `ufc6 mod`, `sharpemu`, `AnyPS5`, `PS5 emulator`, `Saros kyty`.
- `gh search prs`/`gh search issues`/`gh search code`: PRs `UFC`/`PPSA23566`/`AMD`/`RDNA1` em `KytyPS5/KytyPS5`; issues `UFC`/`PPSA23566`/`barycentric` em `boykopovar/AnyPS5`; issues `UFC`/`PPSA23566`/`RDNA` em `KytyPS5/KytyPS5`; issues `UFC`/`PPSA23566`/`RDNA1` em `sharpemu/sharpemu`; code `PPSA23566`, `SPV_KHR_fragment_shader_barycentric`, `VK_AMD_shader_explicit_vertex_parameter`.
- Verificação local: `git log`, `grep` em `source/kytyps5-ufc6-rdna1.patch`, `ufc6-cheats-01.004.json`, `version.txt`, `README.md`, `docs/ROADMAP.md`, `source/README.md`; comparação de listas de arquivos patch local × `compare 5a09ff29...ufc6` (39/42 em comum na coleta; patch atual com 50 arquivos).

*Fim do radar. Atualizar este documento quando os PRs #2799/#2798/#2734 forem mergeados no upstream ou quando Womack publicar uma nova versão além da v1.3.6.*
