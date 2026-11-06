"""PRIORIDAD 3: atacar c(f) -> Vs(z), el eslabon debil del pipeline.

Corre, sobre las curvas de bootstrap del dato REAL:

  1. numero de capas          3, 4, 5, 6, 7
  2. monotono contra libre    el supuesto se declara y se mide lo que cuesta
  3. fundamental / M0+M1      y M0+M1+M2 si el modo 2 es identificable
  4. regularizacion de Occam  lam_reg = 0, 0.2, 1.0, 5.0  (curva L)
  5. semillas multiples       la no unicidad, separada del ruido del dato

Y para cada una devuelve la banda COMPLETA de Vs(z) por percentiles, con la
varianza descompuesta en "ruido del dato" contra "no unicidad", mas la
profundidad hasta la cual la banda es realmente mas angosta que la banda a
priori del optimizador.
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

import curvas_boot as cbo                                      # noqa: E402
import inversion_bandas as ib                                  # noqa: E402

from rutas_bench import CACHE

BASE = dict(preset="largo", align="trigger", stack="mean", mute="vel",
            blanqueo="off", polaridad="off")

# Los dos finalistas del benchmark, mas park que es 1000 veces mas barato y
# fue el mejor en desajuste. Se corren los tres para no atar la conclusion
# sobre inversion a una sola transformada.
PIPELINES = [
    dict(BASE, transformada="cwt_stockwell", picker="dp", modos=3, sub="22-42"),
    dict(BASE, transformada="cwt_stockwell", picker="dp", modos=3, sub="22-46"),
    dict(BASE, transformada="park", picker="dp", modos=3, sub="22-42"),
    dict(BASE, transformada="park", picker="dp", modos=3, sub="18-46"),
]


def configuraciones_inversion():
    cfgs = []
    for n in (3, 4, 5, 6, 7):
        cfgs.append({"nombre": "capas=%d monotono" % n, "n_capas": n, "monotono": True})
    cfgs.append({"nombre": "capas=5 LIBRE", "n_capas": 5, "monotono": False})
    cfgs.append({"nombre": "capas=4 LIBRE", "n_capas": 4, "monotono": False})
    for lr in (0.2, 1.0, 5.0):
        cfgs.append({"nombre": "capas=5 reg=%.1f" % lr, "n_capas": 5, "monotono": True,
                     "lam_reg": lr})
    cfgs.append({"nombre": "M0+M1 capas=5", "n_capas": 5, "monotono": True, "modos": (0, 1)})
    cfgs.append({"nombre": "M0+M1 capas=6", "n_capas": 6, "monotono": True, "modos": (0, 1)})
    cfgs.append({"nombre": "M0+M1+M2 capas=6", "n_capas": 6, "monotono": True,
                 "modos": (0, 1, 2)})
    return cfgs


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-boot", type=int, default=24)
    ap.add_argument("--n-seeds", type=int, default=5)
    ap.add_argument("--solo", default=None, help="subcadena para filtrar pipelines")
    a = ap.parse_args()

    t_ini = time.time()
    todas = []
    for cfg in PIPELINES:
        etiqueta = "%s|%s|%s" % (cfg["transformada"], cfg["sub"], cfg["picker"])
        if a.solo and a.solo not in etiqueta:
            continue
        print("\n" + "=" * 100, flush=True)
        print("PIPELINE  %s" % etiqueta, flush=True)
        print("=" * 100, flush=True)
        try:
            d = cbo.generar(cfg, n_boot=a.n_boot, n_modos=3, verbose=True)
        except Exception as exc:                               # noqa: BLE001
            print("   FALLO la generacion de curvas: %s" % exc, flush=True)
            continue
        curvas = np.asarray(d["curvas"], float)
        if curvas.shape[0] < 4:
            print("   solo %d curvas de bootstrap: no alcanza" % curvas.shape[0], flush=True)
            continue
        fg, listas, base_l, m_inv = cbo.preparar_para_inversion(d, n_modos=3)
        n_pts = int(np.sum(m_inv))
        lam_max = float(np.nanmax(np.asarray(d["base"], float)[0][m_inv]
                                  / np.maximum(fg[m_inv], 1e-9))) if n_pts else np.nan
        print("   %d puntos invertibles | lambda_max usada %.1f m | z soporte %.1f m"
              % (n_pts, lam_max, lam_max / 2), flush=True)
        if n_pts < 6:
            print("   menos de 6 puntos: se saltea", flush=True)
            continue

        # cuantos modos superiores son realmente identificables en el dato
        n_mod_ok = 1
        for k in (1, 2):
            if curvas.shape[1] > k:
                pts = int(np.sum(np.isfinite(np.asarray(base_l[k]))
                                 if k < len(base_l) else []))
                cob = np.mean(np.isfinite(curvas[:, k, :][:, m_inv]), axis=None)
                print("   modo %d: %.0f%% de los puntos del tramo tienen valor" % (k, 100 * cob),
                      flush=True)
                if cob > 0.7:
                    n_mod_ok = k + 1
        print("   modos identificables: %d" % n_mod_ok, flush=True)

        zq = np.linspace(0.2, max(lam_max / 2.0, 2.0), 50)
        cfgs_inv = [c for c in configuraciones_inversion()
                    if len(c.get("modos", (0,))) <= n_mod_ok]
        saltadas = [c["nombre"] for c in configuraciones_inversion()
                    if len(c.get("modos", (0,))) > n_mod_ok]
        if saltadas:
            print("   se saltean por modos no identificables: %s" % ", ".join(saltadas),
                  flush=True)
        filas = ib.comparar_configuraciones(fg, listas, zq, cfgs_inv, n_seeds=a.n_seeds)
        ib.tabla(filas)
        for f in filas:
            f["pipeline"] = etiqueta
            f["n_puntos"] = n_pts
            f["lambda_max"] = round(lam_max, 2)
            f["z_soporte"] = round(lam_max / 2, 2)
            f["n_boot"] = int(curvas.shape[0])
        todas.extend(filas)
        # bandas completas de este pipeline, para las figuras
        np.savez_compressed(
            CACHE / ("bandas_%s.npz" % etiqueta.replace("|", "_")),
            zq=zq,
            **{("%s__%s" % (f["nombre"].replace(" ", "_"), k)): v
               for f in filas if f.get("estado") == "ok"
               for k, v in f["_banda"].items() if isinstance(v, np.ndarray)})

    # ------------------------------------------------------------------ csv
    ok = [f for f in todas if f.get("estado") == "ok"]
    if ok:
        cols = [c for c in ok[0] if not c.startswith("_")]
        p = CACHE / "inversion_bandas.csv"
        with open(p, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["pipeline"] + [c for c in cols if c != "pipeline"],
                               extrasaction="ignore")
            w.writeheader()
            for f in ok:
                w.writerow({c: f.get(c, "") for c in w.fieldnames})
        print("\n-> %s  (%d filas)" % (p, len(ok)), flush=True)

        print("\n" + "=" * 112, flush=True)
        print("RANKING GLOBAL por profundidad informativa (banda mas angosta que la a priori)",
              flush=True)
        print("=" * 112, flush=True)
        print("%-26s %-24s %8s %7s %9s %7s" %
              ("pipeline", "configuracion", "misfit%", "CV%", "z_inf[m]", "%dato"), flush=True)
        for f in sorted(ok, key=lambda x: -(x["z_informativa_m"]
                                            if np.isfinite(x["z_informativa_m"]) else -1))[:25]:
            print("%-26s %-24s %8.2f %7.1f %9s %7.0f" %
                  (f["pipeline"][:26], f["nombre"][:24], f["misfit_med_pct"], f["cv_med_pct"],
                   ("%.1f" % f["z_informativa_m"]) if np.isfinite(f["z_informativa_m"]) else "-",
                   100 * f["frac_dato_med"]), flush=True)
    print("\nTOTAL %.1f min" % ((time.time() - t_ini) / 60), flush=True)


if __name__ == "__main__":
    main()
