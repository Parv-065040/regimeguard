"""n8n webhook client with deduplication, approval resume, and local fallback."""

from __future__ import annotations

import os
import socket
from typing import Any
from urllib.parse import urlparse

import requests

from regimeguard.actions.local_dispatcher import LocalDispatcher


class N8nClient:
    """Sends decision payloads to n8n with deduplication and automatic local fallback."""

    def __init__(
        self,
        webhook_url: str | None = None,
        fallback: LocalDispatcher | None = None,
        timeout_seconds: float = 3.0,
        enabled: bool = True,
        probe_timeout_seconds: float = 0.25,
    ) -> None:
        self.webhook_url = webhook_url or os.getenv(
            "N8N_WEBHOOK_URL",
            "http://localhost:5678/webhook/regimeguard-decision",
        )
        self.fallback = fallback
        self.timeout_seconds = float(timeout_seconds)
        self.enabled = bool(enabled)
        self.probe_timeout_seconds = float(probe_timeout_seconds)
        self._reachable: bool | None = False if not self.enabled else None
        self.last_probe_error: str | None = "n8n disabled (offline mode)" if not self.enabled else None
        self._seen_event_ids: set[str] = set()

    def check_reachability(self, timeout_seconds: float | None = None) -> bool:
        """Probe webhook host:port once with a short TCP timeout and cache the result."""
        if not self.enabled:
            self._reachable = False
            self.last_probe_error = "n8n disabled (offline mode)"
            return False
        parsed = urlparse(self.webhook_url)
        host = parsed.hostname
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        if not host:
            self._reachable = False
            self.last_probe_error = f"Invalid n8n webhook URL: {self.webhook_url}"
            return False
        timeout = float(timeout_seconds if timeout_seconds is not None else self.probe_timeout_seconds)
        try:
            with socket.create_connection((host, port), timeout=timeout):
                pass
            self._reachable = True
            self.last_probe_error = None
            return True
        except OSError as exc:
            self._reachable = False
            self.last_probe_error = str(exc)
            return False

    def _dispatch_fallback(self, payload: dict[str, Any], error: str, skipped: bool = False) -> dict[str, Any]:
        if self.fallback is None:
            raise RuntimeError(f"n8n dispatch failed and no fallback configured: {error}")
        receipt = self.fallback.dispatch(payload)
        receipt["n8n_error"] = error
        if skipped:
            receipt["n8n_skipped"] = True
        return receipt

    def dispatch(self, payload: dict[str, Any]) -> dict[str, Any]:
        """POST payload to n8n with explicit `event_id` deduplication; fall back locally on error."""
        explicit_id = payload.get("event_id")
        if explicit_id is not None:
            event_id = str(explicit_id)
            if event_id in self._seen_event_ids:
                return {"dispatched_via": "deduplicated", "event_id": event_id, "duplicate_skipped": True}
            self._seen_event_ids.add(event_id)
        else:
            event_id = f"{payload.get('recording_id', 'unknown')}_{payload.get('incident_id', payload.get('window_index', 0))}"
        enriched = {"event_id": event_id, **payload}

        if self._reachable is None:
            self.check_reachability()
        if not self._reachable:
            return self._dispatch_fallback(
                enriched,
                error=self.last_probe_error or "n8n unreachable",
                skipped=True,
            )
        try:
            resp = requests.post(self.webhook_url, json=enriched, timeout=self.timeout_seconds)
            resp.raise_for_status()
            body: dict[str, Any] = {}
            try:
                parsed = resp.json()
                if isinstance(parsed, dict):
                    body = parsed
            except ValueError:
                pass
            receipt = {
                "dispatched_via": "n8n",
                "delivery_status": "delivered",
                "status_code": resp.status_code,
                "webhook_url": self.webhook_url,
                "event_id": event_id,
                "resume_url": body.get("resumeUrl") or body.get("resume_url"),
                **enriched,
            }
            if self.fallback is not None:
                self.fallback.record_notification(receipt)
            return receipt
        except requests.RequestException as exc:
            self._reachable = False
            self.last_probe_error = str(exc)
            return self._dispatch_fallback(enriched, error=str(exc), skipped=False)

    def submit_approval(
        self,
        event_id: str,
        decision: str,
        actor: str = "operator",
        note: str = "",
        resume_url: str | None = None,
    ) -> dict[str, Any]:
        """Send human approval/rejection to n8n resume webhook if available, else record locally."""
        normalized = "approved" if str(decision).lower().startswith("approv") else "rejected"
        via = "local_fallback"
        error: str | None = None
        if resume_url and self.enabled:
            try:
                resp = requests.post(
                    resume_url,
                    json={"event_id": event_id, "decision": normalized, "actor": actor, "note": note},
                    timeout=self.timeout_seconds,
                )
                resp.raise_for_status()
                via = "n8n_resumed"
            except requests.RequestException as exc:
                error = str(exc)
        if self.fallback is not None:
            entry = self.fallback.record_approval(
                event_id=event_id,
                decision=normalized,
                actor=actor,
                note=note,
                via=via,
            )
            if error:
                entry["n8n_resume_error"] = error
            return entry
        return {"event_id": event_id, "decision": normalized, "actor": actor, "note": note, "via": via, "error": error}
