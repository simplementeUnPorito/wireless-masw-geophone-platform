"""Etapa 4: barrido fino de parametros continuos en la region prometedora.

La busqueda por etapas solo cruza opciones DISCRETAS. Aca se afinan los
parametros que quedaron fijos en su default:

  - sub-arreglo: la etapa `apertura` tenia cuatro opciones fijas y el mejor
    resultado del benchmark salio justo de ahi (el lejano solo dio 13,2 m
    contra 10,0 m del completo), asi que merece un barrido propio.
  - n_capas y monotonia de la inversion.
  - parametros de la transformada ganadora (mu del PWS, n_cycles de la CWT,
    lam del sparse).
  - variantes de inversion: fundamental / multimodal / espectro completo.

Sobre los finalistas se corre ademas leave-one-out por offset, que el bootstrap
no cubre: mide cuanto depende el resultado de un solo punto del tendido.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import combinatoria as cb, pipeline as pl                    # noqa: E402
import bootstrap as bs, inversion as inv                     # noqa: E402
import inversion_avanzada as ia                              # noqa: E402

from rutas_bench import CACHE

# Sub-arreglos a barrer: se generan por (offset inicial, longitud) para cubrir
# el tendido de forma sistematica en vez de con cuatro opciones a mano.
def subarreglos(paso=4.0, largos=(16.0, 20.0, 24.0, 28.0, 32.0, 40.0)):
    out = {}
    for L in largos:
        lo = 10.0
        while lo + L <= 50.0 + 1e-6:
            out["%.0f-%.0f" % (lo, lo + L)] = (lo, lo + L)
            lo += paso
    out["10-50"] = (10.0, 50.0)
    return out


SUB = subarreglos()


def evaluar_sub(cfg, seed=0, *, n_boot=6, maxiter_inv=40):
    """Como pipeline.evaluar pero con el sub-arreglo dado por rango explicito."""
    lo, hi = SUB[cfg["sub"]]
    guardado = dict(pl.APERTURAS)
    pl.APERTURAS["_fino"] = (lo, hi)
    try:
        c = dict(cfg)
        c["apertura"] = "_fino"
        m = pl.evaluar(c, seed, con_inversion=True, n_boot=n_boot,
                       maxiter_inv=maxiter_inv)
        m["score"] = pl.score(m, c)
        return m
    finally:
        pl.APERTURAS.clear()
        pl.APERTURAS.update(guardado)


def etapa4_subarreglos(base, tag="e4_sub", verbose=True):
    configs = [{**base, "sub": k} for k in SUB]
    if verbose:
        print("=== ETAPA 4a: %d sub-arreglos ===" % len(configs), flush=True)
    reg = cb.ejecutar(configs, evaluar_sub, tag=tag, verbose=verbose)
    reg.guardar()
    return reg


PARAMS = {
    "park": {},
    "pws_mu1": {"mu": [0.25, 0.5, 1.0, 1.5, 2.0]},
    # n_cycles NO aplica a la S-transform: define su ventana como sigma_t = 1/f
    # por construccion. Barrerlo ahi daria resultados identicos y solo gastaria
    # tiempo, asi que va sobre el Morlet.
    "cwt_morlet": {"n_cycles": [4.0, 6.0, 8.0]},
    "cwt_stockwell": {},
    "sparse_l1": {"lam": [0.002, 0.005, 0.01, 0.02]},
    "fdbf": {"diagonal_loading": [0.003, 0.01, 0.03]},
}


def etapa4_params(base, tag="e4_par", verbose=True):
    """Barrido de parametros de la transformada, inyectados por kwargs."""
    configs = []
    for tr, grid in PARAMS.items():
        if not grid:
            configs.append({**base, "transformada": tr})
            continue
        for k, vals in grid.items():
            for v in vals:
                configs.append({**base, "transformada": tr, "param_%s" % k: v})
    if verbose:
        print("\n=== ETAPA 4b: %d combinaciones de parametros ===" % len(configs), flush=True)

    def ev(cfg, seed):
        return evaluar_sub(cfg, seed, n_boot=5)

    reg = cb.ejecutar(configs, ev, tag=tag, verbose=verbose)
    reg.guardar()
    return reg


def leave_one_out(cfg, *, seed=0, maxiter_inv=45, verbose=True):
    """Quita un offset entero por vez y mide cuanto se mueve c(f) y Vs(z).

    Es distinto del bootstrap: el bootstrap remuestrea GOLPES dentro de cada
    offset, esto quita un PUNTO DEL TENDIDO. Un pipeline que depende de un solo
    offset no es defendible por mucho que su bootstrap sea bueno.
    """
    lo, hi = SUB.get(cfg.get("sub"), pl.APERTURAS.get(cfg.get("apertura", "completa")))
    per, tg, fs = pl.preparar(cfg.get("preset", "core"), cfg.get("align", "fine"))
    sub = {d: v for d, v in per.items() if lo - 1e-6 <= d <= hi + 1e-6}
    curvas, perfiles = [], []
    for quitar in [None] + sorted(sub):
        s2 = {d: v for d, v in sub.items() if d != quitar}
        if len(s2) < 5:
            continue
        G, off = bs.build_from(s2, tg, fs, cfg.get("stack", "mean"))
        try:
            A, _ = pl.imagen(cfg, G, off, tg, fs)
        except Exception:
            continue
        res, dx, L = pl.mascara_resoluble(off)
        r = pl.aplicar_picker(A, cfg, res)
        curvas.append(r)
        m = pl.puntos_invertibles(r, cfg, dx=dx, L=L)
        if m.sum() >= 6:
            p = inv.invertir(pl.FG, np.where(m, r, np.nan),
                             n_capas=int(cfg.get("n_capas", 5)),
                             monotono=bool(cfg.get("monotono", True)),
                             seed=seed, maxiter=maxiter_inv)
            if p.get("ok"):
                perfiles.append(p)
    C = np.array(curvas) if curvas else np.zeros((0, pl.FG.size))
    banda = (pl.FG >= 12) & (pl.FG <= 30)
    with np.errstate(all="ignore"):
        loo_c = float(np.nanmedian(np.nanstd(C, axis=0)[banda])) if C.size else np.nan
    zq = np.linspace(0.2, 12.0, 40)
    mv = inv.metricas_vs(perfiles, zq) if len(perfiles) >= 2 else {"vs_cv_med": np.nan}
    out = {"loo_c_std": loo_c, "loo_vs_cv": float(mv.get("vs_cv_med", np.nan)),
           "loo_n": len(perfiles)}
    if verbose:
        print("   leave-one-out: c(f) std=%.2f m/s | Vs CV=%.1f%% | %d perfiles"
              % (loo_c, 100 * out["loo_vs_cv"] if np.isfinite(out["loo_vs_cv"]) else float("nan"),
                 out["loo_n"]), flush=True)
    return out


def comparar_inversiones(cfg, *, seeds=(0, 1, 2), verbose=True):
    """fundamental vs multimodal vs espectro completo sobre datos REALES."""
    lo, hi = SUB.get(cfg.get("sub"), pl.APERTURAS.get(cfg.get("apertura", "completa")))
    per, tg, fs = pl.preparar(cfg.get("preset", "core"), cfg.get("align", "fine"))
    sub = {d: v for d, v in per.items() if lo - 1e-6 <= d <= hi + 1e-6}
    G, off = bs.build_from(sub, tg, fs, cfg.get("stack", "mean"))
    A, _ = pl.imagen(cfg, G, off, tg, fs)
    res, dx, L = pl.mascara_resoluble(off)
    curvas = ia.separar_modos(A, pl.FG, pl.CG, res, n_modos=2)
    m = pl.puntos_invertibles(curvas[0], cfg, dx=dx, L=L)
    if m.sum() < 6:
        return {"error": "menos de 6 puntos invertibles"}
    c0 = np.where(m, curvas[0], np.nan)
    zq = np.linspace(0.2, 12.0, 40)
    out = {}
    for nombre, fn in [
        ("fundamental", lambda s: inv.invertir(pl.FG, c0, n_capas=5, seed=s, maxiter=50)),
        ("multimodal", (lambda s: ia.invertir_multimodal(
            pl.FG, [c0, np.where(np.isfinite(curvas[1]), curvas[1], np.nan)],
            modos=(0, 1), n_capas=5, seed=s, maxiter=50)) if len(curvas) > 1 else None),
        ("espectro", lambda s: ia.invertir_espectro(A, pl.FG, pl.CG, n_capas=5, seed=s,
                                                    maxiter=35)),
    ]:
        if fn is None:
            continue
        t0 = time.time()
        ps = [fn(s) for s in seeds]
        ok = [p for p in ps if p.get("ok")]
        if not ok:
            out[nombre] = {"ok": 0}
            continue
        mv = inv.metricas_vs(ok, zq)
        out[nombre] = {"ok": 1, "misfit": float(np.mean([p["misfit"] for p in ok])),
                       "vs_cv": float(mv.get("vs_cv_med", np.nan)),
                       "vs_1_3_6": [float(x) for x in np.interp([1, 3, 6], zq, mv["vs_med"])]
                       if "vs_med" in mv else None,
                       "seg": round(time.time() - t0, 1)}
        if verbose:
            d = out[nombre]
            print("   %-13s misfit=%.4f  CV Vs=%.1f%%  Vs(1,3,6 m)=%s  (%.0fs)"
                  % (nombre, d["misfit"],
                     100 * d["vs_cv"] if np.isfinite(d["vs_cv"]) else float("nan"),
                     np.round(d["vs_1_3_6"], 0) if d["vs_1_3_6"] else None, d["seg"]), flush=True)
    return out


def main():
    t0 = time.time()
    base = dict(preset="largo", align="trigger", stack="mean", mute="vel",
                blanqueo="off", polaridad="off", transformada="park",
                picker="dp", modos=1, n_capas=5, monotono=True)
    r_sub = etapa4_subarreglos(base)
    mejores = cb.podar(r_sub.filas, por="score", quedarse=0.2, minimo=3)
    print("\nmejores sub-arreglos: %s" % [f["sub"] for f in mejores[:5]], flush=True)
    if mejores:
        base["sub"] = mejores[0]["sub"]
    r_par = etapa4_params(base)

    finalistas = cb.podar(r_par.filas + r_sub.filas, por="score", quedarse=0.1, minimo=3)
    print("\n=== ETAPA 5: leave-one-out y variantes de inversion sobre finalistas ===",
          flush=True)
    resumen = []
    # Reconstruccion COMPLETA de la configuracion. Antes se copiaban solo las
    # claves de `base`, asi que los `param_*` se perdian y tres finalistas que
    # solo diferian en un parametro quedaban como tres cfg identicas: el
    # leave-one-out y la comparacion de inversiones se corrian tres veces sobre
    # exactamente lo mismo (asi salio finalistas.json con la entrada repetida).
    _no_cfg = {"estado", "error", "score", "seed", "runtime_s"}
    _vistas, _cfgs = set(), []
    for f in finalistas:
        cfg = {k: v for k, v in f.items()
               if (k in base or k == "sub" or k.startswith("param_")) and k not in _no_cfg}
        cfg.setdefault("sub", base.get("sub"))
        cfg.setdefault("transformada", "park")
        clave = tuple(sorted((k, str(v)) for k, v in cfg.items()))
        if clave in _vistas:
            continue
        _vistas.add(clave)
        _cfgs.append((cfg, f))
        if len(_cfgs) >= 3:
            break
    for cfg, f in _cfgs:
        print("\n%s" % {k: cfg.get(k) for k in ("sub", "transformada", "picker", "stack")}, flush=True)
        loo = leave_one_out(cfg)
        inv_cmp = comparar_inversiones(cfg)
        resumen.append({"cfg": cfg, "score": f.get("score"), "loo": loo,
                        "inversiones": inv_cmp})
    json.dump(resumen, open(CACHE / "finalistas.json", "w"), indent=1, default=float)
    print("\n-> cache/finalistas.json")
    print("TOTAL %.1f min" % ((time.time() - t0) / 60))


if __name__ == "__main__":
    main()
