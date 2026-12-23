# Community profiles (`.ufcprofile`) / Perfis da comunidade

Helper `tools/ufcprofile.py` (Python standard library only) for the community profile format
`ufcprofile/v1`: validation, creation, dry-run apply and a benchmark leaderboard.

`tools/ufcprofile.py` never launches the game, never edits `jogar.ps1` or other repository
files, and never writes files except the single `--out FILE` requested from `create`.

---

## Portugues

### 1. O que e um `.ufcprofile.json`

Um perfil da comunidade e um ficheiro **JSON de dados** (nunca codigo) que descreve uma
configuracao reproduzivel para UFC 6 no KytyPS5 (AMD RDNA1, jogo `01.004.000`):

- metadados (nome, autor opcional, descricao, GPU alvo, versao do jogo, data, licenca);
- qualidade de render (`0.5`, `0.7`, `0.8`, `0.9` ou `1.0`) e o patch visual correspondente;
- overrides de ambiente **apenas** de uma allowlist segura de chaves `KYTY_*`;
- hashes SHA-256 esperados dos ficheiros de patch (`patch_files`, opcional mas recomendado).

Exemplos no repositorio:

- `profiles/default-07.ufcprofile.json` — corresponde ao perfil 0.7 atual do `jogar.ps1`
  (`ufc6-visual-01.004.json`).
- `profiles/fast-05.ufcprofile.json` — corresponde ao preset 0.5 do `jogar.ps1`
  (`ufc6-visual-01.004.performance.json`).
- `profiles/quality-09.ufcprofile.json` — preset experimental 0.9 (`ufc6-visual-01.004.quality09.json`).
- `profiles/quality-10.ufcprofile.json` — preset experimental 1.0 nativo (`ufc6-visual-01.004.quality10.json`).

O `0.8` experimental (`ufc6-visual-01.004.quality08.json`) pode ser gerado com
`create --quality 0.8`; os presets 0.9/1.0 tambem com `create --quality 0.9|1.0`.

### 2. Esquema `ufcprofile/v1`

```json
{
  "schema": "ufcprofile/v1",
  "metadata": {
    "name": "default-07",
    "author": "UFC6-Kyty-v1.3.5-AMD-RDNA1 contributors",
    "description": "Perfil AMD RDNA1 para render scale 0.7.",
    "target_gpu": "AMD RDNA1 (RX 5600/5700)",
    "game_version": "01.004.000",
    "created": "2026-12-21",
    "license": "GPL-2.0-or-later"
  },
  "render": {
    "quality": 0.7,
    "visual_patch": "ufc6-visual-01.004.json"
  },
  "env": {
    "KYTY_PORTABILITY_FORCE": "1",
    "KYTY_PRO_SKIP_SHADERS": "939730bf775eaf46,4136896e866848ff"
  },
  "patch_files": {
    "ufc6-visual-01.004.json": "7e32cb9094d5baa79d943cc7128c3af3c3187492b966e16ce77d295933c98685"
  }
}
```

Hashes atuais dos patches visuais (2026-12-23, todos com DOF restaurado, full shadows e skip-intro):
`ufc6-visual-01.004.json` `7e32cb9094d5baa79d943cc7128c3af3c3187492b966e16ce77d295933c98685`,
`ufc6-visual-01.004.performance.json` `899f493dfc5dc192875dd783fafbc9c85854f4a7a44f56d22587163655a5dbd2`,
`ufc6-visual-01.004.quality08.json` `a4cf714ca54616c9370d2f5900a41ad076c84cc06e06271fedc915ebb0c2484a`,
`ufc6-visual-01.004.quality09.json` `ec65b311aad3322da4588c83a1376fdf09da19f1a1fd19f3c14f1b95f32c372a`,
`ufc6-visual-01.004.quality10.json` `f69542507081ddd47dfe88d31b588e92c0349578c81146419aa42477454d2a2e`.

| Campo | Obrigatorio | Regras |
| --- | --- | --- |
| `schema` | sim | exatamente `"ufcprofile/v1"` |
| `metadata.name` | sim | `[A-Za-z0-9][A-Za-z0-9._-]{0,63}` |
| `metadata.author` | nao | texto ate 80 caracteres, sem caminhos pessoais |
| `metadata.description` | sim | texto ate 500 caracteres |
| `metadata.target_gpu` | sim | texto ate 120 caracteres; aviso se nao mencionar `RDNA1` |
| `metadata.game_version` | sim | exatamente `"01.004.000"` |
| `metadata.created` | sim | data `YYYY-MM-DD` valida |
| `metadata.license` | sim | texto ate 64 caracteres (por exemplo `GPL-2.0-or-later` ou `MIT`) |
| `render.quality` | sim | numero `0.5`, `0.7`, `0.8`, `0.9` ou `1.0` |
| `render.visual_patch` | sim | nome simples `.json` (sem pastas, drive, `\` ou `..`) |
| `env` | nao (objeto vazio) | chaves da allowlist segura; valores string |
| `patch_files` | nao (objeto vazio) | caminho relativo seguro -> SHA-256 (64 hex) |

Chaves desconhecidas em qualquer nivel sao rejeitadas, tal como chaves JSON duplicadas.
Todos os textos sao verificados contra caracteres de controlo e caminhos pessoais
(`C:\Users\...`, `/home/...`, `/Users/...`).

#### Qualidade e patch visual

| Qualidade | Patch visual esperado | Mod / valor `on` verificado |
| --- | --- | --- |
| `0.5` | `ufc6-visual-01.004.performance.json` | `Render scale constant 0.5 (performance)` / `0000003F` |
| `0.7` | `ufc6-visual-01.004.json` | `Render scale constant 0.7` / `3333333F` |
| `0.8` | `ufc6-visual-01.004.quality08.json` | `Render scale constant 0.8 (original value)` / `CDCC4C3F` (pode estar desligado, como no `jogar.ps1`) |
| `0.9` | `ufc6-visual-01.004.quality09.json` | `Render scale constant 0.9 (experimental)` / `6666663F` (tem de estar ligado) |
| `1.0` | `ufc6-visual-01.004.quality10.json` | `Render scale constant 1.0 (native 1080p)` / `0000803F` (tem de estar ligado) |

- Os cinco nomes oficiais tem de corresponder a qualidade indicada (um perfil `0.7` com o patch
  `performance` e rejeitado).
- Um `visual_patch` personalizado e aceite desde que seja um nome simples `.json` e esteja
  listado em `patch_files` com o SHA-256 esperado.
- Nota: com `-Profile <ficheiro>`, o `jogar.ps1`/`precarregar-cache.ps1` usam a qualidade e o
  `visual_patch` do perfil (validado com `validate --check-files`); sem `-Profile` escolhem o
  patch apenas por `-Quality` (0.5/0.7/0.8/0.9/1.0). Um `visual_patch` personalizado so e usado via
  `-Profile` quando listado em `patch_files` com o SHA-256 esperado.

### 3. Allowlist de ambiente e modelo de seguranca

`env` so pode conter chaves **da allowlist** (todas `KYTY_*`), derivadas do bloco de tuning do
`jogar.ps1`. Os valores sao strings de 1 a 128 caracteres que obedecem a
`[A-Za-z0-9_,.-]+` (sem espacos, aspas, `$`, `;`, pipes, backticks ou quebras de linha) e sem
caminhos pessoais. Valores vazios sao rejeitados (omite a chave para manter o valor por
defeito). Maximo de 128 chaves.

Chaves permitidas (75):

- **Base (14):** `KYTY_TRINITY_MODE`, `KYTY_PORTABILITY_TIER`, `KYTY_PORTABILITY_FORCE`,
  `KYTY_DCE_PLAN_ROOTS`, `KYTY_DCE_PLAN_ROOTS_HASHES`, `KYTY_VIDEO_OUT_FHD`,
  `KYTY_BDA_ZERO_PAGE`, `KYTY_PRO_SKIP_SHADERS`, `KYTY_SUBMIT_MIN_INTERVAL_US`,
  `KYTY_UNMAP_DRAIN_NEEDED`, `KYTY_SHADOW_INTERVAL`, `KYTY_GC_DIRTY_INTERVAL`,
  `KYTY_FSR_VERSION`, `KYTY_FSR_SHARPNESS`.
- **Switches ligados a `1` (50):** `KYTY_READBACK_QUEUE`, `KYTY_UNMAP_SKIP_DRAIN`,
  `KYTY_STAGING_DEVICE`, `KYTY_COMPUTE_CHAIN`, `KYTY_CHAIN_IMAGE_SKIP`,
  `KYTY_SAMPLE_GENERAL`, `KYTY_INDIRECT_IN_CHAIN`, `KYTY_LATER_ACCESS`,
  `KYTY_GPU_WRITE_RANGES`, `KYTY_DEFER_DIRTY_READS`, `KYTY_GPU_DIRTY_TRACK`,
  `KYTY_LABEL_JOIN_UPLOADS`, `KYTY_INDIRECT_THREADS_GPU`, `KYTY_WRITE_DATA_BACKED`,
  `KYTY_UNIFORM_BUFFERS`, `KYTY_WAVE64_PROJECTION`, `KYTY_HALF_UNIFORM`, `KYTY_VB_IB_CACHE`,
  `KYTY_DYNAMIC_STATE_CHAIN`, `KYTY_WRITE_DATA_SPLIT`, `KYTY_FILL_BATCH`,
  `KYTY_THREADCOUNT_MERGE`, `KYTY_THREADCOUNT_CPU`, `KYTY_BVH8_WIDE_LOAD`,
  `KYTY_BVH8_FAST_SORT`, `KYTY_BVH8_FAST_STACK`, `KYTY_THREADCOUNT_BATCH`,
  `KYTY_THREADCOUNT_BATCH_TRUST_CHAIN`, `KYTY_CROSS_BUFFER_CACHE`, `KYTY_REFRESH_FAST`,
  `KYTY_SAMPLER_GROUP`, `KYTY_STAGE_RECORD_FAST`, `KYTY_CROSS_BUFFER_CACHE_V2`,
  `KYTY_VB_IB_CACHE_V2`, `KYTY_STATS_THROTTLE`, `KYTY_DEPTH_STENCIL_REUSE`,
  `KYTY_SAMPLE_DEPTH_CLEAN`, `KYTY_DEPTH_EPOCH_EXACT`, `KYTY_TRANSIT_INLINE`,
  `KYTY_SKIP_SAME_REGS`, `KYTY_REFRESH_ADOPT_FAST`, `KYTY_COMPUTE_FAST_PATH`,
  `KYTY_DETILE_DIRECT`, `KYTY_DESC_POOL_PREALLOC`, `KYTY_LATE_UPLOAD_JOIN`,
  `KYTY_REBIND_TIGHT`, `KYTY_IMAGE_REFRESH_NARROW`, `KYTY_GPU_READ_QUEUE`,
  `KYTY_CORE_KEEP_OTHERS`, `KYTY_SORT_PREFETCH`.
- **Switches desligados a `0` (6):** `KYTY_GLOBAL_BARRIER_LITE`, `KYTY_SHADER_BARRIER_NARROW`,
  `KYTY_UPLOAD_BATCH_NARROW`, `KYTY_FILL_BATCH_NARROW`, `KYTY_TILER_BARRIER_NARROW`,
  `KYTY_UPSCALER_BARRIER_NARROW`.
- **Switches de valor `2` (5):** `KYTY_PM4_FAST_REGS`, `KYTY_DRAW_LEAN`,
  `KYTY_COMPUTE_ADOPT_FAST`, `KYTY_BIND_PLAN`, `KYTY_GPU_MARK_SKIP`.

Rejeitados sempre:

- chaves que nao sejam `KYTY_*` — por exemplo `PATH`, `LD_PRELOAD`, `LD_LIBRARY_PATH`,
  `PYTHONPATH`, `VK_LAYER_PATH`, `VK_INSTANCE_LAYERS`, `COMSPEC`, `PATHEXT`, etc.;
- chaves `KYTY_*` fora da allowlist (incluindo `KYTY_DEBUG_SKIP_SHADERS`);
- variaveis de caminho geridas pelo launcher: `KYTY_SHADER_REPLACE`, `KYTY_FSR_DIR`,
  `KYTY_SHADER_MAP`, `KYTY_SHADER_MAP_ROOT`, `KYTY_DLSS_DIR` (o `jogar.ps1`/launcher fixa-as
  para os caminhos do pacote; um perfil nao as pode redirecionar).

Regras especificas de valores:

- `KYTY_PRO_SKIP_SHADERS`: apenas o par aprovado `939730bf775eaf46,4136896e866848ff` (em
  qualquer ordem; sem duplicados nem hashes extra). Com `--allow-experimental`, sao aceites
  listas de 1 a 32 hashes de 16 hex separados por virgula, sempre com aviso. O par aprovado e
  o unico skip de shaders seguro documentado no `jogar.ps1`/`docs/SHADER-AB.md`.
- `KYTY_DCE_PLAN_ROOTS_HASHES`: lista de 16-hex separados por virgula (max. 32).

**Modelo de seguranca**

- O perfil e **dados**: o helper nunca avalia/executa o conteudo, nunca corre comandos do
  perfil e nunca abre o jogo.
- `apply` e so leitura: exige `--dry-run` (imprime linhas `$env:...` e o comando `jogar.ps1`)
  ou `--print-env` (imprime linhas `CHAVE=VALOR` compativeis com o ficheiro `launcher-env.txt`
  do hook de teste do launcher `UFC6-Launcher.exe`, uma por linha). Nao existe `--write-env`
  nem escrita de ficheiros; se quiseres guardar a saida, redireciona-a tu proprio.
- `create` escreve apenas o ficheiro indicado em `--out` e recusa sobrescrever sem `--force`.
- Caminhos em `patch_files` tem de ser relativos e seguros (sem `..`, `\`, letra de drive ou
  `/` inicial) e sao verificados para nao saírem da raiz (`--root`).
- Nao incluas dados pessoais, dumps, chaves, firmware ou conteudo do jogo nos perfis.
- Um checksum SHA-256 prova integridade (o ficheiro e o que o perfil declara), **nao** prova
  confianca. Revê sempre o `env` e o patch de um perfil antes de o usar; nao ha assinaturas
  digitais nesta versao.

### 4. CLI

```bash
# Validar (estrutura, allowlist, hashes e conteudo do patch visual)
python tools/ufcprofile.py validate profiles/default-07.ufcprofile.json --check-files

# Validar com resumo JSON / permitir skip de shaders experimental (com aviso)
python tools/ufcprofile.py validate profiles/default-07.ufcprofile.json --check-files --json
python tools/ufcprofile.py validate my.ufcprofile.json --allow-experimental

# Criar um perfil a partir dos valores por defeito do jogar.ps1 para a qualidade escolhida
python tools/ufcprofile.py create --name my-07 --quality 0.7 --out profiles/my-07.ufcprofile.json \
  --author "my nick" --license MIT --created 2026-12-21

# Aplicar em seco: imprime $env:... e o comando exato do jogar.ps1 (nao escreve nada)
python tools/ufcprofile.py apply --profile profiles/default-07.ufcprofile.json --dry-run
python tools/ufcprofile.py apply --profile profiles/default-07.ufcprofile.json --dry-run \
  --game "D:\Jogos\PPSA23566-app0"

# Apenas as linhas compativeis com launcher-env.txt (KYTY_CHAVE=valor)
python tools/ufcprofile.py apply --profile profiles/default-07.ufcprofile.json --print-env

# Leaderboard a partir de resultados JSONL (Markdown por defeito; --json para JSON)
python tools/ufcprofile.py leaderboard --input results.jsonl
python tools/ufcprofile.py leaderboard --input results.jsonl --json
python tools/ufcprofile.py rank --results results.jsonl

# Teste sintetico incorporado
python tools/ufcprofile.py --selftest
```

Codigos de saida: `0` ok; `1` perfil/resultados invalidos; `2` erro de utilizacao, leitura ou
escrita.

#### Usar um perfil no launcher (`-Profile`)

O `jogar.ps1` e o `precarregar-cache.ps1` aceitam `-Profile <ficheiro>` (o `jogar.cmd` e o
`precarregar-cache.cmd` encaminham os argumentos). Com `-Profile`:

- o script valida primeiro com `python tools/ufcprofile.py validate <ficheiro> --check-files
  --root <pasta do pacote>`; se o `python` nao estiver disponivel ou o perfil for
  invalido/adulterado termina com erro claro (codigo 1);
- usa `render.quality` e `render.visual_patch` do perfil (o patch e verificado e passado em
  `--game-patch`; se um `visual_patch` personalizado faltar, usa o patch da qualidade);
- aplica os overrides de `env` da allowlist **depois** dos valores por defeito do script e
  volta a verificar que `KYTY_PRO_SKIP_SHADERS` e apenas o par aprovado e que
  `KYTY_DEBUG_SKIP_SHADERS` nao existe;
- `-DryRun` mostra o caminho do perfil, a qualidade, o patch e o numero de overrides `env`.

Regra de conflito: o perfil define a qualidade, por isso `-Profile` com `-Quality 0.5`, `0.8`,
`0.9` ou `1.0` e rejeitado (codigo 1). `-Quality 0.7` (valor por defeito, tambem passado por
wrappers como o `Iniciar-UFC6-AMD.cmd`) e aceite e o perfil prevalece. Sem `-Profile` o
comportamento e identico ao anterior.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File jogar.ps1 -Profile profiles\default-07.ufcprofile.json -DryRun
powershell -NoProfile -ExecutionPolicy Bypass -File jogar.ps1 -Profile profiles\fast-05.ufcprofile.json -Game "D:\Jogos\PPSA23566-app0"
powershell -NoProfile -ExecutionPolicy Bypass -File precarregar-cache.ps1 -Profile profiles\fast-05.ufcprofile.json -DryRun
```

**Limitacao importante do `apply` (honestidade):** o `tools/ufcprofile.py` nunca edita o
`jogar.ps1` e o `apply --dry-run`/`--print-env` continua a ser apenas leitura. O `jogar.ps1` e o
`precarregar-cache.ps1` so leem um perfil quando recebem `-Profile <ficheiro>` (validam-no via
`tools/ufcprofile.py validate --check-files` e aplicam os overrides depois dos valores por
defeito). Por isso:

- o `apply --dry-run` imprime as linhas de ambiente do perfil e o comando
  `powershell -NoProfile -ExecutionPolicy Bypass -File jogar.ps1 -Quality <q> -Game '<pasta>'`;
- se o perfil tiver valores diferentes dos do `jogar.ps1`, o proprio `apply` avisa (comentario
  `NOTE`) que o comando sugerido (sem `-Profile`) vai sobrescrever esses overrides; usa
  `jogar.ps1 -Profile <ficheiro>` (ou `--print-env` para o hook `launcher-env.txt` do launcher);
- os perfis `default-07` e `fast-05` coincidem exatamente com o `jogar.ps1` (75 chaves), logo
  nao ha conflito;
- variaveis de caminho (`VK_LAYER_PATH`, `KYTY_SHADER_REPLACE`, `KYTY_FSR_DIR`,
  `KYTY_SHADER_MAP`, `KYTY_SHADER_MAP_ROOT`) sao fixadas pelo launcher/`jogar.ps1` e nao
  entram no perfil.

O `apply` verifica por defeito os ficheiros de patch contra `--root` (por defeito, a raiz do
repositorio); `--no-verify-files` salta essa verificacao (com aviso implicito no teu uso).

### 5. Verificacao e checksums

- `validate FILE` valida o esquema, allowlist, regras de qualidade/patch e formato dos hashes;
  imprime o `profile_sha256` do proprio ficheiro.
- `validate FILE --check-files` (e `apply` por defeito) verifica:
  - cada entrada de `patch_files`: ficheiro existe sob `--root`, caminho nao escapa a raiz e
    SHA-256 coincide (erro se falhar);
  - o `render.visual_patch`: existe, tem JSON valido, `id` esperado (`PPSA23566`, aviso se
    diferente), o mod de render scale da qualidade esta presente/ativo e o valor `on`
    coincide (`0000003F`/`3333333F`/`CDCC4C3F`/`6666663F`/`0000803F`); nos patches oficiais a
    ausencia do mod e erro.
- Para partilhar um perfil, calcula o hash do ficheiro e divulga-o (por exemplo
  `Get-FileHash -Algorithm SHA256 profiles\default-07.ufcprofile.json` no PowerShell ou
  `sha256sum profiles/default-07.ufcprofile.json`). O `validate` tambem o mostra.
- Os hashes dos patches oficiais atuais estao em `KNOWN_PATCH_SHA256` no
  `tools/ufcprofile.py` e sao usados apenas quando o ficheiro nao existe sob a raiz ao criar
  um perfil. Se o patch oficial mudar numa release, recalcula com `create`/`validate
  --check-files` e atualiza o perfil.

### 6. Leaderboard (`leaderboard --input results.jsonl`)

Formato JSONL: um objeto JSON por linha (linhas vazias ignoradas). Esquema:

| Campo | Obrigatorio | Regras |
| --- | --- | --- |
| `schema` | nao | se presente, tem de ser `1` |
| `profile` | sim | nome de perfil valido (`[A-Za-z0-9][A-Za-z0-9._-]{0,63}`) |
| `median_fps` | sim | numero finito em `(0, 1000]` |
| `p95_ms` | nao / pode ser `null` | numero finito em `(0, 1000]` |
| `quality` | nao | `0.5`, `0.7`, `0.8`, `0.9` ou `1.0` |
| `gpu`, `driver`, `route`, `notes` | nao | texto; caminhos pessoais sao redigidos para `<user>` |
| `game_version` | nao | texto curto |

Exemplo:

```jsonl
{"schema":1,"profile":"fast-05","gpu":"RX 5700 XT","driver":"amdvlk","route":"tutorial","median_fps":61.0,"p95_ms":22.0}
{"schema":1,"profile":"default-07","gpu":"RX 5700 XT","driver":"amdvlk","route":"tutorial","median_fps":59.5,"p95_ms":19.0}
{"schema":1,"profile":"default-07","gpu":"RX 5700 XT","driver":"amdvlk","route":"tutorial","median_fps":58.5,"p95_ms":21.0}
```

Agregacao e ordenacao:

- agrupa por `profile`; `runs` = numero de linhas;
- `median_fps` = mediana dos `median_fps` das runs; `p95_ms` = mediana dos `p95_ms` das runs;
  `worst_p95_ms` = maximo dos `p95_ms`; runs sem `p95_ms` sao ignoradas nas colunas p95;
- ordena por `median_fps` decrescente, depois `p95_ms` crescente (sem p95 no fim), depois nome
  do perfil;
- saida Markdown por defeito; `--json` devolve `{schema, tool, rows, ranking, notes}`;
- campos desconhecidos, tipos errados, `NaN`/infinito, nomes de perfil invalidos ou ficheiro
  vazio dao erro (`exit 1`).

Cuidados: resultados so sao comparaveis com a mesma GPU, driver, rota, duracao, estado de
cache e versao do jogo. O leaderboard e um resumo grosseiro, nao uma garantia universal de fps.
O `gpu`/`driver`/`route`/`notes` sao limpos de caracteres de controlo e caminhos pessoais
substituidos por `<user>` antes de sair; revê as etiquetas antes de partilhar.

### 7. Testes locais

```bash
python tools/ufcprofile.py --selftest
```

O teste sintetico usa um diretorio temporario e cobre: allowlist (75 chaves, rejeicao de
`PATH`/`LD_PRELOAD`/chaves desconhecidas/variaveis de caminho), validacao de esquema,
qualidade/patch, hashes e conteudo do patch, `KYTY_PRO_SKIP_SHADERS` aprovado vs
`--allow-experimental`, `create`/recusa de sobrescrita, `apply --dry-run`/`--print-env` sem
escritas, aviso de overrides que o `jogar.ps1` sobrescreve, patch adulterado, leaderboard
(agregacao, desempates, redacao de caminhos, linhas invalidas). Nao lanca o jogo nem altera o
repositorio.

Os testes dos launchers (`python tools/test_launchers.py`, testes de runtime apenas em
Windows/PowerShell) cobrem `-Profile` valido em `-DryRun` (perfis 0.7 e 0.5, com caminho do
perfil/qualidade/patch/numero de overrides `env`), perfil em falta, perfil adulterado (chave
de ambiente insegura como `PATH`, skip de shaders fora do par aprovado, hash de patch errado)
e conflito `-Profile`/`-Quality`.

---

## English

### 1. What a `.ufcprofile.json` is

A community profile is a **data-only JSON file** (never code) describing a reproducible
configuration for UFC 6 on KytyPS5 (AMD RDNA1, game `01.004.000`):

- metadata (name, optional author, description, target GPU, game version, date, license);
- render quality (`0.5`, `0.7`, `0.8`, `0.9` or `1.0`) and the matching visual patch;
- environment overrides restricted to a **safe allowlist** of `KYTY_*` keys;
- expected SHA-256 hashes of patch files (`patch_files`, optional but recommended).

Samples in this repository:

- `profiles/default-07.ufcprofile.json` — matches the current 0.7 profile in `jogar.ps1`
  (`ufc6-visual-01.004.json`).
- `profiles/fast-05.ufcprofile.json` — matches the 0.5 preset in `jogar.ps1`
  (`ufc6-visual-01.004.performance.json`).
- `profiles/quality-09.ufcprofile.json` — experimental 0.9 preset (`ufc6-visual-01.004.quality09.json`).
- `profiles/quality-10.ufcprofile.json` — experimental 1.0 native preset (`ufc6-visual-01.004.quality10.json`).

The experimental `0.8` preset (`ufc6-visual-01.004.quality08.json`) can be generated with
`create --quality 0.8`; the 0.9/1.0 presets with `create --quality 0.9|1.0`.

### 2. `ufcprofile/v1` schema

The JSON example in section 2 above applies. Field rules:

| Field | Required | Rules |
| --- | --- | --- |
| `schema` | yes | exactly `"ufcprofile/v1"` |
| `metadata.name` | yes | `[A-Za-z0-9][A-Za-z0-9._-]{0,63}` |
| `metadata.author` | no | text up to 80 characters, no personal paths |
| `metadata.description` | yes | text up to 500 characters |
| `metadata.target_gpu` | yes | text up to 120 characters; warning if it does not mention `RDNA1` |
| `metadata.game_version` | yes | exactly `"01.004.000"` |
| `metadata.created` | yes | valid `YYYY-MM-DD` date |
| `metadata.license` | yes | text up to 64 characters (e.g. `GPL-2.0-or-later` or `MIT`) |
| `render.quality` | yes | number `0.5`, `0.7`, `0.8`, `0.9` or `1.0` |
| `render.visual_patch` | yes | plain `.json` filename (no folders, drive, `\` or `..`) |
| `env` | no (empty object) | safe allowlist keys; string values |
| `patch_files` | no (empty object) | safe relative path -> SHA-256 (64 hex) |

Unknown keys at any level are rejected, as are duplicate JSON keys. All text is checked for
control characters and personal paths (`C:\Users\...`, `/home/...`, `/Users/...`).

#### Quality and visual patch

| Quality | Expected visual patch | Mod / `on` value checked |
| --- | --- | --- |
| `0.5` | `ufc6-visual-01.004.performance.json` | `Render scale constant 0.5 (performance)` / `0000003F` |
| `0.7` | `ufc6-visual-01.004.json` | `Render scale constant 0.7` / `3333333F` |
| `0.8` | `ufc6-visual-01.004.quality08.json` | `Render scale constant 0.8 (original value)` / `CDCC4C3F` (may be disabled, as in `jogar.ps1`) |
| `0.9` | `ufc6-visual-01.004.quality09.json` | `Render scale constant 0.9 (experimental)` / `6666663F` (must be enabled) |
| `1.0` | `ufc6-visual-01.004.quality10.json` | `Render scale constant 1.0 (native 1080p)` / `0000803F` (must be enabled) |

- The five shipped names must match the selected quality (a `0.7` profile pointing at the
  `performance` patch is rejected).
- A custom `visual_patch` is accepted if it is a plain `.json` filename and is listed in
  `patch_files` with its expected SHA-256.
- Note: with `-Profile <file>`, `jogar.ps1`/`precarregar-cache.ps1` use the profile's quality
  and `visual_patch` (checked by `validate --check-files`); without `-Profile` they pick the
  patch only from `-Quality` (0.5/0.7/0.8/0.9/1.0). A custom `visual_patch` is only used via `-Profile`
  when listed in `patch_files` with the expected SHA-256.

### 3. Environment allowlist and security model

`env` may only contain keys from the **allowlist** (all `KYTY_*`), derived from the tuning block
in `jogar.ps1`. Values are strings of 1-128 characters matching `[A-Za-z0-9_,.-]+` (no spaces,
quotes, `$`, `;`, pipes, backticks or newlines) and containing no personal paths. Empty values
are rejected (omit the key to keep the default). Maximum 128 keys.

Allowed keys (75):

- **Base (14):** `KYTY_TRINITY_MODE`, `KYTY_PORTABILITY_TIER`, `KYTY_PORTABILITY_FORCE`,
  `KYTY_DCE_PLAN_ROOTS`, `KYTY_DCE_PLAN_ROOTS_HASHES`, `KYTY_VIDEO_OUT_FHD`,
  `KYTY_BDA_ZERO_PAGE`, `KYTY_PRO_SKIP_SHADERS`, `KYTY_SUBMIT_MIN_INTERVAL_US`,
  `KYTY_UNMAP_DRAIN_NEEDED`, `KYTY_SHADOW_INTERVAL`, `KYTY_GC_DIRTY_INTERVAL`,
  `KYTY_FSR_VERSION`, `KYTY_FSR_SHARPNESS`.
- **Switches set to `1` (50):** `KYTY_READBACK_QUEUE`, `KYTY_UNMAP_SKIP_DRAIN`,
  `KYTY_STAGING_DEVICE`, `KYTY_COMPUTE_CHAIN`, `KYTY_CHAIN_IMAGE_SKIP`,
  `KYTY_SAMPLE_GENERAL`, `KYTY_INDIRECT_IN_CHAIN`, `KYTY_LATER_ACCESS`,
  `KYTY_GPU_WRITE_RANGES`, `KYTY_DEFER_DIRTY_READS`, `KYTY_GPU_DIRTY_TRACK`,
  `KYTY_LABEL_JOIN_UPLOADS`, `KYTY_INDIRECT_THREADS_GPU`, `KYTY_WRITE_DATA_BACKED`,
  `KYTY_UNIFORM_BUFFERS`, `KYTY_WAVE64_PROJECTION`, `KYTY_HALF_UNIFORM`, `KYTY_VB_IB_CACHE`,
  `KYTY_DYNAMIC_STATE_CHAIN`, `KYTY_WRITE_DATA_SPLIT`, `KYTY_FILL_BATCH`,
  `KYTY_THREADCOUNT_MERGE`, `KYTY_THREADCOUNT_CPU`, `KYTY_BVH8_WIDE_LOAD`,
  `KYTY_BVH8_FAST_SORT`, `KYTY_BVH8_FAST_STACK`, `KYTY_THREADCOUNT_BATCH`,
  `KYTY_THREADCOUNT_BATCH_TRUST_CHAIN`, `KYTY_CROSS_BUFFER_CACHE`, `KYTY_REFRESH_FAST`,
  `KYTY_SAMPLER_GROUP`, `KYTY_STAGE_RECORD_FAST`, `KYTY_CROSS_BUFFER_CACHE_V2`,
  `KYTY_VB_IB_CACHE_V2`, `KYTY_STATS_THROTTLE`, `KYTY_DEPTH_STENCIL_REUSE`,
  `KYTY_SAMPLE_DEPTH_CLEAN`, `KYTY_DEPTH_EPOCH_EXACT`, `KYTY_TRANSIT_INLINE`,
  `KYTY_SKIP_SAME_REGS`, `KYTY_REFRESH_ADOPT_FAST`, `KYTY_COMPUTE_FAST_PATH`,
  `KYTY_DETILE_DIRECT`, `KYTY_DESC_POOL_PREALLOC`, `KYTY_LATE_UPLOAD_JOIN`,
  `KYTY_REBIND_TIGHT`, `KYTY_IMAGE_REFRESH_NARROW`, `KYTY_GPU_READ_QUEUE`,
  `KYTY_CORE_KEEP_OTHERS`, `KYTY_SORT_PREFETCH`.
- **Switches set to `0` (6):** `KYTY_GLOBAL_BARRIER_LITE`, `KYTY_SHADER_BARRIER_NARROW`,
  `KYTY_UPLOAD_BATCH_NARROW`, `KYTY_FILL_BATCH_NARROW`, `KYTY_TILER_BARRIER_NARROW`,
  `KYTY_UPSCALER_BARRIER_NARROW`.
- **Switches set to `2` (5):** `KYTY_PM4_FAST_REGS`, `KYTY_DRAW_LEAN`,
  `KYTY_COMPUTE_ADOPT_FAST`, `KYTY_BIND_PLAN`, `KYTY_GPU_MARK_SKIP`.

Always rejected:

- non-`KYTY_*` keys such as `PATH`, `LD_PRELOAD`, `LD_LIBRARY_PATH`, `PYTHONPATH`,
  `VK_LAYER_PATH`, `VK_INSTANCE_LAYERS`, `COMSPEC`, `PATHEXT`, etc.;
- `KYTY_*` keys outside the allowlist (including `KYTY_DEBUG_SKIP_SHADERS`);
- launcher-managed path variables: `KYTY_SHADER_REPLACE`, `KYTY_FSR_DIR`, `KYTY_SHADER_MAP`,
  `KYTY_SHADER_MAP_ROOT`, `KYTY_DLSS_DIR` (`jogar.ps1`/the launcher fixes these to package
  paths; profiles cannot redirect them).

Specific value rules:

- `KYTY_PRO_SKIP_SHADERS`: only the approved pair `939730bf775eaf46,4136896e866848ff` (either
  order; no duplicates or extra hashes). With `--allow-experimental`, comma-separated lists of
  1-32 16-hex hashes are accepted with a warning. The approved pair is the only safe shader
  skip documented by `jogar.ps1` / `docs/SHADER-AB.md`.
- `KYTY_DCE_PLAN_ROOTS_HASHES`: comma-separated 16-hex shader hashes (max 32).

**Security model**

- Profiles are **data**: the helper never evaluates/executes profile content, never runs
  profile commands and never launches the game.
- `apply` is read-only: it requires `--dry-run` (prints `$env:...` lines and the `jogar.ps1`
  command) or `--print-env` (prints `KEY=VALUE` lines compatible with the `launcher-env.txt`
  test hook of `UFC6-Launcher.exe`, one per line). There is no `--write-env` and no file
  writing; if you want to save the output, redirect it yourself.
- `create` writes only the file given by `--out` and refuses to overwrite without `--force`.
- `patch_files` paths must be relative and safe (no `..`, `\`, drive letter or leading `/`)
  and are checked so they cannot escape the root (`--root`).
- Do not put personal data, dumps, keys, firmware or game content in profiles.
- A SHA-256 checksum proves integrity (the file is what the profile claims), **not** trust.
  Always review a profile's `env` and patch before using it; there are no digital signatures
  in this version.

### 4. CLI

```bash
# Validate (structure, allowlist, patch hashes and patch content)
python tools/ufcprofile.py validate profiles/default-07.ufcprofile.json --check-files
python tools/ufcprofile.py validate profiles/default-07.ufcprofile.json --check-files --json
python tools/ufcprofile.py validate my.ufcprofile.json --allow-experimental

# Create a profile from the jogar.ps1 defaults for the selected quality
python tools/ufcprofile.py create --name my-07 --quality 0.7 --out profiles/my-07.ufcprofile.json \
  --author "my nick" --license MIT --created 2026-12-21

# Read-only apply: prints $env:... lines and the exact jogar.ps1 command (writes nothing)
python tools/ufcprofile.py apply --profile profiles/default-07.ufcprofile.json --dry-run
python tools/ufcprofile.py apply --profile profiles/default-07.ufcprofile.json --dry-run \
  --game "D:\Jogos\PPSA23566-app0"

# launcher-env.txt-compatible lines only (KYTY_KEY=value)
python tools/ufcprofile.py apply --profile profiles/default-07.ufcprofile.json --print-env

# Leaderboard from JSONL results (Markdown by default; --json for JSON)
python tools/ufcprofile.py leaderboard --input results.jsonl
python tools/ufcprofile.py leaderboard --input results.jsonl --json
python tools/ufcprofile.py rank --results results.jsonl

# Built-in synthetic self-test
python tools/ufcprofile.py --selftest
```

Exit codes: `0` ok; `1` invalid profile or results; `2` usage, read or write error.

#### Using a profile in the launcher (`-Profile`)

`jogar.ps1` and `precarregar-cache.ps1` accept `-Profile <file>` (`jogar.cmd` and
`precarregar-cache.cmd` forward arguments). With `-Profile`:

- the script first validates with `python tools/ufcprofile.py validate <file> --check-files
  --root <package folder>`; if `python` is unavailable or the profile is invalid/tampered it
  stops with a clear error (exit code 1);
- it uses the profile's `render.quality` and `render.visual_patch` (the patch is verified and
  passed as `--game-patch`; if a custom `visual_patch` is missing it falls back to the quality
  patch);
- it applies the allowlisted `env` overrides **after** the script defaults and re-checks that
  `KYTY_PRO_SKIP_SHADERS` is only the approved pair and `KYTY_DEBUG_SKIP_SHADERS` is absent;
- `-DryRun` shows the profile path, quality, patch and number of `env` overrides.

Conflict rule: the profile sets the quality, so `-Profile` combined with `-Quality 0.5`, `0.8`,
`0.9` or `1.0` is rejected (exit code 1). `-Quality 0.7` (the default, also passed by wrappers
such as `Iniciar-UFC6-AMD.cmd`) is accepted and the profile wins. Without `-Profile` behaviour
is unchanged.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File jogar.ps1 -Profile profiles\default-07.ufcprofile.json -DryRun
powershell -NoProfile -ExecutionPolicy Bypass -File jogar.ps1 -Profile profiles\fast-05.ufcprofile.json -Game "D:\Games\PPSA23566-app0"
powershell -NoProfile -ExecutionPolicy Bypass -File precarregar-cache.ps1 -Profile profiles\fast-05.ufcprofile.json -DryRun
```

**Important `apply` limitation (honesty):** `tools/ufcprofile.py` never edits `jogar.ps1` and
`apply --dry-run`/`--print-env` remain read-only. `jogar.ps1` and `precarregar-cache.ps1` only
read a profile when given `-Profile <file>` (they validate it via
`tools/ufcprofile.py validate --check-files` and apply overrides after the defaults). Therefore:

- `apply --dry-run` prints the profile env lines and the
  `powershell -NoProfile -ExecutionPolicy Bypass -File jogar.ps1 -Quality <q> -Game '<folder>'`
  command;
- if a profile contains values that differ from `jogar.ps1`, `apply` prints a `NOTE` comment
  saying the suggested command (without `-Profile`) will overwrite those overrides; use
  `jogar.ps1 -Profile <file>` (or `--print-env` for the launcher's `launcher-env.txt` hook);
- `default-07` and `fast-05` match `jogar.ps1` exactly (75 keys), so there is no conflict;
- path variables (`VK_LAYER_PATH`, `KYTY_SHADER_REPLACE`, `KYTY_FSR_DIR`, `KYTY_SHADER_MAP`,
  `KYTY_SHADER_MAP_ROOT`) are fixed by the launcher/`jogar.ps1` and are not part of profiles.

`apply` verifies patch files against `--root` (default: repository root) unless
`--no-verify-files` is passed.

### 5. Verification and checksums

- `validate FILE` checks schema, allowlist, quality/patch rules and hash formats, and prints
  the file's `profile_sha256`.
- `validate FILE --check-files` (and `apply` by default) verifies:
  - every `patch_files` entry: file exists under `--root`, the path does not escape the root,
    and the SHA-256 matches (error on mismatch);
  - `render.visual_patch`: exists, valid JSON, expected `id` (`PPSA23566`, warning otherwise),
    the render-scale mod for the quality is present/enabled and its `on` value matches
    (`0000003F`/`3333333F`/`CDCC4C3F`/`6666663F`/`0000803F`); for shipped patches a missing mod
    is an error.
- When sharing a profile, compute and publish the file hash (e.g.
  `Get-FileHash -Algorithm SHA256 profiles\default-07.ufcprofile.json` in PowerShell or
  `sha256sum profiles/default-07.ufcprofile.json`). `validate` also prints it.
- Current shipped patch hashes live in `KNOWN_PATCH_SHA256` in `tools/ufcprofile.py` and are
  only used when the patch file is absent under the root during `create`. If a shipped patch
  changes in a release, recompute with `create`/`validate --check-files` and refresh the
  profile. Current values (2026-12-23, all presets with DOF restored):
  `ufc6-visual-01.004.json` `7e32cb9094d5baa79d943cc7128c3af3c3187492b966e16ce77d295933c98685`,
  `ufc6-visual-01.004.performance.json` `899f493dfc5dc192875dd783fafbc9c85854f4a7a44f56d22587163655a5dbd2`,
  `ufc6-visual-01.004.quality08.json` `a4cf714ca54616c9370d2f5900a41ad076c84cc06e06271fedc915ebb0c2484a`,
  `ufc6-visual-01.004.quality09.json` `ec65b311aad3322da4588c83a1376fdf09da19f1a1fd19f3c14f1b95f32c372a`,
  `ufc6-visual-01.004.quality10.json` `f69542507081ddd47dfe88d31b588e92c0349578c81146419aa42477454d2a2e`.

### 6. Leaderboard (`leaderboard --input results.jsonl`)

JSONL format: one JSON object per line (blank lines ignored). Schema:

| Field | Required | Rules |
| --- | --- | --- |
| `schema` | no | if present, must be `1` |
| `profile` | yes | valid profile name (`[A-Za-z0-9][A-Za-z0-9._-]{0,63}`) |
| `median_fps` | yes | finite number in `(0, 1000]` |
| `p95_ms` | no / may be `null` | finite number in `(0, 1000]` |
| `quality` | no | `0.5`, `0.7`, `0.8`, `0.9` or `1.0` |
| `gpu`, `driver`, `route`, `notes` | no | text; personal paths are redacted to `<user>` |
| `game_version` | no | short text |

Aggregation and ordering:

- groups by `profile`; `runs` = number of rows;
- `median_fps` = median of run `median_fps`; `p95_ms` = median of run `p95_ms`;
  `worst_p95_ms` = max run `p95_ms`; runs without `p95_ms` are ignored for p95 columns;
- sorts by `median_fps` descending, then `p95_ms` ascending (missing p95 last), then profile
  name;
- Markdown output by default; `--json` returns `{schema, tool, rows, ranking, notes}`;
- unknown fields, wrong types, `NaN`/infinity, invalid profile names or an empty file fail
  (`exit 1`).

Caveats: results are only comparable with the same GPU, driver, route, duration, cache state
and game version. The leaderboard is a coarse summary, not a universal fps guarantee.
`gpu`/`driver`/`route`/`notes` are stripped of control characters and personal paths are
replaced with `<user>` before output; review labels before sharing.

### 7. Local tests

```bash
python tools/ufcprofile.py --selftest
```

The synthetic self-test uses a temporary directory and covers: the allowlist (75 keys,
rejecting `PATH`/`LD_PRELOAD`/unknown keys/path variables), schema and quality/patch
validation, patch hashes and content, approved vs `--allow-experimental`
`KYTY_PRO_SKIP_SHADERS`, `create`/overwrite refusal, `apply --dry-run`/`--print-env` without
writes, the warning for overrides that `jogar.ps1` overwrites, tampered patches, and the
leaderboard (aggregation, tie-breaks, path redaction, invalid lines). It never launches the
game or modifies the repository.

The launcher tests (`python tools/test_launchers.py`, runtime tests on Windows/PowerShell
only) cover a valid `-Profile` in `-DryRun` (0.7 and 0.5 profiles, showing profile path,
quality, patch and env override count), missing profile file, tampered profile (unsafe env
key such as `PATH`, shader skip outside the approved pair, wrong patch hash) and the
`-Profile`/`-Quality` conflict.
