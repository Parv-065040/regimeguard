"""Timestamped markdown audit logger for RegimeGuard agent runs.

Purpose:
    Create a unique `runs/YYYY-MM-DD_HH-MM-SS/` directory per pipeline run
    and write one structured markdown file (`NN_<agent>.md`) for every agent step.

Inputs:
    Agent step metadata: step number, agent name, input summary, reasoning,
    JSON-serializable output dict, and execution mode (`"llm"` or `"fallback"`).

Outputs:
    Path to the created markdown file inside `runs/<timestamp>/`.

Usage:
    >>> from pathlib import Path
    >>> from regimeguard.runlog import RunLogger
    >>> logger = RunLogger(Path("runs"))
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
    """Writes per-step markdown audit logs under `runs/YYYY-MM-DD_HH-MM-SS/`."""

    def __init__(self, runs_root: Path | str = Path("runs"), run_dir: Path | None = None) -> None:
        self.runs_root = Path(runs_root)
        if run_dir is not None:
            self.run_dir = Path(run_dir)
            self.run_dir.mkdir(parents=True, exist_ok=True)
        else:
            self.run_dir = _unique_run_dir(self.runs_root)

    def log_agent_step(
        self,
        step_num: int,
        agent_name: str,
        input_summary: str,
        reasoning: str,
        output_data: dict[str, Any],
        mode: Literal["llm", "fallback"],
    ) -> Path:
        """Write `NN_<agent>.md` with input, reasoning, JSON output, timestamp, and mode."""
        timestamp = datetime.now(timezone.utc).isoformat()
        filename = f"{step_num:02d}_{_slugify(agent_name)}.md"
        out_path = self.run_dir / filename

        payload_json = json.dumps(output_data, indent=2, default=str)
        content = (
            f"# Step {step_num:02d}: {agent_name}\n\n"
            f"- **Timestamp:** {timestamp}\n"
            f"- **Mode:** `{mode}`\n\n"
            f"## Input Summary\n{input_summary}\n\n"
            f"## Reasoning\n{reasoning}\n\n"
            f"## Output JSON\n```json\n{payload_json}\n```\n"
        )
        out_path.write_text(content, encoding="utf-8")
        return out_path
