"""Churn case-study generator (SYNTHETIC telco data only).

Builds docs/CASE_STUDY_CHURN.md:
  - BEFORE: a deliberately flawed baseline dashboard rendered with plotly
    (many-slice pie, rainbow colors, no titles, unsorted bars, truncated
    y-axis) -> docs/images/case_before_*.png
  - the engine's own verdict on the same data: quality score, KPIs, top-3
    charts with reasons and statistics, insights with real numbers
  - a real before/after table of design-rule violations counted by
    engine/design_rules.check_design for the baseline configs vs the
    recommended + auto-fixed configs
  - AFTER: the engine-recommended, auto-fixed charts -> docs/images/case_after_*.png

Never touches data/real; everything here is data/sample/telco_churn.csv.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import plotly.express as px  # noqa: E402
import plotly.graph_objects as go  # noqa: E402

from engine import design_rules, pipeline  # noqa: E402
from engine.config_schema import ChartConfig  # noqa: E402
from engine.renderer import render  # noqa: E402

DATA = ROOT / "data" / "sample" / "telco_churn.csv"
IMAGES = ROOT / "docs" / "images"
REPORT = ROOT / "docs" / "CASE_STUDY_CHURN.md"


def _save_png(fig: go.Figure, name: str) -> int:
    path = IMAGES / name
    fig.write_image(str(path), width=900, height=520, scale=2)
    size = path.stat().st_size
    if size <= 0:
        raise RuntimeError(f"{path} was written empty")
    return size


def _baseline_configs(df: pd.DataFrame) -> list[ChartConfig]:
    """Deliberately flawed baseline: plausible analyst mistakes."""
    df = df.copy()
    df["TenureBucket"] = pd.cut(
        df["tenure"], bins=[0, 6, 12, 24, 36, 48, 60, 72], include_lowest=True
    ).astype(str)
    return [
        # many-slice pie, rainbow palette, no title
        ChartConfig(
            chart="pie",
            x="TenureBucket",
            y=None,
            palette="rainbow",
        ),
        # unsorted bar, truncated y-axis, rainbow, no title
        ChartConfig(
            chart="bar",
            x="PaymentMethod",
            y="MonthlyCharges",
            agg="mean",
            sort=None,
            y_axis_zero=False,
            palette="rainbow",
        ),
        # bar of a nearly-constant split, unsorted, no title
        ChartConfig(
            chart="bar",
            x="gender",
            y="TotalCharges",
            agg="mean",
            sort=None,
            palette="rainbow",
        ),
        # unlabelled scatter of two weakly related charges
        ChartConfig(
            chart="scatter",
            x="MonthlyCharges",
            y="TotalCharges",
            trendline=False,
            palette="rainbow",
        ),
    ]


def _violation_table(
    df: pd.DataFrame, meta: dict, configs: list[ChartConfig], label: str
) -> list[dict]:
    rows = []
    for i, cfg in enumerate(configs, 1):
        warns = design_rules.check_design(cfg, df, meta)
        rows.append(
            {
                "chart": f"{label} {i} ({cfg.chart} {cfg.x})",
                "n_warnings": len(warns),
                "rules": sorted({w["rule"] for w in warns}),
            }
        )
    return rows


def _fmt_insights(list_of_insights: list[dict]) -> list[str]:
    return [f"- {i['text']}" for i in list_of_insights]


def main() -> int:
    df = pd.read_csv(DATA)
    for col in ("tenure", "MonthlyCharges", "TotalCharges"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    report = pipeline.analyze(df, audience="analyst")
    meta = report["meta"]
    quality = report["quality"]
    recs = report["charts"]

    IMAGES.mkdir(parents=True, exist_ok=True)

    # ---------------- BEFORE: flawed baseline dashboard ----------------
    baseline = _baseline_configs(df)
    baseline_frames = df.copy()
    baseline_frames["TenureBucket"] = pd.cut(
        baseline_frames["tenure"], bins=[0, 6, 12, 24, 36, 48, 60, 72], include_lowest=True
    ).astype(str)
    rainbow = px.colors.qualitative.Dark24[:10]
    sizes = {}

    fig = px.pie(
        baseline_frames,
        names="TenureBucket",
        color_discrete_sequence=rainbow,
    )
    sizes["case_before_pie_tenure_buckets.png"] = _save_png(
        fig, "case_before_pie_tenure_buckets.png"
    )

    monthly = (
        baseline_frames.groupby("PaymentMethod", observed=True)["MonthlyCharges"]
        .mean()
        .reset_index()
    )  # NOT sorted
    fig = px.bar(monthly, x="PaymentMethod", y="MonthlyCharges", color_discrete_sequence=rainbow)
    fig.update_layout(yaxis_range=[65, 70])  # truncated y-axis exaggerates differences
    sizes["case_before_bar_unsorted_truncated.png"] = _save_png(
        fig, "case_before_bar_unsorted_truncated.png"
    )

    phone = baseline_frames.groupby("gender", observed=True)["TotalCharges"].mean().reset_index()
    fig = px.bar(phone, x="gender", y="TotalCharges", color_discrete_sequence=rainbow[:2])
    sizes["case_before_bar_phone_total.png"] = _save_png(fig, "case_before_bar_phone_total.png")

    fig = px.scatter(
        baseline_frames, x="MonthlyCharges", y="TotalCharges", color_discrete_sequence=rainbow[:1]
    )
    sizes["case_before_scatter_charges.png"] = _save_png(fig, "case_before_scatter_charges.png")

    # ---------------- AFTER: engine-recommended + auto-fixed ----------------
    fixed = []
    for rec in recs:
        cfg = ChartConfig.from_dict(rec["config"])
        warns = design_rules.check_design(cfg, df, meta)
        fixed.append(design_rules.apply_fixes(cfg, warns))
    for i, cfg in enumerate(fixed, 1):
        fig = render(df, cfg)
        name = f"case_after_{i}_{cfg.chart}.png"
        sizes[name] = _save_png(fig, name)

    # ---------------- real violation table ----------------
    before_rows = _violation_table(df, meta, baseline, "baseline")
    after_rows = _violation_table(df, meta, fixed, "recommended")
    before_total = sum(r["n_warnings"] for r in before_rows)
    after_total = sum(r["n_warnings"] for r in after_rows)

    # ---------------- insights with real computed numbers ----------------
    churn = df["Churn"].map({"Yes": 1, "No": 0})
    overall_rate = churn.mean()
    by_contract = df.assign(_c=churn).groupby("Contract", observed=True)["_c"].mean().sort_index()
    by_is = df.assign(_c=churn).groupby("InternetService", observed=True)["_c"].mean()
    tenure_bucket = pd.cut(df["tenure"], bins=[0, 6, 12, 24, 36, 48, 60, 72], include_lowest=True)
    by_tenure = df.assign(_c=churn).groupby(tenure_bucket, observed=True)["_c"].mean()

    lines = []
    add = lines.append
    add("# Churn case study (SYNTHETIC telco data)")
    add("")
    add("Business question: **Which customers churn and why?**")
    add("")
    add(
        "> Data note: every number in this case study is computed from the "
        "SYNTHETIC sample file `data/sample/telco_churn.csv` "
        f"({len(df):,} rows, generated by `scripts/make_sample_data.py`). It "
        "is NOT real customer data and no real-world conclusion should be "
        "drawn from it."
    )
    add("")
    add("## BEFORE: a flawed baseline dashboard")
    add("")
    add(
        "Four typical analyst mistakes, rendered deliberately: a many-slice "
        "pie of tenure buckets in a rainbow palette, an unsorted bar with a "
        "truncated y-axis (65-70 on charges), a bar of a near-constant split, "
        "and an untitled scatter. No chart below has a title, a why-reason, "
        "or statistics."
    )
    add("")
    for name in (
        "case_before_pie_tenure_buckets.png",
        "case_before_bar_unsorted_truncated.png",
        "case_before_bar_phone_total.png",
        "case_before_scatter_charges.png",
    ):
        add(f"![before: {name}](images/{name})")
    add("")
    add("## What the engine says about the same data")
    add("")
    add(f"- Data quality score: **{quality['score']}** (grade {quality['grade']})")
    fixes_txt = "; ".join(
        (f["fix"] + ": " + (f.get("detail") or "")) for f in (quality.get("fixes") or [])
    )
    add(f"- Quality fixes found: {fixes_txt or 'none'}")
    add("")
    kpis = report.get("kpis", [])
    add("### KPI cards")
    add("")
    for k in kpis:
        add(
            f"- **{k.get('label')}** = {k.get('formatted_value') or k.get('value')} "
            f"— {k.get('reason')}"
        )
    add("")
    add("### Top-3 recommended charts (with the engine's own reasons)")
    add("")
    for rec in recs:
        stats_bits = []
        st = rec.get("stats") or {}
        corr = st.get("correlation") or {}
        if corr.get("valid"):
            stats_bits.append(f"r={corr.get('pearson_r')}")
            if corr.get("p_value") is not None:
                from engine import stats_tests

                stats_bits.append(stats_tests.format_p_value(corr.get("p_value")))
        test = st.get("test") or {}
        if test.get("valid"):
            stats_bits.append(f"{test.get('effect_name')}={test.get('effect')}")
            if test.get("p_value") is not None:
                from engine import stats_tests

                stats_bits.append(stats_tests.format_p_value(test.get("p_value")))
        add(f"#### {rec['rank']}. {rec['chart']} — {rec['x']}")
        add("")
        add(f"- **why:** {rec['reason']}")
        if stats_bits:
            add(f"- **statistics:** {', '.join(stats_bits)}")
        for line in _fmt_insights(rec.get("insights") or []):
            add(f"- **insight:** {line[2:]}")
        add("")
    add("### Key insights with real computed numbers")
    add("")
    add(f"- Overall churn rate: **{overall_rate * 100:.1f}%** of {len(df):,} customers")
    for contract, rate in by_contract.items():
        add(f"- Churn by contract — {contract}: **{rate * 100:.1f}%**")
    for isvc, rate in by_is.items():
        add(f"- Churn by internet service — {isvc}: **{rate * 100:.1f}%**")
    add("- Churn by tenure bucket:")
    for bucket, rate in by_tenure.items():
        add(f"  - {bucket}: **{rate * 100:.1f}%**")
    add("")
    add("### Recommendations tied to those numbers")
    add("")
    m2m = by_contract.get("Month-to-month")
    if m2m is not None:
        add(
            f"- Focus retention on month-to-month customers "
            f"({m2m * 100:.1f}% churn vs {overall_rate * 100:.1f}% overall) — "
            "push annual plans at renewal time."
        )
    fiber = by_is.get("Fiber optic")
    if fiber is not None:
        add(
            f"- Investigate the fiber-optic experience "
            f"({fiber * 100:.1f}% churn) before scaling it further."
        )
    early = by_tenure.iloc[0] if len(by_tenure) else None
    if early is not None:
        iv = by_tenure.index[0]
        add(
            f"- Customers in their first {int(iv.right)} months churn at "
            f"{early * 100:.1f}% — move onboarding/check-ins into the first weeks."
        )
    add("")
    add("## Design-rule violations: baseline vs engine-recommended (real counts)")
    add("")
    add("Engine `design_rules.check_design` counted these violations itself:")
    add("")
    add("| chart | violations | rules triggered |")
    add("|---|---|---|")
    for r in before_rows:
        add(f"| {r['chart']} | {r['n_warnings']} | {', '.join(r['rules']) or '—'} |")
    add(f"| **baseline total** | **{before_total}** | |")
    for r in after_rows:
        add(f"| {r['chart']} | {r['n_warnings']} | {', '.join(r['rules']) or '—'} |")
    add(f"| **recommended total (after apply_fixes)** | **{after_total}** | |")
    add("")
    add("## AFTER: engine-recommended, auto-fixed charts")
    add("")
    for name in sorted(n for n in sizes if n.startswith("case_after_")):
        add(f"![after: {name}](images/{name})")
    add("")
    add("## Limitations")
    add("")
    add(
        "- The data is synthetic (see the note at the top); the numbers "
        "demonstrate the engine, not real customer behaviour."
    )
    add("")
    add("| metric | value |")
    add("|---|---|")
    add(f"| baseline design violations | {before_total} |")
    add(f"| recommended+fixed design violations | {after_total} |")
    add(f"| charts produced | {len(fixed)} |")
    add("| Time saved vs manual | TO BE MEASURED IN USER TESTING |")
    add("")
    add("## Generated images (file sizes checked > 0)")
    add("")
    for name, size in sorted(sizes.items()):
        add(f"- `{name}` — {size:,} bytes")
    add("")

    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {REPORT}")
    print(f"wrote {len(sizes)} images:")
    for name, size in sorted(sizes.items()):
        print(f"  {name}: {size:,} bytes")
    print(f"design violations: baseline {before_total} -> recommended {after_total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
