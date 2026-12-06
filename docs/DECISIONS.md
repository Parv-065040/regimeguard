# Architectural & Engineering Decisions Log

This file records every design choice made when `docs/BUILD_PROMPT.md` left an implementation detail open.

## D01 — Virtual Environment & Python Version
- **Context:** `BUILD_PROMPT.md` specifies Python 3.11; the host has Python 3.14.7 globally and `uv` available to manage Python 3.11.
- **Decision:** Create a project-local `.venv` pinned to Python 3.11 (via `uv venv --python 3.11`) if `uv` can fetch 3.11, otherwise use the system Python if 3.11 download is unavailable; verify all packages (`crewai`, `laya`, `scipy`, `streamlit`, `pytest`) inside `.venv`.
- **Rationale:** `crewai` and scientific packages frequently have upper Python version caps (e.g. `<3.13` or `<3.14`), and isolating in `.venv` keeps `make setup` reproducible from scratch.

## D02 — `make` on Windows
- **Context:** Windows does not ship GNU `make` by default (`where.exe make` returned not found).
- **Decision:** Provide a standard `Makefile` (compatible with GNU Make / Git Bash / Linux / macOS) AND check if `make` can be installed (e.g., via `winget`/`choco` or `ezwinports`), or provide a thin `scripts/run_make.py` helper while keeping `Makefile` targets standard so `make setup`, `make test`, `make demo-offline`, `make demo`, `make eval` work verbatim if `make` is installed.

## D03 — Multi-channel & Multi-sensor Handling in `Recording`
- **Context:** CWRU `.mat` files have 1-2 vibration channels (`DE_time`, `FE_time`) at 12 kHz; SKAB CSVs have 8 sensor columns at ~1 Hz.
- **Decision:** Standardize `Recording.signals` as a `float64` NumPy array of shape `(n_samples, n_channels)` with `channel_names: list[str]`. Single-channel signals are stored as `(n_samples, 1)`. High-rate 1D vibration methods (`fft_features`, `envelope`) operate on the primary drive-end channel (channel 0 by default, selectable by name), while `zscore` operates across all channels simultaneously.

## D04 — Regime-Aware Anomaly Scoring
- **Context:** Normal load changes (e.g., CWRU 0 hp -> 1-3 hp) shift RMS amplitude and shaft RPM slightly without being bearing faults.
- **Decision:** Fit a `RegimeLibrary` from known normal recordings/segments, storing per-regime feature centroids, per-regime feature scales, and per-regime baseline signal statistics (e.g. z-score reference or spectral baseline). A window matched within the regime distance threshold is evaluated *relative to its matched regime* (`known_state` vs `anomaly`); a window far from all known centroids without fault-band dominance is flagged as `new_state` (with `needs_human_review=True`) rather than immediately raising a fault alarm, and if fault indicators (like bearing defect band ratio or severe multi-sensor z-score spike) exceed fault thresholds it is classified as `anomaly`.

## D05 — Superpowers Evidence Trail & Git Branching
- **Context:** Repo started with zero commits on `master`.
- **Decision:** Make an initial commit on `master` containing `docs/BUILD_PROMPT.md`, `.gitignore`, `docs/DECISIONS.md`, `docs/superpowers-trail/spec.md`, and `docs/superpowers-trail/plan.md`, then execute implementation on a dedicated feature branch `feat/regimeguard-mvp` and merge cleanly back to `master` during `finishing-a-development-branch` after all tests and verification gates pass.

## D06 — Verified `laya==0.5.12` and `crewai==1.15.49` APIs
- **Context:** Section 0.5 requires verifying installed package APIs before writing code.
- **Decision:**
  - `laya==0.5.12` exposes `laya.load(...)` and `laya.decide(agent, state, schema=PydanticModel, return_details=True)` returning `laya.structured.DecisionResult` (`.values`, `.confidence`, `.probabilities`, `.answer_confidence`). Because `laya.load()` pulls HuggingFace Hub weights on first use, `LayaBackend` checks/loads lazily (and respects offline/unavailabilities by falling back cleanly to `HeuristicBackend`).
  - `crewai==1.15.49` exposes `crewai.LLM`, `crewai.Agent`, `crewai.Task`, `crewai.Crew`, and `crewai.tools.tool`. At import time, `crewai` reads `LOCALAPPDATA/crewai/credentials/secret.key` for tracing; therefore `agents/llm.py` imports `crewai` lazily only when `LLM_PROVIDER` is `ollama` or `gemini`, and ensures a writable `LOCALAPPDATA`/telemetry-disabled environment if the user's `LOCALAPPDATA` is read-only.

## D07 — Evaluation Split & Leakage Audit
- **CWRU (`_prepare_cwru_split` in `scripts/evaluate.py`)**:
  - **Fitted**: `ZScoreDetector` (all samples) and `RegimeFingerprinter` (non-overlapping 2048-sample windows, `step_size=2048`) are fitted exclusively on `normal_0hp.mat`.
  - **Scored**: `normal_1hp.mat`, `normal_2hp.mat`, `normal_3hp.mat`, `fault_b007_0hp.mat`, `fault_ir007_0hp.mat`, and `fault_or007_0hp.mat` (2048-sample windows, `step_size=2048`), filtered by `r.recording_id not in train_ids`.
  - **Audit result**: Zero overlap between fitted and scored windows.
- **SKAB (`_prepare_skab_split` in `scripts/evaluate.py`)**:
  - **Fitted**: `ZScoreDetector` (all samples) and `RegimeFingerprinter` (60-sample windows, `step_size=30`) are fitted exclusively on `anomaly-free/anomaly-free.csv`.
  - **Scored**: The 34 labeled recordings in `other/`, `valve1/`, and `valve2/` (60-sample windows, `step_size=30`), filtered by `r.recording_id not in train_ids and r.labels is not None`.
  - **Audit result**: Zero overlap between fitted and scored windows. Any per-file baseline experiment must exclude the fitted prefix samples from the scored windows of that file to preserve zero leakage.

## D08 — SKAB Baseline & Threshold Investigation
- **Finding**: Fitting `ZScoreDetector` on `anomaly-free/anomaly-free.csv` yielded `FAR = 0.9109` (`F1 = 0.5949`) at `zscore_anomaly_threshold = 3.5` (and still `FAR = 0.7129` even at threshold `15.0`) because `anomaly-free.csv` has a different baseline operating level than the 34 test runs in `valve1/`, `valve2/`, and `other/`.
- **Fix**: For each SKAB test recording, fit `ZScoreDetector` on that file's initial normal segment (`fit_end = min(300, first_anom_idx)`) and score strictly `signals[fit_end:]` (zero leakage), using `skab_zscore_anomaly_threshold: 5.0` (`max_abs_z`). On the real SKAB dataset this improved F1 from `0.5949` to `0.8206` and reduced FAR from `0.9109` to `0.3413`.
- **Tuned-on-all vs. Held-out (`skab` vs. `skab_heldout` in `results/metrics.csv`)**:
  - `skab`: **Tuned-on-all** metrics across all 34 labeled SKAB test files using `skab_zscore_anomaly_threshold = 5.0` from `config/default.yaml` (`F1 = 0.8206`, `FAR = 0.3413`, `Precision = 0.7706`, `Recall = 0.8776`). Because `5.0` was selected after inspecting all 34 files, this row is an optimistic in-sample reference.
  - `skab_heldout`: **Held-out** metrics where the 34 labeled SKAB test files are sorted by `recording_id`, the threshold is chosen by grid search maximizing F1 on the 17 **even-position** files (`[0::2]`, which selected `4.0`), and metrics are reported strictly on the 17 **odd-position** held-out files (`[1::2]`). On the held-out half, `A_zscore_only`, `C_strategist_routed`, and `D_strategist_regime_aware` achieve `F1 = 0.7928`, `Precision = 0.6770`, `Recall = 0.9563`, `FAR = 0.6117` (`ROC-AUC = 0.8632` for A/C, `0.7664` for D).

## D09 — CWRU 0–2 hp Regime Test (`cwru_regime_0_2hp`)
- **Setup**: Fit `ZScoreDetector` and `RegimeFingerprinter` on normal `0 hp`, `1 hp`, and `2 hp` CWRU recordings (`normal_0hp`, `normal_1hp`, `normal_2hp`), then score the unseen normal `3 hp` recording (`normal_3hp`, 237 windows) and the 3 fault recordings (`fault_b007_0hp`, `fault_ir007_0hp`, `fault_or007_0hp`).
- **Result**: Under `D_strategist_regime_aware`, all **237/237** windows of the unseen `normal_3hp` recording are classified as `new_state` (`0` `known_state`, `0` `anomaly`), yielding `0` load-change false alarms (`FAR = 0.0000`, `Precision = 1.0000`, `Recall = 0.6836`, `F1 = 0.8121`), whereas `A_zscore_only` raises `193` load-change false alarms (`FAR = 0.8143`, `F1 = 0.6472`).



