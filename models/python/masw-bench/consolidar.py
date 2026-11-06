"""Consolida TODO lo generado en una sola carpeta y una sola tabla maestra.

    informe/
      datos/     tabla maestra + copia de cada CSV fuente
      figuras/   todas las imagenes
      md/        todos los documentos
      INFORME_COMPLETO.pdf

EL PROBLEMA CENTRAL DE ESTA CONSOLIDACION
-----------------------------------------
No todas las filas historicas son comparables entre si, y juntarlas en una
tabla sin decirlo seria repetir el error que el benchmark ya cometio ocho
veces. Hay tres cortes que rompen la comparabilidad:

1. **La version del score.** El score se reescribio el 2026-08-23 (novena y
   decima cara de la trampa). Las filas viejas traen un `score` calculado con
   la formula vieja, que premiaba profundidad apoyada en un borde. NO se puede
   recalcular el score nuevo sobre ellas porque les faltan las columnas que el
   nuevo necesita (`borde_del_max`, `energia_mask_inv`, `cobertura`,
   `span_f_inv`). Se marcan con `score_version = "vieja"` y su score NO se
   mezcla en ningun ranking.

2. **La mascara de apertura.** Las corridas anteriores a la cuarta cara usaban
   la apertura global fija de 40 m en vez de la del sub-arreglo. Se detecta
   por la ausencia de la columna `apertura_real_m`.

3. **El passthrough de parametros.** Antes del arreglo, los `param_*` se
   registraban pero no llegaban a la transformada, asi que todas las variantes
   de una misma transformada dan resultados identicos. Se detecta porque el
   archivo es anterior al v2/v3 del nombre.

Lo que SI es comparable entre todas las corridas son las METRICAS CRUDAS
(misfit, energia, boot_std, lambda, n_puntos), porque salen del dato y no de
la funcion de puntuacion. Por eso la tabla maestra guarda las metricas y trata
al score como un campo mas, con su procedencia al lado.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd


def _valor_parquet(v):
    """Normaliza columnas ``object`` heterogeneas para Arrow.

    Los CSV historicos mezclan booleanos, texto y, ocasionalmente, estructuras
    JSON en una misma columna. CSV puede representarlo sin ambiguedad, pero
    Arrow exige un unico tipo por columna. La tabla maestra conserva los tipos
    numericos y convierte solo esas columnas heterogeneas a texto nullable.
    """
    if v is None:
        return None
    if isinstance(v, (dict, list, tuple)):
        return json.dumps(v, ensure_ascii=False, sort_keys=True)
    try:
        ausente = pd.isna(v)
        if isinstance(ausente, (bool, np.bool_)) and ausente:
            return None
    except (TypeError, ValueError):
        pass
    return str(v)


def _compatible_con_parquet(df):
    """Devuelve una copia serializable por pyarrow sin alterar el CSV."""
    salida = df.copy()
    for columna in salida.columns:
        if pd.api.types.is_object_dtype(salida[columna].dtype):
            salida[columna] = salida[columna].map(_valor_parquet).astype("string")
    return salida

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
INFORME = HERE / "informe"
MD = INFORME / "md"
from rutas_bench import (
    CACHE,
    DATOS,
    FIGURAS as FIGURAS_BASE,
    FIGURAS_ENTREGABLES as FIGURAS,
)

# Corridas cuyo `score` fue calculado con la formula VIEJA (anterior al cierre
# de la novena cara). Su score no entra a ningun ranking.
SCORE_NUEVO = ("experimentos_balanceado_final",
               "experimentos_ablation_censura_real")

# Que etapa del benchmark produjo cada archivo, para poder decir de donde sale
# cada numero sin tener que reconstruirlo.
ORIGEN = {
    "experimentos_e1": "etapa 1 - ablacion de una etapa por vez",
    "experimentos_e1_v2": "etapa 1 (v2, mascara de apertura corregida)",
    "experimentos_e2": "etapa 2 - cartesiano entre supervivientes",
    "experimentos_e2_v2": "etapa 2 (v2, con bootstrap)",
    "experimentos_e3": "etapa 3 - finalistas con ensamble",
    "experimentos_e3_v2": "etapa 3 (v2)",
    "experimentos_e4_sub": "etapa 4a - barrido de 26 sub-arreglos",
    "experimentos_e4_sub_v3": "etapa 4a (v3)",
    "experimentos_e4_sub_v3_park": "etapa 4a (v3, park)",
    "experimentos_e4_sub_v3_cwt": "etapa 4a (v3, cwt)",
    "experimentos_e4_par": "etapa 4b - barrido fino de parametros",
    "experimentos_e4_par_v2": "etapa 4b (v2, passthrough de parametros arreglado)",
    "experimentos_e5_park": "etapa 5 - park",
    "experimentos_e5_cwt_stockwell": "etapa 5 - cwt_stockwell",
    "experimentos_balanceado_nocturno": "PRESUPUESTO PAREJO (2026-08-23, score nuevo)",
    "experimentos_balanceado_final": "PRESUPUESTO PAREJO FINAL (9 x 16 x 3, score nuevo)",
    "experimentos_ablation_censura_real": "ablacion pareada Park DP vs censura SNR real",
    "experimentos_balanceado_validacion_p3": "validacion estructural del balanceado",
    "experimentos_balanceado_validacion_p3_ok": "validacion estructural del balanceado",
    "bench": "barrido inicial de transformadas",
}

# Columnas que identifican una configuracion de pipeline.
CLAVES = ["preset", "align", "stack", "mute", "blanqueo", "polaridad",
          "transformada", "picker", "sub", "apertura", "modos", "n_capas",
          "monotono"]

# Metricas comparables entre TODAS las corridas (salen del dato, no del score).
METRICAS = ["c_12_30Hz", "misfit_pct", "z_sop_15L", "z_sop_1L", "z_confiable",
            "lambda_max_usada", "n_puntos_inv", "boot_std", "boot_n",
            "energia_curva", "energia_norm", "energia_mask", "energia_rama",
            "energia_mask_inv", "energia_rama_inv", "cobertura",
            "pegado_alias", "pegado_tope", "pegado_lambda", "borde_del_max",
            "span_f_inv", "caida_sin_el_max", "vs_super", "vs_fondo", "vs30",
            "apertura_real_m", "dx_real", "peak_bg", "contraste", "runtime_s",
            "f_inv_min_real", "f_inv_max_real", "inv_ok"]


def _preparar_carpetas():
    for d in (INFORME, DATOS, FIGURAS, MD):
        d.mkdir(exist_ok=True)


def cargar_experimentos():
    """Una fila por experimento de pipeline, de todas las corridas historicas."""
    filas = []
    for p in sorted(CACHE.glob("experimentos_*.csv")) + [CACHE / "bench.csv"]:
        if not p.exists() or "_smoke_" in p.name:
            continue
        # Las corridas nocturnas son fragmentos diagnosticos y una de ellas
        # contiene el dp_censurado previo a la calibracion SNR real. Cuando el
        # cierre existe, solo su union validada entra a la tabla maestra.
        if ((CACHE / "experimentos_balanceado_final.csv").exists()
                and p.stem.startswith("experimentos_balanceado_nocturno")):
            continue
        tag = p.stem.replace("experimentos_", "")
        try:
            df = pd.read_csv(p, low_memory=False)
        except Exception as exc:                                # noqa: BLE001
            print("   no se pudo leer %s: %s" % (p.name, exc))
            continue
        if df.empty:
            continue
        df["_archivo"] = p.name
        df["_origen"] = ORIGEN.get(p.stem, ORIGEN.get(tag, tag))
        df["score_version"] = "nueva" if p.stem in SCORE_NUEVO else "vieja"
        # la mascara de apertura correcta se detecta por esta columna
        df["mascara_apertura_ok"] = "apertura_real_m" in df.columns
        filas.append(df)
    if not filas:
        return pd.DataFrame()
    todo = pd.concat(filas, ignore_index=True, sort=False)
    for c in CLAVES + METRICAS + ["score", "estado", "error", "score_motivo"]:
        if c not in todo.columns:
            todo[c] = np.nan
    # identificador legible de la configuracion
    todo["pipeline"] = (todo["transformada"].astype(str) + " | "
                        + todo["sub"].fillna(todo["apertura"]).astype(str) + " | "
                        + todo["picker"].astype(str) + " | "
                        + todo["stack"].astype(str))
    cols = ["pipeline", "_origen", "_archivo", "score_version",
            "mascara_apertura_ok", "estado", "score", "score_motivo"] + CLAVES + METRICAS
    extra = [c for c in todo.columns if c.startswith("param_")]
    return todo[[c for c in cols + extra if c in todo.columns]]


def resumen_por_tecnica(df, etapa):
    """Rendimiento de cada opcion de una etapa, sobre metricas CRUDAS.

    Se usan metricas crudas y no el score justamente porque el score cambio: un
    ranking por score mezclaria dos funciones de puntuacion distintas. La
    mediana es robusta a que cada opcion aparezca un numero distinto de veces,
    y `n` se reporta siempre al lado para que se vea el desbalance que este
    benchmark tuvo desde el principio.
    """
    ok = df[(df["estado"] == "ok") & (df["inv_ok"] == 1)]
    if ok.empty or etapa not in ok.columns:
        return pd.DataFrame()
    g = ok.groupby(ok[etapa].astype(str))
    out = pd.DataFrame({
        "n": g.size(),
        "misfit_med": g["misfit_pct"].median(),
        "misfit_mejor": g["misfit_pct"].min(),
        "z15L_med": g["z_sop_15L"].median(),
        "z15L_mejor": g["z_sop_15L"].max(),
        "energia_med": g["energia_curva"].median(),
        "boot_med": g["boot_std"].median(),
        "alias_med": g["pegado_alias"].median(),
    })
    return out.sort_values("misfit_med")


def cargar_bench_pickers():
    p = CACHE / "bench_pickers_sinteticos.csv"
    return pd.read_csv(p) if p.exists() else pd.DataFrame()


def cargar_inversion():
    p = CACHE / "inversion_bandas.csv"
    return pd.read_csv(p) if p.exists() else pd.DataFrame()


def cargar_adversarial():
    out = {}
    for p in sorted(CACHE.glob("adversarial_*.csv")):
        try:
            out[p.stem.replace("adversarial_", "")] = pd.read_csv(p)
        except Exception:                                        # noqa: BLE001
            pass
    return out


def frescura(verbose=True):
    """Avisa si alguna copia de informe/ quedo mas vieja que su original.

    Existe porque paso: se corrigio HALLAZGOS.md (seccion 16, que DESMIENTE una
    conclusion de la seccion 15) y el PDF se genero desde la copia vieja de
    informe/md/, o sea que salio con la version sin corregir y sin que nada
    avisara. Un artefacto derivado obsoleto que se ve perfecto es peor que uno
    que falta: el que falta se nota.

    Devuelve la lista de archivos rancios. Quien genera el PDF tiene que
    llamar a esto y ABORTAR si no esta vacia.
    """
    rancios = []
    for src in HERE.glob("*.md"):
        if src.name.startswith("informe"):
            continue
        dst = MD / src.name
        if dst.exists() and dst.stat().st_mtime < src.stat().st_mtime - 1:
            rancios.append(src.name)
    if verbose and rancios:
        print("COPIAS RANCIAS en informe/md/: %s" % ", ".join(rancios))
        print("   corre consolidar.py antes de generar el PDF")
    return rancios


def copiar_artefactos():
    """Trae a informe/ todo lo que ya existe disperso en el repo."""
    n = 0
    for src in list(HERE.glob("*.md")):
        if src.name.startswith("informe"):
            continue
        shutil.copy2(src, MD / src.name); n += 1
    for sub, d in (("figuras", FIGURAS_BASE),
                   ("figuras_informe", HERE / "figuras_informe")):
        if d.is_dir():
            for img in d.glob("*.png"):
                shutil.copy2(img, FIGURAS / ("%s__%s" % (sub, img.name))); n += 1
    for p in (list(CACHE.glob("*.csv")) + list(CACHE.glob("*.json"))
              + list(CACHE.glob("*.parquet"))):
        if "smoke" in p.name:
            continue
        shutil.copy2(p, DATOS / p.name); n += 1
    for p in CACHE.glob("auditoria_*.txt"):
        shutil.copy2(p, MD / (p.stem + ".md")); n += 1
    return n


def main():
    _preparar_carpetas()
    print("=" * 78)
    print("CONSOLIDACION")
    print("=" * 78)
    df = cargar_experimentos()
    print("experimentos de pipeline: %d filas de %d archivos"
          % (len(df), df["_archivo"].nunique() if len(df) else 0))
    if len(df):
        ok = df[df["estado"] == "ok"]
        print("   %d ok | %d con inversion valida | %d excluidos | %d error"
              % (len(ok), int((df["inv_ok"] == 1).sum()),
                 int((df["estado"] == "excluido").sum()),
                 int((df["estado"] == "error").sum())))
        print("   score nuevo: %d filas | score viejo (no comparable): %d filas"
              % (int((df["score_version"] == "nueva").sum()),
                 int((df["score_version"] == "vieja").sum())))
        print("   configuraciones distintas: %d" % df["pipeline"].nunique())
        df.to_csv(DATOS / "todos_los_pipelines.csv", index=False)
        try:
            _compatible_con_parquet(df).to_parquet(
                DATOS / "todos_los_pipelines.parquet", index=False)
            print("   -> datos/todos_los_pipelines.csv y .parquet")
        except Exception as exc:                                 # noqa: BLE001
            print("   -> datos/todos_los_pipelines.csv (parquet no disponible: %s)"
                  % str(exc)[:60])

        for etapa in ("transformada", "picker", "stack", "sub", "blanqueo",
                      "mute", "polaridad", "n_capas", "align"):
            r = resumen_por_tecnica(df, etapa)
            if not r.empty:
                r.to_csv(DATOS / ("rendimiento_por_%s.csv" % etapa))
        print("   -> datos/rendimiento_por_*.csv (9 etapas)")

    bp = cargar_bench_pickers()
    if not bp.empty:
        bp.to_csv(DATOS / "bench_pickers_sinteticos.csv", index=False)
        print("banco de pickers sinteticos: %d configuraciones" % len(bp))
    iv = cargar_inversion()
    if not iv.empty:
        print("configuraciones de inversion con bandas: %d" % len(iv))
    ad = cargar_adversarial()
    if ad:
        print("ataques adversariales: %s"
              % ", ".join("%s (%d)" % (k, len(v)) for k, v in ad.items()))

    n = copiar_artefactos()
    print("\nartefactos copiados a informe/: %d" % n)
    print("   md/     %d" % len(list(MD.glob("*"))))
    print("   datos/  %d" % len(list(DATOS.glob("*"))))
    print("   figuras/%d" % len(list(FIGURAS.glob("*"))))
    return df, bp, iv, ad


if __name__ == "__main__":
    main()
