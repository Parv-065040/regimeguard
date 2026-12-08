"""Business Impact page: renders docs/BUSINESS_CASE.md + illustrative ROI calculator."""

from __future__ import annotations

import streamlit as st

from lib.data import get_repo_root
from lib.theme import PALETTE, render_footer, render_kpi_card, render_page_header


def render() -> None:
    """Render the Business Impact page."""
    render_page_header(
        "Business Impact",
        "Operational value of eliminating load-change false alarms, plus an illustrative plant ROI calculator.",
    )

    st.subheader("Illustrative Plant ROI Estimator")
    st.caption(
        "Every input below is an **illustrative user input — change it to match your facility**. "
        "These figures are scenario estimates, never presented as measured benchmark results."
    )

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        hourly_cost = st.number_input(
            "Hourly downtime cost ($) — illustrative input, change it",
            min_value=100,
            max_value=500000,
            value=4500,
            step=500,
        )
    with c2:
        annual_hours = st.number_input(
            "Unplanned downtime hrs/yr — illustrative input, change it",
            min_value=1,
            max_value=2000,
            value=36,
            step=2,
        )
    with c3:
        share_avoided = st.slider(
            "Share avoided (%) — illustrative input, change it",
            min_value=5,
            max_value=80,
            value=25,
            step=5,
        )
    with c4:
        monthly_tool = st.number_input(
            "Monthly monitoring cost ($) — illustrative input, change it",
            min_value=0,
            max_value=50000,
            value=250,
            step=50,
        )

    gross_savings = hourly_cost * annual_hours * (share_avoided / 100.0)
    annual_cost = monthly_tool * 12.0
    net_savings = gross_savings - annual_cost

    k1, k2, k3 = st.columns(3)
    with k1:
        render_kpi_card("Illustrative Gross Savings / Yr", f"${gross_savings:,.0f}", "Illustrative scenario")
    with k2:
        render_kpi_card("Illustrative Annual Tool Cost", f"${annual_cost:,.0f}", "Illustrative scenario", accent=PALETTE["amber"])
    with k3:
        render_kpi_card(
            "Illustrative Net Impact / Yr",
            f"${net_savings:,.0f}",
            "Illustrative scenario (not a measured benchmark)",
            accent=PALETTE["green"] if net_savings >= 0 else PALETTE["red"],
        )

    st.markdown("---")
    bc_path = get_repo_root() / "docs" / "BUSINESS_CASE.md"
    if bc_path.exists():
        st.markdown(bc_path.read_text(encoding="utf-8"))
    else:
        st.warning("`docs/BUSINESS_CASE.md` was not found.")

    render_footer()
