# Post-flight report: 2018-06-04__18_15_21

- Label: **Normal (same-day baseline flight)**
- Duration: 34.8 s
- Topics ingested: 6

## Native sample rates (before alignment)

| Topic | Rate (Hz) |
|---|---|
| sensor_combined | 241.3 |
| vehicle_attitude | 30.9 |
| vehicle_local_position | 9.7 |
| estimator_status | 4.9 |
| battery_status | 2.0 |
| vehicle_land_detected | 0.1 |

All topics above were resampled onto one 20 Hz grid for correlation (see align.py) -- note the ~2300x range between the slowest and fastest topic.

## Data-quality findings

4 issue(s) flagged automatically (missing / stale / out-of-range):

- [missing] vehicle_land_detected.landed 1204.8-1235.0s: 605 samples with no data
- [missing] vehicle_land_detected.landed 1235.8-1237.6s: 38 samples with no data
- [missing] vehicle_land_detected.ground_contact 1204.8-1235.0s: 605 samples with no data
- [missing] vehicle_land_detected.ground_contact 1235.8-1237.6s: 38 samples with no data

## Plots

![overview](plots/overview.png)

![filtered current](plots/current_filtered.png)

## Assumptions & limitations

- The common timeline is a fixed 20 Hz grid using backward-fill (as-of) joins, not interpolation -- a gap longer than ~0.1s shows as a real NaN, not an invented value.
- Plausibility bounds in `quality.py` are coarse engineering limits (e.g. battery voltage 6-26V), meant to catch broken sensors, not flag merely unusual flight behavior.
- `beta_test_ratio` is the EKF's own innovation consistency check, not an independent ground truth -- a high value means the estimator doubts its own fused state, which is itself useful evidence during an anomaly.