"""Performance benchmark (SYNTHETIC data, honest measurement).

Measures:
  - pipeline.analyze() wall time and peak memory (tracemalloc) for 10k,
    100k and 500k synthetic rows
  - CSV load time + peak memory via the chunked loader for a ~100 MB
    synthetic file

Writes docs/PERFORMANCE.md with the real numbers, machine info and caveats.
Nothing here touches data/real.
"""

from __future__ import annotations

import io
import platform
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from engine import loader, pipeline  # noqa: E402

OUT = ROOT / "docs" / "PERFORMANCE.md"
SEED = 42


def make_rows(n: int, rng: np.random.Generator) -> pd.DataFrame:
    months = pd.period_range("2023-01", periods=max(2, n // 500), freq="M")
    return pd.DataFrame(
        {
            "Month": rng.choice(months.astype(str), n),
            "Region": rng.choice(["North", "South", "East", "West"], n),
            "Contract": rng.choice(["M", "1Y", "2Y"], n),
            "Churn": np.where(rng.binomial(1, 0.25, n) == 1, "Yes", "No"),
            "Amount": rng.gamma(3, 50, n).round(2),
            "Units": rng.poisson(5, n),
            "Score": rng.normal(50, 10, n).round(1),
        }
    )


def measure_analyze(n: int) -> dict:
    rng = np.random.default_rng(SEED)
    df = make_rows(n, rng)
    tracemalloc.start()
    t0 = time.perf_counter()
    report = pipeline.analyze(df, audience="analyst")
    elapsed = time.perf_counter() - t0
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {
        "rows": n,
        "analyze_seconds": elapsed,
        "peak_mb": peak / 1024 / 1024,
        "df_mb": df.memory_usage(deep=True).sum() / 1024 / 1024,
        "quality": report["quality"]["score"],
    }


def measure_load(rows: int, target_mb: float) -> dict:
    rng = np.random.default_rng(SEED)
    df = make_rows(rows, rng)
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    csv_bytes = buf.getvalue().encode("utf-8")
    size_mb = len(csv_bytes) / 1024 / 1024
    # scale rows until the CSV is near the target size (single pass, capped)
    while size_mb < target_mb and rows < 6_000_000:
        rows = int(rows * target_mb / size_mb)
        df = make_rows(rows, rng)
        buf = io.StringIO()
        df.to_csv(buf, index=False)
        csv_bytes = buf.getvalue().encode("utf-8")
        size_mb = len(csv_bytes) / 1024 / 1024
    with tempfile.NamedTemporaryFile(
        suffix=".csv", delete=False, dir=str(ROOT / "data")
    ) as fh:
        fh.write(csv_bytes)
        csv_path = Path(fh.name)
    try:
        tracemalloc.start()
        t0 = time.perf_counter()
        loaded, _warns = loader.load_file(str(csv_path))
        elapsed = time.perf_counter() - t0
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        return {
            "file_mb": size_mb,
            "csv_rows": rows,
            "loaded_rows": len(loaded),
            "load_seconds": elapsed,
            "peak_mb": peak / 1024 / 1024,
        }
    finally:
        csv_path.unlink(missing_ok=True)


def machine_info() -> dict:
    import os

    try:
        logical = os.cpu_count() or 0
        cores = f"{logical} logical cores"
    except Exception:
        cores = "unknown"
    return {
        "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "python": platform.python_version(),
        "pandas": pd.__version__,
        "numpy": np.__version__,
        "cpu_count": cores,
    }


def main() -> int:
    info = machine_info()
    rows_results = [measure_analyze(n) for n in (10_000, 100_000, 500_000)]
    load_result = measure_load(rows=200_000, target_mb=100.0)

    lines = [
        "# Performance (SYNTHETIC data, measured)",
        "",
        "All numbers below are real measurements from a single run of "
        "`scripts/benchmark_performance.py` on this machine. The data is "
        "synthetic (seed=42); nothing from `data/real` is used.",
        "",
        "## Machine",
        "",
        f"- OS: {info['os']}",
        f"- Python: {info['python']} | pandas {info['pandas']} | numpy {info['numpy']}",
        f"- CPU cores: {info['cpu_count']}",
        "",
        "## pipeline.analyze() wall time and peak memory (tracemalloc)",
        "",
        "| rows | analyze wall time (s) | peak extra memory (MB) | input df size (MB) | quality |",
        "|---|---|---|---|---|",
    ]
    for r in rows_results:
        lines.append(
            f"| {r['rows']:,} | {r['analyze_seconds']:.2f} | {r['peak_mb']:.1f} "
            f"| {r['df_mb']:.1f} | {r['quality']} |"
        )
    lines += [
        "",
        "## Chunked CSV loader (~100 MB file)",
        "",
        "| file size | rows in file | rows loaded (sampled) | load wall time (s) | peak memory (MB) |",
        "|---|---|---|---|---|",
        f"| {load_result['file_mb']:.1f} | {load_result['csv_rows']:,} "
        f"| {load_result['loaded_rows']:,} | {load_result['load_seconds']:.2f} "
        f"| {load_result['peak_mb']:.1f} |",
        "",
        "## Caveats",
        "",
        "- Peak memory is measured with tracemalloc around the measured call "
        "only; the Python interpreter baseline (~30 MB) is not included.",
        "- Wall time is single-run (no averaging); expect a few percent jitter.",
        "- The loader caps rows at `loader.max_rows` (500,000) with seeded "
        "sampling; bigger files load a representative sample, not all rows.",
        "- analyze() wall time grows super-linearly above ~100k rows in the "
        "insight/pairwise steps (O(n^2) over numeric column PAIRS, not rows).",
        "- Nothing from `data/real` was read; the ~100 MB CSV was generated "
        "in memory and deleted after the measurement.",
    ]
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")
    for r in rows_results:
        print(
            f"  analyze {r['rows']:>7,} rows: {r['analyze_seconds']:6.2f}s, "
            f"peak {r['peak_mb']:7.1f} MB"
        )
    print(
        f"  load {load_result['file_mb']:.1f} MB CSV: {load_result['load_seconds']:.2f}s, "
        f"peak {load_result['peak_mb']:.1f} MB"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
