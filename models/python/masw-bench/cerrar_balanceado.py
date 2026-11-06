"""Cierra el benchmark parejo y reemplaza las familias SNR mal calibradas.

La corrida ``nocturno`` comenzo antes de medir el SNR sobre dato real. Sus
familias sin censura son reutilizables, pero los cuatro pickers que reciben
``snr_min`` deben repetirse con el valor de su transformada y, para Morlet, de
su numero de ciclos. Este modulo hace esa operacion de manera trazable, exige
el presupuesto completo y produce un unico CSV comparable.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

HERE = Path(__file__).resolve().parent
from rutas_bench import CACHE
REEMPLAZO = CACHE / "experimentos_balanceado_nocturno_snr_ciclos_dp_censurado.csv"
SALIDA = CACHE / "experimentos_balanceado_final.csv"
SALIDA_PARQUET = CACHE / "experimentos_balanceado_final.parquet"
RESUMEN = CACHE / "resumen_balanceado_final.json"
PRESUPUESTO = 16
STACKS = ("mean", "trimmed20", "corr_w")
FAMILIA_REEMPLAZADA = "dp_censurado"
SNR_DEPENDIENTES = {"dp_censurado", "dp_kf_rts", "kf_prior_dp", "dp_multipico"}
FAMILIAS = (
    "park_dp", "cwt_stockwell_dp", "cwt_morlet_dp", "fj", "fj_mod",
    "dp_kf_rts", "kf_prior_dp", "dp_multipico",
)


def _fuente_familia(familia):
    if familia in SNR_DEPENDIENTES:
        return CACHE / f"experimentos_balanceado_nocturno_snr_ciclos_{familia}.csv"
    # --solo fj selecciona tambien fj_mod; ambas quedan en el mismo shard.
    if familia == "fj_mod":
        familia = "fj"
    return CACHE / f"experimentos_balanceado_nocturno_{familia}.csv"


def _finita(serie):
    return pd.to_numeric(serie, errors="coerce").replace([np.inf, -np.inf], np.nan)


def _mediana(df, columna):
    if columna not in df:
        return None
    valores = _finita(df[columna]).dropna()
    return float(valores.median()) if len(valores) else None


def _limpiar(obj):
    if isinstance(obj, dict):
        return {str(k): _limpiar(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_limpiar(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        return float(obj) if np.isfinite(obj) else None
    return obj


def _completas(df):
    return df[(df["estado"] == "ok")
              & (pd.to_numeric(df["presupuesto_contabilizado"], errors="coerce") == 1)]


def _validar_presupuesto(df):
    completas = _completas(df)
    esperado = PRESUPUESTO * len(STACKS)
    problemas = []
    for familia, g in completas.groupby("familia", sort=True):
        n_base = g["config_base_id"].nunique()
        if n_base != PRESUPUESTO or len(g) != esperado:
            problemas.append(f"{familia}: {n_base} bases y {len(g)} filas; "
                              f"se esperaban {PRESUPUESTO} y {esperado}")
        conteo_stacks = g.groupby("config_base_id")["stack"].nunique()
        if not (conteo_stacks == len(STACKS)).all():
            problemas.append(f"{familia}: hay bases sin los tres stacks")
        if not np.isfinite(_finita(g["score"])).all():
            problemas.append(f"{familia}: hay scores no finitos")
    if completas["familia"].nunique() != 9:
        problemas.append("el cierre no contiene exactamente nueve familias")
    if problemas:
        raise RuntimeError("benchmark incompleto:\n- " + "\n- ".join(problemas))


def _validar_snr(df):
    """Impide cerrar si una fila usa el umbral de otra parametrizacion."""
    datos = json.loads((CACHE / "snr_min_real.json").read_text(encoding="utf-8"))
    problemas = []
    for fila in _completas(df).itertuples(index=False):
        if fila.familia not in SNR_DEPENDIENTES:
            continue
        if fila.transformada == "cwt_morlet":
            ciclos = float(getattr(fila, "param_n_cycles", 6.0))
            esperado = float(datos["morlet_by_n_cycles"]["%g" % ciclos]["snr_min"])
        else:
            esperado = float(datos["transforms"][fila.transformada]["snr_min"])
        usado = float(fila.picker_param_snr_min)
        if not np.isclose(usado, esperado, rtol=0, atol=5e-7):
            problemas.append(f"{fila.familia}/{fila.config_base_id}/{fila.stack}: "
                              f"snr={usado} pero corresponde {esperado}")
            if len(problemas) >= 8:
                break
    if problemas:
        raise RuntimeError("calibracion SNR inconsistente:\n- " + "\n- ".join(problemas))


def _resumen_familias(df):
    salida = []
    for familia, g in _completas(df).groupby("familia", sort=True):
        scores = _finita(g["score"])
        adm = g[scores > -999]
        salida.append({
            "familia": familia,
            "n_bases": int(g["config_base_id"].nunique()),
            "n_contextos_geometricos": int(
                g[["sub", "n_capas", "f_inv_min"]].drop_duplicates().shape[0]),
            "n": int(len(g)),
            "n_admisibles": int(len(adm)),
            "tasa_admisible": float(len(adm) / len(g)),
            "score_mediana_total": float(scores.median()),
            "score_mediana_admisibles": _mediana(adm, "score"),
            "score_mejor": float(scores.max()),
            "misfit_pct_mediana": _mediana(g, "misfit_pct"),
            "z_sop_15L_mediana_m": _mediana(g, "z_sop_15L"),
            "cobertura_mediana": _mediana(g, "cobertura"),
            "energia_curva_mediana": _mediana(g, "energia_curva"),
            "boot_std_mediana": _mediana(g, "boot_std"),
        })
    return sorted(salida,
                  key=lambda x: (x["score_mediana_total"], x["tasa_admisible"],
                                 x["score_mediana_admisibles"] or -np.inf),
                  reverse=True)


def _resumen_stacks(df):
    ok = _completas(df)
    salida = []
    for otro in STACKS[1:]:
        pares = []
        for (familia, config_base_id), g in ok.groupby(["familia", "config_base_id"]):
            a = g[g["stack"] == "mean"]
            b = g[g["stack"] == otro]
            if len(a) != 1 or len(b) != 1:
                continue
            pares.append({
                "familia": familia,
                "config_base_id": config_base_id,
                "score": float(a.iloc[0]["score"] - b.iloc[0]["score"]),
                "misfit_pct": float(a.iloc[0]["misfit_pct"] - b.iloc[0]["misfit_pct"]),
                "z_sop_15L": float(a.iloc[0]["z_sop_15L"] - b.iloc[0]["z_sop_15L"]),
            })
        p = pd.DataFrame(pares)
        p_misfit = p[np.isfinite(p["misfit_pct"])] if len(p) else p
        extremos = []
        if len(p_misfit):
            orden = p_misfit["misfit_pct"].abs().sort_values(ascending=False).index
            for fila in p_misfit.reindex(orden).head(8).itertuples(index=False):
                extremos.append({
                    "familia": fila.familia,
                    "config_base_id": fila.config_base_id,
                    "delta_misfit_pct": float(fila.misfit_pct),
                    "delta_score": float(fila.score),
                })
        no_cero = (p_misfit.loc[p_misfit["misfit_pct"].abs() > 1e-12,
                                "misfit_pct"] if len(p_misfit) else pd.Series(dtype=float))
        salida.append({
            "par": f"mean - {otro}",
            "n_pares": int(len(p)),
            "n_pares_misfit_finito": int(len(p_misfit)),
            "delta_score_mediana": _mediana(p, "score"),
            "delta_misfit_pct_mediana": _mediana(p, "misfit_pct"),
            "delta_z_sop_15L_mediana_m": _mediana(p, "z_sop_15L"),
            "p95_abs_delta_misfit_pct": (float(p_misfit["misfit_pct"].abs().quantile(0.95))
                                           if len(p_misfit) else None),
            "max_abs_delta_misfit_pct": (float(p_misfit["misfit_pct"].abs().max())
                                           if len(p_misfit) else None),
            "n_abs_delta_misfit_mayor_2pp": (int((p_misfit["misfit_pct"].abs() > 2).sum())
                                               if len(p_misfit) else 0),
            "mean_mejor_misfit": int((p_misfit["misfit_pct"] < -1e-12).sum()),
            "otro_mejor_misfit": int((p_misfit["misfit_pct"] > 1e-12).sum()),
            "empates_misfit": int((p_misfit["misfit_pct"].abs() <= 1e-12).sum()),
            "wilcoxon_p_dos_lados": (float(wilcoxon(no_cero).pvalue)
                                      if len(no_cero) else None),
            "casos_extremos": extremos,
        })
    return salida


def _resumen_subarreglos(df):
    salida = []
    for sub, g in _completas(df).groupby("sub", sort=True):
        salida.append({
            "sub": sub,
            "n": int(len(g)),
            "misfit_pct_mediana": _mediana(g, "misfit_pct"),
            "z_sop_15L_mediana_m": _mediana(g, "z_sop_15L"),
            "z_sop_1L_mediana_m": _mediana(g, "z_sop_1L"),
            "boot_std_mediana": _mediana(g, "boot_std"),
        })
    return salida


def _comparabilidad_contextos(df):
    """Cuantifica que presupuesto parejo no significa bloqueo pareado total."""
    por_familia = {}
    for familia, g in _completas(df).groupby("familia", sort=True):
        por_familia[familia] = {
            (str(r.sub), int(r.n_capas), float(r.f_inv_min))
            for r in g.drop_duplicates("config_base_id").itertuples(index=False)
        }
    nombres = sorted(por_familia)
    inter = set.intersection(*(por_familia[n] for n in nombres))
    pares = []
    for i, a in enumerate(nombres):
        for b in nombres[i + 1:]:
            comun = por_familia[a] & por_familia[b]
            pares.append({"familia_a": a, "familia_b": b,
                          "n_contextos_comunes": len(comun),
                          "contextos_identicos": por_familia[a] == por_familia[b]})
    return {
        "definicion_contexto": ["sub", "n_capas", "f_inv_min"],
        "n_contextos_comunes_a_las_nueve": len(inter),
        "pares": pares,
        "nota": ("El presupuesto es igual, pero las familias con hiperparametros "
                 "usan una muestra space-filling de su propia grilla. Solo los "
                 "pares con contextos_identicos admiten una comparacion bloqueada; "
                 "el ranking global es exploratorio."),
    }


def cerrar():
    fuentes = [_fuente_familia(f) for f in FAMILIAS]
    faltantes = [p.name for p in fuentes + [REEMPLAZO] if not p.exists()]
    if faltantes:
        raise FileNotFoundError("faltan corridas balanceadas: " + ", ".join(faltantes))
    originales = []
    for familia, path in zip(FAMILIAS, fuentes):
        d = pd.read_csv(path, low_memory=False)
        originales.append(d[d["familia"] == familia])
    original = pd.concat(originales, ignore_index=True, sort=False)
    reemplazo = pd.read_csv(REEMPLAZO, low_memory=False)
    reemplazo = reemplazo[reemplazo["familia"] == FAMILIA_REEMPLAZADA]
    combinado = pd.concat([original, reemplazo], ignore_index=True, sort=False)

    clave = ["familia", "config_base_id", "stack"]
    completas = _completas(combinado)
    if completas.duplicated(clave).any():
        raise RuntimeError("hay ejecuciones validas duplicadas en el cierre")
    _validar_presupuesto(combinado)
    _validar_snr(combinado)

    combinado.to_csv(SALIDA, index=False)
    combinado.to_parquet(SALIDA_PARQUET, index=False)
    motivos = (completas.loc[_finita(completas["score"]) <= -999, "score_motivo"]
               .fillna("sin motivo").value_counts().head(12))
    resumen = {
        "estado": "ok",
        "metodo": ("familias puras reanudadas desde nocturno y repeticion "
                   "completa de los cuatro pickers con SNR calibrado por "
                   "transformada y ancho Morlet"),
        "presupuesto_por_familia": PRESUPUESTO,
        "stacks": list(STACKS),
        "n_familias": int(completas["familia"].nunique()),
        "n_filas_validas": int(len(completas)),
        "n_exclusiones_documentadas": int(len(combinado) - len(completas)),
        "fuentes": list(dict.fromkeys([p.name for p in fuentes] + [REEMPLAZO.name])),
        "csv_final": SALIDA.name,
        "parquet_final": SALIDA_PARQUET.name,
        "familias": _resumen_familias(combinado),
        "stacks_pareados": _resumen_stacks(combinado),
        "subarreglos": _resumen_subarreglos(combinado),
        "comparabilidad_contextos": _comparabilidad_contextos(combinado),
        "motivos_descalificacion": [
            {"motivo": str(k), "n": int(v)} for k, v in motivos.items()
        ],
    }
    RESUMEN.write_text(json.dumps(_limpiar(resumen), indent=2,
                                  ensure_ascii=False), encoding="utf-8")
    print("OK: 9 familias x 16 bases x 3 stacks = 432 ejecuciones comparables")
    print("->", SALIDA)
    print("->", SALIDA_PARQUET)
    print("->", RESUMEN)
    return resumen


if __name__ == "__main__":
    cerrar()
