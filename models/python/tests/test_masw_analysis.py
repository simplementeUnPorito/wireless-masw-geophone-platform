"""Regresiones numéricas para los algoritmos MASW offline.

Las señales sintéticas usan seeds fijas y criterios cuantitativos. No se
comparan figuras ni se ajustan expectativas a la implementación.
"""

from __future__ import annotations

import sys
import unittest
import importlib.util
from pathlib import Path

import numpy as np


REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from masw_analysis import phase_shift_image, two_receiver_dispersion  # noqa: E402


INTERFACE_MODULE_PATH = (
    Path(__file__).resolve().parents[3]
    / "interfaces"
    / "python"
    / "geophone_scope"
    / "masw_dispersion.py"
)


def _load_interface_dispersion_module():
    spec = importlib.util.spec_from_file_location("audited_masw_dispersion", INTERFACE_MODULE_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"No se pudo cargar {INTERFACE_MODULE_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TwoReceiverCoherenceTests(unittest.TestCase):
    def test_independent_noise_does_not_report_unit_coherence(self) -> None:
        """Dos procesos independientes no pueden ser coherentes en toda banda.

        Una normalización bin-a-bin de una única FFT devuelve algebraicamente
        uno y falla este test. Una estimación estadística segmentada debe dar
        coherencia baja salvo fluctuaciones aisladas.
        """

        rng = np.random.default_rng(20260902)
        fs = 1024.0
        n = 16_384
        x = rng.normal(size=n)
        y = rng.normal(size=n)

        freqs, _velocity, coherence = two_receiver_dispersion(
            x,
            y,
            x1=0.0,
            x2=2.0,
            fs=fs,
            fmin=20.0,
            fmax=300.0,
            smooth_hz=4.0,
        )

        band = (freqs >= 30.0) & (freqs <= 280.0)
        self.assertGreater(int(band.sum()), 20)
        self.assertLess(float(np.median(coherence[band])), 0.20)
        self.assertLess(float(np.quantile(coherence[band], 0.95)), 0.50)


class TwoReceiverPhaseTests(unittest.TestCase):
    @staticmethod
    def _travelling_wave(
        frequency_hz: float,
        velocity_ms: float,
        offset_m: float,
        fs: float,
        n: int,
        snr_db: float,
        seed: int,
    ) -> np.ndarray:
        """cos(2πf(t-x/c)): onda que se propaga hacia offsets crecientes."""

        t = np.arange(n, dtype=np.float64) / fs
        clean = np.cos(2.0 * np.pi * frequency_hz * (t - offset_m / velocity_ms))
        rng = np.random.default_rng(seed)
        noise_rms = (1.0 / np.sqrt(2.0)) / (10.0 ** (snr_db / 20.0))
        return clean + rng.normal(scale=noise_rms, size=n)

    def test_positive_direction_recovers_known_unaliased_velocity(self) -> None:
        """El signo debe salir de la convención de Fourier, no de abs(fase)."""

        fs = 2048.0
        n = 16_384
        cases = (
            # f [Hz], c [m/s], dx [m], SNR [dB]
            (24.0, 180.0, 1.0, 30.0),
            (40.0, 320.0, 2.0, 15.0),
            (72.0, 720.0, 2.0, 8.0),
            (96.0, 600.0, 1.0, 12.0),
        )
        for index, (frequency, velocity, dx, snr_db) in enumerate(cases):
            with self.subTest(frequency=frequency, velocity=velocity, dx=dx, snr_db=snr_db):
                phase_advance = 2.0 * np.pi * frequency * dx / velocity
                self.assertLess(phase_advance, np.pi)  # región no ambigua
                x1 = self._travelling_wave(frequency, velocity, 0.0, fs, n, snr_db, 100 + index)
                x2 = self._travelling_wave(frequency, velocity, dx, fs, n, snr_db, 200 + index)
                freqs, c_est, coherence = two_receiver_dispersion(
                    x1,
                    x2,
                    x1=0.0,
                    x2=dx,
                    fs=fs,
                    fmin=frequency - 1.0,
                    fmax=frequency + 1.0,
                    smooth_hz=2.0,
                )
                peak = int(np.argmin(np.abs(freqs - frequency)))
                self.assertGreater(float(coherence[peak]), 0.80)
                self.assertTrue(np.isfinite(c_est[peak]))
                self.assertLess(abs(float(c_est[peak]) - velocity) / velocity, 0.05)

    def test_two_receivers_cannot_resolve_phase_cycle_ambiguity(self) -> None:
        """Velocidades separadas por un ciclo espacial dan la misma fase."""

        fs = 2048.0
        n = 16_384
        frequency = 50.0
        dx = 2.0
        # f*dx/c = 0.25 y 1.25 ciclos: ambas fases envuelven a -pi/2.
        unaliased_velocity = 400.0
        aliased_velocity = 80.0
        estimates = []
        for velocity in (unaliased_velocity, aliased_velocity):
            x1 = self._travelling_wave(frequency, velocity, 0.0, fs, n, 120.0, 301)
            x2 = self._travelling_wave(frequency, velocity, dx, fs, n, 120.0, 302)
            freqs, c_est, coherence = two_receiver_dispersion(
                x1, x2, 0.0, dx, fs,
                fmin=frequency - 1.0,
                fmax=frequency + 1.0,
                smooth_hz=2.0,
            )
            peak = int(np.argmin(np.abs(freqs - frequency)))
            self.assertGreater(float(coherence[peak]), 0.99)
            estimates.append(float(c_est[peak]))

        self.assertAlmostEqual(estimates[0], unaliased_velocity, delta=1.0)
        self.assertAlmostEqual(estimates[1], unaliased_velocity, delta=1.0)
        self.assertGreater(abs(estimates[1] - aliased_velocity), 100.0)


class PhaseShiftImageTests(unittest.TestCase):
    @staticmethod
    def _maswavespy_reference(
        traces_time_channel: np.ndarray,
        offsets: np.ndarray,
        fs: float,
        c_vec: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray]:
        """Ecuación de `maswavespy.wavefield.dispersion_imaging`.

        MASWavesPy usa P=exp(-i*angle(U)) y compensación exp(-i*omega*x/c).
        Se conserva literalmente esa convención para comparar el port NumPy.
        """

        u = np.asarray(traces_time_channel, dtype=np.float64)
        spectrum = np.fft.fft(u, axis=0)
        freqs = np.fft.fftfreq(u.shape[0], d=1.0 / fs)
        phase_spectrum = np.exp(-1j * np.angle(spectrum))
        image = np.empty((freqs.size, c_vec.size), dtype=np.float64)
        for row, frequency in enumerate(freqs):
            compensation = np.exp(
                -1j
                * 2.0
                * np.pi
                * frequency
                * offsets[np.newaxis, :]
                / c_vec[:, np.newaxis]
            )
            image[row, :] = np.abs(compensation @ phase_spectrum[row, :]) / offsets.size
        return freqs, image

    def test_known_multichannel_wave_ridge_matches_active_and_reference_backends(self) -> None:
        fs = 1024.0
        n = 4096
        velocity = 300.0
        offsets = np.arange(1.0, 9.0, dtype=np.float64)
        frequencies = np.array([24.0, 40.0, 56.0, 72.0])
        c_vec = np.arange(120.0, 501.0, 5.0)
        t = np.arange(n, dtype=np.float64) / fs
        traces = np.stack(
            [
                sum(
                    np.cos(2.0 * np.pi * f * (t - x / velocity))
                    for f in frequencies
                )
                for x in offsets
            ]
        )
        rng = np.random.default_rng(20260903)
        traces += rng.normal(scale=0.08, size=traces.shape)

        legacy_f, legacy_image = phase_shift_image(
            traces, offsets, fs, c_vec, fmin=20.0, fmax=80.0
        )

        active = _load_interface_dispersion_module()
        active_f, active_c, active_image = active.phase_shift_dispersion_image(
            traces.T,
            offsets,
            fs,
            c_min=float(c_vec[0]),
            c_max=float(c_vec[-1]),
            c_step=5.0,
            f_min=20.0,
            f_max=80.0,
        )
        reference_f, reference_image = self._maswavespy_reference(
            traces.T, offsets, fs, c_vec
        )

        for frequency in frequencies:
            legacy_row = int(np.argmin(np.abs(legacy_f - frequency)))
            active_row = int(np.argmin(np.abs(active_f - frequency)))
            reference_row = int(np.argmin(np.abs(reference_f - frequency)))
            legacy_peak = float(c_vec[np.argmax(legacy_image[legacy_row])])
            active_peak = float(active_c[np.argmax(active_image[active_row])])
            reference_peak = float(c_vec[np.argmax(reference_image[reference_row])])
            with self.subTest(frequency=frequency):
                self.assertAlmostEqual(active_peak, velocity, delta=5.0)
                self.assertAlmostEqual(reference_peak, velocity, delta=5.0)
                self.assertAlmostEqual(legacy_peak, velocity, delta=5.0)


if __name__ == "__main__":
    unittest.main()
