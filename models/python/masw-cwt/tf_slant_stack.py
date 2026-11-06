"""Slant-stack tiempo-frecuencia con dos representaciones: Morlet y Stockwell.

Copia experimental. NO modifica cwt_morlet_masw_reference.py ni geophone_scope/.

Desviaciones respecto del prototipo, todas explicitas:
  - `time_decimation`: el score se evalua cada N muestras en vez de en todas.
    Los coeficientes son de banda angosta alrededor de f, asi que submuestrear
    el eje de tiempo base no cambia la estadistica del top-energia pero baja el
    costo linealmente. La interpolacion sigue siendo fraccionaria.
  - `method="stockwell"`: S-transform propia (ventana gaussiana de area unitaria
    con sigma_t = 1/f, fase referida al origen) convertida a fase local
    multiplicando por exp(i*2*pi*f*tau), para poder reusar el mismo scorer.
"""
from __future__ import annotations
import numpy as np
from scipy.signal import fftconvolve

_EPS = np.finfo(np.float64).eps


def morlet_coefficients(u, fs, f_hz, *, n_cycles=6.0, n_sigma=4.0):
    """Igual que el prototipo: Morlet compleja, media cero, energia unitaria."""
    sigma_t = n_cycles / (2.0 * np.pi * f_hz)
    half = max(2, int(np.ceil(n_sigma * sigma_t * fs)))
    t = np.arange(-half, half + 1, dtype=np.float64) / fs
    psi = np.exp(1j * 2.0 * np.pi * f_hz * t) * np.exp(-0.5 * (t / sigma_t) ** 2)
    psi -= psi.mean()
    psi /= max(np.sqrt(np.sum(np.abs(psi) ** 2)), _EPS)
    kernel = np.conj(psi[::-1])
    W = np.column_stack([fftconvolve(u[:, j], kernel, mode="same")
                         for j in range(u.shape[1])])
    return W, half


def stockwell_coefficients(U_fft, fs, f_hz, n_time, *, n_sigma=4.0):
    """S-transform via el algoritmo estandar en frecuencia.

    S(tau,f) = IFFT_alpha{ H(alpha+f) * exp(-2*pi^2*alpha^2/f^2) }
    Se devuelve W = S*exp(i*2*pi*f*tau) (fase local) para compartir el scorer.
    `U_fft` es fft(u, axis=0), calculada una sola vez para todas las f.
    """
    k = int(round(f_hz * n_time / fs))
    if k < 1:
        raise ValueError("f_hz por debajo de la resolucion espectral")
    alpha = np.fft.fftfreq(n_time, d=1.0 / fs)
    G = np.exp(-2.0 * np.pi ** 2 * alpha ** 2 / (f_hz ** 2))
    S = np.fft.ifft(np.roll(U_fft, -k, axis=0) * G[:, None], axis=0)
    tau = np.arange(n_time, dtype=np.float64) / fs
    W = S * np.exp(1j * 2.0 * np.pi * f_hz * tau)[:, None]
    # borde equivalente al soporte +-n_sigma*sigma_t, con sigma_t = 1/f
    edge = max(2, int(np.ceil(n_sigma * (1.0 / f_hz) * fs)))
    return W, edge


def tf_dispersion_image(u, offsets_m, fs, c_min, c_max, c_step, *,
                        method="morlet", f_min=3.0, f_max=50.0, f_step=0.5,
                        n_cycles=6.0, n_sigma=4.0, top_energy_fraction=0.15,
                        amplitude_percentile=95.0, time_decimation=1,
                        normalization="frequency_max", progress=None):
    data = np.asarray(u, dtype=np.float64)
    n_time, n_ch = data.shape
    offsets = np.asarray(offsets_m, dtype=np.float64).reshape(-1)
    if not np.all(np.isfinite(data)):
        raise ValueError("u tiene NaN/Inf: usa common_finite_window primero")
    order = np.argsort(offsets)
    offsets = offsets[order]
    data = data[:, order]
    data = data - data.mean(axis=0, keepdims=True)

    f = np.arange(f_min, min(f_max, fs / 2.0) + 0.5 * f_step, f_step)
    c = np.arange(c_min, c_max + 0.5 * c_step, c_step)
    x_rel = offsets - offsets[0]
    ci = np.arange(n_ch, dtype=np.int64)[None, :]
    image = np.zeros((f.size, c.size), dtype=np.float64)
    dec = max(1, int(time_decimation))

    U_fft = np.fft.fft(data, axis=0) if method == "stockwell" else None

    for fi, f_hz in enumerate(f):
        if method == "morlet":
            W, edge = morlet_coefficients(data, fs, f_hz,
                                          n_cycles=n_cycles, n_sigma=n_sigma)
        elif method == "stockwell":
            W, edge = stockwell_coefficients(U_fft, fs, f_hz, n_time, n_sigma=n_sigma)
        else:
            raise ValueError("method debe ser 'morlet' o 'stockwell'")
        if 2 * edge + 4 >= n_time:
            continue
        amp = np.abs(W)
        scale = np.maximum(np.percentile(amp[edge:n_time - edge],
                                         amplitude_percentile, axis=0), _EPS)
        amp_norm = np.clip(amp / scale[None, :], 0.0, 1.0)

        for cj, vel in enumerate(c):
            shift = x_rel * fs / vel
            last = int(np.floor(n_time - edge - 2 - shift.max()))
            if last <= edge + 3:
                continue
            base = np.arange(edge, last + 1, dec, dtype=np.int64)
            if base.size < 8:
                continue
            pos = base[:, None].astype(np.float64) + shift[None, :]
            i0 = np.floor(pos).astype(np.int64)
            fr = pos - i0
            vals = W[i0, ci] * (1.0 - fr) + W[i0 + 1, ci] * fr
            w = amp_norm[i0, ci] * (1.0 - fr) + amp_norm[i0 + 1, ci] * fr
            unit = vals / np.maximum(np.abs(vals), _EPS)
            act = w.sum(axis=1)
            coh = np.abs((unit * w).sum(axis=1)) / np.maximum(act, _EPS)
            good = np.isfinite(coh) & np.isfinite(act) & (act > 0)
            if np.count_nonzero(good) < 5:
                continue
            coh, act = coh[good], act[good]
            k = min(max(5, int(np.ceil(top_energy_fraction * act.size))), act.size)
            top = np.argpartition(act, -k)[-k:] if k < act.size else np.arange(act.size)
            wt = act[top]
            image[fi, cj] = float((coh[top] * wt).sum() / max(wt.sum(), _EPS))
        if progress:
            progress(fi, f.size, f_hz)

    if normalization == "frequency_max":
        rm = image.max(axis=1, keepdims=True)
        image = np.divide(image, rm, out=np.zeros_like(image), where=rm > _EPS)
    return f, c, image
