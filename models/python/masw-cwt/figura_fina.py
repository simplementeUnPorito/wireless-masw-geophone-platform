"""Figura fina 3 metodos + limites fisicos. La cresta se dibuja entera pero se
distingue lo confiable de lo aliaseado. No recalcula nada."""
import numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path

OUT = Path(__file__).resolve().parent
d = np.load(OUT / "resultados_finos.npz")
dist = np.sort(d["distances"]); dx = float(np.median(np.diff(dist))); ap = float(np.ptp(dist))

def floor_removed(A):
    med = np.median(A, axis=1, keepdims=True)
    Z = np.clip(A - med, 0, None)
    return Z / np.maximum(Z.max(axis=1, keepdims=True), 1e-30)

panels = [("FFT / Park\n(baseline actual)", "fft"),
          ("CWT / Morlet", "morlet"),
          ("S-transform (Stockwell)", "stockwell")]

fig, axes = plt.subplots(1, 3, figsize=(20, 6.4))
print(f"dx={dx:.0f} m  apertura={ap:.0f} m  -> aliasing por encima de f={2*80/(2*dx):.0f} Hz para c~80 m/s")
print(f"\n{'ruta':<26}{'3-8':>8}{'8-15':>8}{'15-20':>8}{'20-35*':>9}{'35-50*':>9}   (* zona aliaseada)")
for ax, (label, key) in zip(axes, panels):
    f, c, A = d[f"{key}_f"], d[f"{key}_c"], floor_removed(d[f"{key}_A"])
    secs = float(d[f"{key}_secs"])
    ax.pcolormesh(f, c, A.T, shading="auto", cmap="turbo", vmin=0, vmax=1)
    # la cresta se lee SOLO en la zona resoluble: 2dx <= lambda <= 1,5 L
    lam_grid = c[None, :] / np.maximum(f[:, None], 1e-9)
    okgrid = (lam_grid >= 2 * dx) & (lam_grid <= 1.5 * ap)
    ridge = np.full(f.size, np.nan)
    has = okgrid.any(axis=1)
    ridge[has] = c[np.argmax(np.where(okgrid, A, -np.inf)[has], axis=1)]
    ax.plot(f, ridge, "w.", ms=5, label="cresta (zona resoluble)")
    ff = np.linspace(max(f[0], 0.1), f[-1], 300)
    ax.fill_between(ff, c[0], np.minimum(2 * dx * ff, c[-1]), color="k", alpha=0.55, lw=0)
    ax.plot(ff, 2 * dx * ff, "w--", lw=1.7)
    ax.plot(ff, 1.5 * ap * ff, "w:", lw=1.7)
    row = []
    for lo, hi in [(3,8),(8,15),(15,20),(20,35),(35,50)]:
        m = (f >= lo) & (f <= hi) & np.isfinite(ridge)
        row.append(f"{np.median(ridge[m]):8.1f}" if m.any() else f"{'--':>8}")
    print(f"{label.splitlines()[0]:<26}" + "".join(row))
    m = (f >= 8) & (f <= 20) & np.isfinite(ridge)
    ax.set_title(f"{label}\nrama principal 8-20 Hz: {np.median(ridge[m]):.1f} m/s   [{secs:.0f} s]")
    ax.set_xlabel("f [Hz]"); ax.set_ylabel("c [m/s]")
    ax.set_xlim(f[0], f[-1]); ax.set_ylim(c[0], c[-1])
axes[0].legend(loc="upper left", fontsize=8, framealpha=0.35, labelcolor="w")
axes[2].text(0.98, 0.03,
             "zona sombreada = aliasing espacial (lambda < 2dx = 4 m)\n"
             "- -  lambda = 2dx      ···  lambda = 1,5 L",
             transform=axes[2].transAxes, ha="right", va="bottom", color="w", fontsize=9)
fig.suptitle(f"Canchita, combinacion completa: 62 carpetas / 4 fechas -> 21 canales 10-50 m "
             f"(dx={dx:.0f} m, L={ap:.0f} m) | f 3-50 Hz paso 0,5 | c 20-300 m/s paso 0,5 | piso por fila restado",
             fontsize=12)
fig.tight_layout()
p = OUT / "comparacion_fina_3metodos.png"
fig.savefig(p, dpi=130); print(f"\n-> {p}")
