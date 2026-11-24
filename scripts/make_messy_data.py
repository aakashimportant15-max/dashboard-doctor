"""Generate every edge-case file in data/messy/. Synthetic only, seed fixed."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
MESSY = ROOT / "data" / "messy"


def _rows(n: int, rng: np.random.Generator) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Name": [f"name_{i}" for i in range(n)],
            "Amount": rng.integers(100, 999, n).astype(float),
            "When": pd.date_range("2024-01-01", periods=n, freq="D").strftime("%Y-%m-%d"),
        }
    )


def build_all() -> None:
    MESSY.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(42)

    # mixed date formats
    df = pd.DataFrame(
        {
            "Event": [f"e{i}" for i in range(30)],
        }
    )
    df["DateText"] = (
        [f"2024-01-{i:02d}" for i in range(1, 11)]
        + [f"{i:02d}-01-2024" for i in range(11, 21)]
        + [f"01.{i:02d}.2024" for i in range(1, 11)]
    )
    df.to_csv(MESSY / "mixed_date_formats.csv", index=False)

    # empty column (name present, no data)
    df = pd.DataFrame({"a": [1, 2, 3], "empty_col": [None, None, None], "b": [4, 5, 6]})
    df.to_csv(MESSY / "empty_column.csv", index=False)

    # all-NaN column
    df = pd.DataFrame({"a": [1, 2, 3], "all_nan": np.array([np.nan] * 3), "b": [4, 5, 6]})
    df.to_csv(MESSY / "all_nan_column.csv", index=False)

    # one row
    _rows(1, rng).to_csv(MESSY / "one_row.csv", index=False)

    # numbers with commas
    df = pd.DataFrame(
        {
            "Item": [f"i{i}" for i in range(5)],
            "Value": ["1,200", "2,400", "3,600", "4,800", "6,000"],
        }
    )
    df.to_csv(MESSY / "numbers_with_commas.csv", index=False)

    # currency and percent
    df = pd.DataFrame(
        {
            "Item": [f"i{i}" for i in range(5)],
            "Price": ["Rs 1,200", "$500", "Rs 800", "$1,000", "Rs 950"],
            "Growth": ["45%", "12%", "33%", "7%", "60%"],
        }
    )
    df.to_csv(MESSY / "currency_and_percent.csv", index=False)

    # unicode Hindi
    df = pd.DataFrame(
        {
            "City": ["Delhi", "Mumbai", "नई दिल्ली", "पुणे", "Chennai"],
            "Population": [1.1e7, 1.2e7, 2e6, 3e6, 7e6],
        }
    )
    df.to_csv(MESSY / "unicode_hindi.csv", index=False, encoding="utf-8")

    # duplicate column names
    with open(MESSY / "duplicate_column_names.csv", "w", encoding="utf-8") as fh:
        fh.write("a,b,a,c\n1,2,3,4\n5,6,7,8\n")

    # empty file
    (MESSY / "empty_file.csv").write_text("", encoding="utf-8")

    # header only
    (MESSY / "header_only.csv").write_text("a,b,c\n", encoding="utf-8")

    # inconsistent text
    df = pd.DataFrame(
        {
            "City": ["Delhi", "delhi", " Delhi ", "Dehli", "MUMBAI", "mumbai", " Mumbai", "Mumbay"]
            * 3,
            "Value": rng.integers(1, 100, 24),
        }
    )
    df.to_csv(MESSY / "inconsistent_text.csv", index=False)

    # constant column
    df = pd.DataFrame({"a": [1, 2, 3], "constant": ["X"] * 3, "b": [4, 5, 6]})
    df.to_csv(MESSY / "constant_column.csv", index=False)

    # title rows above header
    with open(MESSY / "title_rows_above_header.csv", "w", encoding="utf-8") as fh:
        fh.write("Monthly Report - January\nPrepared by: Analytics Team\n")
        fh.write("Region,Revenue,Units\nNorth,1000,10\nSouth,1500,15\nEast,800,8\n")

    # negative age / future dates (business-logic errors)
    df = pd.DataFrame(
        {
            "Person": [f"p{i}" for i in range(6)],
            "Age": [30, 45, -5, 52, -1, 38],
            "JoinDate": [
                "2024-01-01",
                "2030-05-01",
                "2023-06-15",
                "2025-12-31",
                "2022-03-03",
                "2035-07-07",
            ],
        }
    )
    df.to_csv(MESSY / "negative_age_future_date.csv", index=False)

    # latin-1 encoded
    df = pd.DataFrame({"City": ["Café", "Zürich", "Brébeuf"], "Value": [1, 2, 3]})
    df.to_csv(MESSY / "latin1_encoded.csv", index=False, encoding="latin-1")

    # 100k rows
    _rows(100_000, rng).to_csv(MESSY / "large_100k_rows.csv", index=False)

    # multi-sheet xlsx
    with pd.ExcelWriter(MESSY / "multi_sheet.xlsx", engine="openpyxl") as writer:
        pd.DataFrame({"a": [1, 2], "b": [3, 4]}).to_excel(
            writer, sheet_name="emptyish", index=False
        )
        _rows(10, rng).to_excel(writer, sheet_name="Data", index=False)
        pd.DataFrame({"x": [1]}).to_excel(writer, sheet_name="tiny", index=False)

    print(f"messy files written to {MESSY}")


if __name__ == "__main__":
    sys.exit(build_all())
