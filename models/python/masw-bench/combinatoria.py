"""Motor de busqueda combinatoria sobre el pipeline completo.

Un experimento es una configuracion de TODAS las etapas:

    preproceso x alineacion x QC x blanqueo x apilado x mute x apertura
      x transformada x parametros x picker x inversion x parametros de inversion

El producto cartesiano completo es inabordable, asi que la busqueda es por
etapas con poda (successive halving):

  1. exhaustivo sobre las opciones discretas principales, con las etapas
     posteriores fijas en un default razonable;
  2. se conservan las mejores opciones de cada etapa;
  3. producto cartesiano SOLO entre las supervivientes;
  4. busqueda fina de parametros continuos en la region prometedora;
  5. bootstrap y leave-one-out sobre los finalistas.

Cada experimento guarda su configuracion completa y su semilla, y se escribe
UNA FILA por experimento. No se sobrescriben resultados: cada corrida va a un
archivo con marca de tiempo pasada por el llamador.

Incompatibilidades: se registran con motivo en vez de saltarse en silencio.
"""
from __future__ import annotations

import csv
import itertools
import json
import time
import traceback
from dataclasses import dataclass, field, asdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
from rutas_bench import CACHE
CACHE.mkdir(exist_ok=True)


# --------------------------------------------------------------- definiciones
@dataclass
class Etapa:
    """Una etapa del pipeline y sus opciones."""
    nombre: str
    opciones: list
    default: object


def _offset_min(cfg):
    """Offset minimo del sub-arreglo, venga de `sub` (barrido fino) o de
    `apertura` (opciones fijas). El chequeo de F-J miraba solo `apertura`, y el
    barrido fino pone apertura='_fino', asi que 22-46 o 26-50 se colaban."""
    sub = cfg.get("sub")
    if sub:
        try:
            return float(str(sub).split("-")[0])
        except Exception:
            return 10.0
    return {"completa": 10.0, "cercana": 10.0, "lejana": 26.0, "media": 16.0}.get(
        str(cfg.get("apertura", "completa")), 10.0)


def _recorta_cercanos(cfg, tol=1e-6):
    return _offset_min(cfg) > 10.0 + tol


def incompatibilidad(cfg: dict) -> str | None:
    """Motivo por el que una combinacion no tiene sentido, o None.

    Solo se excluye lo matematicamente incompatible o estrictamente redundante.
    """
    tr = cfg.get("transformada", "")
    if cfg.get("blanqueo", "off") != "off" and tr in ("mopa",):
        return "MOPA ajusta la fase contra el offset; el blanqueo no cambia la fase y solo agrega costo"
    if tr in ("fj", "fj_mod") and _recorta_cercanos(cfg):
        return "F-J integra con peso x*dx desde el offset minimo; recortar los cercanos sesga la integral de Hankel"
    if cfg.get("picker") == "kalman" and cfg.get("modos", 1) > 1:
        return "el tracker de Kalman implementado sigue una sola rama"
    if cfg.get("stack") in ("pws1", "pws2") and cfg.get("transformada", "").startswith("pws_"):
        return None       # NO es incompatible: PWS temporal y PWS espacial son etapas distintas
    if int(cfg.get("modos", 1) or 1) > 1 and not cfg.get("inv_multimodo"):
        return ("redundante: se extraen %s modos pero la inversion usa solo el fundamental"
                % cfg.get("modos"))
    return None


def expandir(etapas: list[Etapa], variar: list[str] | None = None,
             base: dict | None = None) -> list[dict]:
    """Configuraciones a evaluar.

    `variar=None` -> producto cartesiano completo de todas las etapas.
    `variar=[...]` -> solo se varian esas etapas; el resto queda en su default
    (o en `base` si se pasa). Es la ablacion de un factor por vez.
    """
    base = dict(base or {e.nombre: e.default for e in etapas})
    if variar is None:
        nombres = [e.nombre for e in etapas]
        listas = [e.opciones for e in etapas]
        combos = [dict(zip(nombres, v)) for v in itertools.product(*listas)]
    else:
        combos = []
        for e in etapas:
            if e.nombre not in variar:
                continue
            for o in e.opciones:
                c = dict(base)
                c[e.nombre] = o
                combos.append(c)
        if base not in combos:
            combos.insert(0, dict(base))
    vistos, salida = set(), []
    for c in combos:
        k = tuple(sorted((a, str(b)) for a, b in c.items()))
        if k in vistos:
            continue
        vistos.add(k)
        salida.append(c)
    return salida


# ------------------------------------------------------------------ ejecucion
class Registro:
    """Escribe una fila por experimento, sin sobrescribir corridas anteriores."""

    def __init__(self, tag: str, reanudar: bool = False):
        self.path = CACHE / ("experimentos_%s.csv" % tag)
        self.filas: list[dict] = []
        self._cols: list[str] = []
        if reanudar and self.path.exists():
            with open(self.path, newline="", encoding="utf-8") as fh:
                lector = csv.DictReader(fh)
                self._cols = list(lector.fieldnames or [])
                # Una linea interrumpida a mitad de escritura no cuenta como
                # experimento terminado y se descarta al reanudar.
                self.filas = [
                    dict(f) for f in lector
                    if f.get("estado") in ("ok", "error", "excluido")
                ]

    def agregar(self, fila: dict):
        self.filas.append(fila)
        nuevas = False
        for k in fila:
            if k not in self._cols:
                self._cols.append(k)
                nuevas = True
        # Flush incremental: un barrido nocturno que se cae no puede perder
        # todas las filas que ya costaron horas de computo. Se reescribe el
        # archivo entero cuando aparecen columnas nuevas (el encabezado cambia)
        # y se anexa la fila cuando no.
        try:
            self._flush(reescribir=nuevas)
        except Exception:
            # Un fallo transitorio merece un reintento. Si tambien falla, se
            # aborta: seguir calculando horas mientras el CSV no se guarda es
            # una perdida silenciosa peor que una interrupcion visible.
            time.sleep(0.2)
            self._flush(reescribir=True)

    def _flush(self, reescribir=False):
        import os
        existe = self.path.exists()
        if reescribir or not existe:
            self.guardar()
            return
        with open(self.path, "a", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=self._orden_cols(), extrasaction="ignore")
            f = self.filas[-1]
            w.writerow({c: f.get(c, "") for c in self._orden_cols()})

    def _orden_cols(self):
        orden = [c for c in ("estado", "error") if c in self._cols]
        return [c for c in self._cols if c not in orden] + orden

    def guardar(self):
        if not self.filas:
            return None
        cols = self._orden_cols()
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        with open(tmp, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            for f in self.filas:
                w.writerow({c: f.get(c, "") for c in cols})
        tmp.replace(self.path)
        return self.path


def ejecutar(configs, evaluar_fn, *, tag="run", verbose=True, seed=0,
             registro: Registro | None = None):
    """Corre `evaluar_fn(cfg, seed)` sobre cada configuracion.

    `evaluar_fn` devuelve un dict de metricas. Toda excepcion se captura y se
    guarda como fila con estado='error': un pipeline que rompe es informacion,
    no algo para esconder.
    """
    reg = registro or Registro(tag)
    n = len(configs)
    for i, cfg in enumerate(configs, 1):
        motivo = incompatibilidad(cfg)
        if motivo:
            reg.agregar({**cfg, "estado": "excluido", "error": motivo, "seed": seed})
            if verbose:
                print("[%3d/%3d] EXCLUIDO  %s  (%s)" % (i, n, _corto(cfg), motivo), flush=True)
            continue
        t0 = time.time()
        try:
            met = evaluar_fn(cfg, seed)
            fila = {**cfg, **met, "estado": "ok", "error": "",
                    "seed": seed, "runtime_s": round(time.time() - t0, 2)}
        except Exception as exc:                                  # noqa: BLE001
            fila = {**cfg, "estado": "error", "seed": seed,
                    "error": "%s: %s" % (type(exc).__name__, str(exc)[:160]),
                    "runtime_s": round(time.time() - t0, 2)}
            if verbose:
                print("[%3d/%3d] ERROR     %s -> %s" % (i, n, _corto(cfg), fila["error"]), flush=True)
                traceback.print_exc(limit=1)
        reg.agregar(fila)
        if verbose and fila["estado"] == "ok":
            print("[%3d/%3d] %s  %s  (%.1fs)" % (i, n, _corto(cfg), _met_corto(fila),
                                                 fila["runtime_s"]), flush=True)
    return reg


def _corto(cfg):
    return " ".join("%s=%s" % (k[:4], v) for k, v in sorted(cfg.items()))


def _met_corto(f):
    partes = []
    for k, fmt in (("c_12_30Hz", "c=%.0f"), ("boot_std", "boot=%.1f"),
                   ("misfit_pct", "mis=%.1f%%"), ("z_confiable", "z=%.1fm")):
        if k in f and isinstance(f[k], (int, float)) and np.isfinite(f[k]):
            partes.append(fmt % f[k])
    return " ".join(partes)


# ---------------------------------------------------------------------- poda
def podar(filas, *, por="score", quedarse=0.5, minimo=3, mayor_mejor=True,
          claves_id=None, deduplicar=True):
    """Successive halving: conserva la fraccion `quedarse` mejor.

    `deduplicar` evita que los finalistas sean la MISMA configuracion repetida.
    Pasaba: el barrido de parametros genera varias filas con la misma
    configuracion base y distinto parametro, y al podar salian tres finalistas
    identicos, con lo que el leave-one-out y la comparacion de inversiones se
    corrian tres veces sobre lo mismo.
    """
    ok = [f for f in filas if f.get("estado") == "ok" and
          isinstance(f.get(por), (int, float)) and np.isfinite(f.get(por))]
    if not ok:
        return []
    ok.sort(key=lambda f: f[por], reverse=bool(mayor_mejor))
    if deduplicar:
        claves = claves_id or ("transformada", "sub", "apertura", "picker", "stack",
                               "blanqueo", "polaridad", "mute", "align", "preset",
                               "n_capas", "monotono")
        vistos, unicos = set(), []
        for f in ok:
            k = tuple(str(f.get(c)) for c in claves)
            if k in vistos:
                continue
            vistos.add(k)
            unicos.append(f)
        ok = unicos
    k = max(int(minimo), int(np.ceil(len(ok) * float(quedarse))))
    return ok[:k]


def mejores_por_etapa(filas, etapas, *, por="score", mayor_mejor=True, top=2,
                      estadistico="auto"):
    """Para cada etapa, que opciones rinden mejor.

    `estadistico`:
      "mediana"  robusta, correcta cuando cada opcion tiene muchas observaciones
                 comparables (etapa 2, cartesiano equilibrado).
      "max"      correcta para datos de ABLACION, donde cada alternativa aparece
                 una sola vez y el default aparece en decenas de filas, muchas de
                 ellas malas por culpa de OTRA etapa. Con mediana el default
                 queda injustamente hundido y ganan opciones que solo tienen su
                 mejor caso.
      "auto"     usa max si el reparto de observaciones es muy desparejo
                 (la opcion mas frecuente tiene 5 veces mas filas que la mediana),
                 mediana en caso contrario.
    """
    ok = [f for f in filas if f.get("estado") == "ok" and
          isinstance(f.get(por), (int, float)) and np.isfinite(f.get(por))]
    salida = {}
    for e in etapas:
        vals = {}
        for f in ok:
            v = f.get(e.nombre)
            if v is None:
                continue
            vals.setdefault(str(v), []).append(float(f[por]))
        est = estadistico
        if est == "auto":
            cuentas = [len(v) for v in vals.values()]
            est = "max" if (cuentas and max(cuentas) > 5 * max(1, int(np.median(cuentas)))) else "mediana"
        agg = (lambda v: float(np.max(v))) if est == "max" else (lambda v: float(np.median(v)))
        rank = sorted(((k, agg(v), len(v)) for k, v in vals.items()),
                      key=lambda t: t[1], reverse=bool(mayor_mejor))
        salida[e.nombre] = rank[:max(1, int(top))] if top else rank
    return salida


def interacciones(filas, etapa_a, etapa_b, *, por="score"):
    """Efecto conjunto de dos etapas: mediana del score por celda y el residuo
    respecto de la suma de los efectos individuales.

    Un residuo positivo grande es SINERGIA (juntas rinden mas que por separado);
    uno negativo es ANTAGONISMO.
    """
    ok = [f for f in filas if f.get("estado") == "ok" and
          isinstance(f.get(por), (int, float)) and np.isfinite(f.get(por))]
    if not ok:
        return {}
    glob = float(np.median([f[por] for f in ok]))
    ef_a, ef_b, celdas = {}, {}, {}
    for f in ok:
        a, b = str(f.get(etapa_a)), str(f.get(etapa_b))
        ef_a.setdefault(a, []).append(f[por])
        ef_b.setdefault(b, []).append(f[por])
        celdas.setdefault((a, b), []).append(f[por])
    ma = {k: float(np.median(v)) - glob for k, v in ef_a.items()}
    mb = {k: float(np.median(v)) - glob for k, v in ef_b.items()}
    out = {}
    for (a, b), v in celdas.items():
        if len(v) < 1:
            continue
        obs = float(np.median(v)) - glob
        esp = ma.get(a, 0.0) + mb.get(b, 0.0)
        out[(a, b)] = {"observado": obs, "esperado": esp, "residuo": obs - esp,
                       "n": len(v)}
    return out
