"""Generate synthetic sample data (seed=42) into data/sample/. Synthetic only."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SEED = 42


def make_telco(n: int = 7000, path: Path = ROOT / "data" / "sample" / "telco_churn.csv") -> None:
    """Telco-style churn data with realistic effects and blank TotalCharges."""
    rng = np.random.default_rng(SEED)
    customer_id = [f"C{i:05d}" for i in range(n)]
    gender = rng.choice(["Male", "Female"], n)
    senior = rng.choice([0, 1], n, p=[0.85, 0.15])
    tenure = rng.integers(1, 72, n)
    contract = rng.choice(["Month-to-month", "One year", "Two year"], n, p=[0.55, 0.25, 0.20])
    internet = rng.choice(["DSL", "Fiber optic", "No"], n, p=[0.4, 0.4, 0.2])
    payment = rng.choice(["Credit card", "Bank transfer", "Electronic check", "Mailed check"], n)
    monthly = np.round(rng.uniform(20, 120, n), 2)
    # churn effects: month-to-month far higher, churn falls with tenure, fiber higher
    logit = (
        -1.6
        + np.where(contract == "Month-to-month", 1.8, np.where(contract == "One year", 0.2, -1.2))
        + np.where(internet == "Fiber optic", 0.7, 0.0)
        + 0.9 * senior
        - 0.03 * tenure
    )
    prob = 1 / (1 + np.exp(-logit))
    churn = rng.binomial(1, prob)
    total = np.round(monthly * tenure * rng.uniform(0.9, 1.1, n), 2)
    total[total < 1] = np.nan
    df = pd.DataFrame(
        {
            "customerID": customer_id,
            "gender": gender,
            "SeniorCitizen": senior,
            "tenure": tenure,
            "Contract": contract,
            "InternetService": internet,
            "PaymentMethod": payment,
            "MonthlyCharges": monthly,
            "TotalCharges": total,
            "Churn": np.where(churn == 1, "Yes", "No"),
        }
    )
    # a few blank strings in TotalCharges
    blank_idx = rng.choice(n, 11, replace=False)
    df["TotalCharges"] = df["TotalCharges"].astype(object)
    df.loc[blank_idx, "TotalCharges"] = " "
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)


def make_sales(n: int = 2000, path: Path = ROOT / "data" / "sample" / "sales.csv") -> None:
    """Daily sales over 12 months with upward trend + seasonality."""
    rng = np.random.default_rng(SEED)
    dates = pd.date_range("2024-01-01", periods=365, freq="D")
    regions = rng.choice(["North", "South", "East", "West"], n)
    products = rng.choice(["Widget", "Gadget", "Gizmo"], n)
    categories = rng.choice(["Consumer", "Business", "Enterprise"], n)
    day_idx = rng.integers(0, 365, n)
    date = dates[day_idx]
    seasonal = 1 + 0.25 * np.sin(2 * np.pi * (day_idx % 365) / 365) + day_idx / 365 * 0.4
    units = np.maximum(1, np.round(rng.gamma(2.0, 5.0, n) * seasonal).astype(int))
    price = np.round(rng.choice([9.99, 19.99, 49.99], n), 2)
    revenue = np.round(units * price, 2)
    df = pd.DataFrame(
        {
            "Date": date.strftime("%Y-%m-%d"),
            "Region": regions,
            "Product": products,
            "Category": categories,
            "Units": units,
            "Revenue": revenue,
        }
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)


def make_hr(n: int = 1000, path: Path = ROOT / "data" / "sample" / "hr.csv") -> None:
    """HR attrition data."""
    rng = np.random.default_rng(SEED)
    dept = rng.choice(
        ["Sales", "Engineering", "HR", "Finance", "Support"], n, p=[0.3, 0.3, 0.1, 0.15, 0.15]
    )
    age = rng.integers(22, 60, n)
    salary = np.round(np.clip(30000 + (age - 22) * 1200 + rng.normal(0, 8000, n), 20000, 150000), 0)
    years = np.minimum(age - 20, np.maximum(0, rng.poisson(5, n)))
    logit = (
        -2.0
        + np.where(dept == "Sales", 0.6, 0.0)
        + np.where(dept == "Support", 0.3, 0.0)
        - 0.08 * years
        - 0.02 * (age - 40)
    )
    prob = 1 / (1 + np.exp(-logit))
    attrition = rng.binomial(1, prob)
    df = pd.DataFrame(
        {
            "EmployeeID": [f"E{i:04d}" for i in range(n)],
            "Department": dept,
            "Age": age,
            "Salary": salary,
            "YearsAtCompany": years,
            "JoinDate": pd.to_datetime(
                pd.to_datetime("2024-01-01")
                - pd.to_timedelta(years * 365 + rng.integers(0, 365, n), unit="D")
            ).strftime("%Y-%m-%d"),
            "Attrition": np.where(attrition == 1, "Yes", "No"),
        }
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)


def main() -> None:
    make_telco()
    make_sales()
    make_hr()
    for name in ("telco_churn.csv", "sales.csv", "hr.csv"):
        p = ROOT / "data" / "sample" / name
        rows = sum(1 for _ in open(p, encoding="utf-8")) - 1
        print(f"OK {p.name}: {rows} rows")


if __name__ == "__main__":
    sys.exit(main())
