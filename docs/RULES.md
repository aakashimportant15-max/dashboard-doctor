# Dashboard Doctor rules reference

Every threshold the engine uses lives in `config/rules.yaml` (with the same
defaults hardcoded in `engine/settings.py` as the fallback). This page mirrors
the CURRENT YAML — regenerate it with:

```powershell
python -c "import yaml; d=yaml.safe_load(open('config/rules.yaml', encoding='utf-8')); [print(s, '=', d[s]) for s in d]"
```

## `loader`
| key | value | meaning |
|---|---|---|
| max_rows | 500000 | rows loaded before deterministic sampling |
| sample_seed | 42 | sampling seed (chunk-index aware for streamed CSVs) |
| header_min_nonnull_ratio | 0.6 | junk-title header detection |
| header_max_candidates | 10 | rows to peek when hunting the real header |
| date_parse_success_threshold | 0.9 | text column parsed as dates |
| text_avg_length_threshold | 50 | long-free-text classification |
| max_upload_mb | 600 | Streamlit upload cap |
| chunk_threshold_mb | 100 | CSVs above this load through the chunked streaming path |
| chunk_rows | 200000 | rows per chunk in pass 2 |
| max_excel_mb | 100 | Excel above this -> friendly "export to CSV" error |

## `profiler`
| key | value | meaning |
|---|---|---|
| constant_unique_threshold | 1 | unique <= 1 -> constant (never an axis) |
| boolean_unique_threshold | 2 | unique == 2 -> boolean-like |
| id_unique_ratio | 0.98 | + name hint -> id (never an axis) |
| numeric_as_text_ratio | 0.9 | text that parses numeric >= 90% -> numeric_as_text |
| categorical_max_unique | 20 | unique <= 20 -> categorical |
| categorical_ratio | 0.05 | unique_ratio < 5% -> categorical |
| missing_pattern_min_group_share | 0.2 | missingness concentrated in a category |
| missing_pattern_min_lift | 2.0 | in-group vs out-group missing-rate lift |
| type_sample_rows | 50000 | type-detection shares on a seeded sample above this |
| skew_high | 1.0 | skewed columns switch to skew-adjusted outlier fences |
| outlier_iqr_k | 1.5 | IQR multiplier |
| target_name_hints | churn, attrition, target, label, exited, left, default, response, cancel | binary-target detection |
| measure_name_hints | amount, price, revenue, sales, charges, salary, cost, value, quantity, units, total | default measure |
| date_name_hints | date, time, dt, day, month, year, timestamp | datetime hints |
| id_name_hints | id, key, code, uuid, guid, number, no, num | id hints |
| amount_name_hints | amount, price, revenue, charges, sales, cost, salary, total, fee | currency semantics |
| percent_name_hints | pct, percent, rate, ratio, share | percent semantics |

## `quality`
| key | value | meaning |
|---|---|---|
| missing_cap / missing_weight | 30 / 1.5 | missing penalty cap and per-point weight |
| duplicate_cap | 15 | duplicate-row penalty cap |
| wrong_dtype_cap | 15 | numeric-as-text penalty cap |
| inconsistent_cap | 20 | inconsistent-category penalty cap |
| outlier_cap | 10 | outlier penalty cap |
| constant_cap | 10 | constant-column penalty cap |
| business_cap | 10 | business-rule penalty cap |
| important_col_multiplier | 2.0 | target/measure columns count double |
| fuzzy_ratio_threshold | 0.85 | inconsistent-category fuzzy matching |
| inconsistent_max_unique | 50 | beyond this, skip fuzzy checking |
| clean_score_threshold | 95 | "clean" label threshold |

## `stats`
| key | value | meaning |
|---|---|---|
| significance_alpha | 0.05 | p threshold everywhere |
| cramer_v_weak/moderate/strong | 0.10 / 0.30 / 0.50 | chi-square effect labels |
| corr_weak/moderate/strong | 0.10 / 0.30 / 0.50 | |r| effect labels |
| eta_sq_weak/moderate/strong | 0.01 / 0.06 / 0.14 | ANOVA effect labels |
| min_group_size | 2 | smaller groups dropped |
| max_groups | 25 | more groups -> test invalid |
| test_sample_rows | 50000 | tests above this n run on a seeded (42) sample |

## `charts`
| key | value | meaning |
|---|---|---|
| w_data_fit / w_readability / w_insight_value | 0.5 / 0.3 / 0.2 | score = 0.5·fit + 0.3·read + 0.2·insight |
| pie_max_categories / pie_min_categories | 5 / 3 | pie window |
| pie_data_fit / pie_readability | 0.7 / 0.8 | pie base weights |
| pie_insight / pie_insight_weak | 0.4 / 0.2 | full insight only for dominant/gapped shares |
| hist_fit_single / hist_fit_multi | 0.6 / 0.45 | histogram weights (tuned on the gold set) |
| small_cat_max / med_cat_max | 7 / 20 | vertical bar / horizontal bar windows |
| top_n_others | 10 | top-N + "Others" for large categoricals |
| trendline_corr | 0.5 | inline trendline only when |r| > 0.5 |
| density_row_threshold | 5000 | density view above this |
| target_rate_buckets | 5 | quantile buckets for target-rate-by-numeric |
| non_significant_penalty | 0.5 | insight-value penalty when p >= alpha |
| non_significant_score_factor | 0.9 | whole-score multiplier when the chart's own test is non-significant |
| weak_effect_score_factor | 0.92 | whole-score multiplier when significant but weak |
| corr_family_threshold | 0.9 | |r| above which two numeric columns are one family |
| corr_meaningful_gap | 0.15 | extra |r| a second family member must add |
| max_same_type | 2 | at most 2 charts of the same type in the top-3 |
| role_variety_margin | 3.0 | after 2 relationship charts, a comparison/distribution/trend chart within this margin wins the last slot |
| target_rate_hint | churn_rate | label for binary-target rates |

## `kpi` and `insights`
| key | value | meaning |
|---|---|---|
| max_kpis | 4 | KPI cards |
| min_rows (kpi, insights) | 30 | insights/KPIs suppressed below this |
| top_share_threshold | 0.5 | one category above this -> Share insight |
| share_min_gap / share_dominant_min | 0.15 / 0.6 | near-uniform splits are not a story |
| gap_ratio | 1.5 | top vs bottom group ratio -> Gap insight |
| trend_min_abs_r | 0.3 | below this -> "no clear trend" |
| trend_slight_pct | 5.0 | fitted change below this -> "slight increase/decline (X%)" |
| outlier_iqr_k | 1.5 | IQR multiplier for insight outlier mention |
| max_insights | 8 | ranked insights kept |

## `design`
| key | value | meaning |
|---|---|---|
| max_colors | 7 | too many colors warning |
| max_pie_slices | 5 | too-many-slices warning |
| max_label_length | 15 | long labels -> horizontal bar |
| max_dashboard_charts | 8 | dashboard overload warning |
| low_contrast_threshold | 3.0 | contrast check |
| manager_max_colors / manager_max_labels | 5 / 8 | executive audience is stricter |

## `pipeline`
| key | value | meaning |
|---|---|---|
| cache_size | 16 | in-memory report cache by data fingerprint |

## `renderer`
| key | value | meaning |
|---|---|---|
| max_plot_points | 5000 | scatter/box deterministic sample cap |
| sample_seed | 42 | sampling seed |
| line_bins | 500 | line: aggregate to at most this many x-bins |
| hist_bins | 64 | pre-binned histogram bins above the direct threshold |
| hist_direct_rows / density_direct_rows | 20000 | below this, raw Plotly traces |
| density_bins | 60 | 2D histogram bins per axis |
| heatmap_max_side | 100 | heatmap category cap per axis |

## `pii`
| key | value | meaning |
|---|---|---|
| email_match_min | 0.7 | share matching an email pattern |
| phone_match_min | 0.5 | share matching a phone pattern |
| pan_match_min | 0.7 | share matching AAAAAnnnnA |
| luhn_match_min | 0.8 | share passing the Luhn check |
| aadhaar_match_min | 0.7 | share being plain 12-digit groups (confidence stays "possible" without a name hint) |

## Chart selection summary (docs reference, values above are the source of truth)

Score = 0.5·data_fit + 0.3·readability + 0.2·insight_value.

| Rule | Default | Reason |
|---|---|---|
| datetime + numeric | line (data_fit 0.9, role trend) | time order is the story |
| categorical ≤7 + numeric/target-rate | sorted vertical bar (0.9, comparison) | few bars compare cleanly; pie rejected (not parts of a whole) |
| categorical 8–20 | horizontal bar sorted desc (0.85) | vertical labels would be cramped |
| categorical >20 | horizontal bar top-10 + Others (0.8) | readable; stats computed on the displayed subset |
| share-of-total 3–5 categories | pie allowed (0.6, role share), bar preferred | pie only when few slices |
| single numeric | histogram (0.6 distribution) | the distribution is the story; pairwise views beat it when they exist |
| numeric + numeric | scatter (0.75, relationship); density above 5,000 rows; trendline only when |r| > 0.5 | avoids overplotting |
| categorical + categorical | heatmap (0.7, relationship) | interaction patterns |
| numeric by category (3–20 groups) | box plot (0.6, distribution) | spread within groups matters |
| Axis exclusions | id/text/empty/constant columns are never x or y; the target never groups itself | garbage axes are silently rejected |
| Binary target | grouped as a RATE (mean of 1/0) | rates are comparable across group sizes |
| Insight value | min(1, effect/0.5); ×0.5 penalty when p ≥ 0.05; neutral 0.3 when no test applies | non-significant relationships cannot headline a chart |
| Diversity | distinct-x, unordered-pair dedupe, max 2 same-type, ≤2 relationship-role charts (margin rule above), one chart per |r| family unless the gap ≥ 0.15 | the top-3 must tell three different stories |
