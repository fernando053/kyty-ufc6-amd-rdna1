# Benchmark score card and visual regression / Cartao de benchmark e regressao visual

Optional helper tools added alongside `tools/bench.py` and `tools/game_smoke.ps1`:

- **`tools/bench_card.py`** — turns a Kyty `drain-stats` log into a shareable Markdown / HTML / JSON
  (and optional PNG) benchmark card. Standard library only; PNG uses Pillow when installed.
- **`tools/visual_regression.py`** — compares two same-size screenshots with pixel statistics
  (mean absolute difference, changed-pixel ratio) and offers a **heuristic** bright
  low-saturation region check. Requires Pillow (`python -m pip install pillow`).

Neither tool launches the game, edits other repository files or embeds game content. Built-in
self-tests use synthetic logs/images.

---

## Portugues

### 1. `tools/bench_card.py` — cartao de benchmark partilhavel

O que faz:

- Le as linhas `drain-stats:` e a linha `frame-times` seguinte, com a mesma logica de regex do
  `tools/bench.py` (o codigo foi duplicado de proposito; nao importa nem altera o `bench.py`).
- Considera **intervalos hot** os intervalos com `fps >= 30`, excluindo boot/loading com fps baixo.
  Se nenhum intervalo chegar a 30 fps, usa todos e marca `hot_fallback_all: true`.
- Calcula, sobre os intervalos hot: fps (mediana, media, min, max), p50/p95 (mediana entre
  intervalos e pior intervalo), `gpu-busy`/`gpu-gap` medianos, `game-time<=` (mediana/min),
  percentagem de frames `>= 25 ms` e a soma da duracao dos intervalos hot.
- **Nao classifica cenas** (menu/intro/luta): o log nao tem etiquetas de cena e as fronteiras variam
  com a rota. O cartao diz isso explicitamente; os numeros sao agregados dos intervalos hot.
- Atribui um **tier deterministico e grosseiro** (S/A/B/C/D) a partir da mediana de fps e do pior
  p95 de intervalo. E uma orientacao para um alvo de 60 fps, nao uma garantia universal de
  jogabilidade.
- Nao inclui caminhos, linhas do log nem conteudo do jogo. As etiquetas `--gpu`/`--driver` sao
  fornecidas por ti; caminhos de perfil em etiquetas sao redigidos para `<user>`.

Utilizacao:

```bash
# Markdown no stdout (sem escrever ficheiros)
python tools/bench_card.py _Logs/jogar_YYYYMMDD_HHMMSS.log --gpu "RX 5700 XT" --driver "amdvlk 26.12.1"

# Escreve card.md, card.html, card.json e card.png (PNG se Pillow estiver instalado)
python tools/bench_card.py _Logs/jogar_YYYYMMDD_HHMMSS.log --gpu "RX 5700 XT" --driver "amdvlk 26.12.1" --out-prefix <temp>\card

# Apenas uma linha compacta de score; nao escreve ficheiros (ignora --out-prefix)
python tools/bench_card.py _Logs/jogar_YYYYMMDD_HHMMSS.log --gpu "RX 5700 XT" --score-only

# Teste sintetico incorporado
python tools/bench_card.py --selftest
```

Saidas:

- **stdout**: cartao Markdown (tabela + notas).
- **`--out-prefix PATH`**: `PATH.md`, `PATH.html` (autocontido, sem JS/recursos externos),
  `PATH.json` e `PATH.png` (1200x630) se Pillow existir. Sem Pillow, escreve MD/HTML/JSON e avisa
  que o PNG foi saltado.
- **`--score-only`**: uma linha, por exemplo
  `RX 5700 XT / amdvlk 26.12.1 | TIER A (Good) | median 50.0 fps | max 60.0 fps | worst p95 30 ms | hot intervals 3/5`.
- Codigos de saida: `0` ok; `1` log sem intervalos `drain-stats`; `2` erro de utilizacao/leitura.

Regras do tier (fixas):

| Tier | Label | Mediana fps (hot) | Pior p95 de intervalo |
|---|---|---|---|
| S | Excellent | >= 58 | <= 22 ms |
| A | Good | >= 48 | <= 33 ms |
| B | Fair | >= 35 | <= 50 ms |
| C | Limited | >= 25 | sem limite de p95 |
| D | Low | < 25 | sem limite de p95 |

Se o log nao tiver linhas `frame-times`, os campos p50/p95 ficam `null` e o tier usa apenas a
mediana de fps (o JSON indica `p95_rule_applied: false`).

Limites (honestidade):

- "Hot" exclui boot/loading, mas nao separa menu/intro/luta; rotas e duracoes diferentes nao sao
  comparaveis diretamente.
- A janela e de ~10 s por intervalo; carga do host, cache frio/quente, vsync e mudancas de ecra
  alteram os numeros em varios fps.
- Medianas escondem picos; o pior p95 de intervalo ajuda, mas continua a ser uma estatistica por
  intervalo.

### 2. `tools/visual_regression.py` — regressao visual e checagem heuristica

Requer Pillow: `python -m pip install pillow`. Se faltar, o script termina com uma mensagem clara
(`exit 2`) e nao tenta instalar nada. O `bench_card.py` nao precisa de Pillow.

**Modo comparacao** (`--baseline` + `--candidate`):

```bash
python tools/visual_regression.py --baseline A.png --candidate B.png
python tools/visual_regression.py --baseline A.png --candidate B.png --threshold 0.08 --json
python tools/visual_regression.py --baseline A.png --candidate B.png --threshold 0.05 --pixel-delta 32
```

Mede:

- `mean_abs_diff` (0-255) e `mean_abs_diff_normalized` (0-1): media da diferenca absoluta por canal RGB.
- `changed_pixels` / `changed_pixel_ratio`: fracao de pixeis cujo maior delta de canal RGB excede
  `--pixel-delta` (por defeito 24 de 255).
- `passed`: `changed_pixel_ratio <= --threshold` **e** `mean_abs_diff_normalized <= --threshold`
  (`--threshold` por defeito `0.08`).
- As imagens tem de ter o mesmo tamanho (senao `exit 2`); capturas RGBA/LA sao achatadas sobre preto.
- Codigos de saida: `0` pass, `1` regression, `2` erro. `--json` imprime so JSON.

Isto e **estatistica de pixeis**: detecta mudancas amplas ou localizadas, mas nao julga se a mudanca
e aceitavel e nao deteta motion/flicker/geometria. Captura as duas imagens na mesma resolucao,
qualidade e momento da cena.

**Modo heuristico** (`--hair-check IMG`):

```bash
python tools/visual_regression.py --hair-check <temp>\smoke\shots\shot_045s.png
python tools/visual_regression.py --hair-check <temp>\smoke\shots\shot_045s.png --json
python tools/visual_regression.py --hair-check IMG --hair-crop "0.2,0.05,0.8,0.6" \
  --hair-brightness 200 --hair-saturation 32 --hair-threshold 0.18 --hair-whole-threshold 0.50
```

- **Heuristica, nao detecao de cara/cabeca/cabelo e nao e definitiva.** Mede a razao de pixeis
  "claros e pouco saturados": `min(R,G,B) >= --hair-brightness` (200) e
  `max(R,G,B) - min(R,G,B) <= --hair-saturation` (32).
- Calcula essa razao na **frame inteira** e numa **crop central-superior** (`--hair-crop`, por
  defeito `0.25,0.05,0.75,0.55` = fracoes normalizadas left,top,right,bottom).
- `flagged: true` se a razao da crop > `--hair-threshold` (0.18) **ou** a razao da frame inteira >
  `--hair-whole-threshold` (0.50). Codigos de saida: `0` sem flag, `1` flag para revisao, `2` erro.
- Pode dar falsos positivos (uniformes claros, UI, luzes, fundos brancos/cinzentos) e falsos
  negativos (cabelo/cinza em zonas escuras). Confirma sempre a imagem manualmente. O JSON inclui
  `"definitive": false` e notas.

### 3. Integracao com `tools/game_smoke.ps1` (capturas PrintWindow temporarias)

O `tools/game_smoke.ps1` corre em dry-run por defeito e so faz capturas com `-RunGame -Game <pasta-eboot>`.
As capturas PrintWindow e o log ficam em `-ArtifactsDir` (por defeito `%TEMP%\ufc6-game-smoke_<stamp>`):

- `shots\shot_020s.png`, `shots\shot_045s.png` (controlado por `-ScreenshotSeconds`; por defeito 20,45)
- `jogar.log` (copia do log `_Logs\jogar_*.log`)

Exemplo (PowerShell; `<game-folder>` contem `eboot.bin`, `<temp>` fora do repo):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\game_smoke.ps1 `
  -RunGame -Game <game-folder> -Quality 0.7 -DurationSeconds 60 `
  -ArtifactsDir <temp>\smoke -ScreenshotSeconds 20,45

python tools\bench_card.py <temp>\smoke\jogar.log --gpu "RX 5700 XT" --driver "amdvlk 26.12.1" --out-prefix <temp>\card
python tools\visual_regression.py --baseline <temp>\baseline\shot_045s.png --candidate <temp>\smoke\shots\shot_045s.png --threshold 0.08
python tools\visual_regression.py --hair-check <temp>\smoke\shots\shot_045s.png --json
```

- Para o baseline, guarda uma captura aprovada da **mesma cena/resolucao/qualidade** (por exemplo
  `shot_045s.png` de uma execucao anterior) em `<temp>\baseline\` e compara a candidata com ela.
  Tempos diferentes (20s vs 45s) ou cenas diferentes nao sao comparaveis: usa o mesmo
  `-ScreenshotSeconds`, a mesma rota e o mesmo `-Quality`.
- PrintWindow pode devolver preto/cinza se a janela estiver minimizada/ocluida ou em transicao.
  Verifica visualmente antes de confiar no diff (preto vs preto da "pass").
- O `game_smoke.ps1` continua a correr o `tools/bench.py` e a verificar linhas Error/Fatal; o
  `bench_card.py` e complementar e nao substitui o smoke.

### 4. Como partilhar o cartao (Reddit / Discord) e privacidade

- Anexa `card.png` (1200x630) ou cola o Markdown/HTML. O cartao nao tem imagens do jogo, caminhos
  nem linhas de log.
- Inclui sempre contexto: GPU, driver, `-Quality` (0.5/0.7/0.8/0.9/1.0), rota/duracao, cache frio/quente e a
  nota de que o tier e grosseiro e que os intervalos hot excluem boot/loading.
- Exemplo para Reddit/Discord:
  > RX 5700 XT / amdvlk 26.12.1, quality 0.7, 60s route. Hot intervals (>= 30 fps): median 52.3 fps,
  > worst p95 28 ms, gpu-busy 15.4 ms/frame. Tier: A (coarse 60 fps-target heuristic; no scene
  > classification). Card attached.
- Respeita as regras de cada comunidade: sem dumps, chaves ou firmware; "own dump"; nao apresentes
  fps como garantia para outras GPUs nem como resultado universal.
- Privacidade: MD/HTML/JSON/PNG nao incluem o caminho do log, nome de utilizador, linhas do log nem
  conteudo do jogo. As etiquetas `--gpu`/`--driver` sao incluidas como as escreves (caminhos
  `C:\Users\<user>` sao substituidos por `<user>`); revê-as antes de partilhar. O JSON do
  `visual_regression.py` tambem nao inclui caminhos, so dimensoes e estatisticas.
- Se partilhares o log bruto ou um ZIP de diagnostico, revê primeiro: pode conter caminhos locais,
  nomes de utilizador e configuracao da maquina. O cartao existe para evitar esse risco.

### 5. Testes locais

```bash
python tools/bench_card.py --selftest
python -m pip install pillow   # necessario para visual_regression.py
python tools/visual_regression.py --selftest
```

- `bench_card.py --selftest`: log sintetico; verifica parsing, fallback abaixo de 30 fps, regras de
  tier, redacao de caminhos/escape HTML, escrita de MD/HTML/JSON, PNG quando Pillow existe,
  `--score-only` e ausencia de caminhos temporarios nos outputs. Tambem passa sem Pillow
  (`python -S tools/bench_card.py --selftest`).
- `visual_regression.py --selftest`: imagens sinteticas; verifica comparacao (igual, mudanca
  pequena, regressao, dimensoes diferentes, `pixel_delta` vs `mean_abs_diff`) e heuristica clara
  (escura, saturada, mancha branca na crop, thresholds/crop).
- Nenhum teste lanca o jogo, precisa de dump ou altera o repo.

---

## English

### 1. `tools/bench_card.py` — shareable benchmark score card

What it does:

- Reads `drain-stats:` lines and the following `frame-times` line using the same regex logic as
  `tools/bench.py` (duplicated on purpose; it does not import or modify `bench.py`).
- Treats intervals with `fps >= 30` as **hot intervals**, excluding low-fps boot/loading stalls.
  If no interval reaches 30 fps, it uses all intervals and sets `hot_fallback_all: true`.
- Computes over hot intervals: fps (median, mean, min, max), p50/p95 (median across intervals and
  worst interval), median `gpu-busy`/`gpu-gap`, `game-time<=` (median/min), `>= 25 ms` slow-frame
  percentage, and the summed duration of hot intervals.
- **Does not classify scenes** (menu/intro/fight): the log has no scene labels and boundaries vary
  with the route. The card says so explicitly; numbers are aggregated over hot intervals.
- Assigns a **coarse deterministic tier** (S/A/B/C/D) from median fps and worst-interval p95. It is
  60 fps-target guidance, not a universal playability guarantee.
- Embeds no file paths, raw log lines or game content. `--gpu`/`--driver` labels are user supplied;
  profile paths inside labels are redacted to `<user>`.

Usage:

```bash
# Markdown on stdout (writes no files)
python tools/bench_card.py _Logs/jogar_YYYYMMDD_HHMMSS.log --gpu "RX 5700 XT" --driver "amdvlk 26.12.1"

# Writes card.md, card.html, card.json and card.png (PNG only if Pillow is installed)
python tools/bench_card.py _Logs/jogar_YYYYMMDD_HHMMSS.log --gpu "RX 5700 XT" --driver "amdvlk 26.12.1" --out-prefix <temp>\card

# One compact score line only; writes no files (ignores --out-prefix)
python tools/bench_card.py _Logs/jogar_YYYYMMDD_HHMMSS.log --gpu "RX 5700 XT" --score-only

# Built-in synthetic self-test
python tools/bench_card.py --selftest
```

Outputs:

- **stdout**: Markdown card (table + notes).
- **`--out-prefix PATH`**: `PATH.md`, `PATH.html` (self-contained, no JS/external assets),
  `PATH.json`, plus `PATH.png` (1200x630) if Pillow is available. Without Pillow it still writes
  MD/HTML/JSON and notes that the PNG was skipped.
- **`--score-only`**: one line, e.g.
  `RX 5700 XT / amdvlk 26.12.1 | TIER A (Good) | median 50.0 fps | max 60.0 fps | worst p95 30 ms | hot intervals 3/5`.
- Exit codes: `0` ok; `1` no `drain-stats` intervals found; `2` usage/read error.

Fixed tier rules:

| Tier | Label | Median hot fps | Worst interval p95 |
|---|---|---|---|
| S | Excellent | >= 58 | <= 22 ms |
| A | Good | >= 48 | <= 33 ms |
| B | Fair | >= 35 | <= 50 ms |
| C | Limited | >= 25 | no p95 limit |
| D | Low | < 25 | no p95 limit |

If the log has no `frame-times` lines, p50/p95 fields are `null` and the tier uses median fps only
(JSON reports `p95_rule_applied: false`).

Limits (honesty):

- "Hot" excludes boot/loading but does not separate menu/intro/fight; different routes or durations
  are not directly comparable.
- Each interval is ~10 s; host load, cold/warm cache, vsync and display changes can shift results by
  several fps.
- Medians hide spikes; worst-interval p95 helps but is still a per-interval statistic.

### 2. `tools/visual_regression.py` — visual regression and heuristic check

Requires Pillow: `python -m pip install pillow`. If it is missing, the script exits with a clear
message (`exit 2`) and does not try to install anything. `bench_card.py` does not need Pillow.

**Compare mode** (`--baseline` + `--candidate`):

```bash
python tools/visual_regression.py --baseline A.png --candidate B.png
python tools/visual_regression.py --baseline A.png --candidate B.png --threshold 0.08 --json
python tools/visual_regression.py --baseline A.png --candidate B.png --threshold 0.05 --pixel-delta 32
```

Measures:

- `mean_abs_diff` (0-255) and `mean_abs_diff_normalized` (0-1): average per-channel absolute delta.
- `changed_pixels` / `changed_pixel_ratio`: fraction of pixels whose max RGB channel delta exceeds
  `--pixel-delta` (default 24 of 255).
- `passed`: `changed_pixel_ratio <= --threshold` **and** `mean_abs_diff_normalized <= --threshold`
  (`--threshold` default `0.08`).
- Images must have the same size (otherwise `exit 2`); RGBA/LA captures are flattened over black.
- Exit codes: `0` pass, `1` regression, `2` error. `--json` prints JSON only.

This is **pixel statistics**: it catches broad or localized pixel changes, but cannot judge whether a
change is acceptable and does not detect motion, flicker or geometry issues. Capture both images at
the same resolution, quality and scene time.

**Heuristic mode** (`--hair-check IMG`):

```bash
python tools/visual_regression.py --hair-check <temp>\smoke\shots\shot_045s.png
python tools/visual_regression.py --hair-check <temp>\smoke\shots\shot_045s.png --json
python tools/visual_regression.py --hair-check IMG --hair-crop "0.2,0.05,0.8,0.6" \
  --hair-brightness 200 --hair-saturation 32 --hair-threshold 0.18 --hair-whole-threshold 0.50
```

- **Heuristic only: not face/head/hair detection and not definitive.** It measures the ratio of
  "bright low-saturation" pixels: `min(R,G,B) >= --hair-brightness` (200) and
  `max(R,G,B) - min(R,G,B) <= --hair-saturation` (32).
- Reports that ratio over the **whole frame** and a **central-upper crop** (`--hair-crop`, default
  `0.25,0.05,0.75,0.55` as normalized left,top,right,bottom fractions).
- `flagged: true` when the crop ratio > `--hair-threshold` (0.18) **or** the whole-frame ratio >
  `--hair-whole-threshold` (0.50). Exit codes: `0` no flag, `1` review flag, `2` error.
- Expect false positives (bright uniforms, UI, lights, white/grey backgrounds) and false negatives
  (dark/grey hair). Always confirm flagged frames visually. JSON includes `"definitive": false` and
  notes stating the limits.

### 3. Integration with `tools/game_smoke.ps1` (temporary PrintWindow captures)

`tools/game_smoke.ps1` is a dry run by default and only captures when run with
`-RunGame -Game <eboot-folder>`. PrintWindow captures and the log land in `-ArtifactsDir`
(default `%TEMP%\ufc6-game-smoke_<stamp>`):

- `shots\shot_020s.png`, `shots\shot_045s.png` (controlled by `-ScreenshotSeconds`; default 20,45)
- `jogar.log` (copy of `_Logs\jogar_*.log`)

Example (PowerShell; `<game-folder>` contains `eboot.bin`, `<temp>` is outside the repo):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\game_smoke.ps1 `
  -RunGame -Game <game-folder> -Quality 0.7 -DurationSeconds 60 `
  -ArtifactsDir <temp>\smoke -ScreenshotSeconds 20,45

python tools\bench_card.py <temp>\smoke\jogar.log --gpu "RX 5700 XT" --driver "amdvlk 26.12.1" --out-prefix <temp>\card
python tools\visual_regression.py --baseline <temp>\baseline\shot_045s.png --candidate <temp>\smoke\shots\shot_045s.png --threshold 0.08
python tools\visual_regression.py --hair-check <temp>\smoke\shots\shot_045s.png --json
```

- For a baseline, keep an approved capture of the **same scene/resolution/quality** (e.g.
  `shot_045s.png` from an earlier run) in `<temp>\baseline\` and compare the candidate against it.
  Different times (20s vs 45s) or scenes are not comparable: use the same `-ScreenshotSeconds`, route
  and `-Quality`.
- PrintWindow can return black/grey if the window is minimized, occluded or transitioning. Inspect
  visually before trusting a diff (black vs black would "pass").
- `game_smoke.ps1` still runs `tools/bench.py` and checks Error/Fatal lines; `bench_card.py` is
  complementary and does not replace the smoke run.

### 4. Sharing the card (Reddit / Discord) and privacy

- Attach `card.png` (1200x630) or paste the Markdown/HTML. The card contains no game imagery, paths
  or log lines.
- Always add context: GPU, driver, `-Quality` (0.5/0.7/0.8/0.9/1.0), route/duration, cold/warm cache, and the
  note that the tier is coarse and hot intervals exclude boot/loading.
- Reddit/Discord example:
  > RX 5700 XT / amdvlk 26.12.1, quality 0.7, 60s route. Hot intervals (>= 30 fps): median 52.3 fps,
  > worst p95 28 ms, gpu-busy 15.4 ms/frame. Tier: A (coarse 60 fps-target heuristic; no scene
  > classification). Card attached.
- Respect each community's rules: no dumps, keys or firmware; "own dump"; do not present fps as a
  guarantee for other GPUs or as a universal result.
- Privacy: MD/HTML/JSON/PNG embed no log path, username, raw log lines or game content. `--gpu` and
  `--driver` are included as you type them (paths like `C:\Users\<user>` are replaced with `<user>`);
  review them before sharing. JSON from `visual_regression.py` also omits paths and contains only
  dimensions and statistics.
- If you share the raw log or a diagnostics ZIP, review it first: it can contain local paths,
  usernames and machine configuration. The card exists to avoid that.

### 5. Local tests

```bash
python tools/bench_card.py --selftest
python -m pip install pillow   # required for visual_regression.py
python tools/visual_regression.py --selftest
```

- `bench_card.py --selftest`: synthetic log; checks parsing, <30 fps fallback, tier rules, path
  redaction/HTML escaping, MD/HTML/JSON writing, optional PNG when Pillow exists, `--score-only`, and
  that no temp paths leak into outputs. It also passes without Pillow
  (`python -S tools/bench_card.py --selftest`).
- `visual_regression.py --selftest`: synthetic Pillow images; checks comparison (identical, small
  change, regression, dimension mismatch, `pixel_delta` vs `mean_abs_diff`) and the bright-region
  heuristic (dark, saturated, white patch in crop, thresholds/crop).
- None of these tests launch the game, need a dump or modify the repository.
