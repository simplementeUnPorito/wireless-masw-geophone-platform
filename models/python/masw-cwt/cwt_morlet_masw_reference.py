"""Reference implementation: CWT-Morlet slant-stack dispersion imaging for MASW.

Designed as an ADDITIVE experimental method for the Tesis pipeline.
It does not replace or modify the existing FFT/Park implementation.

Input convention intentionally matches geophone_scope.masw_dispersion:
    u.shape == (n_time, n_channels)
    offsets_m.shape == (n_channels,)

Core idea
---------
For each target frequency f:
  1. Compute a complex Morlet CWT coefficient W_j(t, f) for every receiver j.
  2. For every candidate phase velocity c, compensate the propagation delay by
     sampling each receiver at t + (x_j - x_ref)/c.
  3. Normalize the shifted complex coefficients to phase-only values and compute
     their spatial coherence.
  4. Score only the most energetic time samples, so late noise/reverberation does
     not dominate the dispersion image.

For a narrowband travelling packet, the correct c aligns both the wavelet packet
and its complex phase, producing a ridge in the f-c image.
"""
from __future__ import annotations

import numpy as np
from scipy.signal import fftconvolve

_EPS = np.finfo(np.float64).eps


def _complex_morlet_kernel(
    fs: float,
    f_hz: float,
    *,
    n_cycles: float = 6.0,
    n_sigma: float = 4.0,
) -> tuple[np.ndarray, int]:
    """Return a zero-mean, unit-energy complex Morlet kernel.

    n_cycles controls the time/frequency trade-off. With the convention below,
    sigma_t = n_cycles / (2*pi*f).

    Higher n_cycles -> better frequency resolution, worse time resolution.
    Lower n_cycles  -> better time resolution, worse frequency resolution.
    """
    if fs <= 0 or f_hz <= 0:
        raise ValueError("fs and f_hz must be > 0")
    if n_cycles <= 0 or n_sigma <= 0:
        raise ValueError("n_cycles and n_sigma must be > 0")

    sigma_t = n_cycles / (2.0 * np.pi * f_hz)
    half_width = max(2, int(np.ceil(n_sigma * sigma_t * fs)))
    t = np.arange(-half_width, half_width + 1, dtype=np.float64) / fs

    carrier = np.exp(1j * 2.0 * np.pi * f_hz * t)
    envelope = np.exp(-0.5 * (t / sigma_t) ** 2)
    psi = carrier * envelope

    # Enforce the wavelet admissibility intuition numerically: no DC component.
    psi = psi - np.mean(psi)

    # Unit-energy normalization makes amplitudes more comparable across f.
    norm = np.sqrt(np.sum(np.abs(psi) ** 2))
    psi = psi / max(norm, _EPS)
    return psi.astype(np.complex128, copy=False), half_width


def _morlet_coefficients_one_frequency(
    u: np.ndarray,
    fs: float,
    f_hz: float,
    *,
    n_cycles: float,
    n_sigma: float,
) -> tuple[np.ndarray, int]:
    """CWT coefficients at one frequency for all channels.

    Returns W with shape (n_time, n_channels).
    """
    psi, edge = _complex_morlet_kernel(
        fs,
        f_hz,
        n_cycles=n_cycles,
        n_sigma=n_sigma,
    )
    kernel = np.conj(psi[::-1])
    W = np.column_stack(
        [fftconvolve(u[:, j], kernel, mode="same") for j in range(u.shape[1])]
    )
    return W, edge


def cwt_morlet_dispersion_image(
    u: np.ndarray,
    offsets_m: np.ndarray,
    fs: float,
    c_min: float,
    c_max: float,
    c_step: float,
    *,
    f_min: float = 8.0,
    f_max: float | None = 80.0,
    f_step: float = 1.0,
    n_cycles: float = 6.0,
    n_sigma: float = 4.0,
    top_energy_fraction: float = 0.15,
    amplitude_percentile: float = 95.0,
    common_time_s: np.ndarray | None = None,
    time_gate_s: tuple[float, float] | None = None,
    normalization: str = "frequency_max",
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Build an f-c dispersion image using a complex-Morlet CWT slant stack.

    Parameters
    ----------
    u : ndarray, shape (n_time, n_channels)
        Synchronous synthetic/multichannel gather AFTER the existing hammer
        alignment/stacking stage. Do not feed unaligned moved-sensor shots here.
    offsets_m : ndarray, shape (n_channels,)
        Source-to-receiver offsets [m]. Arbitrary spacing is accepted.
    fs : float
        Sample rate [Hz].
    c_min, c_max, c_step : float
        Candidate phase-velocity grid [m/s].
    f_min, f_max, f_step : float
        CWT frequency grid [Hz]. f_min must be > 0.
    n_cycles : float
        Morlet time/frequency concentration. Start with 6.0.
    n_sigma : float
        Kernel half support in Gaussian sigmas. Start with 4.0.
    top_energy_fraction : float
        Fraction of the most energetic aligned time samples used to score each
        (f, c). 0.15 means top 15 %. This is the implicit wavelet time gate used
        in the Canchita prototype.
    amplitude_percentile : float
        Per-receiver, per-frequency amplitude scale (95th percentile by default)
        used before spatial weighting. Prevents near receivers from dominating.
    common_time_s : optional ndarray, shape (n_time,)
        Time axis relative to the impact/alignment reference. Pass the time axis
        returned by the existing waterfall/gather builder when available.
    time_gate_s : optional (t0, t1)
        Additional user/QC gate applied to the REFERENCE receiver time before
        the candidate x/c shifts. Leave None for the prototype behavior.
    normalization : {"frequency_max", "none"}
        Row-normalize the image for display/picking, analogous to the current
        FFT route.

    Returns
    -------
    f : ndarray (n_freq,)
    c : ndarray (n_c,)
    A : ndarray (n_freq, n_c)
        Coherence-like wavelet slant-stack score.
    """
    data = np.asarray(u, dtype=np.float64)
    if data.ndim != 2:
        raise ValueError("u must be 2D with shape (n_time, n_channels)")
    n_time, n_channels = data.shape
    if n_time < 16 or n_channels < 2:
        raise ValueError("CWT-MASW requires >=16 samples and >=2 channels")

    offsets = np.asarray(offsets_m, dtype=np.float64).reshape(-1)
    if offsets.size != n_channels:
        raise ValueError("offsets_m must contain one value per channel")
    if not np.all(np.isfinite(data)):
        raise ValueError(
            "u contains NaN/Inf; call the existing common_finite_window first"
        )
    if not np.all(np.isfinite(offsets)):
        raise ValueError("offsets_m contains NaN/Inf")
    if fs <= 0 or c_min <= 0 or c_max <= c_min or c_step <= 0:
        raise ValueError("invalid fs or velocity grid")
    if f_min <= 0 or f_step <= 0:
        raise ValueError("CWT requires f_min > 0 and f_step > 0")
    if not (0.0 < top_energy_fraction <= 1.0):
        raise ValueError("top_energy_fraction must be in (0, 1]")
    if not (0.0 < amplitude_percentile <= 100.0):
        raise ValueError("amplitude_percentile must be in (0, 100]")

    # Preserve offset/trace correspondence but sort for a stable reference x_ref.
    order = np.argsort(offsets)
    offsets = offsets[order]
    data = data[:, order]

    # CWT is zero-mean by construction, but centering reduces finite-record edge
    # contamination and is isolated to this experimental route.
    data = data - np.mean(data, axis=0, keepdims=True)

    if common_time_s is None:
        time_s = np.arange(n_time, dtype=np.float64) / fs
    else:
        time_s = np.asarray(common_time_s, dtype=np.float64).reshape(-1)
        if time_s.size != n_time:
            raise ValueError("common_time_s length must match u.shape[0]")
        if np.any(np.diff(time_s) <= 0):
            raise ValueError("common_time_s must be strictly increasing")

    nyquist = fs / 2.0
    f_hi = nyquist if f_max is None else min(float(f_max), nyquist)
    if f_hi < f_min:
        raise ValueError("empty frequency range")

    f = np.arange(f_min, f_hi + 0.5 * f_step, f_step, dtype=np.float64)
    c = np.arange(c_min, c_max + 0.5 * c_step, c_step, dtype=np.float64)
    if f.size == 0 or c.size == 0:
        raise ValueError("empty frequency or velocity grid")

    x_rel = offsets - offsets[0]
    channel_idx = np.arange(n_channels, dtype=np.int64)[None, :]
    image = np.zeros((f.size, c.size), dtype=np.float64)

    for fi, f_hz in enumerate(f):
        W, edge = _morlet_coefficients_one_frequency(
            data,
            fs,
            f_hz,
            n_cycles=n_cycles,
            n_sigma=n_sigma,
        )

        # If the wavelet support is too long for this record, mark the row empty.
        if 2 * edge + 4 >= n_time:
            continue

        amp = np.abs(W)
        interior = amp[edge : n_time - edge, :]
        scale = np.percentile(interior, amplitude_percentile, axis=0)
        scale = np.maximum(scale, _EPS)
        amp_norm = np.clip(amp / scale[None, :], 0.0, 1.0)

        for ci, vel in enumerate(c):
            # Wavelet-domain slant stack:
            # W_j(t + (x_j-x_ref)/c, f)
            shift_samples = x_rel * fs / vel
            max_shift = float(np.max(shift_samples))

            first = edge
            # +1 interpolation sample must remain before the right COI edge.
            last = int(np.floor((n_time - edge - 2) - max_shift))
            if last <= first + 3:
                continue

            base = np.arange(first, last + 1, dtype=np.int64)
            if time_gate_s is not None:
                t0, t1 = map(float, time_gate_s)
                if t1 <= t0:
                    raise ValueError("time_gate_s must satisfy t1 > t0")
                gate = (time_s[base] >= t0) & (time_s[base] <= t1)
                base = base[gate]
                if base.size < 5:
                    continue

            # Fractional-delay linear interpolation, vectorized over time/channels.
            pos = base[:, None].astype(np.float64) + shift_samples[None, :]
            i0 = np.floor(pos).astype(np.int64)
            frac = pos - i0

            vals = (
                W[i0, channel_idx] * (1.0 - frac)
                + W[i0 + 1, channel_idx] * frac
            )
            weights = (
                amp_norm[i0, channel_idx] * (1.0 - frac)
                + amp_norm[i0 + 1, channel_idx] * frac
            )

            unit = vals / np.maximum(np.abs(vals), _EPS)
            activity = np.sum(weights, axis=1)
            coherence_t = np.abs(np.sum(unit * weights, axis=1)) / np.maximum(
                activity, _EPS
            )

            good = np.isfinite(coherence_t) & np.isfinite(activity) & (activity > 0)
            if np.count_nonzero(good) < 5:
                continue
            coherence_t = coherence_t[good]
            activity = activity[good]

            # Explicitly exploit the time localization of CWT: only the strongest
            # part of the aligned wave packet participates in the final score.
            k = max(5, int(np.ceil(top_energy_fraction * activity.size)))
            k = min(k, activity.size)
            if k < activity.size:
                top = np.argpartition(activity, -k)[-k:]
            else:
                top = np.arange(activity.size)

            w_top = activity[top]
            image[fi, ci] = np.sum(coherence_t[top] * w_top) / max(
                np.sum(w_top), _EPS
            )

    if normalization == "frequency_max":
        row_max = np.max(image, axis=1, keepdims=True)
        image = np.divide(
            image,
            row_max,
            out=np.zeros_like(image),
            where=row_max > _EPS,
        )
    elif normalization not in ("none", None):
        raise ValueError("normalization must be 'frequency_max' or 'none'")

    return f, c, image


__all__ = ["cwt_morlet_dispersion_image"]
