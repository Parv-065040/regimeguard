# Step 71: ActionPlanner

- **Timestamp:** 2026-12-06T03:08:45.035840+00:00
- **Mode:** `fallback`

## Input Summary
severity=1.0

## Reasoning
Pause for human inspection: Elevated bearing fault energy (defect_ratio=0.575, top_defect=outer_race, dominant_freq=3445.31 Hz).

## Output JSON
```json
{
  "action": "human_approval",
  "severity": 1.0,
  "confidence": 0.95,
  "needs_human_review": true,
  "detail": "Pause for human inspection: Elevated bearing fault energy (defect_ratio=0.575, top_defect=outer_race, dominant_freq=3445.31 Hz)."
}
```
