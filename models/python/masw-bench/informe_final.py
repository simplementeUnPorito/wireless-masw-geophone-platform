"""Visual PDF report for the complete MASW benchmark."""
from __future__ import annotations

import json
import sys
import textwrap
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.image as mpimg
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from rutas_bench import BENCH_ROOT, CACHE, FIGURAS

FIGURAS_INFORME = HERE / "figuras_informe"

import tierlists as tl                                     # noqa: E402


AZUL = "#102a43"
AZUL_CLARO = "#2f80a2"
CELESTE = "#d9eef5"
CREMA = "#f7f4ed"
NARANJA = "#e6953b"
GRIS = "#52606d"


def _nueva_pagina_texto(titulo, continuacion=False):
    fig = plt.figure(figsize=(8.27, 11.69), facecolor="white")
    fig.patches.append(plt.Rectangle((0, 0.935), 1, 0.065,
                                     transform=fig.transFigure, color=AZUL,
                                     zorder=-1))
    encabezado = titulo + (" (continuación)" if continuacion else "")
    fig.text(0.055, 0.967, encabezado, fontsize=15, weight="bold",
             color="white", va="center")
    return fig, 0.905


def _lineas_envueltas(linea, ancho=104):
    limpia = linea.replace("**", "").replace("`", "")
    if not limpia:
        return [""]
    if limpia.lstrip().startswith("|") or limpia.startswith("    "):
        return [limpia]
    prefijo = ""
    cuerpo = limpia
    for marca in ("- ", "* "):
        if limpia.startswith(marca):
            prefijo, cuerpo = marca, limpia[len(marca):]
            break
    if limpia[:2].isdigit() and ". " in limpia[:5]:
        corte = limpia.index(". ") + 2
        prefijo, cuerpo = limpia[:corte], limpia[corte:]
    return textwrap.wrap(cuerpo, width=ancho,
                         initial_indent=prefijo,
                         subsequent_indent=" " * len(prefijo),
                         replace_whitespace=False,
                         drop_whitespace=True) or [""]


def _pagina_texto(pdf, titulo, lineas, fontsize=8.6):
    fig, y = _nueva_pagina_texto(titulo)
    for original in lineas:
        nivel = len(original) - len(original.lstrip("#"))
        texto = original.lstrip("#").strip() if nivel else original
        partes = [texto] if nivel else _lineas_envueltas(texto)
        for linea in partes:
            alto = 0.026 if nivel else (0.012 if not linea else 0.0155)
            if y - alto < 0.045:
                pdf.savefig(fig)
                plt.close(fig)
                fig, y = _nueva_pagina_texto(titulo, True)
            mono = linea.startswith("    ") or linea.lstrip().startswith("|")
            fig.text(0.06, y, linea,
                     fontsize=11 if nivel else fontsize,
                     weight="bold" if nivel else "normal",
                     color=AZUL if nivel else "#243b53",
                     va="top",
                     family="DejaVu Sans Mono" if mono else "DejaVu Sans")
            y -= alto
        if nivel:
            y -= 0.004
    pdf.savefig(fig)
    plt.close(fig)


def _pagina_figura(pdf, ruta, titulo, epigrafe, apaisada=True):
    if not ruta.exists():
        return False
    try:
        imagen = mpimg.imread(ruta)
    except Exception as exc:
        print("figura omitida (%s): %s" % (ruta.name, exc))
        return False
    tamano = (11.69, 8.27) if apaisada else (8.27, 11.69)
    fig = plt.figure(figsize=tamano, facecolor="white")
    fig.text(0.5, 0.963, titulo, ha="center", va="top", fontsize=17,
             weight="bold", color=AZUL)
    ax = fig.add_axes((0.025, 0.105, 0.95, 0.80))
    ax.imshow(imagen, interpolation="lanczos")
    ax.set_axis_off()
    fig.text(0.5, 0.045, epigrafe, ha="center", va="center", fontsize=9.3,
             color=GRIS)
    pdf.savefig(fig)
    plt.close(fig)
    return True


def _portada(pdf, n_experimentos, n_completos, mejor=None):
    fig = plt.figure(figsize=(8.27, 11.69), facecolor=CREMA)
    fig.patches.append(plt.Rectangle((0, 0.90), 1, 0.10,
                                     transform=fig.transFigure, color=AZUL,
                                     zorder=-1))
    fig.text(0.5, 0.78, "Benchmark del pipeline MASW", fontsize=25,
             ha="center", weight="bold", color=AZUL)
    fig.text(0.5, 0.735, "De la señal cruda al perfil Vs(z)", fontsize=14,
             ha="center", color=GRIS)
    fig.text(0.5, 0.655, "DATASET", fontsize=9, ha="center", weight="bold",
             color=AZUL_CLARO)
    fig.text(0.5, 0.620,
             "Canchita - 607 golpes - 21 offsets de 10 a 50 m - dx = 2 m",
             fontsize=11, ha="center", color="#243b53")
    fig.text(0.5, 0.565, "%d experimentos registrados | %d completos" %
             (n_experimentos, n_completos), fontsize=10.5, ha="center",
             color=GRIS)

    tarjeta = FancyBboxPatch((0.075, 0.295), 0.85, 0.205,
                             boxstyle="round,pad=0.018,rounding_size=0.02",
                             transform=fig.transFigure, facecolor=AZUL,
                             edgecolor=AZUL, linewidth=0)
    fig.patches.append(tarjeta)
    fig.text(0.5, 0.458, "RESULTADO PRINCIPAL", fontsize=10, ha="center",
             weight="bold", color="#8ed5e8")
    if mejor:
        fig.text(0.5, 0.405, "Mejor profundidad confiable: %.1f m" % mejor["z"],
                 fontsize=20, ha="center", weight="bold", color="white")
        fig.text(0.5, 0.355, "%s - sub-arreglo %s - misfit %.2f %%"
                 % (mejor["transformada"], mejor["sub"], mejor["misfit"]),
                 fontsize=11.5, ha="center", color="white")
        fig.text(0.5, 0.320,
                 "Válido con AMBAS convenciones de resolución"
                 if mejor["ambas"] else
                 "Con la convención permisiva llega a %.1f m; con la conservadora, %.1f m"
                 % (mejor["z15"], mejor["z1"]),
                 fontsize=11.5, ha="center", weight="bold", color="#ffd48a")
    else:
        fig.text(0.5, 0.39, "sin resultados validos todavia",
                 fontsize=16, ha="center", color="white")

    fig.text(0.5, 0.16,
             "La profundidad reportada combina soporte de longitud de onda\n"
             "e incertidumbre del perfil invertido.",
             fontsize=10, ha="center", color=GRIS, linespacing=1.5)
    pdf.savefig(fig)
    plt.close(fig)


def mejor_resultado(filas):
    """Deriva el resultado principal DE LOS DATOS, no de un texto fijo.

    Se prioriza la profundidad que vale con AMBAS convenciones de resolucion
    (lambda <= L y lambda <= 1,5*L): es la que no depende de que criterio adopte
    quien lee. Entre las que empatan, gana el menor desajuste.

    Antes esto estaba escrito a mano en la portada y en el diagrama. Si los
    datos cambian, un texto fijo miente.
    """
    def num(f, k):
        try:
            v = float(f.get(k))
            return v if np.isfinite(v) else None
        except (TypeError, ValueError):
            return None

    # GUARDAS. Sin ellas, "la mayor profundidad" elige un pipeline con 19,6 m y
    # 41,5 % de desajuste: profundidad sin soporte, otra vez. La profundidad
    # solo cuenta si el modelo que la produce ajusta el dato.
    MISFIT_MAX = 10.0      # % de desajuste relativo
    ENERGIA_MIN = 0.55     # energia de la imagen a lo largo de la curva
    PEGADO_MAX = 0.10      # fraccion de la cresta apoyada en el limite
    cands, descartados = [], {"misfit": 0, "energia": 0, "pegado": 0, "sin_datos": 0}
    for f in filas:
        if f.get("estado") != "ok":
            continue
        z15, z1 = num(f, "z_sop_15L"), num(f, "z_sop_1L")
        mis = num(f, "misfit_pct")
        if z15 is None or z1 is None or mis is None:
            descartados["sin_datos"] += 1
            continue
        if mis > MISFIT_MAX:
            descartados["misfit"] += 1
            continue
        if (num(f, "pegado_lambda") or 0.0) > PEGADO_MAX:
            descartados["pegado"] += 1
            continue
        ener = num(f, "energia_curva")
        if ener is not None and ener < ENERGIA_MIN:
            descartados["energia"] += 1
            continue
        # profundidad robusta: la que aguanta la convencion conservadora
        cands.append((min(z15, z1), -mis, f))
    if not cands:
        return None
    cands.sort(key=lambda t: (-t[0], -t[1]))
    z, negmis, f = cands[0]
    return {
        "z": z, "z15": num(f, "z_sop_15L"), "z1": num(f, "z_sop_1L"),
        "misfit": num(f, "misfit_pct"),
        "transformada": f.get("transformada"), "sub": f.get("sub") or f.get("apertura"),
        "picker": f.get("picker"), "stack": f.get("stack"), "mute": f.get("mute"),
        "blanqueo": f.get("blanqueo"), "polaridad": f.get("polaridad"),
        "align": f.get("align"), "preset": f.get("preset"),
        "n_capas": f.get("n_capas"),
        "ambas": abs((num(f, "z_sop_15L") or 0) - (num(f, "z_sop_1L") or 0)) < 0.6,
        "energia": num(f, "energia_curva"),
        "descartados": descartados, "n_candidatos": len(cands),
    }


def _pagina_pipeline(pdf, mejor=None):
    fig, ax = plt.subplots(figsize=(11.69, 8.27), facecolor=CREMA)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    fig.text(0.5, 0.94, "El pipeline de un vistazo", fontsize=22,
             ha="center", weight="bold", color=AZUL)
    fig.text(0.5, 0.895,
             "La opción que llegó al resultado principal aparece debajo de cada etapa.",
             fontsize=10, ha="center", color=GRIS)

    m = mejor or {}
    def _v(k, d="-"):
        v = m.get(k)
        return d if v in (None, "", "None") else str(v)
    etapas = [
        ("Golpes", "607 registros"),
        ("QC", "consenso y descarte"),
        ("Alineación", _v("align")),
        ("Polaridad", _v("polaridad")),
        ("Apilado", _v("stack")),
        ("Apertura", _v("sub") + " m"),
        ("Mute", _v("mute")),
        ("Blanqueo", _v("blanqueo")),
        ("Transformada", _v("transformada")),
        ("Picker", _v("picker")),
        ("Inversión", "%s capas, Vs monótona" % _v("n_capas")),
        ("Vs(z)", "%.1f m confiables" % m["z"] if m.get("z") else "-"),
    ]
    xs = [0.14, 0.38, 0.62, 0.86]
    centros = ([(x, 0.72) for x in xs] +
               [(x, 0.47) for x in reversed(xs)] +
               [(x, 0.22) for x in xs])
    ancho, alto = 0.185, 0.145

    for inicio, fin in zip(centros[:-1], centros[1:]):
        flecha = FancyArrowPatch(inicio, fin, arrowstyle="-|>",
                                 mutation_scale=15, linewidth=2,
                                 color=AZUL_CLARO, shrinkA=62, shrinkB=62,
                                 connectionstyle="arc3,rad=0")
        ax.add_patch(flecha)

    for numero, ((x, y), (etapa, opcion)) in enumerate(zip(centros, etapas), 1):
        caja = FancyBboxPatch((x - ancho / 2, y - alto / 2), ancho, alto,
                              boxstyle="round,pad=0.012,rounding_size=0.018",
                              facecolor="white", edgecolor=AZUL_CLARO,
                              linewidth=2)
        ax.add_patch(caja)
        ax.text(x - ancho / 2 + 0.012, y + alto / 2 - 0.018, str(numero),
                ha="left", va="top", fontsize=8, weight="bold",
                color=NARANJA)
        ax.text(x, y + 0.023, etapa, ha="center", va="center", fontsize=11,
                weight="bold", color=AZUL)
        ax.text(x, y - 0.034, opcion, ha="center", va="center", fontsize=8.8,
                color=GRIS)

    fig.text(0.5, 0.055,
             ("Soporte de longitud de onda: %.1f m%s. Es hasta donde LLEGA el dato, "
              "no hasta donde Vs queda bien determinado." %
              (m.get("z", float("nan")),
               " con ambas convenciones de resolución" if m.get("ambas") else "")),
             fontsize=10.5, ha="center", weight="bold", color=AZUL)
    pdf.savefig(fig)
    plt.close(fig)


def _tabla_tier(pdf, filas, etiqueta):
    tls = tl.tier_lists(filas, etiqueta=etiqueta, top=8)
    if not tls:
        return
    lineas = []
    for nombre, d in tls.items():
        flecha = "mayor mejor" if d["mayor_mejor"] else "menor mejor"
        lineas.append("## %s   (%s, %s)" % (nombre, d["columna"], flecha))
        if d.get("pocas_opciones"):
            lineas.append("    (solo %d opciones: se muestra la posición, no un tier)"
                          % len(d["ranking"]))
        for r in d["ranking"]:
            lineas.append("    %-5s %-18s %12.3f   (n=%d)"
                          % (r["tier"], r["opcion"], r["valor"], r["n"]))
        lineas.append("")
    _pagina_texto(pdf, "Tier lists por %s" % etiqueta, lineas)


def _pagina_interacciones(pdf):
    p = CACHE / "interacciones.json"
    if not p.exists():
        return
    d = json.load(open(p, encoding="utf-8"))
    lineas = [
        "Residuo = efecto observado del par menos la suma de los efectos",
        "individuales. Positivo = SINERGIA (juntos rinden más que por separado).",
        "Negativo = ANTAGONISMO (se estorban).", "",
    ]
    for par, items in d.items():
        lineas.append("## %s" % par)
        lineas.append("    %-16s %-16s %9s %9s %9s" %
                      ("opción A", "opción B", "observado", "esperado", "residuo"))
        for it in items:
            lineas.append("    %-16s %-16s %9.2f %9.2f %9.2f"
                          % (str(it["a"])[:16], str(it["b"])[:16],
                             it["observado"], it["esperado"], it["residuo"]))
        lineas.append("")
    _pagina_texto(pdf, "Interacciones entre etapas", lineas)


def _pagina_mejores(pdf, filas):
    top = tl.mejores_pipelines(filas, n=10)
    lineas = ["Ordenados por el score compuesto, que sólo sirve para ordenar.",
              "Las tier lists por criterio son las que deciden qué es defendible.", ""]
    claves = ("transformada", "sub", "picker", "stack", "apertura", "blanqueo",
              "polaridad", "mute", "align", "preset", "n_capas", "monotono")
    for i, f in enumerate(top, 1):
        lineas.append("## %d.  score %.2f" % (i, f.get("score", float("nan"))))
        lineas.append("    " + "  ".join("%s=%s" % (k, f.get(k))
                                         for k in claves if k in f))
        lineas.append("    misfit=%s %%   z(1,5L)=%s m   z(L)=%s m   lambda_sop=%s m"
                      % (f.get("misfit_pct"), f.get("z_sop_15L"), f.get("z_sop_1L"),
                         f.get("lambda_max_sop")))
        lineas.append("    boot_std=%s   vs_cv=%s   energia_curva=%s   pegado_lambda=%s"
                      % (f.get("boot_std"), f.get("vs_cv_med"),
                         f.get("energia_curva"), f.get("pegado_lambda")))
        lineas.append("")
    _pagina_texto(pdf, "Mejores pipelines completos", lineas)


def _pagina_fallos(pdf, filas):
    err = tl.resumen_errores(filas)
    lineas = ["Un pipeline que rompe o que se excluye es información, no algo",
              "para esconder. Se registra con su motivo.", ""]
    for k, v in err:
        lineas.append("%4d  %s" % (v, k))
    if not err:
        lineas.append("(ninguno)")
    lineas += ["", "## Resultados negativos documentados", ""]
    for texto in [
        "HRLRT: el mejor contraste de todos y el peor sesgo (+10,6 m/s con argmax crudo, -2,1 con picker DP; error máximo 177 y 17 m/s respectivamente). Además satura contra el tope de la grilla y declaraba lambda=50 m y 18,8 m de profundidad sin sustento. Nitidez no es exactitud.",
        "",
        "Kalman como picker: la mejor suavidad aparente (0,23 contra 5,98 del DP) y el peor desvío de bootstrap (63-173 m/s contra 3,6-6,8). Suaviza a través del ruido y aterriza en cualquier lado.",
        "",
        "Sparse-L1 con lam >= 0,02: entre el 53 % y el 89 % de la imagen queda exactamente en cero y el contraste se dispara a 1e12. Resolución falsa. Default corregido a 0,005.",
        "",
        "SST y MOPA: los dos peores en exactitud contra verdad conocida (-20,8 y +12,1 m/s) y sin embargo lideraban 'profundidad confiable' porque producen longitudes de onda aparentes grandes. Por eso el score lleva un prior de exactitud medido contra sintético.",
        "",
        "Inversión libre (sin monotonía): con 2 % de ruido converge de forma consistente a un perfil equivocado (Vs=557 en superficie, 107 % de error).",
    ]:
        lineas.append(texto)
    _pagina_texto(pdf, "Fallos, exclusiones y resultados negativos", lineas)


def main(tags=("e1_v2", "e2_v2", "e3_v2", "e4_par_v2",
               "e5_park", "e5_cwt_stockwell")):
    filas = []
    for tag in tags:
        cargadas = tl.cargar(tag)
        for fila in cargadas:
            fila["_etapa"] = tag
        filas += cargadas
    if not filas:
        print("no hay experimentos")
        return

    ok = [f for f in filas if f.get("estado") == "ok"]
    out = BENCH_ROOT / "BENCHMARK_MASW.pdf"
    figuras = [
        (FIGURAS_INFORME / "fig_gather.png", "Dato de entrada",
         "El gather apilado y su versión con mute permiten ver qué información alimenta al pipeline ganador."),
        (FIGURAS / "fig1_qc_alineacion_stack.png", "QC, alineación y apilado",
         "El control de calidad estabiliza los golpes antes de alinearlos y combinarlos por offset."),
        (FIGURAS / "fig2_mute.png", "Mute por velocidad",
         "La máscara retira energía fuera de la ventana física antes de calcular la dispersión."),
        (FIGURAS_INFORME / "fig_imagenes.png", "Imágenes de dispersión",
         "La línea punteada blanca es el límite de aliasing; la de puntos, el de resolución. Los círculos son los puntos que efectivamente se invirtieron."),
        (FIGURAS_INFORME / "fig_curvas.png", "Curvas de dispersión",
         "Las bandas muestran la variación por bootstrap; la vista contra longitud de onda revela el soporte en profundidad."),
        (FIGURAS_INFORME / "fig_vs.png", "Perfiles Vs(z)",
         "La banda resume la incertidumbre entre inversiones; su crecimiento marca dónde el dato deja de restringir el perfil."),
        (FIGURAS / "fig5_pickers.png", "Comparación de pickers",
         "La curva más suave no siempre sigue la energía real: importa el acople entre picker y transformada."),
        (FIGURAS / "fig4_bootstrap.png", "Estabilidad por bootstrap",
         "El remuestreo de golpes muestra qué tramos de la curva son reproducibles y cuáles dependen de pocos registros."),
    ]
    faltantes = []

    with PdfPages(out) as pdf:
        mejor = mejor_resultado(filas)
        _portada(pdf, len(filas), len(ok), mejor)
        _pagina_pipeline(pdf, mejor)

        for ruta, titulo, epigrafe in figuras:
            if not _pagina_figura(pdf, ruta, titulo, epigrafe, apaisada=True):
                faltantes.append(ruta)

        for etapa in ("transformada", "sub", "picker", "stack", "apertura",
                      "blanqueo", "polaridad"):
            if any(etapa in f for f in ok):
                _tabla_tier(pdf, filas, etapa)
        _pagina_mejores(pdf, filas)
        _pagina_interacciones(pdf)
        _pagina_fallos(pdf, filas)

        hallazgos = HERE / "HALLAZGOS.md"
        if hallazgos.exists():
            lineas = hallazgos.read_text(encoding="utf-8").splitlines()
            if lineas and lineas[0].startswith("# "):
                lineas = lineas[1:]
            _pagina_texto(pdf, "Hallazgos del benchmark MASW", lineas)

        datos = pdf.infodict()
        datos["Title"] = "Benchmark visual del pipeline MASW hasta Vs(z)"
        datos["Subject"] = "Comparación visual y cuantitativa de pipelines MASW"
        datos["Author"] = "Benchmark MASW"

    print("-> %s (%.1f MB)" % (out, out.stat().st_size / 1e6))
    for ruta in faltantes:
            print("   figura no disponible, omitida: %s" % ruta)


if __name__ == "__main__":
    main()
