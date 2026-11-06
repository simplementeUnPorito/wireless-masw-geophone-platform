"""FFT/Park vs CWT-Morlet: SOLO la imagen de dispersion, arreglo completo.

Gather real de Canchita tal cual lo usa la UI (alineado por martillo, apilado
por distancia, interpolado a base comun) leido de
data/processed/Canchita/field_review_masw_state.npz.

No se toca nada de geophone_scope/. No hay picking ni inversion aca.
"""
import sys, time
from pathlib import Path
import numpy as np

ROOT = next(a for a in Path(__file__).resolve().parents if (a / ".gitmodules").exists())
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "src/interfaces/python"))

from cwt_morlet_masw_reference import cwt_morlet_dispersion_image
from geophone_scope.masw_dispersion import phase_shift_dispersion_image, common_finite_window

NPZ = ROOT / "data/processed/Canchita/field_review_masw_state.npz"
OUT = Path(__file__).resolve().parent

C_MIN, C_MAX = 30.0, 300.0
C_STEP_FFT = 0.1          # el que usa la app hoy
C_STEP_CWT = 1.0          # el paso fino es intratable para la CWT
F_MIN, F_MAX = 8.0, 50.0
GATE_S = 1.5              # solo para el diagnostico "FFT con ventana corta"


def norm_rows(A):
    return A / np.maximum(A.max(axis=1, keepdims=True), 1e-30)


def band_median(f, c, A, lo, hi):
    m = (f >= lo) & (f <= hi)
    return float(np.median(c[np.argmax(A[m], axis=1)])) if m.any() else float("nan")


def sharpness(f, c, A, lo, hi):
    """Ancho medio de la fila normalizada por encima de 0.5 -> cuan definida
    esta la cresta. Menor = imagen mas limpia."""
    m = (f >= lo) & (f <= hi)
    dc = float(c[1] - c[0])
    return float(np.mean([(row >= 0.5).sum() * dc for row in A[m]]))


def contrast(f, c, A, lo, hi):
    """1 - (energia fuera del pico / energia total) por fila: cuanta de la
    fila esta concentrada cerca de la cresta."""
    m = (f >= lo) & (f <= hi)
    return float(np.mean([1.0 - (row.sum() - row.max()) / max(row.sum(), 1e-30)
                          for row in A[m]]))


def report(label, f, c, A, secs):
    print(f"\n--- {label}   ({secs:.1f} s, grilla {A.shape[0]}f x {A.shape[1]}c) ---", flush=True)
    print(f"    {'banda':>10} {'cresta':>9} {'ancho>0.5':>10} {'contraste':>10}", flush=True)
    for lo, hi in [(8,15),(15,20),(20,35),(35,50),(10,50)]:
        print(f"    {lo:3d}-{hi:3d} Hz {band_median(f,c,A,lo,hi):9.1f} "
              f"{sharpness(f,c,A,lo,hi):10.1f} {contrast(f,c,A,lo,hi):10.3f}", flush=True)


def main():
    with np.load(NPZ) as d:
        time_axis = np.asarray(d["masw_time"], float)
        distances = np.asarray(d["masw_distances"], float)
        matrix = np.asarray(d["masw_matrix"], float)

    t_trim, m_trim = common_finite_window(time_axis, matrix, t_min=0.0)
    fs = 1.0 / float(np.median(np.diff(t_trim)))
    u = m_trim.T
    print(f"gather completo: {u.shape[1]} canales {distances.min():.0f}-{distances.max():.0f} m "
          f"(dx={np.median(np.diff(distances)):.0f} m, apertura {np.ptp(distances):.0f} m)", flush=True)
    print(f"registro comun sin NaN desde t=0: {u.shape[0]} muestras "
          f"({t_trim[0]:.3f}..{t_trim[-1]:.3f} s), fs={fs:.1f} Hz", flush=True)

    res = {}

    t0 = time.time()
    ff, cf, Af = phase_shift_dispersion_image(u, distances, fs, C_MIN, C_MAX,
                                             C_STEP_FFT, f_max=F_MAX, f_min=F_MIN)
    t_fft = time.time() - t0
    Af = norm_rows(Af)
    report("FFT / Park  (baseline actual de la app)", ff, cf, Af, t_fft)
    res["FFT / Park\n(baseline actual)"] = (ff, cf, Af, t_fft)

    # Diagnostico: la CWT usa solo el 15% temporal mas energetico. Si la FFT
    # con ventana corta ya iguala a la CWT, la ganancia es del gateo y no de
    # la wavelet.
    ng = int(GATE_S * fs)
    t0 = time.time()
    fg, cg, Ag = phase_shift_dispersion_image(u[:ng], distances, fs, C_MIN, C_MAX,
                                              C_STEP_FFT, f_max=F_MAX, f_min=F_MIN)
    t_gate = time.time() - t0
    Ag = norm_rows(Ag)
    report(f"FFT / Park  (diagnostico: solo 0-{GATE_S} s)", fg, cg, Ag, t_gate)
    res[f"FFT / Park\n(diagnostico: 0-{GATE_S}s)"] = (fg, cg, Ag, t_gate)

    t0 = time.time()
    fw, cw, Aw = cwt_morlet_dispersion_image(
        u, distances, fs, C_MIN, C_MAX, C_STEP_CWT,
        f_min=F_MIN, f_max=F_MAX, f_step=1.0,
        n_cycles=6.0, n_sigma=4.0, top_energy_fraction=0.15,
        amplitude_percentile=95.0, normalization="frequency_max")
    t_cwt = time.time() - t0
    report("CWT / Morlet  (experimental)", fw, cw, Aw, t_cwt)
    res["CWT / Morlet\n(experimental)"] = (fw, cw, Aw, t_cwt)

    print(f"\ntiempos: FFT {t_fft:.1f} s | FFT gateada {t_gate:.1f} s | "
          f"CWT {t_cwt:.1f} s  -> CWT/FFT = x{t_cwt/max(t_fft,1e-9):.0f}", flush=True)

    np.savez_compressed(OUT / "resultados.npz",
                        f_fft=ff, c_fft=cf, A_fft=Af,
                        f_gate=fg, c_gate=cg, A_gate=Ag,
                        f_cwt=fw, c_cwt=cw, A_cwt=Aw,
                        distances=distances, fs=fs)
    plot(res)


def plot(res):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, len(res), figsize=(6.0 * len(res), 5.6), squeeze=False)
    for ax, (label, (f, c, A, secs)) in zip(axes[0], res.items()):
        ax.pcolormesh(f, c, A.T, shading="auto", cmap="turbo", vmin=0, vmax=1)
        ax.plot(f, c[np.argmax(A, axis=1)], "w.", ms=2.5, alpha=0.85)
        ax.axvspan(20, 35, color="w", alpha=0.10)
        ax.set_title(f"{label}\ncresta 20-35 Hz: {band_median(f,c,A,20,35):.1f} m/s   ({secs:.0f} s)")
        ax.set_xlabel("f [Hz]"); ax.set_ylabel("c [m/s]"); ax.set_ylim(30, 300)
    fig.suptitle("Canchita — arreglo completo 10-50 m (21 canales), imagen de dispersion normalizada por frecuencia")
    fig.tight_layout()
    p = OUT / "fft_vs_cwt_canchita.png"
    fig.savefig(p, dpi=130)
    print(f"figura -> {p}", flush=True)


if __name__ == "__main__":
    main()
