"""Bloque D: mute suave con taper sobre el gather.

Tres componentes, todos opcionales y configurables:
  - pre-trigger: mata lo anterior a t=0 (no puede haber senal antes del golpe)
  - late-time: mata la cola tardia (reverberacion, ruido ambiente)
  - por velocidad: conserva la ventana t ~ x/c entre cmin y cmax

Todos los bordes son coseno alzado. Un mute duro genera bordes espectrales que
aparecen despues como franjas en la imagen de dispersion, que es justo lo que
se quiere evitar.

Regla: el mute por velocidad se define con cmin/cmax generosos respecto de la
rama esperada, para no recortar energia Rayleigh valida.
"""
from __future__ import annotations

import numpy as np


def _taper(n: int) -> np.ndarray:
    if n <= 0:
        return np.ones(0)
    return 0.5 * (1 - np.cos(np.pi * np.arange(1, n + 1) / (n + 1)))


def _ramp_mask(t: np.ndarray, t_on: float, t_off: float, taper_s: float) -> np.ndarray:
    """Mascara 0->1->0 con bordes coseno alzado entre t_on y t_off."""
    m = np.zeros_like(t)
    inside = (t >= t_on) & (t <= t_off)
    m[inside] = 1.0
    if taper_s > 0:
        dt = float(np.median(np.diff(t)))
        k = max(1, int(round(taper_s / dt)))
        ramp = _taper(k)
        i0 = np.searchsorted(t, t_on)
        a0, b0 = max(0, i0 - k), i0
        if b0 > a0:
            m[a0:b0] = np.maximum(m[a0:b0], ramp[-(b0 - a0):])
        i1 = np.searchsorted(t, t_off)
        a1, b1 = i1, min(t.size, i1 + k)
        if b1 > a1:
            m[a1:b1] = np.maximum(m[a1:b1], ramp[::-1][:b1 - a1])
    return np.clip(m, 0.0, 1.0)


def build_mask(tgrid: np.ndarray, offsets: np.ndarray, *,
               pre_trigger: bool = True, pre_taper_s: float = 0.02,
               late_t: float | None = None, late_taper_s: float = 0.15,
               c_min: float | None = None, c_max: float | None = None,
               vel_taper_s: float = 0.08,
               t_extra_s: float = 0.10) -> np.ndarray:
    """Mascara (n_offsets, n_tiempo) en [0, 1].

    El mute por velocidad conserva x/c_max - extra <= t <= x/c_min + extra:
    c_max define la llegada mas temprana y c_min la mas tardia.
    """
    n_o, n_t = offsets.size, tgrid.size
    mask = np.ones((n_o, n_t))
    for i, x in enumerate(offsets):
        t_on, t_off = tgrid[0], tgrid[-1]
        if pre_trigger:
            t_on = max(t_on, 0.0)
        if c_max is not None:
            t_on = max(t_on, x / float(c_max) - t_extra_s)
        if c_min is not None:
            t_off = min(t_off, x / float(c_min) + t_extra_s)
        if late_t is not None:
            t_off = min(t_off, float(late_t))
        if t_off <= t_on:
            t_off = t_on + 5 * float(np.median(np.diff(tgrid)))
        taper = max(pre_taper_s if pre_trigger else 0.0,
                    vel_taper_s if (c_min or c_max) else 0.0,
                    late_taper_s if late_t is not None else 0.0)
        mask[i] = _ramp_mask(tgrid, t_on, t_off, taper)
    return mask


def apply_mask(gather: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """gather (n_offsets, n_tiempo) * mascara, preservando NaN."""
    out = gather * mask
    out[~np.isfinite(gather)] = np.nan
    return out


PRESETS = {
    "off": {},
    "pre": dict(pre_trigger=True),
    "pre_late": dict(pre_trigger=True, late_t=2.0),
    # ventana de velocidad amplia: la rama esperada esta en 60-140 m/s, asi que
    # 35-400 m/s deja margen de sobra y no recorta Rayleigh valida
    "vel": dict(pre_trigger=True, c_min=35.0, c_max=400.0),
    "vel_estrecho": dict(pre_trigger=True, c_min=50.0, c_max=250.0),
}
