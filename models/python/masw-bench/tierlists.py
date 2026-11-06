"""Tier lists por criterio + analisis de interacciones.

Se ordena por CADA criterio por separado, no por un score unico. El score global
sirve para podar la busqueda; para decidir que es defendible hay que mirar los
criterios uno por uno, porque justamente los metodos que ganan por la metrica
obvia suelen perder por la que importa.

Tiers: S / A / B / C / D por cuantiles del criterio entre los pipelines que
corrieron bien.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
from rutas_bench import CACHE
sys.path.insert(0, str(HERE))

# criterio -> (columna, mayor_es_mejor, descripcion)
CRITERIOS = {
    "SNR del apilado":        ("stack_snr_db", True, "SNR de la traza apilada"),
    "coherencia":             ("peak_bg", True, "pico sobre fondo de la imagen"),
    "calidad de cresta":      ("ridge_fwhm_ms", False, "ancho de cresta (menor mejor)"),
    "estabilidad bootstrap":  ("boot_std", False, "desvio de c(f) al remuestrear golpes"),
    "lambda_max soportada":   ("lambda_max_sop", True, "mayor longitud de onda con soporte"),
    "profundidad confiable":  ("z_confiable", True, "min(soporte, incertidumbre de Vs)"),
    "misfit de inversion":    ("misfit_pct", False, "desajuste relativo de la curva"),
    "estabilidad de Vs(z)":   ("vs_cv_med", False, "CV de Vs entre semillas"),
    "runtime":                ("runtime_s", False, "segundos por experimento"),
    "global":                 ("score", True, "score compuesto (solo para podar)"),
}

# Criterio que NO sale del experimento sino de la verificacion contra verdad
# conocida. Va aparte porque es el unico que dice si la transformada corre la
# cresta: sin el, metodos con sesgo grande lideran "profundidad confiable"
# simplemente porque producen longitudes de onda aparentes grandes.
CRIT_SESGO = ("sesgo_sintetico", False, "|sesgo| contra sintetico dispersivo [m/s]")

TIERS = ["S", "A", "B", "C", "D"]


def cargar(tag):
    p = CACHE / ("experimentos_%s.csv" % tag)
    if not p.exists():
        return []
    filas = []
    for row in csv.DictReader(open(p, encoding="utf-8")):
        f = {}
        for k, v in row.items():
            if v in ("", None):
                continue
            try:
                f[k] = float(v)
            except (TypeError, ValueError):
                f[k] = v
        filas.append(f)
    return filas


def _tier(valores, v, mayor_mejor):
    """S = mejor quintil, D = peor quintil, segun el sentido del criterio."""
    valores = np.asarray(valores, float)
    valores = valores[np.isfinite(valores)]
    if valores.size == 0:
        return "D"
    if not mayor_mejor:
        v = -float(v)
        valores = -valores
    q = np.nanpercentile(valores, [20, 40, 60, 80])
    idx = 4 - int(np.sum(v >= q))
    return TIERS[int(np.clip(idx, 0, 4))]


def _sesgos():
    try:
        import sesgo_transformadas as st
        d = st.cargar() or {}
    except Exception:
        return {}
    return {k: abs(v["sesgo"]) for k, v in d.items()
            if isinstance(v, dict) and v.get("sesgo") is not None}


def tier_lists(filas, *, etiqueta="transformada", top=6):
    """Tier list por criterio, agregando por una etapa (transformada, picker...)."""
    ok = [f for f in filas if f.get("estado") == "ok"]
    if etiqueta == "transformada":
        sg = _sesgos()
        for f in ok:
            v = sg.get(str(f.get("transformada")))
            if v is not None:
                f["sesgo_sintetico"] = v
    salida = {}
    crits = dict(CRITERIOS)
    if etiqueta == "transformada":
        crits["exactitud (verdad conocida)"] = CRIT_SESGO
    for nombre, (col, mayor, desc) in crits.items():
        por_op = {}
        for f in ok:
            v = f.get(col)
            op = f.get(etiqueta)
            if op is None or not isinstance(v, (int, float)) or not np.isfinite(v):
                continue
            por_op.setdefault(str(op), []).append(float(v))
        if not por_op:
            continue
        agg = {k: float(np.median(v)) for k, v in por_op.items()}
        vals = np.array(list(agg.values()))
        rank = sorted(agg.items(), key=lambda kv: kv[1], reverse=bool(mayor))
        # Con menos de 4 opciones los quintiles no significan nada: asignarian
        # S al mejor y D al peor aunque difieran un 5 %. En ese caso se muestra
        # la posicion en vez de un tier.
        pocas = len(agg) < 4
        salida[nombre] = {
            "columna": col, "mayor_mejor": bool(mayor), "descripcion": desc,
            "pocas_opciones": bool(pocas),
            "ranking": [{"opcion": k, "valor": v, "n": len(por_op[k]),
                         "tier": ("%d/%d" % (i + 1, len(agg))) if pocas
                                 else _tier(vals, v, mayor)}
                        for i, (k, v) in enumerate(rank[:top])],
        }
    return salida


def mejores_pipelines(filas, *, n=8, por="score"):
    ok = [f for f in filas if f.get("estado") == "ok"
          and isinstance(f.get(por), (int, float)) and np.isfinite(f.get(por))]
    ok.sort(key=lambda f: -f[por])
    return ok[:n]


def resumen_errores(filas):
    import collections
    c = collections.Counter()
    for f in filas:
        if f.get("estado") == "error":
            c["ERROR: " + str(f.get("error", ""))[:70]] += 1
        elif f.get("estado") == "excluido":
            c["EXCLUIDO: " + str(f.get("error", ""))[:70]] += 1
    return c.most_common()


def imprimir(filas, etiqueta="transformada"):
    tl = tier_lists(filas, etiqueta=etiqueta)
    print("\n=== TIER LISTS por %s (%d experimentos ok) ===" %
          (etiqueta, sum(1 for f in filas if f.get("estado") == "ok")))
    for nombre, d in tl.items():
        flecha = "mayor mejor" if d["mayor_mejor"] else "menor mejor"
        print("\n%-24s (%s, %s)" % (nombre, d["columna"], flecha))
        for r in d["ranking"]:
            print("   %s  %-16s %10.3f  (n=%d)" % (r["tier"], r["opcion"], r["valor"], r["n"]))
    return tl


def main(tags=("e1_v2", "e2_v2", "e3_v2", "e4_par_v2",
               "e5_park", "e5_cwt_stockwell")):
    filas = []
    for t in tags:
        f = cargar(t)
        for x in f:
            x["_etapa"] = t
        filas += f
    if not filas:
        print("no hay experimentos todavia")
        return
    print("experimentos cargados: %d" % len(filas))
    err = resumen_errores(filas)
    if err:
        print("\nfallos y exclusiones registrados:")
        for k, v in err:
            print("   %3d  %s" % (v, k))
    for et in ("transformada", "sub", "picker", "stack", "apertura", "blanqueo", "polaridad"):
        if any(et in f for f in filas):
            imprimir(filas, et)
    print("\n=== MEJORES PIPELINES COMPLETOS ===")
    for i, f in enumerate(mejores_pipelines(filas), 1):
        print("%d. score=%.2f  %s" % (
            i, f["score"],
            " ".join("%s=%s" % (k, f.get(k)) for k in
                     ("transformada", "sub", "picker", "stack", "apertura",
                      "blanqueo", "polaridad", "mute", "align", "preset", "n_capas"))))
        print("     misfit=%s%%  z_confiable=%s m  boot=%s  lambda_sop=%s m" % (
            f.get("misfit_pct"), f.get("z_confiable"), f.get("boot_std"),
            f.get("lambda_max_sop")))
    json.dump({"tier_lists": {et: tier_lists(filas, etiqueta=et)
                              for et in ("transformada", "picker", "stack",
                                         "apertura", "blanqueo", "polaridad")},
               "errores": err},
              open(CACHE / "tierlists.json", "w"), indent=1, default=float)
    print("\n-> cache/tierlists.json")


if __name__ == "__main__":
    main()
