"""Chart recommendation rules: candidates scored by data fit, readability, insight value."""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd

from engine import chart_data, settings, stats_tests
from engine.config_schema import ChartConfig, config_from_recommendation

logger = logging.getLogger(__name__)


def _cfg(key: str, default: Any) -> Any:
    return settings.get(key, default, section="charts")


def _usable_columns(meta: dict[str, Any], kinds: tuple[str, ...]) -> list[str]:
    """Columns of the given profile types, excluding unusable axes."""
    return [c for c, i in meta["columns"].items() if i["type"] in kinds]


def _binary(series: pd.Series) -> bool:
    uniq = series.dropna().unique()
    if len(uniq) != 2:
        return False
    vals = {str(v).strip().lower() for v in uniq}
    return (
        vals
        in (
            {"yes", "no"},
            {"y", "n"},
            {"true", "false"},
            {"0", "1"},
            {"churned", "retained"},
            {"male", "female"},
        )
        or all(str(v).strip() in ("0", "1") for v in uniq)
        or all(
            isinstance(v, (int, float, bool)) and not isinstance(v, bool) and v in (0, 1)
            for v in uniq
        )
    )


def _target_rate(df: pd.DataFrame, cat: str, target: str) -> pd.Series | None:
    """Mean of 1/0 or boolean target per category, if target is binary."""
    t = df[target]
    if _binary(t):
        num = pd.to_numeric(t.map({True: 1, False: 0}).fillna(t), errors="coerce")
        if num.isna().all():
            mapping = {
                uniq: (1 if str(uniq).strip().lower() in ("yes", "1", "true", "churned") else 0)
                for uniq in t.dropna().unique()
            }
            num = t.map(mapping)
        grouped = num.groupby(df[cat], observed=True).mean()
        return grouped
    return None


def _significant(info: dict[str, Any]) -> bool:
    return (
        bool(info.get("valid"))
        and info.get("p_value") is not None
        and info.get("p_value", 1.0)
        < float(settings.get("significance_alpha", 0.05, section="stats"))
    )


def _score_candidate(data_fit: float, readability: float, insight_value: float) -> float:
    w_fit = float(_cfg("w_data_fit", 0.5))
    w_read = float(_cfg("w_readability", 0.3))
    w_ins = float(_cfg("w_insight_value", 0.2))
    return round(100 * (w_fit * data_fit + w_read * readability + w_ins * insight_value), 2)


def _stats_for(df: pd.DataFrame, x: str | None, y: str | None, agg: str | None) -> dict[str, Any]:
    """Attach statistical support when a test applies to the x/y pair."""
    out: dict[str, Any] = {}
    if x is None or y is None or x not in df.columns or y not in df.columns:
        return out
    x_info = df[x]
    y_info = df[y]
    max_groups = int(settings.get("max_groups", 25, section="stats"))
    if x_info.nunique() > max_groups:
        return out  # skip tests for very high-cardinality axes
    if _binary(y_info):
        y_num = _binary_num(y_info)
        test = stats_tests.group_difference(x_info, y_num)
        out["group_test"] = test
    elif pd.api.types.is_numeric_dtype(y_info):
        if pd.api.types.is_numeric_dtype(x_info):
            out["correlation"] = stats_tests.correlation(x_info, y_info)
        else:
            out["group_test"] = stats_tests.group_difference(x_info, y_info)
    elif x_info.nunique() <= 20 and y_info.nunique() <= 20:
        out["group_test"] = stats_tests.chi_square_independence(x_info, y_info)
    return out


def _binary_num(series: pd.Series) -> pd.Series:
    """Map a binary Yes/No/1/0/True/False column to 1/0 numeric (vectorized)."""
    uniq = {str(v).strip().lower() for v in series.dropna().unique()}
    pos = {"yes", "y", "true", "1", "churned", "exited", "left"}
    if uniq <= pos | {"no", "n", "false", "0", "retained", "stayed"}:
        text = series.astype("string").str.strip().str.lower()
        # matches the historical map() behaviour: NaN -> 0 (non-churn side)
        return text.isin(pos).astype("int64").astype("float64")
    return pd.to_numeric(series, errors="coerce")


def _insight_value_from_stats(stats: dict[str, Any]) -> float:
    """0..1; heavy penalty for non-significant relationships."""
    alpha = float(settings.get("significance_alpha", 0.05, section="stats"))
    penalty = float(_cfg("non_significant_penalty", 0.5))
    test = stats.get("group_test") or stats.get("correlation")
    if not test or not test.get("valid"):
        return 0.3  # neutral when no test applies
    p = test.get("p_value")
    effect = test.get("effect_size") or 0.0
    base = min(1.0, effect / 0.5)
    if p is None or p >= alpha:
        return base * penalty
    return base


def _readability(
    n_x: int | None = None, n_y: int | None = None, rows: int = 0, chart: str = ""
) -> float:
    """Crude 0..1 readability."""
    score = 1.0
    if n_x and n_x > 12:
        score -= 0.2
    if n_x and n_x > 25:
        score -= 0.3
    if chart == "scatter" and rows > int(_cfg("density_row_threshold", 5000)):
        score -= 0.3
    return max(0.1, min(1.0, score))


def _is_weak_effect(test: dict[str, Any]) -> bool:
    """Significant test but tiny effect: |r| or eta_squared below the weak thresholds."""
    effect = test.get("effect_size")
    name = test.get("effect_name")
    if effect is None:
        return False
    if name == "cramers_v":
        threshold = float(settings.get("cramer_v_weak", 0.10, section="stats"))
    elif name in ("eta_squared", "epsilon_squared"):
        threshold = float(settings.get("eta_sq_weak", 0.01, section="stats"))
    else:  # abs_pearson_r
        threshold = float(settings.get("corr_weak", 0.10, section="stats"))
    return float(effect) < threshold


def _corr_family_ok(cand: dict[str, Any], chosen: list[dict[str, Any]], df: pd.DataFrame) -> bool:
    """True unless cand is a relationship chart duplicating a chosen one's story.

    For scatter/density candidates: if any column of the candidate pair is
    strongly correlated (|r| >= corr_family_threshold) with a column of an
    already-chosen relationship chart AND the candidate's own |r| is not
    meaningfully stronger (gain < corr_meaningful_gap), it is the same story.
    """
    if cand["role"] != "relationship" or cand["chart"] not in ("scatter", "density"):
        return True
    cand_r = _cand_abs_r(cand)
    for other in chosen:
        if other["role"] != "relationship" or other["chart"] not in ("scatter", "density"):
            continue
        other_cols = {c for c in (other["x"], other["y"]) if c is not None}
        cand_cols = {c for c in (cand["x"], cand["y"]) if c is not None}
        related = False
        for a in cand_cols & set(df.columns):
            for b in other_cols & set(df.columns):
                if a == b:
                    related = True
                    break
                corr = stats_tests.correlation(df[a], df[b])
                if corr.get("valid") and abs(corr["pearson_r"]) >= float(
                    _cfg("corr_family_threshold", 0.90)
                ):
                    related = True
                    break
            if related:
                break
        if related:
            gap = float(_cfg("corr_meaningful_gap", 0.15))
            if cand_r - _cand_abs_r(other) < gap:
                return False
    return True


def _cand_abs_r(cand: dict[str, Any]) -> float:
    corr = (cand.get("stats") or {}).get("correlation") or {}
    return abs(float(corr.get("pearson_r", 0.0))) if corr.get("valid") else 0.0


def _pair_key(x: str | None, y: str | None) -> tuple:
    """Unordered key for a column pair: (a, b) and (b, a) are the same view."""
    if x is None or y is None:
        return (x, y)
    return (x, y) if str(x) <= str(y) else (y, x)


def recommend(
    df: pd.DataFrame,
    meta: dict[str, Any],
    top_n: int = 3,
    target: str | None = None,
    measure: str | None = None,
) -> list[dict[str, Any]]:
    """Return up to top_n diverse chart recommendations with reasons and stats."""
    target = target or meta.get("likely_target")
    measure = measure or meta.get("likely_measure")
    cols = meta["columns"]
    datetimes = _usable_columns(meta, ("datetime",))
    categoricals = _usable_columns(meta, ("categorical", "boolean"))
    numerics = _usable_columns(meta, ("numeric",))
    text_like = [c for c, i in cols.items() if i["type"] in ("id", "text", "empty", "constant")]
    candidates: list[dict[str, Any]] = []

    def add(
        chart: str,
        x: str | None,
        y: str | None,
        agg: str | None,
        role: str,
        data_fit: float,
        readability: float,
        insight: float,
        reason: str,
        rejected: list[str],
        config: ChartConfig,
        stats: dict[str, Any] | None = None,
    ):
        if y is not None and y in text_like:
            return
        if x is not None and x in text_like:
            return
        score = _score_candidate(data_fit, readability, insight)
        # a chart whose own group/correlation test is NOT significant must not
        # outrank significant alternatives: multiply the whole score down
        test = (stats or {}).get("group_test") or (stats or {}).get("correlation")
        alpha = float(settings.get("significance_alpha", 0.05, section="stats"))
        significant_but_weak = False
        if (
            test
            and test.get("valid")
            and test.get("p_value") is not None
            and test["p_value"] >= alpha
        ):
            score = round(score * float(_cfg("non_significant_score_factor", 0.9)), 2)
        elif (
            test
            and test.get("valid")
            and test.get("effect_size") is not None
            and _is_weak_effect(test)
        ):
            # n is huge: p<0.001 alone proves nothing - a weak effect size
            # (|r| or eta_squared below the weak thresholds in rules.yaml)
            # ranks the chart lower and gets an honest label
            significant_but_weak = True
            score = round(score * float(_cfg("weak_effect_score_factor", 0.92)), 2)
        candidates.append(
            {
                "chart": chart,
                "x": x,
                "y": y,
                "agg": agg,
                "role": role,
                "score": score,
                "reason": reason,
                "rejected_alternatives": rejected,
                "stats": stats or {},
                "config": config,
                "significant_but_weak": significant_but_weak,
            }
        )

    # datetime + numeric -> line
    for dt in datetimes:
        # prefer the main measure (user-chosen or detected) for the trend chart;
        # other numerics only get a line when no measure exists
        line_numerics = [num for num in numerics if num == measure] if measure else list(numerics)
        for num in line_numerics:
            if num == dt:
                continue
            # stats come from the SAME series the chart displays (per-x
            # aggregation + the renderer's time bins), so the trend insight
            # and the chart's stats can never disagree
            try:
                series = chart_data.display_series(df, dt, num, "mean")
                if len(series) > 3:
                    corr = stats_tests.correlation(
                        pd.Series(range(len(series))), series[num].reset_index(drop=True)
                    )
                else:
                    corr = {"valid": False}
            except Exception:
                corr = {"valid": False}
            stats = {"correlation": corr}
            add(
                "line",
                dt,
                num,
                "mean",
                "trend",
                0.9,
                0.9,
                _insight_value_from_stats(stats),
                f"Line chart: '{dt}' is a datetime with {cols[dt].get('span_days', '?')} days of data "
                f"and '{num}' is numeric, so a line shows the trend over time clearly.",
                ["scatter rejected: time order matters more than point clouds"],
                ChartConfig(
                    chart="line",
                    x=dt,
                    y=num,
                    agg="mean",
                    title=_title(num, dt, kind="trend"),
                    y_axis_zero=False,
                ),
                stats,
            )

    # categorical + numeric -> sorted bar / horizontal bar / top-N+others
    # (the measure-across-target-groups variant needs a real sample)
    bar_min_rows = int(settings.get("min_rows", 30, section="insights"))
    for cat in categoricals:
        n_unique = cols[cat]["unique"]
        if target and cat == target:
            # never group the target by itself - but when a numeric measure
            # exists and there is a real sample, a bar comparing the measure
            # across the target's groups is a valid comparison view
            # (e.g. mean Score by Control/Treatment)
            if not measure or len(df) < bar_min_rows:
                continue
            y_name, agg_kind = measure, "mean"
        elif target and _binary(df[target]):
            y_name, agg_kind = target, "rate"
        elif measure:
            y_name, agg_kind = measure, "mean"
        else:
            continue
        stats = _stats_for(df, cat, y_name, agg_kind)
        insight = _insight_value_from_stats(stats)
        title = f"{y_name} rate by {cat}" if agg_kind == "rate" else _title(y_name, cat)
        if n_unique <= int(_cfg("small_cat_max", 7)):
            add(
                "bar",
                cat,
                y_name,
                agg_kind,
                "comparison",
                0.9,
                0.9,
                insight,
                f"Bar chart: '{cat}' has {n_unique} categories and '{y_name}' is "
                f"{'a binary target shown as a rate' if agg_kind == 'rate' else 'numeric'}, "
                f"so a sorted bar compares groups clearly. "
                f"Pie rejected: values are not parts of a whole.",
                ["pie rejected: not parts of a whole"],
                ChartConfig(
                    chart="bar",
                    x=cat,
                    y=y_name,
                    agg=agg_kind,
                    sort="desc",
                    title=title,
                    y_axis_zero=(agg_kind != "rate"),
                ),
                stats,
            )
        elif n_unique <= int(_cfg("med_cat_max", 20)):
            add(
                "horizontal_bar",
                cat,
                y_name,
                agg_kind,
                "comparison",
                0.85,
                0.8,
                insight,
                f"Horizontal bar: '{cat}' has {n_unique} categories, too many for a vertical "
                f"bar without rotated labels, so a horizontal bar sorted by '{y_name}' reads best.",
                ["vertical bar rejected: category labels would be cramped"],
                ChartConfig(
                    chart="horizontal_bar",
                    x=cat,
                    y=y_name,
                    agg=agg_kind,
                    sort="desc",
                    title=title,
                    y_axis_zero=(agg_kind != "rate"),
                ),
                stats,
            )
        else:
            tn = int(_cfg("top_n_others", 10))
            top_cats = df[cat].value_counts().head(tn).index
            sub = df[df[cat].isin(top_cats)]
            stats = _stats_for(sub, cat, y_name, agg_kind)
            insight = _insight_value_from_stats(stats)
            add(
                "horizontal_bar",
                cat,
                y_name,
                agg_kind,
                "comparison",
                0.8,
                0.7,
                insight,
                f"Horizontal bar with top {tn} + Others: '{cat}' has {n_unique} categories; "
                f"showing all would be unreadable, so only the top {tn} are shown. "
                f"Statistics computed on the top {tn} categories.",
                ["full bar rejected: too many categories"],
                ChartConfig(
                    chart="horizontal_bar",
                    x=cat,
                    y=y_name,
                    agg=agg_kind,
                    sort="desc",
                    top_n=tn,
                    title=title,
                    y_axis_zero=(agg_kind != "rate"),
                ),
                stats,
            )

    # binary target by numeric buckets (quantile bins) -> target-rate bar
    if target and _binary(df[target]) and target in df.columns:
        n_buckets = int(_cfg("target_rate_buckets", 5))
        for num in numerics:
            if cols[num]["unique"] < 10:
                continue
            try:
                bucketed = pd.qcut(
                    pd.to_numeric(df[num], errors="coerce"), q=n_buckets, duplicates="drop"
                )
            except (ValueError, TypeError):
                continue
            if bucketed.nunique() < 2:
                continue
            stats = _stats_for(df.assign(**{num: bucketed}), num, target, "rate")
            insight = _insight_value_from_stats(stats)
            add(
                "bar",
                num,
                target,
                "rate",
                "comparison",
                0.85,
                0.75,
                insight,
                f"Bar chart: '{num}' bucketed into {bucketed.nunique()} quantile bins (Q1-Q{bucketed.nunique()}) "
                f"shows how the '{target}' rate changes across '{num}' - a target-rate view "
                f"that a plain distribution of '{num}' would hide.",
                ["histogram rejected: a distribution alone misses the target relationship"],
                ChartConfig(
                    chart="bar",
                    x=num,
                    y=target,
                    agg="rate",
                    sort="desc",
                    buckets=n_buckets,
                    title=f"{target} rate by {num} bucket",
                    y_axis_zero=False,
                ),
                stats,
            )

    # share-of-total pie allowed when few categories (but >= pie_min_categories:
    # a 2-slice pie is never better than a bar of the same two values)
    pie_min = int(_cfg("pie_min_categories", 3))
    for cat in categoricals:
        n_unique = cols[cat]["unique"]
        if pie_min <= n_unique <= int(_cfg("pie_max_categories", 5)):
            counts = df[cat].value_counts()
            top_share = counts.iloc[0] / counts.sum() if len(counts) else 0
            # a near-uniform split carries no share story - only a dominant
            # (or clearly separated) top category earns full pie insight
            pie_insight = float(_cfg("pie_insight", 0.4))
            second_share = counts.iloc[1] / counts.sum() if len(counts) > 1 else 0.0
            dominant_min = float(settings.get("share_dominant_min", 0.6, section="insights"))
            gap_min = float(settings.get("share_min_gap", 0.15, section="insights"))
            if top_share < dominant_min and (top_share - second_share) < gap_min:
                pie_insight = float(_cfg("pie_insight_weak", 0.2))
            stats = {"top_share": round(float(top_share), 4)}
            add(
                "pie",
                cat,
                None,
                "count",
                "share",
                float(_cfg("pie_data_fit", 0.7)),
                float(_cfg("pie_readability", 0.8)),
                pie_insight,
                f"Pie chart: '{cat}' has only {n_unique} categories and the top one covers "
                f"{round(top_share * 100)}% of rows, so share-of-total is meaningful. "
                f"Bar preferred when comparing exact values.",
                ["bar is preferred for exact comparison"],
                ChartConfig(chart="pie", x=cat, title=_title(None, cat, kind="share")),
                stats,
            )

    # lone categorical with no numeric measure and no target: a frequency
    # count bar is the natural view (no aggregation possible otherwise).
    # Needs a real sample first - tiny frames carry no confident story.
    min_rows = int(settings.get("min_rows", 30, section="insights"))
    if not numerics and not target and len(df) >= min_rows:
        for cat in categoricals:
            n_unique = cols[cat]["unique"]
            if 2 <= n_unique <= int(_cfg("small_cat_max", 7)):
                add(
                    "bar",
                    cat,
                    None,
                    "count",
                    "comparison",
                    0.9,
                    0.9,
                    0.3,
                    f"Bar chart: '{cat}' is the only categorical view available "
                    f"({n_unique} categories), so its frequency counts compare cleanly.",
                    ["no numeric measure to aggregate"],
                    ChartConfig(chart="bar", x=cat, title=f"Count of rows by {cat}"),
                    {},
                )

    # single numeric -> histogram (+box); when several numerics exist the
    # histogram tells a weaker story than their pairwise views; with a binary
    # target, rate comparisons beat a plain distribution
    single_numeric = len(numerics) == 1
    hist_fit = (
        float(_cfg("hist_fit_single", 0.7))
        if single_numeric
        else float(_cfg("hist_fit_multi", 0.5))
    )
    if target and _binary(df[target]):
        hist_fit = min(hist_fit, 0.5)
    for num in numerics:
        if cols[num]["unique"] < 5:
            continue
        add(
            "histogram",
            num,
            None,
            "count",
            "distribution",
            hist_fit,
            0.8,
            0.3,
            f"Histogram: '{num}' is the numeric measure with no natural grouping column "
            f"chosen for a comparison, so its distribution is the primary story.",
            ["box rejected: histogram shows shape better for a single variable"],
            ChartConfig(
                chart="histogram",
                x=num,
                y=None,
                agg="count",
                title=_title(None, num),
            ),
        )

    # numeric + numeric -> scatter (+trendline if |r|>threshold)
    corr_threshold = float(_cfg("trendline_corr", 0.5))
    for num_a in numerics:
        for num_b in numerics:
            if num_a == num_b:
                continue
            corr = stats_tests.correlation(df[num_a], df[num_b])
            stats = {"correlation": corr}
            insight = _insight_value_from_stats({"correlation": corr})
            rows = len(df)
            if rows > int(_cfg("density_row_threshold", 5000)):
                chart, fit, readability = "density", 0.75, 0.7
                reason_tail = (
                    f"{rows} rows are too many for a readable scatter, "
                    f"so a density view is used"
                )
                rejected = ["scatter rejected: overplotting at this row count"]
            else:
                chart, fit, readability = "scatter", 0.75, 0.8
                reason_tail = f"'{num_a}' and '{num_b}' are both numeric"
                rejected = []
            if corr.get("valid") and abs(corr["pearson_r"]) > corr_threshold:
                reason = (
                    f"Scatter: {reason_tail}. Trendline added because "
                    f"|r| = {abs(corr['pearson_r']):.2f} > {corr_threshold}."
                )
                rejected.append("plain scatter upgraded with trendline")
                wants_trendline = True
            else:
                reason = (
                    f"Scatter: {reason_tail}. No trendline: "
                    f"correlation is weak or not significant."
                )
                if corr.get("valid"):
                    reason += f" |r| = {abs(corr['pearson_r']):.2f}."
                wants_trendline = False
            add(
                chart,
                num_a,
                num_b,
                None,
                "relationship",
                fit,
                readability,
                insight,
                reason,
                rejected,
                ChartConfig(
                    chart=chart,
                    x=num_a,
                    y=num_b,
                    agg=None,
                    title=_title(num_b, num_a, kind="scatter"),
                    y_axis_zero=False,
                    trendline=bool(wants_trendline),
                ),
                stats,
            )

    # categorical + categorical -> heatmap
    for cat_a in categoricals:
        for cat_b in categoricals:
            if cat_a == cat_b:
                continue
            if cols[cat_a]["unique"] * cols[cat_b]["unique"] > 400:
                continue
            if target and _binary(df[target]):
                stats = _stats_for(df, cat_a, target, "rate")
            else:
                stats = {"group_test": stats_tests.chi_square_independence(df[cat_a], df[cat_b])}
            insight = _insight_value_from_stats(stats)
            add(
                "heatmap",
                cat_a,
                cat_b,
                "count",
                "relationship",
                0.7,
                0.6,
                insight,
                f"Heatmap: '{cat_a}' ({cols[cat_a]['unique']} categories) crossed with "
                f"'{cat_b}' ({cols[cat_b]['unique']} categories) shows interaction patterns.",
                ["stacked bar rejected: too many segments for a readable stack"],
                ChartConfig(
                    chart="heatmap",
                    x=cat_a,
                    y=cat_b,
                    agg="count",
                    title=_title(cat_b, cat_a, kind="heatmap"),
                ),
                stats,
            )

    # numeric by category distribution -> box
    for cat in categoricals:
        if cols[cat]["unique"] < 3 or cols[cat]["unique"] > int(_cfg("med_cat_max", 20)):
            continue
        for num in numerics:
            if measure and num != measure and target and _binary(df[target]):
                stats = _stats_for(df, cat, target, "rate")
            else:
                stats = _stats_for(df, cat, num, "mean")
            insight = _insight_value_from_stats(stats)
            add(
                "box",
                cat,
                num,
                None,
                "distribution",
                0.6,
                0.7,
                insight,
                f"Box plot: distribution of '{num}' across {cols[cat]['unique']} groups of "
                f"'{cat}' reveals spread and outliers per group.",
                ["bar rejected: spread within groups matters more than the mean"],
                ChartConfig(
                    chart="box",
                    x=cat,
                    y=num,
                    agg=None,
                    title=_title(num, cat, kind="box"),
                    y_axis_zero=False,
                ),
                stats,
            )

    # diversity: no two top charts may share the same x column, or the same
    # UNORDERED column pair ((x,y) and (y,x) count as one view) when an
    # alternative exists; role diversity is kept as a tie-breaker inside a
    # small score window.
    ranked = sorted(candidates, key=lambda c: -c["score"])
    if not ranked:
        return []
    chosen: list[dict[str, Any]] = [ranked[0]]
    used_x: set[str] = {c["x"] for c in chosen if c["x"]}
    used_pairs: set[tuple] = {_pair_key(c["x"], c["y"]) for c in chosen}

    while len(chosen) < top_n:
        pool = [c for c in ranked if c not in chosen]
        if not pool:
            break
        cap = int(_cfg("max_same_type", 2))

        def type_ok(c: dict[str, Any], cap: int = cap) -> bool:
            return sum(1 for x in chosen if x["chart"] == c["chart"]) < cap

        # hard constraint 1: distinct x column (and pair) when an alternative exists
        fresh_x = [
            c
            for c in pool
            if (c["x"] is None or c["x"] not in used_x)
            and _pair_key(c["x"], c["y"]) not in used_pairs
        ]
        # hard constraint 2: at most `max_same_type` charts of the same type
        fresh = [c for c in fresh_x if type_ok(c)] or fresh_x
        if not fresh:
            fresh = [c for c in fresh_x if type_ok(c)]
        if not fresh:
            fresh = [c for c in pool if _pair_key(c["x"], c["y"]) not in used_pairs]
        if not fresh:
            fresh = pool
        # hard constraint 3: relationship charts on strongly-correlated columns
        # tell the same story - keep at most one unless the new |r| differs
        # meaningfully from the one already chosen (comparison/distribution
        # charts are unaffected)
        family_ok = [c for c in fresh if _corr_family_ok(c, chosen, df)]
        if family_ok:
            fresh = family_ok
        best = fresh[0]
        # variety rule: once two relationship charts (density/scatter) are
        # already selected, give the remaining slot to the best
        # comparison/distribution/trend candidate when it scores within
        # `role_variety_margin` of the current best
        rel_count = sum(1 for x in chosen if x["role"] == "relationship")
        if rel_count >= 2:
            margin = float(_cfg("role_variety_margin", 3.0))
            nonrel = [c for c in fresh if c["role"] in ("comparison", "distribution", "trend")]
            if nonrel and nonrel[0]["score"] >= best["score"] - margin:
                best = nonrel[0]
        # within a small score window, prefer an unused role - trend,
        # distribution and relationship charts beat another share view on a tie
        window = [c for c in fresh if c["score"] >= best["score"] - 3]
        unused_role = [c for c in window if c["role"] not in {x["role"] for x in chosen}]
        pick = next(
            (c for c in unused_role if c["role"] in ("trend", "distribution", "relationship")),
            unused_role[0] if unused_role else best,
        )
        chosen.append(pick)
        if pick["x"]:
            used_x.add(pick["x"])
        used_pairs.add(_pair_key(pick["x"], pick["y"]))

    chosen = sorted(chosen, key=lambda c: -c["score"])[:top_n]

    results = []
    for rank, cand in enumerate(chosen, 1):
        results.append(config_from_recommendation(cand, rank))
    return results


def _title(y: str | None, x: str | None, kind: str = "") -> str:
    if kind == "share":
        return f"{x} share of total"
    if kind == "rate":
        return f"{y} rate by {x}"
    if y is None:
        return f"Distribution of {x}" if x else "Overview"
    return f"{y} by {x}"


def role_of(cand: dict[str, Any]) -> str:
    return cand.get("role", "comparison")
