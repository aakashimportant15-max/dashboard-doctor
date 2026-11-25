"""App state + engine wiring: in-memory ingest, analysis, config history, exports.

All uploaded files are processed strictly in memory (engine.loader.load_bytes);
nothing is ever written to disk, and no cell values are ever logged.
"""

from __future__ import annotations

import copy
import json
from typing import Any

import pandas as pd
import streamlit as st

from engine import (
    chart_rules,
    design_rules,
    insights,
    loader,
    pii,
    pipeline,
    renderer,
    settings as engine_settings,
    stats_tests,
)

# keys used in st.session_state
K_DF = "dd_df"
K_FILE = "dd_file_name"
K_WARN = "dd_warnings"
K_ERROR = "dd_error"
K_REPORT = "dd_report"
K_SHEET = "dd_sheet"
K_TARGET = "dd_target"
K_MEASURE = "dd_measure"
K_AUDIENCE = "dd_audience"
K_CONFIGS = "dd_configs"
K_HISTORY = "dd_history"
K_HIST_IDX = "dd_history_idx"
K_EXPORT_HTML = "dd_export_html"
K_EXPORT_MD = "dd_export_md"
K_EXPORT_JSON = "dd_export_json"
K_EXPORT_PNG = "dd_export_png"
K_EXPORT_FULL = "dd_export_full"

MAX_UPLOAD_BYTES = 50 * 1024 * 1024  # legacy fallback; real limit comes from rules.yaml

SUPPORTED_SUFFIXES = (".csv", ".xlsx", ".xls")

AUDIENCES = ("analyst", "executive")


def upload_limit_mb() -> int:
    """Upload cap in MB, read from config/rules.yaml (loader.max_upload_mb)."""
    return int(engine_settings.get("max_upload_mb", 600, section="loader"))


def _large_csv_mb() -> float:
    """CSV chunking threshold in MB (loader.chunk_threshold_mb)."""
    return float(engine_settings.get("chunk_threshold_mb", 100, section="loader"))


def sample_note(report: dict[str, Any] | None) -> str | None:
    """'Analysed a 500,000-row sample of 1,487,712 rows.' when sampling happened."""
    if not report:
        return None
    import re as _re

    for w in report.get("warnings", []):
        m = _re.search(r"File has (\d+) rows, above the limit of (\d+)", str(w))
        if m:
            return f"Analysed a {int(m.group(2)):,}-row sample of {int(m.group(1)):,} rows."
    return None


# ---------------------------------------------------------------- session init
def init_session() -> None:
    """Create every session key once (idempotent; AppTest-safe)."""
    defaults: dict[str, Any] = {
        K_DF: None,
        K_FILE: None,
        K_WARN: [],
        K_ERROR: None,
        K_REPORT: None,
        K_SHEET: None,
        K_TARGET: None,
        K_MEASURE: None,
        K_AUDIENCE: "analyst",
        K_CONFIGS: None,
        K_HISTORY: [],
        K_HIST_IDX: -1,
        K_EXPORT_HTML: None,
        K_EXPORT_MD: None,
        K_EXPORT_JSON: None,
        K_EXPORT_PNG: None,
        K_EXPORT_FULL: None,
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def has_analysis() -> bool:
    return st.session_state[K_REPORT] is not None and st.session_state[K_DF] is not None


# ---------------------------------------------------------------------- ingest
def ingest(file: Any) -> None:
    """Process an uploaded file fully in memory; sets df/warnings/error keys.

    `file` is a Streamlit UploadedFile (needs .name, .getvalue()). Never writes
    to disk; never logs or echoes cell values.
    """
    st.session_state[K_ERROR] = None
    if file is None:
        return
    name = getattr(file, "name", "") or ""
    suffix = name[name.rfind(".") :].lower() if "." in name else ""
    if suffix not in SUPPORTED_SUFFIXES:
        st.session_state[K_ERROR] = (
            f"Unsupported file type '{suffix or name}'. Please upload a CSV or Excel "
            "file (.csv, .xlsx, .xls)."
        )
        return
    data = file.getvalue()  # bytes stay in memory only
    limit_mb = upload_limit_mb()
    if len(data) > limit_mb * 1024 * 1024:
        st.session_state[K_ERROR] = (
            f"File is larger than the {limit_mb} MB upload limit "
            f"({len(data) / (1024 * 1024):.0f} MB). Please upload a smaller file "
            "or sample it before uploading."
        )
        return
    try:
        df, warnings = loader.load_bytes(data, name, sheet=st.session_state[K_SHEET])
    except loader.LoadError as exc:
        st.session_state[K_ERROR] = _friendly_load_error(str(exc))
        return
    if df is None or df.empty:
        st.session_state[K_ERROR] = (
            "The file appears to be empty or has no readable data rows. "
            "Check that row 1 contains column names."
        )
        return
    st.session_state[K_DF] = df
    st.session_state[K_FILE] = name
    st.session_state[K_WARN] = list(warnings)
    st.session_state[K_ERROR] = None


def _friendly_load_error(message: str) -> str:
    """Translate loader errors into short, user-facing text (no cell values)."""
    if "File not found" in message:
        return "The file could not be read. Please re-attach it and try again."
    if "too large" in message:  # oversize Excel: the loader message is already friendly
        return message
    if "Cannot open Excel" in message or "Cannot read sheet" in message:
        return "The Excel file seems to be corrupted or password-protected. Try re-saving it."
    if "Could not decode" in message:
        return "The file encoding is not supported (tried UTF-8 and latin-1). Re-save as UTF-8 CSV."
    if "Unsupported file type" in message:
        return "Unsupported file type. Please upload a CSV or Excel file."
    return f"Could not load the file: {message.splitlines()[0][:200]}"


def sheet_options(file: Any) -> list[str]:
    """Sheet names for Excel uploads (empty list otherwise)."""
    if file is None:
        return []
    name = (getattr(file, "name", "") or "").lower()
    if not name.endswith((".xlsx", ".xls")):
        return []
    try:
        import io

        return list(pd.ExcelFile(io.BytesIO(file.getvalue())).sheet_names)
    except Exception:
        return []


# -------------------------------------------------------------------- analysis
@st.cache_data(show_spinner="Analyzing data...", max_entries=8)
def _analyze_cached(
    data: bytes,
    name: str,
    sheet: str | None,
    target: str | None,
    measure: str | None,
    audience: str,
) -> tuple[pd.DataFrame, list[str], dict[str, Any] | None]:
    """Cached full pipeline over in-memory bytes (st.cache_data on memory only)."""
    df, warnings = loader.load_bytes(data, name, sheet=sheet)
    report = pipeline.analyze(df, target=target, measure=measure, audience=audience)
    warnings = list(warnings) + [w for w in report.get("warnings", []) if w not in warnings]
    # keep the loader warnings (incl. the sampling note) inside the report so
    # exports and sample_note() see them
    report.setdefault("warnings", [])
    report["warnings"] = [w for w in warnings if w not in report["warnings"]]
    report = copy.deepcopy(report)
    return df, warnings, report


def analyze_current(data: bytes, name: str) -> None:
    """Run (or fetch cached) analysis for the current session parameters."""
    limit_mb = upload_limit_mb()
    if len(data) > limit_mb * 1024 * 1024:
        st.session_state[K_ERROR] = (
            f"File is larger than the {limit_mb} MB upload limit "
            f"({len(data) / (1024 * 1024):.0f} MB). Please upload a smaller file "
            "or sample it before uploading."
        )
        return
    try:
        df, warnings, report = _analyze_cached(
            data,
            name,
            st.session_state[K_SHEET],
            st.session_state[K_TARGET],
            st.session_state[K_MEASURE],
            st.session_state[K_AUDIENCE],
        )
    except loader.LoadError as exc:
        st.session_state[K_ERROR] = _friendly_load_error(str(exc))
        return
    except Exception as exc:  # unreadable content: show a friendly message, never crash
        st.session_state[K_ERROR] = (
            f"Could not analyze the file ({type(exc).__name__}). "
            "Try re-saving it as a plain CSV and uploading again."
        )
        return
    st.session_state[K_DF] = df
    st.session_state[K_FILE] = name
    st.session_state[K_WARN] = warnings
    st.session_state[K_REPORT] = report
    if report is None or not report.get("charts"):
        st.session_state[K_ERROR] = (
            "Analysis produced no charts. The dataset may have too few usable columns."
        )
        return
    st.session_state[K_ERROR] = None
    configs = [dict(c["config"]) for c in report["charts"]]
    set_configs(configs, push_history=True)


# ------------------------------------------------------------- config history
def set_configs(configs: list[dict[str, Any]], push_history: bool = True) -> None:
    """Store the current chart configs; optionally snapshot for undo/redo."""
    st.session_state[K_CONFIGS] = copy.deepcopy(configs)
    if push_history:
        history: list[Any] = list(st.session_state[K_HISTORY])
        idx = int(st.session_state[K_HIST_IDX])
        del history[idx + 1 :]
        history.append(copy.deepcopy(configs))
        st.session_state[K_HISTORY] = history
        st.session_state[K_HIST_IDX] = len(history) - 1


def undo() -> None:
    idx = int(st.session_state.get(K_HIST_IDX, -1))
    history: list[Any] = st.session_state[K_HISTORY]
    if idx > 0:
        idx -= 1
        st.session_state[K_HIST_IDX] = idx
        st.session_state[K_CONFIGS] = copy.deepcopy(history[idx])


def redo() -> None:
    idx = int(st.session_state.get(K_HIST_IDX, -1))
    history: list[Any] = st.session_state[K_HISTORY]
    if idx < len(history) - 1:
        idx += 1
        st.session_state[K_HIST_IDX] = idx
        st.session_state[K_CONFIGS] = copy.deepcopy(history[idx])


def can_undo() -> bool:
    return int(st.session_state.get(K_HIST_IDX, -1)) > 0


def can_redo() -> bool:
    return int(st.session_state.get(K_HIST_IDX, -1)) < len(st.session_state.get(K_HISTORY, [])) - 1


def apply_all_fixes() -> None:
    """Run design_rules.apply_fixes over every current chart config."""
    df = st.session_state.get(K_DF)
    report = st.session_state.get(K_REPORT)
    if df is None or report is None or st.session_state.get(K_CONFIGS) is None:
        return
    profile = report.get("profile", {})
    fixed: list[dict[str, Any]] = []
    for cfg_dict in st.session_state.get(K_CONFIGS) or []:
        from engine.config_schema import ChartConfig

        cfg = ChartConfig.from_dict(cfg_dict)
        warnings = design_rules.check_design(
            cfg, df, profile, audience=st.session_state[K_AUDIENCE]
        )
        fixed.append(design_rules.apply_fixes(cfg, warnings).to_dict())
    set_configs(fixed, push_history=True)


# --------------------------------------------------------------- presentation
def chart_stats_text(rec: dict[str, Any]) -> str:
    """Human text for a chart's statistics (p-value, effect size, correlation)."""
    stats = rec.get("stats") or {}
    parts: list[str] = []
    group_test = stats.get("group_test") or {}
    correlation = stats.get("correlation") or {}
    test = group_test if group_test.get("valid") else correlation
    if test.get("valid") and test.get("p_value") is not None:
        # format_p_value already emits 'p<0.001' / 'p=0.0123' - never prefix it
        parts.append(stats_tests.format_p_value(test["p_value"]))
    if group_test.get("valid") and group_test.get("effect_size") is not None:
        parts.append(f"{group_test.get('effect_name', 'effect')}={group_test['effect_size']}")
    if correlation.get("valid"):
        r = correlation.get("pearson_r")
        if r is not None:
            rp = correlation.get("p_value")
            parts.append(
                f"r={r} ({stats_tests.format_p_value(rp)})" if rp is not None else f"r={r}"
            )
    if stats.get("top_share") is not None:
        parts.append(f"top share={round(stats['top_share'] * 100, 1)}%")
    if rec.get("significant_but_weak"):
        parts.append("statistically significant but weak (small effect size)")
    return ", ".join(parts) if parts else "no significance test for this chart type"


def format_fix(fix: dict[str, Any]) -> str:
    """Concise one-line fix text: name, columns (max 4, then +N), points gained.

    Never duplicates the column list: if the detail already names the columns
    (e.g. 'outliers in: a, b'), the 'on <columns>' prefix is dropped.
    """
    name = str(fix.get("fix") or "fix").replace("_", " ")
    columns = fix.get("columns") or []
    detail = str(fix.get("detail") or "").strip()
    impact = fix.get("impact")
    points = f" (+{impact} points)" if isinstance(impact, (int, float)) else ""
    col_names = [str(c) for c in columns] if isinstance(columns, (list, tuple)) else []
    d_low = detail.lower()
    if col_names and all(c.lower() in d_low for c in col_names):
        # the detail already carries the columns - never say them twice,
        # and still cap the list at 4 names + "+N more"
        lead = detail
        for prefix in (f"{name} in:", f"{name}:"):
            if lead.lower().startswith(prefix.lower()):
                lead = lead[len(prefix) :].strip()
                break
        if lead != detail:
            shown = col_names[:4]
            more = f" (+{len(col_names) - 4} more)" if len(col_names) > 4 else ""
            return f"{name}: {', '.join(shown)}{more}{points}"
        return f"{name}: {detail}{points}"
    cols = ""
    if col_names:
        shown = col_names[:4]
        more = f" (+{len(col_names) - 4} more)" if len(col_names) > 4 else ""
        cols = f" on {', '.join(shown)}{more}"
    elif isinstance(columns, str) and columns:
        cols = f" on {columns}"
    return f"{name}{cols}: {detail}{points}" if detail else f"{name}{cols}{points}"


def format_design_warning(warning: dict[str, Any]) -> str:
    """Readable one-line design warning; never blank (rule name fallback)."""
    message = str(warning.get("message") or "").strip()
    if not message:
        message = str(warning.get("rule") or "design issue").replace("_", " ")
    fix = str(warning.get("suggested_fix") or "").strip()
    return f"{message} → {fix}" if fix else message


def missing_insight_lines(report: dict[str, Any] | None) -> list[str]:
    """Readable 'Data insight' lines for non-random missing-value patterns."""
    if not report:
        return []
    patterns = (report.get("profile") or {}).get("missing_patterns") or []
    groups: dict[tuple[str, str], list[str]] = {}
    for p in patterns:
        key = (str(p.get("concentrated_in", "")), str(p.get("category", "")))
        groups.setdefault(key, []).append(str(p.get("column", "")))
    lines = []
    for (col, category), cols in groups.items():
        names = ", ".join(sorted(cols))
        lines.append(
            f"Missing values in {len(cols)} column{'s' if len(cols) != 1 else ''} "
            f"({names}) occur when {col} = {category}"
        )
    return lines


def insights_text(rec: dict[str, Any]) -> list[str]:
    """One-line insight strings for a chart record."""
    out: list[str] = []
    for ins in rec.get("insights") or []:
        if isinstance(ins, dict):
            out.append(str(ins.get("text") or ins.get("message") or ins))
        else:
            out.append(str(ins))
    return out


def pii_columns(report: dict[str, Any] | None) -> list[str]:
    """Column names flagged as possible PII by the profiler."""
    if not report:
        return []
    return [
        w
        for w in (report.get("warnings", []) + report.get("profile", {}).get("warnings", []))
        if "PII" in w
    ]


def detect_pii_findings(df: pd.DataFrame) -> list[dict[str, Any]]:
    """PII findings (column/type/confidence/match%% only) for the session df."""
    if df is None:
        return []
    return pii.detect_pii(df)


def apply_pii_masking(columns: list[str], method: str = "partial") -> None:
    """Mask PII columns on the in-memory df and re-run the analysis.

    The masked frame lives in session state only — never written to disk.
    """
    df = st.session_state.get(K_DF)
    if df is None or not columns:
        return
    masked = pii.mask_columns(df, columns, method=method)
    report = pipeline.analyze(
        masked,
        target=st.session_state.get(K_TARGET),
        measure=st.session_state.get(K_MEASURE),
        audience=st.session_state.get(K_AUDIENCE, "analyst"),
    )
    warnings_all = list(st.session_state.get(K_WARN, [])) + [
        w for w in report.get("warnings", []) if w not in st.session_state.get(K_WARN, [])
    ]
    st.session_state[K_DF] = masked
    st.session_state[K_REPORT] = report
    st.session_state[K_WARN] = warnings_all
    st.session_state["dd_masked"] = {"columns": list(columns), "method": method}
    configs = [dict(c["config"]) for c in report.get("charts", [])]
    if configs:
        set_configs(configs, push_history=True)


# ---------------------------------------------------------------------- export
def build_export_html(df: pd.DataFrame, configs: list[dict[str, Any]]) -> str:
    """One offline HTML page with every chart and plotly.js inlined."""
    from engine.config_schema import ChartConfig

    pages: list[str] = []
    plotly_js = ""
    for i, cfg_dict in enumerate(configs, start=1):
        try:
            fig = renderer.render(df, ChartConfig.from_dict(cfg_dict))
        except Exception as exc:  # invalid user-edited config: skip, never crash export
            pages.append(f"<h2>Chart {i}</h2><p>Could not render: {type(exc).__name__}</p>")
            continue
        if i == 1:
            plotly_js = fig.to_html(include_plotlyjs="inline", full_html=False).split("<div", 1)[0]
        pages.append(
            f"<h2 style='font-family:sans-serif'>Chart {i}</h2>"
            + renderer.figure_to_html(fig, include_plotlyjs=False)
        )
    return (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        "<title>Dashboard Doctor export</title></head><body>"
        + plotly_js
        + "".join(pages)
        + "</body></html>"
    )


def build_full_dashboard_html(
    report: dict[str, Any] | None,
    df: pd.DataFrame,
    configs: list[dict[str, Any]],
) -> str:
    """One-click 'full dashboard' single HTML: KPI cards + top-3 charts +
    reasons/stats/insights + design checks, plotly.js inlined, no external src.
    """
    if not report or df is None:
        return ""
    from engine.config_schema import ChartConfig

    def esc(text: Any) -> str:
        return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    meta = report.get("meta", {})
    quality = report.get("quality", {})
    parts: list[str] = []
    plotly_js = ""
    style = (
        "<style>body{font-family:sans-serif;margin:24px;max-width:1100px}"
        ".kpis{display:flex;gap:16px;flex-wrap:wrap}.kpi{border:1px solid #ddd;"
        "border-radius:8px;padding:12px 18px;min-width:180px}"
        ".kpi b{font-size:1.4em}h2{margin-top:32px}.why{color:#555;font-size:0.9em}"
        "li{margin:4px 0}</style>"
    )
    parts.append(
        f"<h1>Dashboard Doctor</h1><p>{esc(meta.get('file', 'in-memory data'))} — "
        f"quality {esc(quality.get('score', 'n/a'))} (grade {esc(quality.get('grade', 'n/a'))})"
        f" · audience {esc(meta.get('audience', 'analyst'))}</p>"
    )
    fixes = quality.get("fixes") or []
    if fixes:
        parts.append("<h2>Data fixes applied</h2><ul>")
        for fx in fixes:
            parts.append(f"<li>{esc(format_fix(fx))}</li>")
        parts.append("</ul>")
    kpis = report.get("kpis", [])
    if kpis:
        parts.append("<div class='kpis'>")
        for k in kpis:
            parts.append(
                f"<div class='kpi'><b>{esc(k.get('formatted_value') or k.get('value'))}</b>"
                f"<br>{esc(k.get('label'))}<br><span class='why'>{esc(k.get('reason'))}</span></div>"
            )
        parts.append("</div>")
    parts.append("<h2>Recommended charts</h2>")
    for i, rec in enumerate(report.get("charts", []), start=1):
        cfg_dict = rec.get("config", {})
        try:
            fig = renderer.render(df, ChartConfig.from_dict(cfg_dict))
        except Exception as exc:
            parts.append(f"<h2>Chart {i}</h2><p>Could not render: {type(exc).__name__}</p>")
            continue
        if i == 1:
            plotly_js = fig.to_html(include_plotlyjs="inline", full_html=False).split("<div", 1)[0]
        parts.append(f"<h2>Chart {i} — {esc(cfg_dict.get('title') or rec.get('chart'))}</h2>")
        parts.append(renderer.figure_to_html(fig, include_plotlyjs=False))
        parts.append(f"<p class='why'>why: {esc(rec.get('reason'))}</p>")
        stats_txt = chart_stats_text(rec)
        if stats_txt:
            parts.append(f"<p><b>Statistics:</b> {esc(stats_txt)}</p>")
        ins = insights_text(rec)
        if ins:
            parts.append("<p><b>Insights:</b></p><ul>")
            for line in ins:
                parts.append(f"<li>{esc(line)}</li>")
            parts.append("</ul>")
    checks = report.get("dashboard_warnings") or []
    if checks:
        parts.append("<h2>Design checks</h2><ul>")
        for w in checks:
            parts.append(
                f"<li><b>{esc(w.get('rule'))}</b>: {esc(w.get('message'))} → "
                f"{esc(w.get('suggested_fix'))}</li>"
            )
        parts.append("</ul>")
    parts.append(
        "<p class='why'>Generated offline by Dashboard Doctor — no external resources.</p>"
    )
    return (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        "<title>Dashboard Doctor — full dashboard</title>"
        + style
        + "</head><body>"
        + plotly_js
        + "".join(parts)
        + "</body></html>"
    )


def build_export_json(report: dict[str, Any] | None) -> str:
    return json.dumps(report or {}, indent=2, default=str)


def build_markdown_report(report: dict[str, Any] | None, df: pd.DataFrame | None) -> str:
    """'Why these choices' markdown report (all numbers from the real report)."""
    if not report or df is None:
        return ""
    meta = report.get("meta", {})
    quality = report.get("quality", {})
    lines: list[str] = [
        "# Dashboard Doctor — Why these choices",
        "",
        f"**Dataset:** {meta.get('file', st.session_state.get(K_FILE, 'in-memory data'))} "
        f"({meta.get('rows', len(df))} rows, {meta.get('cols', df.shape[1])} columns)",
        f"**Quality score:** {quality.get('score', 'n/a')} "
        f"(grade {quality.get('grade', 'n/a')})",
        f"**Audience:** {meta.get('audience', 'analyst')} · "
        f"**Target:** {meta.get('likely_target') or 'not detected'} · "
        f"**Measure:** {meta.get('likely_measure') or 'not detected'}",
        "",
    ]
    fixes = quality.get("fixes") or []
    if fixes:
        lines += ["## Data fixes applied", ""]
        for fx in fixes:
            lines.append(f"- {format_fix(fx)}")
        lines.append("")
    missing_lines = missing_insight_lines(report)
    if missing_lines:
        lines += ["## Data insight (missing patterns)", ""]
        for ln in missing_lines:
            lines.append(f"- {ln}")
        lines.append("")
    lines += ["## Recommended charts", ""]
    for i, rec in enumerate(report.get("charts", []), start=1):
        cfg = rec.get("config", {})
        lines.append(f"### {i}. {cfg.get('title') or rec.get('chart', '?')}")
        lines.append(
            f"- **Type:** {rec.get('chart')} · **x:** {cfg.get('x')} · "
            f"**y:** {cfg.get('y')} · **agg:** {cfg.get('agg')}"
        )
        lines.append(f"- **Score:** {rec.get('score')}")
        lines.append(f"- **Why:** {rec.get('reason')}")
        stats_txt = chart_stats_text(rec)
        if stats_txt:
            lines.append(f"- **Statistics:** {stats_txt}")
        for ins in insights_text(rec):
            lines.append(f"- **Insight:** {ins}")
        warns = rec.get("design_warnings") or []
        if warns:
            lines.append(f"- **Design warnings:** {len(warns)} (see app or JSON report)")
        lines.append("")
    lines += [
        "## Ranking rules",
        "",
        "Charts are scored on data fit (0.5), readability (0.3) and insight value (0.2).",
        "The top-3 uses distinct x dimensions, at most 2 charts of the same type, and",
        "charts whose own significance test is not significant are penalized.",
        "",
        "All thresholds live in `config/rules.yaml`; everything runs 100% offline.",
        "",
    ]
    return "\n".join(lines)


def export_png(df: pd.DataFrame, configs: list[dict[str, Any]]) -> dict[str, bytes] | None:
    """PNG bytes per chart via kaleido; None when kaleido is unavailable."""
    try:
        import kaleido  # noqa: F401
    except ImportError:
        return None
    from engine.config_schema import ChartConfig

    out: dict[str, bytes] = {}
    for i, cfg_dict in enumerate(configs, start=1):
        try:
            fig = renderer.render(df, ChartConfig.from_dict(cfg_dict))
            name = (cfg_dict.get("title") or f"chart_{i}").replace(" ", "_")[:40]
            out[f"{i:02d}_{name}.png"] = fig.to_image(format="png", scale=2)
        except Exception:
            continue
    return out or None
