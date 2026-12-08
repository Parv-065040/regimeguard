"""Try Your Own Data page: upload CSV telemetry and run RegimeGuard offline analysis."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from lib.analysis import analyze_recording, compute_window_spectrum
from lib.data import ensure_src_on_path
from lib.theme import PALETTE, STATE_COLORS, STATE_LABELS, render_footer, render_kpi_card, render_page_header

ensure_src_on_path()
from regimeguard.data.loaders import Recording

MAX_UPLOAD_BYTES = 5 * 1024 * 1024


def render() -> None:
    """Render the Try Your Own Data page."""
    render_page_header(
        "Try Your Own Data",
        "Upload a sensor CSV (up to 5 MB), specify sampling rate, and inspect RegimeGuard's Strategist and detector output.",
    )

    uploaded = st.file_uploader("Upload sensor CSV file", type=["csv"], accept_multiple_files=False)
    if uploaded is None:
        st.info("Upload a comma- or semicolon-delimited CSV containing at least one numeric sensor column.")
        render_footer()
        return

    if uploaded.size > MAX_UPLOAD_BYTES:
        st.error(f"Uploaded file is {uploaded.size / (1024*1024):.2f} MB (limit is 5.00 MB).")
        render_footer()
        return

    try:
        df = pd.read_csv(uploaded, sep=None, engine="python")
    except Exception as exc:
        st.error(f"Could not parse CSV file: {exc}")
        render_footer()
        return

    num_cols = [c for c in df.select_dtypes(include="number").columns if c.lower() not in {"anomaly", "changepoint", "label"}]
    if not num_cols:
        st.error("No numeric sensor columns found in the uploaded CSV.")
        render_footer()
        return

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        selected_cols = st.multiselect("Sensor columns", options=num_cols, default=num_cols[: min(4, len(num_cols))])
    with c2:
        fs = st.number_input("Sampling rate (Hz)", min_value=0.1, max_value=100000.0, value=12000.0 if len(df) > 2000 else 1.0)
    with c3:
        rpm = st.number_input("Shaft RPM (if rotating)", min_value=0.0, max_value=30000.0, value=1797.0 if fs >= 500.0 else 0.0)
    with c4:
        default_win = 1024 if fs >= 500.0 and len(df) >= 1024 else min(60, max(10, len(df) // 4))
        win_size = st.number_input("Window size (samples)", min_value=8, max_value=max(8, len(df)), value=int(default_win))

    if not selected_cols:
        st.warning("Select at least one numeric column to run analysis.")
        render_footer()
        return

    clean_df = df[selected_cols].dropna()
    if len(clean_df) < int(win_size):
        st.error(f"Not enough valid numeric rows ({len(clean_df)}) for window size {int(win_size)}.")
        render_footer()
        return

    signals = clean_df.to_numpy(dtype=np.float64)
    fit_len = max(int(win_size), len(signals) // 4)
    ref_rec = Recording(
        recording_id="uploaded_baseline_prefix",
        dataset="custom",
        sampling_rate_hz=float(fs),
        channel_names=list(selected_cols),
        signals=signals[:fit_len],
        regime_label="initial_baseline",
        rpm=float(rpm) if rpm > 0 else None,
    )
    target_rec = Recording(
        recording_id=uploaded.name,
        dataset="custom",
        sampling_rate_hz=float(fs),
        channel_names=list(selected_cols),
        signals=signals,
        regime_label="uploaded",
        rpm=float(rpm) if rpm > 0 else None,
    )

    res = analyze_recording(
        recording=target_rec,
        reference_recordings=[ref_rec],
        window_size=int(win_size),
        step_size=int(win_size),
        zscore_threshold=3.5 if fs >= 500.0 else 5.0,
        defect_threshold=0.20,
        method_override="auto",
    )
    wdf = res["windows_df"]
    st.info(f"**Strategist Selected `{res['method_used'].upper()}`:** {res['strategist']['reason']}")

    n_anom = int((wdf["regime_status"] == "anomaly").sum())
    m1, m2, m3, m4 = st.columns(4)
    with m1:
        render_kpi_card("Windows Analyzed", str(len(wdf)), f"{len(signals)} samples")
    with m2:
        render_kpi_card("Flagged Anomalies", str(n_anom), f"{100.0 * n_anom / max(1, len(wdf)):.1f}%")
    with m3:
        verdict = "anomaly" if n_anom > 0 else ("new_state" if (wdf["regime_status"] == "new_state").any() else "known_state")
        render_kpi_card("Overall Verdict", STATE_LABELS[verdict], accent=STATE_COLORS[verdict])
    with m4:
        render_kpi_card("Compute Time", f"{res['compute_time_ms']:.1f} ms")

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=wdf["window_index"],
            y=wdf["score"],
            mode="lines+markers",
            name="Anomaly Score",
            line={"color": PALETTE["cyan"]},
            marker={"color": [STATE_COLORS[s] for s in wdf["regime_status"]], "size": 8},
        )
    )
    fig.update_layout(title="Per-Window Anomaly Score", xaxis_title="Window Index", yaxis_title="Score", height=290)
    st.plotly_chart(fig, use_container_width=True)

    spec = compute_window_spectrum(signals[: int(win_size), 0], float(fs), float(rpm) if rpm > 0 else None)
    fig_sp = go.Figure()
    fig_sp.add_trace(go.Scatter(x=spec["freqs"], y=spec["amplitudes"], mode="lines", line={"color": PALETTE["teal"]}))
    fig_sp.update_layout(title="Window #0 Amplitude Spectrum", xaxis_title="Frequency (Hz)", yaxis_title="Amplitude", height=260)
    st.plotly_chart(fig_sp, use_container_width=True)

    st.dataframe(wdf, use_container_width=True, hide_index=True)
    st.download_button(
        "Download Analysis Results CSV",
        data=wdf.to_csv(index=False).encode("utf-8"),
        file_name=f"regimeguard_{uploaded.name}_results.csv",
        mime="text/csv",
    )
    render_footer()
