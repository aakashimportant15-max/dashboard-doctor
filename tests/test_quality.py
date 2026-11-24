"""Quality tests: clean >= 95, dirty ranges, clamps, fixes with impact."""

from __future__ import annotations

import numpy as np
import pandas as pd

from engine import profiler
from engine.quality import assess_clean, assess_quality


def test_clean_frame_scores_at_least_95(clean_df):
    p = profiler.profile(clean_df)
    q = assess_quality(clean_df, p)
    assert q["score"] >= 95
    assert q["grade"] == "A"


def test_dirty_frame_penalized(dirty_df):
    p = profiler.profile(dirty_df)
    q = assess_quality(dirty_df, p)
    assert q["score"] < 80
    assert q["grade"] in ("B", "C", "D", "E", "F")
    assert q["penalties"]  # at least one penalty


def test_score_clamped_0_100():
    # maximally dirty frame (identical duplicate rows, all missing, text numbers)
    n = 50
    base = pd.DataFrame(
        {
            "a": [np.nan] * n,
            "b": ["x"] * n,
            "c": list(range(25)) * 2,
            "d": ["1,000"] * n,
        }
    )
    p = profiler.profile(base)
    q = assess_quality(base, p)
    assert 0 <= q["score"] <= 100


def test_fixes_name_correct_columns(dirty_df):
    p = profiler.profile(dirty_df)
    q = assess_quality(dirty_df, p)
    fixes = {f["fix"]: f for f in q["fixes"]}
    assert "duplicates" in fixes
    assert fixes["duplicates"]["columns"] == ["__all_rows__"]
    assert "wrong_dtype" in fixes
    assert "Amount" in fixes["wrong_dtype"]["columns"]
    assert "missing" in fixes
    assert "Age" in fixes["missing"]["columns"]


def test_impact_positive_and_consistent(dirty_df):
    p = profiler.profile(dirty_df)
    q = assess_quality(dirty_df, p)
    total_penalty = sum(v["value"] for v in q["penalties"].values())
    impacts = [f["impact"] for f in q["fixes"]]
    assert all(i > 0 for i in impacts)
    # the impacts must sum to the total penalty (each fix removes exactly its issue)
    assert abs(sum(impacts) - total_penalty) < 0.5


def test_inconsistent_text_detected(dirty_df):
    p = profiler.profile(dirty_df)
    q = assess_quality(dirty_df, p)
    assert "inconsistent" in q["penalties"]
    assert "Plan" in q["penalties"]["inconsistent"]["columns"]


def test_business_logic_penalties():
    df = pd.DataFrame(
        {
            "Age": [30, -5, 40],
            "JoinDate": ["2024-01-01", "2030-01-01", "2025-01-01"],
            "x": [1, 2, 3],
        }
    )
    p = profiler.profile(df)
    q = assess_quality(df, p)
    assert "business" in q["penalties"]


def test_grade_mapping():
    from engine.quality import _grade

    assert _grade(95) == "A"
    assert _grade(85) == "B"
    assert _grade(75) == "C"
    assert _grade(65) == "D"
    assert _grade(55) == "E"
    assert _grade(10) == "F"


def test_assess_clean_helper(clean_df):
    assert assess_clean(clean_df) is True
