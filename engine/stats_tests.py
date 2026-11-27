"""Statistical tests: chi-square, ANOVA/Kruskal, correlation. Never raise on bad input."""

from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats as scipy_stats

from engine import settings

logger = logging.getLogger(__name__)


def _cfg(key: str, default: Any) -> Any:
    return settings.get(key, default, section="stats")


def _invalid(reason: str) -> dict[str, Any]:
    return {
        "valid": False,
        "reason": reason,
        "p_value": None,
        "effect_size": None,
        "effect_name": None,
    }


def _p(value: float) -> float | None:
    if value is None or np.isnan(value):
        return None
    return float(value)


def _sampled(*series: pd.Series) -> tuple[pd.Series, ...]:
    """Deterministic sample when the inputs exceed stats.test_sample_rows.

    Tests above the cap run on a seeded random sample (random_state=42) -
    statistically equivalent for large n, and it keeps p-value/effect
    computation bounded on very wide frames.
    """
    cap = int(_cfg("test_sample_rows", 50000))
    first = series[0]
    if cap <= 0 or len(first) <= cap:
        return series
    idx = first.sample(n=cap, random_state=42).index
    return tuple(s.loc[idx] for s in series)


def chi_square_independence(cat_a: pd.Series, cat_b: pd.Series) -> dict[str, Any]:
    """Chi-square test of independence with Cramer's V effect size."""
    cat_a, cat_b = _sampled(cat_a, cat_b)
    a = cat_a.dropna().astype(str)
    b = cat_b.dropna().astype(str)
    if len(a) != len(b) or len(a) < 5:
        return _invalid("not enough paired non-null rows")
    if a.nunique() < 2 or b.nunique() < 2:
        return _invalid("a column is constant")
    if max(a.nunique(), b.nunique()) > int(_cfg("max_groups", 25)):
        return _invalid("too many categories")
    table = pd.crosstab(a, b)
    if (table.values.sum() == 0) or (table.shape[0] < 2) or (table.shape[1] < 2):
        return _invalid("degenerate contingency table")
    chi2, p, dof, expected = scipy_stats.chi2_contingency(table)
    if (expected < 5).mean() > 0.2:
        return _invalid("more than 20% of expected cells have count < 5")
    n = table.values.sum()
    v = float(np.sqrt(chi2 / (n * (min(table.shape) - 1)))) if n else 0.0
    return {
        "valid": True,
        "test": "chi_square",
        "p_value": _p(float(p)),
        "effect_size": round(v, 4),
        "effect_name": "cramers_v",
        "dof": int(dof),
        "n": int(n),
    }


def group_difference(categorical: pd.Series, numeric: pd.Series) -> dict[str, Any]:
    """Compare a numeric across groups: ANOVA if plausible else Kruskal-Wallis."""
    min_size = int(_cfg("min_group_size", 2))
    max_groups = int(_cfg("max_groups", 25))
    if categorical.nunique() > max_groups:
        return _invalid("too many groups")
    categorical, numeric = _sampled(categorical, numeric)
    df = pd.DataFrame({"g": categorical, "v": pd.to_numeric(numeric, errors="coerce")}).dropna()
    min_size = int(_cfg("min_group_size", 2))
    max_groups = int(_cfg("max_groups", 25))
    groups = [
        g["v"].values for _, g in df.groupby("g", observed=True) if len(g["v"].dropna()) >= min_size
    ]
    groups = [g for g in groups if len(g) >= min_size]
    if len(groups) < 2:
        return _invalid("fewer than 2 groups with enough data")
    if len(groups) > max_groups:
        return _invalid("too many groups")
    if all(np.var(g) == 0 for g in groups):
        return _invalid("zero variance in every group")
    if all(np.var(g) < 1e-12 for g in groups if len(g) > 1):
        return _invalid("all groups have near-zero variance")

    # assumptions check: normality via skew of residuals, homoscedasticity via variance ratio
    variances = [float(np.var(g)) for g in groups if len(g) > 1 and np.var(g) > 0]
    ratio_ok = (max(variances) / min(variances)) < 10 if variances else False
    n_smallest = min(len(g) for g in groups)
    normalish = n_smallest >= 30  # CLT-based shortcut

    if ratio_ok and normalish:
        try:
            f, p = scipy_stats.f_oneway(*groups)
            grand = df["v"].values
            ss_total = float(((grand - grand.mean()) ** 2).sum())
            ss_between = sum(len(g) * (g.mean() - grand.mean()) ** 2 for g in groups)
            eta_sq = ss_between / ss_total if ss_total else 0.0
            return {
                "valid": True,
                "test": "anova",
                "p_value": _p(float(p)),
                "effect_size": round(float(eta_sq), 4),
                "effect_name": "eta_squared",
                "n_groups": len(groups),
            }
        except Exception as exc:  # fall through to kruskal
            logger.debug("ANOVA failed, using Kruskal: %s", exc)
    try:
        h, p = scipy_stats.kruskal(*groups)
        n_total = sum(len(g) for g in groups)
        eps_sq = (h - len(groups) + 1) / (n_total - len(groups)) if n_total > len(groups) else 0.0
        return {
            "valid": True,
            "test": "kruskal",
            "p_value": _p(float(p)),
            "effect_size": round(float(max(eps_sq, 0.0)), 4),
            "effect_name": "epsilon_squared",
            "n_groups": len(groups),
        }
    except ValueError as exc:
        return _invalid(f"kruskal failed: {exc}")


def correlation(num_a: pd.Series, num_b: pd.Series) -> dict[str, Any]:
    """Pearson and Spearman correlation with p-values."""
    num_a, num_b = _sampled(num_a, num_b)
    df = pd.DataFrame(
        {"a": pd.to_numeric(num_a, errors="coerce"), "b": pd.to_numeric(num_b, errors="coerce")}
    ).dropna()
    if len(df) < 3:
        return _invalid("fewer than 3 paired numeric values")
    if df["a"].nunique() < 2 or df["b"].nunique() < 2:
        return _invalid("zero variance in a column")
    r, p_pearson = scipy_stats.pearsonr(df["a"], df["b"])
    rho, p_spearman = scipy_stats.spearmanr(df["a"], df["b"])
    if np.isnan(r) or np.isnan(rho):
        return _invalid("correlation undefined")
    return {
        "valid": True,
        "test": "correlation",
        "pearson_r": round(float(r), 4),
        "pearson_p": _p(float(p_pearson)),
        "spearman_rho": round(float(rho), 4),
        "spearman_p": _p(float(p_spearman)),
        "p_value": _p(float(p_pearson)),
        "effect_size": round(abs(float(r)), 4),
        "effect_name": "abs_pearson_r",
        "n": int(len(df)),
    }


def format_p_value(p: float | None) -> str:
    """Human p-value display: 'p<0.001' below the reporting threshold, else 'p=0.0123'."""
    if p is None:
        return "p unknown"
    if p < 0.001:
        return "p<0.001"
    return f"p={p:.4f}"


def strength_label(effect_size: float, effect_name: str | None) -> str:
    """Human label for an effect size, using configured thresholds."""
    if effect_size is None:
        return "unknown"
    if effect_name == "cramers_v":
        weak, moderate, strong = (
            float(_cfg("cramer_v_weak", 0.1)),
            float(_cfg("cramer_v_moderate", 0.3)),
            float(_cfg("cramer_v_strong", 0.5)),
        )
    elif effect_name in ("eta_squared", "epsilon_squared"):
        weak, moderate, strong = (
            float(_cfg("eta_sq_weak", 0.01)),
            float(_cfg("eta_sq_moderate", 0.06)),
            float(_cfg("eta_sq_strong", 0.14)),
        )
    else:  # correlation |r|
        weak, moderate, strong = (
            float(_cfg("corr_weak", 0.1)),
            float(_cfg("corr_moderate", 0.3)),
            float(_cfg("corr_strong", 0.5)),
        )
    if effect_size < weak:
        return "negligible"
    if effect_size < moderate:
        return "weak"
    if effect_size < strong:
        return "moderate"
    return "strong"
