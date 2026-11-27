# Dashboard Doctor — RULES.md

Every rule, threshold and weight the engine uses. All values live in `config/rules.yaml`
and are loaded once via `engine/settings.py`; every key has a code-level default so a
missing key never crashes. Numbers below show the shipped defaults.

## 1. Loading (loader.py)

| Rule | Default | Reason |
|---|---|---|
| Encoding fallback order | utf-8 → utf-8-sig → latin-1 | utf-8 covers most files; utf-8-sig handles Excel BOMs; latin-1 never fails (byte→char 1:1) and is warned about. |
| Max rows before sampling | 500 000 | keeps profiling interactive; deterministic sample (seed 42) so the same file always gives the same report. |
| Header detection | first of the top 10 rows with ≥60% non-null string cells, ≥80% of them non-numeric | skips junk/title rows exported by BI tools; a warning names the moved row. |
| Ragged CSV recovery | keep rows of the modal cell count | title rows usually have fewer cells than the real header; a warning is emitted. |
| Duplicate columns | renamed `col`, `col_1`, `col_2`… with a warning | pandas pre-mangles `a.1`; we normalize to `a_1`. |
| Fully-empty rows/cols | dropped, with a warning | common in Excel exports; empty columns carry no signal. |
| LoadError | only for missing files, unknown extensions, unreadable Excel | bad data inside a readable file must produce warnings, not crashes. |

## 2. Cleaning (cleaning.py)

| Rule | Default | Reason |
|---|---|---|
| Numeric text accepted | `1,200`, `$500`, `Rs 1,200`, `INR 900`, `45%`, ` 45 `, `(300)`→ −300, `-42` | the most common real-world number formats; stats report converted/unparsed/blank counts. |
| Blanks treated as missing | `""`, `na`, `n/a`, `nan`, `null`, `-`, `none` | standard missing markers. |
| Date parsing | sniff 13 common formats on a 10-value probe, then apply only the matching formats; flexible fallback only if a 20-value probe parses ≥30% | keeps parsing fast (100k rows < 2 s) and avoids misreading plain numbers. |
| Plain numbers are never dates | integer-looking strings are excluded from date parsing | prevents epoch-style misinterpretation. |
| Out-of-bounds timestamps | coerced to NaT (pandas ns range) | dates beyond year 2262 must not crash profiling. |

## 3. Profiling (profiler.py)

Type priority: **empty → constant → numeric-as-text (≥90% of text parses numeric) →
text-dates (parse success >90%) → boolean (2 unique) → id (unique ratio ≥98% + name hint/PII semantic)
→ numeric → categorical (unique ≤20 or ratio <5%) → text (avg length >50) → categorical (fallback).**

| Rule | Default | Reason |
|---|---|---|
| `constant_unique_threshold` | 1 | a column with one value carries no split signal. |
| `boolean_unique_threshold` | 2 | checked *after* numeric-as-text so `"1,200"/"500"` is not misread as boolean. |
| `id_unique_ratio` | 0.98 | ids are (nearly) unique per row; never used as chart axes. |
| `categorical_max_unique` / `categorical_ratio` | 20 / 5% | the usual elbow for "this is a category, not a label". |
| `text_avg_length_threshold` | 50 | long free text is neither a category nor an axis. |
| Name hints (tiebreakers, never overrides) | date/time/dt…, id/key/code…, amount/price/revenue/charges…, pct/percent/rate… | hints only break ties; a column is never a datetime just because it is called "date". Hints ≤3 chars match only as suffix/whole word (`customerID`→id, `notes`→not "no"). |
| Semantic types | email, url, phone, pincode, national-id-like, percent, currency, gender, city-like | regex-based, fully offline; date-like strings are excluded from the phone pattern. |
| PII flag | columns with email/phone/national-id semantics add a report warning | values are never printed, logged or stored. |
| Missing-pattern check | flag when ≥20% of a column's missing values sit in one category of another low-cardinality column AND that category's missing rate exceeds the overall rate | distinguishes "structural" missingness (e.g. free tier has no score) from random. |
| Outlier rule | plain IQR fence for symmetric data; log-scale IQR fence when |skew| >= 1.0 (log1p for positive skew, mirrored for negative); MAD fallback when IQR=0; skipped for 0/1 columns | skew-adjusted fences stop long tails from flagging ordinary values (lognormal: 45 -> 4 flags); shared helper profiler.outlier_bounds used by quality and insights. |
| Binary target detection | 2-unique boolean/categorical column whose name matches churn/attrition/target/… hints (any 2-unique column as fallback) | drives rate-based charts and KPIs. |
| Main measure detection | numeric column whose name matches amount/price/revenue/sales… hints (largest cardinality wins) | drives KPIs and bar/line y-axes; both are overridable via CLI. |

## 4. Quality scoring (quality.py)

Score = 100 − Σ(penalties), clamped to [0, 100]. Each penalty family has a cap:

| Penalty family | Cap | Formula | Reason |
|---|---|---|---|
| Missing values | 30 | avg weighted missing% × 1.5 | missingness is the biggest practical problem, hence the biggest cap. |
| Duplicate rows | 15 | duplicate share × 100 | duplicated rows distort every aggregate. |
| Wrong dtype | 15 | 5 per numeric-as-text column | text numbers silently break sorting/aggregation. |
| Inconsistent text | 20 | 5 per affected column | case/whitespace variants split categories invisibly. |
| Outliers | 10 | outlier share × 100 (weighted) | outliers skew means; important columns (target/measure) count 2×. |
| Constant columns | 10 | 5 per constant column | they waste space and can mislead. |
| Business logic | 10 | 5 per violated rule | negative ages, future dates, end-before-start are hard errors. |

- **Important columns** (detected target and main measure) are weighted ×2 in the
  missing and outlier penalties.
- **Inconsistent text detection**: case/whitespace variants plus `difflib.SequenceMatcher`
  fuzzy matches (ratio ≥ 0.85), only for columns with ≤50 unique values (speed guard).
- **Fixes**: each fix names exact columns and carries `impact` = the score gain if that
  single issue were removed (re-scoring with that penalty skipped). Impacts therefore
  sum exactly to the total penalty. Clean data must score ≥ 95.

## 5. Statistics (stats_tests.py)

| Rule | Default | Reason |
|---|---|---|
| Significance alpha | 0.05 | the standard convention. |
| χ² independence | needs ≥5 paired rows, ≥2×2 table, ≤25 categories, ≤20% expected cells <5 | guards the approximation; Cramér's V for effect size. |
| Group difference | ANOVA when variance ratio <10 and smallest group ≥30, else Kruskal-Wallis | ANOVA only when its assumptions are plausible; effect sizes η² / ε². |
| Correlation | Pearson + Spearman with p-values | Spearman catches monotonic non-linear links. |
| Degenerate inputs | return `{"valid": False, "reason": ...}` | never raise on constant columns, tiny groups, NaNs. |
| Effect labels | negligible/weak/moderate/strong from configured thresholds (Cramér: .10/.30/.50, η²: .01/.06/.14, r: .10/.30/.50) | consistent, cautious wording everywhere. |

## 6. Chart rules (chart_rules.py)

Score = 0.5·data_fit + 0.3·readability + 0.2·insight_value (weights in rules.yaml).

| Rule | Default | Reason |
|---|---|---|
| datetime + numeric | line (data_fit 0.9, role trend) | time order is the story. |
| categorical ≤7 + numeric/target-rate | sorted vertical bar (0.9, comparison) | few bars compare cleanly; pie rejected (not parts of a whole). |
| categorical 8–20 | horizontal bar sorted desc (0.85) | vertical labels would be cramped. |
| categorical >20 | horizontal bar top-10 + Others (0.8); stats computed on the top-10 subset | readable, and the statistics match what is displayed. |
| share-of-total ≤5 categories | pie allowed (0.6, role share), bar preferred | pie only when few slices. |
| single numeric | histogram (0.8 distribution) | the distribution is the story; with ≥2 numeric columns the histogram drops to 0.55 fit (pairwise views exist). |
| numeric + numeric | scatter (0.75, relationship); density view above `density_row_threshold` = 5 000 rows; trendline only when \|r\| > 0.5 | avoids overplotting; trendline only when it is statistically justified. |
| categorical + categorical | heatmap (0.7, relationship) when the cross ≤400 cells | interaction patterns. |
| numeric by category (3–20 groups) | box plot (0.6, distribution) | spread within groups matters. |
| Axis exclusions | id/text/empty/constant columns are never x or y; the target never groups itself | garbage axes and degenerate charts are silently rejected as candidates. |
| Binary target | grouped as a RATE (mean of 1/0), e.g. churn rate by Contract | rates are comparable across group sizes. |
| Insight value | min(1, effect/0.5) from the paired test; ×0.5 penalty when p ≥ 0.05; neutral 0.3 when no test applies | non-significant relationships cannot headline a chart. |
| Diversity | top-3 covers different roles; after the top chart, a trend/distribution chart is preferred, then a new role, then by score | the spec asks for one trend/distribution, one comparison, one relationship, never 3 near-identical charts. |
| Reasons | full sentences naming columns, counts, and why alternatives were rejected | every suggestion must be explainable. |

## 7. KPIs (kpi.py)

- Max 4 cards (`kpi.max_kpis`). Candidates: total, average, binary-target rate,
  top category share, growth first-vs-last month (+ period-over-period comparison, trend
  up/down/flat) — growth and rate only with ≥30 rows, growth only when a datetime exists.
- ID columns are never used. A user-supplied `measure` overrides the detected one.
- Rate and share KPIs are formatted as percentages.

## 8. Insights (insights.py)

- Types: Trend, Share, Gap ("3.6x higher"), Outlier (IQR), Correlation, Share.
- Suppressed below `insights.min_rows` = 30 rows; gaps/correlations suppressed when
  p ≥ 0.05; ranked by importance (effect size + significance), capped at 8.
- Every number in the text is computed from the `evidence` dict (tests assert this).
- Correlation wording is always "is associated with", never "causes".
- Outlier fallback for mostly-constant columns: MAD, then mode-based fence.

## 9. Design rules (design_rules.py)

| Rule | Threshold | Auto-fixable |
|---|---|---|
| Max colors | 7 (analyst) / 5 (manager) | no |
| Pie slices | >5 → flag, suggest bar | no |
| Unsorted bar | flag, sort desc | yes |
| Long labels | >15 chars → horizontal bar | yes |
| Missing title / axis labels | generated text (`"<y> by <x>"`) | yes |
| Red-green-only palette | colorblind warning → okabe_ito | no |
| Bar y-axis | must start at 0 (except rate charts) | yes |
| Low contrast | WCAG ratio <3.0 vs white, one consolidated warning per palette | no |
| Audience | "manager" is stricter (5 colors, 8 labels) | — |
| Dashboard level | >8 charts; duplicate charts; no overview (line/bar) chart | — |

`apply_fixes(config, warnings)` returns a NEW ChartConfig with every auto-fixable fix
applied; the original is never mutated. Palettes: Okabe-Ito (colorblind-safe),
Tableau-muted, viridis subset — `config/palettes.yaml` with WCAG contrast metadata.

## 10. Chart data shaping + renderer (chart_data.py, renderer.py - Week 2)

| Rule | Default | Reason |
|---|---|---|
| prepare_chart_data | filters -> aggregation -> sort -> top-N + "Others" | pure function; input frame never mutated; ValueError on bad configs. |
| rate aggregation | binary Yes/No/1/0/True/False mapped to 1/0 then mean | target-rate bars match the engine's statistics exactly. |
| top-N + Others | top N by aggregated value; remaining rows re-aggregated as "Others" with the same function | mean/rate for "Others" must be computed from raw rows, not averaged from group means. |
| Pie data | value counts per category, sorted desc | pies are share-of-total. |
| Heatmap data | crosstab of x and y | counts per cell. |
| Renderer | plotly express, render(df, cfg) -> go.Figure | blueprint skeleton; figures offline; figure_to_html inlines plotly.js. |
| Bar colors | single trace, per-bar colors cycled from the first 7 palette colors | keeps the design "max 7 colors" rule true in the render. |
| Scatter trendline | drawn only when config.trendline is set AND recomputed abs(r) > 0.5; scipy pearsonr + numpy polyfit | no statsmodels dependency; the flag comes from chart_rules, the renderer double-checks. |
| y_axis_zero | rangemode="tozero" for bar/line when config flag is True | bars must encode length from zero. |

## 11. Pipeline (pipeline.py)

- One `analyze()` call → JSON-serializable report
  `{meta, profile, quality, charts[], kpis[], dashboard_warnings[], warnings[], timings}`.
- Every stage is wrapped: on failure the report carries `Stage '<name>' failed (<ErrorType>)`
  and the remaining stages still run. **No data values are ever logged** — only column
  names, counts and statistics.
- In-memory cache keyed by (data fingerprint + arguments), size 16; no disk cache;
  `clear_cache()` for tests.
- 100% offline: the import scanner (`tests/test_offline.py`) forbids network modules in
  `engine/` and `scripts/`, and `analyze()` runs with `socket.socket` monkeypatched to raise.

## 12. Week-2 Step-0 additions (rules)

| Rule | Default | Reason |
|---|---|---|
| Top-3 diversity | distinct x column and distinct (x, y) pair for every chart when an alternative exists; role diversity only as tie-breaker in a 3-point score window | two charts about the same dimension answer the same question. |
| Target rate by numeric bucket | quantile buckets (default 5, charts.target_rate_buckets) when a binary target exists and the numeric has >= 10 distinct values; scored with a real group test on the bucketed series | rate-vs-bucket shows the relationship a plain distribution hides. |
| Histogram with binary target | data_fit capped at 0.5 | with a target, rate comparisons beat raw distributions. |
| Share insights | suppressed on 2-unique columns (incl. the binary target majority class) and near-uniform splits (share_dominant_min 0.6 or gap >= share_min_gap 0.15) | majority-class share is trivial; 50/50 splits are not a story. |
| Contrast check | text/label colors only (ChartConfig.text_color), WCAG ratio vs white, threshold 3.0; fills never flagged | light fills are fine; unreadable text is the real problem. |
| Skew-adjusted outlier fence | log-scale IQR (skew-adjusted) when |skew| >= profiler.skew_high = 1.0; MAD fallback; shared by profiler + insights | fewer false outliers on skewed measures; consistent everywhere. |
| Titles | rate charts "<Target> rate by <x>"; pies "<x> share of total" | titles name the actual quantity shown. |

## 13. Week-2 Part B additions (ranking + app)

Ranking (`rules.yaml` -> charts):
- `non_significant_score_factor: 0.90` — when a chart's own group/correlation
  test is valid and `p >= stats.significance_alpha`, the WHOLE candidate score
  is multiplied by this factor. Significant alternatives must outrank noise.
- `max_same_type: 2` — at most 2 charts of the same type in the top-3 (hard
  cap applied after the distinct-x constraint, before the role tie-break).
- `pie_data_fit: 0.7`, `pie_readability: 0.8`, `hist_fit_single: 0.6`,
  `hist_fit_multi: 0.45`, `pie_insight: 0.4`, `pie_insight_weak: 0.2` — generic
  weights, moved from hardcoded values into `rules.yaml` during benchmark
  tuning after the two rules above.

Profiler:
- 2-unique-column fallback target now prefers boolean-like values
  (`Yes/No`...) over arbitrary codes (`T1/T2`) — `_outcome_score`.

Design:
- `missing_x_label` / `missing_y_label` warnings removed: the renderer always
  generates axis labels from x/y, so a rendered figure can no longer lack one.

Streamlit app (Week 2 Part B):
- uploads parsed in memory via `loader.load_bytes` (never written to disk);
- Streamlit telemetry off (`.streamlit/config.toml`, `gatherUsageStats=false`);
- exports are offline: HTML has plotly.js inlined (no `src="http..."`);
  PNG via optional kaleido (graceful skip); JSON + Markdown reports.

## 14. Real-data bug-fix round (synthetic-only tests)

- Top-3 dedupe now uses the UNORDERED column pair (`chart_rules._pair_key`):
  two charts on (a,b) and (b,a) can never both appear.
- Renderer caps: `rules.yaml -> renderer` (max_plot_points 5000, line_bins 500,
  hist_bins 64, density_bins 60, heatmap_max_side 100; direct-trace thresholds
  hist_direct_rows / density_direct_rows 20000). Line = time/quantile bins,
  density = numpy 2D histogram, scatter/box = deterministic sample (seed 42).
- Loader: header detection no longer demotes the real header when an early
  data row contains NaN (raw type check, no astype(str)).
- Design warnings: guaranteed non-empty message and suggested_fix (fallbacks
  in `add()`), plus an invariant test over many configs and pipeline reports.
- App: fixes rendered as readable lines ("name on columns: detail (+N points)"),
  stats as "p<0.001" / "r=0.62 (p<0.001)", missing patterns as a Data insight
  card, sys.path fix for plain `streamlit run`, server.address=localhost.

## 15. Large-file loading (600 MB uploads)

`rules.yaml -> loader`:
- `max_upload_mb: 600` — upload cap; mirrored by `.streamlit/config.toml`
  `maxUploadSize = 600`; drives the app label/help and the oversize message.
- `chunk_threshold_mb: 100` — CSVs above this stream chunk-by-chunk
  (`chunk_rows: 200000`); deterministic sample capped at `max_rows`;
  total row count reported in the existing warning.
- `max_excel_mb: 100` — larger Excel files get a friendly "export to CSV"
  error instead of an unbounded in-memory load.
- Chunks are read as strings and re-typed once after concatenation
  (`loader._coerce_dtypes`), matching whole-file pandas inference
  (numeric / bool / text; dates stay text as pandas infers them).
