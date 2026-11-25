"""Tests for engine/pii.py: detection by pattern AND column name, masking."""

from __future__ import annotations

import pandas as pd
import pytest

from engine import pii


def _frame(n: int = 100) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "email": [f"user{i}@example.com" for i in range(n)],
            "phone_number": [f"+1-555-{i:04d}" for i in range(n)],
            "order_number": [f"{400000000000 + i}" for i in range(n)],  # 12 digits
            "aadhaar_uid": [
                f"{1000 + i % 9000:04d} {2000 + i % 9000:04d} {3000 + i % 9000:04d}"
                for i in range(n)
            ],
            "pan_card": [f"ABCDE{i % 10:04d}F" for i in range(n)],
            "card_no": ["4111 1111 1111 1111"] * n,
            "customer_id": [f"C{i}" for i in range(n)],
            "region": ["N"] * n,
        }
    )


def test_email_detected_certain_by_pattern():
    got = {f["column"]: f for f in pii.detect_pii(_frame())}
    assert got["email"]["pii_type"] == "email"
    assert got["email"]["confidence"] == "certain"


def test_phone_certain_with_name_possible_without():
    got = {f["column"]: f for f in pii.detect_pii(_frame())}
    assert got["phone_number"]["pii_type"] == "phone"
    assert got["phone_number"]["confidence"] == "certain"
    df = pd.DataFrame({"region_code": [f"555{i:04d}" for i in range(100)]})
    f = pii.detect_pii(df)[0]
    assert f["confidence"] == "possible"


def test_twelve_digit_order_number_is_possible_not_certain():
    got = {f["column"]: f for f in pii.detect_pii(_frame())}
    assert got["order_number"]["pii_type"] == "aadhaar_like"
    assert got["order_number"]["confidence"] == "possible"


def test_aadhaar_pattern_plus_name_is_certain():
    got = {f["column"]: f for f in pii.detect_pii(_frame())}
    assert got["aadhaar_uid"]["pii_type"] == "aadhaar_like"
    assert got["aadhaar_uid"]["confidence"] == "certain"


def test_pan_and_luhn_card_certain():
    got = {f["column"]: f for f in pii.detect_pii(_frame())}
    assert got["pan_card"]["pii_type"] == "pan"
    assert got["pan_card"]["confidence"] == "certain"
    assert got["card_no"]["pii_type"] == "credit_card"
    assert got["card_no"]["confidence"] == "certain"


def test_id_like_by_name_only():
    got = {f["column"]: f for f in pii.detect_pii(_frame())}
    assert got["customer_id"]["pii_type"] == "id_like"
    assert got["customer_id"]["confidence"] == "possible"


def test_clean_column_not_flagged():
    got = {f["column"]: f for f in pii.detect_pii(_frame())}
    assert "region" not in got


def test_findings_never_contain_cell_values():
    for f in pii.detect_pii(_frame()):
        for v in f.values():
            assert "user" not in str(v)
            assert "@example.com" not in str(v)
            assert "4111" not in str(v)


def test_mask_partial_keeps_prefix_and_leaves_original_untouched():
    df = _frame(5)
    masked = pii.mask_columns(df, ["email"], method="partial")
    assert masked["email"].iloc[0].startswith("us")
    assert "*" in masked["email"].iloc[0]
    assert df["email"].iloc[0] == "user0@example.com"  # input untouched


def test_mask_hash_deterministic_and_stable():
    df = _frame(5)
    m1 = pii.mask_columns(df, ["email"], method="hash")
    m2 = pii.mask_columns(df, ["email"], method="hash")
    assert m1["email"].equals(m2["email"])
    assert "@" not in m1["email"].iloc[0]


def test_masked_frame_no_longer_detected_as_pii():
    df = _frame(50)
    cols = [f["column"] for f in pii.detect_pii(df) if f["pii_type"] in ("email", "credit_card")]
    masked = pii.mask_columns(df, cols, method="partial")
    got = {f["column"]: f for f in pii.detect_pii(masked)}
    # value patterns no longer match: no 'certain' findings for masked columns
    certain = {f["column"] for f in got.values() if f["confidence"] == "certain"}
    assert "email" not in certain
    assert "card_no" not in certain
    if "email" in got:  # name-based id_like hint may remain, but downgraded
        assert got["email"]["confidence"] == "possible"


def test_mask_missing_column_is_noop():
    df = _frame(5)
    masked = pii.mask_columns(df, ["not_a_column"], method="partial")
    assert masked.equals(df)


@pytest.mark.parametrize("method", ["partial", "hash"])
def test_mask_never_writes_disk(tmp_path, monkeypatch, method):
    df = _frame(5)
    opened = []
    real_open = open
    monkeypatch.setattr("builtins.open", lambda *a, **k: opened.append(a) or real_open(*a, **k))
    pii.mask_columns(df, ["email"], method=method)
    assert opened == []


def test_banner_lines_format():
    f = {"column": "email", "pii_type": "email", "confidence": "certain", "match_pct": 0.92}
    line = pii.pii_banner_lines([f])[0]
    assert line == "email — email (certain, 92% match)"
