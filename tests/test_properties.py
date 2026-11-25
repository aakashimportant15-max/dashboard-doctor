"""Hypothesis property tests: analyze() never raises and stays JSON-serializable."""

from __future__ import annotations

import json

import pandas as pd
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from engine import pipeline


@given(st.data())
@settings(max_examples=25, deadline=None, suppress_health_check=(HealthCheck.too_slow,))
def test_analyze_never_raises_on_random_frames(data):
    n_rows = data.draw(st.integers(min_value=0, max_value=60))
    n_cols = data.draw(st.integers(min_value=1, max_value=5))
    columns = {}
    for i in range(n_cols):
        kind = data.draw(st.sampled_from(["int", "float", "text", "dates", "binary", "nan"]))
        if kind == "int":
            columns[f"c{i}"] = data.draw(
                st.lists(
                    st.integers(min_value=-100, max_value=100), min_size=n_rows, max_size=n_rows
                )
            )
        elif kind == "float":
            columns[f"c{i}"] = data.draw(
                st.lists(
                    st.floats(allow_nan=True, allow_infinity=False, width=32),
                    min_size=n_rows,
                    max_size=n_rows,
                )
            )
        elif kind == "text":
            columns[f"c{i}"] = data.draw(
                st.lists(st.text(max_size=12), min_size=n_rows, max_size=n_rows)
            )
        elif kind == "dates":
            columns[f"c{i}"] = data.draw(
                st.lists(
                    st.sampled_from(["2024-01-01", "2024-06-15", "15/03/2024", "junk"]),
                    min_size=n_rows,
                    max_size=n_rows,
                )
            )
        else:
            columns[f"c{i}"] = data.draw(
                st.lists(st.sampled_from(["Yes", "No"]), min_size=n_rows, max_size=n_rows)
            )
    df = pd.DataFrame({k: v for k, v in columns.items()}) if n_rows else pd.DataFrame()
    report = pipeline.analyze(df)
    json.dumps(report)


@given(st.integers(min_value=0, max_value=50))
@settings(max_examples=25, deadline=None, suppress_health_check=(HealthCheck.too_slow,))
def test_analyze_empty_to_medium(n):
    df = pd.DataFrame({"a": list(range(n)), "b": [f"x{i%3}" for i in range(n)]})
    report = pipeline.analyze(df)
    json.dumps(report)


@given(st.lists(st.floats(allow_nan=True, allow_infinity=False, width=32), min_size=5, max_size=80))
@settings(max_examples=25, deadline=None, suppress_health_check=(HealthCheck.too_slow,))
def test_weird_numbers_ok(values):
    df = pd.DataFrame({"Amount": values, "Cat": [f"c{i % 4}" for i in range(len(values))]})
    report = pipeline.analyze(df)
    json.dumps(report)
