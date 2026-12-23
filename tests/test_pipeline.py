"""Integration tests for the end-to-end RegimeGuard pipeline and CLI."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

from regimeguard.cli import main as cli_main
from regimeguard.data.loaders import Recording
from regimeguard.pipeline import PipelineResult, load_config, run_pipeline


def _cwru_pair() -> tuple[Recording, Recording]:
    fs = 12000.0
    t = np.arange(4096, dtype=np.float64) / fs
    shaft = 1797.0 / 60.0
    normal = 0.15 * np.sin(2.0 * np.pi * shaft * t)
    outer_hz = 3.5848 * shaft
    carrier = np.sin(2.0 * np.pi * 2800.0 * t)
    faulty = normal + 0.4 * (1.0 + 0.9 * np.sin(2.0 * np.pi * outer_hz * t)) * carrier

    ref = Recording("ref_0hp", "cwru", fs, ["DE_time"], normal.reshape(-1, 1), np.zeros(len(t), dtype=int), "normal_0hp", 1797.0)
    target = Recording("fault_or", "cwru", fs, ["DE_time"], faulty.reshape(-1, 1), np.ones(len(t), dtype=int), "fault_or", 1797.0)
    return ref, target


def _skab_pair() -> tuple[Recording, Recording]:
    rng = np.random.default_rng(19)
    ref_sig = rng.normal(1.0, 0.05, size=(120, 8))
    tgt_sig = rng.normal(1.0, 0.05, size=(120, 8))
    tgt_sig[60:120, :3] += 0.9
    labels = np.zeros(120, dtype=int)
    labels[60:120] = 1
    cols = [f"s{i}" for i in range(8)]
    ref = Recording("skab_ref", "skab", 1.0, cols, ref_sig, np.zeros(120, dtype=int), "normal")
    target = Recording("skab_tgt", "skab", 1.0, cols, tgt_sig, labels, "valve1")
    return ref, target


def test_run_pipeline_offline_routes_cwru_fft_and_skab_zscore(tmp_path: Path) -> None:
    cfg = load_config(Path("config/default.yaml"))
    cfg["paths"]["runs_dir"] = str(tmp_path / "runs")

    cwru_ref, cwru_tgt = _cwru_pair()
    res_cwru = run_pipeline(cwru_tgt, [cwru_ref], cfg, llm_provider="none", decision_backend="heuristic", offline=True)
    assert isinstance(res_cwru, PipelineResult)
    assert res_cwru.method_selected == "fft"
    assert res_cwru.llm_call_count == 0
    assert any(w.decision.regime_status == "anomaly" for w in res_cwru.window_results)
    assert (res_cwru.run_dir / "actions.md").exists()
    assert (res_cwru.run_dir / "tickets.csv").exists()
    assert len(list(res_cwru.run_dir.glob("*.md"))) >= 5

    skab_ref, skab_tgt = _skab_pair()
    res_skab = run_pipeline(skab_tgt, [skab_ref], cfg, llm_provider="none", decision_backend="heuristic", offline=True)
    assert res_skab.method_selected == "zscore"
    assert any(w.decision.regime_status == "anomaly" for w in res_skab.window_results)


def test_cli_demo_offline_runs_cleanly(tmp_path: Path) -> None:
    out_json = tmp_path / "summary.json"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "regimeguard.cli",
            "--demo",
            "--offline",
            "--runs-dir",
            str(tmp_path / "runs"),
            "--output-json",
            str(out_json),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    summary = json.loads(out_json.read_text(encoding="utf-8"))
    assert summary["llm_call_count"] == 0
    assert summary["method_selected"] in {"fft", "zscore"}


def test_run_pipeline_logs_n8n_status_and_stage_timings(tmp_path: Path) -> None:
    cfg = load_config(Path("config/default.yaml"))
    cfg["paths"]["runs_dir"] = str(tmp_path / "runs")
    cfg.setdefault("actions", {})["n8n_webhook_url"] = "http://127.0.0.1:59999/webhook/regimeguard"
    cfg["actions"]["probe_timeout_seconds"] = 0.1

    cwru_ref, cwru_tgt = _cwru_pair()
    res = run_pipeline(cwru_tgt, [cwru_ref], cfg, llm_provider="none", decision_backend="heuristic")

    n8n_log = res.run_dir / "n8n_status.md"
    assert n8n_log.exists()
    text = n8n_log.read_text(encoding="utf-8").lower()
    assert "unreachable" in text or "skipped" in text

    timings = res.summary.get("stage_timings_ms")
    assert isinstance(timings, dict)
    for key in (
        "profile_and_strategy",
        "fit_baselines",
        "n8n_probe",
        "evidence",
        "decision",
        "diagnosis_and_plan",
        "dispatch",
    ):
        assert key in timings
        assert timings[key] >= 0.0


def test_pipeline_groups_consecutive_anomalies_into_incidents(tmp_path: Path) -> None:
    rng = np.random.default_rng(7)
    ref_sig = rng.normal(1.0, 0.05, size=(120, 8))
    # 600 samples with step=30, win=60 -> 19 windows.
    # Inject two separate anomaly bursts separated by normal windows.
    tgt_sig = np.tile(ref_sig, (5, 1))
    tgt_sig[120:240, :3] += 1.5  # burst 1
    tgt_sig[390:510, :3] += 1.5  # burst 2
    labels = np.zeros(600, dtype=int)
    labels[120:240] = 1
    labels[390:510] = 1
    cols = [f"s{i}" for i in range(8)]
    ref = Recording("skab_ref", "skab", 1.0, cols, ref_sig, np.zeros(120, dtype=int), "normal")
    tgt = Recording("skab_bursts", "skab", 1.0, cols, tgt_sig, labels, "valve1")

    cfg = load_config(Path("config/default.yaml"))
    cfg["paths"]["runs_dir"] = str(tmp_path / "runs")

    res = run_pipeline(tgt, [ref], cfg, llm_provider="none", decision_backend="heuristic", offline=True)

    assert res.summary["incident_count"] == 2
    incidents = res.summary["incidents"]
    assert len(incidents) == 2
    for inc in incidents:
        assert inc["window_count"] >= 2
        assert inc["end_window"] > inc["start_window"]
        assert inc["peak_severity"] > 0.0

    with (res.run_dir / "tickets.csv").open("r", encoding="utf-8", newline="") as fh:
        ticket_rows = list(csv.DictReader(fh))
    assert len(ticket_rows) == 2

    actions_md = (res.run_dir / "actions.md").read_text(encoding="utf-8")
    assert actions_md.count("## Incident ") == 2

    details_path = res.run_dir / "window_details.csv"
    assert details_path.exists()
    with details_path.open("r", encoding="utf-8", newline="") as fh:
        detail_rows = list(csv.DictReader(fh))
    assert len(detail_rows) == len(res.window_results)


def test_cli_skab_uses_initial_segment_baseline_and_threshold(tmp_path: Path) -> None:
    rng = np.random.default_rng(42)
    base = rng.normal(10.0, 0.05, size=(390, 4))
    anom = rng.normal(10.0, 0.05, size=(90, 4))
    anom[:, :2] += 2.0
    data = np.vstack([base, anom])
    labels = np.zeros(480, dtype=int)
    labels[390:] = 1

    csv_path = tmp_path / "skab_sample.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        fh.write("datetime;s0;s1;s2;s3;anomaly;changepoint\n")
        for i in range(480):
            vals = ";".join(f"{data[i, c]:.5f}" for c in range(4))
            fh.write(f"2020-01-01 00:00:{i:02d};{vals};{labels[i]};0\n")

    out_json = tmp_path / "skab_summary.json"
    rc = cli_main(
        [
            "--dataset",
            "skab",
            "--input",
            str(csv_path),
            "--offline",
            "--runs-dir",
            str(tmp_path / "runs"),
            "--output-json",
            str(out_json),
        ]
    )
    assert rc == 0
    summary = json.loads(out_json.read_text(encoding="utf-8"))
    # 480 - 300 baseline samples = 180 remaining samples -> 5 windows (60 win, 30 step)
    assert summary["total_windows"] == 5
    assert summary["counts"]["known_state"] >= 1
    assert summary["counts"]["anomaly"] >= 1


def test_cli_max_windows_limits_evaluated_windows(tmp_path: Path) -> None:
    out_json = tmp_path / "max_win_summary.json"
    rc = cli_main(
        [
            "--demo",
            "--offline",
            "--max-windows",
            "3",
            "--runs-dir",
            str(tmp_path / "runs"),
            "--output-json",
            str(out_json),
        ]
    )
    assert rc == 0
    summary = json.loads(out_json.read_text(encoding="utf-8"))
    assert summary["total_windows"] == 3
