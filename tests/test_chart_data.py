"""Tests for the STEP-0 data-shaping layer: aggregation, rate, sort, top-N, filters."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from engine.chart_data import binary_to_numeric, prepare_chart_data
from engine.config_schema import ChartConfig


@pytest.fixture
def df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Region": ["North"] * 4 + ["South"] * 3 + ["East"] * 2 + ["West"] * 1,
            "Revenue": [100.0, 200.0, 300.0, 400.0, 50.0, 60.0, 70.0, 10.0, 20.0, 30.0],
            "Churn": ["Yes", "No", "No", "No", "No", "No", "No", "No", "Yes", "No"],
            "Units": list(range(10)),
        }
    )


def test_groupby_mean(df):
    cfg = ChartConfig(chart="bar", x="Region", y="Revenue", agg="mean", sort="desc")
    out = prepare_chart_data(df, cfg)
    by_region = df.groupby("Region")["Revenue"].mean()
    assert out.loc[out["Region"] == "North", "Revenue"].iloc[0] == by_region["North"]
    assert list(out["Revenue"]) == sorted(out["Revenue"], reverse=True)


def test_groupby_sum_and_count(df):
    out_sum = prepare_chart_data(df, ChartConfig(chart="bar", x="Region", y="Revenue", agg="sum"))
    assert out_sum.loc[out_sum["Region"] == "North", "Revenue"].iloc[0] == 1000.0
    out_cnt = prepare_chart_data(df, ChartConfig(chart="bar", x="Region", y="Units", agg="count"))
    assert out_cnt.loc[out_cnt["Region"] == "North", "Units"].iloc[0] == 4


def test_rate_aggregation_binary_target(df):
    cfg = ChartConfig(chart="bar", x="Region", y="Churn", agg="rate")
    out = prepare_chart_data(df, cfg)
    manual = df.assign(n=df["Churn"].map({"Yes": 1, "No": 0})).groupby("Region")["n"].mean()
    assert out.loc[out["Region"] == "East", "Churn"].iloc[0] == manual["East"]


def test_binary_to_numeric_variants():
    s = pd.Series(["Yes", "no", "TRUE", "0", "1", "left", "stayed"])
    out = binary_to_numeric(s).tolist()
    assert out == [1, 0, 1, 0, 1, 1, 0]


def test_sort_asc_and_desc(df):
    asc = prepare_chart_data(
        df, ChartConfig(chart="bar", x="Region", y="Revenue", agg="mean", sort="asc")
    )
    assert list(asc["Revenue"]) == sorted(asc["Revenue"])
    desc = prepare_chart_data(
        df, ChartConfig(chart="bar", x="Region", y="Revenue", agg="mean", sort="desc")
    )
    assert list(desc["Revenue"]) == sorted(desc["Revenue"], reverse=True)


def test_top_n_adds_others(df):
    cfg = ChartConfig(chart="horizontal_bar", x="Region", y="Revenue", agg="sum", top_n=2)
    out = prepare_chart_data(df, cfg)
    assert len(out) == 3  # top 2 + Others
    assert set(out["Region"]) == {"North", "South", "Others"}
    # Others = mean of remaining rows re-aggregated with the same func (sum here)
    expected = df[~df["Region"].isin(["North", "South"])]["Revenue"].sum()
    assert out.loc[out["Region"] == "Others", "Revenue"].iloc[0] == expected


def test_top_n_not_applied_when_fewer_categories(df):
    cfg = ChartConfig(chart="bar", x="Region", y="Revenue", agg="sum", top_n=10)
    out = prepare_chart_data(df, cfg)
    assert len(out) == 4  # all 4 regions, no Others row


def test_filters_scalar_and_list(df):
    cfg = ChartConfig(chart="bar", x="Region", y="Revenue", agg="mean", filters={"Region": "North"})
    out = prepare_chart_data(df, cfg)
    assert len(out) == 1 and out["Revenue"].iloc[0] == 250.0

    cfg2 = ChartConfig(
        chart="bar", x="Region", y="Revenue", agg="sum", filters={"Region": ["North", "East"]}
    )
    out2 = prepare_chart_data(df, cfg2)
    assert set(out2["Region"]) == {"North", "East"}


def test_filters_unknown_column_raises(df):
    cfg = ChartConfig(chart="bar", x="Region", y="Revenue", agg="mean", filters={"Nope": "x"})
    with pytest.raises(ValueError, match="Nope"):
        prepare_chart_data(df, cfg)


def test_input_not_mutated(df):
    snapshot = df.copy()
    prepare_chart_data(df, ChartConfig(chart="bar", x="Region", y="Churn", agg="rate"))
    pd.testing.assert_frame_equal(df, snapshot)


def test_scatter_numeric_pair_cleaned(df):
    cfg = ChartConfig(chart="scatter", x="Revenue", y="Units")
    out = prepare_chart_data(df, cfg)
    assert set(out.columns) >= {"Revenue", "Units"}
    assert out["Revenue"].notna().all()


def test_pie_counts_sorted_desc(df):
    out = prepare_chart_data(df, ChartConfig(chart="pie", x="Region"))
    assert list(out["Region"]) == ["North", "South", "East", "West"]
    assert list(out["count"]) == [4, 3, 2, 1]


def test_heatmap_crosstab(df):
    out = prepare_chart_data(df, ChartConfig(chart="heatmap", x="Region", y="Churn"))
    assert out.loc["North", "No"] == 3
    assert out.loc["East", "Yes"] == 1


def test_line_parses_dates():
    dates = pd.date_range("2024-01-01", periods=4, freq="D")
    df = pd.DataFrame({"Date": dates.strftime("%Y-%m-%d"), "Revenue": [1.0, 2, 3, 4]})
    out = prepare_chart_data(df, ChartConfig(chart="line", x="Date", y="Revenue", agg="mean"))
    assert pd.api.types.is_datetime64_any_dtype(out["Date"])
    assert len(out) == 4


def test_unknown_chart_and_agg_raise(df):
    with pytest.raises(ValueError, match="unknown chart type"):
        prepare_chart_data(df, ChartConfig(chart="wordcloud", x="Region"))
    with pytest.raises(ValueError, match="unknown agg"):
        prepare_chart_data(df, ChartConfig(chart="bar", x="Region", y="Revenue", agg="geom_mean"))


def test_accepts_dict_config(df):
    out = prepare_chart_data(df, {"chart": "bar", "x": "Region", "y": "Revenue", "agg": "sum"})
    assert out.loc[out["Region"] == "North", "Revenue"].iloc[0] == 1000.0


def test_buckets_quantile_rate():
    rng = np.random.default_rng(42)
    n = 500
    tenure = rng.integers(1, 72, n)
    df = pd.DataFrame(
        {
            "tenure": tenure,
            "Churn": np.where(
                rng.binomial(1, np.clip(0.5 - tenure * 0.006, 0.03, 0.9)) == 1, "Yes", "No"
            ),
        }
    )
    out = prepare_chart_data(
        df, ChartConfig(chart="bar", x="tenure", y="Churn", agg="rate", buckets=5)
    )
    assert sorted(out["tenure"].unique()) == ["Q1", "Q2", "Q3", "Q4", "Q5"]
    manual = (
        df.assign(
            b=pd.qcut(df["tenure"], 5, labels=False),
            v=df["Churn"].map({"Yes": 1, "No": 0}),
        )
        .groupby("b")["v"]
        .mean()
        .sort_values(ascending=False)
        .tolist()
    )
    assert list(out["Churn"]) == [pytest.approx(v) for v in manual]


def test_buckets_too_few_distinct_values_raises():
    df = pd.DataFrame({"x": [1, 1, 1, 1], "Churn": ["Yes", "No", "No", "No"]})
    with pytest.raises(ValueError, match="bucket"):
        prepare_chart_data(df, ChartConfig(chart="bar", x="x", y="Churn", agg="rate", buckets=5))
