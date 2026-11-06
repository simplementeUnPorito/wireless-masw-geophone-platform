"""Mismo experimento sobre el grupo 2 = campana 2026-07-03 (la del Canchita.zip):
14 canales 10-36 m. Es la geometria del prototipo del design notes."""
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
with np.load(ROOT / "data/processed/Canchita/field_review_masw_state.npz") as d:
    ta, dist, mat = (np.asarray(d[k], float) for k in
                     ("wf_g2_common_time", "wf_g2_distances", "wf_g2_matrix"))
t, m = common_finite_window(ta, mat, t_min=0.0)
fs = 1.0 / float(np.median(np.diff(t))); u = m.T
print(f"grupo 2: {u.shape[1]} canales {dist.min():.0f}-{dist.max():.0f} m | "
      f"{u.shape[0]} muestras ({t[-1]:.2f} s) | fs={fs:.1f} Hz", flush=True)
res = {}
t0 = time.time(); f, c, A = phase_shift_dispersion_image(u, dist, fs, C_MIN, C_MAX, C_STEP, f_max=F_MAX, f_min=F_MIN)
res["fft"] = (f, c, A / np.maximum(A.max(axis=1, keepdims=True), 1e-30), time.time() - t0)
print(f"FFT listo ({res['fft'][3]:.1f} s)", flush=True)
for meth in ("morlet", "stockwell"):
    t0 = time.time()
    f, c, A = tf_dispersion_image(u, dist, fs, C_MIN, C_MAX, C_STEP, method=meth,
                                  f_min=F_MIN, f_max=F_MAX, f_step=F_STEP, time_decimation=2)
    res[meth] = (f, c, A, time.time() - t0)
    print(f"{meth} listo ({res[meth][3]:.1f} s)", flush=True)
np.savez_compressed(OUT / "resultados_g2.npz",
                    **{f"{k}_{n}": v for k, (fa, ca, Aa, _) in res.items()
                       for n, v in (("f", fa), ("c", ca), ("A", Aa))},
                    **{f"{k}_secs": np.array(v[3]) for k, v in res.items()}, distances=dist, fs=fs)
def rid(f, c, A, lo, hi):
    m = (f >= lo) & (f <= hi); return float(np.median(c[np.argmax(A[m], axis=1)]))
print(f"\n{'ruta':<14}{'8-15':>9}{'15-20':>9}{'20-35':>9}{'35-50':>9}   [m/s]")
for k, lab in (("fft","FFT/Park"),("morlet","CWT-Morlet"),("stockwell","S-transform")):
    f, c, A, _ = res[k]
    print(f"{lab:<14}" + "".join(f"{rid(f,c,A,lo,hi):9.1f}" for lo,hi in [(8,15),(15,20),(20,35),(35,50)]))
print("\n(referencia del design notes para esta campana: ~62-64 m/s en 20-35 Hz)")
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
def fr(A):
    md = np.median(A, axis=1, keepdims=True); Z = np.clip(A - md, 0, None)
    return Z / np.maximum(Z.max(axis=1, keepdims=True), 1e-30)
fig, axes = plt.subplots(1, 3, figsize=(20, 6.2))
for ax, (lab, k) in zip(axes, [("FFT / Park","fft"),("CWT / Morlet","morlet"),("S-transform","stockwell")]):
    f, c, A, s = res[k]; A = fr(A)
    ax.pcolormesh(f, c, A.T, shading="auto", cmap="turbo", vmin=0, vmax=1)
    ax.set_title(f"{lab}   [{s:.0f} s]", fontsize=13)
    ax.set_xlabel("f [Hz]"); ax.set_ylabel("c [m/s]"); ax.set_xlim(f[0], f[-1]); ax.set_ylim(c[0], c[-1])
fig.suptitle("Campana 2026-07-03 (la del Canchita.zip): 14 canales 10-36 m | normalizada por frecuencia con el piso restado", fontsize=12)
fig.tight_layout(); p = OUT / "comparacion_g2.png"; fig.savefig(p, dpi=130); print(f"-> {p}")
