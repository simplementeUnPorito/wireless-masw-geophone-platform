"""Verificacion de los metodos de imaging sobre datos sinteticos.

Comprueba lo que la comparacion sobre datos reales no puede: que el metodo
enfoque en la velocidad CORRECTA. Un metodo puede dar una imagen mucho mas
nitida y a la vez estar corriendo la cresta, que es el riesgo especifico de
HRLRT y de los pesos por coherencia con exponente alto.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import imaging, metrics                                       # noqa: E402


def ricker(t, f0):
    a = (np.pi * f0 * t) ** 2
    return (1 - 2 * a) * np.exp(-a)


def gather_no_dispersivo(c_true=90.0, fs=1020.0, f0=25.0, offsets=None,
                         dur=1.8, noise=0.02, seed=0):
    offsets = np.arange(10.0, 51.0, 2.0) if offsets is None else offsets
    rng = np.random.default_rng(seed)
    t = np.arange(0.0, dur, 1.0 / fs)
    u = np.empty((t.size, offsets.size))
    for j, x in enumerate(offsets):
        # amplitud decayendo como 1/sqrt(x): divergencia geometrica de onda
        # superficial, para que el metodo no lo tenga demasiado facil
        u[:, j] = (ricker(t - 0.05 - x / c_true, f0) / np.sqrt(x / offsets[0])
                   + noise * rng.standard_normal(t.size))
    return u, offsets, fs, t


def gather_dispersivo(fs=1020.0, offsets=None, dur=2.5, noise=0.02, seed=0,
                      c_of_f=lambda f: 70.0 + 900.0 / max(f, 1.0)):
    """Gather con dispersion normal: cada frecuencia viaja a su propia c."""
    offsets = np.arange(10.0, 51.0, 2.0) if offsets is None else offsets
    rng = np.random.default_rng(seed)
    n = int(dur * fs)
    t = np.arange(n) / fs
    freqs = np.arange(6.0, 50.0, 0.5)
    u = np.zeros((n, offsets.size))
    for f in freqs:
        c = c_of_f(f)
        amp = np.exp(-((f - 22.0) / 12.0) ** 2)         # banda util centrada en 22 Hz
        for j, x in enumerate(offsets):
            u[:, j] += amp * np.cos(2 * np.pi * f * (t - 0.05 - x / c)) / np.sqrt(x / offsets[0])
    u += noise * np.abs(u).max() * rng.standard_normal(u.shape)
    return u, offsets, fs, t, freqs, np.array([c_of_f(f) for f in freqs])


def main():
    cg = np.arange(40.0, 300.01, 1.0)
    fg = np.arange(6.0, 50.01, 0.5)
    res = metrics.resolvable_mask(fg, cg, 2.0, 40.0)

    print("=== 1) no dispersivo, c = 90 m/s en toda la banda ===")
    u, off, fs, _ = gather_no_dispersivo(90.0)
    # Con dx=2 m y c=90 m/s, el límite espacial es f<c/(2*dx)=22.5 Hz.
    # La banda histórica 20-35 Hz incluía frecuencias irresolubles y hacía que
    # todos los métodos parecieran sesgados a ~112 m/s por el propio mask.
    valid_band = (fg >= 12) & (fg <= 20)
    print("%-15s %8s %8s %8s %8s" % ("metodo", "c(12-20)", "sesgo", "pk/bg", "fwhm"))
    for name in imaging.REGISTRY:
        t0 = time.time()
        A = imaging.REGISTRY[name](u, off, fs, cg, fg)
        r = metrics.ridge(A, cg, res)
        b = valid_band
        c_est = float(np.nanmedian(r[b]))
        assert abs(c_est - 90.0) <= 3.0, (name, c_est)
        mm = metrics.image_metrics(A, fg, cg)
        print("%-15s %8.1f %8.1f %8.1f %8.1f   (%.1fs)"
              % (name, c_est, c_est - 90.0, mm.get("peak_bg", np.nan),
                 mm.get("ridge_fwhm_ms", np.nan), time.time() - t0), flush=True)

    print("\n=== 2) dispersivo, c(f) = 70 + 900/f ===")
    u, off, fs, _, ftrue, ctrue = gather_dispersivo()
    print("%-15s %10s %10s %8s" % ("metodo", "err medio", "err abs max", "pk/bg"))
    for name in imaging.REGISTRY:
        A = imaging.REGISTRY[name](u, off, fs, cg, fg)
        r = metrics.ridge(A, cg, res)
        ref = np.interp(fg, ftrue, ctrue)
        b = (fg >= 12) & (fg <= 40) & np.isfinite(r)
        # solo donde la verdad cae en zona resoluble
        b &= (ref / fg >= 4.0) & (ref / fg <= 60.0)
        if b.sum() < 4:
            print("%-15s   sin puntos comparables" % name)
            continue
        err = r[b] - ref[b]
        mm = metrics.image_metrics(A, fg, cg)
        print("%-15s %10.1f %10.1f %8.1f" % (name, float(np.mean(err)),
                                             float(np.max(np.abs(err))),
                                             mm.get("peak_bg", np.nan)), flush=True)


if __name__ == "__main__":
    main()
