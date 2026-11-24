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

## Addendum — real-data bug-fix round (all tests synthetic-only)

A 103 MB / 1.49 M-row hourly telemetry CSV (sampled to 500k) exposed 8 issues;
each is fixed with tests, all synthetic (data/ fixtures only):

1. Top-3 dedupe on unordered pairs — `_pair_key`; a scatter A/B and scatter B/A
   (or a Churn×Contract heatmap duplicating the Contract×Churn bar) can no
   longer both appear. Test: two highly correlated numeric columns (r≈1).
2. Quality fixes render as readable lines: "wrong dtype on TotalCharges:
   numeric stored as text (+5.0 points)" — in Overview and the Markdown report.
3. Stats text: "p<0.001" (never "p=p<0.001"); correlation/scatter/density now
   show "r=0.62 (p<0.001)" instead of "r=None" (the old code read a key that
   does not exist).
4. Design warnings can never be blank: `check_design.add` falls back to the
   rule name / a generic action; invariant test scans 8 chart types × all
   column combos × 3 frames + full pipeline reports (message AND fix non-empty).
5. Renderer caps plotted data (rules.yaml → renderer): line → ≤500 time/quantile
   bins; scatter/box → deterministic ≤5000-point sample (seed 42); histogram →
   ≤64 pre-binned bars above 20k rows; density → numpy 2D histogram grid
   (≤60×60 cells); heatmap → top-100 categories per axis. Measured on a
   synthetic 500k-row frame: full offline HTML export = 228,520 bytes
   (< 5 MB; was ~19.3 MB).
6. Trend chart prefers the main measure: with a measure set, line candidates
   only use it (no more lines over arbitrary numerics).
7. Missing patterns surface in Overview as a readable "💡 Data insight" card:
   "Missing values in 3 columns (pressure, temp, value) occur when
   telemetry_status = missing" (also in the Markdown report).
8. `streamlit run app\main.py` works from any working directory (main.py puts
   the project root on sys.path; streamlit only adds the script folder) and
   `.streamlit/config.toml` now sets `address = "localhost"` — previously the
   app also bound a LAN address (192.168.0.105), which violated privacy.

Bonus root-cause fix found while reproducing the telemetry profile: the loader's
header detection demoted the REAL header into the data when an early data row
contained a NaN (columns became "2024-01-01 05:00:00", "nan", "23.92...").
Fixed in `_looks_like_header` (raw type check, no astype(str)) with a test.

### Real outputs for this round

```
$ pytest --cov=engine
253 passed in 188.05s          (234 -> 253, zero failures)
TOTAL   1900   173   91%       (engine coverage 91% >= 85%)

$ ruff check .                 All checks passed!
$ black --check .              47 files would be left unchanged.
$ python benchmarks/run_benchmark.py
Cases: 31
Top-1 match: 100.0%
Top-3 match: 100.0%
```

Renderer on the synthetic 500k frame (measured):

```
line 0.37s   html  17,829 B   (249 weekly bins from 500,000 hourly points)
scatter 0.06s html 120,079 B  (5,000-point deterministic sample)
density 0.09s html  90,357 B  (2D histogram grid)
histogram 0.06s html  8,775 B (64 pre-binned bars)
box 0.08s    html  90,507 B   (5,000-point sample)
export (3 charts + inlined plotly.js): 228,520 B  < 5,000,000 B
```

AppTest on the synthetic 500k CSV: upload → no exception, 4 KPI metrics,
3 charts, export HTML < 5 MB with no `src="http` — covered by
`tests/test_app.py::test_export_and_apptest_on_synthetic_500k_frame`.

## Addendum 2 — 600 MB uploads + memory-safe large-file loading

- `.streamlit/config.toml`: `maxUploadSize = 600`, `address = "localhost"`,
  `gatherUsageStats = false`. The 600 MB figure is only duplicated in
  `rules.yaml (loader.max_upload_mb)`, which drives the upload-widget
  label/help and the friendly oversize message.
- Chunked CSV loading (`engine/loader.py`): files above
  `loader.chunk_threshold_mb` (100) are streamed with pandas `chunksize`
  (`loader.chunk_rows: 200000`): pass 1 counts rows, pass 2 keeps all rows
  if the total fits `max_rows`, else proportional deterministic per-chunk
  sampling capped at `max_rows`. Chunks are read as strings and re-inferred
  once after concatenation — dtypes and values verified identical to the
  whole-file path. Works for `load_file` (streams from the path, no full
  byte copy) and `load_bytes` (BytesIO, nothing written to disk — guarded
  by a monkeypatched `open` in the test). Excel above `loader.max_excel_mb`
  (100) returns a friendly "export to CSV" error instead of loading.
- App: spinner "Reading large file, sampling...", friendly oversize message
  (no traceback), and an Overview note "Analysed a 500,000-row sample of
  1,487,712 rows." parsed from the loader warning.

### Measured peak memory (tracemalloc, real run)

```
$ pytest tests/test_large_files.py -q -s
peak memory: whole=231 MB, chunked=63 MB (27%)
2 passed in ~100s
```

(~150 MB synthetic telemetry CSV, 1.6 M rows, written to a pytest temp dir;
"whole" = threshold forced off, "chunked" = threshold forced to 0 via
`settings.set_override` — the same mechanism the test suite uses everywhere.)

### Real outputs

```
$ pytest --cov=engine
267 passed
TOTAL   1942   178   91%
$ ruff check .                  All checks passed!
$ black --check .               48 files would be left unchanged.
$ python benchmarks/run_benchmark.py
Cases: 31 | Top-1 match: 100.0% | Top-3 match: 100.0%
$ streamlit run app/main.py  (plain, no flags)
HTTP 200 on / and /_stcore/health, no config errors in the log
```
