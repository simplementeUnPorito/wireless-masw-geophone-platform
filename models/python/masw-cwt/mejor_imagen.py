"""Mejor imagen de dispersion posible con lo medido.

Todas las configuraciones sobre UNA grilla f-c comun, y despues combinaciones
en el dominio de la imagen. La idea: los lobulos laterales dependen de la
geometria y del estimador, la rama fisica no. Lo que sobrevive al producto de
varias imagenes independientes es senal.

Configuraciones (datos):
  g1  campana 10-50 m, 21 canales
  g2  campana 10-36 m, 14 canales   (la del Canchita.zip)
  c35 las dos juntas como canales separados, 35 canales
Estimadores: FFT/Park y S-transform.
Combinaciones: media aritmetica (suaviza) y media geometrica (suprime lo que no
esta en todas).
"""
import sys, time, json
from pathlib import Path
import numpy as np
ROOT = next(a for a in Path(__file__).resolve().parents if (a / ".gitmodules").exists())
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(ROOT / "src/interfaces/python"))
from tf_slant_stack import tf_dispersion_image
from geophone_scope.masw_dispersion import phase_shift_dispersion_image, common_finite_window
OUT = Path(__file__).resolve().parent

F = np.arange(5.0, 50.0 + 1e-9, 0.5)          # grilla comun
C = np.arange(30.0, 300.0 + 1e-9, 0.5)
DX, AP = 2.0, 40.0

d = np.load(ROOT / "data/processed/Canchita/field_review_masw_state.npz")
t1, m1 = common_finite_window(d['wf_g1_common_time'], d['wf_g1_matrix'], t_min=0.0)
t2, m2 = common_finite_window(d['wf_g2_common_time'], d['wf_g2_matrix'], t_min=0.0)
dd1, dd2 = np.asarray(d['wf_g1_distances'], float), np.asarray(d['wf_g2_distances'], float)
n = min(t1.size, t2.size); fs = 1.0 / float(np.median(np.diff(t1)))
m1, m2 = m1[:, :n], m2[:, :n]
nrm = lambda x: x / np.maximum(np.sqrt(np.mean(x ** 2, axis=1, keepdims=True)), 1e-30)
m1, m2 = nrm(m1), nrm(m2)
signs = np.array([np.sign(np.dot(m1[int(np.where(dd1 == dv)[0][0])], m2[k])) or 1.0
                  for k, dv in enumerate(dd2)])
m2 = m2 * signs[:, None]
cfg = {"g1": (m1, dd1), "g2": (m2, dd2),
       "c35": (np.vstack([m1, m2]), np.concatenate([dd1, dd2]))}
print(f"ventana {n} muestras ({t1[n-1]:.2f} s) fs={fs:.0f} | polaridad invertida en "
      f"{[int(v) for v, s in zip(dd2, signs) if s < 0]} m", flush=True)

def to_grid(f, c, A):
    """Interpola una imagen a la grilla comun F x C."""
    B = np.empty((f.size, C.size))
    for i in range(f.size):
        B[i] = np.interp(C, c, A[i])
    out = np.empty((F.size, C.size))
    for j in range(C.size):
        out[:, j] = np.interp(F, f, B[:, j])
    return out

def rownorm(A):
    md = np.median(A, axis=1, keepdims=True)
    Z = np.clip(A - md, 0, None)
    return Z / np.maximum(Z.max(axis=1, keepdims=True), 1e-30)

imgs = {}
for name, (mat, dist) in cfg.items():
    u = mat.T
    t0 = time.time()
    f, c, A = phase_shift_dispersion_image(u, dist, fs, C[0], C[-1], 0.5, f_max=F[-1], f_min=F[0])
    imgs[f"{name}/FFT"] = rownorm(to_grid(f, c, A)); tf_ = time.time() - t0
    t0 = time.time()
    f, c, A = tf_dispersion_image(u, dist, fs, C[0], C[-1], 0.5, method="stockwell",
                                  f_min=F[0], f_max=F[-1], f_step=0.5, time_decimation=2)
    imgs[f"{name}/S"] = rownorm(to_grid(f, c, A))
    print(f"  {name}: FFT {tf_:.1f}s | S {time.time()-t0:.0f}s", flush=True)

E = 1e-6
def amean(keys): return rownorm(np.mean([imgs[k] for k in keys], axis=0))
def gmean(keys): return rownorm(np.exp(np.mean([np.log(imgs[k] + E) for k in keys], axis=0)))

combos = {
    "baseline: g1/FFT": imgs["g1/FFT"],
    "mejor simple: c35/S": imgs["c35/S"],
    "media arit. 6 imagenes": amean(list(imgs)),
    "media geom. 6 imagenes": gmean(list(imgs)),
    "geom. c35 (FFT x S)": gmean(["c35/FFT", "c35/S"]),
    "geom. por campana (g1 x g2, FFT x S)": gmean(["g1/FFT", "g1/S", "g2/FFT", "g2/S"]),
}

lam = C[None, :] / np.maximum(F[:, None], 1e-9)
ok = (lam >= 2 * DX) & (lam <= 1.5 * AP)
def ridge_valid(A):
    r = np.full(F.size, np.nan); has = ok.any(axis=1)
    r[has] = C[np.argmax(np.where(ok, A, -np.inf)[has], axis=1)]
    return r
def quality(A):
    """suavidad = desvio de la 2a diferencia de la cresta (menor = mas suave);
    ancho = % del rango de c por encima de 0,5; contraste = 1 - media/max."""
    r = ridge_valid(A); m = np.isfinite(r)
    smooth = float(np.std(np.diff(r[m], 2))) if m.sum() > 4 else np.nan
    w = float(np.mean((A[m] >= 0.5).sum(axis=1)) * (C[1]-C[0]) / (C[-1]-C[0]) * 100)
    ct = float(np.mean(1 - A[m].mean(axis=1) / np.maximum(A[m].max(axis=1), 1e-30)))
    band = (F >= 12) & (F <= 22) & m
    return smooth, w, ct, float(np.median(r[band])), float(np.std(r[band]))

print(f"\n{'combinacion':<38}{'suavidad':>10}{'ancho%':>8}{'contr':>8}{'c 12-22Hz':>11}{'sigma':>7}")
rows = []
for k, A in combos.items():
    s, w, ct, md, sd = quality(A)
    rows.append((k, s, w, ct, md, sd))
    print(f"{k:<38}{s:10.2f}{w:8.2f}{ct:8.3f}{md:11.1f}{sd:7.1f}", flush=True)
best = min(rows, key=lambda r: r[1])[0]
print(f"\n=> mas suave: {best}", flush=True)

np.savez_compressed(OUT / "mejor_imagen.npz", F=F, C=C,
                    **{k.replace("/", "_").replace(" ", "_").replace(".", ""): v for k, v in combos.items()},
                    ridge_best=ridge_valid(combos[best]))
r = ridge_valid(combos[best]); m = np.isfinite(r)
json.dump({"combinacion": best, "f_hz": F[m].tolist(), "c_ms": r[m].tolist()},
          open(OUT / "curva_mejor.json", "w"), indent=1)
print(f"curva -> curva_mejor.json ({int(m.sum())} puntos, {F[m][0]:.1f}-{F[m][-1]:.1f} Hz)", flush=True)

import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
fig, axes = plt.subplots(2, 3, figsize=(20, 11))
for ax, (k, A) in zip(axes.ravel(), combos.items()):
    ax.pcolormesh(F, C, A.T, shading="auto", cmap="turbo", vmin=0, vmax=1)
    rr = ridge_valid(A); ax.plot(F, rr, "w.", ms=3.5)
    s, w, ct, md, sd = quality(A)
    ax.set_title(f"{k}\nsuavidad {s:.2f} | ancho {w:.1f}% | c(12-22Hz) {md:.0f}+-{sd:.0f} m/s", fontsize=10)
    ax.set_xlabel("f [Hz]"); ax.set_ylabel("c [m/s]"); ax.set_ylim(C[0], C[-1])
fig.suptitle("Busqueda de la mejor imagen de dispersion — combinaciones sobre grilla comun", fontsize=13)
fig.tight_layout(); p = OUT / "busqueda_mejor_imagen.png"; fig.savefig(p, dpi=120)
print(f"-> {p}", flush=True)
