"""Busqueda combinatoria por etapas con poda.

Etapa 1  ablacion: se varia UNA etapa por vez desde un default razonable.
         Mide la contribucion marginal de cada bloque sin explotar el espacio.
Etapa 2  cartesiano SOLO entre las mejores opciones de cada etapa. Aca aparecen
         las sinergias y antagonismos, que la ablacion no puede ver.
Etapa 3  finalistas con ensamble: bootstrap de c(f) e inversion multi-semilla,
         de donde salen la incertidumbre de Vs(z) y la profundidad confiable.

Todo se persiste con una fila por experimento; las corridas no se sobrescriben
porque el nombre del CSV lleva la etapa y el tag.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import combinatoria as cb, pipeline as pl                     # noqa: E402
import imaging, mute as mute_mod, picking, stacks, whitening  # noqa: E402
import transforms_extra as tx                                 # noqa: E402

from rutas_bench import CACHE

TRANSFORMADAS = sorted(pl.TRANSFORMADAS)

ETAPAS = [
    cb.Etapa("preset", ["core", "largo"], "core"),
    cb.Etapa("align", ["trigger", "fine"], "fine"),
    cb.Etapa("stack", list(stacks.REGISTRY), "mean"),
    cb.Etapa("polaridad", ["off", "conf", "siempre"], "off"),
    cb.Etapa("mute", list(mute_mod.PRESETS), "pre"),
    cb.Etapa("blanqueo", list(whitening.PRESETS), "off"),
    cb.Etapa("apertura", list(pl.APERTURAS), "completa"),
    cb.Etapa("transformada", TRANSFORMADAS, "park"),
    cb.Etapa("picker", list(pl.PICKERS), "dp"),
    cb.Etapa("n_capas", [3, 4, 5, 6, 8], 5),
    cb.Etapa("monotono", [True, False], True),
    cb.Etapa("modos", [1, 2, 3], 1),
]

BASE = {e.nombre: e.default for e in ETAPAS}


def _eval_rapido(cfg, seed):
    return pl.evaluar(cfg, seed, con_inversion=True, n_boot=0, maxiter_inv=35)


def _eval_medio(cfg, seed):
    m = pl.evaluar(cfg, seed, con_inversion=True, n_boot=8, maxiter_inv=45)
    m["score"] = pl.score(m, cfg)
    return m


def _eval_final(cfg, seed):
    m = pl.evaluar_con_ensamble(cfg, seed, n_boot=15, n_seeds_inv=4, maxiter_inv=60)
    m["score"] = pl.score(m, cfg)
    return {k: v for k, v in m.items() if not k.startswith("_")}


def etapa1(tag="e1", verbose=True):
    """Ablacion: un factor por vez."""
    configs = cb.expandir(ETAPAS, variar=[e.nombre for e in ETAPAS], base=BASE)
    if verbose:
        print("=== ETAPA 1: ablacion, %d configuraciones ===" % len(configs), flush=True)

    def ev(cfg, seed):
        m = _eval_rapido(cfg, seed)
        m["score"] = pl.score(m, cfg)
        return m

    reg = cb.ejecutar(configs, ev, tag=tag, verbose=verbose)
    p = reg.guardar()
    if verbose:
        print("-> %s" % p, flush=True)
    return reg


# Etapas que se cruzan en la etapa 2. El resto queda fijo en su mejor opcion de
# la etapa 1: cruzar las doce da 46656 combinaciones (27 dias a 53 s cada una),
# y la mayoria no interactua entre si. Estas seis son las que pueden generar
# sinergia o antagonismo real.
ETAPAS_CRUCE = ["transformada", "stack", "apertura", "blanqueo", "picker", "polaridad"]
MAX_CONFIGS_E2 = 420


def etapa2(reg1, tag="e2", top_por_etapa=2, verbose=True, max_configs=MAX_CONFIGS_E2):
    """Cartesiano entre las mejores opciones de las etapas que interactuan."""
    mejores = cb.mejores_por_etapa(reg1.filas, ETAPAS, por="score", top=None)
    fijas = {}
    etapas2 = []
    for e in ETAPAS:
        rank = mejores.get(e.nombre, [])
        if e.nombre in ETAPAS_CRUCE:
            opts = [o for o, _, _ in rank[:top_por_etapa]] or [str(e.default)]
            tipado = [next((x for x in e.opciones if str(x) == o), o) for o in opts]
            etapas2.append(cb.Etapa(e.nombre, tipado, e.default))
        else:
            mejor = rank[0][0] if rank else str(e.default)
            fijas[e.nombre] = next((x for x in e.opciones if str(x) == mejor), e.default)
    # `modos` no se fija por score: extraer mas modos sin inversion multimodo es
    # redundante por definicion y dejaria TODAS las combinaciones excluidas.
    # El multimodo se prueba aparte, con inv_multimodo activado.
    fijas["modos"] = 1
    fijas.pop("inv_multimodo", None)
    configs = cb.expandir(etapas2, variar=None)
    configs = [{**fijas, **c} for c in configs]
    # variante multimodo de las mejores: se agregan explicitamente
    multim = []
    for c in configs[:12]:
        if c.get("picker") == "kalman":
            continue
        multim.append({**c, "modos": 2, "inv_multimodo": True})
    configs = configs + multim
    if len(configs) > max_configs:
        rs = np.random.default_rng(0)
        idx = rs.choice(len(configs), size=max_configs, replace=False)
        configs = [configs[i] for i in sorted(idx)]
    if verbose:
        print("\n=== ETAPA 2: cartesiano de supervivientes, %d configuraciones ===" % len(configs),
              flush=True)
        for e in etapas2:
            print("   cruza  %-13s %s" % (e.nombre, [str(o) for o in e.opciones]), flush=True)
        print("   fijas  %s" % {k: str(v) for k, v in fijas.items()}, flush=True)
    reg = cb.ejecutar(configs, _eval_medio, tag=tag, verbose=verbose)
    p = reg.guardar()
    if verbose:
        print("-> %s" % p, flush=True)
    return reg


def etapa3(reg2, tag="e3", n_final=6, verbose=True):
    """Finalistas con ensamble completo."""
    top = cb.podar(reg2.filas, por="score", quedarse=0.15, minimo=n_final)
    configs = []
    for f in top[:n_final]:
        cfg = {e.nombre: f[e.nombre] for e in ETAPAS if e.nombre in f}
        configs.append(cfg)
    if verbose:
        print("\n=== ETAPA 3: %d finalistas con bootstrap e inversion multi-semilla ==="
              % len(configs), flush=True)
    reg = cb.ejecutar(configs, _eval_final, tag=tag, verbose=verbose)
    p = reg.guardar()
    if verbose:
        print("-> %s" % p, flush=True)
    return reg


def cargar_reg(tag):
    """Reconstruye un Registro desde el CSV de una corrida anterior."""
    import csv as _csv
    path = CACHE / ("experimentos_%s.csv" % tag)
    if not path.exists():
        return None
    reg = cb.Registro(tag)
    for row in _csv.DictReader(open(path, encoding="utf-8")):
        f = {}
        for k, v in row.items():
            if v in ("", None):
                continue
            try:
                f[k] = float(v) if ("." in v or "e" in v.lower()) and v.replace(".", "").replace("-", "").replace("e", "").isdigit() else (int(v) if v.lstrip("-").isdigit() else v)
            except Exception:
                f[k] = v
        reg.agregar(f)
    return reg


SUFIJO = "v2"   # los resultados anteriores no se pisan


def main():
    t0 = time.time()
    r1 = cargar_reg("e1_" + SUFIJO)
    if r1 is None:
        r1 = etapa1(tag="e1_" + SUFIJO)
    else:
        print("=== ETAPA 1 reutilizada: %d filas ===" % len(r1.filas), flush=True)
    r2 = etapa2(r1, tag="e2_" + SUFIJO)
    r3 = etapa3(r2, tag="e3_" + SUFIJO)
    # interacciones sobre la etapa 2, que es donde hay cruces
    pares = [("transformada", "blanqueo"), ("transformada", "stack"),
             ("transformada", "apertura"), ("picker", "transformada"),
             ("polaridad", "transformada"), ("mute", "transformada")]
    inter = {}
    for a, b in pares:
        d = cb.interacciones(r2.filas, a, b, por="score")
        top = sorted(d.items(), key=lambda kv: -abs(kv[1]["residuo"]))[:6]
        inter["%s x %s" % (a, b)] = [
            {"a": k[0], "b": k[1], **v} for k, v in top]
    json.dump(inter, open(CACHE / "interacciones.json", "w"), indent=1, default=float)
    print("\ninteracciones -> cache/interacciones.json")
    print("TOTAL %.1f min" % ((time.time() - t0) / 60))


if __name__ == "__main__":
    main()
