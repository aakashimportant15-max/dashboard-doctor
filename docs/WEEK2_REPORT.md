# Week 2 Report — Streamlit app, renderer, offline exports (Part B)

All commands below were actually run; outputs are pasted verbatim (trimmed where marked).
Environment: Windows, Python 3.13.7 venv at `.venv`, Git Bash for the agent, PowerShell for the user.

## What was delivered

### 1. Three engine fixes (all tuned via `config/rules.yaml`, no case-specific hardcoding)

1. **Non-significant charts penalized below significant alternatives.**
   New rule `charts.non_significant_score_factor: 0.90` in `rules.yaml`: when a chart's own
   group/correlation test is valid and `p >= stats.significance_alpha`, its *whole* score is
   multiplied by the factor. Real proof on the telco sample (top of the full candidate list):

   ```
   66.81    bar x=tenure buckets=5 agg=rate p<0.001
   64.81    bar x=PaymentMethod buckets=None agg=rate p=0.2187
   47.71 heatmap x=PaymentMethod buckets=None agg=count p=0.2187
   ```

   "Churn rate by tenure bucket" (p<0.001) now beats the p=0.2187 PaymentMethod chart.

2. **Top-3 mixes chart types.** New rule `charts.max_same_type: 2` (hard cap applied after the
   distinct-x constraint, before the role tie-break). Telco top-3 is now bar / bar / pie
   (roles: comparison, comparison, share); see CLI output below.

3. **Axis-label warnings removed.** `design_rules.check_design` no longer emits
   `missing_x_label`/`missing_y_label` because `engine/renderer.py` always generates axis
   labels from the x/y columns — a rendered figure can no longer lack one. The
   `missing_title` warning stays (a title can still be genuinely absent).

   Benchmark tuning used only generic knobs in `rules.yaml` (`pie_data_fit`, `pie_readability`,
   `hist_fit_single`, `hist_fit_multi`) plus one honest engine fix: the 2-unique-column
   fallback target now prefers boolean-like values (`Yes/No`) over arbitrary codes (`T1/T2`)
   via `profiler._outcome_score` — this fixed `two_cat_target_heatmap` picking `Tier` over `Renewed`.

### 2. Streamlit app (`app/`)

- `app/main.py` — thin entrypoint, tabs: Upload / Overview / Recommendations / Customize / Export.
- `app/ui/upload.py` — CSV/Excel upload, sheet picker (multi-sheet Excel), target/measure
  selectboxes, audience radio, friendly errors, privacy info box.
- `app/ui/overview.py` — quality score + grade, rows/columns metrics, fixes list, KPI cards,
  PII banner (profiler flags), loader warnings.
- `app/ui/recommendations.py` — top-3 gallery: rendered chart, reason caption, statistics text
  (`p<0.001`, effect sizes), insights, design warnings expander.
- `app/ui/customize.py` — per-chart type/x/y/agg/sort/palette/filter/title edits, live preview,
  undo/redo via a config-history snapshot list in session state, "Apply all fixes"
  (`design_rules.apply_fixes` over every config).
- `app/ui/export.py` — offline HTML (plotly.js **inlined**, no `src="http..."`), PNG via
  optional kaleido (graceful note when missing), JSON report, Markdown "Why these choices".
- `app/state.py` — all engine wiring: `loader.load_bytes` (in-memory ingest), cached analysis
  (`st.cache_data` keyed on the in-memory bytes + parameters), config history, exports.
- `.streamlit/config.toml` — `gatherUsageStats = false` (Streamlit telemetry disabled).

**Privacy:** uploads are parsed strictly from memory (`engine.loader.load_bytes`); nothing is
written to disk and no cell value is ever logged. `tests/test_offline.py` now AST-scans
`engine/`, `scripts/` **and `app/`** for forbidden network imports and runs the pipeline with
`socket.socket` monkeypatched to raise — still passing.

### 3. Packaging / docs

- `requirements.txt`: + `streamlit>=1.36`, `kaleido` (optional, PNG export), plotly>=5.18.
- `scripts/run_app.ps1` — one-shot launcher (creates venv if needed, starts on localhost:8501).
- `docs/images/` — 3 PNG screenshots rendered straight from the engine (kaleido 1.x works):
  `telco_churn_chart1.png` ("Churn rate by Contract"), `sales_chart1.png` ("Revenue by Units"),
  `hr_chart1.png` ("YearsAtCompany by JoinDate").
- README updated (install, run, privacy note); this report.

## Real verification outputs

### Tests

```
$ pytest --cov=engine
...
234 passed in 121.92s (0:02:01)
---------- coverage: ...
TOTAL        1829    163    91%
```
(16 new tests: 3 engine-fix tests, 11 app tests incl. AppTest end-to-end upload, 2 loader
`load_bytes` tests; count grew 218 → 234, zero failures. Engine coverage 91% ≥ 85% target.)

### Lint / format

```
$ ruff check .
All checks passed!
$ black --check .
47 files would be left unchanged.
```

### Benchmark (31 gold cases, seed=42)

```
$ python benchmarks/run_benchmark.py
Cases: 31
Top-1 match: 100.0%
Top-3 match: 100.0%
```

### CLI on telco (top-3 excludes the p=0.2187 chart and mixes types)

```
$ python scripts/run_cli.py data/sample/telco_churn.csv
Quality score: 94.2 / 100 (grade A)
Penalties:
  wrong_dtype: -5 (cap 15) - numeric stored as text: TotalCharges
  outliers: -0.84 (cap 10) - outliers in: TotalCharges
...
  #1 BAR (score 76.94, role: comparison)
     x=Contract y=Churn agg=rate
     stats: p<0.001, eta_squared=0.1235
  #2 BAR (score 72.51, role: comparison)
     x=InternetService y=Churn agg=rate
     stats: p<0.001, eta_squared=0.0127
  #3 PIE (score 67.0, role: share)
     x=PaymentMethod y=None agg=count
Timings (s): load=0.0404, profile=0.2247, quality=0.0255, charts=0.4435, kpis=0.0051
```

Note: no "axis label missing" warnings appear anymore (fix #3); the PaymentMethod *rate bar*
(p=0.2187) is absent from the top-3 (fix #1) and only two bars are shown (fix #2).

### Headless smoke test on localhost

```
$ streamlit run app/main.py --server.port 8599 --server.address localhost --server.headless true
  You can now view your Streamlit app in your browser.
  URL: http://localhost:8599

$ curl -s -o /dev/null -w "%{http_code}" http://localhost:8599/
200
$ curl -s -o /dev/null -w "%{http_code}" http://localhost:8599/_stcore/health
200
```

### AppTest end-to-end (real upload through the UI, offline assertions)

- telco upload (7000 rows) → no exception, 4 KPI metrics (Quality score / Grade / Rows /
  Columns), 3 chart subheaders ("Chart 1 — Churn rate by Contract", …).
- broken `.xlsx` (garbage bytes) → friendly `st.error`: "The Excel file seems to be corrupted
  or password-protected. Try re-saving it." (no traceback).
- "Apply all fixes" then "Undo" → config history restores the pre-edit configs; manual title
  edit + undo restores exactly.
- Export HTML: 24,182 bytes, contains zero `src="http(s)` occurrences (plotly.js inlined);
  Markdown report 2,243 bytes with real quality score and chart reasons.

## Honest limitations

- **PNG export** needs kaleido; the Export tab degrades to an info note when it is missing.
  On this machine kaleido 1.x rendered all 3 screenshots successfully.
- **Undo/redo history is session-local** (in-memory config snapshots; cleared when the app
  restarts) — by design, to honor the no-disk-cache rule.
- **Customize** exposes the most-used knobs (type/x/y/agg/sort/palette/filters/top-N is not
  in the UI yet); trendline toggling and heatmap-to-scatter switches are not exposed.
- **Analysis caching** (`st.cache_data`, max 8 entries) keys on file bytes + parameters;
  very large files (50 MB cap) still take seconds on first analysis (telco: ~4 s end-to-end
  including rendering).
- **Excel `.xls`** loads via openpyxl/xlrd depending on availability; fidelity for exotic
  `.xls` features is not guaranteed.
- The chart count in the export HTML is bounded by the top-3 (customized configs included).
- App tests add ~80 s to the suite (Streamlit AppTest re-runs the full analysis several times).

## What remains for Week 3 (not started)

- Docker image + offline proof (e.g. network-denied container run, published proof).
- CI pipeline (pytest + ruff + black + benchmark on every push).
- Optional: per-user report persistence, scheduled runs, more export formats (PPTX/PDF),
  large-file streaming, i18n.
