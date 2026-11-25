"""Stats tests: known relationships, degenerate inputs return valid=False."""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

from engine import stats_tests


def test_chi_square_significant():
    rng = np.random.default_rng(42)
    n = 1000
    a = rng.choice(["M", "T"], n)
    b = np.where(
        (a == "M") & (rng.random(n) < 0.7),
        "Y",
        np.where(a == "M", "N", np.where(rng.random(n) < 0.1, "Y", "N")),
    )
    res = stats_tests.chi_square_independence(pd.Series(a), pd.Series(b))
    assert res["valid"]
    assert res["p_value"] < 0.001
    assert res["effect_size"] > 0.3


def test_chi_square_independent():
    rng = np.random.default_rng(42)
    n = 2000
    a = rng.choice(["A", "B"], n)
    b = rng.choice(["X", "Y"], n)
    res = stats_tests.chi_square_independence(pd.Series(a), pd.Series(b))
    assert res["valid"]
    assert res["p_value"] > 0.05


def test_group_difference_significant():
    rng = np.random.default_rng(42)
    n = 900
    g = np.repeat(["A", "B", "C"], n // 3)
    v = np.concatenate(
        [rng.normal(10, 2, n // 3), rng.normal(20, 2, n // 3), rng.normal(30, 2, n // 3)]
    )
    res = stats_tests.group_difference(pd.Series(g), pd.Series(v))
    assert res["valid"]
    assert res["p_value"] < 0.001
    assert res["effect_size"] > 0.1


def test_group_difference_nonsignificant():
    rng = np.random.default_rng(42)
    n = 300
    g = rng.choice(["A", "B"], n)
    v = rng.normal(10, 5, n)
    res = stats_tests.group_difference(pd.Series(g), pd.Series(v))
    assert res["valid"]
    assert res["p_value"] > 0.05


def test_correlation_strong():
    rng = np.random.default_rng(42)
    x = rng.uniform(0, 100, 300)
    y = x * 2 + rng.normal(0, 1, 300)
    res = stats_tests.correlation(pd.Series(x), pd.Series(y))
    assert res["valid"]
    assert res["pearson_r"] > 0.99
    assert res["p_value"] < 0.001


def test_correlation_negative():
    rng = np.random.default_rng(42)
    x = rng.uniform(0, 100, 300)
    y = -x * 2 + rng.normal(0, 5, 300)
    res = stats_tests.correlation(pd.Series(x), pd.Series(y))
    assert res["pearson_r"] < -0.9


def test_degenerate_inputs():
    assert (
        stats_tests.chi_square_independence(pd.Series(["A", "A"]), pd.Series(["B", "B"]))["valid"]
        is False
    )
    assert stats_tests.group_difference(pd.Series(["A"]), pd.Series([1.0]))["valid"] is False
    assert stats_tests.correlation(pd.Series([1, 1, 1]), pd.Series([2, 3, 4]))["valid"] is False
    assert (
        stats_tests.group_difference(pd.Series(["A", "A"]), pd.Series([1.0, 1.0]))["valid"] is False
    )


def test_nan_handling():
    x = pd.Series([1, 2, np.nan, 4, 5])
    y = pd.Series([2, 4, 6, np.nan, 10])
    res = stats_tests.correlation(x, y)
    assert res["valid"]
    assert res["n"] == 3


def test_zero_variance():
    res = stats_tests.group_difference(pd.Series(["A", "B"]), pd.Series([1.0, 1.0]))
    assert res["valid"] is False


def test_too_many_groups():
    s = pd.Series([f"g{i}" for i in range(30)])
    assert stats_tests.group_difference(s, pd.Series(np.arange(30.0)))["valid"] is False


def test_strength_labels():
    assert stats_tests.strength_label(0.4, "cramers_v") == "moderate"
    assert stats_tests.strength_label(0.05, "cramers_v") == "negligible"
    assert stats_tests.strength_label(0.7, "abs_pearson_r") == "strong"
    assert stats_tests.strength_label(0.35, "abs_pearson_r") == "moderate"
    assert stats_tests.strength_label(0.2, "eta_squared") == "strong"
    assert stats_tests.strength_label(0.07, "eta_squared") == "moderate"


def test_format_p_value_below_threshold():
    assert stats_tests.format_p_value(4.9e-201) == "p<0.001"
    assert stats_tests.format_p_value(0.0005) == "p<0.001"


def test_format_p_value_normal():
    assert stats_tests.format_p_value(0.0123) == "p=0.0123"
    assert stats_tests.format_p_value(0.5) == "p=0.5000"


def test_format_p_value_none():
    assert stats_tests.format_p_value(None) == "p unknown"


def test_no_futurewarning_from_groupby_observed():
    # pandas >= 2 warns 'The default of observed=False is deprecated' when a
    # categorical grouper omits observed=; every groupby in the engine must
    # pass observed=True so the FutureWarning can never appear again
    rng = np.random.default_rng(42)
    n = 300
    cat = pd.Series(pd.Categorical(rng.choice(["A", "B", "C"], n), ordered=False))
    num = pd.Series(rng.normal(0, 1, n))
    binary = pd.Series(np.where(rng.binomial(1, 0.3, n) == 1, "Yes", "No"))
    with warnings.catch_warnings():
        warnings.simplefilter("error", FutureWarning)
        res = stats_tests.group_difference(cat, num)
        assert res.get("valid") or res  # ran without raising
        from engine import chart_rules, insights, profiler

        df = pd.DataFrame(
            {
                "Cat": cat,
                "Num": num,
                "Flag": binary,
                "Value": rng.gamma(3, 10, n).round(2),
            }
        )
        meta = profiler.profile(df)
        for rec in chart_rules.recommend(df, meta, top_n=3):
            insights.generate_insights(df, meta, rec)
        from engine.chart_data import prepare_chart_data
        from engine.config_schema import ChartConfig

        for cfg_dict in (
            {"chart": "bar", "x": "Cat", "y": "Value", "agg": "mean"},
            {"chart": "pie", "x": "Cat", "y": "Value", "agg": "sum"},
            {"chart": "heatmap", "x": "Cat", "y": "Flag"},
        ):
            prepare_chart_data(df, ChartConfig.from_dict(cfg_dict))
