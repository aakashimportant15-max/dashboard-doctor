"""Messy-file tests: every file in data/messy must analyze without raising."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from engine import pipeline

MESSY = Path(__file__).resolve().parent.parent / "data" / "messy"
MESSY_FILES = sorted(p for p in MESSY.glob("*") if p.is_file()) if MESSY.exists() else []


def test_messy_folder_exists():
    assert MESSY.exists(), "run scripts/make_messy_data.py first"
    assert len(MESSY_FILES) >= 17


@pytest.mark.parametrize("path", MESSY_FILES, ids=lambda p: p.name)
def test_messy_file_analyzes_without_crash(path):
    report = pipeline.analyze(path)
    assert isinstance(report, dict)
    assert "meta" in report and "timings" in report
    json.dumps(report)


def test_100k_rows_fast():
    big = MESSY / "large_100k_rows.csv"
    pipeline.clear_cache()
    start = time.perf_counter()
    report = pipeline.analyze(big)
    elapsed = time.perf_counter() - start
    assert elapsed < 10, f"100k rows took {elapsed:.2f}s (>10s)"
    assert report["profile"]["dataset"]["rows"] == 100000


def test_empty_file_degrades():
    report = pipeline.analyze(MESSY / "empty_file.csv")
    assert isinstance(report, dict)


def test_header_only_degrades():
    report = pipeline.analyze(MESSY / "header_only.csv")
    assert isinstance(report, dict)
    assert report["profile"].get("dataset", {}).get("rows", 0) == 0


def test_multi_sheet_used():
    report = pipeline.analyze(MESSY / "multi_sheet.xlsx")
    assert report["charts"], "first non-empty sheet should be used"
    assert any("Multiple sheets" in w for w in report["warnings"])


def test_title_rows_detected():
    report = pipeline.analyze(MESSY / "title_rows_above_header.csv")
    assert any("Header row" in w for w in report["warnings"])
    assert report["charts"]


def test_business_logic_flagged():
    report = pipeline.analyze(MESSY / "negative_age_future_date.csv")
    assert "business" in report["quality"]["penalties"]


def test_inconsistent_text_flagged():
    report = pipeline.analyze(MESSY / "inconsistent_text.csv")
    assert "inconsistent" in report["quality"]["penalties"]


def test_latin1_encoded():
    report = pipeline.analyze(MESSY / "latin1_encoded.csv")
    assert any("latin-1" in w for w in report["warnings"])
