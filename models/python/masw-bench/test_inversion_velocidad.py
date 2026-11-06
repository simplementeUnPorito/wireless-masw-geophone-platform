"""¿El dato sismico acepta una INVERSION DE VELOCIDAD donde el SEV la sugiere?

Es la pregunta mas importante que quedo abierta del contraste con el estudio
hidrogeologico (informe/md/10_CONTRASTE_HIDROGEOLOGICO.md).

EL PROBLEMA
-----------
El SEV 01, ubicado en el mismo predio y a ~120 m nominales de nuestra linea, marca a
4,15 m una caida de resistividad de 105 a 24,2 ohm.m que el propio informe
atribuye a mayor cementacion arcillosa. El SEV 03 repite el signo a 8,36 m. Eso
cae en pleno centro de nuestro rango resuelto y es la condicion tipica de una
capa mas blanda debajo de una mas rigida.

Nuestro pipeline impone Vs monotona creciente, y esta medido que ese supuesto
oculta el 100 % de una inversion de velocidad conocida (HALLAZGOS 14.1). O sea
que si la inversion existe, NO la veriamos, y no por falta de dato sino por
construccion.

POR QUE HAY QUE FIJAR LAS INTERFACES
------------------------------------
Si se dejan libres los espesores, el optimizador los mueve para esquivar el
conflicto: encuentra un perfil monotono con las interfaces en otro lado que
ajusta parecido, y la pregunta nunca se llega a hacer. Fijando las interfaces
en las profundidades que dio el SEV, la unica libertad que queda es el valor de
Vs de cada capa, y ahi si se puede preguntar: con esas interfaces, ¿el dato
prefiere que Vs crezca o que baje?

COMO SE DECIDE, Y POR QUE NO ALCANZA CON MIRAR UN PERFIL LIBRE
--------------------------------------------------------------
El modelo libre tiene el mismo numero de parametros pero un conjunto factible
mas grande, asi que nunca deberia ajustar peor si ambos optimizadores convergen.
Para no medir suerte numerica ni contar una caida en la interfaz equivocada:

  1. cada curva bootstrap ajusta de forma PAREADA un modelo monotono y uno libre;
  2. la solucion monotona se inyecta como punto factible del libre;
  3. solo cuenta un descenso que cruce la interfaz objetivo de 4,15 m;
  4. se guardan la mejora pareada, el perfil y diagnosticos de convergencia de
     todos los remuestreos. La dispersion de c(f) se reporta solo como
     descripcion y no se compara directamente con una diferencia de RMSE.

El resultado esperable mas probable es un empate, y un empate tambien es una
respuesta: querria decir que el dato NO PUEDE distinguir, y entonces la
monotonia no es un supuesto que se pueda validar con este dataset, solo
declarar.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from scipy.stats import binomtest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import curvas_boot as cbo                                      # noqa: E402
import inversion as inv                                        # noqa: E402

from rutas_bench import CACHE

# Interfaces del SEV 01, el sondeo que esta sobre la misma cancha.
# La prueba principal omite 1,00 m porque ambos metodos declaran ciego ese
# primer metro. Se repite despues incluyendolo como analisis de sensibilidad.
# Fuente: informe hidrogeologico UCA Santa Librada, julio 2023.
SEV01 = [2.06, 4.15]
SEV01_CON_1M = [1.00, 2.06, 4.15]

CFG = dict(preset="largo", align="trigger", stack="mean", mute="vel",
           blanqueo="off", polaridad="off", transformada="park",
           picker="dp", modos=1, sub="22-42")


def espesores_desde_interfaces(z_int, z_max):
    """Interfaces (profundidades) -> espesores, recortando a z_max."""
    z = [v for v in sorted(z_int) if 0 < v < z_max]
    h = np.diff([0.0] + z)
    return np.asarray(h, float)


def _mejor(curva, fg, h_fijas, *, monotono, n_seeds, maxiter, x0=None):
    """Mejor ajuste multi-semilla, conservando diagnosticos de convergencia."""
    candidatos = [
        inv.invertir(
            fg, curva, n_capas=int(h_fijas.size + 1), monotono=monotono,
            h_fijas=h_fijas, seed=s, maxiter=maxiter, x0=x0,
        )
        for s in range(int(n_seeds))
    ]
    candidatos = [r for r in candidatos if r.get("ok")]
    if not candidatos:
        return None, []
    return min(candidatos, key=lambda r: r["misfit"]), candidatos


def _resumen_ajuste(mejor, candidatos):
    if mejor is None:
        return {"ok": 0}
    dv = np.diff(mejor["vs"])
    caidas = np.maximum(-dv / np.maximum(mejor["vs"][:-1], 1e-9) * 100, 0.0)
    return {
        "ok": 1,
        "misfit": float(np.median([r["misfit"] for r in candidatos])),
        "misfit_mejor": float(mejor["misfit"]),
        "vs": [round(float(v), 1) for v in mejor["vs"]],
        "h": [round(float(v), 2) for v in mejor["h"]],
        "decrece": bool(np.any(dv < -1.0)),
        "decrece_4_15m": bool(dv[-1] < -1.0),
        "caida_4_15m_pct": float(caidas[-1]),
        "caida_max_pct": float(np.max(caidas)) if caidas.size else 0.0,
        "n_candidatos": len(candidatos),
        "n_opt_success": int(sum(bool(r.get("opt_success")) for r in candidatos)),
        "nfev": [int(r.get("nfev", 0)) for r in candidatos],
    }


def correr(n_boot=24, n_seeds=4, maxiter=60, verbose=True,
           interfaces=SEV01, salida="inversion_velocidad_sev.json"):
    d = cbo.generar(CFG, n_boot=n_boot, n_modos=1, verbose=verbose)
    fg, listas, base_l, m_inv = cbo.preparar_para_inversion(d, n_modos=1)
    c_base = base_l[0]
    fin = np.isfinite(c_base)
    lam_max = float(np.nanmax(c_base[fin] / np.maximum(fg[fin], 1e-9)))
    z_max = lam_max / 2.0
    interfaces = [float(v) for v in interfaces]
    h_fijas = espesores_desde_interfaces(interfaces, z_max)
    if verbose:
        print("\nsoporte de profundidad: %.2f m" % z_max)
        print("interfaces del SEV 01 dentro del soporte: %s m"
              % [round(v, 2) for v in np.cumsum(h_fijas)])
        print("capas resultantes: %d\n" % (h_fijas.size + 1))

    # dispersion de c(f) entre remuestreos, en la banda invertida: es la vara
    # con la que se mide si una mejora de ajuste significa algo
    B = np.array([np.asarray(l[0], float) for l in listas])
    with np.errstate(all="ignore"):
        sigma_c = np.nanstd(B, axis=0)
    sig_rel = float(np.nanmedian(sigma_c[fin] / np.maximum(np.abs(c_base[fin]), 1e-9)))
    if verbose:
        print("dispersion relativa de c(f) entre %d remuestreos: %.3f %%"
              % (B.shape[0], 100 * sig_rel))
        print("   -> una mejora de misfit menor que esto NO es evidencia\n")

    res = {
        "_meta": {
            "fecha_utc": datetime.now(timezone.utc).isoformat(),
            "cfg": CFG,
            "interfaces_m": interfaces,
            "espesores_fijos_m": [float(v) for v in h_fijas],
            "n_boot": int(n_boot),
            "n_seeds": int(n_seeds),
            "maxiter": int(maxiter),
            "criterio": "comparacion pareada del mejor ajuste; descenso dirigido en 4.15 m",
        }
    }

    # Referencia operativa con interfaces libres.
    libres = [inv.invertir(fg, c_base, n_capas=int(h_fijas.size + 1),
                           monotono=True, seed=s, maxiter=maxiter)
              for s in range(int(n_seeds))]
    libres = [r for r in libres if r.get("ok")]
    mejor_libres = min(libres, key=lambda r: r["misfit"]) if libres else None
    res["monotona, interfaces libres"] = _resumen_ajuste(mejor_libres, libres)

    # Los dos modelos que responden la pregunta usan EXACTAMENTE las mismas
    # interfaces y el mismo numero de parametros. La solucion monotona se pasa
    # como x0 al modelo libre: como el libre contiene al monotono, esto evita
    # confundir una mala convergencia con una preferencia del dato.
    mejor_mono, cand_mono = _mejor(
        c_base, fg, h_fijas, monotono=True, n_seeds=n_seeds,
        maxiter=maxiter,
    )
    x0_libre = None if mejor_mono is None else np.asarray(mejor_mono["vs"], float)
    mejor_libre, cand_libre = _mejor(
        c_base, fg, h_fijas, monotono=False, n_seeds=n_seeds,
        maxiter=maxiter, x0=x0_libre,
    )
    res["monotona, interfaces del SEV"] = _resumen_ajuste(mejor_mono, cand_mono)
    res["LIBRE, interfaces del SEV"] = _resumen_ajuste(mejor_libre, cand_libre)

    if verbose:
        for nombre in ("monotona, interfaces libres",
                       "monotona, interfaces del SEV",
                       "LIBRE, interfaces del SEV"):
            r_ = res[nombre]
            print("%-30s misfit %.4f (mejor %.4f)  Vs=%s%s"
                  % (nombre, r_.get("misfit", np.nan),
                     r_.get("misfit_mejor", np.nan), r_.get("vs", []),
                     "   <- DECRECE A 4.15 m" if r_.get("decrece_4_15m") else ""))

    # --------- ¿la mejora supera al ruido de la curva? ---------
    a = res.get("monotona, interfaces del SEV", {})
    b = res.get("LIBRE, interfaces del SEV", {})
    mejora_base = np.nan
    if a.get("ok") and b.get("ok"):
        mejora_base = a["misfit_mejor"] - b["misfit_mejor"]
        if verbose:
            print("\nmejora al soltar la monotonia (curva base): %.7f" % mejora_base)
            print("dispersion descriptiva de c(f):             %.4f (%.2f %%)"
                  % (sig_rel, 100 * sig_rel))
            print("   no se comparan entre si: la evidencia sale del contraste pareado")

    # --------- ¿es estable entre remuestreos? ---------
    if verbose:
        print("\nestabilidad sobre los %d remuestreos del bootstrap:" % B.shape[0])
    # MULTI-SEMILLA Y PAREADO: para cada remuestreo se ajustan ambos modelos.
    # Solo cuenta el descenso que cruza la interfaz objetivo (la ultima, 4.15 m)
    # y se guarda cuanto mejora respecto del monotono sobre LA MISMA curva.
    pares = []
    for k in range(B.shape[0]):
        mono_k, mono_cand = _mejor(B[k], fg, h_fijas, monotono=True,
                                   n_seeds=n_seeds, maxiter=maxiter)
        if mono_k is None:
            continue
        libre_k, libre_cand = _mejor(
            B[k], fg, h_fijas, monotono=False, n_seeds=n_seeds,
            maxiter=maxiter, x0=np.asarray(mono_k["vs"], float),
        )
        if libre_k is None:
            continue
        dv_obj = float(libre_k["vs"][-1] - libre_k["vs"][-2])
        pares.append({
            "bootstrap": int(k),
            "misfit_monotono": float(mono_k["misfit"]),
            "misfit_libre": float(libre_k["misfit"]),
            "delta_misfit": float(mono_k["misfit"] - libre_k["misfit"]),
            "decrece_4_15m": bool(dv_obj < -1.0),
            "delta_vs_4_15m": dv_obj,
            "vs_monotono": [float(v) for v in mono_k["vs"]],
            "vs_libre": [float(v) for v in libre_k["vs"]],
            "opt_success_monotono": bool(mono_k.get("opt_success")),
            "opt_success_libre": bool(libre_k.get("opt_success")),
            "n_candidatos_monotono": len(mono_cand),
            "n_candidatos_libre": len(libre_cand),
        })

    n_ok = len(pares)
    votos = sum(int(p["decrece_4_15m"]) for p in pares)
    deltas = np.asarray([p["delta_misfit"] for p in pares], float)
    prueba = binomtest(votos, n_ok, 0.5, alternative="greater") if n_ok else None
    # El p descriptivo es unilateral, pero el intervalo que se reporta es
    # Wilson bilateral. proportion_ci hereda `alternative` del objeto y con
    # k=0, alternative='greater' devuelve el intervalo trivial [0, 1].
    prueba_dos_lados = (binomtest(votos, n_ok, 0.5, alternative="two-sided")
                        if n_ok else None)
    ci = (prueba_dos_lados.proportion_ci(confidence_level=0.95, method="wilson")
          if prueba_dos_lados else None)
    res["_contraste_pareado"] = {
        "n_boot": int(n_ok),
        "votos_descenso_4_15m": int(votos),
        "fraccion_descenso_4_15m": float(votos / max(n_ok, 1)),
        "wilson_95": [float(ci.low), float(ci.high)] if ci else [None, None],
        "p_binomial_mayor_que_0_5": float(prueba.pvalue) if prueba else None,
        "delta_misfit_mediana": float(np.median(deltas)) if n_ok else None,
        "delta_misfit_ic95_empirico": ([float(v) for v in np.percentile(deltas, [2.5, 97.5])]
                                        if n_ok else [None, None]),
        "pares": pares,
    }
    if verbose:
        e = res["_contraste_pareado"]
        print("   descenso dirigido a 4.15 m: %d de %d (%.0f %%)"
              % (e["votos_descenso_4_15m"], e["n_boot"],
                 100 * e["fraccion_descenso_4_15m"]))
        print("   IC Wilson 95 %%: [%.2f, %.2f], p binomial unilateral = %.4f"
              % (e["wilson_95"][0], e["wilson_95"][1],
                 e["p_binomial_mayor_que_0_5"]))
        print("   delta de misfit pareado mediano: %.7f" % e["delta_misfit_mediana"])

    # Criterio deliberadamente conservador. Un descenso en remuestreos no basta:
    # la curva base tambien debe preferirlo y el signo debe ser reproducible.
    evidencia = bool(
        b.get("decrece_4_15m")
        and np.isfinite(mejora_base) and mejora_base > 1e-4
        and prueba is not None and prueba.pvalue < 0.05
        and np.median(deltas) > 1e-4
    )
    veredicto = (
        "evidencia_de_inversion_en_4_15m" if evidencia else
        "sin_evidencia_de_inversion_y_sin_validacion_de_monotonia"
    )
    res["_veredicto"] = {
        "codigo": veredicto,
        "texto": ("Hay evidencia positiva de una inversion de velocidad en 4.15 m."
                  if evidencia else
                  "El ajuste no aporta evidencia positiva de una inversion en 4.15 m; "
                  "el empate tampoco valida la monotonia impuesta."),
    }
    res["_sigma_c_rel_descriptiva"] = sig_rel
    res["_z_max"] = z_max
    res["_h_fijas"] = [round(float(v), 2) for v in h_fijas]
    if verbose:
        print("\nVEREDICTO FINAL")
        print("   " + res["_veredicto"]["texto"])

    with open(CACHE / salida, "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1, default=float)
    return res


if __name__ == "__main__":
    correr(interfaces=SEV01, salida="inversion_velocidad_sev.json")
    print("\n-> cache/inversion_velocidad_sev.json")
    print("\n=== SENSIBILIDAD: incluyendo la interfaz ciega de 1,00 m ===")
    correr(interfaces=SEV01_CON_1M,
           salida="inversion_velocidad_sev_incluye_1m.json")
    print("\n-> cache/inversion_velocidad_sev_incluye_1m.json")
