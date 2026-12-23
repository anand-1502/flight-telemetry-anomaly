"""Turn one flight log into a post-flight report: plots + a written summary.

This is the piece that matters most: running one command on a new log should
produce the same evidence a human would have had to build by hand -- aligned
signals, flagged data-quality issues, and (when the flight is known-anomalous)
a zoomed look at what happened around the fault. Nothing here is specific to
one flight; the same function runs on any ULog this project can ingest.
"""
from __future__ import annotations

import json
import pathlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from .align import align_flight
from .filtering import lowpass
from .ingest import load_flight, topic_rate_hz
from .quality import run_all_checks

GRID_HZ = 20.0


def _plot_overview(aligned: pd.DataFrame, flight_id: str, out_path: pathlib.Path,
                    anomaly_window: tuple[float, float] | None = None) -> None:
    fig, axes = plt.subplots(4, 1, figsize=(11, 10), sharex=True)
    t = aligned["t_s"]

    axes[0].plot(t, aligned["battery_status.voltage_v"], color="tab:blue", label="voltage (V)")
    ax0b = axes[0].twinx()
    ax0b.plot(t, aligned["battery_status.current_a"], color="tab:red", alpha=0.6, label="current (A)")
    axes[0].set_ylabel("voltage (V)", color="tab:blue")
    ax0b.set_ylabel("current (A)", color="tab:red")
    axes[0].set_title("Battery: voltage & current")

    axes[1].plot(t, aligned["vehicle_local_position.z"], label="z (fused, NED)")
    if "sensor_combined.baro_alt_meter" in aligned:
        baro = aligned["sensor_combined.baro_alt_meter"]
        baro_rel = -(baro - baro.iloc[0])  # relative to takeoff, sign-matched to NED z
        axes[1].plot(t, baro_rel, label="baro alt (raw, relative to start)", alpha=0.5)
    axes[1].set_ylabel("position.z (m)")
    axes[1].set_title("Altitude: fused estimate vs raw barometer")
    axes[1].legend(loc="upper right", fontsize=8)

    axes[2].plot(t, aligned["vehicle_attitude.rollspeed"], label="roll rate", alpha=0.8)
    axes[2].plot(t, aligned["vehicle_attitude.pitchspeed"], label="pitch rate", alpha=0.6)
    axes[2].set_ylabel("rad/s")
    axes[2].set_title("Attitude rates")
    axes[2].legend(loc="upper right", fontsize=8)

    axes[3].plot(t, aligned["estimator_status.beta_test_ratio"], color="tab:purple")
    axes[3].axhline(1.0, color="gray", linestyle="--", linewidth=0.8)
    axes[3].set_ylabel("beta test ratio")
    axes[3].set_title("EKF innovation test ratio (state-estimation confidence; >1 = inconsistent)")
    axes[3].set_xlabel("time (s)")

    if anomaly_window:
        for ax in axes:
            ax.axvspan(*anomaly_window, color="red", alpha=0.12)

    fig.suptitle(f"Flight overview: {flight_id}", y=1.0)
    fig.tight_layout()
    fig.savefig(out_path, dpi=120)
    plt.close(fig)


def _plot_filtered_current(aligned: pd.DataFrame, flight_id: str, out_path: pathlib.Path) -> None:
    raw = aligned["battery_status.current_a"]
    filt = lowpass(raw, sample_rate_hz=GRID_HZ, cutoff_hz=0.5)
    fig, ax = plt.subplots(figsize=(11, 3.5))
    ax.plot(aligned["t_s"], raw, alpha=0.4, label="raw current (A)")
    ax.plot(aligned["t_s"], filt, color="black", linewidth=1.3, label="low-pass filtered (0.5 Hz cutoff)")
    ax.set_xlabel("time (s)")
    ax.set_ylabel("current (A)")
    ax.set_title(f"Battery current: raw vs. filtered -- {flight_id}")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_path, dpi=120)
    plt.close(fig)


def generate_report(
    raw_path: str | pathlib.Path,
    out_dir: str | pathlib.Path,
    label: str | None = None,
    anomaly_window_s: tuple[float, float] | None = None,
) -> pathlib.Path:
    raw_path = pathlib.Path(raw_path)
    flight_id = raw_path.stem
    out_dir = pathlib.Path(out_dir) / flight_id
    plots_dir = out_dir / "plots"
    plots_dir.mkdir(parents=True, exist_ok=True)

    fl = load_flight(raw_path, flight_id=flight_id)
    rates = {name: topic_rate_hz(df) for name, df in fl.topics.items()}
    aligned = align_flight(fl.topics, rate_hz=GRID_HZ)
    issues = run_all_checks(aligned)

    overview_path = plots_dir / "overview.png"
    current_path = plots_dir / "current_filtered.png"
    _plot_overview(aligned, flight_id, overview_path, anomaly_window=anomaly_window_s)
    _plot_filtered_current(aligned, flight_id, current_path)

    lines = [
        f"# Post-flight report: {flight_id}",
        "",
        f"- Label: **{label or 'unlabeled'}**",
        f"- Duration: {aligned['t_s'].iloc[-1] - aligned['t_s'].iloc[0]:.1f} s",
        f"- Topics ingested: {len(fl.topics)}",
        "",
        "## Native sample rates (before alignment)",
        "",
        "| Topic | Rate (Hz) |",
        "|---|---|",
    ]
    for name, rate in sorted(rates.items(), key=lambda kv: -kv[1]):
        lines.append(f"| {name} | {rate:.1f} |")
    lines += [
        "",
        f"All topics above were resampled onto one {GRID_HZ:.0f} Hz grid for correlation "
        "(see align.py) -- note the ~2300x range between the slowest and fastest topic.",
        "",
        "## Data-quality findings",
        "",
        f"{len(issues)} issue(s) flagged automatically (missing / stale / out-of-range):",
        "",
    ]
    if issues:
        for issue in issues[:30]:
            lines.append(f"- {issue}")
        if len(issues) > 30:
            lines.append(f"- ... and {len(issues) - 30} more")
    else:
        lines.append("- none")

    lines += [
        "",
        "## Plots",
        "",
        f"![overview](plots/{overview_path.name})",
        "",
        f"![filtered current](plots/{current_path.name})",
        "",
        "## Assumptions & limitations",
        "",
        "- The common timeline is a fixed 20 Hz grid using backward-fill (as-of) joins, "
        "not interpolation -- a gap longer than ~0.1s shows as a real NaN, not an invented value.",
        "- Plausibility bounds in `quality.py` are coarse engineering limits (e.g. battery voltage "
        "6-26V), meant to catch broken sensors, not flag merely unusual flight behavior.",
        "- `beta_test_ratio` is the EKF's own innovation consistency check, not an independent "
        "ground truth -- a high value means the estimator doubts its own fused state, which is "
        "itself useful evidence during an anomaly.",
    ]

    report_path = out_dir / "report.md"
    report_path.write_text("\n".join(lines))
    return report_path
