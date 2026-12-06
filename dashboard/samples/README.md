# Bundled Dashboard Samples

These compressed files are short excerpts extracted from the real datasets used in RegimeGuard so the public Streamlit dashboard runs without network downloads:

- **CWRU Bearing Data (`cwru_*.npz`)**: Excerpts from the Case Western Reserve University (CWRU) Bearing Data Center 12 kHz drive-end vibration recordings (`normal_0hp`, `normal_1hp`, `normal_2hp`, `normal_3hp`, `fault_ir007_0hp`, `fault_b007_0hp`, `fault_or007_0hp`), including shaft RPM and labels. Each excerpt contains ~60 windows (122,880 samples at 2,048 samples/window).
- **SKAB (`skab_*.csv.gz`)**: Excerpts from the Skoltech Anomaly Benchmark (SKAB, GPL-3.0) multi-sensor recordings (`valve1/0.csv` and `other/1.csv`), including original sensor columns and ground-truth `anomaly` labels.

## Credits
- Case Western Reserve University Bearing Data Center: https://engineering.case.edu/bearingdatacenter
- Skoltech Anomaly Benchmark (SKAB, GPL-3.0): https://github.com/waico/SKAB
