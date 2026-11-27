"""Column and dataset profiling: types, semantics, PII flags, missing patterns."""

from __future__ import annotations

import logging
import re
from typing import Any

import numpy as np
import pandas as pd

from engine import cleaning, settings

logger = logging.getLogger(__name__)

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}$")
_PHONE_RE = re.compile(r"^[+\d][\d\s\-()]{6,17}$")
_DATE_LIKE_RE = re.compile(r"^\d{2,4}[-/.]\d{1,2}[-/.]\d{1,4}$|^[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}$")
_PIN_RE = re.compile(r"^\d{6}$")  # india-style pincode; also matches other 6-digit codes
_NATIONAL_ID_RE = re.compile(r"^\d{9,12}$")
_URL_RE = re.compile(r"^https?://\S+$")
_GENDER_SET = {"male", "female", "m", "f", "non-binary", "other", "transgender"}
_CITY_HINTS = {
    "delhi",
    "mumbai",
    "pune",
    "chennai",
    "kolkata",
    "bangalore",
    "hyderabad",
    "london",
    "paris",
    "berlin",
    "tokyo",
    "sydney",
    "madrid",
    "rome",
}


def _cfg(key: str, default: Any) -> Any:
    return settings.get(key, default, section="profiler")


def _name_hint(name: str, hints: list[str]) -> bool:
    """Match a hint against a column name.

    Short hints (<=3 chars, like 'id' or 'no') only match as suffix or whole word,
    so 'notes' is not matched by 'no' but 'customerID' is matched by 'id'.
    """
    low = name.lower()
    return any(
        h == low
        or (len(str(h)) <= 3 and low.endswith(str(h)))
        or (len(str(h)) > 3 and str(h) in low)
        for h in hints
    )


def _is_constant(series: pd.Series, threshold: int) -> bool:
    return series.nunique(dropna=True) <= threshold


def _numeric_share(series: pd.Series) -> tuple[pd.Series, float, dict[str, object]]:
    """For text columns: try cleaning; return (numeric_series, share_that_parsed, stats)."""
    numeric, stats = cleaning.clean_numeric_text(series)
    nonnull = series.dropna()
    share = float((numeric.notna().sum()) / len(nonnull)) if len(nonnull) else 0.0
    return numeric, share, stats


def _detect_semantic(series: pd.Series) -> str | None:
    """Pattern-based, offline semantic detection; never inspects values beyond regex."""
    text = series.dropna().astype(str)
    if text.empty:
        return None
    sample = text.head(min(200, len(text)))
    low = sample.str.strip().str.lower()
    not_date_like = ~sample.str.strip().str.match(_DATE_LIKE_RE)
    checks = [
        ("email", sample.str.match(_EMAIL_RE).mean() > 0.7),
        ("url", sample.str.match(_URL_RE).mean() > 0.7),
        (
            "phone",
            (sample.str.match(_PHONE_RE) & not_date_like).mean() > 0.7
            and sample.str.fullmatch(_NATIONAL_ID_RE).mean() < 0.5,
        ),
        ("pincode", sample.str.fullmatch(_PIN_RE).mean() > 0.7),
        ("national_id_like", sample.str.fullmatch(_NATIONAL_ID_RE).mean() > 0.7),
        ("percent", sample.str.contains("%$").mean() > 0.7),
        ("currency", sample.str.contains("[$€£₹]|(?i:\\brs\\b|\\binr\\b)").mean() > 0.7),
        ("gender", low.isin(_GENDER_SET).mean() > 0.7),
        ("city_like", low.isin(_CITY_HINTS).mean() > 0.5),
    ]
    for name, hit in checks:
        if hit:
            return name
    return None


_PII_SEMANTICS = {"email", "phone", "national_id_like"}


def _type_probe(series: pd.Series) -> pd.Series:
    """Deterministic sample for TYPE DETECTION when the column is very large.

    Share-based type rules (numeric-as-text >= 90%, date parse >= 90%) give the
    same verdict on a seeded sample; the full series is still used for the
    actual per-column profiling values.
    """
    cap = int(_cfg("type_sample_rows", 50000))
    if cap > 0 and len(series) > cap:
        return series.sample(n=cap, random_state=42)
    return series


def _column_type(series: pd.Series, name: str) -> tuple[str, dict[str, Any]]:
    """Detect column type using the priority order from the spec."""
    nonnull = series.dropna()
    n_unique = nonnull.nunique()

    if len(nonnull) == 0 or n_unique == 0:
        return "empty", {}
    if n_unique <= int(_cfg("constant_unique_threshold", 1)):
        return "constant", {}

    name_hint_id = _name_hint(name, list(_cfg("id_name_hints", [])))

    # non-numeric dtypes: numeric-as-text and text-dates are checked BEFORE boolean,
    # so a 2-value text numeric column ("1,200"/"500") is not misread as boolean
    probe = _type_probe(series)
    numeric, share, _stats = (
        _numeric_share(probe)
        if not (pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series))
        else (None, 0.0, {})
    )
    if not pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        if share >= float(_cfg("numeric_as_text_ratio", 0.90)):
            return "numeric_as_text", {"numeric_share": share}
        parsed_dates, date_share = cleaning.parse_dates_safe(probe)
        if date_share > float(_cfg("date_parse_success_threshold", 0.90)):
            return "datetime", {"parsed_as": "text_dates", "date_share": date_share}

    if pd.api.types.is_bool_dtype(series) or (
        n_unique <= int(_cfg("boolean_unique_threshold", 2))
        and not pd.api.types.is_numeric_dtype(series)
    ):
        return "boolean", {}

    if pd.api.types.is_numeric_dtype(series) or pd.api.types.is_datetime64_any_dtype(series):
        if pd.api.types.is_datetime64_any_dtype(series):
            return "datetime", {}
        if (
            float(nonnull.nunique() / len(nonnull)) >= float(_cfg("id_unique_ratio", 0.98))
            and name_hint_id
        ):
            return "id", {}
        return "numeric", {}

    if float(n_unique / len(nonnull)) >= float(_cfg("id_unique_ratio", 0.98)):
        avg_len_first = float(nonnull.astype(str).str.len().mean())
        if name_hint_id or _detect_semantic(series) in (
            "email",
            "phone",
            "national_id_like",
            "url",
        ):
            return "id", {}
        if avg_len_first > float(_cfg("text_avg_length_threshold", 50)):
            return "text", {}
        # unique but no id hint: high-cardinality categorical
        return "categorical", {}

    avg_len = float(nonnull.astype(str).str.len().mean())
    if n_unique > int(_cfg("categorical_max_unique", 20)) and float(
        n_unique / len(nonnull)
    ) >= float(_cfg("categorical_ratio", 0.05)):
        if avg_len > float(_cfg("text_avg_length_threshold", 50)):
            return "text", {}
        return "categorical", {}
    return "categorical", {}


def _missing_concentration(df: pd.DataFrame, col: str) -> dict[str, Any] | None:
    """Check whether missingness in `col` concentrates in one category of another column."""
    threshold = float(_cfg("missing_pattern_min_group_share", 0.20))
    missing = df[col].isna()
    n_missing = int(missing.sum())
    if n_missing < 3:
        return None
    for other in df.columns:
        if other == col:
            continue
        other_col = df[other]
        if (
            other_col.nunique(dropna=True) > int(_cfg("categorical_max_unique", 20))
            or other_col.nunique(dropna=True) < 2
        ):
            continue
        grouped = df.loc[missing, other].value_counts(dropna=True)
        if grouped.empty:
            continue
        top_cat, top_count = grouped.index[0], int(grouped.iloc[0])
        share = top_count / n_missing
        if share >= threshold:
            total_in_cat = int((df[other] == top_cat).sum())
            in_rate = top_count / total_in_cat if total_in_cat else 0.0
            out_missing = n_missing - top_count
            out_rows = len(df) - total_in_cat
            out_rate = (out_missing / out_rows) if out_rows else 0.0
            # flag only when missingness inside the group is clearly higher
            # than outside it - not merely because the value is the most common
            lift_threshold = float(_cfg("missing_pattern_min_lift", 2.0))
            if total_in_cat and in_rate >= lift_threshold * out_rate:
                return {
                    "column": col,
                    "concentrated_in": other,
                    "category": str(top_cat),
                    "missing_in_category": top_count,
                    "missing_share_of_all_missing": round(share, 3),
                }
    return None


def outlier_bounds(values: pd.Series, k: float | None = None) -> tuple[float, float]:
    """Robust outlier fences.

    Symmetric data: standard IQR fence. Strongly skewed data (|skew| >=
    profiler.skew_high): log-scale IQR fence (log1p for positive skew, mirrored
    for negative skew), which stops long tails from flagging ordinary values.
    Zero-IQR columns fall back to a MAD fence. Never raises.
    """
    v = pd.to_numeric(values, errors="coerce").dropna()
    v = v[np.isfinite(v)].astype(float)
    if v.empty:
        return (float("nan"), float("nan"))
    k = float(_cfg("outlier_iqr_k", 1.5)) if k is None else float(k)
    q1, q3 = float(v.quantile(0.25)), float(v.quantile(0.75))
    iqr = q3 - q1
    skew = float(v.skew()) if len(v) > 2 else 0.0
    skew_high = float(_cfg("skew_high", 1.0))

    def _mad_fence() -> tuple[float, float] | None:
        mad = float((v - v.median()).abs().median())
        if mad > 0:
            return (float(v.median()) - 3 * mad, float(v.median()) + 3 * mad)
        return None

    if iqr > 0 and abs(skew) <= skew_high:
        return (q1 - k * iqr, q3 + k * iqr)

    if iqr > 0 and abs(skew) > skew_high:
        # skew-adjusted: log-scale IQR
        transformed = None
        if skew > 0 and float(v.min()) > 0:
            transformed = np.log1p(v)
        elif skew < 0 and float(v.max()) < 0:
            transformed = np.log1p(-v)  # mirrored; fences mapped back below
        if transformed is not None:
            tq1, tq3 = float(transformed.quantile(0.25)), float(transformed.quantile(0.75))
            tiqr = tq3 - tq1
            if tiqr > 0:
                tlo, thi = tq1 - k * tiqr, tq3 + k * tiqr
                if skew > 0:
                    return (float(np.expm1(tlo)), float(np.expm1(thi)))
                return (float(-np.expm1(thi)), float(-np.expm1(tlo)))

    return _mad_fence() or (q1 - k * iqr, q3 + k * iqr)


def _profile_numeric(series: pd.Series, name: str) -> dict[str, Any]:
    values = pd.to_numeric(series, errors="coerce").dropna()
    out: dict[str, Any] = {}
    if values.empty:
        return out
    q1, q3 = float(values.quantile(0.25)), float(values.quantile(0.75))
    iqr = q3 - q1
    lo, hi = outlier_bounds(values)
    # 0/1-style binary columns have no meaningful outliers
    if values.nunique() <= 2 and set(values.unique()) <= {0, 1}:
        outliers = 0
    else:
        outliers = int(((values < lo) | (values > hi)).sum())
    out.update(
        {
            "min": _num(float(values.min())),
            "max": _num(float(values.max())),
            "mean": _num(float(values.mean())),
            "median": _num(float(values.median())),
            "std": _num(float(values.std())) if len(values) > 1 else 0.0,
            "iqr": _num(iqr),
            "outlier_count": outliers,
            "outlier_pct": _num(outliers / len(values)),
            "skew": _num(float(values.skew())) if len(values) > 2 else 0.0,
        }
    )
    return out


def _num(value: float) -> float:
    """Convert numpy/python floats to plain floats, removing NaN/inf for JSON safety."""
    if value is None or (isinstance(value, float) and (np.isnan(value) or np.isinf(value))):
        return 0.0
    return float(value)


def _profile_categorical(series: pd.Series) -> dict[str, Any]:
    vc = series.value_counts(dropna=True).head(10)
    return {
        "top_values": [{"value": str(v), "count": int(c)} for v, c in vc.items()],
        "top_share": _num(vc.iloc[0] / len(series.dropna())) if len(vc) else 0.0,
    }


def _profile_datetime(series: pd.Series) -> dict[str, Any]:
    dates = pd.to_datetime(series, errors="coerce").dropna()
    if dates.empty:
        return {}
    span_days = (dates.max() - dates.min()).days
    return {
        "min": str(dates.min().date()),
        "max": str(dates.max().date()),
        "span_days": int(span_days),
    }


_OUTCOME_LIKE = {
    "yes",
    "no",
    "y",
    "n",
    "true",
    "false",
    "churned",
    "retained",
    "exited",
    "stayed",
    "left",
    "defaulted",
    "cancelled",
    "canceled",
}


def _outcome_score(values: list[str]) -> int:
    """How much a 2-unique column looks like a Yes/No outcome vs arbitrary codes."""
    low = {str(v).strip().lower() for v in values}
    if low <= _OUTCOME_LIKE:
        return 2
    if low <= {"0", "1"}:
        return 1
    return 0


def _pick_binary_target(profile: dict[str, Any]) -> str | None:
    hints = [h.lower() for h in _cfg("target_name_hints", [])]
    fallback: tuple[int, str] | None = None
    for col, info in profile["columns"].items():
        if info["type"] not in ("boolean", "categorical") or info["unique"] != 2:
            continue
        if any(str(h) in col.lower() for h in hints):
            return col
        # among unhinted 2-unique columns prefer the most outcome-like values,
        # then the earliest column
        if info.get("top_values"):
            vals = [t["value"] for t in info["top_values"]]
        else:
            vals = []
        score = _outcome_score(vals)
        if fallback is None or score > fallback[0]:
            fallback = (score, col)
    return fallback[1] if fallback else None


def _pick_main_measure(profile: dict[str, Any]) -> str | None:
    hints = [h.lower() for h in _cfg("measure_name_hints", [])]
    numeric_types = ("numeric", "numeric_as_text")
    candidates = [(c, i) for c, i in profile["columns"].items() if i["type"] in numeric_types]
    hinted = [(c, i) for c, i in candidates if any(str(h) in c.lower() for h in hints)]
    pool = hinted or candidates
    if not pool:
        return None

    def rank(ci: tuple[str, dict[str, Any]]) -> tuple[int, int]:
        # clean numeric beats numeric-stored-as-text, then higher cardinality
        return (1 if ci[1]["type"] == "numeric" else 0, int(ci[1]["unique"]))

    return max(pool, key=rank)[0]


def profile(df: pd.DataFrame) -> dict[str, Any]:
    """Profile a dataframe into a JSON-serializable dict."""
    columns: dict[str, Any] = {}
    warnings: list[str] = []
    for col in df.columns:
        series = df[col]
        col_type, extra = _column_type(series, str(col))
        semantic = (
            _detect_semantic(series.dropna().astype(str))
            if col_type not in ("empty", "datetime")
            else None
        )
        info: dict[str, Any] = {
            "type": col_type,
            "semantic": semantic,
            "dtype": str(series.dtype),
            "unique": int(series.nunique(dropna=True)),
            "unique_ratio": _num(series.nunique(dropna=True) / len(series)) if len(series) else 0.0,
            "missing_count": int(series.isna().sum()),
            "missing_pct": _num(series.isna().mean()),
        }
        info.update(extra)
        if col_type in ("numeric", "numeric_as_text"):
            values = series
            if col_type == "numeric_as_text":
                values, _share, stats = _numeric_share(series)
                info["numeric_conversion"] = stats
            info.update(_profile_numeric(values, str(col)))
        elif col_type in ("categorical", "boolean", "text", "id", "constant"):
            if col_type != "empty":
                info.update(_profile_categorical(series))
        elif col_type == "datetime":
            parsed, _share = cleaning.parse_dates_safe(series)
            info.update(_profile_datetime(parsed if parsed.notna().any() else series))
        if info.get("semantic") in _PII_SEMANTICS:
            warnings.append(
                f"Column '{col}' looks like possible PII (semantic={info['semantic']}); "
                "values are never printed or stored."
            )
        columns[str(col)] = info

    dataset_meta = {
        "rows": int(len(df)),
        "columns": int(df.shape[1]),
        "duplicate_rows": int(df.duplicated().sum()),
        "memory_mb": _num(df.memory_usage(deep=True).sum() / 1024 / 1024),
        "column_names": [str(c) for c in df.columns],
    }
    missing_patterns = []
    for col in df.columns:
        if df[col].isna().any():
            found = _missing_concentration(df, str(col))
            if found:
                missing_patterns.append(found)
                warnings.append(
                    f"Missing values in '{col}' are concentrated in "
                    f"'{found['concentrated_in']}' == '{found['category']}' (not random)."
                )

    result = {
        "dataset": dataset_meta,
        "columns": columns,
        "missing_patterns": missing_patterns,
        "warnings": warnings,
    }
    result["likely_target"] = _pick_binary_target(result)
    result["likely_measure"] = _pick_main_measure(result)
    return result
