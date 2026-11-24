"""Chart rule tests: types, exclusions, diversity, scores, reasons."""

from __future__ import annotations

import numpy as np
import pandas as pd

from engine import profiler
from engine.chart_rules import recommend
from engine.config_schema import ChartConfig


def _meta(df):
    return profiler.profile(df)


def test_datetime_numeric_line_first(sales_df):
    meta = _meta(sales_df)
    recs = recommend(sales_df, meta)
    assert recs
    assert any(r["chart"] == "line" and r["role"] == "trend" for r in recs[:3])


def test_nine_category_pie_rejected():
    rng = np.random.default_rng(42)
    df = pd.DataFrame(
        {
            "Category": rng.choice([f"C{i}" for i in range(9)], 600),
            "Amount": rng.gamma(3, 80, 600).round(2),
        }
    )
    recs = recommend(df, _meta(df))
    assert all(r["chart"] not in ("pie", "donut") for r in recs)


def test_small_cat_bar_and_pie_rejected(churn_df):
    recs = recommend(churn_df, _meta(churn_df))
    assert recs[0]["chart"] == "bar"
    assert "rejected" in recs[0]["reason"].lower() or "Pie rejected" in recs[0]["reason"]


def test_id_columns_never_used(hr_df):
    recs = recommend(hr_df, _meta(hr_df))
    for r in recs:
        assert r["x"] != "EmployeeID"
        assert r["y"] != "EmployeeID"


def test_trendline_only_when_strong_corr():
    rng = np.random.default_rng(42)
    n = 300
    x = rng.uniform(0, 100, n)
    strong = pd.DataFrame({"A": x.round(1), "B": (x * 2 + rng.normal(0, 1, n)).round(1)})
    weak = pd.DataFrame({"A": x.round(1), "B": rng.normal(50, 20, n).round(1)})
    recs_s = recommend(strong, _meta(strong))
    recs_w = recommend(weak, _meta(weak))
    sc_s = next(r for r in recs_s if r["chart"] == "scatter")
    sc_w = next(r for r in recs_w if r["chart"] == "scatter")
    assert "trendline" in sc_s["reason"].lower()
    assert "no trendline" in sc_w["reason"].lower() or "not significant" in sc_w["reason"].lower()


def test_top3_diverse_roles(churn_df):
    recs = recommend(churn_df, _meta(churn_df), top_n=3)
    roles = {r["role"] for r in recs}
    assert len(roles) >= 2  # never three near-identical roles


def test_scores_sorted_descending(clean_df):
    recs = recommend(clean_df, _meta(clean_df), top_n=3)
    scores = [r["score"] for r in recs]
    assert scores == sorted(scores, reverse=True)


def test_reasons_non_empty_and_mention_columns(clean_df):
    recs = recommend(clean_df, _meta(clean_df), top_n=3)
    for r in recs:
        assert r["reason"]
        assert len(r["reason"]) > 40
        assert r["x"] is None or r["x"] in r["reason"] or r["chart"] == "pie"


def test_target_rate_for_binary_target(churn_df):
    recs = recommend(churn_df, _meta(churn_df))
    top = recs[0]
    assert top["agg"] == "rate"
    assert "rate" in top["reason"].lower()


def test_density_above_row_threshold():
    rng = np.random.default_rng(42)
    n = 8000
    x = rng.uniform(0, 100, n)
    df = pd.DataFrame({"X1": x.round(1), "X2": (x * 2 + rng.normal(0, 10, n)).round(1)})
    recs = recommend(df, _meta(df))
    assert recs[0]["chart"] == "density"


def test_heatmap_for_cat_cat():
    rng = np.random.default_rng(42)
    n = 900
    df = pd.DataFrame(
        {
            "Region": rng.choice(["R1", "R2", "R3"], n),
            "Tier": rng.choice(["T1", "T2"], n),
            "Flag": np.where(rng.binomial(1, 0.3, n) == 1, "Yes", "No"),
        }
    )
    recs = recommend(df, _meta(df), top_n=5)
    assert any(r["chart"] == "heatmap" for r in recs)


def test_box_for_numeric_by_category():
    rng = np.random.default_rng(42)
    n = 600
    df = pd.DataFrame(
        {
            "Group": rng.choice(["G1", "G2", "G3", "G4"], n),
            "Score": np.select(
                [rng.random(n) < 0.25], [rng.normal(30, 3, n)], default=rng.normal(10, 5, n)
            ),
        }
    )
    recs = recommend(df, _meta(df), top_n=5)
    assert any(r["chart"] == "box" for r in recs)


def test_empty_frame_returns_empty():
    df = pd.DataFrame()
    assert recommend(df, _meta(df)) == []


def test_config_is_chart_config_schema(clean_df):
    recs = recommend(clean_df, _meta(clean_df), top_n=2)
    for r in recs:
        cfg = ChartConfig.from_dict(r["config"])
        assert cfg.chart == r["chart"]
        assert cfg.validate() == []


def test_pie_never_for_two_categories():
    # a 2-slice pie is strictly worse than a bar of the same two values
    df = pd.DataFrame(
        {"Gender": ["Male", "Female"] * 100, "Amount": np.tile([10.0, 20.0, 30.0, 40.0], 50)}
    )
    recs = recommend(df, _meta(df), top_n=5)
    assert all(r["chart"] not in ("pie", "donut") for r in recs)


def test_no_gender_pie_in_top3(churn_df):
    recs = recommend(churn_df, _meta(churn_df), top_n=3)
    assert not any(r["chart"] == "pie" and r["x"] == "gender" for r in recs)
    # and on the real telco-like fixture gender is 2-valued, so no gender pie at all
    all_recs = recommend(churn_df, _meta(churn_df), top_n=8)
    assert not any(r["chart"] == "pie" and r["x"] == "gender" for r in all_recs)
