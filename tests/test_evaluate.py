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
    assert set(df["dataset"]) == {"cwru", "skab"}
    for prefix in ("0_", "A_", "B_", "C_", "D_"):
        assert any(m.startswith(prefix) for m in df["method"]), f"Missing method {prefix}"

    metrics_csv = results_dir / "metrics.csv"
    assert metrics_csv.exists()
    loaded = pd.read_csv(metrics_csv)
    assert len(loaded) == 10
    assert (results_dir / "f1_comparison.png").exists()
    assert (results_dir / "load_change_false_alarms.png").exists()
