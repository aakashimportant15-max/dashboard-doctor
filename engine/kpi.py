"""KPI suggestion: total, average, growth, top category, rate - max 4 cards."""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd

from engine import cleaning, settings

logger = logging.getLogger(__name__)


def _cfg(key: str, default: Any) -> Any:
    return settings.get(key, default, section="kpi")


def _fmt(value: float) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return "n/a"
    if abs(value) >= 1_000_000:
        return f"{value / 1_000_000:.2f}M"
    if abs(value) >= 10_000:
        return f"{value / 1000:.1f}K"
    if float(value).is_integer():
        return f"{int(value):,}"
    return f"{value:,.2f}"


def _binary_rate(series: pd.Series) -> float | None:
    uniq = series.dropna().unique()
    if len(uniq) != 2:
        return None
    vals = {str(v).strip().lower() for v in uniq}
    pos = {"yes", "y", "true", "1", "churned", "exited", "left"}
    neg = {"no", "n", "false", "0", "retained", "stayed"}
    if vals <= pos | neg:
        num = series.map(lambda v: 1 if str(v).strip().lower() in pos else 0)
        return float(num.mean())
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) and v in (0, 1) for v in uniq):
        return float(pd.to_numeric(series).mean())
    return None


def _period_series(df: pd.DataFrame, date_col: str, value: pd.Series) -> pd.DataFrame:
    parsed, share = cleaning.parse_dates_safe(df[date_col])
    if share <= 0.5:
        parsed = pd.to_datetime(df[date_col], errors="coerce")
    out = pd.DataFrame({"period": parsed.dt.to_period("M"), "value": value}).dropna()
    return out


def suggest_kpis(
    df: pd.DataFrame, meta: dict[str, Any], measure: str | None = None
) -> list[dict[str, Any]]:
    """Suggest up to max_kpis KPI cards with values computed from the data."""
    max_kpis = int(_cfg("max_kpis", 4))
    min_rows = int(_cfg("min_rows", 30))
    target = meta.get("likely_target")
    measure = measure or meta.get("likely_measure")
    cols = meta["columns"]
    datetimes = [c for c, i in cols.items() if i["type"] == "datetime"]
    date_col = datetimes[0] if datetimes else None
    cards: list[dict[str, Any]] = []

    def add(
        label: str,
        value: float,
        reason: str,
        trend: str | None = None,
        comparison: str | None = None,
        formatted: str | None = None,
    ):
        cards.append(
            {
                "label": label,
                "value": round(float(value), 4) if value is not None else None,
                "formatted_value": formatted or _fmt(value),
                "reason": reason,
                "trend": trend,
                "comparison": comparison,
            }
        )

    # total of main measure
    if measure and measure in df.columns:
        total = pd.to_numeric(df[measure], errors="coerce").sum()
        if pd.notna(total):
            add(
                f"Total {measure}",
                float(total),
                f"Sum of '{measure}' across all {meta['dataset']['rows']} rows.",
            )

    # average
    if measure and measure in df.columns:
        avg = pd.to_numeric(df[measure], errors="coerce").mean()
        if pd.notna(avg):
            add(
                f"Average {measure}",
                float(avg),
                f"Mean of '{measure}'; robustness note: median is "
                f"{pd.to_numeric(df[measure], errors='coerce').median():.2f}.",
            )

    # rate for binary target
    if target and target in df.columns and meta["dataset"]["rows"] >= min_rows:
        rate = _binary_rate(df[target])
        if rate is not None:
            add(
                f"{target.replace('_', ' ').title()} rate",
                rate * 100,
                f"Share of rows where '{target}' is positive, out of "
                f"{int(df[target].notna().sum())} rows.",
                formatted=f"{rate * 100:.1f}%",
            )

    # top category share
    cats = [c for c, i in cols.items() if i["type"] == "categorical" and i["unique"] > 1]
    for cat in cats:
        counts = df[cat].value_counts()
        if len(counts) >= 2 and counts.iloc[0] / counts.sum() < 1.0:
            add(
                f"Top {cat}",
                float(counts.iloc[0] / counts.sum() * 100),
                f"'{counts.index[0]}' is the most frequent {cat} "
                f"({int(counts.iloc[0])} of {int(counts.sum())} rows).",
                formatted=f"{counts.iloc[0] / counts.sum() * 100:.1f}%",
            )
            break

    # growth first vs last period + period-over-period comparison
    if date_col and measure and measure in df.columns and meta["dataset"]["rows"] >= min_rows:
        parsed, share = cleaning.parse_dates_safe(df[date_col])
        if share > 0.5:
            per = _period_series(df, date_col, pd.to_numeric(df[measure], errors="coerce"))
            monthly = per.groupby("period", observed=True)["value"].sum()
            if len(monthly) >= 2:
                first, last = float(monthly.iloc[0]), float(monthly.iloc[-1])
                growth = (last - first) / abs(first) * 100 if first else None
                prev = float(monthly.iloc[-2])
                pop = (last - prev) / abs(prev) * 100 if prev else None
                trend = "up" if last > first else ("down" if last < first else "flat")
                add(
                    f"{measure} growth (first vs last month)",
                    growth,
                    f"Change from {monthly.index[0]} to {monthly.index[-1]}, "
                    f"based on {len(monthly)} months of data.",
                    trend=trend,
                    comparison=(
                        f"last month {'+' if pop >= 0 else ''}{pop:.1f}% vs previous month"
                        if pop is not None
                        else None
                    ),
                )

    return cards[:max_kpis]
