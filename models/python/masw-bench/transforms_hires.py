"""Metodos experimentales de imagen de dispersion de alta resolucion.

Las funciones respetan el contrato comun ``f(u, offsets, fs, cgrid, fgrid)``
y devuelven una matriz ``float64`` con forma ``(n_f, n_c)``. Las amplitudes
son crudas; la normalizacion para display debe hacerse fuera de este modulo.
"""
from __future__ import annotations

import numpy as np


_EPS = np.finfo(np.float64).eps


def _inputs(u, offsets, fs, cgrid, fgrid):
    """Valida, ordena por offset y reemplaza muestras no finitas por cero."""
    data = np.nan_to_num(np.asarray(u, dtype=np.float64), nan=0.0,
                         posinf=0.0, neginf=0.0)
    x = np.asarray(offsets, dtype=np.float64).reshape(-1)
    c = np.asarray(cgrid, dtype=np.float64).reshape(-1)
    f = np.asarray(fgrid, dtype=np.float64).reshape(-1)
    if data.ndim != 2 or data.shape[1] != x.size:
        raise ValueError("u debe ser (n_tiempo, n_canales) y coincidir con offsets")
    if data.shape[0] < 2 or x.size < 2:
        raise ValueError("se requieren al menos dos tiempos y dos canales")
    if not np.isfinite(fs) or fs <= 0 or np.any(~np.isfinite(x)):
        raise ValueError("fs debe ser positivo y offsets debe ser finito")
    if c.size == 0 or f.size == 0 or np.any(~np.isfinite(c)) or np.any(c <= 0):
        raise ValueError("cgrid debe ser positivo y los grids deben ser finitos")
    if np.any(~np.isfinite(f)):
        raise ValueError("fgrid debe contener solo valores finitos")
    order = np.argsort(x)
    return data[:, order], x[order], c, f


def _spectra(data, fs, fgrid):
    """Interpola el espectro complejo conservando magnitud y fase continua."""
    raw = np.fft.rfft(data, axis=0)
    bins = np.fft.rfftfreq(data.shape[0], d=1.0 / float(fs))
    out = np.empty((fgrid.size, data.shape[1]), dtype=np.complex128)
    for j in range(data.shape[1]):
        mag = np.interp(fgrid, bins, np.abs(raw[:, j]), left=0.0, right=0.0)
        phase = np.interp(fgrid, bins, np.unwrap(np.angle(raw[:, j])))
        out[:, j] = mag * np.exp(1j * phase)
    return out


def _spectral_norm_squared_power(L, n_iter=40):
    """Estima ||L||_2**2 por iteracion de potencia sobre L^H L."""
    v = np.ones(L.shape[1], dtype=np.complex128)
    v /= max(np.linalg.norm(v), _EPS)
    value = 0.0
    for _ in range(int(n_iter)):
        w = L.conj().T @ (L @ v)
        norm_w = float(np.linalg.norm(w))
        if norm_w <= _EPS:
            return 0.0
        v = w / norm_w
        new_value = float(np.vdot(L @ v, L @ v).real)
        if abs(new_value - value) <= 1e-12 * max(new_value, 1.0):
            value = new_value
            break
        value = new_value
    return value


def _soft_complex(z, threshold):
    """Umbral blando que conserva la fase de cada coeficiente complejo."""
    magnitude = np.abs(z)
    scale = np.maximum(1.0 - float(threshold) / np.maximum(magnitude, _EPS), 0.0)
    return scale * z


def img_sparse_l1(u, offsets, fs, cgrid, fgrid, lam=0.005, n_iter=60,
                  tol=1e-5, **kw):
    """Imagen sparse por FISTA con penalizacion L1 compleja.

    Para cada frecuencia resuelve ``0.5*||d-Lm||^2 + alpha*||m||_1``, con
    ``L[j,k] = exp(-i*omega*x[j]*p[k])`` y ``alpha = lam*max|L^H d|``.
    El paso es el inverso de ``||L||_2**2``, estimado por potencia. El umbral
    complejo reduce el modulo sin cambiar la fase. El grid interno es uniforme
    en lentitud y luego se interpola a ``cgrid``.

    La solucion depende de ``lam`` y no identifica por si sola modos fisicos;
    con pocos canales puede seleccionar una de varias soluciones equivalentes.
    Los NaN de entrada se tratan como muestras de amplitud cero.
    """
    data, x, cgrid, fgrid = _inputs(u, offsets, fs, cgrid, fgrid)
    if not np.isfinite(lam) or lam < 0:
        raise ValueError("lam debe ser finito y no negativo")
    if int(n_iter) < 1 or not np.isfinite(tol) or tol < 0:
        raise ValueError("n_iter debe ser positivo y tol no negativo")
    pgrid = np.linspace(1.0 / np.max(cgrid), 1.0 / np.min(cgrid), cgrid.size)
    spectra = _spectra(data, fs, fgrid)
    model = np.zeros((fgrid.size, pgrid.size), dtype=np.float64)
    for i, freq in enumerate(fgrid):
        omega = 2.0 * np.pi * float(freq)
        L = np.exp(-1j * omega * np.outer(x, pgrid))
        d = spectra[i]
        adjoint = L.conj().T @ d
        alpha = float(lam) * float(np.max(np.abs(adjoint)))
        norm2 = _spectral_norm_squared_power(L)
        if norm2 <= _EPS or np.linalg.norm(d) <= _EPS:
            continue
        step = 1.0 / (norm2 * (1.0 + 1e-12))
        m = np.zeros(pgrid.size, dtype=np.complex128)
        y = m.copy()
        momentum = 1.0
        for _ in range(int(n_iter)):
            gradient = L.conj().T @ (L @ y - d)
            m_new = _soft_complex(y - step * gradient, step * alpha)
            denom = max(float(np.linalg.norm(m)), 1.0)
            if np.linalg.norm(m_new - m) <= float(tol) * denom:
                m = m_new
                break
            momentum_new = 0.5 * (1.0 + np.sqrt(1.0 + 4.0 * momentum ** 2))
            y = m_new + ((momentum - 1.0) / momentum_new) * (m_new - m)
            m = m_new
            momentum = momentum_new
        model[i] = np.abs(m)
    velocity = 1.0 / pgrid
    order = np.argsort(velocity)
    out = np.empty((fgrid.size, cgrid.size), dtype=np.float64)
    for i in range(fgrid.size):
        out[i] = np.interp(cgrid, velocity[order], model[i, order])
    return out


def img_music(u, offsets, fs, cgrid, fgrid, n_fuentes=1,
              n_snapshots=None, diag=0.01, **kw):
    """Pseudoespectro MUSIC con spatial smoothing por sub-arreglos.

    Un solo disparo produce una covarianza espacial de rango uno, por lo que
    MUSIC directo no esta definido. Aqui se forman ``n_snapshots`` sub-arreglos
    solapados de longitud ``n_canales-n_snapshots+1`` y se promedian sus
    covarianzas. Esto exige offsets equiespaciados.

    El metodo es experimental: las hipotesis de MUSIC de multiples snapshots
    independientes y fuentes incoherentes solo se cumplen parcialmente. Los
    sub-arreglos aportan realizaciones relacionadas, no disparos independientes,
    y el suavizado espacial solo aproxima la decorrelacion de fuentes. Por eso
    los picos deben validarse contra datos sinteticos y metricas medibles.

    Los NaN se reemplazan por cero. ``diag`` agrega carga diagonal relativa a
    la potencia media, aunque una carga escalar no agrega informacion ausente.
    """
    data, x, cgrid, fgrid = _inputs(u, offsets, fs, cgrid, fgrid)
    spacing = np.diff(x)
    spacing_ref = float(np.median(spacing))
    atol = max(1e-10, abs(spacing_ref) * 1e-8)
    if spacing_ref <= 0 or not np.allclose(spacing, spacing_ref, rtol=1e-7, atol=atol):
        raise ValueError("img_music requiere offsets equiespaciados para spatial smoothing")
    n_ch = x.size
    n_fuentes = int(n_fuentes)
    if n_fuentes < 1:
        raise ValueError("n_fuentes debe ser al menos uno")
    if n_snapshots is None:
        n_snapshots = max(n_fuentes + 1, n_ch // 2)
    n_snapshots = int(n_snapshots)
    if n_snapshots < 1 or n_snapshots > n_ch:
        raise ValueError("n_snapshots debe estar entre uno y n_canales")
    n_sub = n_ch - n_snapshots + 1
    if n_sub <= n_fuentes:
        raise ValueError("el sub-arreglo debe tener mas sensores que n_fuentes")
    if not np.isfinite(diag) or diag < 0:
        raise ValueError("diag debe ser finito y no negativo")
    spectra = _spectra(data, fs, fgrid)
    out = np.zeros((fgrid.size, cgrid.size), dtype=np.float64)
    eye = np.eye(n_sub, dtype=np.complex128)
    x_sub = np.arange(n_sub, dtype=np.float64) * spacing_ref
    for i, freq in enumerate(fgrid):
        R = np.zeros((n_sub, n_sub), dtype=np.complex128)
        for start in range(n_snapshots):
            snapshot = spectra[i, start:start + n_sub]
            R += np.outer(snapshot, snapshot.conj())
        R /= float(n_snapshots)
        power = float(np.trace(R).real) / n_sub
        if power <= _EPS:
            continue
        R += float(diag) * power * eye
        _, vectors = np.linalg.eigh(R)
        noise = vectors[:, :n_sub - n_fuentes]
        steering = np.exp(-1j * 2.0 * np.pi * float(freq)
                          * x_sub[None, :] / cgrid[:, None])
        projection = steering.conj() @ noise
        denominator = np.sum(np.abs(projection) ** 2, axis=1)
        out[i] = 1.0 / np.maximum(denominator, _EPS)
    return out


REGISTRY = {
    "sparse_l1": img_sparse_l1,
    "music": img_music,
}

# CALIBRACION DE lam (medida, no supuesta)
# Barrido sobre el sintetico dispersivo de verdad conocida:
#   lam    err medio   err max   % de la imagen en cero   pico/fondo
#   0.005    -0.96       16.4          33 %                  20
#   0.020    -1.09       17.4          53 %                 1e12
#   0.050    -2.54       17.4          66 %                 1e12
#   0.100    -3.23       20.9          75 %                 1e12
#   0.300    -3.13       23.2          89 %                 1e12
# Por encima de 0.02 la imagen colapsa a unos pocos puntos no nulos: el
# contraste se vuelve enorme y carece de sentido, y el sesgo empeora. Es
# resolucion falsa. Por eso el default es 0.005 y conviene reportar siempre la
# fraccion de imagen en cero junto con el contraste.
