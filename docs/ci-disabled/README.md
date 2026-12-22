# CI workflows (disabled — no GitHub Actions billing dependency)

GitHub Actions is blocked at the account level by a billing lock (`The job was not started because your account is locked due to a billing issue`), even on this public repository. The workflow definitions are preserved here unchanged so they can be restored later, but they are intentionally **outside `.github/workflows`** so pushes do not create failing check runs.

## Local validation (free, no billing)

Run from the repository root:

```bat
Validar-Repositorio.cmd
```

or:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/validate_all.ps1
```

This runs the same checks the workflows used: `release.py --validate-only` (validate_repo, smoke_check, test_launchers, verify-patches selftest, bench selftest), PowerShell AST parsing of every `*.ps1`, and `tools/game_smoke.ps1` dry-run.

To re-enable GitHub Actions after resolving billing, move `validate.yml` and `release-source.yml` back to `.github/workflows/`.
