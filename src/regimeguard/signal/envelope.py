"""Hilbert envelope spectrum analysis for rolling-element bearing faults.

Purpose:
    Band-pass filter a high-frequency vibration signal around structural
    resonances, compute its analytic envelope via Hilbert transform, take the
    FFT of the envelope, and measure energy near CWRU bearing defect frequencies.

Inputs:
    signal_1d: 1D vibration array (e.g., CWRU drive-end signal).
    sampling_rate_hz: Sampling rate in Hz (e.g., 12000.0).
    rpm: Optional shaft speed in RPM (defaults to 1797.0 if omitted).
    bandpass_hz: Resonance band (low_hz, high_hz) before envelope extraction.
    tolerance_hz: Half-width around each defect frequency when summing energy.

Outputs:
    Dictionary with `shaft_hz`, `defect_frequencies_hz`, `defect_energies`,
    `total_envelope_energy`, and `defect_energy_ratio`.

Usage:
    >>> import numpy as np
    >>> from regimeguard.signal.envelope import compute_envelope_features
    >>> out = compute_envelope_features(np.zeros(2048), 12000.0, rpm=1797.0)
    >>> out["defect_energy_ratio"]
    0.0
"""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy.fft import rfft, rfftfreq
from scipy.signal import butter, hilbert, sosfiltfilt

# CWRU drive-end SKF 6205-2RS bearing defect frequency multiples of shaft speed.
CWRU_DEFECT_MULTIPLES: dict[str, float] = {
    "inner_race": 5.4152,
    "outer_race": 3.5848,
    "ball_spin": 4.7135,
    "cage": 0.39828,
}


def _bandpass_filter(
    samples: np.ndarray,
    sampling_rate_hz: float,
    bandpass_hz: tuple[float, float],
) -> np.ndarray:
    """Zero-phase Butterworth band-pass filter clamped to valid Nyquist bounds."""
    nyquist = 0.5 * sampling_rate_hz
    low = max(1.0, min(bandpass_hz[0], nyquist * 0.85))
    high = max(low + 1.0, min(bandpass_hz[1], nyquist * 0.95))
    if high >= nyquist or len(samples) < 18:
        return samples - np.mean(samples)
    sos = butter(4, [low / nyquist, high / nyquist], btype="bandpass", output="sos")
    return sosfiltfilt(sos, samples - np.mean(samples))


def compute_envelope_features(
    signal_1d: np.ndarray,
    sampling_rate_hz: float,
    rpm: float | None = None,
    bandpass_hz: tuple[float, float] = (500.0, 5000.0),
    tolerance_hz: float = 5.0,
) -> dict[str, Any]:
    """Compute Hilbert envelope spectrum and energy near bearing defect frequencies."""
    samples = np.asarray(signal_1d, dtype=np.float64).reshape(-1)
    if len(samples) == 0:
        raise ValueError("Cannot compute envelope features on an empty signal")

    effective_rpm = float(rpm) if rpm and rpm > 0 else 1797.0
    shaft_hz = effective_rpm / 60.0

    filtered = _bandpass_filter(samples, sampling_rate_hz, bandpass_hz)
    envelope = np.abs(hilbert(filtered))
    envelope_ac = envelope - np.mean(envelope)

    window = np.hanning(len(envelope_ac))
    spectrum = np.abs(rfft(envelope_ac * window)) / max(float(np.sum(window)) / 2.0, 1e-12)
    freqs = rfftfreq(len(envelope_ac), d=1.0 / sampling_rate_hz)
    power = spectrum**2

    defect_freqs = {name: mult * shaft_hz for name, mult in CWRU_DEFECT_MULTIPLES.items()}
    defect_energies: dict[str, float] = {}
    for name, target_hz in defect_freqs.items():
        # Include 1x and 2x harmonics to capture impulsive bearing fault modulations.
        mask_1x = np.abs(freqs - target_hz) <= tolerance_hz
        mask_2x = np.abs(freqs - 2.0 * target_hz) <= tolerance_hz
        defect_energies[name] = float(np.sum(power[mask_1x | mask_2x]))

    total_energy = float(np.sum(power))
    peak_defect_energy = max(defect_energies.values()) if defect_energies else 0.0
    defect_energy_ratio = peak_defect_energy / total_energy if total_energy > 1e-12 else 0.0

    return {
        "shaft_hz": shaft_hz,
        "defect_frequencies_hz": defect_freqs,
        "defect_energies": defect_energies,
        "total_envelope_energy": total_energy,
        "defect_energy_ratio": float(defect_energy_ratio),
    }
