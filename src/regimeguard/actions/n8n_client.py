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
from typing import Any

import requests

from regimeguard.actions.local_dispatcher import LocalDispatcher


class N8nClient:
    """Sends decision payloads to n8n with automatic local fallback."""

    def __init__(
        self,
        webhook_url: str | None = None,
        fallback: LocalDispatcher | None = None,
        timeout_seconds: float = 3.0,
    ) -> None:
        self.webhook_url = webhook_url or os.getenv(
            "N8N_WEBHOOK_URL",
            "http://localhost:5678/webhook/regimeguard-decision",
        )
        self.fallback = fallback
        self.timeout_seconds = float(timeout_seconds)

    def dispatch(self, payload: dict[str, Any]) -> dict[str, Any]:
        """POST payload to n8n; on connection/HTTP error, write locally via fallback."""
        try:
            resp = requests.post(self.webhook_url, json=payload, timeout=self.timeout_seconds)
            resp.raise_for_status()
            return {
                "dispatched_via": "n8n",
                "status_code": resp.status_code,
                "webhook_url": self.webhook_url,
            }
        except requests.RequestException as exc:
            if self.fallback is None:
                raise RuntimeError(f"n8n dispatch failed and no fallback configured: {exc}") from exc
            receipt = self.fallback.dispatch(payload)
            receipt["n8n_error"] = str(exc)
            return receipt
