"""Agrega al xlsx las hojas de anchos/espesores, masas y dinamica de la caida.

No toca las hojas existentes: solo agrega (o reemplaza) "Anchos y masas" y
"Caida libre", y suma las ecuaciones nuevas a la hoja "Ecuaciones".

  python actualizar_excel.py "<DOCS_DIR>/calculadora_leva_martillo.xlsx"
"""

from __future__ import annotations

import sys
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

TIT = Font(bold=True, size=13)
CAB = Font(bold=True)
FILL = PatternFill("solid", fgColor="DDEBF7")
ENT = PatternFill("solid", fgColor="FFF2CC")   # amarillo = dato de entrada


def _hoja(wb, nombre):
    if nombre in wb.sheetnames:
        del wb[nombre]
    return wb.create_sheet(nombre)


def _cab(ws, fila, *titulos):
    for i, t in enumerate(titulos):
        c = ws.cell(fila, 1 + i, t)
        c.font = CAB
        c.fill = FILL


def anchos_y_masas(wb) -> None:
    ws = _hoja(wb, "Anchos y masas")
    ws["A1"] = "Anchos, espesores y masas"
    ws["A1"].font = TIT
    ws["A3"] = ("Los valores por defecto salen de los STL de src/mecanica/cad "
                "escalados x10 (los STL son prototipos impresos 1:10). "
                "Las celdas amarillas son ENTRADAS.")
    ws["A3"].alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells("A3:F4")

    _cab(ws, 6, "ENTRADAS", "Valor", "Unidad", "", "Origen")
    ent = [
        ("Ancho del brazo del martillo b_brazo", 40, "mm", "a definir"),
        ("Espesor axial del brazo e_brazo", 100, "mm", "STL Mazo: plato 10 mm x10"),
        ("Largo del brazo seguidor Lf", 700, "mm", "para que el contacto entre"),
        ("Ancho del seguidor b_seg", 40, "mm", "a definir"),
        ("Espesor axial del seguidor e_seg", 100, "mm", "STL x10"),
        ("Diametro del mazo d_mazo", 80, "mm", "a definir"),
        ("Largo del mazo l_mazo", 120, "mm", "a definir"),
        ("Espesor axial de la leva e_leva", 100, "mm", "STL Leva: plato 10 mm x10"),
        ("Diametro de los ejes d_eje", 124, "mm", "STL Leva: agujero r=6,19 x10"),
        ("Densidad barras y mazo", 7850, "kg/m3", "acero"),
        ("Densidad de la leva", 7850, "kg/m3", "acero"),
        ("Sector de ascenso de la leva psi_rise", 220, "°", "diseno"),
        ("Holgura leva-seguidor en la caida", 10, "mm", "diseno"),
        ("Velocidad de giro de la leva", 45, "rpm", "ver hoja Caida libre"),
    ]
    for i, (nom, val, uni, org) in enumerate(ent):
        f = 7 + i
        ws.cell(f, 1, nom)
        c = ws.cell(f, 2, val)
        c.fill = ENT
        ws.cell(f, 3, uni)
        ws.cell(f, 5, org).font = Font(italic=True, size=9)

    _cab(ws, 23, "MASAS E INERCIA", "Valor", "Unidad")
    res = [
        ("Masa del brazo del martillo",
         "=Calculadora!B9*B7*B8*1E-9*B16", "kg"),
        ("Masa del brazo seguidor", "=B9*B10*B11*1E-9*B16", "kg"),
        ("Masa del mazo", "=PI()*(B12/2)^2*B13*1E-9*B16", "kg"),
        ("Masa total del balancin", "=B24+B25+B26", "kg"),
        ("I del brazo respecto al pivote",
         "=B24*(Calculadora!B9/1000)^2/3", "kg m2"),
        ("I del seguidor respecto al pivote", "=B25*(B9/1000)^2/3", "kg m2"),
        ("I del mazo respecto al pivote",
         "=B26*(Calculadora!B9/1000)^2+B26*(3*(B12/2000)^2+(B13/1000)^2)/12", "kg m2"),
        ("I_O total del balancin", "=B28+B29+B30", "kg m2"),
        ("Momento estatico lado martillo S_h",
         "=B24*Calculadora!B9/2000+B26*Calculadora!B9/1000", "kg m"),
        ("Momento estatico lado seguidor S_f", "=B25*B9/2000", "kg m"),
    ]
    for i, (nom, form, uni) in enumerate(res):
        f = 24 + i
        ws.cell(f, 1, nom)
        ws.cell(f, 2, form)
        ws.cell(f, 3, uni)

    _cab(ws, 36, "ANCHOS DE LA LEVA (perfil)", "Valor", "Unidad")
    lev = [
        ("Radio menor r", "=Calculadora!F11", "mm"),
        ("Radio mayor R", "=Calculadora!F12", "mm"),
        ("Circulo base (reposo) r_base", "=B37-B19", "mm"),
        ("Ancho maximo de la leva (2R)", "=2*B38", "mm"),
        ("Volumen aproximado de la leva", "=PI()*((B37+B38)/2)^2*B14*1E-9", "m3"),
        ("Masa aproximada de la leva", "=B41*B17", "kg"),
    ]
    for i, (nom, form, uni) in enumerate(lev):
        f = 37 + i
        ws.cell(f, 1, nom)
        ws.cell(f, 2, form)
        ws.cell(f, 3, uni)

    _cab(ws, 45, "DISPOSICION AXIAL (z)", "Valor", "Unidad")
    ws.cell(46, 1, "z de la leva y del seguidor (comparten plano)")
    ws.cell(46, 2, 0).fill = ENT
    ws.cell(46, 3, "mm")
    ws.cell(47, 1, "z del brazo del martillo")
    ws.cell(47, 2, 130).fill = ENT
    ws.cell(47, 3, "mm")
    ws.cell(48, 1, "z minimo necesario (leva/brazo no se tocan)")
    ws.cell(48, 2, "=(B14+B8)/2")
    ws.cell(48, 3, "mm")
    ws.cell(49, 1, "Estado")
    ws.cell(49, 2, '=IF(ABS(B47-B46)>=B48,"OK","INTERFIEREN")')
    ws.cell(50, 1, ("La nariz de la leva barre POR ENCIMA del brazo del martillo: "
                    "si comparten plano axial chocan. El desfase en z es obligatorio."))
    ws.cell(50, 1).font = Font(italic=True, size=9)

    ws.column_dimensions["A"].width = 44
    ws.column_dimensions["B"].width = 14
    ws.column_dimensions["C"].width = 9
    ws.column_dimensions["E"].width = 30


def caida_libre(wb) -> None:
    ws = _hoja(wb, "Caida libre")
    ws["A1"] = "Suelta y caida libre"
    ws["A1"].font = TIT
    ws["A3"] = ("Energia y velocidad si el mazo cayera libre desde theta_max. "
                "La simulacion en Python (src/calculos_modelados/python/"
                "leva_martillo) da la caida REAL, que es menor: ver nota abajo.")
    ws["A3"].alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells("A3:F4")

    _cab(ws, 6, "CAIDA LIBRE IDEAL", "Valor", "Unidad")
    fil = [
        ("Energia potencial liberada",
         "=9.80665*('Anchos y masas'!B32*(SIN(RADIANS(Calculadora!F7))"
         "-SIN(RADIANS(Calculadora!B7)))+'Anchos y masas'!B33*"
         "(COS(RADIANS(Calculadora!F7))-COS(RADIANS(Calculadora!B7))))", "J"),
        ("Velocidad angular al impacto",
         "=SQRT(2*B7/'Anchos y masas'!B31)", "rad/s"),
        ("Velocidad del mazo al impacto",
         "=B8*Calculadora!B9/1000", "m/s"),
        ("Tiempo de caida (aprox.)",
         "=2*(RADIANS(Calculadora!F7)-RADIANS(Calculadora!B7))/B8", "s"),
    ]
    for i, (nom, form, uni) in enumerate(fil):
        f = 7 + i
        ws.cell(f, 1, nom)
        ws.cell(f, 2, form)
        ws.cell(f, 3, uni)

    _cab(ws, 13, "VENTANA DE VELOCIDAD DE LA LEVA", "Valor", "Unidad")
    fil2 = [
        ("rpm MINIMA: la nariz alcanza a apartarse",
         "=SQRT(Calculadora!F21*9.80665*'Anchos y masas'!B32/"
         "('Anchos y masas'!B31*Calculadora!F12/1000)/(Calculadora!F12/1000))"
         "*60/(2*PI())", "rpm"),
        ("rpm elegida", "='Anchos y masas'!B20", "rpm"),
        ("Periodo del ciclo", "=60/B15", "s"),
        ("Estado", '=IF(B15>B14,"OK","LA LEVA NO SUELTA")', ""),
    ]
    for i, (nom, form, uni) in enumerate(fil2):
        f = 14 + i
        ws.cell(f, 1, nom)
        ws.cell(f, 2, form)
        ws.cell(f, 3, uni)

    ws["A20"] = "LIMITACION DEL SEGUIDOR DE CARA PLANA"
    ws["A20"].font = CAB
    ws["A21"] = (
        "Una leva que empuja una CARA PLANA tiene que ser convexa: la cara solo "
        "puede tocar la envolvente exterior. Una leva convexa no admite un "
        "escalon hacia adentro, asi que no puede 'desaparecer' de golpe: al "
        "soltar, la superficie se retira a una velocidad limitada por el giro. "
        "Resultado: el mazo baja ACOMPANADO por la leva y llega con menos "
        "energia que en caida libre (la simulacion da ~68% a 45 rpm). "
        "Para caida libre de verdad hace falta cambiar el seguidor: rodillo "
        "con desenganche, o un trinquete/escape que libere el balancin. "
        "Ver el README de la simulacion.")
    ws["A21"].alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells("A21:F28")

    ws.column_dimensions["A"].width = 44
    ws.column_dimensions["B"].width = 14
    ws.column_dimensions["C"].width = 9


def ecuaciones(wb) -> None:
    ws = wb["Ecuaciones"]
    f = 20
    ws.cell(f, 1, "Ecuaciones agregadas (anchos, masas y caida)").font = CAB
    nuevas = [
        ("Masa de una barra", "m = rho_material * L * b * e"),
        ("Inercia de una barra en el pivote", "I = m*L^2/3"),
        ("Inercia del mazo en el pivote", "I = m*Lh^2 + m*(3*r^2+l^2)/12"),
        ("Momento estatico lado martillo", "S_h = m_brazo*Lh/2 + m_mazo*Lh"),
        ("Momento estatico lado seguidor", "S_f = m_seg*Lf/2"),
        ("Torque de la gravedad",
         "tau(theta) = -g*(S_h*cos(theta) - S_f*sin(theta))"),
        ("Ecuacion del balancin libre", "I_O * theta'' = tau(theta)"),
        ("Energia liberada",
         "dE = g*[S_h*(sin(th_max)-sin(th_min)) + S_f*(cos(th_max)-cos(th_min))]"),
        ("Velocidad angular al impacto", "w = sqrt(2*dE/I_O)"),
        ("Perfil de la leva (envolvente)",
         "beta = theta - psi + 180deg ; h(beta) = rho(theta) ; "
         "p = h*m(beta) + (dh/dbeta)*m_perp(beta)"),
        ("Condicion de suelta (rpm minima)",
         "R*w_leva^2 > rho'(th_max) * |alpha(th_max)|"),
        ("No separacion durante la subida",
         "I_O*theta''(psi)*w_leva^2 >= tau(theta)  (si no, el seguidor salta)"),
        ("Sin interferencia axial",
         "|z_leva - z_brazo| >= (e_leva + e_brazo)/2"),
    ]
    for i, (a, b) in enumerate(nuevas):
        ws.cell(f + 1 + i, 1, a)
        ws.cell(f + 1 + i, 2, b)


def main() -> None:
    ruta = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(
        r"<DOCS_DIR>\calculadora_leva_martillo.xlsx")
    base = Path(r"<DOCS_DIR>\calculadora_leva_martillo.xlsx")
    wb = openpyxl.load_workbook(base)
    anchos_y_masas(wb)
    caida_libre(wb)
    ecuaciones(wb)
    wb.save(ruta)
    print(f"actualizado: {ruta}")
    print("hojas:", ", ".join(wb.sheetnames))


if __name__ == "__main__":
    main()
