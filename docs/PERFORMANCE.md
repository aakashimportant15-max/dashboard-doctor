# Performance (SYNTHETIC data, measured)

All numbers below are real measurements from a single run of `scripts/benchmark_performance.py` on this machine. The data is synthetic (seed=42); nothing from `data/real` is used.

## Machine

- OS: Windows 11 (AMD64)
- Python: 3.13.7 | pandas 3.1.1 | numpy 2.5.5
- CPU cores: 8 logical cores

## pipeline.analyze() wall time and peak memory (tracemalloc)

| rows | analyze wall time (s) | peak extra memory (MB) | input df size (MB) | quality |
|---|---|---|---|---|
| 10,000 | 1.65 | 1.5 | 0.7 | 94.8 |
| 100,000 | 7.56 | 11.4 | 6.8 | 90.1 |
| 500,000 | 26.97 | 69.4 | 34.1 | 90.0 |

## Chunked CSV loader (~100 MB file)

| file size | rows in file | rows loaded (sampled) | load wall time (s) | peak memory (MB) |
|---|---|---|---|---|
| 100.0 | 3,081,969 | 500,000 | 27.85 | 60.8 |

## Phase 4 optimization: before/after (same machine, same synthetic frames)

`cProfile` on a 100k-row synthetic frame (single run, cumulative seconds),
BEFORE the fix — top hot spots:

| rank | hot spot | cumulative s (of 9.57 s profiled) |
|---|---|---|
| 1 | pandas `Series.map` (42 calls: binary 1/0 mapping, type detection) | 4.67 |
| 2 | `chart_rules.recommend` | 2.97 |
| 3 | `profiler.profile` | 2.78 |
| 4 | `chart_rules._stats_for` (18 repeated group tests) | 2.43 |
| 5 | `chart_rules._binary_num` (per-value lambda map) | 1.99 |

General fixes (all config-driven or vectorized, no case-specific logic):

1. `stats.test_sample_rows: 50000` — correlation/group/chi-square tests above
   the cap run on a seeded (42) sample; statistically equivalent at large n.
2. Vectorized the binary 1/0 mapping (`chart_rules._binary_num`,
   `insights._binary_num`, `chart_data.binary_to_numeric`) and the
   plain-number date filter in `cleaning.parse_dates_safe` (was a
   per-value lambda over every row).
3. Frame-wide insights (share/gap/correlation/outlier) are now computed ONCE
   per analyze() and reused by every chart (`insights.base_insights`),
   instead of being recomputed 3x with identical results.
4. `profiler.type_sample_rows: 50000` — type-detection share checks
   (numeric-as-text, date parsing) run on a seeded sample; the full series is
   still used for the actual profiling values.

After — top hot spots (2.45 s profiled, 3.9x less work):

| rank | hot spot | cumulative s (of 2.45 s profiled) |
|---|---|---|
| 1 | pipeline `_charts_stage` | 1.07 |
| 2 | `profiler.profile` | 0.89 |
| 3 | `chart_rules.recommend` | 0.77 |
| 4 | `profiler._column_type` (full-series profiling values) | 0.62 |
| 5 | `chart_rules._stats_for` | 0.52 |

| rows | analyze before (s) | analyze after (s) | speedup | peak memory before/after (MB) |
|---|---|---|---|---|
| 10,000 | 4.64 | 1.65 | 2.8x | 1.7 / 1.5 |
| 100,000 | 25.88 | 7.56 | 3.4x | 13.2 / 11.4 |
| 500,000 | 153.42 | 26.97 | 5.7x | 69.4 / 69.4 |

Benchmark results unchanged: 61-case SYNTHETIC gold set 100/100 (blind and
tuned) before and after; all engine tests pass.

## Caveats

- Peak memory is measured with tracemalloc around the measured call only; the Python interpreter baseline (~30 MB) is not included.
- Wall time is single-run (no averaging); expect a few percent jitter.
- The loader caps rows at `loader.max_rows` (500,000) with seeded sampling; bigger files load a representative sample, not all rows.
- analyze() wall time grows super-linearly above ~100k rows in the insight/pairwise steps (O(n^2) over numeric column PAIRS, not rows).
- Nothing from `data/real` was read; the ~100 MB CSV was generated in memory and deleted after the measurement.
