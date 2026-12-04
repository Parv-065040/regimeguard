"""Unified dataset loaders for CWRU vibration and SKAB multi-sensor recordings.

Purpose:
    Load CWRU `.mat` bearing vibration recordings and SKAB `;`-delimited CSV
    recordings into a shared `Recording` dataclass, plus generate deterministic
    synthetic fixtures for offline tests and demos.

Inputs:
    Paths to `.mat` files, `.csv` files, or dataset directories under `data/`.

Outputs:
    `Recording` objects with `signals` shaped `(n_samples, n_channels)`.

Usage:
    >>> from pathlib import Path
    >>> from regimeguard.data.loaders import load_skab_csv
    >>> # rec = load_skab_csv(Path("data/skab/valve1/0.csv"))
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.io import loadmat, savemat


@dataclass
class Recording:
    """Standardized representation of a sensor recording across datasets."""

    recording_id: str
    dataset: str
    sampling_rate_hz: float
    channel_names: list[str]
    signals: np.ndarray
    labels: np.ndarray | None = None
    regime_label: str | None = None
    rpm: float | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


def _find_mat_key(mat_dict: dict[str, Any], suffix: str) -> str | None:
    """Return the first MATLAB key ending with `suffix` (case-insensitive)."""
    target = suffix.lower()
    for key in mat_dict:
        if not key.startswith("__") and key.lower().endswith(target):
            return key
    return None


def _extract_cwru_rpm(mat_dict: dict[str, Any]) -> float | None:
    """Extract scalar shaft RPM from CWRU `.mat` dictionary if present."""
    rpm_key = _find_mat_key(mat_dict, "RPM")
    if rpm_key is None:
        return None
    raw = np.asarray(mat_dict[rpm_key], dtype=np.float64).reshape(-1)
    return float(raw[0]) if len(raw) > 0 else None


def load_cwru_mat(
    path: Path,
    regime_label: str | None = None,
    default_label: int = 0,
    sampling_rate_hz: float = 12000.0,
) -> Recording:
    """Load a CWRU `.mat` file containing `DE_time` (and optional `FE_time`, `RPM`)."""
    mat_dict = loadmat(path)
    de_key = _find_mat_key(mat_dict, "DE_time")
    if de_key is None:
        raise ValueError(f"Missing DE_time channel in CWRU file: {path}")

    channels: list[np.ndarray] = [np.asarray(mat_dict[de_key], dtype=np.float64).reshape(-1)]
    channel_names: list[str] = ["DE_time"]

    fe_key = _find_mat_key(mat_dict, "FE_time")
    if fe_key is not None:
        fe_arr = np.asarray(mat_dict[fe_key], dtype=np.float64).reshape(-1)
        min_len = min(len(channels[0]), len(fe_arr))
        channels = [channels[0][:min_len], fe_arr[:min_len]]
        channel_names.append("FE_time")

    signals = np.column_stack(channels)
    if signals.shape[0] == 0:
        raise ValueError(f"CWRU recording is empty: {path}")
    labels = np.full(signals.shape[0], int(default_label), dtype=np.int64)
    inferred_regime = regime_label or path.stem
    return Recording(
        recording_id=path.stem,
        dataset="cwru",
        sampling_rate_hz=float(sampling_rate_hz),
        channel_names=channel_names,
        signals=signals,
        labels=labels,
        regime_label=inferred_regime,
        rpm=_extract_cwru_rpm(mat_dict),
        metadata={"source_path": str(path)},
    )


def load_skab_csv(
    path: Path,
    regime_label: str | None = None,
    sampling_rate_hz: float = 1.0,
) -> Recording:
    """Load a SKAB `;`-delimited (or `,`-delimited) multi-sensor CSV recording."""
    df = pd.read_csv(path, sep=None, engine="python")
    ignored = {"datetime", "anomaly", "changepoint"}
    sensor_cols = [col for col in df.columns if col.lower() not in ignored]
    if not sensor_cols:
        raise ValueError(f"No sensor columns found in SKAB CSV: {path}")

    if df.empty:
        raise ValueError(f"SKAB CSV is empty: {path}")
    signals = df[sensor_cols].astype(np.float64).to_numpy()
    labels: np.ndarray | None = None
    anomaly_col = next((c for c in df.columns if c.lower() == "anomaly"), None)
    if anomaly_col is not None:
        labels = df[anomaly_col].fillna(0).astype(np.int64).to_numpy()

    inferred_regime = regime_label or path.parent.name
    return Recording(
        recording_id=f"{path.parent.name}_{path.stem}",
        dataset="skab",
        sampling_rate_hz=float(sampling_rate_hz),
        channel_names=sensor_cols,
        signals=signals,
        labels=labels,
        regime_label=inferred_regime,
        rpm=None,
        metadata={"source_path": str(path)},
    )


def _infer_cwru_meta(path: Path) -> tuple[str, int]:
    """Infer CWRU regime name and binary label from filename or immediate folder."""
    stem = path.stem.lower()
    parent = path.parent.name.lower()
    if "fault" in stem or "fault" in parent:
        return path.stem, 1
    is_normal = "normal" in stem or parent == "normal" or path.stem in {"97", "98", "99", "100"}
    return path.stem, 0 if is_normal else 1


def load_dataset_directory(dataset: str, root: Path) -> list[Recording]:
    """Load all `.mat` (CWRU) or `.csv` (SKAB) recordings recursively under `root`."""
    kind = dataset.lower()
    if kind == "cwru":
        files = sorted(root.rglob("*.mat"))
        recordings = []
        for mat_file in files:
            regime, label = _infer_cwru_meta(mat_file)
            recordings.append(load_cwru_mat(mat_file, regime_label=regime, default_label=label))
        return recordings
    if kind == "skab":
        # Keep anomaly-free baseline plus labeled fault runs; skip duplicate files in 'other' if named anomaly-free.
        files = sorted(
            p for p in root.rglob("*.csv")
            if not (p.parent.name == "other" and "anomaly-free" in p.name.lower())
        )
        return [load_skab_csv(csv_file) for csv_file in files]
    raise ValueError(f"Unsupported dataset kind: {dataset}")


def _write_synthetic_cwru(cwru_dir: Path, rng: np.random.Generator) -> list[Path]:
    """Create deterministic normal (0-3 hp) and outer/inner fault `.mat` files."""
    cwru_dir.mkdir(parents=True, exist_ok=True)
    fs = 12000.0
    n = 8192
    t = np.arange(n, dtype=np.float64) / fs
    specs = [
        ("normal_0hp.mat", 1797.0, 0.12, None, 0),
        ("normal_1hp.mat", 1772.0, 0.16, None, 0),
        ("normal_2hp.mat", 1750.0, 0.21, None, 0),
        ("normal_3hp.mat", 1730.0, 0.25, None, 0),
        ("fault_outer_0hp.mat", 1797.0, 0.20, 3.5848, 1),
        ("fault_inner_0hp.mat", 1797.0, 0.22, 5.4152, 1),
    ]
    paths: list[Path] = []
    for fname, rpm, amp, mult, _ in specs:
        shaft_hz = rpm / 60.0
        sig = amp * np.sin(2.0 * np.pi * shaft_hz * t) + 0.03 * rng.normal(size=n)
        if mult is not None:
            defect_hz = mult * shaft_hz
            carrier = np.sin(2.0 * np.pi * 2800.0 * t)
            sig = sig + 0.35 * (1.0 + 0.9 * np.sin(2.0 * np.pi * defect_hz * t)) * carrier
        out = cwru_dir / fname
        savemat(out, {"X_DE_time": sig.reshape(-1, 1), "X_FE_time": (0.7 * sig).reshape(-1, 1), "XRPM": np.array([[rpm]])})
        paths.append(out)
    return paths


def _write_synthetic_skab(skab_dir: Path, rng: np.random.Generator) -> list[Path]:
    """Create deterministic SKAB-format semicolon CSVs with labeled anomaly blocks."""
    valve_dir = skab_dir / "valve1"
    valve_dir.mkdir(parents=True, exist_ok=True)
    cols = [
        "Accelerometer1RMS", "Accelerometer2RMS", "Current", "Pressure",
        "Temperature", "Thermocouple", "Voltage", "Volume Flow RateRMS",
    ]
    paths: list[Path] = []
    for idx, n_rows in enumerate((300, 300)):
        data = rng.normal(loc=1.0, scale=0.05, size=(n_rows, len(cols)))
        labels = np.zeros(n_rows, dtype=int)
        if idx == 1:
            data[180:240, :4] += 0.6
            labels[180:240] = 1
        df = pd.DataFrame(data, columns=cols)
        df.insert(0, "datetime", pd.date_range("2020-02-08 13:30:00", periods=n_rows, freq="1s").astype(str))
        df["anomaly"] = labels
        df["changepoint"] = 0
        out = valve_dir / f"{idx}.csv"
        df.to_csv(out, sep=";", index=False)
        paths.append(out)
    return paths


def generate_synthetic_fixture_suite(output_dir: Path) -> dict[str, list[Path]]:
    """Generate small synthetic CWRU and SKAB fixtures for offline verification."""
    rng = np.random.default_rng(2026)
    return {
        "cwru": _write_synthetic_cwru(output_dir / "cwru", rng),
        "skab": _write_synthetic_skab(output_dir / "skab", rng),
    }
