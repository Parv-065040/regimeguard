"""Stateful live machine simulator for RegimeGuard streaming demonstrations.

Purpose:
    Generate reproducible, time-stamped multi-sensor streams (vibration,
    temperature, current, RPM) across normal operation, load transitions,
    gradual degradation, sudden faults, persistent anomalies, and optional
    CWRU/SKAB dataset replay.

Inputs:
    `SimulatorConfig` specifying scenario, random seed, anomaly severity,
    sampling rate, window size, and transition/fault window indices.

Outputs:
    Time-stamped `SimulatedWindow` objects and reference `Recording` baselines.

Usage:
    >>> from regimeguard.simulator import MachineSimulator, SimulatorConfig
    >>> sim = MachineSimulator(SimulatorConfig(scenario="sudden_fault", seed=42))
    >>> sim.start()
    >>> win = sim.step_window()
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import threading
from typing import Any, Literal

import numpy as np

from regimeguard.data.loaders import Recording, load_cwru_mat, load_skab_csv
from regimeguard.signal.envelope import CWRU_DEFECT_MULTIPLES

ScenarioType = Literal[
    "healthy",
    "load_transition",
    "gradual_degradation",
    "sudden_fault",
    "persistent_anomaly",
    "cwru_replay",
    "skab_replay",
]
SimulatorState = Literal["idle", "running", "paused", "stopped"]


@dataclass
class SimulatorConfig:
    """Configuration for `MachineSimulator`."""

    scenario: ScenarioType = "sudden_fault"
    seed: int = 42
    anomaly_severity: float = 1.0
    sampling_rate_hz: float = 12000.0
    window_size: int = 2048
    transition_window: int = 4
    fault_window: int = 8
    rpm: float = 1797.0
    data_dir: Path = Path("data")


@dataclass
class SimulatedWindow:
    """One time-stamped window emitted by `MachineSimulator`."""

    window_index: int
    timestamp: str
    recording_id: str
    dataset: str
    sampling_rate_hz: float
    rpm: float
    channel_names: list[str]
    signals: np.ndarray
    telemetry: dict[str, float]
    ground_truth_label: int
    phase_label: str


class MachineSimulator:
    """Thread-safe, reproducible industrial machine telemetry simulator."""

    def __init__(self, config: SimulatorConfig | None = None) -> None:
        self.config = config or SimulatorConfig()
        self._lock = threading.Lock()
        self.state: SimulatorState = "idle"
        self.window_index: int = 0
        self._rng = np.random.default_rng(self.config.seed)
        self._replay_normal: Recording | None = None
        self._replay_fault: Recording | None = None
        self._load_replay_sources()

    def _load_replay_sources(self) -> None:
        """Load CWRU or SKAB recordings when a replay scenario is selected."""
        self._replay_normal = None
        self._replay_fault = None
        if self.config.scenario == "cwru_replay":
            n_path = self.config.data_dir / "cwru" / "normal_0hp.mat"
            f_path = self.config.data_dir / "cwru" / "fault_or007_0hp.mat"
            if n_path.exists() and f_path.exists():
                self._replay_normal = load_cwru_mat(n_path, regime_label="normal_0hp", default_label=0)
                self._replay_fault = load_cwru_mat(f_path, regime_label="fault_or007_0hp", default_label=1)
        elif self.config.scenario == "skab_replay":
            s_path = self.config.data_dir / "skab" / "valve1" / "0.csv"
            if s_path.exists():
                self._replay_normal = load_skab_csv(s_path, regime_label="skab_valve1_0")

    def start(self) -> None:
        """Start or resume the simulator."""
        with self._lock:
            self.state = "running"

    def pause(self) -> None:
        """Pause emission while preserving current window index and RNG state."""
        with self._lock:
            if self.state == "running":
                self.state = "paused"

    def resume(self) -> None:
        """Resume emission from paused state."""
        with self._lock:
            if self.state == "paused":
                self.state = "running"

    def stop(self) -> None:
        """Stop the simulator."""
        with self._lock:
            self.state = "stopped"

    def reset(self, config: SimulatorConfig | None = None) -> None:
        """Reset window counter, RNG seed, and optional new configuration."""
        with self._lock:
            if config is not None:
                self.config = config
            self.state = "idle"
            self.window_index = 0
            self._rng = np.random.default_rng(self.config.seed)
            self._load_replay_sources()

    def get_reference_recordings(self) -> list[Recording]:
        """Return clean normal reference `Recording`(s) matching the active scenario."""
        if self.config.scenario == "cwru_replay" and self._replay_normal is not None:
            return [self._replay_normal]
        if self.config.scenario == "skab_replay" and self._replay_normal is not None:
            rec = self._replay_normal
            fit_end = min(300, len(rec.signals) // 2)
            return [
                Recording(
                    recording_id="skab_initial_normal",
                    dataset="skab",
                    sampling_rate_hz=rec.sampling_rate_hz,
                    channel_names=rec.channel_names,
                    signals=rec.signals[:fit_end],
                    labels=np.zeros(fit_end, dtype=np.int64),
                    regime_label="normal_initial",
                )
            ]

        # Deterministic synthetic normal baseline (0 hp)
        ref_rng = np.random.default_rng(self.config.seed + 10_000)
        n = self.config.window_size * 4
        sig, _, _, _ = self._synth_window_arrays(
            n_samples=n,
            rpm=self.config.rpm,
            amp_scale=1.0,
            fault_strength=0.0,
            temp_offset=0.0,
            current_offset=0.0,
            rng=ref_rng,
        )
        return [
            Recording(
                recording_id="sim_normal_0hp",
                dataset="cwru",
                sampling_rate_hz=self.config.sampling_rate_hz,
                channel_names=["vibration_de_g", "temperature_c", "current_a", "rpm"],
                signals=sig,
                labels=np.zeros(n, dtype=np.int64),
                regime_label="normal_0hp",
                rpm=self.config.rpm,
            )
        ]

    def _synth_window_arrays(
        self,
        n_samples: int,
        rpm: float,
        amp_scale: float,
        fault_strength: float,
        temp_offset: float,
        current_offset: float,
        rng: np.random.Generator,
    ) -> tuple[np.ndarray, float, float, float]:
        """Synthesize realistic vibration + temperature + current + RPM channels."""
        fs = self.config.sampling_rate_hz
        t = np.arange(n_samples, dtype=np.float64) / fs
        shaft_hz = rpm / 60.0

        # Healthy shaft rotation + 2x harmonic + broadband noise
        vib = amp_scale * (
            0.07 * np.sin(2.0 * np.pi * shaft_hz * t)
            + 0.03 * np.sin(2.0 * np.pi * (2.0 * shaft_hz) * t)
            + 0.025 * rng.normal(0.0, 1.0, size=n_samples)
        )

        # Bearing outer-race defect modulation around structural resonance (2.4 kHz)
        if fault_strength > 0.0:
            bpfo = CWRU_DEFECT_MULTIPLES["outer_race"] * shaft_hz
            mod = 0.5 * (1.0 + np.sin(2.0 * np.pi * bpfo * t))
            burst = fault_strength * 0.48 * mod * np.sin(2.0 * np.pi * 2400.0 * t)
            vib = vib + burst

        temp_mean = 48.0 + temp_offset + (6.5 * fault_strength)
        curr_mean = 4.2 + current_offset + (0.9 * fault_strength)
        temp_arr = temp_mean + 0.15 * rng.normal(0.0, 1.0, size=n_samples)
        curr_arr = curr_mean + 0.04 * rng.normal(0.0, 1.0, size=n_samples)
        rpm_arr = rpm + 1.5 * rng.normal(0.0, 1.0, size=n_samples)

        signals = np.column_stack([vib, temp_arr, curr_arr, rpm_arr])
        vib_rms = float(np.sqrt(np.mean(vib**2)))
        return signals, vib_rms, float(np.mean(temp_arr)), float(np.mean(curr_arr))

    def step_window(self) -> SimulatedWindow | None:
        """Advance and return the next `SimulatedWindow`, or `None` if not running."""
        with self._lock:
            if self.state != "running":
                return None

            idx = self.window_index
            self.window_index += 1
            ts = datetime.now(timezone.utc).isoformat()
            sc = self.config.scenario

            if sc == "cwru_replay" and self._replay_normal is not None and self._replay_fault is not None:
                win_sz = self.config.window_size
                in_fault = idx >= self.config.fault_window
                src = self._replay_fault if in_fault else self._replay_normal
                start = (idx * win_sz) % max(1, len(src.signals) - win_sz)
                seg = src.signals[start : start + win_sz]
                return SimulatedWindow(
                    window_index=idx,
                    timestamp=ts,
                    recording_id=f"cwru_replay_{src.recording_id}",
                    dataset="cwru",
                    sampling_rate_hz=src.sampling_rate_hz,
                    rpm=float(src.rpm or 1797.0),
                    channel_names=list(src.channel_names),
                    signals=seg,
                    telemetry={
                        "vibration_rms": float(np.sqrt(np.mean(seg[:, 0] ** 2))),
                        "temperature_c": 49.0 + (7.0 if in_fault else 0.0),
                        "current_a": 4.3 + (1.1 if in_fault else 0.0),
                        "rpm": float(src.rpm or 1797.0),
                    },
                    ground_truth_label=1 if in_fault else 0,
                    phase_label="fault" if in_fault else "healthy",
                )

            if sc == "skab_replay" and self._replay_normal is not None:
                src = self._replay_normal
                win_sz = min(60, len(src.signals))
                fit_end = min(300, len(src.signals) // 2)
                avail = max(1, len(src.signals) - fit_end - win_sz)
                start = fit_end + ((idx * 30) % avail)
                seg = src.signals[start : start + win_sz]
                lbl = int(np.max(src.labels[start : start + win_sz])) if src.labels is not None else 0
                return SimulatedWindow(
                    window_index=idx,
                    timestamp=ts,
                    recording_id="skab_replay_valve1_0",
                    dataset="skab",
                    sampling_rate_hz=1.0,
                    rpm=0.0,
                    channel_names=list(src.channel_names),
                    signals=seg,
                    telemetry={
                        "vibration_rms": float(np.sqrt(np.mean(seg[:, 0] ** 2))),
                        "temperature_c": float(np.mean(seg[:, -1])),
                        "current_a": float(np.mean(seg[:, 1])) if seg.shape[1] > 1 else 0.0,
                        "rpm": 0.0,
                    },
                    ground_truth_label=lbl,
                    phase_label="fault" if lbl == 1 else "healthy",
                )

            # Synthetic physics scenarios
            rpm = self.config.rpm
            amp_scale = 1.0
            fault_strength = 0.0
            temp_off = 0.0
            curr_off = 0.0
            gt = 0
            phase = "healthy"

            if sc == "load_transition" and idx >= self.config.transition_window:
                rpm = self.config.rpm * 0.96
                amp_scale = 1.85
                temp_off = 5.0
                curr_off = 1.6
                phase = "load_shift"
            elif sc == "gradual_degradation" and idx >= self.config.transition_window:
                progress = min(1.0, (idx - self.config.transition_window + 1) / 6.0)
                fault_strength = progress * self.config.anomaly_severity
                gt = 1 if progress >= 0.45 else 0
                phase = "degrading" if gt == 0 else "fault"
            elif sc == "sudden_fault" and idx >= self.config.fault_window:
                fault_strength = self.config.anomaly_severity
                gt = 1
                phase = "fault"
            elif sc == "persistent_anomaly" and idx >= 2:
                fault_strength = self.config.anomaly_severity
                gt = 1
                phase = "fault"

            signals, vib_rms, temp_c, curr_a = self._synth_window_arrays(
                n_samples=self.config.window_size,
                rpm=rpm,
                amp_scale=amp_scale,
                fault_strength=fault_strength,
                temp_offset=temp_off,
                current_offset=curr_off,
                rng=self._rng,
            )
            return SimulatedWindow(
                window_index=idx,
                timestamp=ts,
                recording_id=f"sim_{sc}",
                dataset="cwru",
                sampling_rate_hz=self.config.sampling_rate_hz,
                rpm=rpm,
                channel_names=["vibration_de_g", "temperature_c", "current_a", "rpm"],
                signals=signals,
                telemetry={
                    "vibration_rms": vib_rms,
                    "temperature_c": temp_c,
                    "current_a": curr_a,
                    "rpm": rpm,
                },
                ground_truth_label=gt,
                phase_label=phase,
            )
