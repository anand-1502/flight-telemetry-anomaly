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

Three views, all driven by the same DuckDB store and pipeline code as the written investigation
(not a separate, prettified summary of it): a dataset overview (data-quality issues and sample-rate
spread across all 69 flights), a single-flight inspector (pick any flight, see its aligned signals,
raw-vs-filtered current, and its specific data-quality findings), and a SQL console for ad-hoc
queries against the processed data.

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
```

## Status

In progress. Current state: ingestion, alignment, data-quality checks, filtering, the DuckDB store,
the automated report generator, CI, and one full deep-dive investigation are done. Planned next: a
second investigation on an "Altitude" labeled flight, and (if a suitable sim-paired flight is found)
a direct simulated-vs-observed comparison.
