"""KPI tests: max 4, growth needs datetime, no id columns, measure override."""

from __future__ import annotations

from engine import profiler
from engine.kpi import suggest_kpis


def test_max_4_kpis(sales_df):
    kpis = suggest_kpis(sales_df, profiler.profile(sales_df))
    assert 1 <= len(kpis) <= 4


def test_growth_requires_datetime(churn_df):
    kpis = suggest_kpis(churn_df, profiler.profile(churn_df))
    assert all("growth" not in k["label"].lower() for k in kpis)


def test_growth_with_datetime(sales_df):
    kpis = suggest_kpis(sales_df, profiler.profile(sales_df))
    assert any("growth" in k["label"].lower() for k in kpis)
    growth = next(k for k in kpis if "growth" in k["label"].lower())
    assert growth["trend"] in ("up", "down", "flat")
    assert growth["comparison"] is not None


def test_no_id_column(clean_df):
    kpis = suggest_kpis(clean_df, profiler.profile(clean_df))
    for k in kpis:
        assert "ID" not in k["label"]


def test_measure_override(clean_df):
    meta = profiler.profile(clean_df)
    default = suggest_kpis(clean_df, meta)
    override = suggest_kpis(clean_df, meta, measure="Units")
    labels_default = [k["label"] for k in default]
    labels_override = [k["label"] for k in override]
    assert any("Units" in lbl for lbl in labels_override)
    assert any("Revenue" in lbl for lbl in labels_default)


def test_rate_kpi_for_binary_target(churn_df):
    kpis = suggest_kpis(churn_df, profiler.profile(churn_df))
    assert any("rate" in k["label"].lower() for k in kpis)
    rate = next(k for k in kpis if "rate" in k["label"].lower())
    assert 0 <= rate["value"] <= 100


def test_formatted_value_present(sales_df):
    for k in suggest_kpis(sales_df, profiler.profile(sales_df)):
        assert k["formatted_value"]
        assert k["reason"]


def test_tiny_data_suppresses_rate():
    df = churn_df_fixture_small()
    kpis = suggest_kpis(df, profiler.profile(df))
    assert all("rate" not in k["label"].lower() for k in kpis)


def churn_df_fixture_small():
    import pandas as pd

    return pd.DataFrame(
        {
            "Contract": ["A", "B"] * 10,
            "Churn": ["Yes", "No"] * 10,
        }
    )
