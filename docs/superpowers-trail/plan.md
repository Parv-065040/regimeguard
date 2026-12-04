# RegimeGuard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build RegimeGuard, an open-source, locally runnable, agentic, regime-aware predictive-maintenance sentinel for industrial machinery that minimizes false alarms on normal operating-state transitions and works 100% offline with deterministic fallbacks as well as with crewAI + free LLMs (`ollama` / `gemini`) and `laya` / `n8n`.

**Architecture:** Four-layer modular pipeline (`src/regimeguard/`): (1) deterministic Signal Layer (windowing, z-score, Hann `rfft`, Hilbert envelope with CWRU bearing defect frequencies), (2) Regime Fingerprinting & Jev-style System One Decision Layer (`laya` / `jev_api` / `heuristic`), (3) crewAI Strategy & Diagnostic Agent Layer with deterministic fallbacks and per-step markdown audit logs (`runs/<ts>/NN_<agent>.md`), and (4) n8n webhook + local markdown/CSV Action Layer, plus evaluation scripts (`scripts/evaluate.py`) and a Streamlit dashboard (`dashboard/app.py`).

**Tech Stack:** Python 3.11, NumPy, SciPy, scikit-learn, pandas, matplotlib, pytest, PyYAML, requests/httpx, python-dotenv, crewAI, laya (verified at setup), Streamlit, n8n (Docker Compose).

**Spec:** [docs/superpowers-trail/spec.md](docs/superpowers-trail/spec.md) (condensed from [docs/BUILD_PROMPT.md](docs/BUILD_PROMPT.md))

## Global Constraints

- Python 3.11, type hints on all functions/methods, short focused functions (~40 lines max), no clever one-liners, plain names, no unused abstractions.
- Every Python module starts with a docstring containing: purpose, inputs, outputs, and a tiny usage example; every module is listed in `docs/MODULES.md`.
- `src/regimeguard/signal/fft_features.py` must be especially simple, heavily commented, and every line explained in plain English in `docs/FFT_LINE_BY_LINE.md`.
- Comments explain *why*, not just *what*.
- `LLM_PROVIDER` in `{ollama, gemini, none}` (free options only); `LLM_PROVIDER=none` uses deterministic fallbacks everywhere and runs completely offline.
- Agents run once per recording and once per flagged window — never per sample; results are cached and LLM call counts logged.
- Every agent step writes `runs/YYYY-MM-DD_HH-MM-SS/NN_<agent>.md` with input summary, reasoning, output JSON, timestamp, and whether LLM or fallback was used.
- Verify installed package APIs (`crewai`, `laya`, `scipy`, etc.) before writing code that uses them; pin working versions in `requirements.txt`.
- No secrets in git (`.env.example` only); datasets downloaded by scripts and gitignored (`data/`).
- Never fabricate results: every number in README/docs/reports must come from an executed command saved in `results/`.

## Review Focus

1. **Zero-variance or constant sensor channels (e.g. stuck thermocouple or flatline normal reference):** Z-score and normalization must guard against `std == 0` (clamp or floor epsilon) instead of producing `NaN` or `inf` that corrupts downstream decisions and JSON serialization.
2. **Short recordings smaller than one window (`len(signal) < window_size`):** Windowing and FFT/envelope must either pad safely with an explicit warning/metadata or raise a clear `ValueError`, never silently returning empty arrays that cause `np.mean([]) -> NaN` downstream.
3. **Normal load shift without faults (CWRU 0 hp baseline -> 1-3 hp normal):** Regime fingerprinting and decision logic must distinguish a legitimate load/speed shift (`known_state` or `new_state` with `needs_human_review=True`) from a bearing fault (`anomaly`), rather than blindly triggering `anomaly` on amplitude/RMS change alone.
4. **Unavailable external services (Ollama not running, `GEMINI_API_KEY` missing, n8n down, `laya` unconfigured, or CWRU/SKAB download blocked):** Every external dependency must fail gracefully to its deterministic/local fallback with clear audit logging and zero unhandled exceptions.
5. **Malformed or partial CSV/MAT schemas across CWRU & SKAB files:** Loaders must handle CWRU `.mat` keys dynamically (e.g. `X097_DE_time` vs `DE_time`, optional `FE_time` and `RPM`) and SKAB semicolon-separated CSVs (`datetime;Accelerometer1RMS;...;anomaly;changepoint`) without crashing on missing optional columns.

---

### Task 1: Project Scaffold, Environment & Package API Verification

**Files:**
- Create: `.gitignore`, `LICENSE`, `.env.example`, `pyproject.toml`, `requirements.txt`, `config/default.yaml`, `Makefile`
- Create: `src/regimeguard/__init__.py` (and subpackage `__init__.py` files)
- Modify: `docs/DECISIONS.md` (record verified `crewai` and `laya` API details)

**Interfaces:**
- Produces: Installed Python 3.11 `.venv`, `config/default.yaml` schema, `Makefile` targets (`setup`, `test`, `demo-offline`, `demo`, `eval`).

- [ ] **Step 1: Create `.gitignore`, `LICENSE` (MIT), `.env.example`, `pyproject.toml`, `config/default.yaml`, and initial `Makefile`**
  - `.gitignore` excludes `.venv/`, `data/`, `runs/`, `.superpowers/`, `.worktrees/`, `.env`, `__pycache__/`, `*.pyc`, `.pytest_cache/`.
  - `config/default.yaml` defines `signal`, `regime`, `decision`, `agents`, `actions`, `paths`.
- [ ] **Step 2: Create Python 3.11 virtual environment and verify/install dependencies (`numpy`, `scipy`, `scikit-learn`, `pandas`, `matplotlib`, `pyyaml`, `requests`, `python-dotenv`, `pytest`, `streamlit`, `crewai`, `laya`)**
  - Run `uv venv --python 3.11 .venv` (or fallback documented in `docs/DECISIONS.md`), install packages, test `import crewai`, `import laya` (check PyPI availability & API with `help()`), and pin working versions in `requirements.txt`.
- [ ] **Step 3: Create package skeleton `src/regimeguard/__init__.py` and verify `pytest` runs cleanly**
  - Run: `.venv/Scripts/python.exe -m pytest --version`
  - Expected: `pytest` prints version and exits 0.
- [ ] **Step 4: Commit scaffold & verified `requirements.txt`**

---

### Task 2: Signal Processing Layer + `docs/FFT_LINE_BY_LINE.md`

**Files:**
- Create: `src/regimeguard/signal/__init__.py`, `src/regimeguard/signal/windows.py`, `src/regimeguard/signal/zscore.py`, `src/regimeguard/signal/fft_features.py`, `src/regimeguard/signal/envelope.py`
- Create: `tests/test_signal.py`
- Create: `docs/FFT_LINE_BY_LINE.md`

**Interfaces:**
- Produces:
  - `WindowSlice(index: int, start_sample: int, end_sample: int, data: np.ndarray)`
  - `make_windows(signals: np.ndarray, window_size: int, step_size: int | None = None, pad_short: bool = False) -> list[WindowSlice]`
  - `ZScoreDetector`: `.fit(reference_signals: np.ndarray) -> ZScoreDetector`, `.score_window(window: np.ndarray) -> dict[str, float | list[float]]` (`max_abs_z`, `mean_abs_z`, `per_channel_max_z`)
  - `compute_fft_features(signal_1d: np.ndarray, sampling_rate_hz: float, top_k: int = 5, bands: dict[str, tuple[float, float]] | None = None) -> dict[str, Any]` (returns `freqs`, `amplitudes`, `top_peaks`, `band_energies`, `spectral_centroid`, `rms`, `dominant_freq`)
  - `CWRU_DEFECT_MULTIPLES: dict[str, float]` (`inner_race=5.4152`, `outer_race=3.5848`, `ball_spin=4.7135`, `cage=0.39828`)
  - `compute_envelope_features(signal_1d: np.ndarray, sampling_rate_hz: float, rpm: float | None = None, bandpass_hz: tuple[float, float] = (500.0, 5000.0), tolerance_hz: float = 5.0) -> dict[str, Any]`

- [ ] **Step 1: Write failing tests in `tests/test_signal.py`**
  - Test `make_windows` (exact counts, overlap, short signal `pad_short=True` vs `pad_short=False` raising `ValueError`).
  - Test `ZScoreDetector` (normal sine stays low z-score; 5x spike scores > 4.0; zero-variance flat channel does not produce NaN/inf).
  - Test `compute_fft_features` (recovered dominant peak at injected 120 Hz sine within 1 frequency bin; band energy concentrates in the bin containing 120 Hz; `rms` matches `sqrt(mean(x^2))`).
  - Test `compute_envelope_features` (amplitude-modulated 2500 Hz carrier modulated at CWRU outer-race frequency `3.5848 * (1797 / 60)` = `107.36 Hz` produces elevated `outer_race` defect energy compared to unmodulated carrier).
- [ ] **Step 2: Run tests to verify they fail**
  - Run: `.venv/Scripts/python.exe -m pytest tests/test_signal.py -v`
  - Expected: FAIL (`ModuleNotFoundError` / `ImportError`).
- [ ] **Step 3: Implement `windows.py`, `zscore.py`, `fft_features.py`, `envelope.py` following TDD & 40-line function limit**
- [ ] **Step 4: Run tests to verify they pass**
  - Run: `.venv/Scripts/python.exe -m pytest tests/test_signal.py -v`
  - Expected: All tests in `tests/test_signal.py` PASS.
- [ ] **Step 5: Write `docs/FFT_LINE_BY_LINE.md` quoting every executable line of `fft_features.py` with plain-English explanation**
- [ ] **Step 6: Commit Task 2**

---

### Task 3: Data Loaders & Dataset Download Scripts

**Files:**
- Create: `src/regimeguard/data/__init__.py`, `src/regimeguard/data/loaders.py`
- Create: `scripts/download_cwru.py`, `scripts/download_skab.py`
- Create: `docs/CITATIONS.md`
- Create: `tests/test_loaders.py`

**Interfaces:**
- Produces:
  - `Recording(recording_id: str, dataset: str, sampling_rate_hz: float, channel_names: list[str], signals: np.ndarray, labels: np.ndarray | None = None, regime_label: str | None = None, rpm: float | None = None, metadata: dict[str, Any] = field(default_factory=dict))`
  - `load_cwru_mat(path: Path, regime_label: str | None = None, default_label: int = 0) -> Recording`
  - `load_skab_csv(path: Path, regime_label: str | None = None) -> Recording`
  - `load_dataset_directory(dataset: str, root: Path) -> list[Recording]`
  - `generate_synthetic_fixture_suite(output_dir: Path) -> dict[str, list[Path]]` (for offline/test usage)

- [ ] **Step 1: Write failing tests in `tests/test_loaders.py`**
  - Create temporary synthetic `.mat` file via `scipy.io.savemat` with `X097_DE_time`, `X097_FE_time`, `X097RPM` and test `load_cwru_mat` extracts shape `(N, 2)`, `sampling_rate_hz == 12000.0`, `rpm == 1797.0`.
  - Create temporary SKAB semicolon CSV (`datetime;Accelerometer1RMS;...;anomaly;changepoint`) and test `load_skab_csv` extracts 8 channels, `sampling_rate_hz == 1.0`, binary `labels`.
  - Test missing `FE_time`/`RPM` in `.mat` still loads `DE_time` gracefully.
- [ ] **Step 2: Run tests to verify failure**
  - Run: `.venv/Scripts/python.exe -m pytest tests/test_loaders.py -v`
  - Expected: FAIL (`ModuleNotFoundError`).
- [ ] **Step 3: Implement `src/regimeguard/data/loaders.py`, `scripts/download_cwru.py`, `scripts/download_skab.py`, `docs/CITATIONS.md`**
- [ ] **Step 4: Run tests to verify pass, and run download scripts to fetch SKAB & CWRU into `data/` (with documented fallback if blocked)**
  - Run: `.venv/Scripts/python.exe -m pytest tests/test_loaders.py -v`
  - Expected: PASS.
- [ ] **Step 5: Commit Task 3**

---

### Task 4: Regime Fingerprinting

**Files:**
- Create: `src/regimeguard/regime/__init__.py`, `src/regimeguard/regime/fingerprint.py`
- Create: `tests/test_regime.py`

**Interfaces:**
- Consumes: `compute_fft_features` from `signal/fft_features.py`.
- Produces:
  - `RegimeMatch(regime_name: str | None, distance: float, is_known: bool, feature_vector: np.ndarray)`
  - `RegimeFingerprinter`: `.extract_features(window_1d: np.ndarray, sampling_rate_hz: float) -> np.ndarray`, `.fit(labeled_windows: dict[str, list[np.ndarray]], sampling_rate_hz: float) -> RegimeFingerprinter`, `.match(window_1d: np.ndarray, sampling_rate_hz: float) -> RegimeMatch`, `.save(path: Path) -> None`, `.load(path: Path) -> RegimeFingerprinter`

- [ ] **Step 1: Write failing tests in `tests/test_regime.py`**
  - Fit fingerprinter on `load_0hp` (sine 30 Hz amp 1.0) and `load_2hp` (sine 29 Hz amp 1.8).
  - Assert a normal `load_2hp` sample matches `load_2hp` with `is_known == True`.
  - Assert a strongly shifted unseen frequency/amplitude matches with `is_known == False` (`regime_name is None`).
- [ ] **Step 2: Run tests to verify failure**
- [ ] **Step 3: Implement `src/regimeguard/regime/fingerprint.py`**
- [ ] **Step 4: Run tests to verify pass**
- [ ] **Step 5: Commit Task 4**

---

### Task 5: Decision Layer (`DecisionEngine`, `laya`, `jev_api`, `heuristic`)

**Files:**
- Create: `src/regimeguard/decision/__init__.py`, `src/regimeguard/decision/base.py`, `src/regimeguard/decision/heuristic_backend.py`, `src/regimeguard/decision/laya_backend.py`, `src/regimeguard/decision/jev_api_backend.py`
- Create: `tests/test_decision.py`

**Interfaces:**
- Produces:
  - `WindowEvidence` dataclass (window index, timestamps, `zscore_max`, `zscore_mean`, `defect_energy_ratio`, `regime_match`, `method_used`, `signal_stats`)
  - `DecisionResult(regime_status: Literal["known_state", "new_state", "anomaly"], severity: float, needs_human_review: bool, confidence: float, rationale: str, backend: str)`
  - `DecisionEngine(ABC)` with `evaluate_window(evidence: WindowEvidence) -> DecisionResult`
  - `create_decision_engine(backend_name: str, config: dict[str, Any] | None = None) -> DecisionEngine`

- [ ] **Step 1: Write failing tests in `tests/test_decision.py`**
  - Test `heuristic` backend on: (a) matched known regime with low fault energy -> `known_state`, low severity; (b) unmatched regime with low fault energy -> `new_state`, `needs_human_review=True`; (c) high z-score or high bearing defect energy -> `anomaly`, high severity.
  - Test `jev_api` raises or falls back cleanly when `JEV_API_KEY` is unset; test `laya` backend initialization and evaluation (or clean fallback to `heuristic` if `laya` cannot run locally, as verified in Task 1).
  - Test factory `create_decision_engine`.
- [ ] **Step 2: Run tests to verify failure**
- [ ] **Step 3: Implement `base.py`, `heuristic_backend.py`, `laya_backend.py`, `jev_api_backend.py`**
- [ ] **Step 4: Run tests to verify pass**
- [ ] **Step 5: Commit Task 5**

---

### Task 6: Audit Run Logger

**Files:**
- Create: `src/regimeguard/runlog.py`
- Create: `tests/test_runlog.py`

**Interfaces:**
- Produces:
  - `RunLogger(runs_root: Path)`: creates `runs/YYYY-MM-DD_HH-MM-SS/`, `.log_agent_step(step_num: int, agent_name: str, input_summary: str, reasoning: str, output_data: dict[str, Any], mode: Literal["llm", "fallback"]) -> Path`, `.run_dir -> Path`

- [ ] **Step 1: Write failing tests in `tests/test_runlog.py`**
  - Verify timestamped directory creation and exact `01_profiler.md` markdown formatting containing input summary, reasoning, JSON block, ISO timestamp, and `llm`/`fallback` marker.
- [ ] **Step 2: Run tests to verify failure**
- [ ] **Step 3: Implement `src/regimeguard/runlog.py`**
- [ ] **Step 4: Run tests to verify pass**
- [ ] **Step 5: Commit Task 6**

---

### Task 7: CrewAI Agents with Deterministic Fallbacks

**Files:**
- Create: `src/regimeguard/agents/__init__.py`, `src/regimeguard/agents/llm.py`, `src/regimeguard/agents/tools.py`, `src/regimeguard/agents/crew.py`
- Create: `tests/test_agents.py`

**Interfaces:**
- Consumes: `Recording`, `RunLogger`, `DecisionResult`, `WindowEvidence`.
- Produces:
  - `LLMConfig(provider: Literal["ollama", "gemini", "none"], model: str, call_count: int)`
  - `RegimeGuardCrew(llm_provider: str, run_logger: RunLogger, config: dict[str, Any])`:
    - `profile_recording(recording: Recording) -> dict[str, Any]` (`Profiler`)
    - `select_strategy(profile: dict[str, Any]) -> dict[str, Any]` (`Strategist` -> chooses `"fft"` for high-rate periodic signals like CWRU and `"zscore"` for low-rate multi-sensor signals like SKAB)
    - `diagnose_flagged_window(evidence: WindowEvidence, decision: DecisionResult) -> dict[str, Any]` (`Diagnostician`, cached by signature)
    - `plan_action(decision: DecisionResult, diagnosis: dict[str, Any]) -> dict[str, Any]` (`ActionPlanner`)
    - `summarize_run(run_summary: dict[str, Any]) -> dict[str, Any]` (`Reporter`)
    - `.llm_call_count -> int`

- [ ] **Step 1: Write failing tests in `tests/test_agents.py`**
  - With `LLM_PROVIDER=none`, `profile_recording` + `select_strategy` picks `"fft"` for 12 kHz periodic CWRU-like signal and `"zscore"` for 1 Hz 8-channel SKAB-like signal.
  - Verify all 5 agent steps write `NN_<agent>.md` via `RunLogger` with `fallback` mode, `llm_call_count == 0`.
  - Verify diagnosis caching prevents repeated calls on identical flagged signatures.
  - Verify `crewAI` real agent construction works cleanly when `LLM_PROVIDER=ollama` or `gemini` (unit-tested with mock/local check and verified live in Task 9 `make demo`).
- [ ] **Step 2: Run tests to verify failure**
- [ ] **Step 3: Implement `llm.py`, `tools.py`, `crew.py`**
- [ ] **Step 4: Run tests to verify pass**
- [ ] **Step 5: Commit Task 7**

---

### Task 8: Action Layer & n8n Workflow

**Files:**
- Create: `src/regimeguard/actions/__init__.py`, `src/regimeguard/actions/local_dispatcher.py`, `src/regimeguard/actions/n8n_client.py`
- Create: `n8n/docker-compose.yml`, `n8n/workflow.json`, `scripts/send_sample_payload.py`
- Create: `tests/test_actions.py`

**Interfaces:**
- Consumes: `DecisionResult`, `RunLogger.run_dir`.
- Produces:
  - `ActionPayload` dict (`recording_id`, `window_index`, `regime_status`, `severity`, `confidence`, `needs_human_review`, `diagnosis`, `recommended_action`, `timestamp`)
  - `LocalDispatcher(run_dir: Path)`: `.dispatch(payload: dict[str, Any]) -> dict[str, Any]` (appends to `actions.md` and `tickets.csv`)
  - `N8nClient(webhook_url: str, fallback: LocalDispatcher)`: `.dispatch(payload: dict[str, Any]) -> dict[str, Any]` (POSTs JSON to webhook; falls back to `LocalDispatcher` when unreachable)

- [ ] **Step 1: Write failing tests in `tests/test_actions.py`**
  - Test `LocalDispatcher` writes `actions.md` and `tickets.csv` with expected columns and action branch (`auto_log` vs `notify` vs `human_approval`).
  - Test `N8nClient` falls back to `LocalDispatcher` cleanly when `http://127.0.0.1:59999/webhook` is unreachable.
  - Test `n8n/workflow.json` is valid JSON containing Webhook node, Switch/If branching nodes for severity & confidence, and a Wait node for human approval.
- [ ] **Step 2: Run tests to verify failure**
- [ ] **Step 3: Implement `local_dispatcher.py`, `n8n_client.py`, `n8n/docker-compose.yml`, `n8n/workflow.json`, `scripts/send_sample_payload.py`**
- [ ] **Step 4: Run tests to verify pass**
- [ ] **Step 5: Commit Task 8**

---

### Task 9: End-to-End Pipeline & CLI

**Files:**
- Create: `src/regimeguard/pipeline.py`, `src/regimeguard/cli.py`
- Create: `tests/test_pipeline.py`

**Interfaces:**
- Consumes: All modules from Tasks 2–8.
- Produces:
  - `run_pipeline(recording: Recording, reference_recordings: list[Recording], config: dict[str, Any], llm_provider: str | None = None, decision_backend: str | None = None) -> PipelineResult`
  - CLI entrypoint `python -m regimeguard.cli` (`--dataset`, `--input`, `--reference`, `--offline`, `--config`, `--output-json`)

- [ ] **Step 1: Write failing tests in `tests/test_pipeline.py`**
  - Run `run_pipeline` offline on a synthetic CWRU-like normal + fault recording and a synthetic SKAB-like multi-sensor recording.
  - Assert strategy chosen is `"fft"` for CWRU and `"zscore"` for SKAB, `runs/<ts>/` contains markdown logs (`01_profiler.md`, `02_strategist.md`, etc.), `actions.md` and `tickets.csv` are created, and `llm_call_count == 0`.
- [ ] **Step 2: Run tests to verify failure**
- [ ] **Step 3: Implement `pipeline.py` and `cli.py`**
- [ ] **Step 4: Run tests to verify pass, and test `make demo-offline` + `make demo` (real LLM check)**
- [ ] **Step 5: Commit Task 9**

---

### Task 10: Evaluation Harness (`scripts/evaluate.py`)

**Files:**
- Create: `scripts/evaluate.py`
- Create: `tests/test_evaluate.py`

**Interfaces:**
- Produces:
  - `run_evaluation(data_dir: Path, results_dir: Path, config: dict[str, Any]) -> pd.DataFrame`
  - `results/metrics.csv` and PNG plots (`results/f1_comparison.png`, `results/load_change_false_alarms.png`) comparing Methods A (`zscore_only`), B (`fft_envelope_only`), C (`strategist_routed`), D (`strategist_regime_aware`) on CWRU + SKAB (using downloaded datasets if present, or clearly labeled synthetic fallback only if datasets failed to download).

- [ ] **Step 1: Write failing tests in `tests/test_evaluate.py`**
  - Run `run_evaluation` on small temporary CWRU+SKAB test directories and verify `metrics.csv` contains rows for all 4 methods (`A`, `B`, `C`, `D`) and all required metric columns (`dataset`, `method`, `precision`, `recall`, `f1`, `false_alarm_rate`, `load_change_false_alarms`, `latency_ms_per_window`, `llm_calls`).
- [ ] **Step 2: Run tests to verify failure**
- [ ] **Step 3: Implement `scripts/evaluate.py`**
- [ ] **Step 4: Run tests to verify pass, then run `make eval` on real downloaded datasets and inspect `results/metrics.csv` and plots**
- [ ] **Step 5: Commit Task 10**

---

### Task 11: Streamlit Dashboard (`dashboard/app.py`)

**Files:**
- Create: `dashboard/app.py`
- Create: `tests/test_dashboard.py`

**Interfaces:**
- Produces: Streamlit multipanel UI showing: raw signal waveform, FFT / envelope spectrum, regime timeline (`known_state` / `new_state` / `anomaly`), per-window decision table, and agent run markdown viewer (`runs/`).

- [ ] **Step 1: Write failing smoke test in `tests/test_dashboard.py`**
  - Use `streamlit.testing.v1.AppTest` (or helper render functions) to verify `dashboard/app.py` loads without exceptions on sample data / latest run.
- [ ] **Step 2: Run tests to verify failure**
- [ ] **Step 3: Implement `dashboard/app.py`**
- [ ] **Step 4: Run tests to verify pass and verify `streamlit run dashboard/app.py --server.headless true` starts cleanly**
- [ ] **Step 5: Commit Task 11**

---

### Task 12: Final Documentation, Code Reviews, Section 9 Verification & Merge

**Files:**
- Create: `README.md`, `docs/ARCHITECTURE.md`, `docs/MODULES.md`, `docs/BUSINESS_CASE.md`
- Update: `docs/superpowers-trail/review-notes.md`, `docs/superpowers-trail/plan.md`

- [ ] **Step 1: Write `docs/ARCHITECTURE.md`, `docs/MODULES.md`, `docs/BUSINESS_CASE.md`, and `README.md` (with Mermaid diagram, real metrics from `results/metrics.csv`, limitations section, quickstart)**
- [ ] **Step 2: Run fresh final code review via subagent and record in `docs/superpowers-trail/review-notes.md`; fix any Critical/Important findings via TDD**
- [ ] **Step 3: Run every command in Section 9 of `docs/BUILD_PROMPT.md` (`setup`, `test`, `demo-offline`, `demo`, `eval`, `send_sample_payload`, `streamlit` smoke check) and capture real output**
- [ ] **Step 4: Tick all checkboxes in `docs/superpowers-trail/plan.md`, commit, and execute `finishing-a-development-branch` (merge `feat/regimeguard-mvp` into `master` and verify green suite on `master`)**
