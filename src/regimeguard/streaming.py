"""Real-time streaming RegimeGuard pipeline runner for live machine monitoring.

Purpose:
    Consume windows from `MachineSimulator`, execute the real signal-processing,
    regime-fingerprinting, System-One/Jev decision, event-triggered CrewAI agent,
    n8n/local action dispatch, and audit-logging layers without duplicating
    background threads or triggering uncontrolled LLM calls.

Inputs:
    `SimulatorConfig` and `StreamingConfig` (Offline Demo vs Live AI, LLM provider,
    System-One/Jev decision backend, thresholds, and n8n webhook settings).

Outputs:
    Thread-safe `snapshot()` dictionaries for Streamlit UI plus timestamped
    markdown (`NN_<agent>.md`, `report.md`, `actions.md`), CSV (`tickets.csv`),
    and JSON/JSONL (`run_metadata.json`, `events.jsonl`, `notifications.jsonl`)
    artifacts under `runs/YYYY-MM-DD_HH-MM-SS/`.

Usage:
    >>> from regimeguard.streaming import StreamingSession
    >>> sess = StreamingSession()
    >>> sess.simulator.start()
    >>> row = sess.tick()
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
import threading
import time
from typing import Any

import numpy as np
import pandas as pd

from regimeguard.actions.local_dispatcher import LocalDispatcher
from regimeguard.actions.n8n_client import N8nClient
from regimeguard.agents.crew import RegimeGuardCrew
from regimeguard.data.loaders import Recording
from regimeguard.decision.base import WindowEvidence, create_decision_engine
from regimeguard.regime.fingerprint import RegimeFingerprinter
from regimeguard.runlog import RunLogger
from regimeguard.signal.envelope import compute_envelope_features
from regimeguard.signal.fft_features import compute_fft_features
from regimeguard.signal.windows import make_windows
from regimeguard.signal.zscore import ZScoreDetector
from regimeguard.simulator import MachineSimulator, SimulatedWindow, SimulatorConfig


@dataclass
class StreamingConfig:
    """Configuration for a `StreamingSession`."""

    offline: bool = True
    llm_provider: str = "none"
    llm_model: str | None = None
    decision_backend: str = "heuristic"
    enable_n8n: bool = False
    n8n_webhook_url: str | None = None
    max_llm_calls: int = 8
    zscore_threshold: float = 3.5
    skab_zscore_threshold: float = 5.0
    defect_threshold: float = 0.20
    distance_threshold: float = 2.5
    runs_dir: Path = Path("runs")
    tick_interval_seconds: float = 0.6


class StreamingSession:
    """Thread-safe orchestrator connecting `MachineSimulator` to the full RegimeGuard pipeline."""

    def __init__(
        self,
        sim_config: SimulatorConfig | None = None,
        stream_config: StreamingConfig | None = None,
    ) -> None:
        self.sim_config = sim_config or SimulatorConfig()
        self.stream_config = stream_config or StreamingConfig()
        self.simulator = MachineSimulator(self.sim_config)
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._init_run_components()

    def _init_run_components(self) -> None:
        """Initialize fresh run directory, baselines, crew, and dispatcher."""
        self.run_logger = RunLogger(runs_root=self.stream_config.runs_dir)
        self.run_id = self.run_logger.run_dir.name
        self.window_records: deque[dict[str, Any]] = deque(maxlen=500)
        self.incidents: list[dict[str, Any]] = []
        self.notifications: deque[dict[str, Any]] = deque(maxlen=200)
        self.errors: list[str] = []
        self._dispatched_incident_keys: set[str] = set()
        self._last_status: str | None = None
        self._last_backend_used: str = "heuristic" if self.stream_config.offline else self.stream_config.decision_backend
        self._reporter_written: bool = False
        self._method_selected: str | None = None
        self._profile: dict[str, Any] | None = None

        refs = self.simulator.get_reference_recordings()
        self._refs = refs
        self._global_z = ZScoreDetector().fit(np.vstack([r.signals for r in refs]))
        self._per_regime_z: dict[str, ZScoreDetector] = {}
        labeled_windows: dict[str, list[np.ndarray]] = {}
        win_sz = 60 if self.sim_config.scenario == "skab_replay" else self.sim_config.window_size
        for idx, ref in enumerate(refs):
            rname = ref.regime_label or f"regime_{idx}"
            self._per_regime_z[rname] = ZScoreDetector().fit(ref.signals)
            slices = make_windows(ref.signals, window_size=win_sz, step_size=win_sz, pad_short=True)
            labeled_windows.setdefault(rname, []).extend(s.data[:, 0] for s in slices)

        ref_fs = refs[0].sampling_rate_hz if refs else self.sim_config.sampling_rate_hz
        self._fp = RegimeFingerprinter(distance_threshold=self.stream_config.distance_threshold).fit(
            labeled_windows, sampling_rate_hz=ref_fs
        )

        z_thresh = (
            self.stream_config.skab_zscore_threshold
            if self.sim_config.scenario == "skab_replay"
            else self.stream_config.zscore_threshold
        )
        self._engine = create_decision_engine(
            "heuristic" if self.stream_config.offline else self.stream_config.decision_backend,
            {
                "offline_mode": self.stream_config.offline,
                "zscore_anomaly_threshold": z_thresh,
                "defect_energy_anomaly_threshold": self.stream_config.defect_threshold,
            },
        )
        self._crew = RegimeGuardCrew(
            llm_provider="none" if self.stream_config.offline else self.stream_config.llm_provider,
            run_logger=self.run_logger,
            config={
                "model": self.stream_config.llm_model,
                "max_llm_calls": self.stream_config.max_llm_calls,
                "sampling_rate_high_threshold_hz": 500.0,
            },
        )
        self._local_dispatcher = LocalDispatcher(self.run_logger.run_dir)
        self._n8n_client = N8nClient(
            webhook_url=None if self.stream_config.offline else self.stream_config.n8n_webhook_url,
            fallback=self._local_dispatcher,
            enabled=(not self.stream_config.offline) and self.stream_config.enable_n8n,
        )
        self.n8n_reachable = self._n8n_client.check_reachability()
        self._write_metadata()

    def _write_metadata(self) -> None:
        """Persist current `run_metadata.json` safely."""
        self.run_logger.write_metadata(
            {
                "run_id": self.run_id,
                "mode": "offline_demo" if self.stream_config.offline else "live_ai",
                "scenario": self.sim_config.scenario,
                "seed": self.sim_config.seed,
                "anomaly_severity": self.sim_config.anomaly_severity,
                "method_selected": self._method_selected,
                "decision_backend": self.stream_config.decision_backend,
                "n8n_enabled": self._n8n_client.enabled,
                "n8n_reachable": self.n8n_reachable,
                "n8n_probe_error": self._n8n_client.last_probe_error,
                "agent_telemetry": self._crew.get_telemetry(),
                "total_windows": len(self.window_records),
                "incident_count": len(self.incidents),
                "errors": list(self.errors),
            }
        )

    def start(self) -> None:
        """Start simulation and single background worker thread."""
        self.simulator.start()
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._run_loop, name=f"rg-stream-{self.run_id}", daemon=True)
            self._thread.start()

    def pause(self) -> None:
        """Pause simulation."""
        self.simulator.pause()

    def resume(self) -> None:
        """Resume simulation."""
        self.simulator.resume()
        self.start()

    def stop(self) -> None:
        """Stop simulation, join background thread, and write final Reporter `.md` summary."""
        self.simulator.stop()
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        with self._lock:
            if self.window_records and not self._reporter_written:
                counts = {
                    s: sum(1 for r in self.window_records if r["regime_status"] == s)
                    for s in ("known_state", "new_state", "anomaly")
                }
                run_summary = {
                    "recording_id": f"stream_{self.sim_config.scenario}",
                    "method_selected": self._method_selected or "pending",
                    "decision_backend": self._last_backend_used,
                    "total_windows": len(self.window_records),
                    "counts": counts,
                    "incident_count": len(self.incidents),
                }
                self._crew.summarize_run(run_summary)
                self._reporter_written = True
            self._write_metadata()

    def reset(
        self,
        sim_config: SimulatorConfig | None = None,
        stream_config: StreamingConfig | None = None,
    ) -> None:
        """Stop current stream and create a fresh timestamped run."""
        self.stop()
        with self._lock:
            if sim_config is not None:
                self.sim_config = sim_config
            if stream_config is not None:
                self.stream_config = stream_config
            self.simulator = MachineSimulator(self.sim_config)
            self._init_run_components()

    def _run_loop(self) -> None:
        """Background worker loop bounded by `_stop_event`."""
        while not self._stop_event.is_set():
            if self.simulator.state == "running":
                try:
                    self.tick()
                except Exception as exc:
                    self.errors.append(f"tick_error: {exc}")
            time.sleep(self.stream_config.tick_interval_seconds)

    def tick(self) -> dict[str, Any] | None:
        """Process one simulated window through all 4 RegimeGuard layers."""
        win: SimulatedWindow | None = self.simulator.step_window()
        if win is None:
            return None

        with self._lock:
            rec = Recording(
                recording_id=win.recording_id,
                dataset=win.dataset,
                sampling_rate_hz=win.sampling_rate_hz,
                channel_names=win.channel_names,
                signals=win.signals,
                labels=np.full(len(win.signals), win.ground_truth_label, dtype=np.int64),
                regime_label=win.phase_label,
                rpm=win.rpm,
            )

            # Layer 2 (once per run): Profiler + Strategist
            if self._method_selected is None:
                self._profile = self._crew.profile_recording(rec)
                strat = self._crew.select_strategy(self._profile)
                self._method_selected = strat["method"]

            method = self._method_selected
            rm = self._fp.match(win.signals[:, 0], sampling_rate_hz=win.sampling_rate_hz)
            z_det = self._per_regime_z.get(rm.regime_name or "", self._global_z)
            z_res = z_det.score_window(win.signals)

            defect_ratio = 0.0
            dom_freq = 0.0
            top_defect = "none"
            if method == "fft":
                fft_res = compute_fft_features(win.signals[:, 0], win.sampling_rate_hz, top_k=3)
                dom_freq = float(fft_res["dominant_freq"])
                if win.sampling_rate_hz >= 500.0:
                    env = compute_envelope_features(win.signals[:, 0], win.sampling_rate_hz, win.rpm)
                    defect_ratio = float(env["defect_energy_ratio"])
                    top_defect = max(env["defect_energies"], key=env["defect_energies"].get)

            evidence = WindowEvidence(
                window_index=win.window_index,
                start_sample=win.window_index * len(win.signals),
                end_sample=(win.window_index + 1) * len(win.signals),
                zscore_max=float(z_res["max_abs_z"]),
                zscore_mean=float(z_res["mean_abs_z"]),
                defect_energy_ratio=defect_ratio,
                regime_match=rm,
                method_used=method,
                signal_stats={"dominant_freq": round(dom_freq, 2), "top_defect": top_defect},
            )
            decision = self._engine.evaluate_window(evidence)
            self._last_backend_used = decision.backend

            # Event-triggered Diagnostician & ActionPlanner on flagged state transitions
            diagnosis: dict[str, Any] | None = None
            action: dict[str, Any] | None = None
            is_flagged = decision.regime_status != "known_state" or decision.needs_human_review
            state_changed = decision.regime_status != self._last_status
            if is_flagged and (state_changed or not self.incidents):
                diagnosis = self._crew.diagnose_flagged_window(evidence, decision)
                action = self._crew.plan_action(decision, diagnosis)

            self._last_status = decision.regime_status

            row = {
                "window_index": win.window_index,
                "timestamp": win.timestamp,
                "phase_label": win.phase_label,
                "ground_truth": win.ground_truth_label,
                "regime_status": decision.regime_status,
                "severity": round(float(decision.severity), 4),
                "confidence": round(float(decision.confidence), 4),
                "needs_human_review": decision.needs_human_review,
                "zscore_max": round(float(z_res["max_abs_z"]), 4),
                "defect_energy_ratio": round(defect_ratio, 4),
                "regime_name": rm.regime_name or "unseen",
                "regime_distance": round(float(rm.distance), 4),
                "method_used": method,
                "dominant_freq_hz": round(dom_freq, 2),
                "vibration_rms": round(win.telemetry["vibration_rms"], 5),
                "temperature_c": round(win.telemetry["temperature_c"], 2),
                "current_a": round(win.telemetry["current_a"], 3),
                "rpm": round(win.telemetry["rpm"], 1),
                "rationale": decision.rationale,
                "diagnosis": (diagnosis or {}).get("summary", ""),
                "recommended_action": (action or {}).get("action", ""),
            }
            self.window_records.append(row)
            self.run_logger.append_event("window", row)

            if is_flagged:
                self._update_incidents_and_dispatch(win, row, diagnosis, action)

            self._write_metadata()
            return row

    def _update_incidents_and_dispatch(
        self,
        win: SimulatedWindow,
        row: dict[str, Any],
        diagnosis: dict[str, Any] | None,
        action: dict[str, Any] | None,
    ) -> None:
        """Group consecutive flagged windows into incidents and dispatch new ones once."""
        if self.incidents and self.incidents[-1]["end_window"] == win.window_index - 1:
            inc = self.incidents[-1]
            inc["end_window"] = win.window_index
            inc["window_count"] += 1
            if row["severity"] >= inc["peak_severity"]:
                inc["peak_severity"] = row["severity"]
                inc["regime_status"] = row["regime_status"]
                inc["confidence"] = row["confidence"]
            return

        inc_id = len(self.incidents) + 1
        event_id = f"{self.run_id}_inc_{inc_id:03d}"
        inc = {
            "incident_id": inc_id,
            "event_id": event_id,
            "recording_id": win.recording_id,
            "start_window": win.window_index,
            "end_window": win.window_index,
            "window_count": 1,
            "peak_severity": row["severity"],
            "regime_status": row["regime_status"],
            "confidence": row["confidence"],
            "needs_human_review": row["needs_human_review"],
            "diagnosis": row["diagnosis"] or row["rationale"],
            "recommended_action": row["recommended_action"] or "notify",
            "approval_status": "pending" if row["needs_human_review"] else "auto_logged",
            "dispatched_via": None,
            "resume_url": None,
        }
        self.incidents.append(inc)
        if event_id not in self._dispatched_incident_keys:
            self._dispatched_incident_keys.add(event_id)
            payload = {**inc, "severity": inc["peak_severity"], "timestamp": datetime.now(timezone.utc).isoformat()}
            receipt = self._n8n_client.dispatch(payload)
            inc["dispatched_via"] = receipt.get("dispatched_via")
            inc["resume_url"] = receipt.get("resume_url")
            self.notifications.append(receipt)
            self.run_logger.append_event("incident_dispatched", receipt)

    def approve_incident(self, event_id: str, actor: str = "operator", note: str = "") -> dict[str, Any]:
        """Approve a pending incident via n8n resume webhook or local fallback."""
        with self._lock:
            inc = next((i for i in self.incidents if i["event_id"] == event_id), None)
            resume_url = inc.get("resume_url") if inc else None
            receipt = self._n8n_client.submit_approval(
                event_id=event_id, decision="approved", actor=actor, note=note, resume_url=resume_url
            )
            if inc is not None:
                inc["approval_status"] = "approved"
            self.notifications.append(receipt)
            self.run_logger.append_event("incident_approved", receipt)
            return receipt

    def reject_incident(self, event_id: str, actor: str = "operator", note: str = "") -> dict[str, Any]:
        """Reject/dismiss a pending incident via n8n resume webhook or local fallback."""
        with self._lock:
            inc = next((i for i in self.incidents if i["event_id"] == event_id), None)
            resume_url = inc.get("resume_url") if inc else None
            receipt = self._n8n_client.submit_approval(
                event_id=event_id, decision="rejected", actor=actor, note=note, resume_url=resume_url
            )
            if inc is not None:
                inc["approval_status"] = "rejected"
            self.notifications.append(receipt)
            self.run_logger.append_event("incident_rejected", receipt)
            return receipt

    def snapshot(self) -> dict[str, Any]:
        """Return a thread-safe snapshot for the Streamlit UI."""
        with self._lock:
            return {
                "run_id": self.run_id,
                "run_dir": str(self.run_logger.run_dir),
                "state": self.simulator.state,
                "scenario": self.sim_config.scenario,
                "mode": "offline_demo" if self.stream_config.offline else "live_ai",
                "method_selected": self._method_selected or "pending",
                "decision_backend_used": self._last_backend_used,
                "n8n_enabled": self._n8n_client.enabled,
                "n8n_reachable": self.n8n_reachable,
                "agent_telemetry": self._crew.get_telemetry(),
                "agent_steps": list(self._crew.step_history),
                "windows_df": pd.DataFrame(list(self.window_records)),
                "incidents": [dict(i) for i in self.incidents],
                "notifications": list(self.notifications),
                "errors": list(self.errors),
            }
