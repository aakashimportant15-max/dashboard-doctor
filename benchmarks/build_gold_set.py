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
