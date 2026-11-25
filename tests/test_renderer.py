"""Renderer tests: plotly figures from ChartConfig, per the blueprint skeleton."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import pytest

from engine import settings
from engine.config_schema import ChartConfig
from engine.renderer import figure_to_html, render, render_recommendation


@pytest.fixture
def df() -> pd.DataFrame:
    rng = np.random.default_rng(42)
    n = 200
    x = rng.uniform(0, 100, n)
    return pd.DataFrame(
        {
            "Region": rng.choice(["North", "South", "East", "West"], n),
            "Revenue": rng.normal(500, 80, n).round(2),
            "Churn": rng.choice(["Yes", "No"], n, p=[0.3, 0.7]),
            "Date": pd.date_range("2024-01-01", periods=n, freq="D").strftime("%Y-%m-%d"),
            "Units": rng.integers(1, 50, n),
            "Height": x.round(1),
            "Weight": (x * 0.9 + rng.normal(0, 3, n)).round(1),
        }
    )


def _cfg(**kwargs) -> ChartConfig:
    defaults = dict(
        chart="bar", x="Region", y="Revenue", agg="mean", sort="desc", title="Revenue by Region"
    )
    defaults.update(kwargs)
    return ChartConfig(**defaults)


def test_bar_figure_sorted_desc(df):
    fig = render(df, _cfg())
    assert isinstance(fig, go.Figure)
    assert len(fig.data) == 1
    assert fig.data[0].type == "bar"
    means = df.groupby("Region")["Revenue"].mean().sort_values(ascending=False)
    assert list(fig.data[0].x) == list(means.index)
    assert list(fig.data[0].y) == [pytest.approx(v) for v in means.values]
    assert fig.layout.xaxis.title.text == "Region"
    assert fig.layout.yaxis.title.text == "Revenue"
    assert fig.layout.title.text == "Revenue by Region"


def test_horizontal_bar_orientation(df):
    fig = render(df, _cfg(chart="horizontal_bar"))
    assert fig.data[0].type == "bar"
    assert fig.data[0].orientation == "h"


def test_line_figure(df):
    fig = render(df, _cfg(chart="line", x="Date", y="Revenue", agg="mean", sort=None))
    assert fig.data[0].type == "scatter"
    assert fig.data[0].mode == "lines"
    assert pd.api.types.is_datetime64_any_dtype(pd.to_datetime(fig.data[0].x))


def test_pie_and_donut(df):
    pie = render(df, _cfg(chart="pie", x="Region", y=None, agg=None))
    assert pie.data[0].type == "pie"
    assert pie.data[0].hole == 0
    donut = render(df, _cfg(chart="donut", x="Region", y=None, agg=None))
    assert donut.data[0].hole > 0
    # pie values are category counts
    assert sum(pie.data[0].values) == len(df)


def test_rate_bar_values_match(df):
    fig = render(df, _cfg(y="Churn", agg="rate", title="Churn rate by Region"))
    rates = df.assign(v=df["Churn"].map({"Yes": 1, "No": 0})).groupby("Region")["v"].mean()
    for cat, val in zip(fig.data[0].x, fig.data[0].y, strict=False):
        assert abs(val - rates[cat]) < 1e-9


def test_scatter_with_and_without_trendline(df):
    no_tl = render(df, _cfg(chart="scatter", x="Height", y="Weight", agg=None, sort=None))
    assert len(no_tl.data) == 1
    with_tl = render(
        df, _cfg(chart="scatter", x="Height", y="Weight", agg=None, sort=None, trendline=True)
    )
    assert len(with_tl.data) == 2  # points + OLS line
    assert with_tl.data[1].name == "trendline"


def test_trendline_skipped_when_correlation_weak():
    rng = np.random.default_rng(42)
    df = pd.DataFrame(
        {"A": rng.uniform(0, 100, 300).round(1), "B": rng.normal(50, 20, 300).round(1)}
    )
    fig = render(df, _cfg(chart="scatter", x="A", y="B", agg=None, sort=None, trendline=True))
    assert len(fig.data) == 1  # |r| <= 0.5 -> no trendline even when requested


def test_histogram(df):
    fig = render(
        df,
        _cfg(
            chart="histogram",
            x="Revenue",
            y=None,
            agg="count",
            sort=None,
            title="Distribution of Revenue",
        ),
    )
    assert fig.data[0].type == "histogram"
    assert fig.layout.title.text == "Distribution of Revenue"


def test_box(df):
    fig = render(df, _cfg(chart="box", x="Region", y="Revenue", agg=None, sort=None))
    assert fig.data[0].type == "box"


def test_heatmap(df):
    fig = render(df, _cfg(chart="heatmap", x="Region", y="Churn", agg="count", sort=None))
    assert fig.data[0].type in ("heatmap", "image")


def test_density(df):
    fig = render(df, _cfg(chart="density", x="Height", y="Weight", agg=None, sort=None))
    assert fig.data[0].type == "histogram2d"  # 2D histogram = density view


def test_y_axis_zero_rule(df):
    zero = render(df, _cfg(y_axis_zero=True))
    assert zero.layout.yaxis.rangemode == "tozero"
    free = render(df, _cfg(y_axis_zero=False))
    assert free.layout.yaxis.rangemode != "tozero"


def test_accepts_dict_config(df):
    fig = render(
        df,
        {
            "chart": "bar",
            "x": "Region",
            "y": "Revenue",
            "agg": "mean",
            "sort": "desc",
            "title": "T",
        },
    )
    assert isinstance(fig, go.Figure)


def test_invalid_config_raises(df):
    with pytest.raises(ValueError):
        render(df, _cfg(chart="wordcloud"))


def test_palette_applied(df):
    from engine import design_rules

    fig = render(df, _cfg(chart="pie", x="Region", y=None, agg=None, palette="okabe_ito"))
    assert list(fig.data[0].marker.colors)[:4] == design_rules.get_palette("okabe_ito")[:4]


def test_filters_applied_in_render(df):
    fig = render(df, _cfg(filters={"Region": "North"}))
    assert list(fig.data[0].x) == ["North"]


def test_render_recommendation_from_report(df):
    from engine import pipeline

    report = pipeline.analyze(df)
    for chart_rec in report["charts"]:
        fig = render_recommendation(df, chart_rec)
        assert isinstance(fig, go.Figure)
        assert fig.data


def test_figure_to_html_offline_inline(df):
    inline = figure_to_html(render(df, _cfg()), include_plotlyjs=True)
    # inline JS keeps the file self-contained (~3MB plotly.min.js embedded)
    assert len(inline) > 3_000_000
    bare = figure_to_html(render(df, _cfg()), include_plotlyjs=False)
    assert len(bare) < 50_000  # relies on a page that already ships plotly.js


def _big_frame(n: int = 500_000) -> pd.DataFrame:
    rng = np.random.default_rng(42)
    ts = pd.date_range("2024-01-01", periods=n, freq="5min")
    df = pd.DataFrame(
        {
            "ts": ts,
            "value": 50 + np.sin(np.arange(n) / 500) * 10 + rng.normal(0, 2, n),
            "temp": 20 + rng.normal(0, 3, n),
            "status": rng.choice(["ok", "warn", "missing"], n, p=[0.85, 0.1, 0.05]),
        }
    )
    df.loc[df["status"] == "missing", "value"] = np.nan
    return df


@pytest.mark.slow
def test_line_downsamples_to_time_bins_on_big_frames():
    df = _big_frame()
    cfg = ChartConfig(chart="line", x="ts", y="value", agg="mean", y_axis_zero=False)
    fig = render(df, cfg)
    points = sum(len(trace.x) for trace in fig.data)
    max_bins = int(settings.get("line_bins", 500, section="renderer"))
    assert points <= max_bins + 2, f"line kept {points} points (limit {max_bins})"


@pytest.mark.slow
def test_scatter_deterministic_sample_on_big_frames():
    df = _big_frame(60_000)
    cfg = ChartConfig(chart="scatter", x="value", y="temp", y_axis_zero=False)
    fig1 = render(df, cfg)
    fig2 = render(df, cfg)
    n_pts = max(len(t.x) for t in fig1.data)
    max_points = int(settings.get("max_plot_points", 5000, section="renderer"))
    assert n_pts <= max_points
    # deterministic: same input -> identical sampled coordinates
    np.testing.assert_array_equal(fig1.data[0].x, fig2.data[0].x)


@pytest.mark.slow
def test_density_pre_binned_on_big_frames():
    df = _big_frame()
    cfg = ChartConfig(chart="density", x="value", y="temp")
    fig = render(df, cfg)
    cells = sum(len(t.z) for t in fig.data if hasattr(t, "z") and t.z is not None)
    assert cells <= 60 * 60, f"density grid too large: {cells} cells"


@pytest.mark.slow
def test_histogram_pre_binned_on_big_frames():
    df = _big_frame()
    cfg = ChartConfig(chart="histogram", x="value")
    fig = render(df, cfg)
    bars = sum(len(t.x) for t in fig.data)
    bins = int(settings.get("hist_bins", 64, section="renderer"))
    assert bars <= bins + 1


@pytest.mark.slow
def test_export_html_under_5mb_for_500k_rows():
    from app import state

    df = _big_frame()
    cfgs = [
        ChartConfig(chart="line", x="ts", y="value", agg="mean", y_axis_zero=False).to_dict(),
        ChartConfig(chart="scatter", x="value", y="temp", y_axis_zero=False).to_dict(),
        ChartConfig(chart="density", x="value", y="temp").to_dict(),
    ]
    html = state.build_export_html(df, cfgs)
    assert len(html) < 5_000_000, f"export too large: {len(html):,} bytes"
    assert 'src="http' not in html


def test_density_reason_and_figure_agree_on_trendline():
    """Reason text claims a trendline only when the figure actually draws one."""
    rng = np.random.default_rng(42)
    n = 3000
    x = rng.normal(0, 1, n)
    df = pd.DataFrame({"A": x.round(4), "B": (x * 2 + rng.normal(0, 0.1, n)).round(4)})
    from engine import chart_rules, profiler

    meta = profiler.profile(df)
    recs = chart_rules.recommend(df, meta, top_n=6)
    rel = [r for r in recs if r["chart"] in ("scatter", "density")]
    assert rel, "expected relationship candidates"
    for r in rel:
        cfg = ChartConfig.from_dict(r["config"])
        fig = render(df, cfg)
        has_trend_trace = any(t.name == "trendline" for t in fig.data if hasattr(t, "name"))
        claims = "Trendline added" in r["reason"]
        assert claims == (cfg.trendline is True and has_trend_trace), (
            f"reason/figure disagree for {r['chart']} {r['x']}/{r['y']}: "
            f"claims={claims}, configured={cfg.trendline}, drawn={has_trend_trace}"
        )
