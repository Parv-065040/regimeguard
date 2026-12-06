"""Visual design system, Plotly template, header, and footer for RegimeGuard."""

from __future__ import annotations

import plotly.io as pio
import streamlit as st

PALETTE = {
    "bg": "#0B1220",
    "panel": "#111A2E",
    "border": "#22304A",
    "text": "#E5ECF6",
    "muted": "#8FA3BF",
    "cyan": "#22D3EE",
    "green": "#10B981",
    "violet": "#A78BFA",
    "red": "#EF4444",
    "amber": "#F59E0B",
}

STATE_COLORS = {
    "known_state": PALETTE["green"],
    "new_state": PALETTE["violet"],
    "anomaly": PALETTE["red"],
}

STATE_LABELS = {
    "known_state": "Known State",
    "new_state": "New Operating State",
    "anomaly": "Fault / Anomaly",
}

COLORWAY = [
    PALETTE["cyan"],
    PALETTE["green"],
    PALETTE["violet"],
    PALETTE["amber"],
    PALETTE["red"],
    "#60A5FA",
]


def register_plotly_template() -> None:
    """Register the RegimeGuard dark operations-console Plotly template once."""
    if "regimeguard_dark" not in pio.templates:
        pio.templates["regimeguard_dark"] = {
            "layout": {
                "paper_bgcolor": "rgba(0,0,0,0)",
                "plot_bgcolor": "rgba(17,26,46,0.55)",
                "font": {
                    "family": "Inter, system-ui, -apple-system, Segoe UI, sans-serif",
                    "color": PALETTE["text"],
                    "size": 13,
                },
                "colorway": COLORWAY,
                "xaxis": {
                    "gridcolor": PALETTE["border"],
                    "zerolinecolor": PALETTE["border"],
                    "linecolor": PALETTE["border"],
                    "tickfont": {"color": PALETTE["muted"]},
                    "title": {"font": {"color": PALETTE["text"]}},
                },
                "yaxis": {
                    "gridcolor": PALETTE["border"],
                    "zerolinecolor": PALETTE["border"],
                    "linecolor": PALETTE["border"],
                    "tickfont": {"color": PALETTE["muted"]},
                    "title": {"font": {"color": PALETTE["text"]}},
                },
                "legend": {
                    "bgcolor": "rgba(17,26,46,0.75)",
                    "bordercolor": PALETTE["border"],
                    "borderwidth": 1,
                    "font": {"color": PALETTE["text"]},
                },
                "margin": {"l": 48, "r": 24, "t": 44, "b": 44},
                "hoverlabel": {
                    "bgcolor": PALETTE["panel"],
                    "bordercolor": PALETTE["border"],
                    "font": {"color": PALETTE["text"]},
                },
            }
        }
    pio.templates.default = "regimeguard_dark"


def inject_css() -> None:
    """Inject consistent CSS for KPI cards, panels, hero headers, and status badges."""
    st.markdown(
        f"""
        <style>
        .rg-hero {{
            background: linear-gradient(135deg, {PALETTE["panel"]} 0%, #15223C 100%);
            border: 1px solid {PALETTE["border"]};
            border-radius: 12px;
            padding: 1.4rem 1.6rem;
            margin-bottom: 1.2rem;
        }}
        .rg-hero h1 {{
            margin: 0 0 0.4rem 0;
            font-size: 1.9rem;
            color: {PALETTE["text"]};
        }}
        .rg-hero p {{
            margin: 0;
            color: {PALETTE["muted"]};
            font-size: 1.02rem;
            line-height: 1.5;
        }}
        .rg-card {{
            background-color: {PALETTE["panel"]};
            border: 1px solid {PALETTE["border"]};
            border-radius: 10px;
            padding: 1rem 1.1rem;
            height: 100%;
        }}
        .rg-kpi-label {{
            color: {PALETTE["muted"]};
            font-size: 0.82rem;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            margin-bottom: 0.25rem;
        }}
        .rg-kpi-value {{
            color: {PALETTE["text"]};
            font-size: 1.65rem;
            font-weight: 700;
            line-height: 1.2;
        }}
        .rg-kpi-delta {{
            color: {PALETTE["cyan"]};
            font-size: 0.84rem;
            margin-top: 0.25rem;
        }}
        .rg-badge {{
            display: inline-block;
            padding: 0.2rem 0.65rem;
            border-radius: 999px;
            font-size: 0.8rem;
            font-weight: 600;
            border: 1px solid transparent;
        }}
        .rg-badge-known {{
            background: rgba(16, 185, 129, 0.16);
            color: {PALETTE["green"]};
            border-color: rgba(16, 185, 129, 0.45);
        }}
        .rg-badge-new {{
            background: rgba(167, 139, 250, 0.16);
            color: {PALETTE["violet"]};
            border-color: rgba(167, 139, 250, 0.45);
        }}
        .rg-badge-anomaly {{
            background: rgba(239, 68, 68, 0.16);
            color: {PALETTE["red"]};
            border-color: rgba(239, 68, 68, 0.45);
        }}
        .rg-footer {{
            margin-top: 2.5rem;
            padding-top: 0.9rem;
            border-top: 1px solid {PALETTE["border"]};
            color: {PALETTE["muted"]};
            font-size: 0.82rem;
            display: flex;
            flex-wrap: wrap;
            justify-content: space-between;
            gap: 0.5rem;
        }}
        .rg-footer a {{
            color: {PALETTE["cyan"]};
            text-decoration: none;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_page_header(title: str, subtitle: str) -> None:
    """Render a consistent page title and one-line plain-English description."""
    st.title(title)
    st.caption(subtitle)


def render_kpi_card(label: str, value: str, delta: str = "", accent: str | None = None) -> None:
    """Render a styled KPI card inside a column."""
    color = accent or PALETTE["cyan"]
    delta_html = f'<div class="rg-kpi-delta" style="color:{color};">{delta}</div>' if delta else ""
    st.markdown(
        f"""
        <div class="rg-card">
            <div class="rg-kpi-label">{label}</div>
            <div class="rg-kpi-value">{value}</div>
            {delta_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def status_badge_html(regime_status: str) -> str:
    """Return an HTML badge styled for known_state, new_state, or anomaly."""
    cls_map = {
        "known_state": "rg-badge-known",
        "new_state": "rg-badge-new",
        "anomaly": "rg-badge-anomaly",
    }
    cls = cls_map.get(regime_status, "rg-badge-new")
    label = STATE_LABELS.get(regime_status, regime_status)
    return f'<span class="rg-badge {cls}">{label}</span>'


def render_footer() -> None:
    """Render the standard footer on every page."""
    st.markdown(
        """
        <div class="rg-footer">
            <span><strong>RegimeGuard</strong> · Regime-Aware Predictive Maintenance</span>
            <span>
                Datasets: <a href="https://engineering.case.edu/bearingdatacenter" target="_blank">CWRU Bearing Data Center</a>
                &amp; <a href="https://github.com/waico/SKAB" target="_blank">SKAB (GPL-3.0)</a>
            </span>
            <span>Built under the Superpowers workflow</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
