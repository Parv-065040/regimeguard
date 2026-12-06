"""Command-line entrypoint for RegimeGuard.

Purpose:
    Run the RegimeGuard pipeline on a CWRU `.mat` or SKAB `.csv` recording (or
    built-in `--demo` workflow) in offline or LLM-enabled mode.

Inputs:
    CLI arguments (`--demo`, `--offline`, `--dataset`, `--input`, `--reference`).

Outputs:
    Prints run summary JSON and writes audit logs + actions under `runs/`.

Usage:
    python -m regimeguard.cli --demo --offline
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from dotenv import load_dotenv
import numpy as np

from regimeguard.data.loaders import (
    Recording,
    generate_synthetic_fixture_suite,
    load_cwru_mat,
    load_skab_csv,
)
from regimeguard.pipeline import load_config, run_pipeline


def _load_recording_by_dataset(dataset: str, path: Path, regime: str | None = None) -> Recording:
    if dataset == "cwru":
        return load_cwru_mat(path, regime_label=regime)
    if dataset == "skab":
        return load_skab_csv(path, regime_label=regime)
    raise ValueError(f"Unsupported dataset: {dataset}")


def _split_skab_initial_baseline(target: Recording, win_size: int) -> tuple[Recording, list[Recording]]:
    """Use the same per-file initial normal segment baseline as `scripts/evaluate.py`."""
    if target.labels is not None:
        first_anom = int(np.argmax(target.labels > 0)) if np.any(target.labels > 0) else len(target.labels)
        fit_end = min(300, first_anom)
    else:
        fit_end = min(300, len(target.signals) // 3)
    if fit_end >= 30 and (len(target.signals) - fit_end) >= win_size:
        ref_rec = Recording(
            recording_id=f"{target.recording_id}_baseline",
            dataset=target.dataset,
            sampling_rate_hz=target.sampling_rate_hz,
            channel_names=target.channel_names,
            signals=target.signals[:fit_end],
            labels=np.zeros(fit_end, dtype=int),
            regime_label="normal_initial",
            rpm=target.rpm,
            metadata=target.metadata,
        )
        rem_rec = Recording(
            recording_id=target.recording_id,
            dataset=target.dataset,
            sampling_rate_hz=target.sampling_rate_hz,
            channel_names=target.channel_names,
            signals=target.signals[fit_end:],
            labels=target.labels[fit_end:] if target.labels is not None else None,
            regime_label=target.regime_label,
            rpm=target.rpm,
            metadata=target.metadata,
        )
        return rem_rec, [ref_rec]
    return target, []


def _resolve_demo_inputs(data_dir: Path) -> tuple[Recording, list[Recording]]:
    """Use downloaded CWRU files if present; otherwise create synthetic demo fixtures."""
    cwru_dir = data_dir / "cwru"
    ref_path = cwru_dir / "normal_0hp.mat"
    target_path = cwru_dir / "fault_or007_0hp.mat"
    if not (ref_path.exists() and target_path.exists()):
        synth_root = Path("runs/.demo_fixtures")
        paths = generate_synthetic_fixture_suite(synth_root)
        ref_path = next(p for p in paths["cwru"] if "normal_0hp" in p.name)
        target_path = next(p for p in paths["cwru"] if "fault_outer" in p.name)
    return (
        load_cwru_mat(target_path, regime_label="fault_or007", default_label=1),
        [load_cwru_mat(ref_path, regime_label="normal_0hp", default_label=0)],
    )


def build_parser() -> argparse.ArgumentParser:
    """Create CLI argument parser."""
    parser = argparse.ArgumentParser(description="RegimeGuard predictive-maintenance CLI")
    parser.add_argument("--demo", action="store_true", help="Run built-in CWRU demonstration")
    parser.add_argument("--offline", action="store_true", help="Force offline mode (LLM=none, heuristic)")
    parser.add_argument("--dataset", choices=["cwru", "skab"], default="cwru")
    parser.add_argument("--input", type=Path, help="Target recording path (.mat or .csv)")
    parser.add_argument("--reference", type=Path, nargs="*", default=[], help="Reference normal recording paths")
    parser.add_argument("--config", type=Path, default=Path("config/default.yaml"))
    parser.add_argument("--runs-dir", type=Path, default=None)
    parser.add_argument("--llm-provider", choices=["ollama", "gemini", "none"], default=None)
    parser.add_argument("--backend", choices=["laya", "jev_api", "heuristic"], default=None)
    parser.add_argument("--max-windows", type=int, default=None, help="Limit number of evaluated windows")
    parser.add_argument("--output-json", type=Path, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    args = build_parser().parse_args(argv)
    config = load_config(args.config)
    if args.runs_dir is not None:
        config.setdefault("paths", {})["runs_dir"] = str(args.runs_dir)

    if args.demo:
        target, refs = _resolve_demo_inputs(Path(config.get("paths", {}).get("data_dir", "data")))
    elif args.input is not None:
        target = _load_recording_by_dataset(args.dataset, args.input)
        refs = [_load_recording_by_dataset(args.dataset, p, regime=p.stem) for p in args.reference]
        if args.dataset == "skab" and not refs:
            win_size = int(config.get("signal", {}).get("skab_window_size", 60))
            target, refs = _split_skab_initial_baseline(target, win_size)
    else:
        print("Provide --demo or --input <path>.", file=sys.stderr)
        return 2

    result = run_pipeline(
        recording=target,
        reference_recordings=refs,
        config=config,
        llm_provider="none" if args.offline else args.llm_provider,
        decision_backend="heuristic" if args.offline else args.backend,
        offline=args.offline,
        max_windows=args.max_windows,
    )
    rendered = json.dumps(result.summary, indent=2)
    print(rendered)
    if args.output_json is not None:
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        args.output_json.write_text(rendered, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
