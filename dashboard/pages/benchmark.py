"""Analytics & Benchmarks page: generic metrics.csv views + interactive Threshold What-If."""

from __future__ import annotations

import numpy as np
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from lib.analysis import analyze_recording, compute_threshold_what_if
from lib.data import (
    list_bundled_samples,
    load_cwru_reference_recordings,
    load_metrics,
    load_sample_recording,
    summarize_metrics_kpis,
)
from lib.theme import PALETTE, render_footer, render_kpi_card, render_page_header


@st.cache_data(show_spinner=False)
def _bundled_cwru_scores() -> tuple[np.ndarray, np.ndarray]:
    """Compute real defect_energy_ratio scores and ground-truth labels on bundled CWRU samples."""
    refs = load_cwru_reference_recordings()
    samples = [s for s in list_bundled_samples() if s["dataset"] == "cwru"]
    all_scores: list[float] = []
    all_labels: list[int] = []
    for s in samples:
        rec = load_sample_recording(s["id"])
        res = analyze_recording(
            recording=rec,
            reference_recordings=refs,
            window_size=2048,
            step_size=2048,
            zscore_threshold=3.5,
            defect_threshold=0.20,
            method_override="fft",
        )
        wdf = res["windows_df"]
        all_scores.extend(wdf["defect_energy_ratio"].astype(float).tolist())
        gt = [int(v) if v is not None else 0 for v in wdf["ground_truth"].tolist()]
        all_labels.extend(gt)
    return np.asarray(all_scores, dtype=np.float64), np.asarray(all_labels, dtype=np.int64)


def render() -> None:
    """Render the Analytics & Benchmarks page."""
    render_page_header(
        "Analytics & Benchmarks",
        "Measured evaluation results from results/metrics.csv plus an interactive threshold what-if explorer.",
    )

    df = load_metrics()
    if df.empty:
        st.error("`results/metrics.csv` is missing or empty.")
        render_footer()
        return

    kpis = summarize_metrics_kpis(df)
    datasets = kpis["datasets"]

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
    fig_bar.update_layout(height=350)
    st.plotly_chart(fig_bar, use_container_width=True)

    c1, c2 = st.columns(2)
    with c1:
        radar_ds = st.selectbox("Radar comparison dataset", options=datasets, index=0)
        sub_radar = df[df["dataset"] == radar_ds].copy()
        if not sub_radar.empty and all(c in sub_radar.columns for c in ("precision", "recall", "f1", "false_alarm_rate")):
            sub_radar["1 - FAR"] = 1.0 - sub_radar["false_alarm_rate"].fillna(0.0)
            categories = ["Precision", "Recall", "F1", "1 - FAR"]
            fig_radar = go.Figure()
            for _, row in sub_radar.iterrows():
                vals = [float(row["precision"]), float(row["recall"]), float(row["f1"]), float(row["1 - FAR"])]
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
                height=370,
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
            fig_fa.update_layout(height=370)
            st.plotly_chart(fig_fa, use_container_width=True)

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
            )
            fig_auc.update_yaxes(range=[0, 1.05])
            fig_auc.update_layout(height=330)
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
                )
                fig_fault.update_yaxes(range=[0, 1.05])
                fig_fault.update_layout(height=330)
                st.plotly_chart(fig_fault, use_container_width=True)

    st.subheader("Interactive Threshold What-If (Bundled CWRU Samples)")
    scores, labels = _bundled_cwru_scores()
    thresh = st.slider("Defect Energy Ratio Threshold", 0.02, 0.60, 0.20, 0.02)
    what_if = compute_threshold_what_if(scores, labels, thresh)

    w1, w2, w3, w4 = st.columns(4)
    with w1:
        render_kpi_card("Precision", f"{what_if['precision']:.3f}")
    with w2:
        render_kpi_card("Recall", f"{what_if['recall']:.3f}")
    with w3:
        render_kpi_card("False Alarm Rate", f"{what_if['false_alarm_rate']:.3f}", accent=PALETTE["amber"])
    with w4:
        render_kpi_card("F1 Score", f"{what_if['f1']:.3f}", accent=PALETTE["teal"])

    wi_c1, wi_c2 = st.columns(2)
    with wi_c1:
        cm = [[what_if["tn"], what_if["fp"]], [what_if["fn"], what_if["tp"]]]
        fig_cm = go.Figure(
            data=go.Heatmap(
                z=cm,
                x=["Pred Normal", "Pred Anomaly"],
                y=["True Normal", "True Anomaly"],
                text=cm,
                texttemplate="%{text}",
                colorscale="Teal",
                showscale=False,
            )
        )
        fig_cm.update_layout(title="Confusion Matrix", height=300)
        st.plotly_chart(fig_cm, use_container_width=True)

    with wi_c2:
        pr_df = what_if["pr_curve"]
        fig_pr = go.Figure()
        fig_pr.add_trace(go.Scatter(x=pr_df["recall"], y=pr_df["precision"], mode="lines", name="PR Curve", line={"color": PALETTE["cyan"]}))
        fig_pr.add_trace(
            go.Scatter(
                x=[what_if["recall"]],
                y=[what_if["precision"]],
                mode="markers",
                name=f"Threshold {thresh:.2f}",
                marker={"color": PALETTE["amber"], "size": 12},
            )
        )
        fig_pr.update_layout(title="Precision-Recall Curve", xaxis_title="Recall", yaxis_title="Precision", height=300)
        st.plotly_chart(fig_pr, use_container_width=True)

    st.subheader("Full Benchmark Table (`results/metrics.csv`)")
    col_cfg = {
        col: st.column_config.NumberColumn(col, format="%.0f" if col in ("load_change_false_alarms", "llm_calls") else "%.4f")
        for col in df.select_dtypes(include="number").columns
    }
    st.dataframe(df, use_container_width=True, column_config=col_cfg, hide_index=True)

    with st.expander("Known Limitations (from docs/DECISIONS.md & README.md)", expanded=True):
        st.markdown(
            """
            - **Ball faults (`cwru_ball_recall`)**: Rolling-element ball spin faults produce weaker, intermittent envelope modulation at the 1x/2x ball-spin defect frequencies compared to inner-race and outer-race faults.
            - **SKAB (~1 Hz multi-sensor)**: SKAB recordings are sampled at ~1 Hz rather than 12 kHz, so bearing-frequency FFT/envelope analysis does not apply; the Strategist routes SKAB to multi-channel z-score, and `skab_heldout` reports out-of-sample generalization on the odd-indexed 17 test files.
            """
        )

    render_footer()
