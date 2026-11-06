"""Combinar campana 10-50 m (g1) con campana 10-36 m (g2).

OJO: no aumenta la apertura (10-36 esta contenido en 10-50), asi que NO mejora
la profundidad de investigacion. Lo que busca es mejorar SNR entre 10 y 36 m.

Dos formas:
  apilada  -> 21 canales; en 10-36 m se promedian las dos campanas
  35 canales -> las dos campanas como canales separados (offsets repetidos)
En ambas se corrige ganancia (RMS unitario) y polaridad (signo por correlacion).
"""
import sys, time
from pathlib import Path
import numpy as np
ROOT = next(a for a in Path(__file__).resolve().parents if (a / ".gitmodules").exists())
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(ROOT / "src/interfaces/python"))
from tf_slant_stack import tf_dispersion_image
from geophone_scope.masw_dispersion import phase_shift_dispersion_image, common_finite_window
OUT = Path(__file__).resolve().parent
C_MIN, C_MAX, C_STEP = 30.0, 300.0, 0.5
F_MIN, F_MAX, F_STEP = 5.0, 50.0, 0.5

d = np.load(ROOT / "data/processed/Canchita/field_review_masw_state.npz")
t1, m1 = common_finite_window(d['wf_g1_common_time'], d['wf_g1_matrix'], t_min=0.0)
t2, m2 = common_finite_window(d['wf_g2_common_time'], d['wf_g2_matrix'], t_min=0.0)
dd1, dd2 = np.asarray(d['wf_g1_distances'], float), np.asarray(d['wf_g2_distances'], float)
n = min(t1.size, t2.size); fs = 1.0 / float(np.median(np.diff(t1)))
m1, m2, t = m1[:, :n], m2[:, :n], t1[:n]
norm = lambda x: x / np.maximum(np.sqrt(np.mean(x ** 2, axis=1, keepdims=True)), 1e-30)
m1n, m2n = norm(m1), norm(m2)
print(f"ventana comun: {n} muestras ({t[-1]:.2f} s), fs={fs:.0f} Hz", flush=True)

# --- apilada: promedio con polaridad corregida donde hay solapamiento
stack = m1n.copy(); flips = []
for k, dv in enumerate(dd2):
    i1 = int(np.where(dd1 == dv)[0][0])
    s = np.sign(np.dot(m1n[i1], m2n[k])) or 1.0
    if s < 0: flips.append(int(dv))
    stack[i1] = 0.5 * (m1n[i1] + s * m2n[k])
print(f"polaridad invertida antes de apilar en: {flips} m", flush=True)

# --- 35 canales: las dos campanas como canales separados
cat_m = np.vstack([m1n] + [np.sign(np.dot(m1n[int(np.where(dd1 == dv)[0][0])], m2n[k])) * m2n[k]
                           for k, dv in enumerate(dd2)])
cat_d = np.concatenate([dd1, dd2])
print(f"configs: g1 sola {m1n.shape[0]} ch | apilada {stack.shape[0]} ch | concatenada {cat_m.shape[0]} ch\n", flush=True)

cfgs = {"g1 sola (10-50 m)": (m1n, dd1), "apilada (10-50 m)": (stack, dd1),
        "35 canales (10-50 m)": (cat_m, cat_d)}
res = {}
for name, (mat, dist) in cfgs.items():
    u = mat.T
    t0 = time.time(); f, c, A = phase_shift_dispersion_image(u, dist, fs, C_MIN, C_MAX, C_STEP, f_max=F_MAX, f_min=F_MIN)
    res[(name, "FFT")] = (f, c, A / np.maximum(A.max(axis=1, keepdims=True), 1e-30), time.time() - t0)
    t0 = time.time(); f, c, A = tf_dispersion_image(u, dist, fs, C_MIN, C_MAX, C_STEP, method="stockwell",
                                                    f_min=F_MIN, f_max=F_MAX, f_step=F_STEP, time_decimation=2)
    res[(name, "S-transform")] = (f, c, A, time.time() - t0)
    print(f"{name}: listo ({res[(name,'S-transform')][3]:.0f} s)", flush=True)

def stats(f, c, A, lo, hi):
    m = (f >= lo) & (f <= hi); rows = A[m]; r = c[np.argmax(rows, axis=1)]
    md = np.median(rows, axis=1, keepdims=True); mx = rows.max(axis=1, keepdims=True)
    z = (rows - md) / np.maximum(mx - md, 1e-30)
    w = np.mean((z >= 0.5).sum(axis=1) * float(c[1]-c[0])) / float(c[-1]-c[0]) * 100
    return float(np.median(r)), float(np.percentile(r,75)-np.percentile(r,25)), w

print(f"\n{'config':<22}{'metodo':<13}{'banda':>9}{'cresta':>9}{'IQR':>8}{'ancho%':>9}")
for (name, meth), (f, c, A, _) in res.items():
    for lo, hi in [(5,10),(10,15),(15,20),(20,35)]:
        md, iqr, w = stats(f, c, A, lo, hi)
        print(f"{name:<22}{meth:<13}{f'{lo}-{hi}':>9}{md:9.1f}{iqr:8.1f}{w:9.1f}")
    print()

import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
def fr(A):
    md = np.median(A, axis=1, keepdims=True); Z = np.clip(A - md, 0, None)
    return Z / np.maximum(Z.max(axis=1, keepdims=True), 1e-30)
fig, axes = plt.subplots(2, 3, figsize=(20, 11))
for col, name in enumerate(cfgs):
    for row, meth in enumerate(["FFT", "S-transform"]):
        f, c, A, s = res[(name, meth)]; ax = axes[row][col]
        ax.pcolormesh(f, c, fr(A).T, shading="auto", cmap="turbo", vmin=0, vmax=1)
        ax.set_title(f"{name} — {meth}   [{s:.0f} s]", fontsize=11)
        ax.set_xlabel("f [Hz]"); ax.set_ylabel("c [m/s]"); ax.set_ylim(c[0], c[-1])
fig.suptitle("Combinar campana 10-50 m con campana 10-36 m | ganancia y polaridad corregidas | piso por fila restado", fontsize=13)
fig.tight_layout(); p = OUT / "comparacion_combinada.png"; fig.savefig(p, dpi=120); print(f"-> {p}")
