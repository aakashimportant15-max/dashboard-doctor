"""File loading: csv/xlsx/xls, encoding fallback, header detection, size guard."""

from __future__ import annotations

import csv
import io
import logging
from collections import Counter
from pathlib import Path
from typing import Any

import pandas as pd

from engine import settings

logger = logging.getLogger(__name__)


class LoadError(Exception):
    """Raised only for truly unreadable files (missing path, bad zip, unknown format)."""


def _cfg(key: str, default: Any) -> Any:
    return settings.get(key, default, section="loader")


_MB = 1024 * 1024


def _csv_chunk_cfg() -> tuple[float, int, int, int, int]:
    """(chunk_threshold_bytes, chunk_rows, max_rows, sample_seed, chunk_threshold_mb)."""
    from engine import settings

    return (
        float(settings.get("chunk_threshold_mb", 100, section="loader")) * _MB,
        int(settings.get("chunk_rows", 200000, section="loader")),
        int(settings.get("max_rows", 500000, section="loader")),
        int(settings.get("sample_seed", 42, section="loader")),
        float(settings.get("chunk_threshold_mb", 100, section="loader")),
    )


def _coerce_dtypes(df: pd.DataFrame) -> pd.DataFrame:
    """Re-apply pandas-style type inference after string-mode chunked reading.

    Chunks are read with dtype=str so mixed chunks cannot create mixed-type
    columns; after concatenation each column is coerced exactly the way the
    whole-file read would have inferred it: numeric if every value parses,
    bool for True/False columns, otherwise left as text.
    """
    for col in df.columns:
        s = df[col]
        if pd.api.types.is_numeric_dtype(s) or pd.api.types.is_bool_dtype(s):
            continue
        sn = s.dropna()
        if sn.empty:
            continue
        if not sn.map(lambda v: isinstance(v, str)).all():
            continue
        try:
            df[col] = pd.to_numeric(s)
            continue
        except (ValueError, TypeError):
            pass
        low = sn.str.strip().str.lower()
        if low.isin(["true", "false"]).all():
            df[col] = low.map({"true": True, "false": False}).reindex(s.index)
    return df


def _csv_header_skiprows(
    source: Path | io.BytesIO, enc: str
) -> tuple[list[int] | None, str | None]:
    """Detect junk rows above the header from the first rows only (bounded RAM)."""
    candidates = int(_cfg("header_max_candidates", 10))
    min_ratio = float(_cfg("header_min_nonnull_ratio", 0.6))
    if isinstance(source, io.BytesIO):
        source.seek(0)
    try:
        peek = pd.read_csv(source, encoding=enc, nrows=candidates + 1)
    except Exception:
        return None, None
    finally:
        if isinstance(source, io.BytesIO):
            source.seek(0)
    if peek.empty:
        return None, None
    for idx in range(min(candidates, len(peek))):
        if _looks_like_header(peek, idx, min_ratio):
            if idx == 0:
                return None, None
            return list(range(idx)), (
                f"Header row moved from row 1 to row {idx + 1}; skipped {idx} junk/title row(s)."
            )
    return None, None


def _read_csv_chunked(source: Path | io.BytesIO, enc: str) -> tuple[pd.DataFrame, list[str]]:
    """Stream a large CSV in bounded chunks and keep a deterministic sample.

    Pass 1 counts rows chunk by chunk (nothing is accumulated); if the total
    fits within max_rows the second pass keeps every row (still never holding
    more than one chunk + the growing frame), otherwise each chunk contributes
    a proportional deterministic sample (seed + chunk index) of at most
    max_rows rows overall. Input is never mutated and never written to disk.
    """
    _threshold, chunk_rows, max_rows, seed, _mb = _csv_chunk_cfg()
    warnings: list[str] = []
    if isinstance(source, io.BytesIO):
        source.seek(0)

    # header detection on a tiny peek only (cheap, bounded)
    skip, header_warn = _csv_header_skiprows(source, enc)
    kwargs: dict[str, Any] = {"encoding": enc, "chunksize": chunk_rows, "dtype": str}
    if skip:
        kwargs["skiprows"] = skip
        warnings.append(header_warn)

    total = 0
    for chunk in pd.read_csv(source, **kwargs):
        total += len(chunk)
    if total == 0:
        return pd.DataFrame(), warnings

    if isinstance(source, io.BytesIO):
        source.seek(0)

    def _chunks() -> Any:
        return pd.read_csv(source, **kwargs)

    if total <= max_rows:
        df = pd.concat([c for c in _chunks()], ignore_index=True)
        df = _coerce_dtypes(df)
        return df, warnings

    # proportional per-chunk sampling: chunk i contributes round(K * n_i / N)
    parts: list[pd.DataFrame] = []
    taken = 0
    for i, chunk in enumerate(_chunks()):
        k = min(len(chunk), int(round(max_rows * len(chunk) / total)))
        if k > 0:
            parts.append(chunk.sample(n=k, random_state=seed + i))
        taken += k
    df = pd.concat(parts, ignore_index=True)
    if len(df) > max_rows:  # rounding overshoot: trim deterministically
        df = df.sample(n=max_rows, random_state=seed).reset_index(drop=True)
    df = _coerce_dtypes(df)
    warnings.append(
        f"File has {total} rows, above the limit of {max_rows}; "
        f"deterministically sampled {len(df)} rows (seed={seed})."
    )
    return df, warnings


def _encoding_fallback_chunked(
    source: Path | io.BytesIO,
) -> tuple[pd.DataFrame, list[str]]:
    """Encoding fallback for the chunked (large-file) CSV path."""
    warnings: list[str] = []
    last_error: Exception | None = None
    for enc in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            df, chunk_warns = _read_csv_chunked(source, enc)
            if enc == "latin-1":
                warnings.append("File was not valid UTF-8; decoded with latin-1.")
            warnings.extend(chunk_warns)
            return df, warnings
        except UnicodeDecodeError as exc:
            last_error = exc
        except pd.errors.EmptyDataError:
            return pd.DataFrame(), warnings
        except pd.errors.ParserError:
            # malformed (ragged) huge CSV: fall back to the whole-file ragged
            # reader (only malformed files pay the extra memory)
            if isinstance(source, io.BytesIO):
                source.seek(0)
                df = _read_ragged_csv(source.getvalue(), enc)
            else:
                df = _read_ragged_csv(source, enc)
            warnings.append("Header row moved: skipped ragged junk/title row(s) above the header.")
            return df, warnings
    raise LoadError(f"Could not decode file with utf-8, utf-8-sig or latin-1: {last_error}")


def _encoding_fallback(
    source: Path | io.BytesIO, sheet: str | None, kwargs: dict[str, Any]
) -> tuple[pd.DataFrame, list[str]]:
    """Try utf-8, utf-8-sig, then latin-1 for csv/text files (path or in-memory bytes)."""
    warnings: list[str] = []
    last_error: Exception | None = None
    for enc in ("utf-8", "utf-8-sig", "latin-1"):
        if isinstance(source, io.BytesIO):
            source.seek(0)
        try:
            df = pd.read_csv(source, encoding=enc, **kwargs)
            if enc == "latin-1":
                warnings.append("File was not valid UTF-8; decoded with latin-1.")
            return df, warnings
        except UnicodeDecodeError as exc:
            last_error = exc
        except pd.errors.EmptyDataError:
            return pd.DataFrame(), warnings
        except pd.errors.ParserError:
            # ragged rows (e.g. title rows above the header); rebuild manually
            if isinstance(source, io.BytesIO):
                source.seek(0)
                df = _read_ragged_csv(source.getvalue(), enc)
            else:
                df = _read_ragged_csv(source, enc)
            warnings.append("Header row moved: skipped ragged junk/title row(s) above the header.")
            return df, warnings
    raise LoadError(f"Could not decode file with utf-8, utf-8-sig or latin-1: {last_error}")


def _read_ragged_csv(source: Path | bytes, enc: str) -> pd.DataFrame:
    """Rebuild a frame from a csv with ragged rows: keep rows of the modal width."""
    text = source.decode(enc) if isinstance(source, bytes) else source.read_text(encoding=enc)
    rows = [row for row in csv.reader(io.StringIO(text)) if row]
    if not rows:
        return pd.DataFrame()
    widths = Counter(len(r) for r in rows)
    modal = widths.most_common(1)[0][0]
    kept = [r for r in rows if len(r) == modal]
    if len(kept) < 2:
        return pd.DataFrame()
    header = [str(c).strip() for c in kept[0]]
    body = kept[1:]
    return pd.DataFrame(body, columns=header)


def _strip_column_names(df: pd.DataFrame) -> pd.DataFrame:
    df.columns = [str(c).strip() for c in df.columns]
    return df


def _rename_duplicate_columns(df: pd.DataFrame) -> tuple[pd.DataFrame, str | None]:
    """Rename repeated column names to col, col_1, col_2 ... Returns (df, warning).

    pandas already mangles csv duplicates to 'a.1'; we normalize those to 'a_1'.
    """
    import re as _re

    cols = [str(c) for c in df.columns]
    seen: dict[str, int] = {}
    new_cols: list[str] = []
    renames: list[tuple[str, str]] = []
    mangled = _re.compile(r"^(.*)\.(\d+)$")
    for c in cols:
        m = mangled.match(c)
        if m and m.group(1) in cols:
            c = f"{m.group(1)}_{m.group(2)}"
        if c in seen:
            seen[c] += 1
            new_cols.append(f"{c}_{seen[c]}")
            renames.append((c, new_cols[-1]))
        else:
            seen[c] = 0
            new_cols.append(c)
    if new_cols == cols:
        return df, None
    df = df.copy()
    df.columns = new_cols
    if renames:
        pairs = ", ".join(f"'{old}' -> '{new}'" for old, new in renames)
        return df, f"Duplicate column names renamed: {pairs}."
    return df, "Duplicate column names normalized (pandas mangling)."


def _looks_like_header(df: pd.DataFrame, row_idx: int, min_ratio: float) -> bool:
    """A row is a plausible header when most cells are non-null short-ish strings."""
    row = df.iloc[row_idx]
    nonnull = row.notna().sum()
    if len(row) == 0 or nonnull == 0:
        return False
    if nonnull / len(row) < min_ratio:
        return False
    str_cells = row.dropna().astype(str)
    # all cells must BE strings (or NaN) - astype(str) here would erase type
    # info and make a data row with a NaN look like a header (real bug seen on
    # telemetry CSVs: the header row was demoted into the data)
    all_string = bool(len(row.dropna()) and row.dropna().map(lambda v: isinstance(v, str)).all())
    if not all_string:
        return False
    # header cells are usually short and not purely numeric
    non_numeric = sum(1 for v in str_cells if not pd.api.types.is_number(v))
    return non_numeric >= max(1, int(0.8 * len(str_cells)))


def _detect_header_row(df_raw: pd.DataFrame) -> tuple[pd.DataFrame, str | None]:
    """Skip junk/title rows above the real header. Returns (fixed_df, warning)."""
    max_candidates = int(_cfg("header_max_candidates", 10))
    min_ratio = float(_cfg("header_min_nonnull_ratio", 0.6))
    if df_raw.empty:
        return df_raw, None
    limit = min(max_candidates, len(df_raw))
    for idx in range(limit):
        if _looks_like_header(df_raw, idx, min_ratio):
            if idx == 0:
                return df_raw, None
            new_header = [str(v).strip() for v in df_raw.iloc[idx]]
            body = df_raw.iloc[idx + 1 :].reset_index(drop=True)
            body.columns = new_header
            return (
                body,
                f"Header row moved from row 1 to row {idx + 1}; skipped {idx} junk/title row(s).",
            )
    return df_raw, None


def _size_guard(df: pd.DataFrame) -> tuple[pd.DataFrame, str | None]:
    """Deterministically sample when rows exceed max_rows."""
    max_rows = int(_cfg("max_rows", 500000))
    if len(df) <= max_rows:
        return df, None
    seed = int(_cfg("sample_seed", 42))
    sampled = df.sample(n=max_rows, random_state=seed).reset_index(drop=True)
    warn = (
        f"File has {len(df)} rows, above the limit of {max_rows}; "
        f"deterministically sampled {max_rows} rows (seed={seed})."
    )
    return sampled, warn


def list_sheets(path: Path) -> list[str]:
    """Return all sheet names of an Excel file (empty list for non-Excel)."""
    if path.suffix.lower() in (".xlsx", ".xls"):
        try:
            return list(pd.ExcelFile(path).sheet_names)
        except Exception as exc:
            raise LoadError(f"Cannot read Excel sheets: {exc}") from exc
    return []


def load_file(path: str | Path, sheet: str | None = None) -> tuple[pd.DataFrame, list[str]]:
    """Load a csv/xlsx/xls file. Returns (dataframe, warnings). Raises LoadError if unreadable."""
    p = Path(path)
    if not p.exists() or not p.is_file():
        raise LoadError(f"File not found: {p}")
    suffix = p.suffix.lower()
    if suffix in (".xlsx", ".xls"):
        size_mb = p.stat().st_size / _MB
        limit = float(_cfg("max_excel_mb", 100))
        if size_mb > limit:
            raise LoadError(
                f"Excel file too large to open safely ({size_mb:.0f} MB > {limit:g} MB limit). "
                "Please export the sheet as CSV and upload that instead."
            )
        try:
            data = p.read_bytes()
        except OSError as exc:
            raise LoadError(f"Cannot read file: {exc}") from exc
        return load_bytes(data, p.name, sheet=sheet)
    if suffix in (".csv", ".txt", ""):
        threshold_mb = float(_cfg("chunk_threshold_mb", 100))
        size_mb = p.stat().st_size / _MB
        if size_mb > threshold_mb:
            # stream straight from disk: the file bytes are never copied whole
            try:
                df, warnings = _encoding_fallback_chunked(p)
            except LoadError:
                raise
            except Exception as exc:
                raise LoadError(f"Cannot read file: {exc}") from exc
            return _finalize(df, warnings, skip_header_detect=True)
        try:
            data = p.read_bytes()
        except OSError as exc:
            raise LoadError(f"Cannot read file: {exc}") from exc
        return load_bytes(data, p.name, sheet=sheet)
    try:
        data = p.read_bytes()
    except OSError as exc:
        raise LoadError(f"Cannot read file: {exc}") from exc
    return load_bytes(data, p.name, sheet=sheet)


def load_bytes(data: bytes, name: str, sheet: str | None = None) -> tuple[pd.DataFrame, list[str]]:
    """Load csv/xlsx/xls content from in-memory bytes only (no disk cache).

    Used by the Streamlit app so uploaded files are never written to disk.
    Returns (dataframe, warnings); raises LoadError if unreadable.
    """
    suffix = Path(name).suffix.lower()
    warnings: list[str] = []

    if suffix in (".xlsx", ".xls"):
        size_mb = len(data) / _MB
        limit = float(_cfg("max_excel_mb", 100))
        if size_mb > limit:
            raise LoadError(
                f"Excel file too large to open safely ({size_mb:.0f} MB > {limit:g} MB limit). "
                "Please export the sheet as CSV and upload that instead."
            )
        buffer = io.BytesIO(data)
        try:
            sheets = list(pd.ExcelFile(buffer).sheet_names)
        except Exception as exc:
            raise LoadError(f"Cannot open Excel file: {exc}") from exc
        chosen = sheet if sheet else None
        df = None
        # default: first non-empty sheet
        for xls_name in ([chosen] if chosen else sheets):
            buffer.seek(0)
            try:
                candidate = pd.read_excel(buffer, sheet_name=xls_name)
            except Exception as exc:
                raise LoadError(f"Cannot read sheet '{xls_name}': {exc}") from exc
            if not candidate.empty and not _all_null(candidate):
                df = candidate
                break
        if df is None:
            if chosen and chosen in sheets:
                return pd.DataFrame(), [f"Sheet '{chosen}' is empty."]
            return pd.DataFrame(), ["Excel file has no non-empty sheets."]
        if not chosen and len(sheets) > 1:
            warnings.append(
                f"Multiple sheets found: {sheets}. Used '{sheets[0] if sheets else ''}'."
            )
    elif suffix in (".csv", ".txt", ""):
        threshold = float(_cfg("chunk_threshold_mb", 100)) * _MB
        if len(data) > threshold:
            df, chunk_warns = _encoding_fallback_chunked(io.BytesIO(data))
            warnings.extend(chunk_warns)
            return _finalize(df, warnings, skip_header_detect=True)
        df, enc_warn = _encoding_fallback(io.BytesIO(data), None, {})
        warnings.extend(enc_warn)
    else:
        raise LoadError(f"Unsupported file type: '{suffix}'. Supported: .csv, .xlsx, .xls")

    return _finalize(df, warnings)


def _finalize(
    df: pd.DataFrame, warnings: list[str], skip_header_detect: bool = False
) -> tuple[pd.DataFrame, list[str]]:
    """Shared post-load steps: strip, header check, dup rename, size guard, empties."""
    df = _strip_column_names(df)
    if not skip_header_detect:
        df, header_warn = _detect_header_row(df)
        if header_warn:
            warnings.append(header_warn)
            df = _strip_column_names(df)
    df, dup_warn = _rename_duplicate_columns(df)
    if dup_warn:
        warnings.append(dup_warn)
    df, size_warn = _size_guard(df)
    if size_warn:
        warnings.append(size_warn)

    # drop fully-empty rows and columns (common in Excel exports)
    if not df.empty:
        df = df.dropna(how="all")
        empty_cols = [c for c in df.columns if df[c].isna().all()]
        if empty_cols and len(empty_cols) < len(df.columns):
            df = df.drop(columns=empty_cols)
            warnings.append(f"Dropped empty column(s): {', '.join(map(str, empty_cols))}.")
    return df, warnings


def _all_null(df: pd.DataFrame) -> bool:
    return bool(df.empty or df.isna().all().all())


def data_fingerprint(df: pd.DataFrame) -> str:
    """Cheap deterministic fingerprint of a frame: shape + column names + sampled hashes."""
    import hashlib

    h = hashlib.sha256()
    h.update(f"{df.shape[0]}x{df.shape[1]}".encode())
    h.update("|".join(map(str, df.columns)).encode())
    if not df.empty:
        step = max(1, len(df) // 100)
        for i in range(0, len(df), step):
            row = df.iloc[i]
            h.update("|".join("" if pd.isna(v) else str(v) for v in row).encode())
    return h.hexdigest()
