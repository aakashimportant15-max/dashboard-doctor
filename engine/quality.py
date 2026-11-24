"""Data quality scoring: penalties with caps, fixes with impact, business-logic checks."""

from __future__ import annotations

import difflib
import logging
from typing import Any

import pandas as pd

from engine import cleaning, settings

logger = logging.getLogger(__name__)


def _cfg(key: str, default: Any) -> Any:
    return settings.get(key, default, section="quality")


def _clamp(score: float) -> float:
    return max(0.0, min(100.0, score))


def _grade(score: float) -> str:
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    if score >= 60:
        return "D"
    if score >= 50:
        return "E"
    return "F"


def _inconsistent_text_values(
    series: pd.Series, threshold: float, max_unique: int
) -> dict[str, list[str]]:
    """Group case/whitespace variants and fuzzy duplicates of low-cardinality text."""
    text = series.dropna().astype(str)
    if text.empty:
        return {}
    stripped = text.str.strip()
    low = stripped.str.lower()
    variants = text[low != text.str.lower().str.strip()].unique().tolist()
    groups: dict[str, list[str]] = {}
    uniq = list(pd.unique(stripped))
    if len(uniq) > max_unique:
        return {}
    for i, a in enumerate(uniq):
        if a != a.strip() or any(a == g.strip() for g in uniq[:i]):
            continue
        la = str(a).strip().lower()
        matches = [
            b
            for b in uniq[i + 1 :]
            if b.strip()
            and difflib.SequenceMatcher(None, la, str(b).strip().lower()).ratio() >= threshold
            and str(b).strip().lower() != la
        ]
        if matches:
            groups[str(a).strip()] = [str(m) for m in matches]
    # whitespace-only variants
    ws = text[text.str.len() != stripped.str.len()].unique().tolist()
    if ws:
        for w in ws:
            key = str(w).strip()
            groups.setdefault(key, [])
            if str(w) not in groups[key]:
                groups[key].append(str(w))
    for v in variants:
        key = str(v).strip().lower()
        if key in groups and str(v) not in groups[key]:
            groups[key].append(str(v))
    return {k: v for k, v in groups.items() if v}


def _business_logic_errors(df: pd.DataFrame, profile: dict[str, Any]) -> list[dict[str, Any]]:
    """Negative age/price/quantity, future dates, end-before-start."""
    errors: list[dict[str, Any]] = []
    now = pd.Timestamp.now()
    age_cols = [
        c for c in df.columns if any(h in str(c).lower() for h in ("age", "years_at", "tenure"))
    ]
    for col in age_cols:
        values = pd.to_numeric(df[col], errors="coerce").dropna()
        neg = values[values < 0]
        if len(neg):
            errors.append(
                {
                    "rule": "negative_value",
                    "column": str(col),
                    "count": int(len(neg)),
                    "message": f"{len(neg)} negative value(s) in '{col}'",
                }
            )
    future = []
    for col in df.columns:
        if any(
            h in str(col).lower()
            for h in settings.get_section("profiler").get("date_name_hints", [])
        ):
            parsed, share = cleaning.parse_dates_safe(df[col])
            if share > 0.5:
                bad = parsed.dropna()
                future.extend(bad[bad > now].tolist())
    if future:
        errors.append(
            {
                "rule": "future_date",
                "column": "date_columns",
                "count": len(future),
                "message": f"{len(future)} future date value(s)",
            }
        )
    start_cols = [
        c for c in df.columns if any(h in str(c).lower() for h in ("start", "join", "from"))
    ]
    end_cols = [
        c for c in df.columns if any(h in str(c).lower() for h in ("end", "exit", "to", "leave"))
    ]
    for s in start_cols:
        for e in end_cols:
            s_dates, s_ok = cleaning.parse_dates_safe(df[s])
            e_dates, e_ok = cleaning.parse_dates_safe(df[e])
            if s_ok > 0.5 and e_ok > 0.5:
                bad = (e_dates < s_dates) & e_dates.notna() & s_dates.notna()
                if int(bad.sum()):
                    errors.append(
                        {
                            "rule": "end_before_start",
                            "column": f"{s}->{e}",
                            "count": int(bad.sum()),
                            "message": f"'{e}' is before '{s}' in {int(bad.sum())} row(s)",
                        }
                    )
    return errors


def _score_internal(
    df: pd.DataFrame, profile: dict[str, Any], skip: dict[str, bool] | None = None
) -> tuple[float, dict[str, dict[str, Any]]]:
    """Score a frame given its profile; optionally skip one penalty (for impact calc)."""
    skip = skip or {}
    q = _cfg_all()
    target = profile.get("likely_target")
    measure = profile.get("likely_measure")
    important = {c for c in (target, measure) if c}

    penalties: dict[str, dict[str, Any]] = {}

    # missing
    if not skip.get("missing"):
        cols = [(c, i) for c, i in profile["columns"].items() if i["missing_pct"] > 0]
        raw = 0.0
        weighted = 0.0
        for c, i in cols:
            w = q["important_col_multiplier"] if c in important else 1.0
            weighted += i["missing_pct"] * w
            raw += i["missing_pct"]
        avg = (
            (weighted / (len(cols) + len(important) * (q["important_col_multiplier"] - 1)))
            if cols
            else 0.0
        )
        pen = min(q["missing_cap"], avg * 100 * q["missing_weight"])
        if pen > 0:
            penalties["missing"] = {
                "value": round(pen, 2),
                "cap": q["missing_cap"],
                "detail": f"avg missing {round(avg * 100, 1)}% across {len(cols)} column(s)",
            }

    # duplicate rows
    if not skip.get("duplicates") and profile["dataset"]["duplicate_rows"] > 0:
        pen = min(
            q["duplicate_cap"],
            profile["dataset"]["duplicate_rows"] / max(1, profile["dataset"]["rows"]) * 100,
        )
        penalties["duplicates"] = {
            "value": round(pen, 2),
            "cap": q["duplicate_cap"],
            "detail": f"{profile['dataset']['duplicate_rows']} duplicate row(s)",
        }

    # wrong dtype: numeric stored as text
    if not skip.get("wrong_dtype"):
        nat_cols = [c for c, i in profile["columns"].items() if i["type"] == "numeric_as_text"]
        if nat_cols:
            pen = min(q["wrong_dtype_cap"], len(nat_cols) * 5)
            penalties["wrong_dtype"] = {
                "value": round(pen, 2),
                "cap": q["wrong_dtype_cap"],
                "detail": f"numeric stored as text: {', '.join(nat_cols)}",
            }

    # inconsistent text
    if not skip.get("inconsistent"):
        groups: dict[str, dict[str, list[str]]] = {}
        for c, i in profile["columns"].items():
            if i["type"] in ("categorical", "text") and i["missing_pct"] < 1:
                found = _inconsistent_text_values(
                    df[c], float(q["fuzzy_ratio_threshold"]), int(q["inconsistent_max_unique"])
                )
                if found:
                    groups[c] = found
        if groups:
            pen = min(q["inconsistent_cap"], len(groups) * 5)
            cols_str = ", ".join(groups)
            penalties["inconsistent"] = {
                "value": round(pen, 2),
                "cap": q["inconsistent_cap"],
                "detail": f"inconsistent text in: {cols_str}",
            }
            penalties["inconsistent"]["columns"] = list(groups)

    # outliers
    if not skip.get("outliers"):
        out_cols = [
            (c, i["outlier_count"]) for c, i in profile["columns"].items() if i.get("outlier_count")
        ]
        if out_cols:
            weighted = sum(
                cnt * (q["important_col_multiplier"] if c in important else 1.0)
                for c, cnt in out_cols
            )
            share = weighted / max(1, profile["dataset"]["rows"])
            pen = min(q["outlier_cap"], share * 100)
            penalties["outliers"] = {
                "value": round(pen, 2),
                "cap": q["outlier_cap"],
                "detail": f"outliers in: {', '.join(c for c, _ in out_cols)}",
            }

    # constant columns
    if not skip.get("constant"):
        const_cols = [c for c, i in profile["columns"].items() if i["type"] == "constant"]
        if const_cols:
            pen = min(q["constant_cap"], len(const_cols) * 5)
            penalties["constant"] = {
                "value": round(pen, 2),
                "cap": q["constant_cap"],
                "detail": f"constant column(s): {', '.join(const_cols)}",
            }

    # business logic
    if not skip.get("business"):
        errors = _business_logic_errors(df, profile)
        if errors:
            pen = min(q["business_cap"], len(errors) * 5)
            penalties["business"] = {
                "value": round(pen, 2),
                "cap": q["business_cap"],
                "detail": "; ".join(e["message"] for e in errors),
            }

    score = _clamp(100.0 - sum(p["value"] for p in penalties.values()))
    return score, penalties


def _cfg_all() -> dict[str, Any]:
    return settings.get_section("quality")


def _build_fixes(
    df: pd.DataFrame,
    profile: dict[str, Any],
    penalties: dict[str, dict[str, Any]],
    full_score: float,
) -> list[dict[str, Any]]:
    """Each fix names exact columns and impact = score gain if that issue is removed."""
    fixes: list[dict[str, Any]] = []
    skip_map = {
        "missing": "missing",
        "duplicates": "duplicates",
        "wrong_dtype": "wrong_dtype",
        "inconsistent": "inconsistent",
        "outliers": "outliers",
        "constant": "constant",
        "business": "business",
    }
    for key, info in penalties.items():
        skip = {skip_map[key]: True}
        score_wo, _pen = _score_internal(df, profile, skip=skip)
        fixes.append(
            {
                "fix": key,
                "columns": info.get("columns", _columns_for(key, profile)),
                "detail": info.get("detail", ""),
                "penalty": info["value"],
                "impact": round(score_wo - full_score, 2),
            }
        )
    return sorted(fixes, key=lambda f: -f["impact"])


def _columns_for(key: str, profile: dict[str, Any]) -> list[str]:
    if key == "missing":
        return [c for c, i in profile["columns"].items() if i["missing_pct"] > 0]
    if key == "wrong_dtype":
        return [c for c, i in profile["columns"].items() if i["type"] == "numeric_as_text"]
    if key == "constant":
        return [c for c, i in profile["columns"].items() if i["type"] == "constant"]
    if key == "outliers":
        return [c for c, i in profile["columns"].items() if i.get("outlier_count")]
    if key == "duplicates":
        return ["__all_rows__"]
    if key == "business":
        return [
            c
            for c, i in profile["columns"].items()
            if i.get("min", 0) is not None and i["type"] in ("numeric",)
        ]
    return []


def assess_quality(df: pd.DataFrame, profile: dict[str, Any]) -> dict[str, Any]:
    """Score data quality 0-100 with capped penalties and fix list with impact."""
    score, penalties = _score_internal(df, profile)
    fixes = _build_fixes(df, profile, penalties, score)
    return {
        "score": round(score, 1),
        "grade": _grade(score),
        "penalties": penalties,
        "fixes": fixes,
        "threshold_clean": float(_cfg("clean_score_threshold", 95)),
    }


def assess_clean(df: pd.DataFrame) -> bool:
    """Quick check used by tests: does this frame score >= clean threshold?"""
    from engine import profiler as profiler_mod

    prof = profiler_mod.profile(df)
    result = assess_quality(df, prof)
    return result["score"] >= result["threshold_clean"]
