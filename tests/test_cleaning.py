"""Cleaning tests: every currency/percent/comma/negative-bracket case."""

from __future__ import annotations

import pandas as pd

from engine.cleaning import clean_numeric_text, parse_dates_safe


def test_commas():
    num, stats = clean_numeric_text(pd.Series(["1,200", "2,400"]))
    assert stats["converted"] == 2
    assert stats["kinds"].get("comma") == 2
    assert num.tolist() == [1200.0, 2400.0]


def test_currency_symbols():
    num, stats = clean_numeric_text(pd.Series(["$500", "€700", "£80", "₹99"]))
    assert stats["kinds"].get("currency") == 4
    assert num.tolist() == [500.0, 700.0, 80.0, 99.0]


def test_rs_prefix():
    num, _ = clean_numeric_text(pd.Series(["Rs 1,200", "INR 900"]))
    assert num.tolist() == [1200.0, 900.0]


def test_percent():
    num, stats = clean_numeric_text(pd.Series(["45%", "12%"]))
    assert stats["kinds"].get("percent") == 2
    assert num.tolist() == [45.0, 12.0]


def test_whitespace():
    num, _ = clean_numeric_text(pd.Series([" 45 ", "12 "]))
    assert num.tolist() == [45.0, 12.0]


def test_blank_values():
    num, stats = clean_numeric_text(pd.Series(["", "na", "N/A", "null", None]))
    assert stats["blank"] == 5
    assert num.isna().all()


def test_paren_negative():
    num, stats = clean_numeric_text(pd.Series(["(300)"]))
    assert stats["kinds"].get("bracket_negative") == 1
    assert num.iloc[0] == -300.0


def test_minus_negative():
    num, _ = clean_numeric_text(pd.Series(["-42"]))
    assert num.iloc[0] == -42.0


def test_already_numeric():
    num, stats = clean_numeric_text(pd.Series([1.5, 2, 3.25]))
    assert stats["already_numeric"] == 3
    assert num.tolist() == [1.5, 2.0, 3.25]


def test_unparsed():
    num, stats = clean_numeric_text(pd.Series(["abc", "12ab"]))
    assert stats["unparsed"] == 2
    assert num.isna().all()


def test_mixed_series():
    s = pd.Series(["1,200", "$500", "Rs 1,200", "45%", "(300)", " 45 ", ""])
    num, stats = clean_numeric_text(s)
    assert stats["converted"] == 6
    assert stats["blank"] == 1
    assert num.dropna().tolist() == [1200.0, 500.0, 1200.0, 45.0, -300.0, 45.0]
    assert num.isna().sum() == 1


def test_dates_various_formats():
    s = pd.Series(["2024-01-15", "15-01-2024", "01/15/2024", "15.01.2024"])
    parsed, rate = parse_dates_safe(s)
    assert rate == 1.0
    assert parsed.notna().all()


def test_numbers_are_not_dates():
    s = pd.Series([1, 2, 3, 4])
    parsed, rate = parse_dates_safe(s)
    assert rate == 0.0
    assert parsed.isna().all()


def test_numeric_text_is_not_dates():
    s = pd.Series(["1", "2", "3"])
    parsed, rate = parse_dates_safe(s)
    assert rate == 0.0


def test_text_dates_success_threshold():
    s = pd.Series(["2024-01-01"] * 9 + ["not a date"])
    parsed, rate = parse_dates_safe(s)
    assert abs(rate - 0.9) < 1e-9


def test_out_of_bounds_dates_do_not_crash():
    s = pd.Series(["2300-01-01", "2024-01-01"])
    parsed, rate = parse_dates_safe(s)
    assert not parsed.isna().all()
