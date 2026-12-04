"""Local Laya System One decision backend with heuristic fallback.

Purpose:
    Evaluate `WindowEvidence` using the `laya` structured decision schema
    (`LayaWindowSchema`) when local Laya weights are available, falling back
    cleanly to `HeuristicDecisionEngine` offline or when model loading fails.

Inputs:
    `WindowEvidence` and backend configuration dict.

Outputs:
    `DecisionResult` with `backend` set to `"laya"` or `"laya_fallback_heuristic"`.

Usage:
    >>> from regimeguard.decision.laya_backend import LayaDecisionEngine
    >>> eng = LayaDecisionEngine({"offline_mode": True})
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

from regimeguard.decision.base import DecisionEngine, DecisionResult, WindowEvidence
from regimeguard.decision.heuristic_backend import HeuristicDecisionEngine


class LayaWindowSchema(BaseModel):
    """Typed System One question schema compatible with `laya.decide`."""

    regime_status: Literal["known_state", "new_state", "anomaly"]
    severity_level: Literal[0, 1, 2, 3, 4]
    needs_human_review: bool


def _format_evidence_prompt(evidence: WindowEvidence) -> str:
    """Render numeric window evidence as compact text for Laya classification."""
    regime = evidence.regime_match.regime_name or "unmatched"
    return (
        f"method={evidence.method_used}; regime={regime}; "
        f"regime_known={evidence.regime_match.is_known}; "
        f"regime_distance={evidence.regime_match.distance:.2f}; "
        f"zscore_max={evidence.zscore_max:.2f}; "
        f"defect_energy_ratio={evidence.defect_energy_ratio:.3f}"
    )


class LayaDecisionEngine(DecisionEngine):
    """Wraps `laya.load()` + `laya.decide()` with safe local heuristic fallback."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.config = config or {}
        self.offline_mode = bool(self.config.get("offline_mode", False))
        self.model_id = self.config.get("laya_model")
        self._fallback = HeuristicDecisionEngine(self.config)
        self._agent: Any = None
        self._load_attempted = False

    def _ensure_agent(self) -> Any:
        """Lazily load Laya model once; return None if offline or unavailable."""
        if self.offline_mode:
            return None
        if self._load_attempted:
            return self._agent
        self._load_attempted = True
        try:
            import laya

            kwargs = {"model_id_or_path": self.model_id} if self.model_id else {}
            self._agent = laya.load(**kwargs)
        except Exception:
            self._agent = None
        return self._agent

    def _fallback_result(self, evidence: WindowEvidence) -> DecisionResult:
        fb = self._fallback.evaluate_window(evidence)
        return DecisionResult(
            regime_status=fb.regime_status,
            severity=fb.severity,
            needs_human_review=fb.needs_human_review,
            confidence=fb.confidence,
            rationale=fb.rationale,
            backend="laya_fallback_heuristic",
        )

    def evaluate_window(self, evidence: WindowEvidence) -> DecisionResult:
        """Run `laya.decide` if available, else delegate to calibrated heuristic."""
        agent = self._ensure_agent()
        if agent is None:
            return self._fallback_result(evidence)

        try:
            import laya

            res = laya.decide(
                agent,
                _format_evidence_prompt(evidence),
                schema=LayaWindowSchema,
                return_details=True,
            )
            vals = res.values
            confs = [c for c in res.answer_confidence.values() if c is not None]
            mean_conf = sum(confs) / len(confs) if confs else 0.7
            return DecisionResult(
                regime_status=vals["regime_status"],
                severity=round(max(0.0, min(1.0, float(vals["severity_level"]) / 4.0)), 4),
                needs_human_review=bool(vals["needs_human_review"]),
                confidence=round(max(0.0, min(1.0, float(mean_conf))), 4),
                rationale=_format_evidence_prompt(evidence),
                backend="laya",
            )
        except Exception:
            return self._fallback_result(evidence)
