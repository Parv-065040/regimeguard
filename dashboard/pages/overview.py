"""Command Center page: executive overview, system mode pills, KPIs, and 4-layer architecture."""

from __future__ import annotations

import streamlit as st

from lib.data import get_environment_status, load_metrics, summarize_metrics_kpis
from lib.theme import PALETTE, mode_pill_html, render_footer, render_kpi_card, render_page_header


def render() -> None:
    """Render the Command Center page."""
    render_page_header(
        "Command Center",
        "Explainable industrial anomaly intelligence — separate normal operating shifts from true faults.",
    )

    env = get_environment_status()
    live_sess = st.session_state.get("streaming_session")
    sim_state = live_sess.simulator.state if live_sess is not None else "idle"
    gemini_pill = (
        mode_pill_html(f"Gemini Key: Configured ({env['gemini_model_env']})", PALETTE["teal"])
        if env["gemini_key_configured"]
        else mode_pill_html("Gemini Key: Not Set (Offline Fallback)", PALETTE["amber"])
    )
    sim_pill = mode_pill_html(f"Live Simulator: {sim_state.upper()}", PALETTE["cyan"])
    st.markdown(f"{sim_pill} {gemini_pill}", unsafe_allow_html=True)
    st.markdown("<div style='height: 0.6rem;'></div>", unsafe_allow_html=True)

    st.markdown(
        """
        <div class="rg-hero">
            <h1>A machine changing load is not a fault.</h1>
            <p>
                Conventional threshold alarms trigger false alerts whenever speed or load changes.
                <strong>RegimeGuard</strong> fingerprints the operating regime first, routes each signal
                to the physics-appropriate detector (Hilbert envelope FFT for 12 kHz vibration vs.
                multi-channel z-score for ~1 Hz telemetry), and escalates confirmed incidents through
                CrewAI agents and n8n human-approval workflows.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    df = load_metrics()
    if df.empty:
        st.warning("`results/metrics.csv` was not found. Run evaluation to populate benchmark KPIs.")
    else:
        kpis = summarize_metrics_kpis(df)
        st.subheader("Measured Evaluation Benchmarks (`results/metrics.csv`)")
        col_a, col_b, col_c = st.columns(3)
        with col_a:
            z_fa = kpis["zscore_load_change_fa"]
            render_kpi_card(
                "Load-Change False Alarms (Z-Score Only)",
                str(z_fa) if z_fa is not None else "N/A",
                "Measured across CWRU load-shift tests",
                accent=PALETTE["red"],
            )
        with col_b:
            r_fa = kpis["regime_aware_load_change_fa"]
            render_kpi_card(
                "Load-Change False Alarms (Regime-Aware)",
                str(r_fa) if r_fa is not None else "N/A",
                "Operating state verified before alerting",
                accent=PALETTE["green"],
            )
        with col_c:
            render_kpi_card(
                "Evaluated Dataset Groups",
                str(len(kpis["datasets"])),
                ", ".join(kpis["datasets"]),
                accent=PALETTE["cyan"],
            )

        st.markdown("<div style='height: 0.75rem;'></div>", unsafe_allow_html=True)
        ds_list = kpis["datasets"]
        if ds_list:
            cols = st.columns(len(ds_list))
            for idx, ds in enumerate(ds_list):
                best = kpis["best_per_dataset"].get(ds)
                base_f1 = kpis["baseline_always_alarm"].get(ds)
                with cols[idx]:
                    if best:
                        delta = f"Best: {best['method']}"
                        if base_f1 is not None:
                            delta += f" | Always-alarm: {base_f1:.3f}"
                        render_kpi_card(f"Best F1 · {ds}", f"{best['f1']:.4f}", delta, accent=PALETTE["teal"])
                    else:
                        render_kpi_card(f"Best F1 · {ds}", "N/A", "")

    st.subheader("Four-Layer Architecture")
    st.graphviz_chart(
        f"""
        digraph RegimeGuard {{
            rankdir=LR;
            bgcolor="transparent";
            node [shape=box, style="rounded,filled", fontname="Inter, sans-serif", fontsize=11,
                  fillcolor="{PALETTE['panel']}", color="{PALETTE['border']}", fontcolor="{PALETTE['text']}"];
            edge [color="{PALETTE['teal']}", penwidth=1.6];

            signal [label="1. Signal & Regime Layer\\nWindowing · Z-Score · FFT\\nHilbert Envelope · Fingerprint"];
            strategy [label="2. Strategy Layer\\nProfiler & Strategist\\nRoutes FFT vs Z-Score"];
            decision [label="3. Decision Layer (System 1)\\nKnown State · New State · Anomaly\\nHeuristic / Laya Backend"];
            action [label="4. Action & Audit Layer\\nDiagnostician · ActionPlanner\\nn8n Approval / Local Sink"];

            signal -> strategy -> decision -> action;
        }}
        """,
        use_container_width=True,
    )

    render_footer()
