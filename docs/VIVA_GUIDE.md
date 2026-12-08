# RegimeGuard — Academic Report & Viva Reference Guide

## 1. Core Problem & Motivation
Industrial predictive-maintenance thresholds fail in production because **a healthy machine changing operating load looks like an anomaly to stationary detectors**. For example, on the CWRU 12 kHz bearing benchmark, a pure z-score detector (`A_zscore_only`) fitted on `0 hp` raises **115 false alarms** across normal `1–3 hp` recordings (`193` false alarms on `cwru_regime_0_2hp` when `3 hp` is unseen).

**RegimeGuard** solves this by decoupling **operating-regime identification** from **physics-informed fault detection**, wrapped in an auditable multi-agent decision and human-approval workflow.

---

## 2. Four-Layer Architecture & Data Flow
1. **Signal & Regime Layer (`src/regimeguard/signal/`, `src/regimeguard/regime/`)**:
   - Slices streams into fixed windows (`2048` samples at `12 kHz` for CWRU; `60` samples with stride `30` at `~1 Hz` for SKAB).
   - Extracts Hann-windowed single-sided amplitude spectra (`compute_fft_features`), resonance-bandpassed (`500–5000 Hz`) Hilbert envelope power at CWRU SKF-6205 bearing defect multiples (`BPFI = 5.4152×`, `BPFO = 3.5848×`, `BSF = 4.7135×`, `FTF = 0.39828×` shaft speed), and multi-channel z-scores (`ZScoreDetector`).
   - Matches each window against normalized spectral/energy centroids (`RegimeFingerprinter`, Euclidean distance threshold `2.5`).
2. **Strategy Layer (`Profiler` & `Strategist` Agents)**:
   - Inspects sampling rate, channel count, and spectral periodicity once per run.
   - Routes high-rate periodic vibration (`≥ 500 Hz`) to **FFT + Hilbert Envelope** and low-rate multi-sensor process telemetry (`~1 Hz` SKAB) to **Multi-Channel Z-Score**—respecting Nyquist physics.
3. **System-One / Jev Decision Layer (`src/regimeguard/decision/`)**:
   - Integrates **TypeSafe AI's Jev / System-One probabilistic decision models** via both the open-source local package **`laya`** (`laya==0.5.12`, [`laya_backend.py`](../src/regimeguard/decision/laya_backend.py) — taking structured window `state` + `LayaWindowSchema` questions and returning single-pass calibrated probabilities and confidence without generating conversational text) and the hosted **Jev API** ([`jev_api_backend.py`](../src/regimeguard/decision/jev_api_backend.py)), with transparent offline fallback to [`heuristic_backend.py`](../src/regimeguard/decision/heuristic_backend.py).
   - Classifies every window into `known_state` (emerald), `new_state` (violet — unseen load/speed without defect harmonics, flagged for human review rather than false alarm), or `anomaly` (red — confirmed defect modulation or multi-sensor spike).
4. **Action, Agent & Audit Layer (`Diagnostician`, `ActionPlanner`, `Reporter`, `N8nClient`, `RunLogger`)**:
   - Event-triggered CrewAI agents (backed by Gemini `gemini-3.5-flash-lite` or Ollama, with bounded call budgets, caching, and transparent deterministic fallbacks) diagnose flagged transitions and group consecutive windows into incidents.
   - Dispatches incidents with `event_id` deduplication to **n8n** (`POST /webhook/regimeguard-decision`) for human approval/rejection or to the local audit sink (`runs/<timestamp>/`).

---

## 3. Measured Evaluation Summary (`results/metrics.csv`)
- **`cwru` (fit `0 hp`, test `1–3 hp` + 3 faults)**: `D_strategist_regime_aware` reduces load-change false alarms from **115 → 0** (`FAR = 0.0000`, `Precision = 1.0000`, `F1 = 0.8041`), detecting 100% of inner-race and outer-race fault windows.
- **`cwru_regime_0_2hp` (fit `0–2 hp`, unseen `3 hp` + 3 faults)**: Classifies **237/237** unseen `3 hp` windows as `new_state` (**0 false alarms**, vs. **193** for `A_zscore_only`), achieving `F1 = 0.8121`.
- **`skab` & `skab_heldout` (~1 Hz, 34 test runs)**: Strategist routes to `zscore` (`B_fft_envelope_only` scores `F1 = 0.0000` at 1 Hz, proving why routing matters). Per-file initial normal prefix baseline (`D08`) achieves `F1 = 0.8206` (`FAR = 0.3413`) across all 34 files and **`F1 = 0.7928` (`Precision = 0.6770`, `Recall = 0.9563`, `FAR = 0.6117`)** on the strictly held-out 17 odd-indexed files (`skab_heldout`).

---

## 4. Honest Scientific Limitations (Viva Q&A Ready)
1. **Weak Ball-Fault Recall (`0.0169–0.0508`)**: Rolling-element ball faults spin and precess inside the cage, causing intermittent rather than stationary amplitude modulation at 1×/2× BSF in the fixed `500–5000 Hz` passband. Future work: kurtogram-selected adaptive resonance bandpassing or cyclostationary spectral coherence.
2. **SKAB Inter-Run Baseline Drift (`held-out FAR = 0.6117`)**: Slow thermal/flow drift across multi-sensor water-loop experiments causes sustained z-score elevation after valve disturbances settle. Future work: adaptive rolling baselines gated by `known_state` confidence.
3. **Severity Score Compression (`ROC-AUC`)**: Mapping `new_state` load shifts to a fixed moderate review severity (`0.35`) slightly lowers continuous ranking `ROC-AUC` (`0.8362` vs `0.9634`) while achieving exact `0.0000` false-alarm rate at the operating decision boundary.

---

## 5. Two-Minute Viva Pitch
> "RegimeGuard is an explainable, regime-aware anomaly detection and decision-intelligence platform for industrial machinery. Standard threshold detectors confuse healthy load transitions—like a motor stepping from 0 to 3 horsepower—with mechanical faults. RegimeGuard prevents this in four layers: first, our Strategist agent checks signal physics so 12 kHz bearing vibration is routed to Hilbert envelope spectrum analysis while 1 Hz process sensors use multi-channel z-scores. Second, our Regime Fingerprinter matches each window against learned normal centroids so an unseen load shift without bearing-defect harmonics is labelled a *New Operating State* for review—eliminating all 193 load-change false alarms on our unseen 3 hp CWRU benchmark while maintaining 100% precision and 100% inner/outer-race fault recall. Third, confirmed transitions trigger bounded CrewAI agents powered by Gemini to diagnose the root cause and group consecutive windows into actionable incidents. Finally, incidents route to n8n for human-in-the-loop approval and write a complete, reproducible JSONL and Markdown audit trail streamed live in our Streamlit operations console."
