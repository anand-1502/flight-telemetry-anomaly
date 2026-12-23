"""Build the sim-to-real (SIL vs. real) motor-fault comparison: ingest both
sources, align/quality-check/window each flight around its fault, compute
comparison metrics, and write the summary table, figures, and DuckDB tables
this project's README and Streamlit "Sim vs Real" tab read from.

Usage: python scripts/build_sim_to_real.py
Needs data/raw/rflymad/{SIL,Real}/ (see README -- not committed, manual
download required; dataset is non-commercial-use licensed by Beihang
University's Reliable Flight Control Group).
"""
from __future__ import annotations

import pathlib
import sys

import duckdb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from flight_anomaly.align import align_flight
from flight_anomaly.ingest import load_flight, topic_rate_hz
from flight_anomaly.quality import run_all_checks
from flight_anomaly.rflymad import discover_motor_fault_flights
from flight_anomaly.sim_to_real import (
    SIGNALS, add_gyro_rate_magnitude, compute_flight_metrics, sim_to_real_gap,
    window_flight,
)

RFLYMAD_ROOT = ROOT / "data" / "raw" / "rflymad"
OUT_DIR = ROOT / "reports" / "sim_to_real"
DB_PATH = ROOT / "data" / "processed" / "flights.duckdb"
GRID_HZ = 20.0
PRE_S, POST_S = 10.0, 20.0


def process_one(flight) -> tuple[dict, pd.DataFrame, object]:
    fl = load_flight(flight.ulg_path, flight_id=flight.flight_id)
    rates = {name: topic_rate_hz(df) for name, df in fl.topics.items()}
    aligned = align_flight(fl.topics, rate_hz=GRID_HZ)
    aligned = add_gyro_rate_magnitude(aligned)
    issues = run_all_checks(aligned)
    windowed = window_flight(aligned, flight.fault_onset_t_s, PRE_S, POST_S)
    metrics = compute_flight_metrics(windowed, flight.flight_id, flight.source, flight.flight_status)

    row = {
        "flight_id": flight.flight_id, "source": flight.source,
        "flight_status": flight.flight_status,
        "fault_onset_t_s": flight.fault_onset_t_s,
        "fault_onset_method": flight.fault_onset_method,
        "duration_s": aligned["t_s"].iloc[-1] - aligned["t_s"].iloc[0],
        "n_quality_issues": len(issues),
        "n_missing": sum(1 for i in issues if i.kind == "missing"),
        "n_stale": sum(1 for i in issues if i.kind == "stale"),
        "n_out_of_range": sum(1 for i in issues if i.kind == "out_of_range"),
        "fastest_hz": max(rates.values()) if rates else None,
        "slowest_hz": min(v for v in rates.values() if v > 0) if rates else None,
        "detection_latency_s": metrics.detection_latency_s,
    }
    return row, windowed, metrics


def plot_signal_overlay(sil_windows: list[pd.DataFrame], real_windows: list[pd.DataFrame],
                         column: str, out_path: pathlib.Path) -> None:
    fig, ax = plt.subplots(figsize=(10, 4))
    for label, windows, color in [("SIL", sil_windows, "tab:blue"), ("real", real_windows, "tab:red")]:
        grid = pd.Series(range(int(-PRE_S * GRID_HZ), int(POST_S * GRID_HZ) + 1)) / GRID_HZ
        resampled = []
        for w in windows:
            s = w.set_index("t_rel_s")[column].dropna()
            if s.empty:
                continue
            resampled.append(s.reindex(s.index.union(grid)).interpolate().reindex(grid))
        if not resampled:
            continue
        stacked = pd.concat(resampled, axis=1)
        mean = stacked.mean(axis=1)
        std = stacked.std(axis=1)
        ax.plot(grid, mean, color=color, label=f"{label} (n={len(resampled)})")
        ax.fill_between(grid, mean - std, mean + std, color=color, alpha=0.15)
    ax.axvline(0, color="black", linestyle="--", linewidth=1, label="fault injected")
    ax.set_xlabel("time relative to fault injection (s)")
    ax.set_ylabel(column)
    ax.set_title(f"SIL vs. real: {column} (mean \u00b1 1 std across flights)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_path, dpi=120)
    plt.close(fig)


def plot_detection_latency(rows: list[dict], out_path: pathlib.Path) -> None:
    fig, ax = plt.subplots(figsize=(7, 4))
    for i, source in enumerate(["sil", "real"]):
        vals = [r["detection_latency_s"] for r in rows if r["source"] == source and r["detection_latency_s"] is not None]
        xs = [i] * len(vals)
        ax.scatter(xs, vals, label=source, s=60)
    ax.set_xticks([0, 1])
    ax.set_xticklabels(["SIL", "real"])
    ax.set_ylabel("detection latency (s)")
    ax.set_title("Fault detection latency: SIL vs. real (z-score detector on gyro rate magnitude)")
    fig.tight_layout()
    fig.savefig(out_path, dpi=120)
    plt.close(fig)


def main() -> None:
    if not RFLYMAD_ROOT.exists():
        print(f"ERROR: {RFLYMAD_ROOT} not found -- see README for the manual download step.")
        sys.exit(1)

    flights = discover_motor_fault_flights(RFLYMAD_ROOT)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "plots").mkdir(exist_ok=True)

    rows, windows_by_id, metrics_by_id = [], {}, {}
    for flight in flights:
        row, windowed, metrics = process_one(flight)
        rows.append(row)
        windows_by_id[flight.flight_id] = windowed
        metrics_by_id[flight.flight_id] = metrics

    flights_df = pd.DataFrame(rows)
    sil_metrics = [metrics_by_id[f.flight_id] for f in flights if f.source == "sil"]
    real_metrics = [metrics_by_id[f.flight_id] for f in flights if f.source == "real"]
    gap_df = sim_to_real_gap(sil_metrics, real_metrics)

    flights_df.to_csv(OUT_DIR / "flights.csv", index=False)
    gap_df.to_csv(OUT_DIR / "sim_to_real_gap.csv", index=False)

    for col in SIGNALS:
        sil_w = [windows_by_id[f.flight_id] for f in flights if f.source == "sil"]
        real_w = [windows_by_id[f.flight_id] for f in flights if f.source == "real"]
        safe_name = col.replace(".", "_").replace("[", "").replace("]", "")
        plot_signal_overlay(sil_w, real_w, col, OUT_DIR / "plots" / f"overlay_{safe_name}.png")
    plot_detection_latency(rows, OUT_DIR / "plots" / "detection_latency.png")

    con = duckdb.connect(str(DB_PATH))
    con.execute("DROP TABLE IF EXISTS rflymad_flights")
    con.execute("CREATE TABLE rflymad_flights AS SELECT * FROM flights_df")
    con.execute("DROP TABLE IF EXISTS rflymad_sim_to_real_gap")
    con.execute("CREATE TABLE rflymad_sim_to_real_gap AS SELECT * FROM gap_df")
    con.close()

    md_lines = ["# Sim-to-real comparison: motor fault, 5 SIL flights vs. 5 real flights", ""]
    md_lines.append(flights_df.to_markdown(index=False))
    md_lines += ["", "## Sim-to-real gap (real vs. SIL)", "", gap_df.round(3).to_markdown(index=False)]
    (OUT_DIR / "summary.md").write_text("\n".join(md_lines))

    print(flights_df.to_string())
    print()
    print(gap_df.round(3).to_string())


if __name__ == "__main__":
    main()
