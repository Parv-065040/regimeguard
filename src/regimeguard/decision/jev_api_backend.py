"""Optional TypeSafe AI hosted Jev System One decision backend.

Purpose:
    Query the hosted Jev API when `JEV_API_KEY` is configured, and fall back
    cleanly to `HeuristicDecisionEngine` when the key is missing or unreachable.

Inputs:
    `WindowEvidence` and optional config (`api_key`, `api_url`, `timeout`).

Outputs:
    `DecisionResult` with `backend` set to `"jev_api"` or `"jev_api_fallback_heuristic"`.

Usage:
    >>> from regimeguard.decision.jev_api_backend import JevApiDecisionEngine
    >>> eng = JevApiDecisionEngine({})
"""

from __future__ import annotations

import os
from typing import Any

import requests

from regimeguard.decision.base import DecisionEngine, DecisionResult, WindowEvidence
from regimeguard.decision.heuristic_backend import HeuristicDecisionEngine


class JevApiDecisionEngine(DecisionEngine):
    """Hosted Jev API client with deterministic local fallback."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        cfg = config or {}
        self.api_key = str(cfg.get("api_key") or os.getenv("JEV_API_KEY", "")).strip()
        self.api_url = str(
            cfg.get("api_url") or os.getenv("JEV_API_URL", "https://api.typesafe.ai/v1/jev")
        )
        self.timeout = float(cfg.get("timeout_seconds", 5.0))
        self._fallback = HeuristicDecisionEngine(cfg)

    def _fallback_result(self, evidence: WindowEvidence) -> DecisionResult:
        fb = self._fallback.evaluate_window(evidence)
        return DecisionResult(
            regime_status=fb.regime_status,
            severity=fb.severity,
            needs_human_review=fb.needs_human_review,
            confidence=fb.confidence,
            rationale=fb.rationale,
            backend="jev_api_fallback_heuristic",
        )

    def evaluate_window(self, evidence: WindowEvidence) -> DecisionResult:
        """POST window evidence to Jev API if key is set; otherwise fall back."""
        if not self.api_key:
            return self._fallback_result(evidence)

        payload = {
            "state": {
                "method": evidence.method_used,
                "regime_known": evidence.regime_match.is_known,
                "regime_distance": evidence.regime_match.distance,
                "zscore_max": evidence.zscore_max,
                "defect_energy_ratio": evidence.defect_energy_ratio,
            },
            "questions": ["regime_status", "severity", "needs_human_review"],
        }
        try:
            resp = requests.post(
                self.api_url,
                json=payload,
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            status = data["regime_status"]
            if status not in {"known_state", "new_state", "anomaly"}:
                raise ValueError(f"Invalid regime_status from Jev API: {status!r}")
            severity = max(0.0, min(1.0, float(data["severity"])))
            confidence = max(0.0, min(1.0, float(data.get("confidence", 0.8))))
            return DecisionResult(
                regime_status=status,
                severity=severity,
                needs_human_review=bool(data["needs_human_review"]),
                confidence=confidence,
                rationale=str(data.get("rationale", "Hosted Jev classification.")),
                backend="jev_api",
            )
        except (requests.RequestException, KeyError, TypeError, ValueError):
            return self._fallback_result(evidence)
