"""Tests for the evaluation harness in `scripts/evaluate.py`."""

from __future__ import annotations

from pathlib import Path
import sys

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from regimeguard.data.loaders import generate_synthetic_fixture_suite
from regimeguard.pipeline import load_config


def test_run_evaluation_produces_metrics_csv_and_plots(tmp_path: Path) -> None:
    """Evaluation must output all 4 methods on both datasets with required metric columns."""
    from scripts.evaluate import run_evaluation

    data_dir = tmp_path / "data"
    results_dir = tmp_path / "results"
    generate_synthetic_fixture_suite(data_dir)
    config = load_config(ROOT / "config" / "default.yaml")

    df = run_evaluation(data_dir=data_dir, results_dir=results_dir, config=config)

    assert isinstance(df, pd.DataFrame)
    required_cols = {
        "dataset",
        "method",
        "precision",
        "recall",
        "f1",
        "roc_auc",
        "false_alarm_rate",
        "load_change_false_alarms",
        "cwru_inner_race_recall",
        "cwru_ball_recall",
        "cwru_outer_race_recall",
        "latency_ms_per_window",
        "llm_calls",
    }
    assert required_cols.issubset(set(df.columns))
    assert {"cwru", "cwru_regime_0_2hp", "skab", "skab_heldout"}.issubset(set(df["dataset"]))
    for prefix in ("0_", "A_", "B_", "C_", "D_"):
        assert any(m.startswith(prefix) for m in df["method"]), f"Missing method {prefix}"

    metrics_csv = results_dir / "metrics.csv"
    assert metrics_csv.exists()
    loaded = pd.read_csv(metrics_csv)
    assert len(loaded) == 20
    assert (results_dir / "f1_comparison.png").exists()
    assert (results_dir / "load_change_false_alarms.png").exists()


def test_prepare_cwru_regime_split_fits_0_to_2hp_and_scores_3hp_plus_faults(tmp_path: Path) -> None:
    """Task 5 split must fit on normal 0-2 hp and score unseen normal 3 hp + fault files."""
    from scripts.evaluate import _prepare_cwru_regime_split

    data_dir = tmp_path / "data"
    generate_synthetic_fixture_suite(data_dir)
    train, test, load_change_ids = _prepare_cwru_regime_split(data_dir / "cwru")

    train_ids = {r.recording_id for r in train}
    test_ids = {r.recording_id for r in test}
    assert train_ids == {"normal_0hp", "normal_1hp", "normal_2hp"}
    assert "normal_3hp" in test_ids
    assert "normal_3hp" in load_change_ids
    assert train_ids.isdisjoint(test_ids)
    assert any("fault" in rid for rid in test_ids)


def test_summarize_cwru_3hp_regime_status_counts_all_windows(tmp_path: Path) -> None:
    """Task 5 helper must report known_state, new_state, and anomaly counts for 3 hp."""
    from scripts.evaluate import summarize_cwru_3hp_regime_status

    data_dir = tmp_path / "data"
    generate_synthetic_fixture_suite(data_dir)
    config = load_config(ROOT / "config" / "default.yaml")

    counts = summarize_cwru_3hp_regime_status(data_dir / "cwru", config)
    assert set(counts.keys()) == {"known_state", "new_state", "anomaly", "total_windows"}
    assert counts["total_windows"] > 0
    assert counts["known_state"] + counts["new_state"] + counts["anomaly"] == counts["total_windows"]


def test_split_skab_even_odd_sorts_by_name_and_splits_disjointly(tmp_path: Path) -> None:
    """Task 6 split must sort SKAB files by name and put even indices in tune, odd in held-out."""
    import shutil
    from scripts.evaluate import _prepare_skab_split, _split_skab_even_odd

    data_dir = tmp_path / "data"
    generate_synthetic_fixture_suite(data_dir)
    src_csv = data_dir / "skab" / "valve1" / "1.csv"
    for name in ("2.csv", "3.csv", "4.csv"):
        shutil.copy2(src_csv, data_dir / "skab" / "valve1" / name)

    _, skab_test, _ = _prepare_skab_split(data_dir / "skab")
    tune_recs, heldout_recs = _split_skab_even_odd(skab_test)

    assert [r.recording_id for r in tune_recs] == ["valve1_1", "valve1_3"]
    assert [r.recording_id for r in heldout_recs] == ["valve1_2", "valve1_4"]


def test_select_skab_zscore_threshold_returns_positive_candidate(tmp_path: Path) -> None:
    """Task 6 threshold selector must pick a candidate threshold using only the tune split."""
    from scripts.evaluate import _prepare_skab_split, _select_skab_zscore_threshold, _split_skab_even_odd

    data_dir = tmp_path / "data"
    generate_synthetic_fixture_suite(data_dir)
    config = load_config(ROOT / "config" / "default.yaml")
    _, skab_test, _ = _prepare_skab_split(data_dir / "skab")
    tune_recs, _ = _split_skab_even_odd(skab_test)

    candidates = (2.0, 3.5, 5.0, 7.0)
    chosen = _select_skab_zscore_threshold(tune_recs, config, candidates=candidates)
    assert chosen in candidates
