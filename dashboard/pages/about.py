"""About & Configuration page: architecture, licenses, safe config inspection, and Superpowers trail."""

from __future__ import annotations

import streamlit as st

from lib.data import get_environment_status, get_repo_root
from lib.theme import PALETTE, mode_pill_html, render_footer, render_page_header


def render() -> None:
    """Render the About & System Configuration page."""
    render_page_header(
        "About & System Configuration",
        "Architecture reference, dataset licenses, scientific limitations, and safe environment status.",
    )

    env = get_environment_status()
    st.subheader("Safe Environment & Integration Status")
    p1 = (
        mode_pill_html("GEMINI_API_KEY: Configured (hidden)", PALETTE["green"])
        if env["gemini_key_configured"]
        else mode_pill_html("GEMINI_API_KEY: Not Configured", PALETTE["amber"])
    )
    p2 = mode_pill_html(f"Default Gemini Model: {env['gemini_model_env']}", PALETTE["cyan"])
    p3 = mode_pill_html(f"n8n Endpoint: {env['n8n_webhook_url']}", PALETTE["teal"])
    st.markdown(f"{p1} {p2} {p3}", unsafe_allow_html=True)
    st.caption("API keys and secrets are never displayed, logged, or stored in run artifacts.")

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Datasets & Licenses")
        st.markdown(
            """
            - **CWRU Bearing Data Center** (Case Western Reserve University): 12 kHz drive-end vibration recordings across 0–3 hp motor loads and seeded inner-race, ball, and outer-race faults.
            - **SKAB — Skoltech Anomaly Benchmark** (`GPL-3.0`): ~1 Hz multi-sensor water-circulation testbed recordings across valve and pump fault experiments.
            - **RegimeGuard Source Code**: `MIT` License.
            """
        )
    with col2:
        st.subheader("Scientific Integrity & Limitations")
        st.markdown(
            """
            - **Sampling-Rate Physics**: FFT and Hilbert envelope demodulation require high-rate vibration data (≥500 Hz, e.g. 12 kHz CWRU) and are never applied meaningfully to ~1 Hz SKAB streams.
            - **Weak Ball-Fault Recall**: Rolling-element ball faults exhibit intermittent modulation in the 500–5,000 Hz passband (`cwru_ball_recall = 0.0169–0.0508`).
            - **SKAB Baseline Drift**: Cross-run baseline drift requires per-run initial normal segment fitting; held-out odd-file evaluation (`skab_heldout`) achieves `F1 = 0.7928` with `FAR = 0.6117`.
            """
        )

    root = get_repo_root()
    trail_dir = root / "docs" / "superpowers-trail"
    if trail_dir.exists():
        st.subheader("Superpowers Engineering Evidence Trail (`docs/superpowers-trail/`)")
        files = sorted([p.name for p in trail_dir.iterdir() if p.is_file()])
        st.markdown("\n".join(f"- `{fname}`" for fname in files))

    arch_path = root / "docs" / "ARCHITECTURE.md"
    if arch_path.exists():
        with st.expander("Full Architecture Specification (`docs/ARCHITECTURE.md`)"):
            st.markdown(arch_path.read_text(encoding="utf-8"))

    render_footer()
