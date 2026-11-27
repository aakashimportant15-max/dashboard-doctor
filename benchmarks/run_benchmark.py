"""Run the SYNTHETIC gold-set benchmark: top-1 / top-3 match %, per-rule
breakdown, blind vs tuned split, and every failure with predicted vs expected.

Blind cases (benchmarks/blind_cases.txt) had their expected charts written
BEFORE the engine was ever run on them; tuned cases were written with the
rules. Results are reported separately and honestly. Everything here is
synthetic data.

"none" cases (no good chart / low confidence): pass when the engine returns
no candidates at all, or a top score below `low_confidence_max` (default 70;
standard confident picks score 75-82).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from benchmarks.build_gold_set import _build_frames, build_gold_set  # noqa: E402
from engine import chart_rules, profiler  # noqa: E402

LOW_CONFIDENCE_MAX = 70.0  # below this a top pick is "not confident"


def _load_blind() -> dict[str, dict]:
    blind = {}
    path = ROOT / "benchmarks" / "blind_cases.txt"
    if path.exists():
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = line.split(",")
                blind[parts[0]] = {
                    "expected": parts[1],
                    "acceptable": parts[2].split("|") if len(parts) > 2 and parts[2] else [],
                }
    return blind


def run() -> dict:
    gold = build_gold_set()
    blind = _load_blind()
    frames = _build_frames()
    results = []
    for g in gold:
        df = frames[g["case"]]
        meta = profiler.profile(df)
        try:
            recs = chart_rules.recommend(df, meta)
        except Exception as exc:  # engine must never crash on degenerate data
            results.append(
                {
                    "case": g["case"],
                    "expected": g["expected"],
                    "blind": g["case"] in blind,
                    "top_charts": [],
                    "top1": None,
                    "top1_match": False,
                    "top3_match": False,
                    "scores": [],
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
            continue
        top_charts = [r["chart"] for r in recs]
        top1 = top_charts[0] if top_charts else None
        top_score = recs[0]["score"] if recs else None
        if g["expected"] == "none":
            # no good chart expected: pass = nothing returned, or a top score
            # below the confident-chart bar
            top1_match = top1 is None or (top_score is not None and top_score < LOW_CONFIDENCE_MAX)
            top3_match = top1_match
        else:
            top1_match = top1 in g["acceptable"]
            top3_match = any(c in g["acceptable"] for c in top_charts[:3])
        results.append(
            {
                "case": g["case"],
                "expected": g["expected"],
                "blind": g["case"] in blind,
                "top_charts": top_charts[:3],
                "top1": top1,
                "top1_match": top1_match,
                "top3_match": top3_match,
                "scores": [round(float(r["score"]), 1) for r in recs[:3]],
                "error": None,
            }
        )
    n = len(results)

    def pct(sub: list[dict], key: str) -> float:
        return 100 * sum(r[key] for r in sub) / len(sub) if sub else 0.0

    tuned = [r for r in results if not r["blind"]]
    blind_results = [r for r in results if r["blind"]]
    report = {
        "results": results,
        "n": n,
        "top1_pct": pct(results, "top1_match"),
        "top3_pct": pct(results, "top3_match"),
        "tuned_n": len(tuned),
        "tuned_top1_pct": pct(tuned, "top1_match"),
        "tuned_top3_pct": pct(tuned, "top3_match"),
        "blind_n": len(blind_results),
        "blind_top1_pct": pct(blind_results, "top1_match"),
        "blind_top3_pct": pct(blind_results, "top3_match"),
        "low_confidence_max": LOW_CONFIDENCE_MAX,
    }
    # per-rule breakdown keyed by the EXPECTED chart
    per_rule: dict[str, list[dict]] = {}
    for r in results:
        per_rule.setdefault(r["expected"], []).append(r)
    report["per_rule"] = {
        k: {
            "n": len(v),
            "top1_pct": pct(v, "top1_match"),
            "top3_pct": pct(v, "top3_match"),
        }
        for k, v in sorted(per_rule.items())
    }
    return report


def write_results_md(report: dict) -> Path:
    out = ROOT / "benchmarks" / "results.md"
    lines = [
        "# Chart benchmark results (SYNTHETIC gold set)",
        "",
        "All cases are synthetic frames built with seed=42. Blind cases had",
        "their expected charts written before the engine ever ran on them",
        "(benchmarks/blind_cases.txt); tuned cases follow the documented rules.",
        "",
        f"Cases: {report['n']}   |   Top-1 match: **{report['top1_pct']:.1f}%**   "
        f"|   Top-3 match: **{report['top3_pct']:.1f}%**",
        "",
        "## Blind vs tuned",
        "",
        "| subset | cases | top-1 | top-3 |",
        "|---|---|---|---|",
        f"| blind (expectations locked before first run) | {report['blind_n']} "
        f"| {report['blind_top1_pct']:.1f}% | {report['blind_top3_pct']:.1f}% |",
        f"| tuned (rules-following expectations) | {report['tuned_n']} "
        f"| {report['tuned_top1_pct']:.1f}% | {report['tuned_top3_pct']:.1f}% |",
        "",
        "## Per-rule breakdown (by expected chart)",
        "",
        "| expected | cases | top-1 | top-3 |",
        "|---|---|---|---|",
    ]
    for rule, s in report["per_rule"].items():
        lines.append(f"| {rule} | {s['n']} | {s['top1_pct']:.1f}% | {s['top3_pct']:.1f}% |")
    lines += [
        "",
        f"'none' cases pass when the engine returns no candidates or a top score "
        f"below {report['low_confidence_max']:g} (standard confident picks score 75-82).",
        "",
        "## Per-case results",
        "",
        "| case | blind | expected | top-3 predicted (scores) | top-1 OK | top-3 OK |",
        "|---|---|---|---|---|---|",
    ]
    for r in report["results"]:
        pred = (
            ", ".join(f"{c} ({s})" for c, s in zip(r["top_charts"], r["scores"], strict=False))
            or "none"
        )
        if r.get("error"):
            pred += f" — ERROR {r['error']}"
        lines.append(
            f"| {r['case']} | {'yes' if r['blind'] else ''} | {r['expected']} | {pred} | "
            f"{'yes' if r['top1_match'] else '**NO**'} | "
            f"{'yes' if r['top3_match'] else '**NO**'} |"
        )
    failures = [r for r in report["results"] if not r["top1_match"]]
    lines += ["", "## Failures (predicted vs expected)"]
    if failures:
        for r in failures:
            lines.append(
                f"- {r['case']} ({'blind' if r['blind'] else 'tuned'}): "
                f"expected {r['expected']}, got {r['top_charts']} {r['scores']}"
                + (f" — {r['error']}" if r.get("error") else "")
            )
    else:
        lines += ["", "- none"]
    with open(out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return out


def main() -> int:
    report = run()
    out = write_results_md(report)
    print(f"SYNTHETIC gold set: {report['n']} cases")
    print(f"Top-1 match: {report['top1_pct']:.1f}%")
    print(f"Top-3 match: {report['top3_pct']:.1f}%")
    print(
        f"Blind:  {report['blind_n']} cases, "
        f"top-1 {report['blind_top1_pct']:.1f}%, top-3 {report['blind_top3_pct']:.1f}%"
    )
    print(
        f"Tuned:  {report['tuned_n']} cases, "
        f"top-1 {report['tuned_top1_pct']:.1f}%, top-3 {report['tuned_top3_pct']:.1f}%"
    )
    for r in report["results"]:
        if not r["top1_match"]:
            tag = "BLIND FAIL" if r["blind"] else "FAIL"
            print(
                f"  {tag} {r['case']}: expected {r['expected']}, "
                f"got {r['top_charts']} {r['scores']}"
            )
    print(f"results written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
