"""Trazabilidad: de cada hallazgo al comando que lo reproduce.

Esto NO es documentacion decorativa. Es el requisito para que el libro de tesis
pueda defender cada numero: un tercero tiene que poder tomar el repo, correr un
comando y obtener la misma cifra. Si un hallazgo no tiene entrada aca, no
deberia citarse.

Cada entrada declara:
  hallazgo    la afirmacion, en una linea
  seccion     donde esta escrito (HALLAZGOS.md u OVERNIGHT_FINDINGS.md)
  numeros     las cifras concretas que sostiene
  script      el archivo que lo produce
  comando     como reproducirlo, tal cual se escribe en la terminal
  datos       el archivo de salida donde queda la evidencia
  commit      el commit en el que se genero
  minutos     cuanto tarda, para que nadie lo lance a ciegas
  notas       lo que hay que saber antes de creerle al numero

`verificar()` chequea que los archivos declarados existan de verdad. Un
manifiesto que promete archivos inexistentes es peor que no tener manifiesto.
"""
from __future__ import annotations

import csv
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
from rutas_bench import CACHE, DATOS


def _ruta_dato(ruta: str) -> Path:
    if ruta.startswith("cache/"):
        return CACHE / ruta.removeprefix("cache/")
    if ruta.startswith("informe/datos/"):
        return DATOS / ruta.removeprefix("informe/datos/")
    return HERE / ruta


def _commit():
    try:
        return subprocess.run(["git", "log", "-1", "--format=%h"], cwd=HERE,
                              capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception:                                            # noqa: BLE001
        return "?"


REGISTRO = [
    dict(
        id="P1-picker",
        hallazgo="En verdad sintetica dp_censurado evita huecos; sobre dato real "
                 "Park+DP queda baseline y la censura es QC. DP->KF->RTS no gana",
        seccion="HALLAZGOS 12 / OVERNIGHT 1 y 3",
        numeros="err_pond: dp_censurado 2,31 | dp 2,34 | kf_prior_dp 2,29 | "
                "dp_kf_rts 3,09 | dp_multipico 7,92 | kalman_viejo 6,41",
        script="bench_pickers.py",
        comando="python -u bench_pickers.py --presupuesto 60 --semillas 3",
        datos="cache/bench_pickers_sinteticos.csv, cache/mejores_pickers.json",
        minutos=20,
        notas="Verdad conocida sobre 6 regimenes sinteticos. El criterio es "
              "err_pond = RMSE/sqrt(cobertura) para que censurar los puntos "
              "dificiles no sea una forma de ganar. CUIDADO: la primera version "
              "del banco no barria lam/max_jump en las familias hibridas y daba "
              "err_pond 8-10 para ellas; el resultado solo es valido con el "
              "presupuesto parejo.",
    ),
    dict(
        id="P1-inventa",
        hallazgo="El DP entrega curva en el 100 % de las frecuencias de un hueco "
                 "donde solo hay ruido; la censura por pico/fondo lo lleva a 0 % "
                 "sin costo de exactitud",
        seccion="HALLAZGOS 12.2",
        numeros="falsos_hueco: dp 100 % | dp_censurado 0 % | err_pond 2,34 vs 2,31",
        script="bench_pickers.py, test_picking_kf.py",
        comando="python -u test_picking_kf.py",
        datos="cache/bench_pickers_sinteticos.csv (columna falsos_hueco)",
        minutos=1,
        notas="La censura por energia RELATIVA (e_min) no sirve: se normaliza por "
              "el maximo de la propia fila y una fila de puro ruido da ~1. Hace "
              "falta el criterio absoluto pico/fondo (snr_min).",
    ),
    dict(
        id="P1-QR",
        hallazgo="R(f) adaptativa responde en el sentido correcto a los cinco "
                 "ingredientes, y el prior se apaga solo cuando S crece",
        seccion="OVERNIGHT 2",
        numeros="R sube x16,0 (FWHM) x19,0 (SNR) x16,8 (2do pico) x9,0 (energia) "
                "x2,0 (ambiguedad). Mejor punto: beta=0,1 q_c=0,05 q_slope=0,05 r0=1,0",
        script="picking_kf.py, test_picking_kf.py",
        comando="python -u test_picking_kf.py",
        datos="salida por consola (todas las aserciones)",
        minutos=1,
        notas="beta optimo es el MAS CHICO de la grilla: el prior ayuda cuando "
              "apenas empuja. Con beta grande el filtro manda sobre el dato.",
    ),
    dict(
        id="P3-capas",
        hallazgo="Con 5 capas la mitad de la incertidumbre de Vs(z) es del "
                 "optimizador; con 3 capas toda es del dato",
        seccion="HALLAZGOS 15.1 / OVERNIGHT 7",
        numeros="park 22-42: 3 capas CV 3,0 % y 100 % del dato | 5 capas CV 8,1 % "
                "y 56 % del dato | LIBRE CV 69,0 %",
        script="correr_inversion.py, inversion_bandas.py, curvas_boot.py",
        comando="python -u correr_inversion.py --n-boot 24 --n-seeds 5",
        datos="cache/inversion_bandas.csv, cache/bandas_*.npz",
        minutos=197,
        notas="Descomposicion ANOVA sobre la grilla completa 24 bootstrap x 5 "
              "semillas = 120 inversiones por configuracion. z_informativa esta "
              "CENSURADA por arriba por la grilla de consulta: 11,0 m significa "
              "'informativa en todo el rango que se pudo preguntar'.",
    ),
    dict(
        id="P3-multimodo",
        hallazgo="M0+M1 reduce la NO UNICIDAD, no el error de ajuste, y solo donde "
                 "el fundamental es ambiguo. El modo 2 no es identificable",
        seccion="HALLAZGOS 15.2 / OVERNIGHT 6",
        numeros="cwt_stockwell 22-46: CV 64,9 -> 24,0 % con misfit 4,20 -> 6,96 %. "
                "M0+M1+M2: misfit 9,7-11,6 % (por encima del umbral de rechazo)",
        script="correr_inversion.py",
        comando="python -u correr_inversion.py --n-boot 24 --n-seeds 5",
        datos="cache/inversion_bandas.csv (columnas modos, cv_med_pct, misfit_med_pct)",
        minutos=197,
        notas="En park 22-42, donde el fundamental ya esta restringido, el "
              "multimodo NO aporta y empeora el ajuste.",
    ),
    dict(
        id="P4-robustez",
        hallazgo="c(f) es una propiedad del dato (2 m/s entre metodos); Vs(z) y la "
                 "geometria no lo son",
        seccion="HALLAZGOS 14 / OVERNIGHT 9",
        numeros="cambiar transformada 2,28 m/s | cambiar picker 1,89 m/s | "
                "quitar 2 offsets 29,76 m/s | perturbar c(f) 39,4 % en Vs | "
                "cambiar semilla CV 17,2 %",
        script="adversarial.py",
        comando="python -u adversarial.py --rapido",
        datos="cache/adversarial_*.csv (8 archivos, 261 casos)",
        minutos=4,
        notas="La geometria pesa TRECE VECES mas que el procesamiento. Es el "
              "argumento cuantitativo de que lo que falta es dato, no algoritmo.",
    ),
    dict(
        id="P4-monotonia",
        hallazgo="La monotonia oculta el 100 % de una inversion de velocidad "
                 "conocida; sigue siendo el supuesto correcto",
        seccion="HALLAZGOS 14.1",
        numeros="error de Vs: gradiente 7,2 % | contraste a 5 m 13,5 % | "
                "inversion de velocidad 39,5 %. Sin monotonia: 107 % (HALLAZGOS 2)",
        script="adversarial.py",
        comando="python -u adversarial.py --ataque verdad_sintetica",
        datos="cache/adversarial_verdad_sintetica.csv",
        minutos=2,
        notas="Es el numero que hay que escribir en la tesis al declarar el "
              "supuesto: no lo atenua, lo borra.",
    ),
    dict(
        id="T9-novena",
        hallazgo="NOVENA cara de la trampa: el score consumia una ruta sin filtros "
                 "de borde mientras los parches vivian en una metrica que no se leia",
        seccion="HALLAZGOS 11 / OVERNIGHT 11.1",
        numeros="picker que inventa 6 puntos: score 16,45 contra 5,99 del honesto, "
                "con misfit 0,063 %. 20 filas del cache con z = 1,5*L/2 exacto",
        script="pipeline.py",
        comando="python -u -c \"import sys;sys.path.insert(0,'.');import buscar_fino as bf;print(bf.evaluar_sub(dict(preset='largo',align='trigger',stack='mean',mute='vel',blanqueo='off',polaridad='off',transformada='park',picker='dp',modos=1,n_capas=3,monotono=True,sub='22-42'),0,n_boot=0).get('score'))\"  # y ver cache/auditoria_adversarial.txt seccion E1",
        datos="cache/auditoria_adversarial.txt, informe/md/auditoria_adversarial.md",
        minutos=0,
        notas="El filtro de bordes NO alcanza: la trampa se sienta en c=297 con el "
              "tope en 300 y sobrevive. Lo que la mata es la energia sobre los "
              "PUNTOS INVERTIDOS (brecha 0,161 contra 0,021 promediando todo).",
    ),
    dict(
        id="T10-decima",
        hallazgo="DECIMA cara: los pickers con censura, agregados para cerrar la "
                 "novena, se pueden usar para ganar borrando la curva",
        seccion="HALLAZGOS 13 / OVERNIGHT 11.2",
        numeros="dp_censurado con e_min=0,75: score 5,83 -> 7,55 (+29,5 %) con "
                "cobertura 1,00 -> 0,43",
        script="adversarial.py (buscar_metricas_explotables)",
        comando="python -u adversarial.py --ataque metricas_explotables",
        datos="cache/adversarial_metricas_explotables.csv",
        minutos=2,
        notas="Regla que queda: cada control nuevo es una palanca nueva. Cerrado "
              "con gate de cobertura (< 0,70 descalifica).",
    ),
    dict(
        id="T-calibracion",
        hallazgo="Los umbrales de los gates se fijaron midiendo la distribucion "
                 "sobre 26 sub-arreglos honestos, no eligiendo numeros redondos",
        seccion="OVERNIGHT 11.4",
        numeros="energia_mask_inv p05=0,810 vs trampa 0,654 -> gate 0,70 | "
                "cobertura p05=1,000 vs trampa 0,43 -> gate 0,70 | "
                "energia_rama_inv p05=0,471 -> NO es gate, es castigo graduado",
        script="pipeline.py (funcion score), buscar_fino.evaluar_sub",
        comando="ver OVERNIGHT_FINDINGS.md seccion 11.4 para el script de calibracion",
        datos="salida por consola; los umbrales estan en pipeline.score",
        minutos=8,
        notas="energia_rama_inv iba a ser gate en 0,50 y la calibracion lo "
              "desmintio: 14-42 da 0,364 con misfit 1,12 %, de los mejores.",
    ),
    dict(
        id="P2-balanceado",
        hallazgo="Presupuesto experimental parejo entre familias, con los tres "
                 "apilados pareados sobre las mismas configuraciones",
        seccion="OVERNIGHT 4 y 5",
        numeros="9 x 16 x 3 = 432 filas + 24 F-J excluidas. Admisibles: park_dp "
                "25/48; censurado 15; Morlet 12; Stockwell 9; FJ-mod 9; FJ 1; "
                "los tres hibridos 0. Stacks: 144 pares; cola maxima 27,8 pp",
        script="bench_balanceado.py, cerrar_balanceado.py",
        comando="python -u bench_balanceado.py --presupuesto 16 --seed 0; "
                "python cerrar_balanceado.py",
        datos="cache/experimentos_balanceado_final.csv, cache/resumen_balanceado_final.json",
        minutos=456,
        notas="Es la unica corrida cerrada con el score NUEVO. dp_censurado se "
              "repitio con snr_min calibrado por transformada; el cierre rechaza "
              "automaticamente cualquier familia que no tenga 16 x 3 filas.",
    ),
    dict(
        id="P2-censura-real",
        hallazgo="La censura SNR evita huecos sinteticos pero no mejora el "
                 "pipeline Park real cuando se aisla en una ablacion pareada",
        seccion="HALLAZGOS 21.1 / OVERNIGHT 13 / informe 2.2",
        numeros="48 pares: admisibles DP 25, censurado 18; 0 rescates, 7 perdidas; "
                "delta misfit DP-censurado +0,1875 pp, p=0,252; delta cobertura +0,079",
        script="ablation_censura_real.py",
        comando="python ablation_censura_real.py",
        datos="cache/experimentos_ablation_censura_real.csv, cache/pares_ablation_censura_real.csv, cache/resumen_ablation_censura_real.json",
        minutos=4,
        notas="Unica diferencia: picker DP -> dp_censurado con snr_min Park "
              "1,283771. Conserva las mismas 16 bases, tres stacks y seed.",
    ),
    dict(
        id="H18-snr-real",
        hallazgo="snr_min=3 sintetico no es transportable; el umbral debe medirse "
                 "por transformada sobre mitades disjuntas del dato real",
        seccion="HALLAZGOS 18 / informe 2.2",
        numeros="park 1,283771 (cobertura 0,933) | Stockwell 1,191135 (0,907) | "
                "Morlet 4/6/8/10 ciclos: 1,065349 / 1,179352 / 1,189000 / "
                "1,138859 (cobertura 0,907-0,947); con 3,0: 0-0,08",
        script="calibrar_snr_real.py, test_calibrar_snr_real.py",
        comando="python calibrar_snr_real.py; python test_calibrar_snr_real.py",
        datos="cache/snr_min_real.json, cache/snr_min_real_frecuencias.csv",
        minutos=3,
        notas="Cuatro particiones disjuntas; una frecuencia necesita acuerdo de "
              "cresta en 3/4 y el umbral conserva al menos 90 % de la banda. "
              "No usa score, inversion ni profundidad.",
    ),
    dict(
        id="H19-nu-capas",
        hallazgo="La envolvente de nu(z) afecta poco la Vs somera y mucho la "
                 "profunda, aun con misfits indistinguibles",
        seccion="HALLAZGOS 19 / informe 2.8",
        numeros="cinco escenarios x seis semillas; ancho mediano 42,5 m/s, "
                "maximo 132,1 m/s; variacion superficial 1,9 m/s",
        script="sensibilidad_nu_capas.py",
        comando="python sensibilidad_nu_capas.py",
        datos="cache/sensibilidad_nu_capas.json",
        minutos=9,
        notas="Son esquinas de sensibilidad, no una posterior de nu. inversion.py "
              "acepta y registra ahora un nu por capa.",
    ),
    dict(
        id="H20-sev",
        hallazgo="El MASW no aporta evidencia positiva de una inversion de Vs en "
                 "la interfaz SEV de 4,15 m",
        seccion="HALLAZGOS 20 / informe 2.7 / contraste hidrogeologico 6.3",
        numeros="interfaces 2,06/4,15 m: 0/24 descensos, IC95 0-13,8 %; "
                "sensibilidad incluyendo 1 m: 10/24, IC95 24,5-61,2 %, p=0,846",
        script="test_inversion_velocidad.py",
        comando="python test_inversion_velocidad.py",
        datos="cache/inversion_velocidad_sev.json, cache/inversion_velocidad_sev_incluye_1m.json",
        minutos=67,
        notas="Comparacion pareada, cuatro semillas por modelo y bootstrap. La "
              "solucion monotona se inyecta al problema libre. La interfaz de "
              "1 m esta fuera de la resolucion defendible y solo es sensibilidad.",
    ),
    dict(
        id="P5-mediciones",
        hallazgo="Sobra apertura y falta baja frecuencia; la tarea de mayor retorno "
                 "es bajar el filtro pasa-altos del hardware",
        seccion="FINAL_MEASUREMENTS.md",
        numeros="lambda invertida 20-22 m con L = 20, 24 y 32 m (no crece con L). "
                "HPF a 6,5 Hz cuesta -4,3 dB a 5 Hz y -7,6 dB a 3 Hz. "
                "Peso caido de 40 kg: +14 dB sobre el mazo",
        script="analisis manual sobre HALLAZGOS.md y los datos de campo",
        comando="ver FINAL_MEASUREMENTS.md, todas las cuentas estan a la vista",
        datos="FINAL_MEASUREMENTS.md (14 secciones)",
        minutos=0,
        notas="El tiempo de campo NO lo explican los golpes (R2 = 0,005 sobre 25 "
              "pares de timestamps): el costo es por offset, ~12,2 min.",
    ),
    dict(
        id="CONS-tabla",
        hallazgo="Tabla maestra de todos los pipelines probados en todas las "
                 "investigaciones",
        seccion="OVERNIGHT / informe",
        numeros="1051 experimentos de pipeline, 444 configuraciones distintas, "
                "de 19 conjuntos consolidados",
        script="consolidar.py",
        comando="python -u consolidar.py",
        datos="informe/datos/todos_los_pipelines.csv, rendimiento_por_*.csv",
        minutos=1,
        notas="La columna score_version separa las filas comparables de las que "
              "no lo son. Las metricas CRUDAS (misfit, energia, lambda) si son "
              "comparables entre todas las corridas porque salen del dato.",
    ),
]

COLS = ["id", "hallazgo", "seccion", "numeros", "script", "comando", "datos",
        "minutos", "notas", "commit"]


def escribir():
    DATOS.mkdir(parents=True, exist_ok=True)
    c = _commit()
    p = DATOS / "procedencia.csv"
    with open(p, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS, extrasaction="ignore")
        w.writeheader()
        for r in REGISTRO:
            w.writerow({**r, "commit": c})
    return p


def verificar(verbose=True):
    """Chequea que los archivos y scripts declarados existan de verdad."""
    faltan = []
    for r in REGISTRO:
        for s in str(r["script"]).split(","):
            s = s.strip()
            if s.endswith(".py") and not (HERE / s).exists():
                faltan.append((r["id"], "script", s))
        for d in str(r["datos"]).split(","):
            d = d.strip().split(" ")[0]
            if ("/" in d or d.endswith(".md")) and "*" not in d and not _ruta_dato(d).exists():
                faltan.append((r["id"], "datos", d))
    if verbose:
        print("procedencia: %d hallazgos registrados" % len(REGISTRO))
        tot = sum(int(r.get("minutos", 0) or 0) for r in REGISTRO)
        print("tiempo total de computo para reproducir todo: %d min (%.1f h)"
              % (tot, tot / 60))
        if faltan:
            print("FALTAN %d referencias:" % len(faltan))
            for i, k, v in faltan:
                print("   %-16s %-7s %s" % (i, k, v))
        else:
            print("todas las referencias existen")
    return faltan


def markdown():
    """Tabla de procedencia lista para pegar en el libro."""
    L = ["# Procedencia de cada hallazgo", "",
         "Cada afirmacion de este informe se reproduce con el comando de su fila.",
         "Los tiempos son de una maquina de 16 nucleos.", ""]
    for r in REGISTRO:
        L.append("## `%s` — %s" % (r["id"], r["hallazgo"]))
        L.append("")
        L.append("| | |")
        L.append("|---|---|")
        L.append("| **Donde esta escrito** | %s |" % r["seccion"])
        L.append("| **Cifras** | %s |" % r["numeros"])
        L.append("| **Script** | `%s` |" % r["script"])
        L.append("| **Comando** | `%s` |" % r["comando"])
        L.append("| **Evidencia** | `%s` |" % r["datos"])
        L.append("| **Costo** | %s min |" % r["minutos"])
        L.append("")
        L.append("**A tener en cuenta:** %s" % r["notas"])
        L.append("")
    return "\n".join(L)


if __name__ == "__main__":
    p = escribir()
    (INFORME / "md").mkdir(parents=True, exist_ok=True)
    (INFORME / "md" / "PROCEDENCIA.md").write_text(markdown(), encoding="utf-8")
    verificar()
    print("-> %s" % p)
    print("-> informe/md/PROCEDENCIA.md")
