"""Curva de dispersion del MODO FUNDAMENTAL por seguimiento con continuidad.

Cambios respecto de la v1:
  - siembra en la banda limpia de alta frecuencia (28-35 Hz), donde la rama
    fundamental esta bien separada, y se sigue hacia ambos lados;
  - penalizacion asimetrica: encarece que c AUMENTE con f (dispersion normal:
    a mayor frecuencia, menor profundidad muestreada, menor velocidad);
  - piso de velocidad por soporte temporal (moveout <= 40 % del registro).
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
lam_grid = C[None, :] / np.maximum(F[:, None], 1e-9)
RESOLV = (lam_grid >= 2 * DX) & (lam_grid <= 1.5 * AP)

def track(A, lam=6e-3, up_pen=4.0, max_jump=20.0, seed=(28.0, 35.0)):
    nF, nC = A.shape
    E = -np.log(np.clip(A, 1e-6, None))
    E = np.where(C[None, :] >= C_FLOOR, E, np.inf)
    w = int(max_jump / (C[1] - C[0]))
    def sweep(order):
        cost = np.full((nF, nC), np.inf); back = np.zeros((nF, nC), np.int32)
        i0 = order[0]; cost[i0] = E[i0]
        for a_, i in enumerate(order[1:]):
            prev = order[a_]
            forward = i > prev                      # avanzando hacia f mayor
            for j in range(nC):
                a, b = max(0, j - w), min(nC, j + w + 1)
                dc = C[j] - C[a:b]                  # cambio de c al pasar a este nodo
                pen = lam * dc ** 2
                # dispersion normal: subir c al subir f (o bajar c al bajar f) cuesta mas
                rising = dc > 0 if forward else dc < 0
                pen = pen + np.where(rising, up_pen * lam * dc ** 2, 0.0)
                k = int(np.argmin(cost[prev, a:b] + pen))
                cost[i, j] = cost[prev, a + k] + pen[k] + E[i, j]; back[i, j] = a + k
        return cost, back
    i_seed = int(np.argmin(np.abs(F - 0.5 * (seed[0] + seed[1]))))
    up = list(range(i_seed, nF)); dn = list(range(i_seed, -1, -1))
    cu, bu = sweep(up); cd, bd = sweep(dn)
    j_end = int(np.argmin(cu[-1])); path_u = [j_end]
    for a_ in range(len(up) - 1, 0, -1):
        path_u.append(int(bu[up[a_], path_u[-1]])); 
    path_u = path_u[::-1]
    j0 = path_u[0]
    # rama baja: forzar arranque en j0 para que sea continua con la alta
    cd2 = cd.copy(); cd2[i_seed] = np.inf; cd2[i_seed, j0] = E[i_seed, j0]
    for a_, i in enumerate(dn[1:]):
        prev = dn[a_]
        for j in range(nC):
            a, b = max(0, j - w), min(nC, j + w + 1)
            dc = C[j] - C[a:b]; pen = lam * dc ** 2
            pen = pen + np.where(dc < 0, up_pen * lam * dc ** 2, 0.0)
            k = int(np.argmin(cd2[prev, a:b] + pen))
            cd2[i, j] = cd2[prev, a + k] + pen[k] + E[i, j]; bd[i, j] = a + k
    path_d = [int(np.argmin(cd2[0]))]
    for a_ in range(len(dn) - 1, 0, -1):
        path_d.append(int(bd[dn[a_], path_d[-1]]))
    path_d = path_d[::-1][::-1]
    r = np.empty(nF)
    r[i_seed:] = C[np.array(path_u)]
    idx = [int(np.argmin(cd2[0]))]
    for i in range(0, i_seed):
        idx.append(int(bd[i, idx[-1]]))
    r[:i_seed] = C[np.array(idx[:i_seed])]
    return r

def energy(A, r):
    return float(np.mean([A[i, int(np.argmin(np.abs(C - r[i])))] for i in range(F.size)]))

print('piso de velocidad: %.0f m/s | siembra 28-35 Hz | dispersion normal preferida\n' % C_FLOOR)
print(f"{'combinacion':<40}{'suavidad':>10}{'energia':>9}{'c@8':>7}{'c@15':>7}{'c@25':>7}{'c@40':>7}{'c@50':>7}")
best = None
for k, A in combos.items():
    r = track(A); s = float(np.std(np.diff(r, 2))); e = energy(A, r)
    g = lambda fv: r[int(np.argmin(np.abs(F - fv)))]
    print(f"{k:<40}{s:10.3f}{e:9.3f}{g(8):7.1f}{g(15):7.1f}{g(25):7.1f}{g(40):7.1f}{g(50):7.1f}")
    score = s - 8.0 * e                       # suave y bien apoyada en la imagen
    if best is None or score < best[0]: best = (score, k, r, s, e, A)
_, k, r, s, e, A = best
print(f"\n=> mejor: {k}  (suavidad {s:.3f}, energia media {e:.3f})")
lam_c = r / np.maximum(F, 1e-9)
ok = (lam_c >= 2 * DX) & (lam_c <= 1.5 * AP)
print(f"   sin aliasing: {F[ok].min():.1f}-{F[ok].max():.1f} Hz ({int(ok.sum())}/{F.size} puntos)")
json.dump({"combinacion": k, "f_hz": F.tolist(), "c_ms": r.tolist(), "sin_aliasing": ok.tolist()},
          open(OUT / "curva_final.json", "w"), indent=1)
np.savez(OUT / "curva_final.npz", f=F, c=r, sin_aliasing=ok, A=A, C=C)

import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
fig, axes = plt.subplots(1, 2, figsize=(16.5, 6.4))
ax = axes[0]
ax.pcolormesh(F, C, A.T, shading="auto", cmap="turbo", vmin=0, vmax=1)
ax.plot(F[ok], r[ok], "w-", lw=2.8, label="modo fundamental (sin aliasing)")
ax.plot(F[~ok], r[~ok], "w--", lw=2.2, label="continuacion por continuidad")
ax.plot(F, 2 * DX * F, ":", color="w", lw=1.4, alpha=0.85, label="limite de aliasing")
ax.set_xlabel("Frecuencia [Hz]"); ax.set_ylabel("Velocidad de fase [m/s]")
ax.set_ylim(C[0], 250); ax.set_xlim(F[0], F[-1])
ax.legend(loc="upper right", fontsize=9, framealpha=0.4, labelcolor="w")
ax.set_title("Imagen de dispersion combinada\n" + k.replace("_", " "), fontsize=11)
ax = axes[1]
ax.plot(F[ok], r[ok], "-", color="#0b7", lw=2.8, label="sin aliasing")
ax.plot(F[~ok], r[~ok], "--", color="#0b7", lw=2.2, alpha=0.75, label="por continuidad")
lam_plot = r / np.maximum(F, 1e-9)
ax2 = ax.twinx(); ax2.plot(F, lam_plot, color="0.6", lw=1.0, ls=":"); ax2.set_ylabel("longitud de onda [m]", color="0.5")
ax.set_xlabel("Frecuencia [Hz]"); ax.set_ylabel("Velocidad de fase [m/s]")
ax.grid(alpha=0.3); ax.legend(fontsize=9, loc="upper right")
ax.set_title(f"Curva de dispersion — modo fundamental\nsuavidad {s:.2f} | energia media sobre la curva {e:.2f}", fontsize=11)
fig.suptitle("Canchita — mejor curva obtenible con lo medido (2 campanas, 35 canales, 10-50 m)", fontsize=13)
fig.tight_layout(); p = OUT / "curva_final.png"; fig.savefig(p, dpi=130); print(f"-> {p}")
