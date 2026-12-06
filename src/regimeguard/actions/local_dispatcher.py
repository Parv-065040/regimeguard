"""Local markdown and CSV action dispatcher (n8n offline fallback).

Purpose:
    Write RegimeGuard maintenance decisions to `actions.md` and `tickets.csv`
    inside the current run directory whenever n8n is not running or disabled.

Inputs:
    Decision/action payload dict and target `run_dir`.

Outputs:
    Appended markdown entries in `actions.md`, CSV rows in `tickets.csv`, and
    a dispatch receipt dictionary.

Usage:
    >>> from pathlib import Path
    >>> from regimeguard.actions.local_dispatcher import LocalDispatcher
    >>> d = LocalDispatcher(Path("runs/demo"))
"""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

TICKET_FIELDS = [
    "timestamp",
    "recording_id",
    "incident_id",
    "start_window",
    "end_window",
    "window_count",
    "peak_severity",
    "window_index",
    "regime_status",
    "severity",
    "confidence",
    "needs_human_review",
    "recommended_action",
    "diagnosis",
]


class LocalDispatcher:
    """Persists RegimeGuard decisions locally as markdown and CSV tickets."""

    def __init__(self, run_dir: Path | str) -> None:
        self.run_dir = Path(run_dir)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.actions_path = self.run_dir / "actions.md"
        self.tickets_path = self.run_dir / "tickets.csv"

    def dispatch(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Append one decision/incident payload to `actions.md` and `tickets.csv`."""
        ts = str(payload.get("timestamp") or datetime.now(timezone.utc).isoformat())
        win_idx = payload.get("window_index", payload.get("start_window", 0))
        severity = payload.get("severity", payload.get("peak_severity", 0.0))
        is_incident = "incident_id" in payload or "start_window" in payload
        row = {
            "timestamp": ts,
            "recording_id": payload.get("recording_id", "unknown"),
            "incident_id": payload.get("incident_id", 1),
            "start_window": payload.get("start_window", win_idx),
            "end_window": payload.get("end_window", win_idx),
            "window_count": payload.get("window_count", 1),
            "peak_severity": payload.get("peak_severity", severity),
            "window_index": win_idx,
            "regime_status": payload.get("regime_status", "known_state"),
            "severity": severity,
            "confidence": payload.get("confidence", 0.0),
            "needs_human_review": payload.get("needs_human_review", False),
            "recommended_action": payload.get("recommended_action", "auto_log"),
            "diagnosis": payload.get("diagnosis", ""),
        }
        self._append_markdown(row, is_incident=is_incident)
        self._append_csv(row)
        return {"dispatched_via": "local_fallback", "actions_path": str(self.actions_path), **row}

    def _append_markdown(self, row: dict[str, Any], is_incident: bool = False) -> None:
        """Append a human-readable markdown bullet entry to `actions.md`."""
        if not self.actions_path.exists():
            self.actions_path.write_text("# RegimeGuard Local Actions Log\n\n", encoding="utf-8")
        if is_incident:
            heading = (
                f"## Incident {row['incident_id']} — Windows {row['start_window']}–{row['end_window']} "
                f"({row['window_count']} windows, {row['recording_id']}) — `{row['recommended_action']}`\n"
            )
            severity_label = f"**Peak Severity:** {row['peak_severity']}"
        else:
            heading = f"## Window {row['window_index']} ({row['recording_id']}) — `{row['recommended_action']}`\n"
            severity_label = f"**Severity:** {row['severity']}"
        entry = (
            f"{heading}"
            f"- **Timestamp:** {row['timestamp']}\n"
            f"- **Status:** `{row['regime_status']}` | {severity_label} | "
            f"**Confidence:** {row['confidence']} | **Human Review:** {row['needs_human_review']}\n"
            f"- **Diagnosis:** {row['diagnosis']}\n\n"
        )
        with self.actions_path.open("a", encoding="utf-8") as fh:
            fh.write(entry)

    def _append_csv(self, row: dict[str, Any]) -> None:
        """Append one structured ticket row to `tickets.csv`."""
        write_header = not self.tickets_path.exists()
        with self.tickets_path.open("a", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=TICKET_FIELDS)
            if write_header:
                writer.writeheader()
            writer.writerow(row)
