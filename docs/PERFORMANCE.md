# Performance (SYNTHETIC data, measured)

All numbers below are real measurements from a single run of `scripts/benchmark_performance.py` on this machine. The data is synthetic (seed=42); nothing from `data/real` is used.

## Machine

- OS: Windows 11 (AMD64)
- Python: 3.13.7 | pandas 3.1.1 | numpy 2.5.5
- CPU cores: 8 logical cores

## pipeline.analyze() wall time and peak memory (tracemalloc)

| rows | analyze wall time (s) | peak extra memory (MB) | input df size (MB) | quality |
|---|---|---|---|---|
| 10,000 | 4.64 | 1.7 | 0.7 | 94.8 |
| 100,000 | 25.88 | 13.2 | 6.8 | 90.1 |
| 500,000 | 153.42 | 69.4 | 34.1 | 90.0 |

## Chunked CSV loader (~100 MB file)

| file size | rows in file | rows loaded (sampled) | load wall time (s) | peak memory (MB) |
|---|---|---|---|---|
| 100.0 | 3,081,969 | 500,000 | 44.64 | 60.8 |

## Caveats

- Peak memory is measured with tracemalloc around the measured call only; the Python interpreter baseline (~30 MB) is not included.
- Wall time is single-run (no averaging); expect a few percent jitter.
- The loader caps rows at `loader.max_rows` (500,000) with seeded sampling; bigger files load a representative sample, not all rows.
- analyze() wall time grows super-linearly above ~100k rows in the insight/pairwise steps (O(n^2) over numeric column PAIRS, not rows).
- Nothing from `data/real` was read; the ~100 MB CSV was generated in memory and deleted after the measurement.
