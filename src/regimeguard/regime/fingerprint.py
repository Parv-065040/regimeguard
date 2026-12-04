"""Operating-regime fingerprinting and nearest-centroid matching.

Purpose:
    Represent each known normal operating state (e.g., 0 hp vs 2 hp load) as a
    compact spectral/energy centroid and classify new windows as matching a known
    regime or representing an unseen operating state.

Inputs:
    1D signal windows (`np.ndarray`) and sampling rate in Hz.

Outputs:
    `RegimeMatch(regime_name, distance, is_known, feature_vector)`.

Usage:
    >>> import numpy as np
    >>> from regimeguard.regime.fingerprint import RegimeFingerprinter
    >>> fp = RegimeFingerprinter().fit({"idle": [np.sin(np.arange(512))]}, 1000.0)
    >>> fp.match(np.sin(np.arange(512)), 1000.0).regime_name
    'idle'
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

import numpy as np

from regimeguard.signal.fft_features import DEFAULT_FFT_BANDS, compute_fft_features


@dataclass(frozen=True)
class RegimeMatch:
    """Nearest-centroid regime lookup result for one signal window."""

    regime_name: str | None
    distance: float
    is_known: bool
    feature_vector: np.ndarray


class RegimeFingerprinter:
    """Learns normalized centroids per normal operating state."""

    def __init__(
        self,
        distance_threshold: float = 2.5,
        bands: dict[str, tuple[float, float]] | None = None,
    ) -> None:
        if distance_threshold <= 0:
            raise ValueError(f"distance_threshold must be positive, got {distance_threshold}")
        self.distance_threshold = float(distance_threshold)
        self.bands = bands if bands is not None else dict(DEFAULT_FFT_BANDS)
        self.centroids_: dict[str, np.ndarray] = {}
        self.mean_: np.ndarray | None = None
        self.scale_: np.ndarray | None = None

    def extract_features(self, window_1d: np.ndarray, sampling_rate_hz: float) -> np.ndarray:
        """Compute `[rms, spectral_centroid, dominant_freq, band_energies...]` vector."""
        fft_res = compute_fft_features(
            window_1d,
            sampling_rate_hz=sampling_rate_hz,
            top_k=3,
            bands=self.bands,
        )
        band_vals = [float(fft_res["band_energies"][name]) for name in self.bands]
        return np.array(
            [
                float(fft_res["rms"]),
                float(fft_res["spectral_centroid"]),
                float(fft_res["dominant_freq"]),
                *band_vals,
            ],
            dtype=np.float64,
        )

    def fit(
        self,
        labeled_windows: dict[str, list[np.ndarray]],
        sampling_rate_hz: float,
    ) -> RegimeFingerprinter:
        """Learn global feature scaling and one centroid per known normal regime."""
        if not labeled_windows:
            raise ValueError("labeled_windows must contain at least one regime")

        per_regime_vecs: dict[str, np.ndarray] = {}
        all_vecs: list[np.ndarray] = []
        for regime, windows in labeled_windows.items():
            if not windows:
                raise ValueError(f"Regime '{regime}' has no windows")
            vecs = np.vstack([self.extract_features(w, sampling_rate_hz) for w in windows])
            per_regime_vecs[regime] = vecs
            all_vecs.append(vecs)

        stacked = np.vstack(all_vecs)
        self.mean_ = np.mean(stacked, axis=0)
        raw_std = np.std(stacked, axis=0)
        # Floor scale relative to feature magnitude so single-regime fits tolerate normal jitter.
        self.scale_ = np.maximum(raw_std, np.maximum(0.10 * np.abs(self.mean_), 1e-3))

        self.centroids_ = {
            regime: np.mean((vecs - self.mean_) / self.scale_, axis=0)
            for regime, vecs in per_regime_vecs.items()
        }
        return self

    def match(self, window_1d: np.ndarray, sampling_rate_hz: float) -> RegimeMatch:
        """Match a window against learned centroids within `distance_threshold`."""
        if self.mean_ is None or self.scale_ is None or not self.centroids_:
            raise RuntimeError("RegimeFingerprinter must be fitted before matching")

        raw_vec = self.extract_features(window_1d, sampling_rate_hz)
        norm_vec = (raw_vec - self.mean_) / self.scale_

        best_regime = ""
        best_dist = float("inf")
        for regime, centroid in self.centroids_.items():
            dist = float(np.linalg.norm(norm_vec - centroid))
            if dist < best_dist:
                best_dist = dist
                best_regime = regime

        is_known = best_dist <= self.distance_threshold
        return RegimeMatch(
            regime_name=best_regime if is_known else None,
            distance=best_dist,
            is_known=is_known,
            feature_vector=raw_vec,
        )

    def save(self, path: Path) -> None:
        """Persist fitted regime centroids and scalers to JSON."""
        if self.mean_ is None or self.scale_ is None:
            raise RuntimeError("Cannot save an unfitted RegimeFingerprinter")
        payload: dict[str, Any] = {
            "distance_threshold": self.distance_threshold,
            "bands": {k: list(v) for k, v in self.bands.items()},
            "mean": self.mean_.tolist(),
            "scale": self.scale_.tolist(),
            "centroids": {k: v.tolist() for k, v in self.centroids_.items()},
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> RegimeFingerprinter:
        """Restore a fitted `RegimeFingerprinter` from JSON."""
        data = json.loads(path.read_text(encoding="utf-8"))
        bands = {k: (float(v[0]), float(v[1])) for k, v in data["bands"].items()}
        obj = cls(distance_threshold=float(data["distance_threshold"]), bands=bands)
        obj.mean_ = np.asarray(data["mean"], dtype=np.float64)
        obj.scale_ = np.asarray(data["scale"], dtype=np.float64)
        obj.centroids_ = {k: np.asarray(v, dtype=np.float64) for k, v in data["centroids"].items()}
        return obj
