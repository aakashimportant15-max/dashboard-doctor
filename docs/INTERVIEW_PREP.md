# Interview prep — Dashboard Doctor

Answers grounded in real facts of this repository. Every number traces to a
committed file (docs/PERFORMANCE.md, benchmarks/results.md, docs/PHASE0_REPORT.md,
docs/WEEK3_REPORT.md, tests/).

## 1. "Walk me through what this does."

Dashboard Doctor is a rule-based, privacy-first analytics engine with a CLI
and a Streamlit app. You upload a CSV or Excel file; it profiles quality with
the point-impact of every fix, recommends the top-3 diverse charts — each with
a written reason, a statistical test on the exact displayed series, and ranked
insights — suggests up to 4 KPI cards, checks chart design rules with
one-click auto-fixes, and exports a single offline HTML dashboard. At runtime
it is 100% offline: no telemetry, no uploads leave the machine, and
`tests/test_offline.py` proves it (AST import scan + analysis with all sockets
blocked).

## 2. "How do you pick which 3 charts to show?"

Every candidate chart gets a score: `0.5·data_fit + 0.3·readability +
0.2·insight_value` (weights in `config/rules.yaml`). Insight value comes from
a real paired test (chi-square / ANOVA / correlation) with a 0.5 penalty when
p ≥ 0.05 and a 0.92 multiplier when the effect is significant-but-weak. Then
diversity constraints select the top-3: distinct x-columns, unordered-pair
dedupe, at most 2 charts of the same type, at most 2 relationship-role charts
(with a 3.0-point margin that gives the last slot to a comparison/distribution
chart), and at most one chart per correlation family unless the new |r| gains
at least 0.15. The 61-case synthetic gold set (20 cases blind, expectations
locked before the first run) scores 100/100 top-1 — it was 93.4% before
rule tuning, and blind accuracy was 90% on the first run, both reported
honestly.

## 3. "How do you know the insights are trustworthy?"

Every trend insight is computed on the exact series the chart displays: the
renderer and the insight share one binning helper (`chart_data.display_series`),
so the r in the text always equals the chart's statistics r (a test pins this
to < 1e-6). When |r| is below 0.30 the text says "no clear trend", tied to the
same weak-effect labels as the statistics; a strong r with a < 5% fitted
change is worded "slight increase/decline". Correlations and group tests above
50,000 rows run on a seeded sample (`stats.test_sample_rows`) — deterministic,
and it made analyze() 5.7× faster at 500k rows with unchanged benchmark
results.

## 4. "What about privacy?"

Four layers: (1) 100% offline at runtime — AST scan of every engine, script
and app module plus a socket-blocked analysis run; (2) uploads are processed
in memory and never written to disk (guarded by a monkeypatched `open` in
tests); (3) PII detection (email/phone/Aadhaar-like/PAN/credit-card Luhn,
pattern AND column name, certain vs possible confidence) with one-click
partial or hash masking applied before analysis and export; (4) `data/real/`
is git-ignored and never read, mounted into Docker, or printed — the offline
battery greps the Dockerfile/compose for it.

## 5. "Tell me about performance."

Measured (tracemalloc + wall time, single runs): before Phase 4, analyze() took
25.9 s at 100k rows and 153.4 s at 500k rows. Profiling showed the top hot
spot was per-value pandas `.map` calls (4.7 s cumulative of 9.6 s profiled).
Fixes: vectorized the binary 1/0 mappings, capped stats tests at a seeded 50k
sample, computed the frame-wide insight base once instead of per chart, and
sampled type detection at 50k rows. After: 7.6 s at 100k (3.4×) and 27.0 s at
500k (5.7×) with the same benchmark scores. Peak memory is bounded (69 MB at
500k rows) because rendering samples at 5,000 points and the loader streams
big CSVs in 200k-row chunks (63 MB peak on a ~150 MB file vs 231 MB whole-file).

## 6. "What did the benchmark process look like?"

61 synthetic cases built with seed=42 covering every chart rule plus
degenerate inputs (all-ID columns, pure noise, constant column, one-row). 20
cases were "blind": I wrote their expected charts into `blind_cases.txt`
BEFORE running the engine on them, and the benchmark reports blind vs tuned
separately. First run: 93.4% top-1 overall, blind 90%. I fixed the four
failures only through general rules (concentration-based pie insight,
measure-across-target-groups bar, count-bar for lone categoricals, histogram
weight retune 0.7→0.6/0.5→0.45) — each recorded with before/after numbers in
docs/DECISIONS.md. No case-specific hacks; the full failure list ships in
benchmarks/results.md.

## 7. "What would you do next?"

(from the roadmap in README.md) The known costs: analyze() is still O(n²) over
numeric column PAIRS on wide frames; the chunked loader falls back to a
whole-file read for malformed ragged CSVs; `.xls` fidelity via xlrd is
unverified. Next: incremental/streaming profiling, a real user-testing round
(protocol ready, results pending), and CI on GitHub once the repo is pushed
(human step; workflow file and badges are ready).

---

## 4–5 real failures and how they were fixed (all documented in-repo)

1. **`streamlit run` import-path bug that AppTest missed.** Streamlit only adds
   the script's own directory to sys.path, so `import engine` worked under
   AppTest but crashed under `streamlit run app/main.py`. Fixed by inserting
   the project root into sys.path in `app/main.py` and adding a real
   `streamlit run` headless health-check to the verification battery
   (docs/WEEK2_REPORT.md).
2. **Duplicate (y,x) charts.** The top-3 once contained both "Churn×Contract"
   (heatmap) and "Contract×Churn" (bar) — the used-pairs check was ordered.
   Fixed with an unordered `_pair_key`, and two older tests were strengthened
   to assert hard pair uniqueness (docs/DECISIONS.md).
3. **Flaky Hypothesis deadline.** Property tests intermittently failed with
   `DeadlineExceeded` on slow CI-like runs. Fixed by setting
   `deadline=None` plus `max_examples=25` on every `@given` test; two
   consecutive full runs passed (commit `a971d16`).
4. **Trend insight contradicting the chart.** The insight computed slope/r on a
   monthly-resampled raw series while the chart displayed a differently-binned
   series ("rose 80% (r=0.94)" next to a chart with r=-0.011). Root-cause fix:
   shared binning helper for renderer and insights; test pins insight r to the
   chart's r within 1e-6 (docs/WEEK3_REPORT.md, Part A).
5. **Benchmark blind accuracy 90% before tuning.** The first honest run of the
   gold set failed 4 cases (blind 90%): a 2-group comparison produced no chart,
   near-uniform pies outsold signal-bearing charts, and a lone categorical had
   no candidate. Fixed via general rules only (see #6 above); before/after
   numbers in docs/DECISIONS.md items 74–77.
