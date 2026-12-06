# DASHBOARD_PROMPT.md: RegimeGuard Streamlit dashboard (frontend)

Read this whole file before doing anything. You are building the public frontend for the RegimeGuard project (agentic, regime-aware sensor anomaly detection for industrial machines). It will be deployed on Streamlit Community Cloud and linked from a university submission, so it must look professional, work on the first load, and never show invented data.

## 0. How you must work

1. Use Superpowers skills by name: `brainstorming` (the answers are in this file, so treat this spec as approved and do not ask me questions), `writing-plans`, `executing-plans` (inline, no subagents), `test-driven-development` for helper functions, `verification-before-completion`. Save the plan in `docs/superpowers-trail/dashboard-plan.md` with checkboxes.
2. Run every command in the foreground with a 5 minute limit. Never run anything in the background. Run only the single test file you changed.
3. Work on branch `dashboard`. Commit and `git push` after every tier (section 5). If the quota ends, the last pushed tier must still be a working, deployable app.
4. Write only inside `dashboard/`, plus these allowed exceptions: `.streamlit/config.toml` at the repo root, `.gitignore`, one section in `README.md`, and the plan file above.
5. Never invent numbers. Every number, table and chart must be computed at runtime from real files in the repo. No hard-coded results, no random or fake data, no fake sensors. If something is a replay of recorded data, label it "Replay of recorded data".

## 1. Hard deployment constraints

- It runs on Streamlit Community Cloud from the public repo, entry point `dashboard/app.py`.
- Its own `dashboard/requirements.txt`, with pinned versions, listing only light packages: streamlit, pandas, numpy, scipy, plotly, matplotlib, pyyaml (only if needed). Do NOT install or import torch, crewai, laya, transformers or anything heavy.
- Create a light venv `.venv-dash` (Python 3.11) with only those packages; make sure `.venv-dash` and `data/` are in `.gitignore`. If `data/cwru` or `data/skab` are empty, run `scripts/download_cwru.py` and `scripts/download_skab.py`.
- No network calls at runtime. Build all paths from `Path(__file__).resolve().parent.parent`. Use `st.cache_data` for loading and heavy computation. Memory under 800 MB, first load under about 10 seconds.
- Add the repo's `src/` to `sys.path` and import the real `regimeguard` signal and regime modules so the dashboard uses the project's own code. First check that importing them does not pull in heavy packages; if it does, copy only the minimal logic into `dashboard/lib/` with a comment naming the original file.
- Check the installed Streamlit version and use only features that exist in it.

## 2. Data you may use (all real)

- `results/metrics.csv`, `results/*.png`, `docs/DECISIONS.md`, `docs/BUSINESS_CASE.md`, `docs/ARCHITECTURE.md`, `README.md`.
- `docs/sample_run_faulty_outer_race/` (the markdown for each agent step, `actions.md`, `tickets.csv`). The ticket file format may change (it may become one row per incident), so write the loader to detect columns and degrade gracefully.
- Bundled samples in `dashboard/samples/` that you extract from the downloaded files, total under 3 MB: CWRU 12 kHz drive-end vibration (normal 0 hp, normal 1 hp, normal 2 hp, normal 3 hp, and inner race, ball and outer race faults, each long enough for about 60 windows plus the RPM value), and one or two SKAB CSV files with their labels. Save as compressed `.npz` or `.csv.gz`. Add `dashboard/samples/README.md` crediting CWRU (Case Western Reserve University Bearing Data Center) and SKAB (Skoltech Anomaly Benchmark, GPL-3.0) and noting that these are excerpts.
- Bearing defect frequencies for the CWRU drive-end bearing, as multiples of shaft frequency (RPM/60): inner race 5.4152, outer race 3.5848, ball spin 4.7135, cage 0.39828. Verify against the repo's own constants and use those if they exist.

## 3. Design system (looks matter)

- Dark, calm, "operations console" look. Palette: background #0B1220, panels #111A2E, borders #22304A, text #E5ECF6, muted text #8FA3BF, primary cyan #22D3EE, known state green #10B981, new state violet #A78BFA, anomaly red #EF4444, warning amber #F59E0B. Use these state colors everywhere, consistently.
- `.streamlit/config.toml` with a matching dark theme. A small CSS block (via `st.markdown(..., unsafe_allow_html=True)`) for KPI cards, rounded panels, status badges and a hero header. Optional web font with a safe system-font fallback.
- One Plotly template registered once (transparent background, grid colors, font, colorway from the palette), used by every chart. Colour-blind-safe pairings, labelled axes with units (Hz, g, windows), meaningful hover text, no chart junk.
- Layout: wide mode, sidebar navigation, consistent page header (title, one-line plain-English explanation of what the page shows), responsive columns, no wall-of-text. Friendly empty and error states: if a file is missing, show a clear message, not a traceback.
- A footer on every page: project name, GitHub repo link, dataset credits, "Built under the Superpowers workflow".

## 4. Pages and charts

Use `st.navigation` and `st.Page` if available in the installed version, otherwise tabs. Order:

1. **Overview**: hero header and a plain-English pitch (a machine changing load is not a fault; RegimeGuard checks the operating state first). KPI cards computed from `metrics.csv` (for example false alarms on load change for z-score only versus the routed regime-aware method, best F1 per dataset, always-alarm baseline for context). A pipeline diagram (`st.graphviz_chart` or a Plotly flow) of the four layers: signal, strategy, decision, action.
2. **Live Analysis** (the centrepiece): pick a recording from the bundled samples; the real strategist rule chooses z-score or FFT and shows why; sliders for window size, threshold and method override (auto / z-score / FFT). Charts: waveform with anomalous windows shaded; amplitude spectrum with the fault-frequency markers and harmonics for inner race, outer race, ball and cage; **envelope spectrum** (Hilbert) with the same markers; **spectrogram heatmap** (scipy) showing time versus frequency; anomaly score timeline with the threshold line and a verdict strip (known, new, anomaly in the state colors). A "scan" slider or a replay button moves a cursor through the windows and updates a small panel with that window's features. A metric row: windows, % anomalous, regime verdict, method used, compute time.
3. **Regime Explorer**: a 2D scatter (PCA of the window fingerprint features) and a toggle for 3D (`scatter3d`) of all windows from all samples, coloured by recording or by verdict, with learned regime centres and the distance threshold drawn as a circle or sphere. Selecting a recording highlights its windows. A short explanation of why a new load is a new state, not an anomaly.
4. **Benchmark**: from `metrics.csv`: grouped bars per method and dataset; a radar chart comparing methods on precision, recall, F1 and 1 minus false-alarm rate; a highlighted bar chart of false alarms on load changes; per-fault-type recall if present; an ROC-AUC view if present; a sortable table (`st.dataframe` with column config and formatting). An interactive **threshold what-if** on the bundled labelled samples: the slider moves the threshold and updates a confusion matrix heatmap, precision, recall, false-alarm rate, and a precision-recall curve with the current point marked. Plainly show the limits (ball faults, SKAB about 1 Hz) from `docs/DECISIONS.md` and `README.md`.
5. **Incidents and Actions**: from the sample run's tickets: a Sankey (windows or incidents to state to action), a treemap or sunburst by severity and action, an incident timeline (Gantt style, `px.timeline`) if start and end columns exist, and a filterable table with a download button for CSV.
6. **Audit Trail**: browse the numbered agent markdown files of the sample run in a selectbox and render them; a table of which agent ran, whether it used the LLM or the fallback, and how many windows it touched; explain that every agent step is saved for inspection.
7. **Try Your Own Data**: upload a CSV (limit about 5 MB) with a numeric column, enter the sampling rate, run the same strategist rule and detector, and show the same charts with a download button for results. Validate input, show clear errors, never crash.
8. **Business Case**: render `docs/BUSINESS_CASE.md`, plus a small ROI calculator whose every default is labelled "illustrative input, change it" (hourly downtime cost, hours of unplanned downtime per year, share avoided, monthly tool cost). Never present these as measured results.
9. **About**: architecture summary, datasets and licences, limitations, links (GitHub, docs), and the Superpowers evidence trail (list `docs/superpowers-trail/`).

## 5. Build in tiers; push after each

- **Tier 1 (must ship):** theme, shared helpers and Plotly template, sample extraction, pages 1, 2 and 4, footer. App runs locally and passes the smoke test below. Commit and push.
- **Tier 2:** pages 3, 5, 6 and the threshold what-if. Commit and push.
- **Tier 3:** pages 7, 8, 9, the replay button, 3D toggle, polish. Commit and push.

## 6. Quality bar and verification

- Unit tests (pytest) for the helper functions (window metrics, threshold what-if, loaders, ticket column detection) using tiny synthetic arrays.
- Headless smoke test with `streamlit.testing.v1.AppTest` that opens every page and asserts no exception. Run it before each push.
- Verify in a fresh venv that contains only `dashboard/requirements.txt` that `streamlit run dashboard/app.py` starts and every page renders.
- Plain, commented code that a student can explain: short functions, docstrings, no clever one-liners. Put shared code in `dashboard/lib/` and keep `app.py` small.
- Add a README.md section: how to run locally, how to deploy on Streamlit Community Cloud (repo, branch main, main file path `dashboard/app.py`), and the page list.
- When finished, print: the page list, the tier reached, test results, and the local run command. Do not claim anything you did not run.
