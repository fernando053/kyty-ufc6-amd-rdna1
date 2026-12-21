AMD TESTING BUILD - not a finished release, see AMD GPUS below

UFC 6 on PC - KytyPS5-UFC6 v1.3.5
=================================

HOW TO PLAY
1. Extract this whole folder anywhere (keep the files together).
2. Double-click UFC6-Launcher.exe
3. First time only: click CHOOSE GAME and pick your UFC 6 folder (the one that has eboot.bin).
4. Click PLAY.

You need your own legally dumped copy of UFC 6 (PPSA23566, version 01.006.000). No game files are included.
Versions 01.004.000 and 01.005.000 now also get the fix that keeps fights at real speed (new in 1.3.5; before,
fights ran in slow motion on them when below 60 FPS). Other cheats may still be skipped there: 01.006.000 is best.
Thanks to Danteh3-lab (github.com/Danteh3-lab/kytyps5-2player-patch) for the 01.004/01.005 speed patch addresses.
Your CPU needs AVX2 (Intel Haswell / AMD Ryzen or newer); the launcher tells you if it is missing.

FIRST LAUNCH
The first launch prepares the game's shaders from your own game files (shader_map.json says where they are;
it holds no game code) and builds the graphics pipelines as they come up, so it can stutter for a while.
The picture stays correct. From the second launch on, everything comes from the cache and runs smoothly.

UPDATES
From v1.3.2 on, the launcher checks GitHub for a newer release when it starts and shows what changed.
Click Update (or the "Update to ..." button) and it downloads the new version, copies it over this folder and
opens again. Your settings, saves, shader cache and DLSS file stay.

PS5 PRO + DLSS (optional, NVIDIA RTX)
PS5 Pro mode upscales with NVIDIA DLSS, which needs NVIDIA's nvngx_dlss.dll in the "dlss" folder next to the
launcher. Easiest: Settings > Advanced > Upscaler folder > "Download (NVIDIA)" fetches it from NVIDIA's own
GitHub (github.com/NVIDIA/DLSS). PORTHEON users: it is found automatically. Then turn on
Settings > Graphics > Upscaling / PS5 Pro.

PS5 PRO + FSR (optional, any graphics card)
PS5 Pro mode can upscale with AMD FSR instead. AMD's software picks the newest FSR version for your card (FSR 4
also on some older Radeon cards). If FSR is slow there, set Settings > Graphics > FSR version to FSR 3. AMD's
runtime is included in the "fsr" folder. Choose "PS5 Pro + FSR" in Settings > Graphics > Upscaling / PS5 Pro.

TWO PLAYERS ON ONE PC (optional, experimental)
Connect both controllers, then turn on Settings > Controls > Two players. The second controller is player 2.

LOW LATENCY (optional, experimental)
Settings > Graphics > Low latency limits how far the game runs ahead of the screen. With NVIDIA's Streamline
files in the dlss folder (see NVIDIA FRAME GENERATION below) it also uses NVIDIA Reflex.

FRAME GENERATION (optional, needs PS5 Pro mode and a 120 Hz+ screen)
AMD FSR frame generation adds a generated frame between real ones, e.g. 60 real to 120 shown, on any
graphics card (FSR 4 frame generation on Radeon RX 9000 with Windows 11, FSR 3.1 on other cards). AMD's
runtime is included in the "fsr" folder. Turn on Settings > Graphics > Frame
generation and pick "AMD FSR". Fast camera moves can show slight ghosting around the fight HUD.

NVIDIA FRAME GENERATION (optional, RTX 40/50; RTX 20/30 experimental with MFG Unlocker)
NVIDIA DLSS frame generation runs through NVIDIA Streamline. NVIDIA's files are not included:
1. In Settings > Graphics > Frame generation, pick "NVIDIA" (PS5 Pro mode must be on).
2. Click "Get Streamline (NVIDIA)" and download streamline-sdk-v2.x.x.zip (not the arm64 ones).
3. Click "Open dlss folder" and copy these files from the zip's bin\x64 folder into it:
   sl.interposer.dll, sl.common.dll, sl.dlss_g.dll, sl.reflex.dll, sl.pcl.dll, nvngx_dlssg.dll,
   NvLowLatencyVk.dll (nvngx_dlss.dll from the same folder also gives you the DLSS upscaler).
4. RTX 20/30 only (experimental): click "Get MFG Unlocker", download MFGUnlocker-vX.Y.Z.zip and copy
   MFGUnlocker.dll into the dlss folder. Do not rename it. Turn on Hardware-accelerated GPU scheduling in
   Windows Settings > System > Display > Graphics, and use NVIDIA driver R580 or newer.
   MFG Unlocker is made by dashdogy and is not part of this release. RTX 40/50 need nothing more.
The launcher shows which files are still missing. If NVIDIA frame generation cannot start, the game
runs without it (the play log says why).
In game, F2 shows the performance overlay: with frame generation on, a line under the frame rate shows
the frames shown and the real ones, or that frame generation is not running.

AMD GPUS
New settings, any card: Settings > Advanced > Extra logs and Crash report mode (both off by default). Extra logs writes
much more to the play log (frame pacing, each step of a frame, stuck GPU work, FSR and frame generation checks): turn it
on to send us a log of slow motion, flashing or stutter. Crash report mode makes the log name the exact GPU step of a
crash, but costs about 13% FPS. After a crash the launcher turns both on by itself for the next run only, so that run's
log tells us why: send it with "Report a problem". The run after that is back to normal.
THIS IS A TESTING BUILD, like every AMD version for now. It may still crash or freeze.
Its optimized shaders were rewritten for AMD GPUs (64-lane waves). On NVIDIA cards use the main zip.
Screen tearing with the Mailbox setting should be gone: on AMD it uses VSync (Fifo).
Fixed since v1.3.3 (it was already in the AMD testing builds): the crash in AMD's driver (amdvlk64.dll) while shaders are built, in the intro videos or
while loading the main menu; and two problems that could make the game freeze while loading the first 3D scene.
Also fixed, new in this build: a second crash in the same AMD driver file, while the game copies images.
New in 1.3.5: two places that could crash with AMD FSR frame generation are fixed (when the picture size changes
during play, and when the window closes or changes size). We are not sure yet that these were the crash players saw:
if it still crashes, turn on Crash report mode and send the log.
Known problem: on an RX 6700 XT the graphics card can still stop responding now and then, which closes the game.
The cause is not known yet. This build writes more about it to the log, so please send a report if it happens.
If it crashes or freezes, use "Report a problem" in the launcher and tell us your card and how far you got.

PARSECTAGON ONLINE (overlay by thyaguster)
The Parsectagon overlay is included: Casual, Ranked and Championship online lobbies, blood presets, rulesets
and more. It is off until you turn on Settings > Game > Online mode (Parsectagon). Then press F10 in game
(or hold LB + RB + Start). Its fight speed key is F12 here, because F2 is our fps overlay. "Online lobby" on the launcher's Home page opens
parsectagon.cc. Source and license (GPL-2.0): https://github.com/thyaguster/ufc6-parsectagon-overlay

CHEATS
Cheats live in the Cheats folder in the left menu. All of them are off until you turn them on.

TROUBLE?
- Settings > Advanced shows which file or folder is missing.
- Click "Report a problem" (bottom left of the launcher). It saves a zip in the _Reports folder (PC specs,
  settings and the last game's log; your user name and PC name are taken out) and opens the GitHub issue
  page with your details filled in. Say what happened and drag the zip into it.
- Play logs are in the _Logs folder.

Source code, credits and license (GPL-2.0): https://github.com/Womack1127/KytyPS5-UFC6

CREDITS
- KytyPS5 developers and contributors, Kyty by InoriRus, and peepoxx's KytyPS5 fork: the emulator.
- PORTHEON by XAndromedaXR: the UFC 6 game patch set (portheon-patch.json), the PS5 Pro DLSS patches,
  two fight cheats, and the launcher this one is modelled on. Thank you!
- Gabo-111: Kyty-UFC5-Optimized.
- thyaguster: the Parsectagon overlay and online lobbies (GPL-2.0, LICENSE-Parsectagon-Overlay.txt).
- AMD FidelityFX (FSR SDK 2.4.0): the upscaler and frame generation runtime in the fsr folder
  (MIT license: the LICENSE file in that folder).
Not affiliated with Sony, EA, PORTHEON or the KytyPS5 developers.
