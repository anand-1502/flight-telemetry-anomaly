import numpy as np
import pandas as pd
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))

from flight_anomaly.quality import check_missing, check_stale, check_out_of_range


def _grid(n, dt=0.1):
    return pd.Series([i * dt for i in range(n)], name="t_s")


def test_check_missing_flags_long_nan_runs_not_short_ones():
    t = _grid(50)
    values = [1.0] * 50
    for i in range(20, 35):  # 1.5s gap at 0.1s steps
        values[i] = np.nan
    df = pd.DataFrame({"t_s": t, "sensor.x": values})
    issues = check_missing(df, min_gap_s=1.0)
    assert any(i.kind == "missing" and i.column == "sensor.x" for i in issues)

    df_short = pd.DataFrame({"t_s": t, "sensor.x": [1.0] * 48 + [np.nan, np.nan]})
    issues_short = check_missing(df_short, min_gap_s=1.0)
    assert not any(i.column == "sensor.x" for i in issues_short)


def test_check_stale_flags_frozen_signal():
    t = _grid(50)
    values = [float(i) for i in range(20)] + [5.0] * 20 + [float(i) for i in range(10)]
    df = pd.DataFrame({"t_s": t, "sensor.y": values})
    issues = check_stale(df, min_repeat_s=1.0)
    assert any(i.kind == "stale" for i in issues)


def test_check_out_of_range_flags_implausible_voltage():
    t = _grid(10)
    values = [12.0] * 5 + [40.0] * 5  # 40V is outside the plausible battery range
    df = pd.DataFrame({"t_s": t, "battery_status.voltage_v": values})
    issues = check_out_of_range(df)
    assert any(i.kind == "out_of_range" for i in issues)
