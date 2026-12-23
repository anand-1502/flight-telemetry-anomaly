# Anomaly investigation: 2018-06-04 18:05:54 flight — labeled "Mechanical: Battery"

## The question

The UAV-SEAD dataset labels this flight's `643.8-646.7s` window as a **Mechanical fault on the
Battery signal**, with no further detail. Rather than take that label at face value, this is a
walk-through of what the telemetry itself shows, and how confident that evidence makes me in the label.

## Evidence

[Full overview](../2018-06-04__18_05_54/report.md) | [Baseline flight overview](../2018-06-04__18_15_21/report.md)

At `t ≈ 644s` (inside the labeled window, during takeoff):

- **Battery current** steps from ~0A to ~10A in under a second, and **voltage** sags from ~24.5V to
  ~22V over the same interval — consistent with a sudden, large load coming online.
- **Roll rate** spikes to **-1.2 rad/s**, the single largest rate excursion anywhere in this
  114-second flight (everywhere else stays under ±0.3 rad/s).
- **Altitude (fused `z`)** begins its climb from ~0 to -3m at almost exactly the same instant.
- The **EKF innovation test ratio** (`beta_test_ratio`) stays near 0 throughout — the estimator
  never flagged its own fused state as inconsistent during this event.

## Ruling things out

- **Is this just normal takeoff?** I pulled a same-day "Normal"-labeled flight
  ([2018-06-04 18:15:21](../2018-06-04__18_15_21/report.md)) as a baseline. Its takeoff also shows a
  roll/pitch rate transient (~±0.6 rad/s) — so a rate spike at takeoff is not itself unusual for this
  airframe. What's different here is the **current profile**: the baseline flight's current ramps up
  over ~5 seconds; the labeled flight's current steps almost instantly. That shape difference, not the
  rate spike alone, is what lines up with a mechanical/electrical event rather than a normal
  high-power maneuver.
- **Is this a sensor/logging artifact, not a real event?** No — `beta_test_ratio` stayed low (the
  estimator trusted its own fused state throughout), and the event appears consistently across three
  independently-clocked topics (battery, attitude, position) at the same instant, which a single
  flaky sensor wouldn't produce.
- **Is it the missing-data gap at 633-636s instead?** No — that gap is a separate, isolated dropout at
  the very start of the recorded log (see the main report's data-quality section), ~8 seconds before
  the labeled window, and affects all topics equally (a logging/startup issue, not a flight event).

## Confidence and what would raise it

**Moderate-to-high** that something real and electrically abnormal happened at this instant, and that
it's distinguishable from ordinary takeoff dynamics on this airframe. I would **not** claim certainty
about *what specifically* failed (a motor ESC event, prop strike, or battery-connector issue would all
look similar at this signal resolution) — the dataset's "Mechanical" label is broad, and this telemetry
alone can't isolate the exact failure mode. Closing that gap would need either higher-rate motor/ESC
telemetry (not present in this log) or the raw video/flight-test notes from the original collection.

## Why this matters for the pipeline, not just this flight

This is the deliverable the automated report (`report.py`) is built to support: every flight gets the
same aligned view, the same data-quality pass, and the same plots, so an investigation like this one
takes minutes instead of hand-correlating three CSVs with three different clocks.
