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
