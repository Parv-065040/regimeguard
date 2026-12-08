# RegimeGuard Modules Reference

Every Python module in `src/regimeguard/`, `dashboard/`, and `scripts/` is listed below with its purpose, primary inputs, and outputs.

## Package Root (`src/regimeguard/`)

| Module | Purpose | Inputs | Outputs |
|---|---|---|---|
| [`__init__.py`](../src/regimeguard/__init__.py) | Package root exporting version and core namespace | — | Package metadata |
| [`pipeline.py`](../src/regimeguard/pipeline.py) | End-to-end batch orchestration (`run_pipeline`, `load_config`) | `Recording`, reference `Recording` list, YAML config | `PipelineResult` with window decisions, incidents, and `runs/<ts>/` logs |
| [`simulator.py`](../src/regimeguard/simulator.py) | Stateful multi-sensor live machine simulator (`MachineSimulator`, `SimulatorConfig`) | Scenario (`healthy`, `load_transition`, `gradual_degradation`, `sudden_fault`, `persistent_anomaly`, `cwru_replay`, `skab_replay`), seed, severity | Time-stamped `SimulatedWindow` streams and reference baselines |
| [`streaming.py`](../src/regimeguard/streaming.py) | Thread-safe real-time streaming pipeline (`StreamingSession`, `StreamingConfig`) | `SimulatorConfig`, `StreamingConfig`, operator Approve/Reject calls | Live `snapshot()` dicts + complete timestamped `runs/<ts>/` audit artifacts |
| [`cli.py`](../src/regimeguard/cli.py) | CLI entrypoint (`python -m regimeguard.cli`) | `--dataset`, `--input`, `--reference`, `--demo`, `--offline`, `--llm-provider`, `--backend` | Console summary JSON and `runs/<ts>/` audit artifacts |
| [`runlog.py`](../src/regimeguard/runlog.py) | Timestamped Markdown & JSONL audit logger (`RunLogger`) | Step number, agent name, summary, reasoning, output dict, mode (`llm`/`fallback`) | `runs/YYYY-MM-DD_HH-MM-SS/NN_<agent>.md`, `events.jsonl`, `run_metadata.json`, `report.md` |

## Signal Layer (`src/regimeguard/signal/`)

| Module | Purpose | Inputs | Outputs |
|---|---|---|---|
| [`windows.py`](../src/regimeguard/signal/windows.py) | Fixed-length segmentation (`make_windows`, `WindowSlice`) | 1D/2D `np.ndarray`, `window_size`, `step_size`, `pad_short` | `list[WindowSlice]` |
| [`zscore.py`](../src/regimeguard/signal/zscore.py) | Multi-channel z-score detector (`ZScoreDetector`) with zero-variance guard | Reference signals (`fit`), window array (`score_window`) | `max_abs_z`, `mean_abs_z`, `per_channel_max_z` |
| [`fft_features.py`](../src/regimeguard/signal/fft_features.py) | Hann-windowed `rfft` feature extraction (`compute_fft_features`, explained line-by-line in [`FFT_LINE_BY_LINE.md`](FFT_LINE_BY_LINE.md)) | 1D signal, `sampling_rate_hz`, `top_k`, `bands` | `freqs`, `amplitudes`, `top_peaks`, `band_energies`, `spectral_centroid`, `rms`, `dominant_freq` |
| [`envelope.py`](../src/regimeguard/signal/envelope.py) | Hilbert envelope spectrum & CWRU bearing defect matching (`compute_envelope_features`, `CWRU_DEFECT_MULTIPLES`) | 1D signal, `sampling_rate_hz`, `rpm`, `bandpass_hz`, `tolerance_hz` | Envelope spectrum and defect energy ratios (`inner_race`, `outer_race`, `ball_spin`, `cage`) |

## Data Layer (`src/regimeguard/data/`)

| Module | Purpose | Inputs | Outputs |
|---|---|---|---|
| [`loaders.py`](../src/regimeguard/data/loaders.py) | Unified CWRU `.mat` and SKAB `.csv` loaders (`Recording`, `load_cwru_mat`, `load_skab_csv`, `generate_synthetic_fixture_suite`) | File/directory paths | `Recording` objects with `(n_samples, n_channels)` `float64` signals |

## Regime Layer (`src/regimeguard/regime/`)

| Module | Purpose | Inputs | Outputs |
|---|---|---|---|
| [`fingerprint.py`](../src/regimeguard/regime/fingerprint.py) | Operating-regime centroid fitting, matching, and persistence (`RegimeFingerprinter`, `RegimeMatch`) | Labeled normal windows, `sampling_rate_hz`, `distance_threshold` | `RegimeMatch(regime_name, distance, is_known, feature_vector)` |

## Decision Layer — TypeSafe AI Jev / Laya System-One (`src/regimeguard/decision/`)

| Module | Purpose | Inputs | Outputs |
|---|---|---|---|
| [`base.py`](../src/regimeguard/decision/base.py) | Abstract `DecisionEngine`, `WindowEvidence`, `DecisionResult`, and `create_decision_engine` factory | `WindowEvidence`, backend name, config | `DecisionResult` (`known_state` / `new_state` / `anomaly`) |
| [`laya_backend.py`](../src/regimeguard/decision/laya_backend.py) | Local TypeSafe AI open-source System-One / Jev model (`laya.load()` + `laya.decide(..., schema=LayaWindowSchema)`) with heuristic fallback | `WindowEvidence` | Probabilistic `DecisionResult` (`backend="laya"` or `"laya_fallback_heuristic"`) |
| [`jev_api_backend.py`](../src/regimeguard/decision/jev_api_backend.py) | Hosted TypeSafe AI Jev System-One API backend (`JevApiDecisionEngine`) with fallback when `JEV_API_KEY` is unset | `WindowEvidence` | Probabilistic `DecisionResult` (`backend="jev_api"` or `"jev_api_fallback_heuristic"`) |
| [`heuristic_backend.py`](../src/regimeguard/decision/heuristic_backend.py) | Calibrated deterministic physics/statistics fallback backend (`HeuristicDecisionEngine`) | `WindowEvidence` | `DecisionResult` (`backend="heuristic"`) |

## Agent Layer (`src/regimeguard/agents/`)

| Module | Purpose | Inputs | Outputs |
|---|---|---|---|
| [`llm.py`](../src/regimeguard/agents/llm.py) | Provider configuration (`LLMConfig` for `ollama`, `gemini`, `none`) and lazy `crewai` initialization | Environment/config provider settings | Configured `crewai.LLM` instance or `None` |
| [`tools.py`](../src/regimeguard/agents/tools.py) | Deterministic signal-inspection functions and fallback logic for the 5 agents | `Recording`, profile dict, `WindowEvidence`, `DecisionResult` | Structured dicts for profile, strategy, diagnosis, action plan, summary |
| [`crew.py`](../src/regimeguard/agents/crew.py) | Five-agent CrewAI orchestrator (`RegimeGuardCrew`: `Profiler`, `Strategist`, `Diagnostician`, `ActionPlanner`, `Reporter`) with caching, call budgets, and `RunLogger` integration | `llm_provider`, `RunLogger`, config | Validated JSON outputs + per-step `NN_<agent>.md` logs and telemetry |

## Action Layer (`src/regimeguard/actions/`)

| Module | Purpose | Inputs | Outputs |
|---|---|---|---|
| [`local_dispatcher.py`](../src/regimeguard/actions/local_dispatcher.py) | Local markdown, CSV & JSONL incident/approval logger (`LocalDispatcher`) | Incident payload dict, operator approvals | `actions.md`, `tickets.csv`, `notifications.jsonl`, `approvals.json` |
| [`n8n_client.py`](../src/regimeguard/actions/n8n_client.py) | Webhook client (`N8nClient`) with `event_id` deduplication, approval resume webhook POST, and `LocalDispatcher` fallback | `webhook_url`, incident payload, approval decision | Delivery & approval receipt dicts |

## Streamlit Operations Console (`dashboard/`)

| Module | Purpose |
|---|---|
| [`app.py`](../dashboard/app.py) | Multi-page Streamlit navigation entrypoint across all 10 platform pages |
| [`lib/theme.py`](../dashboard/lib/theme.py), [`lib/data.py`](../dashboard/lib/data.py), [`lib/analysis.py`](../dashboard/lib/analysis.py) | Dark graphite design system, cached dataset/run loaders, PCA & threshold what-if analysis wrappers |
| [`pages/*.py`](../dashboard/pages/overview.py) | 10 modular pages: `overview` (*Command Center*), `live_monitoring`, `incidents_actions`, `audit_trail`, `live_analysis` (*Signal & Spectrum Lab*), `regime_explorer`, `try_your_data`, `benchmark`, `business_impact`, `about` |

## Scripts (`scripts/`)

| Script | Purpose | Inputs | Outputs |
|---|---|---|---|
| [`download_cwru.py`](../scripts/download_cwru.py) | Download open-access CWRU 12 kHz `.mat` bearing files | Target directory (`data/cwru/`) | Downloaded `.mat` files |
| [`download_skab.py`](../scripts/download_skab.py) | Download open-access SKAB (GPL-3.0) `.csv` files | Target directory (`data/skab/`) | Downloaded `.csv` files |
| [`evaluate.py`](../scripts/evaluate.py) | Zero-leakage benchmark across Methods `0`, `A–D` on CWRU & SKAB | `data/cwru/`, `data/skab/`, `config/default.yaml` | `results/metrics.csv`, `results/f1_comparison.png`, `results/load_change_false_alarms.png` |
| [`send_sample_payload.py`](../scripts/send_sample_payload.py) | Test `n8n` webhook delivery with local fallback | Webhook URL | Delivery confirmation or local fallback files |
