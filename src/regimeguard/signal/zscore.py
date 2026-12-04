"""Multi-channel z-score anomaly detector.

Purpose:
    Fit per-channel mean and standard deviation on a normal reference segment
    and score new windows by maximum and mean absolute z-score.

Inputs:
    Reference 2D `(n_samples, n_channels)` array for `.fit()`, and window arrays
    of shape `(window_size, n_channels)` for `.score_window()`.

Outputs:
    Dictionary with `max_abs_z`, `mean_abs_z`, and `per_channel_max_z`.

Usage:
    >>> import numpy as np
    >>> from regimeguard.signal.zscore import ZScoreDetector
    >>> det = ZScoreDetector().fit(np.zeros((100, 2)))
    >>> det.score_window(np.zeros((20, 2)))["max_abs_z"]
    0.0
"""

from __future__ import annotations

import numpy as np


def _ensure_2d(signals: np.ndarray) -> np.ndarray:
    """Convert 1D or 2D array into 2D float64 `(n_samples, n_channels)`."""
    arr = np.asarray(signals, dtype=np.float64)
    if arr.ndim == 1:
        return arr[:, np.newaxis]
    if arr.ndim == 2:
        return arr
    raise ValueError(f"Expected 1D or 2D array, got shape {arr.shape}")


class ZScoreDetector:
    """Channel-wise z-score scorer with zero-variance guard."""

    def __init__(self, min_std: float = 1e-6) -> None:
        self.min_std = float(min_std)
        self.mean_: np.ndarray | None = None
        self.std_: np.ndarray | None = None

    def fit(self, reference_signals: np.ndarray) -> ZScoreDetector:
        """Compute baseline per-channel mean and guarded standard deviation."""
        matrix = _ensure_2d(reference_signals)
        if matrix.shape[0] == 0:
            raise ValueError("Cannot fit ZScoreDetector on an empty reference signal")

        self.mean_ = np.mean(matrix, axis=0)
        raw_std = np.std(matrix, axis=0)
        # Guard constant or stuck sensors so division never produces NaN or inf.
        self.std_ = np.where(raw_std < self.min_std, self.min_std, raw_std)
        return self

    def score_window(self, window: np.ndarray) -> dict[str, float | list[float]]:
        """Score a single window against the fitted normal reference."""
        if self.mean_ is None or self.std_ is None:
            raise RuntimeError("ZScoreDetector must be fitted before scoring")

        matrix = _ensure_2d(window)
        if matrix.shape[1] != self.mean_.shape[0]:
            raise ValueError(
                f"Channel mismatch: expected {self.mean_.shape[0]}, got {matrix.shape[1]}"
            )

        abs_z = np.abs((matrix - self.mean_) / self.std_)
        per_channel_max = np.max(abs_z, axis=0)
        return {
            "max_abs_z": float(np.max(abs_z)),
            "mean_abs_z": float(np.mean(abs_z)),
            "per_channel_max_z": [float(v) for v in per_channel_max],
        }
