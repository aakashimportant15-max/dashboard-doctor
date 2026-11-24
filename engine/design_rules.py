"""Design checks, auto-fixes, dashboard-level checks, palettes and WCAG contrast."""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd

from engine import settings
from engine.config_schema import ChartConfig

logger = logging.getLogger(__name__)


def _cfg(key: str, default: Any) -> Any:
    return settings.get(key, default, section="design")


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    value = hex_color.strip().lstrip("#")
    if len(value) == 3:
        value = "".join(c * 2 for c in value)
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    def channel(c: int) -> float:
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast_ratio(hex_a: str, hex_b: str) -> float:
    """WCAG 2.x contrast ratio between two hex colors."""
    la = _relative_luminance(_hex_to_rgb(hex_a))
    lb = _relative_luminance(_hex_to_rgb(hex_b))
    lighter, darker = max(la, lb), min(la, lb)
    return round((lighter + 0.05) / (darker + 0.05), 2)


def is_colorblind_safe(palette_name: str) -> bool:
    palettes = settings.get_palettes()
    info = palettes.get(palette_name, {})
    return bool(info.get("colorblind_safe", False))


def get_palette(palette_name: str | None = None) -> list[str]:
    palettes = settings.get_palettes()
    name = palette_name or "okabe_ito"
    return list(
        palettes.get(name, {}).get("colors", palettes.get("okabe_ito", {}).get("colors", []))
    )


def _red_green_only(colors: list[str]) -> bool:
    """Detect a palette relying only on pure red and green to encode meaning."""

    def classify(hex_color: str) -> str:
        r, g, b = _hex_to_rgb(hex_color)
        if r > 150 and g < 120 and b < 120:
            return "red"
        if g > 120 and r < 120 and b < 120:
            return "green"
        return "other"

    kinds = {classify(c) for c in colors}
    return kinds <= {"red", "green"} and len(kinds) >= 2


def _generated_title(config: ChartConfig, df: pd.DataFrame, meta: dict[str, Any]) -> str:
    if config.chart == "pie":
        return f"{config.x} share of total"
    if config.chart == "histogram":
        return f"Distribution of {config.x}"
    if config.agg == "rate" and config.y and config.x:
        return f"{config.y} rate by {config.x}"
    if config.y and config.x:
        return f"{config.y} by {config.x}"
    return config.title or "Chart"


def check_design(
    config: ChartConfig, df: pd.DataFrame, meta: dict[str, Any], audience: str = "analyst"
) -> list[dict[str, Any]]:
    """Design problems for one chart: severity, rule, message, suggested_fix, auto_fixable."""
    checks: list[dict[str, Any]] = []
    palette = get_palette(config.palette)

    def add(severity: str, rule: str, message: str, suggested_fix: str, auto_fixable: bool = False):
        checks.append(
            {
                "severity": severity,
                "rule": rule,
                "message": message,
                "suggested_fix": suggested_fix,
                "auto_fixable": auto_fixable,
            }
        )

    max_colors = int(
        _cfg("manager_max_colors", 5) if audience == "manager" else _cfg("max_colors", 7)
    )

    def _colors_actually_used(config: ChartConfig, df: pd.DataFrame, palette: list[str]) -> int:
        """How many colors this chart would really render (categories or series)."""
        if config.chart in ("bar", "horizontal_bar", "pie", "donut") and config.x in df.columns:
            n = int(df[config.x].nunique())
            if config.top_n:
                n = min(n, int(config.top_n))
            return max(1, min(n, len(palette)))
        if config.chart in ("scatter", "line", "box", "histogram"):
            return 2 if (config.chart in ("scatter", "box") and config.x and config.y) else 1
        if config.chart == "heatmap":
            return len(palette)  # color scale spans the palette
        return len(palette)

    used_colors = _colors_actually_used(config, df, palette) if config.palette else 0
    if used_colors > max_colors:
        add(
            "medium",
            "max_colors",
            f"This chart would use {used_colors} colors (palette '{config.palette}'); "
            f"use at most {max_colors} for {audience} audience.",
            f"Use the first {max_colors} palette colors.",
            auto_fixable=False,
        )

    if config.chart in ("pie", "donut") and config.x and config.x in df.columns:
        n_slices = int(df[config.x].nunique())
        max_slices = int(_cfg("max_pie_slices", 5))
        if n_slices > max_slices:
            add(
                "high",
                "pie_too_many",
                f"Pie has {n_slices} slices for '{config.x}'; above {max_slices} slices "
                f"angles become unreadable.",
                f"Replace with a bar chart of '{config.x}'.",
                auto_fixable=False,
            )

    if config.chart == "bar" and config.x and config.x in df.columns and config.sort is None:
        add(
            "medium",
            "unsorted_bar",
            f"Bar chart of '{config.x}' is unsorted; readers cannot rank groups quickly.",
            "Sort bars descending by value.",
            auto_fixable=True,
        )

    labels = df[config.x].astype(str).str.len() if config.x in df.columns else pd.Series(dtype=int)
    max_label = int(_cfg("max_label_length", 15))
    if (
        config.chart == "bar"
        and config.x in df.columns
        and (not labels.empty and labels.max() > max_label)
    ):
        add(
            "medium",
            "long_labels",
            f"Category labels in '{config.x}' exceed {max_label} characters.",
            "Switch to a horizontal bar chart.",
            auto_fixable=True,
        )

    if not config.title:
        add(
            "low",
            "missing_title",
            "Chart has no title; readers lose context.",
            f'Generate title "{_generated_title(config, df, meta)}".',
            auto_fixable=True,
        )
    if config.chart in ("line", "bar", "horizontal_bar", "scatter", "box") and (
        config.x or config.y
    ):
        if not config.x_label:
            add(
                "low",
                "missing_x_label",
                f"X axis label missing (x='{config.x}').",
                f"Set x_label to '{config.x}'.",
                auto_fixable=True,
            )
        if not config.y_label and config.chart not in ("pie",):
            add(
                "low",
                "missing_y_label",
                f"Y axis label missing (y='{config.y}').",
                f"Set y_label to '{config.y}'.",
                auto_fixable=True,
            )

    if _red_green_only(palette):
        add(
            "high",
            "red_green_palette",
            "Palette uses red and green only; ~8% of men cannot distinguish them.",
            "Switch to a colorblind-safe palette (okabe_ito).",
            auto_fixable=False,
        )

    if config.chart == "bar" and not config.y_axis_zero:
        add(
            "medium",
            "bar_axis_not_zero",
            "Bar y-axis does not start at 0; bar length no longer encodes the value.",
            "Set y_axis_zero=True for bar charts.",
            auto_fixable=True,
        )

    # low text/background contrast applies to TEXT/LABEL colors only, never to
    # bar/area fills (a light fill on white is a normal, readable design choice).
    # When no explicit text_color is set, assume the theme default (dark text).
    threshold = float(_cfg("low_contrast_threshold", 3.0))
    if config.text_color:
        ratio = contrast_ratio(config.text_color, "#FFFFFF")
        if ratio < threshold:
            add(
                "low",
                "low_contrast",
                f"Text color {config.text_color} has contrast {ratio}:1 on white, "
                f"below {threshold}:1; labels and titles would be hard to read.",
                "Pick a darker text color (e.g. #1A1A1A) or render text on a dark band.",
                auto_fixable=False,
            )

    return checks


def apply_fixes(config: ChartConfig, warnings: list[dict[str, Any]]) -> ChartConfig:
    """Return a NEW ChartConfig with all auto_fixable fixes applied. Original untouched."""
    new = config.copy()
    for warn in warnings:
        if not warn.get("auto_fixable"):
            continue
        rule = warn.get("rule")
        if rule == "unsorted_bar":
            new.sort = "desc"
        elif rule == "long_labels":
            new.chart = "horizontal_bar"
        elif rule == "missing_title" and new.title is None:
            new.title = warn.get("suggested_fix", "").replace('Generate title "', "").rstrip('."')
        elif rule == "missing_x_label" and new.x:
            new.x_label = new.x
        elif rule == "missing_y_label" and new.y:
            new.y_label = new.y
        elif rule == "bar_axis_not_zero":
            new.y_axis_zero = True
        elif rule == "red_green_palette":
            new.palette = "okabe_ito"
    return new


def dashboard_checks(configs: list[dict[str, Any] | ChartConfig]) -> list[dict[str, Any]]:
    """Page-level problems: too many charts, duplicates, no overview/KPI chart."""
    max_charts = int(_cfg("max_dashboard_charts", 8))
    checks: list[dict[str, Any]] = []
    normalized: list[ChartConfig] = [
        c if isinstance(c, ChartConfig) else ChartConfig.from_dict(c) for c in configs
    ]
    if len(normalized) > max_charts:
        checks.append(
            {
                "severity": "medium",
                "rule": "too_many_charts",
                "message": f"Dashboard has {len(normalized)} charts; above "
                f"{max_charts} the page loses focus.",
                "suggested_fix": f"Keep the {max_charts} highest-score charts.",
                "auto_fixable": False,
            }
        )
    seen: dict[tuple, int] = {}
    for idx, cfg in enumerate(normalized):
        key = (cfg.chart, cfg.x, cfg.y, cfg.agg)
        if key in seen:
            checks.append(
                {
                    "severity": "high",
                    "rule": "duplicate_chart",
                    "message": f"Chart {seen[key] + 1} and {idx + 1} show the same "
                    f"data ({cfg.chart} of {cfg.x}/{cfg.y}).",
                    "suggested_fix": "Remove one duplicate or vary the dimension.",
                    "auto_fixable": False,
                }
            )
        else:
            seen[key] = idx
    roles = {getattr(cfg, "chart", None) for cfg in normalized}
    if normalized and not roles & {"line", "bar", "horizontal_bar"}:
        checks.append(
            {
                "severity": "low",
                "rule": "no_overview",
                "message": "No overview chart (line/bar) on the dashboard.",
                "suggested_fix": "Add a trend or KPI chart as the first view.",
                "auto_fixable": False,
            }
        )
    return checks
