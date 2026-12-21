# Roadmap / next performance work

Current measured budget on RX 5700 XT (amdvlk 26.12.1), 0.7 render scale + FSR, 1920×1080 output:
menus ~60 fps; intro ~43–57 fps (GPU-idle gap/CPU submission bound); tutorial/fight ~43–52 fps
(GPU ~12–21 ms depending scene/load).

Priority targets, in order:
1. **Crowd ES draw batches** — disable/zero `crowdEsDrawBatchPerView` indirect draws inside job
   `0x4A1E4B0` (the root-join branch was safe but did not remove the draws). Biggest GPU/CPU win.
2. **SSS light merge (`0x3CC11B0`, compute `0df40019`, ~3 ms)** — recover quality constants/target
   resolution in REA and cut samples/resolution without triggering pale skin.
3. **Hair compute (`5429ea1e`, ~2 ms)** — lower strand shading rate/LOD while preserving hair color.
4. **Dynamic-resolution tuning** (`0x3BD55A0`, fields at `DAT_19e329e0`) — adaptive 0.7–0.85 range
   with a 16.7 ms target instead of fixed scale.
5. **Intro CPU gap** — the cinematic is GPU-idle ~5.7 ms/frame; profile/guest draw submission or
   reduce crowd/backstage draws. The extra intro shader skips from experiments must stay removed
   (they freeze the title transition).
6. **Higher render scale at 60 fps** — once 1–3 land, try 0.8/0.85 with quality presets.

Non-goals here: PS5 Pro/Trinity/PSSR2, FSR frame-generation 2x (tested, slower/artifacts on RDNA1),
bundling game files or NVIDIA binaries.
