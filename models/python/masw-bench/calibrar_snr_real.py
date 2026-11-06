"""Calibra ``snr_min`` por transformada y ancho usando solamente dato real.

El umbral NO se elige por score, error de inversion ni profundidad alcanzada.
Esas cantidades mejoran artificialmente cuando se borran los puntos dificiles.
En cambio, esta calibracion usa dos criterios declarados antes de mirar el
resultado:

1. soporte: el DP debe encontrar la misma cresta en dos mitades disjuntas de
   los golpes, dentro de media resolucion (FWHM) de la transformada;
2. cobertura: aun si un umbral separa bien, debe conservar como minimo el 90 %
   de las filas resolubles de la banda de inversion.

Se toma el percentil 5 del contraste pico/fondo de las filas reproducibles y
se lo limita por el mayor umbral compatible con la cobertura prefijada. Como
``pico_fondo`` depende de la imagen y no de la curva elegida, el resultado es
comun a ``dp_censurado`` y a todos los pickers hibridos de ``picking_kf``.
Morlet se calibra por separado para cada numero de ciclos usado en el benchmark,
porque ese ancho cambia la escala del contraste.

Ejemplo
-------
python calibrar_snr_real.py --splits 4
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

import adversarial as adv
import picking
import picking_kf as pkf
import pipeline as pl
import stacks


HERE = Path(__file__).resolve().parent
from rutas_bench import CACHE

DEFAULT_JSON = CACHE / "snr_min_real.json"
DEFAULT_CSV = CACHE / "snr_min_real_frecuencias.csv"


def _split_gathers(per_offset, tgrid, stack, rng):
    """Dos gathers independientes, sin reposicion ni golpes compartidos."""
    offsets = np.asarray(sorted(per_offset), float)
    ga = np.full((offsets.size, tgrid.size), np.nan)
    gb = np.full_like(ga, np.nan)
    fn = stacks.REGISTRY[stack]
    for i, offset in enumerate(offsets):
        shots = np.asarray(per_offset[float(offset)])
        if shots.shape[0] < 4:
            raise ValueError("se requieren al menos 4 golpes por offset")
        order = rng.permutation(shots.shape[0])
        # Si n es impar, alternar que mitad recibe el golpe adicional evita
        # favorecer sistematicamente una de las dos replicas.
        cut = shots.shape[0] // 2
        if shots.shape[0] % 2 and rng.integers(2):
            cut += 1
        ga[i] = fn(shots[order[:cut]], tgrid=tgrid)
        gb[i] = fn(shots[order[cut:]], tgrid=tgrid)
    return ga, gb, offsets


def _ridge_quality(A, mask, *, lam=0.002, max_jump=15.0):
    curve = picking.pick_dp(A, pl.FG, pl.CG, mask,
                            lam=float(lam), max_jump=float(max_jump))
    return curve, pkf.metricas_fila(A, pl.FG, pl.CG, mask, curva=curve)


def calibrate_threshold(contrast, supported, valid, *,
                        target_coverage=0.90, support_quantile=0.05):
    """Umbral sin optimizar ninguna metrica que mejore por censura.

    ``coverage_cap`` usa el percentil inferior de *todas* las filas validas.
    Por construccion, el umbral recomendado nunca puede borrar mas que
    ``1-target_coverage`` de la banda resoluble.
    """
    contrast = np.asarray(contrast, float)
    supported = np.asarray(supported, bool)
    valid = np.asarray(valid, bool) & np.isfinite(contrast)
    stable = contrast[valid & supported]
    all_rows = contrast[valid]
    if stable.size < 5:
        raise ValueError("menos de 5 frecuencias con soporte reproducible")
    if all_rows.size < 5:
        raise ValueError("menos de 5 frecuencias resolubles")
    evidence = float(np.quantile(stable, support_quantile, method="linear"))
    # method='lower' vuelve conservadora la discretizacion: con empates puede
    # conservar mas cobertura, nunca menos que la declarada.
    cap = float(np.quantile(all_rows, 1.0 - target_coverage, method="lower"))
    threshold = min(evidence, cap)
    # pico/mediana >= 1 por definicion. Un umbral <= 1 no censura nada y se
    # representa como 0, que es la convencion de desactivado de _censurar.
    if threshold <= 1.0 + 1e-12:
        threshold = 0.0
    return threshold, evidence, cap


def _block_bootstrap_ci(contrast, supported, valid, *, target_coverage,
                        support_quantile, seed, n_boot=2000, block=5):
    """IC descriptivo que respeta parcialmente la correlacion en frecuencia."""
    idx = np.flatnonzero(valid & np.isfinite(contrast))
    if idx.size < block or n_boot <= 0:
        return [np.nan, np.nan]
    rng = np.random.default_rng(seed)
    vals = []
    starts = np.arange(max(1, idx.size - block + 1))
    for _ in range(int(n_boot)):
        sampled = []
        while len(sampled) < idx.size:
            start = int(rng.choice(starts))
            sampled.extend(idx[start:start + block])
        sampled = np.asarray(sampled[:idx.size], int)
        try:
            t, _, _ = calibrate_threshold(
                contrast[sampled], supported[sampled],
                np.ones(sampled.size, bool),
                target_coverage=target_coverage,
                support_quantile=support_quantile,
            )
        except ValueError:
            continue
        vals.append(t)
    return ([float(x) for x in np.quantile(vals, [0.025, 0.975])]
            if vals else [np.nan, np.nan])


def _picker_coverages(A, mask, valid, threshold):
    """Audita el efecto del gate en cada familia, sin inversion ni score."""
    out = {}
    for name in ("dp_censurado", "dp_kf_rts", "kf_prior_dp", "dp_multipico"):
        params = dict(adv.PARAMS_PICKER[name])
        coverages = {}
        for label, snr in (("sin_gate", 0.0), ("calibrado", threshold),
                           ("legado_sintetico", 3.0)):
            curve = pl.PICKERS[name](
                A, pl.FG, pl.CG, mask, **{**params, "snr_min": float(snr)})
            coverages[label] = round(
                float(np.sum(valid & np.isfinite(curve)) / max(valid.sum(), 1)), 6)
        out[name] = coverages
    return out


def calibrate_transform(transform, cfg, per, tg, fs, *, tx_params=None, splits, seed,
                        target_coverage, reproducibility_min,
                        support_quantile):
    full_g, offsets = adv._construir_gather(per, tg, cfg)
    mask, _, _ = pl.mascara_resoluble(offsets)
    tx_params = dict(tx_params or {})
    full_cfg = {**cfg, "transformada": transform,
                **{"param_%s" % k: v for k, v in tx_params.items()}}
    full_A = adv._imagen(full_g, offsets, tg, fs, full_cfg)
    _full_curve, full_q = _ridge_quality(full_A, mask)

    agree = np.zeros(pl.FG.size, int)
    eligible = np.zeros(pl.FG.size, int)
    for split in range(int(splits)):
        rng = np.random.default_rng(int(seed) + 1009 * split)
        ga, gb, split_offsets = _split_gathers(
            per, tg, cfg.get("stack", "mean"), rng)
        aa = adv._imagen(ga, split_offsets, tg, fs, full_cfg)
        ab = adv._imagen(gb, split_offsets, tg, fs, full_cfg)
        ca, qa = _ridge_quality(aa, mask)
        cb, qb = _ridge_quality(ab, mask)
        finite = np.isfinite(ca) & np.isfinite(cb)
        eligible += finite
        # Dos estimaciones de una misma cresta son compatibles cuando sus
        # centros distan menos que media anchura cuadratica combinada. El piso
        # de dos celdas evita exigir precision sub-grilla a picos muy angostos.
        tol = np.maximum(2.0 * abs(float(pl.CG[1] - pl.CG[0])),
                         0.5 * np.hypot(qa["fwhm"], qb["fwhm"]))
        energetic = (qa["e_cresta"] >= 0.5) & (qb["e_cresta"] >= 0.5)
        agree += finite & energetic & (np.abs(ca - cb) <= tol)

    repro = np.divide(agree, eligible, out=np.zeros(pl.FG.size, float),
                      where=eligible > 0)
    band = ((pl.FG >= float(cfg.get("f_inv_min", 8.0))) &
            (pl.FG <= float(cfg.get("f_inv_max", 45.0))))
    resolvable_rows = mask.any(axis=1)
    contrast = np.asarray(full_q["pico_fondo"], float)
    valid = band & resolvable_rows & np.isfinite(contrast)
    supported = valid & (eligible >= int(splits)) & (repro >= reproducibility_min)
    threshold, evidence, cap = calibrate_threshold(
        contrast, supported, valid,
        target_coverage=target_coverage,
        support_quantile=support_quantile,
    )
    kept = valid & ((threshold <= 0) | (contrast >= threshold))
    kept_supported = supported & ((threshold <= 0) | (contrast >= threshold))
    result = {
        "snr_min": round(float(threshold), 6),
        "support_percentile": round(float(evidence), 6),
        "coverage_cap": round(float(cap), 6),
        "coverage": round(float(kept.sum() / max(valid.sum(), 1)), 6),
        "supported_retention": round(
            float(kept_supported.sum() / max(supported.sum(), 1)), 6),
        "n_valid": int(valid.sum()),
        "n_supported": int(supported.sum()),
        "ci95_block_bootstrap": _block_bootstrap_ci(
            contrast, supported, valid,
            target_coverage=target_coverage,
            support_quantile=support_quantile,
            seed=seed + 7919,
        ),
    }
    result["picker_coverage"] = _picker_coverages(
        full_A, mask, valid, threshold)
    rows = []
    for i, freq in enumerate(pl.FG):
        rows.append({
            "transformada": transform,
            "n_cycles": tx_params.get("n_cycles", ""),
            "frecuencia_hz": float(freq),
            "resoluble_en_banda": int(valid[i]),
            "pico_fondo_full": float(contrast[i]) if np.isfinite(contrast[i]) else "",
            "pares_elegibles": int(eligible[i]),
            "reproducibilidad": round(float(repro[i]), 6),
            "soporte_reproducible": int(supported[i]),
            "conservada": int(kept[i]),
        })
    return result, rows


def run(args):
    transforms = list(dict.fromkeys(args.transforms))
    unknown = sorted(set(transforms) - set(pl.TRANSFORMADAS))
    if unknown:
        raise ValueError("transformadas desconocidas: %s" % ", ".join(unknown))
    cfg = {
        **adv.CFG_BASE,
        "sub": args.sub,
        "preset": args.preset,
        "align": args.align,
        "stack": args.stack,
        "f_inv_min": args.fmin,
        "f_inv_max": args.fmax,
    }
    per, tg, fs = adv._datos(cfg)
    jobs = []
    for transform in transforms:
        if transform == "cwt_morlet":
            jobs.extend((transform, {"n_cycles": float(n)})
                        for n in args.morlet_cycles)
        else:
            jobs.append((transform, {}))
    summary = {
        "schema": 1,
        "method": "split-half reproducibility + prespecified coverage cap",
        "common_to_pickers": [
            "dp_censurado", "dp_kf_rts", "kf_prior_dp", "dp_multipico"
        ],
        "config": {
            "preset": args.preset, "align": args.align, "stack": args.stack,
            "sub": args.sub, "fmin_hz": args.fmin, "fmax_hz": args.fmax,
            "splits": args.splits, "seed": args.seed,
            "target_coverage": args.target_coverage,
            "reproducibility_min": args.reproducibility_min,
            "support_quantile": args.support_quantile,
            "split_overlap": 0,
            # Los lambdas del registro esconden estos defaults. Se escriben
            # explicitamente porque cambiar n_cycles cambia la escala del
            # contraste y exige una calibracion nueva.
            "effective_transform_parameters": {
                "park": {},
                "cwt_stockwell": {
                    "method": "stockwell", "n_cycles": 6.0,
                    "top_energy_fraction": 0.15, "time_decimation": 2,
                },
                "cwt_morlet": {
                    "method": "morlet", "n_cycles_calibrated": args.morlet_cycles,
                    "top_energy_fraction": 0.15, "time_decimation": 2,
                },
            },
        },
        "transforms": {},
        "morlet_by_n_cycles": {},
    }
    all_rows = []
    for i, (transform, tx_params) in enumerate(jobs):
        result, rows = calibrate_transform(
            transform, cfg, per, tg, fs,
            tx_params=tx_params,
            splits=args.splits,
            seed=args.seed + 100003 * i,
            target_coverage=args.target_coverage,
            reproducibility_min=args.reproducibility_min,
            support_quantile=args.support_quantile,
        )
        if transform == "cwt_morlet":
            clave = "%g" % tx_params["n_cycles"]
            summary["morlet_by_n_cycles"][clave] = result
            # Mantener la clave historica como alias explicito del escenario
            # de seis ciclos, que es el que se cita en el informe.
            if float(tx_params["n_cycles"]) == 6.0:
                summary["transforms"][transform] = result
        else:
            summary["transforms"][transform] = result
        all_rows.extend(rows)
        etiqueta = (transform if not tx_params else
                    "%s[%g]" % (transform, tx_params["n_cycles"]))
        print("%-20s snr_min=%6.3f cobertura=%.3f soporte=%d/%d" % (
            etiqueta, result["snr_min"], result["coverage"],
            result["n_supported"], result["n_valid"]), flush=True)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8")
    args.rows.parent.mkdir(parents=True, exist_ok=True)
    with args.rows.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(all_rows[0]))
        writer.writeheader()
        writer.writerows(all_rows)
    print("JSON:", args.output)
    print("filas:", args.rows)
    return summary


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--transforms", nargs="+",
                   default=["park", "cwt_stockwell", "cwt_morlet"])
    p.add_argument("--morlet-cycles", nargs="+", type=float,
                   default=[4.0, 6.0, 8.0, 10.0],
                   help="anchos Morlet que reciben calibracion independiente")
    p.add_argument("--splits", type=int, default=4)
    p.add_argument("--seed", type=int, default=20260823)
    p.add_argument("--target-coverage", type=float, default=0.90)
    p.add_argument("--reproducibility-min", type=float, default=0.75)
    p.add_argument("--support-quantile", type=float, default=0.05)
    p.add_argument("--preset", default="largo")
    p.add_argument("--align", default="trigger")
    p.add_argument("--stack", default="mean", choices=sorted(stacks.REGISTRY))
    p.add_argument("--sub", default="22-42")
    p.add_argument("--fmin", type=float, default=8.0)
    p.add_argument("--fmax", type=float, default=45.0)
    p.add_argument("--output", type=Path, default=DEFAULT_JSON)
    p.add_argument("--rows", type=Path, default=DEFAULT_CSV)
    args = p.parse_args(argv)
    if args.splits < 2:
        p.error("--splits debe ser >= 2")
    if any(n <= 0 for n in args.morlet_cycles):
        p.error("--morlet-cycles debe contener valores positivos")
    if not 0.5 <= args.target_coverage <= 1.0:
        p.error("--target-coverage debe estar entre 0.5 y 1")
    if not 0.0 < args.reproducibility_min <= 1.0:
        p.error("--reproducibility-min debe estar en (0, 1]")
    if not 0.0 <= args.support_quantile < 0.5:
        p.error("--support-quantile debe estar en [0, 0.5)")
    return args


if __name__ == "__main__":
    run(parse_args())
