"""RegimeGuard Streamlit Dashboard entry point (Tier 1)."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

DASHBOARD_DIR = Path(__file__).resolve().parent
if str(DASHBOARD_DIR) not in sys.path:
    sys.path.insert(0, str(DASHBOARD_DIR))

from lib.theme import inject_css, register_plotly_template
from pages import benchmark, live_analysis, overview


def main() -> None:
    """Configure Streamlit and route between Tier 1 pages."""
    st.set_page_config(
        page_title="RegimeGuard · Predictive Maintenance",
        page_icon="🛡️",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_css()
    register_plotly_template()

    if hasattr(st, "navigation") and hasattr(st, "Page"):
        nav = st.navigation(
            [
                st.Page(overview.render, title="Overview", icon="🏠", url_path="overview", default=True),
                st.Page(live_analysis.render, title="Live Analysis", icon="📈", url_path="live-analysis"),
                st.Page(benchmark.render, title="Benchmark", icon="📊", url_path="benchmark"),
            ]
        )
        nav.run()
    else:
        tab1, tab2, tab3 = st.tabs(["Overview", "Live Analysis", "Benchmark"])
        with tab1:
            overview.render()
        with tab2:
            live_analysis.render()
        with tab3:
            benchmark.render()


if __name__ == "__main__":
    main()
