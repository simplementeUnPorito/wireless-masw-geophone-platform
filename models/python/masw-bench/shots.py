"""Capa de acceso a golpes individuales.

Reutiliza la IO del repo (`geophone_scope.field_review_data`): descubrimiento de
capturas, dedup por firma de senal, carga de senales y deteccion de trigger de
martillo. NO duplica esa logica.

El resto del pipeline trabaja sobre `ShotRecord`: un golpe, con su martillo, su
geofono, su fs y su distancia.
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = next(a for a in Path(__file__).resolve().parents if (a / ".gitmodules").exists())
sys.path.insert(0, str(ROOT / "src/interfaces/python"))

from geophone_scope.field_review_data import (  # noqa: E402
    discover_dataset, load_signal, detect_hammer_trigger, load_annotations,
    default_annotations_path,
)

DEFAULT_RAW = ROOT / "data/raw/Canchita"
from rutas_bench import CACHE


@dataclass
class ShotRecord:
    shot_id: str
    folder: str
    distance_m: float
    fs: float
    hammer: np.ndarray
    geo: np.ndarray
    trigger_s: float
    # Procedencia de la validacion, para poder separar despues en el analisis:
    #   "usuario"  -> el usuario reviso y pico este golpe a mano
    #   "software" -> lo valido una rutina automatica (auto_polaridad / auto)
    #   "sin_anotar" -> no hay anotacion; trigger detectado aca
    validacion: str = "sin_anotar"
    aceptado_usuario: bool = True
    geo_flip: bool = False
    distancia_anotada: float | None = None
    distancia_discover: float | None = None
    distancia_fuente: str = ""
    distancia_conflicto: bool = False


def _distancia_del_nombre(folder: str) -> float | None:
    """Distancia que declara el nombre de la carpeta (`muestra28_...` -> 28)."""
    m = re.match(r"muestras?(\d+)", folder)
    return float(m.group(1)) if m else None


def resolve_distance(folder: str, d_discover: float, d_anotada: float | None):
    """Distancia del offset por voto de mayoria entre tres fuentes.

    Hay carpetas donde la metadata que lee `discover_dataset` no coincide con el
    nombre ni con la anotacion del usuario (p.ej. `muestra28_22_...` aparece como
    30 m), y una donde la anotacion es la que discrepa. Ninguna fuente es
    confiable por si sola, asi que se toma la que repitan al menos dos.

    Devuelve (distancia, fuente, hubo_conflicto).
    """
    d_nombre = _distancia_del_nombre(folder)
    cand = [(d_nombre, "nombre"), (d_discover, "discover"), (d_anotada, "anotacion")]
    cand = [(d, k) for d, k in cand if d is not None]
    votos: dict[float, list[str]] = {}
    for d, k in cand:
        votos.setdefault(round(float(d), 1), []).append(k)
    if not votos:
        return float(d_discover), "discover", False
    mejor = max(votos.items(), key=lambda kv: len(kv[1]))
    conflicto = len(votos) > 1
    if len(mejor[1]) >= 2:
        return mejor[0], "+".join(mejor[1]), conflicto
    # sin mayoria: se conserva lo que dice discover, pero se marca el conflicto
    return float(d_discover), "discover(sin mayoria)", True


def load_shots(raw_root: Path | str = DEFAULT_RAW, *, verbose: bool = True,
               usar_anotaciones: bool = True) -> list[ShotRecord]:
    """Todos los golpes del dataset, con trigger y polaridad.

    `discover_dataset` ya excluye los duplicados byte-identicos (90 carpetas en
    Canchita), asi que no hay que filtrarlos aca.

    Si hay anotaciones del usuario se usan como autoridad para el trigger y la
    polaridad (`geo_flip`), y se etiqueta la procedencia en `validacion`. Se
    cargan TODOS los golpes, incluidos los que solo valido el software; el tag
    permite separarlos en el analisis sin perder dato.
    """
    ds = discover_dataset(raw_root, include_duplicates=False)
    ann = {}
    if usar_anotaciones:
        try:
            ann = load_annotations(default_annotations_path(raw_root))
        except Exception as exc:                     # pragma: no cover
            if verbose:
                print("  (sin anotaciones: %s)" % exc, flush=True)
    if verbose:
        print(f"dataset {Path(raw_root).name}: {len(ds.shots)} golpes, "
              f"{ds.duplicate_folder_count} carpetas duplicadas excluidas, "
              f"{len(ds.skipped_folders)} carpetas ilegibles, "
              f"{len(ann)} anotaciones", flush=True)
    out: list[ShotRecord] = []
    for sh in ds.shots:
        fs = float(sh.fs or sh.hammer.fs or sh.geo.fs)
        if fs <= 0:
            continue
        ham = load_signal(sh.hammer, apply_invert=True).astype(np.float64)
        geo = load_signal(sh.geo, apply_invert=True).astype(np.float64)
        if ham.size < 32 or geo.size < 32:
            continue
        a = ann.get(sh.shot_id)
        if a is not None:
            src = (a.source or "").lower()
            validacion = "usuario" if src.startswith("manual") else "software"
            trigger_s = float(a.trigger_s)
            geo_flip = bool(a.geo_flip)
            aceptado = bool(a.accepted)
            dist_ann = float(a.distance_m) if a.distance_m else None
        else:
            validacion = "sin_anotar"
            trigger_s = float(detect_hammer_trigger(ham, fs)) / fs
            geo_flip = False
            aceptado = True
            dist_ann = None
        if geo_flip:
            geo = -geo
        dist, fuente, conflicto = resolve_distance(sh.folder_name, float(sh.distance_m), dist_ann)
        out.append(ShotRecord(
            shot_id=sh.shot_id, folder=sh.folder_name, distance_m=dist,
            fs=fs, hammer=ham, geo=geo, trigger_s=trigger_s,
            validacion=validacion, aceptado_usuario=aceptado, geo_flip=geo_flip,
            distancia_anotada=dist_ann, distancia_discover=float(sh.distance_m),
            distancia_fuente=fuente, distancia_conflicto=conflicto,
        ))
    if verbose:
        import collections
        c = collections.Counter(s.validacion for s in out)
        print("  procedencia de la validacion: %s | rechazados por el usuario: %d"
              % (dict(c), sum(not s.aceptado_usuario for s in out)), flush=True)
        conf = [s for s in out if s.distancia_conflicto]
        if conf:
            agg: dict = {}
            for s in conf:
                agg.setdefault(s.folder, [0, s.distancia_discover, s.distance_m, s.distancia_fuente])
                agg[s.folder][0] += 1
            print("  distancia corregida por mayoria en %d golpes (%d carpetas):"
                  % (len(conf), len(agg)), flush=True)
            for f, (n, dd, dr, src) in sorted(agg.items()):
                if abs(dd - dr) > 0.51:
                    print("     %-40s n=%-3d %.0f m -> %.0f m  (gana: %s)"
                          % (f, n, dd, dr, src), flush=True)
    return out


def by_offset(shots: list[ShotRecord]) -> dict[float, list[ShotRecord]]:
    """Agrupa por distancia. Las repeticiones del MISMO offset son las unicas
    que despues se pueden realinear entre si."""
    groups: dict[float, list[ShotRecord]] = {}
    for s in shots:
        groups.setdefault(float(s.distance_m), []).append(s)
    return dict(sorted(groups.items()))


def summarize(shots: list[ShotRecord]) -> None:
    g = by_offset(shots)
    fss = sorted({s.fs for s in shots})
    print(f"  offsets: {len(g)} ({min(g):.0f}-{max(g):.0f} m) | fs presentes: {fss}")
    print(f"  golpes por offset: min {min(len(v) for v in g.values())}, "
          f"max {max(len(v) for v in g.values())}, total {len(shots)}")
    for d, v in g.items():
        ns = sorted({s.geo.size for s in v})
        print(f"    {d:5.1f} m  n={len(v):3d}  fs={sorted({s.fs for s in v})}  "
              f"largos={ns[:3]}{'...' if len(ns) > 3 else ''}")


if __name__ == "__main__":
    import time
    t0 = time.time()
    shots = load_shots()
    print(f"cargados en {time.time()-t0:.1f} s")
    summarize(shots)
