"""Simple, explainable Hann-windowed FFT feature extraction.

Purpose:
    Convert a 1D time-domain sensor window into a calibrated single-sided
    amplitude spectrum, dominant peaks, spectral centroid, RMS, and band energies.

Inputs:
    signal_1d: 1D NumPy array of sensor samples.
    sampling_rate_hz: Sampling rate in Hz (e.g., 12000.0 for CWRU).
    top_k: Number of strongest spectral peaks to report.
    bands: Optional mapping of band name -> (low_hz, high_hz).

Outputs:
    Dictionary containing `freqs`, `amplitudes`, `top_peaks`, `band_energies`,
    `spectral_centroid`, `rms`, and `dominant_freq`.

Usage:
    >>> import numpy as np
    >>> from regimeguard.signal.fft_features import compute_fft_features
    >>> res = compute_fft_features(np.sin(2*np.pi*100*np.arange(1024)/1000), 1000.0)
    >>> round(res["dominant_freq"], 1)
    100.6
"""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy.fft import rfft, rfftfreq


DEFAULT_FFT_BANDS: dict[str, tuple[float, float]] = {
    "low": (0.0, 200.0),
    "mid": (200.0, 1500.0),
    "high": (1500.0, 6000.0),
}


def _compute_spectrum(
    samples: np.ndarray,
    sampling_rate_hz: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Center, Hann-window, and convert samples into positive-frequency amplitudes."""
    # Subtract the DC mean so a constant sensor offset does not create a fake 0 Hz spike.
    centered = samples - np.mean(samples)

    # Multiply by a Hann window to taper the edges and reduce spectral leakage.
    hann_window = np.hanning(len(centered))
    windowed = centered * hann_window

    # Compute the real-input Fast Fourier Transform (only positive frequencies).
    complex_spectrum = rfft(windowed)
    freqs = rfftfreq(len(centered), d=1.0 / sampling_rate_hz)

    # Scale magnitudes by the Hann window sum so peak heights match true sine amplitudes.
    coherent_gain = float(np.sum(hann_window)) / 2.0
    amplitudes = np.abs(complex_spectrum) / max(coherent_gain, 1e-12)
    # The DC (0 Hz) bin is not doubled in a one-sided spectrum, so halve bin 0.
    amplitudes[0] = amplitudes[0] * 0.5
    return freqs, amplitudes


def compute_fft_features(
    signal_1d: np.ndarray,
    sampling_rate_hz: float,
    top_k: int = 5,
    bands: dict[str, tuple[float, float]] | None = None,
) -> dict[str, Any]:
    """Compute single-sided Hann-windowed FFT spectrum and summary features."""
    # Convert input to a flat 1D float64 array so math behaves predictably.
    samples = np.asarray(signal_1d, dtype=np.float64).reshape(-1)
    if len(samples) == 0:
        raise ValueError("Cannot compute FFT on an empty signal")
    if sampling_rate_hz <= 0:
        raise ValueError(f"sampling_rate_hz must be positive, got {sampling_rate_hz}")

    # Measure raw time-domain Root Mean Square energy before windowing.
    rms = float(np.sqrt(np.mean(samples**2)))
    freqs, amplitudes = _compute_spectrum(samples, sampling_rate_hz)

    # Guard against dividing by zero when computing centroid on a completely flat signal.
    total_amp = float(np.sum(amplitudes))
    if total_amp <= 1e-12:
        spectral_centroid = 0.0
        dominant_freq = 0.0
    else:
        spectral_centroid = float(np.sum(freqs * amplitudes) / total_amp)
        dominant_freq = float(freqs[int(np.argmax(amplitudes))])

    # Sort bin indices from largest amplitude to smallest to extract top_k peaks.
    sorted_indices = np.argsort(amplitudes)[::-1][:top_k]
    top_peaks = [
        {"freq_hz": float(freqs[idx]), "amplitude": float(amplitudes[idx])}
        for idx in sorted_indices
    ]

    # Sum squared amplitudes (power) inside each requested frequency band.
    active_bands = bands if bands is not None else DEFAULT_FFT_BANDS
    band_energies = {
        name: float(np.sum(amplitudes[(freqs >= low) & (freqs < high)] ** 2))
        for name, (low, high) in active_bands.items()
    }

    return {
        "freqs": freqs,
        "amplitudes": amplitudes,
        "top_peaks": top_peaks,
        "band_energies": band_energies,
        "spectral_centroid": spectral_centroid,
        "rms": rms,
        "dominant_freq": dominant_freq,
    }
