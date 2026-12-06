# Step 07: Diagnostician

- **Timestamp:** 2026-12-06T18:15:37.400610+00:00
- **Mode:** `fallback`

## Input Summary
window=2, status=anomaly

## Reasoning
Elevated bearing fault energy (defect_ratio=0.564, top_defect=outer_race, dominant_freq=3445.31 Hz).

## Output JSON
```json
{
  "window_index": 2,
  "regime_status": "anomaly",
  "severity": 1.0,
  "top_defect": "outer_race",
  "summary": "Elevated bearing fault energy (defect_ratio=0.564, top_defect=outer_race, dominant_freq=3445.31 Hz).",
  "cached": false
}
```
