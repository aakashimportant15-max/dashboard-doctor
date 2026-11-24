"""Shared fixtures: hand-made DataFrames with known answers."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from engine import pipeline, settings


@pytest.fixture(autouse=True)
def _reset_caches():
    """Isolate tests from shared in-memory caches (config + pipeline)."""
    settings.reset_cache()
    settings.clear_overrides()
    pipeline.clear_cache()
    yield
    settings.reset_cache()
    settings.clear_overrides()
    pipeline.clear_cache()


@pytest.fixture
def workdir_sample(tmp_path) -> str:
    """A small csv file on disk to exercise pipeline.analyze(path)."""
    p = tmp_path / "sample.csv"
    p.write_text("Region,Revenue\nN,100\nS,200\nE,150\nW,300\n", encoding="utf-8")
    return str(p)


@pytest.fixture
def clean_df() -> pd.DataFrame:
    """A clean frame that must score >= 95 on quality."""
    rng = np.random.default_rng(42)
    n = 200
    return pd.DataFrame(
        {
            "ID": [f"R{i:04d}" for i in range(n)],
            "Region": rng.choice(["North", "South", "East", "West"], n),
            "Date": pd.date_range("2024-01-01", periods=n, freq="D").strftime("%Y-%m-%d"),
            "Revenue": rng.normal(500, 50, n).round(2),
            "Units": rng.integers(1, 50, n),
        }
    )


@pytest.fixture
def dirty_df() -> pd.DataFrame:
    """A deliberately dirty frame: missing, duplicates, text numbers, variants."""
    n = 100
    df = pd.DataFrame(
        {
            "CustomerID": [f"C{i:04d}" for i in range(n)],
            "Plan": ["Basic", "Pro", " pro ", "PRO", "Pro"] * (n // 5),
            "Age": list(np.where(np.arange(n) % 20 == 0, np.nan, np.arange(n) % 60 + 20)),
            "Amount": (["1,200"] + ["500"] * (n - 1)),
        }
    )
    df.loc[0:9, "Age"] = np.nan
    # duplicate rows
    df = pd.concat([df, df.iloc[:5]], ignore_index=True)
    return df


@pytest.fixture
def churn_df() -> pd.DataFrame:
    """Small telco-like frame with a strong, known churn effect."""
    rng = np.random.default_rng(42)
    n = 600
    contract = rng.choice(["Month-to-month", "Two year"], n, p=[0.5, 0.5])
    prob = np.where(contract == "Month-to-month", 0.5, 0.05)
    return pd.DataFrame(
        {
            "customerID": [f"C{i:05d}" for i in range(n)],
            "Contract": contract,
            "MonthlyCharges": rng.uniform(20, 120, n).round(2),
            "Churn": np.where(rng.binomial(1, prob) == 1, "Yes", "No"),
        }
    )


@pytest.fixture
def sales_df() -> pd.DataFrame:
    rng = np.random.default_rng(42)
    dates = pd.date_range("2024-01-01", periods=365, freq="D")
    n = 1000
    idx = rng.integers(0, 365, n)
    return pd.DataFrame(
        {
            "Date": dates[idx].strftime("%Y-%m-%d"),
            "Region": rng.choice(["N", "S", "E", "W"], n),
            "Units": rng.integers(1, 20, n),
            "Revenue": (rng.integers(1, 20, n) * rng.uniform(5, 20, n)).round(2),
        }
    )


@pytest.fixture
def hr_df() -> pd.DataFrame:
    rng = np.random.default_rng(42)
    n = 400
    dept = rng.choice(["Sales", "Eng", "HR"], n, p=[0.4, 0.4, 0.2])
    prob = np.where(dept == "Sales", 0.3, 0.05)
    return pd.DataFrame(
        {
            "EmployeeID": [f"E{i:04d}" for i in range(n)],
            "Department": dept,
            "Age": rng.integers(22, 60, n),
            "Salary": rng.gamma(3, 20000, n).round(0),
            "Attrition": np.where(rng.binomial(1, prob) == 1, "Yes", "No"),
        }
    )
