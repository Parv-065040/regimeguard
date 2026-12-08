"""Data loading helpers for metrics, bundled samples, run artifacts, and docs."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import streamlit as st
import yaml


def get_repo_root() -> Path:
    """Return the repository root path regardless of working directory."""
    return Path(__file__).resolve().parent.parent.parent


def ensure_src_on_path() -> Path:
    """Ensure `<repo>/src` is on `sys.path` so `regimeguard` imports cleanly."""
    src_dir = get_repo_root() / "src"
    if str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))
    return src_dir


def load_env_safe() -> None:
    """Load `.env` if `python-dotenv` is installed (never exposes values)."""
    try:
        from dotenv import load_dotenv

        env_path = get_repo_root() / ".env"
        if env_path.exists():
            load_dotenv(env_path, override=False)
    except ImportError:
        pass


def get_environment_status() -> dict[str, Any]:
    """Return safe boolean/non-secret environment configuration status."""
    load_env_safe()
    return {
        "llm_provider_env": os.getenv("LLM_PROVIDER", "none"),
        "gemini_key_configured": bool(os.getenv("GEMINI_API_KEY", "").strip()),
        "gemini_model_env": os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        "n8n_webhook_url": os.getenv("N8N_WEBHOOK_URL", "http://localhost:5678/webhook/regimeguard-decision"),
    }


def load_metrics_df(metrics_path: Path | None = None) -> pd.DataFrame:
    """Load `results/metrics.csv` generically; return empty DataFrame if missing."""
    path = metrics_path or (get_repo_root() / "results" / "metrics.csv")
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path)


@st.cache_data(show_spinner=False)
def load_metrics() -> pd.DataFrame:
    """Cached wrapper around `load_metrics_df`."""
    return load_metrics_df()


def summarize_metrics_kpis(df: pd.DataFrame) -> dict[str, Any]:
    """Compute generic KPIs from `metrics.csv` without hard-coding dataset or method names."""
    if df.empty or "dataset" not in df.columns or "method" not in df.columns:
        return {
            "datasets": [],
            "methods": [],
            "has_roc_auc": False,
            "fault_recall_cols": [],
            "best_per_dataset": {},
            "baseline_always_alarm": {},
            "zscore_load_change_fa": None,
            "regime_aware_load_change_fa": None,
        }

    datasets = list(dict.fromkeys(df["dataset"].astype(str).tolist()))
    methods = list(dict.fromkeys(df["method"].astype(str).tolist()))
    has_roc_auc = bool("roc_auc" in df.columns and df["roc_auc"].notna().any())
    fault_recall_cols = [
        col for col in df.columns if col.endswith("_recall") and col != "recall" and df[col].notna().any()
    ]

    best_per_dataset: dict[str, dict[str, Any]] = {}
    baseline_always_alarm: dict[str, float] = {}
    for ds in datasets:
        sub = df[df["dataset"] == ds]
        always_rows = sub[sub["method"].astype(str).str.contains("always_alarm", case=False, na=False)]
        if not always_rows.empty and "f1" in always_rows.columns:
            baseline_always_alarm[ds] = float(always_rows.iloc[0]["f1"])

        candidates = sub[~sub["method"].astype(str).str.contains("always_alarm", case=False, na=False)]
        if candidates.empty:
            candidates = sub
        if "f1" in candidates.columns and candidates["f1"].notna().any():
            best_row = candidates.loc[candidates["f1"].idxmax()]
            best_per_dataset[ds] = {
                "method": str(best_row["method"]),
                "f1": float(best_row["f1"]),
                "precision": float(best_row["precision"]) if pd.notna(best_row.get("precision")) else None,
                "recall": float(best_row["recall"]) if pd.notna(best_row.get("recall")) else None,
            }

    zscore_load_fa = None
    regime_load_fa = None
    if "load_change_false_alarms" in df.columns:
        z_rows = df[df["method"].astype(str).str.contains("zscore_only", case=False, na=False)]
        r_rows = df[df["method"].astype(str).str.contains("regime_aware", case=False, na=False)]
        if not z_rows.empty and z_rows["load_change_false_alarms"].notna().any():
            zscore_load_fa = int(z_rows["load_change_false_alarms"].fillna(0).sum())
        if not r_rows.empty and r_rows["load_change_false_alarms"].notna().any():
            regime_load_fa = int(r_rows["load_change_false_alarms"].fillna(0).sum())

    return {
        "datasets": datasets,
        "methods": methods,
        "has_roc_auc": has_roc_auc,
        "fault_recall_cols": fault_recall_cols,
        "best_per_dataset": best_per_dataset,
        "baseline_always_alarm": baseline_always_alarm,
        "zscore_load_change_fa": zscore_load_fa,
        "regime_aware_load_change_fa": regime_load_fa,
    }


@st.cache_data(show_spinner=False)
def load_config_dict() -> dict[str, Any]:
    """Load `config/default.yaml` safely."""
    cfg_path = get_repo_root() / "config" / "default.yaml"
    if not cfg_path.exists():
        return {}
    with cfg_path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return data if isinstance(data, dict) else {}


def list_bundled_samples() -> list[dict[str, str]]:
    """Return metadata descriptors for all bundled sample files in `dashboard/samples/`."""
    samples_dir = get_repo_root() / "dashboard" / "samples"
    if not samples_dir.exists():
        return []

    label_map = {
        "cwru_normal_0hp": "CWRU Normal (0 hp load)",
        "cwru_normal_1hp": "CWRU Normal (1 hp load)",
        "cwru_normal_2hp": "CWRU Normal (2 hp load)",
        "cwru_normal_3hp": "CWRU Normal (3 hp load)",
        "cwru_fault_ir007_0hp": "CWRU Inner Race Fault (0.007 in, 0 hp)",
        "cwru_fault_b007_0hp": "CWRU Ball Fault (0.007 in, 0 hp)",
        "cwru_fault_or007_0hp": "CWRU Outer Race Fault (0.007 in, 0 hp)",
        "skab_valve1_0": "SKAB Valve1 Run 0 (multi-sensor, ~1 Hz)",
        "skab_other_1": "SKAB Other Run 1 (multi-sensor, ~1 Hz)",
    }

    items: list[dict[str, str]] = []
    for path in sorted(samples_dir.iterdir()):
        if path.suffix == ".npz":
            sid = path.stem
            items.append({"id": sid, "label": label_map.get(sid, sid), "dataset": "cwru", "path": str(path)})
        elif path.name.endswith(".csv.gz"):
            sid = path.name[: -len(".csv.gz")]
            items.append({"id": sid, "label": label_map.get(sid, sid), "dataset": "skab", "path": str(path)})
    return items


@st.cache_data(show_spinner=False)
def load_sample_recording(sample_id: str) -> Any:
    """Load a bundled `.npz` or `.csv.gz` sample into a `regimeguard.data.loaders.Recording`."""
    ensure_src_on_path()
    from regimeguard.data.loaders import Recording

    samples_dir = get_repo_root() / "dashboard" / "samples"
    npz_path = samples_dir / f"{sample_id}.npz"
    if npz_path.exists():
        with np.load(npz_path, allow_pickle=False) as data:
            signals = np.asarray(data["signals"], dtype=np.float64)
            labels = np.asarray(data["labels"], dtype=np.int64) if "labels" in data else None
            fs = float(data["sampling_rate_hz"][0])
            rpm = float(data["rpm"][0]) if "rpm" in data else 1797.0
            rec_id = str(data["recording_id"][0]) if "recording_id" in data else sample_id
            regime_lbl = str(data["regime_label"][0]) if "regime_label" in data else rec_id
            ch_names = [str(c) for c in data["channel_names"]] if "channel_names" in data else ["DE_time"]
        return Recording(
            recording_id=rec_id,
            dataset="cwru",
            sampling_rate_hz=fs,
            channel_names=ch_names,
            signals=signals,
            labels=labels,
            regime_label=regime_lbl,
            rpm=rpm,
            metadata={"source_path": str(npz_path)},
        )

    csv_gz_path = samples_dir / f"{sample_id}.csv.gz"
    if csv_gz_path.exists():
        df = pd.read_csv(csv_gz_path, sep=None, engine="python", compression="gzip")
        ignored = {"datetime", "anomaly", "changepoint"}
        sensor_cols = [c for c in df.columns if c.lower() not in ignored]
        signals = df[sensor_cols].astype(np.float64).to_numpy()
        anom_col = next((c for c in df.columns if c.lower() == "anomaly"), None)
        labels = df[anom_col].fillna(0).astype(np.int64).to_numpy() if anom_col else None
        return Recording(
            recording_id=sample_id,
            dataset="skab",
            sampling_rate_hz=1.0,
            channel_names=sensor_cols,
            signals=signals,
            labels=labels,
            regime_label=sample_id,
            rpm=None,
            metadata={"source_path": str(csv_gz_path)},
        )

    raise FileNotFoundError(f"Bundled sample not found: {sample_id}")


def load_cwru_reference_recordings() -> list[Any]:
    """Load CWRU normal 0-2 hp recordings as known regime references."""
    refs = []
    for sid in ("cwru_normal_0hp", "cwru_normal_1hp", "cwru_normal_2hp"):
        try:
            refs.append(load_sample_recording(sid))
        except FileNotFoundError:
            continue
    return refs


def list_run_directories() -> list[dict[str, str]]:
    """List available run directories (`docs/sample_run_incident_outer_race` and `runs/*`)."""
    root = get_repo_root()
    runs: list[dict[str, str]] = []
    runs_dir = root / "runs"
    if runs_dir.exists():
        for p in sorted(runs_dir.iterdir(), reverse=True):
            if p.is_dir() and not p.name.startswith("."):
                runs.append({"label": f"Live/Run: {p.name}", "path": str(p)})
    sample_inc = root / "docs" / "sample_run_incident_outer_race"
    if sample_inc.exists():
        runs.append({"label": "Reference Sample: sample_run_incident_outer_race", "path": str(sample_inc)})
    return runs


def load_tickets_df(run_dir: Path) -> pd.DataFrame:
    """Load `tickets.csv` from a run directory, normalizing per-incident or per-window columns."""
    tickets_path = run_dir / "tickets.csv"
    if not tickets_path.exists():
        return pd.DataFrame()
    df = pd.read_csv(tickets_path)
    if df.empty:
        return df
    # Normalize severity column generically
    if "severity" not in df.columns and "peak_severity" in df.columns:
        df["severity"] = df["peak_severity"]
    if "peak_severity" not in df.columns and "severity" in df.columns:
        df["peak_severity"] = df["severity"]
    if "approval_status" not in df.columns:
        df["approval_status"] = np.where(df.get("needs_human_review", False), "pending", "auto_logged")
    return df


def load_run_artifacts(run_dir: Path) -> dict[str, Any]:
    """Load metadata, events, notifications, agent markdown files, and report from a run dir."""
    meta_path = run_dir / "run_metadata.json"
    metadata = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}

    events: list[dict[str, Any]] = []
    ev_path = run_dir / "events.jsonl"
    if ev_path.exists():
        for line in ev_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    continue

    notifications: list[dict[str, Any]] = []
    notif_path = run_dir / "notifications.jsonl"
    if notif_path.exists():
        for line in notif_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    notifications.append(json.loads(line))
                except json.JSONDecodeError:
                    continue

    agent_md_files = sorted(
        [p for p in run_dir.glob("[0-9][0-9]_*.md")],
        key=lambda p: p.name,
    )
    report_path = run_dir / "report.md"
    report_md = report_path.read_text(encoding="utf-8") if report_path.exists() else ""

    return {
        "metadata": metadata,
        "events": events,
        "notifications": notifications,
        "agent_md_files": agent_md_files,
        "report_md": report_md,
    }
