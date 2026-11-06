"""Genera el informe consolidado completo del benchmark MASW con ReportLab.

El programa es deliberadamente autocontenido: incluye un renderer pequeno para
el subconjunto de Markdown usado por el proyecto, consolida los anexos desde
CSV y deja trazabilidad visible al pie de cada tabla y figura.
"""
from __future__ import annotations

import html
import re
import subprocess
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image as PILImage
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.tableofcontents import TableOfContents


HERE = Path(__file__).resolve().parent
INFORME = HERE / "informe"
MD = INFORME / "md"
from rutas_bench import DATOS, FIGURAS_ENTREGABLES as FIGURAS, INFORME_ENTREGABLES

SALIDA = INFORME_ENTREGABLES / "INFORME_COMPLETO.pdf"

AZUL = colors.HexColor("#12304d")
AZUL_2 = colors.HexColor("#2f6386")
NARANJA = colors.HexColor("#d98c3f")
CREMA = colors.HexColor("#f7f3ec")
CELESTE = colors.HexColor("#dceaf1")
GRIS = colors.HexColor("#52606d")
GRIS_CLARO = colors.HexColor("#e5e7eb")
ROJO = colors.HexColor("#9b2c2c")
ANCHO = A4[0] - 30 * mm


def n_filas_csv(nombre: str, fallback=0) -> int:
    """Cuenta filas reales para que el PDF no congele cifras de una corrida parcial."""
    try:
        return int(len(pd.read_csv(DATOS / nombre)))
    except Exception:
        return int(fallback)


def registrar_fuentes() -> None:
    """Registra fuentes Unicode disponibles en Windows para evitar glifos rotos."""
    fuentes = {
        "Arial": Path("C:/Windows/Fonts/arial.ttf"),
        "Arial-Bold": Path("C:/Windows/Fonts/arialbd.ttf"),
        "Arial-Italic": Path("C:/Windows/Fonts/ariali.ttf"),
        "Consolas": Path("C:/Windows/Fonts/consola.ttf"),
    }
    for nombre, ruta in fuentes.items():
        if ruta.exists():
            pdfmetrics.registerFont(TTFont(nombre, str(ruta)))
    if "Arial" in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFontFamily(
            "Arial", normal="Arial", bold="Arial-Bold",
            italic="Arial-Italic", boldItalic="Arial-Bold",
        )


registrar_fuentes()
FONT = "Arial" if "Arial" in pdfmetrics.getRegisteredFontNames() else "Helvetica"
FONT_BOLD = "Arial-Bold" if "Arial-Bold" in pdfmetrics.getRegisteredFontNames() else "Helvetica-Bold"
FONT_ITALIC = "Arial-Italic" if "Arial-Italic" in pdfmetrics.getRegisteredFontNames() else "Helvetica-Oblique"
FONT_MONO = "Consolas" if "Consolas" in pdfmetrics.getRegisteredFontNames() else "Courier"


def crear_estilos():
    base = getSampleStyleSheet()
    estilos = {
        "body": ParagraphStyle(
            "Cuerpo", parent=base["BodyText"], fontName=FONT, fontSize=8.7,
            leading=12.0, textColor=colors.HexColor("#243b53"),
            spaceAfter=4.2, alignment=TA_LEFT, allowWidows=0, allowOrphans=0,
        ),
        "small": ParagraphStyle(
            "Pequeno", parent=base["BodyText"], fontName=FONT, fontSize=7.2,
            leading=9.3, textColor=GRIS, spaceAfter=3,
        ),
        "source": ParagraphStyle(
            "Fuente", parent=base["BodyText"], fontName=FONT_ITALIC,
            fontSize=6.4, leading=8.1, textColor=GRIS, spaceBefore=2,
            spaceAfter=7,
        ),
        "h1": ParagraphStyle(
            "H1", parent=base["Heading1"], fontName=FONT_BOLD, fontSize=17,
            leading=20, textColor=AZUL, spaceBefore=8, spaceAfter=8,
            keepWithNext=True,
        ),
        "h2": ParagraphStyle(
            "H2", parent=base["Heading2"], fontName=FONT_BOLD, fontSize=12.3,
            leading=15, textColor=AZUL, spaceBefore=9, spaceAfter=5,
            keepWithNext=True,
        ),
        "h3": ParagraphStyle(
            "H3", parent=base["Heading3"], fontName=FONT_BOLD, fontSize=9.8,
            leading=12.3, textColor=AZUL_2, spaceBefore=7, spaceAfter=4,
            keepWithNext=True,
        ),
        "bullet": ParagraphStyle(
            "Lista", parent=base["BodyText"], fontName=FONT, fontSize=8.5,
            leading=11.5, leftIndent=13, firstLineIndent=-8, bulletIndent=3,
            textColor=colors.HexColor("#243b53"), spaceAfter=2.5,
        ),
        "quote": ParagraphStyle(
            "Cita", parent=base["BodyText"], fontName=FONT_ITALIC, fontSize=8.5,
            leading=11.5, textColor=AZUL, leftIndent=3, rightIndent=3,
        ),
        "code": ParagraphStyle(
            "Codigo", parent=base["Code"], fontName=FONT_MONO, fontSize=6.6,
            leading=8.5, textColor=colors.HexColor("#1f2937"),
            backColor=colors.HexColor("#eef1f3"), borderPadding=5,
            leftIndent=5, rightIndent=5, spaceAfter=5,
        ),
        "cover_title": ParagraphStyle(
            "PortadaTitulo", parent=base["Title"], fontName=FONT_BOLD,
            fontSize=25, leading=30, alignment=TA_CENTER, textColor=AZUL,
        ),
        "cover_sub": ParagraphStyle(
            "PortadaSub", parent=base["BodyText"], fontName=FONT,
            fontSize=14, leading=18, alignment=TA_CENTER, textColor=GRIS,
        ),
        "toc": ParagraphStyle(
            "TOC", parent=base["BodyText"], fontName=FONT, fontSize=8.2,
            leading=10.5, textColor=colors.HexColor("#243b53"),
        ),
    }
    return estilos


S = crear_estilos()


class MegaDocTemplate(SimpleDocTemplate):
    """SimpleDocTemplate con marcadores y entradas automáticas de índice."""

    def afterFlowable(self, flowable):
        if isinstance(flowable, Paragraph) and hasattr(flowable, "_toc_level"):
            nivel = flowable._toc_level
            texto = flowable.getPlainText()
            clave = flowable._bookmark
            self.canv.bookmarkPage(clave)
            self.canv.addOutlineEntry(texto, clave, level=nivel, closed=nivel > 0)
            self.notify("TOCEntry", (nivel, texto, max(1, self.page - 1), clave))


_bookmark_seq = 0


def encabezado(texto: str, nivel: int = 0, registrar: bool = True) -> Paragraph:
    global _bookmark_seq
    estilo = S["h1" if nivel == 0 else "h2" if nivel == 1 else "h3"]
    p = Paragraph(markdown_inline(texto), estilo)
    if registrar:
        _bookmark_seq += 1
        p._toc_level = min(nivel, 2)
        p._bookmark = "sec_%04d" % _bookmark_seq
    return p


def markdown_inline(texto: str) -> str:
    """Convierte negrita, cursiva, código y links al mini-HTML de Paragraph."""
    piezas = re.split(r"(`[^`]*`)", texto)
    salida = []
    for pieza in piezas:
        if len(pieza) >= 2 and pieza.startswith("`") and pieza.endswith("`"):
            salida.append('<font name="%s" color="#7a3e00">%s</font>' %
                          (FONT_MONO, html.escape(pieza[1:-1])))
            continue
        x = html.escape(pieza)
        x = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", x)
        x = re.sub(r"(?<!\*)\*([^*]+?)\*(?!\*)", r"<i>\1</i>", x)
        x = re.sub(
            r"\[([^]]+)\]\((https?://[^)]+)\)",
            r'<link href="\2" color="#2f6386">\1</link>', x,
        )
        salida.append(x)
    return "".join(salida)


def anotar_score_version(texto: str, version: str) -> str:
    """Hace explícita la versión junto a todo valor de score narrativo."""
    if "score_version" in texto:
        return texto
    # Sólo se anota cuando la misma unidad textual muestra score y una cifra;
    # las menciones conceptuales a la función de score no necesitan etiqueta.
    if re.search(r"\bscore\b[^\n]{0,90}\d", texto, flags=re.IGNORECASE):
        return f"{texto} [score_version: {version}]"
    return texto


def fmt(valor, dec=2) -> str:
    if valor is None or (isinstance(valor, float) and not np.isfinite(valor)):
        return "—"
    if pd.isna(valor):
        return "—"
    if isinstance(valor, (int, np.integer)):
        return str(int(valor))
    if isinstance(valor, (float, np.floating)):
        return f"{valor:.{dec}f}"
    s = str(valor)
    return s if len(s) <= 120 else s[:117] + "..."


def procedencia(texto: str) -> Paragraph:
    return Paragraph("Fuente y procedencia: " + markdown_inline(texto), S["source"])


def nota_faltante(ruta: Path, motivo: str) -> Table:
    texto = (f"<b>Entrada no disponible:</b> {html.escape(str(ruta))}. "
             f"{html.escape(motivo)}")
    t = Table([[Paragraph(texto, S["small"])]], colWidths=[ANCHO])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fff3df")),
        ("BOX", (0, 0), (-1, -1), 0.7, NARANJA),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    return t


def anchos_columnas(filas, total=ANCHO):
    if not filas or not filas[0]:
        return None
    ncols = len(filas[0])
    pesos = []
    for j in range(ncols):
        vals = [str(r[j]) for r in filas[: min(len(filas), 80)]]
        largo = max([len(v) for v in vals] + [3])
        pesos.append(max(3.5, min(22.0, largo ** 0.72)))
    suma = sum(pesos)
    return [total * p / suma for p in pesos]


def tabla_desde_filas(
    cabecera, filas, fuente: str, fuente_n: int, tabla_n: int | None = None,
    font_size: float | None = None,
):
    """Crea una tabla paginable y su pie de procedencia."""
    datos = [list(map(str, cabecera))] + [list(map(str, r)) for r in filas]
    ncols = len(cabecera)
    if font_size is None:
        font_size = 7.0 if ncols <= 6 else 5.8 if ncols <= 10 else 4.7
    estilo_celda = ParagraphStyle(
        "Celda_%s_%s" % (ncols, str(font_size).replace(".", "_")),
        parent=S["small"], fontName=FONT, fontSize=font_size,
        leading=font_size * 1.28, textColor=colors.HexColor("#243b53"),
        spaceAfter=0,
    )
    estilo_head = ParagraphStyle(
        "Head_%s_%s" % (ncols, str(font_size).replace(".", "_")),
        parent=estilo_celda, fontName=FONT_BOLD, textColor=colors.white,
        alignment=TA_CENTER,
    )
    cel = []
    for i, fila in enumerate(datos):
        est = estilo_head if i == 0 else estilo_celda
        cel.append([Paragraph(markdown_inline(x), est) for x in fila])
    tabla = Table(
        cel, colWidths=anchos_columnas(datos), repeatRows=1,
        splitByRow=1, hAlign="LEFT",
    )
    comandos = [
        ("BACKGROUND", (0, 0), (-1, 0), AZUL),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#aeb7bf")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 2.2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2.2),
        ("TOPPADDING", (0, 0), (-1, -1), 2.2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2),
    ]
    for i in range(1, len(cel)):
        if i % 2 == 0:
            comandos.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#f3f6f7")))
    tabla.setStyle(TableStyle(comandos))
    n_tab = len(filas) if tabla_n is None else tabla_n
    pie = procedencia(f"{fuente} — {fuente_n} filas de origen; {n_tab} filas en esta tabla.")
    return [tabla, pie]


def _partir_tabla(linea: str, esperadas: int | None = None):
    interior = linea.strip().strip("|")
    partes = [x.strip() for x in interior.split("|")]
    if esperadas and len(partes) > esperadas:
        partes = partes[: esperadas - 1] + [" | ".join(partes[esperadas - 1:])]
    if esperadas and len(partes) < esperadas:
        partes += [""] * (esperadas - len(partes))
    return partes


def _es_separador_tabla(linea: str) -> bool:
    celdas = _partir_tabla(linea)
    return bool(celdas) and all(re.fullmatch(r":?-{3,}:?", c.replace(" ", "")) for c in celdas)


def fuente_tabla_markdown(nombre: str, seccion: str, nfilas_md: int):
    """Asocia cada tabla narrativa al dataset más directo disponible."""
    if nombre == "00_INFORME_PRINCIPAL.md":
        if seccion.startswith("2.1"):
            return "informe/datos/rendimiento_por_transformada.csv", 18
        if seccion.startswith("2.2"):
            return "informe/datos/bench_pickers_sinteticos.csv", 276
        if seccion.startswith("2.3"):
            return "informe/datos/rendimiento_por_stack.csv", 8
        if seccion.startswith("2.4"):
            return "informe/datos/rendimiento_por_sub.csv", 26
        if seccion.startswith(("2.5", "2.6")):
            return "informe/datos/inversion_bandas.csv", 52
        if seccion.startswith(("2.7", "4")):
            return "informe/datos/adversarial_*.csv", 261
        return ("informe/datos/todos_los_pipelines.csv",
                n_filas_csv("todos_los_pipelines.csv", 1051))
    return f"informe/md/{nombre}", nfilas_md


class MarkdownRenderer:
    """Renderer conservador: lo no reconocido se conserva literalmente."""

    def __init__(self):
        self.no_parseadas = 0
        self.total_lineas = 0
        self.por_archivo = {}

    def render(self, ruta: Path, figuras_por_seccion=None):
        if not ruta.exists():
            print(f"MARKDOWN FALTANTE: {ruta}")
            return [nota_faltante(ruta, "El documento no existía al generar este informe."), Spacer(1, 5)]
        lineas = ruta.read_text(encoding="utf-8").splitlines()
        self.total_lineas += len(lineas)
        antes = self.no_parseadas
        story = []
        parrafo = []
        i = 0
        seccion = ""
        figuras_por_seccion = figuras_por_seccion or {}

        def version_score_actual():
            if ruta.name == "00_INFORME_PRINCIPAL.md" and seccion.startswith("2.4"):
                return "nueva"
            if ruta.name == "00_INFORME_PRINCIPAL.md" and seccion.startswith("5"):
                return "vieja"
            return "no declarada en la fuente"

        def flush():
            if parrafo:
                texto = " ".join(x.strip() for x in parrafo)
                texto = anotar_score_version(texto, version_score_actual())
                story.append(Paragraph(markdown_inline(texto), S["body"]))
                parrafo.clear()

        while i < len(lineas):
            linea = lineas[i]
            if not linea.strip():
                flush()
                i += 1
                continue

            mh = re.match(r"^(#{1,3})\s+(.*)$", linea)
            if mh:
                flush()
                nivel = len(mh.group(1)) - 1
                texto = mh.group(2).strip()
                seccion = re.sub(r"\*\*|`", "", texto)
                story.append(encabezado(texto, nivel))
                for prefijo, specs in figuras_por_seccion.items():
                    if seccion.startswith(prefijo):
                        for spec in specs:
                            story.extend(figura_o_faltante(**spec))
                i += 1
                continue

            if re.match(r"^#{4,}\s+", linea):
                flush()
                self.no_parseadas += 1
                story.append(Paragraph(markdown_inline(linea), S["body"]))
                i += 1
                continue

            if linea.strip().startswith("```"):
                flush()
                bloque = [linea]
                i += 1
                while i < len(lineas):
                    bloque.append(lineas[i])
                    if lineas[i].strip().startswith("```"):
                        i += 1
                        break
                    i += 1
                contenido = "\n".join(html.escape(x) for x in bloque)
                story.append(Paragraph(contenido.replace("\n", "<br/>"), S["code"]))
                continue

            if linea.startswith("    ") or linea.startswith("\t"):
                flush()
                bloque = []
                while i < len(lineas) and (lineas[i].startswith("    ") or lineas[i].startswith("\t") or not lineas[i].strip()):
                    bloque.append(lineas[i][4:] if lineas[i].startswith("    ") else lineas[i].lstrip("\t"))
                    i += 1
                story.append(Paragraph("<br/>".join(html.escape(x) for x in bloque), S["code"]))
                continue

            if linea.lstrip().startswith("|") and i + 1 < len(lineas) and _es_separador_tabla(lineas[i + 1]):
                flush()
                cab = _partir_tabla(linea)
                ncols = len(cab)
                i += 2
                filas = []
                while i < len(lineas) and lineas[i].lstrip().startswith("|"):
                    filas.append(_partir_tabla(lineas[i], ncols))
                    i += 1
                normal = [re.sub(r"\*\*|`", "", x).strip().lower() for x in cab]
                es_clave_valor = ncols == 2 and (not normal[0] or not normal[1])
                if not es_clave_valor and "n" not in normal:
                    cab.append("n")
                    for f in filas:
                        f.append("n/d")
                if any("score" == x or x.startswith("score ") or "δscore" in x for x in normal) and "score_version" not in normal:
                    cab.append("score_version")
                    version = "nueva" if ruta.name == "00_INFORME_PRINCIPAL.md" and seccion.startswith("2.4") else "no declarada"
                    for f in filas:
                        f.append(version)
                else:
                    version = version_score_actual()
                    for f in filas:
                        for j, valor in enumerate(f):
                            f[j] = anotar_score_version(valor, version)
                fuente, nf = fuente_tabla_markdown(ruta.name, seccion, len(lineas))
                story.extend(tabla_desde_filas(cab, filas, fuente, nf, len(filas)))
                continue

            if re.fullmatch(r"\s*([-*_])\1\1+\s*", linea):
                flush()
                story.append(HRFlowable(width="100%", thickness=0.6, color=NARANJA, spaceBefore=3, spaceAfter=6))
                i += 1
                continue

            if linea.lstrip().startswith(">"):
                flush()
                bloque = []
                while i < len(lineas) and lineas[i].lstrip().startswith(">"):
                    bloque.append(lineas[i].lstrip()[1:].strip())
                    i += 1
                texto_cita = anotar_score_version(" ".join(bloque), version_score_actual())
                caja = Table([[Paragraph(markdown_inline(texto_cita), S["quote"])]], colWidths=[ANCHO - 8 * mm])
                caja.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, -1), CELESTE),
                    ("LINEBEFORE", (0, 0), (0, -1), 3, NARANJA),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                    ("TOPPADDING", (0, 0), (-1, -1), 7),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ]))
                story += [caja, Spacer(1, 5)]
                continue

            ml = re.match(r"^\s*(-|\d+[.)])\s+(.*)$", linea)
            if ml:
                flush()
                marca, contenido = ml.groups()
                contenido = re.sub(r"^\[([ xX])\]\s*", lambda m: "☒ " if m.group(1).lower() == "x" else "☐ ", contenido)
                contenido = anotar_score_version(contenido, version_score_actual())
                prefijo = "•" if marca == "-" else marca
                story.append(Paragraph(markdown_inline(f"{prefijo} {contenido}"), S["bullet"]))
                i += 1
                continue

            # Toda línea común se conserva. Sólo se cuenta como no parseada si
            # parece usar una construcción Markdown fuera del subconjunto.
            if re.search(r"!\[[^]]*\]\([^)]*\)|~~.+?~~", linea):
                flush()
                self.no_parseadas += 1
                story.append(Paragraph(markdown_inline(linea), S["body"]))
                i += 1
                continue
            parrafo.append(linea)
            i += 1

        flush()
        self.por_archivo[ruta.name] = self.no_parseadas - antes
        return story


FIGURAS_INCLUIDAS = []
FIGURAS_FALTANTES = []


def figura_o_faltante(ruta: Path, titulo: str, epigrafe: str, fuente: str, n_filas: int):
    if not ruta.exists():
        rel = ruta
        FIGURAS_FALTANTES.append(str(rel).replace("\\", "/"))
        print(f"FIGURA FALTANTE: {rel}")
        return [
            nota_faltante(ruta, "La figura no estaba generada; se conserva esta ubicación temática para hacer visible la ausencia."),
            procedencia(f"{fuente} — {n_filas} filas de origen; figura omitida por archivo ausente."),
        ]
    with PILImage.open(ruta) as im:
        iw, ih = im.size
    escala = min(ANCHO / iw, (132 * mm) / ih)
    imagen = Image(str(ruta), width=iw * escala, height=ih * escala)
    imagen.hAlign = "CENTER"
    pie = Paragraph(f"<b>{markdown_inline(titulo)}.</b> {markdown_inline(epigrafe)}", S["small"])
    src = procedencia(f"{fuente} — {n_filas} filas de origen; archivo visual {ruta}.")
    FIGURAS_INCLUIDAS.append(str(ruta).replace("\\", "/"))
    return [Spacer(1, 5), imagen, Spacer(1, 3), pie, src]


def leer_csv(ruta: Path):
    if not ruta.exists():
        print(f"CSV FALTANTE: {ruta}")
        return None
    try:
        return pd.read_csv(ruta, low_memory=False)
    except Exception as exc:  # pragma: no cover - salida de contingencia
        print(f"CSV ILEGIBLE: {ruta}: {exc}")
        return None


def portada(commit: str):
    alcance = [
        [Paragraph("<b>ALCANCE MEDIDO</b>", ParagraphStyle("alc", parent=S["body"], alignment=TA_CENTER, textColor=colors.white, fontSize=10)), ""],
        [Paragraph("<b>1640</b><br/>corridas", ParagraphStyle("num", parent=S["body"], alignment=TA_CENTER, textColor=colors.white, fontSize=18, leading=20)),
         Paragraph("1051 experimentos de pipeline (444 configuraciones distintas)<br/>276 de picker + 52 de inversión + 261 casos adversariales", ParagraphStyle("alc2", parent=S["body"], textColor=colors.white, fontSize=10, leading=14))],
    ]
    caja = Table(alcance, colWidths=[42 * mm, 112 * mm])
    caja.setStyle(TableStyle([
        ("SPAN", (0, 0), (1, 0)), ("BACKGROUND", (0, 0), (-1, -1), AZUL),
        ("BOX", (0, 0), (-1, -1), 1, AZUL), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ("LINEABOVE", (0, 1), (-1, 1), 0.4, colors.HexColor("#6f8aa2")),
    ]))
    return [
        Spacer(1, 35 * mm),
        Paragraph("Benchmark MASW - Informe consolidado", S["cover_title"]),
        Spacer(1, 5 * mm),
        Paragraph("De la señal cruda al perfil Vs(z)", S["cover_sub"]),
        Spacer(1, 18 * mm),
        caja,
        Spacer(1, 24 * mm),
        Paragraph(f"Fecha: {date.today().strftime('%d/%m/%Y')}<br/>Commit: <font name=\"{FONT_MONO}\">{html.escape(commit)}</font>", S["cover_sub"]),
        Spacer(1, 18 * mm),
        Paragraph("Informe reproducible generado exclusivamente con ReportLab y los artefactos consolidados del benchmark.", S["small"]),
        PageBreak(),
    ]


def pagina_indice():
    toc = TableOfContents()
    toc.levelStyles = [
        ParagraphStyle("TOC0", parent=S["toc"], fontName=FONT_BOLD, fontSize=9, leading=12, leftIndent=0, firstLineIndent=0, spaceBefore=3),
        ParagraphStyle("TOC1", parent=S["toc"], fontSize=8, leading=10, leftIndent=10, firstLineIndent=0),
        ParagraphStyle("TOC2", parent=S["toc"], fontSize=7, leading=9, leftIndent=22, firstLineIndent=0, textColor=GRIS),
    ]
    return [encabezado("Índice", 0, registrar=False), toc, PageBreak()]


def pagina_advertencia(principal: Path):
    if not principal.exists():
        return [encabezado("Advertencia metodológica", 0), nota_faltante(principal, "No se pudo extraer la sección 0."), PageBreak()]
    lineas = principal.read_text(encoding="utf-8").splitlines()
    inicio = next((i for i, x in enumerate(lineas) if x.startswith("## 0.")), None)
    fin = next((i for i, x in enumerate(lineas) if inicio is not None and i > inicio and x.startswith("## 1.")), len(lineas))
    cuerpo = lineas[inicio + 1:fin] if inicio is not None else []
    partes, actual = [], []
    for x in cuerpo:
        if not x.strip():
            if actual:
                partes.append(" ".join(actual)); actual = []
        elif x.lstrip().startswith(">"):
            actual.append(x.lstrip()[1:].strip())
        elif not re.fullmatch(r"---+", x.strip()):
            actual.append(x.strip())
    if actual:
        partes.append(" ".join(actual))
    textos = [Paragraph(markdown_inline(x), ParagraphStyle(
        "warn_%d" % i, parent=S["body"], fontSize=11 if i == 0 else 10,
        leading=15, textColor=AZUL, spaceAfter=9,
    )) for i, x in enumerate(partes)]
    caja = Table([[textos]], colWidths=[ANCHO - 8 * mm])
    caja.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fff1dc")),
        ("BOX", (0, 0), (-1, -1), 1.3, NARANJA),
        ("LEFTPADDING", (0, 0), (-1, -1), 13), ("RIGHTPADDING", (0, 0), (-1, -1), 13),
        ("TOPPADDING", (0, 0), (-1, -1), 13), ("BOTTOMPADDING", (0, 0), (-1, -1), 13),
    ]))
    return [
        encabezado("Advertencia metodológica", 0),
        Paragraph("Esta página reproduce íntegramente la sección 0 del informe principal. Es la clave de lectura de todas las tablas que siguen.", S["small"]),
        Spacer(1, 8 * mm), caja, Spacer(1, 7 * mm),
        Paragraph("Regla editorial: ningún ranking de este PDF mezcla scores de versiones distintas. Cuando aparece score, su versión se declara; las tablas derivadas se ordenan por métricas crudas.", S["body"]),
        PageBreak(),
    ]


def especificaciones_figuras():
    def spec(nombre, titulo, epigrafe, fuente, n):
        return dict(ruta=FIGURAS / nombre, titulo=titulo, epigrafe=epigrafe, fuente=fuente, n_filas=n)
    n_pipelines = n_filas_csv("todos_los_pipelines.csv", 1051)
    return {
        "1. Los mejores pipelines": [
            spec("figuras_informe__fig_gather.png", "Dato de entrada", "Gather apilado y versión con mute que alimentan el pipeline.", "informe/datos/qc_shots.csv", 607),
        ],
        "1.3 ": [
            spec("figuras__fig1_qc_alineacion_stack.png", "QC, alineación y apilado", "Control de calidad previo a la combinación por offset.", "informe/datos/qc_shots.csv", 607),
            spec("figuras__fig2_mute.png", "Mute por velocidad", "Máscara física aplicada antes de calcular la dispersión.", "informe/datos/todos_los_pipelines.csv", n_pipelines),
            spec("figuras__fig4_bootstrap.png", "Estabilidad por bootstrap", "Sensibilidad de la curva al remuestreo de golpes.", "informe/datos/todos_los_pipelines.csv", n_pipelines),
        ],
        "2.1 ": [
            spec("cons__desbalance.png", "Desbalance entre transformadas", "Cantidad desigual de experimentos por familia.", "informe/datos/rendimiento_por_transformada.csv", 18),
            spec("cons__balanceado_final.png", "Benchmark parejo final", "Nueve familias con 16 configuraciones base y tres apilados, más la ablación Park pareada DP/censura; admisibilidad, ajuste y soporte.", "informe/datos/resumen_balanceado_final.json + resumen_ablation_censura_real.json", 480),
            spec("cons__mapa_etapas.png", "Mapa de etapas", "Vista conjunta del rendimiento por etapa.", "informe/datos/rendimiento_por_*.csv", 75),
            spec("figuras__fig3_imaging.png", "Comparación de transformadas", "Imágenes de dispersión producidas por distintas técnicas.", "informe/datos/todos_los_pipelines.csv", n_pipelines),
            spec("figuras_informe__fig_imagenes.png", "Imágenes de dispersión", "Límites de aliasing y resolución junto a los puntos invertidos.", "informe/datos/todos_los_pipelines.csv", n_pipelines),
        ],
        "2.2 ": [
            spec("cons__pickers_regimenes.png", "Pickers por régimen", "Error ponderado bajo los seis regímenes sintéticos.", "informe/datos/bench_pickers_sinteticos.csv", 276),
            spec("cons__pickers_inventan.png", "Curvas inventadas en el hueco", "Comparación de falsos positivos cuando sólo hay ruido.", "informe/datos/bench_pickers_sinteticos.csv", 276),
            spec("figuras__fig5_pickers.png", "Comparación histórica de pickers", "La suavidad aparente no garantiza seguimiento de la energía.", "informe/datos/todos_los_pipelines.csv", n_pipelines),
        ],
        "2.4 ": [
            spec("cons__subarreglos.png", "Rendimiento de sub-arreglos", "Comparación de aperturas con el score corregido.", "informe/datos/rendimiento_por_sub.csv", 26),
            spec("figuras_informe__fig_curvas.png", "Curvas de dispersión", "Soporte y variación por bootstrap en aperturas seleccionadas.", "informe/datos/todos_los_pipelines.csv", n_pipelines),
        ],
        "2.5 ": [
            spec("cons__inversion_capas.png", "Inversión por número de capas", "Separación de incertidumbre del dato y del optimizador.", "informe/datos/inversion_bandas.csv", 52),
            spec("cons__bandas_vs.png", "Bandas de Vs(z)", "Percentiles y profundidad informativa.", "informe/datos/inversion_bandas.csv", 52),
            spec("figuras_informe__fig_vs.png", "Perfiles Vs(z)", "Bandas de incertidumbre de los perfiles invertidos.", "informe/datos/inversion_bandas.csv", 52),
        ],
        "2.8 ": [
            spec("cons__nu_capas.png", "Sensibilidad a ν por capa",
                 "Envolvente de Vs(z) para cinco escenarios; no es una distribución probabilística.",
                 "informe/datos/sensibilidad_nu_capas.json", 5),
        ],
        "4. ": [
            spec("cons__adversarial.png", "Ataques adversariales", "Sensibilidad a procesamiento, geometría, semilla y perturbaciones.", "informe/datos/adversarial_*.csv", 261),
        ],
    }


def anexo_a():
    story = [PageBreak(), encabezado("Anexo A - Tabla completa de pipelines", 0)]
    ruta = DATOS / "todos_los_pipelines.csv"
    df = leer_csv(ruta)
    if df is None:
        return story + [nota_faltante(ruta, "No se pudo construir la tabla completa.")]
    validas = df[(df["estado"] == "ok") & (pd.to_numeric(df["inv_ok"], errors="coerce") == 1)].copy()
    validas["sub_o_apertura"] = validas["sub"].fillna(validas["apertura"]).fillna("n/d").astype(str)
    claves = ["transformada", "sub_o_apertura", "picker", "stack"]
    for c in claves:
        validas[c] = validas[c].fillna("n/d").astype(str)
    g = validas.groupby(claves, dropna=False)
    out = g.agg(
        n=("misfit_pct", "size"), misfit=("misfit_pct", "median"),
        z15=("z_sop_15L", "median"), z1=("z_sop_1L", "median"),
        energia=("energia_curva", "median"), boot_std=("boot_std", "median"),
        pegado_alias=("pegado_alias", "median"),
        score_version=("score_version", lambda s: "+".join(sorted(set(map(str, s.dropna()))))),
    ).reset_index().sort_values("misfit", kind="stable")
    story.append(Paragraph(
        "Una fila por configuración con inversión válida. El orden usa misfit mediano, una métrica cruda comparable. El score no se muestra ni se usa para ordenar; score_version sólo declara la procedencia de las corridas agrupadas.", S["body"]))
    cab = ["transformada", "sub/apertura", "picker", "stack", "n", "misfit med.", "z(1,5L)", "z(L)", "energía", "boot_std", "pegado_alias", "score_version"]
    filas = [[r.transformada, r.sub_o_apertura, r.picker, r.stack, fmt(r.n, 0), fmt(r.misfit), fmt(r.z15), fmt(r.z1), fmt(r.energia, 3), fmt(r.boot_std), fmt(r.pegado_alias, 3), r.score_version] for r in out.itertuples()]
    story.extend(tabla_desde_filas(cab, filas, "informe/datos/todos_los_pipelines.csv", len(df), len(out), 4.7))
    return story


def anexo_b():
    story = [PageBreak(), encabezado("Anexo B - Rendimiento por etapa", 0),
             Paragraph("Las nueve tablas conservan n en posición visible para exponer el presupuesto desigual entre opciones.", S["body"])]
    rutas = sorted(DATOS.glob("rendimiento_por_*.csv"))
    if not rutas:
        return story + [nota_faltante(DATOS / "rendimiento_por_*.csv", "No había archivos de rendimiento por etapa.")]
    for ruta in rutas:
        df = leer_csv(ruta)
        if df is None:
            story.append(nota_faltante(ruta, "Archivo ausente o ilegible.")); continue
        story.append(encabezado(ruta.stem.replace("rendimiento_por_", "Etapa: ").replace("_", " "), 1))
        cab = list(df.columns)
        if "n" not in cab:
            df.insert(1, "n", "n/d")
            cab = list(df.columns)
        filas = [[fmt(v, 3) for v in row] for row in df.itertuples(index=False, name=None)]
        story.extend(tabla_desde_filas(cab, filas, f"informe/datos/{ruta.name}", len(df), len(df), 6.1))
    return story


def anexo_c():
    story = [PageBreak(), encabezado("Anexo C - Banco de pickers", 0)]
    ruta = DATOS / "bench_pickers_sinteticos.csv"
    df = leer_csv(ruta)
    if df is None:
        return story + [nota_faltante(ruta, "No se pudo construir el banco de pickers.")]
    regimes = ["limpio", "ruido_alto", "modo_fuerte", "hueco", "piso_alto", "cruce"]
    tmp = df.sort_values("err_pond_medio", kind="stable").groupby("familia", as_index=False).first()
    counts = df.groupby("familia").size().rename("n_config").reset_index()
    best = tmp.merge(counts, on="familia", how="left")
    story += [encabezado("Mejor configuración de cada familia", 1),
              Paragraph("Cada configuración resume tres semillas (n=3). n_config muestra cuántas configuraciones compitieron dentro de la familia.", S["body"])]
    cab = ["familia", "picker", "n_config", "n"] + regimes + ["media", "peor"]
    filas = []
    for r in best.itertuples():
        filas.append([r.familia, r.picker, fmt(r.n_config, 0), "3"] + [fmt(getattr(r, f"{q}_err_pond")) for q in regimes] + [fmt(r.err_pond_medio), fmt(r.err_pond_peor)])
    story.extend(tabla_desde_filas(cab, filas, "informe/datos/bench_pickers_sinteticos.csv", len(df), len(best), 5.2))
    story += [encabezado("Las 276 configuraciones", 1),
              Paragraph("Tabla completa del barrido. Se conservan los parámetros y el error ponderado por régimen; n=3 corresponde a las tres semillas de cada configuración.", S["body"])]
    cab = ["familia", "picker", "params", "n"] + regimes + ["media", "peor", "cobertura", "falsos hueco", "runtime s"]
    filas = []
    for r in df.itertuples():
        filas.append([r.familia, r.picker, fmt(r.params), "3"] + [fmt(getattr(r, f"{q}_err_pond")) for q in regimes] + [fmt(r.err_pond_medio), fmt(r.err_pond_peor), fmt(r.cobertura_media, 3), fmt(r.falsos_hueco, 3), fmt(r.runtime_s, 3)])
    story.extend(tabla_desde_filas(cab, filas, "informe/datos/bench_pickers_sinteticos.csv", len(df), len(df), 4.0))
    return story


def anexo_d():
    story = [PageBreak(), encabezado("Anexo D - Inversión", 0)]
    ruta = DATOS / "inversion_bandas.csv"
    df = leer_csv(ruta)
    if df is None:
        return story + [nota_faltante(ruta, "No se pudo construir la tabla de inversión.")]
    cab = ["pipeline", "nombre", "capas", "monótono", "modos", "λ_reg", "n", "misfit %", "CV %", "z informativa", "frac. dato", "n_boot"]
    filas = []
    for r in df.itertuples():
        filas.append([r.pipeline, r.nombre, fmt(r.n_capas, 0), r.monotono, r.modos, fmt(r.lam_reg, 3), fmt(r.n_perfiles, 0), fmt(r.misfit_med_pct), fmt(r.cv_med_pct), fmt(r.z_informativa_m), fmt(r.frac_dato_med, 3), fmt(r.n_boot, 0)])
    story.extend(tabla_desde_filas(cab, filas, "informe/datos/inversion_bandas.csv", len(df), len(df), 4.8))
    return story


def _metricas_adversariales(df):
    prioridad = []
    for c in df.columns:
        lc = c.lower()
        if any(x in lc for x in ("score", "semilla", "repeticion", "frecuencia", "antes", "despues")):
            continue
        if any(x in lc for x in ("rmse", "cambio_rel", "cobertura", "error", "oculta", "std")):
            v = pd.to_numeric(df[c], errors="coerce").replace([np.inf, -np.inf], np.nan)
            if v.notna().any():
                prioridad.append((c, v))
    return prioridad[:8]


def anexo_e():
    story = [PageBreak(), encabezado("Anexo E - Ataques adversariales", 0),
             Paragraph("Cada ataque se resume sin score para evitar mezclar versiones. n es el número de casos del CSV correspondiente.", S["body"])]
    rutas = sorted(DATOS.glob("adversarial_*.csv"))
    if not rutas:
        return story + [nota_faltante(DATOS / "adversarial_*.csv", "No había resultados adversariales consolidados.")]
    for ruta in rutas:
        df = leer_csv(ruta)
        if df is None:
            story.append(nota_faltante(ruta, "Archivo ausente o ilegible.")); continue
        story.append(encabezado(ruta.stem.replace("adversarial_", "Ataque: ").replace("_", " "), 1))
        filas = []
        for metrica, serie in _metricas_adversariales(df):
            filas.append([metrica, str(len(df)), fmt(serie.median()), fmt(serie.quantile(.95)), fmt(serie.max())])
        if not filas:
            filas = [["sin métricas numéricas resumibles", str(len(df)), "—", "—", "—"]]
        story.extend(tabla_desde_filas(["métrica", "n", "mediana", "p95", "máximo"], filas, f"informe/datos/{ruta.name}", len(df), len(filas), 6.5))
    return story


def pie_pagina(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#c6ced5"))
    canvas.setLineWidth(0.35)
    canvas.line(15 * mm, 13 * mm, A4[0] - 15 * mm, 13 * mm)
    canvas.setFont(FONT, 7)
    canvas.setFillColor(GRIS)
    canvas.drawString(15 * mm, 8.5 * mm, "Benchmark MASW - Informe consolidado")
    canvas.drawRightString(A4[0] - 15 * mm, 8.5 * mm, f"Página {canvas.getPageNumber() - 1}")
    canvas.restoreState()


def fondo_portada(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(CREMA)
    canvas.rect(0, 0, A4[0], A4[1], fill=1, stroke=0)
    canvas.setFillColor(AZUL)
    canvas.rect(0, A4[1] - 24 * mm, A4[0], 24 * mm, fill=1, stroke=0)
    canvas.setFillColor(NARANJA)
    canvas.rect(0, A4[1] - 27 * mm, A4[0], 3 * mm, fill=1, stroke=0)
    canvas.restoreState()


def commit_actual():
    try:
        p = subprocess.run(["git", "log", "-1", "--format=%h"], cwd=HERE, capture_output=True, text=True, timeout=10, check=False)
        return p.stdout.strip() or "?"
    except Exception:
        return "?"


def main():
    # Las copias de informe/md/ se generan con consolidar.py. Si alguna quedo
    # mas vieja que su original, el PDF saldria con una version desactualizada
    # sin que nada avise: paso con la seccion 16 de HALLAZGOS, que DESMIENTE
    # una conclusion de la seccion 15, y el PDF se armo sin ella.
    try:
        import consolidar as _cons
        _rancios = _cons.frescura(verbose=True)
        if _rancios:
            _cons.main()
            if _cons.frescura(verbose=True):
                raise RuntimeError("copias rancias en informe/md/: %s" % _rancios)
    except ImportError:
        print("aviso: no se pudo verificar la frescura de informe/md/")
    global _bookmark_seq
    _bookmark_seq = 0
    FIGURAS_INCLUIDAS.clear()
    FIGURAS_FALTANTES.clear()
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    renderer = MarkdownRenderer()
    principal = MD / "00_INFORME_PRINCIPAL.md"
    story = []
    story += portada(commit_actual())
    story += pagina_indice()
    story += pagina_advertencia(principal)

    story.append(encabezado("Cuerpo del informe", 0))
    story.append(Paragraph(
        "Nota sobre score_version: en la sección 2.4 del informe principal, score significa versión nueva; las referencias históricas se identifican como viejas en el texto. Ninguna tabla derivada de este PDF ordena scores mezclados.", S["small"]))
    story += renderer.render(principal, especificaciones_figuras())
    story += anexo_a()
    story += anexo_b()
    story += anexo_c()
    story += anexo_d()
    story += anexo_e()

    for titulo, nombre in [
        ("Anexo F - Procedencia", "PROCEDENCIA.md"),
        ("Anexo G - Plan de mediciones", "FINAL_MEASUREMENTS.md"),
        ("Anexo H - Hallazgos históricos", "HALLAZGOS.md"),
        ("Anexo I - Contraste hidrogeológico independiente",
         "10_CONTRASTE_HIDROGEOLOGICO.md"),
    ]:
        story += [PageBreak(), encabezado(titulo, 0)]
        if nombre in ("FINAL_MEASUREMENTS.md", "HALLAZGOS.md"):
            story.append(Paragraph(
                "Los scores mencionados en este documento se conservan como evidencia histórica y no se reordenan. Si la fuente no declara score_version, deben tratarse como no comparables con la versión nueva.", S["small"]))
        story += renderer.render(MD / nombre)

    doc = MegaDocTemplate(
        str(SALIDA), pagesize=A4, rightMargin=15 * mm, leftMargin=15 * mm,
        topMargin=17 * mm, bottomMargin=18 * mm,
        title="Benchmark MASW - Informe consolidado",
        author="Benchmark MASW",
        subject="De la señal cruda al perfil Vs(z)",
    )
    doc.multiBuild(story, onFirstPage=fondo_portada, onLaterPages=pie_pagina)
    paginas = len(PdfReader(str(SALIDA)).pages)
    tamano = SALIDA.stat().st_size
    print("=" * 78)
    print(f"PDF: {SALIDA}")
    print(f"TAMANO_BYTES: {tamano}")
    print(f"PAGINAS: {paginas}")
    print(f"FIGURAS_INCLUIDAS: {len(FIGURAS_INCLUIDAS)}")
    for p in FIGURAS_INCLUIDAS:
        print(f"  + {p}")
    print(f"FIGURAS_FALTANTES: {len(FIGURAS_FALTANTES)}")
    for p in FIGURAS_FALTANTES:
        print(f"  - {p}")
    print(f"MARKDOWN_LINEAS_TOTALES: {renderer.total_lineas}")
    print(f"MARKDOWN_LINEAS_NO_PARSEADAS: {renderer.no_parseadas}")
    for nombre, n in renderer.por_archivo.items():
        print(f"  {nombre}: {n}")
    if tamano <= 300_000:
        raise RuntimeError(f"El PDF pesa {tamano} bytes; debe superar 300 kB")
    return paginas


if __name__ == "__main__":
    main()
