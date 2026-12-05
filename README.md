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
    Crew --> Act["n8n Webhook -> LocalDispatcher (actions.md, tickets.csv)"]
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

Evaluated on the downloaded CWRU (7 `.mat` files) and SKAB (35 `.csv` files) datasets with `LLM_PROVIDER=none` (`llm_calls = 0`):

| Dataset | Method | Precision | Recall | F1 | False Alarm Rate | Load-Change False Alarms | Latency (ms/window) | LLM Calls |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cwru | `A_zscore_only` | 0.6062 | 1.0000 | 0.7548 | 0.1622 | 115 | 0.064 | 0 |
| cwru | `B_fft_envelope_only` | 1.0000 | 0.6667 | 0.8000 | 0.0000 | 0 | 1.303 | 0 |
| cwru | `C_strategist_routed` | 1.0000 | 0.6667 | 0.8000 | 0.0000 | 0 | 2.231 | 0 |
| cwru | `D_strategist_regime_aware` | 1.0000 | 0.6723 | 0.8041 | 0.0000 | 0 | 4.077 | 0 |
| skab | `A_zscore_only` | 0.4276 | 0.9776 | 0.5949 | 0.9109 | 0 | 0.025 | 0 |
| skab | `B_fft_envelope_only` | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0 | 0.190 | 0 |
| skab | `C_strategist_routed` | 0.4276 | 0.9776 | 0.5949 | 0.9109 | 0 | 0.024 | 0 |
| skab | `D_strategist_regime_aware` | 0.4276 | 0.9776 | 0.5949 | 0.9109 | 0 | 0.162 | 0 |

Generated plots: [f1_comparison.png](file:///C:/Users/Awantika%20Kholia/regimeguard/results/f1_comparison.png) and [load_change_false_alarms.png](file:///C:/Users/Awantika%20Kholia/regimeguard/results/load_change_false_alarms.png).

## Limitations

- **SKAB false alarm rate (0.9109)**: When trained only on `anomaly-free.csv` without regime-labeled normal valve states, z-score thresholding flags normal process shifts on SKAB (`precision = 0.4276`, `recall = 0.9776`, `F1 = 0.5949`).
- **CWRU recall (0.6723)**: `D_strategist_regime_aware` eliminates all **115** load-change false alarms (`precision = 1.0000`) at the cost of missing lower-energy fault windows compared to `A_zscore_only` (`recall = 1.0000`).

## Documentation

- [docs/ARCHITECTURE.md](file:///C:/Users/Awantika%20Kholia/regimeguard/docs/ARCHITECTURE.md) — System architecture and layer responsibilities
- [docs/MODULES.md](file:///C:/Users/Awantika%20Kholia/regimeguard/docs/MODULES.md) — Module-by-module reference
- [docs/BUSINESS_CASE.md](file:///C:/Users/Awantika%20Kholia/regimeguard/docs/BUSINESS_CASE.md) — Operational value and measured trade-offs
- [docs/FFT_LINE_BY_LINE.md](file:///C:/Users/Awantika%20Kholia/regimeguard/docs/FFT_LINE_BY_LINE.md) — Plain-English explanation of `fft_features.py`
- [docs/CITATIONS.md](file:///C:/Users/Awantika%20Kholia/regimeguard/docs/CITATIONS.md) — Dataset citations (CWRU, SKAB)
- [docs/DECISIONS.md](file:///C:/Users/Awantika%20Kholia/regimeguard/docs/DECISIONS.md) — Architectural & engineering decisions
