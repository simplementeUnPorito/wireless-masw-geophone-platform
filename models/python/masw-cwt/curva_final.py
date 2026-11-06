"""Extraccion de la curva por seguimiento de cresta con continuidad.

El maximo por fila salta entre ramas. Un seguimiento por programacion dinamica
elige el camino continuo de maxima energia: costo = -log(A) + penalizacion por
salto en c. Ademas resuelve la ambiguedad de aliasing espacial por continuidad
(desenvolvimiento de fase en el espacio): la rama se sigue desde la zona
resoluble en baja frecuencia hacia arriba.
"""
import json
from pathlib import Path
import numpy as np
OUT = Path(__file__).resolve().parent
d = np.load(OUT / "mejor_imagen.npz")
F, C = d["F"], d["C"]
DX, AP = 2.0, 40.0
T_REC = 2.15          # largo del registro comun [s]
# A velocidad baja el moveout de la apertura se come el registro y el score se
# calcula con muy pocas muestras -> banda de artefacto en el borde inferior de c.
# Se exige que el moveout no supere el 40 % del registro.
C_FLOOR = AP / (0.40 * T_REC)
combos = {k: d[k] for k in d.files if k not in ("F", "C", "ridge_best")}

def track(A, lam=4e-3, max_jump=25.0, f_seed=(10.0, 20.0)):
    """DP: camino continuo de maxima energia. Arranca sembrando SOLO en la zona
    resoluble (2dx <= longitud de onda <= 1,5 L) dentro de f_seed."""
    nF, nC = A.shape
    cost = np.full((nF, nC), np.inf); back = np.zeros((nF, nC), np.int32)
    E = -np.log(np.clip(A, 1e-6, None))
    lam_grid = C[None, :] / np.maximum(F[:, None], 1e-9)
    resolvable = (lam_grid >= 2 * DX) & (lam_grid <= 1.5 * AP)
    E = np.where(C[None, :] >= C_FLOOR, E, np.inf)      # descarta el borde inferior
    i0 = int(np.argmin(np.abs(F - f_seed[0])))
    seed = resolvable[i0].copy()
    if not seed.any(): seed[:] = True
    cost[i0][seed] = E[i0][seed]
    w = int(max_jump / (C[1] - C[0]))
    for i in range(i0 + 1, nF):                       # hacia frecuencias altas
        for j in range(nC):
            a, b = max(0, j - w), min(nC, j + w + 1)
            pen = lam * (C[a:b] - C[j]) ** 2
            k = np.argmin(cost[i-1, a:b] + pen)
            cost[i, j] = cost[i-1, a+k] + pen[k] + E[i, j]; back[i, j] = a + k
    for i in range(i0 - 1, -1, -1):                   # hacia frecuencias bajas
        for j in range(nC):
            a, b = max(0, j - w), min(nC, j + w + 1)
            pen = lam * (C[a:b] - C[j]) ** 2
            k = np.argmin(cost[i+1, a:b] + pen)
            cost[i, j] = cost[i+1, a+k] + pen[k] + E[i, j]; back[i, j] = a + k
    # reconstruir desde el mejor extremo en alta frecuencia
    path = np.zeros(nF, dtype=np.int32)
    path[-1] = int(np.argmin(cost[-1]))
    for i in range(nF - 1, i0, -1): path[i-1] = back[i, path[i]]
    j = path[i0]
    for i in range(i0, 0, -1):
        pass
    # rama baja: rehacer hacia abajo desde la semilla
    lo = np.zeros(i0 + 1, dtype=np.int32); lo[i0] = j
    for i in range(i0, 0, -1): lo[i-1] = back[i-1, lo[i]]
    path[:i0+1] = lo
    return C[path], resolvable

def smooth_metric(r):
    return float(np.std(np.diff(r, 2)))

print('piso de velocidad admitido: %.0f m/s (moveout <= 40%% del registro)' % C_FLOOR)

print(f"{'combinacion':<40}{'suavidad':>10}{'c@10Hz':>9}{'c@20Hz':>9}{'c@35Hz':>9}{'c@50Hz':>9}")
best = None
for k, A in combos.items():
    r, resolvable = track(A)
    s = smooth_metric(r)
    g = lambda fv: r[int(np.argmin(np.abs(F - fv)))]
    print(f"{k:<40}{s:10.3f}{g(10):9.1f}{g(20):9.1f}{g(35):9.1f}{g(50):9.1f}")
    # energia media a lo largo del camino: cuan bien se apoya la curva en la imagen
    e = float(np.mean([A[i, int(np.argmin(np.abs(C - r[i])))] for i in range(F.size)]))
    if best is None or (s < best[1] and e > 0.5): best = (k, s, r, e, resolvable)
k, s, r, e, resolvable = best
print(f"\n=> mejor: {k}  (suavidad {s:.3f}, energia media sobre la curva {e:.3f})")
lam_c = r / np.maximum(F, 1e-9)
res_ok = (lam_c >= 2 * DX) & (lam_c <= 1.5 * AP)
print(f"   zona sin aliasing: {F[res_ok].min():.1f}-{F[res_ok].max():.1f} Hz "
      f"({int(res_ok.sum())} de {F.size} puntos); el resto se sigue por continuidad")
json.dump({"combinacion": k, "f_hz": F.tolist(), "c_ms": r.tolist(),
           "sin_aliasing": res_ok.tolist(),
           "nota": "c en m/s; sin_aliasing=false -> punto obtenido por continuidad mas alla del Nyquist espacial (dx=2 m)"},
          open(OUT / "curva_final.json", "w"), indent=1)
np.savez(OUT / "curva_final.npz", f=F, c=r, sin_aliasing=res_ok, A=combos[k], C=C)

import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
fig, axes = plt.subplots(1, 2, figsize=(16, 6.4))
ax = axes[0]
ax.pcolormesh(F, C, combos[k].T, shading="auto", cmap="turbo", vmin=0, vmax=1)
ax.plot(F[res_ok], r[res_ok], "w-", lw=2.6, label="curva de dispersion (sin aliasing)")
ax.plot(F[~res_ok], r[~res_ok], "w--", lw=2.2, label="continuacion por continuidad")
ax.plot(F, 2 * DX * F, ":", color="w", lw=1.4, alpha=0.8, label="limite de aliasing (lambda=2dx)")
ax.set_xlabel("Frecuencia [Hz]"); ax.set_ylabel("Velocidad de fase [m/s]")
ax.set_ylim(C[0], C[-1]); ax.set_xlim(F[0], F[-1])
ax.legend(loc="upper right", fontsize=9, framealpha=0.4, labelcolor="w")
ax.set_title(f"Imagen de dispersion combinada\n{k.replace('_',' ')}", fontsize=11)
ax = axes[1]
ax.plot(F[res_ok], r[res_ok], "-", color="#0b6", lw=2.6, label="sin aliasing")
ax.plot(F[~res_ok], r[~res_ok], "--", color="#0b6", lw=2.2, alpha=0.7, label="por continuidad")
ax.set_xlabel("Frecuencia [Hz]"); ax.set_ylabel("Velocidad de fase [m/s]")
ax.grid(alpha=0.3); ax.legend(fontsize=9)
ax.set_title(f"Curva de dispersion extraida\nsuavidad {s:.3f} | energia media sobre la curva {e:.2f}", fontsize=11)
fig.suptitle("Canchita — mejor curva obtenible con lo medido (2 campanas, 35 canales, 10-50 m)", fontsize=13)
fig.tight_layout(); p = OUT / "curva_final.png"; fig.savefig(p, dpi=130); print(f"-> {p}")
