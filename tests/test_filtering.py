import numpy as np
import pandas as pd
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))

from flight_anomaly.filtering import lowpass


def test_lowpass_reduces_high_frequency_noise():
    fs = 50.0
    t = np.arange(0, 10, 1 / fs)
    signal = np.sin(2 * np.pi * 0.2 * t)  # slow true signal
    noise = 0.8 * np.sin(2 * np.pi * 10 * t)  # fast noise
    noisy = pd.Series(signal + noise)

    filtered = lowpass(noisy, sample_rate_hz=fs, cutoff_hz=1.0)
    clean_rmse = np.sqrt(np.mean((filtered.to_numpy() - signal) ** 2))
    noisy_rmse = np.sqrt(np.mean((noisy.to_numpy() - signal) ** 2))
    assert clean_rmse < noisy_rmse


def test_lowpass_preserves_nan_gaps():
    values = list(np.sin(np.linspace(0, 10, 100)))
    values[40:45] = [np.nan] * 5
    s = pd.Series(values)
    out = lowpass(s, sample_rate_hz=10.0, cutoff_hz=2.0)
    assert out.isna().tolist() == s.isna().tolist()


def test_lowpass_rejects_cutoff_at_or_above_nyquist():
    s = pd.Series(np.random.randn(100))
    try:
        lowpass(s, sample_rate_hz=10.0, cutoff_hz=5.0)
        assert False, "expected ValueError"
    except ValueError:
        pass
