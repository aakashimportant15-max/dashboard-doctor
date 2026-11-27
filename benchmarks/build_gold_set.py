"""Build the chart gold set: >= 30 synthetic (dataset spec -> expected best chart) cases.

seed=42 everywhere. Each case builds a small synthetic dataframe; run_benchmark.py
then checks whether recommend() picks the expected chart as #1 and inside top-3.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SEED = 42


def _dates(n: int, start: str = "2024-01-01") -> pd.Series:
    return pd.date_range(start, periods=n, freq="D")


def _build_frames() -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(SEED)
    cases: dict[str, pd.DataFrame] = {}

    # --- time series ------------------------------------------------------
    dates = _dates(365)
    values = 100 + np.arange(365) * 0.5 + rng.normal(0, 5, 365)
    cases["ts_line"] = pd.DataFrame(
        {"Date": dates.strftime("%Y-%m-%d"), "Revenue": values.round(2)}
    )

    dates2 = _dates(200)
    cases["ts_line_multi"] = pd.DataFrame(
        {
            "Date": dates2.strftime("%Y-%m-%d"),
            "Units": (50 + np.arange(200) * 0.2 + rng.normal(0, 3, 200)).round(1),
            "Revenue": (500 + np.arange(200) * 1.1 + rng.normal(0, 15, 200)).round(2),
        }
    )

    dates_w = _dates(120)
    cases["weekly_visits_line"] = pd.DataFrame(
        {
            "Day": dates_w.strftime("%Y-%m-%d"),
            "Visits": (80 + np.arange(120) * 0.4 + rng.normal(0, 6, 120)).round(0),
        }
    )

    months = pd.period_range("2023-01", periods=24, freq="M")
    cases["month_line"] = pd.DataFrame(
        {
            "Month": [str(m) for m in months],
            "Sales": (100 + np.arange(24) * 2 + rng.normal(0, 5, 24)).round(1),
        }
    )

    cases["two_numeric_and_time"] = pd.DataFrame(
        {
            "Date": _dates(200).strftime("%Y-%m-%d"),
            "Profit": (10 + np.arange(200) * 0.3 + rng.normal(0, 3, 200)).round(1),
            "Cost": (np.arange(200) * 0.28 + rng.normal(0, 3, 200)).round(1),
        }
    )

    # --- small categorical (<=7) + numeric -> sorted bar -------------------
    n = 600
    region = rng.choice(["North", "South", "East", "West"], n)
    sales = rng.gamma(3, 200, n) + np.select(
        [region == "North", region == "South", region == "East"], [300, -150, 100], default=0
    )
    cases["small_cat_bar"] = pd.DataFrame({"Region": region, "Revenue": sales.round(2)})

    channel = rng.choice([f"Ch{i}" for i in range(7)], n)
    spend = np.array([50 + 40 * int(c[2]) for c in channel]) + rng.normal(0, 15, n)
    cases["cat7_boundary_bar"] = pd.DataFrame({"Channel": channel, "Spend": spend.round(2)})

    wk = rng.choice(
        ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        n,
        p=[0.2, 0.18, 0.16, 0.14, 0.14, 0.09, 0.09],
    )
    ord_v = np.select([wk == "Mon", wk == "Tue"], [200, 150], default=100) + rng.normal(0, 20, n)
    cases["weekday_orders_bar"] = pd.DataFrame({"Weekday": wk, "Orders": ord_v.round(1)})

    # --- binary target rate by category -----------------------------------
    contract = rng.choice(["Month-to-month", "One year", "Two year"], n, p=[0.5, 0.3, 0.2])
    churn_prob = np.select(
        [contract == "Month-to-month", contract == "One year"], [0.4, 0.12], default=0.04
    )
    cases["binary_target_bar"] = pd.DataFrame(
        {
            "Contract": contract,
            "Churn": np.where(rng.binomial(1, churn_prob) == 1, "Yes", "No"),
        }
    )

    plan = rng.choice(["Basic", "Pro", "Ultra"], n)
    up_p = np.select([plan == "Basic", plan == "Pro"], [0.05, 0.25], default=0.5)
    cases["rate_by_small_cat_bar"] = pd.DataFrame(
        {
            "Plan": plan,
            "Upgrade": np.where(rng.binomial(1, up_p) == 1, "Yes", "No"),
        }
    )

    n = 700
    tenure = rng.integers(1, 72, n)
    churn_p = np.clip(0.5 - tenure * 0.006, 0.03, 0.9)
    cases["churn_by_tenure_num"] = pd.DataFrame(
        {
            "tenure": tenure,
            "Churn": np.where(rng.binomial(1, churn_p) == 1, "Yes", "No"),
            "MonthlyCharges": rng.uniform(20, 120, n).round(2),
        }
    )

    # --- medium categorical (8-20) -> horizontal bar ----------------------
    n = 800
    states = [f"State_{i:02d}" for i in range(12)]
    state = rng.choice(states, n)
    val = rng.gamma(3, 100, n) + np.array([states.index(s) * 20 for s in state])
    cases["med_cat_hbar"] = pd.DataFrame({"State": state, "Amount": val.round(2)})

    n = 600
    cat21 = rng.choice([f"K{i}" for i in range(21)], n)
    kv = np.array([80 + 5 * int(c[1:]) for c in cat21]) + rng.normal(0, 10, n)
    cases["cat21_boundary_hbar"] = pd.DataFrame({"Key": cat21, "Measure": kv.round(2)})

    n = 500
    plan2 = rng.choice([f"P{i}" for i in range(9)], n)
    prob = np.array([0.05 + int(p[1]) * 0.08 for p in plan2])
    cases["target_rate_hbar"] = pd.DataFrame(
        {
            "Product": plan2,
            "Attrition": np.where(rng.binomial(1, prob) == 1, "Yes", "No"),
        }
    )

    # --- large categorical (>20) -> top-N + Others ------------------------
    n = 1000
    cities = [f"City_{i:03d}" for i in range(40)]
    weights = np.linspace(3, 0.1, 40)
    city = rng.choice(cities, n, p=weights / weights.sum())
    val = rng.gamma(3, 50, n) + np.array([int(c.split("_")[1]) * 30 for c in city])
    cases["large_cat_topn"] = pd.DataFrame({"City": city, "Amount": val.round(2)})

    n = 600
    cat9 = rng.choice([f"C{i}" for i in range(9)], n)
    c9_val = np.array([100 + 30 * int(c[1]) for c in cat9]) + rng.normal(0, 8, n)
    cases["pie_rejected_9"] = pd.DataFrame({"Category": cat9, "Amount": c9_val.round(2)})

    # --- share-of-total pie (<=5 categories) ------------------------------
    n = 400
    cat = rng.choice(["A", "B", "C", "D"], n, p=[0.4, 0.3, 0.2, 0.1])
    cases["share_pie"] = pd.DataFrame(
        {"Category": cat, "Other": rng.integers(1, 10, n).astype(float)}
    )

    cases["pie_3_cats"] = pd.DataFrame(
        {
            "Segment": rng.choice(["S1", "S2", "S3"], n, p=[0.6, 0.25, 0.15]),
            "Noise": rng.integers(1, 9, n).astype(float),
        }
    )

    # --- single numeric -> histogram --------------------------------------
    n = 800
    cases["histogram"] = pd.DataFrame({"Age": rng.normal(40, 12, n).round(1)})
    cases["skewed_amount_histogram"] = pd.DataFrame(
        {
            "InvoiceAmount": (rng.pareto(3, n) * 100).round(2),
        }
    )

    # --- numeric + numeric -> scatter -------------------------------------
    n = 300
    x = rng.uniform(0, 100, n)
    cases["scatter_corr"] = pd.DataFrame(
        {
            "Height": x.round(1),
            "Weight": (x * 0.9 + rng.normal(0, 5, n)).round(1),
        }
    )

    cases["scatter_weak"] = pd.DataFrame({"A": x.round(1), "B": rng.normal(50, 20, 300).round(1)})

    cases["negative_corr_scatter"] = pd.DataFrame(
        {
            "Price": np.sort(rng.uniform(5, 100, n)).round(1),
            "Demand": (300 - np.sort(rng.uniform(5, 100, n)) * 2 + rng.normal(0, 10, n)).round(1),
        }
    )

    n = 8000
    x = rng.uniform(0, 100, n)
    cases["density_scatter"] = pd.DataFrame(
        {
            "X1": x.round(1),
            "X2": (x * 2 + rng.normal(0, 10, n)).round(1),
        }
    )

    # --- categorical + categorical -> heatmap -----------------------------
    n = 900
    dept = rng.choice(["Sales", "Eng", "HR"], n)
    level = rng.choice(["Junior", "Mid", "Senior"], n, p=[0.5, 0.35, 0.15])
    w = np.array([0.6 if d == "Sales" else 0.2 for d in dept]) * np.array(
        [0.7 if lv == "Junior" else 0.3 for lv in level]
    )
    cases["cat_cat_heatmap"] = pd.DataFrame(
        {
            "Department": dept,
            "Level": level,
            "Left": np.where(rng.binomial(1, np.clip(w, 0.01, 0.9)) == 1, "Yes", "No"),
        }
    )

    n = 1000
    region2 = rng.choice(["R1", "R2", "R3"], n)
    tier = rng.choice(["T1", "T2"], n)
    p_ren = np.where((region2 == "R1") & (tier == "T1"), 0.7, 0.3)
    cases["two_cat_target_heatmap"] = pd.DataFrame(
        {
            "Region": region2,
            "Tier": tier,
            "Renewed": np.where(rng.binomial(1, p_ren) == 1, "Yes", "No"),
        }
    )

    # --- numeric by category -> box ---------------------------------------
    n = 600
    group = rng.choice(["G1", "G2", "G3", "G4"], n)
    val = np.select(
        [group == "G1", group == "G2"],
        [rng.normal(10, 5, n), rng.normal(20, 5, n)],
        default=rng.normal(15, 8, n),
    )
    cases["box_plot"] = pd.DataFrame({"Group": group, "Score": val.round(2)})

    dept2 = rng.choice(["A", "B", "C", "D", "E", "F"], n)
    sal = np.select(
        [dept2 == "A", dept2 == "B"],
        [rng.normal(90, 8, n), rng.normal(60, 8, n)],
        default=rng.normal(75, 10, n),
    )
    cases["salary_by_dept_box"] = pd.DataFrame({"Dept": dept2, "Salary": sal.round(1)})

    # --- id column never used as axis -------------------------------------
    n = 300
    cases["id_never_axis"] = pd.DataFrame(
        {
            "UserID": [f"U{i:05d}" for i in range(n)],
            "Spent": rng.gamma(3, 100, n).round(2),
        }
    )

    # --- boolean-ish dataset ----------------------------------------------
    n = 500
    cases["boolean_only_dataset"] = pd.DataFrame(
        {
            "Flag": rng.choice(["Yes", "No"], n, p=[0.7, 0.3]),
            "Value": rng.normal(50, 10, n).round(1),
        }
    )

    n = 900
    reg = rng.choice(["North", "South", "East", "West"], n)
    units = rng.poisson(20, n) + np.select([reg == "North", reg == "South"], [15, -8], default=0)
    price = rng.choice([5.0, 12.5], n)
    cases["units_revenue_scatter"] = pd.DataFrame(
        {
            "Region": reg,
            "Units": units,
            "Revenue": (units * price).round(2),
        }
    )

    # ---- Phase 3 additions (>= 60 cases, incl. HARD / AMBIGUOUS / degenerate)

    # quarter-end ISO dates parse as datetime -> line (blind case)
    qends = pd.period_range("2023-01", periods=24, freq="Q").to_timestamp()
    cases["quarter_ts_line"] = pd.DataFrame(
        {
            "QuarterEnd": qends.strftime("%Y-%m-%d"),
            "Sales": (200 + np.arange(24) * 4 + rng.normal(0, 6, 24)).round(1),
        }
    )

    # 2x2 categorical interaction -> heatmap (blind case)
    n = 900
    ch = rng.choice(["Web", "Store"], n)
    seg = rng.choice(["New", "Repeat"], n)
    buy_p = np.where((ch == "Web") & (seg == "New"), 0.65, 0.2)
    cases["two_cat_heatmap"] = pd.DataFrame(
        {
            "Channel": ch,
            "Segment": seg,
            "Bought": np.where(rng.binomial(1, buy_p) == 1, "Yes", "No"),
        }
    )

    # binary x binary strong interaction -> heatmap (blind case)
    n = 900
    fl1 = rng.choice(["Yes", "No"], n)
    fl2 = rng.choice(["Yes", "No"], n)
    fail_p = np.where((fl1 == "Yes") & (fl2 == "Yes"), 0.7, 0.15)
    cases["binary_binary_heatmap"] = pd.DataFrame(
        {
            "Alarm": fl1,
            "Overdue": fl2,
            "Failed": np.where(rng.binomial(1, fail_p) == 1, "Yes", "No"),
        }
    )

    # only 2 groups -> box not allowed (3-20 rule); compare by bar (blind case)
    n = 600
    arm = rng.choice(["Control", "Treatment"], n)
    lift = np.where(arm == "Treatment", 12.0, 0.0)
    cases["box_two_groups_no"] = pd.DataFrame(
        {"Arm": arm, "Score": (rng.normal(50, 8, n) + lift).round(2)}
    )

    # two numerics, no correlation: pairwise scatter exists but the plain
    # distribution is the safer default (blind case)
    n = 400
    cases["hist_two_numerics"] = pd.DataFrame(
        {
            "X": rng.normal(0, 1, n).round(3),
            "Y": rng.normal(0, 1, n).round(3),
        }
    )

    # all-ID columns: nothing chartable -> no good chart (blind case)
    n = 500
    cases["all_ids_none"] = pd.DataFrame(
        {
            "UserID": [f"U{i:05d}" for i in range(n)],
            "OrderRef": [f"ORD-{i:06d}" for i in range(n)],
        }
    )

    # pure noise between the two numerics -> scatter view still the right
    # lens, insight must be weak/none (blind case)
    n = 400
    cases["pure_noise_scatter"] = pd.DataFrame(
        {
            "NoiseA": rng.normal(0, 1, n).round(3),
            "NoiseB": rng.normal(0, 1, n).round(3),
        }
    )

    # numeric + constant column: constant is never an axis (blind case)
    n = 400
    cases["constant_col_dataset"] = pd.DataFrame(
        {
            "Score": rng.normal(50, 10, n).round(1),
            "Region": ["Head Office"] * n,
        }
    )

    # one row: nothing meaningful to chart (blind case)
    cases["one_row_none"] = pd.DataFrame({"A": [1.5], "B": ["x"]})

    # all-null numeric column is excluded; the healthy one is the story
    n = 400
    cases["all_null_numeric"] = pd.DataFrame(
        {
            "Empty": [np.nan] * n,
            "Amount": rng.gamma(3, 50, n).round(2),
        }
    )

    # 100 categories -> horizontal bar top-N (blind case)
    n = 1500
    skus = [f"SKU_{i:03d}" for i in range(100)]
    sku = rng.choice(skus, n)
    sv = rng.gamma(3, 40, n) + np.array([int(s.split("_")[1]) * 10 for s in sku])
    cases["cats_100_hbar"] = pd.DataFrame({"SKU": sku, "Units": sv.round(1)})

    # exactly 20 categories (8-20 rule boundary) (blind case)
    n = 900
    k20 = rng.choice([f"K{i:02d}" for i in range(20)], n)
    k20v = np.array([100 + int(k[1:]) for k in k20]) + rng.normal(0, 9, n)
    cases["cat_20_hbar"] = pd.DataFrame({"Key": k20, "Measure": k20v.round(2)})

    # exactly 5 categories: pie allowed, bar preferred (blind case)
    n = 600
    p5 = rng.choice(["E", "F", "G", "H", "I"], n, p=[0.35, 0.25, 0.2, 0.12, 0.08])
    cases["pie_5_boundary"] = pd.DataFrame(
        {"Bucket": p5, "Other": rng.integers(1, 9, n).astype(float)}
    )

    # 6 categories: pie rejected (pie_max_categories 5) (blind case)
    n = 600
    p6 = rng.choice(["E", "F", "G", "H", "I", "J"], n, p=[0.3, 0.25, 0.2, 0.1, 0.08, 0.07])
    cases["pie_6_rejected"] = pd.DataFrame(
        {"Bucket": p6, "Other": rng.integers(1, 9, n).astype(float)}
    )

    # target rate over 10 groups (8-20 -> horizontal bar) (blind case)
    n = 1200
    g10 = rng.choice([f"G{i:02d}" for i in range(10)], n)
    rate10 = np.array([0.05 + int(g[1:]) * 0.07 for g in g10])
    cases["rate_by_10_groups"] = pd.DataFrame(
        {
            "Group": g10,
            "Attrited": np.where(rng.binomial(1, rate10) == 1, "Yes", "No"),
        }
    )

    # 5 groups with clearly different spreads -> box (blind case)
    n = 750
    g5 = rng.choice([f"T{i}" for i in range(5)], n)
    spread = np.array([3.0, 5.0, 8.0, 12.0, 18.0])[np.array([int(g[1]) for g in g5])]
    cases["box_5_groups"] = pd.DataFrame(
        {"Team": g5, "Latency": (rng.normal(30, 1, n) + rng.normal(0, 1, n) * spread).round(2)}
    )

    # long category labels: design rule sends long labels to horizontal bar
    n = 500
    long5 = [
        "Very Long Department Name A",
        "Very Long Department Name B",
        "Very Long Department Name C",
        "Very Long Department Name D",
        "Very Long Department Name E",
    ]
    lg = rng.choice(long5, n)
    lgv = np.array([30, 55, 80, 20, 45])[np.array([long5.index(v) for v in lg])] + rng.normal(
        0, 5, n
    )
    cases["long_labels_hbar"] = pd.DataFrame({"Department": lg, "Hours": lgv.round(1)})

    # identical columns (r = 1.0): scatter is still the right view (blind case)
    n = 300
    x2 = rng.uniform(0, 100, n).round(2)
    cases["identical_pair_scatter"] = pd.DataFrame({"A": x2, "B": x2.copy()})

    # sparse binary target (~1% positives) by category (blind case)
    n = 2000
    sc = rng.choice([f"S{i}" for i in range(6)], n)
    sparse_p = np.where(np.isin(sc, ["S1", "S4"]), 0.02, 0.005)
    cases["sparse_target_bar"] = pd.DataFrame(
        {
            "Segment": sc,
            "Fraud": np.where(rng.binomial(1, sparse_p) == 1, "Yes", "No"),
        }
    )

    # one strong pair among several independent numerics (blind case)
    n = 500
    strong_x = rng.uniform(0, 100, n)
    cases["strong_pair_among_noise"] = pd.DataFrame(
        {
            "Signal": strong_x.round(2),
            "Response": (strong_x * 1.5 + rng.normal(0, 3, n)).round(2),
            "Noise1": rng.normal(0, 1, n).round(3),
            "Noise2": rng.normal(0, 1, n).round(3),
            "Noise3": rng.normal(0, 1, n).round(3),
        }
    )

    # quarterly string labels that do NOT parse as dates (text categories)
    n = 800
    qs = rng.choice(["Q1", "Q2", "Q3", "Q4"], n, p=[0.3, 0.28, 0.22, 0.2])
    qv = np.array([120, 140, 90, 160])[np.array([int(q[1]) for q in qs]) - 1] + rng.normal(0, 8, n)
    cases["quarter_labels_bar"] = pd.DataFrame({"Quarter": qs, "Sales": qv.round(1)})

    # datetime + categorical only: count view over time
    n = 500
    cases["datetime_cat_only"] = pd.DataFrame(
        {
            "Day": pd.date_range("2024-01-01", periods=n, freq="D").strftime("%Y-%m-%d"),
            "Channel": rng.choice(["Web", "Store", "Phone"], n),
        }
    )

    # two numerics on very different scales + datetime -> line
    n = 300
    cases["mixed_scales_line"] = pd.DataFrame(
        {
            "Date": pd.date_range("2024-01-01", periods=n, freq="D").strftime("%Y-%m-%d"),
            "Tiny": (1 + np.arange(n) * 0.001 + rng.normal(0, 0.05, n)).round(4),
            "Huge": (1e6 + np.arange(n) * 500 + rng.normal(0, 800, n)).round(0),
        }
    )

    # single numeric column only -> histogram
    n = 700
    cases["single_column_df"] = pd.DataFrame({"Temp": rng.normal(22, 4, n).round(1)})

    # single categorical column only (4 cats) -> share pie / bar
    n = 500
    cases["single_cat_column_df"] = pd.DataFrame(
        {"Status": rng.choice(["Open", "Won", "Lost", "Hold"], n, p=[0.5, 0.2, 0.2, 0.1])}
    )

    # two rows: too little data for a confident chart
    cases["two_row_none"] = pd.DataFrame({"Region": ["A", "B"], "Sales": [10.0, 12.0]})

    # mostly-null numeric (95% NaN) alongside a healthy one
    n = 600
    partial = rng.gamma(3, 40, n)
    partial[rng.random(n) < 0.95] = np.nan
    cases["mostly_null_numeric"] = pd.DataFrame(
        {
            "Sparse": partial.round(2),
            "Solid": rng.gamma(3, 50, n).round(2),
        }
    )

    # 3-20 groups but heavy overlap -> box, insight weak
    n = 600
    g4 = rng.choice(["P", "Q", "R", "S"], n)
    cases["box_overlapping_groups"] = pd.DataFrame(
        {"Group": g4, "Measure": rng.normal(50, 9, n).round(2)}
    )

    # heatmap cross exactly above the cell budget (26x26 = 676 > 400)
    n = 1200
    r26 = rng.choice([f"R{i:02d}" for i in range(26)], n)
    c26 = rng.choice([f"C{i:02d}" for i in range(26)], n)
    cases["heatmap_too_many_cells"] = pd.DataFrame({"Row": r26, "Col": c26})

    # strong negative rate trend over years (line with few points)
    years = pd.date_range("2010-12-31", periods=15, freq="YE").strftime("%Y-%m-%d")
    cases["yearly_rate_line"] = pd.DataFrame(
        {
            "YearEnd": years,
            "Rate": (0.30 - np.arange(15) * 0.015 + rng.normal(0, 0.01, 15)).round(4),
        }
    )

    return cases


def build_gold_set() -> list[dict]:
    """Return the gold cases: dataset spec -> expected best chart."""
    cases = [
        # (case_name, expected_top1_chart, acceptable_alternatives for top-1)
        ("ts_line", "line", ["line"]),
        ("ts_line_multi", "line", ["line"]),
        ("weekly_visits_line", "line", ["line"]),
        ("month_line", "line", ["line", "bar"]),
        ("two_numeric_and_time", "line", ["line", "scatter"]),
        ("small_cat_bar", "bar", ["bar"]),
        ("cat7_boundary_bar", "bar", ["bar"]),
        ("weekday_orders_bar", "bar", ["bar", "horizontal_bar"]),
        ("binary_target_bar", "bar", ["bar"]),
        ("rate_by_small_cat_bar", "bar", ["bar"]),
        ("churn_by_tenure_num", "bar", ["bar", "histogram", "scatter", "box"]),
        ("med_cat_hbar", "horizontal_bar", ["horizontal_bar", "bar"]),
        ("cat21_boundary_hbar", "horizontal_bar", ["horizontal_bar", "bar"]),
        ("target_rate_hbar", "horizontal_bar", ["horizontal_bar", "bar"]),
        ("large_cat_topn", "horizontal_bar", ["horizontal_bar", "bar"]),
        ("pie_rejected_9", "horizontal_bar", ["horizontal_bar", "bar", "histogram"]),
        ("share_pie", "pie", ["pie", "donut", "bar"]),
        ("pie_3_cats", "pie", ["pie", "donut", "bar"]),
        ("histogram", "histogram", ["histogram"]),
        ("skewed_amount_histogram", "histogram", ["histogram"]),
        ("scatter_corr", "scatter", ["scatter", "density", "line"]),
        ("scatter_weak", "scatter", ["scatter", "density"]),
        ("negative_corr_scatter", "scatter", ["scatter", "density", "line"]),
        ("density_scatter", "density", ["density", "scatter"]),
        ("cat_cat_heatmap", "heatmap", ["heatmap", "bar"]),
        ("two_cat_target_heatmap", "heatmap", ["heatmap", "bar"]),
        ("box_plot", "box", ["box", "bar"]),
        ("salary_by_dept_box", "box", ["box", "bar"]),
        ("id_never_axis", "histogram", ["histogram"]),
        ("boolean_only_dataset", "bar", ["bar", "pie", "histogram", "horizontal_bar"]),
        ("units_revenue_scatter", "scatter", ["scatter", "density", "bar", "horizontal_bar"]),
        # ---- Phase 3 additions (expectations follow docs/RULES.md section 6)
        ("quarter_ts_line", "line", ["line"]),
        ("two_cat_heatmap", "heatmap", ["heatmap", "bar"]),
        ("binary_binary_heatmap", "heatmap", ["heatmap", "bar"]),
        ("box_two_groups_no", "bar", ["bar", "box"]),
        ("hist_two_numerics", "histogram", ["histogram", "scatter"]),
        ("all_ids_none", "none", []),
        ("pure_noise_scatter", "scatter", ["scatter", "histogram"]),
        ("constant_col_dataset", "histogram", ["histogram"]),
        ("one_row_none", "none", []),
        ("all_null_numeric", "histogram", ["histogram"]),
        ("cats_100_hbar", "horizontal_bar", ["horizontal_bar", "bar"]),
        ("cat_20_hbar", "horizontal_bar", ["horizontal_bar", "bar"]),
        ("pie_5_boundary", "pie", ["pie", "bar", "horizontal_bar"]),
        ("pie_6_rejected", "bar", ["bar", "horizontal_bar"]),
        ("rate_by_10_groups", "horizontal_bar", ["horizontal_bar", "bar"]),
        ("box_5_groups", "box", ["box", "bar"]),
        ("long_labels_hbar", "horizontal_bar", ["horizontal_bar", "bar"]),
        ("identical_pair_scatter", "scatter", ["scatter", "line"]),
        ("sparse_target_bar", "bar", ["bar", "horizontal_bar"]),
        ("strong_pair_among_noise", "scatter", ["scatter", "density"]),
        ("quarter_labels_bar", "bar", ["bar", "horizontal_bar"]),
        ("datetime_cat_only", "bar", ["bar", "line", "horizontal_bar"]),
        ("mixed_scales_line", "line", ["line"]),
        ("single_column_df", "histogram", ["histogram"]),
        ("single_cat_column_df", "pie", ["pie", "bar", "horizontal_bar"]),
        ("two_row_none", "none", []),
        ("mostly_null_numeric", "histogram", ["histogram", "scatter"]),
        ("box_overlapping_groups", "box", ["box", "bar"]),
        ("heatmap_too_many_cells", "none", ["bar", "horizontal_bar"]),
        ("yearly_rate_line", "line", ["line"]),
    ]
    frames = _build_frames()
    gold = []
    for name, expected, acceptable in cases:
        if name not in frames:
            raise KeyError(f"missing frame for gold case {name}")
        gold.append({"case": name, "expected": expected, "acceptable": acceptable})
    return gold


def main() -> None:
    gold = build_gold_set()
    out = ROOT / "benchmarks" / "chart_gold_set.csv"
    with open(out, "w", encoding="utf-8", newline="") as fh:
        fh.write("case,expected,acceptable\n")
        for g in gold:
            fh.write(f"{g['case']},{g['expected']},{'|'.join(g['acceptable'])}\n")
    print(f"wrote {len(gold)} gold cases to {out}")


if __name__ == "__main__":
    sys.exit(main())
