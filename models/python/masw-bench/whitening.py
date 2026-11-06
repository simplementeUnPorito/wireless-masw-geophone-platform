"""Blanqueo espectral regularizado para gathers sismicos."""
from __future__ import annotations

import numpy as np
from scipy.ndimage import uniform_filter1d


_EPS = np.finfo(np.float64).eps


PRESETS = {
    "off": {"mode": "off"},
    "water_1pct": {"mode": "water", "eps": 0.01},
    "smooth_2hz": {"mode": "smooth", "eps": 0.01, "smooth_hz": 2.0},
}


def whiten(gather, fs, *, mode="water", eps=0.01, band=(5.0, 60.0),
           smooth_hz=2.0):
    """Blanquea cada traza sin alterar el espectro fuera de ``band``.

    ``water`` divide por la amplitud mas un nivel de agua, ``smooth`` divide
    por una envolvente espectral suavizada y ``rms`` lleva la amplitud RMS de
    la banda a uno. Los NaN se sustituyen solo durante la FFT y se restauran
    en las mismas posiciones al volver al dominio temporal.
    """
    data = np.asarray(gather, dtype=np.float64)
    if data.ndim != 2:
        raise ValueError("gather debe tener forma (n_offsets, n_tiempo)")
    if not np.isfinite(fs) or fs <= 0:
        raise ValueError("fs debe ser positivo")
    if mode not in {"off", "water", "smooth", "rms"}:
        raise ValueError("mode debe ser 'off', 'water', 'smooth' o 'rms'")
    if mode == "off":
        return data.copy()
    if eps < 0:
        raise ValueError("eps no puede ser negativo")

    lo, hi = map(float, band)
    if not (0.0 <= lo <= hi):
        raise ValueError("band debe cumplir 0 <= f_min <= f_max")
    nan_mask = np.isnan(data)
    work = np.nan_to_num(data, nan=0.0, posinf=0.0, neginf=0.0)
    spec = np.fft.rfft(work, axis=1)
    freq = np.fft.rfftfreq(data.shape[1], d=1.0 / float(fs))
    use = (freq >= lo) & (freq <= hi)
    out_spec = spec.copy()

    if np.any(use):
        amp = np.abs(spec)
        band_max = np.max(amp[:, use], axis=1, keepdims=True)
        floor = float(eps) * band_max
        if mode == "water":
            denom = amp[:, use] + floor
        elif mode == "smooth":
            if smooth_hz <= 0:
                raise ValueError("smooth_hz debe ser positivo")
            df = float(fs) / data.shape[1]
            width = max(1, int(round(float(smooth_hz) / df)))
            smooth = uniform_filter1d(amp, size=width, axis=1, mode="nearest")
            denom = smooth[:, use] + floor
        else:
            rms = np.sqrt(np.mean(amp[:, use] ** 2, axis=1, keepdims=True))
            denom = rms
        out_spec[:, use] = np.divide(
            spec[:, use], denom,
            out=np.zeros_like(spec[:, use]), where=denom > _EPS)

    out = np.fft.irfft(out_spec, n=data.shape[1], axis=1).astype(np.float64)
    out[nan_mask] = np.nan
    return out
