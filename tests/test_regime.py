"""Unit tests for operating regime fingerprinting and matching."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from regimeguard.regime.fingerprint import RegimeFingerprinter, RegimeMatch


def _sine_window(freq_hz: float, amp: float, fs: float = 12000.0, n: int = 2048) -> np.ndarray:
    t = np.arange(n, dtype=np.float64) / fs
    return amp * np.sin(2.0 * np.pi * freq_hz * t)


def test_regime_fingerprinter_matches_known_and_rejects_unseen() -> None:
    rng = np.random.default_rng(7)
    labeled = {
        "load_0hp": [_sine_window(30.0, 0.20) + 0.01 * rng.normal(size=2048) for _ in range(4)],
        "load_2hp": [_sine_window(120.0, 0.45) + 0.01 * rng.normal(size=2048) for _ in range(4)],
    }
    fp = RegimeFingerprinter(distance_threshold=2.5).fit(labeled, sampling_rate_hz=12000.0)

    match_known = fp.match(_sine_window(120.0, 0.45) + 0.01 * rng.normal(size=2048), 12000.0)
    assert isinstance(match_known, RegimeMatch)
    assert match_known.is_known is True
    assert match_known.regime_name == "load_2hp"

    unseen = _sine_window(900.0, 1.5)
    match_unseen = fp.match(unseen, 12000.0)
    assert match_unseen.is_known is False
    assert match_unseen.regime_name is None
    assert match_unseen.distance > 2.5


def test_regime_fingerprinter_save_and_load_roundtrip(tmp_path: Path) -> None:
    labeled = {
        "idle": [_sine_window(25.0, 0.1) for _ in range(3)],
        "loaded": [_sine_window(60.0, 0.5) for _ in range(3)],
    }
    fp = RegimeFingerprinter(distance_threshold=2.5).fit(labeled, sampling_rate_hz=12000.0)
    model_path = tmp_path / "regimes.json"
    fp.save(model_path)

    loaded = RegimeFingerprinter.load(model_path)
    match = loaded.match(_sine_window(60.0, 0.5), 12000.0)
    assert match.is_known is True
    assert match.regime_name == "loaded"


def test_regime_fingerprinter_raises_if_unfitted() -> None:
    fp = RegimeFingerprinter()
    with pytest.raises(RuntimeError, match="fitted"):
        fp.match(np.zeros(256), 1000.0)


def test_regime_fingerprinter_constant_windows_no_nan() -> None:
    fp = RegimeFingerprinter().fit({"flat": [np.full(512, 3.0) for _ in range(3)]}, 1000.0)
    match = fp.match(np.full(512, 3.0), 1000.0)
    assert np.isfinite(match.distance)
    assert match.is_known is True

