"""Ensamble de curvas c(f) por bootstrap de golpes, cacheado en disco.

Es la entrada de `inversion_bandas`. Se separa del pipeline porque es la parte
CARA (una imagen de dispersion por remuestreo) y porque una vez calculada se
reutiliza para todas las comparaciones de inversion: numero de capas,
monotonia, multimodo, regularizacion. Recalcularla en cada comparacion
multiplicaria el costo por diez sin agregar informacion.

El remuestreo es sobre GOLPES dentro de cada offset (lo que hace
`bootstrap.build_from` con un rng), no sobre offsets: quitar offsets es otra
prueba distinta (leave-one-out) y mide otra cosa.
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import bootstrap as bs, mute as mute_mod, pipeline as pl      # noqa: E402
import polaridad, whitening                                   # noqa: E402
from geophone_scope.masw_dispersion import common_finite_window   # noqa: E402

from rutas_bench import CACHE
CACHE.mkdir(exist_ok=True)

SUB = None          # se llena perezosamente desde buscar_fino


def _rango(cfg):
    global SUB
    if cfg.get("sub"):
        if SUB is None:
            import buscar_fino as bf
            SUB = bf.SUB
        if cfg["sub"] in SUB:
            return SUB[cfg["sub"]]
        lo, hi = str(cfg["sub"]).split("-")
        return float(lo), float(hi)
    return pl.APERTURAS[cfg.get("apertura", "completa")]


def _clave(cfg, n_boot, n_modos):
    d = {k: cfg.get(k) for k in sorted(cfg)}
    d["_n_boot"] = int(n_boot); d["_n_modos"] = int(n_modos)
    h = hashlib.sha1(json.dumps(d, sort_keys=True, default=str).encode()).hexdigest()[:12]
    return CACHE / ("curvas_boot_%s.npz" % h)


def generar(cfg, *, n_boot=24, n_modos=1, seed=0, verbose=True, forzar=False):
    """B curvas c(f) por remuestreo de golpes. Devuelve un dict con:

      curvas   (n_boot, n_modos, n_f)  las curvas del bootstrap
      base     (n_modos, n_f)           la curva del gather completo (sin remuestrear)
      m_inv    (n_f,) bool              puntos invertibles de la curva base
      dx, L, res                        geometria real del sub-arreglo
    """
    p = _clave(cfg, n_boot, n_modos)
    if p.exists() and not forzar:
        z = np.load(p, allow_pickle=True)
        if verbose:
            print("   curvas de bootstrap desde cache: %s" % p.name, flush=True)
        return {k: z[k] for k in z.files}

    lo, hi = _rango(cfg)
    per, tg, fs = pl.preparar(cfg.get("preset", "core"), cfg.get("align", "fine"))
    sub = {d: v for d, v in per.items() if lo - 1e-6 <= d <= hi + 1e-6}
    if len(sub) < 5:
        raise ValueError("el sub-arreglo %s deja %d offsets" % (cfg.get("sub"), len(sub)))
    rng = np.random.default_rng(int(seed))
    fn_tx = pl.TRANSFORMADAS[cfg["transformada"]]
    kw_tx = pl._kwargs_transformada(cfg)

    def _una(rng_o_none):
        G, off = bs.build_from(sub, tg, fs, cfg.get("stack", "mean"), rng=rng_o_none)
        if cfg.get("polaridad", "off") != "off":
            cmin = 0.0 if cfg["polaridad"] == "siempre" else 0.4
            sg, _ = polaridad.detect_offset_polarity(G, tg, off, conf_min=cmin)
            G = polaridad.apply_signs(G, sg)
        if cfg.get("mute", "off") != "off":
            G = mute_mod.apply_mask(G, mute_mod.build_mask(tg, off, **mute_mod.PRESETS[cfg["mute"]]))
        if cfg.get("blanqueo", "off") != "off":
            G = whitening.whiten(G, fs, **whitening.PRESETS[cfg["blanqueo"]])
        t, m = common_finite_window(tg, G, t_min=0.0)
        t, m = pl.recortar_ventana(t, m, fs, cfg)
        A = fn_tx(m.T, off, fs, pl.CG, pl.FG, **kw_tx)
        res, dx, L = pl.mascara_resoluble(off)
        c = pl.curvas_por_modo(A, cfg, n_modos, res=res)
        return np.array(c), res, dx, L

    t0 = time.time()
    base, res, dx, L = _una(None)
    dt = time.time() - t0
    if verbose:
        print("   imagen base %.1f s -> %d remuestreos ~ %.1f min"
              % (dt, n_boot, n_boot * dt / 60), flush=True)
    curvas = []
    for i in range(int(n_boot)):
        try:
            c, _, _, _ = _una(rng)
        except Exception as exc:                                # noqa: BLE001
            if verbose:
                print("   remuestreo %d fallo: %s" % (i, str(exc)[:70]), flush=True)
            continue
        curvas.append(c)
        if verbose and (i + 1) % 5 == 0:
            print("   %d/%d  (%.1f min)" % (i + 1, n_boot, (time.time() - t0) / 60), flush=True)
    curvas = np.array(curvas) if curvas else np.zeros((0, n_modos, pl.FG.size))
    m_inv = pl.puntos_invertibles(base[0], cfg, dx=dx, L=L)
    out = {"curvas": curvas, "base": base, "m_inv": m_inv,
           "dx": np.array(dx), "L": np.array(L), "fg": pl.FG,
           "cfg": np.array(json.dumps(cfg, sort_keys=True, default=str))}
    np.savez_compressed(p, **out)
    if verbose:
        print("   -> %s  (%d curvas, %.1f min)" % (p.name, curvas.shape[0],
                                                   (time.time() - t0) / 60), flush=True)
    return out


def preparar_para_inversion(d, *, n_modos=1, usar_mascara_propia=False):
    """Curvas listas para invertir: recortadas a los puntos invertibles.

    `usar_mascara_propia=False` aplica a TODAS las curvas del bootstrap la
    mascara de puntos invertibles de la curva BASE. Es lo correcto para
    propagar incertidumbre: si cada remuestreo eligiera su propio tramo, la
    banda mezclaria dos cosas (variacion de c y variacion del tramo elegido) y
    no seria interpretable. La opcion True existe para medir justamente cuanto
    de la incertidumbre viene de que el tramo se mueve.
    """
    fg = np.asarray(d["fg"], float)
    # m_inv se RECALCULA desde la curva base y no se lee del cache. El cache
    # guarda las curvas, que son lo caro; la mascara de puntos invertibles es
    # instantanea y cambia cada vez que se endurece un borde (paso con la
    # novena cara de la trampa). Leerla del npz habria hecho que corridas
    # posteriores a la correccion siguieran usando la mascara vieja sin que se
    # notara.
    import pipeline as _pl
    try:
        m = _pl.puntos_invertibles(np.asarray(d["base"], float)[0], {},
                                   dx=float(d["dx"]), L=float(d["L"]))
    except Exception:
        m = np.asarray(d["m_inv"], bool)
    curvas = np.asarray(d["curvas"], float)
    base = np.asarray(d["base"], float)
    salida = []
    for b in range(curvas.shape[0]):
        cs = []
        for k in range(min(int(n_modos), curvas.shape[1])):
            c = curvas[b, k]
            if usar_mascara_propia and k == 0:
                import pipeline as _pl
                mm = _pl.puntos_invertibles(c, {}, dx=float(d["dx"]), L=float(d["L"]))
            else:
                mm = m
            cs.append(np.where(mm, c, np.nan))
        salida.append(cs if int(n_modos) > 1 else [cs[0]])
    base_l = [np.where(m, base[k], np.nan) for k in range(min(int(n_modos), base.shape[0]))]
    return fg, salida, base_l, m


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--sub", default="22-42")
    ap.add_argument("--transformada", default="cwt_stockwell")
    ap.add_argument("--picker", default="dp")
    ap.add_argument("--n-boot", type=int, default=24)
    ap.add_argument("--n-modos", type=int, default=2)
    a = ap.parse_args()
    cfg = dict(preset="largo", align="trigger", stack="mean", mute="vel",
               blanqueo="off", polaridad="off", transformada=a.transformada,
               picker=a.picker, modos=a.n_modos, sub=a.sub)
    d = generar(cfg, n_boot=a.n_boot, n_modos=a.n_modos)
    print("curvas:", np.asarray(d["curvas"]).shape, "puntos invertibles:",
          int(np.asarray(d["m_inv"]).sum()))
