# `fft_features.py` — Line-by-Line Oral Defense Guide

This document quotes every line of executable logic in [fft_features.py](file:///C:/Users/Parv/regimeguard/src/regimeguard/signal/fft_features.py) and explains it in plain English.

---

## Default Frequency Bands (Lines 33–37)

```python
DEFAULT_FFT_BANDS: dict[str, tuple[float, float]] = {
    "low": (0.0, 200.0),
    "mid": (200.0, 1500.0),
    "high": (1500.0, 6000.0),
}
```
- **Plain English:** Defines three standard vibration frequency regions for 12 kHz data (where the maximum measurable frequency, Nyquist, is 6000 Hz). `low` (0–200 Hz) captures shaft speed, imbalance, and misalignment; `mid` (200–1500 Hz) captures lower harmonics and gear/bearing chatter; `high` (1500–6000 Hz) captures structural resonances excited by bearing impacts.

---

## Helper: `_compute_spectrum` (Lines 40–61)

```python
def _compute_spectrum(
    samples: np.ndarray,
    sampling_rate_hz: float,
) -> tuple[np.ndarray, np.ndarray]:
```
- **Plain English:** Takes a 1D array of cleaned vibration samples and the sampling rate in Hz, and returns two 1D arrays: the frequency axis (`freqs`) and the calibrated single-sided amplitude at each frequency (`amplitudes`).

```python
    centered = samples - np.mean(samples)
```
- **Plain English:** Subtracts the average (DC offset) from the signal. Without this, a sensor whose resting baseline is `+2.5 V` instead of `0 V` would show an enormous fake spike at `0 Hz` that drowns out real vibration peaks.

```python
    hann_window = np.hanning(len(centered))
    windowed = centered * hann_window
```
- **Plain English:** Multiplies the window by a smooth bell-shaped Hann curve that starts at 0, rises to 1 in the middle, and returns to 0 at the end. Real machine signals rarely complete an exact whole number of cycles inside a fixed 2048-sample slice; abruptly chopping the ends causes energy to smear ("spectral leakage") across neighbor bins. Tapering the edges to zero suppresses that smearing.

```python
    complex_spectrum = rfft(windowed)
    freqs = rfftfreq(len(centered), d=1.0 / sampling_rate_hz)
```
- **Plain English:** `rfft` (real-input Fast Fourier Transform) converts the time-domain samples into complex frequency amplitudes. Because our sensor values are real numbers (not complex), negative frequencies are exact mirror images of positive frequencies, so `rfft` skips the negative half and saves half the work. `rfftfreq` computes the exact frequency in Hz for each FFT bin using the time between samples (`d = 1 / sampling_rate_hz`).

```python
    coherent_gain = float(np.sum(hann_window)) / 2.0
    amplitudes = np.abs(complex_spectrum) / max(coherent_gain, 1e-12)
```
- **Plain English:** `np.abs(...)` takes the magnitude of each complex bin (combining sine and cosine phase into one strength number). Multiplying by a Hann window shrank the signal's average height, and dropping negative frequencies put half the sine amplitude on the positive side — dividing by `sum(hann_window) / 2` rescales the spectrum so a pure `1.0` amplitude sine wave shows up as `~1.0` in the spectrum. `max(..., 1e-12)` prevents division by zero on a length-1 edge case.

```python
    amplitudes[0] = amplitudes[0] * 0.5
    return freqs, amplitudes
```
- **Plain English:** Unlike positive frequencies (which split energy between `+f` and `-f`), the `0 Hz` (DC) bin has no negative twin, so dividing by `sum(hann_window) / 2` doubled it; multiplying bin `0` by `0.5` keeps `0 Hz` accurately scaled.

---

## Main Function: `compute_fft_features` (Lines 64–113)

```python
def compute_fft_features(
    signal_1d: np.ndarray,
    sampling_rate_hz: float,
    top_k: int = 5,
    bands: dict[str, tuple[float, float]] | None = None,
) -> dict[str, Any]:
```
- **Plain English:** Public entry point taking a 1D signal window, sampling rate in Hz, `top_k` peak count, and optional frequency band boundaries.

```python
    samples = np.asarray(signal_1d, dtype=np.float64).reshape(-1)
    if len(samples) == 0:
        raise ValueError("Cannot compute FFT on an empty signal")
    if sampling_rate_hz <= 0:
        raise ValueError(f"sampling_rate_hz must be positive, got {sampling_rate_hz}")
```
- **Plain English:** Normalizes any 1D or `(N, 1)` input into a flat 64-bit float vector and fails fast with a clear error if the window is empty or the sampling rate is non-positive.

```python
    rms = float(np.sqrt(np.mean(samples**2)))
    freqs, amplitudes = _compute_spectrum(samples, sampling_rate_hz)
```
- **Plain English:** Computes the Root Mean Square (`RMS`) energy of the raw time-domain signal (overall vibration loudness before window tapering), then calls `_compute_spectrum` to obtain frequencies and amplitudes.

```python
    total_amp = float(np.sum(amplitudes))
    if total_amp <= 1e-12:
        spectral_centroid = 0.0
        dominant_freq = 0.0
    else:
        spectral_centroid = float(np.sum(freqs * amplitudes) / total_amp)
        dominant_freq = float(freqs[int(np.argmax(amplitudes))])
```
- **Plain English:** Sums all spectral amplitudes. If the sensor was completely flat (`total_amp <= 1e-12`), returns `0.0` instead of dividing by zero (`NaN`). Otherwise, `spectral_centroid` computes the amplitude-weighted average frequency ("center of mass" of the spectrum — shifts higher when high-frequency bearing chatter appears), and `dominant_freq` picks the single frequency bin with the tallest amplitude peak.

```python
    sorted_indices = np.argsort(amplitudes)[::-1][:top_k]
    top_peaks = [
        {"freq_hz": float(freqs[idx]), "amplitude": float(amplitudes[idx])}
        for idx in sorted_indices
    ]
```
- **Plain English:** Sorts all bin indices from smallest amplitude to largest (`argsort`), reverses the order (`[::-1]`), takes the top `top_k` bins, and builds a clean list of `{freq_hz, amplitude}` dictionaries for the Diagnostician agent and dashboard.

```python
    active_bands = bands if bands is not None else DEFAULT_FFT_BANDS
    band_energies = {
        name: float(np.sum(amplitudes[(freqs >= low) & (freqs < high)] ** 2))
        for name, (low, high) in active_bands.items()
    }
```
- **Plain English:** For each named frequency band `(low, high)`, selects every frequency bin inside `[low, high)` and sums the squared amplitudes (`power`) in that region. These band energies become compact features for regime fingerprinting and fault diagnosis.

```python
    return {
        "freqs": freqs,
        "amplitudes": amplitudes,
        "top_peaks": top_peaks,
        "band_energies": band_energies,
        "spectral_centroid": spectral_centroid,
        "rms": rms,
        "dominant_freq": dominant_freq,
    }
```
- **Plain English:** Packages the full spectrum arrays (for plotting in the dashboard) together with the compact scalar summaries (for regime fingerprinting, decision scoring, and agent reports).
