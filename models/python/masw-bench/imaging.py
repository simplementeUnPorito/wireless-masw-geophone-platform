"""Bloque E: metodos de imagen de dispersion, todos con el mismo contrato.

    imagen(u, offsets, fs, cgrid, fgrid, **kw) -> A (n_f, n_c) sin normalizar

`u` es (n_tiempo, n_canales), como en geophone_scope.masw_dispersion.

Metodos:
  park   Park et al. 1998 (phase-shift). Baseline: se llama a la funcion del
         repo, no se reimplementa, para que el baseline sea identico.
  cwt    slant stack en el plano tiempo-frecuencia con Morlet compleja o
         S-transform (Stockwell). Conserva fase.
  pws    slant stack con peso por coherencia de fase espacial, mu configurable.
         mu=0 es el slant stack convencional con amplitud.
  hrlrt  transformada de Radon lineal de alta resolucion, iterativamente
         reponderada. Metodo de imaging por derecho propio, NO un filtro
         aplicado despues de Park.

La matriz devuelta es la magnitud fisica cruda. Cualquier normalizacion,
log o recorte es cosa del display y NUNCA entra al picker.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = next(a for a in Path(__file__).resolve().parents if (a / ".gitmodules").exists())
sys.path.insert(0, str(ROOT / "src/interfaces/python"))
sys.path.insert(0, str(ROOT / "src/calculos_modelados/python/masw_cwt"))

from geophone_scope.masw_dispersion import phase_shift_dispersion_image  # noqa: E402

_EPS = 1e-30


# ------------------------------------------------------------------- park
def img_park(u, offsets, fs, cgrid, fgrid, **kw):
    """Baseline exacto: la implementacion del repo, interpolada a fgrid."""
    c_step = float(cgrid[1] - cgrid[0])
    f, c, A = phase_shift_dispersion_image(
        u, offsets, fs, float(cgrid[0]), float(cgrid[-1]), c_step,
        f_max=float(fgrid[-1]), f_min=float(fgrid[0]))
    return _to_fgrid(f, c, A, cgrid, fgrid)


def _to_fgrid(f, c, A, cgrid, fgrid):
    B = np.empty((f.size, cgrid.size))
    for i in range(f.size):
        B[i] = np.interp(cgrid, c, A[i])
    out = np.empty((fgrid.size, cgrid.size))
    for j in range(cgrid.size):
        out[:, j] = np.interp(fgrid, f, B[:, j])
    return out


# -------------------------------------------------------------------- cwt
def img_cwt(u, offsets, fs, cgrid, fgrid, *, method="stockwell", n_cycles=6.0,
            top_energy_fraction=0.15, time_decimation=2, **kw):
    from tf_slant_stack import tf_dispersion_image
    f_step = float(np.median(np.diff(fgrid)))
    f, c, A = tf_dispersion_image(
        u, offsets, fs, float(cgrid[0]), float(cgrid[-1]),
        float(cgrid[1] - cgrid[0]), method=method,
        f_min=float(fgrid[0]), f_max=float(fgrid[-1]), f_step=f_step,
        n_cycles=n_cycles, top_energy_fraction=top_energy_fraction,
        time_decimation=time_decimation, normalization="none")
    if f.size != fgrid.size or not np.allclose(f, fgrid):
        A = _to_fgrid(f, c, A, cgrid, fgrid)
    return A


# -------------------------------------------------------------------- pws
def _spectra(u, fs, fgrid):
    """Espectro complejo por canal interpolado a fgrid (magnitud y fase)."""
    n_t = u.shape[0]
    U = np.fft.rfft(u, axis=0)
    fb = np.fft.rfftfreq(n_t, 1 / fs)
    mag = np.empty((fgrid.size, u.shape[1]))
    pha = np.empty((fgrid.size, u.shape[1]))
    for q in range(u.shape[1]):
        mag[:, q] = np.interp(fgrid, fb, np.abs(U[:, q]))
        ph = np.unwrap(np.angle(U[:, q]))
        pha[:, q] = np.interp(fgrid, fb, ph)
    return mag * np.exp(1j * pha)


def img_pws(u, offsets, fs, cgrid, fgrid, *, mu=1.0, **kw):
    """Slant stack con peso por coherencia de fase espacial.

        S(f,c)  = sum_j U_j(f) exp(i*omega*x_j/c)          (con amplitud)
        C(f,c)  = |sum_j exp(i*arg(...))| / N              (coherencia de fase)
        A       = |S| * C**mu

    mu=0 devuelve el slant stack convencional; al crecer mu se suprime lo
    incoherente, a costa de distorsionar amplitudes relativas.
    """
    U = _spectra(u, fs, fgrid)
    n_ch = u.shape[1]
    om = 2 * np.pi * fgrid
    A = np.empty((fgrid.size, cgrid.size))
    unit = U / np.maximum(np.abs(U), _EPS)
    for k, c in enumerate(cgrid):
        ph = np.exp(1j * np.outer(om / float(c), offsets))     # (n_f, n_ch)
        S = np.abs(np.sum(U * ph, axis=1))
        if mu == 0:
            A[:, k] = S / n_ch
        else:
            C = np.abs(np.sum(unit * ph, axis=1)) / n_ch
            A[:, k] = (S / n_ch) * C ** float(mu)
    return A


# ------------------------------------------------------------------ hrlrt
def img_hrlrt(u, offsets, fs, cgrid, fgrid, *, n_iter=3, lam=1e-2,
              n_p=None, **kw):
    """Radon lineal de alta resolucion, iterativamente reponderada.

    Por cada frecuencia resuelve d = L m con L[j,k] = exp(-i*omega*x_j*p_k),
    p = 1/c, usando la forma dual (matriz n_ch x n_ch, no n_p x n_p).

    El signo importa: una onda que viaja en +x llega con retardo x/c, o sea
    U_j = U_0 exp(-i*omega*x_j/c). Con el signo invertido la imagen enfoca en
    la velocidad equivocada (con este tendido, 112 m/s en vez de 90).

        m = Wm L^H (L Wm L^H + lam*tr/n * I)^-1 d

    y actualiza Wm = |m|^2 entre iteraciones, que es lo que concentra la
    solucion (Sacchi & Ulrych 1995). Con n_iter=1 y Wm=I equivale al Radon
    de minimos cuadrados amortiguado.

    El grid interno de lentitud puede ser mas grueso (`n_p`) para acotar el
    costo; la salida se interpola a cgrid igual que los demas metodos.
    """
    n_p = int(n_p or min(len(cgrid), 240))
    p_grid = np.linspace(1.0 / cgrid[-1], 1.0 / cgrid[0], n_p)     # lentitud
    U = _spectra(u, fs, fgrid)
    n_ch = u.shape[1]
    M = np.empty((fgrid.size, n_p))
    eye = np.eye(n_ch)
    for i, f in enumerate(fgrid):
        om = 2 * np.pi * f
        L = np.exp(-1j * om * np.outer(offsets, p_grid))         # (n_ch, n_p)
        d = U[i]
        wm = np.ones(n_p)
        for _ in range(int(n_iter)):
            LW = L * wm[None, :]
            G = LW @ L.conj().T                                   # (n_ch, n_ch)
            reg = lam * np.trace(G).real / max(n_ch, 1)
            try:
                y = np.linalg.solve(G + reg * eye, d)
            except np.linalg.LinAlgError:
                y = np.linalg.lstsq(G + reg * eye, d, rcond=None)[0]
            m = wm * (L.conj().T @ y)
            wm = np.abs(m) ** 2
            s = wm.max()
            if s > 0:
                wm = wm / s
        M[i] = np.abs(m)
    # p -> c, y despues a cgrid
    c_of_p = 1.0 / p_grid
    order = np.argsort(c_of_p)
    A = np.empty((fgrid.size, cgrid.size))
    for i in range(fgrid.size):
        A[i] = np.interp(cgrid, c_of_p[order], M[i][order])
    return A


REGISTRY = {
    "park": img_park,
    "cwt_morlet": lambda *a, **k: img_cwt(*a, **{"method": "morlet", **k}),
    "cwt_stockwell": lambda *a, **k: img_cwt(*a, **{"method": "stockwell", **k}),
    "pws_mu0": lambda *a, **k: img_pws(*a, **{"mu": 0.0, **k}),
    "pws_mu0.5": lambda *a, **k: img_pws(*a, **{"mu": 0.5, **k}),
    "pws_mu1": lambda *a, **k: img_pws(*a, **{"mu": 1.0, **k}),
    "pws_mu2": lambda *a, **k: img_pws(*a, **{"mu": 2.0, **k}),
    "hrlrt": img_hrlrt,
}
