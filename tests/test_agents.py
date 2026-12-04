"""Unit tests for RegimeGuard crewAI agents, tools, and deterministic fallbacks."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from regimeguard.agents.crew import RegimeGuardCrew
from regimeguard.agents.llm import resolve_llm_config
from regimeguard.data.loaders import Recording
from regimeguard.decision.base import DecisionResult, WindowEvidence
from regimeguard.regime.fingerprint import RegimeMatch
from regimeguard.runlog import RunLogger


def _make_cwru_recording() -> Recording:
    fs = 12000.0
    t = np.arange(4096, dtype=np.float64) / fs
    sig = 0.5 * np.sin(2.0 * np.pi * 120.0 * t)
    return Recording(
        recording_id="cwru_test",
        dataset="cwru",
        sampling_rate_hz=fs,
        channel_names=["DE_time"],
        signals=sig.reshape(-1, 1),
        rpm=1797.0,
    )


def _make_skab_recording() -> Recording:
    rng = np.random.default_rng(11)
    signals = rng.normal(1.0, 0.05, size=(120, 8))
    return Recording(
        recording_id="skab_test",
        dataset="skab",
        sampling_rate_hz=1.0,
        channel_names=[f"s{i}" for i in range(8)],
        signals=signals,
    )


def test_resolve_llm_config_defaults_and_offline() -> None:
    cfg = resolve_llm_config(provider="none")
    assert cfg.provider == "none"
    cfg_gem = resolve_llm_config(provider="gemini", api_key="")
    assert cfg_gem.provider == "none"  # falls back safely without key


def test_strategist_chooses_fft_for_cwru_and_zscore_for_skab(tmp_path: Path) -> None:
    logger = RunLogger(runs_root=tmp_path)
    crew = RegimeGuardCrew(llm_provider="none", run_logger=logger)

    cwru_profile = crew.profile_recording(_make_cwru_recording())
    cwru_strat = crew.select_strategy(cwru_profile)
    assert cwru_strat["method"] == "fft"

    skab_profile = crew.profile_recording(_make_skab_recording())
    skab_strat = crew.select_strategy(skab_profile)
    assert skab_strat["method"] == "zscore"
    assert crew.llm_call_count == 0


def test_all_five_agents_write_markdown_logs_and_cache_diagnosis(tmp_path: Path) -> None:
    logger = RunLogger(runs_root=tmp_path)
    crew = RegimeGuardCrew(llm_provider="none", run_logger=logger)

    profile = crew.profile_recording(_make_cwru_recording())
    crew.select_strategy(profile)

    evidence = WindowEvidence(
        window_index=2,
        start_sample=4096,
        end_sample=6144,
        zscore_max=4.2,
        zscore_mean=1.4,
        defect_energy_ratio=0.38,
        regime_match=RegimeMatch(None, 5.1, False, np.zeros(6)),
        method_used="fft",
        signal_stats={"top_defect": "outer_race", "dominant_freq": 107.4},
    )
    decision = DecisionResult(
        regime_status="anomaly",
        severity=0.85,
        needs_human_review=True,
        confidence=0.90,
        rationale="Outer-race defect energy elevated.",
        backend="heuristic",
    )

    diag_1 = crew.diagnose_flagged_window(evidence, decision)
    diag_2 = crew.diagnose_flagged_window(evidence, decision)
    assert diag_1["cached"] is False
    assert diag_2["cached"] is True
    assert diag_1["summary"] == diag_2["summary"]

    action = crew.plan_action(decision, diag_1)
    assert action["action"] in {"auto_log", "notify", "human_approval"}
    crew.summarize_run({"recording_id": "cwru_test", "windows": 4, "anomalies": 1})

    md_files = sorted(p.name for p in logger.run_dir.glob("*.md"))
    assert len(md_files) >= 5
    assert any("profiler" in f for f in md_files)
    assert any("strategist" in f for f in md_files)
    assert any("diagnostician" in f for f in md_files)
    assert any("action_planner" in f for f in md_files)
    assert any("reporter" in f for f in md_files)
