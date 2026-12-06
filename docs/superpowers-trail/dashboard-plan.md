# RegimeGuard Dashboard Implementation Plan (Tier 1)

Approved from `docs/DASHBOARD_PROMPT.md` with updates:
1. `results/metrics.csv` has multiple dataset groups (`cwru`, `cwru_regime_0_2hp`, `skab`, `skab_heldout`) and extra columns (`roc_auc`, `cwru_inner_race_recall`, `cwru_ball_recall`, `cwru_outer_race_recall`, `0_always_alarm` baseline). Load and display generically without hard-coding dataset names or numbers.
2. `docs/sample_run_incident_outer_race` is the sample run (per-incident tickets/actions; column detection for Tier 2).
3. `data/cwru` and `data/skab` are already downloaded locally; skip download scripts.
4. Build Tier 1 only, verify with unit tests and `AppTest` smoke test in `.venv-dash`, commit, and push to `origin dashboard`.

## Checklist

- [x] **Environment & Configuration**
  - [x] Add `.venv-dash/` to `.gitignore`.
  - [x] Create `dashboard/requirements.txt` with pinned light dependencies (`streamlit`, `pandas`, `numpy`, `scipy`, `plotly`, `matplotlib`, `pyyaml`).
  - [x] Create `.venv-dash` (Python 3.11) and install `dashboard/requirements.txt` (plus `pytest` for test execution).
  - [x] Create `.streamlit/config.toml` matching the dark operations-console palette.
- [x] **Sample Extraction (`dashboard/samples/`)**
  - [x] Extract compressed `.npz` excerpts from `data/cwru` (`normal_0hp`, `normal_1hp`, `normal_2hp`, `normal_3hp`, `fault_ir007_0hp`, `fault_b007_0hp`, `fault_or007_0hp`, ~60 windows each + RPM) and `.csv.gz` excerpts from `data/skab` (e.g., `valve1/0.csv` and `other/1.csv` with labels), total < 3 MB.
  - [x] Add `dashboard/samples/README.md` crediting CWRU and SKAB (GPL-3.0).
- [x] **Shared Libraries (`dashboard/lib/`) — TDD**
  - [x] Write unit tests first in `dashboard/tests/test_helpers.py` for: generic `metrics.csv` loading & KPI extraction, window metrics & regime analysis wrapper, and sample loading.
  - [x] Implement `dashboard/lib/theme.py` (CSS cards/badges/hero, Plotly template, page header, footer).
  - [x] Implement `dashboard/lib/data.py` (paths from `Path(__file__).resolve().parent.parent`, `@st.cache_data` loaders for `metrics.csv`, bundled samples, and `docs/`).
  - [x] Implement `dashboard/lib/analysis.py` (imports `regimeguard.signal.*`, `regimeguard.regime.*`, `regimeguard.agents.tools`, `regimeguard.decision.heuristic_backend`; runs strategist rule, z-score/FFT/envelope/spectrogram, window cursor metrics).
- [x] **Tier 1 Pages & Entrypoint**
  - [x] `dashboard/pages/overview.py`: Hero header, plain-English pitch, KPI cards computed dynamically from `results/metrics.csv`, 4-layer pipeline diagram (signal, strategy, decision, action).
  - [x] `dashboard/pages/live_analysis.py`: Sample selector, strategist rule explanation, sliders (window size, step/overlap, threshold, method override), waveform with anomalous windows shaded, amplitude spectrum + defect markers, Hilbert envelope spectrum + defect markers, scipy spectrogram heatmap, anomaly score timeline + verdict strip, window scan cursor + feature panel, metric row.
  - [x] `dashboard/pages/benchmark.py`: Generic `results/metrics.csv` visualizations (grouped bars per dataset/method, radar chart, load-change false alarms highlight, per-fault-type recall when present, ROC-AUC view when present, sortable `st.dataframe`, limitations from `docs/DECISIONS.md` / `README.md`).
  - [x] `dashboard/app.py`: Wide layout, `st.navigation` / `st.Page` (with fallback), Tier 1 pages, footer.
- [x] **Verification & Delivery**
  - [x] Write `dashboard/tests/test_app_smoke.py` using `streamlit.testing.v1.AppTest` covering all Tier 1 pages without exceptions.
  - [x] Run `pytest dashboard/tests/test_helpers.py dashboard/tests/test_app_smoke.py` in `.venv-dash` and confirm 100% pass.
  - [x] Verify `streamlit run dashboard/app.py` starts cleanly in `.venv-dash`.
  - [x] Add Dashboard section to `README.md`.
  - [x] Commit and `git push origin dashboard`.
