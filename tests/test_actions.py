"""Unit tests for Action Layer (LocalDispatcher, N8nClient, n8n/workflow.json)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from regimeguard.actions.local_dispatcher import LocalDispatcher
from regimeguard.actions.n8n_client import N8nClient


def _sample_payload(severity: float = 0.85, confidence: float = 0.90, action: str = "human_approval") -> dict:
    return {
        "recording_id": "fault_or007",
        "window_index": 3,
        "regime_status": "anomaly",
        "severity": severity,
        "confidence": confidence,
        "needs_human_review": True,
        "diagnosis": "Outer-race defect harmonic spike.",
        "recommended_action": action,
        "timestamp": "2026-12-05T00:00:00+00:00",
    }


def test_local_dispatcher_writes_markdown_and_tickets_csv(tmp_path: Path) -> None:
    dispatcher = LocalDispatcher(run_dir=tmp_path)
    res1 = dispatcher.dispatch(_sample_payload(severity=0.85, action="human_approval"))
    res2 = dispatcher.dispatch(_sample_payload(severity=0.15, action="auto_log"))

    assert res1["dispatched_via"] == "local_fallback"
    actions_md = (tmp_path / "actions.md").read_text(encoding="utf-8")
    assert "fault_or007" in actions_md
    assert "human_approval" in actions_md

    with (tmp_path / "tickets.csv").open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 2
    assert rows[0]["recommended_action"] == "human_approval"
    assert rows[1]["recommended_action"] == "auto_log"


def test_n8n_client_falls_back_when_unreachable(tmp_path: Path) -> None:
    local = LocalDispatcher(run_dir=tmp_path)
    client = N8nClient(webhook_url="http://127.0.0.1:59999/webhook/regimeguard", fallback=local, timeout_seconds=0.5)
    result = client.dispatch(_sample_payload())

    assert result["dispatched_via"] == "local_fallback"
    assert (tmp_path / "actions.md").exists()
    assert (tmp_path / "tickets.csv").exists()


def test_n8n_client_caches_reachability_and_skips_subsequent_posts(tmp_path: Path, monkeypatch) -> None:
    local = LocalDispatcher(run_dir=tmp_path)
    client = N8nClient(
        webhook_url="http://127.0.0.1:59999/webhook/regimeguard",
        fallback=local,
        timeout_seconds=3.0,
        probe_timeout_seconds=0.1,
    )

    def _fail_post(*args, **kwargs):
        raise AssertionError("requests.post should not be called when n8n is unreachable")

    monkeypatch.setattr("requests.post", _fail_post)
    assert client.check_reachability() is False
    res1 = client.dispatch(_sample_payload())
    res2 = client.dispatch(_sample_payload())

    assert res1["dispatched_via"] == "local_fallback"
    assert res1["n8n_skipped"] is True
    assert res2["dispatched_via"] == "local_fallback"
    assert res2["n8n_skipped"] is True


def test_n8n_client_disabled_skips_probe_and_post(tmp_path: Path) -> None:
    local = LocalDispatcher(run_dir=tmp_path)
    client = N8nClient(
        webhook_url="http://127.0.0.1:59999/webhook/regimeguard",
        fallback=local,
        enabled=False,
    )
    assert client.check_reachability() is False
    res = client.dispatch(_sample_payload())
    assert res["dispatched_via"] == "local_fallback"
    assert res["n8n_skipped"] is True


def test_local_dispatcher_formats_incident_payload(tmp_path: Path) -> None:
    dispatcher = LocalDispatcher(run_dir=tmp_path)
    payload = {
        "recording_id": "fault_or007",
        "incident_id": 1,
        "start_window": 2,
        "end_window": 5,
        "window_count": 4,
        "peak_severity": 0.91,
        "window_index": 2,
        "regime_status": "anomaly",
        "severity": 0.91,
        "confidence": 0.93,
        "needs_human_review": True,
        "diagnosis": "Outer-race defect harmonic spike.",
        "recommended_action": "human_approval",
        "timestamp": "2026-12-06T00:00:00+00:00",
    }
    dispatcher.dispatch(payload)

    actions_md = (tmp_path / "actions.md").read_text(encoding="utf-8")
    assert "Incident 1" in actions_md
    assert "4 windows" in actions_md

    with (tmp_path / "tickets.csv").open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 1
    assert rows[0]["start_window"] == "2"
    assert rows[0]["end_window"] == "5"
    assert rows[0]["window_count"] == "4"
    assert rows[0]["peak_severity"] == "0.91"


def test_n8n_workflow_json_structure() -> None:
    wf_path = Path("n8n/workflow.json")
    data = json.loads(wf_path.read_text(encoding="utf-8"))
    node_types = {node["type"] for node in data["nodes"]}
    assert "n8n-nodes-base.webhook" in node_types
    assert "n8n-nodes-base.wait" in node_types
    assert any("if" in t.lower() or "switch" in t.lower() for t in node_types)
    assert "connections" in data and len(data["connections"]) >= 1
