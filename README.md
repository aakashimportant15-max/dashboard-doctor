# Dashboard Doctor

[![CI](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/YOUR-ORG/YOUR-REPO/main/.github/badges/ci.json)](.github/workflows/ci.yml) [![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue)](.github/workflows/ci.yml) [![Offline](https://img.shields.io/badge/runtime-100%25%20offline-green)](docs/DOCKER.md)

A rule-based, privacy-first data-analysis engine. Give it a CSV or Excel file and it
profiles the data, scores data quality (with the impact of each fix), recommends the
top 3 diverse charts (each with a "why" reason and statistical support), suggests up
to 4 KPIs, writes ranked auto-insights with real numbers, checks chart design
problems, and can auto-apply design fixes to a chart config.

- **100% offline at runtime** — no LLM, no AI API, no telemetry, no network calls
  (enforced by tests). Rule-based and deterministic: the same input gives the same output.
- **Privacy-first** — user data is never written to disk, never logged (only column
  names, counts and statistics), never transmitted. Possible PII columns are flagged,
  values are never printed.
- Week 2 adds the **plotly renderer**, a **Streamlit app** (upload → overview →
  recommendations → customize → export) and PNG/HTML export — all on the same
  `ChartConfig` objects and all still 100% offline.

## Install

```powershell
cd "E:\data analysts project\Dashboard_Doctor"
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Generate the synthetic sample data (seed=42)

```powershell
python scripts\make_sample_data.py     # data/sample/: telco_churn.csv, sales.csv, hr.csv
python scripts\make_messy_data.py      # data/messy/: 17 edge-case files
```

## Run the CLI

```powershell
python scripts\run_cli.py data\sample\telco_churn.csv
python scripts\run_cli.py data\sample\sales.csv --measure Revenue
python scripts\run_cli.py data\sample\hr.csv --target Attrition --json
```

Prints: quality score + suggested fixes with impact, KPIs, the top 3 charts with
reasons and statistics, ranked insights, design warnings and per-stage timings.
`--json` additionally saves the raw report to `reports\` (git-ignored).

## Run the tests

```powershell
pytest                       # 234 tests (engine + app + offline + benchmark)
pytest --cov=engine --cov-report=term-missing
```


## Run the Streamlit app

```powershell
.venv\Scripts\activate
streamlit run app\main.py --server.port 8501 --server.address localhost
```

Or double-click-friendly: `powershell -ExecutionPolicy Bypass -File scripts
un_app.ps1`

Tabs: **Upload** (CSV/Excel, sheet picker, target/measure/audience) → **Overview**
(quality score + grade, fixes, KPI cards, PII banner, loader warnings) →
**Recommendations** (top-3 gallery with chart, reason, statistics, insights,
design warnings) → **Customize** (per-chart type/x/y/agg/sort/palette/filters,
live preview, undo/redo, "Apply all fixes") → **Export** (offline HTML with
plotly.js inlined, PNG via optional kaleido, JSON report, Markdown
"Why these choices"). Screenshots: `docs/images/`.

Streamlit telemetry is disabled in `.streamlit/config.toml`
(`gatherUsageStats = false`). Uploaded files are parsed **in memory only**
(`engine.loader.load_bytes`) — they are never written to disk.

## Render a chart (engine side)

Use the engine renderer directly (offline; inline plotly.js on export):

    python -c "from engine import loader, pipeline, renderer; df,_ = loader.load_file('data/sample/telco_churn.csv'); r = pipeline.analyze('data/sample/telco_churn.csv'); renderer.render_recommendation(df, r['charts'][0]).write_html('reports/churn_by_contract.html')"

## Run the chart benchmark

```powershell
python benchmarks\build_gold_set.py     # writes chart_gold_set.csv (31 cases, seed=42)
python benchmarks\run_benchmark.py      # writes benchmarks\results.md
```

## Lint / format

```powershell
ruff check engine scripts benchmarks tests
black --check engine scripts benchmarks tests
```

## Privacy note

Everything the engine does is computed locally in memory. It never opens a network
connection, never calls an AI service, never caches data on disk, and never logs raw
cell values. The offline guarantee is enforced by `tests/test_offline.py`, which
(a) AST-scans every `engine/`, `scripts/` **and `app/`** file for forbidden network
imports and (b) runs the full pipeline with `socket.socket` monkeypatched to raise.

## Documentation

- `docs/RULES.md` — every rule, threshold and weight, with reasons.
- `docs/DECISIONS.md` — assumptions, decisions and benchmark tuning history.
- `docs/WEEK1_REPORT.md` — real Week-1 results (tests, coverage, benchmark, CLI output).

## Quick vs full test runs

Heavy tests (full Streamlit AppTest flows, 500k-row render/export tests, the
~150 MB large-file memory tests) are marked `slow`. For a quick feedback loop:

```powershell
pytest -m "not slow"     # skips the heavy tests
pytest                   # default: runs everything (used for gates/CI)
```
