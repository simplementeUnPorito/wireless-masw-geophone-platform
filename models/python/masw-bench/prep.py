"""Bloque B: remuestreo a base comun, QC por golpe y alineacion fina.

Reglas duras:
  - El trigger del martillo define t0. Es el unico alineamiento entre offsets
    distintos: los retardos fisicos x/c NUNCA se corrigen por correlacion.
  - La alineacion fina sub-muestra se aplica SOLO entre repeticiones del mismo
    offset, que en principio miden lo mismo y solo difieren en jitter de trigger.
  - Rechazo de outliers robusto (mediana/MAD), con motivo registrado.
"""
from __future__ import annotations

import numpy as np

from shots import ShotRecord

_EPS = 1e-30


# --------------------------------------------------------------- remuestreo
def resample_to(x: np.ndarray, fs_in: float, fs_out: float) -> np.ndarray:
    """Remuestreo por polifase (reusa el del repo)."""
    if abs(fs_in - fs_out) < 1e-6:
        return np.asarray(x, dtype=np.float64)
    from geophone_scope.field_review_data import resample_signal
    return np.asarray(resample_signal(x, fs_in, fs_out), dtype=np.float64)


def to_common_grid(shots: list[ShotRecord], fs_out: float,
                   t0: float = -0.2, t1: float = 3.0):
    """Lleva cada golpe a un eje de tiempo comun relativo al trigger.

    Devuelve (traces (n_shots, n_time), tgrid, meta). El recorte [t0, t1] es
    relativo al golpe; t0 negativo conserva pre-trigger, necesario para medir
    ruido y para el mute de pre-trigger.
    """
    n = int(round((t1 - t0) * fs_out))
    tgrid = t0 + np.arange(n) / fs_out
    traces = np.full((len(shots), n), np.nan)
    meta = []
    for i, s in enumerate(shots):
        g = resample_to(s.geo, s.fs, fs_out)
        idx = np.round((s.trigger_s + tgrid) * fs_out).astype(int)
        ok = (idx >= 0) & (idx < g.size)
        traces[i, ok] = g[idx[ok]]
        meta.append({"shot_id": s.shot_id, "folder": s.folder,
                     "distance_m": s.distance_m, "fs_orig": s.fs,
                     "trigger_s": s.trigger_s, "cobertura": float(ok.mean())})
    return traces, tgrid, meta


# --------------------------------------------------------------------- QC
def band_energy(x: np.ndarray, fs: float,
                bands=((1, 5), (5, 10), (10, 20), (20, 50), (50, 120))) -> dict:
    X = np.fft.rfft(np.nan_to_num(x))
    f = np.fft.rfftfreq(x.size, 1 / fs)
    p = np.abs(X) ** 2
    tot = float(p.sum()) + _EPS
    return {"E_%g_%g" % (a, b): float(p[(f >= a) & (f < b)].sum() / tot) for a, b in bands}


def shot_qc(trace: np.ndarray, tgrid: np.ndarray, fs: float,
            ref: np.ndarray | None) -> dict:
    """Metricas por golpe. `ref` es la traza de referencia robusta del offset."""
    pre = trace[tgrid < 0.0]
    post = trace[(tgrid >= 0.0) & (tgrid < 1.0)]
    pre = pre[np.isfinite(pre)]
    post = post[np.isfinite(post)]
    rms_pre = float(np.sqrt(np.mean(pre ** 2))) if pre.size else np.nan
    rms_post = float(np.sqrt(np.mean(post ** 2))) if post.size else np.nan
    finite = trace[np.isfinite(trace)]
    peak = float(np.max(np.abs(finite))) if finite.size else np.nan
    out = {
        "rms_pre": rms_pre,
        "rms_post": rms_post,
        "snr_db": float(20 * np.log10((rms_post + _EPS) / (rms_pre + _EPS))),
        "peak": peak,
        "clipping": float(np.mean(np.abs(finite) >= 0.999 * peak)) if peak and peak > 0 else 0.0,
        "cobertura": float(np.isfinite(trace).mean()),
    }
    out.update(band_energy(np.nan_to_num(trace), fs))
    if ref is not None:
        m = np.isfinite(trace) & np.isfinite(ref)
        if int(m.sum()) > 32:
            a = trace[m] - trace[m].mean()
            b = ref[m] - ref[m].mean()
            den = np.sqrt(np.dot(a, a) * np.dot(b, b)) + _EPS
            out["corr_ref"] = float(np.dot(a, b) / den)
        else:
            out["corr_ref"] = np.nan
    return out


def robust_reference(traces: np.ndarray) -> np.ndarray:
    """Referencia del offset: mediana punto a punto tras normalizar por RMS.
    Robusta a golpes malos y no privilegia al mas fuerte."""
    with np.errstate(invalid="ignore"):
        rms = np.sqrt(np.nanmean(traces ** 2, axis=1, keepdims=True))
    return np.nanmedian(traces / np.maximum(rms, _EPS), axis=0)


def mad(x: np.ndarray) -> float:
    x = np.asarray(x)
    x = x[np.isfinite(x)]
    if x.size == 0:
        return float("nan")
    return float(np.median(np.abs(x - np.median(x))) * 1.4826)


def reject_outliers(qc_rows: list[dict], *, min_corr=0.10, max_mad=3.5,
                    max_clip=0.02, min_cov=0.98):
    """Acepta/rechaza por golpe. Devuelve (mascara_aceptados, motivos).

    Deliberadamente NO hay umbral de SNR absoluto. A 42-50 m el SNR de banda
    ancha es ~0 dB pero la correlacion con la referencia del offset sigue en
    0,5-0,6: hay senal repetible enterrada en ruido, que es justo el caso en
    que apilar sirve (mejora ~sqrt(N)). Un umbral absoluto de SNR eliminaba
    los cinco offsets mas lejanos y con ellos la apertura del tendido.

    El SNR se mide y se reporta, y lo aprovechan los apilados ponderados; no
    se usa como reja. Lo que si se rechaza:
      - cobertura incompleta de la ventana util,
      - saturacion,
      - correlacion casi nula o negativa con la referencia (golpe que no mide
        lo mismo que el resto),
      - outliers robustos por MAD DENTRO del offset (relativo, no absoluto).
    """
    n = len(qc_rows)
    reasons = [""] * n
    keep = np.ones(n, bool)
    corr = np.array([r.get("corr_ref", np.nan) for r in qc_rows])
    snr = np.array([r["snr_db"] for r in qc_rows])
    clip = np.array([r["clipping"] for r in qc_rows])
    cov = np.array([r.get("cobertura_util", r["cobertura"]) for r in qc_rows])
    for i in range(n):
        why = []
        if not np.isfinite(corr[i]) or corr[i] < min_corr:
            why.append("corr=%.2f" % corr[i])
        if clip[i] > max_clip:
            why.append("clip=%.3f" % clip[i])
        if cov[i] < min_cov:
            why.append("cobertura=%.2f" % cov[i])
        if why:
            keep[i] = False
            reasons[i] = "; ".join(why)
    # outliers RELATIVOS dentro del offset, sobre SNR y sobre correlacion
    for name, arr in (("SNR", snr), ("corr", corr)):
        s = mad(arr[keep]) if keep.any() else float("nan")
        if not (np.isfinite(s) and s > 0):
            continue
        med = float(np.median(arr[keep]))
        for i in range(n):
            if keep[i] and np.isfinite(arr[i]) and (med - arr[i]) > max_mad * s:
                keep[i] = False
                reasons[i] = "%s fuera de %.1f MAD (z=%.1f)" % (name, max_mad, (arr[i] - med) / s)
    return keep, reasons


def polarity_signs(traces: np.ndarray, ref: np.ndarray) -> np.ndarray:
    """Signo de cada golpe respecto de la referencia del offset. Se aplica solo
    DENTRO de un offset: entre offsets la polaridad se trata aparte."""
    signs = np.ones(traces.shape[0])
    for i in range(traces.shape[0]):
        m = np.isfinite(traces[i]) & np.isfinite(ref)
        if int(m.sum()) > 32:
            v = float(np.dot(traces[i][m], ref[m]))
            signs[i] = -1.0 if v < 0 else 1.0
    return signs


# ------------------------------------------------------- alineacion fina
def _parabolic_peak(y: np.ndarray, i: int) -> float:
    """Refina el pico de correlacion a sub-muestra por parabola de 3 puntos."""
    if i <= 0 or i >= y.size - 1:
        return float(i)
    a, b, c = float(y[i - 1]), float(y[i]), float(y[i + 1])
    den = a - 2 * b + c
    return float(i) if abs(den) < 1e-20 else float(i) - 0.5 * (c - a) / den


def shift_traces(traces: np.ndarray, shift_s: np.ndarray, fs: float) -> np.ndarray:
    """Desplaza cada traza `shift_s[i]` segundos con interpolacion lineal."""
    n_sh, n_t = traces.shape
    idx = np.arange(n_t, dtype=np.float64)
    out = np.full_like(traces, np.nan)
    for i in range(n_sh):
        pos = idx + shift_s[i] * fs
        i0 = np.floor(pos).astype(int)
        fr = pos - i0
        ok = (i0 >= 0) & (i0 + 1 < n_t)
        a = np.clip(i0, 0, n_t - 2)
        out[i, ok] = (traces[i, a[ok]] * (1 - fr[ok]) + traces[i, a[ok] + 1] * fr[ok])
    return out


def fine_align_same_offset(traces: np.ndarray, fs: float, tgrid: np.ndarray,
                           *, max_shift_s=0.02, win=(-0.02, 0.35), iters=2):
    """Alineacion sub-muestra ENTRE REPETICIONES DEL MISMO OFFSET.

    Solo corrige jitter de trigger. El desplazamiento se acota a `max_shift_s`
    precisamente para que no pueda "arreglar" un retardo fisico: a 60 m/s,
    20 ms equivalen a 1,2 m, muy por debajo del paso de 2 m entre offsets.

    Devuelve (traces_alineadas, shift_s por golpe).
    """
    n_sh = traces.shape[0]
    shifts = np.zeros(n_sh)
    w = (tgrid >= win[0]) & (tgrid <= win[1])
    max_lag = max(1, int(round(max_shift_s * fs)))
    cur = traces.copy()
    for _ in range(int(iters)):
        ref = robust_reference(cur)
        rw = np.nan_to_num(ref[w])
        rw = rw - rw.mean()
        if not np.any(rw):
            break
        for i in range(n_sh):
            x = np.nan_to_num(cur[i][w])
            x = x - x.mean()
            if not np.any(x):
                continue
            cc = np.correlate(x, rw, mode="full")
            lags = np.arange(-(rw.size - 1), x.size)
            sel = np.abs(lags) <= max_lag
            cc_s, lag_s = cc[sel], lags[sel]
            if cc_s.size < 3:
                continue
            k = int(np.argmax(cc_s))
            lag = _parabolic_peak(cc_s, k) - k + float(lag_s[k])
            shifts[i] += lag / fs
        shifts = np.clip(shifts, -max_shift_s, max_shift_s)
        cur = shift_traces(traces, -shifts, fs)
    return cur, shifts
