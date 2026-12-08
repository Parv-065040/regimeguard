"""Signal analysis and regime-aware scoring wrappers using `regimeguard` modules."""

from __future__ import annotations

import time
from typing import Any

import numpy as np
import pandas as pd
from scipy.signal import hilbert, spectrogram

from lib.data import ensure_src_on_path

ensure_src_on_path()

from regimeguard.agents.tools import recommend_method, summarize_recording_profile
from regimeguard.data.loaders import Recording
from regimeguard.decision.base import WindowEvidence
from regimeguard.decision.heuristic_backend import HeuristicDecisionEngine
from regimeguard.regime.fingerprint import RegimeFingerprinter
from regimeguard.signal.envelope import _bandpass_filter, compute_envelope_features
from regimeguard.signal.fft_features import compute_fft_features
from regimeguard.signal.windows import make_windows
from regimeguard.signal.zscore import ZScoreDetector


def _prepare_skab_reference(recording: Recording) -> tuple[Recording, int]:
    """Mirror `D08`: fit SKAB baseline on initial normal prefix before first anomaly."""
    if recording.labels is not None and np.any(recording.labels == 1):
        first_anom = int(np.argmax(recording.labels == 1))
    else:
        first_anom = min(300, len(recording.signals))
    fit_end = max(30, min(300, first_anom))
    ref = Recording(
        recording_id=f"{recording.recording_id}_prefix",
        dataset=recording.dataset,
        sampling_rate_hz=recording.sampling_rate_hz,
        channel_names=recording.channel_names,
        signals=recording.signals[:fit_end],
        labels=np.zeros(fit_end, dtype=np.int64),
        regime_label="normal_prefix",
        rpm=recording.rpm,
    )
    return ref, fit_end


def analyze_recording(
    recording: Recording,
    reference_recordings: list[Recording],
    window_size: int,
    step_size: int,
    zscore_threshold: float,
    defect_threshold: float,
    method_override: str = "auto",
    distance_threshold: float = 2.5,
) -> dict[str, Any]:
    """Run RegimeGuard strategist, regime fingerprinter, and System One on a recording."""
    t0 = time.perf_counter()
    profile = summarize_recording_profile(recording)
    strategist = recommend_method(profile)
    method_used = strategist["method"] if method_override == "auto" else method_override

    target = recording
    refs = reference_recordings
    if recording.dataset == "skab" and not reference_recordings:
        skab_ref, fit_end = _prepare_skab_reference(recording)
        refs = [skab_ref]
        if len(recording.signals) > fit_end + window_size:
            target = Recording(
                recording_id=recording.recording_id,
                dataset=recording.dataset,
                sampling_rate_hz=recording.sampling_rate_hz,
                channel_names=recording.channel_names,
                signals=recording.signals[fit_end:],
                labels=recording.labels[fit_end:] if recording.labels is not None else None,
                regime_label=recording.regime_label,
                rpm=recording.rpm,
            )

    if not refs:
        refs = [target]

    global_z = ZScoreDetector().fit(np.vstack([r.signals for r in refs]))
    per_regime_z: dict[str, ZScoreDetector] = {}
    labeled_windows: dict[str, list[np.ndarray]] = {}
    for idx, ref in enumerate(refs):
        rname = ref.regime_label or f"regime_{idx}"
        per_regime_z[rname] = ZScoreDetector().fit(ref.signals)
        ref_slices = make_windows(ref.signals, window_size=window_size, step_size=step_size, pad_short=True)
        labeled_windows.setdefault(rname, []).extend(s.data[:, 0] for s in ref_slices)

    fp = RegimeFingerprinter(distance_threshold=distance_threshold).fit(
        labeled_windows, sampling_rate_hz=target.sampling_rate_hz
    )
    engine = HeuristicDecisionEngine(
        {
            "zscore_anomaly_threshold": zscore_threshold,
            "defect_energy_anomaly_threshold": defect_threshold,
        }
    )

    slices = make_windows(target.signals, window_size=window_size, step_size=step_size, pad_short=True)
    rows: list[dict[str, Any]] = []
    defect_freqs_hz: dict[str, float] = {}

    for sl in slices:
        rm = fp.match(sl.data[:, 0], sampling_rate_hz=target.sampling_rate_hz)
        z_det = per_regime_z.get(rm.regime_name or "", global_z)
        z_res = z_det.score_window(sl.data)

        defect_ratio = 0.0
        dom_freq = 0.0
        rms = float(np.sqrt(np.mean(sl.data[:, 0] ** 2)))
        if method_used == "fft":
            fft_res = compute_fft_features(sl.data[:, 0], target.sampling_rate_hz, top_k=3)
            dom_freq = float(fft_res["dominant_freq"])
            rms = float(fft_res["rms"])
            if target.sampling_rate_hz >= 500.0:
                env = compute_envelope_features(sl.data[:, 0], target.sampling_rate_hz, target.rpm)
                defect_ratio = float(env["defect_energy_ratio"])
                defect_freqs_hz = env["defect_frequencies_hz"]

        evidence = WindowEvidence(
            window_index=sl.index,
            start_sample=sl.start_sample,
            end_sample=sl.end_sample,
            zscore_max=float(z_res["max_abs_z"]),
            zscore_mean=float(z_res["mean_abs_z"]),
            defect_energy_ratio=defect_ratio,
            regime_match=rm,
            method_used=method_used,
            signal_stats={"rms": rms, "dominant_freq": dom_freq},
        )
        decision = engine.evaluate_window(evidence)
        score = defect_ratio if method_used == "fft" and target.sampling_rate_hz >= 500.0 else float(z_res["max_abs_z"])
        ground_truth = (
            int(np.max(target.labels[sl.start_sample : sl.end_sample]))
            if target.labels is not None
            else None
        )
        rows.append(
            {
                "window_index": sl.index,
                "start_sample": sl.start_sample,
                "end_sample": sl.end_sample,
                "regime_status": decision.regime_status,
                "severity": decision.severity,
                "confidence": decision.confidence,
                "regime_name": rm.regime_name or "unseen",
                "regime_distance": round(float(rm.distance), 4),
                "zscore_max": round(float(z_res["max_abs_z"]), 4),
                "zscore_mean": round(float(z_res["mean_abs_z"]), 4),
                "defect_energy_ratio": round(defect_ratio, 4),
                "score": round(float(score), 4),
                "rms": round(rms, 5),
                "dominant_freq_hz": round(dom_freq, 2),
                "rationale": decision.rationale,
                "ground_truth": ground_truth,
            }
        )

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "profile": profile,
        "strategist": strategist,
        "method_used": method_used,
        "windows_df": pd.DataFrame(rows),
        "target_signals": target.signals,
        "sampling_rate_hz": target.sampling_rate_hz,
        "rpm": target.rpm,
        "defect_freqs_hz": defect_freqs_hz,
        "compute_time_ms": round(elapsed_ms, 1),
    }


def compute_window_spectrum(
    signal_1d: np.ndarray,
    sampling_rate_hz: float,
    rpm: float | None = None,
) -> dict[str, Any]:
    """Compute amplitude spectrum, Hilbert envelope spectrum, and spectrogram for one window."""
    samples = np.asarray(signal_1d, dtype=np.float64).reshape(-1)
    fft_res = compute_fft_features(samples, sampling_rate_hz=sampling_rate_hz, top_k=5)

    # Hilbert envelope spectrum
    if sampling_rate_hz >= 500.0:
        filtered = _bandpass_filter(samples, sampling_rate_hz, (500.0, 5000.0))
    else:
        filtered = samples - np.mean(samples)
    envelope = np.abs(hilbert(filtered))
    env_ac = envelope - np.mean(envelope)
    win = np.hanning(len(env_ac))
    gain = max(float(np.sum(win)) / 2.0, 1e-12)
    env_amp = np.abs(np.fft.rfft(env_ac * win)) / gain
    env_freqs = np.fft.rfftfreq(len(env_ac), d=1.0 / sampling_rate_hz)

    env_info = compute_envelope_features(samples, sampling_rate_hz, rpm) if sampling_rate_hz >= 500.0 else {}

    nperseg = min(256, max(16, len(samples) // 8))
    noverlap = nperseg // 2
    spec_f, spec_t, spec_sxx = spectrogram(samples, fs=sampling_rate_hz, nperseg=nperseg, noverlap=noverlap)

    return {
        "freqs": fft_res["freqs"],
        "amplitudes": fft_res["amplitudes"],
        "env_freqs": env_freqs,
        "env_amplitudes": env_amp,
        "defect_frequencies_hz": env_info.get("defect_frequencies_hz", {}),
        "spec_freqs": spec_f,
        "spec_times": spec_t,
        "spec_power": 10.0 * np.log10(np.maximum(spec_sxx, 1e-12)),
    }


def compute_threshold_what_if(
    scores: np.ndarray,
    labels: np.ndarray,
    threshold: float,
) -> dict[str, Any]:
    """Compute confusion matrix, precision, recall, FAR, and PR curve for a threshold."""
    sc = np.asarray(scores, dtype=np.float64)
    yt = np.asarray(labels, dtype=np.int64)
    yp = (sc >= threshold).astype(np.int64)

    tp = int(np.sum((yp == 1) & (yt == 1)))
    fp = int(np.sum((yp == 1) & (yt == 0)))
    tn = int(np.sum((yp == 0) & (yt == 0)))
    fn = int(np.sum((yp == 0) & (yt == 1)))

    prec = tp / max(tp + fp, 1)
    rec = tp / max(tp + fn, 1)
    far = fp / max(fp + tn, 1)
    f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0

    # Sweep thresholds for PR curve
    grid = np.linspace(float(np.min(sc)) if len(sc) else 0.0, float(np.max(sc)) + 1e-6 if len(sc) else 1.0, 40)
    pr_points = []
    for th in grid:
        p_arr = (sc >= th).astype(np.int64)
        tp_i = int(np.sum((p_arr == 1) & (yt == 1)))
        fp_i = int(np.sum((p_arr == 1) & (yt == 0)))
        fn_i = int(np.sum((p_arr == 0) & (yt == 1)))
        pr_points.append(
            {
                "threshold": float(th),
                "precision": tp_i / max(tp_i + fp_i, 1),
                "recall": tp_i / max(tp_i + fn_i, 1),
            }
        )

    return {
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "false_alarm_rate": round(far, 4),
        "f1": round(f1, 4),
        "pr_curve": pd.DataFrame(pr_points),
    }


def compute_regime_pca(
    recordings: list[Recording],
    reference_recordings: list[Recording],
    window_size: int = 2048,
    distance_threshold: float = 2.5,
) -> dict[str, Any]:
    """Compute 2D/3D PCA coordinates of regime fingerprint vectors across recordings."""
    refs = reference_recordings or recordings[:1]
    labeled_windows: dict[str, list[np.ndarray]] = {}
    for idx, r in enumerate(refs):
        rname = r.regime_label or f"regime_{idx}"
        slices = make_windows(r.signals, window_size=window_size, step_size=window_size, pad_short=True)
        labeled_windows.setdefault(rname, []).extend(s.data[:, 0] for s in slices)

    fp = RegimeFingerprinter(distance_threshold=distance_threshold).fit(
        labeled_windows, sampling_rate_hz=refs[0].sampling_rate_hz
    )

    rows: list[dict[str, Any]] = []
    vecs: list[np.ndarray] = []
    for rec in recordings:
        slices = make_windows(rec.signals, window_size=window_size, step_size=window_size, pad_short=True)
        for sl in slices:
            rm = fp.match(sl.data[:, 0], sampling_rate_hz=rec.sampling_rate_hz)
            norm_vec = (rm.feature_vector - fp.mean_) / fp.scale_
            vecs.append(norm_vec)
            verdict = "known_state" if rm.is_known else ("anomaly" if (rec.labels is not None and np.max(rec.labels[sl.start_sample:sl.end_sample]) == 1) else "new_state")
            rows.append(
                {
                    "recording_id": rec.recording_id,
                    "window_index": sl.index,
                    "verdict": verdict,
                    "matched_regime": rm.regime_name or "unseen",
                    "distance": round(float(rm.distance), 4),
                }
            )

    mat = np.vstack(vecs)
    centered = mat - np.mean(mat, axis=0)
    _, _, vt = np.linalg.svd(centered, full_matrices=False)
    proj = centered @ vt[:3].T

    df = pd.DataFrame(rows)
    df["pc1"] = proj[:, 0]
    df["pc2"] = proj[:, 1] if proj.shape[1] > 1 else 0.0
    df["pc3"] = proj[:, 2] if proj.shape[1] > 2 else 0.0

    # Project learned centroids into the same PCA space
    centroid_rows = []
    for cname, cvec in fp.centroids_.items():
        c_proj = (cvec - np.mean(mat, axis=0)) @ vt[:3].T
        centroid_rows.append(
            {
                "regime": cname,
                "pc1": float(c_proj[0]),
                "pc2": float(c_proj[1]) if len(c_proj) > 1 else 0.0,
                "pc3": float(c_proj[2]) if len(c_proj) > 2 else 0.0,
            }
        )

    return {"windows": df, "centroids": pd.DataFrame(centroid_rows), "distance_threshold": distance_threshold}
