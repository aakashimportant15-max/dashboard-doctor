"""Dashboard Doctor — privacy-first Streamlit app (100% offline)."""

from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="Dashboard Doctor", page_icon="🩺", layout="wide")

from app import state  # noqa: E402
from app.ui import customize, export, overview, recommendations, upload  # noqa: E402

state.init_session()
st.title("🩺 Dashboard Doctor")
st.caption("Rule-based chart advice · processed in memory · 100% offline")

tabs = st.tabs(["Upload", "Overview", "Recommendations", "Customize", "Export"])
with tabs[0]:
    upload.render()
with tabs[1]:
    overview.render()
with tabs[2]:
    recommendations.render()
with tabs[3]:
    customize.render()
with tabs[4]:
    export.render()
