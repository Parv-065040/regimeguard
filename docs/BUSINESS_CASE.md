# RegimeGuard Business Case

## Problem: Alert Fatigue from Normal Operating-State Transitions

Industrial monitoring systems often rely on static statistical thresholds (such as a global z-score baseline fitted on a single idle or 0 hp reference run). When a machine legitimately changes operating state—such as a motor ramping from 0 hp to 1–3 hp—vibration amplitude and RMS energy shift. A regime-blind detector treats that legitimate load change as a fault, flooding maintenance teams with false alarms.

Conversely, applying a single specialized algorithm everywhere fails across heterogeneous plant assets: a 12 kHz bearing-vibration Hilbert envelope detector cannot detect faults on 1 Hz multi-sensor process equipment (valves, temperature, pressure, flow).

## What RegimeGuard Delivers (Measured on Real CWRU & SKAB Data)

All figures below are taken directly from [metrics.csv](file:///C:/Users/Awantika%20Kholia/regimeguard/results/metrics.csv), produced by running `scripts/evaluate.py` on the downloaded CWRU (7 `.mat` files) and SKAB (35 `.csv` files) benchmarks in offline mode (`llm_calls = 0`):

### 1. Eliminating Load-Change False Alarms on Rotating Machinery (CWRU)
- **Trivial baseline (`0_always_alarm`)**: Triggers **709** load-change false alarms on `cwru` (`F1 = 0.3330`, `ROC-AUC = 0.5000`, `false_alarm_rate = 1.0000`) and **237** on `cwru_regime_0_2hp` (`F1 = 0.5990`).
- **Z-score baseline (`A_zscore_only`)**: Triggers **115** false alarms during normal 1–3 hp load changes on `cwru` (`false_alarm_rate = 0.1622`, `precision = 0.6062`, `F1 = 0.7548`, `ROC-AUC = 1.0000`) and **193** false alarms on unseen `normal_3hp` in `cwru_regime_0_2hp` (`false_alarm_rate = 0.8143`, `F1 = 0.6472`).
- **RegimeGuard (`D_strategist_regime_aware`)**: Reduces load-change false alarms to **0** on both splits (`false_alarm_rate = 0.0000`, `precision = 1.0000`), classifying all **237/237** unseen `normal_3hp` windows as `new_state` rather than `anomaly`, and achieves the highest F1 score (**0.8041** on `cwru` at **1.450 ms/window**; **0.8121** on `cwru_regime_0_2hp` at **1.417 ms/window**).

### 2. Automatic Method Routing Across Heterogeneous Assets (SKAB)
- **Single-method bearing detector (`B_fft_envelope_only`)**: Fails completely on 1 Hz multi-sensor SKAB data (`precision = 0.0000`, `recall = 0.0000`, `F1 = 0.0000`, `ROC-AUC = 0.5000`) because 500–5000 Hz envelope bandpass filtering does not apply to 1 Hz process sensors.
- **Trivial baseline (`0_always_alarm`)**: Achieves `F1 = 0.7232` on `skab` (`precision = 0.5665`, `ROC-AUC = 0.5000`, `false_alarm_rate = 1.0000`) and `F1 = 0.7283` on `skab_heldout` purely due to SKAB's class balance.
- **RegimeGuard (`C_strategist_routed` / `D_strategist_regime_aware`)**: The `Strategist` agent inspects the signal profile once per recording and routes SKAB to multi-channel z-score analysis (fitted per file on the initial normal segment):
  - **Tuned-on-all (`skab`, threshold `5.0`)**: **0.8206** F1 (`precision = 0.7706`, `recall = 0.8776`, `false_alarm_rate = 0.3413`, `ROC-AUC = 0.8154` for C / `0.7887` for D) at **0.013–0.099 ms/window**.
  - **Held-out (`skab_heldout`, threshold `4.0` tuned on 17 even files, scored on 17 odd files)**: **0.7928** F1 (`precision = 0.6770`, `recall = 0.9563`, `false_alarm_rate = 0.6117`, `ROC-AUC = 0.8632` for C / `0.7664` for D) at **0.012–0.103 ms/window**.

### 3. Zero-Cost Offline Operation & Auditable Human-in-the-Loop Escalation
- **Zero LLM dependency in production**: Every agent and decision step runs deterministically offline (`llm_calls = 0`), while supporting optional `ollama` or `gemini` enrichment and `laya` / `n8n` integration when available.
- **Auditability**: Every run writes per-step markdown reasoning logs (`runs/<ts>/NN_<agent>.md`), `actions.md`, and `tickets.csv`, with `needs_human_review` gating uncertain `new_state` transitions rather than issuing blind fault alarms.

## Limitations (Measured)
- **CWRU ball-fault recall (`0.0169` on `cwru`, `0.0508` on `cwru_regime_0_2hp` for D; `0.0000` for B/C)**: `D_strategist_regime_aware` achieves `1.0000` recall on `inner_race` and `outer_race` faults, but Hilbert envelope defect energy misses `b007_0hp` ball faults.
- **SKAB per-file baseline & held-out generalization (`FAR = 0.3413` tuned-on-all vs `0.6117` held-out)**: Fitting on `anomaly-free.csv` does not generalize across SKAB runs due to inter-run baseline drift; per-file initial normal fitting achieves `F1 = 0.8206` tuned-on-all (`5.0`) and `F1 = 0.7928` (`FAR = 0.6117`) on the held-out odd-file split (`4.0`).
