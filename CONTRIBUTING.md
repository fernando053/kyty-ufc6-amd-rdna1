# Contributing

Thanks for testing! Useful contributions:
- **Hardware reports** with GPU model (RDNA1 variants), Windows and amdvlk version, settings
  (`jogar.ps1 -Quality ...`), log excerpt via `tools/diagnose.ps1`, and measured fps/notes.
- **Regressions**: describe screen/scene, whether single emulator instance, and attach the newest
  `_Logs/*.log` (it contains no personal paths unless your game path is in the command line).
- **Code/config fixes**: keep changes small, validate JSON (`python -m json.tool`),
  parse scripts (`pwsh -NoProfile -Command "[scriptblock]::Create((Get-Content -Raw jogar.ps1))"`),
  and keep the safe skip list (`939730bf775eaf46,4136896e866848ff`) unless a measured replacement is
  proven visually correct. Do not add game files, keys, firmware, or NVIDIA DLLs.
- **Source changes** to the emulator belong in the GPL source patch workflow (`source/README.md`);
  include before/after logs and a clear description of the RDNA1 shader/driver issue.
