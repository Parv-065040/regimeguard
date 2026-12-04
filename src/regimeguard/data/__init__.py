"""Data loading utilities for CWRU and SKAB datasets.

Purpose:
    Load raw vibration `.mat` files and multi-sensor CSV files into a unified
    `Recording` dataclass.

Inputs:
    File paths or dataset directories under `data/`.

Outputs:
    `Recording` instances with standardized `(n_samples, n_channels)` arrays.

Usage:
    >>> from regimeguard.data.loaders import Recording
"""
