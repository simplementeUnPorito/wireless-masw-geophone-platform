"""Test 2 del design notes: onda de velocidad conocida (120 m/s) -> la CWT debe
recuperar ~120 m/s. Sanity check antes de gastar minutos en Canchita."""
import sys, time
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(next(a for a in Path(__file__).resolve().parents if (a / ".gitmodules").exists()) / "src/interfaces/python"))

from cwt_morlet_masw_reference import cwt_morlet_dispersion_image
from geophone_scope.masw_dispersion import phase_shift_dispersion_image

fs = 1020.0
c_true = 120.0
offsets = np.arange(10.0, 51.0, 2.0)          # misma geometria que Canchita
t = np.arange(0.0, 1.5, 1.0 / fs)
f0 = 30.0                                      # Ricker central
rng = np.random.default_rng(0)

def ricker(tt, f0):
    a = (np.pi * f0 * tt) ** 2
    return (1 - 2 * a) * np.exp(-a)

u = np.zeros((t.size, offsets.size))
for j, x in enumerate(offsets):
    u[:, j] = ricker(t - 0.05 - x / c_true, f0) + 0.02 * rng.standard_normal(t.size)

def ridge_median(f, c, A, lo, hi):
    m = (f >= lo) & (f <= hi)
    return float(np.median(c[np.argmax(A[m], axis=1)]))

t0 = time.time()
ff, cf, Af = phase_shift_dispersion_image(u, offsets, fs, 40, 300, 1.0, f_max=60, f_min=8)
t_fft = time.time() - t0

t0 = time.time()
fw, cw, Aw = cwt_morlet_dispersion_image(u, offsets, fs, 40, 300, 1.0,
                                         f_min=8.0, f_max=60.0, f_step=1.0)
t_cwt = time.time() - t0

print(f"FFT/Park  mediana cresta 20-50 Hz = {ridge_median(ff,cf,Af,20,50):7.2f} m/s   ({t_fft:.2f}s)")
print(f"CWT/Morlet mediana cresta 20-50 Hz = {ridge_median(fw,cw,Aw,20,50):7.2f} m/s   ({t_cwt:.2f}s)")
print(f"verdad = {c_true} m/s")
for lo, hi in [(10,20),(20,35),(35,50)]:
    print(f"  {lo:2d}-{hi:2d} Hz  FFT={ridge_median(ff,cf,Af,lo,hi):7.2f}  CWT={ridge_median(fw,cw,Aw,lo,hi):7.2f}")
