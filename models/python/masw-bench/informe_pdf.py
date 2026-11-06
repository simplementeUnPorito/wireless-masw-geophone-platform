"""Genera un PDF unico con todas las imagenes de dispersion + el informe.

Orden de los metodos: por un criterio declarado y con TODAS las metricas a la
vista, no por un score unico. Prioridad (de mayor a menor):
  1. sesgo sobre sintetico con verdad conocida  (exactitud)
  2. desvio de bootstrap                        (reproducibilidad)
  3. contraste y resolucion                     (legibilidad)

Un metodo que afila mucho pero corre la cresta baja de puesto, aunque su
imagen sea la mas linda.
"""
from __future__ import annotations

import sys
import textwrap
import time
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from rutas_bench import CACHE, FIGURAS

import bootstrap as bs, imaging, metrics, picking, mute as mute_mod   # noqa: E402
from test_sintetico import gather_dispersivo                          # noqa: E402
from geophone_scope.masw_dispersion import common_finite_window       # noqa: E402

FG, CG, RES = bs.FGRID, bs.CGRID, bs.RES
ORDEN_METODOS = list(imaging.REGISTRY)
N_BOOT = 15
BAND = (FG >= 12) & (FG <= 30)

DESC = {
    "park": "Phase-shift de Park et al. (1998). Es el baseline: la funcion del "
            "repo, sin reimplementar. Usa solo la fase del espectro y descarta "
            "la amplitud.",
    "cwt_morlet": "Slant stack en el plano tiempo-frecuencia con Morlet compleja. "
                  "Puntua solo el 15 % temporal mas energetico, lo que en teoria "
                  "evita que el ruido tardio contamine.",
    "cwt_stockwell": "Igual que el anterior pero con S-transform. Es la MISMA "
                     "ventana (sigma_t = 1/f contra 0,955/f) y se calcula por FFT, "
                     "asi que es algo mas rapida.",
    "pws_mu0": "Slant stack convencional con amplitud, sin peso de coherencia. "
               "Es el caso mu=0 de la familia phase-weighted.",
    "pws_mu0.5": "Slant stack con peso suave por coherencia de fase espacial.",
    "pws_mu1": "Slant stack con peso por coherencia de fase espacial, mu=1. "
               "El recomendado: mejor contraste que Park sin perder "
               "reproducibilidad.",
    "pws_mu2": "mu=2. Contraste mucho mayor, pero la reproducibilidad empeora: "
               "el exponente alto suprime tambien evidencia debil.",
    "hrlrt": "Radon lineal de alta resolucion, iterativamente reponderado. "
             "Metodo alternativo de imaging, no un filtro posterior a Park.",
}


def _norm(A):
    A = np.clip(A, 0, None)
    md = np.median(A, axis=1, keepdims=True)
    Z = np.clip(A - md, 0, None)
    return Z / np.maximum(Z.max(axis=1, keepdims=True), 1e-30)


def evaluar(usar_cache=True):
    cache = CACHE / "eval_pdf.npz"
    if usar_cache and cache.exists():
        z = np.load(cache, allow_pickle=True)
        return z["res"].item(), z["off"], float(z["fs"])
    per_off, tg, fs = bs.prepare("core", "fine", verbose=False)
    G0, off0 = bs.build_from(per_off, tg, fs, "mean")
    Gm = mute_mod.apply_mask(G0, mute_mod.build_mask(tg, off0, **mute_mod.PRESETS["pre"]))
    t, m = common_finite_window(tg, Gm, t_min=0.0)
    u = m.T

    # sintetico con verdad conocida
    us, offs, fss, _, ftrue, ctrue = gather_dispersivo(noise=0.05)
    ref = np.interp(FG, ftrue, ctrue)
    okb = (FG >= 12) & (FG <= 40) & (ref / FG >= 4.0)

    rng = np.random.default_rng(7)
    res = {}
    for name in ORDEN_METODOS:
        t0 = time.time()
        A = imaging.REGISTRY[name](u, off0, fs, CG, FG)
        rt = time.time() - t0
        r = picking.REGISTRY["dp"](A, FG, CG, RES)
        mm = metrics.image_metrics(A, FG, CG)

        As = imaging.REGISTRY[name](us, offs, fss, CG, FG)
        rs = picking.REGISTRY["dp"](As, FG, CG, RES)
        msk = okb & np.isfinite(rs)
        err_med = float(np.mean(rs[msk] - ref[msk])) if msk.sum() > 3 else np.nan
        err_max = float(np.max(np.abs(rs[msk] - ref[msk]))) if msk.sum() > 3 else np.nan

        curvas = []
        nb = N_BOOT if rt < 1.0 else max(6, N_BOOT // 2)
        for _ in range(nb):
            Gb, ob = bs.build_from(per_off, tg, fs, "mean", rng=rng)
            _, rb = bs.one_run(Gb, ob, tg, fs, "pre", name, "dp")
            if rb is not None:
                curvas.append(rb)
        B = np.array(curvas) if curvas else np.zeros((0, FG.size))
        with np.errstate(all="ignore"):
            bstd = float(np.nanmedian(np.nanstd(B, axis=0)[BAND])) if B.size else np.nan
        # cuanto de la cresta esta pegada al limite de aliasing (saturacion)
        fin = np.isfinite(r) & BAND
        pegado = float(np.mean(np.abs(r[fin] - 4 * FG[fin]) <= 2.0)) if fin.any() else np.nan

        res[name] = dict(A=A, r=r, runtime=rt, n_boot=int(B.shape[0]),
                         c=float(np.nanmedian(r[fin])) if fin.any() else np.nan,
                         err_med=err_med, err_max=err_max, boot_std=bstd,
                         pegado=pegado, **mm)
        print("  %-15s c=%6.1f sesgo=%6.2f max=%6.1f boot=%6.2f pk/bg=%7.1f (%.1fs)"
              % (name, res[name]["c"], err_med, err_max, bstd,
                 mm.get("peak_bg", np.nan), rt), flush=True)
    np.savez_compressed(CACHE / "eval_pdf.npz", res=res, off=off0, fs=fs)
    return res, off0, fs


def ranking(res):
    """Orden declarado: exactitud, luego reproducibilidad, luego contraste."""
    def key(n):
        r = res[n]
        sesgo = abs(r["err_med"]) if np.isfinite(r["err_med"]) else 1e3
        emax = r["err_max"] if np.isfinite(r["err_max"]) else 1e3
        boot = r["boot_std"] if np.isfinite(r["boot_std"]) else 1e3
        # Penalizacion por cresta saturada contra un borde (limite de aliasing
        # o tope de la grilla de c). Una cresta pegada a un borde es
        # perfectamente reproducible sin significar nada, asi que sin esto el
        # bootstrap la premia por un artefacto.
        peg = r["pegado"] if np.isfinite(r["pegado"]) else 0.0
        tope = 1.0 if np.isfinite(r["c"]) and r["c"] >= CG[-1] - 5 else 0.0
        castigo = 40.0 * tope + 10.0 * max(0.0, peg - 0.15)
        return (sesgo + 0.1 * emax + castigo, boot, -r.get("peak_bg", 0))
    return sorted(res, key=key)


# ------------------------------------------------------------------ paginas
def pagina_texto(pdf, titulo, cuerpo, fontsize=9.2):
    fig = plt.figure(figsize=(8.27, 11.69))
    fig.text(0.07, 0.955, titulo, fontsize=16, weight="bold", va="top")
    y = 0.915
    for linea in cuerpo.split("\n"):
        if y < 0.05:
            pdf.savefig(fig); plt.close(fig)
            fig = plt.figure(figsize=(8.27, 11.69))
            y = 0.955
        est = linea.startswith("##")
        txt = linea.lstrip("#").strip() if est else linea
        fig.text(0.07, y, txt, fontsize=11.5 if est else fontsize,
                 weight="bold" if est else "normal", va="top",
                 family="DejaVu Sans" if est else "DejaVu Sans Mono")
        y -= 0.026 if est else 0.0165
    pdf.savefig(fig); plt.close(fig)


def pagina_grilla(pdf, res, orden, off, titulo):
    n = len(orden)
    ncol, nrow = 3, int(np.ceil(n / 3))
    fig, axes = plt.subplots(nrow, ncol, figsize=(11.69, 8.27), sharex=True, sharey=True)
    axes = np.atleast_1d(axes).ravel()
    for k, (a, name) in enumerate(zip(axes, orden)):
        r = res[name]
        a.pcolormesh(FG, CG, _norm(r["A"]).T, shading="auto", cmap="turbo", vmin=0, vmax=1)
        a.plot(FG, r["r"], "w.", ms=2.2)
        a.plot(FG, 4 * FG, "w--", lw=1.0, alpha=.85)
        a.set_title("%d. %s\nsesgo %+.1f | boot %.1f | pk/bg %.1f"
                    % (k + 1, name, r["err_med"], r["boot_std"], r.get("peak_bg", np.nan)),
                    fontsize=8.5)
        a.set_ylim(CG[0], CG[-1])
    for a in axes[n:]:
        a.axis("off")
    for a in axes[:n]:
        a.set_xlabel("f [Hz]", fontsize=8)
    for i in range(0, n, ncol):
        axes[i].set_ylabel("c [m/s]", fontsize=8)
    fig.suptitle(titulo, fontsize=12)
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    pdf.savefig(fig); plt.close(fig)


def pagina_metodo(pdf, res, name, puesto, total):
    r = res[name]
    fig = plt.figure(figsize=(11.69, 8.27))
    ax = fig.add_axes([0.06, 0.30, 0.52, 0.60])
    ax.pcolormesh(FG, CG, _norm(r["A"]).T, shading="auto", cmap="turbo", vmin=0, vmax=1)
    ax.plot(FG, r["r"], "w.", ms=3, label="curva (picker DP)")
    ax.plot(FG, 4 * FG, "w--", lw=1.2, alpha=.85, label="limite de aliasing")
    ax.legend(fontsize=8, labelcolor="w", framealpha=.35, loc="upper right")
    ax.set_xlabel("frecuencia [Hz]"); ax.set_ylabel("velocidad de fase [m/s]")
    ax.set_ylim(CG[0], CG[-1])
    ax.set_title("imagen de dispersion (normalizada por fila, piso restado)", fontsize=9)

    filas = [
        ("EXACTITUD (sintetico con verdad conocida)", ""),
        ("  sesgo medio", "%+.2f m/s" % r["err_med"]),
        ("  error absoluto maximo", "%.1f m/s" % r["err_max"]),
        ("REPRODUCIBILIDAD (bootstrap, %d remuestreos)" % r["n_boot"], ""),
        ("  desvio de c(f) en 12-30 Hz", "%.2f m/s" % r["boot_std"]),
        ("LEGIBILIDAD DE LA IMAGEN", ""),
        ("  pico / fondo", "%.1f" % r.get("peak_bg", np.nan)),
        ("  pico / segundo pico", "%.1f" % r.get("peak_2ndpeak", np.nan)),
        ("  ancho de cresta (FWHM)", "%.0f m/s" % r.get("ridge_fwhm_ms", np.nan)),
        ("  contraste", "%.3f" % r.get("contraste", np.nan)),
        ("  entropia", "%.3f" % r.get("entropia", np.nan)),
        ("CURVA", ""),
        ("  c mediana 12-30 Hz", "%.1f m/s" % r["c"]),
        ("  continuidad", "%.2f" % r.get("continuidad", np.nan)),
        ("  pegada al limite de aliasing", "%.0f %%" % (100 * r["pegado"])),
        ("COSTO", ""),
        ("  tiempo por imagen", "%.2f s" % r["runtime"]),
    ]
    y = 0.88
    fig.text(0.62, 0.93, "%d de %d — %s" % (puesto, total, name), fontsize=15, weight="bold")
    for k, v in filas:
        neg = k.startswith("  ")
        fig.text(0.62, y, k, fontsize=8.2 if neg else 8.6,
                 weight="normal" if neg else "bold", family="DejaVu Sans Mono")
        if v:
            fig.text(0.965, y, v, fontsize=8.2, ha="right", family="DejaVu Sans Mono")
        y -= 0.0245
    txt = "\n".join(textwrap.wrap(DESC.get(name, ""), 78))
    fig.text(0.06, 0.20, txt, fontsize=9.2, va="top")
    pdf.savefig(fig); plt.close(fig)


def main():
    print("evaluando los %d metodos..." % len(ORDEN_METODOS), flush=True)
    res, off, fs = evaluar()
    orden = ranking(res)
    out = HERE / "INFORME_MASW.pdf"
    informe = (HERE / "INFORME.md").read_text(encoding="utf-8")

    with PdfPages(out) as pdf:
        # portada
        fig = plt.figure(figsize=(8.27, 11.69))
        fig.text(0.5, 0.72, "Imagen de dispersion MASW", fontsize=24, ha="center", weight="bold")
        fig.text(0.5, 0.66, "comparacion de metodos sobre datos reales", fontsize=14, ha="center")
        fig.text(0.5, 0.60, "Canchita — 607 golpes, 21 offsets de 10 a 50 m, dx = 2 m",
                 fontsize=11, ha="center")
        def _flag(n):
            r = res[n]
            if np.isfinite(r["c"]) and r["c"] >= CG[-1] - 5:
                return "  <-- SATURA: cresta en el tope de la grilla"
            if np.isfinite(r["pegado"]) and r["pegado"] > 0.15:
                return "  <-- %.0f %% pegada al limite de aliasing" % (100 * r["pegado"])
            return ""
        rank_txt = "\n".join("%d.  %-15s sesgo %+6.2f   boot %5.2f   pk/fondo %5.1f%s"
                             % (i + 1, n, res[n]["err_med"], res[n]["boot_std"],
                                res[n].get("peak_bg", np.nan), _flag(n))
                             for i, n in enumerate(orden))
        fig.text(0.5, 0.50, "Orden: exactitud, luego reproducibilidad, luego contraste",
                 fontsize=10, ha="center", style="italic")
        fig.text(0.06, 0.44, rank_txt, fontsize=8.0, va="top", family="DejaVu Sans Mono")
        fig.text(0.5, 0.235,
                 "El sesgo se mide contra un sintetico dispersivo de verdad conocida, leyendo\n"
                 "la curva con el mismo picker (DP) que en datos reales. Una cresta saturada\n"
                 "contra un borde se penaliza en el orden: es perfectamente reproducible sin\n"
                 "ser informativa, y el bootstrap por si solo la premiaria por ese artefacto.",
                 fontsize=8.4, ha="center", family="DejaVu Sans Mono")
        fig.text(0.5, 0.10, "El baseline (park) queda intacto: se llama a la funcion del repo.\n"
                            "Nada dentro de geophone_scope/ fue modificado.",
                 fontsize=9, ha="center", style="italic")
        pdf.savefig(fig); plt.close(fig)

        pagina_grilla(pdf, res, orden, off,
                      "Todos los metodos, mismos ejes, ordenados de mejor a peor")
        for i, n in enumerate(orden):
            pagina_metodo(pdf, res, n, i + 1, len(orden))

        # figuras del pipeline
        for f, ti in ((FIGURAS / "fig1_qc_alineacion_stack.png", "QC, alineacion y apilado"),
                      (FIGURAS / "fig2_mute.png", "Mute suave por velocidad"),
                      (FIGURAS / "fig4_bootstrap.png", "Reproducibilidad de c(f)"),
                      (FIGURAS / "fig5_pickers.png", "Pickers sobre la misma imagen")):
            if not f.exists():
                continue
            img = plt.imread(f)
            h, w = img.shape[:2]
            fig = plt.figure(figsize=(11.69, 11.69 * h / w + 0.6))
            fig.suptitle(ti, fontsize=13)
            a = fig.add_axes([0.02, 0.02, 0.96, 0.90]); a.imshow(img); a.axis("off")
            pdf.savefig(fig); plt.close(fig)

        pagina_texto(pdf, "Informe", informe)

        d = pdf.infodict()
        d["Title"] = "Imagen de dispersion MASW — comparacion de metodos"
        d["Subject"] = "Canchita: benchmark de QC, apilado, imaging y picking"
    print("\n-> %s (%.1f MB)" % (out, out.stat().st_size / 1e6))


if __name__ == "__main__":
    main()
