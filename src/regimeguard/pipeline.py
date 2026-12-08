"""End-to-end RegimeGuard predictive-maintenance pipeline.

Purpose:
    Orchestrate signal windowing, regime fingerprinting, strategy selection,
    System One window classification, flagged-window diagnosis, action dispatch,
    and markdown audit logging in `runs/`.

Inputs:
    Target `Recording`, reference `Recording` list, and YAML config dictionary.

Outputs:
    `PipelineResult` containing per-window decisions, `run_dir`, and `llm_call_count`.

Usage:
    >>> from pathlib import Path
    >>> from regimeguard.pipeline import load_config
    >>> cfg = load_config(Path("config/default.yaml"))
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import time
from typing import Any

import numpy as np
import yaml

from regimeguard.actions.local_dispatcher import LocalDispatcher
from regimeguard.actions.n8n_client import N8nClient
from regimeguard.agents.crew import RegimeGuardCrew
from regimeguard.data.loaders import Recording
from regimeguard.decision.base import DecisionResult, WindowEvidence, create_decision_engine
from regimeguard.regime.fingerprint import RegimeFingerprinter
from regimeguard.runlog import RunLogger
from regimeguard.signal.envelope import compute_envelope_features
from regimeguard.signal.fft_features import compute_fft_features
from regimeguard.signal.windows import WindowSlice, make_windows
from regimeguard.signal.zscore import ZScoreDetector


@dataclass
class WindowDecisionRecord:
    """Combined evidence, System One decision, and optional diagnosis/action for one window."""

    window_index: int
    start_sample: int
    end_sample: int
    evidence: WindowEvidence
    decision: DecisionResult
    diagnosis: dict[str, Any] | None = None
    action: dict[str, Any] | None = None


@dataclass
class PipelineResult:
    """Complete output of running RegimeGuard on one `Recording`."""

    recording_id: str
    dataset: str
    method_selected: str
    decision_backend: str
    llm_provider: str
    llm_call_count: int
    run_dir: Path
    window_results: list[WindowDecisionRecord]
    summary: dict[str, Any]


def load_config(path: Path | str = Path("config/default.yaml")) -> dict[str, Any]:
    """Load YAML configuration from disk."""
    with Path(path).open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return data if isinstance(data, dict) else {}


def _window_params(recording: Recording, config: dict[str, Any]) -> tuple[int, int]:
    """Resolve `(window_size, step_size)` appropriate for CWRU vs SKAB rates."""
    sig_cfg = config.get("signal", {})
    if recording.sampling_rate_hz >= 500.0:
        return int(sig_cfg.get("cwru_window_size", 2048)), int(sig_cfg.get("cwru_step_size", 2048))
    return int(sig_cfg.get("skab_window_size", 60)), int(sig_cfg.get("skab_step_size", 30))


def _fit_baselines(
    reference_recordings: list[Recording],
    target: Recording,
    window_size: int,
    step_size: int,
    config: dict[str, Any],
) -> tuple[ZScoreDetector, dict[str, ZScoreDetector], RegimeFingerprinter]:
    """Fit global z-score, per-regime z-scores, and regime centroids on normal references."""
    refs = reference_recordings if reference_recordings else [target]
    global_z = ZScoreDetector().fit(np.vstack([r.signals for r in refs]))
    per_regime_z: dict[str, ZScoreDetector] = {}
    labeled_windows: dict[str, list[np.ndarray]] = {}

    for idx, ref in enumerate(refs):
        regime_name = ref.regime_label or f"regime_{idx}"
        per_regime_z[regime_name] = ZScoreDetector().fit(ref.signals)
        slices = make_windows(ref.signals, window_size=window_size, step_size=step_size, pad_short=True)
        labeled_windows.setdefault(regime_name, []).extend(s.data[:, 0] for s in slices)

    reg_cfg = config.get("regime", {})
    bands = {k: (float(v[0]), float(v[1])) for k, v in config.get("signal", {}).get("fft_bands", {}).items()} or None
    fp = RegimeFingerprinter(
        distance_threshold=float(reg_cfg.get("distance_threshold", 2.5)),
        bands=bands,
    ).fit(labeled_windows, sampling_rate_hz=target.sampling_rate_hz)
    return global_z, per_regime_z, fp


def _build_window_evidence(
    win: WindowSlice,
    recording: Recording,
    method: str,
    global_z: ZScoreDetector,
    per_regime_z: dict[str, ZScoreDetector],
    fp: RegimeFingerprinter,
    config: dict[str, Any],
) -> WindowEvidence:
    """Compute signal features and regime match for one window."""
    sig_cfg = config.get("signal", {})
    regime_match = fp.match(win.data[:, 0], sampling_rate_hz=recording.sampling_rate_hz)
    z_det = per_regime_z.get(regime_match.regime_name or "", global_z)
    z_scores = z_det.score_window(win.data)

    defect_ratio = 0.0
    stats: dict[str, Any] = {"z_max": z_scores["max_abs_z"]}
    if method == "fft":
        fft_res = compute_fft_features(win.data[:, 0], recording.sampling_rate_hz, top_k=3)
        bp = tuple(sig_cfg.get("envelope_bandpass_hz", [500.0, 5000.0]))
        tol = float(sig_cfg.get("envelope_tolerance_hz", 5.0))
        env = compute_envelope_features(win.data[:, 0], recording.sampling_rate_hz, recording.rpm, bp, tol)
        defect_ratio = float(env["defect_energy_ratio"])
        top_defect = max(env["defect_energies"], key=env["defect_energies"].get)
        stats.update({"dominant_freq": round(fft_res["dominant_freq"], 2), "rms": round(fft_res["rms"], 4), "top_defect": top_defect})

    return WindowEvidence(
        window_index=win.index,
        start_sample=win.start_sample,
        end_sample=win.end_sample,
        zscore_max=float(z_scores["max_abs_z"]),
        zscore_mean=float(z_scores["mean_abs_z"]),
        defect_energy_ratio=defect_ratio,
        regime_match=regime_match,
        method_used=method,
        signal_stats=stats,
    )


def _is_flagged(record: WindowDecisionRecord) -> bool:
    return record.decision.regime_status != "known_state" or record.decision.needs_human_review


def group_incidents(records: list[WindowDecisionRecord], recording_id: str) -> list[dict[str, Any]]:
    """Group consecutive flagged windows into incident summaries."""
    groups: list[list[WindowDecisionRecord]] = []
    for rec in records:
        if not _is_flagged(rec):
            continue
        if groups and rec.window_index == groups[-1][-1].window_index + 1:
            groups[-1].append(rec)
        else:
            groups.append([rec])

    incidents: list[dict[str, Any]] = []
    for idx, grp in enumerate(groups, start=1):
        peak = max(
            grp,
            key=lambda r: (r.decision.severity, 1 if r.decision.regime_status == "anomaly" else 0),
        )
        diag_summary = (peak.diagnosis or {}).get("summary", peak.decision.rationale)
        rec_action = (peak.action or {}).get("action", "auto_log")
        incidents.append(
            {
                "incident_id": idx,
                "recording_id": recording_id,
                "start_window": grp[0].window_index,
                "end_window": grp[-1].window_index,
                "window_count": len(grp),
                "peak_severity": round(float(peak.decision.severity), 4),
                "regime_status": peak.decision.regime_status,
                "confidence": round(float(peak.decision.confidence), 4),
                "needs_human_review": any(r.decision.needs_human_review for r in grp),
                "diagnosis": diag_summary,
                "recommended_action": rec_action,
            }
        )
    return incidents


def _write_window_details(run_dir: Path, records: list[WindowDecisionRecord]) -> Path:
    """Write per-window evidence and decision details to `window_details.csv`."""
    out_path = run_dir / "window_details.csv"
    fields = [
        "window_index",
        "start_sample",
        "end_sample",
        "regime_status",
        "severity",
        "confidence",
        "needs_human_review",
        "zscore_max",
        "zscore_mean",
        "defect_energy_ratio",
        "regime_name",
        "regime_distance",
        "method_used",
        "rationale",
        "diagnosis",
        "recommended_action",
    ]
    with out_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for r in records:
            writer.writerow(
                {
                    "window_index": r.window_index,
                    "start_sample": r.start_sample,
                    "end_sample": r.end_sample,
                    "regime_status": r.decision.regime_status,
                    "severity": round(float(r.decision.severity), 4),
                    "confidence": round(float(r.decision.confidence), 4),
                    "needs_human_review": r.decision.needs_human_review,
                    "zscore_max": round(float(r.evidence.zscore_max), 4),
                    "zscore_mean": round(float(r.evidence.zscore_mean), 4),
                    "defect_energy_ratio": round(float(r.evidence.defect_energy_ratio), 4),
                    "regime_name": r.evidence.regime_match.regime_name,
                    "regime_distance": round(float(r.evidence.regime_match.distance), 4),
                    "method_used": r.evidence.method_used,
                    "rationale": r.decision.rationale,
                    "diagnosis": (r.diagnosis or {}).get("summary", ""),
                    "recommended_action": (r.action or {}).get("action", ""),
                }
            )
    return out_path


def _dispatch_incident(dispatcher: N8nClient, incident: dict[str, Any]) -> None:
    """Build standardized incident action payload and send to n8n/local fallback."""
    payload = {
        **incident,
        "window_index": incident["start_window"],
        "severity": incident["peak_severity"],
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    dispatcher.dispatch(payload)


def _dispatch_action(
    dispatcher: N8nClient,
    recording: Recording,
    evidence: WindowEvidence,
    decision: DecisionResult,
    diagnosis: dict[str, Any],
    action: dict[str, Any],
) -> None:
    """Build standardized action payload and send to n8n/local fallback."""
    payload = {
        "recording_id": recording.recording_id,
        "window_index": evidence.window_index,
        "regime_status": decision.regime_status,
        "severity": decision.severity,
        "confidence": decision.confidence,
        "needs_human_review": decision.needs_human_review,
        "diagnosis": diagnosis.get("summary", decision.rationale),
        "recommended_action": action["action"],
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    dispatcher.dispatch(payload)


def run_pipeline(
    recording: Recording,
    reference_recordings: list[Recording],
    config: dict[str, Any],
    llm_provider: str | None = None,
    decision_backend: str | None = None,
    offline: bool = False,
    max_windows: int | None = None,
) -> PipelineResult:
    """Execute the full four-layer RegimeGuard pipeline on one `Recording`."""
    t0 = time.perf_counter()
    runs_dir = Path(config.get("paths", {}).get("runs_dir", "runs"))
    run_logger = RunLogger(runs_root=runs_dir)

    agent_cfg = dict(config.get("agents", {}))
    agent_cfg["sampling_rate_high_threshold_hz"] = config.get("signal", {}).get("sampling_rate_high_threshold_hz", 500.0)
    crew = RegimeGuardCrew(llm_provider="none" if offline else llm_provider, run_logger=run_logger, config=agent_cfg)

    t_stage = time.perf_counter()
    profile = crew.profile_recording(recording)
    method = crew.select_strategy(profile)["method"]
    profile_and_strategy_ms = (time.perf_counter() - t_stage) * 1000.0

    t_stage = time.perf_counter()
    win_size, step_size = _window_params(recording, config)
    global_z, per_regime_z, fp = _fit_baselines(reference_recordings, recording, win_size, step_size, config)
    windows = make_windows(recording.signals, window_size=win_size, step_size=step_size, pad_short=True)
    if max_windows is not None and max_windows > 0:
        windows = windows[:max_windows]
    fit_baselines_ms = (time.perf_counter() - t_stage) * 1000.0

    dec_cfg = dict(config.get("decision", {}))
    dec_cfg["offline_mode"] = offline
    if recording.dataset == "skab" and "skab_zscore_anomaly_threshold" in dec_cfg:
        dec_cfg["zscore_anomaly_threshold"] = float(dec_cfg["skab_zscore_anomaly_threshold"])
    backend_name = decision_backend or str(dec_cfg.get("backend", "heuristic"))
    engine = create_decision_engine(backend_name, dec_cfg)

    act_cfg = config.get("actions", {})
    dispatcher = N8nClient(
        webhook_url=None if offline else act_cfg.get("n8n_webhook_url"),
        fallback=LocalDispatcher(run_logger.run_dir),
        timeout_seconds=float(act_cfg.get("timeout_seconds", 3.0)),
        enabled=not offline,
        probe_timeout_seconds=float(act_cfg.get("probe_timeout_seconds", 0.25)),
    )
    t_stage = time.perf_counter()
    n8n_reachable = dispatcher.check_reachability()
    n8n_probe_ms = (time.perf_counter() - t_stage) * 1000.0
    n8n_status_label = "reachable" if n8n_reachable else ("skipped (offline)" if offline else "unreachable (skipped)")
    (run_logger.run_dir / "n8n_status.md").write_text(
        "# n8n Reachability Status\n\n"
        f"- **Status:** {n8n_status_label}\n"
        f"- **Webhook URL:** `{dispatcher.webhook_url}`\n"
        f"- **Probe Time (ms):** {n8n_probe_ms:.2f}\n"
        f"- **Detail:** {dispatcher.last_probe_error or 'Connected successfully'}\n",
        encoding="utf-8",
    )

    records: list[WindowDecisionRecord] = []
    evidence_ms = 0.0
    decision_ms = 0.0
    diagnosis_and_plan_ms = 0.0
    dispatch_ms = 0.0
    for win in windows:
        t_stage = time.perf_counter()
        ev = _build_window_evidence(win, recording, method, global_z, per_regime_z, fp, config)
        evidence_ms += (time.perf_counter() - t_stage) * 1000.0

        t_stage = time.perf_counter()
        dec = engine.evaluate_window(ev)
        decision_ms += (time.perf_counter() - t_stage) * 1000.0

        diag: dict[str, Any] | None = None
        act: dict[str, Any] | None = None
        if dec.regime_status != "known_state" or dec.needs_human_review:
            t_stage = time.perf_counter()
            diag = crew.diagnose_flagged_window(ev, dec)
            act = crew.plan_action(dec, diag)
            diagnosis_and_plan_ms += (time.perf_counter() - t_stage) * 1000.0
        records.append(WindowDecisionRecord(win.index, win.start_sample, win.end_sample, ev, dec, diag, act))

    _write_window_details(run_logger.run_dir, records)
    incidents = group_incidents(records, recording.recording_id)

    t_stage = time.perf_counter()
    if incidents:
        for inc in incidents:
            _dispatch_incident(dispatcher, inc)
    elif records:
        first = records[0]
        _dispatch_action(dispatcher, recording, first.evidence, first.decision, {"summary": "All windows nominal."}, {"action": "auto_log"})
    dispatch_ms += (time.perf_counter() - t_stage) * 1000.0

    counts = {s: sum(1 for r in records if r.decision.regime_status == s) for s in ("known_state", "new_state", "anomaly")}
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    summary = {
        "recording_id": recording.recording_id,
        "dataset": recording.dataset,
        "method_selected": method,
        "decision_backend": records[0].decision.backend if records else backend_name,
        "llm_provider": crew.llm_config.provider,
        "llm_call_count": crew.llm_call_count,
        "total_windows": len(records),
        "counts": counts,
        "incident_count": len(incidents),
        "incidents": incidents,
        "n8n_reachable": n8n_reachable,
        "latency_ms_total": round(elapsed_ms, 2),
        "stage_timings_ms": {
            "profile_and_strategy": round(profile_and_strategy_ms, 2),
            "fit_baselines": round(fit_baselines_ms, 2),
            "n8n_probe": round(n8n_probe_ms, 2),
            "evidence": round(evidence_ms, 2),
            "decision": round(decision_ms, 2),
            "diagnosis_and_plan": round(diagnosis_and_plan_ms, 2),
            "dispatch": round(dispatch_ms, 2),
        },
        "run_dir": str(run_logger.run_dir),
    }
    crew.summarize_run(summary)
    summary["agent_telemetry"] = crew.get_telemetry()
    run_logger.write_metadata(summary)
    return PipelineResult(
        recording_id=recording.recording_id,
        dataset=recording.dataset,
        method_selected=method,
        decision_backend=summary["decision_backend"],
        llm_provider=crew.llm_config.provider,
        llm_call_count=crew.llm_call_count,
        run_dir=run_logger.run_dir,
        window_results=records,
        summary=summary,
    )
