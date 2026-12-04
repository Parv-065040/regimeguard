"""Unit tests for CWRU and SKAB data loaders and synthetic fixture helpers."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from scipy.io import savemat

from regimeguard.data.loaders import (
    Recording,
    generate_synthetic_fixture_suite,
    load_cwru_mat,
    load_dataset_directory,
    load_skab_csv,
)


def test_load_cwru_mat_extracts_channels_and_rpm(tmp_path: Path) -> None:
    mat_path = tmp_path / "97.mat"
    de = np.sin(np.linspace(0.0, 10.0, 2048)).reshape(-1, 1)
    fe = np.cos(np.linspace(0.0, 10.0, 2048)).reshape(-1, 1)
    savemat(mat_path, {"X097_DE_time": de, "X097_FE_time": fe, "X097RPM": np.array([[1797]])})

    rec = load_cwru_mat(mat_path, regime_label="normal_0hp", default_label=0)
    assert isinstance(rec, Recording)
    assert rec.dataset == "cwru"
    assert rec.sampling_rate_hz == 12000.0
    assert rec.signals.shape == (2048, 2)
    assert rec.channel_names == ["DE_time", "FE_time"]
    assert rec.rpm == 1797.0
    assert rec.regime_label == "normal_0hp"
    assert rec.labels is not None and np.all(rec.labels == 0)


def test_load_cwru_mat_missing_fe_and_rpm_still_loads(tmp_path: Path) -> None:
    mat_path = tmp_path / "105.mat"
    de = np.ones((512, 1), dtype=np.float64)
    savemat(mat_path, {"X105_DE_time": de})

    rec = load_cwru_mat(mat_path, default_label=1)
    assert rec.signals.shape == (512, 1)
    assert rec.channel_names == ["DE_time"]
    assert rec.rpm is None
    assert rec.labels is not None and np.all(rec.labels == 1)


def test_load_skab_csv_semicolon_and_labels(tmp_path: Path) -> None:
    csv_path = tmp_path / "1.csv"
    header = (
        "datetime;Accelerometer1RMS;Accelerometer2RMS;Current;Pressure;"
        "Temperature;Thermocouple;Voltage;Volume Flow RateRMS;anomaly;changepoint\n"
    )
    rows = [
        "2020-02-08 13:30:47;0.02;0.03;1.1;0.4;90.0;24.0;230.0;32.0;0.0;0.0\n",
        "2020-02-08 13:30:48;0.03;0.04;1.2;0.5;90.2;24.1;231.0;32.1;1.0;0.0\n",
        "2020-02-08 13:30:49;0.08;0.09;2.2;0.9;95.0;25.0;235.0;12.0;1.0;1.0\n",
    ]
    csv_path.write_text(header + "".join(rows), encoding="utf-8")

    rec = load_skab_csv(csv_path, regime_label="valve1")
    assert rec.dataset == "skab"
    assert rec.sampling_rate_hz == 1.0
    assert rec.signals.shape == (3, 8)
    assert len(rec.channel_names) == 8
    assert rec.labels is not None
    assert list(rec.labels) == [0, 1, 1]


def test_load_cwru_mat_missing_de_raises(tmp_path: Path) -> None:
    bad_mat = tmp_path / "bad.mat"
    savemat(bad_mat, {"unrelated": np.zeros((10, 1))})
    with pytest.raises(ValueError, match="DE_time"):
        load_cwru_mat(bad_mat)


def test_synthetic_fixture_suite_loads_via_directory_loader(tmp_path: Path) -> None:
    paths = generate_synthetic_fixture_suite(tmp_path)
    assert len(paths["cwru"]) >= 4
    assert len(paths["skab"]) >= 2

    cwru_recs = load_dataset_directory("cwru", tmp_path / "cwru")
    skab_recs = load_dataset_directory("skab", tmp_path / "skab")
    assert len(cwru_recs) == len(paths["cwru"])
    assert len(skab_recs) == len(paths["skab"])


def test_empty_cwru_or_skab_raises_and_parent_normal_folder_does_not_mislabel(tmp_path: Path) -> None:
    empty_mat = tmp_path / "empty.mat"
    savemat(empty_mat, {"X_DE_time": np.zeros((0, 1))})
    with pytest.raises(ValueError, match="empty"):
        load_cwru_mat(empty_mat)

    empty_csv = tmp_path / "empty.csv"
    empty_csv.write_text("datetime;Accelerometer1RMS;anomaly\n", encoding="utf-8")
    with pytest.raises(ValueError, match="empty"):
        load_skab_csv(empty_csv)

    nested_dir = tmp_path / "normal_vs_fault"
    nested_dir.mkdir()
    fault_mat = nested_dir / "105.mat"
    savemat(fault_mat, {"X105_DE_time": np.ones((64, 1))})
    recs = load_dataset_directory("cwru", nested_dir)
    assert int(recs[0].labels[0]) == 1

