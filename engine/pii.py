"""PII detection and masking (pattern + column-name based, offline, values never reported).

`detect_pii` returns one row per flagged column: column name, pii_type,
confidence ('certain'/'possible') and the match percentage ONLY — never any
cell value. `mask_columns` returns a masked copy for in-memory analysis;
masked data is never written to disk.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

import pandas as pd

from engine import settings

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
_PHONE_RE = re.compile(r"^(\+?\d[\d\s().-]{5,17}\d)$")
_AADHAAR_RE = re.compile(r"^(\d{12}|\d{4}\s\d{4}\s\d{4})$")
_PAN_RE = re.compile(r"^[A-Za-z]{5}\d{4}[A-Za-z]$")
_CARD_RE = re.compile(r"^(\d{4}[\s-]?){3,4}\d{1,7}$")

_NAME_CERTAIN_HINTS = ("aadhaar", "uidai", "ssn", "social_security", "passport_no")
_NAME_POSSIBLE_HINTS = (
    "phone",
    "mobile",
    "tel",
    "contact_no",
    "pan_no",
    "customer_id",
    "user_id",
    "account_no",
    "national_id",
    "email",
)


def _cfg(key: str, default: Any) -> Any:
    return settings.get(key, default, section="pii")


def _luhn_valid(digits: str) -> bool:
    total, parity = 0, len(digits) % 2
    for i, ch in enumerate(digits):
        d = ord(ch) - 48
        if i % 2 == parity:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def _sample(series: pd.Series, n: int = 200) -> pd.Series:
    s = series.dropna().astype(str).str.strip()
    s = s[s != ""]
    return s if len(s) <= n else s.sample(n=n, random_state=42)


def _name_hits(col: str, hints: tuple[str, ...]) -> bool:
    low = col.lower()
    return any(h in low for h in hints)


def detect_pii(df: pd.DataFrame) -> list[dict[str, Any]]:
    """Flag possible-PII columns. Reports metadata only — never cell values."""
    findings: list[dict[str, Any]] = []
    email_min = float(_cfg("email_match_min", 0.70))
    phone_min = float(_cfg("phone_match_min", 0.50))
    pan_min = float(_cfg("pan_match_min", 0.70))
    luhn_min = float(_cfg("luhn_match_min", 0.80))
    for col in df.columns:
        sample = _sample(df[col])
        if sample.empty:
            continue

        total = len(sample)

        def pct(mask: pd.Series, _total: int = total) -> float:
            return float(mask.sum()) / _total

        is_email = sample.map(lambda v: bool(_EMAIL_RE.match(v)))
        is_phone = sample.map(lambda v: bool(_PHONE_RE.match(v)))
        is_aadhaar = sample.map(lambda v: bool(_AADHAAR_RE.match(v)))
        is_pan = sample.map(lambda v: bool(_PAN_RE.match(v)))
        is_card = sample.map(
            lambda v: bool(_CARD_RE.match(v)) and _luhn_valid(re.sub(r"[\s-]", "", v))
        )

        # email: distinctive pattern
        if pct(is_email) >= email_min:
            findings.append(_finding(col, "email", "certain", pct(is_email)))
            continue

        # credit-card: Luhn-valid 13-19 digit numbers are near-unambiguous
        if pct(is_card) >= luhn_min:
            findings.append(_finding(col, "credit_card", "certain", pct(is_card)))
            continue

        # PAN: highly distinctive format
        if pct(is_pan) >= pan_min:
            findings.append(_finding(col, "pan", "certain", pct(is_pan)))
            continue

        # Aadhaar-like: 12 digits — a plain 12-digit order number must stay
        # 'possible'; only an explicit name makes it certain. Checked before
        # the looser phone pattern so 12-digit IDs are not called 'phone'.
        if pct(is_aadhaar) >= float(_cfg("aadhaar_match_min", 0.70)):
            conf = "certain" if _name_hits(col, _NAME_CERTAIN_HINTS) else "possible"
            findings.append(_finding(col, "aadhaar_like", conf, pct(is_aadhaar)))
            continue

        # phone: needs the column name for certainty
        if pct(is_phone) >= phone_min:
            conf = (
                "certain"
                if _name_hits(col, _NAME_CERTAIN_HINTS + ("phone", "mobile", "tel"))
                else "possible"
            )
            findings.append(_finding(col, "phone", conf, pct(is_phone)))
            continue

        # ID-like: name-driven
        if _name_hits(col, _NAME_CERTAIN_HINTS):
            findings.append(_finding(col, "id_like", "certain", 1.0))
        elif _name_hits(col, _NAME_POSSIBLE_HINTS):
            findings.append(_finding(col, "id_like", "possible", 1.0))
    return findings


def _finding(column: str, pii_type: str, confidence: str, match_pct: float) -> dict[str, Any]:
    return {
        "column": str(column),
        "pii_type": pii_type,
        "confidence": confidence,
        "match_pct": round(match_pct, 3),
    }


def mask_columns(df: pd.DataFrame, columns: list[str], method: str = "partial") -> pd.DataFrame:
    """Return a masked COPY; the input is never mutated, nothing touches disk.

    - 'partial': keep the first 2 characters, mask the rest (e.g. 'ab****')
    - 'hash': short deterministic sha256 prefix (same value -> same mask)
    """
    out = df.copy()
    for col in columns:
        if col not in out.columns:
            continue
        if method == "hash":
            out[col] = out[col].map(
                lambda v: (
                    hashlib.sha256(str(v).encode()).hexdigest()[:10] + "…"
                    if pd.notna(v) and str(v).strip() != ""
                    else v
                )
            )
        else:  # partial
            out[col] = out[col].map(
                lambda v: (
                    str(v)[:2] + "*" * max(0, min(8, len(str(v)) - 2))
                    if pd.notna(v) and str(v).strip() != ""
                    else v
                )
            )
    return out


def pii_banner_lines(findings: list[dict[str, Any]]) -> list[str]:
    """Human banner text: 'column — type (confidence, X% match)'."""
    return [
        f"{f['column']} — {f['pii_type']} "
        f"({f['confidence']}, {round(f['match_pct'] * 100)}% match)"
        for f in findings
    ]
