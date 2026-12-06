# Step 74: Reporter

- **Timestamp:** 2026-12-06T18:15:37.633718+00:00
- **Mode:** `fallback`

## Input Summary
recording=fault_or007_0hp

## Reasoning
Completed fault_or007_0hp via none.

## Output JSON
```json
{
  "recording_id": "fault_or007_0hp",
  "dataset": "cwru",
  "method_selected": "fft",
  "decision_backend": "heuristic",
  "llm_provider": "none",
  "llm_call_count": 0,
  "total_windows": 59,
  "counts": {
    "known_state": 0,
    "new_state": 0,
    "anomaly": 59
  },
  "incident_count": 1,
  "incidents": [
    {
      "incident_id": 1,
      "recording_id": "fault_or007_0hp",
      "start_window": 0,
      "end_window": 58,
      "window_count": 59,
      "peak_severity": 1.0,
      "regime_status": "anomaly",
      "confidence": 0.95,
      "needs_human_review": true,
      "diagnosis": "Elevated bearing fault energy (defect_ratio=0.569, top_defect=outer_race, dominant_freq=3445.31 Hz).",
      "recommended_action": "human_approval"
    }
  ],
  "n8n_reachable": false,
  "latency_ms_total": 293.33,
  "stage_timings_ms": {
    "profile_and_strategy": 2.57,
    "fit_baselines": 37.19,
    "n8n_probe": 0.0,
    "evidence": 180.89,
    "decision": 0.99,
    "diagnosis_and_plan": 61.81,
    "dispatch": 1.84
  },
  "run_dir": "runs\\2026-12-06_23-45-37",
  "headline": "Completed fault_or007_0hp via none."
}
```
