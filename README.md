# UAV Flight-Telemetry Anomaly Analysis

**[Live dashboard](https://flight-telemetry-anomaly-anand.streamlit.app/)**

A small pipeline for turning raw, multi-rate UAV flight logs into: an aligned, SQL-queryable
dataset; automated data-quality checks; and a post-flight report generated with one command.
Built to mirror how flight/test data actually gets investigated — not a model-accuracy exercise.

Dataset: [UAV-SEAD](https://huggingface.co/datasets/jzx5496/uav-flight-anomaly-dataset) — 1,396 real
PX4 flight logs (ULog format) with human-labeled fault classes (Normal, Mechanical, Altitude,
Global/External Position, Uncategorized), some with exact anomaly time windows.

## Why this exists

Most "time-series ML" portfolio projects train a classifier on a clean CSV and report an accuracy
number. That's not what analyzing real flight/test data looks like day to day: the hard part is
that every sensor has its own clock and rate, real logs have real gaps and dropouts, and the
question that matters isn't "what's the accuracy" but "what actually happened, and how sure am I."
This project is built around that problem instead.

## What it does

1. **Ingest** raw ULog files topic-by-topic (`src/flight_anomaly/ingest.py`) — each topic keeps its
   own native timestamps; nothing is resampled at this stage.
2. **Align** topics recorded at wildly different rates onto one common timeline
   (`align.py`) — in the flights used here, native rates range from **~0.1 Hz** (landing-state
   events) to **~240 Hz** (IMU), a ~2,300x spread, using an as-of join so a slow topic's value is
   carried forward rather than invented between real samples.
3. **Check data quality** (`quality.py`) for three distinct, separately-reported failure modes:
   missing data, a sensor frozen on a stale value, and physically implausible (out-of-range)
   readings.
4. **Filter** noisy signals with a zero-phase Butterworth low-pass (`filtering.py`) — e.g. battery
   current — so a plot shows the real trend, not sensor noise.
5. **Load into DuckDB** (`scripts/build_dataset_db.py`) so questions across the whole flight set are
   plain SQL, not re-parsed ULog files.
6. **Generate a post-flight report** (`scripts/run_report.py`) — plots + a written data-quality and
   assumptions/limitations summary, for any single log, on one command. Runs in CI on every push.

## A real investigation, not just a pipeline

[`reports/investigation_2018-06-04_mechanical-battery.md`](reports/investigation_2018-06-04_mechanical-battery.md)
walks through one labeled "Mechanical: Battery" fault: what the evidence actually showed (a near-instant
current step + the flight's single largest roll-rate spike, at the same instant), what was ruled out
(ordinary takeoff dynamics, using a same-day "Normal" flight as a baseline; a sensor/logging artifact,
using the EKF's own innovation-consistency signal), and an honest statement of what the telemetry
can't tell you. This write-up matters more than any of the code above it.

## Interactive dashboard

**Live: [flight-telemetry-anomaly-anand.streamlit.app](https://flight-telemetry-anomaly-anand.streamlit.app/)**

Or run it locally:

```bash
streamlit run dashboard/app.py
```

Four tabs, all driven by the same DuckDB store and pipeline code used above (not a separate,
prettified summary of it):

1. **Dataset overview** -- data-quality issues and sample-rate spread across all 69 UAV-SEAD flights.
2. **Single-flight inspector** -- pick any flight, see its aligned signals, raw-vs-filtered current,
   and its specific data-quality findings.
3. **Sim vs Real** -- the RflyMAD sim-to-real comparison described in the section below: the 10-flight
   summary table, the signal-overlay plots (choose a signal, see SIL vs. real around the fault), and
   the sim-to-real gap table with bootstrap CIs. On the live deployment this tab reads pre-generated
   results committed to the repo (`reports/sim_to_real/`) -- the raw RflyMAD files themselves are
   never present there, for the license reason explained below.
4. **Query the data (SQL)** -- a SQL console against the full DuckDB file (both datasets' tables), for
   ad-hoc questions beyond what the other tabs show.

## Sim-to-Real Comparison

5 software-in-the-loop (SIL) motor-fault flights vs. 5 real motor-fault flights, same flight
maneuvers (hover, circling, waypoint, velocity-control, acceleration), from the public
[RflyMAD](https://rfly-openha.github.io/documents/4_resources/dataset.html) dataset (Beihang
University's Reliable Flight Control Group; see *Dataset and license* below). The goal: quantify
*where and how much* a simulated fault diverges from the same fault in a real flight, using the
exact same ingest/align/quality/filter pipeline above — no separate code path for "real" data.

**Aligning on the fault.** Each case's `TestInfo` gives a fault-injection time, but only *relative*
to when its pre-programmed control sequence started — not the ULog's own clock. Each source needed
a different anchor to resolve that to an absolute flight time:
- **SIL**: the sim logs ground truth (`UAVState_data.csv`), including a `fault_state` flag. Its own
  `uavTime` turned out to equal the ULog's `t_s` directly (same simulator clock) — confirmed by
  checking that onset against the raw telemetry, not just trusting the arithmetic.
- **Real**: no such ground truth exists for a real fault. Instead: `mavros`'s `state.csv` gives the
  Unix time the vehicle entered OFFBOARD mode (the control sequence's t=0); a GPS message already in
  the flight's own ULog gives one `(t_s, unix_time)` pair to convert that into the ULog's own clock;
  `TestInfo`'s relative fault time is added from there.

Both methods were spot-checked against the raw gyro-rate signal for several flights (not just one) —
in every case, a clear rate spike appears within ~1s of the computed onset, including for a 411-second
real flight where a small anchor error would have shown up as a large absolute miss. See
`src/flight_anomaly/rflymad.py` for the full method.

**Metrics** (`src/flight_anomaly/sim_to_real.py`), computed per flight in a window from 10s before to
20s after the fault, then compared real-vs-SIL across the 5 matched flight-maneuver pairs with a 95%
bootstrap CI: peak deviation from the pre-fault baseline, time to peak, post-fault RMSE, pre-fault
baseline noise (std), and detection latency — the time from fault injection until a rolling z-score
check on gyro-rate magnitude first flags a sustained deviation. (The project's existing missing/
stale/out-of-range checks target sensor *failures*, not this kind of dynamic deviation, so this is a
small, explicit extension of the same idea, scoped to this comparison — not a claim that `quality.py`
itself now does fault detection.)

**Headline findings**, from the actual numbers in
[`reports/sim_to_real/sim_to_real_gap.csv`](reports/sim_to_real/sim_to_real_gap.csv):
- **Real pre-fault telemetry is far noisier than SIL's**: baseline gyro-rate noise (std) is about
  **17x higher in real flights** (ratio mean 16.96, 95% CI 2.81–32.36, n=5 pairs) — SIL's simulated
  gyro noise floor is close to zero, which is itself a finding about the simulator, not just the fault.
- **The fault's peak rotational-rate signature is somewhat smaller in reality than in simulation**:
  real's peak gyro-rate deviation is about **81% of SIL's** (ratio mean 0.81, 95% CI 0.53–1.05, n=5) —
  consistent, moderate direction, but the CI still spans 1.0, so "SIL slightly over-predicts fault
  severity" is a lean, not a certainty, at this sample size.
- **Detection latency is highly bimodal, not a single number**: the z-score detector catches the fault
  almost instantly (≤0.065s) in 3 of 5 SIL flights and 1 of 5 real flights — but never crosses its
  threshold at all in the other 6 (most often the noisier real flights, and SIL's own noisiest
  maneuver). A single mean latency would hide that split, so both counts are reported, not just a
  mean.

See the full table (every signal × metric) in
[`reports/sim_to_real/summary.md`](reports/sim_to_real/summary.md), and the signal-overlay and
detection-latency plots in [`reports/sim_to_real/plots/`](reports/sim_to_real/plots/) — also viewable
in the dashboard's **Sim vs Real** tab.

**Assumptions & limitations (sim-to-real specifically):**
- **n=5 matched pairs.** Every ratio/CI above is from 5 flight-maneuver pairs — enough to see a
  direction, not enough to treat any single ratio as precise. Bootstrap CIs are reported throughout
  specifically so that imprecision stays visible instead of hidden behind a point estimate.
- **Real flights have no fault-state ground truth.** The real fault-onset time is a computed estimate
  (GPS + flight-mode anchor + the dataset's own relative timing), not an independently logged flag
  like SIL's. It was checked against the raw signal for multiple flights, but it is not certified
  ground truth the way SIL's is.
- **The detection latency threshold (z > 4, held ≥0.3s) was chosen once, by hand, and not tuned
  per-source.** That it works far more often on SIL than on real data is itself a partial finding
  (real telemetry's higher noise floor demands a different, probably adaptive, threshold) — not
  evidence that the fault is undetectable in those 6 cases.
- **Battery current shows essentially no response in the SIL motor-fault simulation** (it stays flat
  while the real flights' current visibly moves) — this looks like the SIL fault model doesn't
  perturb simulated battery current for this fault type, not a pipeline bug; it's reported in the
  full table rather than hidden, and the current-signal ratios should be read with that in mind.
- **The sim-to-real build step does not run in CI.** Unlike the single-flight report above, RflyMAD
  has no scriptable download (see below) — CI can't fetch it unattended, so
  `reports/sim_to_real/` here is committed as generated output, not regenerated on every push.

**Dataset and license.** RflyMAD is downloaded manually from Beihang University's own distribution
page (no mirror) — see `scripts/build_sim_to_real.py`'s docstring for the exact files used. It is
copyright Beihang University's Reliable Flight Control Group and licensed for **non-commercial use
only**; the page gives no redistribution grant, so **no RflyMAD file is committed to this repo** —
only the aggregated statistics and plots this script derives from it (`reports/sim_to_real/`). To
reproduce: download the dataset's `SampleData_SIL.zip` and `SampleData_Real.zip`, extract them to
`data/raw/rflymad/{SIL,Real}/`, then run `python scripts/build_sim_to_real.py`.

## Querying the dataset with SQL

```python
import duckdb
con = duckdb.connect("data/processed/flights.duckdb")
con.execute("""
    SELECT label, COUNT(*) AS n_flights, ROUND(AVG(n_quality_issues), 1) AS avg_dq_issues
    FROM flights GROUP BY label ORDER BY avg_dq_issues DESC
""").fetchdf()
```

One finding from this across the 69-flight subset processed here: raw data-quality issue count by
itself doesn't separate fault classes well — it tracks flight *duration* more than fault type. That's
a reminder that a naive "more flagged issues = more anomalous" heuristic would be misleading; the
deep investigation above looks at *where and how* issues co-occur across signals, not just how many.

## Assumptions and limitations (project-level)

- The subset here is 69 of 1,396 available flights, chosen to balance across labeled classes —
  conclusions about class-level trends are illustrative, not a full-dataset statistical claim.
- Plausibility bounds in `quality.py` are intentionally coarse engineering limits, meant to catch
  broken sensors, not flag merely unusual flight behavior.
- The dataset's "Mechanical" label is broad; this pipeline can show *that* and *roughly when*
  something unusual happened, not definitively *which component* failed.

## Running it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python scripts/download_subset.py      # pulls the flights listed in data/subset_manifest.json
python scripts/build_dataset_db.py     # builds data/processed/flights.duckdb
python scripts/run_report.py data/raw/<some_flight>.ulg --label "Normal"
pytest                                  # unit tests for alignment, quality checks, filtering

# Sim-to-real comparison (needs a manual RflyMAD download first -- see that section above)
python scripts/build_sim_to_real.py
```

## Status

Ingestion, alignment, data-quality checks, filtering, the DuckDB store, the automated report
generator, CI, one full deep-dive investigation, the interactive dashboard, and a 5-vs-5 sim-to-real
comparison on RflyMAD motor-fault flights are all done. Planned next: a second deep-dive investigation
on an "Altitude" labeled UAV-SEAD flight.
