"""Overview section: quality score, fixes, KPI cards, PII banner, warnings."""

from __future__ import annotations

import streamlit as st

from engine import pii

from app import state


def render() -> None:
    state.init_session()
    if not state.has_analysis():
        st.info("Upload a file first (Upload tab).")
        return
    report = st.session_state[state.K_REPORT]
    quality = report.get("quality", {})
    meta = report.get("meta", {})

    note = state.sample_note(report)
    if note:
        st.info(f"ℹ️ {note}")

    pii_findings = state.detect_pii_findings(st.session_state[state.K_DF])
    if pii_findings:
        lines = pii.pii_banner_lines(pii_findings)
        st.warning(
            "⚠️ This dataset may contain personal information. It is processed "
            "locally in memory only and never leaves your machine.\n\n"
            + "\n".join(f"- {ln}" for ln in lines)
        )
        masked = st.session_state.get("dd_masked") or {}
        if masked:
            st.info(
                f"✅ Masked column(s) {', '.join(masked['columns'])} ({masked['method']} mask) "
                "before analysis, charts and export."
            )
        else:
            b1, b2 = st.columns(2)
            cols = [f["column"] for f in pii_findings]
            if b1.button("Mask these columns (partial)", key="dd_mask_partial"):
                state.apply_pii_masking(cols, method="partial")
                st.rerun()
            if b2.button("Mask these columns (hash)", key="dd_mask_hash"):
                state.apply_pii_masking(cols, method="hash")
                st.rerun()

    score, grade = quality.get("score", "n/a"), quality.get("grade", "n/a")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Quality score", score, help="Data quality out of 100 (penalties per issue)")
    c2.metric("Grade", grade)
    c3.metric("Rows", f"{meta.get('rows', len(st.session_state[state.K_DF])):,}")
    c4.metric("Columns", meta.get("cols", st.session_state[state.K_DF].shape[1]))

    st.subheader("Data fixes")
    fixes = quality.get("fixes") or []
    if fixes:
        for fx in fixes:
            st.markdown(f"- {state.format_fix(fx)}")
    else:
        st.markdown("- None needed — the dataset passed all checks.")

    missing_lines = state.missing_insight_lines(report)
    if missing_lines:
        st.success(
            "💡 **Data insight:** " + " · ".join(missing_lines),
            icon=None,
        )

    st.subheader("Loader / profile warnings")
    warnings = st.session_state[state.K_WARN] or []
    if warnings:
        for w in warnings:
            st.info(w)
    else:
        st.markdown("- No loader warnings.")
