"""Live Analysis page: interactive signal inspection on bundled real recordings."""

from __future__ import annotations

import numpy as np
import plotly.graph_objects as go
import streamlit as st

from lib.analysis import analyze_recording, compute_window_spectrum
from lib.data import (
    get_repo_root,
    list_bundled_samples,
    load_config_dict,
    load_cwru_reference_recordings,
    load_sample_recording,
)
from lib.theme import (
    PALETTE,
    STATE_COLORS,
    STATE_LABELS,
    render_footer,
    render_kpi_card,
    render_page_header,
    status_badge_html,
)


@st.cache_data(show_spinner=False)
def _cached_analysis(
    sample_id: str,
    window_size: int,
    step_size: int,
    zscore_threshold: float,
    defect_threshold: float,
    method_override: str,
) -> dict:
    """Run and cache RegimeGuard analysis for a bundled sample."""
    rec = load_sample_recording(sample_id)
    refs = load_cwru_reference_recordings() if rec.dataset == "cwru" else []
    return analyze_recording(
        recording=rec,
        reference_recordings=refs,
        window_size=window_size,
        step_size=step_size,
        zscore_threshold=zscore_threshold,
        defect_threshold=defect_threshold,
        method_override=method_override,
    )


def _add_defect_markers(fig: go.Figure, defect_freqs: dict[str, float], max_freq: float) -> None:
    """Overlay 1x and 2x bearing defect frequency markers on a spectrum figure."""
    marker_colors = {
        "inner_race": PALETTE["red"],
        "outer_race": PALETTE["amber"],
        "ball_spin": PALETTE["violet"],
        "cage": PALETTE["cyan"],
    }
    for name, freq in defect_freqs.items():
        color = marker_colors.get(name, PALETTE["muted"])
        for harmonic in (1, 2):
            f_h = freq * harmonic
            if f_h <= max_freq:
                fig.add_vline(
                    x=f_h,
                    line_dash="dot" if harmonic == 2 else "dash",
                    line_color=color,
                    opacity=0.75,
                    annotation_text=f"{name} {harmonic}x" if harmonic == 1 else f"{harmonic}x",
                    annotation_position="top",
                    annotation_font_size=10,
                )


def render() -> None:
    """Render the Live Analysis page."""
    render_page_header(
        "Live Analysis",
        "Replay of recorded data: inspect strategist routing, spectral physics, and per-window verdicts.",
    )

    samples = list_bundled_samples()
    if not samples:
        st.error("No bundled samples found in `dashboard/samples/`.")
        render_footer()
        return

    cfg = load_config_dict()
    sig_cfg = cfg.get("signal", {})
    dec_cfg = cfg.get("decision", {})

    sample_options = {s["id"]: s["label"] for s in samples}
    default_idx = next((i for i, s in enumerate(samples) if "or007" in s["id"]), 0)

    ctrl_col1, ctrl_col2 = st.columns([2, 1])
    with ctrl_col1:
        sample_id = st.selectbox(
            "Select recorded sample (Replay of recorded data)",
            options=list(sample_options.keys()),
            index=default_idx,
            format_func=lambda k: sample_options[k],
        )
    with ctrl_col2:
        method_override = st.selectbox(
            "Method override",
            options=["auto", "fft", "zscore"],
            index=0,
            help="Use 'auto' to let the RegimeGuard Strategist choose based on sampling rate and periodicity.",
        )

    rec = load_sample_recording(sample_id)
    is_high_rate = rec.sampling_rate_hz >= 500.0

    c_sl1, c_sl2, c_sl3 = st.columns(3)
    with c_sl1:
        if is_high_rate:
            window_size = st.slider("Window size (samples)", 512, 4096, int(sig_cfg.get("cwru_window_size", 2048)), 512)
        else:
            window_size = st.slider("Window size (samples)", 20, 120, int(sig_cfg.get("skab_window_size", 60)), 10)
    with c_sl2:
        if is_high_rate:
            step_size = st.slider("Step size (samples)", 512, 4096, int(sig_cfg.get("cwru_step_size", 2048)), 512)
        else:
            step_size = st.slider("Step size (samples)", 10, 120, int(sig_cfg.get("skab_step_size", 30)), 10)
    with c_sl3:
        if is_high_rate:
            defect_threshold = st.slider(
                "Defect energy ratio threshold",
                0.05,
                0.50,
                float(dec_cfg.get("defect_energy_anomaly_threshold", 0.20)),
                0.01,
            )
            zscore_threshold = float(dec_cfg.get("zscore_anomaly_threshold", 3.5))
        else:
            zscore_threshold = st.slider(
                "Z-score threshold",
                1.5,
                10.0,
                float(dec_cfg.get("skab_zscore_anomaly_threshold", 5.0)),
                0.5,
            )
            defect_threshold = float(dec_cfg.get("defect_energy_anomaly_threshold", 0.20))

    result = _cached_analysis(
        sample_id=sample_id,
        window_size=window_size,
        step_size=step_size,
        zscore_threshold=zscore_threshold,
        defect_threshold=defect_threshold,
        method_override=method_override,
    )
    wdf = result["windows_df"]
    if wdf.empty:
        st.warning("No windows could be extracted with the current window size.")
        render_footer()
        return

    # Strategist explanation banner
    strat = result["strategist"]
    st.info(
        f"**Strategist Rule (`{result['method_used'].upper()}` selected"
        f"{' via override' if method_override != 'auto' else ''}):** {strat['reason']}"
    )

    # Top KPI metric row
    n_windows = len(wdf)
    n_anom = int((wdf["regime_status"] == "anomaly").sum())
    pct_anom = 100.0 * n_anom / max(n_windows, 1)
    if n_anom > 0:
        overall_verdict = "anomaly"
    elif (wdf["regime_status"] == "new_state").any():
        overall_verdict = "new_state"
    else:
        overall_verdict = "known_state"

    m1, m2, m3, m4, m5 = st.columns(5)
    with m1:
        render_kpi_card("Windows", str(n_windows), f"{rec.sampling_rate_hz:.0f} Hz")
    with m2:
        render_kpi_card("% Anomalous", f"{pct_anom:.1f}%", f"{n_anom} flagged")
    with m3:
        render_kpi_card("Regime Verdict", STATE_LABELS[overall_verdict], accent=STATE_COLORS[overall_verdict])
    with m4:
        render_kpi_card("Method Used", result["method_used"].upper(), "Strategist routed" if method_override == "auto" else "Manual override")
    with m5:
        render_kpi_card("Compute Time", f"{result['compute_time_ms']:.1f} ms", "CPU only")

    # Window scan cursor
    st.markdown("<div style='height: 0.6rem;'></div>", unsafe_allow_html=True)
    scan_idx = st.slider("Window scan cursor", 0, max(n_windows - 1, 0), 0, 1)
    cur_row = wdf.iloc[scan_idx]

    # Waveform with anomalous/new-state windows shaded
    sig_primary = result["target_signals"][:, 0]
    time_axis = np.arange(len(sig_primary)) / rec.sampling_rate_hz
    # Downsample waveform slightly for smooth browser rendering if very long
    stride_plot = max(1, len(sig_primary) // 6000)

    fig_wave = go.Figure()
    fig_wave.add_trace(
        go.Scatter(
            x=time_axis[::stride_plot],
            y=sig_primary[::stride_plot],
            mode="lines",
            name=rec.channel_names[0],
            line={"color": PALETTE["cyan"], "width": 1.1},
        )
    )
    for _, row in wdf.iterrows():
        status = row["regime_status"]
        if status in ("anomaly", "new_state"):
            fig_wave.add_vrect(
                x0=row["start_sample"] / rec.sampling_rate_hz,
                x1=row["end_sample"] / rec.sampling_rate_hz,
                fillcolor=STATE_COLORS[status],
                opacity=0.18,
                line_width=0,
            )
    # Highlight cursor window
    fig_wave.add_vrect(
        x0=cur_row["start_sample"] / rec.sampling_rate_hz,
        x1=cur_row["end_sample"] / rec.sampling_rate_hz,
        fillcolor=PALETTE["amber"],
        opacity=0.25,
        line_color=PALETTE["amber"],
        line_width=1.5,
    )
    fig_wave.update_layout(
        title="Time-Domain Waveform (shaded by verdict, cursor in amber)",
        xaxis_title="Time (s)",
        yaxis_title="Amplitude (g / sensor units)",
        height=280,
    )
    st.plotly_chart(fig_wave, use_container_width=True)

    # Cursor detail panel + Anomaly score timeline
    col_left, col_right = st.columns([2, 1])
    with col_left:
        thresh_val = defect_threshold if (result["method_used"] == "fft" and is_high_rate) else zscore_threshold
        score_label = "Defect Energy Ratio" if (result["method_used"] == "fft" and is_high_rate) else "Max |Z-Score|"
        fig_score = go.Figure()
        fig_score.add_trace(
            go.Scatter(
                x=wdf["window_index"],
                y=wdf["score"],
                mode="lines+markers",
                name=score_label,
                line={"color": PALETTE["cyan"], "width": 2},
                marker={"color": [STATE_COLORS[s] for s in wdf["regime_status"]], "size": 8},
                hovertext=[
                    f"Window {r['window_index']}<br>Status: {r['regime_status']}<br>"
                    f"Z-max: {r['zscore_max']:.2f}<br>Defect ratio: {r['defect_energy_ratio']:.3f}"
                    for _, r in wdf.iterrows()
                ],
                hoverinfo="text",
            )
        )
        fig_score.add_hline(
            y=thresh_val,
            line_dash="dash",
            line_color=PALETTE["amber"],
            annotation_text=f"Threshold ({thresh_val:.2f})",
        )
        fig_score.add_vline(x=scan_idx, line_color=PALETTE["amber"], line_width=1.5, opacity=0.7)
        fig_score.update_layout(
            title=f"Anomaly Score Timeline ({score_label})",
            xaxis_title="Window Index",
            yaxis_title=score_label,
            height=260,
        )
        st.plotly_chart(fig_score, use_container_width=True)

        # Verdict strip
        fig_strip = go.Figure()
        fig_strip.add_trace(
            go.Bar(
                x=wdf["window_index"],
                y=np.ones(len(wdf)),
                marker_color=[STATE_COLORS[s] for s in wdf["regime_status"]],
                hovertext=[f"Window {r['window_index']}: {r['regime_status']}" for _, r in wdf.iterrows()],
                hoverinfo="text",
                showlegend=False,
            )
        )
        fig_strip.update_layout(
            title="Per-Window Verdict Strip (Green=Known, Violet=New State, Red=Anomaly)",
            xaxis_title="Window Index",
            yaxis={"visible": False, "range": [0, 1]},
            height=130,
            margin={"t": 34, "b": 30, "l": 20, "r": 20},
            bargap=0.05,
        )
        st.plotly_chart(fig_strip, use_container_width=True)

    with col_right:
        st.markdown(
            f"""
            <div class="rg-card">
                <div class="rg-kpi-label">Selected Window #{int(cur_row['window_index'])}</div>
                <div style="margin: 0.4rem 0 0.8rem 0;">{status_badge_html(cur_row['regime_status'])}</div>
                <p style="font-size:0.9rem; margin:0.2rem 0;"><strong>Matched Regime:</strong> {cur_row['regime_name']}</p>
                <p style="font-size:0.9rem; margin:0.2rem 0;"><strong>Regime Distance:</strong> {cur_row['regime_distance']:.3f}</p>
                <p style="font-size:0.9rem; margin:0.2rem 0;"><strong>Max |Z-Score|:</strong> {cur_row['zscore_max']:.2f}</p>
                <p style="font-size:0.9rem; margin:0.2rem 0;"><strong>Defect Ratio:</strong> {cur_row['defect_energy_ratio']:.4f}</p>
                <p style="font-size:0.9rem; margin:0.2rem 0;"><strong>RMS:</strong> {cur_row['rms']:.5f}</p>
                <p style="font-size:0.9rem; margin:0.2rem 0;"><strong>Dominant Freq:</strong> {cur_row['dominant_freq_hz']:.1f} Hz</p>
                <p style="font-size:0.84rem; color:{PALETTE['muted']}; margin-top:0.6rem;">{cur_row['rationale']}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Spectral charts for the selected cursor window
    win_sig = sig_primary[int(cur_row["start_sample"]) : int(cur_row["end_sample"])]
    spec = compute_window_spectrum(win_sig, rec.sampling_rate_hz, rec.rpm)

    sp1, sp2 = st.columns(2)
    with sp1:
        fig_fft = go.Figure()
        fig_fft.add_trace(
            go.Scatter(
                x=spec["freqs"],
                y=spec["amplitudes"],
                mode="lines",
                name="Amplitude",
                line={"color": PALETTE["cyan"], "width": 1.5},
            )
        )
        if spec["defect_frequencies_hz"]:
            _add_defect_markers(fig_fft, spec["defect_frequencies_hz"], min(1500.0, float(spec["freqs"][-1])))
            fig_fft.update_xaxes(range=[0, min(1500.0, float(spec["freqs"][-1]))])
        fig_fft.update_layout(
            title=f"Amplitude Spectrum (Window #{int(cur_row['window_index'])})",
            xaxis_title="Frequency (Hz)",
            yaxis_title="Amplitude (g)",
            height=300,
        )
        st.plotly_chart(fig_fft, use_container_width=True)

    with sp2:
        fig_env = go.Figure()
        fig_env.add_trace(
            go.Scatter(
                x=spec["env_freqs"],
                y=spec["env_amplitudes"],
                mode="lines",
                name="Envelope",
                line={"color": PALETTE["violet"], "width": 1.5},
            )
        )
        if spec["defect_frequencies_hz"]:
            _add_defect_markers(fig_env, spec["defect_frequencies_hz"], min(500.0, float(spec["env_freqs"][-1])))
            fig_env.update_xaxes(range=[0, min(500.0, float(spec["env_freqs"][-1]))])
        fig_env.update_layout(
            title=f"Hilbert Envelope Spectrum (Window #{int(cur_row['window_index'])})",
            xaxis_title="Envelope Frequency (Hz)",
            yaxis_title="Envelope Amplitude",
            height=300,
        )
        st.plotly_chart(fig_env, use_container_width=True)

    # Spectrogram heatmap
    fig_sgram = go.Figure(
        data=go.Heatmap(
            x=spec["spec_times"],
            y=spec["spec_freqs"],
            z=spec["spec_power"],
            colorscale="Viridis",
            colorbar={"title": "Power (dB)"},
        )
    )
    fig_sgram.update_layout(
        title=f"Spectrogram (Window #{int(cur_row['window_index'])})",
        xaxis_title="Time within window (s)",
        yaxis_title="Frequency (Hz)",
        height=300,
    )
    st.plotly_chart(fig_sgram, use_container_width=True)

    fft_doc = get_repo_root() / "docs" / "FFT_LINE_BY_LINE.md"
    if fft_doc.exists():
        with st.expander("📖 Explain FFT Code Line-by-Line (Oral Defense / Viva Guide)"):
            st.markdown(fft_doc.read_text(encoding="utf-8"))

    render_footer()
