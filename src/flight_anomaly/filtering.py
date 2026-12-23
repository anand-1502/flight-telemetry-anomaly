"""Signal filtering: separate real vehicle dynamics from sensor/measurement noise.

Battery current and raw accelerometer readings are noisy enough that a raw
plot hides the trend a reader actually needs. A Butterworth low-pass filter
(zero-phase, via filtfilt) is the standard, explainable choice here -- not a
black box, and its one parameter (cutoff frequency) has a physical meaning:
"vehicle dynamics change slower than this; anything faster is noise".
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.signal import butter, filtfilt


def lowpass(series: pd.Series, sample_rate_hz: float, cutoff_hz: float, order: int = 3) -> pd.Series:
    """Zero-phase Butterworth low-pass. NaNs are filled (ffill/bfill) for the
    filter pass, then restored, so missing-data gaps aren't quietly smoothed over.
    """
    nyquist = sample_rate_hz / 2.0
    if cutoff_hz >= nyquist:
        raise ValueError(f"cutoff_hz ({cutoff_hz}) must be below Nyquist ({nyquist})")
    nan_mask = series.isna()
    filled = series.ffill().bfill()
    if filled.isna().all():
        return series.copy()
    b, a = butter(order, cutoff_hz / nyquist, btype="low")
    filtered = filtfilt(b, a, filled.to_numpy())
    result = pd.Series(filtered, index=series.index)
    result[nan_mask] = np.nan
    return result
