"""Validacion de polaridad ENTRE offsets.

`prep.polarity_signs` homogeneiza la polaridad entre repeticiones del mismo
offset. Falta el otro nivel: que un offset entero este invertido respecto de
sus vecinos. Eso rompe la imagen de dispersion aunque cada offset este
internamente perfecto, y ya se observo al combinar campanas.

POR QUE NO SIRVE CORRELACIONAR FORMAS DE ONDA
---------------------------------------------
El primer intento fue: corregir el moveout x/c y correlacionar cada offset con
la mediana, tomando el signo de la correlacion. Falla, y el test de control lo
demuestra (se inyectan inversiones conocidas y no las recupera). Dos razones:

  1. En un medio dispersivo la forma de onda CAMBIA con la distancia, asi que
     dos offsets no se parecen aunque no haya ningun problema de polaridad.
  2. Elegir los signos que maximizan la coherencia y despues medir coherencia
     es circular: la metrica mejora siempre, haya o no inversiones reales.

EL DISCRIMINANTE CORRECTO
-------------------------
Una inversion de polaridad es un desfase de pi CONSTANTE EN FRECUENCIA. Un
error de tiempo o de velocidad produce un desfase que crece con omega. Esa
diferencia es lo que permite separarlos.

Para cada par de offsets contiguos se toma el espectro cruzado

    C(f) = U_{j+1}(f) * conj(U_j(f))

cuya fase vale -omega*dx/c(f) + (pi si hay inversion). Se ajusta una recta en
omega ponderada por |C|; la ordenada al origen (extrapolada a omega -> 0) es 0
si no hay inversion y pi si la hay. Los signos absolutos se propagan desde el
primer offset.

El metodo se valida con `test_control`, que inyecta inversiones conocidas.
"""
from __future__ import annotations

import numpy as np

_EPS = 1e-30


def _spectra(gather, tgrid, band):
    """Espectro complejo por offset en la banda pedida."""
    fs = 1.0 / float(np.median(np.diff(tgrid)))
    X = np.nan_to_num(gather)
    U = np.fft.rfft(X, axis=1)
    f = np.fft.rfftfreq(X.shape[1], 1 / fs)
    sel = (f >= band[0]) & (f <= band[1])
    return U[:, sel], f[sel]


def _pair_flip(C, f, *, min_puntos=8):
    """Decide si el espectro cruzado C(f) tiene un desfase constante de pi.

    Ajusta phase(C) ~ a*omega + b ponderando por |C|, con la fase desenvuelta.
    Devuelve (hay_inversion, confianza, b).
    """
    w = np.abs(C)
    if w.sum() <= 0 or f.size < min_puntos:
        return False, 0.0, 0.0
    ph = np.unwrap(np.angle(C))
    om = 2 * np.pi * f
    # recta ponderada
    W = w / w.sum()
    om_m = float(np.sum(W * om))
    ph_m = float(np.sum(W * ph))
    var = float(np.sum(W * (om - om_m) ** 2))
    a = float(np.sum(W * (om - om_m) * (ph - ph_m)) / max(var, _EPS))
    b = ph_m - a * om_m
    # distancia angular de b a 0 y a pi
    d0 = abs(np.angle(np.exp(1j * b)))
    dpi = abs(np.angle(np.exp(1j * (b - np.pi))))
    flip = dpi < d0
    # confianza: cuanto mejor ajusta la recta y cuan lejos esta la decision
    resid = np.angle(np.exp(1j * (ph - (a * om + b))))
    rms = float(np.sqrt(np.sum(W * resid ** 2)))
    margen = abs(d0 - dpi) / np.pi
    conf = float(np.clip(margen * np.exp(-rms), 0, 1))
    return bool(flip), conf, float(b)


def detect_offset_polarity(gather, tgrid, offsets, *, band=(12.0, 35.0),
                           conf_min=0.0):
    """Signos (+1/-1) por offset, propagados desde el primero.

    `gather` es (n_offsets, n_tiempo) ya apilado por offset.

    `conf_min` > 0 exige un margen minimo para invertir: por debajo de eso el
    par se considera indecidible y se propaga el signo anterior. En los offsets
    lejanos (SNR ~0 dB) el ajuste de fase es pobre y conviene no decidir.
    """
    U, f = _spectra(gather, tgrid, band)
    n = len(offsets)
    signs = np.ones(n)
    flips, confs = [], []
    for j in range(n - 1):
        C = U[j + 1] * np.conj(U[j])
        flip, conf, _ = _pair_flip(C, f)
        if conf < conf_min:
            flip = False                       # indecidible: no se invierte
        flips.append(flip)
        confs.append(conf)
        signs[j + 1] = signs[j] * (-1.0 if flip else 1.0)
    return signs, {
        "invertidos": [float(o) for o, s in zip(offsets, signs) if s < 0],
        "conf_pares": np.array(confs),
        "conf_min": float(np.min(confs)) if confs else 0.0,
        "conf_media": float(np.mean(confs)) if confs else 0.0,
        "pares_dudosos": [("%.0f-%.0f m" % (offsets[j], offsets[j + 1]), round(confs[j], 2))
                          for j in range(n - 1) if confs[j] < 0.25],
    }


def report(gather, tgrid, offsets, nombre=""):
    signs, info = detect_offset_polarity(gather, tgrid, offsets)
    print("polaridad entre offsets%s: confianza media %.2f (minima %.2f)"
          % ((" (%s)" % nombre) if nombre else "", info["conf_media"], info["conf_min"]))
    if info["invertidos"]:
        print("  offsets a invertir: %s" % ", ".join("%.0f m" % o for o in info["invertidos"]))
    else:
        print("  ninguno invertido")
    if info["pares_dudosos"]:
        print("  pares con decision poco confiable: %s"
              % ", ".join("%s (%.2f)" % p for p in info["pares_dudosos"]))
    return signs, info


def apply_signs(gather, signs):
    return gather * np.asarray(signs, float)[:, None]


def test_control(gather, tgrid, offsets, inyectadas=(14.0, 30.0, 44.0), verbose=True):
    """Inyecta inversiones conocidas y comprueba si se recuperan.

    Es la unica forma honesta de validar el detector: la mejora de contraste al
    corregir NO sirve como evidencia, porque los signos se eligen optimizando
    justamente esa coherencia.
    """
    G = np.array(gather, dtype=float, copy=True)
    idx = [list(offsets).index(v) for v in inyectadas if v in list(offsets)]
    for i in idx:
        G[i] *= -1.0
    s_base, _ = detect_offset_polarity(gather, tgrid, offsets)
    s_iny, info = detect_offset_polarity(G, tgrid, offsets)
    # el detector define signos salvo un signo global: se compara el patron
    # de CAMBIOS respecto de la deteccion sobre el gather original
    cambio = (s_iny * s_base) < 0
    detect = {float(o) for o, c in zip(offsets, cambio) if c}
    esperado = set(float(v) for v in inyectadas)
    # tambien vale el complemento (signo global invertido)
    detect_c = {float(o) for o, c in zip(offsets, ~cambio) if c}
    ok = detect == esperado or detect_c == esperado
    if verbose:
        print("CONTROL: inyectadas %s -> detectadas %s   %s"
              % (sorted(esperado), sorted(detect if len(detect) <= len(detect_c) else detect_c),
                 "OK" if ok else "FALLA"))
    return ok, detect
