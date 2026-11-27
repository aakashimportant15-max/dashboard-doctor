"""Auto-insights: ranked, evidence-backed, cautious wording, significance-aware."""

from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd

from engine import profiler, settings, stats_tests

logger = logging.getLogger(__name__)


def _cfg(key: str, default: Any) -> Any:
    return settings.get(key, default, section="insights")


def _fmt_period(value: Any) -> str:
    """Dates render date-only ('2024-01-07'); never a midnight '00:00:00'."""
    try:
        ts = pd.Timestamp(value)
        return ts.strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return str(value)


def _binary(series: pd.Series) -> bool:
    uniq = series.dropna().unique()
    if len(uniq) != 2:
        return False
    vals = {str(v).strip().lower() for v in uniq}
    return vals <= {
        "yes",
        "no",
        "y",
        "n",
        "true",
        "false",
        "0",
        "1",
        "churned",
        "retained",
        "exited",
        "stayed",
        "left",
    }


def _binary_num(series: pd.Series) -> pd.Series:
    """Vectorized binary -> 1/0 map (NaN treated as 0, matching map() history)."""
    text = series.astype("string").str.strip().str.lower()
    pos = pd.Series(
        text.isin(("yes", "y", "true", "1", "churned", "exited", "left")), index=text.index
    )
    return pos.astype("int64").astype("float64")


def _insight(
    kind: str, text: str, evidence: dict[str, Any], importance: float, significance: str | None
) -> dict[str, Any]:
    return {
        "type": kind,
        "text": text,
        "evidence": evidence,
        "importance": round(float(importance), 3),
        "significance": significance,
    }


def _trend_insights(
    df: pd.DataFrame,
    meta: dict[str, Any],
    measure: str | None,
    chart_cfg: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Trend insight computed on the SAME series the chart displays.

    `chart_cfg` (x/y/agg of the line chart) makes the insight use exactly the
    chart's aggregation and time bins; without it the detected measure over
    the first datetime is used with the same binning. Slope and r therefore
    always agree with the chart's own stats.
    """
    out: list[dict[str, Any]] = []
    if not measure or meta["dataset"]["rows"] < int(_cfg("min_rows", 30)):
        return out
    date_cols = [c for c, i in meta["columns"].items() if i["type"] == "datetime"]
    if not date_cols:
        return out
    dt_col, agg = date_cols[0], "mean"
    if chart_cfg and chart_cfg.get("x"):
        dt_col = str(chart_cfg["x"])
        agg = chart_cfg.get("agg") or "mean"
    try:
        from engine import chart_data

        series = chart_data.display_series(df, dt_col, measure, agg)
    except Exception as exc:  # invalid config: no trend claim rather than a wrong one
        logger.debug("trend series error: %s", exc)
        return out
    if len(series) < 3:
        return out
    x = np.arange(len(series))
    slope, intercept = (float(v) for v in np.polyfit(x, series[measure].to_numpy(float), 1))
    sig_test = stats_tests.correlation(pd.Series(x), pd.Series(series[measure].to_numpy(float)))
    r = float(sig_test.get("pearson_r", 0.0)) if sig_test.get("valid") else 0.0
    min_r = float(_cfg("trend_min_abs_r", 0.30))
    slight_pct = float(_cfg("trend_slight_pct", 5.0))
    weak_r = float(settings.get("corr_weak", 0.10, section="stats"))
    fitted_first = intercept
    fitted_last = slope * (len(series) - 1) + intercept
    first_date = _fmt_period(series[dt_col].iloc[0])
    last_date = _fmt_period(series[dt_col].iloc[-1])
    if not sig_test.get("valid") or abs(r) < min_r:
        weak_note = (
            " (statistically significant but weak)"
            if sig_test.get("valid") and abs(r) >= weak_r
            else ""
        )
        out.append(
            _insight(
                "Trend",
                f"'{measure}' shows no clear trend over {first_date} to "
                f"{last_date} (|r|={abs(r):.2f}, below {min_r:g}){weak_note}.",
                {
                    "column": measure,
                    "x": dt_col,
                    "first_period": first_date,
                    "last_period": last_date,
                    "monthly_slope": round(slope, 2),
                    "r": round(r, 4),
                    "min_abs_r": min_r,
                },
                0.3,
                (
                    f"no clear trend (r={r:.2f}, {stats_tests.format_p_value(sig_test['p_value'])})"
                    if sig_test.get("valid")
                    else "not statistically tested"
                ),
            )
        )
        return out
    denom = abs(fitted_first) or (float(np.abs(series[measure].to_numpy(float)).mean()) or 1.0)
    total_pct = (fitted_last - fitted_first) / denom * 100.0
    if abs(total_pct) < 1:
        return out
    if abs(total_pct) < slight_pct:
        # |r| passes the trend threshold but the change is tiny: say so
        # ('slight decline (2.0%)') instead of a bare 'fell by 2.0%'
        text = (
            f"'{measure}' shows a {'slight increase' if total_pct > 0 else 'slight decline'} "
            f"({abs(total_pct):.1f}%) over {first_date} to {last_date} "
            f"(linear trend, r={r:.2f})."
        )
    else:
        text = (
            f"'{measure}' {'rose' if total_pct > 0 else 'fell'} by "
            f"{abs(total_pct):.1f}% over {first_date} to {last_date} "
            f"(linear trend, r={r:.2f})."
        )
    out.append(
        _insight(
            "Trend",
            text,
            {
                "column": measure,
                "x": dt_col,
                "first_period": first_date,
                "last_period": last_date,
                "pct_change": round(float(total_pct), 1),
                "monthly_slope": round(slope, 2),
                "r": round(r, 4),
            },
            min(1.0, abs(total_pct) / 50),
            (
                f"significant trend ({stats_tests.format_p_value(sig_test['p_value'])})"
                if sig_test.get("p_value", 1) < 0.05
                else "not statistically tested"
            ),
        )
    )
    return out


def _share_insights(df: pd.DataFrame, meta: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    threshold = float(_cfg("top_share_threshold", 0.5))
    min_gap = float(_cfg("share_min_gap", 0.15))
    dominant_min = float(_cfg("share_dominant_min", 0.6))
    for col, info in meta["columns"].items():
        if info["type"] not in ("categorical", "boolean") or info["unique"] < 2:
            continue
        # a 2-value column's majority share is trivial (it is just 1 - the rate);
        # this includes the binary target's majority class
        if info["unique"] == 2:
            continue
        counts = df[col].value_counts()
        if counts.empty or len(counts) < 2:
            continue
        top_share = float(counts.iloc[0] / counts.sum())
        second_share = float(counts.iloc[1] / counts.sum())
        # a near-uniform split (e.g. gender 50.8% vs 49.2%) is not a story
        if top_share < threshold:
            continue
        if top_share < dominant_min and (top_share - second_share) < min_gap:
            continue
        out.append(
            _insight(
                "Share",
                f"'{str(counts.index[0])}' accounts for {top_share * 100:.1f}% of all "
                f"'{col}' values.",
                {
                    "column": col,
                    "top_value": str(counts.index[0]),
                    "top_count": int(counts.iloc[0]),
                    "total_count": int(counts.sum()),
                    "share": round(top_share, 4),
                },
                top_share,
                None,
            )
        )
    return out[:2]


def _gap_insights(
    df: pd.DataFrame, meta: dict[str, Any], target: str | None, measure: str | None
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if meta["dataset"]["rows"] < int(_cfg("min_rows", 30)):
        return out
    cats = [
        c
        for c, i in meta["columns"].items()
        if i["type"] in ("categorical", "boolean") and 2 <= i["unique"] <= 20
    ]
    for cat in cats:
        if target and target in df.columns and _binary(df[target]):
            num = _binary_num(df[target])
            grouped = num.groupby(df[cat], observed=True).mean()
            test = stats_tests.group_difference(df[cat], num)
            kind = "rate"
        elif measure and measure in df.columns:
            num = pd.to_numeric(df[measure], errors="coerce")
            grouped = num.groupby(df[cat], observed=True).mean()
            test = stats_tests.group_difference(df[cat], num)
            kind = "average"
        else:
            continue
        if len(grouped) < 2:
            continue
        top_cat, bottom_cat = grouped.idxmax(), grouped.idxmin()
        top_v, bottom_v = float(grouped.max()), float(grouped.min())
        ratio = top_v / bottom_v if bottom_v else None
        if ratio is None or ratio < float(_cfg("gap_ratio", 1.5)):
            continue
        significance = None
        if test.get("valid"):
            significance = (
                f"{stats_tests.format_p_value(test['p_value'])}, "
                f"{test['effect_name']}={test['effect_size']}"
                if test.get("p_value") is not None
                else None
            )
            p_val = test.get("p_value")
            if p_val is None or p_val >= float(
                settings.get("significance_alpha", 0.05, section="stats")
            ):
                continue  # suppress non-significant gaps
        out.append(
            _insight(
                "Gap",
                f"{top_cat} has a {kind} {ratio:.1f}x higher than {bottom_cat} "
                f"({top_v:.2f} vs {bottom_v:.2f}) for '{cat}'.",
                {
                    "column": cat,
                    "top_group": str(top_cat),
                    "bottom_group": str(bottom_cat),
                    "top_value": round(top_v, 4),
                    "bottom_value": round(bottom_v, 4),
                    "ratio": round(ratio, 2),
                    "metric_kind": kind,
                },
                min(1.0, (ratio - 1) / 5 + 0.3),
                significance or "not statistically tested",
            )
        )
    return out[:3]


def _correlation_insights(
    df: pd.DataFrame, meta: dict[str, Any], measure: str | None
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if meta["dataset"]["rows"] < int(_cfg("min_rows", 30)):
        return out
    numerics = [c for c, i in meta["columns"].items() if i["type"] == "numeric"]
    alpha = float(settings.get("significance_alpha", 0.05, section="stats"))
    for a in numerics:
        for b in numerics:
            if a >= b:
                continue
            corr = stats_tests.correlation(df[a], df[b])
            if not corr.get("valid"):
                continue
            r = corr["pearson_r"]
            if abs(r) < float(settings.get("corr_moderate", 0.3, section="stats")):
                continue
            p_val = corr.get("p_value")
            if p_val is None or p_val >= alpha:
                continue
            out.append(
                _insight(
                    "Correlation",
                    f"'{a}' and '{b}' are associated (r = {r:.2f}); higher '{a}' tends to come "
                    f"with {'higher' if r > 0 else 'lower'} '{b}'. Association, not causation.",
                    {
                        "columns": [a, b],
                        "pearson_r": r,
                        "p_value": corr["pearson_p"],
                        "spearman_rho": corr["spearman_rho"],
                        "n": corr["n"],
                    },
                    min(1.0, abs(r)),
                    stats_tests.format_p_value(corr["pearson_p"]),
                )
            )
    return out[:2]


def _outlier_insights(
    df: pd.DataFrame, meta: dict[str, Any], measure: str | None
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    numerics = (
        [measure]
        if measure and measure in df.columns
        else [c for c, i in meta["columns"].items() if i["type"] == "numeric"]
    )
    k = float(_cfg("outlier_iqr_k", 1.5))
    for col in numerics[:3]:
        values = pd.to_numeric(df[col], errors="coerce").dropna()
        if len(values) < 10:
            continue
        lo, hi = profiler.outlier_bounds(values, k=k)
        if hi != hi:  # NaN bounds
            continue
        outliers = values[values > hi]
        if len(outliers) == 0:
            continue
        out.append(
            _insight(
                "Outlier",
                f"{len(outliers)} of {len(values)} rows in '{col}' exceed the IQR upper bound "
                f"({hi:.2f}); they reach up to {outliers.max():.2f}.",
                {
                    "column": col,
                    "upper_bound": round(float(hi), 4),
                    "outlier_count": int(len(outliers)),
                    "total_count": int(len(values)),
                    "max_value": round(float(outliers.max()), 4),
                },
                min(1.0, len(outliers) / len(values) * 5),
                None,
            )
        )
    return out[:2]


def _insight_columns(insight: dict[str, Any]) -> set[str]:
    """Column names an insight talks about, from its evidence."""
    ev = insight.get("evidence", {})
    cols: set[str] = set()
    for key in ("column", "columns"):
        value = ev.get(key)
        if isinstance(value, str):
            cols.add(value)
        elif isinstance(value, list):
            cols.update(v for v in value if isinstance(v, str))
    return cols


def base_insights(df: pd.DataFrame, meta: dict[str, Any]) -> list[dict[str, Any]]:
    """Share/gap/correlation/outlier candidates, ranked (no trend, no slicing).

    Pure function of (df, meta), so the pipeline can compute it ONCE and let
    each chart's generate_insights reuse it instead of recomputing per chart.
    Order matches the historical generation order (share, gap, correlation,
    outlier) so stable sorts keep identical tie order.
    """
    target = meta.get("likely_target")
    measure = meta.get("likely_measure")
    out: list[dict[str, Any]] = []
    try:
        out.extend(_share_insights(df, meta))
        out.extend(_gap_insights(df, meta, target, measure))
        out.extend(_correlation_insights(df, meta, measure))
        out.extend(_outlier_insights(df, meta, measure))
    except Exception as exc:  # never crash insight generation
        logger.debug("insight generation error: %s", exc)
    return out


def generate_insights(
    df: pd.DataFrame,
    meta: dict[str, Any],
    chart_config: dict[str, Any] | None = None,
    base: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Generate ranked insights. Numbers in text are all derived from `evidence`.

    When `chart_config` (a recommendation dict with x/y) is given, only insights
    about that chart's own columns are returned - each chart shows only its own
    insights, never the global list.

    `base` may carry a pre-computed `base_insights(df, meta)` list to avoid
    recomputing the frame-wide insights for every chart.
    """
    measure = meta.get("likely_measure")
    insights: list[dict[str, Any]] = []
    cfg = None
    if chart_config is not None:
        c = chart_config.get("config") or {}
        if c.get("x"):
            cfg = {"x": c["x"], "y": c.get("y"), "agg": c.get("agg") or "mean"}
    try:
        insights.extend(_trend_insights(df, meta, measure, chart_cfg=cfg))
        insights.extend(base if base is not None else base_insights(df, meta))
    except Exception as exc:  # never crash insight generation
        logger.debug("insight generation error: %s", exc)
    max_n = int(_cfg("max_insights", 8))
    ranked = sorted(insights, key=lambda i: -i["importance"])[:max_n]

    if chart_config is not None:
        chart_cols = {c for c in (chart_config.get("x"), chart_config.get("y")) if c is not None}
        if chart_cols:
            ranked = [i for i in ranked if _insight_columns(i) & chart_cols]
        else:
            ranked = []
        # a Trend insight only belongs to charts whose x IS the datetime
        # column - never to scatter/density charts with a non-time x
        dt_cols = {c for c, i in meta["columns"].items() if i["type"] == "datetime"}
        chart_x = (chart_config.get("config") or {}).get("x") or chart_config.get("x")
        if chart_x not in dt_cols:
            ranked = [i for i in ranked if i["type"] != "Trend"]
    return ranked
