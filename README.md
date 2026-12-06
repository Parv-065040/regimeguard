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

Evaluated offline (`llm_calls = 0`) across four splits:
- `cwru`: fitted on `normal_0hp.mat`, scored on `normal_1hp..3hp` + `fault_*`
- `cwru_regime_0_2hp`: fitted on normal `0 hp`, `1 hp`, and `2 hp`, scored on unseen `normal_3hp` (237/237 windows classified as `new_state`, `0` `anomaly`) + `fault_*`
- `skab`: tuned-on-all 34 labeled `.csv` files (`skab_zscore_anomaly_threshold = 5.0`), per-file `ZScoreDetector` fitted on `min(300, first_anom_idx)`
- `skab_heldout`: threshold (`4.0`) selected on the 17 even-position SKAB files (sorted by name) and evaluated strictly on the 17 odd-position held-out files

| Dataset | Method | Precision | Recall | F1 | ROC-AUC | False Alarm Rate | Load-Change FA | Inner / Ball / Outer Recall | Latency (ms/win) |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|
| cwru | `0_always_alarm` | 0.1998 | 1.0000 | 0.3330 | 0.5000 | 1.0000 | 709 | 1.0000 / 1.0000 / 1.0000 | 0.000 |
| cwru | `A_zscore_only` | 0.6062 | 1.0000 | 0.7548 | 1.0000 | 0.1622 | 115 | 1.0000 / 1.0000 / 1.0000 | 0.072 |
| cwru | `B_fft_envelope_only` | 1.0000 | 0.6667 | 0.8000 | 0.9634 | 0.0000 | 0 | 1.0000 / 0.0000 / 1.0000 | 1.251 |
| cwru | `C_strategist_routed` | 1.0000 | 0.6667 | 0.8000 | 0.9634 | 0.0000 | 0 | 1.0000 / 0.0000 / 1.0000 | 1.283 |
| cwru | `D_strategist_regime_aware` | 1.0000 | 0.6723 | 0.8041 | 0.8362 | 0.0000 | 0 | 1.0000 / 0.0169 / 1.0000 | 1.450 |
| cwru_regime_0_2hp | `0_always_alarm` | 0.4275 | 1.0000 | 0.5990 | 0.5000 | 1.0000 | 237 | 1.0000 / 1.0000 / 1.0000 | 0.000 |
| cwru_regime_0_2hp | `A_zscore_only` | 0.4784 | 1.0000 | 0.6472 | 1.0000 | 0.8143 | 193 | 1.0000 / 1.0000 / 1.0000 | 0.077 |
| cwru_regime_0_2hp | `B_fft_envelope_only` | 1.0000 | 0.6667 | 0.8000 | 0.9780 | 0.0000 | 0 | 1.0000 / 0.0000 / 1.0000 | 1.210 |
| cwru_regime_0_2hp | `C_strategist_routed` | 1.0000 | 0.6667 | 0.8000 | 0.9780 | 0.0000 | 0 | 1.0000 / 0.0000 / 1.0000 | 1.266 |
| cwru_regime_0_2hp | `D_strategist_regime_aware` | 1.0000 | 0.6836 | 0.8121 | 0.8418 | 0.0000 | 0 | 1.0000 / 0.0508 / 1.0000 | 1.417 |
| skab | `0_always_alarm` | 0.5665 | 1.0000 | 0.7232 | 0.5000 | 1.0000 | 0 | — | 0.000 |
| skab | `A_zscore_only` | 0.7706 | 0.8776 | 0.8206 | 0.8154 | 0.3413 | 0 | — | 0.014 |
| skab | `B_fft_envelope_only` | 0.0000 | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0 | — | 0.129 |
| skab | `C_strategist_routed` | 0.7706 | 0.8776 | 0.8206 | 0.8154 | 0.3413 | 0 | — | 0.013 |
| skab | `D_strategist_regime_aware` | 0.7706 | 0.8776 | 0.8206 | 0.7887 | 0.3413 | 0 | — | 0.099 |
| skab_heldout | `0_always_alarm` | 0.5727 | 1.0000 | 0.7283 | 0.5000 | 1.0000 | 0 | — | 0.000 |
| skab_heldout | `A_zscore_only` | 0.6770 | 0.9563 | 0.7928 | 0.8632 | 0.6117 | 0 | — | 0.020 |
| skab_heldout | `B_fft_envelope_only` | 0.0000 | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0 | — | 0.129 |
| skab_heldout | `C_strategist_routed` | 0.6770 | 0.9563 | 0.7928 | 0.8632 | 0.6117 | 0 | — | 0.012 |
| skab_heldout | `D_strategist_regime_aware` | 0.6770 | 0.9563 | 0.7928 | 0.7664 | 0.6117 | 0 | — | 0.103 |

Generated plots: [f1_comparison.png](file:///C:/Users/Awantika%20Kholia/regimeguard/results/f1_comparison.png) and [load_change_false_alarms.png](file:///C:/Users/Awantika%20Kholia/regimeguard/results/load_change_false_alarms.png).

## Limitations

- **CWRU ball-fault recall (`0.0169` on `cwru`, `0.0508` on `cwru_regime_0_2hp` for D; `0.0000` for B/C)**: While `D_strategist_regime_aware` eliminates all load-change false alarms (`115` on `cwru`, `193` on `cwru_regime_0_2hp`; `precision = 1.0000`, `inner_race_recall = 1.0000`, `outer_race_recall = 1.0000`), Hilbert envelope defect energy ratio (`500–5000 Hz` bandpass) misses nearly all `b007_0hp` ball-fault windows.
- **SKAB baseline requirement & held-out generalization (`FAR = 0.3413` tuned-on-all vs `0.6117` held-out)**: Fitting `ZScoreDetector` on `anomaly-free.csv` fails across SKAB test runs due to inter-run baseline drift (`FAR = 0.9109` at threshold `3.5`). Fitting on each file's initial normal segment (`min(300, first_anom_idx)`) with `skab_zscore_anomaly_threshold = 5.0` yields `F1 = 0.8206` (`FAR = 0.3413`) on all 34 files, while tuning the threshold (`4.0`) strictly on the 17 even-position files drops held-out F1 to **0.7928** and raises held-out FAR to **0.6117** on the 17 odd-position files.
- **Decision severity ranking (`ROC-AUC = 0.8362` on `cwru`, `0.8418` on `cwru_regime_0_2hp`, `0.7887` on `skab`, `0.7664` on `skab_heldout`)**: `D_strategist_regime_aware` maps `new_state` load changes to `severity = 0.35` and `known_state` to `0.0–0.30`, which compresses continuous score separation compared to raw `z_max` or `defect_ratio`.

## Documentation

- [docs/ARCHITECTURE.md](file:///C:/Users/Awantika%20Kholia/regimeguard/docs/ARCHITECTURE.md) — System architecture and layer responsibilities
- [docs/MODULES.md](file:///C:/Users/Awantika%20Kholia/regimeguard/docs/MODULES.md) — Module-by-module reference
- [docs/BUSINESS_CASE.md](file:///C:/Users/Awantika%20Kholia/regimeguard/docs/BUSINESS_CASE.md) — Operational value and measured trade-offs
- [docs/FFT_LINE_BY_LINE.md](file:///C:/Users/Awantika%20Kholia/regimeguard/docs/FFT_LINE_BY_LINE.md) — Plain-English explanation of `fft_features.py`
- [docs/CITATIONS.md](file:///C:/Users/Awantika%20Kholia/regimeguard/docs/CITATIONS.md) — Dataset citations (CWRU, SKAB)
- [docs/DECISIONS.md](file:///C:/Users/Awantika%20Kholia/regimeguard/docs/DECISIONS.md) — Architectural & engineering decisions

## Streamlit Dashboard (Tier 1)

### Run Locally
```powershell
python -m venv .venv-dash
.\.venv-dash\Scripts\pip install -r dashboard/requirements.txt
.\.venv-dash\Scripts\streamlit run dashboard/app.py
```

### Deploy on Streamlit Community Cloud
- **Repository:** your GitHub fork/repo
- **Branch:** `main` (or `dashboard` during development)
- **Main file path:** `dashboard/app.py`
- **Dependencies:** `dashboard/requirements.txt` (lightweight CPU-only stack; no `torch`, `crewai`, or `laya`)

### Pages (Tier 1)
1. **Overview** — Plain-English pitch, KPI cards computed dynamically from `results/metrics.csv`, and 4-layer pipeline diagram.
2. **Live Analysis** — Replay of bundled CWRU & SKAB samples with Strategist routing, waveform, amplitude spectrum, Hilbert envelope spectrum, spectrogram, anomaly timeline, and window scan cursor.
3. **Benchmark** — Generic `results/metrics.csv` visualizations (grouped bars, radar profile, load-change false alarms, ROC-AUC, per-fault recall, sortable table, and documented limitations).
