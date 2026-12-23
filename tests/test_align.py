import pandas as pd
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))

from flight_anomaly.align import align_flight, resample_to_grid


def test_resample_to_grid_carries_forward_within_tolerance():
    df = pd.DataFrame({"t_s": [0.0, 1.0, 2.0], "value": [10.0, 20.0, 30.0]})
    grid = pd.DataFrame({"t_s": [0.0, 0.5, 1.0, 1.5, 2.0]})
    out = resample_to_grid(df, grid, tolerance_s=0.6)
    assert out["value"].tolist() == [10.0, 10.0, 20.0, 20.0, 30.0]


def test_resample_to_grid_leaves_gap_as_nan_past_tolerance():
    df = pd.DataFrame({"t_s": [0.0, 10.0], "value": [1.0, 2.0]})
    grid = pd.DataFrame({"t_s": [0.0, 5.0, 10.0]})
    out = resample_to_grid(df, grid, tolerance_s=1.0)
    assert out["value"].iloc[1] != out["value"].iloc[1]  # NaN


def test_align_flight_covers_full_span_of_slowest_and_fastest_topic():
    slow = pd.DataFrame({"t_s": [0.0, 10.0], "a": [1.0, 2.0]})
    fast = pd.DataFrame({"t_s": [i * 0.1 for i in range(101)], "b": list(range(101))})
    aligned = align_flight({"slow": slow, "fast": fast}, rate_hz=10.0)
    assert aligned["t_s"].iloc[0] == 0.0
    assert abs(aligned["t_s"].iloc[-1] - 10.0) < 0.2
    assert "slow.a" in aligned.columns
    assert "fast.b" in aligned.columns
