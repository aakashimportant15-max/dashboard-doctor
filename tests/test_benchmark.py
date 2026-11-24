"""Benchmark test: run_benchmark executes and reports honest numbers."""

from __future__ import annotations

from benchmarks.run_benchmark import run


def test_benchmark_runs_and_matches():
    report = run()
    assert report["n"] >= 30
    assert 0 <= report["top1_pct"] <= 100
    assert 0 <= report["top3_pct"] <= 100
    # top-3 match must be at least 80% per the Definition of Done
    assert report["top3_pct"] >= 80, f"top-3 match only {report['top3_pct']:.1f}%"
    # results.md should contain the same numbers
    from pathlib import Path

    results_md = Path(__file__).resolve().parent.parent / "benchmarks" / "results.md"
    assert results_md.exists()
    text = results_md.read_text(encoding="utf-8")
    assert f"{report['top1_pct']:.1f}%" in text
    assert f"{report['top3_pct']:.1f}%" in text
