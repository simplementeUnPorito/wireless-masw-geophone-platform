"""De la incertidumbre de c(f) a la banda de Vs(z), con las dos fuentes separadas.

POR QUE
-------
HALLAZGOS 10.2: la dispersion de Vs entre semillas de inversion es de 25 % a
190 % en casi todo el rango, mientras las corridas reportaban `vs_cv_med` de
0,5 a 1,7 %. Los dos numeros salen de cosas distintas y ninguno es la
incertidumbre que hay que publicar.

Hay DOS fuentes de incertidumbre y hasta ahora se median mezcladas o de a una:

  1. RUIDO DEL DATO. El bootstrap de golpes da B curvas c(f) distintas. Cada
     una invertida da un Vs(z) distinto. Esta es la incertidumbre que un
     revisor espera ver.
  2. NO UNICIDAD / OPTIMIZADOR. Con la MISMA curva, distintas semillas de la
     evolucion diferencial caen en perfiles distintos. Esto no es ruido del
     dato: es que el problema inverso no tiene solucion unica y el
     regularizador (monotonia, n_capas) no la fija del todo.

Reportar solo (2) subestima; reportar solo (1) esconde la no unicidad. Aca se
corre la grilla completa B x S y se descompone la varianza:

    Var_total = Var_entre_bootstrap + Var_entre_semillas
                (E_s[Var_b] y E_b[Var_s], estimadas por ANOVA de un factor)

La banda que se publica es la de Var_total, en percentiles y no en +-sigma:
la distribucion de Vs a profundidad fija no tiene por que ser simetrica y con
monotonia impuesta seguro no lo es.

LO QUE ESTO NO ARREGLA
----------------------
Nada de esto agrega soporte de profundidad. Por debajo de lambda_max/2 la
banda se angosta no porque el dato sepa, sino porque el regularizador manda.
Por eso se reporta ademas `z_informativa`: la profundidad donde la banda deja
de distinguirse de la banda A PRIORI (la que sale de invertir ruido puro con
los mismos limites). Si a 8 m la banda de datos es igual a la banda a priori,
a 8 m no se esta midiendo nada.
"""
from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import inversion as inv                                        # noqa: E402

from rutas_bench import CACHE
CACHE.mkdir(exist_ok=True)


# --------------------------------------------------------------- un trabajo
def _un_perfil(args):
    """Una inversion. Modulo-nivel para que sea picklable en Windows."""
    freqs, curvas, modos, kw, seed = args
    try:
        if modos is not None and len(modos) > 1:
            r = inv.invertir(freqs, curvas, modos=list(modos), seed=int(seed), **kw)
        else:
            r = inv.invertir(freqs, curvas[0], seed=int(seed), **kw)
    except Exception as exc:                                   # noqa: BLE001
        return {"ok": False, "motivo": "%s: %s" % (type(exc).__name__, str(exc)[:80])}
    if r.get("ok"):
        # solo lo necesario: los arrays grandes no se mandan de vuelta
        return {"ok": True, "h": np.asarray(r["h"], float), "vs": np.asarray(r["vs"], float),
                "misfit": float(r["misfit"]), "z_max": float(r["z_max"]),
                "lambda_max": float(r["lambda_max"]), "seed": int(seed)}
    return {"ok": False, "motivo": r.get("motivo", "no convergio")}


def ensamble(freqs, curvas_boot, *, modos=None, n_seeds=6, n_capas=5,
             monotono=True, maxiter=45, lam_reg=0.0, workers=None, verbose=True,
             **kw_inv):
    """Grilla completa B (curvas de bootstrap) x S (semillas del optimizador).

    `curvas_boot` es una lista de B elementos. Cada elemento es UNA curva
    (fundamental) o una lista de curvas (multimodo, alineada con `modos`).
    """
    kw = dict(n_capas=int(n_capas), monotono=bool(monotono), maxiter=int(maxiter),
              **kw_inv)
    if lam_reg:
        kw["lam_reg"] = float(lam_reg)
    trabajos = []
    for b, cb in enumerate(curvas_boot):
        cs = cb if isinstance(cb, (list, tuple)) else [cb]
        for s in range(int(n_seeds)):
            trabajos.append((np.asarray(freqs, float), [np.asarray(c, float) for c in cs],
                             modos, kw, s))
    if verbose:
        print("   ensamble: %d curvas x %d semillas = %d inversiones"
              % (len(curvas_boot), n_seeds, len(trabajos)), flush=True)
    t0 = time.time()
    w = workers if workers is not None else max(1, min(12, (len(trabajos) + 1) // 2))
    if w > 1:
        with ProcessPoolExecutor(max_workers=int(w)) as ex:
            res = list(ex.map(_un_perfil, trabajos, chunksize=1))
    else:
        res = [_un_perfil(t) for t in trabajos]
    if verbose:
        ok = sum(1 for r in res if r.get("ok"))
        print("   %d/%d convergieron en %.1f s (%d procesos)"
              % (ok, len(res), time.time() - t0, w), flush=True)
    # se devuelve con los indices (b, s) para poder descomponer la varianza
    salida = []
    k = 0
    for b in range(len(curvas_boot)):
        for s in range(int(n_seeds)):
            r = dict(res[k]); r["i_boot"] = b; r["i_seed"] = s
            salida.append(r)
            k += 1
    return salida


# ------------------------------------------------------------------- bandas
def _vs_en(perfil, zq):
    h, vs = perfil["h"], perfil["vs"]
    bordes = np.concatenate([[0.0], np.cumsum(h), [np.inf]])
    idx = np.clip(np.searchsorted(bordes, zq, side="right") - 1, 0, len(vs) - 1)
    return np.asarray(vs)[idx]


def bandas(perfiles, zq, *, percentiles=(5, 25, 50, 75, 95)):
    """Percentiles de Vs(z) y descomposicion de la varianza.

    Devuelve un dict con:
      p05..p95     la banda, por percentiles (no +-sigma: la distribucion no es
                   simetrica con monotonia impuesta)
      std_total    desvio total
      std_boot     componente por ruido del dato   (E_s[Var_b])
      std_seed     componente por no unicidad      (E_b[Var_s])
      frac_boot    std_boot^2 / std_total^2, cuanto de la incertidumbre viene
                   del dato y no del optimizador
    """
    ok = [p for p in perfiles if p.get("ok")]
    if len(ok) < 4:
        return {"n": len(ok)}
    V = np.array([_vs_en(p, zq) for p in ok])            # (n, nz)
    ib = np.array([p["i_boot"] for p in ok])
    isd = np.array([p["i_seed"] for p in ok])
    out = {"n": int(V.shape[0]), "zq": np.asarray(zq, float)}
    for q in percentiles:
        out["p%02d" % q] = np.percentile(V, q, axis=0)
    out["media"] = V.mean(axis=0)
    out["std_total"] = V.std(axis=0)

    # ANOVA de un factor sobre cada eje.
    # Var dentro de un mismo bootstrap (variando semilla) = no unicidad.
    # Var dentro de una misma semilla (variando bootstrap) = ruido del dato.
    def _media_de_varianzas(grupo):
        vs_ = []
        for g in np.unique(grupo):
            m = grupo == g
            if m.sum() >= 2:
                vs_.append(V[m].var(axis=0, ddof=1))
        return np.mean(vs_, axis=0) if vs_ else np.full(V.shape[1], np.nan)

    var_seed = _media_de_varianzas(ib)      # fijo el bootstrap, varia la semilla
    var_boot = _media_de_varianzas(isd)     # fijo la semilla, varia el bootstrap
    out["std_seed"] = np.sqrt(np.maximum(var_seed, 0))
    out["std_boot"] = np.sqrt(np.maximum(var_boot, 0))
    with np.errstate(all="ignore"):
        tot = np.maximum(var_seed + var_boot, 1e-12)
        out["frac_boot"] = var_boot / tot
        out["cv_total"] = out["std_total"] / np.maximum(out["media"], 1e-9)
    out["misfit_med"] = float(np.median([p["misfit"] for p in ok]))
    return out


def banda_a_priori(freqs, zq, *, n_capas=5, monotono=True, n_muestras=200,
                   vs_min=40.0, vs_max=600.0, z_max=None, seed=0):
    """Banda que sale SOLO de los limites del optimizador, sin usar el dato.

    Se muestrea el espacio de parametros con la misma parametrizacion que usa
    `invertir` (incluida la monotonia) y se evalua Vs(z). Es la referencia
    contra la cual una banda de datos tiene que ser mas angosta para que se
    pueda decir que el dato aporto algo.
    """
    rng = np.random.default_rng(seed)
    z_max = float(z_max if z_max is not None else max(np.max(zq), 1.0))
    V = np.zeros((int(n_muestras), len(zq)))
    for i in range(int(n_muestras)):
        fr = rng.random(n_capas - 1) + 1e-3
        h = fr / fr.sum() * z_max
        if monotono:
            crudo = np.concatenate([[rng.uniform(vs_min, vs_max)],
                                    rng.uniform(0, vs_max - vs_min, n_capas - 1)])
            vs = np.cumsum(np.abs(crudo))
        else:
            vs = rng.uniform(vs_min, vs_max, n_capas)
        V[i] = _vs_en({"h": h, "vs": vs}, zq)
    return {"media": V.mean(axis=0), "std": V.std(axis=0),
            "p05": np.percentile(V, 5, axis=0), "p95": np.percentile(V, 95, axis=0)}


def z_informativa(bnd, prior, *, factor=0.6):
    """Profundidad hasta la cual la banda de datos es mas angosta que la a priori.

    `factor` es cuanto mas angosta tiene que ser para contar. 0,6 significa que
    el dato tiene que haber reducido el desvio al 60 % del a priori. Se devuelve
    la ULTIMA profundidad contigua desde arriba que cumple: un punto aislado
    profundo que casualmente cumple no es informacion.
    """
    zq = np.asarray(bnd["zq"], float)
    razon = np.asarray(bnd["std_total"], float) / np.maximum(np.asarray(prior["std"], float), 1e-9)
    ok = razon <= float(factor)
    if not ok.any() or not ok[0]:
        return float("nan"), razon
    k = 0
    while k + 1 < ok.size and ok[k + 1]:
        k += 1
    return float(zq[k]), razon


# ------------------------------------------------------------- comparaciones
def comparar_configuraciones(freqs, curvas_boot, zq, configs, *, n_seeds=5,
                             verbose=True):
    """Corre el ensamble para varias configuraciones de inversion y resume.

    `configs` es una lista de dicts con las claves de `ensamble`, mas un
    "nombre". Devuelve una lista de filas comparables.
    """
    filas = []
    for cfg in configs:
        nombre = cfg.get("nombre", json.dumps(cfg, sort_keys=True))
        if verbose:
            print("\n>> %s" % nombre, flush=True)
        t0 = time.time()
        c_use = curvas_boot
        modos = cfg.get("modos")
        if modos is not None and len(modos) > 1:
            # el llamador tiene que haber pasado listas de curvas por bootstrap
            if not isinstance(curvas_boot[0], (list, tuple)):
                if verbose:
                    print("   salteada: multimodo pedido pero solo hay curva fundamental",
                          flush=True)
                continue
            c_use = [list(cb)[:len(modos)] for cb in curvas_boot]
        elif isinstance(curvas_boot[0], (list, tuple)):
            c_use = [cb[0] for cb in curvas_boot]
        try:
            ps = ensamble(freqs, c_use, modos=modos,
                          n_seeds=n_seeds, n_capas=cfg.get("n_capas", 5),
                          monotono=cfg.get("monotono", True),
                          maxiter=cfg.get("maxiter", 45),
                          lam_reg=cfg.get("lam_reg", 0.0), verbose=verbose)
        except Exception as exc:                               # noqa: BLE001
            filas.append({"nombre": nombre, "estado": "error",
                          "error": "%s: %s" % (type(exc).__name__, str(exc)[:120])})
            continue
        b = bandas(ps, zq)
        if b.get("n", 0) < 4:
            filas.append({"nombre": nombre, "estado": "sin ensamble", "n": b.get("n", 0)})
            continue
        prior = banda_a_priori(freqs, zq, n_capas=cfg.get("n_capas", 5),
                               monotono=cfg.get("monotono", True),
                               z_max=float(np.max(zq)))
        z_inf, razon = z_informativa(b, prior)
        fila = {
            "nombre": nombre, "estado": "ok",
            "n_capas": cfg.get("n_capas", 5), "monotono": int(cfg.get("monotono", True)),
            "modos": len(modos) if modos else 1, "lam_reg": cfg.get("lam_reg", 0.0),
            "n_perfiles": b["n"], "misfit_med_pct": round(100 * b["misfit_med"], 3),
            "cv_med_pct": round(100 * float(np.nanmedian(b["cv_total"])), 2),
            "std_med": round(float(np.nanmedian(b["std_total"])), 1),
            "frac_dato_med": round(float(np.nanmedian(b["frac_boot"])), 3),
            "z_informativa_m": round(z_inf, 2) if np.isfinite(z_inf) else np.nan,
            "razon_prior_med": round(float(np.nanmedian(razon)), 3),
            "segundos": round(time.time() - t0, 1),
            "_banda": b, "_prior": prior, "_razon": razon,
        }
        filas.append(fila)
        if verbose:
            print("   CV %.1f%% | misfit %.2f%% | %.0f%% de la incertidumbre viene del DATO"
                  " | informativa hasta %.1f m"
                  % (fila["cv_med_pct"], fila["misfit_med_pct"],
                     100 * fila["frac_dato_med"], fila["z_informativa_m"]), flush=True)
    return filas


def tabla(filas):
    ok = [f for f in filas if f.get("estado") == "ok"]
    if not ok:
        print("sin filas validas")
        return
    print()
    print("=" * 112)
    print("%-30s %6s %6s %6s %9s %8s %9s %8s" %
          ("configuracion", "capas", "modos", "monot", "misfit%", "CV%", "z_inf[m]", "%dato"))
    print("=" * 112)
    for f in sorted(ok, key=lambda x: (-(x["z_informativa_m"] if np.isfinite(x["z_informativa_m"]) else -1),
                                       x["misfit_med_pct"])):
        print("%-30s %6d %6d %6d %9.2f %8.1f %9s %8.0f" %
              (f["nombre"][:30], f["n_capas"], f["modos"], f["monotono"],
               f["misfit_med_pct"], f["cv_med_pct"],
               ("%.1f" % f["z_informativa_m"]) if np.isfinite(f["z_informativa_m"]) else "-",
               100 * f["frac_dato_med"]))
