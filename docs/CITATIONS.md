# Dataset Citations and Licenses

RegimeGuard does **not** redistribute any third-party dataset files in git (`data/` is gitignored). Users download datasets directly via `scripts/download_cwru.py` and `scripts/download_skab.py`.

## 1. Case Western Reserve University (CWRU) Bearing Data Center

- **Source:** Case Western Reserve University Bearing Data Center (<https://engineering.case.edu/bearingdatacenter>)
- **Description:** 12 kHz drive-end and fan-end accelerometer vibration recordings from an electric motor test rig (normal baselines at 0–3 hp motor loads, and seeded inner-race, ball, and outer-race bearing faults).
- **Bearing Geometry Used (SKF 6205-2RS JEM Drive-End):**
  - Inner race defect frequency multiple: `5.4152 x shaft_freq`
  - Outer race defect frequency multiple: `3.5848 x shaft_freq`
  - Ball spin defect frequency multiple: `4.7135 x shaft_freq`
  - Cage defect frequency multiple: `0.39828 x shaft_freq`
- **Terms:** Provided by CWRU for academic and research use subject to Case Western Reserve University Bearing Data Center attribution terms.

## 2. Skoltech Anomaly Benchmark (SKAB)

- **Citation:** Katser, I. D., & Kozitsin, V. O. (2020). *Skoltech Anomaly Benchmark (SKAB)*. Kaggle / GitHub (<https://github.com/waico/SKAB>).
- **Description:** 34 time-series CSV files (~1 Hz sampling) collected from an experimental water-circulation testbed with 8 sensors (`Accelerometer1RMS`, `Accelerometer2RMS`, `Current`, `Pressure`, `Temperature`, `Thermocouple`, `Voltage`, `Volume Flow RateRMS`) and labeled `anomaly` and `changepoint` columns.
- **License:** **GNU General Public License v3.0 (GPL-3.0)** — note that SKAB's data and benchmark scripts are licensed under GPL-3.0, while RegimeGuard's own source code is licensed under MIT.
