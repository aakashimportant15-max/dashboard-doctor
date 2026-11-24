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
    assert "p=" in gap["significance"]


def test_outlier_insight_iqr():
    values = np.concatenate([np.full(200, 50.0), [500.0, 600.0]])
    df = pd.DataFrame({"x": values})
    meta = profiler.profile(df)
    insights = generate_insights(df, meta)
    out = next(i for i in insights if i["type"] == "Outlier")
    assert out["evidence"]["outlier_count"] == 2
    assert "2 of" in out["text"]


def test_share_insight_share_matches(churn_df):
    meta = profiler.profile(churn_df)
    insights = generate_insights(churn_df, meta)
    share = next(i for i in insights if i["type"] == "Share")
    text_share = re.search(r"([\d.]+)%", share["text"]).group(1)
    assert abs(float(text_share) - share["evidence"]["share"] * 100) < 0.11


def test_max_insights_cap(churn_df):
    meta = profiler.profile(churn_df)
    insights = generate_insights(churn_df, meta)
    assert len(insights) <= 8
