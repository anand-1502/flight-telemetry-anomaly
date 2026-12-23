"""CLI: turn one new flight log into a post-flight report with one command.

    python scripts/run_report.py data/raw/some_flight.ulg --label "Normal" \\
        --anomaly-window 643.8 646.7

This is the "manual post-flight work -> automated analysis" piece: it's the
same code path used for the deep investigation in this repo, just wrapped so
it runs unattended (a human, or CI, hands it a log and gets the report back).
"""
import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))

from flight_anomaly.report import generate_report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ulg_path", type=pathlib.Path)
    parser.add_argument("--out-dir", type=pathlib.Path, default=pathlib.Path("reports"))
    parser.add_argument("--label", default=None)
    parser.add_argument("--anomaly-window", nargs=2, type=float, default=None,
                         metavar=("START_S", "END_S"))
    args = parser.parse_args()

    window = tuple(args.anomaly_window) if args.anomaly_window else None
    report_path = generate_report(args.ulg_path, args.out_dir, label=args.label, anomaly_window_s=window)
    print(f"Report written to {report_path}")


if __name__ == "__main__":
    main()
