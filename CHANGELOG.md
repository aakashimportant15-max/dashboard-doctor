# Changelog

All notable changes to Dashboard Doctor are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
versioning follows [Semantic Versioning](https://semver.org/).

## [1.0.0] - unreleased

### Added
- Analytics engine: loader (CSV/Excel, 600 MB chunked streaming with bounded
  memory), cleaning, profiler, quality scoring, statistics tests, chart rule
  engine, chart-data shaping, Plotly renderer with size caps, design rules,
  insights, KPI cards, in-memory pipeline.
- CLI (`scripts/run_cli.py`) and Streamlit app (Upload / Overview /
  Recommendations / Customize / Export; undo/redo; in-memory only).
- Privacy-first design: 100% offline at runtime (AST import scan +
  socket-blocked analyze test), uploads never written to disk, `data/real`
  git-ignored and never mounted into Docker.
- PII detection (`engine/pii.py`): email / phone / Aadhaar-like / PAN /
  credit-card (Luhn) / ID-like by pattern AND column name; certain vs possible
  confidence; a 12-digit order-number column stays "possible"; one-click
  partial or hash masking applied before analysis and export.
- One-click full-dashboard export: single offline HTML with KPI cards, top-3
  charts (plotly.js inlined), reasons, statistics, insights and design checks;
  under 10 MB for a 500k-row sample.
- Offline proof scripts: `scripts/verify_offline.ps1` and
  `scripts/verify_offline.sh` (docker build/run with `--network none`,
  offline tests, loopback-only ports, telemetry off, no `data/real` mounts).
- Release workflow: `VERSION`, this changelog, `scripts/release.ps1`,
  `docs/UPDATING.md`.
- CI pipeline: `.github/workflows/ci.yml` (ruff, black, pytest with coverage
  on Python 3.11/3.12, docker build job, coverage artifact).

### Fixed
- Trend insight is computed on the exact series the chart displays (shared
  binning helper); insight r always equals the chart's statistics r.
- Trend insights appear only on charts whose x is the datetime column.
- Weak/noisy displayed series produce "no clear trend", consistent with the
  "statistically significant but weak" label.
- Outlier quality-fix text caps at 4 column names then "+N more".
- Top-3 recommendations contain at most 2 relationship-role charts.
- Real-data trust fixes from the 1.49M-row telemetry round (unordered-pair
  dedupe, readable fix lines, "p<0.001" statistics text, renderer point caps,
  header demotion in the loader, missing-pattern lift).
