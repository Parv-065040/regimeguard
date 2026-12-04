# Superpowers Review Notes

Code review findings and resolutions recorded after each major module and at final whole-branch review.

---

## Task 2 — Signal Processing Layer (`7402ad2b..972abae9`)
- **Reviewer:** Fresh subagent (`Signal Layer Code Reviewer`, read-only)
- **Verdict:** Spec compliant ✅; initially *Needs fixes* due to two Important findings:
  1. `envelope.py`: `_bandpass_filter` guarded `len(samples) < 18`, whereas 4th-order `sosfiltfilt` requires `len(samples) > 27`. **Fixed** with TDD regression test `test_compute_envelope_features_short_signal_and_bad_rate` (`len(samples) <= 27`).
  2. `envelope.py`: missing `sampling_rate_hz <= 0` validation. **Fixed** and covered by regression test.
  3. Minor fixes applied: corrected doctest (`99.6` Hz) in `fft_features.py`, extracted shared `ensure_2d_float` in `windows.py` reused by `zscore.py`, validated `min_std > 0` and empty window in `zscore.py`, and synced `docs/FFT_LINE_BY_LINE.md` line numbers.

