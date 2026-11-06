"""Bloques A+B+C: construye los gathers (alineacion x stack) y guarda el QC.

Dos presets, porque el dataset tiene dos regimenes de adquisicion:
  core  -> ventana corta, entran los 607 golpes (incluye los de 2929 Hz)
  largo -> ventana larga, solo los golpes de 1020 Hz (mediana 9,5 s
           post-trigger). Es el unico que permite mirar baja frecuencia.

Salida por preset:
  cache/gathers_<preset>.npz   una matriz (n_offsets, n_tiempo) por combinacion
  cache/qc_shots_<preset>.csv  QC golpe a golpe, con aceptado/rechazado y motivo
"""
from __future__ import annotations

import csv
import json
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from shots import load_shots, by_offset                       # noqa: E402
from prep import (to_common_grid, shot_qc, robust_reference,   # noqa: E402
                  reject_outliers, polarity_signs, fine_align_same_offset)
import stacks                                                  # noqa: E402

from rutas_bench import CACHE
CACHE.mkdir(exist_ok=True)

PRESETS = {
    # nombre: (fs, t0, t1, fs_permitidas)
    "core": (1020.0, -0.20, 1.80, None),
    "largo": (1020.0, -0.20, 8.00, {1020.0}),
}


def build(preset: str = "core", align_modes=("trigger", "fine"),
          stack_names=None, verbose=True, shots=None):
    fs, t0, t1, fs_ok = PRESETS[preset]
    stack_names = list(stack_names or stacks.REGISTRY)
    t_start = time.time()
    if shots is None:
        shots = load_shots(verbose=verbose)
    used = [s for s in shots if (fs_ok is None or s.fs in fs_ok)]
    n_user_rej = sum(1 for s in used if not s.aceptado_usuario)
    used = [s for s in used if s.aceptado_usuario]
    groups = by_offset(used)
    offsets = np.array(sorted(groups))
    n_t = int(round((t1 - t0) * fs))
    tgrid = t0 + np.arange(n_t) / fs
    util = (tgrid >= -0.10) & (tgrid <= min(t1, 1.6))   # ventana que exige cobertura

    if verbose:
        print("\n=== preset %s: fs=%g Hz, t=[%.2f, %.2f] s, %d golpes "
              "(%d excluidos por el usuario) ===" % (preset, fs, t0, t1, len(used), n_user_rej),
              flush=True)

    out = {("%s|%s" % (a, s)): np.full((offsets.size, n_t), np.nan)
           for a in align_modes for s in stack_names}
    qc_rows: list[dict] = []
    n_acc = n_rej = 0

    for oi, d in enumerate(offsets):
        g = groups[d]
        traces, _, meta = to_common_grid(g, fs, t0, t1)
        ref0 = robust_reference(traces)
        signs = polarity_signs(traces, ref0)
        traces = traces * signs[:, None]
        ref = robust_reference(traces)
        rows = []
        for i in range(traces.shape[0]):
            r = shot_qc(traces[i], tgrid, fs, ref)
            r["cobertura_util"] = float(np.isfinite(traces[i][util]).mean())
            rows.append(r)
        keep, reasons = reject_outliers(rows)
        for i, r in enumerate(rows):
            r.update({"distance_m": d, "shot_id": meta[i]["shot_id"],
                      "folder": meta[i]["folder"], "fs_orig": meta[i]["fs_orig"],
                      "validacion": g[i].validacion,
                      "distancia_fuente": g[i].distancia_fuente,
                      "polaridad": int(signs[i]), "geo_flip": int(g[i].geo_flip),
                      "aceptado": bool(keep[i]), "motivo": reasons[i],
                      "trigger_s": meta[i]["trigger_s"]})
            qc_rows.append(r)
        n_acc += int(keep.sum()); n_rej += int((~keep).sum())
        if keep.sum() < 2:
            if verbose:
                print("  %5.1f m: solo %d aceptados, se omite" % (d, keep.sum()), flush=True)
            continue
        acc = traces[keep]
        aligned, shifts = fine_align_same_offset(acc, fs, tgrid)
        for a in align_modes:
            src = acc if a == "trigger" else aligned
            for sname in stack_names:
                out["%s|%s" % (a, sname)][oi] = stacks.REGISTRY[sname](src, tgrid=tgrid)
        if verbose:
            nu = sum(1 for i, s in enumerate(g) if keep[i] and s.validacion == "usuario")
            print("  %5.1f m: %3d/%3d aceptados (%d tuyos, %d del software) | "
                  "jitter %.2f ms | SNR med %.1f dB"
                  % (d, keep.sum(), len(g), nu, int(keep.sum()) - nu,
                     float(np.std(shifts) * 1000),
                     float(np.median([r["snr_db"] for r in rows]))), flush=True)

    np.savez_compressed(CACHE / ("gathers_%s.npz" % preset),
                        offsets=offsets, tgrid=tgrid, fs=fs, **out)
    cols = sorted({k for r in qc_rows for k in r})
    with open(CACHE / ("qc_shots_%s.csv" % preset), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(qc_rows)
    json.dump({"preset": preset, "fs": fs, "t0": t0, "t1": t1,
               "n_offsets": int(offsets.size), "aceptados": n_acc, "rechazados": n_rej,
               "excluidos_por_usuario": n_user_rej, "combinaciones": sorted(out)},
              open(CACHE / ("gathers_%s_meta.json" % preset), "w"), indent=1)
    if verbose:
        print("  total: %d aceptados, %d rechazados (%.1f%%) | %d gathers | %.1f s"
              % (n_acc, n_rej, 100 * n_rej / max(1, n_acc + n_rej), len(out),
                 time.time() - t_start), flush=True)
    return out, offsets, tgrid


if __name__ == "__main__":
    sh = load_shots(verbose=True)
    for p in PRESETS:
        build(p, shots=sh)
