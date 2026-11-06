"""Sesgo de cada transformada medido contra un sintetico de verdad conocida.

Es un PRIOR de exactitud: una transformada que demostrablemente corre la cresta
sobre datos donde se conoce la respuesta no deberia ganar sobre datos donde no
se conoce, por mucha profundidad aparente que produzca.

Se calcula una vez y se cachea.
"""
from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from rutas_bench import CACHE

CACHE.mkdir(exist_ok=True)
ARCH = CACHE / "sesgo_transformadas.json"


def calcular(verbose=True):
    # th.REGISTRY faltaba y sparse_l1 y music quedaban SIN entrada de sesgo.
    # pipeline.sesgo_prior devolvia NaN para ellas y el score las eximia del
    # unico control de exactitud que tiene: hasta 12,5 puntos de ventaja
    # comparadas con sst. Y sparse_l1 es justo la que HALLAZGOS #7 marca
    # como resolucion falsa.
    import imaging, metrics, picking, transforms_extra as tx
    import transforms_hires as th
    from test_sintetico import gather_dispersivo
    u, off, fs, _, ft, ct = gather_dispersivo(noise=0.05)
    FG = np.arange(6., 50.01, .5); CG = np.arange(40., 300.01, 1.)
    RES = metrics.resolvable_mask(FG, CG, 2., 40.)
    ref = np.interp(FG, ft, ct); okb = (FG >= 12) & (FG <= 40) & (ref / FG >= 4.0)
    out = {}
    for n, fn in {**imaging.REGISTRY, **tx.REGISTRY, **th.REGISTRY}.items():
        try:
            A = fn(u, off, fs, CG, FG)
            r = picking.REGISTRY['dp'](A, FG, CG, RES)
            m = okb & np.isfinite(r)
            if m.sum() < 4:
                out[n] = {"sesgo": None, "err_max": None, "motivo": "sin puntos comparables"}
                continue
            out[n] = {"sesgo": float(np.mean(r[m] - ref[m])),
                      "err_max": float(np.max(np.abs(r[m] - ref[m])))}
        except Exception as e:
            out[n] = {"sesgo": None, "err_max": None, "motivo": str(e)[:80]}
        if verbose:
            print("  %-16s %s" % (n, out[n]), flush=True)
    json.dump(out, open(ARCH, "w"), indent=1)
    return out


def cargar():
    if ARCH.exists():
        return json.load(open(ARCH, encoding="utf-8"))
    return {}


if __name__ == "__main__":
    calcular()
