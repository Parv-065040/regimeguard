# Step 15: Diagnostician

- **Timestamp:** 2026-12-06T18:15:37.420619+00:00
- **Mode:** `fallback`

## Input Summary
window=6, status=anomaly

## Reasoning
Elevated bearing fault energy (defect_ratio=0.580, top_defect=outer_race, dominant_freq=3445.31 Hz).

## Output JSON
```json
{
  "window_index": 6,
  "regime_status": "anomaly",
  "severity": 1.0,
  "top_defect": "outer_race",
  "summary": "Elevated bearing fault energy (defect_ratio=0.580, top_defect=outer_race, dominant_freq=3445.31 Hz).",
  "cached": false
}
```
