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


def _format_evidence_prompt(
    evidence: WindowEvidence,
    zscore_threshold: float = 3.5,
    defect_threshold: float = 0.20,
) -> str:
    """Render numeric window evidence with calibrated threshold context for Laya classification."""
    regime = evidence.regime_match.regime_name or "unmatched"
    defect_exceeded = evidence.defect_energy_ratio >= defect_threshold
    z_exceeded = evidence.zscore_max >= zscore_threshold
    fault_hint = (
        "FAULT_SIGNATURE_EXCEEDED -> anomaly"
        if (defect_exceeded if evidence.method_used == "fft" else (z_exceeded or defect_exceeded))
        else ("UNSEEN_REGIME_NO_FAULT -> new_state" if not evidence.regime_match.is_known else "NORMAL -> known_state")
    )
    return (
        f"Industrial machine sensor window ({evidence.method_used} mode). "
        f"Matched regime={regime}, regime_known={evidence.regime_match.is_known}, "
        f"regime_distance={evidence.regime_match.distance:.2f}. "
        f"zscore_max={evidence.zscore_max:.2f} (threshold={zscore_threshold:.2f}, exceeded={z_exceeded}). "
        f"bearing_defect_energy_ratio={evidence.defect_energy_ratio:.3f} "
        f"(fault_threshold={defect_threshold:.2f}, exceeded={defect_exceeded}). "
        f"Rules: if fault threshold is exceeded -> regime_status='anomaly', high severity_level (3-4), needs_human_review=True; "
        f"else if regime_known is False -> regime_status='new_state', severity_level=1, needs_human_review=True; "
        f"else -> regime_status='known_state', severity_level=0, needs_human_review=False. "
        f"Signal assessment: {fault_hint}."
    )


class LayaDecisionEngine(DecisionEngine):
    """Wraps `laya.load()` + `laya.decide()` with safe local heuristic fallback."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.config = config or {}
        self.offline_mode = bool(self.config.get("offline_mode", False))
        self.model_id = self.config.get("laya_model")
        self.zscore_threshold = float(self.config.get("zscore_anomaly_threshold", 3.5))
        self.defect_threshold = float(self.config.get("defect_energy_anomaly_threshold", 0.20))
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

            kwargs: dict[str, Any] = {"threads": 1}
            if self.model_id:
                kwargs["model_id_or_path"] = self.model_id
            try:
                self._agent = laya.load(**kwargs)
            except TypeError:
                kwargs.pop("threads", None)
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

            prompt = _format_evidence_prompt(evidence, self.zscore_threshold, self.defect_threshold)
            res = laya.decide(
                agent,
                prompt,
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
                rationale=prompt,
                backend="laya",
            )
        except Exception:
            return self._fallback_result(evidence)
