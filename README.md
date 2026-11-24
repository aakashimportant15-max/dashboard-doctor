# Dashboard Doctor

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
- Week 1 ships the **engine + CLI** only (no UI, no Streamlit). Week 2 will add the
  renderer and a Streamlit UI on top of the same `ChartConfig` objects.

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
pytest                       # 160 tests
pytest --cov=engine --cov-report=term-missing
```


## Render a chart (Week 2, engine side)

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
(a) AST-scans every `engine/` and `scripts/` file for forbidden network imports and
(b) runs the full pipeline with `socket.socket` monkeypatched to raise.

## Documentation

- `docs/RULES.md` — every rule, threshold and weight, with reasons.
- `docs/DECISIONS.md` — assumptions, decisions and benchmark tuning history.
- `docs/WEEK1_REPORT.md` — real Week-1 results (tests, coverage, benchmark, CLI output).
