#!/usr/bin/env python3
"""Cuantifica ruido de red en los registros de campo de los geofonos.

El script analiza siempre ``raw_f32le.bin`` (no la senal filtrada), elige una
ventana tranquila de cada captura y ajusta simultaneamente seno/coseno en la
fundamental de red y sus armonicos. Genera CSV, JSON, un grafico y un informe
Markdown con una recomendacion sobre si vale la pena prototipar una entrada
diferencial.

La mejora calculada es un *limite superior*: una grabacion single-ended permite
medir cuanto ruido armonico existe, pero no separar cuanto es modo comun. Para
medir la mejora diferencial real hace falta una prueba A/B simultanea o medir
ambos conductores respecto de la masa del ADC.

Uso habitual, desde la raiz del repositorio::

    python "src/calculos_modelados/python/Calculos rapidos/analisis_ruido_linea.py"

Por defecto descubre los datasets de campo dentro de ``data/raw``. Tambien se
pueden indicar uno o varios explicitamente::

    python "src/calculos_modelados/python/Calculos rapidos/analisis_ruido_linea.py" \
        data/raw/Canchita data/raw/Canchita_2 --f0 50 --armonicos 8
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.optimize import minimize_scalar
from scipy.signal import detrend, welch


SCRIPT_DIR = Path(__file__).resolve().parent


def _find_repo_root() -> Path:
    for parent in Path(__file__).resolve().parents:
        if (parent / "src" / "interfaces" / "python" / "geophone_scope").is_dir():
            return parent
    raise RuntimeError("No se encontro la raiz del repositorio Tesis")


REPO_ROOT = _find_repo_root()
SHARED_SCRIPTS = REPO_ROOT / "scripts" / "shared"
if str(SHARED_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SHARED_SCRIPTS))
from rutas import dir_salida  # noqa: E402

INTERFACES_PYTHON = REPO_ROOT / "src" / "interfaces" / "python"
if str(INTERFACES_PYTHON) not in sys.path:
    sys.path.insert(0, str(INTERFACES_PYTHON))

from geophone_scope.field_review_data import (  # noqa: E402
    FieldShot,
    detect_hammer_trigger,
    discover_dataset,
    load_signal,
)


EPS = np.finfo(np.float64).tiny


@dataclass(frozen=True)
class HarmonicResult:
    order: int
    frequency_hz: float
    peak_v: float
    rms_v: float
    prominence_db: float


@dataclass(frozen=True)
class CaptureResult:
    dataset: str
    shot_id: str
    folder: str
    capture: str
    geophone: str
    distance_m: float
    fs_hz: float
    samples: int
    quiet_start_s: float
    quiet_end_s: float
    quiet_position: str
    line_f0_hz: float
    ac_rms_v: float
    harmonic_rms_v: float
    residual_rms_v: float
    harmonic_fraction_pct: float
    line_to_residual_db: float
    max_removable_noise_db: float
    max_prominence_db: float
    harmonics: tuple[HarmonicResult, ...]


@dataclass(frozen=True)
class DatasetSummary:
    dataset: str
    captures: int
    median_f0_hz: float
    median_harmonic_fraction_pct: float
    p90_harmonic_fraction_pct: float
    median_max_removable_noise_db: float
    p90_max_removable_noise_db: float
    captures_with_visible_line_pct: float
    recommendation: str


def _finite_vector(values: np.ndarray) -> np.ndarray:
    x = np.asarray(values, dtype=np.float64).reshape(-1)
    if not x.size:
        return x
    finite = np.isfinite(x)
    if finite.all():
        return x
    if not finite.any():
        return np.array([], dtype=np.float64)
    indices = np.arange(x.size)
    x[~finite] = np.interp(indices[~finite], indices[finite], x[finite])
    return x


def _robust_scale(values: np.ndarray) -> float:
    med = float(np.median(values))
    return 1.4826 * float(np.median(np.abs(values - med)))


def select_quiet_window(
    geophone: np.ndarray,
    hammer: np.ndarray,
    fs: float,
    seconds: float,
) -> tuple[np.ndarray, int, str]:
    """Elige la ventana con menor actividad, evitando el golpe y su cola.

    Se puntua con MAD de la senal detrendida y de su primera diferencia. Esto
    evita que una deriva lenta determine la eleccion y es menos sensible a un
    pico aislado que el RMS convencional.
    """
    x = _finite_vector(geophone)
    if x.size < 16 or not (fs > 0):
        return x, 0, "captura_completa"

    window_n = min(x.size, max(16, int(round(seconds * fs))))
    if x.size <= window_n:
        return x, 0, "captura_completa"

    trigger = detect_hammer_trigger(_finite_vector(hammer), fs) if hammer.size else -1
    guard_before = int(round(0.03 * fs))
    guard_after = int(round(0.55 * fs))
    event_lo = max(0, trigger - guard_before)
    event_hi = min(x.size, trigger + guard_after)

    step = max(1, window_n // 8)
    starts = list(range(0, x.size - window_n + 1, step))
    if starts[-1] != x.size - window_n:
        starts.append(x.size - window_n)

    candidates: list[tuple[float, int]] = []
    fallback: list[tuple[float, int]] = []
    for start in starts:
        stop = start + window_n
        segment = detrend(x[start:stop], type="linear")
        score = _robust_scale(segment) + 0.35 * _robust_scale(np.diff(segment))
        fallback.append((score, start))
        overlaps_event = trigger >= 0 and start < event_hi and stop > event_lo
        if not overlaps_event:
            candidates.append((score, start))

    _, start = min(candidates or fallback, key=lambda item: item[0])
    stop = start + window_n
    if trigger >= 0 and stop <= event_lo:
        position = "pre_golpe"
    elif trigger >= 0 and start >= event_hi:
        position = "post_golpe"
    else:
        position = "menor_actividad"
    return x[start:stop], start, position


def _projection_score(
    x: np.ndarray,
    fs: float,
    base_frequency: float,
    harmonic_orders: Sequence[int],
) -> float:
    t = np.arange(x.size, dtype=np.float64) / fs
    score = 0.0
    for order in harmonic_orders:
        frequency = order * base_frequency
        if frequency >= fs / 2.0:
            break
        angle = 2.0 * np.pi * frequency * t
        yc = float(x @ np.cos(angle))
        ys = float(x @ np.sin(angle))
        score += yc * yc + ys * ys
    return score


def estimate_line_frequency(
    x: np.ndarray,
    fs: float,
    nominal_f0: float | None,
    harmonics: int,
    search_hz: float,
) -> float:
    """Estima una sola fundamental que explica todos los armonicos."""
    nyquist = fs / 2.0
    possible_nominals = (50.0, 60.0) if nominal_f0 is None else (nominal_f0,)
    best_f = float(possible_nominals[0])
    best_score = -math.inf
    y = detrend(_finite_vector(x), type="linear")

    # La energia proyectada es oscilatoria (lobulos sinc): una busqueda dorada
    # directa sobre todo f0+-search_hz puede converger a un lobulo secundario.
    # La FFT con zero-padding localiza primero el maximo global; la optimizacion
    # temporal solo refina ese entorno pequeno.
    nfft = 1 << max(8, int(math.ceil(math.log2(max(16, y.size * 8)))))
    taper = np.hanning(y.size)
    fft_power = np.square(np.abs(np.fft.rfft(y * taper, n=nfft)))
    fft_frequencies = np.fft.rfftfreq(nfft, d=1.0 / fs)
    fft_resolution = fs / nfft

    for nominal in possible_nominals:
        orders = tuple(k for k in range(1, harmonics + 1) if k * nominal < nyquist)
        if not orders:
            continue
        lo = max(0.1, float(nominal) - search_hz)
        hi = min(nyquist / max(orders) - 1e-9, float(nominal) + search_hz)
        if hi <= lo:
            candidate = float(nominal)
            score = _projection_score(y, fs, candidate, orders)
        else:
            grid_step = max(0.005, fft_resolution / max(orders))
            candidates = np.arange(lo, hi + 0.5 * grid_step, grid_step)
            spectral_score = np.zeros(candidates.size, dtype=np.float64)
            for order in orders:
                spectral_score += np.interp(
                    order * candidates, fft_frequencies, fft_power
                )
            coarse = float(candidates[int(np.argmax(spectral_score))])
            refine_half_width = max(0.03, 2.0 * fft_resolution)
            refine_lo = max(lo, coarse - refine_half_width)
            refine_hi = min(hi, coarse + refine_half_width)
            optimum = minimize_scalar(
                lambda f: -_projection_score(y, fs, float(f), orders),
                bounds=(refine_lo, refine_hi),
                method="bounded",
                options={"xatol": 0.002, "maxiter": 32},
            )
            candidate = float(optimum.x)
            score = -float(optimum.fun)
        if score > best_score:
            best_f, best_score = candidate, score
    return best_f


def _spectral_prominence_db(
    frequencies: np.ndarray,
    psd: np.ndarray,
    target_hz: float,
) -> float:
    """Pico local respecto de la mediana de dos bandas laterales."""
    resolution = float(np.median(np.diff(frequencies)))
    peak_half_width = max(0.35, 2.0 * resolution)
    shoulder_inner = max(1.25, 4.0 * resolution)
    shoulder_outer = max(5.0, 12.0 * resolution)
    peak = np.abs(frequencies - target_hz) <= peak_half_width
    shoulders = (
        (np.abs(frequencies - target_hz) >= shoulder_inner)
        & (np.abs(frequencies - target_hz) <= shoulder_outer)
    )
    if not peak.any() or not shoulders.any():
        return float("nan")
    peak_value = float(np.max(psd[peak]))
    floor_value = float(np.median(psd[shoulders]))
    return 10.0 * math.log10(max(peak_value, EPS) / max(floor_value, EPS))


def _sinusoid_component(
    x: np.ndarray,
    t: np.ndarray,
    frequency_hz: float,
) -> tuple[float, np.ndarray]:
    """Potencia del ajuste seno/coseno y sus dos coeficientes."""
    angle = 2.0 * np.pi * frequency_hz * t
    design = np.column_stack((np.cos(angle), np.sin(angle)))
    coefficients, *_ = np.linalg.lstsq(design, x, rcond=None)
    component = design @ coefficients
    return float(np.mean(np.square(component))), coefficients


def _local_fit_floor(x: np.ndarray, t: np.ndarray, target_hz: float) -> float:
    """Sesgo local de ajustar dos parametros a ruido sinusoide inexistente.

    Incluso ruido blanco entrega una amplitud positiva al ajustar seno/coseno.
    La mediana de ajustes en bandas laterales estima ese piso, incluyendo el
    color real del ruido de la captura. Se dejan al menos dos anchos de bin
    respecto del objetivo para no medir el lobulo principal del posible tono.
    """
    duration = max(float(t[-1] - t[0]), EPS)
    bin_hz = 1.0 / duration
    offsets = np.asarray((-6, -5, -4, -3, -2, 2, 3, 4, 5, 6), dtype=float)
    frequencies = target_hz + offsets * bin_hz
    nyquist = 0.5 / float(t[1] - t[0])
    valid = (frequencies > 0.0) & (frequencies < nyquist)
    powers = [
        _sinusoid_component(x, t, float(frequency))[0]
        for frequency in frequencies[valid]
    ]
    return float(np.median(powers)) if powers else 0.0


def analyze_signal(
    signal: np.ndarray,
    fs: float,
    nominal_f0: float | None,
    harmonics: int,
    search_hz: float,
) -> tuple[float, float, float, float, tuple[HarmonicResult, ...]]:
    """Devuelve f0, RMS armonico, RMS residual, RMS AC y detalle por armonico."""
    x = detrend(_finite_vector(signal), type="linear")
    if x.size < 16 or not (fs > 0):
        raise ValueError("senal vacia, demasiado corta o fs invalida")

    line_f0 = estimate_line_frequency(x, fs, nominal_f0, harmonics, search_hz)
    t = np.arange(x.size, dtype=np.float64) / fs
    columns: list[np.ndarray] = []
    orders: list[int] = []
    for order in range(1, harmonics + 1):
        frequency = order * line_f0
        if frequency >= fs / 2.0:
            break
        angle = 2.0 * np.pi * frequency * t
        columns.extend((np.cos(angle), np.sin(angle)))
        orders.append(order)
    if not columns:
        raise ValueError("ningun armonico queda por debajo de Nyquist")

    # El ajuste conjunto sirve para conservar una estimacion consistente de
    # amplitud/fase, pero su potencia cruda esta sesgada: aun con ruido blanco,
    # 2*H parametros explican en promedio 2*H/N de la potencia. Estimamos y
    # restamos ese sesgo armonico por armonico mediante ajustes laterales.
    design = np.column_stack(columns)
    coefficients, *_ = np.linalg.lstsq(design, x, rcond=None)
    ac_power = float(np.mean(np.square(x)))
    signed_excess_powers: list[float] = []
    component_excess_powers: list[float] = []
    for index, order in enumerate(orders):
        pair = coefficients[2 * index : 2 * index + 2]
        component = design[:, 2 * index : 2 * index + 2] @ pair
        fitted_power = float(np.mean(np.square(component)))
        floor_power = _local_fit_floor(x, t, order * line_f0)
        signed_excess_powers.append(fitted_power - floor_power)
        component_excess_powers.append(max(0.0, fitted_power - floor_power))
    harmonic_power = min(ac_power, max(0.0, float(sum(signed_excess_powers))))
    residual_power = max(0.0, ac_power - harmonic_power)
    harmonic_rms = math.sqrt(harmonic_power)
    residual_rms = math.sqrt(residual_power)
    ac_rms = math.sqrt(ac_power)

    nperseg = min(x.size, max(256, int(round(fs))))
    frequencies, psd = welch(
        x,
        fs=fs,
        window="hann",
        nperseg=nperseg,
        noverlap=nperseg // 2,
        detrend="linear",
        scaling="density",
    )
    details: list[HarmonicResult] = []
    for index, order in enumerate(orders):
        rms = math.sqrt(component_excess_powers[index])
        details.append(
            HarmonicResult(
                order=order,
                frequency_hz=order * line_f0,
                peak_v=math.sqrt(2.0) * rms,
                rms_v=rms,
                prominence_db=_spectral_prominence_db(
                    frequencies, psd, order * line_f0
                ),
            )
        )
    return line_f0, harmonic_rms, residual_rms, ac_rms, tuple(details)


def analyze_shot(
    dataset_name: str,
    shot: FieldShot,
    nominal_f0: float | None,
    harmonics: int,
    search_hz: float,
    quiet_seconds: float,
) -> CaptureResult:
    geophone = load_signal(shot.geo, prefer_filtered=False, apply_invert=False)
    hammer = load_signal(shot.hammer, prefer_filtered=False, apply_invert=False)
    fs = float(shot.fs or shot.geo.fs or shot.hammer.fs)
    quiet, start, position = select_quiet_window(geophone, hammer, fs, quiet_seconds)
    f0, line_rms, residual_rms, ac_rms, details = analyze_signal(
        quiet, fs, nominal_f0, harmonics, search_hz
    )
    line_power = line_rms**2
    residual_power = residual_rms**2
    fraction = line_power / max(line_power + residual_power, EPS)
    line_to_residual = 10.0 * math.log10(
        max(line_power / max(residual_power, EPS), 1e-30)
    )
    removable = 10.0 * math.log10(
        max(line_power + residual_power, EPS) / max(residual_power, EPS)
    )
    prominences = [item.prominence_db for item in details if np.isfinite(item.prominence_db)]
    return CaptureResult(
        dataset=dataset_name,
        shot_id=shot.shot_id,
        folder=shot.folder_name,
        capture=shot.capture_name,
        geophone=shot.geo.pcb_id or shot.geo.label,
        distance_m=float(shot.distance_m),
        fs_hz=fs,
        samples=int(quiet.size),
        quiet_start_s=float(start / fs),
        quiet_end_s=float((start + quiet.size) / fs),
        quiet_position=position,
        line_f0_hz=f0,
        ac_rms_v=ac_rms,
        harmonic_rms_v=line_rms,
        residual_rms_v=residual_rms,
        harmonic_fraction_pct=100.0 * fraction,
        line_to_residual_db=line_to_residual,
        max_removable_noise_db=removable,
        max_prominence_db=max(prominences) if prominences else float("nan"),
        harmonics=details,
    )


def visible_line(result: CaptureResult) -> bool:
    """Criterio conservador: potencia >= 1 % y al menos un pico 10 dB visible."""
    return result.harmonic_fraction_pct >= 1.0 and result.max_prominence_db >= 10.0


def recommendation_for(results: Sequence[CaptureResult]) -> str:
    """Prioridad experimental, no promesa de mejora de un circuito diferencial."""
    if not results:
        return "sin_datos"
    removable = np.asarray([r.max_removable_noise_db for r in results])
    prevalence = np.mean([visible_line(r) for r in results])
    median_gain = float(np.median(removable))
    p90_gain = float(np.percentile(removable, 90))
    if (prevalence >= 0.50 and median_gain >= 0.5) or (
        prevalence >= 0.25 and p90_gain >= 3.0
    ):
        return "alta_prioridad_para_prueba_AB"
    if prevalence >= 0.10 or p90_gain >= 1.0:
        return "conviene_prototipar_y_medir"
    return "baja_prioridad_por_ruido_de_linea"


def summarize(dataset: str, results: Sequence[CaptureResult]) -> DatasetSummary:
    fractions = np.asarray([r.harmonic_fraction_pct for r in results], dtype=float)
    gains = np.asarray([r.max_removable_noise_db for r in results], dtype=float)
    f0 = np.asarray([r.line_f0_hz for r in results], dtype=float)
    return DatasetSummary(
        dataset=dataset,
        captures=len(results),
        median_f0_hz=float(np.median(f0)),
        median_harmonic_fraction_pct=float(np.median(fractions)),
        p90_harmonic_fraction_pct=float(np.percentile(fractions, 90)),
        median_max_removable_noise_db=float(np.median(gains)),
        p90_max_removable_noise_db=float(np.percentile(gains, 90)),
        captures_with_visible_line_pct=100.0 * float(np.mean([visible_line(r) for r in results])),
        recommendation=recommendation_for(results),
    )


def _discover_default_roots() -> list[Path]:
    raw_root = REPO_ROOT / "data" / "raw"
    if not raw_root.is_dir():
        return []
    roots = []
    for candidate in sorted((p for p in raw_root.iterdir() if p.is_dir()), key=lambda p: p.name):
        has_capture_tree = (candidate / "captures").is_dir()
        has_direct_metadata = (candidate / "metadata.json").is_file()
        has_child_capture_tree = any((child / "captures").is_dir() for child in candidate.iterdir() if child.is_dir())
        if has_capture_tree or has_direct_metadata or has_child_capture_tree:
            roots.append(candidate)
    return roots


def _write_capture_csv(path: Path, results: Sequence[CaptureResult]) -> None:
    fields = [name for name in CaptureResult.__dataclass_fields__ if name != "harmonics"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for result in results:
            writer.writerow({name: getattr(result, name) for name in fields})


def _write_harmonic_csv(path: Path, results: Sequence[CaptureResult]) -> None:
    fields = [
        "dataset",
        "shot_id",
        "folder",
        "capture",
        "geophone",
        "order",
        "frequency_hz",
        "peak_v",
        "rms_v",
        "prominence_db",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for result in results:
            base = {name: getattr(result, name) for name in fields[:5]}
            for harmonic in result.harmonics:
                writer.writerow(base | asdict(harmonic))


def _write_plot(path: Path, results: Sequence[CaptureResult]) -> None:
    datasets = sorted({r.dataset for r in results})
    colors = plt.cm.tab10(np.linspace(0.0, 1.0, max(1, len(datasets))))
    figure, axes = plt.subplots(1, 3, figsize=(15, 4.8), constrained_layout=True)

    fraction_groups = [
        [r.harmonic_fraction_pct for r in results if r.dataset == dataset]
        for dataset in datasets
    ]
    axes[0].boxplot(fraction_groups, tick_labels=datasets, showfliers=False)
    axes[0].set_ylabel("Potencia armonica / potencia AC [%]")
    axes[0].set_title("Contaminacion por captura")
    axes[0].tick_params(axis="x", rotation=25)
    axes[0].grid(axis="y", alpha=0.25)

    for dataset, color in zip(datasets, colors):
        group = [r for r in results if r.dataset == dataset]
        axes[1].scatter(
            [r.residual_rms_v * 1e3 for r in group],
            [r.harmonic_rms_v * 1e3 for r in group],
            s=11,
            alpha=0.45,
            label=dataset,
            color=color,
        )
    positive = [
        value
        for r in results
        for value in (r.residual_rms_v * 1e3, r.harmonic_rms_v * 1e3)
        if value > 0
    ]
    if positive:
        lo, hi = min(positive), max(positive)
        axes[1].plot([lo, hi], [lo, hi], "k--", linewidth=1, label="igual potencia")
        axes[1].set_xscale("log")
        axes[1].set_yscale("log")
    axes[1].set_xlabel("Ruido residual RMS [mV]")
    axes[1].set_ylabel("Armonicos RMS [mV]")
    axes[1].set_title("Ruido de linea vs. resto")
    axes[1].grid(alpha=0.25, which="both")
    axes[1].legend(fontsize=8)

    orders = sorted({h.order for r in results for h in r.harmonics})
    medians = []
    p90s = []
    for order in orders:
        amplitudes = [
            h.rms_v * 1e3
            for r in results
            for h in r.harmonics
            if h.order == order
        ]
        medians.append(float(np.median(amplitudes)))
        p90s.append(float(np.percentile(amplitudes, 90)))
    axes[2].plot(orders, medians, "o-", label="mediana")
    axes[2].plot(orders, p90s, "s--", label="percentil 90")
    axes[2].set_xlabel("Orden armonico")
    axes[2].set_ylabel("Amplitud RMS [mV]")
    axes[2].set_title("Contenido por armonico")
    axes[2].grid(alpha=0.25)
    axes[2].legend()

    figure.suptitle("Ruido armonico de red en registros crudos")
    figure.savefig(path, dpi=170)
    plt.close(figure)


def _fmt(value: float, digits: int = 2) -> str:
    return f"{value:.{digits}f}"


def _write_report(
    path: Path,
    roots: Sequence[Path],
    results: Sequence[CaptureResult],
    summaries: Sequence[DatasetSummary],
    combined: DatasetSummary,
    nominal_f0: float | None,
    harmonics: int,
    quiet_seconds: float,
    failures: Sequence[str],
    duplicates_skipped: int,
) -> None:
    nominal_text = "deteccion 50/60 Hz" if nominal_f0 is None else f"{nominal_f0:g} Hz"
    rows = "\n".join(
        "| {dataset} | {captures} | {fraction} | {p90_fraction} | {visible} | {gain} | {p90_gain} | {recommendation} |".format(
            dataset=item.dataset,
            captures=item.captures,
            fraction=_fmt(item.median_harmonic_fraction_pct),
            p90_fraction=_fmt(item.p90_harmonic_fraction_pct),
            visible=_fmt(item.captures_with_visible_line_pct),
            gain=_fmt(item.median_max_removable_noise_db),
            p90_gain=_fmt(item.p90_max_removable_noise_db),
            recommendation=item.recommendation.replace("_", " "),
        )
        for item in summaries
    )
    root_lines = "\n".join(f"- `{root}`" for root in roots)
    visible_results = sorted(
        (result for result in results if visible_line(result)),
        key=lambda result: result.harmonic_fraction_pct,
        reverse=True,
    )
    visible_rows = "\n".join(
        f"| {item.dataset}/{item.folder}/{item.capture} | {item.geophone} | "
        f"{_fmt(item.harmonic_fraction_pct)} | {_fmt(item.max_prominence_db)} |"
        for item in visible_results[:20]
    )
    visible_section = ""
    if visible_rows:
        visible_section = f"""
## Capturas con linea visible

| Captura | Geofono | Potencia armonica [%] | Pico maximo [dB] |
|---|---|---:|---:|
{visible_rows}
"""
    failure_section = ""
    if failures:
        failure_section = (
            "\n## Capturas omitidas\n\n"
            f"Se omitieron {len(failures)} capturas por datos invalidos. Detalle:\n\n"
            + "\n".join(f"- {failure}" for failure in failures[:50])
            + ("\n- ..." if len(failures) > 50 else "")
            + "\n"
        )
    report = f"""# Analisis de ruido armonico de linea

Generado: {datetime.now(timezone.utc).replace(microsecond=0).isoformat()}

## Resultado global

- Capturas analizadas: **{combined.captures}**.
- Copias exactas omitidas entre datasets: **{duplicates_skipped}**.
- Fundamental configurada: **{nominal_text}**; armonicos: **1 a {harmonics}**.
- Potencia armonica mediana: **{_fmt(combined.median_harmonic_fraction_pct)} %** de la potencia AC de la ventana tranquila; percentil 90: **{_fmt(combined.p90_harmonic_fraction_pct)} %**.
- Capturas con linea claramente visible: **{len(visible_results)} de {combined.captures} ({_fmt(combined.captures_with_visible_line_pct)} %)**.
- Mejora maxima si se eliminara el 100 % del ruido armonico: mediana **{_fmt(combined.median_max_removable_noise_db)} dB**, percentil 90 **{_fmt(combined.p90_max_removable_noise_db)} dB**.
- Recomendacion: **{combined.recommendation.replace('_', ' ')}**.

La mejora anterior no es una prediccion del circuito diferencial: es el techo
que tendria cualquier tecnica que eliminase perfectamente esos tonos. Una
entrada diferencial solo rechaza la parte que entra como modo comun, y su
resultado depende del balance de impedancias, cableado/par trenzado, CMRR real,
puesta a tierra y rango de modo comun.

## Por dataset

| Dataset | N | Armonica mediana [%] | P90 [%] | Linea visible [%] | Techo mediano [dB] | Techo P90 [dB] | Recomendacion |
|---|---:|---:|---:|---:|---:|---:|---|
{rows}
{visible_section}

## Metodo

Para cada geofono se leyo el registro crudo, se detecto el golpe con el canal
hammer y se eligio una ventana de hasta {quiet_seconds:g} s con baja actividad,
evitando el golpe y 550 ms posteriores. Se quito tendencia lineal y se ajusto
por minimos cuadrados una fundamental comun con sus armonicos. A cada potencia
ajustada se le resto el piso obtenido con ajustes identicos en diez frecuencias
laterales; esta correccion evita contar como tono los grados de libertad que el
modelo siempre puede ajustar sobre ruido aleatorio. Un tono se considero visible
si la familia armonica representa al menos 1 % de la potencia corregida y algun
pico supera 10 dB respecto de sus bandas laterales.

## Como cerrar la decision diferencial

Hacer una prueba A/B con la misma fuente y cable: un canal single-ended y otro
diferencial grabados simultaneamente, sin notch digital. Ademas, medir cada
conductor respecto de masa permite calcular ruido de modo comun y diferencial.
Conviene pasar a diferencial si el A/B reduce de manera repetible los armonicos
sin subir el piso residual ni saturar por tension de modo comun.

## Entradas

{root_lines}
{failure_section}
"""
    path.write_text(report, encoding="utf-8")


def _json_safe_result(result: CaptureResult) -> dict[str, object]:
    payload = asdict(result)
    for harmonic in payload["harmonics"]:
        if not math.isfinite(harmonic["prominence_db"]):
            harmonic["prominence_db"] = None
    if not math.isfinite(payload["max_prominence_db"]):
        payload["max_prominence_db"] = None
    return payload


def run_analysis(args: argparse.Namespace) -> int:
    explicit_roots = bool(args.roots)
    roots = [Path(root).expanduser().resolve() for root in args.roots]
    if not roots:
        roots = _discover_default_roots()
    if not roots:
        raise FileNotFoundError("No se encontraron datasets de campo en data/raw")

    output = Path(args.salida).expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    nominal_f0 = None if args.f0 == "auto" else float(args.f0)
    all_results: list[CaptureResult] = []
    failures: list[str] = []
    datasets = []

    for root in roots:
        print(f"Descubriendo {root} ...", flush=True)
        dataset = discover_dataset(root, include_duplicates=args.incluir_duplicados)
        datasets.append((root, dataset))

    # Si el usuario no fijo un orden, se conserva primero el dataset mas
    # completo. En los datos actuales, Canchita es la union de Canchiga y
    # Canchita_2; asi el nombre del conjunto completo queda en los resultados.
    if not explicit_roots:
        datasets.sort(key=lambda item: (-len(item[1].shots), item[0].name))

    seen_shots: set[tuple[str, str, str, int | None]] = set()
    duplicates_skipped = 0
    for root, dataset in datasets:
        unique_shots: list[FieldShot] = []
        for shot in dataset.shots:
            key = (
                shot.folder_hash,
                shot.capture_name,
                shot.geo.pcb_id,
                shot.geo.node_index,
            )
            if not args.incluir_duplicados and key in seen_shots:
                duplicates_skipped += 1
                continue
            seen_shots.add(key)
            unique_shots.append(shot)
        shots = unique_shots[: args.max_capturas or None]
        print(f"  {root.name}: {len(shots)} capturas unicas", flush=True)
        for index, shot in enumerate(shots, start=1):
            try:
                all_results.append(
                    analyze_shot(
                        root.name,
                        shot,
                        nominal_f0,
                        args.armonicos,
                        args.busqueda_hz,
                        args.ventana_s,
                    )
                )
            except Exception as exc:
                failures.append(f"{root.name}/{shot.folder_name}/{shot.capture_name}: {exc}")
            if index % 100 == 0 or index == len(shots):
                print(f"  analizadas {index}/{len(shots)}", flush=True)

    if not all_results:
        raise RuntimeError("No se pudo analizar ninguna captura")

    names = sorted({result.dataset for result in all_results})
    summaries = [
        summarize(name, [result for result in all_results if result.dataset == name])
        for name in names
    ]
    combined = summarize("TOTAL", all_results)

    _write_capture_csv(output / "capturas.csv", all_results)
    _write_harmonic_csv(output / "armonicos.csv", all_results)
    _write_plot(output / "resumen_ruido_linea.png", all_results)
    _write_report(
        output / "informe.md",
        roots,
        all_results,
        summaries,
        combined,
        nominal_f0,
        args.armonicos,
        args.ventana_s,
        failures,
        duplicates_skipped,
    )
    payload = {
        "schema": "analisis_ruido_linea_v1",
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "parameters": {
            "roots": [str(root) for root in roots],
            "f0_hz": nominal_f0,
            "harmonics": args.armonicos,
            "search_hz": args.busqueda_hz,
            "quiet_window_s": args.ventana_s,
            "include_duplicates": args.incluir_duplicados,
            "cross_dataset_duplicates_skipped": duplicates_skipped,
        },
        "summary": asdict(combined),
        "datasets": [asdict(item) for item in summaries],
        "failures": failures,
        "captures": [_json_safe_result(result) for result in all_results],
    }
    (output / "resultados.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"\nResultado: {combined.recommendation.replace('_', ' ')}")
    print(f"Capturas: {combined.captures}")
    print(f"Potencia armonica mediana: {combined.median_harmonic_fraction_pct:.2f} %")
    print(f"Techo de mejora P90: {combined.p90_max_removable_noise_db:.2f} dB")
    print(f"Informe: {output / 'informe.md'}")
    return 0


def synthetic_check() -> int:
    """Chequeo rapido de recuperacion de frecuencia, amplitud y residual."""
    rng = np.random.default_rng(20260827)
    fs = 1000.0
    seconds = 2.0
    t = np.arange(int(fs * seconds)) / fs
    expected_f0 = 50.35
    line = 0.012 * np.sin(2 * np.pi * expected_f0 * t + 0.2)
    line += 0.004 * np.sin(2 * np.pi * 2 * expected_f0 * t - 0.7)
    noise = rng.normal(0.0, 0.002, t.size)
    f0, line_rms, residual_rms, _, details = analyze_signal(
        line + noise, fs, 50.0, 4, 2.0
    )
    _, false_line_rms, _, white_ac_rms, _ = analyze_signal(
        noise, fs, 50.0, 4, 0.0
    )
    false_fraction = false_line_rms**2 / white_ac_rms**2
    expected_line_rms = math.sqrt((0.012**2 + 0.004**2) / 2.0)
    checks = {
        "frecuencia": abs(f0 - expected_f0) < 0.03,
        "rms_armonico": abs(line_rms - expected_line_rms) / expected_line_rms < 0.05,
        "rms_residual": abs(residual_rms - 0.002) / 0.002 < 0.10,
        "cantidad_armonicos": len(details) == 4,
        "sin_falso_positivo": false_fraction < 0.01,
    }
    for name, passed in checks.items():
        print(f"{name}: {'OK' if passed else 'FALLO'}")
    print(f"f0={f0:.4f} Hz, linea={line_rms*1e3:.3f} mV RMS, residual={residual_rms*1e3:.3f} mV RMS")
    return 0 if all(checks.values()) else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Analiza 50/60 Hz y armonicos en registros crudos de geofonos."
    )
    parser.add_argument(
        "roots",
        nargs="*",
        help="Datasets raw. Sin argumentos se descubren automaticamente en data/raw.",
    )
    parser.add_argument(
        "--salida",
        default=str(dir_salida("calculos_modelados", "python", "Calculos rapidos",
                               "resultados_ruido_linea")),
        help="Directorio para CSV, JSON, PNG e informe.md.",
    )
    parser.add_argument(
        "--f0",
        choices=("50", "60", "auto"),
        default="50",
        help="Fundamental nominal; Paraguay usa 50 Hz (default: 50).",
    )
    parser.add_argument("--armonicos", type=int, default=8)
    parser.add_argument(
        "--busqueda-hz",
        type=float,
        default=0.0,
        help="Desvio permitido de f0. Default 0: evita seleccionar picos aleatorios; usar solo si se sabe que la red deriva.",
    )
    parser.add_argument("--ventana-s", type=float, default=1.0)
    parser.add_argument("--max-capturas", type=int, default=0, help="0 = todas; util para una prueba corta.")
    parser.add_argument("--incluir-duplicados", action="store_true")
    parser.add_argument("--synthetic-check", action="store_true")
    return parser


def main(argv: Iterable[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.synthetic_check:
        return synthetic_check()
    if args.armonicos < 1:
        parser.error("--armonicos debe ser >= 1")
    if args.busqueda_hz < 0:
        parser.error("--busqueda-hz debe ser >= 0")
    if args.ventana_s <= 0:
        parser.error("--ventana-s debe ser > 0")
    if args.max_capturas < 0:
        parser.error("--max-capturas debe ser >= 0")
    return run_analysis(args)


if __name__ == "__main__":
    raise SystemExit(main())
