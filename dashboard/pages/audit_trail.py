"""Agent Activity & Audit Trail page: inspect run metadata, step markdowns, and JSONL logs."""

from __future__ import annotations

from pathlib import Path
import re

import pandas as pd
import streamlit as st

from lib.data import list_run_directories, load_run_artifacts
from lib.theme import PALETTE, mode_pill_html, render_footer, render_kpi_card, render_page_header


def _parse_agent_md_summary(path: Path) -> dict[str, str]:
    """Extract step number, agent name, execution mode, provider/model, and latency from `NN_<agent>.md`."""
    text = path.read_text(encoding="utf-8")
    mode_m = re.search(r"\*\*Mode:\*\*\s*`([^`]+)`", text)
    prov_m = re.search(r"\*\*Provider:\*\*\s*`([^`]+)`", text)
    mod_m = re.search(r"\*\*Model:\*\*\s*`([^`]+)`", text)
    lat_m = re.search(r"\*\*Latency \(ms\):\*\*\s*([0-9.]+)", text)
    in_m = re.search(r"## Input Summary\s*\n([^\n]+)", text)
    parts = path.stem.split("_", 1)
    return {
        "file": path.name,
        "step": parts[0] if parts else "",
        "agent": parts[1] if len(parts) > 1 else path.stem,
        "mode": mode_m.group(1) if mode_m else "unknown",
        "provider": prov_m.group(1) if prov_m else "-",
        "model": mod_m.group(1) if mod_m else "-",
        "latency_ms": lat_m.group(1) if lat_m else "-",
        "input_summary": in_m.group(1).strip() if in_m else "",
    }


def render() -> None:
    """Render the Agent Activity & Audit Trail page."""
    render_page_header(
        "Agent Activity & Audit Trail",
        "Every Profiler, Strategist, Diagnostician, ActionPlanner, and Reporter step is saved on disk for inspection.",
    )

    runs = list_run_directories()
    if not runs:
        st.warning("No run directories available.")
        render_footer()
        return

    run_map = {r["label"]: Path(r["path"]) for r in runs}
    chosen_label = st.selectbox("Select run directory", options=list(run_map.keys()), index=0)
    run_dir = run_map[chosen_label]

    art = load_run_artifacts(run_dir)
    meta = art["metadata"]
    tel = meta.get("agent_telemetry", {})
    md_files: list[Path] = art["agent_md_files"]

    step_rows = [_parse_agent_md_summary(p) for p in md_files]
    llm_steps = sum(1 for r in step_rows if r["mode"] == "llm")
    fb_steps = sum(1 for r in step_rows if r["mode"] != "llm")

    provider = tel.get("provider") or meta.get("llm_provider") or (step_rows[0]["provider"] if step_rows else "none")
    model = tel.get("model") or (step_rows[0]["model"] if step_rows else "-")

    exec_pill = (
        mode_pill_html(f"VERIFIED LLM EXECUTION ({provider}/{model})", PALETTE["green"])
        if llm_steps > 0
        else mode_pill_html("DETERMINISTIC FALLBACK EXECUTION", PALETTE["amber"])
    )
    st.markdown(exec_pill, unsafe_allow_html=True)
    st.markdown("<div style='height: 0.5rem;'></div>", unsafe_allow_html=True)

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Agent Steps Logged", str(len(step_rows)), run_dir.name)
    with k2:
        render_kpi_card("LLM Calls", str(llm_steps), f"Provider: {provider}", accent=PALETTE["green"] if llm_steps else PALETTE["muted"])
    with k3:
        render_kpi_card("Fallback Steps", str(fb_steps), "Deterministic tools", accent=PALETTE["amber"])
    with k4:
        render_kpi_card("Audit Events (JSONL)", str(len(art["events"])), f"Notifications: {len(art['notifications'])}")

    if art["report_md"]:
        with st.expander("Executive Run Report (`report.md`)", expanded=True):
            st.markdown(art["report_md"])

    if step_rows:
        st.subheader("Agent Step Summary Table")
        st.dataframe(pd.DataFrame(step_rows), use_container_width=True, hide_index=True)

        st.subheader("Inspect Individual Agent Step (`NN_<agent>.md`)")
        file_map = {p.name: p for p in md_files}
        selected_md = st.selectbox("Select agent step markdown", options=list(file_map.keys()), index=0)
        with st.container(border=True):
            st.markdown(file_map[selected_md].read_text(encoding="utf-8"))
    else:
        st.info("No numbered agent markdown files found in this directory.")

    t1, t2, t3 = st.tabs(["Run Metadata (`run_metadata.json`)", "Events Log (`events.jsonl`)", "Notifications (`notifications.jsonl`)"])
    with t1:
        if meta:
            st.json(meta)
        else:
            st.caption("No `run_metadata.json` in this legacy sample run.")
    with t2:
        if art["events"]:
            st.dataframe(pd.DataFrame(art["events"]).tail(100), use_container_width=True, hide_index=True)
        else:
            st.caption("No `events.jsonl` recorded for this run.")
    with t3:
        if art["notifications"]:
            st.dataframe(pd.DataFrame(art["notifications"]), use_container_width=True, hide_index=True)
        else:
            n8n_md = run_dir / "n8n_status.md"
            if n8n_md.exists():
                st.markdown(n8n_md.read_text(encoding="utf-8"))
            else:
                st.caption("No notification records found.")

    render_footer()
