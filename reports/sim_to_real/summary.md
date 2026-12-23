# Sim-to-real comparison: motor fault, 5 SIL flights vs. 5 real flights

| flight_id                           | source   | flight_status   |   fault_onset_t_s | fault_onset_method   |   duration_s |   n_quality_issues |   n_missing |   n_stale |   n_out_of_range |   fastest_hz |   slowest_hz |   detection_latency_s |
|:------------------------------------|:---------|:----------------|------------------:|:---------------------|-------------:|-------------------:|------------:|----------:|-----------------:|-------------:|-------------:|----------------------:|
| sil_acce_TestCase_1_1400000000      | sil      | acce            |            35.105 | ground_truth         |        53.8  |                  9 |           8 |         1 |                0 |      185.192 |      1.05309 |             0.051     |
| sil_circling_TestCase_2_1300000001  | sil      | circling        |            71.986 | ground_truth         |       134.1  |                  5 |           4 |         1 |                0 |      194.294 |      1.01893 |             0.046     |
| sil_hover_TestCase_3_1000000002     | sil      | hover           |            36.78  | ground_truth         |        72.45 |                  4 |           4 |         0 |                0 |      195.86  |      1.04432 |             0.064     |
| sil_velocity_TestCase_10_1200000009 | sil      | velocity        |            37.244 | ground_truth         |        56.15 |                 10 |           8 |         2 |                0 |      196.083 |      1.04459 |            18.742     |
| sil_waypoint_TestCase_11_1100000010 | sil      | waypoint        |           122.054 | ground_truth         |       251.8  |                  5 |           4 |         1 |                0 |      186.801 |      1.01118 |           nan         |
| real_acce_407_1                     | real     | acce            |           135.224 | gps_mode_anchor      |        63.15 |                 14 |          14 |         0 |                0 |      193.387 |      1.06075 |           nan         |
| real_circling_327_2                 | real     | circling        |           174.204 | gps_mode_anchor      |       141    |                 26 |          26 |         0 |                0 |      192.015 |      1.18503 |           nan         |
| real_hover_12_1                     | real     | hover           |           121.228 | gps_mode_anchor      |        76.05 |                  0 |           0 |         0 |                0 |      192.398 |      1.05183 |             0.0393384 |
| real_velocity_247_1                 | real     | velocity        |           131.203 | gps_mode_anchor      |        63.3  |                  0 |           0 |         0 |                0 |      192.963 |      1.07407 |            16.6507    |
| real_waypoint_112_1                 | real     | waypoint        |           411.201 | gps_mode_anchor      |       246.6  |                 62 |          62 |         0 |                0 |      191.707 |      1.01766 |           nan         |

## Sim-to-real gap (real vs. SIL)

| signal                   | metric         |   n_pairs |   diff_mean |   diff_std |   diff_ci_lo |   diff_ci_hi |   ratio_mean |   ratio_std |   ratio_ci_lo |   ratio_ci_hi |
|:-------------------------|:---------------|----------:|------------:|-----------:|-------------:|-------------:|-------------:|------------:|--------------:|--------------:|
| gyro_rate_mag            | peak_deviation |         5 |      -0.397 |      0.792 |       -1.097 |        0.267 |        0.811 |       0.301 |         0.529 |         1.054 |
| battery_status.current_a | peak_deviation |         5 |       0.554 |      0.404 |        0.217 |        0.924 |      nan     |     nan     |       nan     |       nan     |
| vehicle_local_position.z | peak_deviation |         5 |       0.301 |      0.594 |       -0.142 |        0.891 |        1.045 |       0.424 |         0.708 |         1.43  |
| gyro_rate_mag            | time_to_peak_s |         5 |      -2.658 |      8.71  |       -9.092 |        5.806 |       18.966 |      37.077 |         0.279 |        56.068 |
| battery_status.current_a | time_to_peak_s |         5 |      13.262 |      6.852 |        6.783 |       18.48  |      350.913 |     498.78  |        64.79  |       850.048 |
| vehicle_local_position.z | time_to_peak_s |         5 |       2.672 |      5.79  |       -0.437 |        8.509 |        3.693 |       5.55  |         0.85  |         9.259 |
| gyro_rate_mag            | rmse_post      |         5 |      -0.119 |      0.137 |       -0.259 |       -0.029 |        0.819 |       0.126 |         0.689 |         0.903 |
| battery_status.current_a | rmse_post      |         5 |       0.297 |      0.262 |        0.091 |        0.542 |      nan     |     nan     |       nan     |       nan     |
| vehicle_local_position.z | rmse_post      |         5 |       0.524 |      0.645 |       -0.018 |        1.066 |        2.392 |       1.659 |         0.942 |         3.841 |
| gyro_rate_mag            | baseline_std   |         5 |       0.12  |      0.091 |        0.034 |        0.193 |       16.964 |      16.91  |         2.814 |        32.36  |
| battery_status.current_a | baseline_std   |         5 |       0.073 |      0.046 |        0.036 |        0.113 |      nan     |     nan     |       nan     |       nan     |
| vehicle_local_position.z | baseline_std   |         5 |      -0.08  |      0.26  |       -0.342 |        0.082 |        3.936 |       4.063 |         0.628 |         7.645 |
| detection_latency_s      | sil            |         4 |       4.726 |      8.092 |        0.049 |       14.069 |      nan     |     nan     |       nan     |       nan     |
| detection_latency_s      | real           |         2 |       8.345 |      8.306 |        0.039 |       16.651 |      nan     |     nan     |       nan     |       nan     |