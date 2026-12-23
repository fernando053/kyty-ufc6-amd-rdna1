# Shader A/B laboratory (`tools/shader_ab.py`) / Laboratorio A/B de shaders

Safe helper to test candidate SPIR-V replacements in a scratch `KYTY_SHADER_REPLACE`
directory without touching `<repo>/shaders`. Secao em portugues primeiro; English
section below.

Documento em portugues primeiro; a seccao em ingles vem depois.
Useful links / ligacoes uteis: [PERFORMANCE-NEXT.md](PERFORMANCE-NEXT.md) ·
[PERF-AB-RESULTS.md](PERF-AB-RESULTS.md) · [UX-GUIDE.md](UX-GUIDE.md) ·
[KNOWN_ISSUES.md](KNOWN_ISSUES.md)

---

## Portugues

### 1. O que a ferramenta faz (e o que NAO faz)

`tools/shader_ab.py` e um CLI Python so com biblioteca padrao (stdlib) para:

- listar os pares `shaders/<guesthash>_iface_<iface>.spv` + `.meta` e os SHA-256;
- validar de forma **superficial** um candidato SPIR-V (magic, versao, presenca de
  `OpEntryPoint`) e resumir o `.meta`;
- preparar uma pasta temporaria de substituicao (`KYTY_SHADER_REPLACE`) com todos os
  pares atuais e apenas o candidato trocado, mais manifesto, backup e rollback;
- comparar dois logs (`drain-stats`) e dar uma sugestao simples keep/reject;
- imprimir um plano de execucao seguro (sem editar `jogar.ps1` as cegas).

Nao faz:

- nao escreve em `<repo>/shaders`, nao altera `jogar.ps1`, `precarregar-cache.ps1`,
  configuracoes, patch visual nem payload;
- nao arranca o jogo/emulador (`plan` so imprime comandos; `--selftest` usa ficheiros
  sinteticos);
- nao valida SPIR-V em profundidade nem prova correcao visual/estatistica.

Convencoes: `<repo>` = pasta deste pacote/repositorio (pode estar em qualquer caminho);
`<temp>` = pasta de rascunho **fora** do repositorio (por exemplo `%TEMP%\shader-ab`);
`<game-folder>` = pasta que contem `eboot.bin` (`PPSA23566-app0`).

### 2. Comandos

#### 2.1 `list`

```powershell
python tools/shader_ab.py list
python tools/shader_ab.py list --json
```

Mostra cada `shaders/*.spv` com tamanho/SHA-256, o `.meta` emparelhado com SHA-256 e um
resumo (`required_subgroup`, `min/max_subgroup`, `features`). Avisa se houver `.meta`
orfao. O estado atual tem 45 pares (44 originais + a terceira interface `f3bbb`); um so guest hash tem tres variantes de interface:
`5429ea1e35018eb5` (`e2f8c63357d4d37f`, `ebc6bb5a670c5b1c` e `f3bbb940ab64083b`).

#### 2.2 `validate`

```powershell
python tools/shader_ab.py validate --spv "<candidate.spv>" --meta "<candidate.meta>"
```

Verifica apenas: tamanho/endianness, magic SPIR-V (`0x07230203`), versao 1.0-1.6,
`schema == 0`, leitura das instrucoes sem overrun e existencia de pelo menos um
`OpEntryPoint` com nome. Imprime tambem capacidades/modelos de memoria encontrados e o
resumo do `.meta` (comentarios, pares `chave=valor`, avisos). Sai com codigo 0 se valido,
1 se invalido. Nao valida tipos, funcoes, limites ou compatibilidade com a GPU/driver;
para isso usa o proprio emulador/compilador e o teste em jogo.

#### 2.3 `prepare`

```powershell
python tools/shader_ab.py prepare --hash 5429ea1e35018eb5 --iface e2f8c63357d4d37f `
    --candidate "<candidate.spv>" --workdir "<temp>"
```

- `--hash`: hash guest (16 hex) ou prefixo unico; tambem aceita o nome completo do
  `.spv`/stem. Se o hash tiver varias variantes de interface (como `5429ea1e35018eb5`),
  e obrigatorio `--iface <iface>`; sem isso a ferramenta lista as variantes e falha.
- `--iface`: fingerprint de interface (do nome do ficheiro; se o `.meta` tiver um campo
  `iface=`, e verificado contra o alvo). Aceita o valor completo ou prefixo unico.
- `--candidate`: `.spv` candidato; tem de passar no `validate` superficial.
- `--meta`: opcional; por omissao usa `<candidate>.meta` se existir, senao o `.meta`
  original do shader alvo (o resumo/avisos sao guardados no manifesto).
- `--workdir`: pasta de rascunho **fora do repositorio**, nova ou vazia. Sem
  `--workdir`, cria uma pasta nova em `%TEMP%` (`kyty-shader-ab-*`). A ferramenta recusa
  `--workdir` dentro do repositorio ou nao vazia.
- `--copy`: forca copias em vez de tentar symlinks primeiro (no Windows, symlinks podem
  exigir privilegio/Developer Mode; ha fallback automatico para copia).

Cria dentro de `<temp>`:

- `shader-replace\`: todos os pares atuais (`<hash>_iface_<iface>.spv` + `.meta`), com o
  alvo substituido pelos bytes do candidato e o `.meta` escolhido;
- `manifest.json`: hashes SHA-256/tamanhos do original e do candidato, origem do
  `.meta`, modo (`symlink`/`copy`) de cada ficheiro e notas;
- `backup\`: copia dos `.spv`/`.meta` originais do alvo (para restauro manual seguro);
- `rollback.ps1`, `rollback.sh`, `ROLLBACK.txt`: restauro/limpeza e instrucoes.

Nunca escreve em `<repo>/shaders`; no fim indica que o repositorio ficou intacto.

#### 2.4 `plan`

```powershell
python tools/shader_ab.py plan --hash 5429ea1e35018eb5 --iface e2f8c63357d4d37f --workdir "<temp>"
```

Imprime o passo a passo: validar, preparar, correr baseline, correr candidato com
`KYTY_SHADER_REPLACE=<temp>\shader-replace`, confirmar a linha `shader-replace:` no log,
verificar visualmente, comparar e fazer rollback.

**Importante:** o `jogar.ps1` faz
`$env:KYTY_SHADER_REPLACE = Join-Path $root 'shaders'` (o `precarregar-cache.ps1` tambem),
por isso exportar `KYTY_SHADER_REPLACE` antes de chamar `jogar.ps1` e ignorado. O `plan`
mostra duas opcoes documentadas, sem recomendar editar ficheiros da release:

- **Opcao A (recomendada):** copia temporaria do `jogar.ps1` para `<temp>\jogar-ab.ps1`
  (fora do repo) e altera **apenas** `$root = $PSScriptRoot` e a linha do
  `KYTY_SHADER_REPLACE`; o resto do ambiente/argumentos fica igual ao `jogar.ps1`. O log
  continua a ir para `<repo>\_Logs\jogar_<stamp>.log`; copia-o para `<temp>` e remove o
  extra de `_Logs`.
- **Opcao B (avancada):** comando direto `kyty_emulator.exe` com os mesmos argumentos,
  mas tens de replicar todo o bloco de ambiente do `jogar.ps1` (camada Vulkan, FSR,
  `KYTY_SHADER_MAP`, switches de portabilidade/otimizacao, patch visual, ...). Usa o
  mesmo metodo no baseline e no candidato, senao o A/B nao e comparavel.

#### 2.5 `compare`

```powershell
python tools/shader_ab.py compare --baseline-log "<temp>\baseline.log" `
    --candidate-log "<temp>\candidate.log" [--json] [--visual-ok "nota"]
```

Le linhas `drain-stats:` (mesma forma do `tools/bench.py`; o `p50`/`p95` vem da linha
seguinte `p50=..ms p95=..ms ... game-time<=..%`) e reporta para cada log: numero de
intervalos, fps mediano/maximo, p50/p95 (mediano e max p95), `gpu-busy`/`gpu-gap` medianos
(ms/frame) e contagem de linhas Error/Fatal/materialize-failed (mesmos padroes do
`tools/game_smoke.ps1`). Mostra o delta candidato - baseline.

Sugestao keep/reject (heuristica simples):

- **KEEP** apenas se **ambos** os logs tiverem 0 linhas Error/Fatal/materialize-failed,
  ambos tiverem intervalos `drain-stats`, e o delta de fps mediano do candidato for
  **>= +1.0 fps** **ou** tiver sido passado `--visual-ok`;
- caso contrario **REJECT** (com o motivo: erros, falta de intervalos, delta < +1 sem
  `--visual-ok`, ...).

`--visual-ok` aceita uma nota opcional (por exemplo
`--visual-ok "cabelo/pele verificados em screenshots"`) e so deve ser usado depois de uma
verificacao visual real. `--json` imprime apenas o objeto JSON
(`baseline`, `candidate`, `delta`, `visual_ok`, `visual_note`, `suggestion`, `reasons`,
`warnings`). Codigo de saida 0 quando a comparacao e produzida (mesmo que a sugestao seja
REJECT); 1 se um log nao existir.

#### 2.6 `--selftest`

```powershell
python tools/shader_ab.py --selftest
```

Executa testes com um repositorio/ficheiros sinteticos numa pasta temporaria do sistema:
SPIR-V falso com magic/versao/entry point, `.meta`, logs `drain-stats`, `prepare` com
variantes de interface, `plan`, `compare` e rollback. Nao toca em `<repo>/shaders`, nao
arranca o jogo e nao precisa do payload.

### 3. Fluxo de trabalho recomendado

1. **Fecha o jogo/emulador** e escolhe uma pasta `<temp>` nova fora do repo.
2. **Baseline**: corre o jogo com o `jogar.ps1` normal (shaders da release) e a mesma
   cena/replay/qualidade que vais usar no candidato. Copia o log novo de
   `<repo>\_Logs\jogar_<stamp>.log` para `<temp>\baseline.log`.
3. **Inventario**: `python tools/shader_ab.py list` para confirmar hash/iface/metas.
4. **Validar candidato**: `validate --spv ... --meta ...`.
5. **Plano**: `plan --hash ... [--iface ...] --workdir "<temp>"` e le as instrucoes.
6. **Preparar**: `prepare --hash ... [--iface ...] --candidate ... --workdir "<temp>"`.
7. **Correr o candidato** com `KYTY_SHADER_REPLACE=<temp>\shader-replace` usando a
   Opcao A (copia temporaria do `jogar.ps1`) ou B (comando direto) do `plan`. Copia o
   log para `<temp>\candidate.log`.
8. **Confirmar que o candidato correu**: procura
   `shader-replace: <guesthash> ... (exact|iface) -> ...` no log do candidato. Se aparecer
   `kept: no valid replacement` ou `skipped (...)`, o candidato **nao** correu (chave/meta
   errados ou incompatibilidade); o A/B nao e valido.
9. **Verificacao visual** (ver secao 4) antes de confiar no numero.
10. **Comparar**: `compare --baseline-log ... --candidate-log ... [--visual-ok "nota"]`.
    Para maior confianca, repete em pares intercalados (baseline/candidato/baseline/
    candidato) e em mais de uma cena, como em `docs/PERF-AB-RESULTS.md`.
11. **Rollback/limpeza**: ve a secao 4. So promove o candidato para `shaders/` da
    release depois de varias execucoes limpas e verificacao visual; nesse caso guarda o
    backup antes e corre `rollback.ps1 -Restore` se algo falhar.

### 4. Seguranca: backup, rollback e verificacao visual

- **Backup**: o `prepare` nunca modifica `<repo>/shaders`; o par original do alvo fica em
  `<temp>\backup\` e os hashes originais/candidato ficam em `manifest.json`.
- **Rollback normal**: basta parar o emulador e ignorar/apagar `<temp>`; o arranque
  normal (`jogar.ps1`) volta a usar `<repo>\shaders`. `rollback.ps1 -Delete` ou
  `rollback.sh --delete` limpam os ficheiros temporarios.
- **Rollback se copiaste o candidato para `<repo>\shaders`**: para o emulador e corre
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File "<temp>\rollback.ps1" -Restore -Repo "<repo>"
  ```
  (ou `bash "<temp>/rollback.sh" --restore "<repo>"`). O script verifica primeiro o
  SHA-256 do backup e recusa restaurar se o backup faltar ou nao corresponder ao hash
  original; depois restaura `.spv`+`.meta` e confirma os hashes.
- **Nao** edites `jogar.ps1`, `precarregar-cache.ps1`, JSONs de patch, `shaders/` ou
  binarios da release sem backup; nao mexas em `KYTY_PRO_SKIP_SHADERS` (so os dois hashes
  aprovados) nem em ficheiros fora do ambito.
- **Um emulador de cada vez**: o `jogar.ps1` e o `game_smoke.ps1` recusam/avisam se ja
  existir `kyty_emulator.exe`; nao corras o jogo se outra pessoa/processo o estiver a usar.
- **Logs e temporarios fora do repo**: copia logs para `<temp>` e nao deixes `_Logs`
  novos ou pastas de rascunho no repositorio (nao fazer commit de logs/temp).
- **Verificacao visual**:
  - `tools/game_smoke.ps1` (presente neste repo) e o harness de smoke/regressao: corre
    `jogar.ps1`, tira screenshots via PrintWindow (`<ArtifactsDir>\shots\*.png`), exporta
    `jogar.log`, corre `tools/bench.py` e verifica linhas Error/Fatal/materialize-failed.
    Exemplo (so com o jogo fechado):
    ```powershell
    powershell -NoProfile -ExecutionPolicy Bypass -File tools\game_smoke.ps1 `
        -RunGame -Game "<game-folder>" -DurationSeconds 60 `
        -ScreenshotSeconds 20,45 -ArtifactsDir "<temp>\smoke_baseline"
    ```
    Nota: o `game_smoke.ps1` chama o `jogar.ps1` sem alteracoes, logo usa sempre
    `<repo>\shaders` (serve para baseline e para a logica de screenshots/erros); para o
    candidato usa o arranque temporario do `plan` e compara screenshots da mesma cena.
  - `tools/visual_regression.py` (requer Pillow: `python -m pip install pillow`; nao e
    stdlib) compara duas capturas do mesmo tamanho/qualidade/cena:
    ```powershell
    python tools/visual_regression.py --baseline "<temp>\baseline_20s.png" `
        --candidate "<temp>\candidate_20s.png" --threshold 0.08 --json
    python tools/visual_regression.py --hair-check "<temp>\candidate_20s.png" --json
    ```
    O modo compare devolve exit 0=passa, 1=regressao, 2=erro (estatistica de pixels;
    apanha mudancas amplas/localizadas, nao julga se sao aceitaveis nem deteta flicker).
    O `--hair-check` e uma heuristica de regioes claras de baixa saturacao (exit 1 =
    revisao humana; uniformes/UI/fundos claros podem dar falsos positivos) e nao
    substitui a inspecao visual. Tem `--selftest` proprio.
  - **Risco de cabelo branco**: os compute shaders `5429ea1e` (cabelo) e `0df40019`
    (SSS/light merge) sao sensiveis; saltar ou substituir mal causa cabelo branco, pele
    palida e texturas a piscar. Verifica sempre no tutorial/luta: cabelo, pele, iluminacao,
    roupa/texturas e ausencia de flicker; compara com o baseline. So depois disso passes
    `--visual-ok` ao `compare`.
  - Nao confies apenas no fps: um candidato mais rapido mas com artefactos deve ser
    rejeitado.

### 5. Limitacoes

- **Hashes indexados por interface**: o payload usa
  `<guesthash>_iface_<iface>`; o mesmo guest hash pode ter varias variantes de interface
  (`5429ea1e35018eb5` tem duas), por isso o `--iface` e obrigatorio nesses casos. O
  schema do fingerprint pode mudar (`KYTY_REPLACE_PORTABLE_V2=1` e mencionado em
  `docs/PERFORMANCE-NEXT.md`); a ferramenta assume o esquema de nomes do payload
  (`_iface_`), nao cobre chaves alternativas tipo `<guesthash>_<translation>.spv`.
- **`validate` e superficial**: so confirma magic/versao/estrutura minima/`OpEntryPoint`;
  nao valida capacidades, tipos, limites, ligacoes ou se o shader e aceito pelo driver.
  O `.meta` e apenas resumido/avisado (campos `required_subgroup`,
  `min_subgroup`/`max_subgroup` etc. nao sao impostos pela ferramenta); quem decide
  se a substituicao e aceite e o emulador
  (`shader-replace:` `kept`/`skipped`). Usa o teste offline do emulador
  (`--shader-bench ... --validate`) quando disponivel e confirma no log.
- **`prepare`**: copia os bytes do candidato e o `.meta`; nao compila shaders nem corre o
  jogo. No Windows sem privilegio de symlink cai para copias (`--copy` forca copias). A
  `workdir` tem de ser nova/vazia e fora do repositorio.
- **`compare` e heuristico**: os valores vem dos intervalos `drain-stats` (por omissao
  cada ~10 s com `--drain-stats 10`), que podem misturar menu/cinematica/luta se o log
  nao for cortado por cena; o fps mediano/maximo e por intervalo. A regra keep/reject
  (0 erros + delta >= +1 fps ou `--visual-ok`) e simples e nao tem significancia
  estatistica; o regex de erros pode apanhar texto inocente ou falhar crashes sem linha
  Error/Fatal (bloqueio/congelamento, log truncado). `--visual-ok` e uma afirmacao manual.
  Para resultados serios: execucoes intercaladas, mesma cena/replay, varios pares e
  verificacao visual.
- **`--selftest`**: usa apenas ficheiros sinteticos; nao substitui um teste real em GPU
  AMD RDNA1/amdvlk nem garante compatibilidade do candidato.

### 6. Exemplo rapido (PT)

```powershell
python tools/shader_ab.py list
python tools/shader_ab.py validate --spv "<temp>\candidate.spv" --meta "<temp>\candidate.meta"
python tools/shader_ab.py plan --hash 5429ea1e35018eb5 --iface e2f8c63357d4d37f --workdir "<temp>"
python tools/shader_ab.py prepare --hash 5429ea1e35018eb5 --iface e2f8c63357d4d37f `
    --candidate "<temp>\candidate.spv" --workdir "<temp>"
# corre baseline (jogar.ps1) -> <temp>\baseline.log
# corre candidato com a copia temporaria do plan -> <temp>\candidate.log
Select-String -Path "<temp>\candidate.log" -Pattern 'shader-replace: 5429ea1e'
python tools/shader_ab.py compare --baseline-log "<temp>\baseline.log" `
    --candidate-log "<temp>\candidate.log" --json
# depois da verificacao visual:
python tools/shader_ab.py compare --baseline-log "<temp>\baseline.log" `
    --candidate-log "<temp>\candidate.log" --visual-ok "cabelo/pele ok"
python tools/shader_ab.py --selftest
```

---

## English

### 1. What the tool does (and does NOT do)

`tools/shader_ab.py` is a stdlib-only Python CLI to:

- list the `shaders/<guesthash>_iface_<iface>.spv` + `.meta` pairs with SHA-256;
- **shallowly** validate a candidate SPIR-V (magic, version, presence of
  `OpEntryPoint`) and print a `.meta` summary;
- prepare a temporary `KYTY_SHADER_REPLACE` directory containing all current pairs with
  only the candidate swapped in, plus a manifest, backup and rollback helpers;
- compare two logs (`drain-stats`) and print a simple keep/reject suggestion;
- print a safe run plan (without recommending blind edits to `jogar.ps1`).

It does NOT: write to `<repo>/shaders`, modify `jogar.ps1`, `precarregar-cache.ps1`,
configs, visual patches or payload; launch the game/emulator (`plan` only prints commands;
`--selftest` uses synthetic files); deeply validate SPIR-V or prove visual/statistical
correctness.

Conventions: `<repo>` = this package/repository folder (any path); `<temp>` = scratch
folder **outside** the repository (for example `%TEMP%\shader-ab`); `<game-folder>` =
folder containing `eboot.bin` (`PPSA23566-app0`).

### 2. Commands

#### 2.1 `list`

```powershell
python tools/shader_ab.py list
python tools/shader_ab.py list --json
```

Shows every `shaders/*.spv` with size/SHA-256, the paired `.meta` with SHA-256 and a
summary (`required_subgroup`, `min/max_subgroup`, `features`). Warns about orphan
`.meta` files. The current payload has 45 pairs (44 original + the third `f3bbb` interface); one guest hash has three interface
variants: `5429ea1e35018eb5` (`e2f8c63357d4d37f`, `ebc6bb5a670c5b1c` and `f3bbb940ab64083b`).

#### 2.2 `validate`

```powershell
python tools/shader_ab.py validate --spv "<candidate.spv>" --meta "<candidate.meta>"
```

Checks only: size/endianness, SPIR-V magic (`0x07230203`), version 1.0-1.6,
`schema == 0`, instruction stream bounds and at least one `OpEntryPoint` with a name.
Also prints capabilities/memory models found and the `.meta` summary (comments,
`key=value` pairs, warnings). Exit 0 when valid, 1 when invalid. It does not validate
types, functions, limits or GPU/driver compatibility; use the emulator/compiler and an
in-game run for that.

#### 2.3 `prepare`

```powershell
python tools/shader_ab.py prepare --hash 5429ea1e35018eb5 --iface e2f8c63357d4d37f `
    --candidate "<candidate.spv>" --workdir "<temp>"
```

- `--hash`: guest hash (16 hex) or unique prefix; also accepts the full `.spv` name/stem.
  When the hash has interface variants (like `5429ea1e35018eb5`), `--iface <iface>` is
  required; otherwise the tool lists the variants and fails.
- `--iface`: interface fingerprint (from the filename; if the `.meta` has an `iface=`
  field it is checked against the target). Full value or unique prefix accepted.
- `--candidate`: candidate `.spv`; must pass the shallow `validate`.
- `--meta`: optional; defaults to `<candidate>.meta` when present, else the original
  target `.meta` (summary/warnings are stored in the manifest).
- `--workdir`: scratch folder **outside the repo**, new or empty. Without `--workdir` a
  fresh `%TEMP%` folder is created (`kyty-shader-ab-*`). A workdir inside the repo or
  non-empty is refused.
- `--copy`: force copies instead of trying symlinks first (on Windows symlinks may need
  privileges/Developer Mode; there is an automatic copy fallback).

Inside `<temp>` it creates:

- `shader-replace\`: every current pair (`<hash>_iface_<iface>.spv` + `.meta`) with the
  target replaced by the candidate bytes and the chosen `.meta`;
- `manifest.json`: original/candidate SHA-256 and sizes, meta origin, per-file method
  (`symlink`/`copy`) and notes;
- `backup\`: copies of the original target `.spv`/`.meta` (for safe restore);
- `rollback.ps1`, `rollback.sh`, `ROLLBACK.txt`: restore/cleanup helpers and
  instructions.

It never writes to `<repo>/shaders` and prints that the repository was left untouched.

#### 2.4 `plan`

```powershell
python tools/shader_ab.py plan --hash 5429ea1e35018eb5 --iface e2f8c63357d4d37f --workdir "<temp>"
```

Prints: validate, prepare, baseline run, candidate run with
`KYTY_SHADER_REPLACE=<temp>\shader-replace`, confirming the `shader-replace:` log line,
visual check, compare and rollback.

**Important:** `jogar.ps1` runs
`$env:KYTY_SHADER_REPLACE = Join-Path $root 'shaders'` (same in
`precarregar-cache.ps1`), so exporting `KYTY_SHADER_REPLACE` before calling `jogar.ps1` is
overwritten. `plan` shows two documented options without recommending blind release-file
edits:

- **Option A (recommended):** a temporary copy `<temp>\jogar-ab.ps1` of `jogar.ps1`
  (outside the repo) that changes **only** `$root = $PSScriptRoot` and the
  `KYTY_SHADER_REPLACE` line; every other env var/arg stays identical to `jogar.ps1`.
  Its log still goes to `<repo>\_Logs\jogar_<stamp>.log`; copy it to `<temp>` and remove
  the extra `_Logs` file.
- **Option B (advanced):** direct `kyty_emulator.exe` command with the same arguments,
  but you must replicate the whole `jogar.ps1` env block (Vulkan layer, FSR,
  `KYTY_SHADER_MAP`, portability/optimisation switches, visual patch, ...). Use the same
  method for baseline and candidate, or the A/B is not comparable.

#### 2.5 `compare`

```powershell
python tools/shader_ab.py compare --baseline-log "<temp>\baseline.log" `
    --candidate-log "<temp>\candidate.log" [--json] [--visual-ok "note"]
```

Parses `drain-stats:` lines (same shape as `tools/bench.py`; `p50`/`p95` come from the
following `p50=..ms p95=..ms ... game-time<=..%` line) and reports for each log: interval
count, median/max fps, p50/p95 (median and max p95), median `gpu-busy`/`gpu-gap`
(ms/frame) and Error/Fatal/materialize-failed line count (same patterns as
`tools/game_smoke.ps1`). Prints the candidate - baseline delta.

Keep/reject suggestion (simple heuristic):

- **KEEP** only if **both** logs have 0 Error/Fatal/materialize-failed lines, both have
  `drain-stats` intervals, and the candidate median fps delta is **>= +1.0 fps** **or**
  `--visual-ok` was supplied;
- otherwise **REJECT** with the reason (errors, missing intervals, delta < +1 without
  `--visual-ok`, ...).

`--visual-ok` accepts an optional note (for example
`--visual-ok "hair/skin checked in screenshots"`) and should only be used after an actual
visual check. `--json` prints only the JSON object (`baseline`, `candidate`, `delta`,
`visual_ok`, `visual_note`, `suggestion`, `reasons`, `warnings`). Exit code 0 when the
comparison is produced (even if the suggestion is REJECT); 1 if a log file is missing.

#### 2.6 `--selftest`

```powershell
python tools/shader_ab.py --selftest
```

Runs tests with a synthetic repository/files in a system temp folder: fake SPIR-V with
magic/version/entry point, `.meta`, `drain-stats` logs, `prepare` with interface variants,
`plan`, `compare` and rollback. It does not touch `<repo>/shaders`, does not launch the
game and does not need the payload.

### 3. Recommended workflow

1. **Close the game/emulator** and choose a fresh `<temp>` folder outside the repo.
2. **Baseline**: run the game with the normal `jogar.ps1` (release shaders) using the
   same scene/replay/quality as the candidate. Copy the new
   `<repo>\_Logs\jogar_<stamp>.log` to `<temp>\baseline.log`.
3. **Inventory**: `python tools/shader_ab.py list` to confirm hash/iface/metas.
4. **Validate candidate**: `validate --spv ... --meta ...`.
5. **Plan**: `plan --hash ... [--iface ...] --workdir "<temp>"` and read the instructions.
6. **Prepare**: `prepare --hash ... [--iface ...] --candidate ... --workdir "<temp>"`.
7. **Run the candidate** with `KYTY_SHADER_REPLACE=<temp>\shader-replace` using Option A
   (temporary `jogar.ps1` copy) or B (direct command) from `plan`. Copy the log to
   `<temp>\candidate.log`.
8. **Confirm the candidate actually ran**: look for
   `shader-replace: <guesthash> ... (exact|iface) -> ...` in the candidate log. If it says
   `kept: no valid replacement` or `skipped (...)`, the candidate did **not** run
   (wrong key/meta or incompatibility); the A/B is invalid.
9. **Visual check** (section 4) before trusting the numbers.
10. **Compare**: `compare --baseline-log ... --candidate-log ... [--visual-ok "note"]`.
    For confidence, repeat in interleaved pairs (baseline/candidate/baseline/candidate)
    and across more than one scene, as in `docs/PERF-AB-RESULTS.md`.
11. **Rollback/cleanup**: see section 4. Only promote the candidate into the release
    `shaders/` after several clean runs and a visual check; in that case keep the backup
    first and run `rollback.ps1 -Restore` if anything regresses.

### 4. Safety: backup, rollback and visual check

- **Backup**: `prepare` never modifies `<repo>/shaders`; the original target pair is in
  `<temp>\backup\` and original/candidate hashes are in `manifest.json`.
- **Normal rollback**: stop the emulator and ignore/delete `<temp>`; normal launch
  (`jogar.ps1`) uses `<repo>\shaders` again. `rollback.ps1 -Delete` or
  `rollback.sh --delete` clean the temporary files.
- **Rollback if you copied the candidate into `<repo>\shaders`**: stop the emulator and
  run
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File "<temp>\rollback.ps1" -Restore -Repo "<repo>"
  ```
  (or `bash "<temp>/rollback.sh" --restore "<repo>"`). The script first verifies the
  backup SHA-256 and refuses to restore if the backup is missing or does not match the
  original hash; then it restores `.spv`+`.meta` and confirms the hashes.
- **Do not** edit `jogar.ps1`, `precarregar-cache.ps1`, patch JSONs, `shaders/` or
  release binaries without a backup; do not touch `KYTY_PRO_SKIP_SHADERS` (only the two
  approved hashes) or out-of-scope files.
- **One emulator at a time**: `jogar.ps1`/`game_smoke.ps1` warn/refuse when
  `kyty_emulator.exe` is already running; do not start the game if someone else/a process
  is using it.
- **Logs and scratch files outside the repo**: copy logs to `<temp>` and do not leave new
  `_Logs` files or scratch folders in the repository (do not commit logs/temp files).
- **Visual check**:
  - `tools/game_smoke.ps1` (present in this repo) is the smoke/regression harness: it
    runs `jogar.ps1`, captures PrintWindow screenshots (`<ArtifactsDir>\shots\*.png`),
    saves `jogar.log`, runs `tools/bench.py` and checks Error/Fatal/materialize-failed
    lines. Example (only with the game closed):
    ```powershell
    powershell -NoProfile -ExecutionPolicy Bypass -File tools\game_smoke.ps1 `
        -RunGame -Game "<game-folder>" -DurationSeconds 60 `
        -ScreenshotSeconds 20,45 -ArtifactsDir "<temp>\smoke_baseline"
    ```
    Note: `game_smoke.ps1` calls `jogar.ps1` unmodified, so it always uses
    `<repo>\shaders` (good for baseline and for the screenshot/error logic); for the
    candidate use the temporary launch from `plan` and compare screenshots of the same
    scene.
  - `tools/visual_regression.py` (requires Pillow: `python -m pip install pillow`; not
    stdlib) compares two same-size/quality/scene captures:
    ```powershell
    python tools/visual_regression.py --baseline "<temp>\baseline_20s.png" `
        --candidate "<temp>\candidate_20s.png" --threshold 0.08 --json
    python tools/visual_regression.py --hair-check "<temp>\candidate_20s.png" --json
    ```
    Compare mode exits 0=pass, 1=regression, 2=error (pixel statistics; catches broad or
    localized changes, cannot judge whether a change is acceptable and does not detect
    flicker). `--hair-check` is a bright low-saturation region heuristic (exit 1 = human
    review; bright uniforms/UI/backgrounds can cause false positives) and does not replace
    visual inspection. It has its own `--selftest`.
  - **White-hair risk**: the `5429ea1e` (hair) and `0df40019` (SSS/light merge) compute
    shaders are sensitive; skipping or mis-replacing them causes white hair, pale skin
    and flickering textures. Always check the tutorial/fight: hair, skin, lighting,
    clothing/textures and absence of flicker; compare with baseline. Only then pass
    `--visual-ok` to `compare`.
  - Do not trust fps alone: a faster candidate with artefacts must be rejected.

### 5. Limitations

- **Interface-keyed hashes**: the payload uses `<guesthash>_iface_<iface>`; the same
  guest hash can have several interface variants (`5429ea1e35018eb5` has two), hence
  `--iface` is required there. The fingerprint schema can change
  (`KYTY_REPLACE_PORTABLE_V2=1` is mentioned in `docs/PERFORMANCE-NEXT.md`); the tool
  assumes the payload `_iface_` naming scheme and does not cover alternate keys such as
  `<guesthash>_<translation>.spv`.
- **`validate` is shallow**: it only confirms magic/version/minimal structure/
  `OpEntryPoint`; it does not validate capabilities, types, limits, linkage or driver
  acceptance. `.meta` is only summarised/warned (`required_subgroup`,
  `min_subgroup`/`max_subgroup`, etc. are not enforced by the tool); the emulator
  decides whether the replacement is used
  (`shader-replace:` `kept`/`skipped`). Use the emulator offline shader test
  (`--shader-bench ... --validate`) when available and confirm in the log.
- **`prepare`**: copies candidate bytes and the `.meta`; it does not compile shaders or
  run the game. On Windows without symlink privilege it falls back to copies (`--copy`
  forces copies). The workdir must be new/empty and outside the repo.
- **`compare` is heuristic**: values come from `drain-stats` intervals (about every 10 s
  by default with `--drain-stats 10`), which can mix menu/cinematic/fight unless the log
  is sliced per scene; median/max fps are per interval. The keep/reject rule (0 errors +
  delta >= +1 fps or `--visual-ok`) is simple and has no statistical significance; the
  error regex can match harmless text or miss crashes without an Error/Fatal line
  (hang/freeze, truncated log). `--visual-ok` is a manual assertion. For serious results:
  interleaved runs, same scene/replay, several pairs and a visual check.
- **`--selftest`**: synthetic files only; it does not replace a real test on an AMD RDNA1/
  amdvlk GPU and does not guarantee candidate compatibility.

### 6. Quick example (EN)

```powershell
python tools/shader_ab.py list
python tools/shader_ab.py validate --spv "<temp>\candidate.spv" --meta "<temp>\candidate.meta"
python tools/shader_ab.py plan --hash 5429ea1e35018eb5 --iface e2f8c63357d4d37f --workdir "<temp>"
python tools/shader_ab.py prepare --hash 5429ea1e35018eb5 --iface e2f8c63357d4d37f `
    --candidate "<temp>\candidate.spv" --workdir "<temp>"
# run baseline (jogar.ps1) -> <temp>\baseline.log
# run candidate via the temp launcher copy from plan -> <temp>\candidate.log
Select-String -Path "<temp>\candidate.log" -Pattern 'shader-replace: 5429ea1e'
python tools/shader_ab.py compare --baseline-log "<temp>\baseline.log" `
    --candidate-log "<temp>\candidate.log" --json
# after the visual check:
python tools/shader_ab.py compare --baseline-log "<temp>\baseline.log" `
    --candidate-log "<temp>\candidate.log" --visual-ok "hair/skin ok"
python tools/shader_ab.py --selftest
```
