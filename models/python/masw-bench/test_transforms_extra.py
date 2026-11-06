"""Verificacion sintetica de todos los metodos de transforms_extra."""
from __future__ import annotations

import numpy as np

from transforms_extra import REGISTRY


def _ricker(t, frequency):
    a = np.pi * frequency * t
    return (1.0 - 2.0 * a ** 2) * np.exp(-a ** 2)


def synthetic_gather():
    """Gather no dispersivo con velocidad verdadera de 90 m/s."""
    fs = 1020.0
    duration = 1.8
    velocity = 90.0
    offsets = np.arange(10.0, 50.0 + 0.1, 2.0)
    time = np.arange(int(round(duration * fs)), dtype=np.float64) / fs
    u = np.column_stack([
        _ricker(time - 0.18 - offset / velocity, 25.0)
        for offset in offsets
    ])
    return u, offsets, fs, velocity


def run_verification():
    """Ejecuta el chequeo y devuelve la velocidad pico de cada metodo."""
    u, offsets, fs, expected = synthetic_gather()
    cgrid = np.arange(50.0, 131.0, 1.0)
    fgrid = np.arange(10.0, 21.0, 1.0)
    results = {}
    for name, method in REGISTRY.items():
        image = method(u, offsets, fs, cgrid, fgrid)
        assert image.shape == (fgrid.size, cgrid.size)
        assert image.dtype == np.float64
        assert np.all(np.isfinite(image))
        spectrum = np.sum(image, axis=0)
        peak = float(cgrid[int(np.argmax(spectrum))])
        results[name] = peak
        status = "OK" if abs(peak - expected) <= 8.0 else "FALLA"
        print(f"{name:12s} pico={peak:6.1f} m/s  {status}")
        assert abs(peak - expected) <= 8.0, (name, peak)
    return results


if __name__ == "__main__":
    run_verification()
