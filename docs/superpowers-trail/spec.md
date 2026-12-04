# RegimeGuard — Condensed Specification

> Confirmed silently from `docs/BUILD_PROMPT.md` (approved spec).

## 1. Product & Goal
**RegimeGuard** is an open-source, locally runnable, agentic, regime-aware predictive-maintenance sentinel for industrial machines (pumps, motors, compressors).
- **Core thesis:** Changing operating state (e.g., motor load 0 hp -> 1-3 hp, rest -> load) is *not* an anomaly. RegimeGuard identifies operating regimes first, detects anomalies relative to the matched regime, and routes decisions to actions without per-sample LLM calls.
- **Target user:** Small and mid-sized factories needing auditable, low-cost condition monitoring.

## 2. Approaches Considered (Brainstorming Record)
1. **Per-window LLM classification:** Send raw or summarized windows to an LLM on every sample/window. *Rejected:* high latency, non-deterministic, violates cost/offline goals.
2. **Threshold-only deterministic pipeline:** Fixed global z-score or FFT thresholds without regime awareness or agentic strategy routing. *Rejected:* raises false alarms on normal load changes and cannot adapt method selection across heterogeneous sensors (12 kHz vibration vs 1 Hz multi-sensor).
3. **Four-layer RegimeGuard architecture (Selected):**
   - Deterministic Signal Layer (windowing, z-score, Hann-windowed `rfft`, Hilbert envelope + CWRU bearing defect frequencies).
   - Strategy & Diagnostic Agent Layer (crewAI agents with deterministic fallbacks, running per-recording and per-flagged-window only, logging `runs/<ts>/NN_<agent>.md`).
   - Regime Fingerprint & Jev-style System One Decision Layer (`laya` / `jev_api` / `heuristic` behind a unified `DecisionEngine` interface).
   - Action Layer (n8n webhook + `local_dispatcher.py` markdown/CSV fallback).

## 3. Global Constraints
- **Python:** 3.11+ with type hints, short focused functions (~40 lines max), no clever one-liners, plain names, no unused abstractions.
- **Module docstrings:** Every module starts with a docstring containing purpose, inputs, outputs, and a tiny usage example. Every module is listed in `docs/MODULES.md`.
- **Explainability:** `src/regimeguard/signal/fft_features.py` must be extra simple, heavily commented, and explained line-by-line in `docs/FFT_LINE_BY_LINE.md`.
- **Offline & Free-to-run:** `LLM_PROVIDER` in `{ollama, gemini, none}` (free options only). `LLM_PROVIDER=none` + `heuristic` decision backend must run 100% offline.
- **No per-sample LLM calls:** Agents run once per recording and once per flagged window; results cached; LLM call counts logged.
- **Agent Audit Trail:** Every agent step writes `runs/YYYY-MM-DD_HH-MM-SS/NN_<agent>.md` with input summary, reasoning, output JSON, timestamp, and `llm` vs `fallback`.
- **No fabricated results / No committed data or secrets:** All metrics in README/docs come from real runs saved in `results/`. `.env.example` only (no secrets). Datasets downloaded by script and gitignored.
- **Verify installed package APIs** (`crewai`, `laya`, `scipy`, etc.) before writing code against them; pin working versions in `requirements.txt`.

## 4. Architecture & Key Interfaces
1. **Data (`src/regimeguard/data/loaders.py`)**:
   - `Recording` dataclass: `recording_id`, `dataset`, `sampling_rate_hz`, `channel_names`, `signals` (2D `np.ndarray` shape `(n_samples, n_channels)`), `labels` (optional 1D binary array), `regime_label` (optional str), `rpm` (optional float), `metadata` (dict).
   - Loaders for CWRU (`.mat` via `scipy.io.loadmat`: `DE_time`, `FE_time`, `RPM`) and SKAB (CSV files at ~1 Hz with `anomaly` / `changepoint` columns and 8 sensors), plus documented folder layout and synthetic fixtures if offline.
2. **Signal Layer (`src/regimeguard/signal/`)**:
   - `windows.py`: sliding/tumbling windowing (`2048` samples for CWRU 12 kHz, `60` for SKAB 1 Hz; configurable).
   - `zscore.py`: fit mean/std on normal reference; score windows by max or mean abs z-score across channels.
   - `fft_features.py`: `scipy.fft.rfft` with Hann window, amplitude spectrum, top peaks, band energies.
   - `envelope.py`: band-pass filter -> `scipy.signal.hilbert` -> magnitude -> FFT -> energy near CWRU bearing defect frequencies (multiples of shaft freq `RPM/60`: inner race `5.4152`, outer race `3.5848`, ball spin `4.7135`, cage `0.39828`).
3. **Regime Layer (`src/regimeguard/regime/fingerprint.py`)**:
   - Feature vector: `[rms, spectral_centroid, dominant_freq, band_energies...]`.
   - Fit one centroid per known normal operating state; match new windows by nearest centroid with distance threshold (`known_state` vs `new_state` / out-of-distribution).
4. **Decision Layer (`src/regimeguard/decision/`)**:
   - `base.py`: `DecisionEngine` ABC returning `DecisionResult(regime_status, severity, needs_human_review, confidence, rationale, backend)` where `regime_status` in `{"known_state", "new_state", "anomaly"}`, `severity` in `[0.0, 1.0]`, `needs_human_review` is `bool`.
   - Backends: `laya_backend.py` (default if `laya` installs & runs), `jev_api_backend.py` (only if `JEV_API_KEY` set), `heuristic_backend.py` (calibrated rule/stats fallback, always available). Configured via `config/default.yaml`.
5. **Agents Layer (`src/regimeguard/agents/`)**:
   - 5 crewAI agents: `Profiler`, `Strategist`, `Diagnostician`, `ActionPlanner`, `Reporter`.
   - `llm.py` (`ollama` | `gemini` | `none`), `tools.py`, `crew.py` (with deterministic fallback + caching + LLM call counter).
6. **Run Logger (`src/regimeguard/runlog.py`)**:
   - Creates `runs/YYYY-MM-DD_HH-MM-SS/` and writes `NN_<agent>.md`.
7. **Action Layer (`src/regimeguard/actions/`)**:
   - `n8n_client.py`: POSTs decision payload to n8n webhook.
   - `local_dispatcher.py`: fallback writing `runs/.../actions.md` and `runs/.../tickets.csv`.
   - `n8n/docker-compose.yml` + `n8n/workflow.json` (branches by severity & confidence: auto-log, notify, Wait node human approval).
8. **Pipeline, CLI, Evaluation, Dashboard**:
   - `pipeline.py` & `cli.py`: end-to-end execution.
   - `scripts/evaluate.py`: produces `results/metrics.csv` and plots comparing A (z-score only), B (FFT/envelope only), C (strategist-routed), D (strategist-routed + regime-aware), including normal-load-change false alarm rate on CWRU (fit 0 hp, test 1-3 hp), decision latency per window, and LLM call count.
   - `dashboard/app.py`: Streamlit app (signal, spectrum, regime timeline, decisions).

## 5. Non-Goals & Anti-Goals
- **Non-goals:** Training deep neural networks on GPUs; paid proprietary cloud APIs; real-time PLC hardware integration.
- **Anti-goals:** Calling an LLM per sample/window; hardcoding dataset paths or credentials; reporting synthetic-only metrics as real benchmark metrics without clear labeling.
