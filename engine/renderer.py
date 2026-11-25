"""Renderer: turn a ChartConfig (JSON-driven) into a plotly figure.

Offline: plotly never opens a network connection; figures are returned as
go.Figure objects (the Week-2 Streamlit page and the exporter consume them).
All data shaping happens in engine.chart_data.prepare_chart_data.
"""

from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from scipy import stats as scipy_stats

from engine import design_rules
from engine.chart_data import prepare_chart_data
from engine.config_schema import ChartConfig

logger = logging.getLogger(__name__)

_DEFAULT_BINS = 30
_DONUT_HOLE = 0.55


def _rmax(key: str, default: int) -> int:
    from engine import settings

    return int(settings.get(key, default, section="renderer"))


def _limit_for_plot(data: pd.DataFrame, cfg: ChartConfig) -> pd.DataFrame:
    """Cap the data actually handed to a trace so exports stay small.

    - line: aggregate to at most `renderer.line_bins` x-bins (time or numeric)
    - scatter / box: deterministic sample of at most `renderer.max_plot_points`
    - histogram: pre-binned bar (at most `renderer.hist_bins` bins)
    - density: 2D histogram grid (at most `renderer.density_bins` per axis)
    - heatmap: keep the top `renderer.heatmap_max_side` categories per axis

    Small frames pass through unchanged; the input is never mutated.
    """
    max_points = _rmax("max_plot_points", 5000)
    if cfg.chart == "line" and len(data) > _rmax("line_bins", 500) and cfg.y:
        return _bin_line(data, cfg, _rmax("line_bins", 500))
    if cfg.chart in ("scatter", "box") and len(data) > max_points:
        return data.sample(n=max_points, random_state=int(_rmax("sample_seed", 42))).reset_index(
            drop=True
        )
    if cfg.chart == "histogram" and len(data) > _rmax("hist_direct_rows", 20000) and cfg.x:
        return _prebin_histogram(data, cfg, _rmax("hist_bins", 64))
    return data


def _bin_line(data: pd.DataFrame, cfg: ChartConfig, max_bins: int) -> pd.DataFrame:
    """Aggregate a long series into at most max_bins x-bins (mean/sum per agg)."""
    xv = data[cfg.x]
    if np.issubdtype(xv.dtype, np.datetime64):
        span = xv.max() - xv.min()
        seconds = max(1, int(span.total_seconds()))
        freq = next(
            (
                unit
                for unit, s in (("h", 3600), ("D", 86400), ("W", 604800), ("ME", 2592000))
                if seconds / s <= max_bins
            ),
            "QE",
        )
        binned = (
            data.set_index(cfg.x)
            .resample(freq)
            .agg(
                {
                    cfg.y: (
                        cfg.agg
                        if cfg.agg in ("sum", "count", "mean", "max", "min", "median")
                        else "mean"
                    )
                }
            )
        )
    else:
        numeric = pd.to_numeric(xv, errors="coerce")
        ok = numeric.notna()
        if ok.sum() < 3:
            return data
        buckets = pd.qcut(numeric[ok], q=min(max_bins, max(2, int(ok.sum()))), duplicates="drop")
        grouped = (
            data.loc[ok]
            .groupby(buckets, observed=True)[cfg.y]
            .agg(cfg.agg if cfg.agg in ("sum", "count", "mean", "max", "min", "median") else "mean")
            .reset_index()
        )
        binned = grouped
    binned.columns = [str(c) for c in binned.columns]
    if cfg.x not in binned.columns and cfg.x in [str(c) for c in binned.index.names]:
        binned = binned.reset_index()
    # keep the expected [x, y] layout for px.line
    if cfg.x in binned.columns and cfg.y in binned.columns:
        return binned[[cfg.x, cfg.y]]
    return data


def _prebin_histogram(data: pd.DataFrame, cfg: ChartConfig, bins: int) -> pd.DataFrame:
    """Deterministic pre-binned histogram: (x, count) long frame."""
    v = pd.to_numeric(data[cfg.x], errors="coerce").dropna()
    if v.empty:
        return data.head(0)
    counts, edges = np.histogram(v.to_numpy(dtype=float), bins=bins)
    centers = (edges[:-1] + edges[1:]) / 2
    return pd.DataFrame({cfg.x: centers, "count": counts})


def _density_grid(data: pd.DataFrame, cfg: ChartConfig, bins: int) -> pd.DataFrame:
    """2D histogram as a long frame of bin centers + counts (deterministic)."""
    xv = pd.to_numeric(data[cfg.x], errors="coerce")
    yv = pd.to_numeric(data[cfg.y], errors="coerce")
    ok = xv.notna() & yv.notna() & np.isfinite(xv) & np.isfinite(yv)
    xv, yv = xv[ok].to_numpy(dtype=float), yv[ok].to_numpy(dtype=float)
    if len(xv) == 0:
        return pd.DataFrame({cfg.x: [], cfg.y: [], "count": []})
    counts, xedges, yedges = np.histogram2d(xv, yv, bins=bins)
    xc = (xedges[:-1] + xedges[1:]) / 2
    yc = (yedges[:-1] + yedges[1:]) / 2
    rows = [
        (xc[i], yc[j], counts[i, j])
        for i in range(len(xc))
        for j in range(len(yc))
        if counts[i, j] > 0
    ]
    return pd.DataFrame(rows, columns=[cfg.x, cfg.y, "count"])


def _bar_colors(n_bars: int, palette: list[str]) -> list[str]:
    """Per-bar colors from the first max_colors palette colors (design rule)."""
    max_colors = int(_design_max_colors())
    usable = palette[:max_colors] or ["#4C72B0"]
    return [usable[i % len(usable)] for i in range(n_bars)]


def _design_max_colors() -> int:
    from engine import settings

    return int(settings.get("max_colors", 7, section="design"))


def _figure_with_labels(fig: go.Figure, cfg: ChartConfig) -> go.Figure:
    """Apply title, axis labels, palette-consistent fonts and the y-axis rule."""
    fig.update_layout(
        title=cfg.title or "",
        xaxis_title=cfg.x_label or cfg.x,
        yaxis_title=cfg.y_label or cfg.y,
        template="plotly_white",
    )
    if cfg.y_axis_zero and cfg.chart in ("bar", "horizontal_bar", "line"):
        fig.update_yaxes(rangemode="tozero")
    return fig


def _add_trendline(
    fig: go.Figure, data: pd.DataFrame, x: str, y: str, palette: list[str]
) -> go.Figure:
    """OLS trendline drawn with scipy/numpy only (no statsmodels dependency)."""
    pair = data[[x, y]].dropna()
    if len(pair) < 3 or pair[x].nunique() < 2:
        return fig
    xv = pd.to_numeric(pair[x], errors="coerce")
    yv = pd.to_numeric(pair[y], errors="coerce")
    ok = xv.notna() & yv.notna()
    xv, yv = xv[ok], yv[ok]
    if len(xv) < 3:
        return fig
    r, _p = scipy_stats.pearsonr(xv, yv)
    if not np.isfinite(r) or abs(r) <= 0.5:
        return fig
    slope, intercept = np.polyfit(xv, yv, 1)
    x_line = np.linspace(float(xv.min()), float(xv.max()), 50)
    fig.add_trace(
        go.Scatter(
            x=x_line,
            y=slope * x_line + intercept,
            mode="lines",
            name="trendline",
            line=dict(color=palette[-1] if len(palette) > 1 else "#000000", dash="dash"),
            showlegend=False,
        )
    )
    return fig


def render(df: pd.DataFrame, cfg: ChartConfig | dict[str, Any]) -> go.Figure:
    """Render one chart. `cfg` may be a ChartConfig or its dict form (JSON round-trip)."""
    if isinstance(cfg, dict):
        cfg = ChartConfig.from_dict(cfg)
    problems = cfg.validate()
    if problems:
        raise ValueError(f"invalid chart config: {problems}")

    palette = design_rules.get_palette(cfg.palette)
    data = prepare_chart_data(df, cfg)
    data = _limit_for_plot(data, cfg)
    chart = cfg.chart
    fig: go.Figure

    if chart == "bar":
        fig = px.bar(data, x=cfg.x, y=cfg.y)
        fig.update_traces(marker_color=_bar_colors(len(data), palette))
    elif chart == "horizontal_bar":
        fig = px.bar(data, x=cfg.y, y=cfg.x, orientation="h")
        fig.update_traces(marker_color=_bar_colors(len(data), palette))
    elif chart == "line":
        fig = px.line(data, x=cfg.x, y=cfg.y, color_discrete_sequence=palette[:1])
    elif chart in ("pie", "donut"):
        fig = px.pie(
            data,
            names=cfg.x,
            values="count",
            hole=_DONUT_HOLE if chart == "donut" else 0,
        )
        fig.update_traces(marker=dict(colors=palette))
    elif chart == "scatter":
        fig = px.scatter(data, x=cfg.x, y=cfg.y, color_discrete_sequence=palette[:1])
        if cfg.trendline:
            fig = _add_trendline(fig, data, cfg.x, cfg.y, palette)
    elif chart == "density":
        if len(data) > _rmax("density_direct_rows", 20000) and cfg.x and cfg.y:
            grid = _density_grid(data, cfg, _rmax("density_bins", 60))
            fig = go.Figure(
                go.Heatmap(
                    x=grid[cfg.x].to_numpy(),
                    y=grid[cfg.y].to_numpy(),
                    z=grid["count"].to_numpy(),
                    colorscale="Viridis",
                )
            )
            if cfg.trendline:
                fig = _add_trendline(fig, data, cfg.x, cfg.y, palette)
        else:
            fig = px.density_heatmap(data, x=cfg.x, y=cfg.y)
            if cfg.trendline:
                fig = _add_trendline(fig, data, cfg.x, cfg.y, palette)
    elif chart == "histogram":
        if data.columns.tolist() == [cfg.x, "count"]:
            # pre-binned (x, count) long frame from _limit_for_plot
            fig = px.bar(data, x=cfg.x, y="count")
            fig.update_traces(marker_color=palette[0])
            fig.update_layout(bargap=0)
        else:
            fig = px.histogram(data, x=cfg.x, nbins=_DEFAULT_BINS)
            fig.update_traces(marker_color=palette[0])
    elif chart == "box":
        fig = px.box(data, x=cfg.x, y=cfg.y, color=cfg.x, color_discrete_sequence=palette)
    elif chart == "heatmap":
        if isinstance(data, pd.DataFrame) and (
            len(data) > _rmax("heatmap_max_side", 100)
            or data.shape[1] > _rmax("heatmap_max_side", 100)
        ):
            # keep the highest-count rows/columns so the matrix stays readable
            row_totals = data.set_index(data.columns[0]).sum(axis=1)
            col_totals = data.set_index(data.columns[0]).sum(axis=0)
            top_rows = row_totals.sort_values(ascending=False).head(_rmax("heatmap_max_side", 100))
            top_cols = col_totals.sort_values(ascending=False).head(_rmax("heatmap_max_side", 100))
            mat = data.set_index(data.columns[0]).loc[top_rows.index, top_cols.index]
            data = mat.reset_index()
        fig = px.imshow(data, color_continuous_scale="Viridis")
    else:  # pragma: no cover - validate() already rejects unknown types
        raise ValueError(f"unknown chart type '{chart}'")

    return _figure_with_labels(fig, cfg)


def render_recommendation(df: pd.DataFrame, recommendation: dict[str, Any]) -> go.Figure:
    """Render chart #N from a pipeline report's `charts` entry (uses its `config`)."""
    return render(df, recommendation["config"])


def figure_to_html(fig: go.Figure, include_plotlyjs: bool = True) -> str:
    """Self-contained HTML for export; inline JS keeps it fully offline."""
    return fig.to_html(include_plotlyjs="inline" if include_plotlyjs else False)
