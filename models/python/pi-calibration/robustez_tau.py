"""Chequeo de robustez de la sintonia frente a la constante del filtro.

Por que existe: `simular_pi.py` fija FILTER_TAU_SAMPLES = 30, y ese 30 es una
SUPOSICION, no una medicion. El firmware lee muestras ya filtradas por el FIR de
hardware (FIR_calibration.h) y su respuesta efectiva no se midio. Si la
sintonia recomendada solo converge con tau = 30, no sirve para grabarla en un
firmware que no se puede probar en la placa esta noche.

Ademas se compara contra el deadbeat. El PI del firmware calcula

    p_term = error_dac * kp_num / kp_div / ganancia_etapa

y `error_dac` ya viene expresado en codigos suponiendo ganancia unitaria, asi
que dividir por la ganancia da EXACTAMENTE la correccion que anula el error en
un paso. O sea Kp = 1 es deadbeat y Kp = 4 pide cuatro veces eso. Con un lazo
que tiene retardo de filtro, eso es justamente lo que puede oscilar, asi que hay
que verificarlo y no aceptarlo porque si.

Se corre con el mismo interprete que simular_pi.py.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import simular_pi as sim  # noqa: E402

#: Candidatos a evaluar: (Kp, Ki). El primero es el deadbeat conservador.
CANDIDATOS = [
    (1.0, 1.0 / 4.0),
    (1.0, 1.0 / 2.0),
    (1.0, 1.0),
    (2.0, 1.0),
    (4.0, 1.0 / 2.0),
    (4.0, 1.0),
]

#: tau del filtro a barrer. 30 es la suposicion original.
TAUS = [10.0, 30.0, 100.0, 300.0]

CORRIDAS = 20          # placas virtuales por combinacion; alcanza para separar
MAX_MUESTRAS = 8_000


def evaluar(case, dac_lut, kp, ki, tau, semilla) -> tuple[float, float, float]:
    """Devuelve (fraccion que converge, mediana de muestras, sobrepaso p95)."""
    sim.FILTER_TAU_SAMPLES = tau
    sim.FILTER_ALPHA = 1.0 - math.exp(-1.0 / tau)

    rng = np.random.default_rng(semilla)
    offsets = rng.uniform(-sim.OFFSET_LIMIT_UV, sim.OFFSET_LIMIT_UV, CORRIDAS)
    derivas = rng.uniform(-sim.DRIFT_LIMIT_UV, sim.DRIFT_LIMIT_UV, CORRIDAS)

    convergidas = 0
    muestras = []
    sobrepasos = []
    for k in range(CORRIDAS):
        t = sim.simulate_trace(
            case, dac_lut, kp, ki, semilla + k,
            offset_input_uv=float(offsets[k]),
            drift_end_uv=float(derivas[k]),
            max_samples=MAX_MUESTRAS,
        )
        if t.convergence_sample is not None:
            convergidas += 1
            muestras.append(t.convergence_sample)
        # Sobrepaso: cuanto se paso del cero, en counts, respecto del signo inicial.
        m = np.asarray(t.measured_counts, dtype=float)
        if m.size:
            signo = np.sign(m[0]) or 1.0
            sobrepasos.append(float(np.max(-signo * m, initial=0.0)))
    return (convergidas / CORRIDAS,
            float(np.median(muestras)) if muestras else float("nan"),
            float(np.percentile(sobrepasos, 95)) if sobrepasos else 0.0)


def main() -> int:
    parametros, _ = sim.fit_nonlinearity()
    dac_lut = sim.build_dac_lut(parametros)
    casos = sim.make_stage_cases(dac_lut)

    print("Robustez de la sintonia frente a tau del filtro")
    print("(tau = 30 es la suposicion original; las otras columnas la ponen a prueba)")
    print()

    ganadores = {}
    for caso in casos:
        print(f"=== {caso.display_name} ===")
        cab = "  Kp/Ki       " + "".join(f"tau={int(t):<5}  " for t in TAUS)
        print(cab)
        mejor = None
        for kp, ki in CANDIDATOS:
            celdas = []
            todas_ok = True
            peor_mediana = 0.0
            for tau in TAUS:
                frac, med, sob = evaluar(caso, dac_lut, kp, ki, tau, 424242)
                celdas.append(f"{frac * 100:3.0f}% {med:6.0f}m  " if frac else "   0%    --  ")
                if frac < 1.0:
                    todas_ok = False
                else:
                    peor_mediana = max(peor_mediana, med)
            marca = "  <== robusto" if todas_ok else ""
            print(f"  {kp:g}/{ki:g}".ljust(14) + "".join(celdas) + marca)
            # Criterio: primero que converja SIEMPRE con cualquier tau; entre
            # esos, el mas rapido en el peor tau.
            if todas_ok and (mejor is None or peor_mediana < mejor[2]):
                mejor = (kp, ki, peor_mediana)
        ganadores[caso.display_name] = mejor
        if mejor:
            print(f"  -> elegido Kp={mejor[0]:g} Ki={mejor[1]:g} "
                  f"(peor mediana {mejor[2]:.0f} muestras)")
        else:
            print("  -> NINGUN candidato converge con todos los tau")
        print()

    print("=" * 62)
    print("RESUMEN: sintonia robusta por etapa")
    for etiqueta, m in ganadores.items():
        if m:
            print(f"  {etiqueta:<24} Kp={m[0]:g}  Ki={m[1]:g}")
        else:
            print(f"  {etiqueta:<24} SIN CANDIDATO ROBUSTO")
    return 0 if all(ganadores.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
