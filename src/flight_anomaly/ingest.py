"""Read raw PX4 ULog flight logs into per-topic pandas DataFrames.

Each ULog topic is recorded on its own clock, at its own rate (a few Hz for
battery telemetry, hundreds of Hz for attitude/IMU data). This module is the
one place that knows how to pull a topic out and give back a clean,
timestamp-indexed DataFrame in seconds -- everything downstream (alignment,
quality checks, filtering) works off that common shape.
"""
from __future__ import annotations

import pathlib
from dataclasses import dataclass, field

import pandas as pd
from pyulog import ULog

# topic -> the columns we keep. Keeping this explicit (not "grab everything")
# is itself a data-quality decision: every field here is one we understand
# and can reason about, rather than a column that happened to exist.
TOPIC_FIELDS = {
    "battery_status": ["voltage_v", "current_a", "remaining", "discharged_mah"],
    "vehicle_local_position": ["x", "y", "z", "vx", "vy", "vz", "dist_bottom"],
    "vehicle_attitude": ["q[0]", "q[1]", "q[2]", "q[3]", "rollspeed", "pitchspeed", "yawspeed"],
    "sensor_combined": [
        "accelerometer_m_s2[0]", "accelerometer_m_s2[1]", "accelerometer_m_s2[2]",
        "gyro_rad[0]", "gyro_rad[1]", "gyro_rad[2]",
        "baro_alt_meter",
    ],
    "estimator_status": ["beta_test_ratio"],
    "vehicle_land_detected": ["landed", "ground_contact"],
}


@dataclass
class FlightLog:
    flight_id: str
    path: pathlib.Path
    topics: dict[str, pd.DataFrame] = field(default_factory=dict)

    def topic(self, name: str) -> pd.DataFrame | None:
        return self.topics.get(name)


def _topic_to_df(ulog: ULog, topic_name: str, fields: list[str]) -> pd.DataFrame | None:
    matches = [d for d in ulog.data_list if d.name == topic_name]
    if not matches:
        return None
    d = matches[0]  # multi_id 0: the primary instance
    data = d.data
    if "timestamp" not in data:
        return None
    out = {"t_s": data["timestamp"] / 1e6}
    for f in fields:
        if f in data:
            out[f] = data[f]
    df = pd.DataFrame(out).sort_values("t_s").reset_index(drop=True)
    return df


def load_flight(path: str | pathlib.Path, flight_id: str | None = None) -> FlightLog:
    path = pathlib.Path(path)
    flight_id = flight_id or path.stem
    ulog = ULog(str(path), message_name_filter_list=list(TOPIC_FIELDS.keys()))
    topics = {}
    for topic_name, fields in TOPIC_FIELDS.items():
        df = _topic_to_df(ulog, topic_name, fields)
        if df is not None and len(df) > 0:
            topics[topic_name] = df
    return FlightLog(flight_id=flight_id, path=path, topics=topics)


def topic_rate_hz(df: pd.DataFrame) -> float:
    """Rough average sample rate for a topic, from its own timestamps."""
    if len(df) < 2:
        return 0.0
    span = df["t_s"].iloc[-1] - df["t_s"].iloc[0]
    return (len(df) - 1) / span if span > 0 else 0.0
