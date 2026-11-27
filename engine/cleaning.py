"""Text cleaning helpers: currency/percent/comma numbers and safe date parsing.

All conversions are vectorized; no per-cell Python loops.
"""

from __future__ import annotations

import logging
import re
import warnings

import pandas as pd

logger = logging.getLogger(__name__)

_CURRENCY_SYMBOLS = "$€£¥₹"
_CURRENCY_WORDS = ("rs", "inr", "usd", "eur", "gbp", "pounds", "dollars", "rupees")
_BLANK_STRINGS = {"", "na", "n/a", "nan", "null", "-", "none"}

# one pattern that matches every numeric-ish text form we accept

_NUMISH = re.compile(
    r"^\s*(?:(?i:rs|inr|usd|eur|gbp|pounds|dollars|rupees)\s*)?[$€£¥₹]?\s*"
    r"[-+]?\(?\s*[\d][\d,]*\.?\d*\s*\)?\s*%?\s*$"
)


def _is_numish(text: pd.Series) -> pd.Series:
    return text.str.fullmatch(_NUMISH).fillna(False)


def clean_numeric_text(series: pd.Series) -> tuple[pd.Series, dict[str, object]]:
    """Convert text numbers ("1,200", "$500", "Rs 1,200", "45%", "(300)") to floats.

    Returns (numeric_series, stats) where stats reports how many values converted
    and the breakdown by kind.
    """
    total = len(series)
    if total == 0:
        return pd.to_numeric(pd.Series(dtype=float)), {
            "total": 0,
            "already_numeric": 0,
            "converted": 0,
            "blank": 0,
            "unparsed": 0,
            "kinds": {},
            "conversion_rate": 0.0,
        }
    is_numeric_dtype = pd.api.types.is_numeric_dtype(series)
    already_num = int(series.notna().sum()) if is_numeric_dtype else 0
    if is_numeric_dtype:
        stats: dict[str, object] = {
            "total": total,
            "already_numeric": already_num,
            "converted": 0,
            "blank": int(series.isna().sum()),
            "unparsed": 0,
            "kinds": {},
            "conversion_rate": 0.0,
        }
        return series.astype(float), stats

    text = series.astype("string")
    isna = text.isna()
    stripped = text.fillna("").str.strip()
    blanks = int((isna | stripped.str.lower().isin(_BLANK_STRINGS)).sum())
    numish = _is_numish(stripped)

    kinds = {
        "percent": int((stripped.str.contains("%") & numish).sum()),
        "currency": int(
            (
                stripped.str.contains("[$€£¥₹]|(?i:\\b(?:rs|inr|usd|eur|gbp)\\b)", regex=True)
                & numish
            ).sum()
        ),
        "comma": int((stripped.str.contains(",") & numish).sum()),
        "bracket_negative": int((stripped.str.contains("^\\(.*\\)$", regex=True) & numish).sum()),
    }

    cleaned = stripped.where(numish, "")
    # strip currency words, symbols, percent, commas, spaces, parentheses
    cleaned = cleaned.str.replace(
        r"(?i)\b(rs|inr|usd|eur|gbp|pounds|dollars|rupees)\b", "", regex=True
    )
    cleaned = cleaned.str.replace(r"[$€£¥₹%,()\s]", "", regex=True)
    # "(300)" style already lost its parens; restore the sign
    negative = stripped.str.contains("^\\(.*\\)$", regex=True).fillna(False) & numish
    numeric = pd.to_numeric(cleaned, errors="coerce")
    numeric = numeric.where(~negative, -numeric.abs())
    converted = int(numeric.notna().sum())

    stats = {
        "total": total,
        "already_numeric": 0,
        "converted": converted,
        "blank": blanks,
        "unparsed": int(total - already_num - converted - blanks),
        "kinds": {k: v for k, v in kinds.items() if v > 0},
        "conversion_rate": round(converted / total, 4) if total else 0.0,
    }
    return numeric, stats


_COMMON_DATE_FORMATS = [
    "%Y-%m-%d",
    "%d-%m-%Y",
    "%m-%d-%Y",
    "%Y/%m/%d",
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%d.%m.%Y",
    "%Y-%m-%d %H:%M:%S",
    "%d %b %Y",
    "%d %B %Y",
    "%b %d, %Y",
    "%B %d, %Y",
    "%Y%m%d",
]


def _sniff_formats(sample: pd.Series) -> list[str]:
    """Return the subset of _COMMON_DATE_FORMATS that parse at least one sample value."""
    candidates: list[str] = []
    probe = sample.head(10)
    for fmt in _COMMON_DATE_FORMATS:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            attempt = pd.to_datetime(probe, format=fmt, errors="coerce")
        if attempt.notna().any():
            candidates.append(fmt)
    return candidates  # empty list means: skip the explicit-format pass entirely


def parse_dates_safe(series: pd.Series) -> tuple[pd.Series, float]:
    """Parse dates from text without treating plain numbers as dates.

    Returns (datetime_series, success_rate) where success_rate is the share of
    non-null values that parsed. Never returns dates for numeric columns.
    """
    if pd.api.types.is_numeric_dtype(series):
        return pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]"), 0.0
    text = series.astype("string")
    nonnull = text.dropna()
    if nonnull.empty:
        return pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]"), 0.0

    parsed_parts: list[pd.Series] = []
    remaining = nonnull
    formats = _sniff_formats(nonnull)
    for fmt in formats:
        if remaining.empty:
            break
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            attempt = pd.to_datetime(remaining, format=fmt, errors="coerce")
        good = attempt.dropna()
        if not good.empty:
            parsed_parts.append(good)
            remaining = remaining.drop(good.index)
    if not remaining.empty:
        # only pay for the slow flexible fallback when the sample actually looks datey
        probe_rate = 0.0
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                probe = pd.to_datetime(remaining.head(20), errors="coerce")
                probe_rate = float(probe.notna().mean()) if len(probe) else 0.0
            except (ValueError, TypeError, OverflowError):
                probe_rate = 0.0
        if probe_rate < 0.3:
            fallback = pd.Series(pd.NaT, index=remaining.index, dtype="datetime64[ns]")
            good = fallback.dropna()
        else:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                try:
                    fallback = pd.to_datetime(remaining, errors="coerce")
                except (ValueError, TypeError, OverflowError):
                    fallback = pd.Series(pd.NaT, index=remaining.index, dtype="datetime64[ns]")
            good = fallback.dropna()
        if not good.empty:
            # never treat plain numbers as dates (vectorized isdigit check)
            as_text = remaining.loc[good.index].astype("string")
            numeric_like = as_text.str.strip().str.isdigit().fillna(False)
            good = good[~numeric_like.reindex(good.index).fillna(True)]
            if not good.empty:
                parsed_parts.append(good)
            remaining = remaining.drop(good.index)

    if parsed_parts:
        parsed = pd.concat(parsed_parts).reindex(series.index)
        # clamp to nanosecond bounds: anything beyond pandas' range becomes NaT
        lo, hi = pd.Timestamp.min, pd.Timestamp.max
        try:
            in_bounds = (parsed >= lo) & (parsed <= hi)
            parsed = parsed.where(in_bounds, pd.NaT).astype("datetime64[ns]")
        except (ValueError, TypeError, pd.errors.OutOfBoundsDatetime):
            parsed = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
    else:
        parsed = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
    success = float(parsed.notna().sum() / len(nonnull)) if len(nonnull) else 0.0
    return parsed, success
