"""Abstract interface and factory for System One decision engines.

Purpose:
    Define the shared `WindowEvidence` input, `DecisionResult` output, and
    `DecisionEngine` interface implemented by `laya`, `jev_api`, and `heuristic`.

Inputs:
    Backend name (`"laya"`, `"jev_api"`, or `"heuristic"`) and optional config.

Outputs:
    Concrete `DecisionEngine` instances returning `DecisionResult`.

Usage:
    >>> from regimeguard.decision.base import create_decision_engine
    >>> eng = create_decision_engine("heuristic")
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

from regimeguard.regime.fingerprint import RegimeMatch

RegimeStatus = Literal["known_state", "new_state", "anomaly"]


@dataclass(frozen=True)
class WindowEvidence:
    """Signal and regime measurements summarizing one window for decisioning."""

    window_index: int
    start_sample: int
    end_sample: int
    zscore_max: float
    zscore_mean: float
    defect_energy_ratio: float
    regime_match: RegimeMatch
    method_used: str
    signal_stats: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class DecisionResult:
    """Typed per-window decision matching the Jev/Laya question schema."""

    regime_status: RegimeStatus
    severity: float
    needs_human_review: bool
    confidence: float
    rationale: str
    backend: str


class DecisionEngine(ABC):
    """Base interface for System One per-window classification engines."""

    @abstractmethod
    def evaluate_window(self, evidence: WindowEvidence) -> DecisionResult:
        """Classify one window into `known_state`, `new_state`, or `anomaly`."""


def create_decision_engine(
    backend_name: str,
    config: dict[str, Any] | None = None,
) -> DecisionEngine:
    """Instantiate a `DecisionEngine` by name (`laya`, `jev_api`, or `heuristic`)."""
    cfg = config or {}
    key = backend_name.strip().lower()
    if key == "heuristic":
        from regimeguard.decision.heuristic_backend import HeuristicDecisionEngine

        return HeuristicDecisionEngine(cfg)
    if key == "laya":
        from regimeguard.decision.laya_backend import LayaDecisionEngine

        return LayaDecisionEngine(cfg)
    if key == "jev_api":
        from regimeguard.decision.jev_api_backend import JevApiDecisionEngine

        return JevApiDecisionEngine(cfg)
    raise ValueError(f"Unsupported decision backend: {backend_name!r}")
