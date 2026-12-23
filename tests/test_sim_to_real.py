import numpy as np
import pandas as pd

from flight_anomaly.sim_to_real import (
    add_gyro_rate_magnitude,
    bootstrap_ci,
    detection_latency_s,
    signal_metrics,
    sim_to_real_gap,
    window_flight,
)


def _synthetic_aligned(n=1000, rate_hz=20.0):
    t = np.arange(n) / rate_hz
    rng = np.random.default_rng(0)
    return pd.DataFrame({
        "t_s": t,
        "sensor_combined.gyro_rad[0]": rng.normal(0, 0.01, n),
        "sensor_combined.gyro_rad[1]": rng.normal(0, 0.01, n),
        "sensor_combined.gyro_rad[2]": rng.normal(0, 0.01, n),
    })


def test_add_gyro_rate_magnitude_is_nonnegative():
    aligned = _synthetic_aligned()
    out = add_gyro_rate_magnitude(aligned)
    assert "gyro_rate_mag" in out.columns
    assert (out["gyro_rate_mag"] >= 0).all()


def test_add_gyro_rate_magnitude_missing_columns_gives_nan():
    aligned = pd.DataFrame({"t_s": [0.0, 1.0]})
    out = add_gyro_rate_magnitude(aligned)
    assert out["gyro_rate_mag"].isna().all()


def test_window_flight_slices_and_adds_relative_time():
    aligned = _synthetic_aligned(n=2000, rate_hz=20.0)  # 0..100s
    windowed = window_flight(aligned, fault_t_s=50.0, pre_s=10.0, post_s=20.0)
    assert windowed["t_s"].min() >= 40.0
    assert windowed["t_s"].max() <= 70.0
    assert np.isclose(windowed["t_rel_s"].min(), -10.0, atol=0.1)
    assert np.isclose(windowed["t_rel_s"].max(), 20.0, atol=0.1)


def test_signal_metrics_detects_a_step_change():
    n = 600
    t = np.arange(n) / 20.0  # 30s, fault at 10s -> index 200
    values = np.zeros(n)
    values[200:] = 5.0  # step
    df = pd.DataFrame({"t_s": t, "x": values})
    windowed = window_flight(df, fault_t_s=10.0, pre_s=10.0, post_s=20.0)
    m = signal_metrics(windowed, "x")
    assert m is not None
    assert np.isclose(m.baseline_mean, 0.0, atol=1e-9)
    assert np.isclose(m.peak_deviation, 5.0, atol=1e-6)
    assert m.time_to_peak_s >= 0


def test_signal_metrics_none_when_no_baseline():
    df = pd.DataFrame({"t_s": [10.0, 11.0], "x": [1.0, 2.0]})
    windowed = window_flight(df, fault_t_s=10.0, pre_s=10.0, post_s=20.0)
    assert signal_metrics(windowed, "x") is None


def test_detection_latency_finds_a_sustained_step():
    n = 600
    t = np.arange(n) / 20.0
    rng = np.random.default_rng(1)
    values = rng.normal(0, 0.1, n)
    values[205:] += 5.0  # fault at index 200 (t=10s); detector should catch it ~0.25s later
    df = pd.DataFrame({"t_s": t, "gyro_rate_mag": values})
    windowed = window_flight(df, fault_t_s=10.0, pre_s=10.0, post_s=20.0)
    latency = detection_latency_s(windowed, column="gyro_rate_mag", z_thresh=4.0, min_hold_s=0.3)
    assert latency is not None
    assert 0.0 <= latency < 2.0


def test_detection_latency_none_when_never_crosses_threshold():
    n = 600
    t = np.arange(n) / 20.0
    rng = np.random.default_rng(2)
    values = rng.normal(0, 0.1, n)  # no fault at all
    df = pd.DataFrame({"t_s": t, "gyro_rate_mag": values})
    windowed = window_flight(df, fault_t_s=10.0, pre_s=10.0, post_s=20.0)
    assert detection_latency_s(windowed, column="gyro_rate_mag", z_thresh=6.0) is None


def test_bootstrap_ci_shape_and_ignores_nones():
    mean, std, lo, hi = bootstrap_ci([1.0, 2.0, 3.0, None, 4.0], n_boot=500, seed=1)
    assert lo <= mean <= hi
    assert std >= 0


def test_bootstrap_ci_empty_is_all_nan():
    result = bootstrap_ci([])
    assert all(np.isnan(v) for v in result)


def test_sim_to_real_gap_matches_flights_by_status():
    from flight_anomaly.sim_to_real import FlightComparisonMetrics, SignalMetrics

    sm = SignalMetrics(baseline_mean=0.0, baseline_std=0.1, peak_deviation=1.0, time_to_peak_s=0.5, rmse_post=0.5)
    rm = SignalMetrics(baseline_mean=0.0, baseline_std=0.3, peak_deviation=2.0, time_to_peak_s=1.0, rmse_post=1.5)

    sil = [FlightComparisonMetrics("sil_a", "sil", "hover", 0.1, {"gyro_rate_mag": sm})]
    real = [FlightComparisonMetrics("real_a", "real", "hover", 0.2, {"gyro_rate_mag": rm})]
    gap = sim_to_real_gap(sil, real)

    peak_row = gap[(gap["signal"] == "gyro_rate_mag") & (gap["metric"] == "peak_deviation")].iloc[0]
    assert peak_row["n_pairs"] == 1
    assert np.isclose(peak_row["diff_mean"], 1.0)
    assert np.isclose(peak_row["ratio_mean"], 2.0)


def test_sim_to_real_gap_empty_when_no_matching_status():
    from flight_anomaly.sim_to_real import FlightComparisonMetrics, SignalMetrics

    sm = SignalMetrics(0.0, 0.1, 1.0, 0.5, 0.5)
    sil = [FlightComparisonMetrics("sil_a", "sil", "hover", 0.1, {"gyro_rate_mag": sm})]
    real = [FlightComparisonMetrics("real_a", "real", "circling", 0.2, {"gyro_rate_mag": sm})]
    gap = sim_to_real_gap(sil, real)
    peak_row = gap[(gap["signal"] == "gyro_rate_mag") & (gap["metric"] == "peak_deviation")].iloc[0]
    assert peak_row["n_pairs"] == 0
