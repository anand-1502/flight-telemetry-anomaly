"""Align topics recorded at different rates/clocks onto one common timeline.

Every PX4 topic timestamps itself independently (battery_status at ~2 Hz,
sensor_combined at ~240 Hz, vehicle_land_detected only on state changes).
To correlate "what did the battery do when the roll rate spiked" you need
all of that on one shared time axis first. We resample everything onto a
fixed-rate grid using merge_asof (nearest prior sample, bounded by a
tolerance) rather than naive interpolation, so a slow topic's value isn't
invented between its real samples -- it's carried forward and the gap is
visible to the quality checks in quality.py.
"""
from __future__ import annotations

import pandas as pd


def resample_to_grid(df: pd.DataFrame, grid: pd.DataFrame, tolerance_s: float) -> pd.DataFrame:
    """As-of join df's columns onto grid's t_s timeline.

    Rows in `grid` with no df sample within `tolerance_s` get NaN -- that NaN
    is a real, meaningful gap, not a bug to silently fill.
    """
    left = grid[["t_s"]].sort_values("t_s")
    right = df.sort_values("t_s")
    merged = pd.merge_asof(
        left, right, on="t_s", direction="backward",
        tolerance=tolerance_s,
    )
    return merged.drop(columns=["t_s"])


def align_flight(topics: dict[str, pd.DataFrame], rate_hz: float = 20.0) -> pd.DataFrame:
    """Build one DataFrame at `rate_hz`, covering every topic in `topics`.

    The grid rate is a deliberate choice: fast enough to keep the
    battery/estimator signals meaningful, slow enough that the ~240 Hz IMU
    topic isn't just repeating the same backward-filled sample dozens of
    times in a row (its own high-frequency content is better studied per-topic
    when needed, e.g. for filtering in filtering.py).
    """
    t_min = min(df["t_s"].min() for df in topics.values())
    t_max = max(df["t_s"].max() for df in topics.values())
    n = int((t_max - t_min) * rate_hz) + 1
    grid = pd.DataFrame({"t_s": t_min + pd.Series(range(n)) / rate_hz})

    out = grid.copy()
    tol = 2.0 / rate_hz  # allow up to ~2 grid steps of staleness before calling it a gap
    for topic_name, df in topics.items():
        aligned = resample_to_grid(df, grid, tolerance_s=tol)
        aligned.columns = [f"{topic_name}.{c}" for c in aligned.columns]
        out = pd.concat([out, aligned], axis=1)
    return out
