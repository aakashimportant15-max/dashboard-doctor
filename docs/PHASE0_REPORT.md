# PHASE 0 Report — real-data bugs (verification status)

Real data location: `data/real/` (created this phase, added to `.gitignore`, never committed).

## Reproduction on the real file: NOT VERIFIED

`data/real/` was **empty** when this phase ran — the 103 MB / 1.49M-row telemetry CSV is not
present on this machine. Both reproduction attempts were executed and honestly failed:

```
Programmatic attempt:
  files in data/real: NONE
  REPRODUCTION: NOT VERIFIED - no real file present in data/real/

AppTest attempt (upload widget):
  real files: NONE
  APPTEST REPRODUCTION: NOT VERIFIED - nothing to upload from data/real/
```

Per project rules ("anything unavailable or failed = NOT VERIFIED"), the column "Reproduced on
real file?" below is NOT VERIFIED for every bug. Each bug **was reproduced synthetically** in
the earlier fix rounds and is pinned by a named regression test (below); fix #5 additionally
uses a synthetic 500k telemetry-like frame, and the loader/header work uses telemetry-shaped
fixtures. If the real file is dropped into `data/real/`, re-running the two commands above
will reproduce/verify on real data without any code change.

## Bug table

| # | Bug | Reproduced on real file? | Fixed? | Pinning test(s) (synthetic) |
|---|-----|--------------------------|--------|------------------------------|
| 1 | Top-3 showed two charts on the same unordered column pair | NOT VERIFIED (no file in data/real) | Yes | `test_chart_rules.py::test_top3_never_repeats_an_unordered_pair` (two columns with r≈1); `test_top3_distinct_x_columns`, `test_top3_distinct_x_on_real_telco_like_data` |
| 2 | Quality fixes rendered as raw dicts | NOT VERIFIED | Yes | `test_app.py::test_format_fix_renders_readable_text_not_raw_dict` |
| 3 | "p=p<0.001" double prefix; "r=None" on correlation charts | NOT VERIFIED | Yes | `test_app.py::test_chart_stats_text_group_test_not_double_prefixed`, `test_app.py::test_chart_stats_text_correlation_shows_r_and_p` |
| 4 | One design warning rendered blank | NOT VERIFIED | Yes | `test_design_rules.py::test_no_design_warning_ever_has_empty_message_or_fix` (8 chart types × all column combos × 3 frames + pipeline reports), `test_empty_builder_text_falls_back_instead_of_blank` |
| 5 | HTML export exploded on large frames (~19 MB for 500k rows) | NOT VERIFIED | Yes — measured 228,520 B | `test_renderer.py::test_export_html_under_5mb_for_500k_rows` (+ line/scatter/density/histogram cap tests) |
| 6 | Trend chart ignored the main measure | NOT VERIFIED | Yes | `test_chart_rules.py::test_trend_chart_prefers_main_measure`, `test_measure_restriction_via_pipeline_analyze` |
| 7 | Missing patterns not surfaced as a readable card | NOT VERIFIED | Yes | `test_app.py::test_missing_insight_lines_readable`, `test_overview_shows_missing_pattern_card` |
| 8 | Plain `streamlit run app\main.py` failed / LAN binding | NOT VERIFIED | Yes | `test_app.py::test_app_main_importable_with_only_script_dir_on_path` (project root off sys.path), `test_streamlit_config_has_600mb_upload_limit`, `test_streamlit_config_binds_localhost_and_disables_stats` |

## New in this phase (Customize tab)

- **Trendline toggle** (`dd_trend_<i>` checkbox): applied only to scatter charts (silently
  kept off otherwise, because `ChartConfig.validate` rejects trendline elsewhere; the renderer
  still double-checks |r| > 0.5). Tests: `test_customize_trendline_toggle_and_topn_slider`,
  `test_customize_trendline_forced_off_for_non_scatter`.
- **Top-N slider** (`dd_topn_<i>`, 0–50, 0 = show all): maps to `ChartConfig.top_n`;
  "Others" re-aggregation handled by `engine/chart_data`. Tests:
  `test_customize_topn_slider_sets_top_n`, `test_topn_config_actually_limits_rendered_groups`.
- Undo/redo history still snapshots these fields (verified inside the toggle tests).

## Privacy / git hygiene

- `data/real/` added to `.gitignore` (`git check-ignore data/real/x.csv` → ignored OK);
  folder contains only a README, no data, nothing committed.
- No raw values were printed or logged during this phase (only file counts and column names
  of synthetic fixtures).

## Real verification output (this phase)

```
$ pytest --cov=engine
271 passed in 453.07s            (267 → 271, zero failures)
TOTAL   2046   206   90%         (engine coverage 90% >= 85%)

$ ruff check .                   All checks passed!
$ black --check .                48 files would be left unchanged.

$ python benchmarks/run_benchmark.py
Cases: 31
Top-1 match: 100.0%
Top-3 match: 100.0%

$ streamlit run app/main.py      (plain, no flags)
2026-11-25 11:50:07.815 Uvicorn server started on localhost:8501
  URL: http://localhost:8501
HTTP 200 on / (curl); no Network/LAN URL in the log; no config errors.
```

Phase 0 complete. Week 3 (Docker, offline proof, CI) still not started.
