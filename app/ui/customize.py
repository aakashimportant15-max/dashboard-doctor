"""Customize section: per-chart edits, palette, live preview, undo/redo, apply fixes."""

from __future__ import annotations

import streamlit as st

from app import state
from engine import renderer
from engine.config_schema import ChartConfig

CHART_TYPES = ("bar", "horizontal_bar", "pie", "line", "scatter", "histogram", "box", "heatmap")
AGGS = ("mean", "sum", "count", "rate", "median", "min", "max")


def render() -> None:
    state.init_session()
    if not state.has_analysis():
        st.info("Upload a file first (Upload tab).")
        return
    df = st.session_state[state.K_DF]
    report = st.session_state[state.K_REPORT]
    configs = st.session_state[state.K_CONFIGS]
    if not configs:
        st.info("No charts to customize.")
        return
    columns = list(df.columns)

    c_undo, c_redo, c_fix = st.columns(3)
    if c_undo.button("↩ Undo", disabled=not state.can_undo(), key="dd_undo"):
        state.undo()
        st.rerun()
    if c_redo.button("↪ Redo", disabled=not state.can_redo(), key="dd_redo"):
        state.redo()
        st.rerun()
    if c_fix.button("🩺 Apply all fixes", key="dd_apply_fixes"):
        state.apply_all_fixes()
        st.rerun()

    titles = [f"{i + 1}. {(c.get('title') or c.get('chart', '?'))}" for i, c in enumerate(configs)]
    sel = st.selectbox(
        "Chart to edit", range(len(titles)), format_func=lambda i: titles[i], key="dd_chart_sel"
    )
    cfg = configs[sel]

    left, right = st.columns(2)
    with left:
        new_chart = st.selectbox(
            "Chart type",
            list(CHART_TYPES),
            key=f"dd_type_{sel}",
            index=(
                list(CHART_TYPES).index(cfg.get("chart", "bar"))
                if cfg.get("chart") in CHART_TYPES
                else 0
            ),
        )
        new_x = st.selectbox(
            "x column",
            ["(none)"] + columns,
            key=f"dd_x_{sel}",
            index=(["(none)"] + columns).index(cfg.get("x")) if cfg.get("x") in columns else 0,
        )
        new_y = st.selectbox(
            "y column",
            ["(none)"] + columns,
            key=f"dd_y_{sel}",
            index=(["(none)"] + columns).index(cfg.get("y")) if cfg.get("y") in columns else 0,
        )
        new_agg = st.selectbox(
            "Aggregation",
            list(AGGS),
            key=f"dd_agg_{sel}",
            index=list(AGGS).index(cfg.get("agg")) if cfg.get("agg") in AGGS else 0,
        )
    with right:
        new_sort = st.selectbox(
            "Sort",
            ["none", "asc", "desc"],
            key=f"dd_sort_{sel}",
            index=["none", "asc", "desc"].index(cfg.get("sort") or "none"),
        )
        new_palette = st.selectbox(
            "Palette (colorblind-safe ✔ marked)",
            ["default", "colorblind ✔", "cividis ✔", "viridis ✔"],
            key=f"dd_pal_{sel}",
        )
        filter_col = st.selectbox("Filter column", ["(none)"] + columns, key=f"dd_fcol_{sel}")
        filter_vals = st.text_input("Filter values (comma-separated)", key=f"dd_fval_{sel}")
        new_title = st.text_input("Title", value=cfg.get("title") or "", key=f"dd_title_{sel}")
        new_trendline = st.checkbox(
            "Trendline (scatter charts only; drawn when |r| > 0.5)",
            value=bool(cfg.get("trendline")),
            key=f"dd_trend_{sel}",
        )
        new_top_n = st.slider(
            "Top-N groups (0 = show all)",
            min_value=0,
            max_value=50,
            value=int(cfg.get("top_n") or 0),
            key=f"dd_topn_{sel}",
            help="Keep only the N largest groups; the rest are re-aggregated into 'Others'.",
        )

    if st.button("Update chart", key=f"dd_update_{sel}"):
        updated = dict(cfg)
        updated["chart"] = new_chart
        updated["x"] = None if new_x == "(none)" else new_x
        updated["y"] = None if new_y == "(none)" else new_y
        updated["agg"] = new_agg if new_y != "(none)" else None
        updated["sort"] = None if new_sort == "none" else new_sort
        updated["palette"] = new_palette.split(" ")[0]
        if new_title:
            updated["title"] = new_title
        else:
            updated["title"] = None
        if filter_col != "(none)" and filter_vals.strip():
            values = [v.strip() for v in filter_vals.split(",") if v.strip()]
            updated["filters"] = {filter_col: values}
        else:
            updated["filters"] = {}
        # trendline is scatter-only (ChartConfig.validate rejects it elsewhere)
        updated["trendline"] = bool(new_trendline and new_chart == "scatter")
        updated["top_n"] = new_top_n if new_top_n >= 1 else None
        # config history: replace, snapshot for undo/redo
        new_configs = [dict(c) for c in configs]
        new_configs[sel] = updated
        state.set_configs(new_configs, push_history=True)
        st.rerun()

    st.subheader("Live preview")
    try:
        fig = renderer.render(df, cfg)
        st.plotly_chart(fig, width="stretch", key=f"dd_prev_{sel}")
    except Exception as exc:
        st.warning(f"Preview failed: {type(exc).__name__} — check the chart settings.")
