import csv
import pathlib

import pytest

from flight_anomaly.rflymad import (
    _read_real_fault_injection_relative_s,
    _read_real_offboard_entry_unix_s,
    _read_sil_fault_onset,
)


def test_read_sil_fault_onset_finds_the_transition(tmp_path: pathlib.Path):
    case_dir = tmp_path / "case"
    (case_dir / "TrueData").mkdir(parents=True)
    rows = [
        {"uavTime": "16061", "fault_state": "0"},
        {"uavTime": "16081", "fault_state": "0"},
        {"uavTime": "36780", "fault_state": "1"},
        {"uavTime": "36800", "fault_state": "1"},
    ]
    path = case_dir / "TrueData" / "UAVState_data.csv"
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["uavTime", "fault_state"])
        w.writeheader()
        w.writerows(rows)

    onset = _read_sil_fault_onset(case_dir)
    assert onset == pytest.approx(36.780)


def test_read_sil_fault_onset_raises_when_fault_never_starts(tmp_path: pathlib.Path):
    case_dir = tmp_path / "case"
    (case_dir / "TrueData").mkdir(parents=True)
    path = case_dir / "TrueData" / "UAVState_data.csv"
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["uavTime", "fault_state"])
        w.writeheader()
        w.writerows([{"uavTime": "0", "fault_state": "0"}, {"uavTime": "100", "fault_state": "0"}])

    with pytest.raises(ValueError):
        _read_sil_fault_onset(case_dir)


def test_read_real_offboard_entry_finds_mode_transition(tmp_path: pathlib.Path):
    case_dir = tmp_path / "case"
    rfly_dir = case_dir / "rfly_real_2023-01-01-00-00-00"
    rfly_dir.mkdir(parents=True)
    path = rfly_dir / "_slash_mavros_slash_state.csv"
    rows = [
        {"rosbagTimestamp": "1000000000000000000", "mode": '"STABILIZED"'},
        {"rosbagTimestamp": "1000000020000000000", "mode": '"POSCTL"'},
        {"rosbagTimestamp": "1000000050123456789", "mode": '"OFFBOARD"'},
        {"rosbagTimestamp": "1000000090000000000", "mode": '"STABILIZED"'},
    ]
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["rosbagTimestamp", "mode"])
        w.writeheader()
        w.writerows(rows)

    unix_s = _read_real_offboard_entry_unix_s(case_dir)
    assert unix_s == pytest.approx(1000000050.123456789, rel=1e-9)


def test_read_real_offboard_entry_raises_when_never_offboard(tmp_path: pathlib.Path):
    case_dir = tmp_path / "case"
    rfly_dir = case_dir / "rfly_real_2023-01-01-00-00-00"
    rfly_dir.mkdir(parents=True)
    path = rfly_dir / "_slash_mavros_slash_state.csv"
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["rosbagTimestamp", "mode"])
        w.writeheader()
        w.writerow({"rosbagTimestamp": "1000000000000000000", "mode": '"STABILIZED"'})

    with pytest.raises(ValueError):
        _read_real_offboard_entry_unix_s(case_dir)


def test_read_real_fault_injection_relative_s(tmp_path: pathlib.Path):
    import pandas as pd

    case_dir = tmp_path / "case"
    case_dir.mkdir(parents=True)
    df = pd.DataFrame({
        0: ["Real Flight case ID", "Control Sequence", "Fault ID", "Fault parameter",
            "Fault injection time", "Test end time"],
        1: [12, "...", "[123450.]", "[1.]", 22, 47],
    })
    df.to_excel(case_dir / "TestInfo_2023-01-01_00-00.xlsx", header=False, index=False)

    relative_s = _read_real_fault_injection_relative_s(case_dir)
    assert relative_s == pytest.approx(22.0)
