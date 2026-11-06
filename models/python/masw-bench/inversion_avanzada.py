"""Inversion multimodal y por espectro completo.

Tres variantes, en orden de cuanta informacion usan:

  fundamental      solo la curva del modo 0 (lo que hace `inversion.invertir`)
  multimodal       modo 0 + modos superiores. Los modos superiores son los que
                   resuelven la ambiguedad rigido-sobre-blando, porque son
                   sensibles a la estructura a distinta profundidad que el
                   fundamental.
  espectro completo  no se pickea ninguna curva: se compara la IMAGEN de
                   dispersion medida contra la imagen sintetica del modelo.
                   Evita el error de picking, pero es mucho mas caro y su
                   funcion de costo es menos suave.

LIMITE HONESTO: nada de esto agrega soporte de profundidad. Si la curva medida
llega a lambda_max = 14 m, la informacion baja a ~7 m y lo de mas abajo lo pone
el regularizador. Los modos superiores mejoran la RESOLUCION dentro de ese
rango y reducen la ambiguedad, no el alcance.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from scipy.optimize import differential_evolution

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import inversion as inv                                        # noqa: E402

_EPS = 1e-12


# --------------------------------------------------------------- multimodal
def invertir_multimodal(freqs, curvas, *, modos=(0, 1), pesos=None, **kw):
    """Inversion con varios modos. `curvas` es una lista alineada con `modos`.

    Los pesos por defecto bajan con el orden del modo: los superiores se
    pickean peor y no deben dominar el ajuste.
    """
    modos = list(modos)
    if len(curvas) != len(modos):
        raise ValueError("una curva por modo")
    if pesos is None:
        pesos = [1.0] + [0.6 ** k for k in range(1, len(modos))]
    return inv.invertir(freqs, curvas, modos=modos, pesos_modos=pesos, **kw)


def separar_modos(A, fgrid, cgrid, mask=None, *, n_modos=3, sep_rel=0.15,
                  picker=None):
    """Extrae M0, M1, M2... de una imagen enmascarando lo ya usado.

    Devuelve una lista de curvas ordenadas por velocidad creciente. Un modo se
    descarta si queda con menos de 6 puntos: un modo superior mal definido mete
    mas ruido que informacion en la inversion.
    """
    if picker is None:
        import picking
        picker = picking.REGISTRY["dp"]
    m = np.ones(A.shape, bool) if mask is None else mask.copy()
    curvas = []
    for _ in range(int(n_modos)):
        r = picker(A, fgrid, cgrid, m)
        if np.count_nonzero(np.isfinite(r)) < 6:
            break
        curvas.append(r)
        nm = m.copy()
        for i in range(fgrid.size):
            if np.isfinite(r[i]):
                nm[i] &= cgrid > r[i] * (1.0 + sep_rel)
        if not nm.any():
            break
        m = nm
    return curvas


# --------------------------------------------------- espectro completo (FSI)
def _imagen_sintetica(h, vs, fgrid, cgrid, *, nu=0.35, n_modos=2, ancho_rel=0.04):
    """Imagen de dispersion teorica: una cresta gaussiana por modo."""
    A = np.zeros((fgrid.size, cgrid.size))
    for modo in range(int(n_modos)):
        c = inv.curva_teorica(h, vs, fgrid, nu=nu, modo=modo)
        peso = 1.0 if modo == 0 else 0.5 ** modo
        for i, ci in enumerate(c):
            if not np.isfinite(ci):
                continue
            s = max(ancho_rel * ci, 1.0)
            A[i] += peso * np.exp(-0.5 * ((cgrid - ci) / s) ** 2)
    mx = A.max(axis=1, keepdims=True)
    return np.divide(A, mx, out=np.zeros_like(A), where=mx > _EPS)


def invertir_espectro(A_obs, fgrid, cgrid, *, n_capas=5, z_max=None,
                      vs_min=40.0, vs_max=600.0, nu=0.35, banda=None,
                      n_modos=2, seed=0, maxiter=40, popsize=14,
                      monotono=True):
    """Full dispersion-spectrum inversion: ajusta la IMAGEN, no la curva.

    El costo es 1 - correlacion entre la imagen medida (normalizada por fila) y
    la sintetica. No hay etapa de picking, asi que no hereda su error; a cambio
    el costo es menos suave y hace falta mas poblacion.
    """
    A = np.clip(np.asarray(A_obs, float), 0, None)
    mx = A.max(axis=1, keepdims=True)
    A = np.divide(A, mx, out=np.zeros_like(A), where=mx > _EPS)
    if banda is None:
        banda = (fgrid >= 8.0) & (fgrid <= 40.0)
    A = A[banda]
    fg = fgrid[banda]
    if z_max is None:
        z_max = 10.0

    if monotono:
        limites = [(vs_min, vs_max)] + [(0.0, vs_max - vs_min)] * (n_capas - 1)
    else:
        limites = [(vs_min, vs_max)] * n_capas
    limites = [(0.05, 1.0)] * (n_capas - 1) + limites

    def desarmar(x):
        fr = np.abs(x[:n_capas - 1]) + 1e-3
        h = fr / fr.sum() * z_max
        raw = x[n_capas - 1:]
        vs = np.cumsum(np.abs(raw)) if monotono else np.asarray(raw, float)
        return h, vs

    def costo(x):
        h, vs = desarmar(x)
        if np.any(vs <= 0) or np.any(vs > vs_max * 1.5):
            return 2.0
        S = _imagen_sintetica(h, vs, fg, cgrid, nu=nu, n_modos=n_modos)
        num = float(np.sum(A * S))
        den = float(np.sqrt(np.sum(A ** 2) * np.sum(S ** 2))) + _EPS
        return 1.0 - num / den

    res = differential_evolution(costo, limites, seed=int(seed), maxiter=int(maxiter),
                                 popsize=int(popsize), tol=1e-4, polish=True,
                                 mutation=(0.4, 1.0), recombination=0.8)
    h, vs = desarmar(res.x)
    return {"ok": bool(res.fun < 1.0), "h": h, "vs": vs,
            "z": np.concatenate([[0.0], np.cumsum(h)]),
            "z_max": float(z_max), "misfit": float(res.fun),
            "tipo": "espectro_completo", "seed": int(seed),
            "lambda_max": float(np.nanmax(cgrid[-1] / np.maximum(fg[0], _EPS))),
            "n_capas": int(n_capas), "monotono": bool(monotono),
            "nfev": int(res.nfev)}


def comparar_variantes(freqs, curvas, A_obs, fgrid, cgrid, *, n_capas=5,
                       seeds=(0, 1, 2), verbose=True):
    """Corre las tres variantes y devuelve sus perfiles y diagnosticos."""
    out = {}
    r_f = [inv.invertir(freqs, curvas[0], n_capas=n_capas, seed=s) for s in seeds]
    out["fundamental"] = r_f
    if len(curvas) > 1:
        r_m = [invertir_multimodal(freqs, curvas[:2], modos=(0, 1),
                                   n_capas=n_capas, seed=s) for s in seeds]
        out["multimodal"] = r_m
    r_e = [invertir_espectro(A_obs, fgrid, cgrid, n_capas=n_capas, seed=s)
           for s in seeds]
    out["espectro_completo"] = r_e
    if verbose:
        zq = np.linspace(0.2, 10.0, 40)
        for k, ps in out.items():
            ok = [p for p in ps if p.get("ok")]
            if not ok:
                print("%-18s todas fallaron" % k)
                continue
            mv = inv.metricas_vs(ok, zq)
            print("%-18s misfit=%.4f  CV entre semillas=%.1f%%  Vs(1,3,6 m)=%s"
                  % (k, float(np.mean([p["misfit"] for p in ok])),
                     100 * mv["vs_cv_med"] if np.isfinite(mv["vs_cv_med"]) else float("nan"),
                     np.round(np.interp([1, 3, 6], zq, mv["vs_med"]), 0)))
    return out
