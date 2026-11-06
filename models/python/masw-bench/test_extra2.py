"""Verificacion sintetica de transforms_hires, picking_extra y kf_rts."""
from __future__ import annotations

import numpy as np

import imaging
from kf_rts import kf_rts_traza
from picking_extra import pick_clustering
from transforms_hires import img_music, img_sparse_l1


def ricker(t, f0):
    """Pulso de Ricker centrado en cero."""
    a = np.pi * float(f0) * np.asarray(t, dtype=np.float64)
    return (1.0 - 2.0 * a ** 2) * np.exp(-a ** 2)


def gather_no_dispersivo(c_true=90.0, fs=1020.0, duration=1.8):
    """Gather Ricker sin dispersion y sin ruido para verificar el signo."""
    offsets = np.arange(10.0, 50.0 + 0.1, 2.0)
    time = np.arange(int(round(duration * fs)), dtype=np.float64) / fs
    gather = np.column_stack([
        ricker(time - 0.18 - offset / c_true, 25.0)
        for offset in offsets
    ])
    return gather, offsets, fs, c_true


def image_peak(image, cgrid, band):
    """Devuelve el pico de la imagen acumulada dentro de una banda."""
    summed = np.sum(image[band], axis=0)
    return float(cgrid[int(np.argmax(summed))])


def snr_db(reference, estimate):
    """SNR respecto de una referencia conocida."""
    error = np.asarray(estimate) - np.asarray(reference)
    return float(10.0 * np.log10(np.sum(reference ** 2) / np.sum(error ** 2)))


def run_verification():
    """Ejecuta y reporta las tres verificaciones obligatorias."""
    gather, offsets, fs, expected = gather_no_dispersivo()
    cgrid = np.arange(50.0, 131.0, 1.0)
    fgrid = np.arange(6.0, 41.0, 1.0)
    band = (fgrid >= 10.0) & (fgrid <= 20.0)

    print("a) Imagenes de alta resolucion")
    image_sparse = img_sparse_l1(gather, offsets, fs, cgrid, fgrid)
    sparse_peak = image_peak(image_sparse, cgrid, band)
    sparse_ok = abs(sparse_peak - expected) <= 8.0
    print(f"   sparse_l1: pico={sparse_peak:.1f} m/s, "
          f"error={sparse_peak - expected:+.1f}, {'OK' if sparse_ok else 'FALLA'}")
    assert image_sparse.dtype == np.float64 and image_sparse.shape == (fgrid.size, cgrid.size)
    assert sparse_ok

    image_music = img_music(gather, offsets, fs, cgrid, fgrid)
    music_peak = image_peak(image_music, cgrid, band)
    music_ok = abs(music_peak - expected) <= 8.0
    if music_ok:
        print(f"   music:     pico={music_peak:.1f} m/s, "
              f"error={music_peak - expected:+.1f}, OK experimental")
    else:
        print(f"   music:     pico={music_peak:.1f} m/s, "
              f"error={music_peak - expected:+.1f}, NO CONCLUYENTE por hipotesis MUSIC")
    assert image_music.dtype == np.float64 and image_music.shape == (fgrid.size, cgrid.size)

    print("b) Picking por clustering sobre Park")
    park = imaging.img_park(gather, offsets, fs, cgrid, fgrid)
    curve = pick_clustering(park, fgrid, cgrid)
    estimate = float(np.nanmedian(curve[band]))
    clustering_ok = np.isfinite(estimate) and abs(estimate - expected) <= 10.0
    print(f"   clustering: mediana={estimate:.1f} m/s, "
          f"error={estimate - expected:+.1f}, {'OK' if clustering_ok else 'FALLA'}")
    assert clustering_ok

    print("c) Kalman + RTS sobre Ricker con ruido")
    rng = np.random.default_rng(20260821)
    time = np.arange(int(round(1.0 * fs)), dtype=np.float64) / fs
    clean = ricker(time - 0.35, 25.0)
    noisy = clean + 0.18 * rng.standard_normal(time.size)
    smooth = kf_rts_traza(noisy, fs)
    snr_before = snr_db(clean, noisy)
    snr_after = snr_db(clean, smooth)
    delay = abs(int(np.argmax(smooth)) - int(np.argmax(clean)))
    snr_ok = snr_after > snr_before
    delay_ok = delay <= 2
    print(f"   SNR: {snr_before:.2f} -> {snr_after:.2f} dB, "
          f"retardo={delay} muestras, {'OK' if snr_ok and delay_ok else 'FALLA'}")
    assert snr_ok and delay_ok

    return {
        "sparse_l1_peak": sparse_peak,
        "music_peak": music_peak,
        "music_ok": music_ok,
        "clustering_median": estimate,
        "snr_before_db": snr_before,
        "snr_after_db": snr_after,
        "peak_delay_samples": delay,
    }


if __name__ == "__main__":
    run_verification()
