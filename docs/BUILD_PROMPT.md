# BUILD_PROMPT.md: RegimeGuard (agentic, regime-aware sensor anomaly detection)

You are building a complete, open-source, free-to-run project for a university course (Fraud and Anomaly Detection). Read this whole file before doing anything.

## 0. How you must work

1. **Use Superpowers skills by name, in this order:** `brainstorming` -> `writing-plans` -> `subagent-driven-development` (or `executing-plans`) -> `test-driven-development` (every module) -> `systematic-debugging` (whenever a test fails) -> `requesting-code-review` (after each major module) -> `verification-before-completion` -> `finishing-a-development-branch`.
2. **The brainstorming questions are already answered in this file.** Treat this document as the approved spec. Do NOT ask me questions. When something is ambiguous, choose the simplest option that fits the spec, log it in `docs/DECISIONS.md`, and continue.
3. **Leave an evidence trail** in `docs/superpowers-trail/`: `spec.md` (this spec, condensed), `plan.md` (checkbox task list, updated as you go), and `review-notes.md`. Commit after every task with a clear message. If you stop for any reason, `plan.md` must show exactly which task is next so I can say "resume".
4. **Never fabricate results.** Every number in README, docs or reports must come from a command you actually ran. Save raw outputs in `results/`.
5. **Verify package APIs against the installed version** (crewai, laya, scipy, etc.) by reading their docs or running `help()` before you write code that uses them. Pin the versions that work in `requirements.txt`.
6. You are not done until every command in section 9 passes and you have pasted the real output.

## 1. Product

**RegimeGuard** is a predictive-maintenance sentinel for industrial machines (pumps, motors, compressors). Its key idea: **a machine changing operating state (rest vs. load) is not an anomaly.** Most detectors raise false alarms on state changes. RegimeGuard first identifies the operating regime, then detects anomalies relative to that regime, then decides and acts.

Target user: small and mid-size factories that cannot afford enterprise condition-monitoring software. Selling points: runs locally, cheap (no per-sample LLM calls), every decision is auditable in markdown, open source.

## 2. Architecture (four layers)

1. **Signal layer** (deterministic, explainable, no LLM): windowing, z-score, SciPy FFT, envelope spectrum (Hilbert transform + FFT) for bearing faults.
2. **Strategy layer** (crewAI agents): inspect a recording or window profile (sampling rate, stationarity, periodicity, spectral peaks, noise) and choose `zscore` or `fft`. Must have a deterministic rule-based fallback so everything works with no LLM.
3. **Decision layer** (Jev-style System One model): per window, answer typed questions and return probabilities. Backends behind one interface `DecisionEngine`:
   - `laya` (open source, `pip install laya`, local, default if it installs and runs);
   - `jev_api` (optional, only if `JEV_API_KEY` is set; TypeSafe AI hosted Jev);
   - `heuristic` (calibrated rule/statistics fallback, always available).
   Questions: `regime_status` (choice: known_state | new_state | anomaly), `severity` (score 0-1), `needs_human_review` (boolean). Backend choice is set in `config/default.yaml`.
4. **Action layer** (n8n + local fallback): decision payload is POSTed to an n8n webhook. Workflow branches by severity and confidence: auto-log ticket, notify (Discord/Telegram/email webhook), or pause for human approval (Wait node). If n8n is not running, `local_dispatcher.py` writes the same actions to `runs/.../actions.md` and a tickets CSV.

## 3. Datasets (download by script, do NOT commit data)

- **CWRU bearing vibration**: 12 kHz drive-end data; normal baselines at motor loads 0, 1, 2, 3 hp; faults (inner race, ball, outer race) at 0.007/0.014/0.021 in. Files are MATLAB `.mat` with `DE_time`, `FE_time`, `RPM` variables. Try the official CWRU Bearing Data Center first; if blocked, use a public mirror (e.g. figshare "CWRU.zip"). If both fail, write the loader against a documented folder layout, tell me exactly which files to place where, and keep going with synthetic test fixtures.
- **SKAB (Skoltech Anomaly Benchmark)**: 34 CSVs, 8 sensors (accelerometers, current, pressure, temperature, thermocouple, voltage, flow), labelled anomaly intervals, about 1 Hz. Download from `github.com/waico/SKAB`.
- Add `docs/CITATIONS.md` crediting both datasets. Add `.gitignore` entries for data folders. Note licences (SKAB is GPL-3.0; CWRU has its own terms).
- Purpose of two datasets: CWRU is high-rate and periodic (FFT is the right tool); SKAB is low-rate multi-sensor (z-score is the right tool). The strategy agent must visibly choose differently.

## 4. Repo layout

```
regimeguard/
  README.md  LICENSE(MIT)  requirements.txt  .env.example  Makefile
  config/default.yaml
  scripts/download_cwru.py  scripts/download_skab.py
  src/regimeguard/
    data/loaders.py            # CWRU + SKAB -> common Recording object
    signal/windows.py zscore.py fft_features.py envelope.py
    regime/fingerprint.py      # learn and match operating-state fingerprints
    decision/base.py laya_backend.py jev_api_backend.py heuristic_backend.py
    agents/llm.py crew.py tools.py   # provider: ollama | gemini | none
    actions/n8n_client.py local_dispatcher.py
    runlog.py                  # creates runs/YYYY-MM-DD_HH-MM-SS/ and writes NN_<agent>.md
    pipeline.py cli.py
  n8n/docker-compose.yml  n8n/workflow.json
  dashboard/app.py             # Streamlit: signal, spectrum, regime timeline, decisions
  tests/
  docs/ARCHITECTURE.md MODULES.md FFT_LINE_BY_LINE.md BUSINESS_CASE.md DECISIONS.md CITATIONS.md
  docs/superpowers-trail/
  results/
```

## 5. Agents (crewAI)

Agents: **Profiler** (summarises signal stats), **Strategist** (picks zscore or fft, with reasons), **Diagnostician** (interprets flagged windows: e.g. energy at outer-race frequency), **ActionPlanner** (maps decision to action with justification), **Reporter** (end-of-run summary).

- LLM provider comes from env `LLM_PROVIDER` = `ollama` | `gemini` | `none`. Free options only. With `none`, every agent step uses its deterministic fallback and still writes its md file.
- Agents run once per recording and once per flagged window. Never per sample. Cache results. Log LLM call counts (this is the cost story).
- **Every agent step writes** `runs/YYYY-MM-DD_HH-MM-SS/NN_<agent>.md` containing: input summary, reasoning, output JSON, timestamp, whether LLM or fallback was used.

## 6. Signal and regime details

- Window: 2048 samples for CWRU (12 kHz), 60-sample windows for SKAB; configurable.
- FFT: `scipy.fft.rfft` with a Hann window; amplitude spectrum; report top peaks and band energies. Envelope analysis: band-pass, `scipy.signal.hilbert`, magnitude, FFT, then look at energy near bearing defect frequencies.
- Bearing defect frequencies for the CWRU drive-end bearing, as multiples of shaft frequency (verify against the CWRU site): inner race 5.4152, outer race 3.5848, ball spin 4.7135, cage 0.39828. Shaft frequency = RPM / 60.
- Z-score: fit mean and std on a normal reference segment; score each window by max or mean absolute z across sensors.
- Regime fingerprint: small feature vector (RMS, spectral centroid, dominant frequency, band energies). Learn one fingerprint per known normal state; match new windows by nearest centroid with a distance threshold.
- `fft_features.py` must be especially simple, heavily commented, and every line explained in `docs/FFT_LINE_BY_LINE.md` (quote each line, explain it in plain English). The team must be able to defend it orally.

## 7. Evaluation (this is what makes the project credible)

`scripts/evaluate.py` writes `results/metrics.csv` and plots. Compare on both datasets:
- A: z-score only, B: FFT/envelope only, C: strategist-routed, D: strategist-routed plus regime-aware.
- Metrics: precision, recall, F1, false-alarm rate, **false alarms caused by normal load changes** (CWRU: fit baseline on 0 hp normal, then test normal 1-3 hp; regime-blind vs regime-aware), decision latency per window, LLM call count.
- Report honestly, including where the method fails. Put a short limitations section in README.

## 8. Code quality rules (graded on explainability)

- Python 3.11, type hints, short functions (about 40 lines max), no clever one-liners.
- Every module starts with a docstring: purpose, inputs, outputs, tiny usage example. List every module in `docs/MODULES.md`.
- Comments explain why, not just what. Plain names. No unused abstractions.
- Tests with pytest for each module; use small synthetic signals (sine plus injected fault) so tests run in seconds and offline.
- No secrets in git. `.env.example` only.

## 9. Definition of done (run and paste real output)

1. `make setup` installs everything from scratch.
2. `make test` passes.
3. `make demo-offline` runs end-to-end with no internet and no LLM (`LLM_PROVIDER=none`, `heuristic` decision backend) and creates a timestamped `runs/` folder with one md per agent step.
4. `make demo` runs with an LLM provider configured and uses at least one crewAI agent for real.
5. `make eval` produces `results/metrics.csv` and plots.
6. `n8n/workflow.json` imports into n8n and the webhook branches work with a sample payload (`scripts/send_sample_payload.py`).
7. `streamlit run dashboard/app.py` shows signal, spectrum, regime timeline and decisions.
8. Docs complete: README (quickstart, architecture diagram in Mermaid, results table), ARCHITECTURE, MODULES, FFT_LINE_BY_LINE, BUSINESS_CASE (problem, buyer, cost vs downtime saved with clearly labelled assumptions, pricing idea, roadmap), DECISIONS, CITATIONS.
9. `docs/superpowers-trail/` shows brainstorming spec, plan with all boxes ticked, and review notes.

## 10. Order of work

Plan first, then: signal modules (with tests) -> loaders -> regime fingerprint -> decision backends -> run logger -> agents with fallbacks -> pipeline and CLI -> n8n workflow and local dispatcher -> evaluation -> dashboard -> docs. After each stage run the tests and commit. Start now with `brainstorming` (confirm the spec silently), then `writing-plans`.
