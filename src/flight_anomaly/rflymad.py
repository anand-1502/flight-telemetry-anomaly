"""Load RflyMAD SIL and real motor-fault flights and resolve each one's
fault-injection time onto its own ULog's t_s axis.

RflyMAD gives a *relative* fault-injection time in TestInfo (seconds since the
pre-programmed control sequence started) -- not the ULog's own clock. Finding
the fault's absolute t_s needs a different anchor for each source:

- SIL: TrueData/UAVState_data.csv logs a `fault_state` flag and its own
  `uavTime` (ms). Cross-checking against the ULog shows uavTime/1000 equals
  the ULog's t_s directly (same simulator clock), so the exact onset is read
  straight off the fault_state transition -- no arithmetic, ground truth.
- Real: there's no fault_state column (you can't instrument a real fault that
  way). Instead: the mavros `state.csv` log marks the Unix time the vehicle
  entered OFFBOARD mode (the control sequence's t=0); a GPS message in the
  flight's own ULog gives one (t_s, unix_time) pair to convert that Unix time
  into the ULog's t_s axis; TestInfo's relative fault time is added from
  there. Verified against the raw telemetry for every case in this subset
  (see the README) -- the resulting onset lines up with a clear gyro-rate
  spike each time.
"""
from __future__ import annotations

import csv
import pathlib
from dataclasses import dataclass

import pandas as pd
from pyulog import ULog


@dataclass
class RflymadFlight:
    flight_id: str
    source: str  # "sil" | "real"
    flight_status: str  # hover / circling / waypoint / velocity / acce
    case_dir: pathlib.Path
    ulg_path: pathlib.Path
    fault_onset_t_s: float
    fault_onset_method: str  # "ground_truth" | "gps_mode_anchor"


def _read_sil_fault_onset(case_dir: pathlib.Path) -> float:
    """Ground truth: first row where UAVState's fault_state flips to nonzero."""
    path = case_dir / "TrueData" / "UAVState_data.csv"
    prev_fault = None
    with open(path) as f:
        for row in csv.DictReader(f):
            fault = float(row["fault_state"])
            if prev_fault == 0.0 and fault != 0.0:
                return float(row["uavTime"]) / 1000.0
            prev_fault = fault
    raise ValueError(f"no fault_state transition found in {path}")


def _read_real_offboard_entry_unix_s(case_dir: pathlib.Path) -> float:
    """First timestamp mavros reports mode == OFFBOARD -- the control
    sequence's t=0, in Unix time (state.csv's rosbagTimestamp is nanoseconds
    since epoch)."""
    state_csv = next(case_dir.glob("rfly_real_*/_slash_mavros_slash_state.csv"))
    prev_mode = None
    with open(state_csv) as f:
        for row in csv.DictReader(f):
            mode = row["mode"].strip('"')
            if mode == "OFFBOARD" and prev_mode != "OFFBOARD":
                return int(row["rosbagTimestamp"]) / 1e9
            prev_mode = mode
    raise ValueError(f"no OFFBOARD mode entry found in {state_csv}")


def _read_real_fault_injection_relative_s(case_dir: pathlib.Path) -> float:
    xlsx = next(case_dir.glob("TestInfo_*.xlsx"))
    df = pd.read_excel(xlsx, header=None)
    row = df[df[0].astype(str).str.contains("Fault injection time", case=False)]
    return float(row.iloc[0, 1])


def _ulog_t_s_to_unix_offset(ulg_path: pathlib.Path) -> float:
    """unix_time = ulog_t_s + offset, from one GPS sample's (t_s, utc) pair."""
    ulog = ULog(str(ulg_path), message_name_filter_list=["vehicle_gps_position"])
    gps = next(d for d in ulog.data_list if d.name == "vehicle_gps_position")
    t_s0 = gps.data["timestamp"][0] / 1e6
    utc0 = gps.data["time_utc_usec"][0] / 1e6
    return utc0 - t_s0


def resolve_sil_flight(case_dir: pathlib.Path, flight_status: str, flight_id: str) -> RflymadFlight:
    ulg_path = next((case_dir / "Log").glob("*.ulg"))
    onset_t_s = _read_sil_fault_onset(case_dir)
    return RflymadFlight(
        flight_id=flight_id, source="sil", flight_status=flight_status,
        case_dir=case_dir, ulg_path=ulg_path,
        fault_onset_t_s=onset_t_s, fault_onset_method="ground_truth",
    )


def resolve_real_flight(case_dir: pathlib.Path, flight_status: str, flight_id: str) -> RflymadFlight:
    ulg_path = next(case_dir.glob("log_*/*.ulg"))
    offboard_unix_s = _read_real_offboard_entry_unix_s(case_dir)
    relative_fault_s = _read_real_fault_injection_relative_s(case_dir)
    fault_unix_s = offboard_unix_s + relative_fault_s
    offset = _ulog_t_s_to_unix_offset(ulg_path)
    onset_t_s = fault_unix_s - offset
    return RflymadFlight(
        flight_id=flight_id, source="real", flight_status=flight_status,
        case_dir=case_dir, ulg_path=ulg_path,
        fault_onset_t_s=onset_t_s, fault_onset_method="gps_mode_anchor",
    )


def discover_motor_fault_flights(rflymad_root: pathlib.Path) -> list[RflymadFlight]:
    """Every SIL and real motor-fault case under rflymad_root (SampleData subset)."""
    flights: list[RflymadFlight] = []
    for case_dir in sorted((rflymad_root / "SIL").glob("*/motor/*")):
        flight_status = case_dir.parent.parent.name
        flight_id = f"sil_{flight_status}_{case_dir.name}"
        flights.append(resolve_sil_flight(case_dir, flight_status, flight_id))
    for case_dir in sorted((rflymad_root / "Real").glob("*/motor/*")):
        flight_status = case_dir.parent.parent.name
        flight_id = f"real_{flight_status}_{case_dir.name}"
        flights.append(resolve_real_flight(case_dir, flight_status, flight_id))
    return flights
