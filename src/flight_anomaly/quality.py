"""Data-quality checks: catch bad telemetry before it drives a conclusion.

Three failure modes matter most for telemetry like this, and each gets its
own check rather than one fuzzy "anomaly score": a sensor can go silent
(missing), get stuck repeating its last value (stale/frozen), or read a
value that is physically implausible (out of range). These are different
problems with different causes, so they should be reported separately.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

# (min, max) plausibility bounds for a fixed-wing/multirotor UAV test platform.
# These are deliberately generous engineering bounds, not tight statistical
# ones -- the point is to catch "sensor is clearly broken", not "value is
# unusual" (that's what the anomaly investigation is for).
PLAUSIBLE_RANGE = {
    "battery_status.voltage_v": (6.0, 26.0),
    "battery_status.current_a": (-5.0, 80.0),
    "battery_status.remaining": (0.0, 1.0),
    "vehicle_local_position.z": (-120.0, 5.0),  # NED frame: negative = up
    "sensor_combined.baro_alt_meter": (-100.0, 3000.0),
    "estimator_status.beta_test_ratio": (0.0, 20.0),
}


@dataclass
class QualityIssue:
    column: str
    kind: str  # "missing" | "stale" | "out_of_range"
    start_s: float
    end_s: float
    detail: str

    def __str__(self) -> str:
        return f"[{self.kind}] {self.column} {self.start_s:.1f}-{self.end_s:.1f}s: {self.detail}"


def _runs(mask: pd.Series, t: pd.Series):
    """Yield (start_s, end_s, length) for each contiguous True run in mask."""
    if not mask.any():
        return
    change = mask.ne(mask.shift(fill_value=False))
    group = change.cumsum()
    for _, idx in mask.groupby(group).groups.items():
        if mask.loc[idx].iloc[0]:
            yield t.loc[idx].iloc[0], t.loc[idx].iloc[-1], len(idx)


def check_missing(aligned: pd.DataFrame, min_gap_s: float = 1.0) -> list[QualityIssue]:
    """Flag stretches where a column is NaN on the aligned grid for >= min_gap_s."""
    issues = []
    dt = aligned["t_s"].diff().median()
    min_run = max(1, int(min_gap_s / dt)) if dt else 1
    for col in aligned.columns:
        if col == "t_s":
            continue
        for start, end, length in _runs(aligned[col].isna(), aligned["t_s"]):
            if length >= min_run:
                issues.append(QualityIssue(col, "missing", start, end, f"{length} samples with no data"))
    return issues


def check_stale(aligned: pd.DataFrame, min_repeat_s: float = 2.0) -> list[QualityIssue]:
    """Flag a signal that stops changing -- a classic 'frozen sensor' symptom."""
    issues = []
    dt = aligned["t_s"].diff().median()
    min_run = max(2, int(min_repeat_s / dt)) if dt else 2
    for col in aligned.columns:
        if col == "t_s" or aligned[col].dtype == bool:
            continue
        unchanged = aligned[col].diff().eq(0) & aligned[col].notna()
        for start, end, length in _runs(unchanged, aligned["t_s"]):
            if length >= min_run:
                issues.append(QualityIssue(col, "stale", start, end, f"value frozen for {length} samples"))
    return issues


def check_out_of_range(aligned: pd.DataFrame) -> list[QualityIssue]:
    issues = []
    for col, (lo, hi) in PLAUSIBLE_RANGE.items():
        if col not in aligned.columns:
            continue
        bad = (aligned[col] < lo) | (aligned[col] > hi)
        for start, end, length in _runs(bad.fillna(False), aligned["t_s"]):
            issues.append(QualityIssue(col, "out_of_range", start, end,
                                        f"{length} samples outside [{lo}, {hi}]"))
    return issues


def run_all_checks(aligned: pd.DataFrame) -> list[QualityIssue]:
    return (
        check_missing(aligned)
        + check_stale(aligned)
        + check_out_of_range(aligned)
    )
