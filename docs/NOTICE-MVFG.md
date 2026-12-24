# NOTICE: MVFG frame generation

The MVFG frame generator (`src/graphics/host_gpu/renderer/mvfg.cpp/.h`,
`src/graphics/host_gpu/shaders/mvfg_passes.comp`) implements the MVFG (motion-vector frame
generation) algorithm from:

- LumeGX-RDNA1 (gabztoo/LumeGX-RDNA1), `crates/larp-gpu/src/mvfg.rs` / `mvfg.hlsl`
- Larp-Navi (kazin1898/Larp-Navi), commit `8f9b63f9fe2ff27cde999b088d75d50dd7e568cf`
  ("Add MVFG, a motion-vector frame generator for any GPU", by Yve)

Both references are GPL-3.0-or-later. This project is GPL-2.0; the MVFG port here is an
independent Vulkan/GLSL reimplementation of the reference *algorithm* (motion-vector scatter with
a depth-aware deterministic tie-break, depth-pyramid hole fill, A/B resolve with edge/shading/text
heuristics), written against the LumeGX/Larp-Navi pass structure rather than copied from their
D3D12/HLSL code. Attribution: algorithm and pass design credited to Larp-Navi/Yve via
gabztoo/LumeGX-RDNA1, GPL-3.0-or-later.
