"""Metodos adicionales de imagen de dispersion con contrato comun.

Cada funcion recibe ``u`` con forma (n_tiempo, n_canales) y devuelve una
matriz float64 (n_fgrid, n_cgrid) de amplitud fisica sin normalizar.
"""
from __future__ import annotations

import numpy as np
from scipy.signal import fftconvolve
from scipy.special import jv


_EPS = np.finfo(np.float64).eps


def _inputs(u, offsets, fs, cgrid, fgrid):
    data = np.nan_to_num(np.asarray(u, dtype=np.float64), nan=0.0,
                         posinf=0.0, neginf=0.0)
    x = np.asarray(offsets, dtype=np.float64).reshape(-1)
    c = np.asarray(cgrid, dtype=np.float64).reshape(-1)
    f = np.asarray(fgrid, dtype=np.float64).reshape(-1)
    if data.ndim != 2 or data.shape[1] != x.size:
        raise ValueError("u debe ser (n_tiempo, n_canales) y coincidir con offsets")
    if fs <= 0 or np.any(c <= 0):
        raise ValueError("fs y todas las velocidades deben ser positivas")
    order = np.argsort(x)
    return data[:, order], x[order], c, f


def _spectra(data, fs, fgrid):
    """Interpola espectros complejos conservando magnitud y fase continua."""
    raw = np.fft.rfft(data, axis=0)
    bins = np.fft.rfftfreq(data.shape[0], d=1.0 / float(fs))
    out = np.empty((fgrid.size, data.shape[1]), dtype=np.complex128)
    for j in range(data.shape[1]):
        mag = np.interp(fgrid, bins, np.abs(raw[:, j]), left=0.0, right=0.0)
        phase = np.interp(fgrid, bins, np.unwrap(np.angle(raw[:, j])))
        out[:, j] = mag * np.exp(1j * phase)
    return out


def _integration_widths(x):
    """Anchos de cuadratura por diferencias centradas."""
    if x.size == 1:
        return np.ones(1, dtype=np.float64)
    edges = np.empty(x.size + 1, dtype=np.float64)
    edges[1:-1] = 0.5 * (x[:-1] + x[1:])
    edges[0] = x[0] - 0.5 * (x[1] - x[0])
    edges[-1] = x[-1] + 0.5 * (x[-1] - x[-2])
    return np.abs(np.diff(edges))


def img_fj(u, offsets, fs, cgrid, fgrid, order=0, **kw):
    """Calcula la transformada F-J o Hankel discreta por frecuencia.

    Supone receptores sobre la coordenada radial ``offsets``. La integral se
    aproxima con anchos centrados y conserva la amplitud compleja observada.
    """
    data, x, cgrid, fgrid = _inputs(u, offsets, fs, cgrid, fgrid)
    U = _spectra(data, fs, fgrid)
    radial_weight = x * _integration_widths(x)
    A = np.empty((fgrid.size, cgrid.size), dtype=np.float64)
    for i, freq in enumerate(fgrid):
        arg = 2.0 * np.pi * freq * x[None, :] / cgrid[:, None]
        A[i] = np.abs((jv(order, arg) * radial_weight[None, :]) @ U[i])
    return A


def img_fj_mod(u, offsets, fs, cgrid, fgrid, order=0, **kw):
    """Calcula F-J modificada usando solo la fase de cada receptor.

    La normalizacion U/|U| hace al resultado poco sensible a diferencias de
    acoplamiento o ganancia entre canales, manteniendo la cuadratura radial.
    """
    data, x, cgrid, fgrid = _inputs(u, offsets, fs, cgrid, fgrid)
    U = _spectra(data, fs, fgrid)
    U = np.divide(U, np.abs(U), out=np.zeros_like(U), where=np.abs(U) > _EPS)
    radial_weight = x * _integration_widths(x)
    A = np.empty((fgrid.size, cgrid.size), dtype=np.float64)
    for i, freq in enumerate(fgrid):
        arg = 2.0 * np.pi * freq * x[None, :] / cgrid[:, None]
        A[i] = np.abs((jv(order, arg) * radial_weight[None, :]) @ U[i])
    return A


def img_fdbf(u, offsets, fs, cgrid, fgrid, weighting="cylindrical",
             diagonal_loading=0.01, **kw):
    """Beamforming en frecuencia con opcion de compensacion cilindrica.

    Forma R = U U^H para cada frecuencia y agrega carga diagonal relativa a
    su traza. El vector de compensacion usa fase positiva; el peso 1/sqrt(x)
    compensa divergencia geometrica. Un offset cero usa una distancia finita
    equivalente a media separacion minima para evitar una singularidad.
    """
    data, x, cgrid, fgrid = _inputs(u, offsets, fs, cgrid, fgrid)
    if weighting not in {"cylindrical", "uniform"}:
        raise ValueError("weighting debe ser 'cylindrical' o 'uniform'")
    if diagonal_loading < 0:
        raise ValueError("diagonal_loading no puede ser negativo")
    U = _spectra(data, fs, fgrid)
    n_ch = x.size
    if weighting == "cylindrical":
        positive = np.abs(x[np.abs(x) > _EPS])
        x_floor = 0.5 * np.min(np.diff(np.unique(x))) if np.unique(x).size > 1 else 1.0
        if positive.size:
            x_floor = min(float(np.min(positive)), max(abs(x_floor), _EPS))
        weight = 1.0 / np.sqrt(np.maximum(np.abs(x), x_floor))
    else:
        weight = np.ones(n_ch, dtype=np.float64)
    A = np.empty((fgrid.size, cgrid.size), dtype=np.float64)
    eye = np.eye(n_ch)
    for i, freq in enumerate(fgrid):
        vec = U[i]
        R = np.outer(vec, vec.conj())
        load = float(diagonal_loading) * np.trace(R).real / max(n_ch, 1)
        R = R + load * eye
        # e es el compensador de fase positivo. La forma e^T R e* equivale
        # a |sum U_j e_j|^2 y respeta la convencion de retardo indicada.
        e = np.exp(1j * 2.0 * np.pi * freq * x[None, :] / cgrid[:, None])
        e = e * weight[None, :]
        num = np.einsum("ci,ij,cj->c", e, R, e.conj()).real
        den = np.sum(np.abs(e) ** 2, axis=1)
        A[i] = np.maximum(num / np.maximum(den, _EPS), 0.0)
    return A


def _morlet_bank(data, fs, frequencies, n_cycles):
    """CWT Morlet compleja para todas las frecuencias solicitadas."""
    n_time, n_ch = data.shape
    bank = np.empty((frequencies.size, n_time, n_ch), dtype=np.complex128)
    edges = np.empty(frequencies.size, dtype=np.int64)
    for q, freq in enumerate(frequencies):
        sigma = float(n_cycles) / (2.0 * np.pi * max(freq, _EPS))
        half = max(2, int(np.ceil(4.0 * sigma * fs)))
        t = np.arange(-half, half + 1, dtype=np.float64) / fs
        psi = np.exp(1j * 2.0 * np.pi * freq * t) * np.exp(-0.5 * (t / sigma) ** 2)
        psi -= psi.mean()
        psi /= max(np.sqrt(np.sum(np.abs(psi) ** 2)), _EPS)
        kernel = np.conj(psi[::-1])
        for j in range(n_ch):
            bank[q, :, j] = fftconvolve(data[:, j], kernel, mode="same")
        edges[q] = half
    return bank, edges


def _synchrosqueeze(data, fs, fgrid, n_cycles, gamma):
    """Reasigna coeficientes CWT a su frecuencia instantanea."""
    W, edges = _morlet_bank(data, fs, fgrid, n_cycles)
    deriv = np.gradient(W, 1.0 / float(fs), axis=1)
    ratio = np.divide(deriv, W, out=np.zeros_like(W), where=np.abs(W) > _EPS)
    f_inst = np.imag(ratio) / (2.0 * np.pi)
    threshold = float(gamma) * np.max(np.abs(W), axis=(0, 1), keepdims=True)
    valid = (np.abs(W) > threshold) & np.isfinite(f_inst)
    out = np.zeros((fgrid.size, data.shape[0], data.shape[1]), dtype=np.complex128)
    if fgrid.size == 1:
        out[0] = np.sum(np.where(valid, W, 0.0), axis=0)
    else:
        for q in range(fgrid.size):
            target = np.abs(f_inst[q, :, :, None] - fgrid[None, None, :]).argmin(axis=2)
            for j in range(data.shape[1]):
                good_t = np.flatnonzero(valid[q, :, j])
                np.add.at(out[:, :, j], (target[good_t, j], good_t), W[q, good_t, j])
    return out, int(np.max(edges))


def _modified_stockwell(data, fs, frequencies, p, k):
    """S-transform con sigma_t = k/f**p y fase local."""
    n_time, n_ch = data.shape
    raw = np.fft.fft(data, axis=0)
    alpha = np.fft.fftfreq(n_time, d=1.0 / float(fs))
    tau = np.arange(n_time, dtype=np.float64) / fs
    bank = np.empty((frequencies.size, n_time, n_ch), dtype=np.complex128)
    edges = np.empty(frequencies.size, dtype=np.int64)
    for q, freq in enumerate(frequencies):
        sigma = float(k) / max(float(freq) ** float(p), _EPS)
        center = int(round(freq * n_time / fs))
        G = np.exp(-2.0 * np.pi ** 2 * sigma ** 2 * alpha ** 2)
        S = np.fft.ifft(np.roll(raw, -center, axis=0) * G[:, None], axis=0)
        bank[q] = S * np.exp(1j * 2.0 * np.pi * freq * tau)[:, None]
        edges[q] = max(2, int(np.ceil(4.0 * sigma * fs)))
    return bank, int(np.max(edges))


def _tf_slant_image(bank, offsets, fs, cgrid, edge, time_decimation):
    """Slant stack TF con fase pura, peso de amplitud y top 15 por ciento."""
    n_freq, n_time, n_ch = bank.shape
    x_rel = offsets - offsets[0]
    channels = np.arange(n_ch, dtype=np.int64)[None, :]
    dec = max(1, int(time_decimation))
    A = np.zeros((n_freq, cgrid.size), dtype=np.float64)
    edge = min(max(0, int(edge)), max(0, n_time // 2 - 3))
    for q in range(n_freq):
        W = bank[q]
        amp = np.abs(W)
        interior = amp[edge:n_time - edge] if n_time > 2 * edge else amp
        scale = np.maximum(np.percentile(interior, 95.0, axis=0), _EPS)
        amp_norm = np.clip(amp / scale[None, :], 0.0, 1.0)
        for ci, vel in enumerate(cgrid):
            shift = x_rel * fs / vel
            last = int(np.floor(n_time - edge - 2 - np.max(shift)))
            if last <= edge + 3:
                continue
            base = np.arange(edge, last + 1, dec, dtype=np.int64)
            pos = base[:, None].astype(np.float64) + shift[None, :]
            i0 = np.floor(pos).astype(np.int64)
            frac = pos - i0
            vals = W[i0, channels] * (1.0 - frac) + W[i0 + 1, channels] * frac
            weights = (amp_norm[i0, channels] * (1.0 - frac)
                       + amp_norm[i0 + 1, channels] * frac)
            unit = np.divide(vals, np.abs(vals), out=np.zeros_like(vals),
                             where=np.abs(vals) > _EPS)
            active = np.sum(weights, axis=1)
            coherence = np.abs(np.sum(unit * weights, axis=1)) / np.maximum(active, _EPS)
            good = np.isfinite(coherence) & (active > 0)
            if np.count_nonzero(good) < 5:
                continue
            coherence = coherence[good]
            active = active[good]
            top_n = min(max(5, int(np.ceil(0.15 * active.size))), active.size)
            top = np.argpartition(active, -top_n)[-top_n:]
            A[q, ci] = np.sum(coherence[top] * active[top]) / max(np.sum(active[top]), _EPS)
    return A


def img_sst(u, offsets, fs, cgrid, fgrid, n_cycles=6.0, gamma=1e-3,
            time_decimation=2, **kw):
    """Imagen mediante CWT Morlet sincro-comprimida y slant stack TF.

    La frecuencia instantanea Im((dW/dt)/W)/(2*pi) reasigna la energia al bin
    mas cercano cuando supera ``gamma`` por la amplitud maxima del canal.
    Luego se mide coherencia espacial sobre el 15 por ciento temporal mas
    energetico, suponiendo propagacion con retardo x/c.
    """
    data, x, cgrid, fgrid = _inputs(u, offsets, fs, cgrid, fgrid)
    bank, edge = _synchrosqueeze(data, fs, fgrid, n_cycles, gamma)
    return _tf_slant_image(bank, x, fs, cgrid, edge, time_decimation)


def img_mst(u, offsets, fs, cgrid, fgrid, p=1.0, k=1.0,
            time_decimation=2, **kw):
    """Imagen por S-transform modificada seguida de slant stack TF.

    La ventana gaussiana usa sigma_t = k/f**p. Con p=1 y k=1 coincide con la
    S-transform estandar. El scorer conserva fase, pondera por amplitud y usa
    el 15 por ciento de tiempos con mayor energia.
    """
    data, x, cgrid, fgrid = _inputs(u, offsets, fs, cgrid, fgrid)
    if not np.isfinite(p) or k <= 0:
        raise ValueError("p debe ser finito y k debe ser positivo")
    bank, edge = _modified_stockwell(data, fs, fgrid, p, k)
    return _tf_slant_image(bank, x, fs, cgrid, edge, time_decimation)


def img_mopa(u, offsets, fs, cgrid, fgrid, min_offsets=6, **kw):
    """MOPA: estima velocidad ajustando fase desenvolvida contra offset.

    Para cada frecuencia ajusta phi(x)=a+b*x por minimos cuadrados ponderados
    por |U|. Como b=-omega/c, la imagen es una gaussiana centrada en la
    velocidad estimada y con ancho dado por el error estandar propagado.
    """
    data, x, cgrid, fgrid = _inputs(u, offsets, fs, cgrid, fgrid)
    U = _spectra(data, fs, fgrid)
    A = np.zeros((fgrid.size, cgrid.size), dtype=np.float64)
    dc = np.median(np.diff(np.sort(cgrid))) if cgrid.size > 1 else 1.0
    for q, freq in enumerate(fgrid):
        amp = np.abs(U[q])
        good = np.isfinite(amp) & (amp > _EPS) & np.isfinite(x)
        if np.count_nonzero(good) < int(min_offsets) or freq <= 0:
            continue
        xx = x[good]
        yy = np.unwrap(np.angle(U[q, good]))
        ww = amp[good] / max(np.max(amp[good]), _EPS)
        X = np.column_stack((np.ones(xx.size), xx))
        normal = X.T @ (ww[:, None] * X)
        try:
            beta = np.linalg.solve(normal, X.T @ (ww * yy))
            cov_base = np.linalg.inv(normal)
        except np.linalg.LinAlgError:
            continue
        slope = beta[1]
        if slope >= -_EPS:
            continue
        residual = yy - X @ beta
        dof = max(xx.size - 2, 1)
        variance = np.sum(ww * residual ** 2) / dof
        se_slope = np.sqrt(max(variance * cov_base[1, 1], 0.0))
        omega = 2.0 * np.pi * freq
        velocity = -omega / slope
        sigma_c = omega * se_slope / max(slope ** 2, _EPS)
        sigma_c = max(float(sigma_c), abs(float(dc)), _EPS)
        strength = np.sum(amp[good])
        A[q] = strength * np.exp(-0.5 * ((cgrid - velocity) / sigma_c) ** 2)
    return A


def img_pis(u, offsets, fs, cgrid, fgrid, tau_max=None, **kw):
    """PIS mediante slant stack tau-p y FFT sobre el tiempo de intercepto.

    Para p=1/c suma u_j(tau+p*x_j) con interpolacion lineal. ``tau_max`` puede
    limitar el tiempo de intercepto analizado; por defecto usa todo el tramo
    comun a todos los receptores para cada velocidad.
    """
    data, x, cgrid, fgrid = _inputs(u, offsets, fs, cgrid, fgrid)
    n_time, n_ch = data.shape
    tau_limit = n_time - 1
    if tau_max is not None:
        tau_limit = min(tau_limit, int(np.floor(float(tau_max) * fs)))
    A = np.zeros((fgrid.size, cgrid.size), dtype=np.float64)
    channels = np.arange(n_ch, dtype=np.int64)[None, :]
    for ci, vel in enumerate(cgrid):
        shift = x * fs / vel
        first = max(0, int(np.ceil(-np.min(shift))))
        last = min(tau_limit, int(np.floor(n_time - 2 - np.max(shift))))
        if last - first < 2:
            continue
        base = np.arange(first, last + 1, dtype=np.float64)
        pos = base[:, None] + shift[None, :]
        i0 = np.floor(pos).astype(np.int64)
        frac = pos - i0
        stack = np.sum(data[i0, channels] * (1.0 - frac)
                       + data[i0 + 1, channels] * frac, axis=1)
        spec = np.fft.rfft(stack)
        bins = np.fft.rfftfreq(stack.size, d=1.0 / float(fs))
        A[:, ci] = np.interp(fgrid, bins, np.abs(spec), left=0.0, right=0.0)
    return A


REGISTRY = {
    "fj": img_fj,
    "fj_mod": img_fj_mod,
    "fdbf": img_fdbf,
    "fdbf_uniform": lambda *a, **k: img_fdbf(*a, **{"weighting": "uniform", **k}),
    "sst": img_sst,
    "mst": img_mst,
    "mopa": img_mopa,
    "pis": img_pis,
}

# POR QUE diagonal_loading NO CAMBIA NADA AQUI (medido, con explicacion)
# Barrido 0,003 / 0,01 / 0,03 sobre datos reales: misfit 3,39 % y z 11,0 m en
# los TRES casos, identicos. No es un bug de passthrough: el parametro se usa y
# la imagen cambia (suma 1,17e10 a 1,36e10 en un rango de 1000x), pero el efecto
# desaparece al normalizar por fila.
#
# La razon es que esto es un beamformer de Bartlett:
#     A(f,c) = Re(e^H R e) / (e^H e)
# Agregar carga diagonal, R -> R + lam*I, suma  lam * (e^H e)/(e^H e) = lam,
# o sea una CONSTANTE por frecuencia, que la normalizacion por fila elimina.
# La carga diagonal recien importa en un beamformer ADAPTATIVO (MVDR / Capon),
# donde hay que INVERTIR R y la regularizacion cambia la solucion. Con un solo
# disparo R es de rango 1 y la inversion no esta definida, que es justo el
# motivo por el que aca se usa Bartlett y no Capon.
