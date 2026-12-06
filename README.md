# RegimeGuard

**RegimeGuard** is an open-source, locally runnable, agentic predictive-maintenance sentinel for industrial machinery. It separates **real bearing/process faults** from **normal operating-regime shifts** (such as motor load changes) and runs **100% offline** with deterministic fallbacks, while supporting optional `crewAI` (`ollama` / `gemini`), `laya`, and `n8n` workflows.

## Architecture

```mermaid
flowchart LR
    In["CWRU (12 kHz .mat) / SKAB (1 Hz .csv)"] --> Prof["Profiler + Strategist"]
    Prof -->|">= 500 Hz"| Vib["Windows + Hann FFT + Hilbert Envelope"]
    Prof -->|"< 500 Hz"| Proc["Windows + Multi-Channel Z-Score"]
    Vib --> FP["RegimeFingerprinter"]
    Proc --> FP
    FP --> Dec["DecisionEngine (Laya / Jev / Heuristic)"]
    Dec -->|"known_state | new_state | anomaly"| Crew["Diagnostician (cached) + ActionPlanner + Reporter"]
    Crew --> Act["Incident Grouping -> n8n Webhook / LocalDispatcher (actions.md, tickets.csv, window_details.csv)"]
```

See [ARCHITECTURE.md](file:///C:/Users/Awantika%20Kholia/regimeguard/docs/ARCHITECTURE.md) for layer details and [MODULES.md](file:///C:/Users/Awantika%20Kholia/regimeguard/docs/MODULES.md) for the module-by-module reference.

## Quickstart (Windows PowerShell)

```powershell
# 1. Create Python 3.11 .venv and install dependencies
.\run.ps1 setup

# 2. Run offline demo
.\run.ps1 demo-offline

# 3. Run benchmark evaluation on CWRU & SKAB
.\run.ps1 eval
```

On Linux/macOS/Git Bash, equivalent targets are defined in [Makefile](file:///C:/Users/Awantika%20Kholia/regimeguard/Makefile) (`make setup`, `make test`, `make demo-offline`, `make eval`).

## Benchmark Results (`results/metrics.csv`)

Evaluated on the downloaded CWRU (7 `.mat` files; fitted on `normal_0hp.mat`, scored on `normal_1hp..3hp` + `fault_*`) and SKAB (34 labeled `.csv` files; `ZScoreDetector` fitted per-file on the initial normal segment `min(300, first_anom_idx)` and scored strictly on remaining samples) with `LLM_PROVIDER=none` (`llm_calls = 0`):

| Dataset | Method | Precision | Recall | F1 | ROC-AUC | False Alarm Rate | Load-Change FA | Inner / Ball / Outer Recall | Latency (ms/win) |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|
| cwru | `0_always_alarm` | 0.1998 | 1.0000 | 0.3330 | 0.5000 | 1.0000 | 709 | 1.0000 / 1.0000 / 1.0000 | 0.000 |
| cwru | `A_zscore_only` | 0.6062 | 1.0000 | 0.7548 | 1.0000 | 0.1622 | 115 | 1.0000 / 1.0000 / 1.0000 | 0.132 |
| cwru | `B_fft_envelope_only` | 1.0000 | 0.6667 | 0.8000 | 0.9634 | 0.0000 | 0 | 1.0000 / 0.0000 / 1.0000 | 1.810 |
| cwru | `C_strategist_routed` | 1.0000 | 0.6667 | 0.8000 | 0.9634 | 0.0000 | 0 | 1.0000 / 0.0000 / 1.0000 | 1.756 |
| cwru | `D_strategist_regime_aware` | 1.0000 | 0.6723 | 0.8041 | 0.8362 | 0.0000 | 0 | 1.0000 / 0.0169 / 1.0000 | 1.969 |
| skab | `0_always_alarm` | 0.5665 | 1.0000 | 0.7232 | 0.5000 | 1.0000 | 0 | — | 0.000 |
| skab | `A_zscore_only` | 0.7706 | 0.8776 | 0.8206 | 0.8154 | 0.3413 | 0 | — | 0.021 |
| skab | `B_fft_envelope_only` | 0.0000 | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0 | — | 0.173 |
| skab | `C_strategist_routed` | 0.7706 | 0.8776 | 0.8206 | 0.8154 | 0.3413 | 0 | — | 0.020 |
| skab | `D_strategist_regime_aware` | 0.7706 | 0.8776 | 0.8206 | 0.7887 | 0.3413 | 0 | — | 0.137 |

Generated plots: [f1_comparison.png](file:///C:/Users/Awantika%20Kholia/regimeguard/results/f1_comparison.png) and [load_change_false_alarms.png](file:///C:/Users/Awantika%20Kholia/regimeguard/results/load_change_false_alarms.png).

## Limitations

- **CWRU ball-fault recall (`0.0169` for D, `0.0000` for B/C)**: While `D_strategist_regime_aware` eliminates all **115** load-change false alarms (`precision = 1.0000`, `inner_race_recall = 1.0000`, `outer_race_recall = 1.0000`), Hilbert envelope defect energy ratio (`500–5000 Hz` bandpass) misses nearly all `b007_0hp` ball-fault windows, pulling overall CWRU recall to **0.6723**.
- **SKAB baseline requirement & remaining false alarms (`0.3413`)**: Fitting `ZScoreDetector` on `anomaly-free.csv` fails across SKAB test runs due to inter-run baseline drift (`FAR = 0.9109` at threshold `3.5`). Fitting on each file's initial normal segment (`min(300, first_anom_idx)`) with `skab_zscore_anomaly_threshold = 5.0` improves F1 to **0.8206** (`ROC-AUC = 0.8154` for A/C, `0.7887` for D), but still leaves a **0.3413** false alarm rate and requires an anomaly-free initial segment per run.
- **Decision severity ranking (`ROC-AUC = 0.8362` on CWRU, `0.7887` on SKAB)**: `D_strategist_regime_aware` maps `new_state` load changes to `severity = 0.35` and `known_state` to `0.0–0.30`, which compresses continuous score separation compared to raw `z_max` (`1.0000` ROC-AUC on CWRU) or `defect_ratio` (`0.9634` ROC-AUC on CWRU).

## Documentation

- [docs/ARCHITECTURE.md](file:///C:/Users/Awantika%20Kholia/regimeguard/docs/ARCHITECTURE.md) — System architecture and layer responsibilities
- [docs/MODULES.md](file:///C:/Users/Awantika%20Kholia/regimeguard/docs/MODULES.md) — Module-by-module reference
- [docs/BUSINESS_CASE.md](file:///C:/Users/Awantika%20Kholia/regimeguard/docs/BUSINESS_CASE.md) — Operational value and measured trade-offs
- [docs/FFT_LINE_BY_LINE.md](file:///C:/Users/Awantika%20Kholia/regimeguard/docs/FFT_LINE_BY_LINE.md) — Plain-English explanation of `fft_features.py`
- [docs/CITATIONS.md](file:///C:/Users/Awantika%20Kholia/regimeguard/docs/CITATIONS.md) — Dataset citations (CWRU, SKAB)
- [docs/DECISIONS.md](file:///C:/Users/Awantika%20Kholia/regimeguard/docs/DECISIONS.md) — Architectural & engineering decisions
