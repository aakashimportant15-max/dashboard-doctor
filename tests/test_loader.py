"""Loader tests: encodings, header detection, duplicates, empty files, sheets, size guard."""

from __future__ import annotations

import pandas as pd
import pytest

from engine.loader import LoadError, data_fingerprint, load_bytes, load_file


def test_load_basic_csv(tmp_path):
    p = tmp_path / "basic.csv"
    p.write_text("a,b\n1,2\n3,4\n", encoding="utf-8")
    df, w = load_file(p)
    assert list(df.columns) == ["a", "b"]
    assert len(df) == 2
    assert w == []


def test_utf8_sig(tmp_path):
    p = tmp_path / "bom.csv"
    p.write_text("a,b\n1,2\n", encoding="utf-8-sig")
    df, _ = load_file(p)
    assert list(df.columns) == ["a", "b"]


def test_latin1_fallback(tmp_path):
    p = tmp_path / "latin.csv"
    p.write_text("city,value\nCafé,1\nZürich,2\n", encoding="latin-1")
    df, w = load_file(p)
    assert "latin-1" in " ".join(w)
    assert df.iloc[0, 0] == "Café"


def test_column_whitespace_stripped(tmp_path):
    p = tmp_path / "ws.csv"
    p.write_text(" a , b\t\n1,2\n", encoding="utf-8")
    df, _ = load_file(p)
    assert list(df.columns) == ["a", "b"]


def test_duplicate_columns_renamed(tmp_path):
    p = tmp_path / "dup.csv"
    p.write_text("a,b,a\n1,2,3\n", encoding="utf-8")
    df, w = load_file(p)
    assert list(df.columns) == ["a", "b", "a_1"]
    assert any("Duplicate column" in x for x in w)


def test_header_detection_title_rows(tmp_path):
    p = tmp_path / "title.csv"
    p.write_text("Report title\nAuthor: me\na,b\n1,2\n3,4\n", encoding="utf-8")
    df, w = load_file(p)
    assert list(df.columns) == ["a", "b"]
    assert len(df) == 2
    assert any("Header row" in x for x in w)


def test_empty_file(tmp_path):
    p = tmp_path / "empty.csv"
    p.write_text("", encoding="utf-8")
    df, _ = load_file(p)
    assert df.empty


def test_header_only(tmp_path):
    p = tmp_path / "ho.csv"
    p.write_text("a,b,c\n", encoding="utf-8")
    df, _ = load_file(p)
    assert df.empty
    assert list(df.columns) == ["a", "b", "c"]


def test_missing_file_raises(tmp_path):
    with pytest.raises(LoadError):
        load_file(tmp_path / "nope.csv")


def test_unsupported_extension(tmp_path):
    p = tmp_path / "file.parquet"
    p.write_bytes(b"junk")
    with pytest.raises(LoadError):
        load_file(p)


def test_multi_sheet_default_first_nonempty(tmp_path):
    p = tmp_path / "multi.xlsx"
    with pd.ExcelWriter(p, engine="openpyxl") as writer:
        pd.DataFrame({"x": [None]}).to_excel(writer, sheet_name="blankish", index=False)
        pd.DataFrame({"a": [1, 2], "b": [3, 4]}).to_excel(writer, sheet_name="Data", index=False)
    df, w = load_file(p)
    assert list(df.columns) == ["a", "b"]
    assert any("Multiple sheets" in x for x in w)


def test_multi_sheet_explicit(tmp_path):
    p = tmp_path / "multi2.xlsx"
    with pd.ExcelWriter(p, engine="openpyxl") as writer:
        pd.DataFrame({"a": [1]}).to_excel(writer, sheet_name="One", index=False)
        pd.DataFrame({"z": [9, 8]}).to_excel(writer, sheet_name="Two", index=False)
    df, _ = load_file(p, sheet="Two")
    assert list(df.columns) == ["z"]


def test_size_guard_samples(tmp_path):
    rows = 1200
    p = tmp_path / "big.csv"
    p.write_text("a\n" + "\n".join(str(i) for i in range(rows)), encoding="utf-8")
    from engine import settings

    original = settings.get_section("loader").get("max_rows")
    settings.get_section("loader")["max_rows"] = 500
    try:
        df, w = load_file(p)
        assert len(df) == 500
        assert any("sampled" in x for x in w)
        # deterministic: same seed -> same sample
        df2, _ = load_file(p)
        assert df.equals(df2)
    finally:
        settings.get_section("loader")["max_rows"] = original


def test_fingerprint_stable():
    df = pd.DataFrame({"a": [1, 2, 3]})
    assert data_fingerprint(df) == data_fingerprint(df.copy())


def test_load_bytes_csv_matches_load_file(tmp_path):
    path = tmp_path / "t.csv"
    path.write_text("a,b\n1,x\n2,y\n", encoding="utf-8")
    df1, w1 = load_file(path)
    df2, w2 = load_bytes(path.read_bytes(), path.name)
    pd.testing.assert_frame_equal(df1, df2)
    assert w1 == w2


def test_load_bytes_rejects_unsupported_type():
    with pytest.raises(LoadError):
        load_bytes(b"binary junk", "photo.png")


def test_data_row_with_nan_is_not_treated_as_header(tmp_path):
    # real bug: a NaN in an early data row made _looks_like_header demote the
    # real header into the data (seen on telemetry CSVs)
    path = tmp_path / "t.csv"
    path.write_text(
        "ts,value,status\n"
        "2024-01-01 00:00:00,,ok\n"
        "2024-01-01 01:00:00,1.5,ok\n"
        "2024-01-01 02:00:00,2.5,warn\n",
        encoding="utf-8",
    )
    df, warnings_ = load_file(path)
    assert list(df.columns) == ["ts", "value", "status"]
    assert not any("Header row moved" in w for w in warnings_)
    assert len(df) == 3
