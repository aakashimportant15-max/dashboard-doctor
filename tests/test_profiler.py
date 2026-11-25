"""Profiler tests: types, semantics, PII, skew, outliers, target/measure detection."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from engine.profiler import profile


def test_empty_column_type():
    df = pd.DataFrame({"x": [None, None, None]})
    p = profile(df)
    assert p["columns"]["x"]["type"] == "empty"


def test_constant_column_type():
    df = pd.DataFrame({"x": ["A", "A", "A"]})
    p = profile(df)
    assert p["columns"]["x"]["type"] == "constant"


def test_identical_long_strings_are_constant():
    df = pd.DataFrame({"Notes": ["x" * 80] * 5})
    p = profile(df)
    assert p["columns"]["Notes"]["type"] == "constant"


def test_boolean_type():
    df = pd.DataFrame({"x": ["Yes", "No", "Yes", "No"]})
    p = profile(df)
    assert p["columns"]["x"]["type"] == "boolean"


def test_id_type_with_hint():
    df = pd.DataFrame({"customerID": [f"C{i}" for i in range(50)]})
    p = profile(df)
    assert p["columns"]["customerID"]["type"] == "id"


def test_numeric_type():
    df = pd.DataFrame({"Amount": [1.0, 2.0, 3.0, 4.0]})
    p = profile(df)
    assert p["columns"]["Amount"]["type"] == "numeric"


def test_numeric_as_text():
    df = pd.DataFrame({"Amount": ["1,200", "500", "900", "1,000"]})
    p = profile(df)
    assert p["columns"]["Amount"]["type"] == "numeric_as_text"


def test_datetime_text_type():
    df = pd.DataFrame({"Date": [f"2024-01-{d:02d}" for d in range(1, 11)]})
    p = profile(df)
    assert p["columns"]["Date"]["type"] == "datetime"
    assert p["columns"]["Date"]["span_days"] == 9


def test_categorical_low_cardinality():
    df = pd.DataFrame({"Region": ["N", "S", "E", "W"] * 25})
    p = profile(df)
    assert p["columns"]["Region"]["type"] == "categorical"


def test_profiler_text_many_unique_long_strings():
    long_texts = [f"note {i} " + "x" * 80 for i in range(30)]
    df = pd.DataFrame({"Notes": long_texts})
    p = profile(df)
    assert p["columns"]["Notes"]["type"] == "text"


def test_semantic_email():
    df = pd.DataFrame({"Contact": ["a@b.com", "c@d.org", "e@f.net", "g@h.io"]})
    p = profile(df)
    assert p["columns"]["Contact"]["semantic"] == "email"
    assert any("PII" in w for w in p["warnings"])


def test_semantic_phone():
    df = pd.DataFrame({"Phone": ["+91 98765 43210", "080-2345-6789", "1234567", "999-888-777"]})
    p = profile(df)
    assert p["columns"]["Phone"]["semantic"] == "phone"


def test_semantic_percent_and_currency():
    df = pd.DataFrame({"Rate": ["45%", "12%", "33%", "7%"], "Price": ["$5", "$6", "$7", "$8"]})
    p = profile(df)
    assert p["columns"]["Rate"]["semantic"] == "percent"
    assert p["columns"]["Price"]["semantic"] == "currency"


def test_semantic_gender():
    df = pd.DataFrame({"Gender": ["Male", "Female", "Male", "Female", "Male", "Female"]})
    p = profile(df)
    assert p["columns"]["Gender"]["semantic"] == "gender"


def test_semantic_pincode():
    df = pd.DataFrame({"Pin": ["110001", "400001", "560001", "600001"]})
    p = profile(df)
    assert p["columns"]["Pin"]["semantic"] in ("pincode", "national_id_like")


def test_numeric_as_text_with_two_values():
    df = pd.DataFrame({"Amount": ["1,200", "500", "500", "1,200"]})
    p = profile(df)
    assert p["columns"]["Amount"]["type"] == "numeric_as_text"


def test_skew_and_iqr_outliers():
    values = np.concatenate([np.full(200, 10.0) + np.linspace(0, 0.05, 200), [1000.0, 1200.0]])
    df = pd.DataFrame({"x": values})
    p = profile(df)
    info = p["columns"]["x"]
    assert info["outlier_count"] == 2
    assert abs(info["skew"]) > 3


def test_binary_target_detection():
    df = pd.DataFrame({"churn": ["Yes", "No"] * 10, "x": range(20)})
    p = profile(df)
    assert p["likely_target"] == "churn"


def test_main_measure_detection():
    df = pd.DataFrame({"revenue": [1.0, 2, 3], "noise": [0.1, 0.2, 0.3]})
    p = profile(df)
    assert p["likely_measure"] == "revenue"


def test_missing_concentration_flag():
    df = pd.DataFrame(
        {
            "Tier": ["Free"] * 8 + ["Paid"] * 2,
            "Score": [None] * 8 + [1.0, 2.0],
        }
    )
    p = profile(df)
    assert p["missing_patterns"]
    assert any("not random" in w for w in p["warnings"])


def test_dataset_level_stats(clean_df):
    p = profile(clean_df)
    assert p["dataset"]["rows"] == 200
    assert p["dataset"]["columns"] == 5
    assert p["dataset"]["duplicate_rows"] == 0
    assert p["dataset"]["memory_mb"] > 0


def test_output_json_serializable(churn_df):
    p = profile(churn_df)
    json.dumps(p)
    # no numpy floats leaking
    assert all(
        isinstance(v, float)
        for v in [p["columns"]["MonthlyCharges"]["mean"], p["columns"]["MonthlyCharges"]["std"]]
    )


def test_measure_prefers_clean_numeric_over_numeric_as_text():
    df = pd.DataFrame(
        {
            "MonthlyCharges": [50.0, 60.0, 70.0, 80.0],
            "TotalCharges": ["1200", "2400", "3600", "4800"],  # numeric stored as text
        }
    )
    p = profile(df)
    assert p["likely_measure"] == "MonthlyCharges"


def test_skew_adjusted_fence_reduces_outliers_on_skewed_columns():
    from engine.profiler import outlier_bounds

    rng = np.random.default_rng(42)
    skewed = pd.Series(rng.lognormal(5, 1, 500))
    q1, q3 = skewed.quantile(0.25), skewed.quantile(0.75)
    plain_hi = q3 + 1.5 * (q3 - q1)
    lo, hi = outlier_bounds(skewed)
    assert skewed.skew() > 1  # fixture is strongly right-skewed
    assert hi > plain_hi, "skew-adjusted fence must sit above the plain IQR fence"
    assert int((skewed > hi).sum()) < int((skewed > plain_hi).sum())


def test_outlier_bounds_symmetric_data_unchanged():
    from engine.profiler import outlier_bounds

    rng = np.random.default_rng(42)
    sym = pd.Series(rng.normal(50, 5, 500))
    q1, q3 = sym.quantile(0.25), sym.quantile(0.75)
    lo, hi = outlier_bounds(sym)
    assert abs(lo - (q1 - 1.5 * (q3 - q1))) < 1e-9
    assert abs(hi - (q3 + 1.5 * (q3 - q1))) < 1e-9


def test_outlier_bounds_negative_skew_mirrored():
    from engine.profiler import outlier_bounds

    rng = np.random.default_rng(42)
    neg = pd.Series(-rng.lognormal(5, 1, 500))
    lo, hi = outlier_bounds(neg)
    assert lo < hi and lo < neg.quantile(0.01)  # fence extends below the bulk


def test_missing_pattern_requires_lift_not_just_most_common():
    # 90% of rows are 0 and missingness is UNIFORM across both values:
    # 0 being the most common value must NOT be flagged as a missing pattern
    rng = np.random.default_rng(42)
    n = 2000
    flag = np.where(rng.random(n) < 0.9, 0, 1)
    score = rng.normal(50, 10, n)
    score[rng.random(n) < 0.05] = np.nan  # ~5% missing everywhere
    df = pd.DataFrame({"Flag": flag, "Score": score})
    p = profile(df)
    assert not p["missing_patterns"], p["missing_patterns"]


def test_missing_pattern_flagged_when_clear_lift():
    # missing concentrated in "off" (on rows have zero missing): infinite lift
    n = 2000
    flag = np.array(["off"] * 1800 + ["on"] * 200)
    score = np.full(n, np.nan)
    score[1800:] = 1.0  # only "on" rows have values; all missing rows are "off"
    df = pd.DataFrame({"Flag": flag, "Score": score})
    p = profile(df)
    assert p["missing_patterns"]
    assert any(
        mp["concentrated_in"] == "Flag" and mp["category"] == "off" for mp in p["missing_patterns"]
    )
