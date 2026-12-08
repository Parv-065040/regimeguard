"""Comprehensive tests for simulator, streaming, CrewAI/Gemini fallback, n8n, concurrency, and audit."""

from __future__ import annotations

import json
from pathlib import Path
import threading
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from regimeguard.actions.local_dispatcher import LocalDispatcher
from regimeguard.actions.n8n_client import N8nClient
from regimeguard.agents.crew import RegimeGuardCrew
from regimeguard.agents.llm import _ensure_writable_crewai_env
from regimeguard.data.loaders import Recording
from regimeguard.runlog import RunLogger
from regimeguard.simulator import MachineSimulator, SimulatorConfig
from regimeguard.streaming import StreamingConfig, StreamingSession


def test_simulator_lifecycle_and_reproducibility() -> None:
    """Simulator supports start/pause/resume/stop/reset and reproducible seeds."""
    cfg = SimulatorConfig(scenario="sudden_fault", seed=123, fault_window=3)
    sim1 = MachineSimulator(cfg)
    assert sim1.step_window() is None  # idle

    sim1.start()
    w0 = sim1.step_window()
    assert w0 is not None and w0.window_index == 0 and w0.ground_truth_label == 0

    sim1.pause()
    assert sim1.step_window() is None

    sim1.resume()
    w1 = sim1.step_window()
    assert w1 is not None and w1.window_index == 1

    sim1.stop()
    assert sim1.step_window() is None

    sim1.reset()
    assert sim1.state == "idle"
    sim1.start()
    w0_replay = sim1.step_window()
    assert w0_replay is not None
    assert (w0.signals == w0_replay.signals).all()


def test_healthy_and_load_transition_no_false_anomalies(tmp_path: Path) -> None:
    """Healthy operation and normal load transition do not raise false anomaly verdicts."""
    for sc in ("healthy", "load_transition"):
        sess = StreamingSession(
            sim_config=SimulatorConfig(scenario=sc, transition_window=2, seed=11),  # type: ignore[arg-type]
            stream_config=StreamingConfig(offline=True, runs_dir=tmp_path / f"runs_{sc}"),
        )
        sess.simulator.start()
        for _ in range(6):
            sess.tick()
        snap = sess.snapshot()
        assert len(snap["windows_df"]) == 6
        assert (snap["windows_df"]["regime_status"] != "anomaly").all()
        if sc == "load_transition":
            assert (snap["windows_df"]["regime_status"] == "new_state").any()


def test_gradual_sudden_and_persistent_fault_incident_grouping(tmp_path: Path) -> None:
    """Gradual, sudden, and persistent faults trigger anomalies and group consecutive windows into incidents."""
    for sc in ("gradual_degradation", "sudden_fault", "persistent_anomaly"):
        sess = StreamingSession(
            sim_config=SimulatorConfig(
                scenario=sc,  # type: ignore[arg-type]
                transition_window=2,
                fault_window=3,
                anomaly_severity=1.4,
                seed=19,
            ),
            stream_config=StreamingConfig(offline=True, runs_dir=tmp_path / f"runs_{sc}"),
        )
        sess.simulator.start()
        for _ in range(9):
            sess.tick()
        snap = sess.snapshot()
        df = snap["windows_df"]
        assert (df["regime_status"] == "anomaly").any()
        assert len(snap["incidents"]) >= 1
        # Persistent consecutive fault windows are grouped into one incident with window_count > 1
        assert any(inc["window_count"] >= 2 for inc in snap["incidents"])

        run_dir = Path(snap["run_dir"])
        assert (run_dir / "run_metadata.json").exists()
        assert (run_dir / "events.jsonl").exists()
        assert (run_dir / "notifications.jsonl").exists()
        assert (run_dir / "actions.md").exists()
        assert (run_dir / "tickets.csv").exists()


def test_streaming_approval_rejection_and_reset_concurrency(tmp_path: Path) -> None:
    """Approve/reject update audit logs, background start prevents duplicate threads, and reset creates new run."""
    sess = StreamingSession(
        sim_config=SimulatorConfig(scenario="sudden_fault", fault_window=1, anomaly_severity=1.5, seed=5),
        stream_config=StreamingConfig(offline=True, runs_dir=tmp_path, tick_interval_seconds=0.05),
    )
    sess.start()
    first_thread = sess._thread
    sess.start()  # Calling start again must NOT spawn a second thread
    assert sess._thread is first_thread

    # Wait briefly for a couple of windows, then pause
    import time

    for _ in range(30):
        if len(sess.snapshot()["incidents"]) >= 1:
            break
        time.sleep(0.05)
    sess.pause()

    snap = sess.snapshot()
    assert len(snap["incidents"]) >= 1
    ev_id = snap["incidents"][0]["event_id"]

    r_app = sess.approve_incident(ev_id, actor="qa", note="Confirmed")
    assert r_app["decision"] == "approved"
    assert sess.snapshot()["incidents"][0]["approval_status"] == "approved"

    r_rej = sess.reject_incident(ev_id, actor="qa", note="Override reject")
    assert r_rej["decision"] == "rejected"
    assert sess.snapshot()["incidents"][0]["approval_status"] == "rejected"

    old_run_id = snap["run_id"]
    sess.reset()
    snap_after = sess.snapshot()
    assert snap_after["state"] == "idle"
    assert len(snap_after["windows_df"]) == 0
    assert snap_after["run_id"] != old_run_id
    sess.stop()


def test_crewai_mocked_gemini_success_and_failure_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """RegimeGuardCrew records LLM calls on valid JSON and falls back transparently on LLM failure or budget limit."""
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-test-key")
    _ensure_writable_crewai_env()
    logger = RunLogger(runs_root=tmp_path)
    rec = Recording(
        recording_id="test_rec",
        dataset="cwru",
        sampling_rate_hz=12000.0,
        channel_names=["DE_time"],
        signals=np.sin(np.linspace(0, 50, 2048))[:, None],
        rpm=1797.0,
    )

    crew = RegimeGuardCrew(
        llm_provider="gemini",
        run_logger=logger,
        config={"model": "gemini-3.5-flash-lite", "max_llm_calls": 2, "max_retries": 0},
    )

    # 1. Mocked Crew.kickoff returning valid JSON
    with patch("crewai.Crew.kickoff", return_value='{"notes": "clean signal"}'):
        prof = crew.profile_recording(rec)
        assert prof["notes"] == "clean signal"
        assert crew.llm_call_count == 1

    # 2. Mocked Crew.kickoff raising runtime error -> graceful fallback
    with patch("crewai.Crew.kickoff", side_effect=RuntimeError("API quota error")):
        strat = crew.select_strategy(prof)
        assert strat["method"] == "fft"
        assert crew.fallback_count >= 1
        assert len(crew.errors) == 1

    # 3. Summary writes report.md and never leaks api_key into metadata
    summary = {"recording_id": "test_rec", "method_selected": "fft", "total_windows": 1, "counts": {}, "incident_count": 0}
    with patch("crewai.Crew.kickoff", return_value='{"headline": "All clear"}'):
        rep = crew.summarize_run(summary)
        assert rep["headline"] == "All clear"
    assert (logger.run_dir / "report.md").exists()

    logger.write_metadata({"api_key": "SECRET_SHOULD_BE_STRIPPED", "provider": "gemini"})
    saved_meta = json.loads((logger.run_dir / "run_metadata.json").read_text(encoding="utf-8"))
    assert "api_key" not in saved_meta
    assert saved_meta["provider"] == "gemini"


def test_n8n_deduplication_delivery_approval_rejection_and_fallback(tmp_path: Path) -> None:
    """N8nClient deduplicates explicit event_ids, handles delivery/approval/rejection, and falls back when down."""
    dispatcher = LocalDispatcher(tmp_path)
    client = N8nClient(webhook_url="http://localhost:5678/webhook/test", fallback=dispatcher, enabled=True)
    client._reachable = True

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"resumeUrl": "http://localhost:5678/webhook-waiting/abc"}

    with patch("regimeguard.actions.n8n_client.requests.post", return_value=mock_resp) as post_mock:
        r1 = client.dispatch({"event_id": "ev_001", "recording_id": "rec1", "severity": 0.9})
        r2 = client.dispatch({"event_id": "ev_001", "recording_id": "rec1", "severity": 0.9})
        assert r1["dispatched_via"] == "n8n"
        assert r2["duplicate_skipped"] is True
        assert post_mock.call_count == 1

        app_res = client.submit_approval("ev_001", "approved", actor="eng", note="ok", resume_url=r1["resume_url"])
        assert app_res["decision"] == "approved" and app_res["via"] == "n8n_resumed"

        rej_res = client.submit_approval("ev_001", "rejected", actor="eng", note="no", resume_url=r1["resume_url"])
        assert rej_res["decision"] == "rejected" and rej_res["via"] == "n8n_resumed"

    # Simulate service outage on next event -> transparent local fallback
    import requests as req_mod

    with patch("regimeguard.actions.n8n_client.requests.post", side_effect=req_mod.ConnectionError("down")):
        r3 = client.dispatch({"event_id": "ev_002", "recording_id": "rec1", "severity": 0.8})
        assert r3["dispatched_via"] == "local_fallback"
        assert "down" in r3["n8n_error"]


def test_invalid_signal_inputs_rejected_cleanly() -> None:
    """Signal and windowing functions reject invalid inputs with clear ValueErrors."""
    from regimeguard.signal.envelope import compute_envelope_features
    from regimeguard.signal.fft_features import compute_fft_features
    from regimeguard.signal.windows import make_windows

    with pytest.raises(ValueError):
        make_windows(np.zeros(10), window_size=0)
    with pytest.raises(ValueError):
        compute_fft_features(np.array([]), sampling_rate_hz=12000.0)
    with pytest.raises(ValueError):
        compute_envelope_features(np.ones(128), sampling_rate_hz=-1.0)
