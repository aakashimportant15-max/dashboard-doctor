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
        fig = px.density_heatmap(data, x=cfg.x, y=cfg.y)
    elif chart == "histogram":
        fig = px.histogram(data, x=cfg.x, nbins=_DEFAULT_BINS)
        fig.update_traces(marker_color=palette[0])
    elif chart == "box":
        fig = px.box(data, x=cfg.x, y=cfg.y, color=cfg.x, color_discrete_sequence=palette)
    elif chart == "heatmap":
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
