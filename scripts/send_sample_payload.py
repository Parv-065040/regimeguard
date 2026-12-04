"""Send a sample RegimeGuard decision payload to the n8n webhook (with local fallback).

Usage:
    python scripts/send_sample_payload.py [--url http://localhost:5678/webhook/regimeguard-decision]
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

from regimeguard.actions.local_dispatcher import LocalDispatcher
from regimeguard.actions.n8n_client import N8nClient


def build_sample_payload(severity: float, confidence: float, status: str) -> dict:
    """Create a sample payload matching the n8n workflow schema."""
    needs_review = severity >= 0.75 or confidence < 0.70
    action = "human_approval" if needs_review else ("notify" if status == "anomaly" else "auto_log")
    return {
        "recording_id": "sample_cwru_or007",
        "window_index": 4,
        "regime_status": status,
        "severity": severity,
        "confidence": confidence,
        "needs_human_review": needs_review,
        "diagnosis": "Outer-race defect energy spike at 3.5848x shaft frequency.",
        "recommended_action": action,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Send sample payload to RegimeGuard n8n webhook")
    parser.add_argument("--url", default="http://localhost:5678/webhook/regimeguard-decision")
    parser.add_argument("--severity", type=float, default=0.86)
    parser.add_argument("--confidence", type=float, default=0.91)
    parser.add_argument("--status", default="anomaly")
    parser.add_argument("--run-dir", type=Path, default=Path("runs/sample_payload"))
    args = parser.parse_args()

    payload = build_sample_payload(args.severity, args.confidence, args.status)
    client = N8nClient(webhook_url=args.url, fallback=LocalDispatcher(args.run_dir))
    receipt = client.dispatch(payload)
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
