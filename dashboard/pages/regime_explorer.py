"""Regime Explorer page: 2D and 3D PCA of window fingerprint features."""

from __future__ import annotations

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from lib.analysis import compute_regime_pca
from lib.data import list_bundled_samples, load_cwru_reference_recordings, load_sample_recording
from lib.theme import PALETTE, STATE_COLORS, render_footer, render_page_header


@st.cache_data(show_spinner=False)
def _cached_pca(distance_threshold: float) -> dict:
    samples = [s for s in list_bundled_samples() if s["dataset"] == "cwru"]
    recs = [load_sample_recording(s["id"]) for s in samples]
    refs = load_cwru_reference_recordings()
    return compute_regime_pca(recs, refs, window_size=2048, distance_threshold=distance_threshold)


def render() -> None:
    """Render the Regime Explorer page."""
    render_page_header(
        "Regime Explorer",
        "Visualize how RegimeGuard separates healthy load shifts (new states) from bearing faults in PCA feature space.",
    )

    c1, c2, c3 = st.columns(3)
    with c1:
        view_3d = st.toggle("3D PCA View", value=False)
    with c2:
        color_by = st.selectbox("Color windows by", options=["verdict", "recording_id"], index=0)
    with c3:
        dist_thresh = st.slider("Regime distance threshold", 1.0, 5.0, 2.5, 0.25)

    pca_res = _cached_pca(dist_thresh)
    wdf = pca_res["windows"]
    cdf = pca_res["centroids"]

    recordings = sorted(wdf["recording_id"].unique().tolist())
    highlight_rec = st.selectbox("Highlight recording (optional)", options=["All"] + recordings, index=0)
    if highlight_rec != "All":
        wdf = wdf.copy()
        wdf["opacity"] = wdf["recording_id"].apply(lambda r: 1.0 if r == highlight_rec else 0.18)
    else:
        wdf = wdf.copy()
        wdf["opacity"] = 0.85

    color_map = STATE_COLORS if color_by == "verdict" else None
    if view_3d:
        fig = px.scatter_3d(
            wdf,
            x="pc1",
            y="pc2",
            z="pc3",
            color=color_by,
            color_discrete_map=color_map,
            hover_data=["recording_id", "window_index", "matched_regime", "distance"],
            title="3D PCA of CWRU Regime Fingerprints",
        )
        fig.add_trace(
            go.Scatter3d(
                x=cdf["pc1"],
                y=cdf["pc2"],
                z=cdf["pc3"],
                mode="markers+text",
                text=cdf["regime"],
                name="Learned Centroids",
                marker={"size": 9, "color": PALETTE["amber"], "symbol": "diamond"},
            )
        )
    else:
        fig = px.scatter(
            wdf,
            x="pc1",
            y="pc2",
            color=color_by,
            color_discrete_map=color_map,
            hover_data=["recording_id", "window_index", "matched_regime", "distance"],
            title="2D PCA of CWRU Regime Fingerprints & Learned Centroids",
        )
        fig.add_trace(
            go.Scatter(
                x=cdf["pc1"],
                y=cdf["pc2"],
                mode="markers+text",
                text=cdf["regime"],
                textposition="top center",
                name="Learned Centroids",
                marker={"size": 14, "color": PALETTE["amber"], "symbol": "star"},
            )
        )
    fig.update_layout(height=520)
    st.plotly_chart(fig, use_container_width=True)

    st.info(
        "**Why a new load is a new state, not an anomaly:** Normal 3 hp operation shifts RMS and shaft speed "
        "outside the 0–2 hp centroids (`distance > threshold`), so RegimeGuard flags it as `new_state` for review "
        "rather than raising a false bearing-fault alarm."
    )
    render_footer()
