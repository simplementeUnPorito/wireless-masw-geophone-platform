"""Propaga escenarios de coeficiente de Poisson por capa hasta Vs(z).

No estima nu: el dato Rayleigh no separa Vs, Vp y densidad. La salida es una
envolvente de sensibilidad estructural que evita la simplificacion anterior de
cambiar un unico nu escalar en todo el perfil para representar saturacion solo
en profundidad.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import curvas_boot as cbo
import inversion as inv


HERE = Path(__file__).resolve().parent
from rutas_bench import CACHE
CFG = dict(preset="largo", align="trigger", stack="mean", mute="vel",
           blanqueo="off", polaridad="off", transformada="park",
           picker="dp", modos=1, sub="22-42")

# Esquinas deliberadas, no distribucion probabilistica. Las dos ultimas aislan
# el efecto de un semiespacio con nu alto sin cambiar todas las capas a la vez.
ESCENARIOS = {
    "uniforme_025": [0.25, 0.25, 0.25],
    "uniforme_035": [0.35, 0.35, 0.35],
    "uniforme_045": [0.45, 0.45, 0.45],
    "seco_a_profundo_alto": [0.25, 0.30, 0.49],
    "baseline_semiespacio_alto": [0.35, 0.35, 0.49],
}


def correr(n_seeds=6, maxiter=60, verbose=True):
    d = cbo.generar(CFG, n_boot=2, n_modos=1, verbose=False)
    fg, _, base_l, _ = cbo.preparar_para_inversion(d, n_modos=1)
    c_base = np.asarray(base_l[0], float)
    resultados = {}
    perfiles = []
    zq = np.linspace(0.0, 10.75, 216)

    for nombre, nu in ESCENARIOS.items():
        cand = [inv.invertir(fg, c_base, n_capas=3, monotono=True,
                             nu=np.asarray(nu, float), seed=s,
                             maxiter=maxiter)
                for s in range(int(n_seeds))]
        cand = [r for r in cand if r.get("ok")]
        if not cand:
            resultados[nombre] = {"ok": 0, "nu": nu}
            continue
        mejor = min(cand, key=lambda r: r["misfit"])
        vz = inv.vs_en_z(mejor, zq)
        perfiles.append(vz)
        resultados[nombre] = {
            "ok": 1,
            "nu": nu,
            "misfit_mejor": float(mejor["misfit"]),
            "misfit_mediana_semillas": float(np.median([r["misfit"] for r in cand])),
            "h_m": [float(v) for v in mejor["h"]],
            "interfaces_m": [float(v) for v in np.cumsum(mejor["h"])],
            "vs_m_s": [float(v) for v in mejor["vs"]],
            "n_opt_success": int(sum(bool(r.get("opt_success")) for r in cand)),
            "n_candidatos": len(cand),
        }
        if verbose:
            print("%-28s misfit=%6.3f %%  h=%s  Vs=%s"
                  % (nombre, 100 * mejor["misfit"],
                     np.round(mejor["h"], 2).tolist(),
                     np.round(mejor["vs"], 1).tolist()))

    P = np.asarray(perfiles, float)
    envolvente = {
        "z_m": [float(v) for v in zq],
        "vs_min_m_s": [float(v) for v in np.nanmin(P, axis=0)],
        "vs_max_m_s": [float(v) for v in np.nanmax(P, axis=0)],
        "ancho_mediano_m_s": float(np.nanmedian(np.nanmax(P, axis=0) -
                                                 np.nanmin(P, axis=0))),
        "ancho_maximo_m_s": float(np.nanmax(np.nanmax(P, axis=0) -
                                              np.nanmin(P, axis=0))),
    }
    salida = {
        "meta": {
            "fecha_utc": datetime.now(timezone.utc).isoformat(),
            "cfg": CFG,
            "n_capas": 3,
            "n_seeds": int(n_seeds),
            "maxiter": int(maxiter),
            "alcance": "sensibilidad estructural; no estima una distribucion de nu",
        },
        "escenarios": resultados,
        "envolvente": envolvente,
    }
    with open(CACHE / "sensibilidad_nu_capas.json", "w", encoding="utf-8") as fh:
        json.dump(salida, fh, indent=1)
    if verbose:
        print("envolvente: ancho mediano %.1f m/s, maximo %.1f m/s"
              % (envolvente["ancho_mediano_m_s"], envolvente["ancho_maximo_m_s"]))
        print("-> cache/sensibilidad_nu_capas.json")
    return salida


if __name__ == "__main__":
    correr()
