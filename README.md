# 🛡️ RegimeGuard — Explainable, Regime-Aware Industrial Anomaly Intelligence

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-0EA5E9.svg)](#how-to-install--use-regimeguard)
[![Streamlit Console](https://img.shields.io/badge/Streamlit-10--Page%20Console-14B8A6.svg)](#10-page-streamlit-operations-console)
[![Agents](https://img.shields.io/badge/Agents-CrewAI%20%2B%20Gemini%20%7C%20Offline%20Fallback-10B981.svg)](#mode-b--live-ai-mode-crewai--google-gemini)
[![Automation](https://img.shields.io/badge/Workflow-n8n%20Human--in--the--Loop-F59E0B.svg)](#mode-c--n8n-webhook--human-in-the-loop-approval)
[![License: MIT](https://img.shields.io/badge/License-MIT-slate.svg)](LICENSE)

> **A machine changing operating load is not a mechanical fault.**  
> Conventional threshold detectors trigger false alarms whenever motor speed, load, or flow regime changes. **RegimeGuard** checks the operating regime *first* using spectral fingerprinting, routes each sensor stream to the physics-appropriate detector, escalates confirmed incidents through bounded **CrewAI + Gemini** agents and **n8n** human-approval workflows, and records a complete, reproducible audit trail—while remaining **100% functional offline** with deterministic fallbacks.

---

## 🏗️ System Architecture

> *Tip: On GitHub, use the diagram's top-right interactive pan/zoom controls to explore each subsystem, or click the linked modules below.*

```mermaid
flowchart TB
    subgraph Sources["1. Telemetry Sources & Live Simulator"]
        SIM["MachineSimulator (src/regimeguard/simulator.py)\n7 Scenarios: Healthy, Load Shift, Gradual, Sudden,\nPersistent, CWRU Replay, SKAB Replay"]
        CWRU["CWRU Bearing Data (12 kHz .mat)\n0-3 hp Normal + Inner/Ball/Outer Faults"]
        SKAB["SKAB Process Testbed (~1 Hz .csv)\n8-Channel Multi-Sensor Loops"]
        CSV["Custom User CSV Upload\n(Up to 5 MB via Dashboard or CLI)"]
    end

    subgraph L2["2. Strategy Layer (Once per Run / Recording)"]
        PROF["Agent 1: Profiler\nExtracts rate, channels, RMS, periodicity"]
        STRAT["Agent 2: Strategist\nSelects physics-appropriate detector"]
        PROF --> STRAT
    end

    subgraph L1["3. Signal & Operating-Regime Layer (Every Window)"]
        WIN["Window Slicer (windows.py)\n2048 samples @ 12 kHz | 60 samples @ 1 Hz"]
        FFT["High-Rate Vibration Path (>= 500 Hz)\nHann FFT + 500-5000 Hz Bandpass\n+ Hilbert Envelope Defect Energy (BPFI/BPFO/BSF/FTF)"]
        ZSC["Low-Rate Multi-Sensor Path (< 500 Hz)\nPer-Regime & Global Multi-Channel Z-Score"]
        RFP["RegimeFingerprinter (fingerprint.py)\nNormalized Spectral/Energy Centroids\nEuclidean Distance Threshold (2.5)"]
    end

    subgraph L3["4. System-One Decision Layer (Every Window)"]
        DEC["DecisionEngine (Heuristic / Laya / Jev API)\nEvaluates fault indicators IN CONTEXT of matched regime"]
        KNOWN["KNOWN STATE\nMatches normal regime, low fault energy"]
        NEWST["NEW OPERATING STATE\nUnseen load/speed shift, no defect harmonics\n(Review — Zero False Alarm)"]
        ANOM["FAULT / ANOMALY\nDefect harmonics or multi-sensor spike confirmed"]
        DEC --> KNOWN
        DEC --> NEWST
        DEC --> ANOM
    end

    subgraph L4["5. Event-Triggered Agents, n8n Approval & Audit Layer"]
        DIAG["Agent 3: Diagnostician (Cached & Bounded)\nRoot-cause summary on state transitions"]
        PLAN["Agent 4: ActionPlanner\nMaps severity & confidence -> auto_log | notify | human_approval"]
        GRP["Incident Grouper & Event-ID Deduplicator\nMerges consecutive flagged windows"]
        N8N["n8n Workflow (n8n/workflow.json)\nSeverity/Confidence Router + Human Approval Wait"]
        FALL["LocalDispatcher Fallback\nactions.md, tickets.csv, notifications.jsonl, approvals.json"]
        REP["Agent 5: Reporter & RunLogger\nrun_metadata.json, events.jsonl, NN_agent.md, report.md"]
    end

    subgraph UI["6. Streamlit 10-Page Operations Console (dashboard/app.py)"]
        DASH["Command Center | Live Monitoring | Incidents & Approvals | Audit Trail\nSignal & Spectrum Lab | Regime Explorer | Try Your Data | Benchmarks | ROI | About"]
    end

    SIM & CWRU & SKAB & CSV --> WIN
    WIN --> PROF
    STRAT -->|">= 500 Hz (fft)"| FFT
    STRAT -->|"< 500 Hz (zscore)"| ZSC
    WIN --> RFP
    FFT & ZSC & RFP --> DEC
    NEWST & ANOM -->|"Event-triggered"| DIAG --> PLAN --> GRP
    KNOWN -->|"Nominal"| REP
    GRP -->|"Live webhook"| N8N
    GRP -->|"Offline / Unreachable"| FALL
    N8N & FALL --> REP
    SIM -.->|"Real-time stream"| DASH
    REP & N8N & FALL <-->|"Live telemetry & Approve/Reject"| DASH

    style KNOWN fill:#064E3B,stroke:#10B981,color:#E6EDF7
    style NEWST fill:#3B0764,stroke:#8B5CF6,color:#E6EDF7
    style ANOM fill:#7F1D1D,stroke:#EF4444,color:#E6EDF7
    style N8N fill:#1E293B,stroke:#F59E0B,color:#E6EDF7
    style DASH fill:#0F172A,stroke:#14B8A6,color:#E6EDF7
```

### 🔄 End-to-End Runtime Sequence (Live Simulator → AI Agents → n8n Approval)

```mermaid
sequenceDiagram
    autonumber
    actor Op as Operator (Streamlit UI)
    participant Sim as MachineSimulator
    participant Sig as Signal & Regime Layer
    participant Dec as DecisionEngine
    participant Crew as CrewAI (Gemini / Fallback)
    participant N8N as n8n / Local Approval Sink
    participant Log as Audit Trail (runs/<timestamp>/)

    Op->>Sim: Start Scenario (e.g. sudden_fault, Live AI or Offline)
    Sim->>Crew: Window 0 profile
    Crew-->>Sig: Profiler + Strategist select FFT + Hilbert Envelope
    loop Healthy Windows (0..7)
        Sim->>Sig: Emit 12 kHz multi-sensor window
        Sig->>Dec: Regime match = normal_0hp, defect_ratio < 0.20
        Dec->>Log: Verdict = known_state (Emerald)
    end
    Note over Sim,Sig: Fault develops at Window 8 (Outer-Race BPFO modulation)
    Sim->>Sig: Emit degraded window (BPFO 3.5848x shaft harmonics)
    Sig->>Dec: defect_ratio >= 0.20, z_max elevated
    Dec->>Crew: Verdict = anomaly (State transition trigger!)
    Crew->>Crew: Diagnostician + ActionPlanner (bounded Gemini call or fallback)
    Crew->>N8N: POST deduplicated incident (event_id, severity, diagnosis)
    alt n8n Reachable & High Severity
        N8N-->>Op: Status = PENDING HUMAN APPROVAL (Wait webhook)
        Op->>N8N: Click Approve / Reject in Dashboard
        N8N->>Log: Resume workflow & record human decision
    else Offline Demo or n8n Unreachable
        N8N->>Log: Transparent LocalDispatcher write (tickets.csv, approvals.json)
        Op->>Log: Approve / Reject locally in Dashboard
    end
    Log-->>Op: Live charts, incident status, and NN_agent.md updated
```

---

## ⚙️ How RegimeGuard Works (Deep Dive)

<details open>
<summary><strong>1. Signal Physics & Operating-Regime Fingerprinting (Why Load Changes Don't Cause False Alarms)</strong></summary>

- **Window Slicing ([windows.py](src/regimeguard/signal/windows.py))**: Segments continuous streams into fixed windows (`2048` samples at `12 kHz` for CWRU vibration; `60` samples with `30`-sample stride at `~1 Hz` for SKAB process sensors).
- **Hann-Windowed FFT ([fft_features.py](src/regimeguard/signal/fft_features.py))**: Removes DC offset, applies a coherent-gain-calibrated Hann taper, and extracts dominant frequencies, spectral centroid, RMS, and band energies (`0–200 Hz`, `200–1500 Hz`, `1500–6000 Hz`).
- **Hilbert Envelope Bearing Demodulation ([envelope.py](src/regimeguard/signal/envelope.py))**: Applies a zero-phase 4th-order Butterworth bandpass filter (`500–5000 Hz`) around structural resonances, computes the analytic signal envelope via Hilbert transform, and sums envelope power around 1× and 2× CWRU SKF-6205 bearing defect multiples of shaft speed (`RPM / 60`):
  - Inner Race (`BPFI`): `5.4152×`
  - Outer Race (`BPFO`): `3.5848×`
  - Ball Spin (`BSF`): `4.7135×`
  - Cage (`FTF`): `0.39828×`
- **Multi-Channel Z-Score ([zscore.py](src/regimeguard/signal/zscore.py))**: Fits zero-variance-guarded per-channel mean and standard deviation per normal regime to detect cross-sensor drift and spikes on low-rate streams.
- **Nearest-Centroid Regime Fingerprinting ([fingerprint.py](src/regimeguard/regime/fingerprint.py))**: Learns normalized centroids `[RMS, spectral_centroid, dominant_freq, low_band, mid_band, high_band]` for known normal states. When a motor shifts from `0–2 hp` to an unseen `3 hp` load, Euclidean distance exceeds `2.5`, flagging an unseen state—while the absence of bearing defect harmonics tells the Decision Engine it is a **`new_state`** (healthy load shift), not a **`fault`**!
</details>

<details>
<summary><strong>2. Strategist Routing & System-One Decision Engine</strong></summary>

- **Physics-Guided Routing ([tools.py](src/regimeguard/agents/tools.py))**: Applying bearing-frequency FFT to `~1 Hz` SKAB data violates Nyquist physics (`B_fft_envelope_only` scores `F1 = 0.0000` on SKAB). The **Profiler** and **Strategist** inspect `sampling_rate_hz` and `periodicity_ratio` once per run, routing `≥ 500 Hz` periodic vibration to `fft` (+ Hilbert envelope) and `< 500 Hz` multi-sensor telemetry to `zscore`.
- **Three-State Decision Engine — TypeSafe AI Jev / Laya System-One ([laya_backend.py](src/regimeguard/decision/laya_backend.py), [jev_api_backend.py](src/regimeguard/decision/jev_api_backend.py), [heuristic_backend.py](src/regimeguard/decision/heuristic_backend.py))**:
  - **TypeSafe AI Jev Integration**: Rather than using a conversational text LLM on every window, RegimeGuard's Decision Layer integrates TypeSafe AI's **Jev / System-One probabilistic decision architecture**—both locally via TypeSafe AI's open-source Python package **`laya`** (`laya.decide(agent, state, schema=LayaWindowSchema, return_details=True)`, returning single-pass calibrated probabilities and answer confidence over structured questions) and via the hosted **Jev API** (`JevApiDecisionEngine`), falling back transparently to the calibrated `HeuristicDecisionEngine` when offline:
  - 🟢 **`known_state`**: Matches a learned normal centroid and fault indicators are below threshold.
  - 🟣 **`new_state`**: Outside all learned regime centroids (`distance > 2.5`), **without** bearing-defect harmonics (`needs_human_review = True`, zero false alarm).
  - 🔴 **`anomaly`**: Confirmed fault indicators exceed calibrated bounds (`defect_energy_ratio >= 0.20` or `zscore_max >= threshold`).
</details>

<details>
<summary><strong>3. Bounded CrewAI + Gemini Agents & Transparent Fallbacks</strong></summary>

- **Five Specialized Roles ([crew.py](src/regimeguard/agents/crew.py))**: `Profiler` → `Strategist` → `Diagnostician` → `ActionPlanner` → `Reporter`.
- **Cost-Conscious Event Triggering**: Agents are **never** invoked on every raw sample or healthy window. `Profiler` and `Strategist` run once at stream initialization; `Diagnostician` and `ActionPlanner` trigger only on flagged state transitions, backed by diagnosis caching and a strict `max_llm_calls` budget.
- **Honest Execution Telemetry**: Every run records exact `provider`, `model` (`gemini-3.5-flash-lite` or `ollama`), `execution_mode` (`llm` vs `fallback`), `llm_call_count`, `fallback_count`, per-step latency, and errors. API keys are automatically stripped before writing `run_metadata.json`.
</details>

<details>
<summary><strong>4. n8n Automation, Human Approval & Timestamped Audit Trail</strong></summary>

- **Deduplicated Incident Dispatch ([n8n_client.py](src/regimeguard/actions/n8n_client.py))**: Consecutive flagged windows merge into incidents with unique `event_id`s so downstream webhooks are never spammed.
- **Human-in-the-Loop Approval ([n8n/workflow.json](n8n/workflow.json))**: High-severity (`>= 0.75`) or low-confidence (`< 0.70`) incidents pause at n8n's `Wait for Human Approval` webhook node. Operators click **Approve** or **Reject** directly inside the Streamlit dashboard to resume the workflow (or update `approvals.json` locally when offline).
- **Complete Run Artifacts (`runs/YYYY-MM-DD_HH-MM-SS/`)**:
  - `run_metadata.json` — Configuration, seed, scenario, agent telemetry, n8n status.
  - `events.jsonl` & `notifications.jsonl` — Machine-readable window, agent, dispatch, and approval log.
  - `01_profiler.md`, `02_strategist.md`, ... — Step-by-step agent inputs, reasoning, latency, and JSON outputs.
  - `window_details.csv`, `tickets.csv`, `actions.md`, `report.md` — Structured tabular and executive reports.
</details>

---

## 🚀 How to Install & Use RegimeGuard

### 1. Environment Setup (Windows PowerShell)

```powershell
# Clone the repository
git clone https://github.com/Parv-065040/regimeguard.git
cd regimeguard

# Create Python 3.11 virtual environment (.venv) and install dependencies
.\run.ps1 setup

# Run the automated test suite (64 backend + dashboard tests)
.\run.ps1 test
```
*(On Linux / macOS / Git Bash, use `make setup`, `make test`, `make demo-offline`, `make eval` from [Makefile](Makefile)).*

---

### Mode A — 100% Offline Demo (Zero API Keys or External Services)

Works out-of-the-box with deterministic fallbacks and local audit logging:

```powershell
# 1. Run the offline CLI demonstration (writes audit trail to runs/<timestamp>/)
.\run.ps1 demo-offline

# 2. Launch the 10-page Streamlit Operations Console
.\run.ps1 dashboard
```
Inside the browser (`http://localhost:8501`):
1. Open **⚡ Live Machine Monitoring** in the left sidebar.
2. Select a scenario (`sudden_fault`, `gradual_degradation`, `load_transition`, `cwru_replay`, or `skab_replay`) and keep **Execution Mode = Offline Demo (Deterministic)**.
3. Click **▶ Start** (or **⏭ Step 1 Window**) to watch normal telemetry transition into a load shift or bearing fault, inspect real-time severity charts, and click **Approve / Reject** on flagged incidents.

---

### Mode B — Live AI Mode (CrewAI + Google Gemini)

1. Copy `.env.example` to `.env` and add your free-tier Google AI Studio key:
   ```ini
   LLM_PROVIDER=gemini
   GEMINI_API_KEY=your_gemini_api_key_here
   GEMINI_MODEL=gemini-3.5-flash-lite
   ```
2. **Run via Dashboard**: Launch `.\run.ps1 dashboard`, go to **⚡ Live Machine Monitoring**, select **Live AI (CrewAI + Gemini)**, click **↺ Apply & Reset**, and press **▶ Start**. The header badge updates to `MODE: LIVE AI` and `AGENTS: LLM (gemini/gemini-3.5-flash-lite)` with live call counts.
3. **Run via CLI**:
   ```powershell
   .\.venv\Scripts\python.exe -m regimeguard.cli --demo --llm-provider gemini --max-windows 6
   ```

---

### Mode C — n8n Webhook & Human-in-the-Loop Approval

```powershell
cd n8n
docker compose up -d
cd ..
```
1. Open `http://localhost:5678`, import [n8n/workflow.json](n8n/workflow.json), and toggle **Active** ON (see [n8n/README.md](n8n/README.md)).
2. Run Live AI Mode in the dashboard or test the webhook directly with:
   ```powershell
   .\.venv\Scripts\python.exe scripts/send_sample_payload.py
   ```
3. If Docker/n8n is not running, RegimeGuard probes once (`0.25s`) and automatically routes tickets and approvals to `LocalDispatcher`, displaying `n8n: LOCAL FALLBACK SINK`.

---

### Mode D — Analyze Your Own Sensor CSV

- **In the Dashboard**: Open **📂 Try Your Own Data**, upload any comma- or semicolon-delimited `.csv` (up to 5 MB) with numeric sensor columns, enter the sampling rate (Hz) and optional shaft RPM, and download the window-by-window anomaly CSV.
- **Via CLI**:
  ```powershell
  .\.venv\Scripts\python.exe -m regimeguard.cli --dataset skab --input data/skab/valve1/0.csv --offline
  ```

---

### Mode E — Lightweight Streamlit Community Cloud Deployment

For cloud hosting without installing `crewai` or `laya`, point Streamlit Community Cloud to:
- **Main file path**: `dashboard/app.py`
- **Requirements file**: `dashboard/requirements.txt` (lightweight CPU-only stack; bundled real excerpts in `dashboard/samples/` total `1.82 MB`).

---

## 🖥️ 10-Page Streamlit Operations Console

| Group | Page | What You Can Do |
|---|---|---|
| **Operations** | **🛡️ Command Center** | Executive architecture view, system/API readiness pills, and dynamic KPIs computed from `results/metrics.csv`. |
| **Operations** | **⚡ Live Machine Monitoring** | Stateful `MachineSimulator` (`Start`, `Pause`, `Resume`, `Stop`, `Step`, `Reset`), 7 scenarios, Offline vs. Live AI toggle, live telemetry, and inline human **Approve / Reject**. |
| **Operations** | **🚨 Incidents & Approvals** | Sankey routing diagram, severity treemap, window-span timeline, human approval queue, and filtered CSV export. |
| **Operations** | **📋 Agent Activity & Audit** | Browse any run in `runs/` or `docs/sample_run_incident_outer_race/`: inspect `report.md`, `NN_<agent>.md`, `run_metadata.json`, `events.jsonl`, and `notifications.jsonl`. |
| **Signal & Regime Lab** | **📈 Signal & Spectrum Lab** | Replay bundled CWRU & SKAB recordings with Strategist override, waveform, amplitude spectrum, Hilbert envelope spectrum + bearing defect markers, spectrogram, and window scan cursor. |
| **Signal & Regime Lab** | **🧭 Regime Explorer** | Interactive 2D & 3D PCA scatter of regime fingerprint vectors and learned normal centroids. |
| **Signal & Regime Lab** | **📂 Try Your Own Data** | Upload custom sensor CSVs (< 5 MB), run Strategist + regime-aware scoring, and export results. |
| **Evaluation & Context** | **📊 Analytics & Benchmarks** | Grouped metric bars, multi-metric radar, load-change false alarms, ROC-AUC, per-fault recall, and an interactive **Threshold What-If** (confusion matrix + PR curve). |
| **Evaluation & Context** | **💼 Business Impact** | Operational case ([docs/BUSINESS_CASE.md](docs/BUSINESS_CASE.md)) + plant ROI estimator with clearly labelled illustrative inputs. |
| **Evaluation & Context** | **ℹ️ About & Configuration** | Safe environment inspection (boolean key check only), dataset licenses, scientific limitations, and Superpowers engineering trail. |

---

## 📊 Measured Benchmark Results (`results/metrics.csv`)

Reproduce at any time with `.\run.ps1 eval` (`llm_calls = 0`, zero train/test window overlap):
- **`cwru`**: Fitted on `normal_0hp.mat`; scored on `normal_1hp..3hp` + `fault_ir007`, `fault_b007`, `fault_or007`.
- **`cwru_regime_0_2hp`**: Fitted on normal `0–2 hp`; scored on unseen `normal_3hp` (**237/237** windows classified as `new_state`, **0** false alarms) + 3 fault files.
- **`skab`**: Tuned-on-all 34 labeled SKAB runs (`skab_zscore_anomaly_threshold = 5.0`), per-file initial normal prefix baseline (`min(300, first_anom_idx)`).
- **`skab_heldout`**: Threshold (`4.0`) selected strictly on the 17 even-indexed SKAB files and evaluated on the 17 odd-indexed held-out files.

| Dataset | Method | Precision | Recall | F1 | ROC-AUC | False Alarm Rate | Load-Change FA | Inner / Ball / Outer Recall | Latency (ms/win) |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|
| `cwru` | `0_always_alarm` | 0.1998 | 1.0000 | 0.3330 | 0.5000 | 1.0000 | 709 | 1.0000 / 1.0000 / 1.0000 | 0.000 |
| `cwru` | `A_zscore_only` | 0.6062 | 1.0000 | 0.7548 | 1.0000 | 0.1622 | 115 | 1.0000 / 1.0000 / 1.0000 | 0.072 |
| `cwru` | `B_fft_envelope_only` | 1.0000 | 0.6667 | 0.8000 | 0.9634 | 0.0000 | 0 | 1.0000 / 0.0000 / 1.0000 | 1.251 |
| `cwru` | `C_strategist_routed` | 1.0000 | 0.6667 | 0.8000 | 0.9634 | 0.0000 | 0 | 1.0000 / 0.0000 / 1.0000 | 1.283 |
| `cwru` | **`D_strategist_regime_aware`** | **1.0000** | **0.6723** | **0.8041** | **0.8362** | **0.0000** | **0** | **1.0000 / 0.0169 / 1.0000** | **1.450** |
| `cwru_regime_0_2hp` | `0_always_alarm` | 0.4275 | 1.0000 | 0.5990 | 0.5000 | 1.0000 | 237 | 1.0000 / 1.0000 / 1.0000 | 0.000 |
| `cwru_regime_0_2hp` | `A_zscore_only` | 0.4784 | 1.0000 | 0.6472 | 1.0000 | 0.8143 | 193 | 1.0000 / 1.0000 / 1.0000 | 0.077 |
| `cwru_regime_0_2hp` | `B_fft_envelope_only` | 1.0000 | 0.6667 | 0.8000 | 0.9780 | 0.0000 | 0 | 1.0000 / 0.0000 / 1.0000 | 1.210 |
| `cwru_regime_0_2hp` | `C_strategist_routed` | 1.0000 | 0.6667 | 0.8000 | 0.9780 | 0.0000 | 0 | 1.0000 / 0.0000 / 1.0000 | 1.266 |
| `cwru_regime_0_2hp` | **`D_strategist_regime_aware`** | **1.0000** | **0.6836** | **0.8121** | **0.8418** | **0.0000** | **0** | **1.0000 / 0.0508 / 1.0000** | **1.417** |
| `skab` | `0_always_alarm` | 0.5665 | 1.0000 | 0.7232 | 0.5000 | 1.0000 | 0 | — | 0.000 |
| `skab` | `A_zscore_only` | 0.7706 | 0.8776 | 0.8206 | 0.8154 | 0.3413 | 0 | — | 0.014 |
| `skab` | `B_fft_envelope_only` | 0.0000 | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0 | — | 0.129 |
| `skab` | `C_strategist_routed` | 0.7706 | 0.8776 | 0.8206 | 0.8154 | 0.3413 | 0 | — | 0.013 |
| `skab` | **`D_strategist_regime_aware`** | **0.7706** | **0.8776** | **0.8206** | **0.7887** | **0.3413** | **0** | — | **0.099** |
| `skab_heldout` | `0_always_alarm` | 0.5727 | 1.0000 | 0.7283 | 0.5000 | 1.0000 | 0 | — | 0.000 |
| `skab_heldout` | `A_zscore_only` | 0.6770 | 0.9563 | 0.7928 | 0.8632 | 0.6117 | 0 | — | 0.020 |
| `skab_heldout` | `B_fft_envelope_only` | 0.0000 | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0 | — | 0.129 |
| `skab_heldout` | `C_strategist_routed` | 0.6770 | 0.9563 | 0.7928 | 0.8632 | 0.6117 | 0 | — | 0.012 |
| `skab_heldout` | **`D_strategist_regime_aware`** | **0.6770** | **0.9563** | **0.7928** | **0.7664** | **0.6117** | **0** | — | **0.103** |

Generated plots: [results/f1_comparison.png](results/f1_comparison.png) and [results/load_change_false_alarms.png](results/load_change_false_alarms.png).

### Known Limitations
- **CWRU Ball-Fault Recall (`0.0169–0.0508`)**: While `D_strategist_regime_aware` eliminates 100% of load-change false alarms (`115 → 0` on `cwru`, `193 → 0` on `cwru_regime_0_2hp`) with `1.0000` precision and `1.0000` inner/outer-race recall, rolling-element ball faults spin/precess intermittently and produce weak stationary energy in the fixed `500–5000 Hz` envelope passband.
- **SKAB Inter-Run Baseline Drift (`skab_heldout` `F1 = 0.7928`, `FAR = 0.6117`)**: Multi-sensor water-loop baselines drift across test runs, requiring per-run initial normal prefix fitting (`min(300, first_anom_idx)`).
- **Decision Severity Ranking (`ROC-AUC`)**: Mapping `new_state` load changes to a fixed moderate review severity (`0.35`) compresses continuous ranking separation relative to raw `defect_ratio`, while achieving exact `0.0000` false-alarm rate at the decision boundary.

---

## 📂 Repository Structure & Documentation

```text
regimeguard/
├── config/default.yaml              # Signal, regime, decision, agent, and n8n settings
├── dashboard/                       # 10-page Streamlit operations console & bundled samples
│   ├── app.py                       # Main Streamlit entrypoint
│   ├── lib/                         # Design system (theme.py), loaders (data.py), analysis.py
│   ├── pages/                       # 10 modular UI pages
│   ├── samples/                     # Compressed real CWRU (.npz) & SKAB (.csv.gz) excerpts
│   └── tests/                       # Helper unit tests + headless AppTest smoke/UI tests
├── docs/                            # Architecture, decisions, viva guide, sample runs
├── n8n/                             # docker-compose.yml, workflow.json, and setup guide
├── results/                         # Measured metrics.csv and evaluation plots
├── scripts/                         # Dataset downloaders, evaluate.py, webhook test sender
├── src/regimeguard/                 # Core Python package
│   ├── signal/                      # windows.py, zscore.py, fft_features.py, envelope.py
│   ├── regime/                      # fingerprint.py (RegimeFingerprinter)
│   ├── decision/                    # base.py, heuristic_backend.py, laya_backend.py, jev_api_backend.py
│   ├── agents/                      # llm.py, tools.py, crew.py (CrewAI 5-agent orchestrator)
│   ├── actions/                     # n8n_client.py, local_dispatcher.py
│   ├── simulator.py                 # Live multi-sensor MachineSimulator (7 scenarios)
│   ├── streaming.py                 # Thread-safe real-time StreamingSession
│   ├── pipeline.py                  # Batch recording pipeline
│   ├── runlog.py                    # Markdown + JSONL audit logger
│   └── cli.py                       # Command-line interface
└── tests/                           # Comprehensive pytest unit & integration suite
```

- **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** — Layer responsibilities and design rationale
- **[docs/MODULES.md](docs/MODULES.md)** — Module-by-module reference
- **[docs/DECISIONS.md](docs/DECISIONS.md)** — Engineering & leakage-audit decision log (`D01–D09`)
- **[docs/VIVA_GUIDE.md](docs/VIVA_GUIDE.md)** — Academic report material and 2-minute viva defense pitch
- **[docs/BUSINESS_CASE.md](docs/BUSINESS_CASE.md)** — Operational value and false-alarm cost analysis
- **[docs/FFT_LINE_BY_LINE.md](docs/FFT_LINE_BY_LINE.md)** — Line-by-line walkthrough of `fft_features.py`
- **[docs/CITATIONS.md](docs/CITATIONS.md)** — CWRU & SKAB (GPL-3.0) dataset citations
- **[n8n/README.md](n8n/README.md)** — n8n webhook routing and human-approval setup
