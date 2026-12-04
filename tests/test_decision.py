"""Unit tests for System One decision backends (heuristic, laya, jev_api)."""

from __future__ import annotations

import numpy as np
import pytest

from regimeguard.decision.base import DecisionResult, WindowEvidence, create_decision_engine
from regimeguard.regime.fingerprint import RegimeMatch


def _make_evidence(
    *,
    is_known: bool = True,
    regime_name: str | None = "normal_0hp",
    distance: float = 0.4,
    zscore_max: float = 1.2,
    defect_energy_ratio: float = 0.02,
    method_used: str = "fft",
) -> WindowEvidence:
    return WindowEvidence(
        window_index=0,
        start_sample=0,
        end_sample=2048,
        zscore_max=zscore_max,
        zscore_mean=zscore_max * 0.4,
        defect_energy_ratio=defect_energy_ratio,
        regime_match=RegimeMatch(
            regime_name=regime_name,
            distance=distance,
            is_known=is_known,
            feature_vector=np.zeros(6, dtype=np.float64),
        ),
        method_used=method_used,
        signal_stats={"rms": 0.2, "dominant_freq": 30.0},
    )


def test_heuristic_engine_distinguishes_known_new_and_anomaly() -> None:
    engine = create_decision_engine("heuristic")

    known = engine.evaluate_window(_make_evidence(is_known=True, zscore_max=1.1, defect_energy_ratio=0.02))
    assert isinstance(known, DecisionResult)
    assert known.regime_status == "known_state"
    assert 0.0 <= known.severity < 0.35
    assert known.needs_human_review is False

    shifted = engine.evaluate_window(
        _make_evidence(is_known=False, regime_name=None, distance=4.0, zscore_max=2.1, defect_energy_ratio=0.03)
    )
    assert shifted.regime_status == "new_state"
    assert shifted.needs_human_review is True

    fault = engine.evaluate_window(_make_evidence(is_known=False, regime_name=None, distance=8.0, zscore_max=1.8, defect_energy_ratio=0.45))
    assert fault.regime_status == "anomaly"
    assert fault.severity >= 0.7
    assert fault.needs_human_review is True


def test_laya_schema_and_offline_fallback() -> None:
    from laya.structured import plan_from_json_schema
    from regimeguard.decision.laya_backend import LayaWindowSchema

    fields = plan_from_json_schema(LayaWindowSchema.model_json_schema())
    assert [f.name for f in fields] == ["regime_status", "severity_level", "needs_human_review"]

    engine = create_decision_engine("laya", {"offline_mode": True})
    res = engine.evaluate_window(_make_evidence(zscore_max=6.5, method_used="zscore"))
    assert res.regime_status == "anomaly"
    assert "laya" in res.backend


def test_jev_api_fallback_without_key_and_factory_error() -> None:
    engine = create_decision_engine("jev_api", {"api_key": ""})
    res = engine.evaluate_window(_make_evidence())
    assert res.regime_status == "known_state"
    assert "jev_api" in res.backend

    with pytest.raises(ValueError, match="Unsupported decision backend"):
        create_decision_engine("nonexistent")


def test_laya_runtime_exception_and_jev_invalid_response_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    from regimeguard.decision.laya_backend import LayaDecisionEngine

    laya_eng = LayaDecisionEngine({"offline_mode": False})
    laya_eng._load_attempted = True
    laya_eng._agent = object()
    monkeypatch.setattr("laya.decide", lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("boom")))
    res_laya = laya_eng.evaluate_window(_make_evidence())
    assert res_laya.backend == "laya_fallback_heuristic"

    class _BadResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {"regime_status": "bogus_status", "severity": 2.0, "needs_human_review": False}

    monkeypatch.setattr("requests.post", lambda *a, **kw: _BadResp())
    jev_eng = create_decision_engine("jev_api", {"api_key": "test-key"})
    res_jev = jev_eng.evaluate_window(_make_evidence())
    assert res_jev.backend == "jev_api_fallback_heuristic"

