"""Deterministic signal-inspection tools and fallbacks for RegimeGuard agents.

Purpose:
    Provide pure-Python inspection and decision-mapping functions used both
    as deterministic fallbacks (when `LLM_PROVIDER=none`) and as grounded context
    for crewAI agents.

Inputs:
    `Recording`, profile dicts, `WindowEvidence`, and `DecisionResult`.

Outputs:
    JSON-serializable dictionaries for each of the five agent roles.

Usage:
    >>> from regimeguard.agents.tools import recommend_method
    >>> recommend_method({"sampling_rate_hz": 12000.0, "n_channels": 2, "periodicity_ratio": 0.6})["method"]
    'fft'
"""

from __future__ import annotations

from typing import Any

import numpy as np

from regimeguard.data.loaders import Recording
from regimeguard.decision.base import DecisionResult, WindowEvidence
from regimeguard.signal.fft_features import compute_fft_features


def summarize_recording_profile(recording: Recording) -> dict[str, Any]:
    """Compute compact statistical and spectral summary for one `Recording`."""
    primary = recording.signals[:, 0]
    sample_slice = primary[: min(len(primary), 4096)]
    fft_info = compute_fft_features(sample_slice, sampling_rate_hz=recording.sampling_rate_hz, top_k=3)

    total_energy = float(np.sum(fft_info["amplitudes"] ** 2))
    top_peak_energy = float(sum(p["amplitude"] ** 2 for p in fft_info["top_peaks"]))
    periodicity_ratio = top_peak_energy / total_energy if total_energy > 1e-12 else 0.0

    return {
        "recording_id": recording.recording_id,
        "dataset": recording.dataset,
        "sampling_rate_hz": float(recording.sampling_rate_hz),
        "n_samples": int(recording.signals.shape[0]),
        "n_channels": int(recording.signals.shape[1]),
        "channel_names": list(recording.channel_names),
        "rms": round(float(fft_info["rms"]), 5),
        "dominant_freq_hz": round(float(fft_info["dominant_freq"]), 2),
        "spectral_centroid_hz": round(float(fft_info["spectral_centroid"]), 2),
        "periodicity_ratio": round(float(periodicity_ratio), 4),
        "rpm": recording.rpm,
    }


def recommend_method(
    profile: dict[str, Any],
    high_rate_threshold_hz: float = 500.0,
) -> dict[str, Any]:
    """Select `'fft'` for high-rate periodic vibration or `'zscore'` for low-rate multi-sensor."""
    fs = float(profile.get("sampling_rate_hz", 1.0))
    n_channels = int(profile.get("n_channels", 1))
    periodicity = float(profile.get("periodicity_ratio", 0.0))

    if fs >= high_rate_threshold_hz or (fs >= 100.0 and periodicity >= 0.25):
        return {
            "method": "fft",
            "reason": (
                f"High sampling rate ({fs:.1f} Hz) with periodic vibration profile "
                f"(periodicity={periodicity:.2f}); FFT + Hilbert envelope captures bearing harmonics."
            ),
        }
    return {
        "method": "zscore",
        "reason": (
            f"Low sampling rate ({fs:.1f} Hz) across {n_channels} sensors; "
            "multi-channel z-score detects cross-sensor drift and spikes reliably."
        ),
    }


def diagnose_evidence(evidence: WindowEvidence, decision: DecisionResult) -> dict[str, Any]:
    """Produce structured fault/regime diagnosis for one flagged window."""
    top_defect = evidence.signal_stats.get("top_defect", "none")
    dom_freq = evidence.signal_stats.get("dominant_freq", 0.0)
    if decision.regime_status == "new_state":
        summary = (
            f"Operating state shift detected (regime distance={evidence.regime_match.distance:.2f}) "
            "without strong bearing defect modulation; treat as candidate normal regime."
        )
    elif evidence.method_used == "fft":
        summary = (
            f"Elevated bearing fault energy (defect_ratio={evidence.defect_energy_ratio:.3f}, "
            f"top_defect={top_defect}, dominant_freq={dom_freq} Hz)."
        )
    else:
        summary = (
            f"Multi-sensor excursion detected (z_max={evidence.zscore_max:.2f}, "
            f"z_mean={evidence.zscore_mean:.2f})."
        )
    return {
        "window_index": evidence.window_index,
        "regime_status": decision.regime_status,
        "severity": decision.severity,
        "top_defect": top_defect,
        "summary": summary,
        "cached": False,
    }


def recommend_action(decision: DecisionResult, diagnosis: dict[str, Any]) -> dict[str, Any]:
    """Map `DecisionResult` severity and confidence to workflow action branch."""
    if decision.regime_status == "known_state" and not decision.needs_human_review:
        branch = "auto_log"
        detail = "Log healthy baseline telemetry; no operator alert needed."
    elif decision.severity >= 0.75 or (decision.needs_human_review and decision.confidence < 0.70):
        branch = "human_approval"
        detail = f"Pause for human inspection: {diagnosis.get('summary', decision.rationale)}"
    else:
        branch = "notify"
        detail = f"Notify maintenance channel: {diagnosis.get('summary', decision.rationale)}"

    return {
        "action": branch,
        "severity": decision.severity,
        "confidence": decision.confidence,
        "needs_human_review": decision.needs_human_review,
        "detail": detail,
    }
