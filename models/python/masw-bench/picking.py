"""Bloque G: extraccion de c(f). Deteccion de picos y tracking separados.

Pickers:
  simple      maximo por frecuencia (baseline)
  continuity  maximo con restriccion de salto maximo, avanzando desde una
              frecuencia semilla
  dp          programacion dinamica: camino global de maxima energia con
              penalizacion cuadratica del salto
  kalman      filtro de Kalman con estado [c, dc/df] + suavizado RTS

Ninguno impone monotonicidad estricta. Todos trabajan sobre la matriz fisica
cruda restringida a la zona resoluble; no se les pasa la imagen suavizada ni
en escala logaritmica.
"""
from __future__ import annotations

import numpy as np

_EPS = 1e-30


def detect_peaks(A_row, cgrid, *, min_rel=0.15, max_peaks=6):
    """Deteccion de picos locales de una fila, sin decidir cual es el modo."""
    r = A_row
    idx = np.where((r[1:-1] >= r[:-2]) & (r[1:-1] >= r[2:]))[0] + 1
    if idx.size == 0:
        return np.array([], int)
    keep = idx[r[idx] >= min_rel * float(r.max())]
    if keep.size == 0:
        keep = idx
    return keep[np.argsort(r[keep])[::-1][:max_peaks]]


def _masked(A, mask):
    return np.where(mask, np.clip(A, 0, None), -np.inf) if mask is not None else np.clip(A, 0, None)


def pick_simple(A, fgrid, cgrid, mask=None, **kw):
    M = _masked(A, mask)
    ok = np.isfinite(M).any(axis=1) & (M.max(axis=1) > -np.inf)
    r = np.full(fgrid.size, np.nan)
    r[ok] = cgrid[np.argmax(M[ok], axis=1)]
    return r


def pick_continuity(A, fgrid, cgrid, mask=None, *, max_jump=25.0, f_seed=None, **kw):
    """Maximo local mas cercano a la velocidad anterior, con salto acotado."""
    M = _masked(A, mask)
    n_f = fgrid.size
    r = np.full(n_f, np.nan)
    valid = [i for i in range(n_f) if M[i].max() > -np.inf]
    if not valid:
        return r
    if f_seed is None:
        i0 = max(valid, key=lambda i: M[i].max() - np.median(M[i][np.isfinite(M[i])]))
    else:
        i0 = int(np.argmin(np.abs(fgrid - f_seed)))
        if i0 not in valid:
            i0 = valid[len(valid) // 2]
    r[i0] = cgrid[int(np.argmax(M[i0]))]
    for rng in (range(i0 + 1, n_f), range(i0 - 1, -1, -1)):
        prev = r[i0]
        for i in rng:
            if M[i].max() == -np.inf:
                continue
            pk = detect_peaks(np.where(np.isfinite(M[i]), M[i], 0.0), cgrid)
            if pk.size == 0:
                continue
            cand = cgrid[pk]
            d = np.abs(cand - prev)
            good = d <= max_jump
            if not good.any():
                continue
            j = pk[good][int(np.argmax(M[i][pk[good]]))]
            r[i] = cgrid[j]
            prev = r[i]
    return r


def pick_dp(A, fgrid, cgrid, mask=None, *, lam=2e-3, max_jump=30.0,
            monotone=False, **kw):
    """Camino global de maxima energia. `monotone` desactivado por defecto."""
    M = _masked(A, mask)
    E = -np.log(np.clip(M, _EPS, None))
    E[~np.isfinite(E)] = 1e6
    E[M == -np.inf] = 1e6
    n_f, n_c = A.shape
    w = max(1, int(max_jump / float(cgrid[1] - cgrid[0])))
    cost = np.full((n_f, n_c), np.inf)
    back = np.zeros((n_f, n_c), np.int32)
    cost[0] = E[0]
    for i in range(1, n_f):
        for j in range(n_c):
            a = j if monotone else max(0, j - w)
            b = min(n_c, j + w + 1)
            dc = cgrid[a:b] - cgrid[j]
            pen = lam * dc ** 2
            k = int(np.argmin(cost[i - 1, a:b] + pen))
            cost[i, j] = cost[i - 1, a + k] + pen[k] + E[i, j]
            back[i, j] = a + k
    path = np.zeros(n_f, np.int32)
    path[-1] = int(np.argmin(cost[-1]))
    for i in range(n_f - 1, 0, -1):
        path[i - 1] = back[i, path[i]]
    r = cgrid[path].astype(float)
    r[M.max(axis=1) == -np.inf] = np.nan
    return r


def pick_kalman(A, fgrid, cgrid, mask=None, *, q_c=1.0, q_dc=0.5, r_meas=25.0,
                gate=60.0, **kw):
    """Kalman con estado [c, dc/df] + suavizado RTS.

    La medicion de cada frecuencia es el pico local mas compatible con la
    prediccion (gate en m/s). Modelo: c_{k+1} = c_k + (dc/df)*df.
    """
    M = _masked(A, mask)
    n_f = fgrid.size
    df = float(np.median(np.diff(fgrid)))
    F = np.array([[1.0, df], [0.0, 1.0]])
    Q = np.array([[q_c, 0.0], [0.0, q_dc]])
    H = np.array([[1.0, 0.0]])
    R = np.array([[r_meas]])
    seed = pick_simple(A, fgrid, cgrid, mask)
    fin = np.where(np.isfinite(seed))[0]
    if fin.size < 3:
        return seed
    x = np.array([seed[fin[0]], 0.0])
    P = np.diag([100.0, 50.0])
    xs, Ps, xp, Pp = [], [], [], []
    for i in range(n_f):
        x = F @ x
        P = F @ P @ F.T + Q
        xp.append(x.copy()); Pp.append(P.copy())
        if M[i].max() > -np.inf:
            pk = detect_peaks(np.where(np.isfinite(M[i]), M[i], 0.0), cgrid)
            if pk.size:
                cand = cgrid[pk]
                d = np.abs(cand - x[0])
                if d.min() <= gate:
                    z = float(cand[int(np.argmin(d))])
                    S = H @ P @ H.T + R
                    K = P @ H.T @ np.linalg.inv(S)
                    x = x + (K @ np.array([z - (H @ x)[0]])).ravel()
                    P = (np.eye(2) - K @ H) @ P
        xs.append(x.copy()); Ps.append(P.copy())
    # suavizado RTS hacia atras
    xsm = [xs[-1]]
    for i in range(n_f - 2, -1, -1):
        C = Ps[i] @ F.T @ np.linalg.inv(Pp[i + 1])
        xsm.append(xs[i] + C @ (xsm[-1] - xp[i + 1]))
    xsm = np.array(xsm[::-1])
    r = xsm[:, 0]
    r[M.max(axis=1) == -np.inf] = np.nan
    return r


REGISTRY = {
    "simple": pick_simple,
    "continuity": pick_continuity,
    "dp": pick_dp,
    "kalman": pick_kalman,
}


def curve_metrics(r, fgrid):
    fin = np.isfinite(r)
    if fin.sum() < 4:
        return {"pick_suavidad": np.nan, "pick_gaps": int((~fin).sum()),
                "pick_saltos": np.nan, "pick_n": int(fin.sum())}
    rr = r[fin]
    med = float(np.median(rr))
    d1 = np.diff(rr)
    return {
        "pick_suavidad": float(np.std(np.diff(rr, 2))),
        "pick_gaps": int((~fin).sum()),
        "pick_saltos": int(np.sum(np.abs(d1) > 0.15 * max(med, _EPS))),
        "pick_n": int(fin.sum()),
    }
