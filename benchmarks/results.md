# Chart benchmark results (SYNTHETIC gold set)

All cases are synthetic frames built with seed=42. Blind cases had
their expected charts written before the engine ever ran on them
(benchmarks/blind_cases.txt); tuned cases follow the documented rules.

Cases: 61   |   Top-1 match: **100.0%**   |   Top-3 match: **100.0%**

## Blind vs tuned

| subset | cases | top-1 | top-3 |
|---|---|---|---|
| blind (expectations locked before first run) | 20 | 100.0% | 100.0% |
| tuned (rules-following expectations) | 41 | 100.0% | 100.0% |

## Per-rule breakdown (by expected chart)

| expected | cases | top-1 | top-3 |
|---|---|---|---|
| bar | 12 | 100.0% | 100.0% |
| box | 4 | 100.0% | 100.0% |
| density | 1 | 100.0% | 100.0% |
| heatmap | 4 | 100.0% | 100.0% |
| histogram | 8 | 100.0% | 100.0% |
| horizontal_bar | 9 | 100.0% | 100.0% |
| line | 8 | 100.0% | 100.0% |
| none | 4 | 100.0% | 100.0% |
| pie | 4 | 100.0% | 100.0% |
| scatter | 7 | 100.0% | 100.0% |

'none' cases pass when the engine returns no candidates or a top score below 70 (standard confident picks score 75-82).

## Per-case results

| case | blind | expected | top-3 predicted (scores) | top-1 OK | top-3 OK |
|---|---|---|---|---|---|
| ts_line |  | line | line (92.0), histogram (60.0) | yes | yes |
| ts_line_multi |  | line | line (92.0), scatter (81.5), histogram (52.5) | yes | yes |
| weekly_visits_line |  | line | line (92.0), histogram (60.0) | yes | yes |
| month_line |  | line | line (92.0), histogram (60.0) | yes | yes |
| two_numeric_and_time |  | line | line (92.0), scatter (81.5), histogram (52.5) | yes | yes |
| small_cat_bar |  | bar | bar (79.9), pie (63.0), histogram (60.0) | yes | yes |
| cat7_boundary_bar |  | bar | bar (92.0), box (71.0), histogram (60.0) | yes | yes |
| weekday_orders_bar |  | bar | bar (92.0), box (71.0), histogram (60.0) | yes | yes |
| binary_target_bar |  | bar | bar (77.7), pie (67.0), heatmap (59.0) | yes | yes |
| rate_by_small_cat_bar |  | bar | bar (77.1), pie (63.0), heatmap (59.0) | yes | yes |
| churn_by_tenure_num |  | bar | bar (66.9), bar (64.8), scatter (56.0) | yes | yes |
| med_cat_hbar |  | horizontal_bar | horizontal_bar (72.3), histogram (60.0), box (56.8) | yes | yes |
| cat21_boundary_hbar |  | horizontal_bar | horizontal_bar (81.0), histogram (60.0) | yes | yes |
| target_rate_hbar |  | horizontal_bar | horizontal_bar (73.3), heatmap (59.8), heatmap (59.0) | yes | yes |
| large_cat_topn |  | horizontal_bar | horizontal_bar (81.0), histogram (60.0) | yes | yes |
| pie_rejected_9 |  | horizontal_bar | horizontal_bar (86.5), box (71.0), histogram (60.0) | yes | yes |
| share_pie |  | pie | bar (64.8), pie (63.0), histogram (60.0) | yes | yes |
| pie_3_cats |  | pie | bar (72.7), pie (67.0), histogram (60.0) | yes | yes |
| histogram |  | histogram | histogram (60.0) | yes | yes |
| skewed_amount_histogram |  | histogram | histogram (60.0) | yes | yes |
| scatter_corr |  | scatter | scatter (81.5), histogram (52.5), histogram (52.5) | yes | yes |
| scatter_weak |  | scatter | scatter (57.0), histogram (52.5), histogram (52.5) | yes | yes |
| negative_corr_scatter |  | scatter | scatter (81.5), histogram (52.5), histogram (52.5) | yes | yes |
| density_scatter |  | density | density (78.5), histogram (52.5), histogram (52.5) | yes | yes |
| cat_cat_heatmap |  | heatmap | bar (74.8), bar (72.9), pie (63.0) | yes | yes |
| two_cat_target_heatmap |  | heatmap | bar (73.6), bar (66.6), pie (63.0) | yes | yes |
| box_plot |  | box | bar (80.9), pie (63.0), histogram (60.0) | yes | yes |
| salary_by_dept_box |  | box | bar (88.8), box (67.8), histogram (60.0) | yes | yes |
| id_never_axis |  | histogram | histogram (60.0) | yes | yes |
| boolean_only_dataset |  | bar | bar (64.8), bar (58.6), histogram (55.0) | yes | yes |
| units_revenue_scatter |  | scatter | bar (87.2), scatter (81.5), histogram (52.5) | yes | yes |
| quarter_ts_line | yes | line | line (92.0), histogram (60.0) | yes | yes |
| two_cat_heatmap | yes | heatmap | bar (74.6), bar (74.4), heatmap (55.6) | yes | yes |
| binary_binary_heatmap | yes | heatmap | bar (75.8), bar (64.8), heatmap (56.8) | yes | yes |
| box_two_groups_no | yes | bar | bar (86.9), histogram (60.0) | yes | yes |
| hist_two_numerics | yes | histogram | scatter (56.0), histogram (52.5), histogram (52.5) | yes | yes |
| all_ids_none | yes | none | none | yes | yes |
| pure_noise_scatter | yes | scatter | scatter (55.6), histogram (52.5), histogram (52.5) | yes | yes |
| constant_col_dataset | yes | histogram | histogram (60.0) | yes | yes |
| one_row_none | yes | none | none | yes | yes |
| all_null_numeric | yes | histogram | histogram (60.0) | yes | yes |
| cats_100_hbar | yes | horizontal_bar | horizontal_bar (81.0), histogram (60.0) | yes | yes |
| cat_20_hbar | yes | horizontal_bar | horizontal_bar (80.0), box (64.5), histogram (60.0) | yes | yes |
| pie_5_boundary | yes | pie | bar (65.1), pie (63.0), histogram (60.0) | yes | yes |
| pie_6_rejected | yes | bar | bar (65.0), histogram (60.0), box (46.1) | yes | yes |
| rate_by_10_groups | yes | horizontal_bar | horizontal_bar (74.1), heatmap (60.6), heatmap (59.0) | yes | yes |
| box_5_groups | yes | box | bar (64.8), pie (63.0), histogram (60.0) | yes | yes |
| long_labels_hbar | yes | horizontal_bar | bar (92.0), pie (63.0), histogram (60.0) | yes | yes |
| identical_pair_scatter | yes | scatter | scatter (81.5), histogram (52.5), histogram (52.5) | yes | yes |
| sparse_target_bar | yes | bar | bar (64.9), heatmap (59.0), heatmap (47.8) | yes | yes |
| strong_pair_among_noise | yes | scatter | scatter (81.5), scatter (56.4), histogram (52.5) | yes | yes |
| quarter_labels_bar |  | bar | bar (92.0), pie (63.0), histogram (60.0) | yes | yes |
| datetime_cat_only |  | bar | bar (78.0), pie (63.0) | yes | yes |
| mixed_scales_line |  | line | line (92.0), scatter (81.5), histogram (52.5) | yes | yes |
| single_column_df |  | histogram | histogram (60.0) | yes | yes |
| single_cat_column_df |  | pie | bar (78.0), pie (67.0) | yes | yes |
| two_row_none |  | none | none | yes | yes |
| mostly_null_numeric |  | histogram | histogram (60.0) | yes | yes |
| box_overlapping_groups |  | box | bar (64.9), pie (63.0), histogram (60.0) | yes | yes |
| heatmap_too_many_cells |  | none | none | yes | yes |
| yearly_rate_line |  | line | line (92.0), histogram (60.0) | yes | yes |

## Failures (predicted vs expected)

- none
