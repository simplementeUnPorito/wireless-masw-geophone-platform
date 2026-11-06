"""Modelo de la cadena GEO completa, con el polo lento y el acople entre etapas.

POR QUE EXISTE ESTE ARCHIVO
`modelo_exacto_firmware.py` simula UNA etapa aislada, con el retardo del FIR como
unica dinamica. Por eso predice convergencia en 209-602 ms cuando la placa tarda
40-318 s: le falta lo unico que domina de verdad, que es el capacitor de acople.

Aca esta lo que a aquel le falta:

  1. El polo lento, con nombre y apellido: C1 = 680 uF contra R4 = 43 k en la
     entrada del pasabanda. tau = 29,2 s calculado del esquematico, 31,3 s
     medido en la placa. 7 % de error, dentro de la tolerancia de un
     electrolitico.

  2. El acople ENTRE etapas. Mover la referencia de una etapa perturba los taps
     de las de abajo. Como C1 bloquea la continua, esa perturbacion es
     TRANSITORIA: decae a cero con tau. Eso es lo que hace que la calibracion
     mida sobre un valor que todavia se mueve.

  3. La ley de control tal como esta en el firmware: deadbeat proporcional
     (Kp=1, Ki=0 hoy), banda muerta por etapa, espera de asentamiento, criterio
     de lock por corridas estables y watchdog por etapa.

LO QUE ESTE MODELO NO SABE, Y HAY QUE MEDIR
La estructura del acople sale del esquematico, no de la placa. En particular
donde inyecta cada referencia respecto de C1. Esta parametrizado en
`ACOPLE_ESTRUCTURA` justamente para que la medicion lo corrija: cuando corra
`medir_planta.py escalon` van a salir las ganancias cruzadas reales y los tau
por par (etapa, tap), y ahi este archivo se recalibra contra el dato.

Mientras tanto sirve para lo que se pidio: acotar el multiplicador de tau y
elegir el Ki minimo viable ANTES de gastar tiempo de banco.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, asdict
from pathlib import Path

SALIDA = Path(__file__).resolve().parent / "resultados_cadena"

# --------------------------------------------------------------------------
# constantes que salen del hardware, no de la simulacion
# --------------------------------------------------------------------------

FS_HZ = 2604.0                  # muestreo del ADC
FIR_NTAPS = 128                 # ganancia DC uno; su vaciado son 128 muestras
IDAC_UV_POR_CODIGO = 1875.0     # escalon real del IDAC medido
IDAC_MAX = 255                  # dominio con signo: -255..+255, 0 = Vref
ADC_SPAN_UV = 5_000_000.0       # +-2,5 V diferencial
ADC_NIVELES = 262_144.0         # 18 bits
CUENTAS_POR_MV = ADC_NIVELES * 1000.0 / ADC_SPAN_UV      # 52,4288

# C1 y R4 del BOM: "band-pass input capacitor" y "band-pass input resistance".
C1_F = 680e-6
R4_OHM = 43e3
TAU_ESQUEMATICO_S = R4_OHM * C1_F        # 29,24 s
TAU_MEDIDO_S = 29.5                      # decaimiento medido el 2026-09-03

# Ganancias fisicas referencia -> tap propio, x1000, medidas con el barrido D2.
# La del PGA escala con la ganancia del PGA (por eso el firmware la multiplica).
GANANCIA_PROPIA_X1000 = {0: 31, 1: 101, 2: 411, 3: 295}

# Bandas muertas del firmware, en cuentas de ADC.
DEADBAND_CUENTAS = {0: 5, 1: 9, 2: 26, 3: 39}
DEADBAND_PGA_POR_GANANCIA = {1: 5, 2: 7, 4: 10, 8: 17}

# Codigos de ganancia que expone el firmware para PGA y PGAout.
GAIN_CODES = (1, 2, 4, 8, 16, 24, 32, 48, 50)

NOMBRES = {0: "GEO_PGA", 1: "GEO_BP", 2: "GEO_ADDER", 3: "GEO_LP"}

# --------------------------------------------------------------------------
# MATRIZ DE ACOPLE MEDIDA EN LA PLACA — 2026-09-04
#
# Esto reemplaza a la estructura inventada que habia debajo (ANTES_DE_C1 y los
# factores acople_dc / acople_transitorio). Sale de escalones de +120 codigos en
# cada IDAC leyendo los cuatro taps 150 s, con ajuste y(t) = y_inf + A e^(-t/tau).
# Crudo: lab/planta/escalon_pga0_out0_20260904_143457.json
# Analisis: docs/hardware_matriz_acople_2026-09-04.txt
#
# LO QUE CORRIGE, y es un cambio de fondo: se creia que C1 bloqueaba la continua
# y que el acople entre etapas era SOLO transitorio. Es falso. La continua SI
# pasa aguas abajo y queda permanente; lo que hace C1 es demorarla.
#
# Se guardan dos matrices porque el ajuste muestra que hay DOS caminos:
#   G_DC     el corrimiento permanente, uV en el tap por codigo de IDAC
#   G_TRANS  la amplitud que se suma en t=0 y decae con tau
# En t=0 el tap cambia (G_DC + G_TRANS)*delta y termina en G_DC*delta. Segun el
# par, eso es un sobrepico (BP->ADDER) o una subida lenta desde casi cero
# (PGA->LP, donde G_TRANS casi cancela a G_DC al principio).
G_DC_MEDIDA = {
    0: {0:     61.2, 1:     -0.4, 2:   -240.3, 3:   1026.0},
    1: {0:     -0.3, 1:     90.1, 2:   -388.3, 3:   1002.3},
    # CORREGIDO 2026-09-05: el -2120,9 salia de un escalon de +120 codigos que
    # metia al LP CONTRA EL RIEL, asi que la exponencial se ajusto sobre una
    # respuesta recortada. Medido en la ventana donde el LP NO satura
    # (codigos -15 y +9): 3823 uV/codigo. Ver docs/MEDICIONES_2026-09-05.md
    2: {0:      2.0, 1:      0.5, 2:    740.9, 3:  -3823.0},
    3: {0:     -1.8, 1:      0.1, 2:      0.5, 3:    524.7},
}
G_TRANS_MEDIDA = {
    0: {0:      0.0, 1:    -64.0, 2:    239.3, 3:  -1062.0},
    1: {0:      0.0, 1:     98.0, 2:   -860.9, 3:      0.0},
    2: {0:      0.0, 1:     -6.4, 2:     21.4, 3:      0.0},
    3: {0:      1.6, 1:      0.0, 2:      0.0, 3:      0.0},
}

# tau medido en los seis pares con senal real: 26,4 a 33,4 s, media 29,5 s.
# Coincide con R4*C1 = 29,2 s del esquematico y con los 31,3 s medidos por otro
# camino. Es UN SOLO polo visto desde distintos lugares, no uno por etapa.
TAU_MATRIZ_S = 29.5

# La cadena resulta TRIANGULAR: aguas abajo no afecta aguas arriba. Eso valida
# el orden de calibracion del firmware (0,1,2,3) y descarta invertirlo.

# Estructura del acople, sacada del esquematico. C1 esta en la ENTRADA del
# pasabanda, o sea entre la salida del PGA y la etapa 1.
#
#   etapa 0 (PGA)   : su referencia entra ANTES de C1
#   etapa 1 (BP)    : su referencia excita C1 (medido: escalon en Vref_BP dio
#                     un decaimiento de 31 s visto en ch3)
#   etapa 2 (ADDER) : despues de C1
#   etapa 3 (LP)    : despues de C1, ultima
#
# Consecuencia: lo que cruza C1 se bloquea en continua y deja solo transitorio;
# lo que ya esta despues de C1 se acopla en continua entre si.
ANTES_DE_C1 = (0, 1)



# --------------------------------------------------------------------------
# RIELES DE LOS TAPS — MEDIDOS el 2026-09-05
#
# Sin esto el modelo es fisicamente imposible y lo demostro solo: al corregir la
# autoridad del PGA empezo a informar errores de 16 V en un sistema alimentado
# con 5 V. Un tap no puede salirse de la excursion de su etapa, y esa excursion
# esta medida.
#
# De donde salen. Barriendo un IDAC hasta el extremo, el tap deja de moverse y
# se queda pegado en un valor: ese valor ES el riel.
#
#   ch0 (PGA)    759,4 .. 1114,4 mV   (EXP1, con PGA x16/x32/x50)
#   ch2 (ADDER)  750,8 .. 1121,6 mV   (barrido de la etapa 2 del 2026-09-05)
#   ch3 (LP)     746,4 .. 1122,3 mV   (el mismo barrido, mirando ch3)
#   ch1 (BP)     sin medir todavia; se le pone el mismo que los otros tres, que
#                coinciden entre si dentro del 1 %. HAY QUE MEDIRLO.
#
# Los tres medidos coinciden: la excursion util es de unos 371-376 mV, centrada
# en ~935 mV y NO en los 1000 mV del objetivo. O sea que la cadena tiene 250 mV
# de margen para abajo y solo 122 mV para arriba: es ASIMETRICA, y eso importa
# porque un offset positivo se choca con el riel al doble de velocidad.
RIEL_BAJO_MV = {0: 759.4, 1: 750.0, 2: 750.8, 3: 746.4}
RIEL_ALTO_MV = {0: 1114.4, 1: 1122.0, 2: 1121.6, 3: 1122.3}
#: Objetivo de todos los taps, en mV absolutos. Los errores del modelo se
#: expresan como desviacion respecto de esto.
OBJETIVO_MV = 1000.0


def _limites_cuentas(tap: int) -> tuple[float, float]:
    """Rieles del tap, en cuentas y referidos al objetivo."""
    return ((RIEL_BAJO_MV[tap] - OBJETIVO_MV) * CUENTAS_POR_MV,
            (RIEL_ALTO_MV[tap] - OBJETIVO_MV) * CUENTAS_POR_MV)


@dataclass
class Etapa:
    idx: int
    ganancia_x1000: int
    deadband_cuentas: int
    #: cuentas de ADC por codigo de IDAC en el tap propio
    def cuentas_por_codigo(self) -> float:
        return (IDAC_UV_POR_CODIGO * self.ganancia_x1000 / 1000.0
                * ADC_NIVELES / ADC_SPAN_UV)


def etapas_para(pga_x: int) -> dict[int, Etapa]:
    """Las cuatro etapas para una ganancia de PGA dada."""
    g0 = int(round(GANANCIA_PROPIA_X1000[0] * pga_x))
    db0 = DEADBAND_PGA_POR_GANANCIA.get(pga_x, DEADBAND_PGA_POR_GANANCIA[8])
    return {
        0: Etapa(0, g0, db0),
        1: Etapa(1, GANANCIA_PROPIA_X1000[1], DEADBAND_CUENTAS[1]),
        2: Etapa(2, GANANCIA_PROPIA_X1000[2], DEADBAND_CUENTAS[2]),
        3: Etapa(3, GANANCIA_PROPIA_X1000[3], DEADBAND_CUENTAS[3]),
    }


# --------------------------------------------------------------------------
# planta
# --------------------------------------------------------------------------

@dataclass
class Planta:
    """Los cuatro taps y el estado del capacitor de acople.

    El estado que importa es `transitorio[j]`: cuanto le falta decaer al tap j
    por perturbaciones que ya se aplicaron. Decae con tau y NO afecta el valor
    de regimen, que es lo que el esquematico dice de C1 (bloquea continua).
    """
    tau_s: float
    etapas: dict[int, Etapa]
    #: offset intrinseco de cada tap, en cuentas, con los IDAC en cero
    offset_cuentas: dict[int, float]
    #: acople en continua entre etapas que estan las dos DESPUES de C1
    acople_dc: float = 0.55
    #: cuanto del escalon aparece como transitorio aguas abajo
    acople_transitorio: float = 1.0
    # MEDIDO: el rms de los ajustes de los escalones dio 18-106 uV segun el tap,
    # o sea ~1-2 cuentas, no las 8 que habia puesto a ojo. Importa mucho: con 8
    # cuentas de ruido la banda muerta del PGA -que son 5- queda tapada y el lazo
    # no puede juntar tres muestras estables ni aunque converja perfecto.
    ruido_cuentas: float = 1.5
    #: Ganancia del PGA de entrada. NO es decorativa: escala la FILA 0 entera de
    #: la matriz de acople. MEDIDO el 2026-09-05 (EXP1): la pendiente de ch0 por
    #: codigo del IDAC de la etapa 0 va 61,97 / 460,5 / 927,5 / 1774 / 2688
    #: uV/codigo para PGA x1 / x8 / x16 / x32 / x50, o sea razones de
    #: 1,0 / 7,4 / 15,0 / 28,6 / 43,4 contra ganancias de 1 / 8 / 16 / 32 / 50.
    #: El IDAC inyecta ANTES de la amplificacion.
    pga_x: int = 1
    #: Desajuste entre la ganancia que el firmware CREE y la que la etapa TIENE.
    #: Es la razon de ser del integrador: con Kp=1 deadbeat y ganancia exacta, el
    #: proporcional solo ya cierra en un paso y Ki no tendria nada que hacer. En
    #: la placa la ganancia se conoce con dos cifras y encima el LP es no lineal
    #: (29 a 75,6 cuentas/codigo medidas), asi que este desajuste es la
    #: condicion normal, no un caso patologico.
    error_ganancia: dict[int, float] = field(
        default_factory=lambda: {k: 1.0 for k in range(4)})

    dac: dict[int, int] = field(default_factory=lambda: {k: 0 for k in range(4)})
    transitorio: dict[int, float] = field(default_factory=lambda: {k: 0.0 for k in range(4)})
    #: efecto acumulado del IDAC propio sobre su tap, con la ganancia REAL
    propio: dict[int, float] = field(default_factory=lambda: {k: 0.0 for k in range(4)})
    _rng_estado: int = 12345

    def _ruido(self) -> float:
        """LCG propio: reproducible y sin depender de la version de numpy."""
        self._rng_estado = (1103515245 * self._rng_estado + 12345) & 0x7FFFFFFF
        u = self._rng_estado / 0x7FFFFFFF
        self._rng_estado = (1103515245 * self._rng_estado + 12345) & 0x7FFFFFFF
        v = self._rng_estado / 0x7FFFFFFF
        # Box-Muller, una sola cola
        return self.ruido_cuentas * math.sqrt(-2.0 * math.log(u + 1e-12)) * math.cos(2 * math.pi * v)

    def aplicar_dac(self, etapa: int, codigo: int) -> None:
        """Mueve el IDAC de una etapa y reparte el efecto segun la estructura."""
        codigo = max(-IDAC_MAX, min(IDAC_MAX, codigo))
        delta = codigo - self.dac[etapa]
        if delta == 0:
            return
        self.dac[etapa] = codigo
        # La ganancia REAL de la etapa, que no es la que el control supone.
        # Ganancia propia MEDIDA. error_ganancia sigue existiendo para simular
        # cuanto se equivoca el firmware respecto de esto.
        # ESCALA DE LA FILA 0. Corregido el 2026-09-05 con EXP1, y el error que
        # tenia antes era grave: usaba 61,2 uV/codigo a CUALQUIER ganancia, o
        # sea le daba al PGA solo +-15,6 mV de autoridad siempre. Con eso el
        # modelo predecia que la cadena se va al riel de x16 para arriba, que es
        # una conclusion FALSA y habria hecho descartar el x50 que se quiere.
        #
        # Lo medido: la pendiente escala con la ganancia, o sea que el IDAC
        # inyecta antes de amplificar. Escala la fila ENTERA -no solo la
        # diagonal- porque lo que se amplifica es la salida del PGA, y aguas
        # abajo se ve todo amplificado.
        escala = self.pga_x if etapa == 0 else 1
        propio_uv_por_cod = G_DC_MEDIDA[etapa][etapa] * escala
        paso_cuentas = (delta * propio_uv_por_cod * ADC_NIVELES / ADC_SPAN_UV)
        self.propio[etapa] += paso_cuentas
        self.transitorio[etapa] += (delta * G_TRANS_MEDIDA[etapa][etapa] * escala
                                    * ADC_NIVELES / ADC_SPAN_UV)

        # Acople MEDIDO, no inventado. Se reparte en dos partes porque el ajuste
        # de los escalones muestra dos caminos: uno permanente y uno que decae.
        for j in range(4):
            if j == etapa:
                continue
            gdc = G_DC_MEDIDA[etapa][j] * escala * ADC_NIVELES / ADC_SPAN_UV
            gtr = G_TRANS_MEDIDA[etapa][j] * escala * ADC_NIVELES / ADC_SPAN_UV
            self.offset_cuentas[j] += delta * gdc      # queda para siempre
            self.transitorio[j] += delta * gtr         # decae con tau

    def avanzar(self, dt_s: float) -> None:
        k = math.exp(-dt_s / self.tau_s)
        for j in range(4):
            self.transitorio[j] *= k

    def leer(self, tap: int) -> float:
        """Lo que mide el ADC en ese tap: regimen + transitorio + ruido, RECORTADO.

        El recorte no es un detalle: es el mecanismo por el que el lazo se
        cuelga. Contra el riel la pendiente es cero, asi que el control empuja y
        no pasa nada, la integral se enrolla y termina en el extremo del DAC.
        Un modelo sin rieles no puede reproducir el modo de falla que mas
        preocupa.
        """
        v = (self.offset_cuentas[tap] + self.propio[tap]
             + self.transitorio[tap] + self._ruido())
        lo, hi = _limites_cuentas(tap)
        return max(lo, min(hi, v))

    def error_asentado(self, tap: int) -> float:
        """Lo que quedaria si esperaramos infinito: sin transitorio ni ruido."""
        v = self.offset_cuentas[tap] + self.propio[tap]
        lo, hi = _limites_cuentas(tap)
        return max(lo, min(hi, v))


# --------------------------------------------------------------------------
# ley de control, tal como esta en el firmware
# --------------------------------------------------------------------------

@dataclass
class Sintonia:
    kp_num: int = 1
    kp_div: int = 1
    ki_num: int = 0
    ki_div: int = 1
    #: multiplicador de tau que se espera ANTES de medir cada etapa
    mult_tau: float = 0.0
    #: espera del FIR, en muestras (vaciado del filtro, no de la planta)
    settle_fir: int = FIR_NTAPS
    lock_n: int = 3
    timeout_s: float = 17.3
    integral_limite: float = 8_000_000.0


@dataclass
class Resultado:
    ok_por_etapa: dict[int, bool]
    error_final_mv: dict[int, float]
    error_asentado_mv: dict[int, float]
    tiempo_s: float
    iteraciones: dict[int, int]
    #: traza para graficar: (t, etapa, tap, cuentas, dac)
    traza: list[tuple]
    #: [(etapa, "riel"|"timeout")] de las etapas que no cerraron
    motivo_abort: list[tuple] = field(default_factory=list)


def calibrar(planta: Planta, sint: Sintonia, con_traza: bool = True) -> Resultado:
    """Corre la calibracion de las cuatro etapas en orden, como el firmware."""
    t = 0.0
    ok: dict[int, bool] = {}
    iters: dict[int, int] = {}
    traza: list[tuple] = []
    motivo_abort: list[tuple] = []
    dt_iter = sint.settle_fir / FS_HZ          # una iteracion del lazo

    for etapa in range(4):
        # Espera de planta ANTES de empezar la etapa: es la palanca que se
        # quiere dimensionar. mult_tau = 0 reproduce el firmware de hoy.
        if sint.mult_tau > 0.0:
            espera = sint.mult_tau * planta.tau_s
            planta.avanzar(espera)
            t += espera

        integral = 0.0
        estables = 0
        it = 0
        t_etapa = 0.0
        db = planta.etapas[etapa].deadband_cuentas
        gan = planta.etapas[etapa].cuentas_por_codigo()

        while t_etapa < sint.timeout_s:
            planta.avanzar(dt_iter)
            t += dt_iter
            t_etapa += dt_iter
            it += 1

            medido = planta.leer(etapa)
            error = -medido                      # objetivo 0 en el tap
            if con_traza:
                traza.append((round(t, 4), etapa, etapa, round(medido, 1),
                              planta.dac[etapa]))

            if abs(error) <= db:
                estables += 1
                if estables >= sint.lock_n:
                    break
                continue
            estables = 0

            integral += error
            integral = max(-sint.integral_limite,
                           min(sint.integral_limite, integral))
            # Ley del firmware: el error viene en cuentas y se divide por la
            # ganancia de etapa para pasarlo a codigos de IDAC.
            paso_p = (sint.kp_num / sint.kp_div) * error / gan
            paso_i = ((sint.ki_num / sint.ki_div) * integral / gan
                      if sint.ki_num else 0.0)
            objetivo = planta.dac[etapa] + int(round(paso_p + paso_i))
            planta.aplicar_dac(etapa, objetivo)

        ok[etapa] = estables >= sint.lock_n
        iters[etapa] = it
        if not ok[etapa]:
            # Distinguir las dos causas: quedarse sin autoridad (el DAC pego
            # contra el riel) es un problema de hardware; agotar el tiempo es
            # un problema de sintonia. No son lo mismo y no se arreglan igual.
            motivo_abort.append(
                (etapa, "riel" if abs(planta.dac[etapa]) >= IDAC_MAX else "timeout"))
        # El firmware corta la cadena: si una etapa aborta, la siguiente no corre.
        if not ok[etapa]:
            for resto in range(etapa + 1, 4):
                ok[resto] = False
                iters[resto] = 0
            break

    err_final = {j: planta.leer(j) / CUENTAS_POR_MV for j in range(4)}
    err_asent = {j: planta.error_asentado(j) / CUENTAS_POR_MV for j in range(4)}
    r = Resultado(ok, err_final, err_asent, t, iters, traza)
    r.motivo_abort = motivo_abort
    return r


def precompensar(planta: "Planta", etapa: int, delta_codigos: int) -> None:
    """Corrige de una las etapas de abajo por el acople MEDIDO.

    La idea que habilita tener la matriz. Cuando la etapa k se mueve `delta`
    codigos, se sabe -no se estima- cuanto va a correr cada tap j>k:
    G_DC[k][j]*delta. Como tambien se sabe cuanto mueve la etapa j su propio tap
    (G_DC[j][j]), se puede aplicar YA la correccion que lo cancela:

        delta_j = -G_DC[k][j] * delta_k / G_DC[j][j]

    Ataca la causa real de los abortos por riel, que ni esperar ni sintonizar
    arreglan: hoy el ADDER moviendose 120 codigos corre la salida del LP 254 mV,
    contra una autoridad total del LP de 134 mV, asi que lo saca de rango antes
    de que el LP llegue a intentar nada. Precompensando, el LP nunca se entera.

    Es feed-forward puro: no reemplaza al lazo, le evita el trabajo grueso.
    """
    for j in range(etapa + 1, 4):
        gj = G_DC_MEDIDA[j][j]
        if gj == 0.0:
            continue
        corr = -G_DC_MEDIDA[etapa][j] * delta_codigos / gj
        planta.aplicar_dac(j, planta.dac[j] + int(round(corr)))


def calibrar_precomp(planta: "Planta", sint: "Sintonia") -> "Resultado":
    """Como calibrar(), pero precompensando aguas abajo al cerrar cada etapa."""
    t = 0.0
    ok, iters, traza, motivo = {}, {}, [], []
    dt_iter = sint.settle_fir / FS_HZ
    for etapa in range(4):
        if sint.mult_tau > 0.0:
            planta.avanzar(sint.mult_tau * planta.tau_s)
            t += sint.mult_tau * planta.tau_s
        dac_antes = planta.dac[etapa]
        integral, estables, it, t_etapa = 0.0, 0, 0, 0.0
        db = planta.etapas[etapa].deadband_cuentas
        # La MISMA fuente de ganancia que calibrar(), o sea la que cree el
        # firmware, para que la comparacion aisle el efecto de precompensar y no
        # mezcle dos cambios. Ojo que la del BP esta 2x mal y eso, sin querer,
        # AMORTIGUA el lazo: con la ganancia exacta el deadbeat sobre una senal
        # que todavia deriva oscila y el integrador se enrolla hasta el riel.
        gan = planta.etapas[etapa].cuentas_por_codigo()
        while t_etapa < sint.timeout_s:
            planta.avanzar(dt_iter); t += dt_iter; t_etapa += dt_iter; it += 1
            error = -planta.leer(etapa)
            if abs(error) <= db:
                estables += 1
                if estables >= sint.lock_n:
                    break
                continue
            estables = 0
            integral = max(-sint.integral_limite,
                           min(sint.integral_limite, integral + error))
            paso = ((sint.kp_num / sint.kp_div) * error / gan
                    + ((sint.ki_num / sint.ki_div) * integral / gan
                       if sint.ki_num else 0.0))
            planta.aplicar_dac(etapa, planta.dac[etapa] + int(round(paso)))
        ok[etapa] = estables >= sint.lock_n
        iters[etapa] = it
        if not ok[etapa]:
            motivo.append((etapa, "riel" if abs(planta.dac[etapa]) >= IDAC_MAX else "timeout"))
            for resto in range(etapa + 1, 4):
                ok[resto] = False; iters[resto] = 0
            break
        # Lo unico nuevo: cancelar de una lo que esta etapa le hizo a las de abajo.
        precompensar(planta, etapa, planta.dac[etapa] - dac_antes)
    r = Resultado(ok, {j: planta.leer(j)/CUENTAS_POR_MV for j in range(4)},
                  {j: planta.error_asentado(j)/CUENTAS_POR_MV for j in range(4)},
                  t, iters, traza)
    r.motivo_abort = motivo
    return r


def calibrar_grueso_fino(planta: Planta, sint: Sintonia,
                         espera_global_tau: float,
                         vueltas: int = 1) -> Resultado:
    """Pasada gruesa -> UNA espera para toda la cadena -> pasada fina.

    La alternativa a esperar 5 tau en cada etapa. El argumento es cuantitativo:
    el transitorio que una etapa induce aguas abajo escala con el escalon que
    aplico. Despues de la pasada gruesa las cuatro etapas ya estan cerca, asi
    que las correcciones de la pasada fina son chicas, inducen transitorios
    chicos, y no hace falta volver a esperar. Se paga una espera larga en vez
    de cuatro.

    POR QUE ITERA Y NO ES UNA SOLA PASADA FINA
    La primera version hacia gruesa -> espera -> fina y punto, y daba una
    tendencia INVERTIDA: cuanto mas se esperaba, peor terminaba (3,55 mV a 1 tau
    contra 9,7 mV a 5 tau). No era un error de programa, era el esquema.

    Con una espera mas larga el transitorio que dejo la pasada gruesa decae mas,
    asi que el error VERDADERO que queda al descubierto es MAYOR -la gruesa
    habia "corregido" contra valores transitorios-. Entonces la pasada fina
    tiene mas que corregir, aplica escalones mas grandes, induce transitorios
    mas grandes aguas abajo, y termina peor. La pasada fina sufre exactamente el
    mismo problema que queriamos evitar.

    La salida no es esperar mas sino REPETIR: cada vuelta de espera+fina corrige
    un error mas chico que la anterior, asi que induce un transitorio mas chico,
    y el residuo baja de forma geometrica. Se paga una espera por vuelta en vez
    de una por etapa, que sigue siendo cuatro veces menos.
    """
    rapido = Sintonia(kp_num=sint.kp_num, kp_div=sint.kp_div,
                      ki_num=0, ki_div=1, mult_tau=0.0,
                      settle_fir=sint.settle_fir, lock_n=sint.lock_n,
                      timeout_s=sint.timeout_s)
    r = calibrar(planta, rapido, con_traza=True)
    traza, t_total = list(r.traza), r.tiempo_s

    fino = Sintonia(kp_num=sint.kp_num, kp_div=sint.kp_div,
                    ki_num=sint.ki_num, ki_div=sint.ki_div, mult_tau=0.0,
                    settle_fir=sint.settle_fir, lock_n=sint.lock_n,
                    timeout_s=sint.timeout_s)
    for _ in range(max(1, vueltas)):
        planta.avanzar(espera_global_tau * planta.tau_s)
        t_total += espera_global_tau * planta.tau_s
        r = calibrar(planta, fino, con_traza=True)
        traza += [(t + t_total, e, c, v, d) for (t, e, c, v, d) in r.traza]
        t_total += r.tiempo_s

    return Resultado(r.ok_por_etapa, r.error_final_mv, r.error_asentado_mv,
                     t_total, r.iteraciones, traza)


# --------------------------------------------------------------------------
# barridos que contestan las preguntas del autor
# --------------------------------------------------------------------------

def planta_nueva(pga_x: int, pgaout_x: int, offset_mv: dict[int, float],
                 tau_s: float = TAU_MEDIDO_S, semilla: int = 12345,
                 desajuste: float = 0.0) -> Planta:
    """`desajuste` = cuanto se equivoca el firmware sobre la ganancia de etapa.

    0,0 = ganancia perfectamente conocida (irreal). 0,25 = hasta 25 % de error,
    que es del orden de lo que implica la no linealidad medida del LP.
    """
    et = etapas_para(pga_x)
    # CORREGIDO EL 2026-09-05 CON MEDICION. Antes esto solo amplificaba por
    # PGAout de la etapa 2 para abajo, y NO amplificaba por la ganancia del PGA
    # de entrada. Eso hacia que el modelo dijera que la ganancia alta es
    # inofensiva, cuando en la placa es el caso dominante:
    #
    #   el PGA tiene ~0,90 mV de offset REFERIDO A LA ENTRADA (medido: 0,76 /
    #   0,86 / 0,99 mV a x8 / x32 / x50), y eso se multiplica por la ganancia
    #   ANTES de que ninguna etapa pueda tocarlo. A x50 son 45 mV en ch0 contra
    #   una autoridad propia del PGA de +-15,6 mV: no se puede autocorregir.
    #
    # Se separan las dos contribuciones porque se comportan distinto:
    #   - la de ENTRADA, que escala con pga_x y sigue viaje aguas abajo;
    #   - la INTRINSECA de cada etapa, que no escala con las ganancias de arriba.
    #
    # OJO CON EL DOBLE CONTEO, que es facil y lo hice: `offset_mv` viene medido a
    # PGA 1x, o sea que YA CONTIENE la parte de entrada multiplicada por 1. Por
    # eso lo que se agrega es el EXCESO respecto de 1x, (pga_x - 1), y no pga_x.
    # Asi el modelo reproduce exactamente la medida de 1x en vez de duplicarla.
    off = {}
    exceso_entrada = OFFSET_ENTRADA_PGA_MV * (pga_x - 1) * CUENTAS_POR_MV
    for j in range(4):
        base = offset_mv.get(j, 0.0) * CUENTAS_POR_MV + exceso_entrada
        if j >= 2:
            base *= pgaout_x / GAIN_CODES[0]
        off[j] = base
    p = Planta(tau_s=tau_s, etapas=et, offset_cuentas=off, pga_x=pga_x)
    p._rng_estado = semilla
    if desajuste > 0.0:
        # Determinista a partir de la semilla: cada etapa se lleva un factor
        # distinto dentro de +-desajuste, para que la corrida sea repetible.
        for k in range(4):
            h = ((semilla * 2654435761 + k * 40503) & 0xFFFF) / 65535.0
            p.error_ganancia[k] = 1.0 + desajuste * (2.0 * h - 1.0)
    return p


# MEDIDO el 2026-09-04 con los cuatro IDAC en codigo 0 (o sea sin correccion),
# PGA 1x y PGAout 1x: los taps quedan en 1001,0 / 1001,1 / 1001,1 / 1001,5 mV
# contra un objetivo de 1000 mV. O sea que la cadena esta naturalmente centrada
# a ~1 mV y la calibracion casi no tiene que hacer nada EN ESA COMBINACION.
#
# Los valores que habia antes -12 / -35 / 60 / -95 mV- eran inventados y ademas
# IMPOSIBLES: la autoridad medida del BP es de solo +-23,0 mV, asi que un offset
# de -35 mV no se puede corregir ni con el lazo perfecto. Eso hacia que el modelo
# abortara siempre por razones que no existen en la placa.
#
# OJO: esto vale para PGA 1x / PGAout 1x. A ganancia alta el offset de entrada se
# amplifica y esto deja de ser cierto; es exactamente lo que mide .
OFFSET_TIPICO_MV = {0: 1.0, 1: 1.1, 2: 1.1, 3: 1.5}

# Autoridad medida de cada etapa, +-mV sobre su propio tap (ganancia x 255):
#   PGA 15,6   BP 23,0   ADDER 188,9   LP 133,8
AUTORIDAD_MV = {0: 15.6, 1: 23.0, 2: 188.9, 3: 133.8}

# Desajuste de ganancia por defecto. NO ESTA MEDIDO: es el orden que implica
# la no linealidad ya medida del LP (29 a 75,6 cuentas/codigo). Cuando corra
# `medir_planta.py curva` sale el valor real y hay que reemplazarlo.
DESAJUSTE = 0.25


def barrer_mult_tau(multiplicadores=range(0, 11), repeticiones: int = 40) -> list[dict]:
    """La pregunta del autor: cuanto gana ir de 1 tau a 3 tau, y de ahi a 10."""
    filas = []
    for m in multiplicadores:
        peores, tiempos, exitos, motivos = [], [], 0, []
        for r in range(repeticiones):
            p = planta_nueva(1, 1, OFFSET_TIPICO_MV, semilla=1000 + r, desajuste=DESAJUSTE)
            res = calibrar(p, Sintonia(mult_tau=float(m)), con_traza=False)
            # Lo que importa NO es el error al terminar sino el asentado.
            tiempos.append(res.tiempo_s)
            if all(res.ok_por_etapa.values()):
                exitos += 1
                peores.append(max(abs(v) for v in res.error_asentado_mv.values()))
            else:
                motivos.extend(m for _, m in res.motivo_abort)
        peores.sort()
        if not peores:
            peores = [float('nan')]
        filas.append({
            "mult_tau": m,
            "espera_por_etapa_s": round(m * TAU_MEDIDO_S, 1),
            "error_asentado_mediana_mv": round(peores[len(peores) // 2], 3),
            "error_asentado_p95_mv": round(peores[int(0.95 * (len(peores) - 1))], 3),
            "tiempo_mediana_s": round(sorted(tiempos)[len(tiempos) // 2], 1),
            "exito_pct": round(100.0 * exitos / repeticiones, 1),
            "abort_riel": motivos.count("riel"),
            "abort_timeout": motivos.count("timeout"),
        })
    return filas


def barrer_ki(mult_tau: float, kis=((0, 1), (1, 32), (1, 16), (1, 8), (1, 4),
                                    (1, 2), (1, 1), (2, 1)),
              repeticiones: int = 40) -> list[dict]:
    """El Ki minimo viable: que corrija el remanente sin oscilar."""
    filas = []
    for num, div in kis:
        peores, osc, exitos = [], [], 0
        for r in range(repeticiones):
            p = planta_nueva(1, 1, OFFSET_TIPICO_MV, semilla=2000 + r, desajuste=DESAJUSTE)
            s = Sintonia(ki_num=num, ki_div=div, mult_tau=mult_tau)
            res = calibrar(p, s, con_traza=True)
            peores.append(max(abs(v) for v in res.error_asentado_mv.values()))
            exitos += 1 if all(res.ok_por_etapa.values()) else 0
            # Oscilacion: cuantas veces el DAC de una etapa cambia de sentido.
            cambios = 0
            for et in range(4):
                serie = [d for (_, e, _, _, d) in res.traza if e == et]
                for a, b, c in zip(serie, serie[1:], serie[2:]):
                    if (b - a) * (c - b) < 0:
                        cambios += 1
            osc.append(cambios)
        peores.sort(); osc.sort()
        filas.append({
            "ki": f"{num}/{div}",
            "error_asentado_mediana_mv": round(peores[len(peores) // 2], 3),
            "error_asentado_p95_mv": round(peores[int(0.95 * (len(peores) - 1))], 3),
            "inversiones_mediana": osc[len(osc) // 2],
            "exito_pct": round(100.0 * exitos / repeticiones, 1),
        })
    return filas


def barrer_ganancias(mult_tau: float, ki=(1, 16), repeticiones: int = 12) -> list[dict]:
    """Sin importar la ganancia de los DOS PGA, la cadena se tiene que calibrar.

    Se recorren las 81 combinaciones y se ordena el informe por dificultad, que
    es lo pedido: primero las peores.
    """
    filas = []
    for pga in GAIN_CODES:
        for pgaout in GAIN_CODES:
            peores, exitos = [], 0
            for r in range(repeticiones):
                p = planta_nueva(pga, pgaout, OFFSET_TIPICO_MV, semilla=3000 + r, desajuste=DESAJUSTE)
                s = Sintonia(ki_num=ki[0], ki_div=ki[1], mult_tau=mult_tau)
                res = calibrar(p, s, con_traza=False)
                peores.append(max(abs(v) for v in res.error_asentado_mv.values()))
                exitos += 1 if all(res.ok_por_etapa.values()) else 0
            peores.sort()
            filas.append({
                "pga_x": pga, "pgaout_x": pgaout,
                "error_asentado_p95_mv": round(peores[int(0.95 * (len(peores) - 1))], 2),
                "exito_pct": round(100.0 * exitos / repeticiones, 1),
            })
    filas.sort(key=lambda f: (-f["error_asentado_p95_mv"], f["exito_pct"]))
    return filas


def main() -> int:
    SALIDA.mkdir(parents=True, exist_ok=True)
    print(f"tau esquematico R4*C1 = {TAU_ESQUEMATICO_S:.2f} s   "
          f"medido = {TAU_MEDIDO_S:.1f} s   "
          f"({100*abs(TAU_ESQUEMATICO_S-TAU_MEDIDO_S)/TAU_MEDIDO_S:.1f} % de diferencia)\n")

    print("=== multiplicador de tau ===")
    mt = barrer_mult_tau()
    print(f"{'x tau':>6} {'espera/etapa':>13} {'err mediana':>12} {'err p95':>9} "
          f"{'t total':>9} {'exito':>7}")
    for f in mt:
        print(f"{f['mult_tau']:>6} {f['espera_por_etapa_s']:>11.1f} s "
              f"{f['error_asentado_mediana_mv']:>10.3f} mV "
              f"{f['error_asentado_p95_mv']:>7.3f} mV "
              f"{f['tiempo_mediana_s']:>7.1f} s {f['exito_pct']:>6.1f}%")

    mejor = min(mt, key=lambda f: (f["error_asentado_p95_mv"] > 20.0,
                                   f["tiempo_mediana_s"]))
    print(f"\n  mejor compromiso bajo el objetivo de 20 mV: x{mejor['mult_tau']} tau")

    print("\n=== Ki (con el multiplicador elegido) ===")
    ki = barrer_ki(float(mejor["mult_tau"]))
    print(f"{'Ki':>7} {'err mediana':>12} {'err p95':>9} {'inversiones':>12} {'exito':>7}")
    for f in ki:
        print(f"{f['ki']:>7} {f['error_asentado_mediana_mv']:>10.3f} mV "
              f"{f['error_asentado_p95_mv']:>7.3f} mV "
              f"{f['inversiones_mediana']:>11} {f['exito_pct']:>6.1f}%")

    print("\n=== ganancias mas dificiles (peores 12 de 81) ===")
    gan = barrer_ganancias(float(mejor["mult_tau"]))
    print(f"{'PGA':>5} {'PGAout':>7} {'err p95':>10} {'exito':>7}")
    for f in gan[:12]:
        print(f"{f['pga_x']:>5} {f['pgaout_x']:>7} "
              f"{f['error_asentado_p95_mv']:>8.2f} mV {f['exito_pct']:>6.1f}%")

    payload = {"tau_esquematico_s": TAU_ESQUEMATICO_S, "tau_medido_s": TAU_MEDIDO_S,
               "mult_tau": mt, "ki": ki, "ganancias": gan}
    (SALIDA / "barridos.json").write_text(
        json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"\ncrudo -> {SALIDA / 'barridos.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


# --------------------------------------------------------------------------
# OPTIMIZACION CONJUNTA PONDERADA — la idea del autor del 2026-09-05
#
# El planteo, con sus palabras: "no solo buscas reducir el valor del offset de
# una etapa sino que buscas reducir al minimo todas, dando mas peso a las que
# tengan mas ganancia acumulada porque son las que mas probablemente saturen.
# La idea final es eso, evitar que saturen [...] lo ideal es que LP este chico y
# las otras al minimo para que no se pierda senal".
#
# POR QUE ESTO PUEDE GANARLE AL LAZO ETAPA-POR-ETAPA. El lazo actual lleva cada
# tap a cero de a uno y en orden. Eso es optimo solo si las etapas fueran
# independientes, y NO lo son: la matriz medida dice que mover el ADDER corre la
# salida del LP 4,04 veces mas que la referencia del propio LP. Entonces llevar
# el ADDER exactamente a cero puede ser la peor decision posible para el LP, que
# es justo el tap que importa. Aceptar unos milivoltios en el ADDER para que al
# LP le sobre autoridad es un intercambio que el lazo secuencial NO PUEDE HACER
# porque cuando cierra el ADDER todavia no sabe que le va a pasar al LP.
#
# El problema es chico y tiene solucion exacta: cuatro variables enteras acotadas
# y una forma cuadratica. Se resuelve con descenso por coordenadas, que en cuatro
# variables converge en unas pocas pasadas y se implementa en el PSoC con enteros
# de 64 bits sin division rara ni matrices.
# --------------------------------------------------------------------------

#: Offset del PGA de entrada REFERIDO A LA ENTRADA, en mV por unidad de
#: ganancia. SIGNO NEGATIVO: sube la ganancia y el tap BAJA.
#:
#: MEDIDO el 2026-09-05 con el geofono conectado -o sea con la entrada cerrada
#: en continua por la bobina, que es la condicion de campo- barriendo la
#: ganancia del PGA y mirando ch0:
#:
#:     ganancia   ch0 medido
#:        x1      1000,690 mV
#:        x8       994,625 mV
#:        x32      973,243 mV
#:        x50      951,156 mV
#:
#: Ajuste por minimos cuadrados: V(g) = 1002,611 - 0,997*g  [mV]. O sea
#: -1,00 mV por unidad de ganancia referido a la entrada, y 2,6 mV
#: independientes de la ganancia.
#:
#: PROVISORIO CON CUATRO PUNTOS. Los residuos llegan a 2,5 mV, o sea que el
#: offset NO es puramente referido a la entrada: hay tambien una componente
#: referida a la salida. Falta el barrido de los nueve codigos para separarlas.
#: Ver docs/MEDICIONES_2026-09-05.md seccion 4.
OFFSET_ENTRADA_PGA_MV = -1.00


def pesos_por_ganancia_acumulada(pga_x: int, pgaout_x: int) -> dict[int, float]:
    """Peso de cada tap en el costo: el cuadrado de su ganancia acumulada.

    La justificacion fisica es de presupuesto de excursion, no de estetica. El
    tap j ve la senal amplificada por su ganancia acumulada A_j; lo que decide
    si satura es (offset_j + excursion_de_senal_j) contra el riel. Entonces el
    presupuesto de offset que le toca a cada tap tiene que ser INVERSAMENTE
    proporcional a A_j, y penalizar el error con A_j^2 es exactamente eso en
    minimos cuadrados.

    PROVISORIO: A_j sale hoy de la estructura del modelo (el PGA de entrada
    multiplica desde el tap 0, el PGAout desde el tap 2). Los valores REALES se
    miden como el cociente de RMS entre taps con el geofono entregando ruido de
    banda ancha -misma excitacion en todos los taps- y hay que reemplazarlos
    cuando esa medida este. No se inventan ganancias de etapa que no se midieron.
    """
    acumulada = {0: float(pga_x), 1: float(pga_x),
                 2: float(pga_x * pgaout_x), 3: float(pga_x * pgaout_x)}
    return {j: acumulada[j] ** 2 for j in range(4)}


def optimo_conjunto(offset_cuentas: dict[int, float],
                    pesos: dict[int, float],
                    limite: dict[int, int] | None = None,
                    pasadas: int = 40,
                    lam: float = 1.0 / 256.0) -> dict[int, int]:
    """Los cuatro codigos de IDAC que minimizan el costo ponderado.

    Minimiza   J(d) = suma_j  w_j * ( off_j + suma_k G[k][j]*d_k )^2
    sujeto a   |d_k| <= limite_k

    por descenso ciclico por coordenadas: para cada k se resuelve exactamente el
    minimo en esa coordenada dejando las otras fijas, y se proyecta al cajon. Con
    una forma cuadratica convexa y cuatro variables eso converge en pocas
    pasadas, y cada paso es una division sola.

    Se trabaja con G_DC, la matriz de REGIMEN PERMANENTE, porque lo que se quiere
    acotar es donde termina la cadena, no por donde pasa. El transitorio lo cubre
    la espera de planta.
    """
    if limite is None:
        limite = {k: IDAC_MAX for k in range(4)}
    d = {k: 0.0 for k in range(4)}

    # Curvatura de cada coordenada, y lambda como fraccion de la mayor. Va
    # SUMADA, no multiplicando: multiplicar la curvatura por (1+lam) encoge todo
    # por igual y deja la direccion plana igual de plana. Ver el bloque de
    # regularizacion en calibration_conjunta.h del firmware, que hace lo mismo.
    den_fijo = {}
    for k in range(4):
        den_fijo[k] = sum(
            pesos[j] * (G_DC_MEDIDA[k][j] * ADC_NIVELES / ADC_SPAN_UV) ** 2
            for j in range(4))
    lam_abs = max(den_fijo.values()) * lam

    for _ in range(pasadas):
        movio = False
        for k in range(4):
            num = 0.0   # suma_j w_j * r_j^(sin k) * G[k][j]
            for j in range(4):
                g_kj = G_DC_MEDIDA[k][j] * ADC_NIVELES / ADC_SPAN_UV
                if g_kj == 0.0:
                    continue
                # residuo con la coordenada k puesta en cero
                r_sin_k = offset_cuentas[j]
                for m in range(4):
                    if m == k:
                        continue
                    r_sin_k += d[m] * G_DC_MEDIDA[m][j] * ADC_NIVELES / ADC_SPAN_UV
                num += pesos[j] * r_sin_k * g_kj
            den = den_fijo[k] + lam_abs
            if den == 0.0:
                continue
            nuevo = -num / den
            nuevo = max(-limite[k], min(limite[k], nuevo))
            if abs(nuevo - d[k]) > 1e-9:
                movio = True
            d[k] = nuevo
        if not movio:
            break
    return {k: int(round(v)) for k, v in d.items()}


def costo_ponderado(planta: "Planta", pesos: dict[int, float]) -> float:
    """Raiz del costo ponderado, en mV equivalentes. Para comparar estrategias."""
    total = 0.0
    peso_total = 0.0
    for j in range(4):
        e = planta.error_asentado(j) / CUENTAS_POR_MV
        total += pesos[j] * e * e
        peso_total += pesos[j]
    return math.sqrt(total / peso_total) if peso_total else 0.0


def calibrar_conjunta(planta: "Planta", sint: "Sintonia",
                      pesos: dict[int, float],
                      iteraciones: int = 3,
                      limite: dict[int, int] | None = None,
                      esperas: list[float] | None = None) -> "Resultado":
    """Calibracion por optimizacion conjunta, con realimentacion.

    A diferencia del lazo etapa-por-etapa, esto NO cierra una etapa por vez:

        1. pone los cuatro IDAC en cero y espera a la planta UNA vez;
        2. lee los cuatro taps, que es el vector de offsets;
        3. resuelve el optimo ponderado de las cuatro coordenadas de una;
        4. aplica los cuatro codigos juntos;
        5. vuelve a esperar y repite unas pocas veces, porque la matriz se
           conoce con dos cifras y el LP encima no es lineal.

    LA VENTAJA QUE MAS IMPORTA NO ES LA PRECISION, ES EL TIEMPO. El lazo
    secuencial paga una espera de planta POR ETAPA: con 2 tau son cuatro esperas,
    236 s. Este paga una por iteracion, asi que con dos iteraciones son 118 s y
    con tres 177 s. El autor pidio "el mejor tiempo posible" dentro del techo de
    2 tau y 20 mV, y aca es donde esta el tiempo.

    LA SEGUNDA VENTAJA es que puede sacrificar un tap barato para salvar uno
    caro, que es literalmente lo que el lazo secuencial no puede hacer.
    """
    t = 0.0
    traza: list[tuple] = []
    dt_fir = sint.settle_fir / FS_HZ

    # ESPERA DECRECIENTE. La primera iteracion arranca con los DAC en cero y por
    # lo tanto con el offset entero encima, asi que necesita la espera completa.
    # De ahi en mas las correcciones son CHICAS, y la amplitud del transitorio es
    # proporcional al salto del DAC: pedirle 2 tau a un salto de tres codigos es
    # tirar minutos. `esperas` permite dar 2 tau a la primera y una fraccion a
    # las siguientes, que es donde esta el tiempo que El autor pidio recuperar.
    if esperas is None:
        esperas = [sint.mult_tau] * (iteraciones + 1)
    mults = list(esperas) + [esperas[-1]] * (iteraciones + 1 - len(esperas))

    for k in range(4):
        planta.aplicar_dac(k, 0)

    for it in range(iteraciones):
        espera = mults[it] * planta.tau_s if mults[it] > 0.0 else 0.0
        if espera > 0.0:
            planta.avanzar(espera)
            t += espera
        # Leer los cuatro taps. Cada cambio de AMux exige vaciar el FIR, y eso
        # son 128 muestras: no es despreciable pero es 49 ms, nada al lado de la
        # espera de planta.
        medido = {}
        for j in range(4):
            planta.avanzar(dt_fir)
            t += dt_fir
            medido[j] = planta.leer(j)
            traza.append((t, -1, j, medido[j], planta.dac[j]))

        # El optimo se calcula sobre el offset EQUIVALENTE con los DAC en cero,
        # o sea hay que descontar lo que los DAC ya estan aportando. Asi la
        # solucion es absoluta y no incremental, y no se acumula deriva entre
        # iteraciones.
        off_equiv = {}
        for j in range(4):
            aporte = sum(planta.dac[k] * G_DC_MEDIDA[k][j] * ADC_NIVELES / ADC_SPAN_UV
                         for k in range(4))
            off_equiv[j] = medido[j] - aporte

        d = optimo_conjunto(off_equiv, pesos, limite)
        for k in range(4):
            planta.aplicar_dac(k, d[k])

    espera_final = mults[iteraciones] * planta.tau_s if mults[iteraciones] > 0.0 else 0.0
    if espera_final > 0.0:
        planta.avanzar(espera_final)
        t += espera_final

    ok = {}
    for j in range(4):
        ok[j] = abs(planta.error_asentado(j)) / CUENTAS_POR_MV <= 20.0
    r = Resultado(ok,
                  {j: planta.leer(j) / CUENTAS_POR_MV for j in range(4)},
                  {j: planta.error_asentado(j) / CUENTAS_POR_MV for j in range(4)},
                  t, {j: iteraciones for j in range(4)}, traza)
    return r


def calibrar_ff(planta: "Planta", sint: "Sintonia", pesos: dict[int, float],
                mult_tau_ff: float = 2.0,
                limite: dict[int, int] | None = None) -> "Resultado":
    """Optimo conjunto como FEED-FORWARD y despues el lazo de siempre.

    Es la forma pedida por el autor con sus palabras -"me parece bien que
    preproceses un valor y luego hagas correcciones pequenas"- y es la variante
    de menor riesgo de las tres, porque NO reemplaza el lazo probado: lo arranca
    cerca.

        1. con los cuatro IDAC en cero, UNA espera de planta y leer los taps;
        2. resolver el optimo ponderado y aplicarlo de una;
        3. correr el lazo secuencial normal para refinar.

    LA CLAVE DEL TIEMPO, y es lo que la hace ganar. El lazo secuencial espera un
    multiplo de tau ANTES de cada etapa porque la etapa anterior movio su
    referencia mucho y hay que dejar decaer el transitorio. Pero si el
    feed-forward ya dejo a las cuatro cerca, las correcciones del lazo son
    CHICAS, y un transitorio chico no necesita la misma espera: la amplitud del
    transitorio es proporcional al salto del DAC.

    O sea que el feed-forward no solo mejora el punto de partida, sino que
    JUSTIFICA acortar las esperas de las cuatro etapas. Ahi es donde esta el
    tiempo que El autor pidio recuperar.
    """
    for k in range(4):
        planta.aplicar_dac(k, 0)

    t = 0.0
    dt_fir = sint.settle_fir / FS_HZ

    # --- feed-forward -----------------------------------------------------
    if mult_tau_ff > 0.0:
        planta.avanzar(mult_tau_ff * planta.tau_s)
        t += mult_tau_ff * planta.tau_s
    medido = {}
    for j in range(4):
        planta.avanzar(dt_fir)
        t += dt_fir
        medido[j] = planta.leer(j)
    d = optimo_conjunto(medido, pesos, limite)
    for k in range(4):
        planta.aplicar_dac(k, d[k])

    # --- refinamiento con el lazo de siempre ------------------------------
    r = calibrar(planta, sint, con_traza=False)
    r.tiempo_s += t
    return r
