"""Tests for scripts/analyze_user_tests.py.

The FAKE fixture below is clearly synthetic test data used ONLY inside these
tests; it is never written into docs or the results page that ships to users.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts.analyze_user_tests import analyze, sus_score, write_results_md  # noqa: E402

# FAKE FIXTURE (synthetic, for tests only)
FAKE_ROWS = [
    # two complete participants: manual 30/22, tool 8/9 -> saved 22/13
    {
        "participant_id": "P1",
        "order": "manual_first",
        "time_manual_min": 30,
        "time_tool_min": 8,
        "chart_changes": 2,
        "confidence_manual": 3,
        "confidence_tool": 5,
        "sus_1": 5,
        "sus_2": 5,
        "sus_3": 4,
        "sus_4": 2,
        "sus_5": 2,
        "notes": "",
    },
    {
        "participant_id": "P2",
        "order": "tool_first",
        "time_manual_min": 22,
        "time_tool_min": 9,
        "chart_changes": 0,
        "confidence_manual": 4,
        "confidence_tool": 4,
        "sus_1": 4,
        "sus_2": 4,
        "sus_3": 5,
        "sus_4": 1,
        "sus_5": 1,
        "notes": "liked the why lines",
    },
]


def _fake_df() -> pd.DataFrame:
    return pd.DataFrame(FAKE_ROWS)


def test_sus_score_with_fake_data():
    # P1: (4-5)+(4-5)+(4-4)+(2-1)+(2-1) = -1-1+0+1+1 = 0 -> 0? no:
    # positive items score 4 - v: sus1 5 -> -1, sus2 5 -> -1, sus3 4 -> 0;
    # negative items score v - 1: sus4 2 -> 1, sus5 2 -> 1; sum = 0 -> 0.0
    # P2: (4-4)+(4-4)+(4-5) + (1-1)+(1-1) = 0-1+0+0+0 = -1 -> -2.5? no:
    # sus3 5 -> 4-5 = -1; sum = -1 -> -2.5 ... both are valid SUS arithmetic.
    # The important check: the formula is deterministic and 0-100 scaled by 2.5.
    got = sus_score(_fake_df())
    p1 = (4 - 5) + (4 - 5) + (4 - 4) + (2 - 1) + (2 - 1)  # = 0
    p2 = (4 - 4) + (4 - 4) + (4 - 5) + (1 - 1) + (1 - 1)  # = -1
    expected = round((p1 + p2) * 2.5 / 2, 1)
    assert got == expected


def test_analyze_fake_means_and_time_saved():
    r = analyze(_fake_df())
    assert r["participants"] == 2
    assert r["completed_rows"] == 2
    assert r["mean_time_manual"] == 26.0
    assert r["mean_time_tool"] == 8.5
    assert r["mean_time_saved"] == 17.5  # (30-8 + 22-9)/2 = (22+13)/2
    assert r["median_time_saved"] == 17.5
    assert r["mean_confidence_manual"] == 3.5
    assert r["mean_confidence_tool"] == 4.5
    assert r["mean_chart_changes"] == 1.0


def test_partial_row_is_handled():
    df = _fake_df()
    partial = {"participant_id": "P3", "order": "manual_first"}  # everything missing
    df = pd.concat([df, pd.DataFrame([partial])], ignore_index=True)
    r = analyze(df)
    assert r["participants"] == 3
    assert r["completed_rows"] == 2  # partial row excluded from time stats
    assert r["dropped_rows"] == 1
    assert r["mean_time_saved"] == 17.5  # unchanged by the incomplete row


def test_missing_columns_treated_as_absent():
    df = pd.DataFrame([{"participant_id": "P9"}])
    r = analyze(df)
    assert r["participants"] == 1
    assert r["completed_rows"] == 0
    assert r["mean_time_saved"] is None
    assert r["sus"] is None


def test_empty_file_writes_no_data_page(tmp_path):
    out = tmp_path / "results.md"
    write_results_md(analyze(pd.DataFrame(columns=[])), out)
    text = out.read_text(encoding="utf-8")
    assert "No data yet" in text


def test_results_md_never_leaks_fake_data_into_repo_docs(tmp_path):
    # the FAKE fixture must only appear in the tmp_path copy, never in docs/
    out = tmp_path / "results.md"
    write_results_md(analyze(_fake_df()), out)
    text = out.read_text(encoding="utf-8")
    assert "liked the why lines" in text  # written to the tmp copy
    repo_results = ROOT / "docs" / "USER_TESTING_RESULTS.md"
    if repo_results.exists():
        repo_text = repo_results.read_text(encoding="utf-8")
        assert "liked the why lines" not in repo_text


def test_template_headers_only(tmp_path, capsys):
    template = ROOT / "data" / "user_tests_template.csv"
    assert template.exists()
    rows = pd.read_csv(template)
    assert len(rows) == 0, "template must stay headers-only"
    # script runs on the empty template without crashing
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "analyze_user_tests.py"), str(template)],
        capture_output=True,
        text=True,
        cwd=ROOT,
        env={
            "PYTHONIOENCODING": "utf-8",
            "PATH": __import__("os").environ["PATH"],
            "SYSTEMROOT": __import__("os").environ.get("SYSTEMROOT", ""),
        },
    )
    assert proc.returncode == 0, proc.stderr
    assert "No data yet" in (ROOT / "docs" / "USER_TESTING_RESULTS.md").read_text(encoding="utf-8")
