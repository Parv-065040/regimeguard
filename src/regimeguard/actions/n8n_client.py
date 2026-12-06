"""n8n webhook client with automatic local dispatcher fallback.

Purpose:
    POST RegimeGuard decision payloads to an n8n webhook endpoint and fall back
    transparently to `LocalDispatcher` if n8n is offline or unreachable.

Inputs:
    Decision payload dict, webhook URL, and `LocalDispatcher` instance.

Outputs:
    Dispatch status dictionary indicating `"n8n"` or `"local_fallback"`.

Usage:
    >>> from pathlib import Path
    >>> from regimeguard.actions.local_dispatcher import LocalDispatcher
    >>> from regimeguard.actions.n8n_client import N8nClient
    >>> client = N8nClient("http://localhost:5678/webhook/regimeguard-decision", LocalDispatcher(Path("runs/demo")))
"""

from __future__ import annotations

import os
import socket
from typing import Any
from urllib.parse import urlparse

import requests

from regimeguard.actions.local_dispatcher import LocalDispatcher


class N8nClient:
    """Sends decision payloads to n8n with automatic local fallback."""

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
        """POST payload to n8n; on connection/HTTP error, write locally via fallback."""
        if self._reachable is None:
            self.check_reachability()
        if not self._reachable:
            return self._dispatch_fallback(
                payload,
                error=self.last_probe_error or "n8n unreachable",
                skipped=True,
            )
        try:
            resp = requests.post(self.webhook_url, json=payload, timeout=self.timeout_seconds)
            resp.raise_for_status()
            return {
                "dispatched_via": "n8n",
                "status_code": resp.status_code,
                "webhook_url": self.webhook_url,
            }
        except requests.RequestException as exc:
            self._reachable = False
            self.last_probe_error = str(exc)
            return self._dispatch_fallback(payload, error=str(exc), skipped=False)
