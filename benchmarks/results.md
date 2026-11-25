# Chart benchmark results

Cases: 31   |   Top-1 match: **100.0%**   |   Top-3 match: **100.0%**

| case | expected | top-3 predicted (scores) | top-1 OK | top-3 OK |
|---|---|---|---|---|
| ts_line | line | line (92.0), histogram (65.0) | yes | yes |
| ts_line_multi | line | line (92.0), scatter (81.5), histogram (55.0) | yes | yes |
| weekly_visits_line | line | line (92.0), histogram (65.0) | yes | yes |
| month_line | line | line (92.0), histogram (65.0) | yes | yes |
| two_numeric_and_time | line | line (92.0), scatter (81.5), histogram (55.0) | yes | yes |
| small_cat_bar | bar | bar (79.86), pie (67.0), histogram (65.0) | yes | yes |
| cat7_boundary_bar | bar | bar (92.0), box (71.0), histogram (65.0) | yes | yes |
| weekday_orders_bar | bar | bar (92.0), box (71.0), histogram (65.0) | yes | yes |
| binary_target_bar | bar | bar (77.69), pie (67.0), heatmap (59.0) | yes | yes |
| rate_by_small_cat_bar | bar | bar (77.11), pie (67.0), heatmap (59.0) | yes | yes |
| churn_by_tenure_num | bar | bar (66.92), bar (58.55), scatter (55.96) | yes | yes |
| med_cat_hbar | horizontal_bar | horizontal_bar (72.27), histogram (65.0), box (56.77) | yes | yes |
| cat21_boundary_hbar | horizontal_bar | horizontal_bar (81.0), histogram (65.0) | yes | yes |
| target_rate_hbar | horizontal_bar | horizontal_bar (73.3), heatmap (59.8), heatmap (59.0) | yes | yes |
| large_cat_topn | horizontal_bar | horizontal_bar (81.0), histogram (65.0) | yes | yes |
| pie_rejected_9 | horizontal_bar | horizontal_bar (86.5), box (71.0), histogram (65.0) | yes | yes |
| share_pie | pie | pie (67.0), histogram (65.0), bar (64.84) | yes | yes |
| pie_3_cats | pie | bar (72.66), pie (67.0), histogram (65.0) | yes | yes |
| histogram | histogram | histogram (65.0) | yes | yes |
| skewed_amount_histogram | histogram | histogram (65.0) | yes | yes |
| scatter_corr | scatter | scatter (81.5), histogram (55.0), histogram (55.0) | yes | yes |
| scatter_weak | scatter | scatter (57.02), histogram (55.0), histogram (55.0) | yes | yes |
| negative_corr_scatter | scatter | scatter (81.5), histogram (55.0), histogram (55.0) | yes | yes |
| density_scatter | density | density (78.5), histogram (55.0), histogram (55.0) | yes | yes |
| cat_cat_heatmap | heatmap | bar (74.84), bar (72.88), pie (67.0) | yes | yes |
| two_cat_target_heatmap | heatmap | bar (73.64), pie (67.0), bar (66.58) | yes | yes |
| box_plot | box | bar (80.94), pie (67.0), histogram (65.0) | yes | yes |
| salary_by_dept_box | box | bar (88.77), box (67.77), histogram (65.0) | yes | yes |
| id_never_axis | histogram | histogram (65.0) | yes | yes |
| boolean_only_dataset | bar | bar (58.64), histogram (55.0) | yes | yes |
| units_revenue_scatter | scatter | bar (87.18), scatter (81.5), histogram (55.0) | yes | yes |

## Failures (top-1 mismatch)

- none
