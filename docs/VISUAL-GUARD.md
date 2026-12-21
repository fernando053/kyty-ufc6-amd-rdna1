# VISUAL-GUARD — guarda visual heuristica anti-white-hair/flicker

`tools/visual_guard.py` e uma ferramenta standalone que analisa um **burst** de capturas
(`shots\shot_*.png` do `tools/game_smoke.ps1`) para sinalizar heuristicamente dois tipos de
artefato: **white-hair** (razao de pixeis claros e pouco saturados na crop central-superior e na
frame inteira) e **flicker** (picos fora do padrao nas diferencas temporais entre frames
consecutivos), opcionalmente comparando com um conjunto de referencia (`--baseline-dir`).

> **Isto NAO e detecao de rosto/cabeca/cabelo e NAO e definitivo.** Todo relatorio (texto e JSON)
> inclui `"definitive": false`. Use como **triagem** para revisao humana; nunca como prova de que
> o jogo esta correcto ou defeituoso. Confirme sempre as frames sinalizadas visualmente.

## Requisitos e codigos de saida

- Pillow (PIL) para imagens: `python -m pip install pillow`. O resto e apenas biblioteca padrao do
  Python. Sem Pillow, o script termina com a mensagem de instalacao e **exit 2** (nao instala nada).
- Codigos de saida:
  - `0` — analise concluida (anomalias aparecem no relatorio, mas so falham o processo com
    `--fail-on-anomaly`);
  - `1` — `--fail-on-anomaly` foi usado e existe pelo menos uma anomalia (`anomaly_count > 0`);
  - `2` — erro: sem Pillow, argumentos invalidos, nenhuma frame encontrada, imagem ilegivel,
    `--baseline-dir` vazio, crop vazio para a resolucao, etc.

## Uso

```bash
python tools/visual_guard.py --frames "<temp>\candidate\shots" --json
python tools/visual_guard.py --sequence "<temp>\candidate\shots" --fail-on-anomaly
python tools/visual_guard.py --frames "<temp>\candidate\shots" \
  --baseline-dir "<temp>\baseline\shots" --json --fail-on-anomaly
python tools/visual_guard.py --selftest
```

`--sequence` e um alias de `--frames`. A entrada pode ser:

- um diretorio: usa as imagens directamente dentro dele; se nao houver nenhuma, procura
  recursivamente nas subpastas (por exemplo passar `<temp>\candidate` apanha `shots\shot_*.png`);
- um ficheiro de imagem;
- um glob, por exemplo `"<temp>\candidate\shots\*.png"` (suporta `**` recursivo).

Extensoes aceites em diretorios/globs: `.png`, `.jpg`, `.jpeg`, `.bmp`, `.webp`, `.tif`, `.tiff`.
As frames sao ordenadas por nome em ordem natural (`shot_020s.png` < `shot_045s.png` <
`shot_100s.png`). Capturas RGBA/LA sao achatadas sobre preto.

Caminhos no relatorio sao **sanitizados**: frames analisadas aparecem como `<frames>/...` e frames
de baseline como `<baseline>/...`; caminhos locais completos nunca sao impressos (nem em erros).

### Opcoes

| Opcao | Default | Significado |
| --- | --- | --- |
| `--frames <dir-or-glob>` / `--sequence <dir-or-glob>` | — | burst de capturas a analisar |
| `--baseline-dir <dir-or-glob>` | — | conjunto de referencia opcional (mesmas regras de descoberta) |
| `--json` | desligado | imprime apenas JSON (relatorio completo, sem caminhos completos) |
| `--fail-on-anomaly` | desligado | exit 1 se houver qualquer anomalia |
| `--selftest` | — | teste sintetico com Pillow (normal, white-hair, flicker, baseline, erros) |
| `--hair-crop L,T,R,B` | `0.25,0.05,0.75,0.55` | crop central-superior em fracoes normalizadas |
| `--hair-brightness N` | `200` | `min(R,G,B) >= N` para pixel "claro" (0–255) |
| `--hair-saturation N` | `32` | `max(R,G,B) - min(R,G,B) <= N` para pixel "pouco saturado" (0–255) |
| `--hair-threshold F` | `0.18` | razao da crop acima da qual ha flag white-hair (0–1) |
| `--hair-whole-threshold F` | `0.50` | razao da frame inteira acima da qual ha flag white-hair (0–1) |
| `--pixel-delta N` | `24` | delta maximo de canal RGB contado como inalterado (0–255) |
| `--flicker-k K` | `4.0` | multiplicador robusto sobre `MAD * 1.4826` para picos temporais |
| `--flicker-rel-factor F` | `2.5` | multiplo minimo da mediana temporal para um pico |
| `--flicker-min-changed F` | `0.02` | piso absoluto da razao de pixeis alterados para flicker (0–1) |
| `--flicker-min-mean F` | `1.0` | piso absoluto do mean abs diff para flicker (0–255) |
| `--baseline-margin F` | `0.05` | margem absoluta acima da mediana baseline da crop (0–1) |
| `--baseline-whole-margin F` | `0.10` | margem absoluta acima da mediana baseline da frame inteira (0–1) |

## Heuristicas

### 1. White-hair heuristico (por frame)

- Mascara "clara e pouco saturada": `min(R,G,B) >= --hair-brightness` **e**
  `max(R,G,B) - min(R,G,B) <= --hair-saturation`.
- Mede a razao de pixeis da mascara na **crop central-superior** (`--hair-crop`, por defeito
  `0.25,0.05,0.75,0.55` = `left,top,right,bottom` em fracoes da largura/altura) e na **frame
  inteira**. O JSON inclui tambem as coordenadas em pixeis da crop (`crop_pixels`), que variam com
  a resolucao.
- `flagged: true` quando `crop_ratio > --hair-threshold` **ou**
  `whole_ratio > --hair-whole-threshold` (`reasons`: `crop_ratio_above_threshold`,
  `whole_ratio_above_threshold`).
- Com `--baseline-dir`, compara tambem com a **mediana** do baseline:
  `crop_ratio - baseline_crop_median > --baseline-margin` ou
  `whole_ratio - baseline_whole_median > --baseline-whole-margin` (`reasons`:
  `crop_ratio_above_baseline`, `whole_ratio_above_baseline`). Isto apanha aumentos moderados que
  ficam abaixo do limite absoluto mas sao anormais para aquela cena.

### 2. Flicker / diferencas temporais (entre frames consecutivas)

Para cada par consecutivo `(i -> i+1)` com a mesma resolucao:

- `changed_pixel_ratio`: fraccao de pixeis cujo maior delta de canal RGB excede `--pixel-delta`;
- `mean_abs_diff` (0–255) e `mean_abs_diff_normalized` (0–1): media da diferenca absoluta por canal.
- Se as resolucoes forem diferentes, o par e marcado `comparable: false`,
  `incomparable_reason: "resolution_mismatch"`, a diferenca temporal e saltada e e registada uma
  anomalia `dimension_mismatch`.

**Picos proprios do burst** (`self_outlier_test`, activo com >= 3 pares consecutivos comparaveis):

- Para cada metrica, o limiar e
  `max(mediana + --flicker-k * 1.4826 * MAD, mediana * --flicker-rel-factor, piso absoluto)`
  (pisos: `--flicker-min-changed` / `--flicker-min-mean`).
- Um par e `flicker_spike: true` se `changed_pixel_ratio` ou `mean_abs_diff` exceder o respectivo
  limiar (`reasons`: `changed_pixel_ratio_self_outlier`, `mean_abs_diff_self_outlier`).
- Uma frame isolada alterada (por exemplo um flash/textura corrompida) gera **dois** picos: o par
  que entra nela e o par que sai dela.

**Picos face ao baseline** (quando `--baseline-dir` tem >= 2 frames com pelo menos um par
comparavel): os mesmos limiares sao calculados a partir das estatisticas temporais do baseline;
um par do candidato acima desses limiares recebe `baseline_outlier: true` (`reasons`:
`changed_pixel_ratio_baseline_outlier`, `mean_abs_diff_baseline_outlier`). Isto e o que apanha
**flicker uniforme** (por exemplo A-B-A-B em todos os pares), onde nao existe outlier interno.
Um baseline com apenas **uma** frame compara so as razoes white-hair (sem limites temporais).

## Limites conhecidos (ler antes de usar como gate)

- **Nao e definitivo.** A razao "clara e pouco saturada" nao sabe o que e cabelo: uniformes claros,
  UI, luzes, fundos brancos/cinzentos dao falsos positivos; cabelo escuro/cinza ou artefactos
  tingidos dao falsos negativos. Um white-hair persistente aparece em todas as frames; uma unica
  frame isolada com uma grande mancha clara aparece tambem como flicker.
- **Burst real vs capturas espacadas.** O `game_smoke.ps1` por defeito captura aos 20 s e 45 s
  (segundos diferentes, cenas diferentes). Para estatistica temporal/flicker util, capture segundos
  proximos, por exemplo `-ScreenshotSeconds 20,21,22,23,24,25` (o harness ordena e remove duplicados).
- **Poucos pares / movimento normal.** O teste de outlier proprio precisa de >= 3 pares comparaveis
  e de maioria de pares estaveis. Movimento normal intenso da luta aumenta a mediana/MAD e reduz a
  sensibilidade; flicker que afecta a maioria dos pares nao tem outlier interno.
- **Baseline tem de ser comparavel.** Use o mesmo cenario, resolucao, metodo de captura e intervalo.
  Se so quiser comparar a razao white-hair e nao quiser limites temporais do baseline, passe um
  baseline com uma unica frame.
- **Diferencas de resolucao** entre frames consecutivas sao reportadas como `dimension_mismatch` e
  contam como anomalia; nao ha redimensionamento.
- **Ferramenta separada.** `tools/visual_guard.py` nao e chamado automaticamente pelo
  `game_smoke.ps1` nem pelo `release.py`; e executado manualmente/lado a lado. Distingue-se do
  `tools/visual_regression.py` (comparacao de duas imagens e `--hair-check` de uma imagem) por
  analisar um burst completo com metricas temporais e baseline.

## Integracao com `tools/game_smoke.ps1`

O `tools/game_smoke.ps1` corre em dry-run por defeito e so captura com `-RunGame -Game <pasta-com-eboot>`.
As capturas PrintWindow ficam em `<ArtifactsDir>\shots\shot_<NNN>s.png` (por defeito
`%TEMP%\ufc6-game-smoke_<stamp>\shots`), com os segundos definidos por `-ScreenshotSeconds`
(default `20,45`).

1. Captura um burst do candidato (e, se possivel, um burst equivalente de um build/release de
   referencia conhecido como bom, na mesma cena/intervalo):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\game_smoke.ps1 `
  -RunGame -Game <game-folder> -ArtifactsDir <temp>\candidate `
  -ScreenshotSeconds 20,21,22,23,24,25

powershell -NoProfile -ExecutionPolicy Bypass -File tools\game_smoke.ps1 `
  -RunGame -Game <game-folder> -ArtifactsDir <temp>\baseline `
  -ScreenshotSeconds 20,21,22,23,24,25
```

2. Analisa as capturas (o diretorio `shots` ou a raiz de artefactos; a raiz desce para `shots` se
   nao tiver imagens directas):

```powershell
python tools\visual_guard.py --frames "<temp>\candidate\shots" --json
python tools\visual_guard.py --frames "<temp>\candidate\shots" `
  --baseline-dir "<temp>\baseline\shots" --json --fail-on-anomaly
```

3. Guarda o JSON em `<temp>` como evidencia da revisao (os labels sao `<frames>/...` e
   `<baseline>/...`, sem caminhos completos do utilizador). Se o resultado tiver
   `"verdict": "anomaly"`, abre as frames indicadas em `anomalies` (`frame`/`from`/`to`) e confirma
   visualmente cabelo, pele, roupa, iluminacao e flicker. O `jogar.log` e o resto dos artefactos
   continuam a ser validados pelo `game_smoke.ps1`/`tools/bench.py`.

## Gate de release (recomendado, local)

Este gate e **local** porque precisa do payload/emulador e de uma pasta de jogo extraida; nao corre
num checkout limpo do Git.

- [ ] Validacao da ferramenta: `python tools/visual_guard.py --selftest` deve terminar com exit `0`
      (requer Pillow; sem Pillow o exit e `2` com mensagem clara — registar como ferramenta nao
      executada, nao como pass).
- [ ] Capturar o burst do candidato com `game_smoke.ps1 -RunGame` (segundos proximos, por exemplo
      `20,21,22,23,24,25`) e, quando exista, o burst de referencia conhecido como bom.
- [ ] Executar:
      `python tools\visual_guard.py --frames "<temp>\candidate\shots" --baseline-dir "<temp>\baseline\shots" --json --fail-on-anomaly > "<temp>\visual_guard.json"`.
- [ ] Interpretar o codigo de saida:
  - `0` — sem anomalias heuristicas. **Nao prova ausencia de defeitos**; a revisao visual manual
    de cabelo/pele/luta continua obrigatoria.
  - `1` — anomalia(s) heuristicas: **bloquear a promocao** ate revisao manual das frames
    sinalizadas. Se for falso positivo confirmado (uniforme claro, UI, luz), registar a justificacao
    e a decisao de waive; se for real, corrigir e repetir a captura/analise.
  - `2` — erro de ferramenta/ambiente (Pillow em falta, caminho errado, imagem ilegivel): resolver
    e repetir; nao tratar como pass.
- [ ] Anexar/arquivar `visual_guard.json` (e as frames relevantes) com os artefactos da release
      local; o JSON contem apenas labels sanitizados, dimensoes e estatisticas.
- [ ] Nota: o `docs/RELEASE-CHECKLIST.md` e o `release.py` nao foram alterados por esta ferramenta;
      se o mantenedor quiser tornar o gate obrigatorio no checklist, adicione os passos acima numa
      secao propria.

## Relatorio JSON (schema 1)

Campos principais:

- `schema`, `tool`, `mode: "sequence"`, `definitive: false`, `heuristic_only: true`, `notes`;
- `parameters`: todos os limiares/parametros efectivos (inclui `hair_crop_fractions` e
  `hair_crop_spec`);
- `inputs`: `frame_count`, `baseline_frame_count`, `baseline_provided`;
- `baseline`: `null` ou resumo do baseline (`frame_count`, `frames` como `<baseline>/...`, stats
  `hair_crop_ratio` / `hair_whole_ratio` e, com >= 2 frames comparaveis, `temporal.stats`);
- `frames[]`: `index`, `name` (`<frames>/...`), `resolution`, `crop_pixels`, e `hair` com
  `crop_ratio`, `whole_ratio`, `crop_bright_low_sat_pixels`, `crop_total_pixels`,
  `whole_bright_low_sat_pixels`, `whole_total_pixels`, `absolute_flag`, `baseline_flag`,
  `baseline` (medianas/deltas/limiares, ou `null`), `flagged`, `reasons`, `definitive: false`;
- `temporal`: `consecutive_pair_count`, `comparable_pair_count`, `self_outlier_test`, `stats`,
  `thresholds` (`self` e `baseline`), `pairs[]` (`from`, `to`, `comparable`, `changed_pixels`,
  `changed_pixel_ratio`, `mean_abs_diff`, `mean_abs_diff_normalized`, `flicker_spike`,
  `self_outlier`, `baseline_outlier`, `flicker_reasons`) e `spike_pair_indices`;
- `anomalies[]`: `white_hair_heuristic`, `flicker_spike` ou `dimension_mismatch`, cada uma com
  indice/labels, metricas e `definitive: false`;
- `checks`: contagens (`white_hair_flags`, `flicker_spikes`, `dimension_mismatches`);
- `anomaly_count`, `passed`, `verdict` (`"no_anomaly"` / `"anomaly"`).

## `--selftest`

Cria frames sinteticas com Pillow num diretorio temporario e verifica:

- burst normal (sem anomalias, `definitive: false`, labels sanitizados, `--fail-on-anomaly` exit 0);
- alias `--sequence`, glob `*.png` e ordem natural (`shot_020s` < `shot_045s` < `shot_100s`);
- sequencia com mancha clara persistente (white-hair por crop, exit 1 com `--fail-on-anomaly`,
  exit 0 sem o flag), frame unica, crop/limiares/brilho configuraveis;
- sequencia com frame isolada alterada (dois `flicker_spike` em torno dela, auto-outlier);
- baseline: flag por margem abaixo do limite absoluto, margem maior a suprimir, baseline igual sem
  anomalias, baseline de uma frame sem limites temporais;
- flicker uniforme A-B-A-B: nao detectado so pelo burst, detectado como `baseline_outlier` com
  baseline estavel;
- resolucao diferente entre frames consecutivas (`dimension_mismatch`);
- erros (ficheiro ilegivel, caminho inexistente, crop/limiares invalidos, falta de argumentos,
  Pillow ausente simulado) com exit 2 e mensagens sem caminhos completos.

---

# VISUAL-GUARD — heuristic anti-white-hair/flicker visual guard

`tools/visual_guard.py` is a standalone tool that analyzes a **burst** of captures
(`shots\shot_*.png` from `tools/game_smoke.ps1`) to heuristically flag two artifact classes:
**white-hair** (ratio of bright, low-saturation pixels in a central-upper crop and the whole frame)
and **flicker** (outliers in temporal differences between consecutive frames), optionally comparing
against a reference set (`--baseline-dir`).

> **This is NOT face/head/hair detection and NOT definitive.** Every report (text and JSON) carries
> `"definitive": false`. Use it as a **triage** for human review; never as proof that the game is
> correct or defective. Always confirm flagged frames visually.

## Requirements and exit codes

- Pillow (PIL) for images: `python -m pip install pillow`. Everything else is Python stdlib. Without
  Pillow the script prints the install hint and exits **2** (it installs nothing).
- Exit codes:
  - `0` — analysis completed (anomalies are reported, but only fail the process with
    `--fail-on-anomaly`);
  - `1` — `--fail-on-anomaly` was used and at least one anomaly exists (`anomaly_count > 0`);
  - `2` — error: missing Pillow, bad arguments, no frames found, unreadable image, empty
    `--baseline-dir`, crop empty for the resolution, etc.

## Usage

```bash
python tools/visual_guard.py --frames "<temp>\candidate\shots" --json
python tools/visual_guard.py --sequence "<temp>\candidate\shots" --fail-on-anomaly
python tools/visual_guard.py --frames "<temp>\candidate\shots" \
  --baseline-dir "<temp>\baseline\shots" --json --fail-on-anomaly
python tools/visual_guard.py --selftest
```

`--sequence` is an alias of `--frames`. The input can be:

- a directory: uses images directly inside it; if there are none directly, searches subdirectories
  recursively (for example passing `<temp>\candidate` picks up `shots\shot_*.png`);
- an image file;
- a glob, for example `"<temp>\candidate\shots\*.png"` (supports recursive `**`).

Accepted extensions in directories/globs: `.png`, `.jpg`, `.jpeg`, `.bmp`, `.webp`, `.tif`, `.tiff`.
Frames are sorted by name in natural order (`shot_020s.png` < `shot_045s.png` < `shot_100s.png`).
RGBA/LA captures are flattened over black.

Paths in the report are **sanitized**: analyzed frames appear as `<frames>/...` and baseline frames
as `<baseline>/...`; full local paths are never printed (not even in errors).

### Options

| Option | Default | Meaning |
| --- | --- | --- |
| `--frames <dir-or-glob>` / `--sequence <dir-or-glob>` | — | burst of captures to analyze |
| `--baseline-dir <dir-or-glob>` | — | optional reference set (same discovery rules) |
| `--json` | off | print JSON only (full report, no full paths) |
| `--fail-on-anomaly` | off | exit 1 when any anomaly is reported |
| `--selftest` | — | synthetic Pillow self-test (normal, white-hair, flicker, baseline, errors) |
| `--hair-crop L,T,R,B` | `0.25,0.05,0.75,0.55` | central-upper crop as normalized fractions |
| `--hair-brightness N` | `200` | `min(R,G,B) >= N` for a "bright" pixel (0–255) |
| `--hair-saturation N` | `32` | `max(R,G,B) - min(R,G,B) <= N` for a "low-saturation" pixel (0–255) |
| `--hair-threshold F` | `0.18` | crop ratio above which white-hair is flagged (0–1) |
| `--hair-whole-threshold F` | `0.50` | whole-frame ratio above which white-hair is flagged (0–1) |
| `--pixel-delta N` | `24` | max RGB channel delta counted as unchanged (0–255) |
| `--flicker-k K` | `4.0` | robust multiplier on `MAD * 1.4826` for temporal spikes |
| `--flicker-rel-factor F` | `2.5` | minimum multiple of the temporal median for a spike |
| `--flicker-min-changed F` | `0.02` | absolute floor for changed-pixel-ratio flicker threshold (0–1) |
| `--flicker-min-mean F` | `1.0` | absolute floor for mean-abs-diff flicker threshold (0–255) |
| `--baseline-margin F` | `0.05` | absolute margin above baseline crop median (0–1) |
| `--baseline-whole-margin F` | `0.10` | absolute margin above baseline whole-frame median (0–1) |

## Heuristics

### 1. White-hair heuristic (per frame)

- "Bright and low-saturation" mask: `min(R,G,B) >= --hair-brightness` **and**
  `max(R,G,B) - min(R,G,B) <= --hair-saturation`.
- Measures the mask pixel ratio in the **central-upper crop** (`--hair-crop`, default
  `0.25,0.05,0.75,0.55` = `left,top,right,bottom` as width/height fractions) and in the **whole
  frame**. JSON also includes the crop pixel box (`crop_pixels`), which depends on resolution.
- `flagged: true` when `crop_ratio > --hair-threshold` **or**
  `whole_ratio > --hair-whole-threshold` (`reasons`: `crop_ratio_above_threshold`,
  `whole_ratio_above_threshold`).
- With `--baseline-dir`, it also compares against the baseline **median**:
  `crop_ratio - baseline_crop_median > --baseline-margin` or
  `whole_ratio - baseline_whole_median > --baseline-whole-margin` (`reasons`:
  `crop_ratio_above_baseline`, `whole_ratio_above_baseline`). This catches moderate increases that
  stay below the absolute thresholds but are abnormal for that scene.

### 2. Flicker / temporal differences (between consecutive frames)

For each consecutive pair `(i -> i+1)` with the same resolution:

- `changed_pixel_ratio`: fraction of pixels whose max RGB channel delta exceeds `--pixel-delta`;
- `mean_abs_diff` (0–255) and `mean_abs_diff_normalized` (0–1): average per-channel absolute delta.
- If resolutions differ, the pair is marked `comparable: false`,
  `incomparable_reason: "resolution_mismatch"`, the temporal diff is skipped and a
  `dimension_mismatch` anomaly is recorded.

**Burst's own outliers** (`self_outlier_test`, enabled with >= 3 comparable consecutive pairs):

- For each metric the threshold is
  `max(median + --flicker-k * 1.4826 * MAD, median * --flicker-rel-factor, absolute floor)`
  (floors: `--flicker-min-changed` / `--flicker-min-mean`).
- A pair is `flicker_spike: true` if `changed_pixel_ratio` or `mean_abs_diff` exceeds its threshold
  (`reasons`: `changed_pixel_ratio_self_outlier`, `mean_abs_diff_self_outlier`).
- A single isolated altered frame (for example a flash/corrupted texture) produces **two** spikes:
  the pair entering it and the pair leaving it.

**Outliers vs baseline** (when `--baseline-dir` has >= 2 frames with at least one comparable pair):
the same thresholds are computed from the baseline temporal statistics; a candidate pair above
those thresholds gets `baseline_outlier: true` (`reasons`:
`changed_pixel_ratio_baseline_outlier`, `mean_abs_diff_baseline_outlier`). This is what catches
**uniform flicker** (for example A-B-A-B on every pair), where there is no internal outlier. A
baseline with only **one** frame compares white-hair ratios only (no temporal thresholds).

## Known limits (read before using as a gate)

- **Not definitive.** The "bright low-saturation" ratio does not know what hair is: white uniforms,
  UI, lights, white/grey backgrounds cause false positives; dark/grey hair or tinted artifacts
  cause false negatives. Persistent white hair appears on every frame; a single isolated frame with
  a large pale patch also appears as flicker.
- **Real burst vs spaced captures.** `game_smoke.ps1` defaults to captures at 20 s and 45 s
  (different seconds, different scenes). For useful temporal/flicker statistics capture closely
  spaced seconds, for example `-ScreenshotSeconds 20,21,22,23,24,25` (the harness sorts and
  deduplicates times).
- **Few pairs / normal motion.** The self-outlier test needs >= 3 comparable pairs and a majority
  of stable pairs. Heavy normal fight motion raises median/MAD and reduces sensitivity; flicker
  affecting most pairs has no internal outlier.
- **Baseline must be comparable.** Use the same scene, resolution, capture method and interval. If
  you only want the white-hair ratio baseline and not baseline temporal thresholds, pass a
  single-frame baseline.
- **Resolution differences** between consecutive frames are reported as `dimension_mismatch` and
  count as an anomaly; there is no resizing.
- **Separate tool.** `tools/visual_guard.py` is not called automatically by `game_smoke.ps1` or
  `release.py`; run it manually/side by side. It differs from `tools/visual_regression.py`
  (two-image compare and single-image `--hair-check`) by analyzing a whole burst with temporal
  metrics and a baseline.

## Integration with `tools/game_smoke.ps1`

`tools/game_smoke.ps1` is a dry run by default and only captures with `-RunGame -Game <eboot folder>`.
PrintWindow captures land in `<ArtifactsDir>\shots\shot_<NNN>s.png` (default
`%TEMP%\ufc6-game-smoke_<stamp>\shots`), with times controlled by `-ScreenshotSeconds` (default
`20,45`).

1. Capture a candidate burst (and, when possible, an equivalent burst from a known-good
   reference build in the same scene/interval):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\game_smoke.ps1 `
  -RunGame -Game <game-folder> -ArtifactsDir <temp>\candidate `
  -ScreenshotSeconds 20,21,22,23,24,25

powershell -NoProfile -ExecutionPolicy Bypass -File tools\game_smoke.ps1 `
  -RunGame -Game <game-folder> -ArtifactsDir <temp>\baseline `
  -ScreenshotSeconds 20,21,22,23,24,25
```

2. Analyze the captures (the `shots` directory or the artifacts root; the root descends into `shots`
   if it has no direct images):

```powershell
python tools\visual_guard.py --frames "<temp>\candidate\shots" --json
python tools\visual_guard.py --frames "<temp>\candidate\shots" `
  --baseline-dir "<temp>\baseline\shots" --json --fail-on-anomaly
```

3. Save the JSON under `<temp>` as review evidence (labels are `<frames>/...` and
   `<baseline>/...`, with no full user paths). If the result has `"verdict": "anomaly"`, open the
   frames listed in `anomalies` (`frame`/`from`/`to`) and confirm hair, skin, clothing, lighting and
   flicker visually. `jogar.log` and the other artifacts are still validated by
   `game_smoke.ps1`/`tools/bench.py`.

## Release gate (recommended, local)

This gate is **local** because it needs the payload/emulator and an extracted game folder; it does
not run on a clean Git checkout.

- [ ] Tool validation: `python tools/visual_guard.py --selftest` must exit `0` (requires Pillow;
      without Pillow it exits `2` with a clear message — record as tool not run, not as pass).
- [ ] Capture the candidate burst with `game_smoke.ps1 -RunGame` (closely spaced seconds, for
      example `20,21,22,23,24,25`) and, when available, the known-good reference burst.
- [ ] Run:
      `python tools\visual_guard.py --frames "<temp>\candidate\shots" --baseline-dir "<temp>\baseline\shots" --json --fail-on-anomaly > "<temp>\visual_guard.json"`.
- [ ] Interpret the exit code:
  - `0` — no heuristic anomalies. **Not proof of absence of defects**; manual visual review of
    hair/skin/fight is still required.
  - `1` — heuristic anomaly/anomalies: **block promotion** until the flagged frames are manually
    reviewed. If it is a confirmed false positive (bright uniform, UI, light), record the
    justification and waive decision; if real, fix and re-capture/re-run.
  - `2` — tool/environment error (missing Pillow, wrong path, unreadable image): fix and re-run; do
    not treat as pass.
- [ ] Attach/archive `visual_guard.json` (and the relevant frames) with the local release
      artifacts; the JSON contains only sanitized labels, dimensions and statistics.
- [ ] Note: `docs/RELEASE-CHECKLIST.md` and `release.py` were not changed by this tool; if the
      maintainer wants the gate mandatory in the checklist, add the steps above as a dedicated
      section.

## JSON report (schema 1)

Main fields:

- `schema`, `tool`, `mode: "sequence"`, `definitive: false`, `heuristic_only: true`, `notes`;
- `parameters`: all effective thresholds/parameters (includes `hair_crop_fractions` and
  `hair_crop_spec`);
- `inputs`: `frame_count`, `baseline_frame_count`, `baseline_provided`;
- `baseline`: `null` or baseline summary (`frame_count`, `frames` as `<baseline>/...`, stats for
  `hair_crop_ratio` / `hair_whole_ratio`, and with >= 2 comparable frames `temporal.stats`);
- `frames[]`: `index`, `name` (`<frames>/...`), `resolution`, `crop_pixels`, and `hair` with
  `crop_ratio`, `whole_ratio`, `crop_bright_low_sat_pixels`, `crop_total_pixels`,
  `whole_bright_low_sat_pixels`, `whole_total_pixels`, `absolute_flag`, `baseline_flag`,
  `baseline` (medians/deltas/thresholds, or `null`), `flagged`, `reasons`, `definitive: false`;
- `temporal`: `consecutive_pair_count`, `comparable_pair_count`, `self_outlier_test`, `stats`,
  `thresholds` (`self` and `baseline`), `pairs[]` (`from`, `to`, `comparable`, `changed_pixels`,
  `changed_pixel_ratio`, `mean_abs_diff`, `mean_abs_diff_normalized`, `flicker_spike`,
  `self_outlier`, `baseline_outlier`, `flicker_reasons`) and `spike_pair_indices`;
- `anomalies[]`: `white_hair_heuristic`, `flicker_spike` or `dimension_mismatch`, each with
  index/labels, metrics and `definitive: false`;
- `checks`: counts (`white_hair_flags`, `flicker_spikes`, `dimension_mismatches`);
- `anomaly_count`, `passed`, `verdict` (`"no_anomaly"` / `"anomaly"`).

## `--selftest`

Creates synthetic Pillow frames in a temporary directory and checks:

- normal burst (no anomalies, `definitive: false`, sanitized labels, `--fail-on-anomaly` exit 0);
- `--sequence` alias, `*.png` glob and natural order (`shot_020s` < `shot_045s` < `shot_100s`);
- sequence with a persistent pale patch (crop white-hair, exit 1 with `--fail-on-anomaly`, exit 0
  without the flag), single frame, configurable crop/thresholds/brightness;
- sequence with one isolated altered frame (two `flicker_spike`s around it, self-outlier);
- baseline: margin flag below the absolute threshold, larger margin suppresses it, identical
  baseline has no anomalies, single-frame baseline has no temporal thresholds;
- uniform A-B-A-B flicker: not detected from the burst alone, detected as `baseline_outlier` with a
  stable baseline;
- different resolution between consecutive frames (`dimension_mismatch`);
- errors (unreadable file, missing path, invalid crop/thresholds, missing arguments, simulated
  missing Pillow) with exit 2 and messages free of full paths.
