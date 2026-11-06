"""Verifica los artefactos finales sin volver a ejecutar los calculos largos."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from pypdf import PdfReader
from scipy.stats import binomtest

import procedencia

HERE = Path(__file__).resolve().parent
from rutas_bench import CACHE, DATOS, INFORME_ENTREGABLES


def _json(nombre):
    return json.loads((CACHE / nombre).read_text(encoding="utf-8"))


def verificar_snr():
    d = _json("snr_min_real.json")
    assert set(d["morlet_by_n_cycles"]) == {"4", "6", "8", "10"}
    assert d["transforms"]["cwt_morlet"] == d["morlet_by_n_cycles"]["6"]
    escenarios = [d["transforms"]["park"], d["transforms"]["cwt_stockwell"],
                  *d["morlet_by_n_cycles"].values()]
    assert all(x["coverage"] >= 0.90 for x in escenarios)
    assert all(x["snr_min"] < 1.30 for x in escenarios)


def verificar_sev():
    for nombre, votos in (("inversion_velocidad_sev.json", 0),
                          ("inversion_velocidad_sev_incluye_1m.json", 10)):
        d = _json(nombre)
        c = d["_contraste_pareado"]
        assert c["n_boot"] == 24 and c["votos_descenso_4_15m"] == votos
        ci = binomtest(votos, 24, 0.5, alternative="two-sided").proportion_ci(
            0.95, method="wilson")
        assert np.allclose(c["wilson_95"], [ci.low, ci.high])
        assert min(x["delta_misfit"] for x in c["pares"]) >= -1e-10
        assert d["_veredicto"]["codigo"].startswith("sin_evidencia")


def verificar_nu():
    d = _json("sensibilidad_nu_capas.json")
    assert d["meta"]["n_seeds"] == 6 and len(d["escenarios"]) == 5
    assert all(x["ok"] == 1 and len(x["nu"]) == 3
               for x in d["escenarios"].values())
    assert np.isclose(d["envolvente"]["ancho_mediano_m_s"], 42.47091581882955)
    assert np.isclose(d["envolvente"]["ancho_maximo_m_s"], 132.11551563345498)


def verificar_balanceado():
    csv = CACHE / "experimentos_balanceado_final.csv"
    parquet = CACHE / "experimentos_balanceado_final.parquet"
    d = pd.read_csv(csv, low_memory=False)
    q = pd.read_parquet(parquet)
    assert len(d) == len(q) == 456
    ok = d[(d["estado"] == "ok")
           & (pd.to_numeric(d["presupuesto_contabilizado"], errors="coerce") == 1)]
    assert len(ok) == 432 and ok["familia"].nunique() == 9
    assert (ok.groupby("familia").size() == 48).all()
    assert (ok.groupby("familia")["config_base_id"].nunique() == 16).all()
    assert (ok.groupby(["familia", "config_base_id"])["stack"].nunique() == 3).all()
    assert np.isfinite(pd.to_numeric(ok["score"], errors="coerce")).all()
    resumen = _json("resumen_balanceado_final.json")
    assert resumen["estado"] == "ok" and resumen["n_filas_validas"] == 432
    assert resumen["n_exclusiones_documentadas"] == 24
    assert resumen["comparabilidad_contextos"]["n_contextos_comunes_a_las_nueve"] == 2
    stacks = resumen["stacks_pareados"]
    assert all(x["n_pares"] == 144 and x["n_pares_misfit_finito"] == 93
               for x in stacks)


def verificar_ablation():
    d = _json("resumen_ablation_censura_real.json")
    assert d["estado"] == "ok" and d["n_pares"] == 48
    assert d["admisibles_dp"] == 25 and d["admisibles_censurado"] == 18
    assert d["cambios_admisibilidad"] == {
        "ambos": 18, "solo_dp": 7, "solo_censurado": 0, "ninguno": 23}
    assert np.isclose(d["deltas_dp_menos_censurado"]["wilcoxon_p_dos_lados"],
                      0.2522493600845337)


def verificar_consolidado_y_pdf():
    maestro = pd.read_csv(DATOS / "todos_los_pipelines.csv",
                          low_memory=False)
    maestro_parquet = pd.read_parquet(
        DATOS / "todos_los_pipelines.parquet")
    assert len(maestro) == len(maestro_parquet) == 1051
    assert maestro["pipeline"].nunique() == 444
    final = maestro[(maestro["_archivo"] == "experimentos_balanceado_final.csv")
                    & (maestro["score_version"] == "nueva")]
    assert len(final) == 456
    assert not maestro["_archivo"].str.contains("nocturno_", na=False).any()
    assert not procedencia.verificar(verbose=False)

    pdf = INFORME_ENTREGABLES / "INFORME_COMPLETO.pdf"
    assert pdf.stat().st_size > 1_000_000
    lector = PdfReader(str(pdf))
    assert len(lector.pages) >= 60
    texto = "\n".join((p.extract_text() or "") for p in lector.pages)
    for frase in ("1,065349", "0/24", "42,5 m/s", "Benchmark parejo final",
                  "Contraste con el estudio hidrogeológico"):
        assert frase in texto, frase


def main():
    verificar_snr()
    verificar_sev()
    verificar_nu()
    verificar_balanceado()
    verificar_ablation()
    verificar_consolidado_y_pdf()
    print("OK cierre: SNR, SEV, nu(z), 432 ejecuciones, CSV/Parquet, trazabilidad y PDF")


if __name__ == "__main__":
    main()
