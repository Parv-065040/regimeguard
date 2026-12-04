"""Jev-style System One decision layer for RegimeGuard.

Purpose:
    Provide a common `DecisionEngine` interface with `laya`, `jev_api`, and
    `heuristic` backends to classify each window into `known_state`,
    `new_state`, or `anomaly`.

Inputs:
    `WindowEvidence` containing signal scores and regime match results.

Outputs:
    `DecisionResult` with `regime_status`, `severity`, and `needs_human_review`.

Usage:
    >>> from regimeguard.decision.base import create_decision_engine
"""
