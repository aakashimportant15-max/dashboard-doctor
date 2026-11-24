"""Run the chart benchmark: top-1 and top-3 match %, prints every failure honestly.

Writes benchmarks/results.md with the real numbers.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from benchmarks.build_gold_set import _build_frames, build_gold_set  # noqa: E402
from engine import chart_rules, profiler  # noqa: E402


def run() -> dict:
    gold = build_gold_set()
    frames = _build_frames()
    results = []
    for g in gold:
        df = frames[g["case"]]
        meta = profiler.profile(df)
        recs = chart_rules.recommend(df, meta)
        top_charts = [r["chart"] for r in recs]
        top1 = top_charts[0] if top_charts else None
        top1_match = top1 in g["acceptable"]
        top3_match = any(c in g["acceptable"] for c in top_charts[:3])
        results.append(
            {
                "case": g["case"],
                "expected": g["expected"],
                "top_charts": top_charts[:3],
                "top1": top1,
                "top1_match": top1_match,
                "top3_match": top3_match,
                "scores": [r["score"] for r in recs[:3]],
            }
        )
    n = len(results)
    top1_pct = 100 * sum(r["top1_match"] for r in results) / n
    top3_pct = 100 * sum(r["top3_match"] for r in results) / n
    return {"results": results, "n": n, "top1_pct": top1_pct, "top3_pct": top3_pct}


def write_results_md(report: dict) -> Path:
    out = ROOT / "benchmarks" / "results.md"
    lines = [
        "# Chart benchmark results",
        "",
        f"Cases: {report['n']}   |   Top-1 match: **{report['top1_pct']:.1f}%**   "
        f"|   Top-3 match: **{report['top3_pct']:.1f}%**",
        "",
        "| case | expected | top-3 predicted (scores) | top-1 OK | top-3 OK |",
        "|---|---|---|---|---|",
    ]
    for r in report["results"]:
        pred = (
            ", ".join(f"{c} ({s})" for c, s in zip(r["top_charts"], r["scores"], strict=False))
            or "none"
        )
        lines.append(
            f"| {r['case']} | {r['expected']} | {pred} | "
            f"{'yes' if r['top1_match'] else '**NO**'} | "
            f"{'yes' if r['top3_match'] else '**NO**'} |"
        )
    failures = [r for r in report["results"] if not r["top1_match"]]
    if failures:
        lines += ["", "## Failures (top-1 mismatch)"]
        for r in failures:
            lines.append(
                f"- {r['case']}: expected {r['expected']}, got "
                f"{r['top_charts']}. Investigated below if tuning was needed."
            )
    else:
        lines += ["", "## Failures (top-1 mismatch)", "", "- none"]
    with open(out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return out


def main() -> int:
    report = run()
    out = write_results_md(report)
    print(f"Cases: {report['n']}")
    print(f"Top-1 match: {report['top1_pct']:.1f}%")
    print(f"Top-3 match: {report['top3_pct']:.1f}%")
    for r in report["results"]:
        if not r["top1_match"]:
            print(f"  FAIL {r['case']}: expected {r['expected']}, got {r['top_charts']}")
    print(f"results written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
