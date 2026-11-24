"""Upload section: file picker, sheet/target/measure/audience selectors."""

from __future__ import annotations

from typing import Any

import streamlit as st

from app import state


def render() -> None:
    """Upload flow. On every rerun, re-analyze from the in-memory file bytes."""
    state.init_session()
    if st.session_state[state.K_ERROR]:
        st.error(st.session_state[state.K_ERROR])
    limit_mb = state.upload_limit_mb()
    file = st.file_uploader(
        f"Upload a CSV or Excel file (.csv, .xlsx, .xls) — processed in memory only "
        f"(up to {limit_mb} MB)",
        type=["csv", "xlsx", "xls"],
        key="dd_uploader",
        help=(
            f"Upload limit: {limit_mb} MB. CSV files above "
            f"{state._large_csv_mb():g} MB are read in chunks and deterministically "
            "sampled; Excel files above 100 MB should be exported to CSV. "
            "Nothing is written to disk."
        ),
    )

    sheets = state.sheet_options(file)
    if sheets:
        chosen = st.selectbox("Sheet", sheets, key="dd_sheet_select")
        if chosen != st.session_state[state.K_SHEET]:
            st.session_state[state.K_SHEET] = chosen
            st.session_state[state.K_REPORT] = None

    df_loaded = st.session_state[state.K_DF]
    columns = list(df_loaded.columns) if df_loaded is not None else []
    col_target, col_measure, col_aud = st.columns(3)
    with col_target:
        target = st.selectbox("Target column (optional)", ["(auto)"] + columns, key="dd_target_sel")
    with col_measure:
        measure = st.selectbox(
            "Main measure (optional)", ["(auto)"] + columns, key="dd_measure_sel"
        )
    with col_aud:
        audience = st.radio("Audience", list(state.AUDIENCES), horizontal=True, key="dd_aud_sel")

    params = (
        target if target != "(auto)" else None,
        measure if measure != "(auto)" else None,
        audience,
    )
    changed = params != (
        st.session_state[state.K_TARGET],
        st.session_state[state.K_MEASURE],
        st.session_state[state.K_AUDIENCE],
    )
    if changed and st.session_state[state.K_DF] is not None and file is not None:
        st.session_state[state.K_TARGET] = params[0]
        st.session_state[state.K_MEASURE] = params[1]
        st.session_state[state.K_AUDIENCE] = params[2]
        st.session_state[state.K_REPORT] = None  # force re-analysis below

    if file is None:
        st.info(
            "Privacy: files stay in memory, nothing is written to disk, and nothing leaves your machine."
        )
        return

    # keep the raw bytes around in session state for cached re-analysis
    if (
        st.session_state.get("dd_file_bytes") is None
        or st.session_state.get("dd_file_name") != file.name
    ):
        st.session_state["dd_file_bytes"] = file.getvalue()
        st.session_state["dd_file_name"] = file.name

    needs_analysis = (
        st.session_state[state.K_REPORT] is None
        or st.session_state.get("dd_analyzed_name") != file.name
        or st.session_state.get("dd_analyzed_params") != params
    )
    if needs_analysis and st.session_state[state.K_ERROR] is None:
        st.session_state[state.K_TARGET] = params[0]
        st.session_state[state.K_MEASURE] = params[1]
        st.session_state[state.K_AUDIENCE] = params[2]
        with st.spinner("Reading large file, sampling..."):
            state.analyze_current(st.session_state["dd_file_bytes"], file.name)
        st.session_state["dd_analyzed_name"] = file.name
        st.session_state["dd_analyzed_params"] = params
        st.rerun()
