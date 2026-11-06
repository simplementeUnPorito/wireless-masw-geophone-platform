"""Bloque F (prioritario): reproducibilidad de c(f) por remuestreo de golpes.

Se rehace TODO el pipeline (apilado -> mute -> imagen -> picker) sobre subsets
de golpes, y se mide la dispersion de c(f) entre repeticiones.

Dos esquemas:
  bootstrap   remuestreo con reposicion dentro de cada offset
  loo         leave-one-out por offset: se quita un offset entero (mide cuanto
              depende el resultado de un solo punto del tendido)

Criterio: una cresta mas fina pero inestable NO gana. La metrica que manda es
la desviacion de c(f) entre repeticiones, no el contraste de una sola corrida.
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

from shots import load_shots, by_offset                        # noqa: E402
from prep import (to_common_grid, shot_qc, robust_reference,    # noqa: E402
                  reject_outliers, polarity_signs, fine_align_same_offset)
import stacks, imaging, metrics, mute as mute_mod, picking      # noqa: E402
from geophone_scope.masw_dispersion import common_finite_window # noqa: E402
from build_gathers import PRESETS                               # noqa: E402

from rutas_bench import CACHE
FGRID = np.arange(6.0, 50.01, 0.5)
CGRID = np.arange(40.0, 300.01, 1.0)
DX, APERTURE = 2.0, 40.0
RES = metrics.resolvable_mask(FGRID, CGRID, DX, APERTURE)


def prepare(preset="core", align="fine", verbose=True):
    """QC + alineacion una sola vez. Devuelve, por offset, las trazas aceptadas."""
    fs, t0, t1, fs_ok = PRESETS[preset]
    shots = [s for s in load_shots(verbose=verbose) if s.aceptado_usuario]
    if fs_ok is not None:
        shots = [s for s in shots if s.fs in fs_ok]
    n_t = int(round((t1 - t0) * fs))
    tgrid = t0 + np.arange(n_t) / fs
    util = (tgrid >= -0.10) & (tgrid <= min(t1, 1.6))
    per_off = {}
    for d, g in by_offset(shots).items():
        traces, _, _ = to_common_grid(g, fs, t0, t1)
        traces = traces * polarity_signs(traces, robust_reference(traces))[:, None]
        ref = robust_reference(traces)
        rows = []
        for i in range(traces.shape[0]):
            r = shot_qc(traces[i], tgrid, fs, ref)
            r["cobertura_util"] = float(np.isfinite(traces[i][util]).mean())
            rows.append(r)
        keep, _ = reject_outliers(rows)
        if keep.sum() < 3:
            continue
        acc = traces[keep]
        if align == "fine":
            acc, _ = fine_align_same_offset(acc, fs, tgrid)
        per_off[float(d)] = acc
    if verbose:
        print("preparado: %d offsets, %d golpes aceptados"
              % (len(per_off), sum(v.shape[0] for v in per_off.values())), flush=True)
    return per_off, tgrid, fs


def build_from(per_off, tgrid, fs, stack, *, rng=None, drop_offset=None,
               frac=1.0):
    """Arma un gather remuestreando golpes dentro de cada offset."""
    offs = sorted(k for k in per_off if k != drop_offset)
    G = np.full((len(offs), tgrid.size), np.nan)
    fn = stacks.REGISTRY[stack]
    for i, d in enumerate(offs):
        tr = per_off[d]
        n = tr.shape[0]
        if rng is not None:
            k = max(3, int(round(frac * n)))
            idx = rng.integers(0, n, size=k)
            tr = tr[idx]
        G[i] = fn(tr, tgrid=tgrid)
    return G, np.array(offs, float)


def one_run(G, offs, tgrid, fs, mute_name, imaging_name, picker_name):
    if mute_name != "off":
        mask = mute_mod.build_mask(tgrid, offs, **mute_mod.PRESETS[mute_name])
        G = mute_mod.apply_mask(G, mask)
    t, m = common_finite_window(tgrid, G, t_min=0.0)
    if t.size < 64:
        return None, None
    A = imaging.REGISTRY[imaging_name](m.T, offs, fs, CGRID, FGRID)
    r = picking.REGISTRY[picker_name](A, FGRID, CGRID, RES)
    return A, r


def run(configs, n_boot=25, preset="core", align="fine", seed=0, verbose=True):
    per_off, tgrid, fs = prepare(preset, align, verbose=verbose)
    rng = np.random.default_rng(seed)
    results = {}
    for cfg in configs:
        name = "%s|%s|%s|%s" % (cfg["stack"], cfg["mute"], cfg["imaging"], cfg["picker"])
        t0 = time.time()
        # corrida completa de referencia
        G, offs = build_from(per_off, tgrid, fs, cfg["stack"])
        A_full, r_full = one_run(G, offs, tgrid, fs, cfg["mute"], cfg["imaging"], cfg["picker"])
        curves = []
        for _ in range(n_boot):
            Gb, ob = build_from(per_off, tgrid, fs, cfg["stack"], rng=rng)
            _, rb = one_run(Gb, ob, tgrid, fs, cfg["mute"], cfg["imaging"], cfg["picker"])
            if rb is not None:
                curves.append(rb)
        # leave-one-out por offset
        loo = []
        for d in sorted(per_off):
            Gl, ol = build_from(per_off, tgrid, fs, cfg["stack"], drop_offset=d)
            _, rl = one_run(Gl, ol, tgrid, fs, cfg["mute"], cfg["imaging"], cfg["picker"])
            if rl is not None:
                loo.append(rl)
        B = np.array(curves) if curves else np.zeros((0, FGRID.size))
        L = np.array(loo) if loo else np.zeros((0, FGRID.size))
        with np.errstate(all="ignore"):
            med = np.nanmedian(B, axis=0) if B.size else np.full(FGRID.size, np.nan)
            std = np.nanstd(B, axis=0) if B.size else np.full(FGRID.size, np.nan)
            madv = (np.nanmedian(np.abs(B - med[None, :]), axis=0) * 1.4826
                    if B.size else np.full(FGRID.size, np.nan))
            p16 = np.nanpercentile(B, 16, axis=0) if B.size else np.full(FGRID.size, np.nan)
            p84 = np.nanpercentile(B, 84, axis=0) if B.size else np.full(FGRID.size, np.nan)
            loo_std = np.nanstd(L, axis=0) if L.size else np.full(FGRID.size, np.nan)
        band = (FGRID >= 12) & (FGRID <= 30)
        mm = metrics.image_metrics(A_full, FGRID, CGRID, dx=DX, aperture=APERTURE)
        results[name] = dict(
            cfg=cfg, fgrid=FGRID, r_full=r_full, med=med, std=std, mad=madv,
            p16=p16, p84=p84, loo_std=loo_std, n_boot=int(B.shape[0]),
            resumen={
                "stack": cfg["stack"], "mute": cfg["mute"],
                "imaging": cfg["imaging"], "picker": cfg["picker"],
                "c_12_30Hz": float(np.nanmedian(r_full[band])),
                "boot_std_med": float(np.nanmedian(std[band])),
                "boot_mad_med": float(np.nanmedian(madv[band])),
                "boot_ci68_ancho": float(np.nanmedian((p84 - p16)[band])),
                "loo_std_med": float(np.nanmedian(loo_std[band])),
                "peak_bg": mm.get("peak_bg", np.nan),
                "ridge_fwhm_ms": mm.get("ridge_fwhm_ms", np.nan),
                "contraste": mm.get("contraste", np.nan),
                "pick_suavidad": picking.curve_metrics(r_full, FGRID)["pick_suavidad"],
                "runtime_total_s": round(time.time() - t0, 1),
            })
        if verbose:
            s = results[name]["resumen"]
            print("%-42s c=%6.1f  boot_std=%6.2f  loo_std=%6.2f  pk/bg=%6.1f  "
                  "fwhm=%5.1f  suav=%7.2f  %5.1fs"
                  % (name, s["c_12_30Hz"], s["boot_std_med"], s["loo_std_med"],
                     s["peak_bg"], s["ridge_fwhm_ms"], s["pick_suavidad"],
                     s["runtime_total_s"]), flush=True)
    return results


def save(results, tag="boot"):
    rows = [r["resumen"] for r in results.values()]
    cols = sorted({k for r in rows for k in r})
    order = ["stack", "mute", "imaging", "picker"]
    cols = order + [c for c in cols if c not in order]
    with open(CACHE / ("%s.csv" % tag), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    arrs = {}
    for name, r in results.items():
        k = name.replace("|", "__").replace(".", "")
        for f in ("r_full", "med", "std", "mad", "p16", "p84", "loo_std"):
            arrs["%s___%s" % (k, f)] = r[f]
    np.savez_compressed(CACHE / ("%s.npz" % tag), fgrid=FGRID, **arrs)
    json.dump(rows, open(CACHE / ("%s.json" % tag), "w"), indent=1)
    print("-> cache/%s.csv" % tag)


if __name__ == "__main__":
    cfgs = []
    for img in ["park", "pws_mu1", "pws_mu2", "hrlrt", "cwt_stockwell"]:
        for pk in ["dp", "kalman"]:
            cfgs.append(dict(stack="mean", mute="pre", imaging=img, picker=pk))
    for st in ["median", "trimmed20", "corr_w", "pws1"]:
        cfgs.append(dict(stack=st, mute="pre", imaging="pws_mu1", picker="dp"))
    res = run(cfgs, n_boot=25)
    save(res)
