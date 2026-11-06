"""Comparacion visual limpia de las tres transformadas: sin sombreados, sin
limites, sin cresta. Solo las imagenes para juzgar calidad. No recalcula nada."""
import numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path

OUT = Path(__file__).resolve().parent
d = np.load(OUT / "resultados_finos.npz")

def floor_removed(A):
    med = np.median(A, axis=1, keepdims=True)
    Z = np.clip(A - med, 0, None)
    return Z / np.maximum(Z.max(axis=1, keepdims=True), 1e-30)

panels = [("FFT / Park", "fft"), ("CWT / Morlet", "morlet"), ("S-transform", "stockwell")]

fig, axes = plt.subplots(1, 3, figsize=(20, 6.2))
for ax, (label, key) in zip(axes, panels):
    f, c, A = d[f"{key}_f"], d[f"{key}_c"], floor_removed(d[f"{key}_A"])
    ax.pcolormesh(f, c, A.T, shading="auto", cmap="turbo", vmin=0, vmax=1)
    ax.set_title(f"{label}   [{float(d[f'{key}_secs']):.0f} s]", fontsize=13)
    ax.set_xlabel("f [Hz]"); ax.set_ylabel("c [m/s]")
    ax.set_xlim(f[0], f[-1]); ax.set_ylim(c[0], c[-1])
fig.suptitle("Canchita, 21 canales 10-50 m | f 3-50 Hz, c 20-300 m/s | normalizada por frecuencia con el piso restado",
             fontsize=12)
fig.tight_layout()
p = OUT / "comparacion_limpia.png"
fig.savefig(p, dpi=130); print(f"-> {p}")
