"""Filtro de Kalman y suavizador RTS para trazas temporales.

Este procesamiento es experimental. No puede recuperar informacion espectral
que nunca se midio: solo combina el dato observado con un modelo aproximado.
Se justifica unicamente si mejora metricas medibles, no porque la salida se vea
mas limpia.
"""
from __future__ import annotations

import numpy as np
from scipy.linalg import expm


_EPS = np.finfo(np.float64).eps


def _noise_variance(values, finite):
    """Estima varianza desde el RMS del primer 10 por ciento de la traza."""
    n_pre = max(1, int(np.ceil(values.size * 0.10)))
    pre = values[:n_pre]
    good = finite[:n_pre]
    if np.any(good):
        rms = float(np.sqrt(np.mean(pre[good] ** 2)))
        return max(rms ** 2, _EPS)
    observed = values[finite]
    if observed.size:
        return max(float(np.var(observed)), _EPS)
    return _EPS


def kf_rts_traza(x, fs, f0=25.0, q=1e-3, r=None, zeta=0.7):
    """Filtra una traza con un oscilador amortiguado y suavizado RTS.

    El estado es posicion y velocidad. Su dinamica continua corresponde a un
    oscilador de segundo orden centrado en ``f0`` y amortiguamiento ``zeta``;
    la matriz se discretiza exactamente con una exponencial. El modelo solo
    representa groseramente la banda de un paquete Rayleigh. ``q`` controla
    cuanto puede apartarse la trayectoria de ese modelo. Si ``r`` es None, la
    varianza de medicion se estima como el RMS al cuadrado del primer 10 por
    ciento de la traza.

    Los NaN son mediciones ausentes: no actualizan el filtro y se restauran en
    la salida. El metodo no recupera frecuencias no medidas y debe usarse solo
    cuando mejora SNR, error o estabilidad temporal cuantificables.
    """
    values = np.asarray(x, dtype=np.float64).reshape(-1)
    if not np.isfinite(fs) or fs <= 0 or not np.isfinite(f0) or f0 <= 0:
        raise ValueError("fs y f0 deben ser positivos")
    if not np.isfinite(q) or q < 0 or not np.isfinite(zeta) or zeta < 0:
        raise ValueError("q y zeta deben ser finitos y no negativos")
    finite = np.isfinite(values)
    if values.size == 0 or not np.any(finite):
        return np.full(values.shape, np.nan, dtype=np.float64)
    clean = np.where(finite, values, 0.0)
    if r is None:
        measurement_variance = _noise_variance(clean, finite)
    else:
        measurement_variance = float(r)
        if not np.isfinite(measurement_variance) or measurement_variance <= 0:
            raise ValueError("r debe ser positivo y finito")

    omega = 2.0 * np.pi * float(f0)
    continuous = np.array([[0.0, 1.0],
                           [-omega ** 2, -2.0 * float(zeta) * omega]])
    transition = expm(continuous / float(fs))
    signal_scale = max(float(np.var(clean[finite])), measurement_variance, _EPS)
    # q es relativo a la varianza observada. El factor 10 compensa que el
    # modelo propaga dos estados por muestra y evita congelar pulsos breves.
    process = 10.0 * float(q) * signal_scale * np.diag([1.0, omega ** 2])
    observation = np.array([1.0, 0.0])

    n = values.size
    filtered_state = np.empty((n, 2), dtype=np.float64)
    filtered_cov = np.empty((n, 2, 2), dtype=np.float64)
    predicted_state = np.empty((n, 2), dtype=np.float64)
    predicted_cov = np.empty((n, 2, 2), dtype=np.float64)
    n_pre = max(1, int(np.ceil(n * 0.10)))
    pre_finite = finite[:n_pre]
    baseline = (float(np.median(clean[:n_pre][pre_finite]))
                if np.any(pre_finite) else 0.0)
    clean = clean - baseline
    state = np.array([0.0, 0.0], dtype=np.float64)
    covariance = signal_scale * np.diag([1.0, omega ** 2])
    identity = np.eye(2)
    for i in range(n):
        state_pred = transition @ state
        cov_pred = transition @ covariance @ transition.T + process
        predicted_state[i] = state_pred
        predicted_cov[i] = cov_pred
        if finite[i]:
            innovation = clean[i] - observation @ state_pred
            innovation_variance = float(observation @ cov_pred @ observation
                                        + measurement_variance)
            gain = (cov_pred @ observation) / max(innovation_variance, _EPS)
            state = state_pred + gain * innovation
            update = identity - np.outer(gain, observation)
            covariance = (update @ cov_pred @ update.T
                          + measurement_variance * np.outer(gain, gain))
        else:
            state = state_pred
            covariance = cov_pred
        covariance = 0.5 * (covariance + covariance.T)
        filtered_state[i] = state
        filtered_cov[i] = covariance

    smooth_state = filtered_state.copy()
    smooth_cov = filtered_cov.copy()
    for i in range(n - 2, -1, -1):
        try:
            gain = np.linalg.solve(predicted_cov[i + 1],
                                   transition @ filtered_cov[i]).T
        except np.linalg.LinAlgError:
            gain = filtered_cov[i] @ transition.T @ np.linalg.pinv(predicted_cov[i + 1])
        smooth_state[i] = (filtered_state[i]
                           + gain @ (smooth_state[i + 1] - predicted_state[i + 1]))
        smooth_cov[i] = (filtered_cov[i]
                         + gain @ (smooth_cov[i + 1] - predicted_cov[i + 1]) @ gain.T)
    result = smooth_state[:, 0] + baseline
    result[~finite] = np.nan
    return result.astype(np.float64, copy=False)


def kf_rts_gather(gather, fs, **kw):
    """Aplica ``kf_rts_traza`` por canal y conserva los NaN originales."""
    data = np.asarray(gather, dtype=np.float64)
    if data.ndim != 2:
        raise ValueError("gather debe tener forma (n_tiempo, n_canales)")
    out = np.empty(data.shape, dtype=np.float64)
    for j in range(data.shape[1]):
        out[:, j] = kf_rts_traza(data[:, j], fs, **kw)
    out[~np.isfinite(data)] = np.nan
    return out


PRESETS = {
    "off": None,
    "suave": {"q": 3e-3, "zeta": 0.7},
    "fuerte": {"q": 3e-4, "zeta": 0.9},
}
