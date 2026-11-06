"""
Leva-martillo con suelta y caida libre.

Modelo (coherente con docs/excel/calculadora_leva_martillo.xlsx):

  - Balancin rigido que pivota en O = (0,0).
      * brazo del martillo: longitud Lh, angulo theta (positivo = mazo arriba)
      * brazo seguidor:     longitud Lf, angulo theta + 90 deg, con una cara
                            plana que pasa por el pivote
  - Leva que gira alrededor de C = (Lt, Ht) con angulo psi y empuja la cara
    plana del seguidor. La distancia del centro de la leva a esa cara es

        rho(theta) = Lt*cos(theta) + Ht*sin(theta)

    que es exactamente la formula de la hoja de calculo: rho es la FUNCION
    DE SOPORTE de la leva en el marco de la leva.

  - El perfil se obtiene como ENVOLVENTE de la familia de rectas de contacto:
        beta(psi) = theta(psi) - psi + pi        (normal exterior, marco leva)
        h(beta)   = rho(theta(psi))
        p(psi)    = h*m + (dh/dbeta)*m_perp
    Esto garantiza tangencia exacta en todo el ascenso.

  - CORRECCION PEDIDA: al terminar el ascenso el perfil CAE de golpe al
    circulo base r_base < rho(theta_min) - holgura. A partir de ese instante
    la leva no toca mas al seguidor y el balancin queda en CAIDA LIBRE:
    se integra el pendulo fisico  I_O*theta'' = tau_gravedad(theta)
    hasta el impacto en theta_min.

  - Ley de movimiento del ascenso: cicloidal (aceleracion continua y, sobre
    todo, velocidad NULA al soltar -> la caida arranca desde el reposo).

Salidas:
  perfil_leva.csv        puntos del perfil en el marco de la leva (para Fusion)
  leva_martillo.mp4      animacion
  leva_martillo_curvas.png  cinematica y verificaciones

Uso:
  python leva_martillo.py
  python leva_martillo.py --excel ../../../../docs/excel/calculadora_leva_martillo.xlsx
"""

from __future__ import annotations

import argparse
import csv
import math
import os
from dataclasses import dataclass, asdict, field
from pathlib import Path

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import animation
from matplotlib.patches import Polygon as MplPolygon

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts" / "shared"))
from rutas import dir_salida

G = 9.80665  # m/s^2


# ---------------------------------------------------------------------------
# Parametros
# ---------------------------------------------------------------------------
@dataclass
class Params:
    # --- geometria base (hoja "Calculadora") -------------------------------
    theta_min_deg: float = -20.0     # angulo del brazo del martillo en reposo
    H_max: float = 300.0             # altura maxima del mazo [mm]
    Lh: float = 850.0                # largo del brazo del martillo [mm]
    Lt: float = 250.0                # x del centro de la leva [mm]
    Ht: float = 400.0                # y del centro de la leva [mm]

    # --- anchos / espesores (hoja "Anchos y masas") ------------------------
    b_brazo: float = 40.0            # ancho del brazo del martillo [mm]
    e_brazo: float = 12.0            # espesor (axial) del brazo [mm]
    Lf: float = 700.0                # largo del brazo seguidor [mm]
    b_seg: float = 40.0              # ancho del seguidor [mm]
    e_seg: float = 12.0              # espesor (axial) del seguidor [mm]
    d_mazo: float = 80.0             # diametro del mazo [mm]
    l_mazo: float = 120.0            # largo del mazo [mm]
    e_leva: float = 20.0             # espesor (axial) de la leva [mm]
    d_eje: float = 12.0              # diametro de los ejes (pivote y leva) [mm]
    # posicion axial (z) del plano medio de cada cuerpo [mm].
    # leva y seguidor COMPARTEN plano (ahi hay contacto); el brazo del martillo
    # va corrido para que la nariz de la leva pueda barrer por encima de el.
    z_leva: float = 0.0
    z_seg: float = 0.0
    z_brazo: float = 30.0
    rho_acero: float = 7850.0        # densidad barras y mazo [kg/m3]
    rho_leva: float = 7850.0         # densidad de la leva [kg/m3]

    # --- leva: suelta y dinamica -------------------------------------------
    psi_rise_deg: float = 220.0      # sector de ascenso de la leva [deg]
    holgura: float = 10.0            # separacion leva-seguidor en la caida [mm]
    n_leva_rpm: float = 45.0         # velocidad de giro de la leva [rpm]
    k_escape: float = 1.30           # el flanco de escape "cae" k veces mas
                                     # rapido que la gravedad -> margen de rpm

    # --- discretizacion -----------------------------------------------------
    n_perfil: int = 721
    dt: float = 1.0e-4

    # --- derivados (se llenan en post_init / perfil_leva) ------------------
    theta_max_deg: float = field(init=False, default=0.0)
    rho_extra: float = field(init=False, default=0.0)

    def __post_init__(self) -> None:
        s = self.H_max / self.Lh
        if not -1.0 < s < 1.0:
            raise ValueError("H_max/Lh fuera de rango: no existe theta_max")
        self.theta_max_deg = math.degrees(math.asin(s))
        self.rho_extra = self.holgura

    # atajos en radianes / SI
    @property
    def th_min(self) -> float:
        return math.radians(self.theta_min_deg)

    @property
    def th_max(self) -> float:
        """Angulo objetivo del mazo (el que da H_max)."""
        return math.radians(self.theta_max_deg)

    @property
    def th_max_dis(self) -> float:
        """Angulo con el que se DISENA la subida.

        Una leva de cara plana tiene que ser convexa, y una convexa no admite
        un escalon hacia adentro: la cara del seguidor, al caer, barre sobre
        la nariz y la recorta. Se compensa disenando la subida `rho_extra` mm
        mas alta (lo calcula perfil_leva) para que la altura REAL sea H_max.
        """
        A = math.hypot(self.Lt, self.Ht)
        delta = math.atan2(self.Lt, self.Ht)
        s = (A * math.sin(self.th_max + delta) + self.rho_extra) / A
        return math.asin(min(s, 0.999)) - delta

    @property
    def psi_rise(self) -> float:
        return math.radians(self.psi_rise_deg)

    @property
    def w_cam(self) -> float:
        """velocidad angular de la leva [rad/s]"""
        return self.n_leva_rpm * 2.0 * math.pi / 60.0


# ---------------------------------------------------------------------------
# Masas e inercias (todo en SI internamente; entradas en mm)
# ---------------------------------------------------------------------------
@dataclass
class Inercias:
    m_brazo: float
    m_mazo: float
    m_seg: float
    I_O: float          # inercia del balancin respecto al pivote [kg m2]
    S_h: float          # momento estatico del lado martillo [kg m]
    S_f: float          # momento estatico del lado seguidor [kg m]


def calcular_inercias(p: Params) -> Inercias:
    mm3_to_m3 = 1e-9
    Lh, Lf = p.Lh * 1e-3, p.Lf * 1e-3

    V_brazo = p.Lh * p.b_brazo * p.e_brazo * mm3_to_m3
    V_seg = p.Lf * p.b_seg * p.e_seg * mm3_to_m3
    V_mazo = math.pi * (p.d_mazo / 2.0) ** 2 * p.l_mazo * mm3_to_m3

    m_brazo = p.rho_acero * V_brazo
    m_seg = p.rho_acero * V_seg
    m_mazo = p.rho_acero * V_mazo

    # barras: barra delgada empotrada en el pivote -> m*L^2/3
    I_brazo = m_brazo * Lh**2 / 3.0
    I_seg = m_seg * Lf**2 / 3.0
    # mazo: cilindro concentrado en el extremo (+ inercia propia, despreciable
    # frente a m*L^2 pero se incluye por prolijidad)
    r_m, l_m = p.d_mazo / 2.0 * 1e-3, p.l_mazo * 1e-3
    I_mazo_cm = m_mazo * (3.0 * r_m**2 + l_m**2) / 12.0
    I_mazo = I_mazo_cm + m_mazo * Lh**2

    I_O = I_brazo + I_seg + I_mazo
    S_h = m_brazo * Lh / 2.0 + m_mazo * Lh     # lado martillo (a lo largo de u(theta))
    S_f = m_seg * Lf / 2.0                     # lado seguidor (a lo largo de u(theta+90))
    return Inercias(m_brazo, m_mazo, m_seg, I_O, S_h, S_f)


def tau_gravedad(theta: float, inc: Inercias) -> float:
    """Torque de la gravedad sobre el balancin [N m]. Positivo = levanta."""
    # cm del lado martillo en x: S_h*cos(theta); del seguidor: S_f*cos(theta+90)
    return -G * (inc.S_h * math.cos(theta) - inc.S_f * math.sin(theta))


# ---------------------------------------------------------------------------
# Cinematica de la leva
# ---------------------------------------------------------------------------
def ley_cicloidal(x: np.ndarray):
    """S, S', S'' normalizados en x in [0,1] (velocidad y aceleracion nulas
    en los extremos -> la suelta ocurre con el balancin en reposo)."""
    s = x - np.sin(2 * np.pi * x) / (2 * np.pi)
    sp = 1.0 - np.cos(2 * np.pi * x)
    spp = 2 * np.pi * np.sin(2 * np.pi * x)
    return s, sp, spp


def theta_de_psi(psi: np.ndarray, p: Params):
    """theta(psi), dtheta/dpsi, d2theta/dpsi2 en el tramo de ascenso."""
    x = psi / p.psi_rise
    s, sp, spp = ley_cicloidal(x)
    dth = p.th_max_dis - p.th_min
    return (p.th_min + dth * s,
            dth * sp / p.psi_rise,
            dth * spp / p.psi_rise**2)


def rho(theta, p: Params):
    return p.Lt * np.cos(theta) + p.Ht * np.sin(theta)


def drho(theta, p: Params):
    return -p.Lt * np.sin(theta) + p.Ht * np.cos(theta)


def restricciones(p: Params, inc: Inercias, psi_s: float | None = None):
    """Familia de rectas que la leva NO puede cruzar, en su propio marco.

    Para cada giro psi de la leva se conoce donde DEBE estar la cara del
    seguidor:
      - durante el ascenso  : sobre la ley cicloidal (la leva la empuja)
      - despues de la suelta: sobre la trayectoria de caida libre, y la leva
                              retranqueada `holgura` mm por detras.
    Cada una define un semiplano {p . m(beta) <= h}. La leva es la
    interseccion de todos ellos: asi la nariz se recorta SOLA hasta donde el
    seguidor en caida libre se lo permite, en vez de rozarlo.
    """
    ps = p.psi_rise if psi_s is None else psi_s

    # (a) ascenso: la cara va exactamente sobre la ley cicloidal
    psi_a = np.linspace(0.0, p.psi_rise, 1101)
    th_a = theta_de_psi(psi_a, p)[0]
    h_a = rho(th_a, p)

    # (b) caida: la cara va sobre la trayectoria de caida libre y la leva se
    # queda `holgura` mm por detras. Arranca en psi_s -donde la leva realmente
    # suelta-, que se adelanta respecto de psi_rise si la nariz se recorta.
    tf, thf, _ = caida_libre(p, inc)
    psi_b = np.linspace(ps, ps + 2 * np.pi - p.psi_rise, 1101)
    t_e = p.k_escape * (psi_b - ps) / p.w_cam
    th_b = np.interp(t_e, tf, thf, right=p.th_min)
    h_b = rho(th_b, p) - p.holgura

    psi = np.concatenate([psi_a, psi_b])
    th = np.concatenate([th_a, th_b])
    h = np.concatenate([h_a, h_b])
    beta = th - psi + np.pi
    return psi, th, beta, h


def perfil_leva(p: Params, inc: Inercias | None = None):
    """Perfil de la leva en su propio marco (origen = C), como poligono cerrado."""
    if inc is None:
        inc = calcular_inercias(p)

    rho_min = float(rho(np.array([p.th_min]), p)[0])
    r_base = rho_min - p.holgura
    r_cubo = p.d_eje / 2.0 + 8.0            # cubo minimo alrededor del eje
    if r_base <= r_cubo:
        raise ValueError(
            f"r_base={r_base:.1f} mm no deja lugar al cubo del eje "
            f"(minimo {r_cubo:.1f} mm). Subi r o baja la holgura.")

    phi = np.linspace(-np.pi, np.pi, 2161, endpoint=False)
    psi_s = p.psi_rise
    xy = H = None
    th_alcanzado = p.th_max
    rho_obj = float(rho(np.array([p.th_max]), p)[0])

    # lazo EXTERNO: la cara del seguidor en caida recorta la nariz, asi que el
    # martillo no llega tan alto como pide el perfil nominal. Se sube la
    # consigna hasta que la altura REAL coincide con la pedida.
    for _ in range(8):
        # lazo INTERNO: el recorte de la nariz adelanta la suelta, y la suelta
        # define el flanco de escape -> se itera hasta que la suelta se estabiliza.
        for _ in range(6):
          psi, th, beta, h = restricciones(p, inc, psi_s)
          # radio en cada direccion polar = min sobre todos los semiplanos
          d = np.cos(beta[None, :] - phi[:, None])       # (n_phi, n_psi)
          act = d > 0.12                                 # semiplano relevante
          razon = np.where(act, h[None, :] / np.where(act, d, 1.0), np.inf)
          r = np.min(razon, axis=1)
          r = np.maximum(np.minimum(r, 1.2 * float(np.max(h))), r_base)

          xy = np.column_stack([r * np.cos(phi), r * np.sin(phi)])
          xy = np.vstack([xy, xy[:1]])
          H = soporte(xy)

          pg = np.linspace(0.0, p.psi_rise * 1.05, 400)
          thg = np.array([theta_leva(float(x), p, H) for x in pg])
          psi_s_new = float(pg[int(np.argmax(thg))])
          if psi_s_new < 0.5 * p.psi_rise:
              # la iteracion se derrumba: la leva no puede soltar a estas rpm
              raise ValueError(
                  f"a {p.n_leva_rpm:.0f} rpm la nariz de la leva no logra "
                  f"apartarse del seguidor (hace falta > "
                  f"{rpm_minima_suelta(p, inc):.0f} rpm). Subi n_leva_rpm.")
          if abs(psi_s_new - psi_s) < math.radians(0.3):
              psi_s = psi_s_new
              break
          psi_s = psi_s_new

        th_nuevo = float(np.max(thg))
        falta = rho_obj - float(rho(np.array([th_nuevo]), p)[0])
        mejora = th_nuevo - th_alcanzado
        th_alcanzado = th_nuevo
        if abs(falta) < 0.3:
            break
        if p.rho_extra > p.holgura and mejora < math.radians(0.02):
            # compensar mas ya no sube la altura: el recorte crece igual de
            # rapido. Es el techo geometrico de esta combinacion leva/rpm.
            break
        p.rho_extra = min(p.rho_extra + falta,
                          math.hypot(p.Lt, p.Ht) - rho_obj - 1.0)

    # ---- diagnostico: donde el ascenso teorico queda recortado -------------
    subida = psi <= p.psi_rise
    activo = h - np.array([H(b) for b in beta])        # >0 => perfil recortado
    recorte = float(np.max(activo[subida]))

    diag = {
        "r_base": r_base,
        "rho_min": rho_min,
        "rho_max": float(rho(np.array([p.th_max_dis]), p)[0]),
        "radio_max": float(np.max(r)),
        "recorte_nariz": recorte,
        "psi_suelta_deg": math.degrees(psi_s),
        "psi_rest": psi, "theta_rest": th, "h_rest": h,
    }
    return xy, diag


def soporte(xy: np.ndarray):
    """Devuelve H(beta) = funcion de soporte del poligono (interpolada)."""
    b = np.linspace(-np.pi, np.pi, 1081)
    m = np.column_stack([np.cos(b), np.sin(b)])
    H = (xy @ m.T).max(axis=0)
    def f(beta):
        return float(np.interp((beta + np.pi) % (2 * np.pi) - np.pi, b, H))
    return f


def theta_leva(psi: float, p: Params, H) -> float:
    """Angulo al que la leva sostiene al balancin para un giro psi dado.

    Resuelve  rho(theta) = H(theta - psi + pi)  tomando la raiz mas alta:
    es la posicion de la cara plana tangente al perfil real.
    """
    g = lambda t: float(rho(np.array([t]), p)[0]) - H(t - psi + np.pi)
    ts = np.linspace(p.th_min, p.th_max_dis + 0.02, 160)
    vs = [g(t) for t in ts]
    idx = [i for i in range(len(ts) - 1) if vs[i] <= 0 <= vs[i + 1]]
    if not idx:
        return p.th_min
    a, b = ts[idx[-1]], ts[idx[-1] + 1]
    for _ in range(45):
        c = 0.5 * (a + b)
        if g(c) <= 0:
            a = c
        else:
            b = c
    return 0.5 * (a + b)


# ---------------------------------------------------------------------------
# Caida libre
# ---------------------------------------------------------------------------
def caida_libre(p: Params, inc: Inercias):
    """Integra el balancin libre desde theta_max (en reposo) hasta el impacto."""
    th, w, t = p.th_max, 0.0, 0.0
    ts, ths, ws = [t], [th], [w]
    while th > p.th_min and t < 10.0:
        # RK4
        def f(th_, w_):
            return w_, tau_gravedad(th_, inc) / inc.I_O
        k1 = f(th, w)
        k2 = f(th + p.dt / 2 * k1[0], w + p.dt / 2 * k1[1])
        k3 = f(th + p.dt / 2 * k2[0], w + p.dt / 2 * k2[1])
        k4 = f(th + p.dt * k3[0], w + p.dt * k3[1])
        th += p.dt / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0])
        w += p.dt / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1])
        t += p.dt
        ts.append(t); ths.append(th); ws.append(w)
    return np.array(ts), np.array(ths), np.array(ws)


def energia_analitica(p: Params, inc: Inercias, th_alto: float | None = None) -> float:
    """Energia potencial liberada entre th_alto (por defecto th_max) y th_min [J]."""
    ta = p.th_max if th_alto is None else th_alto
    return G * (inc.S_h * (math.sin(ta) - math.sin(p.th_min))
                + inc.S_f * (math.cos(ta) - math.cos(p.th_min)))


def rpm_minima_suelta(p: Params, inc: Inercias) -> float:
    """rpm MINIMA para que la nariz de la leva logre apartarse del seguidor.

    Al soltar, la cara del seguidor se acerca al centro de la leva a razon
    rho'(theta)*|alpha|*t^2/2, mientras la nariz se aleja de esa cara a razon
    R*(w*t)^2/2. Para que la leva escape hace falta

        R*w^2 > rho'(theta_max) * |alpha(theta_max)|

    Por debajo de esta velocidad la nariz siempre roza: hay que recortarla, y
    entonces el martillo no llega a la altura pedida.
    """
    alpha = abs(tau_gravedad(p.th_max, inc)) / inc.I_O
    R = float(rho(np.array([p.th_max]), p)[0])
    dR = float(drho(np.array([p.th_max]), p)[0])
    w = math.sqrt(dR * alpha / R)
    return w * 60.0 / (2 * math.pi)


def rpm_limite_despegue(p: Params, inc: Inercias) -> float:
    """rpm maxima antes de que el seguidor se despegue solo (fuerza normal<0).

    N >= 0  <=>  I*theta''(psi)*w^2 >= tau_g(theta)   con theta''<0 al final.
    """
    psi = np.linspace(0.0, p.psi_rise, 721)
    th, _, thpp = theta_de_psi(psi, p)
    lim = np.inf
    for a, t in zip(thpp, th):
        if a < 0:
            tg = tau_gravedad(float(t), inc)   # negativo
            lim = min(lim, tg / (inc.I_O * a))  # (-)/(-) = w^2 maximo
    return math.sqrt(lim) * 60.0 / (2 * math.pi) if np.isfinite(lim) else np.inf


# ---------------------------------------------------------------------------
# Geometria para dibujo / interferencias
# ---------------------------------------------------------------------------
def barra(ang: float, largo: float, ancho: float, desde: float = 0.0,
          offset: float = 0.0):
    """Rectangulo (4x2) de una barra desde el pivote O en direccion `ang`.

    `offset` la desplaza lateralmente (normal +90 deg respecto de `ang`).
    Para el seguidor se usa offset = ancho/2 para que su CARA -no su eje-
    quede sobre la linea de contacto que modela rho(theta).
    """
    u = np.array([math.cos(ang), math.sin(ang)])
    n = np.array([-u[1], u[0]])
    nvec = n * ancho / 2.0
    a = u * desde + n * offset
    b = u * largo + n * offset
    return np.array([a + nvec, b + nvec, b - nvec, a - nvec])


def barra_seguidor(theta: float, p: Params) -> np.ndarray:
    """Seguidor con su cara plana justo sobre la linea de contacto."""
    return barra(theta + math.pi / 2, p.Lf, p.b_seg, offset=p.b_seg / 2.0)


def leva_mundo(xy_leva: np.ndarray, psi: float, p: Params) -> np.ndarray:
    c, s = math.cos(psi), math.sin(psi)
    R = np.array([[c, -s], [s, c]])
    return xy_leva @ R.T + np.array([p.Lt, p.Ht])


def dist_punto_segmento(P, A, B):
    AB = B - A
    L2 = AB @ AB
    if L2 <= 0.0:
        return float(np.linalg.norm(P - A))
    t = np.clip(((P - A) @ AB) / L2, 0.0, 1.0)
    return np.linalg.norm(P - (A + t * AB))


def solapan_axial(z1: float, e1: float, z2: float, e2: float) -> bool:
    """True si dos cuerpos comparten rango axial (y por lo tanto pueden chocar)."""
    return min(z1 + e1 / 2, z2 + e2 / 2) > max(z1 - e1 / 2, z2 - e2 / 2)


def separacion_min(polyA: np.ndarray, polyB: np.ndarray) -> float:
    """Minima distancia entre dos poligonos (aprox. por vertices vs aristas)."""
    d = np.inf
    for poly, other in ((polyA, polyB), (polyB, polyA)):
        for P in poly:
            for i in range(len(other)):
                d = min(d, dist_punto_segmento(P, other[i], other[(i + 1) % len(other)]))
    return d


# ---------------------------------------------------------------------------
# Simulacion completa (un ciclo)
# ---------------------------------------------------------------------------
def simular(p: Params):
    inc = calcular_inercias(p)
    xy_leva, diag = perfil_leva(p, inc)
    H = soporte(xy_leva)

    T = 2 * math.pi / p.w_cam
    t_rise = p.psi_rise / p.w_cam

    # ---- posicion que impone la leva, para todo el giro -------------------
    psi_g = np.linspace(0.0, 2 * np.pi, 1441)
    th_cam_g = np.array([theta_leva(float(ps), p, H) for ps in psi_g])
    # se suaviza antes de derivar: theta_leva sale de un perfil discretizado y
    # la derivada segunda amplifica el ruido de la interpolacion.
    n_suav = 9
    k_suav = np.ones(n_suav) / n_suav
    th_suave = np.convolve(np.r_[th_cam_g[-n_suav:], th_cam_g, th_cam_g[:n_suav]],
                           k_suav, mode="same")[n_suav:-n_suav]
    dth_cam = np.gradient(th_suave, psi_g) * p.w_cam            # dtheta/dt
    d2th_cam = np.gradient(np.gradient(th_suave, psi_g), psi_g) * p.w_cam ** 2

    def cam(t):
        ps = (p.w_cam * t) % (2 * np.pi)
        return (float(np.interp(ps, psi_g, th_cam_g)),
                float(np.interp(ps, psi_g, dth_cam)),
                float(np.interp(ps, psi_g, d2th_cam)))

    # ---- integracion con contacto unilateral -----------------------------
    # La leva solo puede EMPUJAR (fuerza normal N >= 0). Estando en contacto,
    # seguir a la leva exige la aceleracion theta''_leva; la gravedad sola da
    # tau/I_O. Si la leva "se va" mas rapido que eso haria falta que tirara del
    # seguidor: imposible -> SE SUELTA y empieza la caida libre.
    n_pasos = int(T / p.dt)
    th_s = np.empty(n_pasos + 1)
    w_s = np.empty(n_pasos + 1)
    lib_s = np.zeros(n_pasos + 1, dtype=bool)
    th_s[0], w_s[0] = cam(0.0)[0], cam(0.0)[1]
    contacto = True
    t_suelta = np.nan
    for k in range(n_pasos):
        tk = k * p.dt
        th_, w_ = th_s[k], w_s[k]

        if contacto:
            th_c, dth_c, d2th_c = cam(tk)
            if d2th_c < tau_gravedad(th_, inc) / inc.I_O:
                contacto = False              # N pasaria a ser negativa
                if np.isnan(t_suelta):
                    t_suelta = tk

        if contacto:
            th_n, w_n, _ = cam(tk + p.dt)
        else:
            f = lambda a, b: (b, tau_gravedad(a, inc) / inc.I_O)
            k1 = f(th_, w_)
            k2 = f(th_ + p.dt / 2 * k1[0], w_ + p.dt / 2 * k1[1])
            k3 = f(th_ + p.dt / 2 * k2[0], w_ + p.dt / 2 * k2[1])
            k4 = f(th_ + p.dt * k3[0], w_ + p.dt * k3[1])
            th_n = th_ + p.dt / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0])
            w_n = w_ + p.dt / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1])
            lib_s[k + 1] = True
            th_c2, dth_c2, _ = cam(tk + p.dt)
            if th_n < th_c2:                  # la leva lo vuelve a tomar
                th_n, w_n = th_c2, dth_c2
                contacto = True

        if th_n <= p.th_min:                  # impacto en el yunque
            th_n, w_n = p.th_min, min(w_n, 0.0)
        th_s[k + 1], w_s[k + 1] = th_n, w_n

    ts = np.arange(n_pasos + 1) * p.dt
    th_max_real = float(np.max(th_s))
    # la caida arranca cuando la fuerza normal llega a cero (suelta real)
    i0 = int(t_suelta / p.dt) if not np.isnan(t_suelta) else int(np.argmax(th_s))
    caido = np.flatnonzero(th_s[i0:] <= p.th_min + 1e-9)
    i1 = i0 + int(caido[0]) if len(caido) else n_pasos
    t_caida = float(ts[i1] - ts[i0])
    # velocidad justo antes de tocar el yunque (no el minimo de la ventana:
    # durante el tramo guiado la velocidad viene de diferencias finitas)
    w_imp = float(w_s[max(i1 - 1, i0)])
    v_imp = abs(w_imp) * p.Lh * 1e-3                  # m/s en la punta del mazo
    E_imp = 0.5 * inc.I_O * w_imp ** 2                # J

    # --- muestreo para la animacion ---------------------------------------
    n_frames = 240
    t = np.linspace(0.0, T, n_frames)
    theta_t = np.interp(t, ts, th_s)
    psi_t = p.w_cam * t
    t_rise = float(ts[i0])
    tf, thf, wf = ts[i0:i1 + 1] - ts[i0], th_s[i0:i1 + 1], w_s[i0:i1 + 1]

    # --- verificacion de interferencia despues de la suelta ----------------
    # se ignoran dos ventanas cortas donde la separacion es ~0 POR DISENO:
    # justo despues del escalon (la leva acaba de dejar la cara) y al final
    # del ciclo (la leva vuelve a tomar contacto para el proximo ascenso).
    # se mide desde que el mazo ya bajo 2 grados (antes la leva todavia esta
    # dejando la cara y la separacion es cero por definicion) y hasta antes de
    # que la leva vuelva a tomar contacto para el ciclo siguiente.
    th_chk = th_max_real - math.radians(2.0)
    t_apex = float(ts[int(np.argmax(th_s))])   # cima: a partir de aca cae
    t_fin_chk = float(ts[i1])          # hasta el impacto en el yunque
    solapa_brazo = solapan_axial(p.z_leva, p.e_leva, p.z_brazo, p.e_brazo)
    sep = np.inf
    sep_t = np.full_like(t, np.nan)
    sep_brazo_2d = np.inf     # separacion leva-brazo ignorando la coordenada z
    for i, (ti, psii, thi) in enumerate(zip(t, psi_t, theta_t)):
        if ti <= t_rise:
            continue
        L = leva_mundo(xy_leva, psii, p)[::4]
        s = separacion_min(L, barra_seguidor(thi, p))
        s_br = separacion_min(L, barra(thi, p.Lh, p.b_brazo))
        sep_brazo_2d = min(sep_brazo_2d, s_br)
        if solapa_brazo:
            s = min(s, s_br)
        sep_t[i] = s
        if ti > t_apex and thi < th_chk and ti < t_fin_chk:
            sep = min(sep, s)

    res = dict(
        inc=inc, xy_leva=xy_leva, diag=diag,
        t=t, theta=theta_t, psi=psi_t, sep_t=sep_t,
        tf=tf, thf=thf, wf=wf,
        psi_cam=psi_g, th_cam=th_cam_g,
        t_rise=t_rise, t_ret=T - t_rise, t_caida=t_caida, T=T,
        th_max_real=th_max_real,
        v_imp=v_imp, E_imp=E_imp,
        E_teorica=energia_analitica(p, inc, th_max_real),
        sep_min=sep,
        sep_brazo_2d=sep_brazo_2d,
        solapa_brazo=solapa_brazo,
        z_min_brazo=(p.e_leva + p.e_brazo) / 2.0,
        rpm_min_suelta=rpm_minima_suelta(p, inc),
        rpm_lim_despegue=rpm_limite_despegue(p, inc),
        rpm_lim_ciclo=((2 * math.pi - math.radians(diag['psi_suelta_deg']))
                       / max(t_caida, 1e-6) / 1.15 * 60 / (2 * math.pi)),
    )
    return res


# ---------------------------------------------------------------------------
# Reporte
# ---------------------------------------------------------------------------
def reporte(p: Params, r: dict) -> str:
    inc, d = r["inc"], r["diag"]
    h_real = p.Lh * math.sin(r["th_max_real"])
    L = []
    A = L.append
    A("=" * 68)
    A("  LEVA - MARTILLO CON SUELTA Y CAIDA LIBRE")
    A("=" * 68)
    A("")
    A("GEOMETRIA")
    A(f"  theta_min / theta_max pedido : {p.theta_min_deg:8.2f} / {p.theta_max_deg:6.2f} deg")
    A(f"  theta_max REAL (perfil real) : {math.degrees(r['th_max_real']):8.2f} deg")
    A(f"  altura del mazo pedida / real: {p.H_max:8.1f} / {h_real:.1f} mm")
    A(f"  radio menor r  (rho a th_min): {d['rho_min']:8.1f} mm")
    A(f"  radio mayor R  (rho a th_max): {d['rho_max']:8.1f} mm")
    A(f"  radio maximo del perfil      : {d['radio_max']:8.1f} mm")
    A(f"  circulo base r_base          : {d['r_base']:8.1f} mm  (holgura {p.holgura:.0f} mm)")
    A(f"  recorte de la nariz          : {d['recorte_nariz']:8.1f} mm  (impuesto por la caida)")
    A("")
    A("MASAS E INERCIA")
    A(f"  brazo martillo               : {inc.m_brazo:8.3f} kg")
    A(f"  mazo                         : {inc.m_mazo:8.3f} kg")
    A(f"  brazo seguidor               : {inc.m_seg:8.3f} kg")
    A(f"  I_O (balancin, en el pivote) : {inc.I_O:8.4f} kg m2")
    A("")
    A("CAIDA LIBRE")
    A(f"  tiempo de caida              : {r['t_caida']*1000:8.1f} ms")
    A(f"  velocidad de impacto (mazo)  : {r['v_imp']:8.2f} m/s")
    A(f"  energia de impacto           : {r['E_imp']:8.2f} J")
    A(f"  energia potencial liberada   : {r['E_teorica']:8.2f} J  (control)")
    A("")
    A("CICLO")
    A(f"  velocidad de la leva         : {p.n_leva_rpm:8.1f} rpm  (periodo {r['T']:.2f} s)")
    A(f"  ascenso / retorno            : {r['t_rise']:8.2f} / {r['t_ret']:.2f} s")
    A("")
    A("VERIFICACIONES")
    ok = lambda c: "OK  " if c else "FALLA"
    A(f"  [{ok(p.H_max - h_real < 0.05 * p.H_max)}] la leva alcanza la altura pedida: "
      f"{h_real:.0f} de {p.H_max:.0f} mm (-{100*(p.H_max-h_real)/p.H_max:.1f} %)")
    A(f"  [{ok(r['sep_min'] > 0.5)}] sin interferencia en la caida: separacion min = {r['sep_min']:.1f} mm")
    A(f"  [{ok(not r['solapa_brazo'])}] leva y brazo del martillo en planos distintos "
      f"(|z| >= {r['z_min_brazo']:.0f} mm; se usa {abs(p.z_brazo - p.z_leva):.0f} mm)")
    A(f"        proyectados sobre el mismo plano se cruzan (dist 2D = "
      f"{r['sep_brazo_2d']:.1f} mm): el desfase axial es obligatorio.")
    A(f"  [{ok(p.n_leva_rpm > r['rpm_min_suelta'])}] la nariz logra apartarse: rpm > {r['rpm_min_suelta']:.0f} rpm")
    A(f"  [{ok(p.n_leva_rpm < r['rpm_lim_despegue'])}] sin despegue prematuro: rpm < {r['rpm_lim_despegue']:.0f} rpm")
    A(f"  [{ok(p.n_leva_rpm < r['rpm_lim_ciclo'])}] el mazo golpea antes de que vuelva la leva: rpm < {r['rpm_lim_ciclo']:.0f} rpm")
    A(f"  [{ok(d['r_base'] > p.d_eje/2 + 8)}] el circulo base deja lugar al cubo del eje")
    A("")
    A("  Nota: la nariz de la leva se recorta sola hasta donde el seguidor en")
    A("  caida libre se lo permite. Si el recorte es grande, SUBI las rpm: a")
    A("  mas velocidad la leva se aparta antes y la nariz sobrevive entera.")
    A("=" * 68)
    return "\n".join(L)


# ---------------------------------------------------------------------------
# Dibujo
# ---------------------------------------------------------------------------
def _escena(ax, p: Params, r: dict, i: int):
    ax.clear()
    th = r["theta"][i]
    psi = r["psi"][i]
    fase = "ASCENSO (leva empuja)" if r["t"][i] <= r["t_rise"] else (
        "CAIDA LIBRE" if r["t"][i] - r["t_rise"] < r["t_caida"] else "APOYADO / espera")

    # yunque
    yx, yy = p.Lh * math.cos(p.th_min), p.Lh * math.sin(p.th_min)
    ax.add_patch(MplPolygon([[yx - 140, yy - 60], [yx + 140, yy - 60],
                             [yx + 140, yy - 15], [yx - 140, yy - 15]],
                            closed=True, fc="0.75", ec="0.35", zorder=1))

    # leva
    L = leva_mundo(r["xy_leva"], psi, p)
    ax.add_patch(MplPolygon(L, closed=True, fc="#7fb3d5", ec="#1f4e79",
                            lw=1.2, alpha=0.9, zorder=2))
    # marca de fase de la leva
    ax.plot([p.Lt, p.Lt + 60 * math.cos(psi)], [p.Ht, p.Ht + 60 * math.sin(psi)],
            "-", color="#1f4e79", lw=1.5, zorder=4)

    # barras
    ax.add_patch(MplPolygon(barra(th, p.Lh, p.b_brazo), closed=True,
                            fc="#f5b041", ec="#7e5109", lw=1.2, zorder=3))
    ax.add_patch(MplPolygon(barra_seguidor(th, p), closed=True,
                            fc="#f8c471", ec="#7e5109", lw=1.2, zorder=3))
    # cara plana del seguidor (linea de contacto)
    u = np.array([math.cos(th + math.pi / 2), math.sin(th + math.pi / 2)])
    ax.plot([0, u[0] * p.Lf], [0, u[1] * p.Lf], "--", color="#7e5109", lw=0.8, zorder=4)

    # mazo
    um = np.array([math.cos(th), math.sin(th)])
    nm = np.array([-um[1], um[0]])
    c = um * p.Lh
    quad = np.array([c + nm * p.d_mazo / 2 - um * p.l_mazo / 2,
                     c + nm * p.d_mazo / 2 + um * p.l_mazo / 2,
                     c - nm * p.d_mazo / 2 + um * p.l_mazo / 2,
                     c - nm * p.d_mazo / 2 - um * p.l_mazo / 2])
    ax.add_patch(MplPolygon(quad, closed=True, fc="#c0392b", ec="#641e16",
                            lw=1.2, zorder=5))

    ax.plot(0, 0, "ko", ms=6, zorder=6)
    ax.plot(p.Lt, p.Ht, "ko", ms=5, zorder=6)
    ax.annotate("pivote", (0, 0), (10, -35), textcoords="offset points", fontsize=8)
    ax.annotate("eje leva", (p.Lt, p.Ht), (10, 8), textcoords="offset points", fontsize=8)

    txt = (f"fase       : {fase}\n"
           f"psi leva   : {math.degrees(psi) % 360:6.1f} deg\n"
           f"theta      : {math.degrees(th):6.1f} deg\n"
           f"altura mazo: {p.Lh*math.sin(th):6.1f} mm")
    ax.text(0.015, 0.985, txt, transform=ax.transAxes, va="top", fontsize=8.5,
            family="monospace",
            bbox=dict(fc="white", ec="0.7", alpha=0.9, boxstyle="round,pad=0.4"))

    ax.set_xlim(-350, 1100)
    ax.set_ylim(-500, 900)
    ax.set_aspect("equal")
    ax.grid(alpha=0.25)
    ax.set_xlabel("x [mm]")
    ax.set_ylabel("y [mm]")
    ax.set_title("Leva-martillo: ascenso guiado + suelta + caida libre")


def animar(p: Params, r: dict, salida: Path):
    fig, ax = plt.subplots(figsize=(8.2, 6.4), dpi=110)
    anim = animation.FuncAnimation(
        fig, lambda i: _escena(ax, p, r, i), frames=len(r["t"]), interval=40)
    try:
        import imageio_ffmpeg
        matplotlib.rcParams["animation.ffmpeg_path"] = imageio_ffmpeg.get_ffmpeg_exe()
        anim.save(str(salida), writer=animation.FFMpegWriter(fps=25, bitrate=2400))
        out = salida
    except Exception:
        out = salida.with_suffix(".gif")
        anim.save(str(out), writer=animation.PillowWriter(fps=20))
    plt.close(fig)
    return out


def curvas(p: Params, r: dict, salida: Path):
    d = r["diag"]
    fig, ax = plt.subplots(2, 3, figsize=(15, 8), dpi=110)

    ax[0, 0].plot(r["t"], np.degrees(r["theta"]), lw=1.8)
    ax[0, 0].axvline(r["t_rise"], color="r", ls="--", lw=1, label="suelta")
    ax[0, 0].set_xlabel("t [s]"); ax[0, 0].set_ylabel("theta [deg]")
    ax[0, 0].set_title("Angulo del balancin"); ax[0, 0].legend(); ax[0, 0].grid(alpha=.3)

    ax[0, 1].plot(r["tf"] * 1000, r["wf"] * p.Lh * 1e-3, lw=1.8, color="#c0392b")
    ax[0, 1].set_xlabel("t desde la suelta [ms]"); ax[0, 1].set_ylabel("v mazo [m/s]")
    ax[0, 1].set_title(f"Caida libre  ->  v_imp = {r['v_imp']:.2f} m/s"); ax[0, 1].grid(alpha=.3)

    ax[0, 2].plot(np.degrees(r["psi_cam"]), np.degrees(r["th_cam"]), lw=1.8,
                  color="#7e5109", label="lo que impone la leva")
    ax[0, 2].plot(np.degrees(r["psi"]), np.degrees(r["theta"]), lw=1.2, ls="--",
                  color="#1f4e79", label="movimiento real")
    ax[0, 2].set_xlabel("psi leva [deg]"); ax[0, 2].set_ylabel("theta [deg]")
    ax[0, 2].set_title("Leva vs balancin"); ax[0, 2].legend(fontsize=8); ax[0, 2].grid(alpha=.3)

    xy = r["xy_leva"]
    ax[1, 0].plot(xy[:, 0], xy[:, 1], lw=1.5, color="#1f4e79")
    ax[1, 0].fill(xy[:, 0], xy[:, 1], color="#7fb3d5", alpha=.5)
    ax[1, 0].plot(0, 0, "k+", ms=10)
    ax[1, 0].set_aspect("equal"); ax[1, 0].grid(alpha=.3)
    ax[1, 0].set_title(f"Perfil de la leva (r_base={d['r_base']:.0f} mm, "
                       f"R={d['radio_max']:.0f} mm)")
    ax[1, 0].set_xlabel("x leva [mm]"); ax[1, 0].set_ylabel("y leva [mm]")

    ang = np.degrees(np.arctan2(xy[:-1, 1], xy[:-1, 0]))
    o = np.argsort(ang)
    ax[1, 1].plot(ang[o], np.hypot(xy[:-1, 0], xy[:-1, 1])[o], lw=1.8)
    ax[1, 1].axhline(d["r_base"], color="r", ls="--", lw=1, label="circulo base")
    ax[1, 1].set_xlabel("angulo polar en la leva [deg]")
    ax[1, 1].set_ylabel("radio del perfil [mm]")
    ax[1, 1].set_title("Radio del perfil"); ax[1, 1].legend(); ax[1, 1].grid(alpha=.3)

    m = ~np.isnan(r["sep_t"])
    ax[1, 2].plot(r["t"][m], r["sep_t"][m], lw=1.8, color="#148f77")
    ax[1, 2].axhline(0, color="r", ls="--", lw=1)
    ax[1, 2].set_xlabel("t [s]"); ax[1, 2].set_ylabel("separacion leva-balancin [mm]")
    ax[1, 2].set_title(f"Interferencia en la caida (min {r['sep_min']:.0f} mm)")
    ax[1, 2].grid(alpha=.3)

    fig.tight_layout()
    fig.savefig(salida)
    plt.close(fig)


# ---------------------------------------------------------------------------
def leer_excel(ruta: Path, p: Params) -> Params:
    """Lee las ENTRADAS literales del xlsx (no las formulas)."""
    import openpyxl
    wb = openpyxl.load_workbook(ruta, data_only=False)
    c = wb["Calculadora"]
    p.theta_min_deg = float(c["B7"].value)
    p.H_max = float(c["B8"].value)
    p.Lh = float(c["B9"].value)
    p.Ht = float(c["B10"].value)
    p.Lt = float(c["B12"].value)
    if "Anchos y masas" in wb.sheetnames:
        a = wb["Anchos y masas"]
        campos = {
            "B7": "b_brazo", "B8": "e_brazo", "B9": "Lf", "B10": "b_seg",
            "B11": "e_seg", "B12": "d_mazo", "B13": "l_mazo", "B14": "e_leva",
            "B15": "d_eje", "B16": "rho_acero", "B17": "rho_leva",
            "B18": "psi_rise_deg", "B19": "holgura", "B20": "n_leva_rpm",
        }
        for celda, attr in campos.items():
            v = a[celda].value
            if isinstance(v, (int, float)):
                setattr(p, attr, float(v))
    p.__post_init__()
    return p


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--excel", type=Path, help="xlsx del que leer las entradas")
    ap.add_argument("--out", type=Path, default=dir_salida(
        "calculos_modelados", "python", "leva_martillo", "salidas"))
    ap.add_argument("--sin-animacion", action="store_true")
    args = ap.parse_args()

    p = Params()
    if args.excel:
        p = leer_excel(args.excel, p)

    r = simular(p)
    args.out.mkdir(parents=True, exist_ok=True)

    print(reporte(p, r))

    with open(args.out / "perfil_leva.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["x_mm", "y_mm"])
        w.writerows(np.round(r["xy_leva"], 4))
    curvas(p, r, args.out / "leva_martillo_curvas.png")
    if not args.sin_animacion:
        v = animar(p, r, args.out / "leva_martillo.mp4")
        print(f"\nanimacion  -> {v}")
    print(f"perfil     -> {args.out / 'perfil_leva.csv'}")
    print(f"curvas     -> {args.out / 'leva_martillo_curvas.png'}")


if __name__ == "__main__":
    main()
