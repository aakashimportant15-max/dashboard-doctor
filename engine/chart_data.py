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
    mapped = text.map(
        lambda v: 1 if v in _BINARY_POSITIVE else (0 if v in _BINARY_NEGATIVE else np.nan)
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
    if y is None:
        raise ValueError(f"'{cfg.chart}' needs a y column")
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
        grouped = data.groupby(x, as_index=False, dropna=False)[y].agg(func)
    else:
        raise ValueError(f"'{cfg.chart}' needs an x column")

    if cfg.top_n and len(grouped) > cfg.top_n:
        ordered = grouped.sort_values(y, ascending=False)
        top = ordered.head(int(cfg.top_n))
        rest = data[~data[x].isin(top[x])]
        if not rest.empty:
            rest = rest.copy()
            rest[x] = _OTHERS_LABEL
            others = rest.groupby(x, as_index=False, dropna=False)[y].agg(func)
            grouped = pd.concat([top, others], ignore_index=True)
        else:
            grouped = top
        return grouped.reset_index(drop=True)

    if cfg.sort:
        grouped = grouped.sort_values(y, ascending=(cfg.sort == "asc"))
    return grouped.reset_index(drop=True)
