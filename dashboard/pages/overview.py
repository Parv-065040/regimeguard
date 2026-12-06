"""Overview page: pitch, dynamic KPIs from metrics.csv, and 4-layer pipeline diagram."""

from __future__ import annotations

import streamlit as st

from lib.data import load_metrics, summarize_metrics_kpis
from lib.theme import PALETTE, render_footer, render_kpi_card, render_page_header


def render() -> None:
    """Render the Overview page."""
    render_page_header(
        "Overview",
        "Regime-aware predictive maintenance: separate normal load shifts from real machine faults.",
    )

    st.markdown(
        """
        <div class="rg-hero">
            <h1>A machine changing load is not a fault.</h1>
            <p>
                Standard threshold alarms fire whenever vibration amplitude or sensor levels shift—even during
                healthy load changes (such as a motor stepping from 0 hp to 3 hp).
                <strong>RegimeGuard</strong> checks the operating state first using spectral fingerprinting,
                routes each signal to the right detector, and only raises fault alerts when defect physics
                or multi-sensor anomalies confirm a real problem.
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
        st.subheader("Measured Benchmark Highlights")

        # Row 1: Load-change false alarms comparison + dataset count
        col_a, col_b, col_c = st.columns(3)
        with col_a:
            z_fa = kpis["zscore_load_change_fa"]
            render_kpi_card(
                "Load-Change False Alarms (Z-Score Only)",
                str(z_fa) if z_fa is not None else "N/A",
                "Total across benchmark datasets",
                accent=PALETTE["red"],
            )
        with col_b:
            r_fa = kpis["regime_aware_load_change_fa"]
            render_kpi_card(
                "Load-Change False Alarms (Regime-Aware)",
                str(r_fa) if r_fa is not None else "N/A",
                "Operating state checked before alerting",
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

        # Row 2: Best F1 per dataset (generic loop, no hard-coded dataset names)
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
                            delta += f" | Always-alarm F1: {base_f1:.3f}"
                        render_kpi_card(
                            f"Best F1 · {ds}",
                            f"{best['f1']:.4f}",
                            delta,
                            accent=PALETTE["cyan"],
                        )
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
            edge [color="{PALETTE['cyan']}", penwidth=1.6];

            signal [label="1. Signal Layer\\nWindowing · Z-Score · FFT\\nHilbert Envelope · Fingerprint"];
            strategy [label="2. Strategy Layer\\nProfiler & Strategist\\nRoutes FFT vs Z-Score"];
            decision [label="3. Decision Layer (System 1)\\nKnown State · New State · Anomaly\\nLaya / Heuristic Backend"];
            action [label="4. Action Layer\\nIncident Grouping · Diagnosis\\nn8n Webhook / Local Tickets"];

            signal -> strategy -> decision -> action;
        }}
        """,
        use_container_width=True,
    )

    with st.expander("State Color Legend"):
        c1, c2, c3 = st.columns(3)
        c1.markdown(f"**Known State** (`{PALETTE['green']}`): Matches a learned normal operating regime.")
        c2.markdown(f"**New State** (`{PALETTE['violet']}`): Unseen operating regime without fault harmonics; flagged for review.")
        c3.markdown(f"**Anomaly** (`{PALETTE['red']}`): Fault indicators exceed calibrated thresholds.")

    render_footer()
