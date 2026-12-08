"""Refined dark graphite/midnight design system, Plotly template, and UI primitives."""

from __future__ import annotations

import plotly.io as pio
import streamlit as st

PALETTE = {
    "bg": "#0B111E",
    "surface": "#111827",
    "panel": "#162032",
    "border": "#24324A",
    "text": "#E6EDF7",
    "muted": "#94A3B8",
    "cyan": "#0EA5E9",
    "teal": "#14B8A6",
    "green": "#10B981",
    "violet": "#8B5CF6",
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
    PALETTE["teal"],
    PALETTE["green"],
    PALETTE["amber"],
    PALETTE["red"],
    PALETTE["violet"],
]


def register_plotly_template() -> None:
    """Register the refined RegimeGuard dark graphite Plotly template once."""
    if "regimeguard_dark" not in pio.templates:
        pio.templates["regimeguard_dark"] = {
            "layout": {
                "paper_bgcolor": "rgba(0,0,0,0)",
                "plot_bgcolor": "rgba(17,24,39,0.65)",
                "font": {
                    "family": "Inter, system-ui, -apple-system, Segoe UI, sans-serif",
                    "color": PALETTE["text"],
                    "size": 12.5,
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
                    "bgcolor": "rgba(17,24,39,0.85)",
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
    """Inject refined industrial console CSS for cards, badges, headers, and spacing."""
    st.markdown(
        f"""
        <style>
        .block-container {{
            padding-top: 1.6rem;
            padding-bottom: 2.2rem;
            max-width: 1420px;
        }}
        .rg-hero {{
            background: linear-gradient(135deg, {PALETTE["surface"]} 0%, {PALETTE["panel"]} 100%);
            border: 1px solid {PALETTE["border"]};
            border-left: 4px solid {PALETTE["teal"]};
            border-radius: 12px;
            padding: 1.4rem 1.7rem;
            margin-bottom: 1.2rem;
        }}
        .rg-hero h1 {{
            margin: 0 0 0.45rem 0;
            font-size: 1.75rem;
            font-weight: 700;
            letter-spacing: -0.01em;
            color: {PALETTE["text"]};
        }}
        .rg-hero p {{
            margin: 0;
            color: {PALETTE["muted"]};
            font-size: 0.98rem;
            line-height: 1.55;
        }}
        .rg-card {{
            background-color: {PALETTE["panel"]};
            border: 1px solid {PALETTE["border"]};
            border-radius: 10px;
            padding: 0.95rem 1.1rem;
            height: 100%;
        }}
        .rg-kpi-label {{
            color: {PALETTE["muted"]};
            font-size: 0.76rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            margin-bottom: 0.25rem;
        }}
        .rg-kpi-value {{
            color: {PALETTE["text"]};
            font-size: 1.55rem;
            font-weight: 700;
            line-height: 1.2;
        }}
        .rg-kpi-delta {{
            color: {PALETTE["teal"]};
            font-size: 0.82rem;
            margin-top: 0.25rem;
        }}
        .rg-pill {{
            display: inline-block;
            padding: 0.22rem 0.7rem;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 600;
            border: 1px solid {PALETTE["border"]};
            margin-right: 0.4rem;
        }}
        .rg-badge {{
            display: inline-block;
            padding: 0.2rem 0.65rem;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 600;
            border: 1px solid transparent;
        }}
        .rg-badge-known {{
            background: rgba(16, 185, 129, 0.14);
            color: {PALETTE["green"]};
            border-color: rgba(16, 185, 129, 0.4);
        }}
        .rg-badge-new {{
            background: rgba(139, 92, 246, 0.14);
            color: {PALETTE["violet"]};
            border-color: rgba(139, 92, 246, 0.4);
        }}
        .rg-badge-anomaly {{
            background: rgba(239, 68, 68, 0.14);
            color: {PALETTE["red"]};
            border-color: rgba(239, 68, 68, 0.4);
        }}
        .rg-footer {{
            margin-top: 2.5rem;
            padding-top: 0.9rem;
            border-top: 1px solid {PALETTE["border"]};
            color: {PALETTE["muted"]};
            font-size: 0.8rem;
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
    color = accent or PALETTE["teal"]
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


def mode_pill_html(label: str, color: str) -> str:
    """Return an HTML status pill for execution mode, LLM, or n8n connectivity."""
    return (
        f'<span class="rg-pill" style="background:rgba(17,24,39,0.8);'
        f'color:{color};border-color:{color};">{label}</span>'
    )


def render_footer() -> None:
    """Render the standard footer on every page."""
    st.markdown(
        """
        <div class="rg-footer">
            <span><strong>RegimeGuard</strong> · Explainable Industrial Anomaly Intelligence</span>
            <span>
                Datasets: <a href="https://engineering.case.edu/bearingdatacenter" target="_blank">CWRU Bearing Data Center</a>
                &amp; <a href="https://github.com/waico/SKAB" target="_blank">SKAB (GPL-3.0)</a>
            </span>
            <span>Built under the Superpowers workflow</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
