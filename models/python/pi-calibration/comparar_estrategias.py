"""Compara las estrategias de calibracion sobre el modelo calibrado contra la placa.

QUE PREGUNTA CONTESTA
El autor fijo el techo: 2 tau de espera y 20 mV de error, y pidio "el mejor TIEMPO
posible" dentro de eso. Hay tres estrategias sobre la mesa y no es obvio cual
gana, porque optimizan cosas distintas:

  secuencial   el lazo de hoy: cierra una etapa por vez, en orden, llevando cada
               tap a cero. Paga UNA ESPERA DE PLANTA POR ETAPA -cuatro esperas-
               y no puede negociar entre taps.

  precomp      igual, pero al cerrar la etapa k corrige de una las de abajo por
               el acople medido. Sigue pagando cuatro esperas.

  conjunta     la idea del autor del 2026-09-05: mide los cuatro taps, resuelve
               de una los cuatro codigos que minimizan el costo PONDERADO por
               ganancia acumulada, y los aplica juntos. Paga UNA ESPERA POR
               ITERACION, o sea dos o tres en total, no cuatro.

LA HIPOTESIS QUE SE PONE A PRUEBA es que la conjunta gana en las dos cosas a la
vez: en tiempo, porque hace menos esperas de planta; y en error del LP, porque
puede sacrificar un tap barato -el ADDER, que tiene autoridad de sobra- para
salvar el caro. El lazo secuencial no puede hacer eso: cuando cierra el ADDER
todavia no sabe que le va a pasar al LP.

SE CORRE ASI
    python comparar_estrategias.py
Escribe la tabla por pantalla y el crudo en resultados_cadena/estrategias.json
"""
from __future__ import annotations

import json
from pathlib import Path

from modelo_cadena import (
    DESAJUSTE, GAIN_CODES, OFFSET_TIPICO_MV, SALIDA, Sintonia,
    calibrar, calibrar_conjunta, calibrar_ff, calibrar_precomp, costo_ponderado,
    pesos_por_ganancia_acumulada, planta_nueva,
)

#: Combinaciones a comparar. El autor pidio priorizar los pares ALTOS, porque son
#: los que enfrentan la atenuacion de las distancias de campo. Se incluyen igual
#: los bajos como control: si una estrategia falla en 1x1 esta rota, no ajustada.
COMBOS = [
    (1, 1), (8, 8),
    (16, 16), (24, 24), (32, 32),
    (50, 1), (1, 50),
    (32, 50), (50, 32), (48, 48), (50, 50),
]

#: Repeticiones con semillas distintas. El ruido del modelo es 1,5 cuentas
#: medidas, y el desajuste de ganancia cambia con la semilla, asi que una sola
#: corrida no dice nada sobre robustez.
REPETICIONES = 12


def una_corrida(pga: int, out: int, semilla: int, mult_tau: float) -> dict:
    pesos = pesos_por_ganancia_acumulada(pga, out)
    fila: dict[str, dict] = {}

    for nombre, fn in (
        ("secuencial", lambda p, s: calibrar(p, s, con_traza=False)),
        ("precomp", calibrar_precomp),
        ("conjunta_1", lambda p, s: calibrar_conjunta(p, s, pesos, iteraciones=1)),
        ("conjunta_2", lambda p, s: calibrar_conjunta(p, s, pesos, iteraciones=2)),
        ("conjunta_3", lambda p, s: calibrar_conjunta(p, s, pesos, iteraciones=3)),
        ("ff_mas_lazo", lambda p, s: calibrar_ff(p, s, pesos, mult_tau_ff=2.0)),
        # 2 tau para arrancar y 0,5 tau para refinar: la apuesta de tiempo.
        ("conj_2_rapida", lambda p, s: calibrar_conjunta(
            p, s, pesos, iteraciones=2, esperas=[2.0, 0.5, 0.5])),
        ("conj_3_rapida", lambda p, s: calibrar_conjunta(
            p, s, pesos, iteraciones=3, esperas=[2.0, 0.5, 0.5, 0.5])),
    ):
        planta = planta_nueva(pga, out, OFFSET_TIPICO_MV, semilla=semilla,
                              desajuste=DESAJUSTE)
        sint = Sintonia(mult_tau=mult_tau, ki_num=1, ki_div=16)
        r = fn(planta, sint)
        err = r.error_asentado_mv
        fila[nombre] = {
            # El LP es el que importa: es el tap que se captura.
            "lp_mv": err[3],
            # El peor de los cuatro, para no esconder que otra etapa quedo mal.
            "peor_mv": max(abs(v) for v in err.values()),
            "costo_mv": costo_ponderado(planta, pesos),
            "t_s": r.tiempo_s,
            "ok": all(r.ok_por_etapa.values()),
        }
    return fila


def main() -> int:
    SALIDA.mkdir(parents=True, exist_ok=True)
    crudo = []
    metodos = ("secuencial", "conjunta_1", "conjunta_2", "conj_2_rapida", "conj_3_rapida")

    for mult_tau in (2.0,):
        print(f"\n{'='*100}")
        print(f"ESPERA DE PLANTA = {mult_tau:g} tau")
        print(f"{'='*100}")
        print(f"{'PGA':>4} {'out':>4} | " +
              " | ".join(f"{m:>22}" for m in metodos))
        print(f"{'':>4} {'':>4} | " +
              " | ".join(f"{'LP mV  peor   t s':>22}" for _ in metodos))
        print("-" * 100)

        for pga, out in COMBOS:
            acum = {m: {"lp": [], "peor": [], "costo": [], "t": [], "ok": 0}
                    for m in metodos}
            for rep in range(REPETICIONES):
                fila = una_corrida(pga, out, 1000 + 7919 * rep, mult_tau)
                for m in metodos:
                    acum[m]["lp"].append(abs(fila[m]["lp_mv"]))
                    acum[m]["peor"].append(fila[m]["peor_mv"])
                    acum[m]["costo"].append(fila[m]["costo_mv"])
                    acum[m]["t"].append(fila[m]["t_s"])
                    acum[m]["ok"] += 1 if fila[m]["ok"] else 0

            celdas = []
            registro = {"pga": pga, "pgaout": out, "mult_tau": mult_tau}
            for m in metodos:
                a = acum[m]
                lp = sum(a["lp"]) / len(a["lp"])
                peor = sum(a["peor"]) / len(a["peor"])
                t = sum(a["t"]) / len(a["t"])
                celdas.append(f"{lp:6.2f} {peor:6.1f} {t:6.0f}")
                registro[m] = {
                    "lp_mv": lp, "peor_mv": peor, "t_s": t,
                    "costo_mv": sum(a["costo"]) / len(a["costo"]),
                    "exito": a["ok"] / REPETICIONES,
                }
            crudo.append(registro)
            print(f"{pga:>4} {out:>4} | " + " | ".join(f"{c:>22}" for c in celdas))

    ruta = SALIDA / "estrategias.json"
    ruta.write_text(json.dumps(crudo, indent=2), encoding="utf-8")
    print(f"\ncrudo -> {ruta}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
