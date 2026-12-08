"""Live Machine Monitoring page: real-time simulator, streaming detection, agents, and approvals."""

from __future__ import annotations

import time
import plotly.graph_objects as go
import streamlit as st

from lib.data import ensure_src_on_path, get_environment_status, get_repo_root, load_env_safe
from lib.theme import (
    PALETTE,
    STATE_COLORS,
    STATE_LABELS,
    mode_pill_html,
    render_footer,
    render_kpi_card,
    render_page_header,
)

ensure_src_on_path()
load_env_safe()

from regimeguard.simulator import SimulatorConfig
from regimeguard.streaming import StreamingConfig, StreamingSession


def _get_or_create_session(sim_cfg: SimulatorConfig, stream_cfg: StreamingConfig) -> StreamingSession:
    """Keep a single `StreamingSession` in `st.session_state` across reruns."""
    if "streaming_session" not in st.session_state:
        st.session_state["streaming_session"] = StreamingSession(sim_cfg, stream_cfg)
    return st.session_state["streaming_session"]


def render() -> None:
    """Render the Live Machine Monitoring page."""
    render_page_header(
        "Live Machine Monitoring",
        "Real-time machine simulator feeding the RegimeGuard detection, CrewAI/fallback, and n8n/approval pipeline.",
    )

    env_status = get_environment_status()
    root = get_repo_root()

    with st.sidebar:
        st.subheader("Simulator & Mode")
        scenario = st.selectbox(
            "Scenario",
            options=[
                "sudden_fault",
                "gradual_degradation",
                "load_transition",
                "persistent_anomaly",
                "healthy",
                "cwru_replay",
                "skab_replay",
            ],
            index=0,
        )
        mode_choice = st.radio(
            "Execution Mode",
            options=["Offline Demo (Deterministic)", "Live AI (CrewAI + Gemini)"],
            index=0,
            help="Offline Demo uses deterministic fallbacks with zero external calls. Live AI uses CrewAI + Gemini when GEMINI_API_KEY is configured.",
        )
        is_offline = mode_choice.startswith("Offline")
        decision_backend = st.selectbox(
            "Decision Backend (System-One / Jev)",
            options=["heuristic", "laya", "jev_api"],
            index=0,
            disabled=is_offline,
            help="laya runs TypeSafe AI's open-source System-One/Jev structured decision model locally; jev_api calls hosted TypeSafe AI Jev; both fall back transparently to heuristic if offline or unconfigured.",
        )
        enable_n8n = st.checkbox(
            "Enable n8n Webhook Dispatch",
            value=not is_offline,
            disabled=is_offline,
        )
        seed = st.number_input("Random Seed", min_value=1, max_value=99999, value=42, step=1)
        severity = st.slider("Anomaly Severity", min_value=0.3, max_value=2.0, value=1.2, step=0.1)
        auto_refresh = st.checkbox("Auto-refresh stream", value=True)

    sim_cfg = SimulatorConfig(
        scenario=scenario,  # type: ignore[arg-type]
        seed=int(seed),
        anomaly_severity=float(severity),
        data_dir=root / "data",
    )
    stream_cfg = StreamingConfig(
        offline=is_offline,
        llm_provider="none" if is_offline else "gemini",
        llm_model=env_status["gemini_model_env"],
        decision_backend="heuristic" if is_offline else decision_backend,
        enable_n8n=enable_n8n and not is_offline,
        n8n_webhook_url=env_status["n8n_webhook_url"],
        runs_dir=root / "runs",
        tick_interval_seconds=0.8,
    )

    sess = _get_or_create_session(sim_cfg, stream_cfg)

    # Controls bar
    b1, b2, b3, b4, b5, b6 = st.columns(6)
    with b1:
        if st.button("▶ Start", use_container_width=True, type="primary"):
            sess.start()
    with b2:
        if st.button("⏸ Pause", use_container_width=True):
            sess.pause()
    with b3:
        if st.button("⏯ Resume", use_container_width=True):
            sess.resume()
    with b4:
        if st.button("⏹ Stop", use_container_width=True):
            sess.stop()
    with b5:
        if st.button("⏭ Step 1 Window", use_container_width=True):
            if sess.simulator.state == "idle":
                sess.simulator.start()
                sess.tick()
                sess.simulator.pause()
            elif sess.simulator.state == "paused":
                sess.simulator.resume()
                sess.tick()
                sess.simulator.pause()
            else:
                sess.tick()
    with b6:
        if st.button("↺ Apply & Reset", use_container_width=True):
            sess.reset(sim_cfg, stream_cfg)

    snap = sess.snapshot()
    tel = snap["agent_telemetry"]

    # Honest mode & connectivity pills
    mode_pill = (
        mode_pill_html("MODE: OFFLINE DEMO", PALETTE["amber"])
        if snap["mode"] == "offline_demo"
        else mode_pill_html("MODE: LIVE AI", PALETTE["teal"])
    )
    exec_pill = (
        mode_pill_html(f"AGENTS: LLM ({tel['provider']}/{tel['model']}, {tel['llm_call_count']} calls)", PALETTE["green"])
        if tel["execution_mode"] == "llm"
        else mode_pill_html(f"AGENTS: DETERMINISTIC FALLBACK ({tel['fallback_count']} steps)", PALETTE["muted"])
    )
    n8n_pill = (
        mode_pill_html("n8n: CONNECTED", PALETTE["green"])
        if snap["n8n_reachable"]
        else mode_pill_html("n8n: LOCAL FALLBACK SINK", PALETTE["amber"])
    )
    dec_used = snap.get("decision_backend_used", "heuristic")
    dec_pill = mode_pill_html(f"DECISION: {dec_used.upper()}", PALETTE["cyan"])
    st.markdown(f"{mode_pill} {dec_pill} {exec_pill} {n8n_pill}", unsafe_allow_html=True)
    st.caption(f"Run ID: `{snap['run_id']}` · Simulator State: **{snap['state'].upper()}** · Scenario: `{snap['scenario']}`")

    wdf = snap["windows_df"]
    if wdf.empty:
        st.info("Press **Start** or **Step 1 Window** to stream live machine windows through RegimeGuard.")
        render_footer()
        return

    latest = wdf.iloc[-1]
    n_anom = int((wdf["regime_status"] == "anomaly").sum())
    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        render_kpi_card("Windows Processed", str(len(wdf)), f"Method: {snap['method_selected'].upper()}")
    with k2:
        render_kpi_card(
            "Latest Verdict",
            STATE_LABELS.get(str(latest["regime_status"]), str(latest["regime_status"])),
            f"Severity: {latest['severity']:.2f}",
            accent=STATE_COLORS.get(str(latest["regime_status"]), PALETTE["cyan"]),
        )
    with k3:
        render_kpi_card("Vibration RMS", f"{latest['vibration_rms']:.4f} g", f"RPM: {latest['rpm']:.0f}")
    with k4:
        render_kpi_card("Temp / Current", f"{latest['temperature_c']:.1f} °C", f"{latest['current_a']:.2f} A")
    with k5:
        render_kpi_card("Incidents / Anomalies", f"{len(snap['incidents'])} / {n_anom}", f"LLM calls: {tel['llm_call_count']}")

    # Live Telemetry + Anomaly Score Charts
    c_left, c_right = st.columns(2)
    with c_left:
        fig_score = go.Figure()
        fig_score.add_trace(
            go.Scatter(
                x=wdf["window_index"],
                y=wdf["severity"],
                mode="lines+markers",
                name="Severity",
                line={"color": PALETTE["cyan"], "width": 2},
                marker={"color": [STATE_COLORS.get(s, PALETTE["cyan"]) for s in wdf["regime_status"]], "size": 8},
            )
        )
        fig_score.add_hline(y=0.75, line_dash="dash", line_color=PALETTE["red"], annotation_text="High Severity (0.75)")
        fig_score.update_layout(title="Live Decision Severity & Verdict", xaxis_title="Window", yaxis_title="Severity (0–1)", height=290)
        st.plotly_chart(fig_score, use_container_width=True)

    with c_right:
        fig_tel = go.Figure()
        fig_tel.add_trace(go.Scatter(x=wdf["window_index"], y=wdf["vibration_rms"], mode="lines", name="Vibration RMS (g)", line={"color": PALETTE["teal"]}))
        fig_tel.add_trace(go.Scatter(x=wdf["window_index"], y=wdf["zscore_max"], mode="lines", name="Max |Z-Score|", line={"color": PALETTE["amber"]}, yaxis="y2"))
        fig_tel.update_layout(
            title="Sensor RMS & Z-Score Stream",
            xaxis_title="Window",
            yaxis_title="Vibration RMS (g)",
            yaxis2={"title": "Max |Z-Score|", "overlaying": "y", "side": "right"},
            height=290,
        )
        st.plotly_chart(fig_tel, use_container_width=True)

    # Live Incidents & Operator Approval
    st.subheader("Live Incidents & Human Approval")
    if not snap["incidents"]:
        st.success("No incidents flagged yet in this run.")
    else:
        for inc in reversed(snap["incidents"][-5:]):
            ev_id = inc["event_id"]
            status_ap = inc["approval_status"]
            with st.container(border=True):
                ic1, ic2, ic3 = st.columns([3, 1, 1])
                with ic1:
                    st.markdown(
                        f"**Incident #{inc['incident_id']}** (`{ev_id}`) · Windows `{inc['start_window']}–{inc['end_window']}` · "
                        f"Status: `{inc['regime_status']}` · Peak Severity: `{inc['peak_severity']:.2f}` · "
                        f"Approval: **`{status_ap.upper()}`** · Dispatch: `{inc.get('dispatched_via')}`"
                    )
                    st.caption(inc["diagnosis"])
                with ic2:
                    if status_ap == "pending" and st.button("Approve", key=f"app_{ev_id}", use_container_width=True, type="primary"):
                        sess.approve_incident(ev_id, actor="operator", note="Approved in Live Monitoring")
                        st.rerun()
                with ic3:
                    if status_ap == "pending" and st.button("Reject", key=f"rej_{ev_id}", use_container_width=True):
                        sess.reject_incident(ev_id, actor="operator", note="Rejected in Live Monitoring")
                        st.rerun()

    # Agent Activity Feed
    with st.expander(f"Agent Execution Log ({len(snap['agent_steps'])} steps)", expanded=True):
        if snap["agent_steps"]:
            st.dataframe(snap["agent_steps"], use_container_width=True, hide_index=True)

    render_footer()

    if auto_refresh and snap["state"] == "running":
        time.sleep(0.9)
        st.rerun()
