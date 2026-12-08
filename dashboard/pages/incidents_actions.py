"""Incidents & Approvals page: Sankey, breakdown, timeline, human approvals, and CSV export."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from lib.data import ensure_src_on_path, list_run_directories, load_tickets_df
from lib.theme import PALETTE, render_footer, render_kpi_card, render_page_header

ensure_src_on_path()
from regimeguard.actions.local_dispatcher import LocalDispatcher


def _build_sankey(df: pd.DataFrame) -> go.Figure | None:
    """Build a Sankey diagram mapping Recording -> Regime Status -> Recommended Action."""
    needed = {"recording_id", "regime_status", "recommended_action"}
    if not needed.issubset(df.columns) or df.empty:
        return None

    recs = [f"Rec: {r}" for r in df["recording_id"].astype(str).unique()]
    states = [f"State: {s}" for s in df["regime_status"].astype(str).unique()]
    acts = [f"Action: {a}" for a in df["recommended_action"].astype(str).unique()]
    nodes = recs + states + acts
    node_idx = {name: i for i, name in enumerate(nodes)}

    sources: list[int] = []
    targets: list[int] = []
    values: list[int] = []

    g1 = df.groupby(["recording_id", "regime_status"]).size().reset_index(name="count")
    for _, row in g1.iterrows():
        sources.append(node_idx[f"Rec: {row['recording_id']}"])
        targets.append(node_idx[f"State: {row['regime_status']}"])
        values.append(int(row["count"]))

    g2 = df.groupby(["regime_status", "recommended_action"]).size().reset_index(name="count")
    for _, row in g2.iterrows():
        sources.append(node_idx[f"State: {row['regime_status']}"])
        targets.append(node_idx[f"Action: {row['recommended_action']}"])
        values.append(int(row["count"]))

    fig = go.Figure(
        data=[
            go.Sankey(
                node={
                    "pad": 16,
                    "thickness": 18,
                    "line": {"color": PALETTE["border"], "width": 1},
                    "label": nodes,
                    "color": PALETTE["teal"],
                },
                link={"source": sources, "target": targets, "value": values, "color": "rgba(20,184,166,0.28)"},
            )
        ]
    )
    fig.update_layout(title="Incident Routing Flow (Recording → Verdict → Action)", height=340)
    return fig


def render() -> None:
    """Render the Incidents & Approvals page."""
    render_page_header(
        "Incidents & Approvals",
        "Inspect grouped maintenance incidents, severity routing, and execute human-in-the-loop approvals.",
    )

    runs = list_run_directories()
    if not runs:
        st.warning("No run directories found in `runs/` or `docs/sample_run_incident_outer_race/`.")
        render_footer()
        return

    run_map = {r["label"]: Path(r["path"]) for r in runs}
    chosen_label = st.selectbox("Select run source", options=list(run_map.keys()), index=0)
    run_dir = run_map[chosen_label]

    df = load_tickets_df(run_dir)
    if df.empty:
        st.info(f"No `tickets.csv` entries found in `{run_dir.name}`.")
        render_footer()
        return

    # Merge any persisted approvals from approvals.json
    dispatcher = LocalDispatcher(run_dir)
    approvals = dispatcher.load_approvals()
    if "event_id" not in df.columns:
        id_col = "incident_id" if "incident_id" in df.columns else df.index.astype(str)
        df["event_id"] = df["recording_id"].astype(str) + "_inc_" + pd.Series(id_col, index=df.index).astype(str)
    df["approval_status"] = df.apply(
        lambda r: approvals.get(str(r["event_id"]), {}).get("decision", r.get("approval_status", "pending")),
        axis=1,
    )

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Total Tickets / Incidents", str(len(df)), run_dir.name)
    with k2:
        pending_n = int((df["approval_status"] == "pending").sum())
        render_kpi_card("Pending Human Review", str(pending_n), accent=PALETTE["amber"])
    with k3:
        approved_n = int((df["approval_status"] == "approved").sum())
        render_kpi_card("Approved Escalations", str(approved_n), accent=PALETTE["green"])
    with k4:
        max_sev = float(df["severity"].max()) if "severity" in df.columns else 0.0
        render_kpi_card("Peak Severity", f"{max_sev:.2f}", accent=PALETTE["red"])

    c1, c2 = st.columns(2)
    with c1:
        fig_sankey = _build_sankey(df)
        if fig_sankey is not None:
            st.plotly_chart(fig_sankey, use_container_width=True)
    with c2:
        if {"regime_status", "recommended_action"}.issubset(df.columns):
            fig_tree = px.treemap(
                df,
                path=["regime_status", "recommended_action"],
                values="window_count" if "window_count" in df.columns else None,
                color="severity" if "severity" in df.columns else None,
                color_continuous_scale="Tealgrn",
                title="Incidents by Status & Action",
            )
            fig_tree.update_layout(height=340)
            st.plotly_chart(fig_tree, use_container_width=True)

    # Window span timeline when start_window and end_window exist
    if {"start_window", "end_window"}.issubset(df.columns):
        span_df = df.copy()
        span_df["span_windows"] = (span_df["end_window"] - span_df["start_window"] + 1).clip(lower=1)
        label_col = "incident_id" if "incident_id" in span_df.columns else "event_id"
        fig_span = px.bar(
            span_df,
            x="span_windows",
            y=span_df[label_col].astype(str),
            base="start_window",
            orientation="h",
            color="regime_status" if "regime_status" in span_df.columns else None,
            title="Incident Window Span Timeline",
            labels={"span_windows": "Window Range", "y": "Incident"},
        )
        fig_span.update_layout(height=280)
        st.plotly_chart(fig_span, use_container_width=True)

    # Actionable Human Approval Queue (only for writable runs/ directories)
    is_writable_run = "sample_run_" not in run_dir.name
    pending_df = df[df["approval_status"] == "pending"]
    if not pending_df.empty:
        st.subheader("Human-in-the-Loop Approval Queue")
        if not is_writable_run:
            st.caption("Viewing read-only reference run (`docs/`). Run Live Monitoring or CLI to approve/reject live tickets.")
        else:
            for _, row in pending_df.iterrows():
                ev_id = str(row["event_id"])
                with st.container(border=True):
                    ac1, ac2, ac3 = st.columns([3, 1, 1])
                    with ac1:
                        st.markdown(
                            f"**`{ev_id}`** · Status: `{row.get('regime_status', '')}` · "
                            f"Severity: `{float(row.get('severity', 0.0)):.2f}` · Action: `{row.get('recommended_action', '')}`"
                        )
                        st.caption(str(row.get("diagnosis", "")))
                    with ac2:
                        if st.button("Approve", key=f"inc_app_{ev_id}", use_container_width=True, type="primary"):
                            dispatcher.record_approval(ev_id, "approved", actor="dashboard_operator", note="Approved in UI")
                            st.rerun()
                    with ac3:
                        if st.button("Reject", key=f"inc_rej_{ev_id}", use_container_width=True):
                            dispatcher.record_approval(ev_id, "rejected", actor="dashboard_operator", note="Rejected in UI")
                            st.rerun()

    st.subheader("Filterable Incident & Ticket Table")
    status_opts = ["All"] + sorted(df["regime_status"].astype(str).unique().tolist()) if "regime_status" in df.columns else ["All"]
    filt_status = st.selectbox("Filter by regime status", options=status_opts, index=0)
    shown_df = df if filt_status == "All" else df[df["regime_status"].astype(str) == filt_status]
    st.dataframe(shown_df, use_container_width=True, hide_index=True)

    st.download_button(
        "Download Tickets CSV",
        data=shown_df.to_csv(index=False).encode("utf-8"),
        file_name=f"{run_dir.name}_tickets.csv",
        mime="text/csv",
    )
    render_footer()
