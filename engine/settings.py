"""Loads rules.yaml / palettes.yaml once; every key falls back to a code default.

No module-level mutable state except the two read-only config dicts.
"""

from __future__ import annotations

import copy
import logging
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)

_CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"

_DEFAULT_RULES: dict[str, Any] = {
    "loader": {
        "max_rows": 500000,
        "sample_seed": 42,
        "header_min_nonnull_ratio": 0.6,
        "header_max_candidates": 10,
        "date_parse_success_threshold": 0.90,
        "text_avg_length_threshold": 50,
        "max_upload_mb": 600,
        "chunk_threshold_mb": 100,
        "chunk_rows": 200000,
        "max_excel_mb": 100,
    },
    "profiler": {
        "constant_unique_threshold": 1,
        "boolean_unique_threshold": 2,
        "id_unique_ratio": 0.98,
        "numeric_as_text_ratio": 0.90,
        "categorical_max_unique": 20,
        "categorical_ratio": 0.05,
        "missing_pattern_min_group_share": 0.20,
        "missing_pattern_min_lift": 2.0,
        "type_sample_rows": 50000,
        "skew_high": 1.0,
        "outlier_iqr_k": 1.5,
        "target_name_hints": [
            "churn",
            "attrition",
            "target",
            "label",
            "exited",
            "left",
            "default",
            "response",
            "cancel",
        ],
        "measure_name_hints": [
            "amount",
            "price",
            "revenue",
            "sales",
            "charges",
            "salary",
            "cost",
            "value",
            "quantity",
            "units",
            "total",
        ],
        "date_name_hints": ["date", "time", "dt", "day", "month", "year", "timestamp"],
        "id_name_hints": ["id", "key", "code", "uuid", "guid", "number", "no", "num"],
        "amount_name_hints": [
            "amount",
            "price",
            "revenue",
            "charges",
            "sales",
            "cost",
            "salary",
            "total",
            "fee",
        ],
        "percent_name_hints": ["pct", "percent", "rate", "ratio", "share"],
    },
    "quality": {
        "missing_cap": 30,
        "missing_weight": 1.5,
        "duplicate_cap": 15,
        "wrong_dtype_cap": 15,
        "inconsistent_cap": 20,
        "outlier_cap": 10,
        "constant_cap": 10,
        "business_cap": 10,
        "important_col_multiplier": 2.0,
        "fuzzy_ratio_threshold": 0.85,
        "inconsistent_max_unique": 50,
        "clean_score_threshold": 95,
    },
    "stats": {
        "significance_alpha": 0.05,
        "cramer_v_weak": 0.10,
        "cramer_v_moderate": 0.30,
        "cramer_v_strong": 0.50,
        "corr_weak": 0.10,
        "corr_moderate": 0.30,
        "corr_strong": 0.50,
        "eta_sq_weak": 0.01,
        "eta_sq_moderate": 0.06,
        "eta_sq_strong": 0.14,
        "min_group_size": 2,
        "max_groups": 25,
        "test_sample_rows": 50000,
    },
    "charts": {
        "w_data_fit": 0.5,
        "w_readability": 0.3,
        "w_insight_value": 0.2,
        "pie_max_categories": 5,
        "pie_min_categories": 3,
        "pie_data_fit": 0.7,
        "pie_readability": 0.8,
        "pie_insight": 0.4,
        "pie_insight_weak": 0.2,
        "hist_fit_single": 0.6,
        "hist_fit_multi": 0.45,
        "small_cat_max": 7,
        "med_cat_max": 20,
        "top_n_others": 10,
        "trendline_corr": 0.5,
        "density_row_threshold": 5000,
        "non_significant_penalty": 0.5,
        "non_significant_score_factor": 0.90,
        "weak_effect_score_factor": 0.92,
        "corr_family_threshold": 0.90,
        "corr_meaningful_gap": 0.15,
        "max_same_type": 2,
        "role_variety_margin": 3.0,
        "target_rate_hint": "churn_rate",
        "target_rate_buckets": 5,
    },
    "kpi": {"max_kpis": 4, "min_rows": 30},
    "insights": {
        "min_rows": 30,
        "top_share_threshold": 0.5,
        "share_min_gap": 0.15,
        "share_dominant_min": 0.6,
        "trend_min_abs_r": 0.30,
        "trend_slight_pct": 5.0,
        "gap_ratio": 1.5,
        "outlier_iqr_k": 1.5,
        "max_insights": 8,
    },
    "design": {
        "max_colors": 7,
        "max_pie_slices": 5,
        "max_label_length": 15,
        "max_dashboard_charts": 8,
        "low_contrast_threshold": 3.0,
        "manager_max_colors": 5,
        "manager_max_labels": 8,
    },
    "pipeline": {"cache_size": 16},
    "renderer": {
        "max_plot_points": 5000,
        "sample_seed": 42,
        "line_bins": 500,
        "hist_bins": 64,
        "hist_direct_rows": 20000,
        "density_bins": 60,
        "density_direct_rows": 20000,
        "heatmap_max_side": 100,
    },
    "pii": {
        "email_match_min": 0.70,
        "phone_match_min": 0.50,
        "pan_match_min": 0.70,
        "luhn_match_min": 0.80,
        "aadhaar_match_min": 0.70,
    },
}


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Return a new dict: base values kept, override values replace/extend."""
    out = copy.deepcopy(base)
    for key, value in override.items():
        if key in out and isinstance(out[key], dict) and isinstance(value, dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def _load_yaml(path: Path) -> dict[str, Any]:
    try:
        with open(path, encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        logger.warning("config file %s not found; using defaults", path.name)
        return {}
    except yaml.YAMLError as exc:  # pragma: no cover - defensive
        logger.warning("config file %s is not valid YAML: %s; using defaults", path.name, exc)
        return {}


_rules_cache: dict[str, Any] | None = None
_palettes_cache: dict[str, Any] | None = None
_overrides: dict[tuple[str, str], Any] = {}


def set_override(section: str, key: str, value: Any) -> None:
    """Testing hook: force one config value until clear_overrides()."""
    _overrides[(section, key)] = value


def clear_overrides() -> None:
    """Testing hook: forget all forced values."""
    _overrides.clear()


def get_rules() -> dict[str, Any]:
    """Return the full rules dict (defaults merged with rules.yaml), loaded once."""
    global _rules_cache
    if _rules_cache is None:
        file_rules = _load_yaml(_CONFIG_DIR / "rules.yaml")
        _rules_cache = _deep_merge(_DEFAULT_RULES, file_rules)
    return _rules_cache


def get_section(section: str) -> dict[str, Any]:
    """Return one rules section (e.g. 'charts'), or {} if unknown."""
    section_rules = get_rules().get(section)
    return section_rules if isinstance(section_rules, dict) else {}


def get(key: str, default: Any = None, section: str | None = None) -> Any:
    """Convenience lookup: get('max_colors', section='design')."""
    if section is not None:
        if (section, key) in _overrides:
            return _overrides[(section, key)]
        return get_section(section).get(key, default)
    return get_rules().get(key, default)


def get_palettes() -> dict[str, Any]:
    """Return the palettes dict from palettes.yaml (empty dict if unreadable)."""
    global _palettes_cache
    if _palettes_cache is None:
        data = _load_yaml(_CONFIG_DIR / "palettes.yaml")
        _palettes_cache = data.get("palettes", {}) if isinstance(data, dict) else {}
    return _palettes_cache


def reset_cache() -> None:
    """Testing hook: forget cached configs so the next get_* re-reads YAML."""
    global _rules_cache, _palettes_cache
    _rules_cache = None
    _palettes_cache = None
