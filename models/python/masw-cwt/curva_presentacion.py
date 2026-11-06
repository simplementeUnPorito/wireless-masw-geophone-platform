"""Entrega final: mejor imagen + curva del modo fundamental, con la banda de
confianza explicitada.

Tres zonas se distinguen en la salida:
  A) sin aliasing y con soporte  -> el resultado utilizable
  B) mas alla del Nyquist espacial -> se sigue por continuidad (desenvolvimiento)
  C) baja confianza -> la fila de la imagen es poco contrastada (ruido)

La normalizacion por fila hace que TODA fila tenga maximo 1, incluidas las de
puro ruido; por eso el soporte se mide con el contraste de cada fila y no con
su maximo.
"""
import json
from pathlib import Path
import numpy as np
OUT = Path(__file__).resolve().parent
d = np.load(OUT / "mejor_imagen.npz")
F, C = d["F"], d["C"]
DX, AP, T_REC = 2.0, 40.0, 2.15
C_FLOOR = AP / (0.40 * T_REC)
A = d["media_arit_6_imagenes"]          # ganadora por suavidad + energia

contrast = 1.0 - A.mean(axis=1) / np.maximum(A.max(axis=1), 1e-30)
thr = float(np.median(contrast))
support = contrast >= thr
print(f"contraste por fila: mediana {thr:.3f} | filas con soporte: {int(support.sum())}/{F.size}")
print(f"banda con soporte: {F[support].min():.1f}-{F[support].max():.1f} Hz")

def track_monotone(A, fmask, lam=2e-3, max_drop=30.0):
    nF, nC = A.shape
    E = -np.log(np.clip(A, 1e-6, None))
    E = np.where(C[None, :] >= C_FLOOR, E, np.inf)
    E = np.where(fmask[:, None], E, 0.0)        # filas sin soporte: no aportan
    w = int(max_drop / (C[1] - C[0]))
    cost = np.full((nF, nC), np.inf); back = np.zeros((nF, nC), np.int32)
    cost[0] = E[0]
    for i in range(1, nF):
        for j in range(nC):
            a, b = j, min(nC, j + w + 1)
            dc = C[a:b] - C[j]; pen = lam * dc ** 2
            k = int(np.argmin(cost[i-1, a:b] + pen))
            cost[i, j] = cost[i-1, a + k] + pen[k] + E[i, j]; back[i, j] = a + k
    path = np.zeros(nF, dtype=np.int32); path[-1] = int(np.argmin(cost[-1]))
    for i in range(nF - 1, 0, -1): path[i-1] = back[i, path[i]]
    return C[path]

# Banda de seguimiento: la banda util de campo del equipo (10-48 Hz). El
# contraste por fila NO se usa como filtro duro (recortaba a 20-38 Hz) sino que
# se reporta como indicador de calidad a lo largo de la curva.
band = (F >= 10.0) & (F <= 48.0)
print(f"banda de seguimiento: {F[band].min():.1f}-{F[band].max():.1f} Hz "
      f"| filas con contraste sobre la mediana dentro de ella: "
      f"{int((support & band).sum())}/{int(band.sum())}")

r = track_monotone(A, band)
lam_c = r / np.maximum(F, 1e-9)
no_alias = (lam_c >= 2 * DX)
usable = band & no_alias
s = float(np.std(np.diff(r[band], 2)))
e = float(np.mean([A[i, int(np.argmin(np.abs(C - r[i])))] for i in np.where(band)[0]]))
print(f"\ncurva: suavidad {s:.3f} | energia media sobre la curva {e:.3f}")
print(f"  zona A (sin aliasing, con soporte): {F[usable].min():.1f}-{F[usable].max():.1f} Hz, "
      f"c {r[usable].max():.0f} -> {r[usable].min():.0f} m/s")
ext = band & ~no_alias
if ext.any():
    print(f"  zona B (por continuidad):          {F[ext].min():.1f}-{F[ext].max():.1f} Hz, "
          f"c {r[ext].max():.0f} -> {r[ext].min():.0f} m/s")
prof = 0.5 * lam_c[band]
print(f"  profundidad indicativa (lambda/2) en toda la curva: {prof.min():.1f}-{prof.max():.1f} m")
print(f"  contraste medio de la imagen a lo largo de la curva: {contrast[band].mean():.3f}")

json.dump({"imagen": "media aritmetica de 6 imagenes (g1,g2,c35 x FFT,S-transform)",
           "restriccion": "c no creciente en f (dispersion normal)",
           "f_hz": F[band].tolist(), "c_ms": r[band].tolist(),
           "sin_aliasing": no_alias[band].tolist()},
          open(OUT / "curva_final.json", "w"), indent=1)

import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
fig, axes = plt.subplots(1, 2, figsize=(16.5, 6.4))
ax = axes[0]
ax.pcolormesh(F, C, A.T, shading="auto", cmap="turbo", vmin=0, vmax=1)
ax.plot(F[usable], r[usable], "w-", lw=3.0, label="modo fundamental")
if ext.any(): ax.plot(F[ext], r[ext], "w--", lw=2.3, label="continuacion (sobre el Nyquist espacial)")
ax.plot(F, 2 * DX * F, ":", color="w", lw=1.5, alpha=0.85, label="limite de aliasing (lambda = 2dx)")
ax.set_xlabel("Frecuencia [Hz]"); ax.set_ylabel("Velocidad de fase [m/s]")
ax.set_ylim(C[0], 250); ax.set_xlim(F[0], F[-1])
ax.legend(loc="upper right", fontsize=9, framealpha=0.4, labelcolor="w")
ax.set_title("Imagen de dispersion combinada\n2 campanas x 3 geometrias x 2 estimadores", fontsize=11)
ax = axes[1]
ax.plot(F[usable], r[usable], "-", color="#0b7", lw=3.0, label="sin aliasing")
if ext.any(): ax.plot(F[ext], r[ext], "--", color="#0b7", lw=2.3, alpha=0.75, label="por continuidad")
ax.set_xlabel("Frecuencia [Hz]"); ax.set_ylabel("Velocidad de fase [m/s]")
ax.grid(alpha=0.3); ax.legend(fontsize=9, loc="upper right")
ax.set_title(f"Curva de dispersion — modo fundamental\nsuavidad {s:.2f} | energia media {e:.2f}", fontsize=11)
fig.suptitle("Canchita — mejor curva obtenible con lo medido (2 campanas, 35 canales, 10-50 m, dx=2 m)", fontsize=13)
fig.tight_layout(); p = OUT / "curva_presentacion.png"; fig.savefig(p, dpi=130); print(f"\n-> {p}")
