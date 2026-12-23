# Guia de utilizacao / User guide — UFC 6 on AMD RDNA1 (KytyPS5)

Guia passo a passo para utilizadores sem experiencia tecnica. Contem uma seccao em portugues
e uma seccao em ingles (mais abaixo). / Step-by-step guide for non-technical users: Portuguese
section first, English section below.

Liga uteis / Useful links:
- Repo: https://github.com/fernando053/kyty-ufc6-amd-rdna1
- Releases: https://github.com/fernando053/kyty-ufc6-amd-rdna1/releases/latest
- Outros documentos / Other docs: [FAQ](FAQ.md) · [Known issues](KNOWN_ISSUES.md) · [Hair analysis](HAIR-FIDELITY-ANALYSIS.md) · [Fidelity A/B](FIDELITY-AB.md) · [Release checklist](RELEASE-CHECKLIST.md) · [CI-disabled/local validation](ci-disabled/README.md) · [BC6H fix](BC6H-STORAGE-FIX.md) · [BC5 view audit](BC5-VIEW-AUDIT.md) · [HDR/SDR audit](HDR-SDR-COLOR-AUDIT.md) · [Launcher HDR guard](LAUNCHER-HDR-GUARD.md) · [Replacement upgrades](REPLACEMENT-UPGRADES.md) · [Shader runtime B](SHADER-RUNTIME-B.md)

---

## Portugues

### 1. O que precisas (e o que NAO vem no pacote)

- O teu proprio dump de UFC 6 para PS5, obtido legalmente: `PPSA23566`, update `01.004.000`,
  numa pasta que contenha `eboot.bin` (por exemplo `D:\Jogos\PPSA23566-app0`).
- Windows 10/11 x64 com CPU AVX2 e uma GPU AMD RDNA1 (RX 5600 / 5700 / 5700 XT) com driver
  Vulkan (amdvlk / driver AMD).
- Monitor/ecra configurado para 1920x1080 (o jogo arranca em fullscreen).
- **Nao inclui:** ficheiros do jogo, firmware, chaves, `nvngx_dlss.dll` nem ficheiros NVIDIA.
  O projeto nao fornece nem indica onde obter o jogo.

### 2. Descarregar e extrair

1. Abre a pagina de **Releases** (link acima) e descarrega o ZIP da release:
   `kyty-ufc6-amd-rdna1-v1.3.5-AMD-RDNA1.zip`.
   Nao uses o botao **Code > Download ZIP** do GitHub: esse ZIP so tem scripts, configs e
   codigo-fonte, sem o emulador nem o runtime.
2. Clica com o botao direito no ZIP e escolhe **Extrair Tudo / Extract All** para uma pasta nova
   (por exemplo `C:\Jogos\kyty-ufc6-amd-rdna1`).
3. **Nao executes nada de dentro do ZIP.** Mantem todos os ficheiros juntos na mesma pasta;
   nao movas apenas o `.exe` ou os `.dll` para outro sitio.
4. Opcional: verifica o SHA-256 do ZIP contra o `SHA256SUMS.txt` da release.

### 3. Escolher a pasta do jogo

Precisas da pasta que contem `eboot.bin` (normalmente a pasta `PPSA23566-app0` do teu dump
com o update 01.004.000). Esta pasta nao vem no pacote.

O `jogar.ps1`, o `precarregar-cache.ps1` e o `Iniciar-UFC6-AMD.cmd` procuram a pasta por esta
ordem (se `game-dir.txt` faltar ou estiver invalido, os passos seguintes sao tentados
automaticamente):
1. Passar a pasta como argumento ao `Iniciar-UFC6-AMD.cmd` (ou usar `-Game <pasta>`), ou
   arrastar a pasta do jogo para cima do `Iniciar-UFC6-AMD.cmd`. Se indicares a pasta
   directamente, essa pasta tem prioridade.
2. Criar um ficheiro `game-dir.txt` na pasta do pacote com uma unica linha: o caminho completo
   da pasta do jogo (por exemplo `D:\Jogos\PPSA23566-app0`).
3. Abrir o `UFC6-Launcher.exe` uma vez e escolher a pasta do jogo (o launcher guarda o caminho
   no registo do Windows).
4. Ter uma pasta `PPSA23566-app0` ao lado do pacote (ou na pasta acima) tambem funciona como
   deteccao automatica.

### 4. Arrancar o jogo

Ha duas formas principais de arrancar e ambas aplicam o perfil AMD afinado deste pacote
(`KYTY_PORTABILITY_FORCE=1`, FSR 3.1.6, DCE plan roots, skips seguros
`939730bf775eaf46,4136896e866848ff`, patch visual `ufc6-visual-01.004.json`):

- **`UFC6-Launcher.exe`** — o launcher reconstruido aplica o perfil AMD e o patch visual 0.7
  nativamente, quando os ficheiros do pacote estao ao lado do launcher. O toggle HDR fica
  oculto/desativado e o launcher nunca passa `--hdr` (HDR ainda nao validado; ver
  `docs/HDR-SDR-COLOR-AUDIT.md` e `docs/LAUNCHER-HDR-GUARD.md`).
- **`Iniciar-UFC6-AMD.cmd` / `jogar.ps1`** — recomendado quando queres **0.5**, o modo **0.8
  experimental** (`jogar.ps1 -Quality 0.8`) ou opcoes extra (`-Game`, `-DryRun`, `-ForceClose`).

**Opcao A — Launcher `UFC6-Launcher.exe` (duplo-clique)**

1. Duplo-clique em `UFC6-Launcher.exe`.
2. Clica em **CHOOSE GAME / escolher jogo** e escolhe a pasta com `eboot.bin`.
3. Clica em **PLAY**. O launcher reconstruido aplica nativamente o perfil AMD
   (`KYTY_PORTABILITY_FORCE=1`, FSR 3.1.6, DCE plan roots, skips seguros) e usa o patch
   visual 0.7 `ufc6-visual-01.004.json`. O toggle HDR (Display) fica oculto/desativado e
   `--hdr` nunca e passado; usa saida SDR.

**Opcao B — Iniciar-UFC6-AMD.cmd (duplo-clique; recomendado para 0.5/0.8/opcoes extra)**

1. Duplo-clique em `Iniciar-UFC6-AMD.cmd` na pasta extraida.
2. O script verifica se estas na pasta da release (com `kyty_emulator.exe` e `jogar.ps1`) e
   pergunta a qualidade:
   - `[1]` **0.7** — nitida, padrao (recomendado);
   - `[2]` **0.5** — mais rapida, imagem mais suave.
3. Carrega em Enter para usar 0.7 ou escreve `1`, `2`, `0.7` ou `0.5`.
4. O script chama `jogar.ps1 -Quality <q>` e guarda o log em `_Logs\`.

Tambem podes passar a qualidade e/ou a pasta do jogo directamente (formas posicionais ou com
opcoes):

```bat
Iniciar-UFC6-AMD.cmd 0.5
Iniciar-UFC6-AMD.cmd 0.7 "D:\Jogos\PPSA23566-app0"
Iniciar-UFC6-AMD.cmd "D:\Jogos\PPSA23566-app0"
Iniciar-UFC6-AMD.cmd -Quality 0.5 -Game "D:\Jogos\PPSA23566-app0"
Iniciar-UFC6-AMD.cmd -Game "D:\Jogos\PPSA23566-app0" -DryRun
Iniciar-UFC6-AMD.cmd -Help
```

- A pasta passada como argumento (ou arrastada para o `.cmd`) e entregue como `-Game`.
- `-Quality 0.5|0.7|0.8|0.9|1.0` e `-Game <pasta>` tambem sao aceites directamente pelo `.cmd` (0.8/0.9/1.0 experimentais).
- Opcoes extra como `-DryRun` (mostra a pasta do jogo, o patch visual, o log, os caminhos de
  runtime e o comando, sem arrancar nada) ou `-ForceClose` (fecha apenas um `kyty_emulator.exe`
  antigo antes de arrancar) sao passadas ao `jogar.ps1`. Com `-DryRun` e sem qualidade indicada,
  o `.cmd` usa 0.7 sem perguntar.
- O `Iniciar-UFC6-AMD.cmd` **nunca fecha processos automaticamente**. O `-ForceClose` e sempre
  opcional e so atua quando o `jogar.ps1` arranca de facto (nao em `-DryRun`).
- O `.cmd` aceita `0.7`/`0.5`; para o modo **0.8 experimental** usa `jogar.ps1 -Quality 0.8`
  (ou `jogar.cmd -Quality 0.8`).

**Opcao C — jogar.cmd directo**

`jogar.cmd` usa o caminho guardado e a qualidade padrao 0.7. As opcoes avancadas estao em
`jogar.ps1`: `-Game <pasta>`, `-Quality 0.5|0.7|0.8|0.9|1.0` (0.8/0.9/1.0 experimentais), `-Profile <ficheiro>`
(perfil da comunidade, ver abaixo), `-DryRun` (mostra caminhos e comando sem arrancar),
`-ForceClose`.

**Perfis da comunidade (`-Profile`, opcional)**

`jogar.ps1` e `precarregar-cache.ps1` aceitam `-Profile <ficheiro>` (o `jogar.cmd` e o
`precarregar-cache.cmd` encaminham os argumentos; formato e seguranca em
[docs/UFCPROFILE.md](UFCPROFILE.md)). O script valida o perfil com
`python tools/ufcprofile.py validate <ficheiro> --check-files`, usa a qualidade e o patch
visual do perfil e aplica os overrides `env` depois dos valores por defeito. Requer Python 3
(`python`) no PATH; sem Python ou com perfil invalido/adulterado termina com erro claro.

O perfil define a qualidade: nao combines `-Profile` com `-Quality 0.5`/`0.8` (o script rejeita;
usa apenas `-Profile` ou, se quiseres a qualidade por defeito, `-Quality 0.7`). `-DryRun` mostra
o perfil, a qualidade, o patch e o numero de overrides `env`. Exemplos:

```bat
powershell -NoProfile -ExecutionPolicy Bypass -File jogar.ps1 -Profile profiles\fast-05.ufcprofile.json -DryRun
powershell -NoProfile -ExecutionPolicy Bypass -File jogar.ps1 -Profile profiles\fast-05.ufcprofile.json -Game "D:\Jogos\PPSA23566-app0"
precarregar-cache.cmd -Profile profiles\default-07.ufcprofile.json -DryRun
```

### 5. Qualidade 0.7 vs 0.5 (e 0.8 experimental)

| Opcao | Ficheiro de config | Mod de escala ativo | Render interno | Aspecto | FPS tipico (RX 5700 XT, 1080p) |
|---|---|---|---|---|---|
| **0.7** (padrao) | `ufc6-visual-01.004.json` | `Render scale constant 0.7` (`3333333F`) | ~1344x756 + FSR 3.1.6 | Mais nitido | Menus ~60; intro ~56; combate ~59.5 mediana / 60 media |
| **0.5** | `ufc6-visual-01.004.performance.json` | `Render scale constant 0.5 (performance)` (`0000003F`) | ~960x540 + FSR 3.1.6 | Mais suave, mais rapido | Mais FPS em combate; imagem mais macia |
| **0.8** (experimental) | `ufc6-visual-01.004.quality08.json` | `Render scale constant 0.8 (original value)` (`CDCC4C3F`, valor original) | ~1536x864 + FSR 3.1.6 | Mais nitido | ~49-53 em combate (mais pesado que 0.7; nao e o padrao) |
| **0.9** (experimental) | `ufc6-visual-01.004.quality09.json` | `Render scale constant 0.9 (experimental)` (`6666663F`) | ~1728x972 + FSR 3.1.6 | Mais nitido | Sem medicao (mais pesado que 0.8) |
| **1.0** (experimental) | `ufc6-visual-01.004.quality10.json` | `Render scale constant 1.0 (native 1080p)` (`0000803F`) | 1920x1080 nativo (sem upscale) | Mais nitido | Sem medicao (mais pesado que 0.9) |

Os numeros de 0.7 sao com `KYTY_PORTABILITY_FORCE=1` (aplicado pelo launcher e pelo `jogar.ps1`).
Todos usam fullscreen 1920x1080, FSR 3.1.6 com sharpness 0.0 (RCAS desligado), film grain off, sombras High quarter (`KYTY_SHADOW_INTERVAL=1`), resolucao dinamica desligada e **depth of field restaurado** (`No depth of field` desativado; A/B neutro 55.6 vs 55.3 fps).
Podes escolher 0.7 ou 0.5 em cada arranque (0.8/0.9/1.0 experimentais via `jogar.ps1 -Quality 0.8|0.9|1.0`);
nao precisas de editar ficheiros. Os cinco presets incluem o mesmo mod de retarget `Render scale
fixed 0.5 (retarget 08 -> 0x94E3138)` (o nome refere-se ao patch de retarget, nao a escala
final); a escala efetiva e o mod `Render scale constant ...` indicado na tabela. O `jogar.ps1`
avisa se o JSON escolhido nao tiver o mod de escala esperado para a qualidade pedida. O unico
skip de shaders permitido e o par seguro `939730bf775eaf46,4136896e866848ff`.

O pacote traz 45 pares `.spv`/`.meta` com guardas de features/subgrupo nos `.meta`, incluindo
cinco upgrades verificados (`0df40019`, `0e9d8b7f`, `a31f7bf9`, `df673177`, `eaa2e431`) e
guardas apertadas (`46328ab4`/`7defe0f5`/`7646d6f0` min 4, `ba78160c` min 32); nao mistures com
outros conjuntos. As views de storage BC6H usam um espelho raw `RGBA32_UINT`
(`KYTY_BC_STORAGE_ALIAS`, por omissao ligado) que remove o aviso de block storage — mantem-no
ligado. Detalhes: `docs/REPLACEMENT-UPGRADES.md`, `docs/SHADER-RUNTIME-B.md`,
`docs/BC6H-STORAGE-FIX.md`.

### 6. Pre-carregar a cache (recomendado uma vez)

Na primeira vez que o jogo arranca, os shaders e pipelines sao compilados para `_PipelineCache/`,
o que pode causar engasgos/stutter durante alguns minutos. Para reduzir isso:

1. Fecha qualquer `kyty_emulator.exe` que esteja aberto.
2. Duplo-clique em `precarregar-cache.cmd`.
3. O script arranca o emulador em modo de pre-carregamento (`KYTY_PRELOAD_ONLY=1`, sem jogar),
   mostra o progresso e guarda a cache. Usa o mesmo modo base e o mesmo patch visual/qualidade
   do arranque normal (`KYTY_TRINITY_MODE=0`, `ufc6-visual-01.004.json` por defeito, par seguro
   de skips `939730bf775eaf46,4136896e866848ff`, `KYTY_SHADOW_INTERVAL=1`, DCE roots, FSR 3.1.6),
   para aquecer a mesma cache de shaders/pipelines. O modo PS5 Pro (`KYTY_TRINITY_MODE=1`) muda
   os hashes de traducao dos shaders e encheria a cache errada, por isso o pre-carregamento mantem
   sempre `0`. Pode demorar alguns minutos; por defeito para ao fim de 300 segundos
   (`precarregar-cache.ps1 -TimeoutSeconds <segundos>`).
4. Quando terminar, arranca o jogo normalmente com `UFC6-Launcher.exe` ou `Iniciar-UFC6-AMD.cmd`.

A pasta do jogo e resolvida como no passo 3 (tambem podes usar `-Game <pasta>`). Opcoes uteis do
`precarregar-cache.ps1` (o `precarregar-cache.cmd` encaminha os argumentos): `-Game <pasta>`,
`-Quality 0.5|0.7|0.8|0.9|1.0` (escolhe o mesmo preset do jogo; 0.8/0.9/1.0 experimentais), `-Profile <ficheiro>` (perfil da
comunidade, ver Opcao C), `-ReplayThreads <n>`, `-TimeoutSeconds <s>` e `-DryRun` (mostra
caminhos e comando sem arrancar nem criar logs). Exemplo:
`precarregar-cache.cmd -Quality 0.5 -DryRun` ou
`precarregar-cache.cmd -Profile profiles\fast-05.ufcprofile.json -DryRun`. Repete o
pre-carregamento depois de atualizares o pacote, o driver da GPU ou se apagares
`_PipelineCache/`.

### 7. Pastas, logs e diagnosticos

- `_Logs\jogar_AAAAAMMDD_HHMMSS.log` — log do ultimo arranque.
- `_Logs\precarregar_AAAAAMMDD_HHMMSS.log` (e `.log.err`, se existir) — log do pre-carregamento.
- `_PipelineCache\` — cache de shaders/pipelines (podes apagar; sera recriada).
- `_SaveData\`, `_TempData\`, `_Reports\` — saves, temporarios e relatorios do launcher.
- `_Logs\`, `_PipelineCache\`, `_TempData\`, `_SaveData\` podem ser apagados em seguranca.
  **Nao apagues** os `.exe`, `.dll`, `shaders\`, `fsr\`, `rdna1\`, `shader_map.json` nem os JSON
  de configuracao.

Extras opcionais:
- `python tools\bench.py _Logs\jogar_....log` — resumo de FPS do log.
- `powershell -File tools\diagnose.ps1` — cria um ZIP de diagnostico em `_Diagnostics\`.
  Revê o conteudo antes de partilhar (pode conter caminhos do teu PC).

### 8. Erros comuns

| Mensagem / sintoma | Causa provavel | Solucao |
|---|---|---|
| `kyty_emulator.exe is missing` / `Faltam ficheiros de runtime` / `Runtime files are missing` | Estas a correr a partir do ZIP errado (Code ZIP) ou de dentro do ZIP, ou a extraccao esta incompleta | Descarrega o **ZIP da Release**, extrai tudo com **Extrair Tudo** para uma pasta nova e corre o `.cmd`/launcher de dentro dessa pasta |
| `Pasta do jogo nao encontrada` | Pasta do jogo nao definida ou sem `eboot.bin` | Escolhe a pasta no launcher, cria `game-dir.txt`, passa a pasta ao `Iniciar-UFC6-AMD.cmd`/usa `-Game`, ou coloca `PPSA23566-app0` ao lado do pacote; confirma que a pasta tem `eboot.bin` (update 01.004.000) |
| `Ja existe um kyty_emulator.exe aberto` (codigo 2) | Ja ha uma instancia do emulador aberta (por vezes esquecida em segundo plano) | Fecha o jogo/emulador existente (Gestor de Tarefas se necessario) e tenta outra vez. Usa so uma instancia. Se quiseres, `jogar.ps1 -ForceClose` fecha apenas o emulador; o wrapper nunca fecha nada sozinho |
| O launcher "nao faz nada" | Instancia antiga do emulador ainda aberta ou pasta errada | Fecha `kyty_emulator.exe`, confirma a pasta com `eboot.bin` e tenta novamente |
| Ecrã preso na intro / ecra de titulo | Duas instancias do emulador, instancia antiga presa, ou shader skips extra adicionados | Fecha todas as instancias de `kyty_emulator.exe`, usa o `jogar.ps1`/JSONs originais do pacote e nao acrescentes skips de shaders. Mantem apenas `939730bf775eaf46,4136896e866848ff` |
| Cabelo branco / texturas a piscar / pele palida | Config/patch de outra versao ou skips proibidos (`5429ea1e`, `0df40019`) | Usa os ficheiros do mesmo pacote sem alteracoes; nao saltes esses compute shaders (os `5429ea1e` incluidos ja atenuam glint x0.25/R x0.5 nas 3 interfaces, os skin shaders fixos r20b-fixed 2398a94b/72122c80 e cinco upgrades seguem no pacote, e as views BC6H usam o espelho raw com `KYTY_BC_STORAGE_ALIAS` ligado por omissao) |
| FPS baixos ou imagem demasiado suave | Cache fria, apps a usar a GPU, ou escala 0.7 | Corre `precarregar-cache.cmd`, fecha browsers/OBS/outras apps pesadas e escolhe a qualidade 0.5 |
| Aviso do Windows SmartScreen | Binarios nao assinados (projeto comunitario) | Usa apenas a release oficial; confirma o SHA-256. Em "Mais informacoes" podes escolher "Executar mesmo assim" se confiares na origem |
| Crash / ecra negro | Driver Vulkan/GPU ou ficheiros de versoes diferentes | Atualiza/verifica o driver AMD (amdvlk/driver AMD), usa os ficheiros todos do mesmo pacote e anexa o log mais recente num issue |
| `Faltam ficheiros de runtime: ...` vindo do `jogar.ps1` | Extraccao incompleta (falta `shaders`, `fsr`, `rdna1` ou `shader_map.json`) | Volta a extrair o ZIP da release para uma pasta nova, mantendo tudo junto |
| `Patch visual em falta` / `Patch visual invalido` | JSON do preset 0.7/0.5 apagado, corrompido ou de outro pacote | Volta a extrair o ZIP da release e mantem `ufc6-visual-01.004.json` e `ufc6-visual-01.004.performance.json` juntos |
| `Perfil nao encontrado` / `Perfil .ufcprofile invalido` | Caminho `-Profile` errado, ficheiro apagado/corrompido, chave de ambiente proibida, hash de patch errado ou skip de shaders fora do par aprovado | Confirma o caminho e valida com `python tools\ufcprofile.py validate <ficheiro> --check-files`; usa so perfis revistos (o par aprovado e o unico skip aceite) |
| `Perfil .ufcprofile requer Python 3` | `python` nao esta no PATH | Instala Python 3 ou arranca sem `-Profile` (qualidade por `-Quality`) |
| `-Profile e -Quality ... nao podem ser combinados` | Tentaste juntar `-Profile` com `-Quality 0.5`/`0.8` | Usa apenas `-Profile` (o perfil ja define a qualidade); `-Quality 0.7` por defeito e aceite |

### 9. Ainda com problemas?

Abre um issue no GitHub com: modelo da GPU e versao do driver, versao da release e update do
jogo, o que aconteceu, e o log mais recente de `_Logs\` ou o ZIP do `tools\diagnose.ps1`.
Revê sempre o log/ZIP para remover caminhos pessoais antes de publicar. **Nunca** envies dumps
do jogo, firmware, chaves ou credenciais PSN.

---

## English

### 1. What you need (and what is NOT included)

- Your own legally obtained UFC 6 PS5 dump: `PPSA23566`, update `01.004.000`, in a folder that
  contains `eboot.bin` (for example `D:\Games\PPSA23566-app0`).
- Windows 10/11 x64 with an AVX2 CPU and an AMD RDNA1 GPU (RX 5600 / 5700 / 5700 XT) with a
  Vulkan driver (amdvlk / AMD driver).
- A 1920x1080 display (the game runs fullscreen).
- **Not included:** game files, firmware, keys, `nvngx_dlss.dll` or any NVIDIA files. This
  project does not provide or link to the game.

### 2. Download and extract

1. Open the **Releases** page (link at the top) and download the release ZIP:
   `kyty-ufc6-amd-rdna1-v1.3.5-AMD-RDNA1.zip`.
   Do not use GitHub's **Code > Download ZIP**: that archive only contains scripts, configs
   and source, without the emulator or runtime.
2. Right-click the ZIP and choose **Extract All** into a new folder (for example
   `C:\Games\kyty-ufc6-amd-rdna1`).
3. **Do not run anything from inside the ZIP.** Keep all files together in the same folder;
   do not move only the `.exe` or `.dll` files elsewhere.
4. Optional: check the ZIP SHA-256 against `SHA256SUMS.txt` in the release assets.

### 3. Select the game folder

You need the folder containing `eboot.bin` (normally the `PPSA23566-app0` folder of your
01.004.000 dump). It does not ship with this package.

`jogar.ps1`, `precarregar-cache.ps1` and `Iniciar-UFC6-AMD.cmd` look for the folder in this order
(if `game-dir.txt` is missing or invalid, the next fallbacks are tried automatically):
1. Pass the folder as an argument to `Iniciar-UFC6-AMD.cmd` (or use `-Game <path>`), or drag
   the game folder onto `Iniciar-UFC6-AMD.cmd`. An explicit folder argument takes priority.
2. Create a `game-dir.txt` file in the package folder with a single line: the full path of the
   game folder (for example `D:\Games\PPSA23566-app0`).
3. Open `UFC6-Launcher.exe` once and select the game folder (the launcher saves the path in
   the Windows registry).
4. Having a `PPSA23566-app0` folder next to the package (or in the parent folder) also works as
   automatic detection.

### 4. Start the game

There are two primary launch paths and both apply this package's tuned AMD profile
(`KYTY_PORTABILITY_FORCE=1`, FSR 3.1.6, DCE plan roots, safe skips
`939730bf775eaf46,4136896e866848ff`, visual patch `ufc6-visual-01.004.json`):

- **`UFC6-Launcher.exe`** — the rebuilt launcher applies the AMD profile and 0.7 visual patch
  natively when the package files sit beside it. Its HDR toggle is hidden/disabled and it never
  passes `--hdr` (HDR is not validated; see `docs/HDR-SDR-COLOR-AUDIT.md` and
  `docs/LAUNCHER-HDR-GUARD.md`).
- **`Iniciar-UFC6-AMD.cmd` / `jogar.ps1`** — recommended when you want **0.5**, experimental
  **0.8** (`jogar.ps1 -Quality 0.8`) or extra options (`-Game`, `-DryRun`, `-ForceClose`).

**Option A — `UFC6-Launcher.exe` (double-click)**

1. Double-click `UFC6-Launcher.exe`.
2. Click **CHOOSE GAME** and select the folder containing `eboot.bin`.
3. Click **PLAY**. The rebuilt launcher applies the AMD profile natively
   (`KYTY_PORTABILITY_FORCE=1`, FSR 3.1.6, DCE plan roots, safe skips) and uses the 0.7
   visual patch `ufc6-visual-01.004.json`. The Display > HDR toggle is hidden/disabled and
   `--hdr` is never passed; keep SDR output.

**Option B — Iniciar-UFC6-AMD.cmd (double-click; recommended for 0.5/0.8/extra options)**

1. Double-click `Iniciar-UFC6-AMD.cmd` inside the extracted folder.
2. The script checks that you are in the release folder (with `kyty_emulator.exe` and
   `jogar.ps1`) and asks for quality:
   - `[1]` **0.7** — sharper, default (recommended);
   - `[2]` **0.5** — faster, softer image.
3. Press Enter for 0.7, or type `1`, `2`, `0.7` or `0.5`.
4. The script runs `jogar.ps1 -Quality <q>` and writes the log to `_Logs\`.

You can also pass the quality and/or game folder directly (positional or named forms):

```bat
Iniciar-UFC6-AMD.cmd 0.5
Iniciar-UFC6-AMD.cmd 0.7 "D:\Games\PPSA23566-app0"
Iniciar-UFC6-AMD.cmd "D:\Games\PPSA23566-app0"
Iniciar-UFC6-AMD.cmd -Quality 0.5 -Game "D:\Games\PPSA23566-app0"
Iniciar-UFC6-AMD.cmd -Game "D:\Games\PPSA23566-app0" -DryRun
Iniciar-UFC6-AMD.cmd -Help
```

- A folder argument (or a folder dragged onto the `.cmd`) is passed as `-Game`.
- `-Quality 0.5|0.7|0.8|0.9|1.0` and `-Game <path>` are also accepted directly by the `.cmd` (0.8/0.9/1.0 experimental).
- Extra switches such as `-DryRun` (print the game folder, visual patch, log, runtime paths and
  command without launching anything) or `-ForceClose` (close only a stale `kyty_emulator.exe`
  first) are forwarded to `jogar.ps1`. With `-DryRun` and no quality given, the `.cmd` uses 0.7
  without prompting.
- `Iniciar-UFC6-AMD.cmd` **never closes processes automatically**. `-ForceClose` is always
  optional and only runs when `jogar.ps1` actually launches (not with `-DryRun`).
- The `.cmd` accepts `0.7`/`0.5`; for experimental **0.8** use `jogar.ps1 -Quality 0.8`
  (or `jogar.cmd -Quality 0.8`).

**Option C — jogar.cmd directly**

`jogar.cmd` uses the saved game path and default quality 0.7. Advanced options live in
`jogar.ps1`: `-Game <path>`, `-Quality 0.5|0.7|0.8|0.9|1.0` (0.8/0.9/1.0 experimental), `-Profile <file>`
(community profile, see below), `-DryRun` (print paths and command without launching),
`-ForceClose`.

**Community profiles (`-Profile`, optional)**

`jogar.ps1` and `precarregar-cache.ps1` accept `-Profile <file>` (`jogar.cmd` and
`precarregar-cache.cmd` forward arguments; format and security in
[docs/UFCPROFILE.md](UFCPROFILE.md)). The script validates the profile with
`python tools/ufcprofile.py validate <file> --check-files`, uses the profile's quality and
visual patch, and applies `env` overrides after the script defaults. It requires Python 3
(`python`) on PATH; without Python or with an invalid/tampered profile it stops with a clear
error.

The profile sets the quality: do not combine `-Profile` with `-Quality 0.5`/`0.8` (the script
rejects it; use `-Profile` alone or, for the default quality, `-Quality 0.7`). `-DryRun` shows
the profile, quality, patch and number of `env` overrides. Examples:

```bat
powershell -NoProfile -ExecutionPolicy Bypass -File jogar.ps1 -Profile profiles\fast-05.ufcprofile.json -DryRun
powershell -NoProfile -ExecutionPolicy Bypass -File jogar.ps1 -Profile profiles\fast-05.ufcprofile.json -Game "D:\Games\PPSA23566-app0"
precarregar-cache.cmd -Profile profiles\default-07.ufcprofile.json -DryRun
```

### 5. Quality 0.7 vs 0.5 (and experimental 0.8)

| Option | Config file | Active scale mod | Internal render | Look | Typical fps (RX 5700 XT, 1080p) |
|---|---|---|---|---|---|
| **0.7** (default) | `ufc6-visual-01.004.json` | `Render scale constant 0.7` (`3333333F`) | ~1344x756 + FSR 3.1.6 | Sharper | Menus ~60; intro ~56; fights ~59.5 median / 60 mean |
| **0.5** | `ufc6-visual-01.004.performance.json` | `Render scale constant 0.5 (performance)` (`0000003F`) | ~960x540 + FSR 3.1.6 | Softer, faster | Higher fight fps; softer image |
| **0.8** (experimental) | `ufc6-visual-01.004.quality08.json` | `Render scale constant 0.8 (original value)` (`CDCC4C3F`, original value) | ~1536x864 + FSR 3.1.6 | Sharper | ~49-53 in fights (heavier than 0.7; not default) |
| **0.9** (experimental) | `ufc6-visual-01.004.quality09.json` | `Render scale constant 0.9 (experimental)` (`6666663F`) | ~1728x972 + FSR 3.1.6 | Sharper | Not measured (heavier than 0.8) |
| **1.0** (experimental) | `ufc6-visual-01.004.quality10.json` | `Render scale constant 1.0 (native 1080p)` (`0000803F`) | native 1920x1080 (no upscale) | Sharper | Not measured (heavier than 0.9) |

The 0.7 numbers are with `KYTY_PORTABILITY_FORCE=1` (applied by both the launcher and `jogar.ps1`).
All use 1920x1080 fullscreen output, FSR 3.1.6 sharpness 0.0 (RCAS off), film grain off, full shadows (`KYTY_SHADOW_INTERVAL=1`), dynamic resolution off and **depth of field restored** (`No depth of field` disabled; neutral A/B 55.6 vs 55.3 fps).
You can choose 0.7 or 0.5 on each launch (experimental 0.8/0.9/1.0 via `jogar.ps1 -Quality 0.8|0.9|1.0`); no file
editing needed. All five presets include the same retarget mod `Render scale fixed 0.5
(retarget 08 -> 0x94E3138)` (its name refers to the retarget patch, not the final scale); the
effective scale is the `Render scale constant ...` mod listed above. `jogar.ps1` warns if the
selected JSON does not contain the scale mod expected for the requested quality. The only
permitted shader skip is the safe pair `939730bf775eaf46,4136896e866848ff`.

The package ships 45 `.spv`/`.meta` pairs with per-pair feature/subgroup `.meta` guards, including
five verified upgrades (`0df40019`, `0e9d8b7f`, `a31f7bf9`, `df673177`, `eaa2e431`) and tightened
guards (`46328ab4`/`7defe0f5`/`7646d6f0` min 4, `ba78160c` min 32); do not mix with other sets.
BC6H storage views use a raw `RGBA32_UINT` alias mirror (`KYTY_BC_STORAGE_ALIAS`, default on) that
removes the block-storage warning — leave it on. Details: `docs/REPLACEMENT-UPGRADES.md`,
`docs/SHADER-RUNTIME-B.md`, `docs/BC6H-STORAGE-FIX.md`.

### 6. Prewarm the cache (recommended once)

On the first launch, shaders and pipelines are compiled into `_PipelineCache/`, which can
cause stutter for a while. To reduce that:

1. Close any running `kyty_emulator.exe`.
2. Double-click `precarregar-cache.cmd`.
3. The script starts the emulator in preload-only mode (`KYTY_PRELOAD_ONLY=1`, no gameplay),
   shows progress and saves the cache. It uses the same base mode and visual patch/quality as a
   normal launch (`KYTY_TRINITY_MODE=0`, `ufc6-visual-01.004.json` by default, safe skip pair
   `939730bf775eaf46,4136896e866848ff`, `KYTY_SHADOW_INTERVAL=1`, DCE roots, FSR 3.1.6) so it
   warms the same shader/pipeline cache. PS5 Pro mode (`KYTY_TRINITY_MODE=1`) changes shader
   translation hashes and would fill the wrong cache, so prewarm always keeps it at `0`. It can
   take a few minutes; it stops after 300 seconds by default
   (`precarregar-cache.ps1 -TimeoutSeconds <seconds>`).
4. When it finishes, launch the game normally with `UFC6-Launcher.exe` or
   `Iniciar-UFC6-AMD.cmd`.

The game folder is resolved as in step 3 (you can also use `-Game <path>`). Useful
`precarregar-cache.ps1` options (`precarregar-cache.cmd` forwards arguments): `-Game <path>`,
`-Quality 0.5|0.7|0.8|0.9|1.0` (matches the game preset; 0.8/0.9/1.0 experimental), `-Profile <file>` (community profile, see
Option C), `-ReplayThreads <n>`, `-TimeoutSeconds <s>` and `-DryRun` (print paths and command
without launching or creating logs). Example: `precarregar-cache.cmd -Quality 0.5 -DryRun` or
`precarregar-cache.cmd -Profile profiles\fast-05.ufcprofile.json -DryRun`. Re-run the prewarm
after updating the package, the GPU driver, or if you delete `_PipelineCache/`.

### 7. Folders, logs and diagnostics

- `_Logs\jogar_YYYYMMDD_HHMMSS.log` — latest launch log.
- `_Logs\precarregar_YYYYMMDD_HHMMSS.log` (and `.log.err`, if present) — prewarm log.
- `_PipelineCache\` — shader/pipeline cache (safe to delete; rebuilt automatically).
- `_SaveData\`, `_TempData\`, `_Reports\` — saves, temporary files and launcher reports.
- `_Logs\`, `_PipelineCache\`, `_TempData\` and `_SaveData\` can be deleted safely.
  **Do not delete** the `.exe`, `.dll`, `shaders\`, `fsr\`, `rdna1\`, `shader_map.json` or the
  config JSON files.

Optional extras:
- `python tools\bench.py _Logs\jogar_....log` — summarize fps from a log.
- `powershell -File tools\diagnose.ps1` — build a diagnostics ZIP in `_Diagnostics\`.
  Review its contents before sharing (it may contain paths from your PC).

### 8. Common errors

| Message / symptom | Likely cause | Fix |
|---|---|---|
| `kyty_emulator.exe is missing` / `Runtime files are missing` | Running from the wrong ZIP (Code ZIP), from inside the ZIP, or incomplete extraction | Download the **Release ZIP**, use **Extract All** into a new folder, and run the `.cmd`/launcher from inside that folder |
| `Pasta do jogo nao encontrada` (game folder not found) | Game folder not configured or missing `eboot.bin` | Select the folder in the launcher, create `game-dir.txt`, pass the folder to `Iniciar-UFC6-AMD.cmd`/use `-Game`, or place `PPSA23566-app0` next to the package; make sure it contains `eboot.bin` (update 01.004.000) |
| `Ja existe um kyty_emulator.exe aberto` (exit code 2) | Another emulator instance is already running (sometimes left in the background) | Close the existing game/emulator (Task Manager if needed) and try again. Run only one instance. If you want, `jogar.ps1 -ForceClose` closes only the emulator; the wrapper never kills anything by itself |
| Launcher "does nothing" | Stale emulator instance or wrong folder | Close `kyty_emulator.exe`, check the folder with `eboot.bin`, try again |
| Stuck on the intro / title screen | Two emulator instances, a stuck old instance, or extra shader skips | Close every `kyty_emulator.exe`, use the shipped `jogar.ps1`/JSON files, and do not add shader skips. Keep only `939730bf775eaf46,4136896e866848ff` |
| White hair / flickering textures / pale skin | Config/patch from another version or forbidden skips (`5429ea1e`, `0df40019`) | Use the unchanged files from the same release; do not skip those compute shaders (the shipped `5429ea1e` files already attenuate glint x0.25/R x0.5 for all 3 interfaces, the fixed r20b-fixed skin shaders 2398a94b/72122c80 and five upgrades are included, and BC6H views use the raw alias mirror with `KYTY_BC_STORAGE_ALIAS` default on) |
| Low fps or image too soft | Cold cache, GPU-heavy apps, or 0.7 scale | Run `precarregar-cache.cmd`, close browsers/OBS/other heavy apps and choose quality 0.5 |
| Windows SmartScreen warning | Unsigned binaries (community project) | Use only the official release and verify the SHA-256. Under "More info" you can choose "Run anyway" if you trust the source |
| Crash / black screen | Vulkan/GPU driver or mismatched package files | Update/check the AMD driver (amdvlk/AMD driver), use all files from the same release, and attach the newest log to an issue |
| `Faltam ficheiros de runtime: ...` from `jogar.ps1` | Incomplete extraction (missing `shaders`, `fsr`, `rdna1` or `shader_map.json`) | Re-extract the Release ZIP into a new folder, keeping everything together |
| `Patch visual em falta` / `Patch visual invalido` | 0.7/0.5 preset JSON deleted, corrupted or from another package | Re-extract the Release ZIP and keep `ufc6-visual-01.004.json` and `ufc6-visual-01.004.performance.json` together |
| `Perfil nao encontrado` / `Perfil .ufcprofile invalido` | Wrong `-Profile` path, deleted/corrupted file, forbidden env key, wrong patch hash or shader skip outside the approved pair | Check the path and validate with `python tools\ufcprofile.py validate <file> --check-files`; only use reviewed profiles (the approved pair is the only accepted skip) |
| `Perfil .ufcprofile requer Python 3` | `python` is not on PATH | Install Python 3 or launch without `-Profile` (quality via `-Quality`) |
| `-Profile e -Quality ... nao podem ser combinados` | You combined `-Profile` with `-Quality 0.5`/`0.8` | Use `-Profile` alone (the profile already sets the quality); default `-Quality 0.7` is accepted |

### 9. Still stuck?

Open a GitHub issue with: GPU model and driver version, release version and game update,
what happened, and the newest `_Logs\` log or the ZIP from `tools\diagnose.ps1`.
Always review the log/ZIP and remove personal paths before posting. **Never** upload game
dumps, firmware, keys or PSN credentials.
