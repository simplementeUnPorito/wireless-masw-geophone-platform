"""Ablacion pareada Park: DP puro contra DP con censura SNR calibrada.

El benchmark global da presupuesto igual, pero la familia ``dp_censurado``
barre transformadas, parametros y solo ocho contextos geometricos distintos.
Por eso no aisla el efecto de censurar. Esta prueba toma exactamente las 16
bases y tres stacks de ``park_dp`` y cambia una sola cosa: activa la censura
pico/fondo con el umbral Park medido sobre dato real.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

import bench_balanceado as bb
import combinatoria as cb

HERE = Path(__file__).resolve().parent
from rutas_bench import CACHE
TAG = "ablation_censura_real"
CSV = CACHE / f"experimentos_{TAG}.csv"
RESUMEN = CACHE / "resumen_ablation_censura_real.json"
BASELINE = CACHE / "experimentos_balanceado_nocturno_park_dp.csv"


def plan():
    _, configs = bb.construir_plan(16, "park_dp")
    snr = bb._snr_calibrado("park")
    salida = []
    for cfg in configs:
        if int(cfg.get("presupuesto_contabilizado", 0)) != 1:
            continue
        c = dict(cfg)
        c.update({
            "familia": "park_dp_censurado_cal",
            "picker": "dp_censurado",
            "picker_params": json.dumps({
                "e_min": 0.0, "lam": 0.002, "max_jump": 30.0,
                "snr_min": snr,
            }, sort_keys=True),
            "picker_param_e_min": 0.0,
            "picker_param_lam": 0.002,
            "picker_param_max_jump": 30.0,
            "picker_param_snr_min": snr,
        })
        salida.append(c)
    if len(salida) != 48:
        raise RuntimeError(f"plan pareado incompleto: {len(salida)} != 48")
    return salida


def _num(df, c):
    return pd.to_numeric(df[c], errors="coerce")


def _mediana(s):
    s = pd.to_numeric(s, errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
    return float(s.median()) if len(s) else None


def resumir():
    cens = pd.read_csv(CSV, low_memory=False)
    base = pd.read_csv(BASELINE, low_memory=False)
    ok_c = cens[(cens["estado"] == "ok")
                & (_num(cens, "presupuesto_contabilizado") == 1)].copy()
    ok_b = base[(base["estado"] == "ok")
                & (_num(base, "presupuesto_contabilizado") == 1)].copy()
    claves = ["config_base_id", "stack"]
    if len(ok_c) != 48 or len(ok_b) != 48:
        raise RuntimeError(f"filas incompletas: censura={len(ok_c)}, baseline={len(ok_b)}")
    metricas = ["score", "misfit_pct", "z_sop_15L", "cobertura",
                "energia_curva", "boot_std"]
    columnas = claves + metricas + ["score_motivo"]
    par = ok_b[columnas].merge(ok_c[columnas], on=claves, how="inner",
                               suffixes=("_dp", "_cens"), validate="one_to_one")
    if len(par) != 48:
        raise RuntimeError("la union pareada no conserva 48 filas")
    for c in metricas:
        par[f"delta_{c}_dp_menos_cens"] = (_num(par, f"{c}_dp")
                                            - _num(par, f"{c}_cens"))
    adm_dp = _num(par, "score_dp") > -999
    adm_c = _num(par, "score_cens") > -999
    perdidas = par[adm_dp & ~adm_c]
    delta_misfit = _num(par, "delta_misfit_pct_dp_menos_cens").dropna()
    delta_no_cero = delta_misfit[delta_misfit.abs() > 1e-12]
    extremos = (par.assign(abs_delta=par["delta_misfit_pct_dp_menos_cens"].abs())
                .sort_values("abs_delta", ascending=False).head(8))
    resumen = {
        "estado": "ok",
        "n_pares": 48,
        "unica_diferencia": "picker dp -> dp_censurado con snr_min Park calibrado",
        "snr_min_park": bb._snr_calibrado("park"),
        "admisibles_dp": int(adm_dp.sum()),
        "admisibles_censurado": int(adm_c.sum()),
        "cambios_admisibilidad": {
            "ambos": int((adm_dp & adm_c).sum()),
            "solo_dp": int((adm_dp & ~adm_c).sum()),
            "solo_censurado": int((~adm_dp & adm_c).sum()),
            "ninguno": int((~adm_dp & ~adm_c).sum()),
        },
        "motivos_perdidas_admisibilidad": [
            {"motivo": str(k), "n": int(v)}
            for k, v in perdidas["score_motivo_cens"].fillna("sin motivo").value_counts().items()
        ],
        "deltas_dp_menos_censurado": {
            "score_mediana": _mediana(par["delta_score_dp_menos_cens"]),
            "misfit_pct_mediana": _mediana(par["delta_misfit_pct_dp_menos_cens"]),
            "z_sop_15L_mediana_m": _mediana(par["delta_z_sop_15L_dp_menos_cens"]),
            "cobertura_mediana": _mediana(par["delta_cobertura_dp_menos_cens"]),
            "energia_curva_mediana": _mediana(par["delta_energia_curva_dp_menos_cens"]),
            "boot_std_mediana": _mediana(par["delta_boot_std_dp_menos_cens"]),
            "n_misfit_finito": int(len(delta_misfit)),
            "wilcoxon_p_dos_lados": (float(wilcoxon(delta_no_cero).pvalue)
                                      if len(delta_no_cero) else None),
        },
        "extremos_misfit": [
            {
                "config_base_id": r.config_base_id,
                "stack": r.stack,
                "delta_misfit_pct_dp_menos_cens": float(r.delta_misfit_pct_dp_menos_cens),
                "cobertura_dp": float(r.cobertura_dp),
                "cobertura_cens": float(r.cobertura_cens),
            }
            for r in extremos.itertuples(index=False)
            if np.isfinite(r.delta_misfit_pct_dp_menos_cens)
        ],
    }
    par.to_csv(CACHE / "pares_ablation_censura_real.csv", index=False)
    RESUMEN.write_text(json.dumps(resumen, indent=2, ensure_ascii=False),
                       encoding="utf-8")
    print(json.dumps(resumen, indent=2, ensure_ascii=False))
    print("->", CSV)
    print("->", CACHE / "pares_ablation_censura_real.csv")
    print("->", RESUMEN)
    return resumen


def main():
    configs = plan()
    reg = cb.Registro(TAG, reanudar=True)
    hechas = {(x.get("config_base_id"), x.get("stack")) for x in reg.filas}
    pendientes = [x for x in configs
                  if (x.get("config_base_id"), x.get("stack")) not in hechas]
    print(f"ablacion pareada: {len(reg.filas)} completas, {len(pendientes)} pendientes")
    cb.ejecutar(pendientes, bb._evaluar, tag=TAG, verbose=True, seed=0,
                registro=reg)
    resumir()


if __name__ == "__main__":
    main()
