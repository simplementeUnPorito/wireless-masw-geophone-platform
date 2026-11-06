"""Imagen de dispersion fina: f desde 3 Hz, grillas finas, 3 metodos.
FFT/Park (baseline) vs CWT-Morlet vs S-transform. Solo imagen."""
import sys, time
from pathlib import Path
import numpy as np

ROOT = next(a for a in Path(__file__).resolve().parents if (a / ".gitmodules").exists())
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(ROOT / "src/interfaces/python"))
from tf_slant_stack import tf_dispersion_image
from geophone_scope.masw_dispersion import phase_shift_dispersion_image, common_finite_window

OUT = Path(__file__).resolve().parent
C_MIN, C_MAX, C_STEP = 20.0, 300.0, 0.5      # antes 30-300 paso 1 (CWT) -> menos cuadrado
F_MIN, F_MAX, F_STEP = 3.0, 50.0, 0.5        # antes desde 8 Hz paso 1
DEC = 4

with np.load(ROOT / "data/processed/Canchita/field_review_masw_state.npz") as d:
    ta, dist, mat = (np.asarray(d[k], float) for k in ("masw_time", "masw_distances", "masw_matrix"))
t_trim, m_trim = common_finite_window(ta, mat, t_min=0.0)
fs = 1.0 / float(np.median(np.diff(t_trim))); u = m_trim.T
print(f"{u.shape[1]} canales {dist.min():.0f}-{dist.max():.0f} m | {u.shape[0]} muestras "
      f"({t_trim[-1]:.2f} s) | fs={fs:.1f} Hz", flush=True)
print(f"grillas: f {F_MIN}-{F_MAX} paso {F_STEP} Hz | c {C_MIN}-{C_MAX} paso {C_STEP} m/s "
      f"| decimacion temporal x{DEC}\n", flush=True)

res = {}
t0 = time.time()
f, c, A = phase_shift_dispersion_image(u, dist, fs, C_MIN, C_MAX, C_STEP, f_max=F_MAX, f_min=F_MIN)
A = A / np.maximum(A.max(axis=1, keepdims=True), 1e-30)
res["fft"] = (f, c, A, time.time() - t0)
print(f"FFT/Park listo ({res['fft'][3]:.1f} s, {A.shape})", flush=True)

for meth in ("morlet", "stockwell"):
    t0 = time.time()
    last = [-1]
    def prog(fi, n, fh, _m=meth, _l=last):
        pct = int(100 * (fi + 1) / n)
        if pct >= _l[0] + 20:
            _l[0] = pct; print(f"  {_m}: {pct}% (f={fh:.1f} Hz)", flush=True)
    f, c, A = tf_dispersion_image(u, dist, fs, C_MIN, C_MAX, C_STEP, method=meth,
                                  f_min=F_MIN, f_max=F_MAX, f_step=F_STEP,
                                  time_decimation=DEC, progress=prog)
    res[meth] = (f, c, A, time.time() - t0)
    print(f"{meth} listo ({res[meth][3]:.1f} s, {A.shape})", flush=True)

np.savez_compressed(OUT / "resultados_finos.npz",
                    **{f"{k}_{n}": v for k, (fa, ca, Aa, _) in res.items()
                       for n, v in (("f", fa), ("c", ca), ("A", Aa))},
                    **{f"{k}_secs": np.array(v[3]) for k, v in res.items()},
                    distances=dist, fs=fs)
print("\n-> resultados_finos.npz", flush=True)

def stats(f, c, A, lo, hi):
    m = (f >= lo) & (f <= hi); rows = A[m]
    r = c[np.argmax(rows, axis=1)]
    med = np.median(rows, axis=1, keepdims=True); mx = rows.max(axis=1, keepdims=True)
    z = (rows - med) / np.maximum(mx - med, 1e-30)
    w = np.mean((z >= 0.5).sum(axis=1) * float(c[1]-c[0])) / float(c[-1]-c[0]) * 100
    ct = float(np.mean(1 - rows.mean(axis=1) / np.maximum(rows.max(axis=1), 1e-30)))
    return float(np.median(r)), float(np.percentile(r,75)-np.percentile(r,25)), w, ct

print(f"\n{'ruta':<12}{'banda':>11}{'cresta':>9}{'IQR':>8}{'ancho%':>8}{'contr':>8}", flush=True)
for k, lab in (("fft","FFT/Park"),("morlet","CWT-Morlet"),("stockwell","S-transform")):
    f, c, A, _ = res[k]
    for lo, hi in [(3,8),(8,15),(15,20),(20,35),(35,50)]:
        md, iqr, w, ct = stats(f, c, A, lo, hi)
        print(f"{lab:<12}{f'{lo}-{hi} Hz':>11}{md:9.1f}{iqr:8.1f}{w:8.1f}{ct:8.3f}", flush=True)
    print(flush=True)
