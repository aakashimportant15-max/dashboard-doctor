"""Insights tests: exact numbers, cautious wording, ranking, evidence consistency."""

from __future__ import annotations

import re

import numpy as np
import pandas as pd

from engine import profiler
from engine.insights import generate_insights


def _extract_first_number(text: str) -> float:
    m = re.search(r"-?\d+(?:\.\d+)?", text)
    return float(m.group()) if m else float("nan")


def test_exact_pct_change():
    # 36 monthly points, +0.5 per month -> (118 - 100)/100 = 18% overall
    dates = pd.period_range("2023-01", periods=36, freq="M")
    values = [100 + i * 0.5 for i in range(36)]
    df = pd.DataFrame({"Date": [f"{m}-01" for m in dates], "Sales": values})
    meta = profiler.profile(df)
    insights = generate_insights(df, meta)
    trend = next(i for i in insights if i["type"] == "Trend")
    assert abs(trend["evidence"]["pct_change"] - 17.5) < 0.1
    assert "17.5" in trend["text"]


def test_gap_insight_numbers_verifiable(churn_df):
    meta = profiler.profile(churn_df)
    insights = generate_insights(churn_df, meta)
    gap = next(i for i in insights if i["type"] == "Gap")
    top_v = gap["evidence"]["top_value"]
    bottom_v = gap["evidence"]["bottom_value"]
    ratio = gap["evidence"]["ratio"]
    assert abs(top_v / bottom_v - ratio) < 0.01
    # the ratio appears in the text
    first_number = _extract_first_number(gap["text"])
    assert abs(first_number - ratio) < 0.05


def test_correlation_wording_cautious():
    rng = np.random.default_rng(42)
    x = rng.uniform(0, 100, 300)
    df = pd.DataFrame({"A": x.round(1), "B": (x * 2 + rng.normal(0, 3, x.shape)).round(1)})
    meta = profiler.profile(df)
    insights = generate_insights(df, meta)
    corr = next(i for i in insights if i["type"] == "Correlation")
    assert "associated" in corr["text"]
    assert "causes" not in corr["text"].lower()


def test_no_insights_on_tiny_sample():
    df = pd.DataFrame({"x": [1, 2], "y": ["A", "B"]})
    meta = profiler.profile(df)
    insights = generate_insights(df, meta)
    assert all(i["type"] != "Gap" for i in insights)
    assert all(i["type"] != "Trend" for i in insights)


def test_ranked_by_importance(churn_df):
    meta = profiler.profile(churn_df)
    insights = generate_insights(churn_df, meta)
    imps = [i["importance"] for i in insights]
    assert imps == sorted(imps, reverse=True)


def test_significance_present_for_gap(churn_df):
    meta = profiler.profile(churn_df)
    insights = generate_insights(churn_df, meta)
    gap = next(i for i in insights if i["type"] == "Gap")
    assert gap["significance"]
    assert gap["significance"].startswith("p<") or gap["significance"].startswith("p=")


def test_outlier_insight_iqr():
    values = np.concatenate([np.full(200, 50.0), [500.0, 600.0]])
    df = pd.DataFrame({"x": values})
    meta = profiler.profile(df)
    insights = generate_insights(df, meta)
    out = next(i for i in insights if i["type"] == "Outlier")
    assert out["evidence"]["outlier_count"] == 2
    assert "2 of" in out["text"]


def test_share_insight_share_matches():
    df = pd.DataFrame({"Region": ["North"] * 60 + ["South"] * 30 + ["East"] * 10})
    meta = profiler.profile(df)
    insights = generate_insights(df, meta)
    share = next(i for i in insights if i["type"] == "Share")
    text_share = re.search(r"([\d.]+)%", share["text"]).group(1)
    assert abs(float(text_share) - share["evidence"]["share"] * 100) < 0.11


def test_no_share_insight_on_binary_target(churn_df):
    # a binary column's majority-class share is trivial (just 1 - the rate)
    meta = profiler.profile(churn_df)
    insights = generate_insights(churn_df, meta)
    assert all(
        i["type"] != "Share" or i["evidence"]["column"] not in ("Churn", "Contract")
        for i in insights
    )


def test_max_insights_cap(churn_df):
    meta = profiler.profile(churn_df)
    insights = generate_insights(churn_df, meta)
    assert len(insights) <= 8


def test_share_insight_suppressed_when_near_uniform():
    # gender-like 50/50 split: a 50.x% share is not a story
    df = pd.DataFrame({"Gender": ["Male", "Female"] * 100})
    meta = profiler.profile(df)
    insights = generate_insights(df, meta)
    assert all(i["type"] != "Share" or i["evidence"]["column"] != "Gender" for i in insights)


def test_share_insight_kept_when_dominant():
    df = pd.DataFrame({"Tier": ["Free"] * 90 + ["Paid"] * 5 + ["Pro"] * 5})
    meta = profiler.profile(df)
    insights = generate_insights(df, meta)
    share = next(i for i in insights if i["type"] == "Share")
    assert share["evidence"]["share"] >= 0.6


def test_share_insight_gap_rule_configurable():
    from engine import settings

    df = pd.DataFrame({"Cat": ["A"] * 55 + ["B"] * 44 + ["C"] * 1})
    meta = profiler.profile(df)
    # default: 55% vs 44% is a 0.11 gap < 0.15 -> suppressed
    assert all(i["type"] != "Share" for i in generate_insights(df, meta))
    sec = settings.get_section("insights")
    sec["share_min_gap"] = 0.05  # lower the bar -> the insight appears
    assert any(i["type"] == "Share" for i in generate_insights(df, meta))


def test_chart_config_filters_insights_to_chart_columns():
    df = pd.DataFrame(
        {
            "Contract": (["M2M"] * 60 + ["TwoYear"] * 40),
            "Gender": ["Male", "Female"] * 50,
            "Churn": (["Yes"] * 30 + ["No"] * 70),
        }
    )
    meta = profiler.profile(df)
    rec = {"x": "Contract", "y": "Churn", "chart": "bar", "agg": "rate"}
    insights = generate_insights(df, meta, rec)
    for i in insights:
        cols = (
            {i["evidence"].get("column")}
            if isinstance(i["evidence"].get("column"), str)
            else set(i["evidence"].get("columns", []))
        )
        assert cols <= {"Contract", "Churn"}, f"insight about {cols} leaked into chart"
    # a chart of Gender must NOT receive the Contract churn-rate gap insight
    rec_g = {"x": "Gender", "y": None, "chart": "pie", "agg": "count"}
    assert all(i["type"] != "Gap" for i in generate_insights(df, meta, rec_g))


def test_flat_noisy_series_gets_no_clear_trend():
    # first/last months differ, but the overall regression is flat: the
    # insight must say "no clear trend", never "rose/fell by X%"
    rng = np.random.default_rng(42)
    monthly = [100.0] * 12
    monthly[0], monthly[-1] = 95.0, 105.0  # first vs last differ (10% apart)
    values = np.concatenate([np.full(30, m) + rng.normal(0, 50, 30) for m in monthly])
    df = pd.DataFrame(
        {
            "Date": pd.date_range("2023-01-01", periods=len(values), freq="D").strftime("%Y-%m-%d"),
            "Sales": values.round(2),
        }
    )
    meta = profiler.profile(df)
    insights = generate_insights(df, meta)
    trends = [i for i in insights if i["type"] == "Trend"]
    assert trends, "expected a trend insight"
    text = trends[0]["text"]
    assert "no clear trend" in text
    assert "rose" not in text and "fell" not in text
    # evidence carries the honest r
    assert trends[0]["evidence"]["r"] < 0.30


def test_trending_series_pct_matches_regression_not_first_last():
    # strong trend, but first month is an outlier: the % must match the
    # regression, not first vs last raw values
    rng = np.random.default_rng(42)
    monthly = 100.0 + np.arange(12) * 5.0
    monthly[0] = 60.0  # first month dips; first-vs-last would say 65%
    values = np.concatenate([np.full(30, m) + rng.normal(0, 1, 30) for m in monthly])
    df = pd.DataFrame(
        {
            "Date": pd.date_range("2023-01-01", periods=len(values), freq="D").strftime("%Y-%m-%d"),
            "Sales": values.round(2),
        }
    )
    meta = profiler.profile(df)
    insights = generate_insights(df, meta)
    trend = next(i for i in insights if i["type"] == "Trend")
    # fitted level: ~100 -> ~155, i.e. ~55% over the window (not 65%)
    assert "rose" in trend["text"]
    # the % must NOT be the naive first-vs-last value (month 1 is a dip:
    # naive would be ~158%); the regression on the displayed series gives less
    assert trend["evidence"]["pct_change"] < 130.0
    # r is reported and the direction cannot contradict the slope
    assert trend["evidence"]["r"] > 0.30
    assert ("rose" in trend["text"]) == (trend["evidence"]["monthly_slope"] > 0)


def test_trend_insight_matches_chart_stats_on_displayed_series():
    # telemetry-like structure: large n, datetime x, weak slope in the
    # displayed series, strong monotone pattern elsewhere
    rng = np.random.default_rng(42)
    n = 5000
    ts = pd.date_range("2024-01-01", periods=n, freq="h")
    df = pd.DataFrame(
        {
            "ts": ts,
            "value": 50 + rng.normal(0, 10, n) + np.arange(n) * 0.002,
            "temp": 20 + np.sin(np.arange(n) / 100) * 5 + rng.normal(0, 1, n),
            "status": rng.choice(["ok", "warn"], n, p=[0.9, 0.1]),
        }
    )
    meta = profiler.profile(df)
    from engine import chart_rules

    recs = chart_rules.recommend(df, meta, top_n=3)
    line = next(r for r in recs if r["chart"] == "line")
    ins = generate_insights(df, meta, line)
    trend = next(i for i in ins if i["type"] == "Trend")
    chart_r = line["stats"]["correlation"]["pearson_r"]
    # same displayed series -> identical r; direction must agree
    assert abs(trend["evidence"]["r"] - chart_r) < 1e-6
    assert ("rose" in trend["text"]) == (chart_r > 0)
    assert trend["evidence"]["x"] == line["config"]["x"] == "ts"
    # the % change derives from the displayed series' fitted endpoints
    assert trend["evidence"]["monthly_slope"] > 0 and trend["evidence"]["pct_change"] > 0


def test_trend_never_contradicts_negative_r():
    rng = np.random.default_rng(42)
    n = 4000
    ts = pd.date_range("2024-01-01", periods=n, freq="h")
    df = pd.DataFrame(
        {
            "ts": ts,
            "value": 100 - np.arange(n) * 0.01 + rng.normal(0, 2, n),
        }
    )
    meta = profiler.profile(df)
    from engine import chart_rules

    recs = chart_rules.recommend(df, meta, top_n=3)
    line = next(r for r in recs if r["chart"] == "line")
    ins = generate_insights(df, meta, line)
    trend = next(i for i in ins if i["type"] == "Trend")
    chart_r = line["stats"]["correlation"]["pearson_r"]
    assert chart_r < -0.3  # clearly falling
    assert "fell" in trend["text"] and "rose" not in trend["text"]
    assert abs(trend["evidence"]["r"] - chart_r) < 1e-6


def test_weak_displayed_series_no_clear_trend_tied_to_weak_label():
    # weak-but-significant displayed series (0.10 <= r < 0.30): the insight
    # says "no clear trend" AND names the "significant but weak" label, so
    # the two systems can never contradict each other
    rng = np.random.default_rng(7)
    n = 5000
    ts = pd.date_range("2024-01-01", periods=n, freq="h")
    df = pd.DataFrame({"ts": ts, "value": 100 + np.arange(n) * 0.001 + rng.normal(0, 50, n)})
    meta = profiler.profile(df)
    from engine import chart_rules

    line = next(r for r in chart_rules.recommend(df, meta, top_n=3) if r["chart"] == "line")
    r = line["stats"]["correlation"]["pearson_r"]
    assert 0.10 <= abs(r) < 0.30, f"fixture drifted: r={r}"
    ins = generate_insights(df, meta, line)
    trend = next(i for i in ins if i["type"] == "Trend")
    assert "no clear trend" in trend["text"]
    assert "statistically significant but weak" in trend["text"]
    assert abs(trend["evidence"]["r"] - r) < 1e-6


def test_trend_text_dates_date_only_never_midnight():
    # hourly timestamps rendered as dates: never '00:00:00' in the text
    rng = np.random.default_rng(42)
    n = 5000
    ts = pd.date_range("2024-01-01", periods=n, freq="h")
    df = pd.DataFrame({"ts": ts, "value": 50 + rng.normal(0, 10, n) + np.arange(n) * 0.002})
    meta = profiler.profile(df)
    from engine import chart_rules

    line = next(r for r in chart_rules.recommend(df, meta, top_n=3) if r["chart"] == "line")
    ins = generate_insights(df, meta, line)
    trend = next(i for i in ins if i["type"] == "Trend")
    assert "00:00:00" not in trend["text"]
    assert re.search(r"over 2024-01-01 to 2024-07-27", trend["text"]), trend["text"]
    assert trend["evidence"]["first_period"] == "2024-01-01"
    assert trend["evidence"]["last_period"] == "2024-07-27"


def test_slight_trend_wording_when_fitted_change_tiny():
    # |r| passes the trend threshold but the fitted change is < 5%:
    # 'slight decline/increase (X%)' instead of a bare 'fell by 2.0%'
    rng = np.random.default_rng(3)
    n = 4000
    ts = pd.date_range("2024-01-01", periods=n, freq="h")
    df = pd.DataFrame({"ts": ts, "value": 100 + np.arange(n) * 0.001 + rng.normal(0, 2, n)})
    meta = profiler.profile(df)
    from engine import chart_rules

    line = next(r for r in chart_rules.recommend(df, meta, top_n=3) if r["chart"] == "line")
    r = line["stats"]["correlation"]["pearson_r"]
    assert r > 0.30, f"fixture drifted: r={r}"
    ins = generate_insights(df, meta, line)
    trend = next(i for i in ins if i["type"] == "Trend")
    assert "slight increase" in trend["text"], trend["text"]
    assert "rose by" not in trend["text"]
    pct = trend["evidence"]["pct_change"]
    assert 1.0 <= abs(pct) < 5.0, pct
    # below the r threshold it stays 'no clear trend' (covered by the weak test)
