"""Export section: offline HTML, PNG (kaleido, optional), JSON report, markdown."""

from __future__ import annotations

import streamlit as st

from app import state


def render() -> None:
    state.init_session()
    if not state.has_analysis():
        st.info("Upload a file first (Upload tab).")
        return
    df = st.session_state[state.K_DF]
    report = st.session_state[state.K_REPORT]
    configs = st.session_state[state.K_CONFIGS] or []

    # build exports eagerly so tests can inspect them via session state
    html = state.build_export_html(df, configs)
    st.session_state[state.K_EXPORT_HTML] = html
    markdown = state.build_markdown_report(report, df)
    st.session_state[state.K_EXPORT_MD] = markdown
    st.session_state[state.K_EXPORT_JSON] = state.build_export_json(report)

    # one-click FULL dashboard (KPI cards + charts + reasons + stats +
    # insights + design checks in a single HTML)
    full = state.build_full_dashboard_html(report, df, configs)
    st.session_state[state.K_EXPORT_FULL] = full
    st.download_button(
        f"Download FULL dashboard (single HTML, {len(full):,} bytes)",
        data=full,
        file_name="full_dashboard.html",
        mime="text/html",
        key="dd_dl_full",
    )
    checks = report.get("dashboard_warnings") or []
    if checks:
        with st.expander(f"Design checks ({len(checks)})"):
            for w in checks:
                st.markdown(f"- **{w.get('rule')}**: {w.get('message')} → {w.get('suggested_fix')}")

    st.download_button(
        "Download HTML (offline, plotly.js inlined)",
        data=html,
        file_name="dashboard.html",
        mime="text/html",
        key="dd_dl_html",
    )
    st.caption(f"HTML export size: {len(html):,} bytes; no external scripts, fully offline.")

    pngs = state.export_png(df, configs)
    if pngs:
        st.session_state[state.K_EXPORT_PNG] = pngs
        st.download_button(
            f"Download PNG ({len(pngs)} chart(s), kaleido)",
            data=list(pngs.values())[0],
            file_name=list(pngs.keys())[0],
            mime="image/png",
            key="dd_dl_png",
        )
    else:
        st.info("PNG export unavailable — install the optional `kaleido` package for PNG exports.")

    st.download_button(
        "Download JSON report",
        data=st.session_state[state.K_EXPORT_JSON],
        file_name="report.json",
        mime="application/json",
        key="dd_dl_json",
    )
    st.download_button(
        "Download 'Why these choices' (Markdown)",
        data=markdown,
        file_name="why_these_choices.md",
        mime="text/markdown",
        key="dd_dl_md",
    )
    with st.expander("Preview: Why these choices"):
        st.markdown(markdown)
