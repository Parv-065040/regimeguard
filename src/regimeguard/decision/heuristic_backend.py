"""Calibrated statistical fallback decision backend.

Purpose:
    Evaluate `WindowEvidence` deterministically without ML weights or network
    access, separating normal load shifts (`new_state`) from true faults (`anomaly`).

Inputs:
    `WindowEvidence` containing z-score, bearing defect ratio, and `RegimeMatch`.

Outputs:
    `DecisionResult` with calibrated severity, confidence, and human review flag.

Usage:
    >>> from regimeguard.decision.heuristic_backend import HeuristicDecisionEngine
    >>> eng = HeuristicDecisionEngine()
"""

from __future__ import annotations

from typing import Any

from regimeguard.decision.base import DecisionEngine, DecisionResult, WindowEvidence


class HeuristicDecisionEngine(DecisionEngine):
    """Rule-and-statistics System One engine (always available offline)."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        cfg = config or {}
        self.zscore_threshold = float(cfg.get("zscore_anomaly_threshold", 3.5))
        self.defect_threshold = float(cfg.get("defect_energy_anomaly_threshold", 0.20))
        self.review_conf_threshold = float(cfg.get("review_confidence_threshold", 0.70))

    def _is_fault(self, evidence: WindowEvidence) -> tuple[bool, float]:
        """Determine whether fault indicators exceed calibrated anomaly bounds."""
        defect_score = evidence.defect_energy_ratio / max(self.defect_threshold, 1e-6)
        z_score = evidence.zscore_max / max(self.zscore_threshold, 1e-6)

        if evidence.method_used == "fft":
            # In periodic vibration mode, bearing defect modulation is the primary fault signal;
            # moderate RMS/z-score shifts without defect harmonics indicate a load shift instead.
            is_anomaly = defect_score >= 1.0 or (z_score >= 2.2 and defect_score >= 0.5)
            fault_strength = max(defect_score, 0.5 * z_score if defect_score >= 0.4 else 0.0)
            return is_anomaly, fault_strength

        is_anomaly = z_score >= 1.0 or defect_score >= 1.0
        return is_anomaly, max(z_score, defect_score)

    def evaluate_window(self, evidence: WindowEvidence) -> DecisionResult:
        """Classify window as `known_state`, `new_state`, or `anomaly`."""
        is_anomaly, fault_strength = self._is_fault(evidence)
        if is_anomaly:
            severity = min(1.0, 0.55 + 0.35 * min(fault_strength, 1.5))
            confidence = min(0.98, 0.65 + 0.20 * min(fault_strength - 0.8, 1.5))
            return DecisionResult(
                regime_status="anomaly",
                severity=round(float(severity), 4),
                needs_human_review=True,
                confidence=round(float(max(0.5, confidence)), 4),
                rationale=(
                    f"Fault indicators exceeded threshold (method={evidence.method_used}, "
                    f"z_max={evidence.zscore_max:.2f}, defect_ratio={evidence.defect_energy_ratio:.3f})."
                ),
                backend="heuristic",
            )

        if not evidence.regime_match.is_known:
            # Unseen operating regime without fault harmonics: flag for review, not false alarm.
            return DecisionResult(
                regime_status="new_state",
                severity=0.35,
                needs_human_review=True,
                confidence=0.62,
                rationale=(
                    f"Unseen operating state (regime distance={evidence.regime_match.distance:.2f}) "
                    "with low fault indicators; likely normal load/speed shift."
                ),
                backend="heuristic",
            )

        severity = max(0.0, min(0.30, 0.08 * fault_strength))
        confidence = max(0.75, 0.96 - 0.08 * evidence.regime_match.distance)
        return DecisionResult(
            regime_status="known_state",
            severity=round(float(severity), 4),
            needs_human_review=confidence < self.review_conf_threshold,
            confidence=round(float(min(0.99, confidence)), 4),
            rationale=f"Matched known regime '{evidence.regime_match.regime_name}'.",
            backend="heuristic",
        )
