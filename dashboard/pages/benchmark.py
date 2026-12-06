"""Benchmark page: generic metrics.csv visualizations and documented limitations."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from lib.data import load_metrics, summarize_metrics_kpis
from lib.theme import PALETTE, render_footer, render_page_header


def render() -> None:
    """Render the Benchmark page."""
    render_page_header(
        "Benchmark",
        "Measured evaluation results loaded directly from results/metrics.csv across all datasets and baselines.",
    )

    df = load_metrics()
    if df.empty:
        st.error("`results/metrics.csv` is missing or empty.")
        render_footer()
        return

    kpis = summarize_metrics_kpis(df)
    datasets = kpis["datasets"]

    # 1. Grouped bars per method and dataset
    metric_candidates = [m for m in ("f1", "precision", "recall", "false_alarm_rate") if m in df.columns]
    selected_metric = st.selectbox("Primary comparison metric", options=metric_candidates, index=0)

    fig_bar = px.bar(
        df,
        x="dataset",
        y=selected_metric,
        color="method",
        barmode="group",
        title=f"{selected_metric.replace('_', ' ').title()} by Dataset and Method",
        labels={"dataset": "Dataset Group", selected_metric: selected_metric.replace("_", " ").title(), "method": "Method"},
    )
    fig_bar.update_layout(height=360)
    st.plotly_chart(fig_bar, use_container_width=True)

    # 2. Radar chart + Load-change false alarms
    c1, c2 = st.columns(2)
    with c1:
        radar_ds = st.selectbox("Radar comparison dataset", options=datasets, index=0)
        sub_radar = df[df["dataset"] == radar_ds].copy()
        if not sub_radar.empty and all(c in sub_radar.columns for c in ("precision", "recall", "f1", "false_alarm_rate")):
            sub_radar["1 - FAR"] = 1.0 - sub_radar["false_alarm_rate"].fillna(0.0)
            categories = ["Precision", "Recall", "F1", "1 - FAR"]
            fig_radar = go.Figure()
            for _, row in sub_radar.iterrows():
                vals = [
                    float(row["precision"]),
                    float(row["recall"]),
                    float(row["f1"]),
                    float(row["1 - FAR"]),
                ]
                fig_radar.add_trace(
                    go.Scatterpolar(
                        r=vals + [vals[0]],
                        theta=categories + [categories[0]],
                        fill="toself",
                        opacity=0.65,
                        name=str(row["method"]),
                    )
                )
            fig_radar.update_layout(
                title=f"Multi-Metric Profile ({radar_ds})",
                polar={"radialaxis": {"visible": True, "range": [0, 1], "gridcolor": PALETTE["border"]}},
                height=380,
            )
            st.plotly_chart(fig_radar, use_container_width=True)

    with c2:
        if "load_change_false_alarms" in df.columns:
            fa_df = df[df["load_change_false_alarms"].fillna(0) > 0]
            if fa_df.empty:
                fa_df = df
            fig_fa = px.bar(
                fa_df,
                x="method",
                y="load_change_false_alarms",
                color="dataset",
                barmode="group",
                title="False Alarms on Normal Load Changes (Lower is Better)",
                labels={"method": "Method", "load_change_false_alarms": "False Alarm Windows"},
            )
            fig_fa.update_layout(height=380)
            st.plotly_chart(fig_fa, use_container_width=True)

    # 3. Optional extra columns: ROC-AUC and per-fault recall
    extra_cols = st.columns(2)
    with extra_cols[0]:
        if kpis["has_roc_auc"]:
            auc_df = df[df["roc_auc"].notna()]
            fig_auc = px.bar(
                auc_df,
                x="dataset",
                y="roc_auc",
                color="method",
                barmode="group",
                title="ROC-AUC by Dataset and Method",
                labels={"dataset": "Dataset Group", "roc_auc": "ROC-AUC"},
            )
            fig_auc.update_yaxes(range=[0, 1.05])
            fig_auc.update_layout(height=340)
            st.plotly_chart(fig_auc, use_container_width=True)

    with extra_cols[1]:
        if kpis["fault_recall_cols"]:
            melt_df = df.melt(
                id_vars=["dataset", "method"],
                value_vars=kpis["fault_recall_cols"],
                var_name="fault_type",
                value_name="fault_recall",
            ).dropna(subset=["fault_recall"])
            if not melt_df.empty:
                fig_fault = px.bar(
                    melt_df,
                    x="fault_type",
                    y="fault_recall",
                    color="method",
                    facet_col="dataset",
                    barmode="group",
                    title="Per-Fault-Type Recall",
                    labels={"fault_type": "Fault Type", "fault_recall": "Recall"},
                )
                fig_fault.update_yaxes(range=[0, 1.05])
                fig_fault.update_layout(height=340)
                st.plotly_chart(fig_fault, use_container_width=True)

    # 4. Full sortable table
    st.subheader("Full Benchmark Table (`results/metrics.csv`)")
    col_cfg = {}
    for col in df.select_dtypes(include="number").columns:
        fmt = "%.0f" if col in ("load_change_false_alarms", "llm_calls") else "%.4f"
        col_cfg[col] = st.column_config.NumberColumn(col, format=fmt)
    st.dataframe(df, use_container_width=True, column_config=col_cfg, hide_index=True)

    # 5. Documented limitations
    with st.expander("Known Limitations (from docs/DECISIONS.md & README.md)", expanded=True):
        st.markdown(
            """
            - **Ball faults (`cwru_ball_recall`)**: Rolling-element ball spin faults produce weaker, intermittent envelope modulation at the 1x/2x ball-spin defect frequencies compared to inner-race and outer-race faults.
            - **SKAB (~1 Hz multi-sensor)**: SKAB recordings are sampled at ~1 Hz rather than 12 kHz, so bearing-frequency FFT/envelope analysis does not apply; the Strategist routes SKAB to multi-channel z-score, and `skab_heldout` reports out-of-sample generalization on the odd-indexed 17 test files.
            """
        )

    render_footer()
