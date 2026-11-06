"""Benchmark MASW con presupuesto experimental parejo por familia.

El ranking viejo mezclaba familias con una sola oportunidad y familias con
grillas enormes. Aca cada familia recibe N configuraciones base validas y cada
base se corre con los mismos tres apilados. Las incompatibilidades que aparecen
durante el muestreo se guardan aparte: no consumen presupuesto, pero tampoco se
esconden.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import bench_pickers as bp                         # noqa: E402
import buscar_fino as bf                           # noqa: E402
import combinatoria as cb                          # noqa: E402

from rutas_bench import CACHE
SNR_REAL = CACHE / "snr_min_real.json"
STACKS = ("mean", "trimmed20", "corr_w")
N_BOOT = 3
MAXITER_INV = 40

# Estos ocho rangos son el nucleo pedido. Se verifica contra la funcion que
# tambien aporta los vecinos, para que un cambio futuro no los borre sin aviso.
SUB_NUCLEO = (
    "18-42", "18-46", "18-50", "22-42",
    "22-46", "22-50", "26-46", "26-50",
)

BASE = {
    "preset": "largo",
    "align": "trigger",
    "mute": "vel",
    "blanqueo": "off",
    "polaridad": "off",
    "modos": 1,
    "monotono": True,
    "f_inv_max": 45.0,
}


def _muestrear(lista, n):
    """Toma puntos espaciados de toda la grilla, no una esquina lexicografica."""
    n = int(n)
    if n < 1:
        raise ValueError("--presupuesto debe ser mayor que cero")
    if len(lista) <= n:
        return list(lista)
    idx = np.unique(np.round(np.linspace(0, len(lista) - 1, n)).astype(int))
    return [lista[int(i)] for i in idx]


def _clave(cfg):
    """Identidad estable para no repetir una configuracion al rellenar cupos."""
    return tuple(sorted((str(k), json.dumps(v, sort_keys=True, default=float))
                        for k, v in cfg.items()))


def _params_hibridos(presupuesto):
    """Reusa las grillas auditadas del banco sintetico de pickers."""
    grillas = bp.grilla_variantes(max(48, int(presupuesto)))
    salida = {}
    for nombre in ("dp_kf_rts", "kf_prior_dp", "dp_multipico", "dp_censurado"):
        params = [dict(p) for picker, p in grillas[nombre] if picker == nombre]
        # Cruzar cada parametro con toda la grilla comun seria enorme. Este
        # primer muestreo conserva extremos e interior antes del producto.
        salida[nombre] = _muestrear(params, min(len(params), max(12, int(presupuesto))))
    return salida


def _familias(presupuesto):
    """Describe las familias sin asignarles todavia tiros experimentales."""
    hibridos = _params_hibridos(presupuesto)
    tx_hibridas = [
        ("park", {}),
        ("cwt_stockwell", {}),
        *[("cwt_morlet", {"n_cycles": n}) for n in (4.0, 6.0, 8.0, 10.0)],
    ]
    out = {
        "park_dp": [("park", "dp", {}, {})],
        "cwt_stockwell_dp": [("cwt_stockwell", "dp", {}, {})],
        "cwt_morlet_dp": [
            ("cwt_morlet", "dp", {}, {"n_cycles": n})
            for n in (4.0, 6.0, 8.0, 10.0)
        ],
        "fj": [("fj", "dp", {}, {})],
        "fj_mod": [("fj_mod", "dp", {}, {})],
    }
    for picker, params_lista in hibridos.items():
        out[picker] = [
            (tx, picker, params, tx_params)
            for params in params_lista
            for tx, tx_params in tx_hibridas
        ]
    return out


def _snr_calibrado(transformada, tx_params=None):
    """Umbral transportable medido sobre dato real, no sobre sinteticos."""
    if not SNR_REAL.exists():
        raise FileNotFoundError(
            "falta cache/snr_min_real.json; corre calibrar_snr_real.py primero")
    datos = json.loads(SNR_REAL.read_text(encoding="utf-8"))
    try:
        if transformada == "cwt_morlet":
            ciclos = float((tx_params or {}).get("n_cycles", 6.0))
            clave = "%g" % ciclos
            return float(datos["morlet_by_n_cycles"][clave]["snr_min"])
        return float(datos["transforms"][transformada]["snr_min"])
    except KeyError as exc:
        raise KeyError("sin snr_min real para %s" % transformada) from exc


def _grilla_comun():
    """Contextos comunes que dan espacio suficiente aun para F-J.

    F-J solo admite sub-arreglos que conservan el offset de 10 m. Variar capas
    y el inicio de la banda de inversion permite sostener N=40 sin duplicar
    tiros, usando exactamente el mismo contexto potencial para las familias.
    """
    subs = bf.subarreglos()
    faltan = [s for s in SUB_NUCLEO if s not in subs]
    if faltan:
        raise RuntimeError("buscar_fino.subarreglos() perdio rangos requeridos: %s" % faltan)
    comunes = []
    for sub in subs:
        for n_capas in (4, 5, 6):
            for f_min in (7.0, 8.0, 9.0):
                comunes.append({"sub": sub, "n_capas": n_capas,
                                "f_inv_min": f_min})
    return comunes


def _armar_candidatos(familia, variantes, comunes):
    """Producto natural antes de imponer el presupuesto."""
    salida = []
    for transformada, picker, picker_params, tx_params in variantes:
        picker_params = dict(picker_params)
        # El banco sintetico barria 2/3/5 para dp_censurado y 0/3 para los
        # hibridos. Sobre dato real esos numeros no son transportables. Todos
        # reciben el umbral medido de SU transformada y parametrizacion (Morlet
        # se calibra por numero de ciclos); los gates independientes, como
        # R~Rmax, siguen auditandose por cobertura.
        if picker in ("dp_censurado", "dp_kf_rts", "kf_prior_dp", "dp_multipico"):
            picker_params["snr_min"] = _snr_calibrado(transformada, tx_params)
        for comun in comunes:
            cfg = {
                **BASE,
                **comun,
                "familia": familia,
                "transformada": transformada,
                "picker": picker,
                "picker_params": json.dumps(picker_params, sort_keys=True),
            }
            cfg.update({"param_%s" % k: v for k, v in tx_params.items()})
            cfg.update({"picker_param_%s" % k: v for k, v in picker_params.items()})
            salida.append(cfg)
    unicos = []
    vistos = set()
    for cfg in salida:
        clave = _clave(cfg)
        if clave not in vistos:
            vistos.add(clave)
            unicos.append(cfg)
    return unicos


def _asignar_presupuesto(familia, candidatos, presupuesto):
    """Da N tiros validos y devuelve tambien incompatibilidades encontradas.

    Primero se mira una muestra espaciada de la grilla completa. Si contiene
    incompatibilidades, se registran y el cupo se rellena con otra muestra
    espaciada de los candidatos validos restantes. Asi F-J no pierde tiros por
    una restriccion matematica, pero esa restriccion sigue visible en el CSV.
    """
    inicial = _muestrear(candidatos, presupuesto)
    validos = [c for c in inicial if cb.incompatibilidad(c) is None]
    incompatibles = [c for c in inicial if cb.incompatibilidad(c) is not None]
    vistas = {_clave(c) for c in inicial}
    faltan = int(presupuesto) - len(validos)
    if faltan:
        resto = [c for c in candidatos
                 if cb.incompatibilidad(c) is None and _clave(c) not in vistas]
        if len(resto) < faltan:
            raise RuntimeError(
                "%s solo tiene %d configuraciones validas distintas para un presupuesto de %d"
                % (familia, len(validos) + len(resto), presupuesto))
        validos.extend(_muestrear(resto, faltan))
    if len(validos) != int(presupuesto):
        raise RuntimeError("muestreo interno desbalanceado en %s: %d != %d"
                           % (familia, len(validos), presupuesto))
    for i, cfg in enumerate(validos, 1):
        cfg["config_base_id"] = "%s_%04d" % (familia, i)
        cfg["presupuesto_contabilizado"] = 1
    for i, cfg in enumerate(incompatibles, 1):
        cfg["config_base_id"] = "%s_excl_%04d" % (familia, i)
        cfg["presupuesto_contabilizado"] = 0
    return validos, incompatibles


def construir_plan(presupuesto, solo=""):
    """Construye un plan parejo y alterna familias para tolerar interrupciones."""
    familias = _familias(presupuesto)
    filtro = str(solo or "").lower()
    if filtro:
        familias = {k: v for k, v in familias.items() if filtro in k.lower()}
    if not familias:
        raise ValueError("--solo=%r no coincide con ninguna familia" % solo)

    comunes = _grilla_comun()
    asignadas = {}
    excluidas = []
    for familia, variantes in familias.items():
        candidatos = _armar_candidatos(familia, variantes, comunes)
        validos, incompatibles = _asignar_presupuesto(
            familia, candidatos, presupuesto)
        asignadas[familia] = validos
        excluidas.extend(incompatibles)

    configs = []
    nombres = list(asignadas)
    for i in range(int(presupuesto)):
        for familia in nombres:
            base = asignadas[familia][i]
            for stack in STACKS:
                configs.append({**base, "stack": stack})
    # Una incompatibilidad no necesita tres ejecuciones identicas para quedar
    # demostrada. Se registra una vez y no entra en el presupuesto ni en pares.
    configs.extend({**cfg, "stack": "mean"} for cfg in excluidas)
    return nombres, configs


def _evaluar(cfg, seed):
    """Evalua por la puerta parametrica unica del pipeline."""
    met = bf.evaluar_sub(dict(cfg), seed, n_boot=N_BOOT,
                         maxiter_inv=MAXITER_INV)

    # Cada fila lleva las dos convenciones, y bootstrap nunca aparece separado
    # de la energia que permite detectar una curva artificialmente estable.
    met.setdefault("z_sop_15L", np.nan)
    met.setdefault("z_sop_1L", np.nan)
    met.setdefault("boot_std", np.nan)
    met.setdefault("boot_n", 0)
    met.setdefault("energia_curva", np.nan)
    return {k: v for k, v in met.items() if not str(k).startswith("_")}


def _finito(valor):
    try:
        return bool(np.isfinite(float(valor)))
    except (TypeError, ValueError):
        return False


def _mediana(filas, clave):
    vals = [float(f[clave]) for f in filas if _finito(f.get(clave))]
    return float(np.median(vals)) if vals else np.nan


def _numero(valor, ancho=9, dec=3):
    return ("%*.*f" % (ancho, dec, valor)) if _finito(valor) else ("%*s" % (ancho, "nan"))


def _resumen_familias(filas, familias, presupuesto):
    salida = []
    esperado = int(presupuesto) * len(STACKS)
    problemas = []
    for familia in familias:
        ok = [f for f in filas if f.get("familia") == familia
              and f.get("estado") == "ok" and _finito(f.get("score"))
              and int(f.get("presupuesto_contabilizado", 0) or 0) == 1]
        bases = {f.get("config_base_id") for f in ok}
        scores = [float(f["score"]) for f in ok]
        item = {
            "familia": familia,
            "n_configuraciones": len(bases),
            "n_scores": len(scores),
            "score_mediana": float(np.median(scores)) if scores else np.nan,
            "score_mejor": float(np.max(scores)) if scores else np.nan,
            "score_peor": float(np.min(scores)) if scores else np.nan,
        }
        salida.append(item)
        if len(bases) != int(presupuesto) or len(scores) != esperado:
            problemas.append("%s: n_cfg=%d, n_scores=%d" %
                              (familia, len(bases), len(scores)))
    if len({x["n_configuraciones"] for x in salida}) > 1:
        problemas.append("las familias terminaron con distinto n de configuraciones")
    if len({x["n_scores"] for x in salida}) > 1:
        problemas.append("las familias terminaron con distinto n de scores")
    return salida, problemas


def _resumen_subarreglos(filas):
    salida = []
    for sub in bf.subarreglos():
        grupo = [f for f in filas if f.get("sub") == sub and f.get("estado") == "ok"
                 and int(f.get("presupuesto_contabilizado", 0) or 0) == 1]
        if not grupo:
            continue
        salida.append({
            "sub": sub,
            "n": len(grupo),
            "z_sop_15L": _mediana(grupo, "z_sop_15L"),
            "z_sop_1L": _mediana(grupo, "z_sop_1L"),
            "misfit_pct": _mediana(grupo, "misfit_pct"),
            "boot_std": _mediana(grupo, "boot_std"),
            "energia_curva": _mediana(grupo, "energia_curva"),
        })
    return salida


def _resumen_stacks(filas):
    por_base = {}
    for f in filas:
        if (f.get("estado") != "ok" or not _finito(f.get("score"))
                or int(f.get("presupuesto_contabilizado", 0) or 0) != 1):
            continue
        por_base.setdefault((f.get("familia"), f.get("config_base_id")), {})[
            f.get("stack")] = float(f["score"])
    salida = []
    for otro in ("trimmed20", "corr_w"):
        diferencias = [v["mean"] - v[otro] for v in por_base.values()
                       if "mean" in v and otro in v]
        salida.append({
            "par": "mean vs %s" % otro,
            "definicion": "score_mean - score_%s" % otro,
            "delta_score_mediana": (float(np.median(diferencias))
                                      if diferencias else np.nan),
            "n_pares": len(diferencias),
        })
    return salida


def _limpiar_json(obj):
    """Convierte escalares NumPy y NaN para producir JSON estricto."""
    if isinstance(obj, dict):
        return {str(k): _limpiar_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_limpiar_json(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        return float(obj) if np.isfinite(obj) else None
    return obj


def _guardar_resumen(path, *, estado, familias, subarreglos, stacks,
                     presupuesto, seed, csv_path, problemas=None):
    datos = {
        "estado": estado,
        "presupuesto_por_familia": int(presupuesto),
        "seed": int(seed),
        "csv": str(csv_path),
        "familias": familias,
        "subarreglos": subarreglos,
        "stacks_pareados": stacks,
        "problemas": list(problemas or []),
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(_limpiar_json(datos), fh, indent=2, ensure_ascii=True,
                  allow_nan=False)


def _imprimir(familias, subs, pares):
    print("\nPOR FAMILIA", flush=True)
    print("%-22s %6s %8s %10s %10s %10s" %
          ("familia", "n_cfg", "n_score", "mediana", "mejor", "peor"), flush=True)
    for x in familias:
        print("%-22s %6d %8d %10.3f %10.3f %10.3f" %
              (x["familia"], x["n_configuraciones"], x["n_scores"],
               x["score_mediana"], x["score_mejor"], x["score_peor"]), flush=True)

    print("\nPOR SUB-ARREGLO (medianas)", flush=True)
    print("%-8s %5s %9s %9s %10s %9s %9s" %
          ("sub", "n", "z_15L", "z_1L", "misfit%", "boot_std", "energia"), flush=True)
    for x in subs:
        print("%-8s %5d %s %s %s %s %s" %
              (x["sub"], x["n"], _numero(x["z_sop_15L"]),
               _numero(x["z_sop_1L"]), _numero(x["misfit_pct"], 10),
               _numero(x["boot_std"]), _numero(x["energia_curva"])), flush=True)

    print("\nSTACKS PAREADOS (delta = score_mean - score_otro)", flush=True)
    print("%-24s %14s %9s" % ("par", "mediana_delta", "n_pares"), flush=True)
    for x in pares:
        print("%-24s %14.3f %9d" %
              (x["par"], x["delta_score_mediana"], x["n_pares"]), flush=True)


def _tag_seguro(tag):
    limpio = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(tag)).strip("_.")
    if not limpio:
        raise ValueError("tag vacio despues de sanearlo")
    return limpio


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--presupuesto", type=int, default=40,
                    help="configuraciones base validas por familia (default: 40)")
    ap.add_argument("--seed", type=int, default=0,
                    help="semilla comun para todas las familias")
    ap.add_argument("--solo", default="",
                    help="subcadena para filtrar nombres de familia")
    ap.add_argument("--tag", default=None,
                    help="marca de salida; por defecto usa fecha y hora")
    args = ap.parse_args(argv)
    tag = _tag_seguro(args.tag or datetime.now().strftime("%Y%m%d_%H%M%S"))
    familias, configs = construir_plan(args.presupuesto, args.solo)
    reg = cb.Registro("balanceado_%s" % tag, reanudar=True)
    resumen_path = CACHE / ("resumen_balanceado_%s.json" % tag)

    hechas = {
        (f.get("familia"), f.get("config_base_id"), f.get("stack"))
        for f in reg.filas
    }
    pendientes = [
        c for c in configs
        if (c.get("familia"), c.get("config_base_id"), c.get("stack")) not in hechas
    ]

    validas = len(familias) * int(args.presupuesto) * len(STACKS)
    excluidas = len(configs) - validas
    print("benchmark balanceado: %d familias x %d configs x %d stacks = %d corridas validas"
          % (len(familias), args.presupuesto, len(STACKS), validas), flush=True)
    print("incompatibilidades seleccionadas para registrar: %d" % excluidas, flush=True)
    print("CSV incremental: %s" % reg.path, flush=True)
    if reg.filas:
        print("reanudar: %d filas completas cargadas, %d pendientes"
              % (len(reg.filas), len(pendientes)), flush=True)

    try:
        cb.ejecutar(pendientes, _evaluar, tag="balanceado_%s" % tag,
                    verbose=True, seed=args.seed, registro=reg)
    except KeyboardInterrupt:
        fam, _ = _resumen_familias(reg.filas, familias, args.presupuesto)
        subs = _resumen_subarreglos(reg.filas)
        pares = _resumen_stacks(reg.filas)
        _guardar_resumen(resumen_path, estado="interrumpido", familias=fam,
                         subarreglos=subs, stacks=pares,
                         presupuesto=args.presupuesto, seed=args.seed,
                         csv_path=reg.path,
                         problemas=["corrida interrumpida; el CSV conserva las filas completas"])
        print("\nINTERRUMPIDO: filas completas preservadas en %s" % reg.path, flush=True)
        print("resumen parcial: %s" % resumen_path, flush=True)
        return 130

    fam, problemas = _resumen_familias(reg.filas, familias, args.presupuesto)
    subs = _resumen_subarreglos(reg.filas)
    pares = _resumen_stacks(reg.filas)
    estado = "abortado_desbalance" if problemas else "ok"
    _guardar_resumen(resumen_path, estado=estado, familias=fam,
                     subarreglos=subs, stacks=pares,
                     presupuesto=args.presupuesto, seed=args.seed,
                     csv_path=reg.path, problemas=problemas)
    if problemas:
        print("\nABORTADO: el benchmark no termino balanceado.", flush=True)
        for problema in problemas:
            print("  - %s" % problema, flush=True)
        print("CSV preservado: %s" % reg.path, flush=True)
        print("Resumen: %s" % resumen_path, flush=True)
        return 2

    _imprimir(fam, subs, pares)
    print("\nChequeo de n por familia: OK (%d configuraciones, %d scores por familia)"
          % (args.presupuesto, args.presupuesto * len(STACKS)), flush=True)
    print("-> %s" % reg.path, flush=True)
    print("-> %s" % resumen_path, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
