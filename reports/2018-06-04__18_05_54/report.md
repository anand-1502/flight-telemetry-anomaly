# Post-flight report: 2018-06-04__18_05_54

- Label: **Mechanical (Battery anomaly, per UAV-SEAD annotation)**
- Duration: 114.7 s
- Topics ingested: 6

## Native sample rates (before alignment)

| Topic | Rate (Hz) |
|---|---|
| sensor_combined | 237.5 |
| vehicle_attitude | 30.3 |
| vehicle_local_position | 9.5 |
| estimator_status | 4.8 |
| battery_status | 1.9 |
| vehicle_land_detected | 0.1 |

All topics above were resampled onto one 20 Hz grid for correlation (see align.py) -- note the ~2300x range between the slowest and fastest topic.

## Data-quality findings

38 issue(s) flagged automatically (missing / stale / out-of-range):

- [missing] battery_status.voltage_v 633.6-636.5s: 59 samples with no data
- [missing] battery_status.current_a 633.6-636.5s: 59 samples with no data
- [missing] battery_status.remaining 633.6-636.5s: 59 samples with no data
- [missing] battery_status.discharged_mah 633.6-636.5s: 59 samples with no data
- [missing] vehicle_local_position.x 633.7-636.5s: 58 samples with no data
- [missing] vehicle_local_position.y 633.7-636.5s: 58 samples with no data
- [missing] vehicle_local_position.z 633.7-636.5s: 58 samples with no data
- [missing] vehicle_local_position.vx 633.7-636.5s: 58 samples with no data
- [missing] vehicle_local_position.vy 633.7-636.5s: 58 samples with no data
- [missing] vehicle_local_position.vz 633.7-636.5s: 58 samples with no data
- [missing] vehicle_local_position.dist_bottom 633.7-636.5s: 58 samples with no data
- [missing] vehicle_attitude.q[0] 633.7-636.5s: 57 samples with no data
- [missing] vehicle_attitude.q[1] 633.7-636.5s: 57 samples with no data
- [missing] vehicle_attitude.q[2] 633.7-636.5s: 57 samples with no data
- [missing] vehicle_attitude.q[3] 633.7-636.5s: 57 samples with no data
- [missing] vehicle_attitude.rollspeed 633.7-636.5s: 57 samples with no data
- [missing] vehicle_attitude.pitchspeed 633.7-636.5s: 57 samples with no data
- [missing] vehicle_attitude.yawspeed 633.7-636.5s: 57 samples with no data
- [missing] sensor_combined.accelerometer_m_s2[0] 633.7-636.5s: 57 samples with no data
- [missing] sensor_combined.accelerometer_m_s2[1] 633.7-636.5s: 57 samples with no data
- [missing] sensor_combined.accelerometer_m_s2[2] 633.7-636.5s: 57 samples with no data
- [missing] sensor_combined.gyro_rad[0] 633.7-636.5s: 57 samples with no data
- [missing] sensor_combined.gyro_rad[1] 633.7-636.5s: 57 samples with no data
- [missing] sensor_combined.gyro_rad[2] 633.7-636.5s: 57 samples with no data
- [missing] sensor_combined.baro_alt_meter 633.7-636.5s: 57 samples with no data
- [missing] estimator_status.beta_test_ratio 633.6-636.5s: 60 samples with no data
- [missing] vehicle_land_detected.landed 633.0-635.9s: 59 samples with no data
- [missing] vehicle_land_detected.landed 637.1-640.8s: 74 samples with no data
- [missing] vehicle_land_detected.landed 641.8-644.8s: 61 samples with no data
- [missing] vehicle_land_detected.landed 645.0-741.4s: 1930 samples with no data
- ... and 8 more

## Plots

![overview](plots/overview.png)

![filtered current](plots/current_filtered.png)

## Assumptions & limitations

- The common timeline is a fixed 20 Hz grid using backward-fill (as-of) joins, not interpolation -- a gap longer than ~0.1s shows as a real NaN, not an invented value.
- Plausibility bounds in `quality.py` are coarse engineering limits (e.g. battery voltage 6-26V), meant to catch broken sensors, not flag merely unusual flight behavior.
- `beta_test_ratio` is the EKF's own innovation consistency check, not an independent ground truth -- a high value means the estimator doubts its own fused state, which is itself useful evidence during an anomaly.