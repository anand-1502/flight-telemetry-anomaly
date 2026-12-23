"""Interactive dashboard over the flight-telemetry pipeline's DuckDB store.

Run with: streamlit run dashboard/app.py

This is the pipeline's "make it understandable to engineers and operators
without hiding the underlying data or uncertainty" piece: every chart here is
driven by the same aligned data and quality checks used in the written
investigation, not a separate, prettified summary of it.
"""
import pathlib
import sys

import duckdb
import pandas as pd
import streamlit as st

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from flight_anomaly.align import align_flight
from flight_anomaly.filtering import lowpass
from flight_anomaly.ingest import load_flight, topic_rate_hz
from flight_anomaly.quality import run_all_checks
from flight_anomaly.sim_to_real import SIGNALS, add_gyro_rate_magnitude, window_flight

DB_PATH = ROOT / "data" / "processed" / "flights.duckdb"
RAW_DIR = ROOT / "data" / "raw"
RFLYMAD_RAW_DIR = ROOT / "data" / "raw" / "rflymad"

st.set_page_config(page_title="Flight Telemetry Anomaly Dashboard", layout="wide")
st.title("UAV Flight-Telemetry Anomaly Dashboard")
st.caption(
    "Multi-rate PX4 flight logs, aligned onto one timeline with automated data-quality "
    "checks. Built to answer 'what happened, and how sure am I' -- not to report a model "
    "accuracy number. Two datasets are covered here: **UAV-SEAD** (real flights, labeled fault "
    "classes -- first two tabs) and **RflyMAD** (matched simulated-vs-real motor-fault flights -- "
    "the Sim vs Real tab)."
)
with st.expander("What's in each tab"):
    st.markdown(
        "- **Dataset overview** -- data-quality issues and sample-rate spread across all 69 "
        "UAV-SEAD flights.\n"
        "- **Single-flight inspector** -- pick any UAV-SEAD flight, see its aligned signals, "
        "raw-vs-filtered current, and its data-quality findings.\n"
        "- **Sim vs Real** -- 5 simulated (SIL) vs. 5 real RflyMAD flights with the same motor "
        "fault: a summary table, signal overlays around the fault, and a sim-to-real gap table "
        "with bootstrap confidence intervals. See the GitHub README's *Sim-to-Real Comparison* "
        "section for the full method and headline findings.\n"
        "- **Query the data (SQL)** -- a SQL console over the whole DuckDB file (both datasets)."
    )


@st.cache_resource
def get_con():
    return duckdb.connect(str(DB_PATH), read_only=True)


@st.cache_data
def load_flights_table() -> pd.DataFrame:
    con = get_con()
    return con.execute("SELECT * FROM flights ORDER BY flight_id").fetchdf()


@st.cache_data
def load_class_summary() -> pd.DataFrame:
    con = get_con()
    return con.execute("""
        SELECT label, COUNT(*) AS n_flights,
               ROUND(AVG(n_quality_issues), 1) AS avg_dq_issues,
               ROUND(AVG(duration_s), 1) AS avg_duration_s,
               ROUND(AVG(fastest_hz), 1) AS avg_fastest_hz,
               ROUND(AVG(slowest_hz), 2) AS avg_slowest_hz
        FROM flights GROUP BY label ORDER BY avg_dq_issues DESC
    """).fetchdf()


tab_overview, tab_flight, tab_sim_real, tab_sql = st.tabs(
    ["Dataset overview", "Single-flight inspector", "Sim vs Real", "Query the data (SQL)"]
)

# ---------------------------------------------------------------- overview
with tab_overview:
    flights_df = load_flights_table()
    st.subheader(f"{len(flights_df)} flights processed")

    col1, col2 = st.columns([2, 1])
    with col1:
        st.markdown("**Data-quality issues and duration by labeled fault class**")
        summary = load_class_summary()
        st.dataframe(summary, use_container_width=True)
        st.caption(
            "Note: raw issue count tracks flight *duration* more than fault class -- a naive "
            "'more issues = more anomalous' read would be misleading here. See the written "
            "investigation for how issues are actually used."
        )
    with col2:
        st.markdown("**Native sample-rate range across all flights**")
        st.metric("Slowest topic (Hz)", f"{flights_df['slowest_hz'].min():.1f}")
        st.metric("Fastest topic (Hz)", f"{flights_df['fastest_hz'].max():.1f}")
        st.metric(
            "Rate spread",
            f"{flights_df['fastest_hz'].max() / max(flights_df['slowest_hz'].min(), 0.01):.0f}x",
        )

    st.bar_chart(flights_df.set_index("flight_id")["n_quality_issues"])

# ---------------------------------------------------------------- single flight
with tab_flight:
    flights_df = load_flights_table()
    flight_id = st.selectbox("Choose a flight", flights_df["flight_id"].tolist())
    row = flights_df[flights_df["flight_id"] == flight_id].iloc[0]
    st.write(f"Label: **{row['label']}** | duration: {row['duration_s']:.1f}s | "
             f"quality issues: {row['n_quality_issues']}")

    raw_path = RAW_DIR / f"{flight_id}.ulg"
    if not raw_path.exists():
        st.warning(
            "Raw .ulg not found locally (raw logs aren't committed to the repo -- run "
            "`python scripts/download_subset.py` first). Showing stored summary only."
        )
    else:
        fl = load_flight(raw_path, flight_id=flight_id)
        aligned = align_flight(fl.topics, rate_hz=20.0)

        st.markdown("**Battery voltage & current**")
        st.line_chart(aligned.set_index("t_s")[["battery_status.voltage_v", "battery_status.current_a"]])

        st.markdown("**Raw vs. filtered battery current (0.5 Hz low-pass)**")
        filt = lowpass(aligned["battery_status.current_a"], sample_rate_hz=20.0, cutoff_hz=0.5)
        chart_df = pd.DataFrame({
            "t_s": aligned["t_s"],
            "raw": aligned["battery_status.current_a"],
            "filtered": filt,
        }).set_index("t_s")
        st.line_chart(chart_df)

        st.markdown("**Altitude (fused position.z) & attitude rates**")
        st.line_chart(aligned.set_index("t_s")[["vehicle_local_position.z"]])
        st.line_chart(aligned.set_index("t_s")[["vehicle_attitude.rollspeed", "vehicle_attitude.pitchspeed"]])

        issues = run_all_checks(aligned)
        st.markdown(f"**{len(issues)} data-quality issue(s) found for this flight**")
        if issues:
            issues_df = pd.DataFrame(
                [{"column": i.column, "kind": i.kind, "start_s": i.start_s, "end_s": i.end_s, "detail": i.detail}
                 for i in issues]
            )
            st.dataframe(issues_df, use_container_width=True)

# ---------------------------------------------------------------- sim vs real
with tab_sim_real:
    con = get_con()
    tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
    if "rflymad_flights" not in tables:
        st.warning(
            "No sim-to-real comparison data in this DuckDB file yet -- run "
            "`python scripts/build_sim_to_real.py` after downloading the RflyMAD "
            "subset (see README; the raw dataset isn't committed to this repo, "
            "per its non-commercial-use license)."
        )
    else:
        st.caption(
            "RflyMAD motor-fault flights: 5 software-in-the-loop (SIL) simulations vs. "
            "5 real flights, same fault type and flight maneuvers. Each pair is aligned on "
            "its own fault-injection time (SIL: ground truth; real: a GPS/flight-mode time "
            "anchor -- see README for how each was found)."
        )
        rflymad_flights = con.execute("SELECT * FROM rflymad_flights ORDER BY source, flight_status").fetchdf()
        st.dataframe(rflymad_flights, use_container_width=True)
        st.caption(
            "`fault_onset_t_s`: when the fault starts, on that flight's own ULog clock. "
            "`fault_onset_method`: `ground_truth` (SIL -- read directly from the simulator's own "
            "fault flag) or `gps_mode_anchor` (real -- computed from a GPS time reference and the "
            "flight-mode switch into the test sequence; see README). `detection_latency_s`: how "
            "long after the fault a simple statistical check first flags it -- blank means it "
            "never crossed the detector's threshold for that flight."
        )

        st.markdown("**Signal overlay: SIL vs. real, aligned on the fault**")
        signal_labels = {
            "gyro_rate_mag": "Gyro rate magnitude (rad/s)",
            "battery_status.current_a": "Battery current (A)",
            "vehicle_local_position.z": "Altitude, NED z (m)",
        }
        safe_names = {s: s.replace(".", "_").replace("[", "").replace("]", "") for s in SIGNALS}
        chosen_label = st.selectbox("Signal", list(signal_labels.values()))
        chosen_signal = next(k for k, v in signal_labels.items() if v == chosen_label)
        overlay_path = (
            ROOT / "reports" / "sim_to_real" / "plots" / f"overlay_{safe_names[chosen_signal]}.png"
        )
        if overlay_path.exists():
            st.image(str(overlay_path))
        else:
            st.info("Overlay plot not found -- re-run scripts/build_sim_to_real.py.")

        st.markdown("**Sim-to-real gap by signal and metric** (real vs. SIL; mean, std, 95% bootstrap CI)")
        with st.expander("What these columns mean"):
            st.markdown(
                "- **peak_deviation** -- how far the signal swings from its pre-fault baseline at "
                "its worst point after the fault.\n"
                "- **time_to_peak_s** -- how long after the fault that worst point happens.\n"
                "- **rmse_post** -- how far the signal sits from baseline on average over the whole "
                "post-fault window (not just at the peak).\n"
                "- **baseline_std** -- how noisy the signal already was *before* the fault -- the "
                "noise floor each source starts from.\n"
                "- **ratio_mean / ratio_ci_lo / ratio_ci_hi** -- real \u00f7 SIL for that metric, "
                "averaged across the 5 matched flights, with a 95% bootstrap confidence interval. "
                "A ratio of 1.0 means real and SIL agree on that metric.\n"
                "- **diff_mean / diff_ci_lo / diff_ci_hi** -- the same comparison as a plain "
                "difference (real \u2212 SIL) instead of a ratio.\n"
                "- **n_pairs** -- how many of the 5 flight-maneuver pairs that row's number is "
                "actually based on (fewer than 5 means a signal or detection was missing for some "
                "flight)."
            )
        gap_df = con.execute(
            "SELECT * FROM rflymad_sim_to_real_gap ORDER BY signal, metric"
        ).fetchdf()
        st.dataframe(gap_df.round(3), use_container_width=True)
        st.caption(
            "ratio/diff are real-vs-SIL for peak_deviation, time_to_peak_s, rmse_post and "
            "baseline_std; the detection_latency_s rows give SIL's and real's own latency "
            "distributions directly (no paired ratio -- some flights never cross the "
            "detector's threshold, so n_pairs there can be less than 5)."
        )

        detection_path = ROOT / "reports" / "sim_to_real" / "plots" / "detection_latency.png"
        if detection_path.exists():
            st.image(str(detection_path))

# ---------------------------------------------------------------- sql
with tab_sql:
    st.markdown(
        "Query the processed dataset directly with SQL -- same DuckDB file the pipeline builds, "
        "no re-parsing of raw logs needed."
    )
    default_query = (
        "SELECT label, COUNT(*) AS n_flights, ROUND(AVG(n_quality_issues), 1) AS avg_issues\n"
        "FROM flights GROUP BY label ORDER BY avg_issues DESC"
    )
    query = st.text_area("SQL query", value=default_query, height=100)
    if st.button("Run query"):
        try:
            con = get_con()
            st.dataframe(con.execute(query).fetchdf(), use_container_width=True)
        except Exception as e:
            st.error(f"Query failed: {e}")
