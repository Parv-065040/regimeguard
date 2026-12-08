"""CrewAI five-agent orchestrator with deterministic fallbacks, caching, and telemetry.

Purpose:
    Run Profiler, Strategist, Diagnostician, ActionPlanner, and Reporter agents
    using either a real free LLM (`ollama` or `gemini` via crewAI) or fast
    deterministic fallbacks (`LLM_PROVIDER=none`), logging every step to `runs/`.
"""

from __future__ import annotations

import json
import time
from typing import Any

from regimeguard.agents.llm import _ensure_writable_crewai_llm_env, build_crewai_llm, resolve_llm_config
from regimeguard.agents.tools import (
    diagnose_evidence,
    recommend_action,
    recommend_method,
    summarize_recording_profile,
)
from regimeguard.data.loaders import Recording
from regimeguard.decision.base import DecisionResult, WindowEvidence
from regimeguard.runlog import RunLogger


def _extract_json_or_none(raw_text: str) -> dict[str, Any] | None:
    """Extract first JSON object from an LLM reply, or return None."""
    start = raw_text.find("{")
    end = raw_text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        parsed = json.loads(raw_text[start : end + 1])
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


class RegimeGuardCrew:
    """Runs per-recording and per-flagged-window agents without per-sample LLM calls."""

    def __init__(
        self,
        llm_provider: str | None = None,
        run_logger: RunLogger | None = None,
        config: dict[str, Any] | None = None,
    ) -> None:
        self.config = config or {}
        self.run_logger = run_logger or RunLogger()
        self.llm_config = resolve_llm_config(
            provider=llm_provider or self.config.get("llm_provider"),
            model=self.config.get("model") or self.config.get("gemini_model"),
        )
        self._llm = build_crewai_llm(self.llm_config)
        self.llm_call_count = 0
        self.fallback_count = 0
        self.max_llm_calls = int(self.config.get("max_llm_calls", 12))
        self.max_retries = int(self.config.get("max_retries", 1))
        self.errors: list[str] = []
        self.step_history: list[dict[str, Any]] = []
        self._step_counter = 0
        self._diagnosis_cache: dict[tuple[Any, ...], dict[str, Any]] = {}
        self._last_profile: dict[str, Any] | None = None
        self._last_strategy: dict[str, Any] | None = None

    def _run_crewai_step(
        self,
        role: str,
        goal: str,
        prompt: str,
        fallback_data: dict[str, Any],
        fallback_reason: str,
    ) -> tuple[dict[str, Any], str, str, float, str | None]:
        """Execute one crewAI Agent/Task if LLM is enabled and within budget; else fallback."""
        t0 = time.perf_counter()
        if self._llm is None:
            self.fallback_count += 1
            return fallback_data, fallback_reason, "fallback", (time.perf_counter() - t0) * 1000.0, None

        if self.llm_call_count >= self.max_llm_calls:
            self.fallback_count += 1
            msg = f"LLM call budget reached ({self.max_llm_calls})"
            return fallback_data, f"{fallback_reason} ({msg})", "fallback", (time.perf_counter() - t0) * 1000.0, msg

        last_exc: str | None = None
        for attempt in range(self.max_retries + 1):
            try:
                _ensure_writable_crewai_llm_env()
                from crewai import Agent, Crew, Process, Task

                agent = Agent(
                    role=role,
                    goal=goal,
                    backstory=f"Industrial predictive-maintenance specialist ({role}).",
                    llm=self._llm,
                    verbose=False,
                    allow_delegation=False,
                )
                task = Task(
                    description=prompt,
                    expected_output="Valid JSON object matching the requested schema.",
                    agent=agent,
                )
                crew = Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=False)
                result = str(crew.kickoff())
                self.llm_call_count += 1
                latency_ms = (time.perf_counter() - t0) * 1000.0
                parsed = _extract_json_or_none(result)
                if parsed is not None:
                    merged = {**fallback_data, **parsed}
                    return (
                        merged,
                        f"LLM ({self.llm_config.provider}/{self.llm_config.model}): {result[:400]}",
                        "llm",
                        latency_ms,
                        None,
                    )
                self.fallback_count += 1
                return (
                    fallback_data,
                    f"LLM non-JSON reply fallback: {result[:250]}",
                    "fallback",
                    latency_ms,
                    "non_json_reply",
                )
            except Exception as exc:
                last_exc = f"{type(exc).__name__}: {str(exc)[:220]}"
                if attempt < self.max_retries:
                    time.sleep(0.4)

        self.fallback_count += 1
        if last_exc:
            self.errors.append(f"{role}: {last_exc}")
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return fallback_data, f"{fallback_reason} (LLM error fallback: {last_exc})", "fallback", latency_ms, last_exc

    def _record_step(
        self,
        agent_name: str,
        input_summary: str,
        reasoning: str,
        output_data: dict[str, Any],
        mode: str,
        latency_ms: float = 0.0,
        error: str | None = None,
    ) -> None:
        """Increment step counter, write `NN_<agent>.md`, and record telemetry."""
        self._step_counter += 1
        lit_mode = "llm" if mode == "llm" else "fallback"
        self.step_history.append(
            {
                "step_num": self._step_counter,
                "agent": agent_name,
                "mode": lit_mode,
                "provider": self.llm_config.provider,
                "model": self.llm_config.model,
                "latency_ms": round(latency_ms, 2),
                "error": error,
                "input_summary": input_summary,
                "reasoning": reasoning[:300],
            }
        )
        self.run_logger.log_agent_step(
            step_num=self._step_counter,
            agent_name=agent_name,
            input_summary=input_summary,
            reasoning=reasoning,
            output_data=output_data,
            mode=lit_mode,
            latency_ms=latency_ms,
            provider=self.llm_config.provider,
            model=self.llm_config.model,
            error=error,
        )

    def get_telemetry(self) -> dict[str, Any]:
        """Return structured execution telemetry for audit metadata and UI."""
        return {
            "provider": self.llm_config.provider,
            "model": self.llm_config.model,
            "execution_mode": "llm" if self.llm_call_count > 0 else "fallback",
            "llm_call_count": self.llm_call_count,
            "fallback_count": self.fallback_count,
            "total_steps": self._step_counter,
            "errors": list(self.errors),
        }

    def profile_recording(self, recording: Recording) -> dict[str, Any]:
        """Agent 1 (Profiler): summarize signal rate, channels, RMS, and periodicity."""
        fallback = summarize_recording_profile(recording)
        reasoning = (
            f"Summarized {fallback['n_samples']} samples at {fallback['sampling_rate_hz']} Hz "
            f"across {fallback['n_channels']} channel(s)."
        )
        data, used_reason, mode, lat_ms, err = self._run_crewai_step(
            role="Profiler",
            goal="Summarize recording signal statistics accurately in JSON.",
            prompt=(
                f"Review these computed sensor statistics and return a JSON object with key 'notes': "
                f"{json.dumps(fallback)}"
            ),
            fallback_data=fallback,
            fallback_reason=reasoning,
        )
        self._last_profile = data
        self._record_step("Profiler", f"recording={recording.recording_id}", used_reason, data, mode, lat_ms, err)
        return data

    def select_strategy(self, profile: dict[str, Any]) -> dict[str, Any]:
        """Agent 2 (Strategist): choose `'fft'` or `'zscore'` using upstream Profiler output."""
        threshold = float(self.config.get("sampling_rate_high_threshold_hz", 500.0))
        fallback = recommend_method(profile, high_rate_threshold_hz=threshold)
        data, used_reason, mode, lat_ms, err = self._run_crewai_step(
            role="Strategist",
            goal="Choose 'fft' for high-rate periodic vibration or 'zscore' for low-rate multi-sensor data.",
            prompt=(
                f"Given Profiler output {json.dumps(profile)}, return JSON with keys "
                "'method' ('fft' or 'zscore') and 'reason'."
            ),
            fallback_data=fallback,
            fallback_reason=fallback["reason"],
        )
        if data.get("method") not in {"fft", "zscore"}:
            data["method"] = fallback["method"]
        self._last_strategy = data
        self._record_step("Strategist", f"rate={profile.get('sampling_rate_hz')} Hz", used_reason, data, mode, lat_ms, err)
        return data

    def diagnose_flagged_window(self, evidence: WindowEvidence, decision: DecisionResult) -> dict[str, Any]:
        """Agent 3 (Diagnostician): interpret a flagged window with result caching."""
        top_defect = evidence.signal_stats.get("top_defect", "none")
        cache_key = (
            decision.regime_status,
            evidence.method_used,
            top_defect,
            round(evidence.defect_energy_ratio, 1),
            round(evidence.zscore_max, 0),
        )
        if cache_key in self._diagnosis_cache:
            cached = {**self._diagnosis_cache[cache_key], "cached": True}
            return cached

        fallback = diagnose_evidence(evidence, decision)
        strategy_ctx = self._last_strategy.get("method") if self._last_strategy else evidence.method_used
        data, used_reason, mode, lat_ms, err = self._run_crewai_step(
            role="Diagnostician",
            goal="Explain the flagged machine window concisely in JSON.",
            prompt=(
                f"Strategist selected method={strategy_ctx}. "
                f"Explain window {evidence.window_index}: status={decision.regime_status}, "
                f"method={evidence.method_used}, z_max={evidence.zscore_max:.2f}, "
                f"defect_ratio={evidence.defect_energy_ratio:.3f}, top_defect={top_defect}, "
                f"regime_distance={evidence.regime_match.distance:.2f}. "
                "Return JSON with keys 'summary' and 'likely_cause'."
            ),
            fallback_data=fallback,
            fallback_reason=fallback["summary"],
        )
        self._diagnosis_cache[cache_key] = dict(data)
        self._record_step(
            "Diagnostician",
            f"window={evidence.window_index}, status={decision.regime_status}",
            used_reason,
            data,
            mode,
            lat_ms,
            err,
        )
        return data

    def plan_action(self, decision: DecisionResult, diagnosis: dict[str, Any]) -> dict[str, Any]:
        """Agent 4 (ActionPlanner): map decision & upstream diagnosis to an action branch."""
        fallback = recommend_action(decision, diagnosis)
        data, used_reason, mode, lat_ms, err = self._run_crewai_step(
            role="ActionPlanner",
            goal="Select auto_log, notify, or human_approval based on severity and confidence.",
            prompt=(
                f"Given severity={decision.severity}, confidence={decision.confidence}, "
                f"needs_human_review={decision.needs_human_review}, diagnosis={diagnosis.get('summary')}, "
                "return JSON with 'action' ('auto_log'|'notify'|'human_approval') and 'detail'."
            ),
            fallback_data=fallback,
            fallback_reason=fallback["detail"],
        )
        if data.get("action") not in {"auto_log", "notify", "human_approval"}:
            data["action"] = fallback["action"]
        self._record_step("ActionPlanner", f"severity={decision.severity}", used_reason, data, mode, lat_ms, err)
        return data

    def summarize_run(self, run_summary: dict[str, Any]) -> dict[str, Any]:
        """Agent 5 (Reporter): write end-of-run markdown summary and `report.md`."""
        fallback = {
            **run_summary,
            "llm_call_count": self.llm_call_count,
            "headline": f"Completed {run_summary.get('recording_id', 'run')} via {self.llm_config.provider}.",
        }
        data, used_reason, mode, lat_ms, err = self._run_crewai_step(
            role="Reporter",
            goal="Produce an accurate executive summary JSON for the maintenance run.",
            prompt=f"Summarize run metrics in JSON with key 'headline': {json.dumps(run_summary)}",
            fallback_data=fallback,
            fallback_reason=fallback["headline"],
        )
        self._record_step("Reporter", f"recording={run_summary.get('recording_id')}", used_reason, data, mode, lat_ms, err)
        report_md = (
            f"# RegimeGuard Run Report — {run_summary.get('recording_id', 'unknown')}\n\n"
            f"- **Headline:** {data.get('headline', fallback['headline'])}\n"
            f"- **Method Selected:** `{run_summary.get('method_selected', 'unknown')}`\n"
            f"- **Decision Backend:** `{run_summary.get('decision_backend', 'unknown')}`\n"
            f"- **LLM Provider / Model:** `{self.llm_config.provider}` / `{self.llm_config.model}`\n"
            f"- **LLM Calls / Fallbacks:** {self.llm_call_count} / {self.fallback_count}\n"
            f"- **Total Windows:** {run_summary.get('total_windows', 0)}\n"
            f"- **Counts:** `{json.dumps(run_summary.get('counts', {}))}`\n"
            f"- **Incidents:** {run_summary.get('incident_count', 0)}\n"
        )
        self.run_logger.write_report(report_md)
        return data
