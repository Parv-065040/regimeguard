"""Unit tests for RegimeGuard dashboard helper functions (TDD)."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

DASHBOARD_DIR = Path(__file__).resolve().parent.parent
if str(DASHBOARD_DIR) not in sys.path:
    sys.path.insert(0, str(DASHBOARD_DIR))


def test_summarize_metrics_kpis_generic() -> None:
    """KPI summary works generically on any dataset/method names and optional columns."""
    from lib.data import summarize_metrics_kpis

    df = pd.DataFrame(
        [
            {
                "dataset": "ds_alpha",
                "method": "0_always_alarm",
                "precision": 0.2,
                "recall": 1.0,
                "f1": 0.333,
                "roc_auc": 0.5,
                "false_alarm_rate": 1.0,
                "load_change_false_alarms": 100,
                "ds_inner_recall": 1.0,
            },
            {
                "dataset": "ds_alpha",
                "method": "A_zscore_only",
                "precision": 0.6,
                "recall": 1.0,
                "f1": 0.75,
                "roc_auc": 0.9,
                "false_alarm_rate": 0.2,
                "load_change_false_alarms": 20,
                "ds_inner_recall": 1.0,
            },
            {
                "dataset": "ds_alpha",
                "method": "D_strategist_regime_aware",
                "precision": 1.0,
                "recall": 0.8,
                "f1": 0.8889,
                "roc_auc": 0.95,
                "false_alarm_rate": 0.0,
                "load_change_false_alarms": 0,
                "ds_inner_recall": 0.8,
            },
        ]
    )

    kpis = summarize_metrics_kpis(df)
    assert kpis["datasets"] == ["ds_alpha"]
    assert kpis["has_roc_auc"] is True
    assert kpis["fault_recall_cols"] == ["ds_inner_recall"]
    assert kpis["best_per_dataset"]["ds_alpha"]["method"] == "D_strategist_regime_aware"
    assert abs(kpis["best_per_dataset"]["ds_alpha"]["f1"] - 0.8889) < 1e-6
    assert abs(kpis["baseline_always_alarm"]["ds_alpha"] - 0.333) < 1e-6
    assert kpis["zscore_load_change_fa"] == 20
    assert kpis["regime_aware_load_change_fa"] == 0


def test_load_bundled_samples_and_analyze_synthetic() -> None:
    """Bundled samples load cleanly and analysis produces valid window metrics."""
    from lib.analysis import analyze_recording, compute_window_spectrum
    from lib.data import ensure_src_on_path, list_bundled_samples, load_sample_recording

    ensure_src_on_path()
    from regimeguard.data.loaders import Recording

    samples = list_bundled_samples()
    assert len(samples) >= 9
    rec0 = load_sample_recording(samples[0]["id"])
    assert rec0.signals.ndim == 2
    assert rec0.signals.shape[0] > 0

    # Synthetic sine wave test (deterministic, no invented repo numbers)
    fs = 12000.0
    t = np.arange(4096) / fs
    sig = np.sin(2 * np.pi * 120.0 * t)[:, None]
    synth_ref = Recording(
        recording_id="synth_ref",
        dataset="cwru",
        sampling_rate_hz=fs,
        channel_names=["DE_time"],
        signals=sig,
        labels=np.zeros(len(sig), dtype=np.int64),
        regime_label="ref",
        rpm=1797.0,
    )
    res = analyze_recording(
        recording=synth_ref,
        reference_recordings=[synth_ref],
        window_size=2048,
        step_size=2048,
        zscore_threshold=3.5,
        defect_threshold=0.20,
        method_override="auto",
    )
    assert res["method_used"] == "fft"
    assert len(res["windows_df"]) == 2
    assert set(["window_index", "regime_status", "zscore_max", "defect_energy_ratio"]).issubset(
        res["windows_df"].columns
    )

    spec = compute_window_spectrum(sig[:2048, 0], sampling_rate_hz=fs, rpm=1797.0)
    assert len(spec["freqs"]) > 0
    assert len(spec["env_freqs"]) > 0
    assert spec["spec_power"].ndim == 2


def test_threshold_what_if_and_pca_and_ticket_loader() -> None:
    """Threshold what-if, PCA projection, and per-incident ticket loader work cleanly."""
    from lib.analysis import compute_regime_pca, compute_threshold_what_if
    from lib.data import get_repo_root, load_cwru_reference_recordings, load_tickets_df

    scores = np.array([0.05, 0.10, 0.35, 0.50], dtype=np.float64)
    labels = np.array([0, 0, 1, 1], dtype=np.int64)
    wi = compute_threshold_what_if(scores, labels, threshold=0.20)
    assert wi["tp"] == 2 and wi["fp"] == 0 and wi["tn"] == 2 and wi["fn"] == 0
    assert wi["f1"] == 1.0

    refs = load_cwru_reference_recordings()
    pca_out = compute_regime_pca(refs[:2], refs[:2], window_size=2048)
    assert {"pc1", "pc2", "pc3", "verdict"}.issubset(pca_out["windows"].columns)
    assert len(pca_out["centroids"]) >= 1

    sample_dir = get_repo_root() / "docs" / "sample_run_incident_outer_race"
    tdf = load_tickets_df(sample_dir)
    assert not tdf.empty
    assert "severity" in tdf.columns
    assert "approval_status" in tdf.columns
