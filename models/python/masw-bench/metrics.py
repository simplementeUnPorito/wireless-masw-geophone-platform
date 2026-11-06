"""Bloque 5: metricas de la imagen de dispersion.

Todas se calculan sobre la matriz FISICA cruda que devuelve `imaging`. La
normalizacion por fila que se usa para dibujar NO entra aca salvo donde la
metrica es intrinsecamente por fila (contraste, FWHM), y en ese caso se hace
internamente y de forma explicita.

Zona resoluble del tendido: 2*dx <= longitud de onda <= 1,5*apertura.
"""
from __future__ import annotations

import numpy as np

_EPS = 1e-30


def resolvable_mask(fgrid, cgrid, dx, aperture):
    lam = cgrid[None, :] / np.maximum(fgrid[:, None], _EPS)
    return (lam >= 2 * dx) & (lam <= 1.5 * aperture)


def _row_norm(A):
    mx = A.max(axis=1, keepdims=True)
    return A / np.maximum(mx, _EPS)


def ridge(A, cgrid, mask=None):
    """Cresta cruda: maximo por frecuencia (dentro de `mask` si se da)."""
    M = A if mask is None else np.where(mask, A, -np.inf)
    ok = np.isfinite(M).any(axis=1) & (M.max(axis=1) > -np.inf)
    r = np.full(A.shape[0], np.nan)
    r[ok] = cgrid[np.argmax(M[ok], axis=1)]
    return r


def image_metrics(A, fgrid, cgrid, *, dx=2.0, aperture=40.0, band=(10.0, 45.0)):
    """Metricas de calidad de una imagen f-c."""
    res = resolvable_mask(fgrid, cgrid, dx, aperture)
    inband = (fgrid >= band[0]) & (fgrid <= band[1])
    use = inband & res.any(axis=1)
    if use.sum() < 4:
        return {}
    An = _row_norm(np.clip(A, 0, None))
    rows = An[use]
    cg = cgrid
    dc = float(cg[1] - cg[0])

    peak_bg, peak_2nd, fwhm, entropy, conc = [], [], [], [], []
    for row in rows:
        pk = float(row.max())
        i_pk = int(np.argmax(row))
        bg = float(np.median(row))
        peak_bg.append(pk / max(bg, _EPS))
        # segundo pico: fuera de +-1 lobulo del principal
        half = row >= 0.5 * pk
        # ancho a media altura del lobulo que contiene el pico
        a = i_pk
        while a > 0 and half[a - 1]:
            a -= 1
        b = i_pk
        while b < row.size - 1 and half[b + 1]:
            b += 1
        fwhm.append((b - a + 1) * dc)
        out = row.copy()
        out[a:b + 1] = 0.0
        peak_2nd.append(pk / max(float(out.max()), _EPS))
        p = row / max(float(row.sum()), _EPS)
        nz = p[p > 0]
        entropy.append(float(-(nz * np.log(nz)).sum() / np.log(row.size)))
        conc.append(float((p ** 2).sum() * row.size))

    r = ridge(A, cgrid, mask=res)
    rb = r[use]
    fin = np.isfinite(rb)
    if fin.sum() >= 4:
        d1 = np.diff(rb[fin])
        continuidad = float(np.mean(np.abs(d1) <= 0.05 * np.nanmedian(rb[fin])))
        saltos = int(np.sum(np.abs(d1) > 0.15 * np.nanmedian(rb[fin])))
        suavidad = float(np.std(np.diff(rb[fin], 2)))
    else:
        continuidad = saltos = suavidad = np.nan
    return {
        "peak_bg": float(np.median(peak_bg)),
        "peak_2ndpeak": float(np.median(peak_2nd)),
        "ridge_fwhm_ms": float(np.median(fwhm)),
        "entropia": float(np.median(entropy)),
        "concentracion": float(np.median(conc)),
        "contraste": float(np.median([1 - row.mean() / max(row.max(), _EPS) for row in rows])),
        "continuidad": continuidad,
        "saltos": saltos,
        "suavidad_cresta": suavidad,
        "gaps": int(np.sum(~np.isfinite(rb))),
        "n_freq_resolubles": int(use.sum()),
    }
