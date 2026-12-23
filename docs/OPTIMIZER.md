# Optimize & Play / Otimizar & Jogar (PT/EN)

Helper de um clique para UFC 6 no KytyPS5 (AMD RDNA1): faz verificacoes de sistema e de
ficheiros (so leitura), mostra o que vai usar, faz opcionalmente o pre-carregamento do cache
e arranca o jogo pelo `jogar.ps1`. Inclui seccao em portugues e seccao em ingles.

Ficheiros:
- `Otimizar-Jogar.cmd` — wrapper fino (ASCII, PT/EN) para duplo-clique ou linha de comandos.
- `tools/optimize_play.ps1` — script PowerShell 5.1 que faz o trabalho.
- `docs/OPTIMIZER.md` — este documento.

Liga / Links: [Guia de utilizacao / User guide](UX-GUIDE.md) · [FAQ](FAQ.md) ·
[Known issues](KNOWN_ISSUES.md)

---

## Portugues

### O que faz

1. **GPU** — le `Get-CimInstance Win32_VideoController` (nome, driver, data do driver, VRAM).
   Avisa (sem bloquear) se a GPU nao for AMD, se for AMD mas nao for reconhecida como RDNA1
   (RX 5600/5700) ou se a versao do driver for desconhecida.
2. **RAM / OS** — mostra edicao/versao do Windows, RAM total e versao do PowerShell.
3. **Processos com GPU** — tenta listar os 5 processos que mais usam a GPU com o contador de
   desempenho `\GPU Engine(*)\Utilization Percentage`. E so leitura: **nunca fecha nada**.
   Se os contadores nao existirem (por exemplo Windows nao-ingles ou sem contadores de GPU),
   avisa e continua.
4. **Pasta do jogo** — usa a mesma ordem de deteccao do `jogar.ps1`:
   `-Game` (ou pasta arrastada para cima do `.cmd`) > `game-dir.txt` > registo do launcher
   `HKCU\Software\UFC6-Kyty-Launcher` valor `launch.path_game` > pasta `PPSA23566-app0`
   proxima (na raiz do pacote, `Games\`, `Jogos\`, pasta acima ou `Games\`/`Jogos\` dessa
   pasta). Confirma que existe `eboot.bin`.
5. **Runtime e qualidade** — verifica os ficheiros de runtime do ZIP da release
   (`kyty_emulator.exe`, `jogar.ps1`, `rdna1\ufc6_barycentric_layer.json`, `shaders\`,
   `fsr\`, `shader_map.json`). Se faltar algum, mostra as instrucoes para descarregar e
   extrair o ZIP da release (o repositorio Git so tem scripts, configs e codigo-fonte).
   Mostra o patch visual escolhido e valida o JSON.
6. **Verificacao de patches** — se houver `python` no PATH e `eboot.bin`, corre
   `python tools\verify-patches.py <pasta-do-jogo>`. Mismatches/erros sao apenas avisos
   (nao bloqueiam o arranque).
7. **Pre-carregamento e arranque** — pergunta ou decide o pre-carregamento do cache, corre
   `precarregar-cache.ps1 -Game <pasta> -Quality <qualidade>` num processo separado e depois
   arranca `jogar.ps1 -Game <pasta> -Quality <qualidade>`. Se o `kyty_emulator.exe` ja
   estiver aberto, pergunta explicitamente se quer fechar **apenas** o emulador via
   `jogar.ps1 -ForceClose` (ver limitacoes).

### Qualidade e patch visual

| Qualidade / Quality | Patch visual | Render scale | Notas |
| --- | --- | --- | --- |
| `0.5` | `ufc6-visual-01.004.performance.json` | `0.5` | Mais rapida, imagem mais suave / faster, softer image |
| `0.7` (padrao / default) | `ufc6-visual-01.004.json` | `0.7` | Nitida, recomendada / sharper, recommended |
| `0.8` | `ufc6-visual-01.004.quality08.json` | `0.8` | Experimental, escala original / experimental, original scale |
| `0.9` | `ufc6-visual-01.004.quality09.json` | `0.9` | Experimental, 1728x972, sem medicao / untested |
| `1.0` | `ufc6-visual-01.004.quality10.json` | `1.0` | Experimental nativo 1080p, sem medicao / untested |

### Utilizacao

Duplo-clique em `Otimizar-Jogar.cmd` (usa qualidade `0.7`), ou arrasta a pasta do jogo
(a que contem `eboot.bin`) para cima do `Otimizar-Jogar.cmd`.

Linha de comandos (cmd/PowerShell):

```bat
Otimizar-Jogar.cmd
Otimizar-Jogar.cmd 0.7
Otimizar-Jogar.cmd 0.5 "D:\Jogos\PPSA23566-app0"
Otimizar-Jogar.cmd "D:\Jogos\PPSA23566-app0"
Otimizar-Jogar.cmd -Quality 0.7 -Game "D:\Jogos\PPSA23566-app0"
Otimizar-Jogar.cmd -Game "D:\Jogos\PPSA23566-app0" -NoPrewarm
Otimizar-Jogar.cmd -DryRun
Otimizar-Jogar.cmd -Help
```

Chamada direta do script:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\optimize_play.ps1 -Game "D:\Jogos\PPSA23566-app0" -Quality 0.7
powershell -NoProfile -ExecutionPolicy Bypass -File tools\optimize_play.ps1 -Game "D:\Jogos\PPSA23566-app0" -Quality 0.5 -DryRun
powershell -NoProfile -ExecutionPolicy Bypass -File tools\optimize_play.ps1 -Game "D:\Jogos\PPSA23566-app0" -NoPrewarm
```

Parametros do `tools/optimize_play.ps1`:

| Parametro | Valores | Efeito |
| --- | --- | --- |
| `-Game <pasta>` | pasta com `eboot.bin` | Forca a pasta do jogo (tem prioridade sobre `game-dir.txt`, registo e pastas proximas). |
| `-Quality <q>` | `0.5`, `0.7` (padrao), `0.8`, `0.9`, `1.0` | Escolhe o patch visual / render scale (0.8/0.9/1.0 experimentais). |
| `-NoPrewarm` | interruptor | Salta o pre-carregamento do cache e arranca diretamente. |
| `-DryRun` | interruptor | Mostra o plano e os comandos sem criar logs, sem pre-carregar e sem arrancar o jogo. |

O wrapper `.cmd` aceita ainda as formas curtas `5`, `7`, `8`, `-Quality <q>`, `-Game <pasta>`,
`-NoPrewarm`, `-DryRun`, `-Help`/`/?`, e encaminha interruptores extra para o script.

### Pre-carregamento do cache (prewarm)

- Marcador de cache usado: `_PipelineCache\PPSA23566.bin`.
- Modo interativo (consola normal):
  - cache em falta: pergunta `[S/n]` (padrao sim);
  - cache existente: pergunta `[s/N]` (padrao nao repetir).
- Modo nao-interativo (stdin redirecionado, por exemplo agendado/CI):
  - cache em falta: faz pre-carregamento por defeito;
  - cache existente: salta o pre-carregamento.
- `-NoPrewarm` salta sempre. Em `-DryRun` nunca corre e nunca pergunta: apenas mostra o
  comando que seria usado.
- O pre-carregamento corre num processo PowerShell separado para nao contaminar as variaveis
  de ambiente do jogo (o `precarregar-cache.ps1` liga `KYTY_PRELOAD_ONLY` etc.).
- Se o pre-carregamento falhar, o script avisa e continua para o arranque.

### Emulador ja aberto

Se existir um `kyty_emulator.exe` em execucao, o script:

- em modo interativo, pergunta explicitamente se quer fechar **apenas** o `kyty_emulator.exe`
  atraves de `jogar.ps1 -ForceClose` (nunca fecha browsers nem outras apps);
- se recusares, ou em modo nao-interativo, nao fecha nada e sai com codigo `2`;
- em `-DryRun`, apenas avisa e mostra o comando que seria usado.

Nota: o `jogar.ps1` nao tem um modo "fechar apenas". Por isso, se aceitares, o
`jogar.ps1 -ForceClose` fecha o emulador antigo e **arranca logo o jogo** com a qualidade
escolhida; nesse caminho o pre-carregamento e saltado.

### Logs e codigos de saida

- Em execucao normal: `_Logs\optimize_play_<AAAAmmdd_HHMMSS>.log` (diagnostico e decisoes).
  Os processos filhos continuam a escrever os seus proprios logs:
  `_Logs\precarregar_*.log` e `_Logs\jogar_*.log`.
- Em `-DryRun`: nenhum log e criado (nem a pasta `_Logs`), nenhum pre-carregamento corre e
  nenhum jogo e arrancado.
- Codigos: `0` = OK / `-DryRun` concluido; `1` = erro de preflight (pasta/eboot em falta,
  runtime/patch visual em falta, JSON invalido, argumentos invalidos); `2` = `kyty_emulator.exe`
  ja aberto e nao fechado; caso contrario devolve o codigo do `jogar.ps1`.

### Limitacoes

- Nao inclui nem descarrega o jogo, firmware, chaves nem binarios de runtime; preciso do teu
  dump legal `PPSA23566` 01.004.000 e do ZIP da release extraido.
- GPU/RAM/OS vem de CIM/WMI (`Win32_VideoController`, `Win32_OperatingSystem`,
  `Win32_ComputerSystem`); a VRAM (`AdapterRAM`) pode saturar nos ~4 GB em GPUs maiores e
  adaptadores virtuais podem aparecer na lista. Os avisos de GPU/driver sao informativos e
  nao bloqueiam.
- Os contadores `\GPU Engine(*)\Utilization Percentage` dependem do Windows e do idioma dos
  contadores; se falharem, o script avisa e continua. A lista de processos e apenas leitura.
- A verificacao de patches precisa de Python no PATH e de `eboot.bin`; e non-blocking (o
  `verify-patches.py` sem `--strict` ja devolve avisos para mismatches).
- O pre-carregamento pode demorar varios minutos e exige o emulador fechado.
- `0.8` e experimental. `0.7` continua a ser o padrao recomendado (ver [UX-GUIDE](UX-GUIDE.md)).
- `Otimizar-Jogar.cmd` so encaminha argumentos; nao fecha processos por si proprio.
- Sem caminhos pessoais nos ficheiros; exemplos usam `D:\Jogos\PPSA23566-app0`.

---

## English

### What it does

1. **GPU** — reads `Get-CimInstance Win32_VideoController` (name, driver version/date, VRAM).
   Warns (without blocking) when the GPU is non-AMD, AMD but not recognized as RDNA1
   (RX 5600/5700), or the driver version is unknown.
2. **RAM / OS** — prints Windows edition/version/build, total RAM and PowerShell version.
3. **GPU processes** — tries to list the top 5 GPU-using processes via the
   `\GPU Engine(*)\Utilization Percentage` performance counter. Read-only: **nothing is
   killed or closed**. If the counters are unavailable (non-English Windows or no GPU
   counters), it warns and continues.
4. **Game folder** — same detection order as `jogar.ps1`: `-Game` (or a folder dragged onto
   the `.cmd`) > `game-dir.txt` > launcher registry `HKCU\Software\UFC6-Kyty-Launcher` value
   `launch.path_game` > nearby `PPSA23566-app0` folder (package root, `Games\`, `Jogos\`,
   parent folder, or `Games\`/`Jogos\` under the parent). Verifies `eboot.bin` exists.
5. **Runtime and quality** — checks the Release ZIP runtime files (`kyty_emulator.exe`,
   `jogar.ps1`, `rdna1\ufc6_barycentric_layer.json`, `shaders\`, `fsr\`, `shader_map.json`).
   If anything is missing it prints clear Release ZIP download/extract instructions (the Git
   repo only has scripts, configs and source). Shows the selected visual patch and validates
   its JSON.
6. **Patch verification** — when `python` is on PATH and `eboot.bin` is present, runs
   `python tools\verify-patches.py <game-folder>`. Mismatches/errors are warnings only
   (non-blocking).
7. **Prewarm and launch** — asks (or decides) about cache prewarm, runs
   `precarregar-cache.ps1 -Game <folder> -Quality <quality>` in a separate process, then
   launches `jogar.ps1 -Game <folder> -Quality <quality>`. If `kyty_emulator.exe` is already
   running, it explicitly asks whether to close **only** the emulator via
   `jogar.ps1 -ForceClose` (see limitations).

### Quality and visual patch

| Quality | Visual patch | Render scale | Notes |
| --- | --- | --- | --- |
| `0.5` | `ufc6-visual-01.004.performance.json` | `0.5` | Faster, softer image |
| `0.7` (default) | `ufc6-visual-01.004.json` | `0.7` | Sharper, recommended |
| `0.8` | `ufc6-visual-01.004.quality08.json` | `0.8` | Experimental, original scale |
| `0.9` | `ufc6-visual-01.004.quality09.json` | `0.9` | Experimental, 1728x972, untested |
| `1.0` | `ufc6-visual-01.004.quality10.json` | `1.0` | Experimental native 1080p, untested |

### Usage

Double-click `Otimizar-Jogar.cmd` (uses quality `0.7`), or drag the game folder (the one
containing `eboot.bin`) onto `Otimizar-Jogar.cmd`.

Command line (cmd/PowerShell):

```bat
Otimizar-Jogar.cmd
Otimizar-Jogar.cmd 0.7
Otimizar-Jogar.cmd 0.5 "D:\Games\PPSA23566-app0"
Otimizar-Jogar.cmd "D:\Games\PPSA23566-app0"
Otimizar-Jogar.cmd -Quality 0.7 -Game "D:\Games\PPSA23566-app0"
Otimizar-Jogar.cmd -Game "D:\Games\PPSA23566-app0" -NoPrewarm
Otimizar-Jogar.cmd -DryRun
Otimizar-Jogar.cmd -Help
```

Direct script call:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\optimize_play.ps1 -Game "D:\Games\PPSA23566-app0" -Quality 0.7
powershell -NoProfile -ExecutionPolicy Bypass -File tools\optimize_play.ps1 -Game "D:\Games\PPSA23566-app0" -Quality 0.5 -DryRun
powershell -NoProfile -ExecutionPolicy Bypass -File tools\optimize_play.ps1 -Game "D:\Games\PPSA23566-app0" -NoPrewarm
```

`tools/optimize_play.ps1` parameters:

| Parameter | Values | Effect |
| --- | --- | --- |
| `-Game <folder>` | folder containing `eboot.bin` | Forces the game folder (wins over `game-dir.txt`, registry and nearby folders). |
| `-Quality <q>` | `0.5`, `0.7` (default), `0.8`, `0.9`, `1.0` | Selects the visual patch / render scale (0.8/0.9/1.0 experimental). |
| `-NoPrewarm` | switch | Skips cache prewarm and launches directly. |
| `-DryRun` | switch | Prints the plan and commands without creating logs, prewarming or launching. |

The `.cmd` wrapper also accepts short forms `5`, `7`, `8`, `9`, `10`, `-Quality <q>`, `-Game <folder>`,
`-NoPrewarm`, `-DryRun`, `-Help`/`/?`, and forwards extra switches to the script.

### Cache prewarm

- Cache marker used: `_PipelineCache\PPSA23566.bin`.
- Interactive console:
  - cache missing: asks `[Y/n]` (default yes);
  - cache present: asks `[y/N]` (default no re-run).
- Non-interactive (redirected stdin, e.g. scheduled/CI):
  - cache missing: prewarms by default;
  - cache present: skips prewarm.
- `-NoPrewarm` always skips. `-DryRun` never runs it and never prompts; it only prints the
  command that would be used.
- Prewarm runs in a separate PowerShell process so its environment variables (such as
  `KYTY_PRELOAD_ONLY`) do not leak into the game launch.
- If prewarm fails, the script warns and still launches the game.

### Emulator already running

If a `kyty_emulator.exe` process exists, the script:

- in interactive mode, explicitly asks whether to close **only** `kyty_emulator.exe` through
  `jogar.ps1 -ForceClose` (never browsers or other apps);
- if you decline, or in non-interactive mode, closes nothing and exits with code `2`;
- in `-DryRun`, only warns and prints the command that would be used.

Note: `jogar.ps1` has no close-only mode. So if you accept, `jogar.ps1 -ForceClose` closes
the stale emulator and **launches the game right away** with the selected quality; prewarm
is skipped on that path.

### Logs and exit codes

- Normal run: `_Logs\optimize_play_<YYYYMMDD_HHMMSS>.log` (diagnostics and decisions). Child
  processes keep their own logs: `_Logs\precarregar_*.log` and `_Logs\jogar_*.log`.
- `-DryRun`: no log is created (not even the `_Logs` folder), no prewarm runs, no game is
  launched.
- Exit codes: `0` = OK / `-DryRun` finished; `1` = preflight error (missing game/eboot,
  missing runtime/visual patch, invalid JSON, invalid arguments); `2` = `kyty_emulator.exe`
  already running and not closed; otherwise propagates the `jogar.ps1` exit code.

### Limitations

- Ships no game, firmware, keys or runtime binaries and downloads nothing; you need your own
  legal `PPSA23566` 01.004.000 dump and the extracted Release ZIP.
- GPU/RAM/OS come from CIM/WMI (`Win32_VideoController`, `Win32_OperatingSystem`,
  `Win32_ComputerSystem`); `AdapterRAM` may cap near 4 GB on larger GPUs and virtual adapters
  may be listed. GPU/driver warnings are informational and non-blocking.
- The `\GPU Engine(*)\Utilization Percentage` counters depend on Windows locale and GPU
  counter availability; if they fail, the script warns and continues. The process list is
  read-only.
- Patch verification needs Python on PATH and `eboot.bin`; it is non-blocking
  (`verify-patches.py` without `--strict` already reports mismatches as warnings).
- Prewarm can take several minutes and requires the emulator to be closed.
- `0.8` is experimental. `0.7` remains the recommended default (see [UX-GUIDE](UX-GUIDE.md)).
- `Otimizar-Jogar.cmd` only forwards arguments; it never closes processes itself.
- No personal paths in any file; examples use `D:\Games\PPSA23566-app0`.
