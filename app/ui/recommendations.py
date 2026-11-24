"""Recommendations section: top-3 chart gallery with reasons and statistics."""

from __future__ import annotations

import streamlit as st

from app import state
from engine import renderer


def render() -> None:
    state.init_session()
    if not state.has_analysis():
        st.info("Upload a file first (Upload tab).")
        return
    df = st.session_state[state.K_DF]
    report = st.session_state[state.K_REPORT]
    charts = report.get("charts", [])
    if not charts:
        st.info("No chart recommendations were produced.")
        return
    for i, rec in enumerate(charts[:3], start=1):
        cfg = rec["config"]
        st.subheader(f"Chart {i} — {cfg.get('title') or rec.get('chart')}")
        st.caption(
            f"{rec.get('chart')} · score {rec.get('score')} · role {rec.get('role')} · "
            f"why: {rec.get('reason')}"
        )
        try:
            fig = renderer.render(df, cfg)
            st.plotly_chart(fig, width="stretch", key=f"dd_rec_plot_{i}")
        except Exception as exc:
            st.warning(f"Could not render chart {i}: {type(exc).__name__}")
        stats_txt = state.chart_stats_text(rec)
        if stats_txt:
            st.markdown(f"**Statistics:** {stats_txt}")
        insights = state.insights_text(rec)
        if insights:
            st.markdown("**Insights:**")
            for ins in insights:
                st.markdown(f"- {ins}")
        warns = rec.get("design_warnings") or []
        if warns:
            with st.expander(f"Design warnings ({len(warns)})"):
                for w in warns:
                    st.markdown(
                        f"- **{w.get('rule')}** ({w.get('severity')}): {state.format_design_warning(w)}"
                    )
        st.divider()
