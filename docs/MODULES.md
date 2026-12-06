# RegimeGuard Modules Reference

Every Python module in `src/regimeguard/` and `scripts/` is listed below with its purpose, primary inputs, and outputs.

## Package Root (`src/regimeguard/`)

| Module | Purpose | Inputs | Outputs |
|---|---|---|---|
| [__init__.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/__init__.py) | Package root exporting version and core namespace | — | Package metadata |
| [pipeline.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/pipeline.py) | End-to-end orchestration (`run_pipeline`, `load_config`) | `Recording`, reference `Recording` list, YAML config | `PipelineResult` with window decisions, actions, and `runs/<ts>/` logs |
| [cli.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/cli.py) | CLI entrypoint (`python -m regimeguard.cli`) | `--dataset`, `--input`, `--reference`, `--demo`, `--offline`, `--config`, `--output-json` | Console summary and optional JSON output |
| [runlog.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/runlog.py) | Timestamped markdown audit logger (`RunLogger`) | Step number, agent name, summary, reasoning, output dict, mode (`llm`/`fallback`) | `runs/YYYY-MM-DD_HH-MM-SS/NN_<agent>.md` |

## Signal Layer (`src/regimeguard/signal/`)

| Module | Purpose | Inputs | Outputs |
|---|---|---|---|
| [__init__.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/signal/__init__.py) | Signal subpackage exports | — | Public signal functions/classes |
| [windows.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/signal/windows.py) | Fixed-length segmentation (`make_windows`, `WindowSlice`) | 1D/2D `np.ndarray`, `window_size`, `step_size`, `pad_short` | `list[WindowSlice]` |
| [zscore.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/signal/zscore.py) | Multi-channel z-score detector (`ZScoreDetector`) with zero-variance guard | Reference signals (`fit`), window array (`score_window`) | `max_abs_z`, `mean_abs_z`, `per_channel_max_z` |
| [fft_features.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/signal/fft_features.py) | Hann-windowed `rfft` feature extraction (`compute_fft_features`) | 1D signal, `sampling_rate_hz`, `top_k`, `bands` | `freqs`, `amplitudes`, `top_peaks`, `band_energies`, `spectral_centroid`, `rms`, `dominant_freq` |
| [envelope.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/signal/envelope.py) | Hilbert envelope spectrum & CWRU bearing defect matching (`compute_envelope_features`, `CWRU_DEFECT_MULTIPLES`) | 1D signal, `sampling_rate_hz`, `rpm`, `bandpass_hz`, `tolerance_hz` | Envelope spectrum and defect energy ratios (`inner_race`, `outer_race`, `ball_spin`, `cage`) |

## Data Layer (`src/regimeguard/data/`)

| Module | Purpose | Inputs | Outputs |
|---|---|---|---|
| [__init__.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/data/__init__.py) | Data subpackage exports | — | Loaders and `Recording` dataclass |
| [loaders.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/data/loaders.py) | Unified CWRU `.mat` and SKAB `.csv` loaders (`Recording`, `load_cwru_mat`, `load_skab_csv`, `load_dataset_directory`, `generate_synthetic_fixture_suite`) | File/directory paths | `Recording` objects with `(n_samples, n_channels)` `float64` signals |

## Regime Layer (`src/regimeguard/regime/`)

| Module | Purpose | Inputs | Outputs |
|---|---|---|---|
| [__init__.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/regime/__init__.py) | Regime subpackage exports | — | `RegimeFingerprinter`, `RegimeMatch` |
| [fingerprint.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/regime/fingerprint.py) | Operating-regime centroid fitting, matching, and persistence (`RegimeFingerprinter`, `RegimeMatch`) | Labeled normal windows, `sampling_rate_hz`, `distance_threshold` | `RegimeMatch(regime_name, distance, is_known, feature_vector)` |

## Decision Layer (`src/regimeguard/decision/`)

| Module | Purpose | Inputs | Outputs |
|---|---|---|---|
| [__init__.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/decision/__init__.py) | Decision subpackage exports | — | Decision interfaces and factory |
| [base.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/decision/base.py) | Abstract `DecisionEngine`, `WindowEvidence`, `DecisionResult`, and `create_decision_engine` factory | `WindowEvidence`, backend name, config | `DecisionResult` (`known_state` / `new_state` / `anomaly`) |
| [heuristic_backend.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/decision/heuristic_backend.py) | Calibrated deterministic fallback backend (`HeuristicDecisionEngine`) | `WindowEvidence` | `DecisionResult` |
| [laya_backend.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/decision/laya_backend.py) | Local `laya` System One backend (`LayaBackend`) with automatic heuristic fallback | `WindowEvidence` | `DecisionResult` |
| [jev_api_backend.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/decision/jev_api_backend.py) | Optional hosted TypeSafe AI Jev API backend (`JevApiBackend`) with fallback when `JEV_API_KEY` is unset | `WindowEvidence` | `DecisionResult` |

## Agent Layer (`src/regimeguard/agents/`)

| Module | Purpose | Inputs | Outputs |
|---|---|---|---|
| [__init__.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/agents/__init__.py) | Agents subpackage exports | — | `RegimeGuardCrew`, `LLMConfig` |
| [llm.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/agents/llm.py) | Provider configuration (`LLMConfig` for `ollama`, `gemini`, `none`) and lazy `crewai` initialization | Environment/config provider settings | Configured LLM instance or `None` |
| [tools.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/agents/tools.py) | Deterministic signal-inspection functions and fallback logic for the 5 agents | `Recording`, profile dict, `WindowEvidence`, `DecisionResult` | Structured dicts for profile, strategy, diagnosis, action plan, summary |
| [crew.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/agents/crew.py) | Five-agent orchestrator (`RegimeGuardCrew`) with diagnosis caching and `RunLogger` integration | `llm_provider`, `RunLogger`, config | Profile, strategy, cached diagnoses, action plans, run summary |

## Action Layer (`src/regimeguard/actions/`)

| Module | Purpose | Inputs | Outputs |
|---|---|---|---|
| [__init__.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/actions/__init__.py) | Actions subpackage exports | — | `LocalDispatcher`, `N8nClient` |
| [local_dispatcher.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/actions/local_dispatcher.py) | Local markdown & CSV incident action logger (`LocalDispatcher`) | Incident `ActionPayload` dict | Appended `actions.md` and `tickets.csv` (one per incident) |
| [n8n_client.py](file:///C:/Users/Awantika%20Kholia/regimeguard/src/regimeguard/actions/n8n_client.py) | Webhook client (`N8nClient`) with one-time reachability probe and `LocalDispatcher` fallback | `webhook_url`, `ActionPayload` dict | Delivery status dict |

## Scripts (`scripts/`)

| Script | Purpose | Inputs | Outputs |
|---|---|---|---|
| [download_cwru.py](file:///C:/Users/Awantika%20Kholia/regimeguard/scripts/download_cwru.py) | Download CWRU 12 kHz `.mat` bearing files | Target directory (`data/cwru/`) | Downloaded `.mat` files |
| [download_skab.py](file:///C:/Users/Awantika%20Kholia/regimeguard/scripts/download_skab.py) | Download SKAB water-loop `.csv` files | Target directory (`data/skab/`) | Downloaded `.csv` files |
| [evaluate.py](file:///C:/Users/Awantika%20Kholia/regimeguard/scripts/evaluate.py) | Benchmark Methods A–D on CWRU & SKAB | `data/cwru/`, `data/skab/`, `config/default.yaml` | `results/metrics.csv`, `results/f1_comparison.png`, `results/load_change_false_alarms.png` |
| [send_sample_payload.py](file:///C:/Users/Awantika%20Kholia/regimeguard/scripts/send_sample_payload.py) | Test `n8n` webhook delivery with local fallback | Webhook URL | Delivery confirmation or local fallback files |
