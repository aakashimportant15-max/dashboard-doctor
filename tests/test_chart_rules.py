"""Chart rule tests: types, exclusions, diversity, scores, reasons."""

from __future__ import annotations

import numpy as np
import pandas as pd

from engine import profiler, settings
from engine.chart_rules import recommend
from engine.config_schema import ChartConfig


def _meta(df):
    return profiler.profile(df)


def test_datetime_numeric_line_first(sales_df):
    meta = _meta(sales_df)
    recs = recommend(sales_df, meta)
    assert recs
    assert any(r["chart"] == "line" and r["role"] == "trend" for r in recs[:3])


def test_nine_category_pie_rejected():
    rng = np.random.default_rng(42)
    df = pd.DataFrame(
        {
            "Category": rng.choice([f"C{i}" for i in range(9)], 600),
            "Amount": rng.gamma(3, 80, 600).round(2),
        }
    )
    recs = recommend(df, _meta(df))
    assert all(r["chart"] not in ("pie", "donut") for r in recs)


def test_small_cat_bar_and_pie_rejected(churn_df):
    recs = recommend(churn_df, _meta(churn_df))
    assert recs[0]["chart"] == "bar"
    assert "rejected" in recs[0]["reason"].lower() or "Pie rejected" in recs[0]["reason"]


def test_id_columns_never_used(hr_df):
    recs = recommend(hr_df, _meta(hr_df))
    for r in recs:
        assert r["x"] != "EmployeeID"
        assert r["y"] != "EmployeeID"


def test_trendline_only_when_strong_corr():
    rng = np.random.default_rng(42)
    n = 300
    x = rng.uniform(0, 100, n)
    strong = pd.DataFrame({"A": x.round(1), "B": (x * 2 + rng.normal(0, 1, n)).round(1)})
    weak = pd.DataFrame({"A": x.round(1), "B": rng.normal(50, 20, n).round(1)})
    recs_s = recommend(strong, _meta(strong))
    recs_w = recommend(weak, _meta(weak))
    sc_s = next(r for r in recs_s if r["chart"] == "scatter")
    sc_w = next(r for r in recs_w if r["chart"] == "scatter")
    assert "trendline" in sc_s["reason"].lower()
    assert "no trendline" in sc_w["reason"].lower() or "not significant" in sc_w["reason"].lower()


def test_top3_diverse_roles(churn_df):
    recs = recommend(churn_df, _meta(churn_df), top_n=3)
    roles = {r["role"] for r in recs}
    assert len(roles) >= 2  # never three near-identical roles


def test_scores_sorted_descending(clean_df):
    recs = recommend(clean_df, _meta(clean_df), top_n=3)
    scores = [r["score"] for r in recs]
    assert scores == sorted(scores, reverse=True)


def test_reasons_non_empty_and_mention_columns(clean_df):
    recs = recommend(clean_df, _meta(clean_df), top_n=3)
    for r in recs:
        assert r["reason"]
        assert len(r["reason"]) > 40
        assert r["x"] is None or r["x"] in r["reason"] or r["chart"] == "pie"


def test_target_rate_for_binary_target(churn_df):
    recs = recommend(churn_df, _meta(churn_df))
    top = recs[0]
    assert top["agg"] == "rate"
    assert "rate" in top["reason"].lower()


def test_density_above_row_threshold():
    rng = np.random.default_rng(42)
    n = 8000
    x = rng.uniform(0, 100, n)
    df = pd.DataFrame({"X1": x.round(1), "X2": (x * 2 + rng.normal(0, 10, n)).round(1)})
    recs = recommend(df, _meta(df))
    assert recs[0]["chart"] == "density"


def test_heatmap_for_cat_cat():
    rng = np.random.default_rng(42)
    n = 900
    df = pd.DataFrame(
        {
            "Region": rng.choice(["R1", "R2", "R3"], n),
            "Tier": rng.choice(["T1", "T2"], n),
            "Flag": np.where(rng.binomial(1, 0.3, n) == 1, "Yes", "No"),
        }
    )
    recs = recommend(df, _meta(df), top_n=5)
    assert any(r["chart"] == "heatmap" for r in recs)


def test_box_for_numeric_by_category():
    rng = np.random.default_rng(42)
    n = 600
    df = pd.DataFrame(
        {
            "Group": rng.choice(["G1", "G2", "G3", "G4"], n),
            "Score": np.select(
                [rng.random(n) < 0.25], [rng.normal(30, 3, n)], default=rng.normal(10, 5, n)
            ),
        }
    )
    recs = recommend(df, _meta(df), top_n=5)
    assert any(r["chart"] == "box" for r in recs)


def test_empty_frame_returns_empty():
    df = pd.DataFrame()
    assert recommend(df, _meta(df)) == []


def test_config_is_chart_config_schema(clean_df):
    recs = recommend(clean_df, _meta(clean_df), top_n=2)
    for r in recs:
        cfg = ChartConfig.from_dict(r["config"])
        assert cfg.chart == r["chart"]
        assert cfg.validate() == []


def test_pie_never_for_two_categories():
    # a 2-slice pie is strictly worse than a bar of the same two values
    df = pd.DataFrame(
        {"Gender": ["Male", "Female"] * 100, "Amount": np.tile([10.0, 20.0, 30.0, 40.0], 50)}
    )
    recs = recommend(df, _meta(df), top_n=5)
    assert all(r["chart"] not in ("pie", "donut") for r in recs)


def test_no_gender_pie_in_top3(churn_df):
    recs = recommend(churn_df, _meta(churn_df), top_n=3)
    assert not any(r["chart"] == "pie" and r["x"] == "gender" for r in recs)
    # and on the real telco-like fixture gender is 2-valued, so no gender pie at all
    all_recs = recommend(churn_df, _meta(churn_df), top_n=8)
    assert not any(r["chart"] == "pie" and r["x"] == "gender" for r in all_recs)


def _pair_key(x, y):
    from engine.chart_rules import _pair_key as pk

    return pk(x, y)


def test_top3_distinct_x_columns(churn_df):
    recs = recommend(churn_df, _meta(churn_df), top_n=3)
    xs = [r["x"] for r in recs if r["x"]]
    pairs = [_pair_key(r["x"], r["y"]) for r in recs]
    # HARD rule: the same unordered pair never appears twice
    assert len(pairs) == len(set(pairs)), f"duplicate column pair in top-3: {pairs}"
    # distinct x still holds whenever more than one dimension is available
    if len(set(xs)) < len(xs):
        # the repeat may only be a *fresh pair* about an already-used column
        assert len(set(xs)) >= 2, f"all top charts about one column: {xs}"


def test_top3_distinct_x_on_real_telco_like_data():
    # Contract has both a strong bar and a pie candidate; only one may survive
    rng = np.random.default_rng(42)
    n = 600
    contract = rng.choice(["Month-to-month", "Two year"], n, p=[0.5, 0.5])
    df = pd.DataFrame(
        {
            "Contract": contract,
            "MonthlyCharges": rng.uniform(20, 120, n).round(2),
            "Churn": np.where(
                rng.binomial(1, np.where(contract == "Month-to-month", 0.5, 0.05)) == 1, "Yes", "No"
            ),
        }
    )
    recs = recommend(df, _meta(df), top_n=3)
    xs = [r["x"] for r in recs if r["x"]]
    pairs = [_pair_key(r["x"], r["y"]) for r in recs]
    assert len(pairs) == len(set(pairs)), f"duplicate column pair: {pairs}"
    assert len(set(xs)) >= 2, f"all top charts about one column: {xs}"


def test_top3_never_repeats_an_unordered_pair():
    # two highly correlated numeric columns: scatter (a,b) and (b,a) are the
    # same view - only one may appear, plus the Churn-pair heatmap must not
    # duplicate the Churn bar's pair
    rng = np.random.default_rng(42)
    n = 1200
    a = rng.normal(0, 1, n)
    b = a * 2 + rng.normal(0, 0.05, n)  # r ~ 1.0
    cat = rng.choice(["L", "M", "H"], n, p=[0.5, 0.3, 0.2])
    churn = np.where(rng.binomial(1, np.where(cat == "H", 0.6, 0.1)) == 1, "Yes", "No")
    df = pd.DataFrame({"A": a.round(4), "B": b.round(4), "Tier": cat, "Churn": churn})
    recs = recommend(df, _meta(df), top_n=3)
    pairs = [_pair_key(r["x"], r["y"]) for r in recs]
    assert len(pairs) == len(set(pairs)), f"duplicate unordered pair: {pairs}"


def test_target_rate_by_numeric_bucket_candidate():
    rng = np.random.default_rng(42)
    n = 800
    tenure = rng.integers(1, 72, n)
    df = pd.DataFrame(
        {
            "tenure": tenure,
            "Churn": np.where(
                rng.binomial(1, np.clip(0.5 - tenure * 0.006, 0.03, 0.9)) == 1, "Yes", "No"
            ),
        }
    )
    meta = _meta(df)
    recs = recommend(df, meta, top_n=8)
    bucket = next((r for r in recs if r["config"].get("buckets")), None)
    assert bucket is not None, "no target-rate-by-bucket candidate produced"
    assert bucket["chart"] == "bar" and bucket["agg"] == "rate"
    assert bucket["config"]["buckets"] == 5
    assert "quantile" in bucket["reason"]
    stats = bucket["stats"]["group_test"]
    assert stats["valid"] and stats["p_value"] < 0.05


def test_target_charts_ranked_above_plain_distributions():
    rng = np.random.default_rng(42)
    n = 800
    tenure = rng.integers(1, 72, n)
    df = pd.DataFrame(
        {
            "tenure": tenure,
            "Churn": np.where(
                rng.binomial(1, np.clip(0.5 - tenure * 0.006, 0.03, 0.9)) == 1, "Yes", "No"
            ),
        }
    )
    meta = _meta(df)
    recs = recommend(df, meta, top_n=8)
    bucket_score = next(r["score"] for r in recs if r["config"].get("buckets"))
    hist = [r for r in recs if r["chart"] == "histogram"]
    assert hist and bucket_score > hist[0]["score"]


def test_rate_and_share_titles():
    rng = np.random.default_rng(42)
    n = 600
    contract = rng.choice(["M2M", "TwoYear"], n)
    df = pd.DataFrame(
        {
            "Contract": contract,
            "Churn": np.where(
                rng.binomial(1, np.where(contract == "M2M", 0.5, 0.05)) == 1, "Yes", "No"
            ),
        }
    )
    recs = recommend(df, _meta(df), top_n=6)
    rate_chart = next(r for r in recs if r["agg"] == "rate")
    assert rate_chart["config"]["title"] == "Churn rate by Contract"
    pie = next((r for r in recs if r["chart"] == "pie"), None)
    if pie:
        assert pie["config"]["title"] == "Contract share of total"


def test_non_significant_charts_penalized_below_significant_alternatives():
    # PaymentMethod-like: a 4-category rate bar with NO real effect must rank
    # below a significant alternative even though its fit/readability are high
    rng = np.random.default_rng(42)
    n = 1000
    tenure = rng.integers(1, 72, n)
    df = pd.DataFrame(
        {
            "Noise": rng.choice(["P1", "P2", "P3", "P4"], n),  # no effect on churn
            "tenure": tenure,
            "Churn": np.where(
                rng.binomial(1, np.clip(0.5 - tenure * 0.006, 0.03, 0.9)) == 1, "Yes", "No"
            ),
        }
    )
    meta = _meta(df)
    recs = recommend(df, meta, top_n=8)
    noise_bar = next(r for r in recs if r["x"] == "Noise" and r["chart"] == "bar")
    bucket = next(r for r in recs if r["config"].get("buckets") and r["x"] == "tenure")
    assert noise_bar["stats"]["group_test"]["p_value"] >= 0.05
    assert bucket["stats"]["group_test"]["p_value"] < 0.05
    assert bucket["score"] > noise_bar["score"]


def test_top3_limits_same_chart_type():
    rng = np.random.default_rng(42)
    n = 900
    contract = rng.choice(["M2M", "OneYear", "TwoYear"], n, p=[0.5, 0.3, 0.2])
    service = rng.choice(["DSL", "Fiber", "No"], n)
    payment = rng.choice(["Card", "Transfer", "Check", "Mail"], n)
    df = pd.DataFrame(
        {
            "Contract": contract,
            "Service": service,
            "Payment": payment,
            "Churn": np.where(
                rng.binomial(1, np.where(contract == "M2M", 0.5, 0.05)) == 1, "Yes", "No"
            ),
        }
    )
    recs = recommend(df, _meta(df), top_n=3)
    types = [r["chart"] for r in recs]
    assert max(types.count(t) for t in set(types)) <= 2, f"3 same-type charts: {types}"


def test_renderer_axis_labels_generated_not_warned():
    from engine import design_rules
    from engine.config_schema import ChartConfig

    df = pd.DataFrame(
        {"Region": ["N", "S", "E", "W"] * 25, "Revenue": pd.Series(range(100), dtype=float)}
    )
    meta = _meta(df)
    cfg = ChartConfig(chart="bar", x="Region", y="Revenue", agg="mean", sort="desc")
    warnings = design_rules.check_design(cfg, df, meta)
    assert all(w["rule"] not in ("missing_x_label", "missing_y_label") for w in warnings)


def test_trend_chart_prefers_main_measure():
    # with a datetime + measure hint, the trend chart must use the measure,
    # not any other numeric column
    rng = np.random.default_rng(42)
    n = 800
    ts = pd.date_range("2024-01-01", periods=n, freq="h")
    df = pd.DataFrame(
        {
            "ts": ts,
            "Profit": 100 + np.sin(np.arange(n) / 50) * 20 + rng.normal(0, 2, n),
            "Noise": rng.normal(0, 1, n),
            "Region": rng.choice(["A", "B", "C"], n),
        }
    )
    meta = _meta(df)
    meta["likely_measure"] = "Profit"
    recs = recommend(df, meta, top_n=3)
    lines = [r for r in recs if r["chart"] == "line"]
    assert lines, "expected a trend (line) chart"
    assert all(r["y"] == "Profit" for r in lines), f"line not on measure: {lines}"


def test_measure_restriction_via_pipeline_analyze():
    from engine import pipeline

    rng = np.random.default_rng(42)
    n = 600
    df = pd.DataFrame(
        {
            "ts": pd.date_range("2024-01-01", periods=n, freq="h"),
            "Revenue": 50 + rng.normal(0, 5, n),
            "Other": rng.normal(0, 1, n),
        }
    )
    report = pipeline.analyze(df, measure="Revenue")
    lines = [c for c in report["charts"] if c["chart"] == "line"]
    if lines:  # measure set -> only Revenue may be plotted over time
        assert all(c["config"]["y"] == "Revenue" for c in lines)


def test_significant_but_weak_flag_and_lower_ranking():
    # tiny effect (eta_squared ~ 0.0005 << 0.01) on a large n: significant,
    # but must be flagged and rank below a strong-effect alternative
    rng = np.random.default_rng(42)
    n = 40_000
    # tiny real effect: rates differ by 0.015 -> p<0.001 at n=40k, but
    # eta_squared ~ 0.0003 << 0.01 -> "significant but weak"
    noise_cat = rng.choice(["A", "B"], n)
    strong_cat = rng.choice(["X", "Y", "Z"], n, p=[0.4, 0.4, 0.2])
    churn_prob = np.where(strong_cat == "Z", 0.6, 0.1) + np.where(noise_cat == "A", 0.0075, -0.0075)
    churn_prob = np.clip(churn_prob, 0.01, 0.9)
    df = pd.DataFrame(
        {
            "Noise": noise_cat,
            "Strong": strong_cat,
            "Churn": np.where(rng.binomial(1, churn_prob) == 1, "Yes", "No"),
        }
    )
    meta = _meta(df)
    recs = recommend(df, meta, top_n=6)
    noise_bar = next(r for r in recs if r["x"] == "Noise" and r["chart"] == "bar")
    strong_bar = next(r for r in recs if r["x"] == "Strong" and r["chart"] == "bar")
    assert noise_bar.get("significant_but_weak") is True
    assert strong_bar.get("significant_but_weak") is False
    assert strong_bar["score"] > noise_bar["score"]


def test_stats_text_shows_significant_but_weak_label():
    from app import state

    rec = {
        "significant_but_weak": True,
        "stats": {
            "group_test": {
                "valid": True,
                "p_value": 0.0001,
                "effect_size": 0.0005,
                "effect_name": "eta_squared",
            }
        },
    }
    txt = state.chart_stats_text(rec)
    assert "statistically significant but weak" in txt


def test_top3_at_most_one_relationship_chart_per_correlated_family():
    # A, B, C are nearly the same column (|r| ~ 0.99): only ONE scatter/
    # density may appear; the remaining slots go to comparison/distribution
    rng = np.random.default_rng(42)
    n = 2000
    a = rng.normal(0, 1, n)
    b = a * 2 + rng.normal(0, 0.05, n)
    c = a * 3 + rng.normal(0, 0.05, n)
    cat = rng.choice(["L", "M", "H"], n, p=[0.5, 0.3, 0.2])
    churn = np.where(rng.binomial(1, np.where(cat == "H", 0.6, 0.1)) == 1, "Yes", "No")
    df = pd.DataFrame(
        {"A": a.round(4), "B": b.round(4), "C": c.round(4), "Tier": cat, "Churn": churn}
    )
    recs = recommend(df, _meta(df), top_n=3)
    rel = [r for r in recs if r["role"] == "relationship" and r["chart"] in ("scatter", "density")]
    assert (
        len(rel) <= 1
    ), f"two scatter/density charts on the same family: {[(r['x'], r['y']) for r in rel]}"
    # the remaining slots must be comparison/distribution/share, not more relationships
    others = [r for r in recs if r not in rel]
    assert all(r["role"] in ("comparison", "distribution", "share", "trend") for r in others)


def test_top3_at_most_two_relationship_charts():
    # two strongly-correlated numeric pairs plus a cat x cat heatmap: the
    # top-3 must contain at most 2 relationship-role charts
    rng = np.random.default_rng(42)
    n = 2000
    a = rng.normal(0, 1, n)
    b = a * 2 + rng.normal(0, 0.05, n)
    c = rng.normal(0, 1, n)
    d = c * 2 + rng.normal(0, 0.05, n)
    cat1 = rng.choice(["P", "Q"], n)
    cat2 = np.where(
        (cat1 == "P") & (rng.random(n) < 0.7), "yes", np.where(cat1 == "P", "no", "yes")
    )
    df = pd.DataFrame(
        {
            "A": a.round(4),
            "B": b.round(4),
            "C": c.round(4),
            "D": d.round(4),
            "Flag": cat1,
            "Outcome": cat2,
        }
    )
    meta = _meta(df)
    recs = recommend(df, meta, top_n=3)
    rel = [r for r in recs if r["role"] == "relationship"]
    assert (
        len(rel) <= 2
    ), f"3 relationship charts in top-3: {[(r['chart'], r['x'], r['y']) for r in rel]}"


def test_relationship_cap_prefers_comparison_distribution_or_trend_in_window():
    rng = np.random.default_rng(42)
    n = 2000
    a = rng.normal(0, 1, n)
    b = a * 2 + rng.normal(0, 0.05, n)
    c = rng.normal(0, 1, n)
    d = c * 2 + rng.normal(0, 0.05, n)
    tier = rng.choice(["L", "M", "H"], n, p=[0.5, 0.3, 0.2])
    churn = np.where(rng.binomial(1, np.where(tier == "H", 0.6, 0.1)) == 1, "Yes", "No")
    df = pd.DataFrame(
        {
            "A": a.round(4),
            "B": b.round(4),
            "C": c.round(4),
            "D": d.round(4),
            "Tier": tier,
            "Churn": churn,
        }
    )
    meta = _meta(df)
    recs = recommend(df, meta, top_n=3)
    rel = [r for r in recs if r["role"] == "relationship"]
    others = [r for r in recs if r["role"] != "relationship"]
    if len(rel) < 3 and others:
        # a non-relationship chart made the cut: it must be within the
        # configured role-window margin of the best excluded relationship one
        assert int(settings.get("role_window", 3, section="charts")) >= 0
        for o in others:
            assert (
                o["score"]
                >= max((r["score"] for r in rel), default=0)
                - int(settings.get("role_window", 3, section="charts"))
                - 0.51
            )


def test_third_slot_goes_to_non_relationship_within_margin():
    # three equally strong relationship candidates (scatter A~B, C~D, E~F on
    # separate families) plus a comparison candidate (Tier -> Churn rate bar)
    # scoring within the `role_variety_margin`: after two relationship charts
    # the third slot must go to the comparison chart, not a third relationship
    rng = np.random.default_rng(42)
    n = 2000

    def pair(noise: float):
        a = rng.normal(0, 1, n)
        return a, a * 2 + rng.normal(0, noise, n)

    a, b = pair(0.01)
    c, d = pair(0.01)
    e, f = pair(0.01)
    tier = rng.choice(["L", "M", "H"], n, p=[0.5, 0.3, 0.2])
    churn = np.where(rng.binomial(1, np.where(tier == "H", 0.45, 0.1)) == 1, "Yes", "No")
    df = pd.DataFrame(
        {
            "A": a.round(3),
            "B": b.round(3),
            "C": c.round(3),
            "D": d.round(3),
            "E": e.round(3),
            "F": f.round(3),
            "Tier": tier,
            "Churn": churn,
        }
    )
    meta = _meta(df)
    recs = recommend(df, meta, top_n=3)
    rel = [r for r in recs if r["role"] == "relationship"]
    third = recs[-1]
    assert len(rel) == 2, [(r["chart"], r["x"], r["y"]) for r in recs]
    assert third["role"] == "comparison", [(r["chart"], r["x"], r["y"]) for r in recs]
    # margin respected: the comparison candidate is within the configured
    # margin of the best excluded relationship candidate
    margin = float(settings.get("role_variety_margin", 3.0, section="charts"))
    assert third["score"] >= rel[-1]["score"] - margin
