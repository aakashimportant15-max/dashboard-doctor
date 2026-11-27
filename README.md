# Dashboard Doctor

[![CI](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/YOUR-ORG/YOUR-REPO/main/.github/badges/ci.json)](.github/workflows/ci.yml) [![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue)](.github/workflows/ci.yml) [![Offline](https://img.shields.io/badge/runtime-100%25%20offline-green)](docs/DOCKER.md) [![License: MIT](https://img.shields.io/badge/license-MIT-yellow)](LICENSE)

**A rule-based, privacy-first data-analysis engine.** Give it a CSV or Excel
file and it profiles the data, scores quality (with the point impact of every
fix), recommends the top-3 diverse charts — each with a written "why", a real
statistical test on the exact displayed series, and ranked insights — suggests
KPI cards, checks chart design with one-click auto-fixes, and exports a
complete offline dashboard.

## The problem

Dashboards usually fail two ways: they show the wrong thing (unsorted bars,
rainbow pies, truncated axes) or the analyst can't explain why each chart is
there. BI tools give you freedom but no judgment; consultants give judgment
you can't inspect. Dashboard Doctor is the middle path: **explicit, readable
rules** that encode good chart practice, applied deterministically to your
data — with every reason and every threshold visible.

## Features

- **Data quality** with a score, per-issue penalties and ranked fixes with
  measured point gains (CLI example: quality **94.2 / 100 (grade A)** on the
  synthetic telco file, fixes: numeric-as-text TotalCharges +5.0, outliers
  +0.84).
- **Top-3 chart recommendations**, each with a reason, statistics computed on
  the exact displayed series, and insights (e.g. Contract×Churn rate bar:
  `p<0.001, eta_squared=0.1235`; month-to-month churn 39.8% vs two-year 4.4%).
- **KPI cards** computed from the data (never invented).
- **Design checks + auto-fixes**: engine-counted violations on a flawed
  baseline dashboard dropped **9 → 1** after auto-fixing the recommended
  charts (see the case study below).
- **Trend insights that can't contradict the chart** — insight and renderer
  share one displayed-series binning helper; a test pins insight r to the
  chart's r within 1e-6.
- **PII detection and masking** (email/phone/Aadhaar-like/PAN/credit-card
  Luhn, pattern AND column name, certain vs possible confidence) with
  one-click partial or hash masking applied before analysis and export.
- **Large files**: 600 MB uploads, chunked CSV streaming with bounded memory
  (63 MB peak on a ~150 MB file vs 231 MB whole-file), 500k-row sample cap.
- **Exports**: single offline HTML (plotly.js inlined), one-click FULL
  dashboard (KPIs + charts + reasons + stats + insights + design checks,
  < 10 MB for 500k rows), PNG (optional kaleido), Markdown "why", JSON.
- **100% offline at runtime** — no LLM, no AI API, no telemetry, no network
  calls. Deterministic: same input → same output.

## Why it's different

| typical AI dashboard tool | Dashboard Doctor |
|---|---|
| LLM guesses a chart, can't say why | every chart has a written rule-based reason + a real statistical test |
| sends your data to an API | 100% offline, proven by tests and a `--network none` Docker run |
| thresholds hidden in prompts | every threshold lives in `config/rules.yaml`, mirrored in `docs/RULES.md` |
| no honesty about errors | benchmark reports blind vs tuned separately and lists every failure |

![Dashboard Doctor architecture](docs/images/architecture.png)

## Quick start (pip)

```powershell
cd "E:\data analysts project\Dashboard_Doctor"
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python scripts\make_sample_data.py      # synthetic data (seed=42)
python scripts\run_cli.py data\sample\telco_churn.csv
streamlit run app\main.py --server.address localhost
```

## Quick start (Docker)

```powershell
docker compose up --build -d app     # http://127.0.0.1:8501 (loopback only)
docker run --rm --network none dashboard-doctor:latest python scripts/run_cli.py data/sample/telco_churn.csv
```

Details in `docs/DOCKER.md`. The image is non-root, ships only synthetic
sample data, and never mounts `data/real`.

## Offline proof (run yourself)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\verify_offline.ps1
```

Real output from this workspace (also `scripts/verify_offline.sh` on Linux):

```
[PASS] a. docker build  (image dashboard-doctor:latest)
[PASS] b. CLI runs with --network none  (exit 0)
[PASS] c. offline tests (AST + socket-block)  (pytest tests/test_offline.py)
[PASS] d. compose ports loopback-only 8501/8502  (127.0.0.1:8501 127.0.0.1:8502)
[PASS] e. telemetry off  (gatherUsageStats=false)
[PASS] f. no data/real in Dockerfile/compose  (no data/real mount/copy)
ALL OFFLINE CHECKS PASSED
```

## Results (measured, synthetic data)

| metric | value | source |
|---|---|---|
| tests | 310 passed, 90% engine coverage | `pytest --cov=engine` |
| chart-recommendation benchmark | 61-case synthetic gold set; top-1 100%, **first-run blind 90%, 100% after rule tuning** (20 blind cases locked before the first run) | `benchmarks/results.md` |
| performance | analyze 100k rows 25.9 s → **7.6 s**; 500k rows 153.4 s → **27.0 s**; peak memory 69 MB | `docs/PERFORMANCE.md` |
| large-file loading | 100 MB CSV → 27.9 s, 60.8 MB peak, 500k sampled rows | `docs/PERFORMANCE.md` |
| user testing | protocol ready — **results pending (TO BE FILLED BY HUMAN)** | `docs/USER_TESTING.md` |

## Case study: churn dashboard, before and after

Synthetic telco data. BEFORE — a deliberately flawed baseline (many-slice
rainbow pie, unsorted bar with a truncated 65–70 y-axis, near-constant split
bar, untitled scatter). AFTER — the engine-recommended, auto-fixed charts.

| before (flawed) | after (engine + auto-fix) |
|---|---|
| ![before pie](docs/images/case_before_pie_tenure_buckets.png) | ![after density](docs/images/case_after_1_density.png) |
| ![before bar](docs/images/case_before_bar_unsorted_truncated.png) | ![after bar](docs/images/case_after_2_bar.png) |

Engine `design_rules.check_design` counted the violations itself: **baseline 9
→ recommended 1**. Full story with real computed numbers (churn 25.7% overall;
month-to-month 39.8% vs two-year 4.4%; fiber-optic 31.6%; first-6-months
customers 44.5%): `docs/CASE_STUDY_CHURN.md`. All data is synthetic.

## Privacy

- No network access at runtime — enforced by `tests/test_offline.py` (AST
  scan of every engine/script/app module + analysis with all sockets blocked).
- Uploads are parsed in memory only; nothing user-provided is written to disk.
- Only column names, counts and statistics are ever logged — never cell values.
- `data/real/` is git-ignored and never read, mounted, or printed.
- PII columns can be masked in one click before analysis and export.

## Limitations & roadmap

- analyze() is still O(n²) over numeric column *pairs* on very wide frames.
- Malformed ragged CSVs above 100 MB fall back to a whole-file read.
- `.xls` (legacy Excel) fidelity is unverified; `.xlsx`/CSV are first-class.
- User testing pending (protocol ready); public deploy is a human step
  (`docs/DEPLOY.md`).
- Roadmap: streaming/incremental profiling, more chart families (funnel,
  waterfall), audience-specific palettes beyond executive/analyst.

## Tech stack

Python 3.11+, pandas, numpy, scipy, Plotly, Streamlit, pytest (+ hypothesis),
Docker; matplotlib only for the architecture diagram. Pinned older versions in
`requirements-docker.txt` for the python:3.11-slim image.

## Documentation

- `docs/RULES.md` — every threshold, verified against `config/rules.yaml`.
- `docs/ARCHITECTURE.md` — data flow diagram + module map.
- `docs/DECISIONS.md` — decision log incl. benchmark tuning history.
- `docs/CASE_STUDY_CHURN.md`, `docs/PERFORMANCE.md`, `docs/WEEK3_REPORT.md`,
  `docs/PHASE3_REPORT.md` — measured reports.
- `docs/USER_TESTING.md`, `docs/DEMO_SCRIPT.md`, `docs/DEPLOY.md`,
  `docs/UPDATING.md`, `docs/INTERVIEW_PREP.md`.

## Quick vs full test runs

Heavy tests (full Streamlit AppTest flows, 500k-row render/export tests, the
~150 MB large-file memory tests) are marked `slow`:

```powershell
pytest -m "not slow"     # fast feedback loop
pytest                   # everything (used for gates/CI)
```

## License

MIT — see `LICENSE`.
