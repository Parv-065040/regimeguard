"""Signal windowing utilities for fixed-length segmentation.

Purpose:
    Slice continuous 1D or 2D sensor recordings into fixed-size windows with
    configurable step overlap.

Inputs:
    signals: NumPy array of shape (n_samples,) or (n_samples, n_channels).
    window_size: Number of samples per window (positive integer).
    step_size: Stride between consecutive windows (defaults to window_size).
    pad_short: If True, zero-pad recordings shorter than window_size into one window.

Outputs:
    List of `WindowSlice` objects, each holding 2D data `(window_size, n_channels)`.

Usage:
    >>> import numpy as np
    >>> from regimeguard.signal.windows import make_windows
    >>> slices = make_windows(np.ones((128, 2)), window_size=64)
    >>> len(slices)
    2
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class WindowSlice:
    """Single fixed-length segment sliced from a sensor recording."""

    index: int
    start_sample: int
    end_sample: int
    data: np.ndarray


def ensure_2d_float(signals: np.ndarray) -> np.ndarray:
    """Normalize 1D/2D arrays into a 2D float64 matrix `(n_samples, n_channels)`."""
    arr = np.asarray(signals, dtype=np.float64)
    if arr.ndim == 1:
        return arr[:, np.newaxis]
    if arr.ndim == 2:
        return arr
    raise ValueError(f"Expected 1D or 2D signal array, got shape {arr.shape}")


def make_windows(
    signals: np.ndarray,
    window_size: int,
    step_size: int | None = None,
    pad_short: bool = False,
) -> list[WindowSlice]:
    """Slice `signals` into overlapping or tumbling `WindowSlice` segments."""
    if window_size <= 0:
        raise ValueError(f"window_size must be positive, got {window_size}")
    stride = window_size if step_size is None else step_size
    if stride <= 0:
        raise ValueError(f"step_size must be positive, got {stride}")

    matrix = ensure_2d_float(signals)
    n_samples, n_channels = matrix.shape
    if n_samples < window_size:
        if not pad_short:
            raise ValueError(
                f"Signal length ({n_samples}) is shorter than window_size ({window_size})"
            )
        padded = np.zeros((window_size, n_channels), dtype=np.float64)
        padded[:n_samples, :] = matrix
        return [WindowSlice(index=0, start_sample=0, end_sample=n_samples, data=padded)]

    windows: list[WindowSlice] = []
    idx = 0
    for start in range(0, n_samples - window_size + 1, stride):
        end = start + window_size
        windows.append(WindowSlice(index=idx, start_sample=start, end_sample=end, data=matrix[start:end]))
        idx += 1
    return windows
