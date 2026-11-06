"""Ablation study: que aporta cada bloque, medido de a un factor por vez.

Baseline = lo que hace la app hoy: trigger sin alineacion fina, apilado por
media, sin mute, imagen Park/FFT, picker de maximo por frecuencia.

Desde ese baseline se varia UN bloque por vez. Eso mide la contribucion
marginal de cada bloque y evita el producto cartesiano completo, que seria de
miles de celdas y no mas informativo.

Salida: cache/bench.csv y cache/bench.json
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

import imaging, metrics, mute as mute_mod, picking, stacks   # noqa: E402
from geophone_scope.masw_dispersion import common_finite_window  # noqa: E402

from rutas_bench import CACHE
FGRID = np.arange(6.0, 50.01, 0.5)
CGRID = np.arange(40.0, 300.01, 1.0)
DX, APERTURE = 2.0, 40.0
RES = metrics.resolvable_mask(FGRID, CGRID, DX, APERTURE)

BASELINE = dict(preset="core", align="trigger", stack="mean", mute="off",
                imaging="park", picker="simple")

VARIANTS = {
    "align": ["trigger", "fine"],
    "stack": list(stacks.REGISTRY),
    "mute": list(mute_mod.PRESETS),
    "imaging": list(imaging.REGISTRY),
    "picker": list(picking.REGISTRY),
    "preset": ["core", "largo"],
}

_gathers: dict = {}
_img_cache: dict = {}


def gather_for(preset, align, stack):
    if preset not in _gathers:
        d = np.load(CACHE / ("gathers_%s.npz" % preset))
        _gathers[preset] = d
    d = _gathers[preset]
    key = "%s|%s" % (align, stack)
    G = d[key]
    return G, d["offsets"], d["tgrid"], float(d["fs"])


def image_for(cfg):
    key = (cfg["preset"], cfg["align"], cfg["stack"], cfg["mute"], cfg["imaging"])
    if key in _img_cache:
        return _img_cache[key]
    G, off, tg, fs = gather_for(cfg["preset"], cfg["align"], cfg["stack"])
    if cfg["mute"] != "off":
        mask = mute_mod.build_mask(tg, off, **mute_mod.PRESETS[cfg["mute"]])
        G = mute_mod.apply_mask(G, mask)
    t, m = common_finite_window(tg, G, t_min=0.0)
    if t.size < 64:
        return None
    u = m.T
    t0 = time.time()
    A = imaging.REGISTRY[cfg["imaging"]](u, off, fs, CGRID, FGRID)
    dt = time.time() - t0
    _img_cache[key] = (A, off, fs, dt, float(t[-1] - t[0]))
    return _img_cache[key]


def run_cfg(cfg):
    got = image_for(cfg)
    if got is None:
        return None
    A, off, fs, dt, dur = got
    row = dict(cfg)
    row.update(metrics.image_metrics(A, FGRID, CGRID, dx=DX, aperture=APERTURE))
    r = picking.REGISTRY[cfg["picker"]](A, FGRID, CGRID, RES)
    row.update(picking.curve_metrics(r, FGRID))
    band = (FGRID >= 12) & (FGRID <= 30) & np.isfinite(r)
    row["c_12_30Hz"] = float(np.median(r[band])) if band.any() else np.nan
    row["runtime_img_s"] = round(dt, 3)
    row["ventana_s"] = round(dur, 2)
    row["n_canales"] = int(off.size)
    return row, r


def main():
    rows, curves = [], {}
    seen = set()
    configs = [dict(BASELINE)]
    for block, opts in VARIANTS.items():
        for o in opts:
            c = dict(BASELINE)
            c[block] = o
            configs.append(c)
    for cfg in configs:
        k = tuple(sorted(cfg.items()))
        if k in seen:
            continue
        seen.add(k)
        out = run_cfg(cfg)
        if out is None:
            continue
        row, r = out
        rows.append(row)
        curves["|".join("%s=%s" % (a, b) for a, b in sorted(cfg.items()))] = r
        print("%-6s %-8s %-10s %-13s %-15s %-11s  c=%6.1f  pk/bg=%6.1f  fwhm=%5.1f  "
              "suav=%7.2f  %5.2fs" % (
                  cfg["preset"], cfg["align"], cfg["stack"], cfg["mute"], cfg["imaging"],
                  cfg["picker"], row.get("c_12_30Hz", np.nan), row.get("peak_bg", np.nan),
                  row.get("ridge_fwhm_ms", np.nan), row.get("pick_suavidad", np.nan),
                  row["runtime_img_s"]), flush=True)
    cols = sorted({k for r in rows for k in r})
    order = ["preset", "align", "stack", "mute", "imaging", "picker"]
    cols = order + [c for c in cols if c not in order]
    with open(CACHE / "bench.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    json.dump({"baseline": BASELINE, "fgrid": FGRID.tolist(), "cgrid": CGRID.tolist(),
               "n_configs": len(rows)}, open(CACHE / "bench.json", "w"), indent=1)
    np.savez_compressed(CACHE / "bench_curves.npz", fgrid=FGRID, **curves)
    print("\n%d configuraciones -> cache/bench.csv" % len(rows))
    return rows


if __name__ == "__main__":
    main()
