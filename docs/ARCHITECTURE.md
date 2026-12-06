# RegimeGuard Architecture

RegimeGuard is a four-layer, locally runnable predictive-maintenance pipeline designed to separate **faults** from **normal operating-regime transitions** (such as motor load changes) while remaining 100% functional offline.

## System Overview

```mermaid
flowchart TD
    Data["CWRU (.mat, 12 kHz) / SKAB (.csv, 1 Hz)"] --> Loaders["Data Loaders (Recording)"]
    Loaders --> Profiler["Agent 1: Profiler"]
    Profiler --> Strategist["Agent 2: Strategist (fft vs zscore)"]
    Strategist -->|"High-rate periodic (>=500 Hz)"| FFTEnv["Signal Layer: Windows + Hann FFT + Hilbert Envelope"]
    Strategist -->|"Low-rate multi-sensor (<500 Hz)"| ZScore["Signal Layer: Windows + Multi-Channel Z-Score"]
    FFTEnv --> RegimeFP["Regime Layer: RegimeFingerprinter (Centroids)"]
    ZScore --> RegimeFP
    RegimeFP --> Evidence["WindowEvidence"]
    Evidence --> Decision["Decision Layer: Laya / Jev API / Heuristic Fallback"]
    Decision -->|"known_state | new_state | anomaly"| Router{"Flagged or New State?"}
    Router -->|"No (normal)"| Reporter["Agent 5: Reporter"]
    Router -->|"Yes (cached by signature)"| Diagnostician["Agent 3: Diagnostician"]
    Diagnostician --> Planner["Agent 4: ActionPlanner"]
    Planner --> ActionLayer["Action Layer: n8n Webhook -> LocalDispatcher Fallback"]
    ActionLayer --> Artifacts["runs/<ts>/NN_<agent>.md, n8n_status.md, actions.md, tickets.csv, window_details.csv"]
    Reporter --> Artifacts
```

## The Four Pipeline Layers

### 1. Signal Layer (`src/regimeguard/signal/`)
- **Windowing (`windows.py`)**: Segments `(n_samples, n_channels)` arrays into fixed `WindowSlice` objects. Supports overlap (`step_size`) and `pad_short=True` so short recordings never produce empty arrays or `NaN` reductions.
- **Z-Score (`zscore.py`)**: Fits per-channel mean and standard deviation on reference normal recordings, clamping near-zero standard deviations (`std < eps`) to prevent `NaN`/`inf` on stuck sensors.
- **Hann FFT (`fft_features.py`)**: Computes DC-removed, Hann-windowed `rfft` magnitudes, top frequency peaks, band energies (`low`, `mid`, `high`), spectral centroid, and RMS. Every executable line is explained in [FFT_LINE_BY_LINE.md](file:///C:/Users/Awantika%20Kholia/regimeguard/docs/FFT_LINE_BY_LINE.md).
- **Hilbert Envelope (`envelope.py`)**: Bandpass-filters high-rate vibration signals (`500–5000 Hz` by default), extracts the analytic signal amplitude via `scipy.signal.hilbert`, and checks envelope spectrum energy around CWRU bearing defect multiples (`inner_race=5.4152`, `outer_race=3.5848`, `ball_spin=4.7135`, `cage=0.39828`) multiplied by shaft frequency (`RPM / 60`).

### 2. Regime & Decision Layer (`src/regimeguard/regime/`, `src/regimeguard/decision/`)
- **Regime Fingerprinting (`RegimeFingerprinter`)**: Extracts standardized spectral/amplitude feature vectors per window, fits per-regime centroids on baseline recordings, and classifies each test window as `is_known=True` or `is_known=False` against `distance_threshold`.
- **Decision Engine (`DecisionEngine`)**: Consumes `WindowEvidence` and returns a `DecisionResult` (`regime_status` in `{"known_state", "new_state", "anomaly"}`, `severity`, `needs_human_review`, `confidence`, `rationale`, `backend`).
  - `LayaBackend` (`laya==0.5.12`) and `JevApiBackend` (hosted API) are supported, and both fall back cleanly to `HeuristicDecisionEngine` when offline, unconfigured, or missing credentials.

### 3. Agent & Audit Layer (`src/regimeguard/agents/`, `src/regimeguard/runlog.py`)
- **Five crewAI Agents (`RegimeGuardCrew`)**:
  1. `Profiler`: Summarizes sampling rate, channel count, and RMS statistics once per recording.
  2. `Strategist`: Routes high-rate periodic signals (`>= 500 Hz`) to `"fft"` and low-rate multi-sensor signals (`< 500 Hz`) to `"zscore"`.
  3. `Diagnostician`: Explains flagged windows (`anomaly` or `new_state`), cached by signature (`cache_diagnoses: true`) so repeated windows do not trigger extra LLM calls.
  4. `ActionPlanner`: Maps severity, confidence, and `needs_human_review` to an action tier (`auto_log`, `notify`, or `human_approval`).
  5. `Reporter`: Produces the run summary.
- **Deterministic Offline Mode**: When `LLM_PROVIDER=none` (default in `config/default.yaml`), `crewAI` is not invoked (`llm_calls = 0`) and deterministic tool-backed fallbacks execute every step.
- **Audit Trail (`RunLogger`)**: Writes `runs/YYYY-MM-DD_HH-MM-SS/NN_<agent>.md` for every step with input summary, reasoning, output JSON, ISO timestamp, and `llm` vs `fallback` mode.

### 4. Action Layer (`src/regimeguard/actions/`, `n8n/`)
- **Incident Grouping (`pipeline.py`)**: Consecutive flagged windows are grouped into incidents (`incident_id`, `start_window`, `end_window`, `window_count`, `peak_severity`), dispatching one ticket and one action per incident while saving full per-window evidence and decisions to `window_details.csv`.
- **`N8nClient`**: Probes webhook reachability once per run with a short timeout (`probe_timeout_seconds: 0.25`), logs status to `n8n_status.md`, and POSTs incident payloads when reachable or skips n8n immediately when down/offline.
- **`LocalDispatcher`**: Always available as an automatic fallback when `n8n` is unreachable or disabled, appending one entry per incident to `actions.md` and `tickets.csv` inside the run directory.

## Verified Benchmark Summary (`results/metrics.csv`)

Evaluated offline (`llm_calls = 0`) on the downloaded CWRU (7 `.mat` files, zero-leakage splits on `normal_0hp.mat` and `normal_0..2hp.mat`) and SKAB (34 labeled `.csv` files, per-file `ZScoreDetector` fit on `min(300, first_anom_idx)` and scored strictly on remaining samples) datasets:

| Dataset | Method | Precision | Recall | F1 | ROC-AUC | False Alarm Rate | Load-Change FA | Inner / Ball / Outer Recall | Latency (ms/win) |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|
| cwru | 0_always_alarm | 0.1998 | 1.0000 | 0.3330 | 0.5000 | 1.0000 | 709 | 1.0000 / 1.0000 / 1.0000 | 0.000 |
| cwru | A_zscore_only | 0.6062 | 1.0000 | 0.7548 | 1.0000 | 0.1622 | 115 | 1.0000 / 1.0000 / 1.0000 | 0.072 |
| cwru | B_fft_envelope_only | 1.0000 | 0.6667 | 0.8000 | 0.9634 | 0.0000 | 0 | 1.0000 / 0.0000 / 1.0000 | 1.251 |
| cwru | C_strategist_routed | 1.0000 | 0.6667 | 0.8000 | 0.9634 | 0.0000 | 0 | 1.0000 / 0.0000 / 1.0000 | 1.283 |
| cwru | D_strategist_regime_aware | 1.0000 | 0.6723 | 0.8041 | 0.8362 | 0.0000 | 0 | 1.0000 / 0.0169 / 1.0000 | 1.450 |
| cwru_regime_0_2hp | 0_always_alarm | 0.4275 | 1.0000 | 0.5990 | 0.5000 | 1.0000 | 237 | 1.0000 / 1.0000 / 1.0000 | 0.000 |
| cwru_regime_0_2hp | A_zscore_only | 0.4784 | 1.0000 | 0.6472 | 1.0000 | 0.8143 | 193 | 1.0000 / 1.0000 / 1.0000 | 0.077 |
| cwru_regime_0_2hp | B_fft_envelope_only | 1.0000 | 0.6667 | 0.8000 | 0.9780 | 0.0000 | 0 | 1.0000 / 0.0000 / 1.0000 | 1.210 |
| cwru_regime_0_2hp | C_strategist_routed | 1.0000 | 0.6667 | 0.8000 | 0.9780 | 0.0000 | 0 | 1.0000 / 0.0000 / 1.0000 | 1.266 |
| cwru_regime_0_2hp | D_strategist_regime_aware | 1.0000 | 0.6836 | 0.8121 | 0.8418 | 0.0000 | 0 | 1.0000 / 0.0508 / 1.0000 | 1.417 |
| skab | 0_always_alarm | 0.5665 | 1.0000 | 0.7232 | 0.5000 | 1.0000 | 0 | — | 0.000 |
| skab | A_zscore_only | 0.7706 | 0.8776 | 0.8206 | 0.8154 | 0.3413 | 0 | — | 0.014 |
| skab | B_fft_envelope_only | 0.0000 | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0 | — | 0.129 |
| skab | C_strategist_routed | 0.7706 | 0.8776 | 0.8206 | 0.8154 | 0.3413 | 0 | — | 0.013 |
| skab | D_strategist_regime_aware | 0.7706 | 0.8776 | 0.8206 | 0.7887 | 0.3413 | 0 | — | 0.099 |
| skab_heldout | 0_always_alarm | 0.5727 | 1.0000 | 0.7283 | 0.5000 | 1.0000 | 0 | — | 0.000 |
| skab_heldout | A_zscore_only | 0.6770 | 0.9563 | 0.7928 | 0.8632 | 0.6117 | 0 | — | 0.020 |
| skab_heldout | B_fft_envelope_only | 0.0000 | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0 | — | 0.129 |
| skab_heldout | C_strategist_routed | 0.6770 | 0.9563 | 0.7928 | 0.8632 | 0.6117 | 0 | — | 0.012 |
| skab_heldout | D_strategist_regime_aware | 0.6770 | 0.9563 | 0.7928 | 0.7664 | 0.6117 | 0 | — | 0.103 |

## Known Limitations
- **CWRU ball-fault sensitivity**: Hilbert envelope defect ratio misses `b007_0hp` ball faults (`cwru_ball_recall = 0.0169` on `cwru` and `0.0508` on `cwru_regime_0_2hp` for D; `0.0000` for B/C) while achieving `1.0000` on `inner_race` and `outer_race`.
- **SKAB per-file baseline & held-out threshold**: Cross-run baseline drift in SKAB requires fitting `ZScoreDetector` on each run's initial normal segment (`min(300, first_anom_idx)`). Tuned-on-all (`5.0`) yields `F1 = 0.8206` (`FAR = 0.3413`), whereas tuning (`4.0`) strictly on the 17 even-position files yields `F1 = 0.7928` (`FAR = 0.6117`) on the 17 odd-position held-out files.
