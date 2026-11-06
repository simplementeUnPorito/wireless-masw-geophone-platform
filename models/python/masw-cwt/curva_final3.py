"""Curva del modo fundamental con dispersion normal impuesta como restriccion dura.

Supuesto (estandar para un sitio normalmente dispersivo): la velocidad de fase
del modo fundamental no crece con la frecuencia. A mayor f, menor profundidad
muestreada, y en un perfil que se endurece con la profundidad eso implica menor
velocidad. Con esa restriccion el camino de maxima energia es unico y suave, y
no puede saltar a modos superiores ni a ondas de cuerpo.

Se compara contra la version sin la restriccion para que se vea que cambia.
"""
import json
from pathlib import Path
import numpy as np
OUT = Path(__file__).resolve().parent
d = np.load(OUT / "mejor_imagen.npz")
F, C = d["F"], d["C"]
DX, AP, T_REC = 2.0, 40.0, 2.15
C_FLOOR = AP / (0.40 * T_REC)
combos = {k: d[k] for k in d.files if k not in ("F", "C", "ridge_best")}

def track_monotone(A, lam=2e-3, max_drop=30.0):
    """DP con c no creciente en f. Devuelve la curva."""
    nF, nC = A.shape
    E = -np.log(np.clip(A, 1e-6, None))
    E = np.where(C[None, :] >= C_FLOOR, E, np.inf)
    w = int(max_drop / (C[1] - C[0]))
    cost = np.full((nF, nC), np.inf); back = np.zeros((nF, nC), np.int32)
    cost[0] = E[0]
    for i in range(1, nF):
        for j in range(nC):                      # j = indice de c en este paso
            a, b = j, min(nC, j + w + 1)         # el paso anterior tuvo c >= c[j]
            dc = C[a:b] - C[j]                   # caida de velocidad (>= 0)
            pen = lam * dc ** 2
            k = int(np.argmin(cost[i-1, a:b] + pen))
            cost[i, j] = cost[i-1, a + k] + pen[k] + E[i, j]; back[i, j] = a + k
    path = np.zeros(nF, dtype=np.int32); path[-1] = int(np.argmin(cost[-1]))
    for i in range(nF - 1, 0, -1): path[i-1] = back[i, path[i]]
    return C[path]

def energy(A, r):
    return float(np.mean([A[i, int(np.argmin(np.abs(C - r[i])))] for i in range(F.size)]))

print('restriccion: c no creciente en f | piso %.0f m/s\n' % C_FLOOR)
print(f"{'combinacion':<40}{'suavidad':>10}{'energia':>9}{'c@8':>7}{'c@15':>7}{'c@25':>7}{'c@40':>7}{'c@50':>7}")
best = None
for k, A in combos.items():
    r = track_monotone(A); s = float(np.std(np.diff(r, 2))); e = energy(A, r)
    g = lambda fv: r[int(np.argmin(np.abs(F - fv)))]
    print(f"{k:<40}{s:10.3f}{e:9.3f}{g(8):7.1f}{g(15):7.1f}{g(25):7.1f}{g(40):7.1f}{g(50):7.1f}")
    score = s - 10.0 * e
    if best is None or score < best[0]: best = (score, k, r, s, e, A)
_, k, r, s, e, A = best
print(f"\n=> mejor: {k}  (suavidad {s:.3f}, energia media {e:.3f})")
lam_c = r / np.maximum(F, 1e-9)
ok = (lam_c >= 2 * DX) & (lam_c <= 1.5 * AP)
print(f"   sin aliasing: {F[ok].min():.1f}-{F[ok].max():.1f} Hz ({int(ok.sum())}/{F.size} puntos)")
print(f"   rango de velocidad: {r.min():.1f}-{r.max():.1f} m/s | "
      f"longitud de onda {(r/np.maximum(F,1e-9)).min():.1f}-{(r/np.maximum(F,1e-9)).max():.1f} m")
prof = 0.5 * (r / np.maximum(F, 1e-9))
print(f"   profundidad indicativa (lambda/2): {prof.min():.1f}-{prof.max():.1f} m")
json.dump({"combinacion": k, "restriccion": "c no creciente en f",
           "f_hz": F.tolist(), "c_ms": r.tolist(), "sin_aliasing": ok.tolist()},
          open(OUT / "curva_final.json", "w"), indent=1)
np.savez(OUT / "curva_final.npz", f=F, c=r, sin_aliasing=ok, A=A, C=C)

import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
fig, axes = plt.subplots(1, 2, figsize=(16.5, 6.4))
ax = axes[0]
ax.pcolormesh(F, C, A.T, shading="auto", cmap="turbo", vmin=0, vmax=1)
ax.plot(F[ok], r[ok], "w-", lw=3.0, label="modo fundamental (sin aliasing)")
ax.plot(F[~ok], r[~ok], "w--", lw=2.3, label="continuacion por continuidad")
ax.plot(F, 2 * DX * F, ":", color="w", lw=1.4, alpha=0.85, label="limite de aliasing")
ax.set_xlabel("Frecuencia [Hz]"); ax.set_ylabel("Velocidad de fase [m/s]")
ax.set_ylim(C[0], 250); ax.set_xlim(F[0], F[-1])
ax.legend(loc="upper right", fontsize=9, framealpha=0.4, labelcolor="w")
ax.set_title("Imagen de dispersion combinada\n" + k.replace("_", " "), fontsize=11)
ax = axes[1]
ax.plot(F[ok], r[ok], "-", color="#0b7", lw=3.0, label="sin aliasing")
ax.plot(F[~ok], r[~ok], "--", color="#0b7", lw=2.3, alpha=0.75, label="por continuidad")
ax.set_xlabel("Frecuencia [Hz]"); ax.set_ylabel("Velocidad de fase [m/s]")
ax.grid(alpha=0.3); ax.legend(fontsize=9, loc="upper right")
ax.set_title(f"Curva de dispersion — modo fundamental\nsuavidad {s:.2f} | energia media sobre la curva {e:.2f}", fontsize=11)
fig.suptitle("Canchita — mejor curva obtenible con lo medido (2 campanas, 35 canales, 10-50 m)", fontsize=13)
fig.tight_layout(); p = OUT / "curva_final.png"; fig.savefig(p, dpi=130); print(f"-> {p}")
