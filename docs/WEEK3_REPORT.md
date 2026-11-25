# Week 3 Report

Status table for every Week 3 deliverable. Numbers in this report are real
output from runs in this workspace; anything that could not be verified here is
marked NOT VERIFIED or HUMAN STEP REQUIRED. Tests use synthetic data only;
`data/real/` was never read (it was empty — the real 1.49M-row file has not
been dropped into it).

## Status of deliverables

| # | Deliverable | Status | Evidence |
|---|-------------|--------|----------|
| A1 | Trend insight on the displayed series | DONE | Shared `bin_line_data`/`display_series` helper used by renderer AND insights; test `test_trend_insight_matches_chart_stats_on_displayed_series` — chart stats r and insight r both `0.8313`, difference < 1e-6, direction agrees |
| A2 | Trend insights only on datetime-x charts | DONE | `generate_insights` drops `Trend` insights when the chart x is not a datetime column; never on scatter/density with non-time x |
| A3 | Weak/noisy series -> "no clear trend" + weak label | DONE | `test_weak_displayed_series_no_clear_trend_tied_to_weak_label` — text contains both "no clear trend" and "statistically significant but weak"; r=0.22 within [0.10, 0.30) |
| A4 | Outlier fix text caps at 4 columns + "+N more" | DONE | `test_outlier_fix_text_caps_four_columns_plus_n_more` — 6 outlier columns renders "outliers on m0, m1, m2, m3 (+2 more) (+10.0 points)"; no duplication |
| A5 | Top-3: at most 2 relationship charts | DONE | `test_top3_at_most_two_relationship_charts` + margin/window check against `charts` settings; benchmark 31/31 unchanged |
| A6 | `slow` pytest marker + docs | DONE | pyproject `markers`, `pytestmark` on `tests/test_app.py` and `tests/test_large_files.py`; `pytest -m "not slow"` documented in README and docs/UPDATING.md |
| B1 | Offline proof scripts (ps1 + sh) | DONE | `scripts/verify_offline.ps1` and `scripts/verify_offline.sh`; sh run: 6/6 PASS, exit 0 (docker build, CLI with `--network none`, AST + socket-blocked tests, loopback-only ports, telemetry off, no data/real mount) |
| B2 | Release workflow | DONE | `VERSION` = 1.0.0, `CHANGELOG.md` (Keep-a-Changelog), `scripts/release.ps1` (never pushes), `docs/UPDATING.md`; `release.ps1 -Bump none` ran end-to-end: ruff, black, full pytest, benchmark, offline battery, docker build tagged `dashboard-doctor:v1.0.0` + `:latest`, commit `d5b2b80 "Release v1.0.0"`, local tag `v1.0.0` |
| B3 | PII detection + masking | DONE | `engine/pii.py` (96% coverage, 15 tests in `tests/test_pii.py`); UI banner in Overview with "Mask these columns (partial)/(hash)" buttons; mask applied in memory before re-analysis and export; never written to disk (monkeypatched `open` test); 12-digit order-number column classified "possible", not "certain" |
| B4 | Full-dashboard export + design checks in UI | DONE | `state.build_full_dashboard_html`: KPI cards + top-3 charts (plotly.js inlined once) + reasons + statistics + insights + design checks; `test_full_dashboard_html_under_10mb_for_500k_rows` passed; `dashboard_warnings` surfaced in Export tab expander and inside the HTML |
| B5 | CI pipeline + badges | DONE (files) / **NOT VERIFIED on GitHub** | `.github/workflows/ci.yml` validated locally with pyyaml (jobs: test, docker; matrix 3.11/3.12; `pytest -m "not slow"` on PRs, full on main; coverage >= 85% gate; coverage artifact; docker build + `--network none` smoke). No GitHub run happened — nothing was pushed (HUMAN STEP: push to a GitHub repo, then confirm the CI run) |

## Gate A (Part A) — real output

```
287 passed in 550.35s (0:09:10)          pytest --cov=engine, TOTAL 2136 213 90%
All checks passed!                        ruff check .
48 files would be left unchanged.         black --check .
Cases: 31 / Top-1 match: 100.0% / Top-3 match: 100.0%    benchmarks/run_benchmark.py
```

Commit: `4cc282b`.

## Gate B (Part B) — real output

- Full suite (after B1-B5): `305 passed in 533.29s (0:08:53)`, `TOTAL 2221 217 90%` (>= 85% floor).
- ruff: `All checks passed!`; black: `50 files would be left unchanged.`
- benchmark: `Cases: 31 / Top-1 match: 100.0% / Top-3 match: 100.0%`
- `scripts/verify_offline.sh`: 6/6 PASS, exit 0 (see B1 row).
- AppTest flow (upload -> analysis -> export -> mask PII -> full dashboard):
  `test_pii_banner_mask_and_full_dashboard_export` — upload of a 300-row
  synthetic CSV with an `email` column, mask button click, masked df
  (`us***...`), re-analysis on 300 rows, full-dashboard HTML present.
- Headless app: `streamlit run app/main.py` on port 8503 -> `/_stcore/health`
  HTTP 200, root HTTP 200.
- `release.ps1 -Bump none`: exit 0; images `dashboard-doctor:v1.0.0` and
  `dashboard-doctor:latest`; commit `d5b2b80`; local tag `v1.0.0`.

## Known limitations

- CI has never executed on GitHub (nothing pushed). Badges are placeholders
  until a real repository URL exists.
- `engine/pii.py` confidence is heuristic (pattern + column-name based); a
  12-digit order-number column is flagged "possible" by design and may appear
  as PII in the banner even when it is a business ID.
- Masking is partial (first 2 chars + asterisks, capped at 8) or sha256 hash;
  masked columns can still be flagged "id_like/possible" by column name only.
- The chunked loader falls back to a whole-file read for malformed ragged CSVs
  above the size threshold.
- kaleido is pinned to 0.2.1 in Docker (bundled chromium) but 1.5.2 locally;
  PNG export is optional and skipped if kaleido is missing.
- Insight generation is O(n^2) over numeric column pairs on very wide frames.
- `docs/RULES.md` documents all thresholds in `config/rules.yaml`; new Week 3
  keys: `pii.*` (email/phone/pan/luhn/aadhaar match minimums).
