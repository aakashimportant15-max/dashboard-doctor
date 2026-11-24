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


def test_format_fix_renders_readable_text_not_raw_dict():
    fix = {
        "fix": "wrong_dtype",
        "columns": ["TotalCharges"],
        "detail": "numeric stored as text: TotalCharges",
        "penalty": 5,
        "impact": 5.0,
    }
    txt = state.format_fix(fix)
    assert isinstance(txt, str) and "{" not in txt
    assert "wrong dtype" in txt and "TotalCharges" in txt and "+5.0 points" in txt
    # missing detail must not break the line
    assert "missing" in state.format_fix({"fix": "missing", "columns": ["a", "b"]})
    assert state.format_fix({"fix": "duplicates"})  # no columns, no detail


def test_chart_stats_text_correlation_shows_r_and_p():
    rec = {
        "stats": {
            "correlation": {"valid": True, "pearson_r": 0.62, "p_value": 0.0001},
        }
    }
    txt = state.chart_stats_text(rec)
    assert "r=0.62" in txt
    assert "p<0.001" in txt
    assert "p=p" not in txt
    assert "r=None" not in txt


def test_chart_stats_text_group_test_not_double_prefixed():
    rec = {
        "stats": {
            "group_test": {
                "valid": True,
                "p_value": 1e-12,
                "effect_size": 0.12,
                "effect_name": "eta_squared",
            }
        },
    }
    txt = state.chart_stats_text(rec)
    assert "p<0.001" in txt and "p=p" not in txt
    assert "eta_squared=0.12" in txt


def test_missing_insight_lines_readable():
    import numpy as np

    from engine import pipeline

    rng = np.random.default_rng(42)
    n = 2000
    status = rng.choice(["ok", "warn", "missing"], n, p=[0.8, 0.1, 0.1])
    df = pd.DataFrame(
        {
            "ts": pd.date_range("2024-01-01", periods=n, freq="h"),
            "value": rng.normal(50, 5, n),
            "temp": rng.normal(20, 3, n),
            "pressure": rng.normal(100, 5, n),
            "telemetry_status": status,
        }
    )
    for col in ("value", "temp", "pressure"):
        df.loc[df["telemetry_status"] == "missing", col] = np.nan
    report = pipeline.analyze(df)
    lines = state.missing_insight_lines(report)
    assert lines, "expected a missing-pattern insight"
    line = lines[0]
    assert "Missing values in 3 columns" in line
    assert "telemetry_status = missing" in line
    assert "{" not in line


def test_overview_shows_missing_pattern_card():
    import io

    import numpy as np

    rng = np.random.default_rng(42)
    n = 2000
    status = rng.choice(["ok", "warn", "missing"], n, p=[0.8, 0.1, 0.1])
    df = pd.DataFrame(
        {
            "ts": pd.date_range("2024-01-01", periods=n, freq="h"),
            "value": rng.normal(50, 5, n),
            "temp": rng.normal(20, 3, n),
            "telemetry_status": status,
        }
    )
    df.loc[df["telemetry_status"] == "missing", "value"] = np.nan
    buf = io.BytesIO()
    df.to_csv(buf, index=False)
    at = _run_app()
    at.file_uploader[0].set_value([("telemetry.csv", buf.getvalue(), "text/csv")])
    at.run()
    assert not at.exception
    cards = [s.value for s in at.success if "Data insight" in s.value]
    assert cards, "expected a Data insight card in Overview"
    assert "telemetry_status = missing" in cards[0]


def test_app_main_importable_with_only_script_dir_on_path():
    # plain `streamlit run app\main.py` must work from any working directory:
    # main.py inserts the project root into sys.path itself
    import subprocess

    main_py = ROOT / "app" / "main.py"
    code = (
        "import sys\n"
        f"sys.path = [p for p in sys.path if p != r'{ROOT}']\n"  # project root OFF the path
        f"sys.path.insert(0, r'{ROOT / 'app'}')\n"  # streamlit adds the script dir
        "import runpy\n"
        f"runpy.run_path(r'{main_py}', run_name='dd_app_test')\n"
        "print('APP_MAIN_OK')\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        cwd=str(ROOT.parent),  # deliberately NOT the project root
        timeout=180,
    )
    assert proc.returncode == 0, f"plain run failed: {proc.stderr[-500:]}"
    assert "APP_MAIN_OK" in proc.stdout
    assert "ModuleNotFoundError" not in proc.stderr


def test_streamlit_config_binds_localhost_and_disables_stats():
    cfg = (ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    assert "gatherUsageStats = false" in cfg
    assert 'address = "localhost"' in cfg


def test_export_and_apptest_on_synthetic_500k_frame():
    import io
    import time

    import numpy as np

    rng = np.random.default_rng(42)
    n = 500_000
    ts = pd.date_range("2024-01-01", periods=n, freq="5min")
    df = pd.DataFrame(
        {
            "ts": ts,
            "value": 50 + np.sin(np.arange(n) / 500) * 10 + rng.normal(0, 2, n),
            "temp": 20 + rng.normal(0, 3, n),
            "status": rng.choice(["ok", "warn", "missing"], n, p=[0.85, 0.1, 0.05]),
        }
    )
    df.loc[df["status"] == "missing", "value"] = np.nan
    buf = io.BytesIO()
    df.to_csv(buf, index=False)
    at = _run_app()
    t0 = time.perf_counter()
    at.file_uploader[0].set_value([("telemetry_500k.csv", buf.getvalue(), "text/csv")])
    at.run()
    elapsed = time.perf_counter() - t0
    assert not at.exception
    assert len(at.metric) >= 4
    titles = [s.value for s in at.subheader if s.value.startswith("Chart ")]
    assert len(titles) == 3
    # loader sampled the 500k csv to max_rows (500k == max_rows, so no sampling)
    html = at.session_state[state.K_EXPORT_HTML]
    assert isinstance(html, str) and 0 < len(html) < 5_000_000
    assert 'src="http' not in html
    md = at.session_state[state.K_EXPORT_MD]
    assert "Why these choices" in md
    assert elapsed < 300
