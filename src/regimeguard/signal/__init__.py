"""Deterministic signal processing layer for RegimeGuard.

Purpose:
    Provide windowing, z-score anomaly scoring, Hann-windowed FFT features,
    and Hilbert-transform envelope analysis for bearing defect detection.

Inputs:
    2D `(n_samples, n_channels)` or 1D `(n_samples,)` NumPy signal arrays.

Outputs:
    Window slices, z-score metrics, spectral peaks, band energies, and
    bearing defect frequency energies.

Usage:
    >>> from regimeguard.signal.windows import make_windows
"""
