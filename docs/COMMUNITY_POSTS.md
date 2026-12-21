# Community launch kit

Copy/paste drafts for the first public announcement. Check each community's self-promotion and
piracy rules before posting; never upload or link game dumps, keys or firmware. Keep the tone
technical and offer the release ZIP rather than claiming test coverage on hardware you do not own.

## Reddit - r/emulation (technical post)

**Title:** `KytyPS5 UFC 6 on AMD RDNA1 (RX 5700 XT): barycentric layer + 0.7 scale + FSR 3.1.6`

**Body:**
> I packaged my RDNA1 work for UFC 6 (PPSA23566, 01.004.000) on KytyPS5: a Vulkan implicit layer that
> maps KHR fragment barycentrics to `VK_AMD_shader_explicit_vertex_parameter` on the AMD proprietary
> driver, 44 AMD 64-lane optimized shaders, a cache-prewarm script and tuned visual patches
> (post-fx off, dynamic-res off, render scale 0.7 + FSR 3.1.6 sharpness 1.0).
> Tested on RX 5700 XT + amdvlk 26.12.1: 60 fps menus, ~57 fps intro, ~48-52 fps fight at 1920x1080 output.
> BYO legally obtained dump; no game files or firmware are in the repo.
> Release: https://github.com/fernando053/kyty-ufc6-amd-rdna1/releases/tag/v1.3.5-AMD-RDNA1
> Feedback/issues with logs are welcome, especially RX 5600/5700/5700 XT results.

**Notes:** r/emulation rules usually allow technical emulator-front-end/plugin releases but not piracy
or dump requests; use the appropriate flair and answer "where do I get the game" with "own dump".

## Reddit - r/Amd (showcase/tech)

**Title:** `UFC 6 at 1080p on a 2019 RX 5700 XT (RDNA1) using a custom Vulkan layer and FSR 3.1.6`

**Body:**
> Share of a hobby project for RDNA1 owners: the shipped emulator required
> `VK_KHR_fragment_shader_barycentric`, which the AMD driver does not expose. I wrote an implicit layer
> that rewrites those SPIR-V modules to `VK_AMD_shader_explicit_vertex_parameter`, added AMD-wave64
> optimized shaders and tuned the settings (0.7 internal scale + FSR sharpness 1.0): menus at 60 fps,
> intro ~57 fps, fights ~48-52 fps at 1080p output on an RX 5700 XT. Source and release:
> https://github.com/fernando053/kyty-ufc6-amd-rdna1 (no game files; own dump required).

## Reddit - r/UFC / r/EASportsUFC

**Title:** `UFC 6 on PC on an old AMD RX 5700 XT (KytyPS5 RDNA1 build)`

**Body:**
> Not a commercial port: it's the KytyPS5 emulator running UFC 6 with a custom AMD layer and tuned
> shaders. On an RX 5700 XT I get 60 fps menus, ~57 fps intro and ~48-52 fps in fights at 1080p output
> with FSR 3.1.6, using my own PS5 dump of update 01.004.000. The config and release are here if useful:
> https://github.com/fernando053/kyty-ufc6-amd-rdna1 — no game files are included.
> Mods: feel free to remove if this breaks subreddit rules.

**Notes:** many franchise subreddits ban emulation/piracy talk; ask mods or post only in a general
gaming/PC thread if the rules are unclear.

## X / Twitter / Threads (short post)

> UFC 6 running at 1080p on an AMD RX 5700 XT (RDNA1, 2019) via KytyPS5.
> Added a Vulkan barycentric layer for AMD drivers, 44 wave64 optimized shaders and FSR 3.1.6 config:
> 60 fps menus, ~57 fps intro, ~48-52 fps fights.
> Open repo + release (BYO dump, no game files): https://github.com/fernando053/kyty-ufc6-amd-rdna1
> #UFC6 #AMD #RDNA1 #RX5700XT #KytyPS5 #Emulation #FSR

## YouTube / Shorts description

> Running UFC 6 on PC on a 2019 RX 5700 XT (RDNA1) through KytyPS5 with a custom Vulkan barycentric
> layer, optimized AMD shaders and FSR 3.1.6. Settings: 1920x1080 output, 0.7 render scale, post-fx
> off, 60 Hz cap. Own dump required; no game files distributed.
> Project: https://github.com/fernando053/kyty-ufc6-amd-rdna1
> Chapters: 0:00 intro / 0:20 settings / 0:40 fight / 1:00 notes

## Discord / forum blurb

> **UFC 6 on AMD RDNA1 (KytyPS5)** — public release for RX 5700 XT/5600/5700: Vulkan barycentric layer
> (AMD explicit vertex parameter), AMD 64-lane shader cache, FSR 3.1.6 + 0.7 scale config, cache prewarm
> script. 60 fps menus / ~57 intro / ~48-52 fights on RX 5700 XT at 1080p output; bring your own 01.004.000
> dump. Repo: https://github.com/fernando053/kyty-ufc6-amd-rdna1
> Logs/issues for other RDNA1 cards welcome.

## Suggested posting order

1. GitHub Release is live (this step) so every link has a ZIP + changelog.
2. Post r/emulation first (technical audience), then r/AMD with a screenshot/clip, then X/Shorts.
3. Wait for feedback/issue reports before posting to franchise subreddits (rule-sensitive).
4. Reply to questions with concrete details (render scale, FSR, layer, RDNA1 limitation) and ask for
   RX 5600/5700 results; update README FAQ with recurring answers.
