"""CLI: python scripts/run_cli.py <file> [--json] [--target COL] [--measure COL].

Prints a readable report; --json also saves the raw report to reports/ (git-ignored).
No cell values are ever printed - only column names, counts and statistics.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import pipeline, stats_tests  # noqa: E402


def _fmt_kpis(kpis: list[dict]) -> list[str]:
    lines = []
    for k in kpis:
        line = f"  {k['label']}: {k['formatted_value']}"
        if k.get("trend"):
            line += f"  (trend: {k['trend']}"
            if k.get("comparison"):
                line += f"; {k['comparison']}"
            line += ")"
        lines.append(line)
        lines.append(f"    why: {k['reason']}")
    return lines


def print_report(report: dict) -> None:
    meta = report.get("meta", {})
    print("=" * 72)
    print(f"DASHBOARD DOCTOR - {meta.get('file', 'in-memory data')}")
    print("=" * 72)
    if report.get("warnings"):
        print("\nWarnings:")
        for w in report["warnings"]:
            print(f"  ! {w}")
    q = report.get("quality", {})
    if q:
        print(f"\nQuality score: {q.get('score')} / 100 (grade {q.get('grade')})")
        if q.get("penalties"):
            print("Penalties:")
            for name, p in q["penalties"].items():
                print(f"  {name}: -{p['value']} (cap {p['cap']}) - {p.get('detail', '')}")
        if q.get("fixes"):
            print("Suggested fixes (impact = score gain if applied):")
            for f in q["fixes"]:
                cols = ", ".join(map(str, f.get("columns", []))) or "-"
                print(f"  {f['fix']} [{cols}] impact +{f['impact']}")
    kpis = report.get("kpis", [])
    if kpis:
        print("\nKPIs:")
        for line in _fmt_kpis(kpis):
            print(line)
    charts = report.get("charts", [])
    if charts:
        print("\nTop charts:")
        for c in charts:
            print(f"\n  #{c['rank']} {c['chart'].upper()} (score {c['score']}, role: {c['role']})")
            print(f"     x={c.get('x')} y={c.get('y')} agg={c.get('agg')}")
            print(f"     why: {c['reason']}")
            stats = c.get("stats", {})
            test = stats.get("group_test") or stats.get("correlation")
            if test and test.get("valid"):
                print(
                    f"     stats: {stats_tests.format_p_value(test.get('p_value'))}, "
                    f"{test.get('effect_name')}={test.get('effect_size')}"
                )
            for w in c.get("design_warnings", []):
                sev = w["severity"].upper()
                fix = " [auto-fixable]" if w.get("auto_fixable") else ""
                print(f"     design {sev}: {w['message']} -> {w['suggested_fix']}{fix}")
            insights = c.get("insights", [])
            if insights:
                print("     insights:")
                for i in insights[:3]:
                    sig = f" [{i['significance']}]" if i.get("significance") else ""
                    print(f"       - ({i['type']}, importance {i['importance']}) {i['text']}{sig}")
    dw = report.get("dashboard_warnings", [])
    if dw:
        print("\nDashboard checks:")
        for w in dw:
            print(f"  {w['severity'].upper()}: {w['message']} -> {w['suggested_fix']}")
    timings = report.get("timings", {})
    if timings:
        print("\nTimings (s): " + ", ".join(f"{k}={v}" for k, v in timings.items()))
    print("=" * 72)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dashboard Doctor Week-1 CLI")
    parser.add_argument("file", help="CSV or Excel file to analyze")
    parser.add_argument("--json", action="store_true", help="save the raw JSON report to reports/")
    parser.add_argument("--target", default=None, help="override the binary target column")
    parser.add_argument("--measure", default=None, help="override the main measure column")
    args = parser.parse_args(argv)

    report = pipeline.analyze(args.file, target=args.target, measure=args.measure)
    print_report(report)
    if args.json:
        out_dir = ROOT / "reports"
        out_dir.mkdir(exist_ok=True)
        out_path = out_dir / f"{Path(args.file).stem}_report.json"
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, default=str)
        print(f"JSON report saved to: {out_path}")
    if not report.get("meta"):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
