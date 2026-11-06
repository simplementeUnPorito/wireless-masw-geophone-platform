"""Fusion multi-apertura por longitud de onda.

Idea: cada sub-arreglo resuelve bien un rango distinto de longitudes de onda.

  - Un tendido CORTO (offsets cercanos) resuelve bien las longitudes de onda
    chicas: tiene buen SNR y su limite de aliasing es el mismo (depende de dx,
    no de la apertura), pero su apertura no alcanza para lambdas grandes.
  - Un tendido LARGO resuelve lambdas grandes, que son las que dan profundidad,
    pero a alta frecuencia sufre mas perdida de coherencia entre extremos.

En vez de elegir una apertura, se calcula la imagen de CADA sub-arreglo y se
fusionan pesando cada punto (f, c) por cuanto ese sub-arreglo puede sostener
esa longitud de onda:

    lambda = c / f
    peso_k(f, c) = 1 si  2*dx <= lambda <= alpha * L_k,  con caida suave fuera

De esa forma la parte de lambda grande la aporta el arreglo largo y la de
lambda chica el corto, sin que ninguno contamine la zona del otro.

LIMITE HONESTO: esto NO extiende el soporte mas alla de la apertura maxima
disponible. Si todos los sub-arreglos salen del mismo tendido de 40 m, la
lambda maxima sostenible sigue acotada por esos 40 m. Lo que mejora es la
CALIDAD dentro del rango ya soportado, no el alcance.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

_EPS = 1e-30


def _peso_lambda(fgrid, cgrid, dx, L, alpha=1.5, suavidad=0.25):
    """Peso en [0,1] por cuanto un arreglo de apertura L sostiene cada lambda."""
    lam = cgrid[None, :] / np.maximum(fgrid[:, None], _EPS)
    lo = 2.0 * dx
    hi = alpha * L
    w = np.ones_like(lam)
    # caida suave por debajo del Nyquist espacial
    bajo = lam < lo
    w[bajo] = np.exp(-((lo - lam[bajo]) / max(suavidad * lo, _EPS)) ** 2)
    # caida suave por encima de lo que la apertura puede sostener
    alto = lam > hi
    w[alto] = np.exp(-((lam[alto] - hi) / max(suavidad * hi, _EPS)) ** 2)
    return w


def fusionar(imagenes, aperturas, fgrid, cgrid, *, dx=2.0, alpha=1.5,
             modo="peso", normalizar_por_fila=True):
    """Fusiona imagenes de distintos sub-arreglos.

    `imagenes`  lista de A (n_f, n_c), una por sub-arreglo
    `aperturas` lista de L (m) de cada sub-arreglo
    `modo`      "peso"     media ponderada por soporte de lambda
                "producto" media geometrica ponderada (mas agresiva: solo
                           sobrevive lo que varios sub-arreglos ven a la vez)
    """
    if len(imagenes) != len(aperturas):
        raise ValueError("una apertura por imagen")
    W = [_peso_lambda(fgrid, cgrid, dx, L, alpha) for L in aperturas]
    A = []
    for a in imagenes:
        a = np.clip(np.asarray(a, float), 0, None)
        if normalizar_por_fila:
            mx = a.max(axis=1, keepdims=True)
            a = a / np.maximum(mx, _EPS)
        A.append(a)
    Wt = np.sum(W, axis=0) + _EPS
    if modo == "producto":
        acc = np.zeros_like(A[0])
        for a, w in zip(A, W):
            acc += w * np.log(a + 1e-6)
        out = np.exp(acc / Wt)
    else:
        acc = np.zeros_like(A[0])
        for a, w in zip(A, W):
            acc += w * a
        out = acc / Wt
    return out


def soporte_fusion(aperturas, alpha=1.5):
    """Lambda maxima que la fusion puede sostener: la de la apertura mas larga.
    Se expone para no reclamar profundidad que la geometria no da."""
    return float(alpha * max(aperturas))


SUBARREGLOS = {
    # nombre: lista de (lo, hi) en metros
    "corto_largo": [(10.0, 26.0), (26.0, 50.0)],
    "tres": [(10.0, 24.0), (18.0, 38.0), (30.0, 50.0)],
    "anidados": [(10.0, 30.0), (10.0, 40.0), (10.0, 50.0)],
}


def imagenes_por_subarreglo(cfg, nombre_sub, transformada, *, evaluar_imagen):
    """Calcula una imagen por sub-arreglo usando el pipeline existente.

    `evaluar_imagen(cfg_local)` debe devolver (A, offsets). Se inyecta para no
    acoplar este modulo al pipeline.
    """
    salida = []
    for lo, hi in SUBARREGLOS[nombre_sub]:
        c = dict(cfg)
        c["_apertura_rango"] = (lo, hi)
        c["transformada"] = transformada
        A, off = evaluar_imagen(c)
        if off.size < 5:
            continue
        salida.append((A, float(off.max() - off.min())))
    return salida
