"""Auditoria cruzada de las anotaciones del usuario contra deteccion automatica.

Las etiquetas del usuario (trigger, geo_flip, accepted, distancia) son la mejor
fuente disponible, pero son trabajo manual sobre 607 golpes y puede haber
errores. Este modulo NO asume que el usuario tiene razon ni que el algoritmo la
tiene: mide el desacuerdo, lo cuantifica y solo marca como sospechoso lo que
falla un criterio INDEPENDIENTE de ambas partes.

Criterios independientes usados como arbitro:

  trigger    la coherencia del golpe con la referencia robusta del offset. Si
             el trigger esta mal, la traza queda desalineada respecto de sus
             repeticiones y la correlacion cae. Se compara la correlacion que
             se obtiene con el trigger del usuario contra la que se obtiene con
             el trigger automatico: gana el que da mas correlacion, y si la
             diferencia es chica se declara empate (no hay evidencia).

  polaridad  el signo que maximiza la correlacion con la referencia del offset,
             calculado DESPUES de alinear. Es independiente de geo_flip porque
             la referencia se construye por mediana normalizada, que es robusta
             a que una minoria este invertida.

  distancia  voto de mayoria entre nombre de carpeta, metadata y anotacion
             (ya implementado en shots.resolve_distance).

Salida: cache/auditoria_etiquetas.csv con una fila por golpe y el veredicto.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from shots import load_shots, by_offset, DEFAULT_RAW            # noqa: E402
from prep import (to_common_grid, robust_reference, shift_traces,  # noqa: E402
                  _parabolic_peak)
from geophone_scope.field_review_data import detect_hammer_trigger  # noqa: E402

FS = 1020.0
T0, T1 = -0.20, 1.80
_EPS = 1e-30


def _referencia_consenso(tr_u, tr_a):
    """Referencia unica para juzgar ambas hipotesis de trigger.

    Se construye con las trazas alineadas por el detector automatico, que es
    la unica de las dos que no depende de lo que se quiere auditar, y se
    homogeneiza el signo antes de la mediana para que una minoria invertida no
    la degrade.
    """
    base = tr_a
    ref0 = robust_reference(base)
    signos = np.ones(base.shape[0])
    for i in range(base.shape[0]):
        c = _corr(base[i], ref0)
        signos[i] = -1.0 if (np.isfinite(c) and c < 0) else 1.0
    return robust_reference(base * signos[:, None])


def _corr(a, b):
    m = np.isfinite(a) & np.isfinite(b)
    if int(m.sum()) < 32:
        return np.nan
    x = a[m] - a[m].mean()
    y = b[m] - b[m].mean()
    den = np.sqrt(np.dot(x, x) * np.dot(y, y)) + _EPS
    return float(np.dot(x, y) / den)


def auditar(raw_root=DEFAULT_RAW, *, margen_corr=0.08, verbose=True):
    shots = load_shots(raw_root, verbose=verbose)
    filas = []
    for d, g in by_offset(shots).items():
        # trazas con el trigger del USUARIO
        tr_u, tgrid, meta = to_common_grid(g, FS, T0, T1)
        # trazas con el trigger AUTOMATICO recalculado sobre el martillo
        g_auto = []
        for s in g:
            s2 = type(s)(**{**s.__dict__})
            s2.trigger_s = float(detect_hammer_trigger(s.hammer, s.fs)) / s.fs
            g_auto.append(s2)
        tr_a, _, _ = to_common_grid(g_auto, FS, T0, T1)

        # UNA sola referencia para las dos hipotesis. Construirla por separado
        # con cada juego de triggers invalida la comparacion: si cambia el grupo
        # mayoritario, la referencia cambia y las correlaciones se dan vuelta
        # sin que el golpe evaluado haya cambiado en nada.
        ref = _referencia_consenso(tr_u, tr_a)
        for i, s in enumerate(g):
            cu_raw = _corr(tr_u[i], ref)
            ca_raw = _corr(tr_a[i], ref)
            # el signo se evalua aparte: para juzgar el TRIGGER interesa cuan
            # bien alinea, no si esta invertido, asi que se compara en valor
            # absoluto y la polaridad se reporta como hallazgo independiente.
            cu = abs(cu_raw) if np.isfinite(cu_raw) else np.nan
            ca = abs(ca_raw) if np.isfinite(ca_raw) else np.nan
            sgn = -1.0 if (np.isfinite(cu_raw) and cu_raw < 0) else 1.0
            dt_ms = (s.trigger_s - g_auto[i].trigger_s) * 1000.0

            if not (np.isfinite(cu) and np.isfinite(ca)):
                veredicto, detalle = "sin_evidencia", "correlacion no calculable"
            elif abs(cu - ca) < margen_corr:
                veredicto, detalle = "empate", "corr usuario %.2f vs auto %.2f" % (cu, ca)
            elif cu > ca:
                veredicto, detalle = "usuario_mejor", "corr %.2f vs %.2f" % (cu, ca)
            else:
                veredicto, detalle = "auto_mejor", "corr %.2f vs %.2f" % (cu, ca)

            sospechas = []
            if veredicto == "auto_mejor" and (ca - cu) > 0.25:
                sospechas.append("trigger del usuario probablemente corrido (%+.0f ms)" % dt_ms)
            if sgn < 0:
                sospechas.append("polaridad opuesta a la referencia del offset")
            if s.distancia_conflicto:
                sospechas.append("distancia en conflicto -> %s" % s.distancia_fuente)
            if not s.aceptado_usuario and np.isfinite(cu) and cu > 0.7:
                sospechas.append("rechazado por el usuario pero correlaciona bien (%.2f)" % cu)

            filas.append({
                "shot_id": s.shot_id, "folder": s.folder, "distance_m": d,
                "validacion": s.validacion, "aceptado_usuario": s.aceptado_usuario,
                "geo_flip_usuario": s.geo_flip,
                "corr_con_trigger_usuario": round(cu, 3) if np.isfinite(cu) else "",
                "corr_con_trigger_auto": round(ca, 3) if np.isfinite(ca) else "",
                "dif_trigger_ms": round(dt_ms, 2),
                "signo_vs_referencia": int(sgn),
                "veredicto_trigger": veredicto, "detalle": detalle,
                "sospechas": " | ".join(sospechas),
            })
    return filas


def resumen(filas, verbose=True):
    import collections
    n = len(filas)
    vc = collections.Counter(f["veredicto_trigger"] for f in filas)
    susp = [f for f in filas if f["sospechas"]]
    por_val = collections.Counter(f["validacion"] for f in filas)
    susp_por_val = collections.Counter(f["validacion"] for f in susp)
    if verbose:
        print("\n=== auditoria de %d golpes ===" % n)
        print("veredicto del trigger:")
        for k, v in vc.most_common():
            print("   %-16s %4d  (%.0f %%)" % (k, v, 100 * v / n))
        print("\ngolpes con alguna sospecha: %d (%.0f %%)" % (len(susp), 100 * len(susp) / n))
        for val in sorted(por_val):
            tot = por_val[val]
            print("   etiquetados '%s': %d, con sospecha %d (%.0f %%)"
                  % (val, tot, susp_por_val[val], 100 * susp_por_val[val] / max(tot, 1)))
        tipos = collections.Counter()
        for f in susp:
            for s in f["sospechas"].split(" | "):
                tipos[s.split("(")[0].strip()] += 1
        print("\ntipos de sospecha:")
        for k, v in tipos.most_common():
            print("   %4d  %s" % (v, k))
    return susp


def main():
    filas = auditar()
    susp = resumen(filas)
    from rutas_bench import CACHE

    out = CACHE / "auditoria_etiquetas.csv"
    out.parent.mkdir(exist_ok=True)
    cols = list(filas[0])
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(filas)
    print("\n-> %s" % out)
    peores = sorted([f for f in susp if f["veredicto_trigger"] == "auto_mejor"],
                    key=lambda f: -(float(f["corr_con_trigger_auto"] or 0)
                                    - float(f["corr_con_trigger_usuario"] or 0)))[:12]
    if peores:
        print("\ngolpes donde el trigger automatico gana por mas margen:")
        print("%-34s %7s %8s %8s %10s" % ("carpeta", "dist", "corr_usr", "corr_auto", "dif_ms"))
        for f in peores:
            print("%-34s %6.0fm %8s %9s %10s"
                  % (f["folder"][:34], f["distance_m"], f["corr_con_trigger_usuario"],
                     f["corr_con_trigger_auto"], f["dif_trigger_ms"]))


if __name__ == "__main__":
    main()
