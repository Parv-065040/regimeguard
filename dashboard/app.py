"""RegimeGuard Streamlit Dashboard entry point."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

DASHBOARD_DIR = Path(__file__).resolve().parent
if str(DASHBOARD_DIR) not in sys.path:
    sys.path.insert(0, str(DASHBOARD_DIR))

from lib.theme import inject_css, register_plotly_template
from pages import (
    about,
    audit_trail,
    benchmark,
    business_impact,
    incidents_actions,
    live_analysis,
    live_monitoring,
    overview,
    regime_explorer,
    try_your_data,
)


def main() -> None:
    """Configure Streamlit and route across all RegimeGuard platform pages."""
    st.set_page_config(
        page_title="RegimeGuard · Industrial Anomaly Intelligence",
        page_icon="🛡️",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_css()
    register_plotly_template()

    if hasattr(st, "navigation") and hasattr(st, "Page"):
        nav = st.navigation(
            {
                "Operations": [
                    st.Page(overview.render, title="Command Center", icon="🛡️", url_path="overview", default=True),
                    st.Page(live_monitoring.render, title="Live Machine Monitoring", icon="⚡", url_path="live-monitoring"),
                    st.Page(incidents_actions.render, title="Incidents & Approvals", icon="🚨", url_path="incidents-approvals"),
                    st.Page(audit_trail.render, title="Agent Activity & Audit", icon="📋", url_path="audit-trail"),
                ],
                "Signal & Regime Lab": [
                    st.Page(live_analysis.render, title="Signal & Spectrum Lab", icon="📈", url_path="live-analysis"),
                    st.Page(regime_explorer.render, title="Regime Explorer", icon="🧭", url_path="regime-explorer"),
                    st.Page(try_your_data.render, title="Try Your Own Data", icon="📂", url_path="try-your-data"),
                ],
                "Evaluation & Context": [
                    st.Page(benchmark.render, title="Analytics & Benchmarks", icon="📊", url_path="benchmark"),
                    st.Page(business_impact.render, title="Business Impact", icon="💼", url_path="business-impact"),
                    st.Page(about.render, title="About & Configuration", icon="ℹ️", url_path="about"),
                ],
            }
        )
        nav.run()
    else:
        tabs = st.tabs(
            [
                "Command Center",
                "Live Monitoring",
                "Signal Lab",
                "Regime Explorer",
                "Benchmarks",
                "Incidents",
                "Audit Trail",
                "Try Data",
                "Business Impact",
                "About",
            ]
        )
        renderers = [
            overview.render,
            live_monitoring.render,
            live_analysis.render,
            regime_explorer.render,
            benchmark.render,
            incidents_actions.render,
            audit_trail.render,
            try_your_data.render,
            business_impact.render,
            about.render,
        ]
        for tab, fn in zip(tabs, renderers):
            with tab:
                fn()


if __name__ == "__main__":
    main()
