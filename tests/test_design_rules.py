"""Design rule tests: flags, generated titles, contrast, apply_fixes, dashboard checks."""

from __future__ import annotations

import pandas as pd

from engine import profiler
from engine.config_schema import ChartConfig
from engine.design_rules import (
    apply_fixes,
    check_design,
    contrast_ratio,
    dashboard_checks,
    is_colorblind_safe,
)


def _mk(**kwargs):
    defaults = dict(chart="bar", x="Region", y="Revenue", agg="mean", title=None)
    defaults.update(kwargs)
    return ChartConfig(**defaults)


def _df_and_meta():
    df = pd.DataFrame(
        {
            "Region": [
                "Northern Territory",
                "Southern District",
                "Eastern Province",
                "Western Coastline",
            ]
            * 25,
            "Revenue": pd.Series(range(100), dtype=float),
        }
    )
    return df, profiler.profile(df)


def test_red_green_palette_flagged():
    df, meta = _df_and_meta()
    warnings = check_design(_mk(palette="bad"), df, meta)
    # palette "bad" doesn't exist -> falls back to okabe_ito; simulate red-green:
    from engine import settings

    palettes = settings.get_palettes()
    palettes["redgreen"] = {
        "colors": ["#FF0000", "#00FF00"],
        "contrast_on_white": [4.0, 1.3],
        "colorblind_safe": False,
    }
    warnings = check_design(_mk(palette="redgreen"), df, meta)
    assert any(w["rule"] == "red_green_palette" for w in warnings)


def test_pie_too_many_slices_flagged():
    df, meta = _df_and_meta()
    df = df.copy()
    df["Region"] = [f"R{i}" for i in range(100)]
    warnings = check_design(ChartConfig(chart="pie", x="Region"), df, meta)
    assert any(w["rule"] == "pie_too_many" for w in warnings)
    assert not any(w["auto_fixable"] and w["rule"] == "pie_too_many" for w in warnings)


def test_missing_title_generated():
    df, meta = _df_and_meta()
    warnings = check_design(_mk(), df, meta)
    miss = next(w for w in warnings if w["rule"] == "missing_title")
    assert miss["auto_fixable"]
    assert "Revenue" in miss["suggested_fix"]


def test_unsorted_bar_flagged():
    df, meta = _df_and_meta()
    warnings = check_design(_mk(sort=None), df, meta)
    assert any(w["rule"] == "unsorted_bar" and w["auto_fixable"] for w in warnings)


def test_long_labels_flagged():
    df, meta = _df_and_meta()
    warnings = check_design(_mk(), df, meta)
    assert any(w["rule"] == "long_labels" for w in warnings)


def test_bar_axis_not_zero_flagged():
    df, meta = _df_and_meta()
    warnings = check_design(_mk(y_axis_zero=False), df, meta)
    assert any(w["rule"] == "bar_axis_not_zero" for w in warnings)


def test_contrast_ratio():
    assert contrast_ratio("#000000", "#FFFFFF") == 21.0
    assert contrast_ratio("#999999", "#FFFFFF") < 4.0
    assert contrast_ratio("#000000", "#000000") == 1.0


def test_low_contrast_text_color_only():
    df, meta = _df_and_meta()
    # bar/area fills are never flagged, even for a light palette color
    assert all(w["rule"] != "low_contrast" for w in check_design(_mk(), df, meta))
    # a light TEXT color on white is flagged
    warn = check_design(_mk(text_color="#FFFF00"), df, meta)
    assert any(w["rule"] == "low_contrast" for w in warn)
    # a dark text color is fine
    ok = check_design(_mk(text_color="#1A1A1A"), df, meta)
    assert all(w["rule"] != "low_contrast" for w in ok)


def test_colorblind_safe_helper():
    assert is_colorblind_safe("okabe_ito") is True
    assert is_colorblind_safe("viridis_subset") is True
    assert is_colorblind_safe("tableau_muted") is False
    assert is_colorblind_safe("does_not_exist") is False


def test_manager_stricter_than_analyst():
    from engine import settings

    palettes = settings.get_palettes()
    palettes["wide"] = {
        "colors": [f"#00000{i}" for i in range(7)],
        "contrast_on_white": [5.0] * 7,
        "colorblind_safe": True,
    }
    df = pd.DataFrame(
        {"Region": [f"R{i}" for i in range(7)] * 15, "Revenue": pd.Series(range(105), dtype=float)}
    )
    meta = profiler.profile(df)
    analyst_w = check_design(_mk(palette="wide"), df, meta, audience="analyst")
    manager_w = check_design(_mk(palette="wide"), df, meta, audience="manager")
    a_rules = [w["rule"] for w in analyst_w]
    m_rules = [w["rule"] for w in manager_w]
    # 7 colors on 7 categories: within the analyst limit (7), above the manager limit (5)
    assert "max_colors" not in a_rules
    assert "max_colors" in m_rules


def test_no_max_colors_warning_when_chart_uses_few_colors():
    df, meta = _df_and_meta()  # 4 categories, okabe_ito palette
    warnings = check_design(_mk(), df, meta, audience="analyst")
    assert all(w["rule"] != "max_colors" for w in warnings)


def test_max_colors_warning_when_chart_exceeds_limit():
    df = pd.DataFrame(
        {"Region": [f"R{i}" for i in range(10)] * 10, "Revenue": pd.Series(range(100), dtype=float)}
    )
    meta = profiler.profile(df)
    warnings = check_design(_mk(), df, meta, audience="analyst")
    assert any(w["rule"] == "max_colors" for w in warnings)


def test_apply_fixes_does_not_mutate_original():
    df, meta = _df_and_meta()
    cfg = _mk()
    original = cfg.to_dict()
    warnings = check_design(cfg, df, meta)
    fixed = apply_fixes(cfg, warnings)
    assert cfg.to_dict() == original
    assert fixed is not cfg
    assert fixed.title
    # axis-label warnings no longer exist: the renderer always generates labels
    # from x/y, so apply_fixes must not invent them in the config either
    assert fixed.x_label is None and fixed.y_label is None
    assert fixed.sort == "desc"
    assert fixed.y_axis_zero is True


def test_apply_fixes_clears_auto_fixable():
    df, meta = _df_and_meta()
    cfg = _mk()
    warnings = check_design(cfg, df, meta)
    fixed = apply_fixes(cfg, warnings)
    remaining = check_design(fixed, df, meta)
    assert all(not w["auto_fixable"] for w in remaining)


def test_dashboard_duplicate_charts():
    cfg1 = ChartConfig(chart="bar", x="Region", y="Revenue")
    cfg2 = ChartConfig(chart="bar", x="Region", y="Revenue")
    cfg3 = ChartConfig(chart="line", x="Date", y="Revenue")
    warns = dashboard_checks([cfg1.to_dict(), cfg2.to_dict(), cfg3.to_dict()])
    assert any(w["rule"] == "duplicate_chart" for w in warns)


def test_dashboard_too_many_charts():
    cfgs = [ChartConfig(chart="bar", x=f"c{i}", y="y").to_dict() for i in range(10)]
    warns = dashboard_checks(cfgs)
    assert any(w["rule"] == "too_many_charts" for w in warns)


def test_dashboard_no_overview():
    cfgs = [
        ChartConfig(chart="scatter", x="a", y="b").to_dict(),
        ChartConfig(chart="pie", x="c").to_dict(),
    ]
    warns = dashboard_checks(cfgs)
    assert any(w["rule"] == "no_overview" for w in warns)
