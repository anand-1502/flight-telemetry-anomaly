"""Metrics for comparing a simulated (SIL) flight against a real flight with
the same fault type: how fast is the fault detected, how big is its effect,
and how much does simulation diverge from reality.

Every number here is computed from the aligned, quality-checked telemetry
this project already produces -- nothing is estimated or assumed. Where a
number can't be computed from the data (see README), it is left out rather
than guessed.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

# The signals compared, each already present on the align_flight() grid
# (or trivially derived from it, for gyro_rate_mag).
SIGNALS = ["gyro_rate_mag", "battery_status.current_a", "vehicle_local_position.z"]


def add_gyro_rate_magnitude(aligned: pd.DataFrame) -> pd.DataFrame:
    """sqrt(gx^2 + gy^2 + gz^2): one scalar 'how fast is it rotating' signal,
    standing in for roll/pitch/yaw rate (this ULog schema has no rollspeed/
    pitchspeed/yawspeed fields -- raw gyro is what both SIL and real logs
    actually carry).
    """
    out = aligned.copy()
    g = [f"sensor_combined.gyro_rad[{i}]" for i in range(3)]
    if all(c in out.columns for c in g):
        out["gyro_rate_mag"] = np.sqrt(sum(out[c] ** 2 for c in g))
    else:
        out["gyro_rate_mag"] = np.nan
    return out


def window_flight(aligned: pd.DataFrame, fault_t_s: float, pre_s: float = 10.0,
                   post_s: float = 20.0) -> pd.DataFrame:
    """Slice to [fault_t_s - pre_s, fault_t_s + post_s] and add t_rel_s (0 at
    the fault)."""
    out = aligned[(aligned["t_s"] >= fault_t_s - pre_s) & (aligned["t_s"] <= fault_t_s + post_s)].copy()
    out["t_rel_s"] = out["t_s"] - fault_t_s
    return out


@dataclass
class SignalMetrics:
    baseline_mean: float
    baseline_std: float
    peak_deviation: float
    time_to_peak_s: float
    rmse_post: float


def signal_metrics(windowed: pd.DataFrame, column: str) -> SignalMetrics | None:
    pre = windowed[windowed["t_rel_s"] < 0][column].dropna()
    post = windowed[windowed["t_rel_s"] >= 0]
    if len(pre) < 3 or post[column].dropna().empty:
        return None
    baseline_mean = pre.mean()
    baseline_std = pre.std()
    dev = (post[column] - baseline_mean).abs()
    if dev.dropna().empty:
        return None
    peak_idx = dev.idxmax()
    return SignalMetrics(
        baseline_mean=baseline_mean,
        baseline_std=baseline_std,
        peak_deviation=dev.loc[peak_idx],
        time_to_peak_s=post.loc[peak_idx, "t_rel_s"],
        rmse_post=float(np.sqrt(np.mean((post[column].dropna() - baseline_mean) ** 2))),
    )


def detection_latency_s(windowed: pd.DataFrame, column: str = "gyro_rate_mag",
                         z_thresh: float = 4.0, min_hold_s: float = 0.3) -> float | None:
    """First post-fault time the signal's rolling z-score (vs. the pre-fault
    baseline) exceeds z_thresh and stays there for at least min_hold_s -- the
    project's missing/stale/out-of-range checks target sensor failures, not
    this kind of dynamic deviation, so this is a small, explicit extension of
    the same "automated check instead of eyeballing a plot" idea, scoped to
    this comparison.
    """
    pre = windowed[windowed["t_rel_s"] < 0][column].dropna()
    if len(pre) < 3 or pre.std() == 0:
        return None
    mean, std = pre.mean(), pre.std()
    post = windowed[windowed["t_rel_s"] >= 0].copy()
    z = (post[column] - mean).abs() / std
    over = z > z_thresh
    dt = windowed["t_s"].diff().median()
    min_run = max(1, int(min_hold_s / dt)) if dt else 1
    run_len = 0
    for t_rel, is_over in zip(post["t_rel_s"], over):
        if is_over:
            run_len += 1
            if run_len >= min_run:
                return t_rel - (min_run - 1) * dt
        else:
            run_len = 0
    return None


@dataclass
class FlightComparisonMetrics:
    flight_id: str
    source: str
    flight_status: str
    detection_latency_s: float | None
    signals: dict[str, SignalMetrics]


def compute_flight_metrics(windowed: pd.DataFrame, flight_id: str, source: str,
                            flight_status: str) -> FlightComparisonMetrics:
    signals = {}
    for col in SIGNALS:
        m = signal_metrics(windowed, col)
        if m is not None:
            signals[col] = m
    return FlightComparisonMetrics(
        flight_id=flight_id, source=source, flight_status=flight_status,
        detection_latency_s=detection_latency_s(windowed),
        signals=signals,
    )


def bootstrap_ci(values: list[float], n_boot: int = 2000, ci: float = 0.95,
                  seed: int = 0) -> tuple[float, float, float, float]:
    """mean, std, (lo, hi) of a 95% percentile bootstrap CI on the mean."""
    arr = np.asarray([v for v in values if v is not None], dtype=float)
    if len(arr) == 0:
        return (float("nan"),) * 4
    rng = np.random.default_rng(seed)
    boot_means = [rng.choice(arr, size=len(arr), replace=True).mean() for _ in range(n_boot)]
    lo_q, hi_q = (1 - ci) / 2, 1 - (1 - ci) / 2
    return (
        float(arr.mean()), float(arr.std()),
        float(np.quantile(boot_means, lo_q)), float(np.quantile(boot_means, hi_q)),
    )


def sim_to_real_gap(sil_metrics: list[FlightComparisonMetrics],
                     real_metrics: list[FlightComparisonMetrics]) -> pd.DataFrame:
    """Per metric, per matched flight_status: real/SIL ratio and difference;
    then aggregated (mean, std, 95% bootstrap CI) across the matched pairs.
    """
    sil_by_status = {m.flight_status: m for m in sil_metrics}
    real_by_status = {m.flight_status: m for m in real_metrics}
    statuses = sorted(set(sil_by_status) & set(real_by_status))

    rows = []
    for metric_name in ["peak_deviation", "time_to_peak_s", "rmse_post", "baseline_std"]:
        for col in SIGNALS:
            diffs, ratios = [], []
            for status in statuses:
                sm = sil_by_status[status].signals.get(col)
                rm = real_by_status[status].signals.get(col)
                if sm is None or rm is None:
                    continue
                sv, rv = getattr(sm, metric_name), getattr(rm, metric_name)
                diffs.append(rv - sv)
                ratios.append(rv / sv if sv != 0 else float("nan"))
            d_mean, d_std, d_lo, d_hi = bootstrap_ci(diffs)
            r_mean, r_std, r_lo, r_hi = bootstrap_ci([x for x in ratios if np.isfinite(x)])
            rows.append({
                "signal": col, "metric": metric_name, "n_pairs": len(diffs),
                "diff_mean": d_mean, "diff_std": d_std, "diff_ci_lo": d_lo, "diff_ci_hi": d_hi,
                "ratio_mean": r_mean, "ratio_std": r_std, "ratio_ci_lo": r_lo, "ratio_ci_hi": r_hi,
            })

    lat_sil = [m.detection_latency_s for m in sil_metrics]
    lat_real = [m.detection_latency_s for m in real_metrics]
    for label, lats in [("sil", lat_sil), ("real", lat_real)]:
        mean, std, lo, hi = bootstrap_ci(lats)
        n_detected = sum(1 for v in lats if v is not None)
        rows.append({
            "signal": "detection_latency_s", "metric": label, "n_pairs": n_detected,
            "diff_mean": mean, "diff_std": std, "diff_ci_lo": lo, "diff_ci_hi": hi,
            "ratio_mean": float("nan"), "ratio_std": float("nan"),
            "ratio_ci_lo": float("nan"), "ratio_ci_hi": float("nan"),
        })
    return pd.DataFrame(rows)
