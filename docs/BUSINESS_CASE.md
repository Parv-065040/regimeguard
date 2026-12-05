# RegimeGuard Business Case

## Problem: Alert Fatigue from Normal Operating-State Transitions

Industrial monitoring systems often rely on static statistical thresholds (such as a global z-score baseline fitted on a single idle or 0 hp reference run). When a machine legitimately changes operating state—such as a motor ramping from 0 hp to 1–3 hp—vibration amplitude and RMS energy shift. A regime-blind detector treats that legitimate load change as a fault, flooding maintenance teams with false alarms.

Conversely, applying a single specialized algorithm everywhere fails across heterogeneous plant assets: a 12 kHz bearing-vibration Hilbert envelope detector cannot detect faults on 1 Hz multi-sensor process equipment (valves, temperature, pressure, flow).

## What RegimeGuard Delivers (Measured on Real CWRU & SKAB Data)

All figures below are taken directly from [metrics.csv](file:///C:/Users/Awantika%20Kholia/regimeguard/results/metrics.csv), produced by running `scripts/evaluate.py` on the downloaded CWRU (7 `.mat` files) and SKAB (35 `.csv` files) benchmarks in offline mode (`llm_calls = 0`):

### 1. Eliminating Load-Change False Alarms on Rotating Machinery (CWRU)
- **Baseline (`A_zscore_only`)**: Triggers **115** false alarms during normal 1–3 hp load changes (`false_alarm_rate = 0.1622`), lowering precision to **0.6062** (`F1 = 0.7548`).
- **RegimeGuard (`D_strategist_regime_aware`)**: Reduces load-change false alarms from **115 to 0** (`false_alarm_rate = 0.0000`, `precision = 1.0000`) and achieves the highest F1 score (**0.8041**, `recall = 0.6723`) at **4.077 ms/window**.

### 2. Automatic Method Routing Across Heterogeneous Assets (SKAB)
- **Single-method bearing detector (`B_fft_envelope_only`)**: Fails completely on 1 Hz multi-sensor SKAB data (`precision = 0.0000`, `recall = 0.0000`, `F1 = 0.0000`) because 500–5000 Hz envelope bandpass filtering does not apply to 1 Hz process sensors.
- **RegimeGuard (`C_strategist_routed` / `D_strategist_regime_aware`)**: The `Strategist` agent inspects the signal profile once per recording and routes SKAB to multi-channel z-score analysis, recovering **0.9776** recall and **0.5949** F1 at **0.024–0.162 ms/window**.

### 3. Zero-Cost Offline Operation & Auditable Human-in-the-Loop Escalation
- **Zero LLM dependency in production**: Every agent and decision step runs deterministically offline (`llm_calls = 0`), while supporting optional `ollama` or `gemini` enrichment and `laya` / `n8n` integration when available.
- **Auditability**: Every run writes per-step markdown reasoning logs (`runs/<ts>/NN_<agent>.md`), `actions.md`, and `tickets.csv`, with `needs_human_review` gating uncertain `new_state` transitions rather than issuing blind fault alarms.

## Known Operational Limits (Measured)
- On SKAB (`1 Hz` multi-sensor water-loop data), `A_zscore_only`, `C_strategist_routed`, and `D_strategist_regime_aware` all exhibit a high `false_alarm_rate` (**0.9109**, `precision = 0.4276`) when trained solely on `anomaly-free.csv` without labeled normal operating regimes. Calibrating regime baselines per valve/operating mode is required to reduce false alarms on non-stationary process loops.
- On CWRU, `D_strategist_regime_aware` achieves **0.6723** recall (missing some lower-energy fault windows in favor of **1.0000** precision).
