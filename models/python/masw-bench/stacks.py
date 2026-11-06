"""Bloque C: apilados a comparar dentro de un mismo offset.

Todos reciben `traces` (n_golpes, n_tiempo) ya alineadas finamente y con
polaridad homogeneizada, y devuelven una sola traza.

El baseline es `mean`: es lo que hace hoy la app.
"""
from __future__ import annotations

import numpy as np
from scipy.signal import hilbert

_EPS = 1e-30


def _nan_to_zero(a: np.ndarray) -> np.ndarray:
    return np.nan_to_num(a, nan=0.0, posinf=0.0, neginf=0.0)


def stack_mean(traces: np.ndarray, **kw) -> np.ndarray:
    """Baseline: promedio lineal (lo que usa la app hoy)."""
    return np.nanmean(traces, axis=0)


def stack_median(traces: np.ndarray, **kw) -> np.ndarray:
    """Robusto a golpes anomalos; cuesta ~1 dB de SNR frente a la media
    cuando el ruido es gaussiano."""
    return np.nanmedian(traces, axis=0)


def stack_trimmed(traces: np.ndarray, trim: float = 0.2, **kw) -> np.ndarray:
    """Media recortada: descarta el `trim`/2 superior e inferior por muestra.
    Compromiso entre media y mediana."""
    n = traces.shape[0]
    k = int(np.floor(trim / 2 * n))
    if n - 2 * k < 1 or k == 0:
        return np.nanmean(traces, axis=0)
    s = np.sort(traces, axis=0)          # NaN quedan al final
    valid = np.isfinite(traces).sum(axis=0)
    out = np.full(traces.shape[1], np.nan)
    for j in range(traces.shape[1]):
        v = int(valid[j])
        if v == 0:
            continue
        kk = int(np.floor(trim / 2 * v))
        seg = s[:v, j]
        seg = seg[kk:v - kk] if v - 2 * kk > 0 else seg
        out[j] = seg.mean()
    return out


def _snr_per_trace(traces: np.ndarray, tgrid: np.ndarray) -> np.ndarray:
    pre = tgrid < 0.0
    post = (tgrid >= 0.0) & (tgrid < 1.0)
    with np.errstate(invalid="ignore"):
        n = np.sqrt(np.nanmean(traces[:, pre] ** 2, axis=1))
        s = np.sqrt(np.nanmean(traces[:, post] ** 2, axis=1))
    return (s / np.maximum(n, _EPS)) ** 2          # potencia


def stack_snr_weighted(traces: np.ndarray, tgrid=None, **kw) -> np.ndarray:
    """Pesos proporcionales al SNR de potencia de cada golpe. Optimo si el
    ruido es independiente entre golpes y la senal es la misma."""
    if tgrid is None:
        return stack_mean(traces)
    w = _snr_per_trace(traces, tgrid)
    w = np.where(np.isfinite(w), w, 0.0)
    if w.sum() <= 0:
        return stack_mean(traces)
    w = w / w.sum()
    return np.nansum(traces * w[:, None], axis=0)


def stack_corr_weighted(traces: np.ndarray, ref: np.ndarray | None = None,
                        power: float = 2.0, **kw) -> np.ndarray:
    """Pesos por correlacion de cada golpe con la referencia robusta del offset:
    penaliza golpes que no se parecen al conjunto."""
    if ref is None:
        from prep import robust_reference
        ref = robust_reference(traces)
    w = np.zeros(traces.shape[0])
    for i in range(traces.shape[0]):
        m = np.isfinite(traces[i]) & np.isfinite(ref)
        if int(m.sum()) > 32:
            a = traces[i][m] - traces[i][m].mean()
            b = ref[m] - ref[m].mean()
            den = np.sqrt(np.dot(a, a) * np.dot(b, b)) + _EPS
            w[i] = max(0.0, float(np.dot(a, b) / den)) ** power
    if w.sum() <= 0:
        return stack_mean(traces)
    w = w / w.sum()
    return np.nansum(traces * w[:, None], axis=0)


def stack_pws(traces: np.ndarray, mu: float = 1.0, **kw) -> np.ndarray:
    """Phase Weighted Stack temporal (Schimmel & Paulssen 1997).

    Pesa la media lineal por la coherencia de fase instantanea entre golpes,
    obtenida de la transformada de Hilbert:

        pw(t) = | (1/N) sum_i exp(i*phi_i(t)) |
        pws(t) = mean(t) * pw(t)**mu

    mu=0 recupera la media lineal. Valores altos suprimen mas lo incoherente
    pero distorsionan amplitudes: por eso se compara mu en {0, 0.5, 1, 2}.
    """
    x = _nan_to_zero(traces)
    a = hilbert(x, axis=1)
    phase = a / np.maximum(np.abs(a), _EPS)
    pw = np.abs(phase.mean(axis=0))
    lin = np.nanmean(traces, axis=0)
    if mu == 0:
        return lin
    return lin * pw ** float(mu)


REGISTRY = {
    "mean": stack_mean,
    "median": stack_median,
    "trimmed20": lambda t, **k: stack_trimmed(t, trim=0.2, **k),
    "snr_w": stack_snr_weighted,
    "corr_w": stack_corr_weighted,
    "pws0.5": lambda t, **k: stack_pws(t, mu=0.5, **k),
    "pws1": lambda t, **k: stack_pws(t, mu=1.0, **k),
    "pws2": lambda t, **k: stack_pws(t, mu=2.0, **k),
}


def stack_quality(traces: np.ndarray, stacked: np.ndarray, tgrid: np.ndarray) -> dict:
    """Metricas del apilado: SNR resultante, ganancia sobre el golpe tipico y
    conservacion de baja frecuencia."""
    pre = tgrid < 0.0
    post = (tgrid >= 0.0) & (tgrid < 1.0)
    st = _nan_to_zero(stacked)
    n = float(np.sqrt(np.mean(st[pre] ** 2))) if pre.any() else np.nan
    s = float(np.sqrt(np.mean(st[post] ** 2))) if post.any() else np.nan
    snr_db = 20 * np.log10((s + _EPS) / (n + _EPS))
    per = _snr_per_trace(traces, tgrid)
    per_db = 10 * np.log10(np.maximum(np.nanmedian(per), _EPS))
    fs = 1.0 / float(np.median(np.diff(tgrid)))
    X = np.abs(np.fft.rfft(st)) ** 2
    f = np.fft.rfftfreq(st.size, 1 / fs)
    tot = float(X.sum()) + _EPS
    return {
        "stack_snr_db": float(snr_db),
        "stack_gain_db": float(snr_db - per_db),
        "E_baja_5_12Hz": float(X[(f >= 5) & (f < 12)].sum() / tot),
        "E_util_12_50Hz": float(X[(f >= 12) & (f < 50)].sum() / tot),
    }
