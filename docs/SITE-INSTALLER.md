# Site, instalador portátil e cartão de comparação / Site, portable helper and comparison card

Documentação dos três extras desta entrega: o site estático em `docs/site/`, o helper portátil
`Instalar-UFC6-AMD.cmd` / `Instalar-UFC6-AMD.ps1` e a ferramenta `tools/creator_card.py`.
Texto em português primeiro, inglês mais abaixo. / Portuguese first, English below.

Nada aqui contém ficheiros do jogo, chaves, firmware ou caminhos pessoais. O projeto continua a
exigir o teu próprio dump legal de UFC 6 (`PPSA23566`, update `01.004.000`, pasta com `eboot.bin`).
Links úteis: [repositório](https://github.com/fernando053/kyty-ufc6-amd-rdna1) ·
[releases](https://github.com/fernando053/kyty-ufc6-amd-rdna1/releases/latest) ·
[issues](https://github.com/fernando053/kyty-ufc6-amd-rdna1/issues).

---

## Português

### 1. Site estático (`docs/site/`)

Ficheiros:

| Ficheiro | Conteúdo |
|---|---|
| `docs/site/index.html` | Visão geral, tabela de desempenho honesta, setup (launcher e bypass FORCE), resumo da compatibilidade, resumo da camada barycentric, problemas comuns e avisos legais. |
| `docs/site/compat.html` | Tabela de compatibilidade (RX 5700 XT verificado; outras RDNA1 procuradas; RDNA2+/NVIDIA não suportados), requisitos de sistema e jogo, matriz de funcionalidades e guia para enviar um relatório. |
| `docs/site/how-it-works.html` | Pipeline de render, explicação detalhada da camada barycentric RDNA1 (reescrita SPIR-V `SPV_KHR_fragment_shader_barycentric` → `SPV_AMD_shader_explicit_vertex_parameter`), perfil FORCE, resultados A/B e licenciamento/fontes. |
| `docs/site/style.css` | Tema escuro (vermelho/âmbar AMD), layout responsivo, apenas CSS; sem fontes externas, sem JavaScript, sem trackers. |

Notas:

- O site é 100% estático e autocontido: nenhum script, analytics, pixel, CDN ou fonte externa.
  Os únicos links externos apontam para o GitHub (repositório, releases, issues, ficheiros de
  licença/avisos e o build upstream Womack1127/KytyPS5-UFC6), como pedido.
- Os links internos são relativos (`index.html`, `compat.html`, `how-it-works.html`,
  `style.css`), por isso funcionam quer o GitHub Pages publique `docs/site/` na raiz quer numa
  subpasta (por exemplo `https://<user>.github.io/kyty-ufc6-amd-rdna1/`).
- O link de download usado em todas as páginas é
  `https://github.com/fernando053/kyty-ufc6-amd-rdna1/releases/latest`.
- A tabela de desempenho usa apenas números medidos/documentados: 0.7 + FORCE ≈ 59.5 fps mediana /
  60.0 média na luta, intro ≈ 56 fps, 0.8 experimental ≈ 49–53 fps (uma execução), 0.5 mais
  rápida/suave sem número fixo inventado; baseline 0.7 sem FORCE ≈ 43.8 mediana / 41.6 média.
- Como publicar (GitHub Pages): nas definições do repositório, escolher **Pages → Build and
  deployment → Deploy from a branch**, branch `main`, pasta `/docs` e abrir `/site/`; ou usar um
  workflow de Pages que copie `docs/site/` para a raiz do site. Não foi adicionado nenhum
  workflow novo nesta alteração (fora do âmbito). Não há imagens do jogo no site; o visual é
  feito com CSS e SVG inline.

### 2. Helper portátil (`Instalar-UFC6-AMD.cmd` / `Instalar-UFC6-AMD.ps1`)

Objetivo: instalar/atualizar/manter a pasta portátil **sem administrador**, sem descarregar nem
executar nada automaticamente e sem arrancar o jogo. Compatível com Windows PowerShell 5.1 e
PowerShell 7+.

O `.cmd` é apenas um wrapper amigável que chama o `.ps1` com
`powershell -NoProfile -ExecutionPolicy Bypass -File`. Podes usar qualquer um dos dois.

#### Verificação inicial (sempre, exceto `-Help`)

O helper confirma que a pasta contém os ficheiros de runtime da release:

- `kyty_emulator.exe`, `UFC6-Launcher.exe`, `jogar.ps1`, `Iniciar-UFC6-AMD.cmd`
- `shader_map.json`, `ufc6-visual-01.004.json`, `ufc6-visual-01.004.performance.json`,
  `ufc6-visual-01.004.quality08.json`, `ufc6-visual-01.004.quality09.json`, `ufc6-visual-01.004.quality10.json`
- `rdna1\ufc6_barycentric_layer.json`, `rdna1\ufc6_barycentric_layer.dll`
- pastas `shaders\` (com pelo menos um `*.spv`) e `fsr\`

Se faltar algo, mostra a lista do que falta, explica que o botão **Code > Download ZIP** do GitHub
só tem scripts/configs/fonte e indica o link da release para descarregar o ZIP de runtime e extrair
tudo para uma pasta nova. Nesse caso termina com código `1`.

#### Opções

| Opção | O que faz |
|---|---|
| `-DryRun` | Mostra o plano completo sem alterar nada, sem rede e sem perguntas. Pode ser combinado com as outras opções para pré-visualizar. |
| `-CheckUpdate` | Consulta `https://api.github.com/repos/fernando053/kyty-ufc6-amd-rdna1/releases/latest` com `Invoke-RestMethod` (TLS 1.2, `TimeoutSec 15`, `try/catch`). Mostra apenas a versão local (`version.txt`), o tag/nome da última release e o URL. Não descarrega nem executa nada. Se a rede/API falhar, mostra um aviso e o URL da página de releases. |
| `-CreateShortcut` | Cria um atalho `UFC 6 - KytyPS5 AMD RDNA1.lnk` no Desktop (via `WScript.Shell`) cujo destino é `Iniciar-UFC6-AMD.cmd` desta pasta, com `WorkingDirectory` na pasta do pacote e ícone do `UFC6-Launcher.exe` (se existir). |
| `-CleanCaches` | Apaga apenas as pastas de cache/log que existam nesta pasta: `_Logs`, `_PipelineCache`, `_TempData`, `_SaveData`, `_Textures`, `_DownloadData`, `_Diagnostics`. Mostra a lista e pede confirmação `[y/N]`. Nunca apaga mais nada; ignora links/reparse points; avisa que `_SaveData` pode conter saves. |
| `-Uninstall` | Remove o atalho criado por este helper **apenas se** o destino apontar para `Iniciar-UFC6-AMD.cmd` desta pasta; se apontar para outro sítio, avisa e não toca. Pede confirmação `[y/N]`. Combinado com `-CleanCaches`, apaga também as caches (com a confirmação própria). Não apaga o pacote nem os binários. |
| `-DesktopDir <pasta>` | Opcional/avançado: usa outra pasta em vez do Desktop para o atalho (útil para testes herméticos). Por defeito usa `[Environment]::GetFolderPath('Desktop')`. |
| `-Help` (o wrapper `.cmd` aceita também `-?`, `/?`, `-h`, `--help`) | Mostra a ajuda e sai com `0`. |
| (sem opções) | Mostra o estado (pasta, versão local, runtime OK) e um resumo das opções. |

Exemplos:

```bat
Instalar-UFC6-AMD.cmd
Instalar-UFC6-AMD.cmd -DryRun
Instalar-UFC6-AMD.cmd -DryRun -CheckUpdate -CreateShortcut -CleanCaches
Instalar-UFC6-AMD.cmd -CheckUpdate
Instalar-UFC6-AMD.cmd -CreateShortcut
Instalar-UFC6-AMD.cmd -CleanCaches
Instalar-UFC6-AMD.cmd -Uninstall -CleanCaches
Instalar-UFC6-AMD.cmd -Help

powershell -NoProfile -ExecutionPolicy Bypass -File Instalar-UFC6-AMD.ps1 -DryRun
powershell -NoProfile -ExecutionPolicy Bypass -File Instalar-UFC6-AMD.ps1 -DryRun -Uninstall
```

Fluxo típico de atualização (manual, sem download automático):

1. `Instalar-UFC6-AMD.cmd -CheckUpdate` &rarr; vê o tag e o URL da última release.
2. Descarrega o ZIP de runtime manualmente para uma pasta nova e extrai tudo com **Extract All**
   (não corras nada de dentro do ZIP; não uses o Download ZIP do código-fonte).
3. Copia/define `game-dir.txt` se usares esse método e corre `Instalar-UFC6-AMD.cmd -CreateShortcut`
   na pasta nova (o atalho passa a apontar para a nova cópia; se o antigo apontar para outra pasta,
   o helper avisa que vai substituir).
4. Opcional: `precarregar-cache.cmd` para aquecer a cache e/ou `Instalar-UFC6-AMD.cmd -CleanCaches`
   na pasta antiga para libertar espaço (com confirmação).

Segurança e limites:

- Não pede elevação, não escreve no registo do Windows, não altera pastas do sistema nem o
  PowerShell policy do sistema. O `.cmd` usa `-ExecutionPolicy Bypass` apenas para o processo.
- Não descarrega, extrai nem executa releases; o `-CheckUpdate` é só leitura (`releases/latest`).
- Não arranca o jogo nem toca no dump do jogo; não mexe nos `.exe`, `.dll`, `shaders\`, `fsr\`,
  `rdna1\`, `shader_map.json` ou presets visuais.
- `-DryRun` não faz rede, não cria pastas/atalhos e não pede input.
- `-CleanCaches` destrói `_SaveData` se confirmado; faz backup se te importares com os saves.
- O helper não valida o SHA-256 do ZIP; verifica manualmente contra `SHA256SUMS.txt` da release.
- Depende de `WScript.Shell` para `.lnk` (incluído no Windows) e da API pública do GitHub para
  `-CheckUpdate` (sujeita a limites de taxa/rede; falha de forma graciosa).
- `-CheckUpdate` devolve código `1` se a consulta falhar; as ações locais pedidas continuam a ser
  executadas. Cancelar uma confirmação não é erro (código `0`).

### 3. Cartão de comparação (`tools/creator_card.py`)

Gera um PNG estático lado a lado a partir de duas capturas de ecrã e etiquetas — por exemplo
`0.5` vs `0.7`, ou `0.7 sem FORCE` vs `0.7 + FORCE` — com FPS, título, subtítulo e rodapé de
atribuição opcionais. Requer **Pillow** (`PIL`); se não estiver instalado, mostra uma mensagem
curta com `python -m pip install Pillow` e sai com código `2` (sem traceback).

```bat
python tools/creator_card.py 05.png 07_force.png ^
  --left-label "0.5 - softer / faster" --right-label "0.7 + FORCE - default" ^
  --left-fps "faster, softer" --right-fps "59.5 median / 60 mean" ^
  --title "UFC 6 on RX 5700 XT: 0.5 vs 0.7 + FORCE" ^
  --footer "RX 5700 XT / amdvlk 26.12.1 / 1920x1080 - BYO game dump" ^
  --output ufc6-comparison.png

python tools/creator_card.py a.png b.png ^
  --left-label "0.7 without FORCE" --right-label "0.7 + FORCE" ^
  --left-fps "~43.8 fps median" --right-fps "~59.5 fps median / 60 mean" ^
  -o 0.7-vs-force.png

python tools/creator_card.py --selftest
```

Opções principais:

| Opção | Descrição |
|---|---|
| `LEFT RIGHT` | Duas imagens de entrada (PNG/JPG/WebP/etc.; qualquer proporção, é feito *contain* com letterbox escuro). |
| `-o`, `--output` | PNG de saída (por defeito `ufc6-comparison.png`; se não tiver extensão, acrescenta `.png`; outras extensões dão erro). |
| `--left-label`, `--right-label` | Etiquetas por cima de cada painel (por defeito: nome do ficheiro sem extensão, só o basename). |
| `--left-fps`, `--right-fps` | Emblemas opcionais de FPS (pílula âmbar). |
| `--title`, `--subtitle` | Título/subtítulo opcionais (texto longo é truncado com `...`). |
| `--footer`, `--attribution` | Rodapé opcional de atribuição/notas. |
| `--width` | Largura do cartão em píxeis (mínimo 640; por defeito 1920). |
| `--panel-height` | Altura fixa dos painéis de imagem (por defeito 16:9 da largura do painel). |
| `--selftest` | Cria imagens sintéticas numa pasta temporária, gera cartões mínimo/completo/letterbox e valida PNG, dimensões, diferença entre painéis e erro de ficheiro em falta. |
| `--version` | Mostra a versão da ferramenta. |

Notas:

- O cartão não desenha caminhos pessoais nem caminhos completos dos ficheiros de entrada; apenas
  as etiquetas/título/rodapé fornecidos e os píxeis das imagens. O PNG não leva metadados EXIF.
- A fonte tenta fontes do sistema (`Segoe UI`, `Arial`, `DejaVu Sans`, `Liberation Sans`) a partir
  de pastas de sistema obtidas por variáveis de ambiente; se não encontrar, usa a fonte integrada
  do Pillow. Não há caminhos pessoais fixos no código.
- Para comparar com/without FORCE, usa capturas da mesma cena e resolução; o cartão não mede FPS —
  os valores são texto fornecido por ti.
- `--selftest` precisa de Pillow; sem Pillow sai com código `2` e a mensagem de instalação.

### 4. Testes feitos nesta entrega

- `python tools/creator_card.py --selftest` &rarr; `selftest ok (...)` (Pillow 12.3.0, Python 3.14).
- Parser AST do PowerShell (mesmo metodo do `Validar-Repositorio.cmd`/validacao local) em `Instalar-UFC6-AMD.ps1` &rarr; sem erros.
- `Instalar-UFC6-AMD.ps1 -DryRun` na pasta do repositório &rarr; runtime OK, código `0`.
- `-DryRun -CheckUpdate -CreateShortcut -CleanCaches` e `-DryRun -Uninstall -CleanCaches` &rarr;
  planos impressos, sem alterações nem rede.
- Pasta temporária sem runtime &rarr; mensagem a pedir o ZIP da release, código `1`.
- Pasta temporária com runtime fictício: `-CreateShortcut -DesktopDir <temp>` cria o `.lnk`,
  `-Uninstall` remove-o só após confirmação, `-CleanCaches` apaga apenas as pastas alvo após
  confirmação, `-DryRun` não altera nada.
- `-CheckUpdate` foi testado em `-DryRun` e com uma consulta real de leitura à API (devolveu
  `v1.3.5-AMD-RDNA1`); o tratamento de erro é defensivo.
- Validação básica de HTML (estrutura, links relativos, ausência de scripts/trackers e de
  caminhos pessoais) em `docs/site/*.html`.

Limitações: o site não foi publicado (sem commit/push e sem workflow de Pages); o helper não foi
testado com PowerShell 7 nem com um dump real do jogo (não há lançamento de jogo nesta tarefa);
o cartão foi testado com imagens sintéticas, não com capturas reais.

---

## English

### 1. Static site (`docs/site/`)

Files:

| File | Content |
|---|---|
| `docs/site/index.html` | Overview, honest performance table, setup sections (launcher and FORCE bypass), compatibility summary, barycentric layer summary, troubleshooting and legal disclaimers. |
| `docs/site/compat.html` | Compatibility table (RX 5700 XT verified; other RDNA1 wanted; RDNA2+/NVIDIA not supported), system/game requirements, feature matrix and report guide. |
| `docs/site/how-it-works.html` | Frame pipeline, full explanation of the RDNA1 barycentric layer (SPIR-V rewrite from `SPV_KHR_fragment_shader_barycentric` to `SPV_AMD_shader_explicit_vertex_parameter`), FORCE profile, A/B results and source/licensing. |
| `docs/site/style.css` | Dark AMD red/amber theme, responsive layout, CSS only: no external fonts, no JavaScript, no trackers. |

Notes:

- The site is fully static and self-contained: no scripts, analytics, pixels, CDNs or external
  fonts. The only outbound links point to GitHub (repository, releases, issues, license/notice
  files and the upstream Womack1127/KytyPS5-UFC6 build), as required.
- Internal links are relative (`index.html`, `compat.html`, `how-it-works.html`, `style.css`), so
  they work whether GitHub Pages serves `docs/site/` at the root or under a subpath (for example
  `https://<user>.github.io/kyty-ufc6-amd-rdna1/`).
- The download link used on every page is
  `https://github.com/fernando053/kyty-ufc6-amd-rdna1/releases/latest`.
- The performance table only uses measured/documented numbers: 0.7 + FORCE ≈ 59.5 fps median /
  60.0 mean in fights, intro ≈ 56 fps, experimental 0.8 ≈ 49–53 fps (one run), 0.5 faster/softer
  with no invented fixed number; 0.7 baseline without FORCE ≈ 43.8 median / 41.6 mean.
- Publishing (GitHub Pages): in the repository settings choose **Pages → Build and deployment →
  Deploy from a branch**, branch `main`, folder `/docs`, then open `/site/`; or use a Pages
  workflow that copies `docs/site/` to the site root. No new workflow was added in this change
  (out of scope). The site contains no game screenshots; visuals are CSS and inline SVG only.

### 2. Portable helper (`Instalar-UFC6-AMD.cmd` / `Instalar-UFC6-AMD.ps1`)

Purpose: install/update/maintain the portable folder **without administrator rights**, without
downloading or executing anything automatically and without launching the game. Compatible with
Windows PowerShell 5.1 and PowerShell 7+.

The `.cmd` is a friendly wrapper that calls the `.ps1` with
`powershell -NoProfile -ExecutionPolicy Bypass -File`. Either entry point is fine.

#### Runtime check (always, except `-Help`)

The helper verifies that the folder contains the release runtime files:

- `kyty_emulator.exe`, `UFC6-Launcher.exe`, `jogar.ps1`, `Iniciar-UFC6-AMD.cmd`
- `shader_map.json`, `ufc6-visual-01.004.json`, `ufc6-visual-01.004.performance.json`,
  `ufc6-visual-01.004.quality08.json`, `ufc6-visual-01.004.quality09.json`, `ufc6-visual-01.004.quality10.json`
- `rdna1\ufc6_barycentric_layer.json`, `rdna1\ufc6_barycentric_layer.dll`
- `shaders\` (with at least one `*.spv`) and `fsr\` folders

If anything is missing it lists what is missing, explains that GitHub's **Code > Download ZIP**
only contains scripts/configs/source, and points to the release page so you can download the
runtime ZIP and extract everything into a new folder. In that case it exits with code `1`.

#### Options

| Option | Behaviour |
|---|---|
| `-DryRun` | Prints the full plan without changing anything, without network access and without prompts. Combine it with other options to preview them. |
| `-CheckUpdate` | Queries `https://api.github.com/repos/fernando053/kyty-ufc6-amd-rdna1/releases/latest` with `Invoke-RestMethod` (TLS 1.2, `TimeoutSec 15`, `try/catch`). Shows only the local version (`version.txt`), latest release tag/name and URL. Never downloads or executes anything. On network/API errors it prints a warning and the release page URL. |
| `-CreateShortcut` | Creates a Desktop shortcut named `UFC 6 - KytyPS5 AMD RDNA1.lnk` (via `WScript.Shell`) targeting this folder's `Iniciar-UFC6-AMD.cmd`, with the package folder as `WorkingDirectory` and the `UFC6-Launcher.exe` icon when present. |
| `-CleanCaches` | Deletes only these existing folders inside the package folder: `_Logs`, `_PipelineCache`, `_TempData`, `_SaveData`, `_Textures`, `_DownloadData`, `_Diagnostics`. Lists them and asks `[y/N]` first. Never deletes anything else; skips links/reparse points; warns that `_SaveData` may contain game saves. |
| `-Uninstall` | Removes the shortcut created by this helper **only if** it targets this folder's `Iniciar-UFC6-AMD.cmd`; if it points elsewhere it warns and leaves it untouched. Asks `[y/N]` first. Combined with `-CleanCaches`, it also deletes the caches (with their own confirmation). Never deletes the package or binaries. |
| `-DesktopDir <path>` | Optional/advanced: alternate shortcut folder instead of the Desktop (handy for hermetic tests). Defaults to `[Environment]::GetFolderPath('Desktop')`. |
| `-Help` (the `.cmd` wrapper also accepts `-?`, `/?`, `-h`, `--help`) | Prints usage and exits `0`. |
| (no options) | Prints status (folder, local version, runtime OK) and a short options summary. |

Examples:

```bat
Instalar-UFC6-AMD.cmd
Instalar-UFC6-AMD.cmd -DryRun
Instalar-UFC6-AMD.cmd -DryRun -CheckUpdate -CreateShortcut -CleanCaches
Instalar-UFC6-AMD.cmd -CheckUpdate
Instalar-UFC6-AMD.cmd -CreateShortcut
Instalar-UFC6-AMD.cmd -CleanCaches
Instalar-UFC6-AMD.cmd -Uninstall -CleanCaches
Instalar-UFC6-AMD.cmd -Help

powershell -NoProfile -ExecutionPolicy Bypass -File Instalar-UFC6-AMD.ps1 -DryRun
powershell -NoProfile -ExecutionPolicy Bypass -File Instalar-UFC6-AMD.ps1 -DryRun -Uninstall
```

Typical update flow (manual, no automatic download):

1. `Instalar-UFC6-AMD.cmd -CheckUpdate` &rarr; see the latest tag and release URL.
2. Download the runtime ZIP manually into a new folder and extract everything with **Extract All**
   (do not run from inside the ZIP; do not use GitHub's source Code ZIP).
3. Copy/set `game-dir.txt` if you use that method and run `Instalar-UFC6-AMD.cmd -CreateShortcut`
   in the new folder (the shortcut is re-pointed to the new copy; if the old one targets another
   folder, the helper warns that it will be replaced).
4. Optional: `precarregar-cache.cmd` to warm the cache and/or
   `Instalar-UFC6-AMD.cmd -CleanCaches` in the old folder to free space (with confirmation).

Safety and limits:

- No elevation, no Windows registry writes, no system folder changes and no system-wide execution
  policy change. The `.cmd` passes `-ExecutionPolicy Bypass` to that PowerShell process only.
- Never downloads, extracts or executes releases; `-CheckUpdate` is read-only (`releases/latest`).
- Never launches the game or touches the game dump; never touches `.exe`/`.dll` files,
  `shaders\`, `fsr\`, `rdna1\`, `shader_map.json` or the visual presets.
- `-DryRun` makes no network calls, creates no folders/shortcuts and asks no input.
- `-CleanCaches` will delete `_SaveData` if confirmed; back it up if you care about saves.
- The helper does not verify the ZIP SHA-256; check it manually against `SHA256SUMS.txt`.
- Shortcut creation depends on `WScript.Shell` for `.lnk` files (included with Windows);
  `-CheckUpdate` depends on the public GitHub API (rate limits/network) and fails gracefully.
- `-CheckUpdate` returns exit code `1` if the lookup fails; other requested local actions still
  run. Declining a confirmation is not an error (exit code `0`).

### 3. Comparison card (`tools/creator_card.py`)

Builds a static side-by-side PNG from two screenshots and labels — for example `0.5` vs `0.7`,
or `0.7 without FORCE` vs `0.7 + FORCE` — with optional FPS badges, title, subtitle and
attribution footer. Requires **Pillow** (`PIL`); if it is missing the script prints a short
`python -m pip install Pillow` hint and exits with code `2` (no traceback).

```bat
python tools/creator_card.py 05.png 07_force.png ^
  --left-label "0.5 - softer / faster" --right-label "0.7 + FORCE - default" ^
  --left-fps "faster, softer" --right-fps "59.5 median / 60 mean" ^
  --title "UFC 6 on RX 5700 XT: 0.5 vs 0.7 + FORCE" ^
  --footer "RX 5700 XT / amdvlk 26.12.1 / 1920x1080 - BYO game dump" ^
  --output ufc6-comparison.png

python tools/creator_card.py a.png b.png ^
  --left-label "0.7 without FORCE" --right-label "0.7 + FORCE" ^
  --left-fps "~43.8 fps median" --right-fps "~59.5 fps median / 60 mean" ^
  -o 0.7-vs-force.png

python tools/creator_card.py --selftest
```

Main options:

| Option | Description |
|---|---|
| `LEFT RIGHT` | Two input images (PNG/JPG/WebP/etc.; any aspect ratio is letterboxed with *contain* into a dark panel). |
| `-o`, `--output` | Output PNG (default `ufc6-comparison.png`; appends `.png` when there is no extension; other extensions are rejected). |
| `--left-label`, `--right-label` | Labels above each panel (default: file name without extension, basename only). |
| `--left-fps`, `--right-fps` | Optional FPS badges (amber pill). |
| `--title`, `--subtitle` | Optional title/subtitle (long text is truncated with `...`). |
| `--footer`, `--attribution` | Optional attribution/notes footer. |
| `--width` | Card width in pixels (minimum 640; default 1920). |
| `--panel-height` | Fixed image panel height (default: 16:9 of the panel width). |
| `--selftest` | Creates synthetic images in a temp folder, builds minimal/full/letterbox cards and checks PNG format, dimensions, differing panels and clean failure on a missing input. |
| `--version` | Prints the tool version. |

Notes:

- The card never draws personal paths or full input paths; only the supplied labels/title/footer
  and the image pixels are drawn. The PNG carries no EXIF metadata.
- Fonts are discovered from system font folders via environment variables (`Segoe UI`, `Arial`,
  `DejaVu Sans`, `Liberation Sans`), falling back to Pillow's built-in font. No personal paths are
  hardcoded.
- For with/without FORCE comparisons, capture the same scene and resolution; the card does not
  measure FPS — the numbers are the text you pass in.
- `--selftest` requires Pillow; without it, it exits with code `2` and the install hint.

### 4. Tests run for this change

- `python tools/creator_card.py --selftest` &rarr; `selftest ok (...)` (Pillow 12.3.0, Python 3.14).
- PowerShell AST parse (same approach as `Validar-Repositorio.cmd`/local validation) on `Instalar-UFC6-AMD.ps1` &rarr; no errors.
- `Instalar-UFC6-AMD.ps1 -DryRun` in the repository folder &rarr; runtime OK, exit `0`.
- `-DryRun -CheckUpdate -CreateShortcut -CleanCaches` and `-DryRun -Uninstall -CleanCaches` &rarr;
  plans printed, no changes, no network.
- Temporary folder without runtime &rarr; message asking for the Release ZIP, exit `1`.
- Temporary folder with dummy runtime: `-CreateShortcut -DesktopDir <temp>` creates the `.lnk`,
  `-Uninstall` removes only after confirmation, `-CleanCaches` deletes only the target folders
  after confirmation, `-DryRun` changes nothing.
- `-CheckUpdate` was tested in `-DryRun` mode and with a live read-only API lookup (returned
  `v1.3.5-AMD-RDNA1`); error handling is defensive.
- Basic HTML validation (structure, relative links, no scripts/trackers, no personal paths) across
  `docs/site/*.html`.

Limitations: the site is not published (no commit/push and no Pages workflow in scope); the helper
was not tested with PowerShell 7 or a real game dump (no game launch in this task); the card was
tested with synthetic images, not real captures.
