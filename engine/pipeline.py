"""Pipeline: one analyze() call producing the full JSON-serializable report."""

from __future__ import annotations

import logging
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any

import pandas as pd

from engine import (
    chart_rules,
    design_rules,
    insights,
    kpi,
    loader,
    profiler,
    quality,
    settings,
)
from engine.config_schema import ChartConfig

logger = logging.getLogger(__name__)

# in-memory cache only; never writes data to disk
_CACHE: OrderedDict[str, dict[str, Any]] = OrderedDict()


def _cache_key(
    df_or_path: pd.DataFrame | str | Path, target: str | None, measure: str | None, audience: str
) -> str | None:
    fingerprint = (
        loader.data_fingerprint(df_or_path)
        if isinstance(df_or_path, pd.DataFrame)
        else f"file:{Path(df_or_path).resolve()}:{Path(df_or_path).stat().st_mtime_ns if Path(df_or_path).exists() else 0}"
    )
    return f"{fingerprint}|{target}|{measure}|{audience}"


def _cache_get(key: str | None) -> dict[str, Any] | None:
    if key is None:
        return None
    report = _CACHE.get(key)
    if report is not None:
        _CACHE.move_to_end(key)
    return report


def _cache_put(key: str | None, report: dict[str, Any]) -> None:
    if key is None:
        return
    _CACHE[key] = report
    _CACHE.move_to_end(key)
    max_size = int(settings.get("cache_size", 16, section="pipeline"))
    while len(_CACHE) > max_size:
        _CACHE.popitem(last=False)


def _stage(name: str, fn, report: dict[str, Any], timings: dict[str, float], *args) -> Any:
    """Run one stage with graceful degradation; failure goes into report warnings."""
    start = time.perf_counter()
    try:
        result = fn(*args)
        timings[name] = round(time.perf_counter() - start, 4)
        return result
    except Exception as exc:
        timings[name] = round(time.perf_counter() - start, 4)
        report["warnings"].append(
            f"Stage '{name}' failed ({type(exc).__name__}) and was skipped; "
            "no data values logged."
        )
        logger.debug("stage %s failed: %s", name, exc)
        return None


def analyze(
    df_or_path: pd.DataFrame | str | Path,
    target: str | None = None,
    measure: str | None = None,
    audience: str = "analyst",
    sheet: str | None = None,
) -> dict[str, Any]:
    """Full analysis of a dataframe or file path. Returns a JSON-serializable report."""
    key = _cache_key(df_or_path, target, measure, audience)
    cached = _cache_get(key)
    if cached is not None:
        return cached

    report: dict[str, Any] = {
        "meta": {},
        "profile": {},
        "quality": {},
        "charts": [],
        "kpis": [],
        "dashboard_warnings": [],
        "warnings": [],
        "timings": {},
    }
    timings: dict[str, float] = report["timings"]

    # stage: load
    if isinstance(df_or_path, (str, Path)):
        start = time.perf_counter()
        try:
            df, load_warnings = loader.load_file(df_or_path, sheet=sheet)
            timings["load"] = round(time.perf_counter() - start, 4)
            report["warnings"].extend(load_warnings)
            report["meta"]["file"] = str(Path(df_or_path).name)
        except loader.LoadError as exc:
            timings["load"] = round(time.perf_counter() - start, 4)
            report["warnings"].append(f"Load failed ({type(exc).__name__}): {exc}")
            return report
    else:
        df = df_or_path

    # stage: profile
    profile = _stage("profile", profiler.profile, report, timings, df)
    if profile is None:
        return report
    report["profile"] = profile
    report["warnings"].extend(profile.get("warnings", []))
    if target:
        profile["likely_target"] = target
    if measure:
        profile["likely_measure"] = measure
    report["meta"].update(profile["dataset"])
    report["meta"]["likely_target"] = profile.get("likely_target")
    report["meta"]["likely_measure"] = profile.get("likely_measure")
    report["meta"]["audience"] = audience

    # stage: quality
    quality_result = _stage("quality", quality.assess_quality, report, timings, df, profile)
    if quality_result:
        report["quality"] = quality_result

    # stage: charts (with design warnings + insights per chart)
    def _charts_stage() -> list[dict[str, Any]]:
        recs = chart_rules.recommend(
            df, profile, target=profile.get("likely_target"), measure=profile.get("likely_measure")
        )
        # frame-wide insights are computed ONCE; each chart reuses them
        insight_base = insights.base_insights(df, profile)
        out = []
        for rec in recs:
            cfg = ChartConfig.from_dict(rec["config"])
            design_warn = design_rules.check_design(cfg, df, profile, audience=audience)
            fixed_cfg = design_rules.apply_fixes(cfg, design_warn)
            rec["design_warnings"] = design_warn
            rec["config"] = fixed_cfg.to_dict()
            rec["insights"] = insights.generate_insights(df, profile, rec, base=insight_base)
            out.append(rec)
        return out

    charts = _stage("charts", _charts_stage, report, timings)
    if charts:
        report["charts"] = charts

    # stage: kpis
    kpis = _stage(
        "kpis", kpi.suggest_kpis, report, timings, df, profile, profile.get("likely_measure")
    )
    if kpis is not None:
        report["kpis"] = kpis

    # stage: dashboard checks
    def _dashboard_stage() -> list[dict[str, Any]]:
        return design_rules.dashboard_checks([c["config"] for c in report["charts"]])

    dash = _stage("dashboard_checks", _dashboard_stage, report, timings)
    if dash is not None:
        report["dashboard_warnings"] = dash

    report["meta"]["engine_version"] = "0.1.0"
    report["meta"]["offline"] = True
    _cache_put(key, report)
    return report


def clear_cache() -> None:
    """Testing hook: drop all in-memory cached reports."""
    _CACHE.clear()
