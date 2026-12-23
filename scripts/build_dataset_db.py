"""Ingest every flight in the subset manifest, run quality checks, and load the
results into a DuckDB file so they can be queried with SQL instead of re-parsing
raw logs every time. This is the piece that lets you ask e.g. "which fault class
has the most data-quality issues per flight" without touching pandas at all.
"""
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))

import duckdb

from flight_anomaly.align import align_flight
from flight_anomaly.ingest import load_flight, topic_rate_hz
from flight_anomaly.quality import run_all_checks

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
MANIFEST = ROOT / "data" / "subset_manifest.json"
MAPPING = ROOT / "data" / "mapping.json"
DB_PATH = ROOT / "data" / "processed" / "flights.duckdb"


def main():
    manifest = json.loads(MANIFEST.read_text())
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH))
    con.execute("DROP TABLE IF EXISTS flights")
    con.execute("DROP TABLE IF EXISTS quality_issues")
    con.execute("""
        CREATE TABLE flights (
            flight_id VARCHAR, label VARCHAR, duration_s DOUBLE,
            n_topics INTEGER, slowest_hz DOUBLE, fastest_hz DOUBLE,
            n_quality_issues INTEGER
        )
    """)
    con.execute("""
        CREATE TABLE quality_issues (
            flight_id VARCHAR, column_name VARCHAR, kind VARCHAR,
            start_s DOUBLE, end_s DOUBLE, detail VARCHAR
        )
    """)

    t0 = time.time()
    ok, failed = 0, 0
    for label, key in manifest:
        file_key = key.replace("/", "__")
        path = RAW_DIR / f"{file_key}.ulg"
        if not path.exists():
            failed += 1
            continue
        try:
            fl = load_flight(path, flight_id=file_key)
            if len(fl.topics) < 3:
                failed += 1
                continue
            rates = [topic_rate_hz(df) for df in fl.topics.values() if topic_rate_hz(df) > 0]
            aligned = align_flight(fl.topics, rate_hz=20.0)
            issues = run_all_checks(aligned)
            duration = aligned["t_s"].iloc[-1] - aligned["t_s"].iloc[0]

            con.execute(
                "INSERT INTO flights VALUES (?, ?, ?, ?, ?, ?, ?)",
                [file_key, label, duration, len(fl.topics), min(rates), max(rates), len(issues)],
            )
            for issue in issues:
                con.execute(
                    "INSERT INTO quality_issues VALUES (?, ?, ?, ?, ?, ?)",
                    [file_key, issue.column, issue.kind, issue.start_s, issue.end_s, issue.detail],
                )
            ok += 1
        except Exception as e:
            print(f"FAIL {key}: {e}", file=sys.stderr)
            failed += 1

    con.close()
    print(f"\n{ok} flights loaded, {failed} failed, in {time.time()-t0:.1f}s -> {DB_PATH}")


if __name__ == "__main__":
    main()
