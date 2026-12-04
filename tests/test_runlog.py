"""Unit tests for timestamped markdown audit run logger."""

from __future__ import annotations

import json
from pathlib import Path
import re

from regimeguard.runlog import RunLogger


def test_run_logger_creates_timestamped_dir_and_agent_markdown(tmp_path: Path) -> None:
    logger = RunLogger(runs_root=tmp_path)
    assert logger.run_dir.exists()
    assert re.match(r"^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}", logger.run_dir.name)

    md_path = logger.log_agent_step(
        step_num=1,
        agent_name="Profiler",
        input_summary="Recording 97 (12000 Hz, 2 channels)",
        reasoning="Computed RMS and dominant spectral peaks.",
        output_data={"sampling_rate_hz": 12000.0, "is_periodic": True},
        mode="fallback",
    )
    assert md_path == logger.run_dir / "01_profiler.md"
    content = md_path.read_text(encoding="utf-8")
    assert "Profiler" in content
    assert "fallback" in content
    assert "Recording 97" in content
    assert "Computed RMS" in content
    assert "Timestamp:" in content
    # Ensure embedded JSON block is valid JSON
    json_block = content.split("```json\n", 1)[1].split("\n```", 1)[0]
    parsed = json.loads(json_block)
    assert parsed["sampling_rate_hz"] == 12000.0
