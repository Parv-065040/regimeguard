"""Timestamped markdown and JSONL audit logger for RegimeGuard runs.

Purpose:
    Create a unique `runs/YYYY-MM-DD_HH-MM-SS/` directory per pipeline run
    and write structured markdown (`NN_<agent>.md`, `report.md`), machine-readable
    JSONL (`events.jsonl`), and run metadata (`run_metadata.json`).
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re
from typing import Any, Literal


def _unique_run_dir(runs_root: Path) -> Path:
    """Create a timestamped directory, appending a counter if called within the same second."""
    runs_root.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    candidate = runs_root / stamp
    suffix = 1
    while candidate.exists():
        candidate = runs_root / f"{stamp}_{suffix:02d}"
        suffix += 1
    candidate.mkdir(parents=True, exist_ok=False)
    return candidate


def _slugify(agent_name: str) -> str:
    """Convert an agent display name into a clean lowercase snake_case filename token."""
    snake = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", agent_name.strip())
    cleaned = re.sub(r"[^a-z0-9]+", "_", snake.lower()).strip("_")
    return cleaned or "agent"


class RunLogger:
    """Writes per-step markdown and JSONL audit logs under `runs/YYYY-MM-DD_HH-MM-SS/`."""

    def __init__(self, runs_root: Path | str = Path("runs"), run_dir: Path | None = None) -> None:
        self.runs_root = Path(runs_root)
        if run_dir is not None:
            self.run_dir = Path(run_dir)
            self.run_dir.mkdir(parents=True, exist_ok=True)
        else:
            self.run_dir = _unique_run_dir(self.runs_root)
        self.events_path = self.run_dir / "events.jsonl"
        self.metadata_path = self.run_dir / "run_metadata.json"
        self.report_path = self.run_dir / "report.md"

    def log_agent_step(
        self,
        step_num: int,
        agent_name: str,
        input_summary: str,
        reasoning: str,
        output_data: dict[str, Any],
        mode: Literal["llm", "fallback"],
        latency_ms: float | None = None,
        provider: str | None = None,
        model: str | None = None,
        error: str | None = None,
    ) -> Path:
        """Write `NN_<agent>.md` with input, reasoning, JSON output, timestamp, and mode."""
        timestamp = datetime.now(timezone.utc).isoformat()
        filename = f"{step_num:02d}_{_slugify(agent_name)}.md"
        out_path = self.run_dir / filename

        payload_json = json.dumps(output_data, indent=2, default=str)
        meta_lines = [
            f"- **Timestamp:** {timestamp}",
            f"- **Mode:** `{mode}`",
        ]
        if provider:
            meta_lines.append(f"- **Provider:** `{provider}`")
        if model:
            meta_lines.append(f"- **Model:** `{model}`")
        if latency_ms is not None:
            meta_lines.append(f"- **Latency (ms):** {latency_ms:.2f}")
        if error:
            meta_lines.append(f"- **Fallback Reason:** {error}")

        content = (
            f"# Step {step_num:02d}: {agent_name}\n\n"
            + "\n".join(meta_lines)
            + f"\n\n## Input Summary\n{input_summary}\n\n"
            f"## Reasoning\n{reasoning}\n\n"
            f"## Output JSON\n```json\n{payload_json}\n```\n"
        )
        out_path.write_text(content, encoding="utf-8")
        self.append_event(
            "agent_step",
            {
                "step_num": step_num,
                "agent": agent_name,
                "mode": mode,
                "provider": provider,
                "model": model,
                "latency_ms": round(float(latency_ms), 2) if latency_ms is not None else None,
                "error": error,
                "input_summary": input_summary,
                "artifact": filename,
            },
        )
        return out_path

    def append_event(self, event_type: str, payload: dict[str, Any]) -> Path:
        """Append one machine-readable JSONL event to `events.jsonl`."""
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": event_type,
            **payload,
        }
        with self.events_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, default=str) + "\n")
        return self.events_path

    def write_metadata(self, metadata: dict[str, Any]) -> Path:
        """Write or update `run_metadata.json` (never include secrets)."""
        safe = {
            k: v
            for k, v in metadata.items()
            if "key" not in k.lower() and "secret" not in k.lower() and "token" not in k.lower()
        }
        self.metadata_path.write_text(json.dumps(safe, indent=2, default=str), encoding="utf-8")
        return self.metadata_path

    def write_report(self, markdown_text: str) -> Path:
        """Write final human-readable `report.md`."""
        self.report_path.write_text(markdown_text, encoding="utf-8")
        return self.report_path
