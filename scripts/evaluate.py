"""Evaluation harness comparing RegimeGuard against baselines on CWRU and SKAB.

Purpose:
    Evaluate four detection strategies across CWRU bearing vibration and SKAB
    multi-sensor datasets:
      - A_zscore_only: regime-blind z-score threshold
      - B_fft_envelope_only: regime-blind Hilbert envelope defect ratio
      - C_strategist_routed: Strategist-selected method, regime-blind
      - D_strategist_regime_aware: Strategist + RegimeFingerprinter + DecisionEngine

Inputs:
    `data_dir` containing `cwru/` and `skab/` (falls back to synthetic fixtures
    only if neither dataset is present), `results_dir`, and `config` dict.

Outputs:
    `results/metrics.csv`, `results/f1_comparison.png`, and
    `results/load_change_false_alarms.png`.

Usage:
    python scripts/evaluate.py
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import tempfile
import time
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from regimeguard.agents.crew import RegimeGuardCrew
from regimeguard.data.loaders import (
    Recording,
    generate_synthetic_fixture_suite,
    load_dataset_directory,
)
from regimeguard.decision.base import WindowEvidence
from regimeguard.decision.heuristic_backend import HeuristicDecisionEngine
from regimeguard.pipeline import load_config
from regimeguard.regime.fingerprint import RegimeFingerprinter, RegimeMatch
from regimeguard.runlog import RunLogger
from regimeguard.signal.envelope import compute_envelope_features
from regimeguard.signal.windows import WindowSlice, make_windows
from regimeguard.signal.zscore import ZScoreDetector

METHODS = (
    "0_always_alarm",
    "A_zscore_only",
    "B_fft_envelope_only",
    "C_strategist_routed",
    "D_strategist_regime_aware",
)


def _window_params(recording: Recording, config: dict[str, Any]) -> tuple[int, int]:
    """Return `(window_size, step_size)` for high-rate CWRU or low-rate SKAB."""
    sig_cfg = config.get("signal", {})
    if recording.sampling_rate_hz >= 500.0:
        return int(sig_cfg.get("cwru_window_size", 2048)), int(sig_cfg.get("cwru_step_size", 2048))
    return int(sig_cfg.get("skab_window_size", 60)), int(sig_cfg.get("skab_step_size", 30))


def _compute_metrics(y_true: list[int], y_pred: list[int]) -> tuple[float, float, float, float]:
    """Compute `(precision, recall, f1, false_alarm_rate)` with zero-division guards."""
    tp = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 1 and yp == 1)
    fp = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 0 and yp == 1)
    fn = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 1 and yp == 0)
    tn = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 0 and yp == 0)

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    far = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    return round(precision, 4), round(recall, 4), round(f1, 4), round(far, 4)


def _prepare_cwru_split(cwru_dir: Path) -> tuple[list[Recording], list[Recording], set[str]]:
    """Fit on 0 hp normal; test on 1-3 hp normal (load changes) plus fault files."""
    recs = load_dataset_directory("cwru", cwru_dir)
    train = [r for r in recs if "normal_0hp" in r.recording_id.lower()]
    if not train:
        train = [r for r in recs if r.labels is not None and int(r.labels[0]) == 0][:1]
    train_ids = {r.recording_id for r in train}
    test = [r for r in recs if r.recording_id not in train_ids]
    load_change_ids = {r.recording_id for r in test if r.labels is not None and int(r.labels[0]) == 0}
    return train, test, load_change_ids


def _prepare_cwru_regime_split(cwru_dir: Path) -> tuple[list[Recording], list[Recording], set[str]]:
    """Fit on normal 0 hp, 1 hp, and 2 hp; score unseen normal 3 hp plus fault files."""
    recs = load_dataset_directory("cwru", cwru_dir)
    train = [
        r
        for r in recs
        if any(tag in r.recording_id.lower() for tag in ("normal_0hp", "normal_1hp", "normal_2hp"))
    ]
    if not train:
        train = [r for r in recs if r.labels is not None and int(r.labels[0]) == 0][:-1]
    train_ids = {r.recording_id for r in train}
    test = [r for r in recs if r.recording_id not in train_ids]
    load_change_ids = {r.recording_id for r in test if r.labels is not None and int(r.labels[0]) == 0}
    return train, test, load_change_ids


def _prepare_skab_split(skab_dir: Path) -> tuple[list[Recording], list[Recording], set[str]]:
    """Fit on `anomaly-free` recording; test on all labeled SKAB recordings."""
    recs = load_dataset_directory("skab", skab_dir)
    train = [r for r in recs if "anomaly-free" in r.recording_id.lower()]
    if not train:
        train = [r for r in recs if r.labels is not None and not np.any(r.labels > 0)][:1]
    train_ids = {r.recording_id for r in train}
    test = [r for r in recs if r.recording_id not in train_ids and r.labels is not None]
    return train, test, set()


def _split_skab_even_odd(skab_test: list[Recording]) -> tuple[list[Recording], list[Recording]]:
    """Sort SKAB test recordings by name and split into even-index (tune) and odd-index (held-out)."""
    ordered = sorted(skab_test, key=lambda r: r.recording_id)
    return ordered[0::2], ordered[1::2]


def _prepare_skab_recording(
    rec: Recording, global_z_det: ZScoreDetector, win_size: int, step_size: int
) -> tuple[Recording, ZScoreDetector, list[WindowSlice], list[int]]:
    """Fit per-file SKAB baseline on initial normal prefix and return remaining windows."""
    if rec.labels is not None:
        first_anom = int(np.argmax(rec.labels > 0)) if np.any(rec.labels > 0) else len(rec.labels)
        fit_end = min(300, first_anom)
        if fit_end >= 30 and (len(rec.signals) - fit_end) >= win_size:
            local_z = ZScoreDetector().fit(rec.signals[:fit_end])
            rem_rec = Recording(
                recording_id=rec.recording_id,
                dataset=rec.dataset,
                sampling_rate_hz=rec.sampling_rate_hz,
                channel_names=rec.channel_names,
                signals=rec.signals[fit_end:],
                labels=rec.labels[fit_end:],
                regime_label=rec.regime_label,
                rpm=rec.rpm,
                metadata=rec.metadata,
            )
            slices, labels = _extract_windows_and_labels(rem_rec, win_size, step_size)
            return rem_rec, local_z, slices, labels
    slices, labels = _extract_windows_and_labels(rec, win_size, step_size)
    return rec, global_z_det, slices, labels


def _select_skab_zscore_threshold(
    tune_recs: list[Recording],
    config: dict[str, Any],
    candidates: tuple[float, ...] | list[float] | None = None,
) -> float:
    """Select SKAB z-score threshold maximizing F1 on the tuning split only."""
    grid = tuple(candidates) if candidates is not None else (
        2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0, 5.5, 6.0, 6.5, 7.0, 8.0, 9.0, 10.0
    )
    win_size, step_size = _window_params(tune_recs[0], config)
    global_z_det = ZScoreDetector().fit(np.vstack([r.signals for r in tune_recs]))
    y_true: list[int] = []
    z_max_scores: list[float] = []
    for rec in tune_recs:
        _, z_det, slices, labels = _prepare_skab_recording(rec, global_z_det, win_size, step_size)
        for win, lbl in zip(slices, labels):
            y_true.append(lbl)
            z_max_scores.append(float(z_det.score_window(win.data)["max_abs_z"]))

    best_thresh = float(grid[0])
    best_f1 = -1.0
    for thresh in grid:
        y_pred = [1 if z >= thresh else 0 for z in z_max_scores]
        _, _, f1, _ = _compute_metrics(y_true, y_pred)
        if f1 > best_f1:
            best_f1 = f1
            best_thresh = float(thresh)
    return best_thresh


def _extract_windows_and_labels(
    rec: Recording, win_size: int, step_size: int
) -> tuple[list[WindowSlice], list[int]]:
    """Slice `rec` into windows and derive binary ground-truth per window."""
    slices = make_windows(rec.signals, window_size=win_size, step_size=step_size, pad_short=True)
    labels: list[int] = []
    for s in slices:
        if rec.labels is None:
            labels.append(0)
        else:
            win_lbl = rec.labels[s.start_sample : s.end_sample]
            labels.append(1 if len(win_lbl) > 0 and bool(np.any(win_lbl > 0)) else 0)
    return slices, labels


def _select_strategist_method(train_recs: list[Recording], config: dict[str, Any]) -> tuple[str, int]:
    """Run Profiler + Strategist once per dataset in offline mode."""
    with tempfile.TemporaryDirectory() as tmpdir:
        logger = RunLogger(runs_root=Path(tmpdir))
        agent_cfg = dict(config.get("agents", {}))
        agent_cfg["sampling_rate_high_threshold_hz"] = config.get("signal", {}).get(
            "sampling_rate_high_threshold_hz", 500.0
        )
        crew = RegimeGuardCrew(llm_provider="none", run_logger=logger, config=agent_cfg)
        profile = crew.profile_recording(train_recs[0])
        strategy = crew.select_strategy(profile)
        return str(strategy["method"]), int(crew.llm_call_count)


def _fit_regime_fp(
    train_recs: list[Recording], win_size: int, step_size: int, config: dict[str, Any]
) -> RegimeFingerprinter:
    """Fit `RegimeFingerprinter` on normal baseline windows."""
    labeled: dict[str, list[np.ndarray]] = {}
    for idx, rec in enumerate(train_recs):
        name = rec.regime_label or f"regime_{idx}"
        slices = make_windows(rec.signals, window_size=win_size, step_size=step_size, pad_short=True)
        labeled.setdefault(name, []).extend(s.data[:, 0] for s in slices)
    reg_cfg = config.get("regime", {})
    bands = {k: (float(v[0]), float(v[1])) for k, v in config.get("signal", {}).get("fft_bands", {}).items()} or None
    return RegimeFingerprinter(
        distance_threshold=float(reg_cfg.get("distance_threshold", 2.5)),
        bands=bands,
    ).fit(labeled, sampling_rate_hz=train_recs[0].sampling_rate_hz)


def _cwru_fault_type(recording_id: str) -> str | None:
    """Map a CWRU recording ID to `inner_race`, `ball`, `outer_race`, or `None`."""
    rid = recording_id.lower()
    if "ir007" in rid or "inner" in rid:
        return "inner_race"
    if "b007" in rid or "ball" in rid:
        return "ball"
    if "or007" in rid or "outer" in rid:
        return "outer_race"
    return None


def _evaluate_d_decision(
    routed_method: str,
    win: WindowSlice,
    rec: Recording,
    z_det: ZScoreDetector,
    fp: RegimeFingerprinter,
    engine: HeuristicDecisionEngine,
    config: dict[str, Any],
) -> tuple[str, float]:
    """Return `(regime_status, severity)` for one window under `D_strategist_regime_aware`."""
    sig_cfg = config.get("signal", {})
    z_res = z_det.score_window(win.data)
    z_max = float(z_res["max_abs_z"])
    z_mean = float(z_res["mean_abs_z"])

    defect_ratio = 0.0
    if routed_method == "fft":
        bp = tuple(sig_cfg.get("envelope_bandpass_hz", [500.0, 5000.0]))
        tol = float(sig_cfg.get("envelope_tolerance_hz", 5.0))
        env = compute_envelope_features(win.data[:, 0], rec.sampling_rate_hz, rec.rpm, bp, tol)
        defect_ratio = float(env["defect_energy_ratio"])

    regime_match: RegimeMatch = fp.match(win.data[:, 0], sampling_rate_hz=rec.sampling_rate_hz)
    evidence = WindowEvidence(
        window_index=win.index,
        start_sample=win.start_sample,
        end_sample=win.end_sample,
        zscore_max=z_max,
        zscore_mean=z_mean,
        defect_energy_ratio=defect_ratio,
        regime_match=regime_match,
        method_used=routed_method,
        signal_stats={},
    )
    decision = engine.evaluate_window(evidence)
    return decision.regime_status, float(decision.severity)


def _predict_window(
    method: str,
    routed_method: str,
    win: WindowSlice,
    rec: Recording,
    z_det: ZScoreDetector,
    fp: RegimeFingerprinter | None,
    engine: HeuristicDecisionEngine,
    config: dict[str, Any],
) -> tuple[int, float]:
    """Return `(binary_prediction, continuous_score)` for one window."""
    if method == "0_always_alarm":
        return 1, 1.0

    sig_cfg = config.get("signal", {})
    dec_cfg = config.get("decision", {})
    z_thresh = float(dec_cfg.get("zscore_anomaly_threshold", 3.5))
    defect_thresh = float(dec_cfg.get("defect_energy_anomaly_threshold", 0.20))

    active_mode = (
        "zscore" if method == "A_zscore_only"
        else "fft" if method == "B_fft_envelope_only"
        else routed_method
    )

    if method == "D_strategist_regime_aware":
        assert fp is not None
        status, severity = _evaluate_d_decision(active_mode, win, rec, z_det, fp, engine, config)
        return (1 if status == "anomaly" else 0), severity

    z_res = z_det.score_window(win.data)
    z_max = float(z_res["max_abs_z"])

    defect_ratio = 0.0
    if active_mode == "fft":
        bp = tuple(sig_cfg.get("envelope_bandpass_hz", [500.0, 5000.0]))
        tol = float(sig_cfg.get("envelope_tolerance_hz", 5.0))
        env = compute_envelope_features(win.data[:, 0], rec.sampling_rate_hz, rec.rpm, bp, tol)
        defect_ratio = float(env["defect_energy_ratio"])

    if method in ("A_zscore_only", "C_strategist_routed") and active_mode == "zscore":
        return (1 if z_max >= z_thresh else 0), z_max
    return (1 if defect_ratio >= defect_thresh else 0), defect_ratio


def _evaluate_dataset(
    dataset_name: str,
    train_recs: list[Recording],
    test_recs: list[Recording],
    load_change_ids: set[str],
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    """Evaluate all 4 methods on one dataset and return metric rows."""
    win_size, step_size = _window_params(train_recs[0], config)
    global_z_det = ZScoreDetector().fit(np.vstack([r.signals for r in train_recs]))
    fp = _fit_regime_fp(train_recs, win_size, step_size, config)

    eval_config = dict(config)
    dec_cfg = dict(config.get("decision", {}))
    if dataset_name == "skab" and "skab_zscore_anomaly_threshold" in dec_cfg:
        dec_cfg["zscore_anomaly_threshold"] = float(dec_cfg["skab_zscore_anomaly_threshold"])
    eval_config["decision"] = dec_cfg
    engine = HeuristicDecisionEngine(dec_cfg)
    routed_method, llm_calls = _select_strategist_method(train_recs, eval_config)

    prepared: list[tuple[Recording, ZScoreDetector, list[WindowSlice], list[int]]] = []
    for rec in test_recs:
        if dataset_name.startswith("skab"):
            prepared.append(_prepare_skab_recording(rec, global_z_det, win_size, step_size))
        else:
            slices, labels = _extract_windows_and_labels(rec, win_size, step_size)
            prepared.append((rec, global_z_det, slices, labels))

    rows: list[dict[str, Any]] = []
    for method in METHODS:
        y_true: list[int] = []
        y_pred: list[int] = []
        y_score: list[float] = []
        fault_tp = {"inner_race": 0, "ball": 0, "outer_race": 0}
        fault_total = {"inner_race": 0, "ball": 0, "outer_race": 0}
        load_change_fa = 0
        t0 = time.perf_counter()
        for rec, z_det, slices, labels in prepared:
            ftype = _cwru_fault_type(rec.recording_id) if dataset_name.startswith("cwru") else None
            for win, lbl in zip(slices, labels):
                pred, score = _predict_window(method, routed_method, win, rec, z_det, fp, engine, eval_config)
                y_true.append(lbl)
                y_pred.append(pred)
                y_score.append(score)
                if ftype is not None and lbl == 1:
                    fault_total[ftype] += 1
                    if pred == 1:
                        fault_tp[ftype] += 1
                if rec.recording_id in load_change_ids and pred == 1:
                    load_change_fa += 1
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        precision, recall, f1, far = _compute_metrics(y_true, y_pred)
        auc = round(float(roc_auc_score(y_true, y_score)), 4) if len(set(y_true)) > 1 else None
        rows.append({
            "dataset": dataset_name,
            "method": method,
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "roc_auc": auc,
            "false_alarm_rate": far,
            "load_change_false_alarms": load_change_fa,
            "cwru_inner_race_recall": (
                round(fault_tp["inner_race"] / fault_total["inner_race"], 4)
                if fault_total["inner_race"] > 0 else None
            ),
            "cwru_ball_recall": (
                round(fault_tp["ball"] / fault_total["ball"], 4)
                if fault_total["ball"] > 0 else None
            ),
            "cwru_outer_race_recall": (
                round(fault_tp["outer_race"] / fault_total["outer_race"], 4)
                if fault_total["outer_race"] > 0 else None
            ),
            "latency_ms_per_window": round(elapsed_ms / max(len(y_true), 1), 3),
            "llm_calls": llm_calls if method.startswith(("C_", "D_")) else 0,
        })
    return rows


def _save_plots(df: pd.DataFrame, results_dir: Path) -> None:
    """Save F1 comparison and CWRU load-change false-alarm bar charts."""
    fig, ax = plt.subplots(figsize=(8, 4.5))
    pivot = df.pivot(index="method", columns="dataset", values="f1").reindex(METHODS)
    pivot.plot(kind="bar", ax=ax, rot=15)
    ax.set_title("F1 Score by Method and Dataset")
    ax.set_ylabel("F1 Score")
    ax.set_ylim(0.0, 1.05)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(results_dir / "f1_comparison.png", dpi=150)
    plt.close(fig)

    cwru_df = df[df["dataset"] == "cwru"].set_index("method").reindex(METHODS)
    fig2, ax2 = plt.subplots(figsize=(7.5, 4.2))
    ax2.bar(cwru_df.index, cwru_df["load_change_false_alarms"], color=["#d9534f", "#f0ad4e", "#5bc0de", "#5cb85c"])
    ax2.set_title("CWRU Normal Load-Change False Alarms (1-3 hp)")
    ax2.set_ylabel("False Alarm Windows")
    ax2.tick_params(axis="x", rotation=15)
    ax2.grid(axis="y", alpha=0.3)
    fig2.tight_layout()
    fig2.savefig(results_dir / "load_change_false_alarms.png", dpi=150)
    plt.close(fig2)


def summarize_cwru_3hp_regime_status(cwru_dir: Path, config: dict[str, Any]) -> dict[str, int]:
    """Count `known_state`, `new_state`, and `anomaly` windows on normal 3 hp when fitted on 0-2 hp."""
    train, test, _ = _prepare_cwru_regime_split(cwru_dir)
    win_size, step_size = _window_params(train[0], config)
    z_det = ZScoreDetector().fit(np.vstack([r.signals for r in train]))
    fp = _fit_regime_fp(train, win_size, step_size, config)
    routed_method, _ = _select_strategist_method(train, config)
    engine = HeuristicDecisionEngine(config.get("decision", {}))

    target_recs = [r for r in test if "normal_3hp" in r.recording_id.lower()]
    if not target_recs:
        target_recs = [r for r in test if r.labels is not None and int(r.labels[0]) == 0]

    counts = {"known_state": 0, "new_state": 0, "anomaly": 0, "total_windows": 0}
    for rec in target_recs:
        slices, _ = _extract_windows_and_labels(rec, win_size, step_size)
        for win in slices:
            status, _ = _evaluate_d_decision(routed_method, win, rec, z_det, fp, engine, config)
            counts[status] += 1
            counts["total_windows"] += 1
    return counts


def run_evaluation(data_dir: Path, results_dir: Path, config: dict[str, Any]) -> pd.DataFrame:
    """Run full benchmark across CWRU and SKAB and save CSV + plots."""
    cwru_dir = data_dir / "cwru"
    skab_dir = data_dir / "skab"
    if not (cwru_dir.exists() and any(cwru_dir.rglob("*.mat"))) or not (
        skab_dir.exists() and any(skab_dir.rglob("*.csv"))
    ):
        generate_synthetic_fixture_suite(data_dir)

    cwru_train, cwru_test, cwru_lc = _prepare_cwru_split(cwru_dir)
    cwru_reg_train, cwru_reg_test, cwru_reg_lc = _prepare_cwru_regime_split(cwru_dir)
    skab_train, skab_test, skab_lc = _prepare_skab_split(skab_dir)

    rows = _evaluate_dataset("cwru", cwru_train, cwru_test, cwru_lc, config)
    rows.extend(_evaluate_dataset("cwru_regime_0_2hp", cwru_reg_train, cwru_reg_test, cwru_reg_lc, config))
    rows.extend(_evaluate_dataset("skab", skab_train, skab_test, skab_lc, config))

    tune_skab, heldout_skab = _split_skab_even_odd(skab_test)
    heldout_thresh = _select_skab_zscore_threshold(tune_skab, config)
    heldout_cfg = {
        **config,
        "decision": {**config.get("decision", {}), "skab_zscore_anomaly_threshold": heldout_thresh},
    }
    rows.extend(_evaluate_dataset("skab_heldout", skab_train, heldout_skab or tune_skab, skab_lc, heldout_cfg))
    df = pd.DataFrame(rows)

    results_dir.mkdir(parents=True, exist_ok=True)
    df.to_csv(results_dir / "metrics.csv", index=False)
    _save_plots(df, results_dir)
    return df


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate RegimeGuard on CWRU and SKAB")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--results-dir", type=Path, default=Path("results"))
    parser.add_argument("--config", type=Path, default=Path("config/default.yaml"))
    args = parser.parse_args()

    config = load_config(args.config)
    df = run_evaluation(args.data_dir, args.results_dir, config)
    print(df.to_string(index=False))
    status_3hp = summarize_cwru_3hp_regime_status(args.data_dir / "cwru", config)
    print(f"\nCWRU 3hp regime status (fitted 0-2hp): {status_3hp}")
    _, skab_test, _ = _prepare_skab_split(args.data_dir / "skab")
    tune_skab, heldout_skab = _split_skab_even_odd(skab_test)
    heldout_thresh = _select_skab_zscore_threshold(tune_skab, config)
    print(f"SKAB held-out threshold (tuned on {len(tune_skab)} even files, evaluated on {len(heldout_skab)} odd files): {heldout_thresh}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
