"""Pure chart-data shaping: filters, aggregation (incl. binary-target rate),
sort and top-N + "Others" - everything the renderer needs before plotting.

No plotting, no global state; the input dataframe is never mutated.
"""

from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd

from engine.config_schema import ChartConfig

logger = logging.getLogger(__name__)

AGG_FUNCS = ("mean", "sum", "min", "max", "median", "count", "rate")

_OTHERS_LABEL = "Others"
_COUNT_COL = "count"

_BINARY_POSITIVE = {"yes", "y", "true", "1", "churned", "exited", "left", "attrited"}
_BINARY_NEGATIVE = {"no", "n", "false", "0", "retained", "stayed"}


def binary_to_numeric(series: pd.Series) -> pd.Series:
    """Map a Yes/No/1/0/True/False column to 1/0 for rate aggregation."""
    text = series.astype("string").str.strip().str.lower()
    mapped = pd.Series(
        np.where(
            text.isin(_BINARY_POSITIVE),
            1.0,
            np.where(text.isin(_BINARY_NEGATIVE), 0.0, np.nan),
        ),
        index=text.index,
    )
    numeric = pd.to_numeric(series, errors="coerce")
    # if the column was already numeric, keep its numeric values
    result = mapped.where(mapped.notna() & text.notna(), numeric)
    return result


def _bucket_numeric_x(data: pd.DataFrame, x: str, n_buckets: int) -> pd.DataFrame:
    """Replace a numeric x column with quantile-bucket labels (Q1..Qn, duplicates dropped)."""
    numeric = pd.to_numeric(data[x], errors="coerce")
    binned = pd.qcut(numeric, q=n_buckets, duplicates="drop")
    n_cats = len(binned.cat.categories)
    labels = np.array([f"Q{code + 1}" for code in binned.cat.codes], dtype=object)
    data[x] = pd.Series(labels, index=data.index).where(binned.notna(), None)
    if n_cats < 2:
        raise ValueError(
            f"cannot bucket '{x}' into {n_buckets} quantiles (too few distinct values)"
        )
    return data


def _agg_callable(agg: str):
    if agg == "rate":
        return "mean"
    return agg  # mean/sum/min/max/median/count are valid pandas agg strings


def prepare_chart_data(df: pd.DataFrame, cfg: ChartConfig | dict[str, Any]) -> pd.DataFrame:
    """Shape the dataframe for one chart config. Raises ValueError on bad configs.

    Returns a new dataframe (or a wide matrix for heatmap); `df` is not mutated.
    """
    if isinstance(cfg, dict):
        cfg = ChartConfig.from_dict(cfg)
    if cfg.chart not in ChartConfig.CHART_TYPES:
        raise ValueError(f"unknown chart type '{cfg.chart}'")
    if cfg.agg is not None and cfg.agg not in AGG_FUNCS:
        raise ValueError(f"unknown agg '{cfg.agg}'")
    data = df.copy()

    # filters: column -> scalar value or list of values
    for col, value in (cfg.filters or {}).items():
        if col not in data.columns:
            raise ValueError(f"filter column '{col}' not found in data")
        if isinstance(value, dict):
            raise ValueError(f"filter for '{col}' must be a scalar or a list of values")
        if isinstance(value, (list, tuple, set)):
            data = data[data[col].isin(list(value))]
        else:
            data = data[data[col] == value]

    x, y, agg = cfg.x, cfg.y, cfg.agg

    if cfg.chart in ("scatter", "density"):
        cols = [c for c in (x, y) if c is not None]
        for c in cols:
            data[c] = pd.to_numeric(data[c], errors="coerce")
        return data.dropna(subset=cols).reset_index(drop=True)

    if cfg.chart == "histogram":
        if x is None:
            raise ValueError("histogram needs a numeric x column")
        data[x] = pd.to_numeric(data[x], errors="coerce")
        return data.dropna(subset=[x]).reset_index(drop=True)

    if cfg.chart == "box":
        cols = [c for c in (x, y) if c is not None]
        if y is not None:
            data[y] = pd.to_numeric(data[y], errors="coerce")
        return data.dropna(subset=cols).reset_index(drop=True)

    if cfg.chart in ("pie", "donut"):
        if x is None:
            raise ValueError(f"{cfg.chart} needs a categorical x column")
        counts = data[x].value_counts(dropna=True).reset_index()
        counts.columns = [x, _COUNT_COL]
        return counts.sort_values(_COUNT_COL, ascending=False).reset_index(drop=True)

    if cfg.chart == "heatmap":
        if x is None or y is None:
            raise ValueError("heatmap needs both x and y categorical columns")
        return pd.crosstab(data[x], data[y])

    # line / bar / horizontal_bar: aggregation + sort + top-N + Others
    if cfg.chart == "line" and y is None:
        raise ValueError(f"'{cfg.chart}' needs a y column")
    if y is None:
        if agg != "count" or cfg.chart not in ("bar", "horizontal_bar"):
            raise ValueError(f"'{cfg.chart}' needs a y column")
        # frequency count-bar: a lone categorical's natural view
        counts = data[x].value_counts(dropna=True).reset_index()
        counts.columns = [x, _COUNT_COL]
        return counts.sort_values(_COUNT_COL, ascending=False).reset_index(drop=True)
    if x is not None and cfg.chart == "line":
        data[x] = pd.to_datetime(data[x], errors="coerce")
    if cfg.buckets and x is not None:
        data = _bucket_numeric_x(data, x, int(cfg.buckets))
    if agg == "rate":
        data[y] = binary_to_numeric(data[y])
    elif agg in ("mean", "sum", "min", "max", "median"):
        data[y] = pd.to_numeric(data[y], errors="coerce")
    keep = [c for c in (x, y) if c is not None]
    data = data.dropna(subset=keep)

    func = _agg_callable(agg) if agg else "mean"
    if x is not None:
        grouped = data.groupby(x, as_index=False, dropna=False, observed=True)[y].agg(func)
    else:
        raise ValueError(f"'{cfg.chart}' needs an x column")

    if cfg.top_n and len(grouped) > cfg.top_n:
        ordered = grouped.sort_values(y, ascending=False)
        top = ordered.head(int(cfg.top_n))
        rest = data[~data[x].isin(top[x])]
        if not rest.empty:
            rest = rest.copy()
            rest[x] = _OTHERS_LABEL
            others = rest.groupby(x, as_index=False, dropna=False, observed=True)[y].agg(func)
            grouped = pd.concat([top, others], ignore_index=True)
        else:
            grouped = top
        return grouped.reset_index(drop=True)

    if cfg.sort:
        grouped = grouped.sort_values(y, ascending=(cfg.sort == "asc"))
    return grouped.reset_index(drop=True)


def bin_line_data(
    data: pd.DataFrame, x: str, y: str, agg: str | None, max_bins: int
) -> pd.DataFrame:
    """Aggregate a prepared line series into at most max_bins x-bins.

    Datetime x: resample with the finest unit that fits; numeric x: quantile
    buckets. Same function the renderer uses, so the trend insight and the
    chart always describe the SAME displayed series.
    """
    if not max_bins or len(data) <= max_bins or x not in data.columns or y not in data.columns:
        return data
    func = agg if agg in ("sum", "count", "mean", "max", "min", "median") else "mean"
    xv = data[x]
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
        binned = data.set_index(x).resample(freq).agg({y: func})
    else:
        numeric = pd.to_numeric(xv, errors="coerce")
        ok = numeric.notna()
        if ok.sum() < 3:
            return data
        buckets = pd.qcut(numeric[ok], q=min(max_bins, max(2, int(ok.sum()))), duplicates="drop")
        binned = data.loc[ok].groupby(buckets, observed=True)[y].agg(func).reset_index()
    binned.columns = [str(c) for c in binned.columns]
    if x not in binned.columns and x in [str(c) for c in binned.index.names]:
        binned = binned.reset_index()
    if x in binned.columns and y in binned.columns:
        return binned[[x, y]]
    return data


def display_series(
    df: pd.DataFrame,
    x: str,
    y: str,
    agg: str | None,
    max_bins: int | None = None,
) -> pd.DataFrame:
    """The series a line/trend chart actually displays: per-x aggregation plus
    at most `max_bins` time bins (defaults to renderer.line_bins)."""
    from engine import settings

    if max_bins is None:
        max_bins = int(settings.get("line_bins", 500, section="renderer"))
    cfg = ChartConfig(chart="line", x=x, y=y, agg=agg if agg else "mean")
    data = prepare_chart_data(df, cfg)
    return bin_line_data(data, x, y, cfg.agg, max_bins)
