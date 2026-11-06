"""Banco de pruebas de PICKERS con verdad conocida.

Por que existe: el primer test contra un sintetico limpio dio que el DP le gana
a todas las variantes de Kalman (RMSE 1,33 contra 2,84-5,44 m/s). Ese resultado
no dice nada util, porque en una imagen con una sola rama gaussiana y buen SNR
el DP no tiene motivo para fallar y cualquier suavizado solo puede empeorar.

La pregunta real es otra: EN QUE REGIMEN falla el DP, y ahi el Kalman ayuda o
no. Asi que el banco genera seis patologias con verdad conocida, cada una
apuntando a un modo de falla distinto:

  limpio          control: una rama, buen SNR. El DP tiene que ganar.
  ruido_alto      SNR bajo uniforme.
  modo_fuerte     el modo superior es MAS fuerte que el fundamental en una
                  banda. Es el salto de modo clasico y la falla tipica del DP.
  hueco           una banda sin energia en el medio. Mide si el picker inventa.
  piso_alto       piso de fondo alto (el 1/sqrt(N) de la CWT). Mide si el
                  picker se engancha al piso.
  cruce           los dos modos se acercan hasta casi tocarse.

Y para cada regimen se mide, ademas del error contra la verdad:

  cobertura       fraccion de frecuencias con punto valido. Un picker que
                  censura todo tiene RMSE excelente y no sirve.
  energia         energia normalizada de la imagen sobre la curva elegida.
  error_ponderado RMSE / sqrt(cobertura): castiga ganar por censura.

Esa ultima es la metrica de decision. Sin ella, subir `snr_min` hasta borrar
todas las frecuencias dificiles gana el banco sin medir nada, que es
exactamente la trampa que este benchmark ya encontro ocho veces.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import picking                                       # noqa: E402
import picking_kf as pkf                             # noqa: E402

from rutas_bench import CACHE
CACHE.mkdir(exist_ok=True)

FG = np.arange(6.0, 50.01, 0.5)
CG = np.arange(40.0, 300.01, 1.0)


# --------------------------------------------------------------------- datos
def c_fundamental(f):
    """Rama fundamental sintetica, con la forma del dato real de Canchita:
    ~170 m/s a 7 Hz cayendo a una asintota de ~78 m/s por encima de 20 Hz."""
    return 78.0 + 190.0 * np.exp(-(np.asarray(f, float) - 6.0) / 7.0)


def _gauss(c0, ancho):
    return np.exp(-0.5 * ((CG[None, :] - np.asarray(c0, float)[:, None]) / ancho) ** 2)


def generar(regimen, seed=0):
    """Devuelve (A, c_verdadera, mascara_valida)."""
    rng = np.random.default_rng(seed)
    c0 = c_fundamental(FG)
    c1 = 1.55 * c0 + 25.0                       # modo superior
    A = _gauss(c0, 11.0)
    verdad = c0.copy()
    valida = np.ones(FG.size, bool)

    if regimen == "limpio":
        A += 0.10 * rng.random(A.shape)
    elif regimen == "ruido_alto":
        A += 0.55 * rng.random(A.shape)
    elif regimen == "modo_fuerte":
        # el modo superior domina entre 22 y 34 Hz
        peso = np.where((FG >= 22) & (FG <= 34), 1.8, 0.5)
        A = A + peso[:, None] * _gauss(c1, 11.0)
        A += 0.15 * rng.random(A.shape)
    elif regimen == "hueco":
        A += 0.10 * rng.random(A.shape)
        h = (FG >= 24) & (FG <= 31)
        A[h] = 0.10 * rng.random(A[h].shape)     # solo ruido, sin cresta
        valida = ~h                              # ahi no hay verdad que medir
    elif regimen == "piso_alto":
        # piso que crece hacia baja frecuencia, como el 1/sqrt(N) de la CWT
        piso = 0.55 * np.exp(-(FG - 6.0) / 14.0)[:, None] * np.ones((1, CG.size))
        A = A + piso + 0.12 * rng.random(A.shape)
    elif regimen == "cruce":
        c1b = c0 * 1.18 + 6.0                    # el modo 1 casi pegado al 0
        A = A + 0.95 * _gauss(c1b, 11.0)
        A += 0.12 * rng.random(A.shape)
    else:
        raise ValueError("regimen desconocido: %s" % regimen)
    return A, verdad, valida


REGIMENES = ("limpio", "ruido_alto", "modo_fuerte", "hueco", "piso_alto", "cruce")


# ------------------------------------------------------------------ metricas
def evaluar_curva(r, verdad, valida, A):
    """Error, cobertura y energia de una curva contra la verdad."""
    r = np.asarray(r, float)
    fin = np.isfinite(r)
    med = fin & valida
    n_ref = int(valida.sum())
    cob = float(med.sum()) / max(n_ref, 1)
    if med.sum() < 4:
        return {"rmse": np.nan, "cobertura": cob, "energia": np.nan,
                "err_pond": np.nan, "sesgo": np.nan, "falsos": np.nan}
    d = r[med] - verdad[med]
    An = np.clip(A, 0, None)
    An = An / np.maximum(An.max(axis=1, keepdims=True), 1e-30)
    ener = float(np.mean([An[i, int(np.argmin(np.abs(CG - r[i])))]
                          for i in np.where(fin)[0]]))
    # puntos entregados donde NO hay verdad (el picker invento)
    falsos = float(np.mean(fin[~valida])) if (~valida).any() else 0.0
    rmse = float(np.sqrt(np.mean(d ** 2)))
    return {"rmse": rmse, "cobertura": cob, "energia": ener,
            "err_pond": rmse / max(np.sqrt(cob), 1e-6),
            "sesgo": float(np.mean(d)), "falsos": falsos}


# ------------------------------------------------------------------ variantes
def grilla_variantes(presupuesto=48):
    """Configuraciones a comparar, con PRESUPUESTO PAREJO por familia.

    El benchmark viejo comparaba metodos con n=1 contra metodos con n>100 y el
    ranking se lo llevaba el que mas tiros habia tenido. Aca cada familia
    recibe la misma cantidad de configuraciones.
    """
    fam = {}
    # PRESUPUESTO PAREJO DE VERDAD: lam y max_jump son parametros del DP y el
    # DP esta ADENTRO de las tres variantes hibridas. En la primera version del
    # banco solo la familia "dp" los barria, asi que las hibridas corrian con
    # max_jump=30 mientras el mejor DP usaba 15, y perdian por eso y no por el
    # Kalman. Ahora todas heredan el mismo sub-barrido de continuidad.
    CONT = [{"lam": l, "max_jump": j} for l in (1e-3, 2e-3, 1e-2) for j in (15.0, 30.0)]

    # A) DP baseline
    lams = [5e-4, 1e-3, 2e-3, 5e-3, 1e-2, 2e-2]
    jumps = [15.0, 20.0, 30.0, 45.0]
    fam["dp"] = [("dp", {"lam": l, "max_jump": j}) for l in lams for j in jumps][:presupuesto]

    # A-bis) ABLACION: el mismo DP mas la censura por energia, sin Kalman.
    # Aisla cuanto de la mejora es del filtro y cuanto es simplemente dejar de
    # entregar puntos donde no hay nada.
    fam["dp_censurado"] = [("dp_censurado", {**c, "snr_min": sm, "e_min": em})
                           for c in CONT for sm in (2.0, 3.0, 5.0)
                           for em in (0.0, 0.25)][:presupuesto]

    # picker Kalman original, para tener el punto de comparacion historico
    fam["kalman_viejo"] = [("kalman", {"q_c": qc, "q_dc": qd, "r_meas": rm, "gate": g})
                           for qc in (0.3, 1.0, 3.0) for qd in (0.1, 0.5)
                           for rm in (5.0, 25.0, 100.0) for g in (30.0, 60.0)][:presupuesto]

    # B) DP -> KF adaptativo -> RTS
    b = []
    for cont in CONT:
        for q_c in (0.05, 0.5, 5.0):
            for q_slope in (0.005, 0.05, 0.5):
                for r0 in (0.3, 1.0, 3.0):
                    for snr_min in (0.0, 3.0):
                        b.append(("dp_kf_rts", {**cont, "q_c": q_c, "q_slope": q_slope,
                                                "r0": r0, "snr_min": snr_min}))
    fam["dp_kf_rts"] = _muestrear(b, presupuesto)

    # C) Kalman-prior DP
    c = []
    for cont in CONT:
        for beta in (0.1, 0.5, 2.0, 8.0):
            for q_c in (0.05, 0.5, 5.0):
                for r0 in (0.3, 1.0, 3.0):
                    for snr_min in (0.0, 3.0):
                        c.append(("kf_prior_dp", {**cont, "beta": beta, "q_c": q_c,
                                                  "r0": r0, "q_slope": 0.05,
                                                  "snr_min": snr_min}))
    fam["kf_prior_dp"] = _muestrear(c, presupuesto)

    # D) DP multi-pico probabilistico
    d = []
    for cont in CONT:
        for beta in (0.1, 0.5, 2.0, 8.0):
            for w_ener in (0.5, 1.0, 2.0):
                for max_picos in (3, 5):
                    for snr_min in (0.0, 3.0):
                        d.append(("dp_multipico", {**cont, "beta": beta, "w_ener": w_ener,
                                                   "max_picos": max_picos, "q_c": 0.5,
                                                   "r0": 1.0, "snr_min": snr_min}))
    fam["dp_multipico"] = _muestrear(d, presupuesto)
    return fam


def _muestrear(lista, n):
    """Submuestreo DETERMINISTA y espaciado de una grilla mas grande que el
    presupuesto. Tomar los primeros n seria tomar solo la primera esquina de la
    grilla (siempre el mismo lam, el mismo max_jump): un barrido que no barre.
    """
    n = int(n)
    if len(lista) <= n:
        return lista
    idx = np.unique(np.round(np.linspace(0, len(lista) - 1, n)).astype(int))
    return [lista[i] for i in idx]


def _picker(nombre, params):
    if nombre in picking.REGISTRY:
        fn = picking.REGISTRY[nombre]
        return lambda A, mask: fn(A, FG, CG, mask, **params)
    fn = pkf.REGISTRY[nombre]
    return lambda A, mask: fn(A, FG, CG, mask, **params)


# ------------------------------------------------------------------- corrida
def correr(semillas=(0, 1, 2), presupuesto=48, verbose=True):
    fam = grilla_variantes(presupuesto)
    total = sum(len(v) for v in fam.values())
    if verbose:
        print("banco de pickers: %d configuraciones x %d regimenes x %d semillas = %d corridas"
              % (total, len(REGIMENES), len(semillas), total * len(REGIMENES) * len(semillas)),
              flush=True)
        for k, v in fam.items():
            print("   %-14s %3d configuraciones" % (k, len(v)), flush=True)

    datos = {(reg, s): generar(reg, s) for reg in REGIMENES for s in semillas}
    mask_full = np.ones((FG.size, CG.size), bool)

    filas = []
    for familia, configs in fam.items():
        for k, (nombre, params) in enumerate(configs):
            fn = _picker(nombre, params)
            t0 = time.time()
            por_reg = {}
            for reg in REGIMENES:
                acum = []
                for s in semillas:
                    A, verdad, valida = datos[(reg, s)]
                    try:
                        r = fn(A, mask_full)
                    except Exception as exc:                   # noqa: BLE001
                        acum.append({"rmse": np.nan, "cobertura": 0.0, "energia": np.nan,
                                     "err_pond": np.nan, "sesgo": np.nan, "falsos": np.nan,
                                     "_error": str(exc)[:80]})
                        continue
                    acum.append(evaluar_curva(r, verdad, valida, A))
                with np.errstate(all="ignore"):
                    por_reg[reg] = {m: float(np.nanmean([a.get(m, np.nan) for a in acum]))
                                    for m in ("rmse", "cobertura", "energia", "err_pond",
                                              "sesgo", "falsos")}
            dt = (time.time() - t0) / (len(REGIMENES) * len(semillas))
            fila = {"familia": familia, "picker": nombre,
                    "params": json.dumps(params, sort_keys=True), "runtime_s": round(dt, 4)}
            for reg in REGIMENES:
                for m, v in por_reg[reg].items():
                    fila["%s_%s" % (reg, m)] = round(v, 4) if np.isfinite(v) else np.nan
            with np.errstate(all="ignore"):
                fila["err_pond_medio"] = float(np.nanmean(
                    [por_reg[r]["err_pond"] for r in REGIMENES]))
                fila["cobertura_media"] = float(np.nanmean(
                    [por_reg[r]["cobertura"] for r in REGIMENES]))
                fila["energia_media"] = float(np.nanmean(
                    [por_reg[r]["energia"] for r in REGIMENES]))
                # el peor regimen: un picker que gana en promedio pero colapsa
                # en uno solo no es defendible
                fila["err_pond_peor"] = float(np.nanmax(
                    [por_reg[r]["err_pond"] for r in REGIMENES]))
                fila["falsos_hueco"] = por_reg["hueco"]["falsos"]
            filas.append(fila)
            if verbose and (k % 8 == 0 or k == len(configs) - 1):
                print("   [%-14s %2d/%2d] err_pond=%.2f cob=%.2f (%.3f s/img)"
                      % (familia, k + 1, len(configs), fila["err_pond_medio"],
                         fila["cobertura_media"], dt), flush=True)
    return filas


def guardar(filas, tag="pickers_sinteticos"):
    import csv
    cols = []
    for f in filas:
        for k in f:
            if k not in cols:
                cols.append(k)
    p = CACHE / ("bench_%s.csv" % tag)
    with open(p, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for f in filas:
            w.writerow({c: f.get(c, "") for c in cols})
    return p


def resumen(filas):
    """Mejor configuracion de cada familia, por error ponderado medio."""
    fams = sorted({f["familia"] for f in filas})
    print()
    print("=" * 118)
    print("MEJOR CONFIGURACION DE CADA FAMILIA  (criterio: err_pond = RMSE / sqrt(cobertura), medio sobre 6 regimenes)")
    print("=" * 118)
    print("%-14s %8s %8s %8s %7s %7s  %s" %
          ("familia", "err_pond", "peor", "cobert.", "energia", "s/img", "parametros"))
    mejores = {}
    for fam in fams:
        cand = [f for f in filas if f["familia"] == fam and np.isfinite(f["err_pond_medio"])]
        if not cand:
            continue
        b = min(cand, key=lambda f: f["err_pond_medio"])
        mejores[fam] = b
        print("%-14s %8.2f %8.2f %8.2f %7.3f %7.3f  %s" %
              (fam, b["err_pond_medio"], b["err_pond_peor"], b["cobertura_media"],
               b["energia_media"], b["runtime_s"], b["params"][:52]))
    print()
    print("POR REGIMEN (err_pond de la mejor configuracion de cada familia)")
    print("%-14s %s" % ("familia", " ".join("%12s" % r for r in REGIMENES)))
    for fam, b in mejores.items():
        print("%-14s %s" % (fam, " ".join("%12.2f" % b["%s_err_pond" % r] for r in REGIMENES)))
    print()
    print("PUNTOS INVENTADOS EN EL HUECO (fraccion de frecuencias sin energia donde igual entrego curva)")
    for fam, b in mejores.items():
        print("   %-14s %.0f%%" % (fam, 100 * b["falsos_hueco"]))
    return mejores


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--presupuesto", type=int, default=48)
    ap.add_argument("--semillas", type=int, default=3)
    a = ap.parse_args()
    t0 = time.time()
    filas = correr(semillas=tuple(range(a.semillas)), presupuesto=a.presupuesto)
    p = guardar(filas)
    mejores = resumen(filas)
    json.dump({k: {kk: vv for kk, vv in v.items()} for k, v in mejores.items()},
              open(CACHE / "mejores_pickers.json", "w"), indent=1, default=float)
    print("\n-> %s" % p)
    print("-> cache/mejores_pickers.json")
    print("TOTAL %.1f min" % ((time.time() - t0) / 60))
