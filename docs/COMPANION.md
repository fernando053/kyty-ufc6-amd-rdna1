# Companion telemetry server & anonymized flight recorder

Two optional, standalone, standard-library-only Python tools for observing a UFC6-Kyty run
and sharing useful diagnostics without leaking personal paths or game content:

- **`tools/companion_server.py`** — local read-only dashboard + JSON API on `127.0.0.1`
  that reads the newest `_Logs/jogar_*.log`.
- **`tools/flight_recorder.py`** — builds an anonymized ZIP bundle (metadata, drain-stats
  timeline, unique errors/warnings, shader skip/patch lines, optionally renamed screenshots)
  to attach to a GitHub issue.

Neither tool launches the game, edits other repository files, or includes game files, keys,
firmware or raw logs. Both have built-in self-tests with synthetic data.

---

## English

### 1. `tools/companion_server.py` — local telemetry dashboard

What it does:

- Serves a self-contained, responsive, dark-theme HTML dashboard at `/` (inline CSS/JS only,
  no external assets, fonts, images or JavaScript libraries; strict CSP).
- `GET /api/stats` returns one JSON snapshot built from the **newest** `_Logs/jogar_*.log`
  (chosen by modification time). The log is opened with `FILE_SHARE_READ |
  FILE_SHARE_WRITE | FILE_SHARE_DELETE` on Windows (same sharing model as the launcher
  scripts), so it can be read while the game is still writing it. Up to 16 MiB is read;
  larger logs are tailed and flagged `"truncated": true`.
- Parses the last drain-stats interval(s) with the same regex shapes as `tools/bench.py` /
  `tools/bench_card.py`:
  - `fps`, `gpu_busy_ms`, `gpu_gap_ms`
  - frame-time `p50_ms`, `p95_ms` (plus `p99_ms`, `max_ms`, `slow_pct` when present)
  - `game_time_pct`
  - `errors` (heuristic count of lines matching `error`/`fatal`/materialize-failed, same
    heuristic as `tools/game_smoke.ps1` / `tools/shader_ab.py`), `warnings` count and up to
    five redacted `error_samples`
  - best-effort `profile`, `title_profile`, `portability_tier`, `quality` and `patch` names
    detected from log lines (for example `Title profile PPSA23566`, `KYTY_PORTABILITY_TIER`,
    `--game-patch ... ufc6-visual-01.004*.json`, `Render scale constant 0.7`)
  - `uptime_s` (server uptime), log age/size and the recent interval history (last 30).
- `GET /api/health` returns lightweight status JSON (`ok`, version, uptime, bind, port,
  `log_found`, log age) without parsing the whole log.
- Other methods (`POST`, `PUT`, `DELETE`, ...) return `405`, unknown paths return `404`.
- **Security / privacy:** binds to `127.0.0.1` only (`--bind` accepts `127.0.0.1` or
  `localhost`, mapped to `127.0.0.1`; anything else is rejected). The server is strictly
  read-only and never starts, stops, signals or controls game/emulator processes. It never
  exposes filesystem paths: personal paths in exposed fields are replaced with `<user>`,
  `<repo>` or `<desktop>`.

Usage:

```bash
# Default: dashboard on http://127.0.0.1:8765/ using <repo>/_Logs
python tools/companion_server.py

# Custom port and log folder (for example a copy of _Logs in <temp>)
python tools/companion_server.py --port 8765 --log-dir <temp>\_Logs

# Print one JSON snapshot (same shape as /api/stats) and exit; useful for scripts/tests
python tools/companion_server.py --once
python tools/companion_server.py --once --log-dir <temp>\_Logs --port 0

# Built-in self-test: synthetic temporary log, redaction checks and real HTTP requests
python tools/companion_server.py --selftest
```

Options / exit codes:

| Option | Meaning |
|---|---|
| `--port N` | TCP port on `127.0.0.1` (default `8765`; `0` picks a free port). |
| `--log-dir DIR` | Folder containing `jogar_*.log` (default `<repo>\_Logs`). |
| `--bind ADDR` | Loopback only: `127.0.0.1` (default) or `localhost`. |
| `--once` | Print one JSON snapshot and exit (`0` even if no log is found yet). |
| `--selftest` | Run the built-in synthetic-log + HTTP self-test. |
| `--verbose` | Print HTTP access logs to stderr (off by default). |

- Exit code `0` on normal exit or `--once`/`--selftest`; `2` for invalid arguments
  (for example a non-loopback `--bind`); `1` if the port cannot be bound.
- If `_Logs` is missing or has no `jogar_*.log`, the server still starts and the dashboard
  shows "not found"; it starts reporting values as soon as a log appears.
- Leave the server running in one terminal while you play; the dashboard refreshes every
  2 seconds. Close it with `Ctrl+C`.

Notes / limits:

- The "errors" count is a text heuristic (`error`, `fatal`, materialize-failed); it is not a
  structured crash analysis.
- Drain-stats arrive about every 10 seconds (`--drain-stats 10` in `jogar.ps1`), so the
  dashboard is a coarse live view, not a per-frame profiler.
- Scene classification (menu/intro/fight) is not available from the log; intervals are shown
  in log order.
- The dashboard makes no outbound connections and loads no external resources.

### 2. `tools/flight_recorder.py` — anonymized issue bundle

What it does:

```bash
python tools/flight_recorder.py bundle --log _Logs/jogar_YYYYMMDD_HHMMSS.log
python tools/flight_recorder.py bundle --log FILE --out <temp>\bundle.zip \
    --screenshots "<temp>\shots\*.png" --note "freeze on title transition" \
    --gpu "RX 5700 XT" --intervals 12
python tools/flight_recorder.py --selftest
```

`bundle` writes a ZIP (default `./ufc6-flight-recorder_<utc>.zip`) containing only:

- **`metadata.json`**
  - `schema`, `tool`, `tool_version`, UTC `created_utc`, sanitized `note`
  - `system`: OS (`platform.system/release/machine`), Python version, GPU and driver
    (`--gpu` overrides; otherwise a best-effort read-only Windows registry lookup, may be
    `null`), sanitized
  - `release.version` (from `version.txt` when present)
  - `detected`: best-effort `profile`, `title_profile`, `portability_tier`, `quality`,
    `patch` / `patches`
  - `drain_stats.timeline`: the **last N drain-stats intervals** (default 12, `--intervals`
    1–200), in log order, each with duration, frames, fps, gpu-busy/gap, p50/p95/p99/max,
    slow-frame percentage and game-time percentage
  - `drain_stats.summary`: interval counts, reported duration, latest/median/min/max fps,
    hot median (`fps >= 30` heuristic, same idea as `bench_card.py`), median busy/gap and
    frame-time medians
  - `errors` / `warnings`: **unique** sanitized lines (deduplicated with occurrence `count`
    and `first_line`; capped at 100 unique each, truncation flagged) plus total
    unique/occurrence counts in `counts`
  - `shader_patch`: unique sanitized shader skip / `shader-replace:` / patch / cheat /
    `Title profile` lines (capped at 80 unique, truncation flagged)
  - `screenshots`: entries, format, bytes, SHA-256 and dimensions (PNG/JPEG/GIF/BMP when
    affordable) of the included screenshots; original filenames are not recorded
  - `redaction`, `source` and `limits` metadata (raw log and game files explicitly not
    included)
- **`screenshots/screen_01.<ext>`, `screen_02.<ext>`, ...** — optional screenshots from
  `--screenshots GLOB` (repeatable), sorted deterministically, renamed in order and keeping
  their extension. Supported: `.png`, `.jpg`, `.jpeg`, `.webp`, `.bmp`, `.gif`; each file's
  magic bytes are validated and non-images are rejected.

Privacy / redaction rules:

- Windows user-profile paths are sanitized like `C:\Users\<user>\Documents\...` (usernames
  containing spaces are handled).
- The repository path is replaced with `<repo>`; Desktop paths are replaced with `<desktop>`;
  Unix `/home/<name>` and `/Users/<name>` become `/home/<user>` / `/Users/<user>`.
- The raw log is **never** copied into the ZIP; only parsed numbers and deduplicated,
  sanitized excerpts are included. Screenshot original names/paths are dropped.
- The tool refuses non-image screenshot files, symlinks, logs with binary/game/key
  extensions (`.bin`, `.exe`, `.dll`, `.pkg`, `.key`, `.pem`, `.spv`, ...), and inputs that
  exceed the size limits.
- Nothing from the repository is bundled except sanitized metadata read from `version.txt`.

Limits (reject with exit code `2` rather than truncating):

| Limit | Default |
|---|---|
| Log file size | 64 MiB |
| Screenshots | 10 files max, 8 MiB each |
| Total input bytes (log + screenshots) | 96 MiB |
| Output ZIP | 110 MiB |
| Unique errors / warnings / shader-patch lines | 100 / 100 / 80 (flagged when truncated) |
| Sanitized line length / note length | 400 / 2000 characters |

- Exit codes: `0` bundle written; `2` usage, validation, size-limit, unsupported-input or
  read/write error (no partial ZIP is left behind).
- `--selftest` builds a synthetic log with fake usernames (including spaces), repository and
  Desktop paths, duplicate errors/warnings, shader-replace/skip lines, a synthetic PNG and
  limit/rejection cases, then verifies redaction, deduplication, screenshot renaming and
  that neither raw log markers nor personal/temp paths appear anywhere in the ZIP.

### 3. Attaching a bundle to an issue (privacy review first)

1. Reproduce the problem, note the scene/route, GPU/driver, selected `-Quality`
   (0.5 / 0.7 / 0.8) and whether the cache was cold or warm.
2. Build the bundle from the matching log:

   ```bash
   python tools/flight_recorder.py bundle \
       --log _Logs\jogar_YYYYMMDD_HHMMSS.log \
       --screenshots "<temp>\shots\*.png" \
       --note "brief description, quality and route" \
       --gpu "your GPU / driver" \
       --out <temp>\ufc6-flight-recorder.zip
   ```

3. **Review before upload:** unzip the bundle (or open `metadata.json`) and read it through:
   - check `note`, `system`, `detected`, `errors`, `warnings`, `shader_patch` for anything
     you do not want to share (usernames and Desktop/repo paths are already redacted, but a
     log line could still mention a local folder, account or game path);
   - verify `source.raw_log_included` is `false` and that only `metadata.json` and the
     intended screenshots are present;
   - inspect screenshots: they show game content and any overlay/desktop elements captured;
     crop or omit them if needed.
4. Attach the reviewed ZIP to the bug/performance issue (the issue templates ask for logs;
   prefer the anonymized bundle over a raw `jogar_*.log`). Include the short context from
   step 1 in the issue text.
5. **Never upload** game files, dumps, firmware, keys, `eboot.bin`, shader binaries, raw
   `_Logs` unless you personally review every line, or anything containing personal paths
   you have not checked. If you only need numbers, a `tools/bench_card.py` card or the
   dashboard's `/api/stats` JSON is even smaller; for a live look during testing use
   `tools/companion_server.py` locally and share the reviewed flight-recorder ZIP afterwards.

### 4. Tests

```bash
python tools/companion_server.py --selftest
python tools/flight_recorder.py --selftest
python tools/companion_server.py --once --log-dir <temp>\_Logs
```

All self-tests use temporary files outside the repository, launch no game/emulator, and do
not modify other repository files.

---

## Portugues

### 1. `tools/companion_server.py` — dashboard local de telemetria

- Servidor HTTP local em `127.0.0.1` (porta predefinida `8765`, opcao `--port`; `--bind`
  aceita apenas `127.0.0.1`/`localhost`). Nunca inicia, para nem controla processos do jogo.
- `GET /` serve um dashboard HTML escuro, responsivo e autocontido (CSS/JS inline, sem
  recursos externos nem bibliotecas JS).
- `GET /api/stats` le o `_Logs/jogar_*.log` mais recente (por data de modificacao), aberto
  com partilha `FILE_SHARE_READ|WRITE|DELETE` no Windows para poder ser lido durante o jogo,
  e devolve JSON com: fps, `gpu_busy_ms`, `gpu_gap_ms`, p50/p95 (p99/max quando existem),
  `game_time_pct`, contagem heuristica de erros/avisos, amostras de erro redigidas,
  perfil/qualidade/patch visual detetados quando presentes no log, `uptime_s`, idade e
  tamanho do log e historico dos ultimos 30 intervalos. Logs acima de 16 MiB sao lidos so
  na parte final (`"truncated": true`).
- `GET /api/health` devolve estado leve (`ok`, versao, uptime, bind, porta, `log_found`).
- `--once` imprime um snapshot JSON unico e termina; `--selftest` cria um log sintetico
  temporario e testa parsing, redacao, HTTP real (`/`, `/api/stats`, `/api/health`, 404/405),
  rejeicao de bind fora de loopback e `--once`.
- Privacidade: caminhos pessoais nos campos expostos sao substituidos por `<user>`,
  `<repo>` ou `<desktop>`; o servidor e so de leitura e nao expoe caminhos locais.

Exemplos:

```bash
python tools/companion_server.py
python tools/companion_server.py --port 8765 --log-dir <temp>\_Logs
python tools/companion_server.py --once --log-dir <temp>\_Logs
python tools/companion_server.py --selftest
```

Codigos de saida: `0` normal / `--once` / `--selftest`; `2` argumentos invalidos (por
exemplo `--bind 0.0.0.0`); `1` se a porta nao puder ser aberta.

### 2. `tools/flight_recorder.py` — ZIP anonimizado para issues

```bash
python tools/flight_recorder.py bundle --log _Logs\jogar_YYYYMMDD_HHMMSS.log
python tools/flight_recorder.py bundle --log FILE --out <temp>\bundle.zip \
    --screenshots "<temp>\shots\*.png" --note "descricao curta" \
    --gpu "RX 5700 XT" --intervals 12
python tools/flight_recorder.py --selftest
```

O ZIP contem apenas `metadata.json` e, opcionalmente, `screenshots/screen_01.<ext>`, ...:

- `metadata.json`: versao da ferramenta, timestamp UTC, SO/GPU (`--gpu` ou deteccao
  best-effort no registo do Windows), `note` sanitizada, perfil/qualidade/patch detetados,
  ultimos N intervalos `drain-stats` (linha temporal + resumo), linhas unicas de
  erro/aviso (sanitizadas, com contagem e primeira linha), linhas de skip/`shader-replace:`/
  patch/cheat, metadados das capturas (formato, bytes, SHA-256, dimensoes) e regras de
  redacao/limites.
- Capturas de ecra opcionais sao ordenadas, renomeadas (`screen_01.ext`, ...) mantendo a
  extensao e validadas por assinatura (PNG/JPEG/WebP/BMP/GIF); nomes originais e caminhos
  nao entram no ZIP.
- O log bruto nunca e incluido; tambem nunca entram ficheiros do jogo, firmware ou chaves.
  Sao rejeitados logs com extensoes binarias/perigosas (`.bin`, `.exe`, `.dll`, `.key`,
  `.pem`, `.spv`, ...), symlinks, imagens invalidas e entradas acima dos limites (log
  64 MiB, 10 capturas de 8 MiB, 96 MiB de entrada, ZIP 110 MiB). Codigo de saida `2` em
  erro/limite, sem deixar ZIP parcial.
- Redacao: `C:\Users\<nome>` -> `C:\Users\<user>` (inclui nomes com espacos), repositorio ->
  `<repo>`, Desktop -> `<desktop>`, `/home/<nome>` -> `/home/<user>`.

### 3. Anexar a uma issue e rever privacidade antes de enviar

1. Reproduz o problema e anota cena/rota, GPU/driver, `-Quality` e cache frio/quente.
2. Gera o ZIP com `flight_recorder.py bundle ...`.
3. **Reve antes de enviar:** abre o ZIP / `metadata.json` e confirma que `note`, `system`,
   `detected`, `errors`, `warnings`, `shader_patch` e capturas nao contem nada que nao
   queiras partilhar (os caminhos de utilizador/Desktop/repo ja sao redigidos, mas uma linha
   pode mencionar outra pasta local). Confirma `source.raw_log_included: false`.
4. Anexa o ZIP revisto a issue de bug/performance (os templates pedem logs; prefere o bundle
   anonimizado ao `jogar_*.log` bruto) e descreve o contexto no texto da issue.
5. **Nunca envies** ficheiros do jogo, dumps, firmware, chaves, `eboot.bin`, shaders ou logs
   brutos sem reveres linha a linha. Para numeros apenas, o cartao do `bench_card.py` ou o
   JSON `/api/stats` sao mais pequenos; para observacao ao vivo usa o `companion_server.py`
   localmente e partilha depois o ZIP revisto.

### 4. Testes

```bash
python tools/companion_server.py --selftest
python tools/flight_recorder.py --selftest
```

Os testes usam ficheiros temporarios fora do repositorio, nao lancam o jogo/emulador e nao
alteram outros ficheiros do repo.
