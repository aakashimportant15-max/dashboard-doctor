"""Peak-memory safety for large-file loading (synthetic data, in temp dir only).

Generates a ~150 MB CSV once per module and compares tracemalloc peaks for the
whole-file path vs the chunked path. Skipped with a note if tracemalloc is not
available (it is part of the stdlib, so this is defensive only).
"""

from __future__ import annotations

import tracemalloc
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from engine import settings
from engine.loader import load_file

pytestmark = pytest.mark.slow  # ~150 MB synthetic CSV + tracemalloc

try:
    import tracemalloc as _tm  # noqa: F401

    HAVE_TRACEMALLOC = True
except ImportError:  # pragma: no cover - stdlib, defensive
    HAVE_TRACEMALLOC = False

TARGET_FILE_BYTES = 150 * 1024 * 1024


def _build_big_csv(path: Path) -> Path:
    """Write a ~150 MB telemetry-like CSV to a temp dir (never looked up elsewhere)."""
    rng = np.random.default_rng(42)
    header = "ts,site,sensor,value,temp,status\n"
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(header)
        base = pd.Timestamp("2024-01-01")
        written = len(header.encode())
        block_rows = 200_000
        block_no = 0
        while written < TARGET_FILE_BYTES:
            n = block_rows
            ts = base + pd.to_timedelta(np.arange(block_no * n, (block_no + 1) * n), unit="min")
            block = pd.DataFrame(
                {
                    "ts": ts.strftime("%Y-%m-%d %H:%M:%S"),
                    "site": rng.choice(["north", "south", "east", "west"], n),
                    "sensor": [f"sensor_{i:04d}" for i in rng.integers(0, 2000, n)],
                    "value": rng.normal(50, 10, n).round(3),
                    "temp": rng.normal(20, 3, n).round(3),
                    "status": rng.choice(["ok", "warn", "missing"], n, p=[0.9, 0.05, 0.05]),
                }
            )
            block.to_csv(fh, header=False, index=False)
            written = fh.tell()
            block_no += 1
    return path


@pytest.fixture(scope="module")
def big_csv(tmp_path_factory) -> Path:
    return _build_big_csv(tmp_path_factory.mktemp("large") / "telemetry.csv")


@pytest.mark.skipif(not HAVE_TRACEMALLOC, reason="tracemalloc not available")
def test_chunked_loading_peak_memory_well_below_whole(big_csv):
    """~150 MB synthetic CSV: chunked peak must stay well below whole-file peak."""
    assert big_csv.stat().st_size >= 140 * 1024 * 1024

    settings.set_override("loader", "chunk_threshold_mb", 10_000)  # force whole-file
    tracemalloc.start()
    df_whole, warn_whole = load_file(big_csv)
    _, peak_whole = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert len(df_whole) > 0
    del df_whole

    settings.set_override("loader", "chunk_threshold_mb", 0)  # force chunked
    tracemalloc.start()
    df_chunked, warn_chunked = load_file(big_csv)
    _, peak_chunked = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    assert len(df_chunked) <= 500_000
    assert any("deterministically sampled" in w for w in warn_chunked)
    assert peak_chunked < 0.7 * peak_whole, (
        f"chunked peak {peak_chunked / 1e6:.0f} MB not well below "
        f"whole peak {peak_whole / 1e6:.0f} MB"
    )
    print(
        f"\npeak memory: whole={peak_whole / 1e6:.0f} MB, "
        f"chunked={peak_chunked / 1e6:.0f} MB "
        f"({peak_chunked / peak_whole:.0%})"
    )


@pytest.mark.skipif(not HAVE_TRACEMALLOC, reason="tracemalloc not available")
def test_chunked_sample_is_deterministic_on_big_file(big_csv):
    settings.set_override("loader", "chunk_threshold_mb", 0)
    df1, _ = load_file(big_csv)
    df2, _ = load_file(big_csv)
    assert df1.equals(df2)
    assert len(df1) <= 500_000
