# Updating Dashboard Doctor

## Quick development loop

```powershell
pytest -m "not slow"     # fast tests (skips AppTest / 500k / large-file tests)
pytest                   # everything (used before commits and releases)
ruff check .             # lint
black .                  # format
python benchmarks\run_benchmark.py   # recommendation quality
```

## Making a release

1. Make sure the full battery passes: `pytest --cov=engine` (287+ tests,
   coverage >= 85%), ruff, black, benchmark, offline battery
   (`scripts\verify_offline.ps1`).
2. Add your changes under `## [unreleased]` in `CHANGELOG.md`.
3. Run the release script (never pushes anywhere):

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\release.ps1            # patch bump
   powershell -ExecutionPolicy Bypass -File scripts\release.ps1 -Bump minor
   powershell -ExecutionPolicy Bypass -File scripts\release.ps1 -Bump none
   ```

   It re-runs every check, stamps the version + date into `CHANGELOG.md`,
   rebuilds and tags the Docker image (`dashboard-doctor:vX.Y.Z` and
   `:latest`), commits `VERSION` + `CHANGELOG.md`, and creates the local
   git tag `vX.Y.Z`. Pushing is a HUMAN STEP.

## Rules to keep in mind

- Thresholds live in `config/rules.yaml` (engine defaults in
  `engine/settings.py`). Never hardcode case-specific values.
- Tests use synthetic data only; never commit, read, log or print anything
  from `data/real/`.
- Never write uploads, masked frames, or exports to disk; everything stays in
  memory.
- Keep the app 100% offline at runtime — `tests/test_offline.py` scans every
  engine/app/script module for forbidden imports and runs analysis with all
  sockets blocked.
