"""Figura comparativa final. Reusa resultados.npz, no recalcula nada."""
import numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path

OUT = Path(__file__).resolve().parent
d = np.load(OUT / "resultados.npz")

def floor_removed(A):
    """Resta el piso por fila (mediana) y renormaliza. Solo display: el argmax
    por fila no cambia."""
    med = np.median(A, axis=1, keepdims=True)
    Z = np.clip(A - med, 0, None)
    return Z / np.maximum(Z.max(axis=1, keepdims=True), 1e-30)

panels = [
    ("FFT / Park\n(baseline actual de la app)", d["f_fft"], d["c_fft"], d["A_fft"], 0.8),
    ("CWT / Morlet\n(experimental, tal cual el prototipo)", d["f_cwt"], d["c_cwt"], d["A_cwt"], 201.4),
    ("CWT / Morlet\n(mismo dato, piso por fila restado — solo display)",
     d["f_cwt"], d["c_cwt"], floor_removed(d["A_cwt"]), 201.4),
]

fig, axes = plt.subplots(1, 3, figsize=(19, 5.8))
for ax, (label, f, c, A, secs) in zip(axes, panels):
    ax.pcolormesh(f, c, A.T, shading="auto", cmap="turbo", vmin=0, vmax=1)
    ridge = c[np.argmax(A, axis=1)]
    ax.plot(f, ridge, "w.", ms=3.5, alpha=0.9)
    m = (f >= 20) & (f <= 35)
    r = ridge[m]
    iqr = np.percentile(r, 75) - np.percentile(r, 25)
    ax.set_title(f"{label}\ncresta 20-35 Hz: {np.median(r):.1f} m/s  (IQR {iqr:.1f})   [{secs:.0f} s]")
    ax.set_xlabel("f [Hz]"); ax.set_ylabel("c [m/s]"); ax.set_ylim(30, 300)
fig.suptitle("Canchita — arreglo completo 10-50 m, 21 canales, apertura 40 m | imagen de dispersion normalizada por frecuencia",
             fontsize=12)
fig.tight_layout()
p = OUT / "comparacion_final.png"
fig.savefig(p, dpi=130)
print(f"-> {p}")
