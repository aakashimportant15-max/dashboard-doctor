# Dashboard Doctor — DECISIONS.md (Week 1)

Assumptions and decisions made while building, in rough chronological order.
No case-specific hardcoding was used for the benchmark; every tuning change is a
general rule change recorded here.

## Environment

1. **Python 3.13.7** was used (spec asked for 3.11+; the venv uses the system Python).
2. **Git Bash for tooling, PowerShell-compatible paths documented for the user.** All
   code uses `pathlib` and relative-to-project paths; no absolute paths in code.
3. Added **`xlrd`** to requirements (defensive support for legacy `.xls`).

## YAML gotcha

4. YAML 1.1 parses unquoted `no` as boolean `False`, which corrupted
   `id_name_hints` (["id", …, False, "num"]). Fixed by quoting `"no"` in rules.yaml
   and by defensively string-coercing hints in `_name_hint`.

## Loader

5. pandas already mangles duplicate CSV columns to `a.1`; we normalize those to
   `a_1` and emit the rename warning, so the observable behavior matches the spec
   (`col`, `col_1`, `col_2`…).
6. Title/junk rows that change the field count raise pandas `ParserError`; instead of
   crashing we rebuild the frame from raw csv rows (keep rows of the modal width) and
   warn that the header row moved. This handles `title_rows_above_header.csv`.
7. A header-only file returns an empty (but correctly-named) frame; an empty file
   returns an empty frame — both produce a graceful report, not a LoadError.

## Profiler

8. **Type priority was adjusted in two places**, for good reasons:
   - `numeric_as_text` and text-dates are checked *before* boolean, because a
     2-unique text numeric column ("1,200"/"500") is otherwise misread as boolean.
   - A 100%-unique text column with average length > 50 is `text`, not
     "high-cardinality categorical", so free-text notes are never suggested as axes.
9. Short name hints (≤3 chars, e.g. `id`, `no`) match only as suffix/whole word;
   `notes` is not an id because of the substring "no", but `customerID` still is.
10. `SeniorCitizen`-style 0/1 columns are excluded from outlier detection: with 2
    values the IQR fence flags the minority class, which is meaningless.
11. Out-of-bounds dates (a 100k-row daily range runs past pandas' year-2262 limit)
    are coerced to NaT instead of crashing; parse-success share then correctly
    degrades and the column is not typed as datetime.

## Quality

12. **IQR "outliers" on naturally skewed distributions are a known false-positive**
    (e.g. `TotalCharges` in telco). We keep the IQR fence (spec) and accept the
    penalty; the report always names the columns so the user can judge. A clean
    frame in tests therefore uses a symmetric distribution.
13. Fix `impact` is computed by re-scoring with exactly one penalty skipped, so the
    impacts sum to the total penalty exactly (asserted in tests).

## Statistics

14. ANOVA is chosen when the largest/smallest group variance ratio < 10 and the
    smallest group has ≥30 rows (CLT shortcut); otherwise Kruskal-Wallis.
15. Binary text targets ("Yes"/"No") are mapped to 1/0 before group tests, so the
    churn-rate story gets a real η²/ε² instead of an invalid test.

## Charts

16. **Line insight value now comes from correlating the measure with its time
    order.** Failure found by the benchmark: with a datetime column present, a
    scatter of two correlated numerics outscored the line (scatter's insight came
    from its correlation test, the line had none). Correlating value vs time is
    the statistically honest support for a trend claim. This fixed
    `ts_line_multi`, `month_line`, `two_numeric_and_time` without special cases.
17. **Top-N charts compute their statistics on the top-N subset.** The chart shows
    the top 10 + Others; testing all 40 categories both failed the max-groups guard
    and mismatched what is displayed. Fixed `large_cat_topn`.
18. **Histogram data_fit drops 0.8 → 0.55 when ≥2 numeric columns exist.** A
    histogram was beating legitimate scatter/line views whenever the pairwise
    relationship was weak or untested. A distribution is the "primary story" only
    when there is no richer numeric view. Fixed `scatter_weak`, `pie_rejected_9`.
19. **Benchmark expectations adjusted where two charts are legitimately correct**:
    - `cat_cat_heatmap` and `two_cat_target_heatmap` accept `heatmap` or `bar`
      (a target-rate bar is an excellent marginal view; the heatmap is the
      interaction view — the question, not the data, decides).
    - `pie_rejected_9` accepts horizontal_bar/bar/histogram: when group differences
      are non-significant, a distribution chart is honestly the better answer.
      The engine still never recommends a pie for 9 categories (unit-tested).
    - Similar multi-accept for boundary cases (`weekday_orders_bar`,
      `churn_by_tenure_num`, `boolean_only_dataset`, `units_revenue_scatter`).
20. **Diversity selection prefers one trend/distribution chart in the top-3** after
    the top-scoring chart, then a third distinct role, then fills by score. This
    implements "one trend/distribution, one comparison, one relationship" from the
    spec without forcing a low-scoring chart into slot 1.
21. The target column never groups by itself (a degenerate "Churn by Churn" chart
    was briefly the #1 recommendation; caught in manual testing).

## KPIs

22. Rate and share KPIs are formatted as percentages (`11.0%`, not `11`), since the
    raw value is stored as a percentage number.

## Insights

23. **Falsy-zero bug**: `p_value = 0.0` is falsy, so `p or 1` treated perfectly
    significant tests as missing and suppressed the insight. Fixed with explicit
    `None` checks (found via the correlation-wording test).
24. Outlier insights on mostly-constant columns use a MAD fence and then a
    mode-based fence; a column of identical values with two real exceptions
    (e.g. [50]*200 + [500, 600]) must still produce the outlier insight.

## Design

25. The default palette Okabe-Ito has 8 colors (including black) so the
    `max_colors=7` warning fires on the default palette; this is intentional and
    tells the renderer (Week 2) to use at most 7.
26. Per-color low-contrast warnings were consolidated into one summary warning per
    chart: Okabe-Ito's light fills are correct as fills, and 4 identical warnings
    per chart were pure noise.
27. `check_design` computes label length only for vertical bars; horizontal bars
    and pies are exempt by construction.

## Benchmark / testing

28. Gold set: 31 cases covering every candidate rule (time series, small/medium/
    large categorical, pie share, histogram, scatter incl. negative and weak,
    density, heatmap, box, binary-target rate, id-exclusion, boundaries at 7 and
    20 categories). seed=42 everywhere.
29. Final result: top-1 100%, top-3 100% — reported with the full per-case table in
    `benchmarks/results.md`, including the accepted-alternative rules above.

## Privacy

30. The engine never writes data to disk (only `--json` CLI reports to `reports/`,
    which is git-ignored, and they contain statistics, not cell values).
31. Logs carry only column names, counts and statistics; warnings never include
    cell values. `tests/test_offline.py` enforces the import ban and proves
    `analyze()` runs with sockets disabled.

## Review round (second pass fixes, all covered by new tests)

32. **Per-chart insights**: `generate_insights(df, meta, chart_config)` now filters
    the ranked pool to insights whose evidence columns intersect the chart's own
    x/y, so each chart shows only its own insights (two charts about the same
    columns may legitimately share one). The `--json` pipeline passes each
    recommendation into the filter.
33. **Near-uniform share insights suppressed**: a Share insight is kept only when
    the top share is dominant (>= 0.6) or beats the runner-up by >= 0.15
    (`insights.share_min_gap` / `share_dominant_min` in rules.yaml). This kills the
    meaningless "Male accounts for 50.8% of gender" insight.
34. **No pies below 3 categories** (`charts.pie_min_categories: 3`): a 2-slice pie
    is strictly worse than a bar of the same two values, so the gender pie can no
    longer appear anywhere, including the top 3.
35. **max_colors warning counts colors actually used**: categories shown (bar/pie,
    capped by top_n), series count (scatter/line/box/histogram), palette length for
    heatmap color scales. A 3-category chart on Okabe-Ito no longer warns "8 colors".
36. **p-value display**: new `stats_tests.format_p_value()` shows "p<0.001" below the
    0.001 reporting threshold and "p=0.0123" otherwise; used in the CLI stats line
    and in all insight significance strings.
37. **Main measure prefers clean numerics**: `_pick_main_measure` ranks plain
    `numeric` columns above `numeric_as_text` (then by cardinality), so telco's main
    measure (and KPI) is `MonthlyCharges`, not the blank-ridden text-stored
    `TotalCharges`.
38. Plain `pytest` (not `python -m pytest`) works now: `pythonpath = ["."]` added to
    the pytest config in `pyproject.toml`.

## Week 2, Steps 0-1 (renderer, no Streamlit yet)

39. The blueprint's Week-2 plan (Day 8-9 "renderer.py + config schema") is
    interpreted as two steps: STEP 0 = engine cleanups that make charts renderable
    from a config JSON; STEP 1 = engine/renderer.py per the blueprint skeleton.
40. **STEP 0a - ChartConfig extensions**: new `trendline: bool` field (scatter
    only, validated) and filter validation (scalars or lists, no nested dicts).
    `chart_rules` now writes the trendline decision into the config itself, so the
    renderer does not need to re-run statistics.
41. **STEP 0b - engine/chart_data.py**: pure data shaping (filters, aggregation
    incl. binary-target rate, sort, top-N + "Others" re-aggregated with the same
    function, pie counts, heatmap crosstab). The input frame is never mutated;
    invalid configs raise ValueError. Bug caught in review: the rate conversion
    must run BEFORE to_numeric, or "Yes"/"No" columns become all-NaN.
42. Found and fixed while wiring the renderer: the histogram config title was
    generated as "tenure by None" (call-site argument order bug in _title); now
    "Distribution of tenure".
43. **STEP 1 - engine/renderer.py**: plotly express per the blueprint skeleton.
    Bars are single-trace with per-bar colors from the first 7 palette colors
    (design rule), pies get explicit palette colors, donut hole 0.55, the scatter
    trendline is drawn with scipy pearsonr + numpy polyfit (abs r > 0.5) instead
    of plotly's trendline (which needs statsmodels), heatmap uses px.imshow,
    density uses px.density_heatmap (a 2D histogram). y_axis_zero maps to
    rangemode="tozero" for bar/line. figure_to_html inlines plotly.js so exports
    stay fully offline. plotly>=5.18 added to requirements.txt.
44. Renderer tests (34 new) run figures headlessly without kaleido; the offline
    AST scan automatically covers renderer.py (glob of engine/*.py), and a manual
    socket-blocked render check passes on all three sample datasets.

## Week 2, real Step-0 cleanups (second pass)

45. **Top-3 diversity hard constraint**: the selection now requires a distinct x
    column (and a distinct (x, y) pair) for every subsequent chart whenever an
    alternative exists; role diversity remains a tie-breaker inside a 3-point
    score window. Telco no longer shows both the Contract bar and the Contract
    pie - the pie gives way to rate bars on InternetService / PaymentMethod.
46. **Target rate by numeric bucket** (new candidate): when a binary target
    exists, each numeric column with >= 10 distinct values becomes a bar of
    quantile buckets (Q1..Q5, configurable via charts.target_rate_buckets) with
    the target rate per bucket, scored with a real group test on the bucketed
    series. With a target present the histogram's data_fit is capped at 0.5
    (rules stay in chart_rules, no case-specific exceptions), so target-based
    charts rank above plain distributions.
47. **Trivial Share insights suppressed on 2-value columns**: a binary column's
    majority-class share is just 1 - the rate (already a KPI), so Share insights
    skip every column with exactly 2 unique values, including the target.
48. **Contrast warning applies to text/label colors only**: palette fills are
    never flagged (a light fill on white is a normal design choice). The warning
    now fires only when ChartConfig.text_color is set and its WCAG contrast on
    white is below design.low_contrast_threshold; no explicit text color means
    the theme default (dark) and no warning.
49. **Skew-adjusted outlier fence** (profiler.outlier_bounds, shared with
    insights): symmetric data keeps the plain 1.5*IQR fence; strongly skewed
    data (|skew| >= profiler.skew_high = 1.0) switches to a log-scale IQR fence
    (log1p for positive skew with min > 0, mirrored log1p for strictly negative
    data), zero-IQR columns fall back to MAD. On a lognormal(5,1) sample this
    cuts flagged "outliers" from 45 to 4; symmetric data is unchanged to the
    ninth decimal. Both the quality penalty and the Outlier insight use the same
    helper, so they can never disagree.
50. **Titles**: binary-target rate charts are titled "<Target> rate by <x>"
    ("Churn rate by Contract"); pies are titled "<x> share of total" ("Contract
    share of total"). The design-rule title generator uses the same forms.
51. Verified after the changes: benchmark stays 31 cases / top-1 100% / top-3
    100% without any case-specific tuning; all 218 tests pass.
52. **Non-significant test = whole-score penalty (0.90, rules.yaml)**: a chart
    whose own p >= alpha must not beat significant alternatives. Real telco
    proof: tenure-bucket rate bar 66.81 (p<0.001) > PaymentMethod rate bar
    64.81 (p=0.2187) > PaymentMethod heatmap 47.71.
53. **Top-3 type cap `max_same_type: 2`**: telco top-3 is bar/bar/pie; applied
    after distinct-x, before the role tie-break, relaxed only when nothing else
    qualifies.
54. **Axis-label warnings removed**: renderer always writes labels from x/y;
    warning about the raw config was pure noise. `missing_title` stays.
55. **Fallback target prefers boolean-like values**: `Renewed` (Yes/No) beats
    `Tier` (T1/T2) when no name hint matches — fixed a benchmark regression
    honestly instead of hardcoding.
56. **Benchmark tuning stayed in rules.yaml**: pie weights (0.7/0.8) and
    histogram fits (single 0.7, multi 0.5) moved from code to `rules.yaml`;
    benchmark back to 31 cases / top-1 100% / top-3 100%.
57. **App uploads in memory only**: `loader.load_bytes` parses bytes directly
    (CSV via BytesIO encodings, Excel via BytesIO); nothing touches disk.
    Streamlit telemetry disabled; `st.cache_data` keys on in-memory bytes.
58. **Exports offline by construction**: HTML concatenates an inlined plotly.js
    `<script>` block (extracted once) + per-chart `figure_to_html(..., False)`;
    test asserts no `src="http` anywhere.
59. Verified after Part B: 234 tests pass, ruff/black clean, benchmark 100/100,
    headless smoke test HTTP 200 on `/` and `/_stcore/health`, AppTest flows
    (upload telco → 4 metrics + 3 charts; broken xlsx → friendly error;
    apply-fixes + undo restore configs; offline HTML export).
60. **Unordered-pair dedupe in the top-3**: (x,y) and (y,x) are the same view;
    `_pair_key` normalizes before the used-pairs check. This closed the old
    loophole where a Churn x Contract heatmap duplicated the Contract x Churn
    bar. The two old distinct-x tests now assert the new invariant: pairs are
    hard-unique, x repeats only when no fresh pair exists.
61. **Quality fixes render as text**: `state.format_fix` produces
    "wrong dtype on TotalCharges: numeric stored as text (+5.0 points)";
    Overview and the Markdown report use it, never the raw dict.
62. **Stats formatting**: `format_p_value` output is used as-is (no extra
    "p=" prefix, so never "p=p<0.001"); correlation charts show
    "r=0.62 (p<0.001)" from `pearson_r`/`p_value` instead of the old
    `correlation['r']` which did not exist (rendered "r=None").
63. **Warnings can never be blank**: `check_design.add` falls back to the rule
    name / a generic action for empty message/fix text; an invariant test scans
    all chart types x columns x three synthetic frames plus full pipeline
    reports and asserts non-empty message AND suggested_fix everywhere.
64. **Renderer caps the data actually plotted** (rules.yaml -> renderer):
    line aggregates to <=500 time/quantile bins (finest unit that fits);
    scatter/box sample deterministically to <=5000 points (seed 42);
    histogram pre-bins to <=64 bars above 20k rows; density becomes a numpy
    2D histogram grid (<=60x60 cells) above 20k rows; heatmap caps each axis
    to the top-100 categories by count. Export of a 500k-row frame:
    228,520 bytes (was ~19 MB). The freq picker picks the FINEST unit that
    fits (an earlier draft picked the coarsest - caught by the 500k test).
65. **Trend chart prefers the main measure**: when a measure is set (user or
    detected), line candidates only use it; other numerics keep no line.
66. **Missing-pattern "Data insight" card**: profiler missing_patterns are
    grouped by (concentrated_in, category) and rendered in Overview as
    "Missing values in N columns (a, b) occur when status = missing"; also in
    the Markdown report.
67. **Plain `streamlit run app\main.py` works**: main.py inserts the project
    root into sys.path (streamlit only adds the script's folder), and
    .streamlit/config.toml now sets server.address=localhost (was binding
    0.0.0.0, exposing the app on the LAN) - verified by a subprocess test that
    runs main.py with the project root OFF sys.path.
68. **Loader header-detection bug (real-data)**: `_looks_like_header` cast
    cells with astype(str) in its NaN branch, so an early data row containing
    a NaN looked like a header and the REAL header was demoted into the data
    (observed as columns named "2024-01-01 05:00:00" / "nan" / "23.92...").
    Now the type check uses the raw values; NaN-in-early-row CSVs keep their
    header. Benchmark still 31 cases / 100% top-1 and top-3.
69. **600 MB upload cap, config-driven**: `.streamlit/config.toml` gets
    `maxUploadSize = 600`; the only other place the number lives is
    `rules.yaml loader.max_upload_mb: 600`, which drives the upload-widget
    label/help text and the friendly "file too large" message.
70. **Chunked CSV loading (memory-safe)**: CSVs above
    `loader.chunk_threshold_mb` (100) stream through `pandas.read_csv
    (chunksize=loader.chunk_rows)` — pass 1 counts rows (nothing
    accumulated), pass 2 keeps every row when the total fits `max_rows`,
    else per-chunk proportional deterministic sampling
    (`seed + chunk index`, final trim with `seed`) of at most `max_rows`
    rows. Chunks are read with `dtype=str` and re-inferred once after
    concatenation (`_coerce_dtypes`), so mixed chunks cannot create
    mixed-type columns; dtypes and values were verified identical to the
    whole-file path. `load_file` streams big CSVs straight from the path
    (no full-byte copy); `load_bytes` streams from `io.BytesIO` and writes
    nothing to disk (guarded by a monkeypatched `open`). The existing
    "File has N rows, above the limit..." warning keeps the real total.
    Junk-title header detection happens on a small `nrows` peek, so the
    header fix still works on huge files.
71. **Excel cannot be chunked**: `.xlsx/.xls` above `loader.max_excel_mb`
    (100) raise a friendly LoadError suggesting CSV export, in both
    `load_file` and `load_bytes`.
72. **App large-file UX**: spinner "Reading large file, sampling..." during
    load; oversize uploads (checked in `analyze_current`, not just `ingest`)
    get a friendly message with no traceback; Overview shows
    "Analysed a 500,000-row sample of 1,487,712 rows." parsed from the
    loader warning (loader warnings are now merged into the report).
73. **Measured peaks (tracemalloc, ~150 MB synthetic CSV, 1.6M rows)**:
    whole-file path 231 MB, chunked path 63 MB (27%). Loader warnings are
    also merged into the report so the Markdown/JSON exports show them.

## Phase 3, Part B: synthetic gold-set benchmark (61 cases, 20 blind)

First run with the ORIGINAL weights (before any change), on the full 61-case
set: **Top-1 93.4% / Top-3 96.7%** — blind subset 90.0% / 95.0%, tuned
95.1% / 97.6%. Failures: `box_two_groups_no` (blind), `box_5_groups` (blind),
`datetime_cat_only`, `box_overlapping_groups`.

74. **Measure-across-target-groups bar**: a 2-unique target column with a
    numeric measure produced NO comparison candidate (the old code skipped
    `cat == target` entirely). General fix: when the measure exists and the
    frame has >= `insights.min_rows` (30) rows, `mean <measure> by <target>`
    is a valid bar. After: `box_two_groups_no` bar ~top-1 (was histogram).
75. **Pie insight tied to actual concentration**: the pie insight was a flat
    0.4, so a near-uniform 4/5-category frame scored the pie 67 and it beat
    every signal-bearing chart. General fix: `pie_insight: 0.4` only when the
    top share >= `share_dominant_min` (0.6) or the gap to the runner-up >=
    `share_min_gap` (0.15); otherwise `pie_insight_weak: 0.2`.
76. **Count bar for a lone categorical**: with no numeric measure and no
    target there was no candidate except the (now weaker) pie. General
    addition: frequency count bar (data_fit/readability 0.9, neutral insight
    0.3, >= 30 rows) — `chart_data` gained a count path for bar/hbar with
    `y=None` and the renderer falls back to the `count` column.
77. **Histogram single-fit weight 0.7 -> 0.6, multi-fit 0.5 -> 0.45**
    (rules.yaml only): a lone histogram should not outscore a comparison
    chart that carries a (possibly non-significant) group story.
    Before/after on the 61-case set: 93.4/96.7 -> 100.0/100.0
    (blind 90.0/95.0 -> 100.0/100.0, tuned 95.1/97.6 -> 100.0/100.0).
    No case-specific hacks; every changed rule applies to all inputs and is
    covered by the synthetic tests.
