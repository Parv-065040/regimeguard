"""CrewAI strategy, diagnostic, and reporting agents with deterministic fallbacks.

Purpose:
    Select analysis methods (`zscore` vs `fft`) per recording and interpret
    flagged windows without making per-sample LLM calls.

Inputs:
    `Recording` metadata, signal profiles, and flagged `WindowEvidence`.

Outputs:
    Structured JSON decisions and per-step markdown logs in `runs/`.

Usage:
    >>> from regimeguard.agents.crew import RegimeGuardCrew
"""
