"""Benchmark test: run_benchmark executes and reports honest numbers."""

from __future__ import annotations

from benchmarks.run_benchmark import run


def test_benchmark_runs_and_matches():
    report = run()
    assert report["n"] >= 60, f"gold set has only {report['n']} cases"
    assert report["blind_n"] >= 20, f"only {report['blind_n']} blind cases"
    assert 0 <= report["top1_pct"] <= 100
    assert 0 <= report["top3_pct"] <= 100
    # top-3 match must be at least 80% per the Definition of Done
    assert report["top3_pct"] >= 80, f"top-3 match only {report['top3_pct']:.1f}%"
    # blind and tuned results must both be reported
    assert report["tuned_n"] + report["blind_n"] == report["n"]
    # results.md should contain the same numbers and the synthetic label
    from pathlib import Path

    results_md = Path(__file__).resolve().parent.parent / "benchmarks" / "results.md"
    assert results_md.exists()
    text = results_md.read_text(encoding="utf-8")
    assert f"{report['top1_pct']:.1f}%" in text
    assert f"{report['top3_pct']:.1f}%" in text
    assert "SYNTHETIC gold set" in text
    assert f"{report['blind_top1_pct']:.1f}%" in text


def test_degenerate_cases_expect_low_confidence():
    # all-ID / one-row / two-row frames must NOT produce a confident chart
    report = run()
    for r in report["results"]:
        if r["expected"] == "none":
            assert r[
                "top1_match"
            ], f"{r['case']}: expected no good chart, got {r['top_charts']} {r['scores']}"
