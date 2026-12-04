"""Unit tests for RegimeGuard deterministic signal processing modules."""

from __future__ import annotations

import math

import numpy as np
import pytest

from regimeguard.signal.envelope import CWRU_DEFECT_MULTIPLES, compute_envelope_features
from regimeguard.signal.fft_features import compute_fft_features
from regimeguard.signal.windows import WindowSlice, make_windows
from regimeguard.signal.zscore import ZScoreDetector


def test_make_windows_exact_slices_and_overlap() -> None:
    signals = np.arange(20, dtype=np.float64).reshape(10, 2)
    slices = make_windows(signals, window_size=4, step_size=3)
    assert len(slices) == 3
    assert isinstance(slices[0], WindowSlice)
    assert slices[0].start_sample == 0
    assert slices[0].end_sample == 4
    assert slices[1].start_sample == 3
    assert slices[2].end_sample == 10
    assert slices[0].data.shape == (4, 2)


def test_make_windows_short_signal_raises_or_pads() -> None:
    short = np.ones((10, 1), dtype=np.float64)
    with pytest.raises(ValueError, match="shorter than window_size"):
        make_windows(short, window_size=32, pad_short=False)

    padded = make_windows(short, window_size=32, pad_short=True)
    assert len(padded) == 1
    assert padded[0].data.shape == (32, 1)
    assert np.all(padded[0].data[:10] == 1.0)
    assert np.all(padded[0].data[10:] == 0.0)


def test_zscore_detector_normal_vs_anomaly_and_constant_channel() -> None:
    rng = np.random.default_rng(42)
    ref = np.column_stack(
        [
            rng.normal(0.0, 1.0, size=500),
            np.full(500, 25.0),  # stuck / constant channel (zero variance)
        ]
    )
    detector = ZScoreDetector().fit(ref)

    normal_win = np.column_stack([rng.normal(0.0, 1.0, size=60), np.full(60, 25.0)])
    normal_scores = detector.score_window(normal_win)
    assert math.isfinite(normal_scores["max_abs_z"])
    assert math.isfinite(normal_scores["mean_abs_z"])
    assert normal_scores["max_abs_z"] < 4.5

    fault_win = normal_win.copy()
    fault_win[10, 0] = 8.0
    fault_scores = detector.score_window(fault_win)
    assert fault_scores["max_abs_z"] > 6.0


def test_compute_fft_features_detects_injected_frequency_and_band() -> None:
    fs = 12000.0
    n = 2048
    t = np.arange(n, dtype=np.float64) / fs
    sig = 2.0 * np.sin(2.0 * np.pi * 120.0 * t) + 0.3 * np.sin(2.0 * np.pi * 800.0 * t)

    features = compute_fft_features(
        sig,
        sampling_rate_hz=fs,
        top_k=3,
        bands={"low": (0.0, 200.0), "mid": (200.0, 1500.0), "high": (1500.0, 6000.0)},
    )
    bin_width = fs / n
    assert abs(features["dominant_freq"] - 120.0) <= bin_width
    assert abs(features["top_peaks"][0]["freq_hz"] - 120.0) <= bin_width
    assert features["band_energies"]["low"] > features["band_energies"]["mid"]
    assert features["band_energies"]["mid"] > features["band_energies"]["high"]
    assert math.isclose(features["rms"], float(np.sqrt(np.mean(sig**2))), rel_tol=1e-6)


def test_compute_fft_features_zero_signal_no_nan() -> None:
    zeros = np.zeros(512, dtype=np.float64)
    features = compute_fft_features(zeros, sampling_rate_hz=12000.0)
    assert features["rms"] == 0.0
    assert features["spectral_centroid"] == 0.0
    assert features["dominant_freq"] == 0.0


def test_compute_envelope_features_detects_outer_race_modulation() -> None:
    assert CWRU_DEFECT_MULTIPLES == {
        "inner_race": 5.4152,
        "outer_race": 3.5848,
        "ball_spin": 4.7135,
        "cage": 0.39828,
    }
    fs = 12000.0
    rpm = 1797.0
    shaft_hz = rpm / 60.0
    outer_hz = CWRU_DEFECT_MULTIPLES["outer_race"] * shaft_hz
    t = np.arange(4096, dtype=np.float64) / fs

    carrier = np.sin(2.0 * np.pi * 2500.0 * t)
    healthy = 0.5 * carrier
    faulty = (1.0 + 0.8 * np.sin(2.0 * np.pi * outer_hz * t)) * carrier

    healthy_env = compute_envelope_features(healthy, sampling_rate_hz=fs, rpm=rpm)
    faulty_env = compute_envelope_features(faulty, sampling_rate_hz=fs, rpm=rpm)

    assert faulty_env["defect_energies"]["outer_race"] > 5.0 * healthy_env["defect_energies"]["outer_race"]
    assert faulty_env["defect_energies"]["outer_race"] > faulty_env["defect_energies"]["inner_race"]
    assert faulty_env["defect_energy_ratio"] > healthy_env["defect_energy_ratio"]


def test_compute_envelope_features_short_signal_and_bad_rate() -> None:
    short_20 = np.sin(np.linspace(0.0, 4.0, 20))
    res = compute_envelope_features(short_20, sampling_rate_hz=12000.0, rpm=1797.0)
    assert res["total_envelope_energy"] >= 0.0

    with pytest.raises(ValueError, match="sampling_rate_hz"):
        compute_envelope_features(short_20, sampling_rate_hz=0.0)

