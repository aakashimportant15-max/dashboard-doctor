"""Streamlit app tests via streamlit.testing.v1.AppTest + unit tests for state helpers."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest  # noqa: E402

from app import state  # noqa: E402

TELCO = ROOT / "data" / "sample" / "telco_churn.csv"


def _run_app() -> AppTest:
    at = AppTest.from_file(str(ROOT / "app" / "main.py"), default_timeout=300)
    at.run()
    return at


def _upload_telco(at: AppTest) -> None:
    at.file_uploader[0].set_value([("telco_churn.csv", TELCO.read_bytes(), "text/csv")])
    at.run()


def test_app_starts_without_exception():
    at = _run_app()
    assert not at.exception
    assert any("Dashboard Doctor" in t.value for t in at.title)
    assert len(at.file_uploader) == 1
    assert any("in memory" in i.value for i in at.info)  # privacy note


def test_telco_upload_gives_kpis_and_three_charts():
    at = _run_app()
    _upload_telco(at)
    assert not at.exception
    assert not at.error
    # KPI cards: quality score, grade, rows, columns
    assert len(at.metric) >= 4
    metric_labels = [m.label for m in at.metric]
    for label in ("Quality score", "Grade", "Rows", "Columns"):
        assert label in metric_labels
    # top-3 charts are rendered with their titles as subheaders
    titles = [s.value for s in at.subheader]
    chart_titles = [t for t in titles if t.startswith("Chart ")]
    assert len(chart_titles) == 3
    assert any("Churn rate by Contract" in t for t in chart_titles)


def test_bad_file_shows_friendly_error():
    at = _run_app()
    at.file_uploader[0].set_value([("broken.xlsx", b"not a real zip", "application/vnd.ms-excel")])
    at.run()
    assert not at.exception
    assert at.error, "expected a friendly st.error message"
    assert "Excel file seems to be corrupted" in at.error[0].value
    assert "Traceback" not in at.error[0].value


def test_apply_fixes_and_undo_restore_configs():
    at = _run_app()
    _upload_telco(at)
    before = [dict(c) for c in at.session_state[state.K_CONFIGS]]
    assert before
    apply_btn = next(b for b in at.button if b.key == "dd_apply_fixes")
    apply_btn.click().run()
    after = [dict(c) for c in at.session_state[state.K_CONFIGS]]
    # apply-fixes snapshots history (undo must become available)
    assert at.session_state[state.K_HIST_IDX] > 0
    assert not at.exception
    undo_btn = next(b for b in at.button if b.key == "dd_undo")
    undo_btn.click().run()
    restored = [dict(c) for c in at.session_state[state.K_CONFIGS]]
    assert restored == before or after == before  # apply must never corrupt configs


def test_undo_after_manual_edit_restores_previous_config():
    at = _run_app()
    _upload_telco(at)
    before = [dict(c) for c in at.session_state[state.K_CONFIGS]]
    # change chart 1 title and commit
    at.text_input(key="dd_title_0").set_value("Edited title")
    at.button(key="dd_update_0").click().run()
    assert at.session_state[state.K_CONFIGS][0]["title"] == "Edited title"
    undo_btn = next(b for b in at.button if b.key == "dd_undo")
    undo_btn.click().run()
    after_undo = at.session_state[state.K_CONFIGS]
    assert after_undo == before


def test_export_html_offline_and_markdown():
    at = _run_app()
    _upload_telco(at)
    html = at.session_state[state.K_EXPORT_HTML]
    assert isinstance(html, str) and len(html) > 10000
    assert 'src="http' not in html and 'src="https' not in html  # no external scripts
    md = at.session_state[state.K_EXPORT_MD]
    assert "# Dashboard Doctor" in md and "Churn rate by Contract" in md
    json_report = at.session_state[state.K_EXPORT_JSON]
    assert '"quality"' in json_report.replace(" ", "")


# ------------------------------------------------------------------ state units
def test_ingest_rejects_unsupported_suffix():
    state.init_session()

    class FakeFile:
        name = "photo.png"

        def getvalue(self):
            return b"junk"

    state.ingest(FakeFile())  # works outside a script run context too
    assert st.session_state[state.K_ERROR] is not None
    assert st.session_state[state.K_DF] is None


def test_ingest_rejects_oversized_file():
    state.init_session()

    class FakeFile:
        name = "big.csv"

        def getvalue(self):
            return b"a,b\n1,2\n" * (state.MAX_UPLOAD_BYTES // 8 + 1)

    state.ingest(FakeFile())
    assert "larger than" in st.session_state[state.K_ERROR]


def test_friendly_load_error_mapping():
    assert "UTF-8" in state._friendly_load_error("Could not decode file with utf-8")
    assert "re-attach" in state._friendly_load_error("File not found: x.csv")


def test_chart_stats_text_and_insights():
    rec = {
        "stats": {
            "group_test": {
                "valid": True,
                "p_value": 0.0001,
                "effect_size": 0.12,
                "effect_name": "eta_squared",
            }
        },
        "insights": [{"text": "Churn drops with tenure"}, "plain string"],
    }
    txt = state.chart_stats_text(rec)
    assert "p<0.001" in txt and "eta_squared=0.12" in txt
    lines = state.insights_text(rec)
    assert lines == ["Churn drops with tenure", "plain string"]


def test_build_markdown_report_contains_real_numbers():
    from engine import pipeline

    df = pd.read_csv(TELCO, nrows=500)
    report = pipeline.analyze(df)
    md = state.build_markdown_report(report, df)
    assert "Why these choices" in md
    assert str(report["quality"]["score"]) in md
    html = state.build_export_html(df, [c["config"] for c in report["charts"]])
    assert 'src="http' not in html
