"""Simula y sintoniza el PI de autocalibración del frente analógico.

El archivo es autocontenido: ajusta la no linealidad medida, ejecuta el barrido
Monte Carlo, genera las figuras y escribe RESULTADOS.md al lado del script.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
import math
import time

import matplotlib

# Se fuerza Agg antes de importar pyplot para que la corrida no abra ventanas.
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.optimize import least_squares


SCRIPT_DIR = Path(__file__).resolve().parent
FIGURE_DIR = SCRIPT_DIR / "figuras"

ADC_UV_PER_COUNT = 5_000_000.0 / 262_144.0
DAC_UV_PER_CODE = 1_875.0
DAC_MIN = -255
DAC_MAX = 255
FILTER_TAU_SAMPLES = 30.0
FILTER_ALPHA = 1.0 - math.exp(-1.0 / FILTER_TAU_SAMPLES)
NOISE_RMS_UV = 19.0
OFFSET_LIMIT_UV = 2_000.0
THERMAL_EXCURSION_C = 5.0
OFFSET_DRIFT_UV_PER_C = 30.0
DRIFT_LIMIT_UV = THERMAL_EXCURSION_C * OFFSET_DRIFT_UV_PER_C
MONTE_CARLO_RUNS = 500
MAX_SAMPLES = 30_000
STAY_SAMPLES = 240
RANDOM_SEED = 20_260_903

# Son fracciones binarias fáciles de llevar al firmware y forman una grilla log2.
KP_VALUES = np.array([1 / 16, 1 / 8, 1 / 4, 1 / 2, 1.0, 2.0, 4.0, 8.0])
KI_VALUES = np.array([1 / 4096, 1 / 2048, 1 / 1024, 1 / 512,
                      1 / 256, 1 / 128, 1 / 64, 1 / 32, 1 / 16,
                      1 / 8, 1 / 4, 1 / 2, 1.0, 2.0, 4.0])

RAW_CODES = np.array([0.0, 40.0, 80.0, 120.0, 160.0, 200.0, 240.0])
RAW_TAP_MV = np.array([745.983, 746.021, 800.933, 856.151,
                       908.298, 954.704, 981.922])
STAGE3_NOMINAL_UV_PER_CODE = 1_221.2
DATASHEET_URL = (
    "https://www.infineon.com/assets/row/public/documents/30/49/"
    "infineon-psoc-5lp-cy8c58lp-datasheet-datasheet-en.pdf"
)


@dataclass(frozen=True)
class StageCase:
    """Describe una combinación de etapa y ganancia que se calibra aparte."""

    key: str
    display_name: str
    macro_suffix: str
    stage: int
    pga_gain: int | None
    uv_per_code: float
    offset_noise_gain: float
    dead_band_counts: int

    @property
    def stage_gain(self) -> float:
        """Ganancia de referencia a tap usada por el PI del firmware."""

        return self.uv_per_code / DAC_UV_PER_CODE

    @property
    def dead_band_dac(self) -> float:
        """Banda muerta expresada en los códigos de referencia del PI."""

        return self.dead_band_counts * ADC_UV_PER_COUNT / DAC_UV_PER_CODE


@dataclass
class SweepResult:
    """Métricas agregadas de toda la grilla para una etapa."""

    convergence_fraction: np.ndarray
    median_samples: np.ndarray
    p95_samples: np.ndarray
    p95_overshoot_counts: np.ndarray
    median_final_abs_counts: np.ndarray
    saturation_fraction: np.ndarray
    best_index: tuple[int, int]


@dataclass
class Trace:
    """Serie temporal de una corrida individual."""

    measured_counts: np.ndarray
    raw_tap_uv: np.ndarray
    dac_codes: np.ndarray
    convergence_sample: int | None


def softplus(value: np.ndarray | float, width: float) -> np.ndarray:
    """Implementa una bisagra suave sin desbordes numéricos."""

    return np.logaddexp(0.0, np.asarray(value) / width) * width


def positive_dac_response(code: np.ndarray, parameters: np.ndarray) -> np.ndarray:
    """Devuelve el código efectivo positivo con zona muerta y compresión."""

    dead_code, smooth_width, central_scale, compression_knee, compression = parameters
    magnitude = np.asarray(code, dtype=float)
    active_code = (
        softplus(magnitude - dead_code, smooth_width)
        - softplus(-dead_code, smooth_width)
    )
    compressed_code = (
        central_scale * active_code
        - compression
        * softplus(magnitude - compression_knee, smooth_width) ** 2
        / (255.0 - compression_knee)
    )
    return np.maximum(compressed_code, 0.0)


def fit_nonlinearity() -> tuple[np.ndarray, float]:
    """Ajusta el modelo físico simple a los puntos crudos de la etapa 3."""

    measured_delta_uv = (RAW_TAP_MV - RAW_TAP_MV[0]) * 1_000.0

    def residual(parameters: np.ndarray) -> np.ndarray:
        prediction = (
            STAGE3_NOMINAL_UV_PER_CODE
            * positive_dac_response(RAW_CODES, parameters)
        )
        # Se escala a mV para que el optimizador trabaje con residuos moderados.
        return (prediction - measured_delta_uv) / 1_000.0

    initial = np.array([40.0, 1.0, 1.1, 175.0, 0.5])
    lower = np.array([0.0, 0.25, 0.5, 140.0, 0.0])
    upper = np.array([70.0, 30.0, 2.0, 210.0, 3.0])
    fit = least_squares(residual, initial, bounds=(lower, upper), max_nfev=5_000)
    rmse_uv = float(np.sqrt(np.mean((residual(fit.x) * 1_000.0) ** 2)))
    return fit.x, rmse_uv


def build_dac_lut(parameters: np.ndarray) -> np.ndarray:
    """Precalcula la curva impar porque el firmware sólo escribe enteros."""

    codes = np.arange(DAC_MIN, DAC_MAX + 1)
    response = positive_dac_response(np.abs(codes), parameters)
    return np.sign(codes) * response


def make_stage_cases(dac_lut: np.ndarray) -> list[StageCase]:
    """Arma los siete casos y una banda muerta compatible con la cuantización."""

    definitions = [
        ("stage0_pga1", "Etapa 0, PGA 1x", "PGA_1X", 0, 1, 57.7, 1.0),
        ("stage0_pga2", "Etapa 0, PGA 2x", "PGA_2X", 0, 2, 108.7, 2.0),
        ("stage0_pga4", "Etapa 0, PGA 4x", "PGA_4X", 0, 4, 220.2, 4.0),
        ("stage0_pga8", "Etapa 0, PGA 8x", "PGA_8X", 0, 8, 448.7, 8.0),
        ("stage1_bp", "Etapa 1, Vref_BP", "BP", 1, None, 190.2, 190.2 / 1875.0),
        ("stage2_adder", "Etapa 2, Vref_ADDER", "ADDER", 2, None, 770.1, 770.1 / 1875.0),
        ("stage3_lp", "Etapa 3, Vref_LP", "LP", 3, None, 1221.2, 1221.2 / 1875.0),
    ]
    max_effective_step = float(np.max(np.abs(np.diff(dac_lut))))
    cases: list[StageCase] = []
    for key, name, suffix, stage, pga, uv_per_code, noise_gain in definitions:
        half_lsb_counts = 0.5 * max_effective_step * uv_per_code / ADC_UV_PER_COUNT
        # Tres sigma por encima del medio LSB evita declarar oscilación por ruido.
        band_counts = max(4, math.ceil(half_lsb_counts + 3.0 * NOISE_RMS_UV / ADC_UV_PER_COUNT))
        cases.append(
            StageCase(
                key=key,
                display_name=name,
                macro_suffix=suffix,
                stage=stage,
                pga_gain=pga,
                uv_per_code=uv_per_code,
                offset_noise_gain=noise_gain,
                dead_band_counts=band_counts,
            )
        )
    return cases


def plant_output_uv(
    codes: np.ndarray,
    case: StageCase,
    dac_lut: np.ndarray,
    gain_scale: np.ndarray | float,
    offset_input_uv: np.ndarray | float,
    drift_input_uv: np.ndarray | float,
    external_offset_uv: float = 0.0,
) -> np.ndarray:
    """Calcula el tap; separar offsets deja explícitas las hipótesis físicas."""

    effective_codes = dac_lut[np.asarray(codes, dtype=np.int16) - DAC_MIN]
    return (
        case.uv_per_code * np.asarray(gain_scale) * effective_codes
        + case.offset_noise_gain
        * (np.asarray(offset_input_uv) + np.asarray(drift_input_uv))
        + external_offset_uv
    )


def choose_best(result_without_best: dict[str, np.ndarray]) -> tuple[int, int]:
    """Prioriza convergencia, descarta saturación y recién después mira rapidez."""

    convergence = result_without_best["convergence_fraction"]
    saturation = result_without_best["saturation_fraction"]
    p95_time = result_without_best["p95_samples"]
    overshoot = result_without_best["p95_overshoot_counts"]
    final_error = result_without_best["median_final_abs_counts"]

    candidates: list[tuple[tuple[float, ...], tuple[int, int]]] = []
    for ki_index in range(len(KI_VALUES)):
        for kp_index in range(len(KP_VALUES)):
            # Cualquier saturación observada queda fuera del conjunto preferido.
            if saturation[ki_index, kp_index] > 0.0:
                continue
            key = (
                -float(convergence[ki_index, kp_index]),
                float(p95_time[ki_index, kp_index]),
                float(overshoot[ki_index, kp_index]),
                float(final_error[ki_index, kp_index]),
                float(KP_VALUES[kp_index]),
                float(KI_VALUES[ki_index]),
            )
            candidates.append((key, (ki_index, kp_index)))
    if not candidates:
        # Este respaldo mantiene un resultado útil aun si toda la grilla satura.
        for ki_index in range(len(KI_VALUES)):
            for kp_index in range(len(KP_VALUES)):
                key = (
                    -float(convergence[ki_index, kp_index]),
                    float(saturation[ki_index, kp_index]),
                    float(p95_time[ki_index, kp_index]),
                    float(overshoot[ki_index, kp_index]),
                )
                candidates.append((key, (ki_index, kp_index)))
    candidates.sort(key=lambda item: item[0])
    return candidates[0][1]


def simulate_grid(case: StageCase, dac_lut: np.ndarray, seed: int) -> SweepResult:
    """Simula toda la grilla en paralelo usando 500 realizaciones por punto."""

    rng = np.random.default_rng(seed)
    kp_flat, ki_flat = np.meshgrid(KP_VALUES, KI_VALUES)
    kp = kp_flat.ravel()[:, None]
    ki = ki_flat.ravel()[:, None]
    candidate_count = kp.shape[0]
    shape = (candidate_count, MONTE_CARLO_RUNS)

    # Las mismas placas virtuales se usan en toda la grilla para comparar justo.
    offset_input = rng.uniform(-OFFSET_LIMIT_UV, OFFSET_LIMIT_UV, MONTE_CARLO_RUNS)
    drift_end = rng.uniform(-DRIFT_LIMIT_UV, DRIFT_LIMIT_UV, MONTE_CARLO_RUNS)
    drift_phase = rng.uniform(0.0, 2.0 * np.pi, MONTE_CARLO_RUNS)
    drift_wobble = rng.uniform(0.0, 0.2 * DRIFT_LIMIT_UV, MONTE_CARLO_RUNS)
    gain_scale = rng.normal(1.0, 0.03, MONTE_CARLO_RUNS)

    codes = np.zeros(shape, dtype=np.int16)
    integral = np.zeros(shape, dtype=np.float64)
    initial_raw = plant_output_uv(
        codes[0], case, dac_lut, gain_scale, offset_input, 0.0
    )
    filtered_uv = np.broadcast_to(initial_raw, shape).copy()
    initial_counts = np.rint(initial_raw / ADC_UV_PER_COUNT).astype(np.int32)
    initial_sign = np.sign(initial_counts)[None, :]

    active = np.ones(shape, dtype=bool)
    streak = np.zeros(shape, dtype=np.uint16)
    convergence_sample = np.full(shape, MAX_SAMPLES + 1, dtype=np.int32)
    max_overshoot = np.zeros(shape, dtype=np.float64)
    final_abs_counts = np.abs(np.broadcast_to(initial_counts, shape)).astype(float)
    saturated_ever = np.zeros(shape, dtype=bool)

    for sample in range(MAX_SAMPLES):
        noise_uv = rng.normal(0.0, NOISE_RMS_UV, MONTE_CARLO_RUNS)
        measured_counts = np.rint(
            (filtered_uv + noise_uv[None, :]) / ADC_UV_PER_COUNT
        ).astype(np.int32)
        error_counts = -measured_counts
        error_dac = error_counts * ADC_UV_PER_COUNT / DAC_UV_PER_CODE
        in_band = np.abs(measured_counts) <= case.dead_band_counts
        error_control = np.where(in_band | ~active, 0.0, error_dac)

        p_term = error_control * kp / case.stage_gain
        i_term = integral * ki / case.stage_gain
        command_float = p_term + i_term
        command_rounded = np.rint(command_float).astype(np.int32)
        saturated_high = command_rounded > DAC_MAX
        saturated_low = command_rounded < DAC_MIN
        saturated_ever |= active & (saturated_high | saturated_low)
        codes = np.clip(command_rounded, DAC_MIN, DAC_MAX).astype(np.int16)

        # Se integra en saturación solamente si el error ayuda a salir del tope.
        anti_windup_ok = (
            (~saturated_high & ~saturated_low)
            | (saturated_high & (error_control < 0.0))
            | (saturated_low & (error_control > 0.0))
        )
        integral += np.where(active & anti_windup_ok, error_control, 0.0)

        opposite = np.where(
            initial_sign > 0,
            np.maximum(-measured_counts, 0),
            np.where(initial_sign < 0, np.maximum(measured_counts, 0), 0),
        )
        max_overshoot = np.maximum(max_overshoot, np.where(active, opposite, 0))
        final_abs_counts = np.where(active, np.abs(measured_counts), final_abs_counts)

        streak = np.where(active & in_band, streak + 1, 0).astype(np.uint16)
        just_converged = active & (streak >= STAY_SAMPLES)
        convergence_sample[just_converged] = sample - STAY_SAMPLES + 1
        active[just_converged] = False
        if not np.any(active):
            break

        fraction = (sample + 1) / MAX_SAMPLES
        slow_wobble = drift_wobble * np.sin(2.0 * np.pi * fraction + drift_phase)
        drift_input = drift_end * fraction + slow_wobble
        raw_uv = plant_output_uv(
            codes, case, dac_lut, gain_scale[None, :],
            offset_input[None, :], drift_input[None, :]
        )
        filtered_uv += FILTER_ALPHA * (raw_uv - filtered_uv)

    grid_shape = (len(KI_VALUES), len(KP_VALUES))
    converged = convergence_sample <= MAX_SAMPLES
    convergence_fraction = np.mean(converged, axis=1).reshape(grid_shape)
    saturation_fraction = np.mean(saturated_ever, axis=1).reshape(grid_shape)

    median_samples = np.empty(candidate_count)
    p95_samples = np.empty(candidate_count)
    for index in range(candidate_count):
        values = convergence_sample[index, converged[index]]
        if values.size:
            median_samples[index] = np.median(values)
            p95_samples[index] = np.percentile(values, 95)
        else:
            median_samples[index] = MAX_SAMPLES + 1
            p95_samples[index] = MAX_SAMPLES + 1

    metrics = {
        "convergence_fraction": convergence_fraction,
        "median_samples": median_samples.reshape(grid_shape),
        "p95_samples": p95_samples.reshape(grid_shape),
        "p95_overshoot_counts": np.percentile(max_overshoot, 95, axis=1).reshape(grid_shape),
        "median_final_abs_counts": np.median(final_abs_counts, axis=1).reshape(grid_shape),
        "saturation_fraction": saturation_fraction,
    }
    return SweepResult(**metrics, best_index=choose_best(metrics))


def simulate_trace(
    case: StageCase,
    dac_lut: np.ndarray,
    kp: float,
    ki: float,
    seed: int,
    *,
    offset_input_uv: float,
    drift_end_uv: float,
    external_offset_uv: float = 0.0,
    use_slew_limiter: bool = False,
    max_samples: int = 8_000,
) -> Trace:
    """Ejecuta una corrida trazable con la misma aritmética del barrido."""

    rng = np.random.default_rng(seed)
    code = 0
    integral = 0.0
    filtered_uv = float(
        plant_output_uv(
            np.array([code]), case, dac_lut, 1.0,
            offset_input_uv, 0.0, external_offset_uv
        )[0]
    )
    initial_count = int(round(filtered_uv / ADC_UV_PER_COUNT))
    initial_sign = int(np.sign(initial_count))
    streak = 0
    convergence_sample: int | None = None
    measured_history: list[int] = []
    raw_history: list[float] = []
    code_history: list[int] = []

    for sample in range(max_samples):
        measured = int(round((filtered_uv + rng.normal(0.0, NOISE_RMS_UV)) / ADC_UV_PER_COUNT))
        error_dac = -measured * ADC_UV_PER_COUNT / DAC_UV_PER_CODE
        in_band = abs(measured) <= case.dead_band_counts
        error_control = 0.0 if in_band else error_dac
        command_float = (
            error_control * kp / case.stage_gain
            + integral * ki / case.stage_gain
        )
        command_rounded = int(round(command_float))
        saturated_high = command_rounded > DAC_MAX
        saturated_low = command_rounded < DAC_MIN
        desired_code = int(np.clip(command_rounded, DAC_MIN, DAC_MAX))
        if use_slew_limiter:
            # Esta es solamente la variante histórica usada para cuantificar el costo.
            code += int(np.clip(desired_code - code, -1, 1))
        else:
            code = desired_code

        anti_windup_ok = (
            (not saturated_high and not saturated_low)
            or (saturated_high and error_control < 0.0)
            or (saturated_low and error_control > 0.0)
        )
        if anti_windup_ok:
            integral += error_control

        measured_history.append(measured)
        code_history.append(code)
        fraction = (sample + 1) / max_samples
        drift_input = drift_end_uv * fraction
        raw_uv = float(
            plant_output_uv(
                np.array([code]), case, dac_lut, 1.0,
                offset_input_uv, drift_input, external_offset_uv
            )[0]
        )
        raw_history.append(raw_uv)
        filtered_uv += FILTER_ALPHA * (raw_uv - filtered_uv)

        streak = streak + 1 if in_band else 0
        if streak >= STAY_SAMPLES and convergence_sample is None:
            convergence_sample = sample - STAY_SAMPLES + 1
            # Se guardan varias constantes de tiempo después para mostrar el reposo.
            if sample >= convergence_sample + STAY_SAMPLES + 4 * FILTER_TAU_SAMPLES:
                break

    return Trace(
        measured_counts=np.asarray(measured_history),
        raw_tap_uv=np.asarray(raw_history),
        dac_codes=np.asarray(code_history),
        convergence_sample=convergence_sample,
    )


def fraction_pair(value: float) -> tuple[int, int]:
    """Convierte una ganancia elegida al par num/div entero del firmware."""

    fraction = Fraction(float(value)).limit_denominator(4096)
    return fraction.numerator, fraction.denominator


def plot_nonlinearity(parameters: np.ndarray, rmse_uv: float) -> None:
    """Grafica datos, ajuste y ganancia incremental para hacer visible el modelo."""

    code_axis = np.linspace(0.0, 255.0, 1_000)
    fitted_delta_mv = (
        STAGE3_NOMINAL_UV_PER_CODE
        * positive_dac_response(code_axis, parameters)
        / 1_000.0
    )
    measured_delta_mv = RAW_TAP_MV - RAW_TAP_MV[0]
    local_gain = np.gradient(fitted_delta_mv * 1_000.0, code_axis)

    fig, axes = plt.subplots(2, 1, figsize=(8.2, 7.0), sharex=True,
                             gridspec_kw={"height_ratios": [2.2, 1.0]})
    axes[0].plot(code_axis, fitted_delta_mv, color="#006BA4", label="Modelo ajustado")
    axes[0].scatter(RAW_CODES, measured_delta_mv, color="#C85200", zorder=3,
                    label="Datos de placa")
    axes[0].axvline(parameters[0], color="0.45", ls="--", lw=1,
                    label=f"Fin de zona muerta: {parameters[0]:.1f}")
    axes[0].axvline(parameters[3], color="0.25", ls=":", lw=1.2,
                    label=f"Inicio de compresión: {parameters[3]:.1f}")
    axes[0].set_ylabel("Cambio en el tap [mV]")
    axes[0].set_title(f"No linealidad del IDAC8 — RMSE {rmse_uv:.0f} µV")
    axes[0].grid(alpha=0.25)
    axes[0].legend(fontsize=8)
    axes[1].plot(code_axis, local_gain, color="#7A5195")
    axes[1].axhline(STAGE3_NOMINAL_UV_PER_CODE, color="0.4", ls="--", lw=1)
    axes[1].set_xlabel("Magnitud del código firmado")
    axes[1].set_ylabel("Ganancia local\n[µV/código]")
    axes[1].grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "ajuste_no_linealidad.png", dpi=180)
    plt.close(fig)


def plot_heatmap(case: StageCase, result: SweepResult) -> None:
    """Muestra robustez por color y velocidad mediana como anotación."""

    fig_height = max(6.6, 0.65 * len(KI_VALUES))
    fig, ax = plt.subplots(figsize=(9.2, fig_height))
    image = ax.imshow(
        result.convergence_fraction,
        origin="lower",
        aspect="auto",
        vmin=0.0,
        vmax=1.0,
        cmap="viridis",
    )
    for row in range(len(KI_VALUES)):
        for column in range(len(KP_VALUES)):
            fraction = result.convergence_fraction[row, column]
            samples = result.median_samples[row, column]
            annotation = f"{100 * fraction:.0f}%\n"
            annotation += "—" if samples > MAX_SAMPLES else f"{samples:.0f}"
            color = "white" if fraction < 0.55 else "black"
            ax.text(column, row, annotation, ha="center", va="center",
                    fontsize=6.4, color=color)
    best_row, best_column = result.best_index
    ax.scatter(best_column, best_row, marker="s", s=300, facecolors="none",
               edgecolors="#E31A1C", linewidths=2.2, label="Recomendado")
    ax.set_xticks(range(len(KP_VALUES)), [fraction_label(value) for value in KP_VALUES])
    ax.set_yticks(range(len(KI_VALUES)), [fraction_label(value) for value in KI_VALUES])
    ax.set_xlabel("Kp")
    ax.set_ylabel("Ki")
    ax.set_title(f"{case.display_name}: convergencia y mediana de muestras")
    colorbar = fig.colorbar(image, ax=ax)
    colorbar.set_label("Fracción que converge antes de 30000")
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, -0.02), fontsize=8)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / f"mapa_{case.key}.png", dpi=180)
    plt.close(fig)


def fraction_label(value: float) -> str:
    """Formatea la grilla con las mismas fracciones que verá el firmware."""

    numerator, denominator = fraction_pair(value)
    return f"{numerator}/{denominator}" if denominator != 1 else str(numerator)


def plot_best_trace(case: StageCase, result: SweepResult, dac_lut: np.ndarray, seed: int) -> None:
    """Grafica una realización exigente pero dentro del soporte Monte Carlo."""

    ki_index, kp_index = result.best_index
    kp = float(KP_VALUES[kp_index])
    ki = float(KI_VALUES[ki_index])
    trace = simulate_trace(
        case, dac_lut, kp, ki, seed,
        offset_input_uv=0.9 * OFFSET_LIMIT_UV,
        drift_end_uv=0.8 * DRIFT_LIMIT_UV,
        max_samples=8_000,
    )
    samples = np.arange(trace.measured_counts.size)
    fig, axes = plt.subplots(2, 1, figsize=(9.0, 6.2), sharex=True)
    axes[0].plot(samples, trace.measured_counts, color="#006BA4", lw=1.0)
    axes[0].axhspan(-case.dead_band_counts, case.dead_band_counts,
                    color="#4DAF4A", alpha=0.16, label="Banda muerta")
    axes[0].axhline(0, color="0.3", lw=0.8)
    axes[0].set_ylabel("ADC [counts]")
    axes[0].grid(alpha=0.25)
    axes[0].legend(fontsize=8)
    axes[1].step(samples, trace.dac_codes, where="post", color="#C85200", lw=1.0)
    axes[1].set_ylabel("Código IDAC8")
    axes[1].set_xlabel("Muestra")
    axes[1].grid(alpha=0.25)
    if trace.convergence_sample is not None:
        for axis in axes:
            axis.axvline(trace.convergence_sample, color="#7A5195", ls="--", lw=1,
                         label="Entrada estable" if axis is axes[0] else None)
    fig.suptitle(
        f"{case.display_name}: mejor candidato Kp={fraction_label(kp)}, "
        f"Ki={fraction_label(ki)}"
    )
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / f"traza_{case.key}.png", dpi=180)
    plt.close(fig)


def plot_limiter_comparison(
    case: StageCase,
    result: SweepResult,
    dac_lut: np.ndarray,
) -> tuple[int | None, int | None]:
    """Cuantifica el limitador viejo con una perturbación reproducible grande."""

    ki_index, kp_index = result.best_index
    kp = float(KP_VALUES[kp_index])
    ki = float(KI_VALUES[ki_index])
    target_code = 60
    external_offset = -case.uv_per_code * dac_lut[target_code - DAC_MIN]
    common = dict(
        case=case,
        dac_lut=dac_lut,
        kp=kp,
        ki=ki,
        seed=RANDOM_SEED + 900,
        offset_input_uv=0.0,
        drift_end_uv=0.0,
        external_offset_uv=external_offset,
        max_samples=MAX_SAMPLES,
    )
    unlimited = simulate_trace(**common, use_slew_limiter=False)
    limited = simulate_trace(**common, use_slew_limiter=True)
    horizon = max(unlimited.measured_counts.size, limited.measured_counts.size)

    fig, axes = plt.subplots(2, 1, figsize=(9.2, 6.5), sharex=True)
    for trace, label, color in [
        (unlimited, "Sin limitador", "#006BA4"),
        (limited, "Limitador ±1 código/muestra", "#C85200"),
    ]:
        samples = np.arange(trace.measured_counts.size)
        axes[0].plot(samples, trace.measured_counts, label=label, color=color, lw=1.1)
        axes[1].step(samples, trace.dac_codes, where="post", label=label,
                     color=color, lw=1.1)
    axes[0].axhspan(-case.dead_band_counts, case.dead_band_counts,
                    color="#4DAF4A", alpha=0.14)
    axes[0].set_ylabel("ADC [counts]")
    axes[0].grid(alpha=0.25)
    axes[0].legend()
    axes[1].axhline(target_code, color="0.35", ls=":", lw=1,
                    label=f"Equilibrio ≈ {target_code}")
    axes[1].set_ylabel("Código IDAC8")
    axes[1].set_xlabel("Muestra")
    axes[1].grid(alpha=0.25)
    axes[1].legend()
    axes[1].set_xlim(0, min(horizon, 2_000))
    fig.suptitle("Costo del limitador histórico ante una perturbación de 60 códigos")
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "comparacion_limitador.png", dpi=180)
    plt.close(fig)
    return unlimited.convergence_sample, limited.convergence_sample


def format_sample(value: float) -> str:
    """Evita presentar 30001 como si fuera una convergencia observada."""

    return ">30000" if value > MAX_SAMPLES else f"{value:.0f}"


def write_markdown(
    cases: list[StageCase],
    results: dict[str, SweepResult],
    parameters: np.ndarray,
    rmse_uv: float,
    limiter_times: tuple[int | None, int | None],
    elapsed_seconds: float,
) -> None:
    """Escribe un informe que deja trazables criterio, resultados e hipótesis."""

    lines = [
        "# Sintonía del PI de autocalibración",
        "",
        "El criterio de selección fue lexicográfico: primero mayor fracción de "
        "convergencia Monte Carlo antes de 30000 muestras; se descartaron los "
        "candidatos que saturaron el DAC en alguna corrida; después se eligió el "
        "menor percentil 95 del tiempo de convergencia, seguido por menor "
        "sobrepaso. Convergencia significa entrar en la banda y permanecer ahí "
        f"{STAY_SAMPLES} muestras consecutivas.",
        "",
        "## Recomendaciones listas para firmware",
        "",
        "| Caso | Kp num/div | Ki num/div | Converge | mediana [muestras] | p95 [muestras] | p95 sobrepaso [counts] | error final mediano [counts] |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for case in cases:
        result = results[case.key]
        ki_index, kp_index = result.best_index
        kp = float(KP_VALUES[kp_index])
        ki = float(KI_VALUES[ki_index])
        kp_num, kp_div = fraction_pair(kp)
        ki_num, ki_div = fraction_pair(ki)
        lines.append(
            f"| {case.display_name} | {kp_num}/{kp_div} | {ki_num}/{ki_div} | "
            f"{100 * result.convergence_fraction[ki_index, kp_index]:.1f}% | "
            f"{format_sample(result.median_samples[ki_index, kp_index])} | "
            f"{format_sample(result.p95_samples[ki_index, kp_index])} | "
            f"{result.p95_overshoot_counts[ki_index, kp_index]:.1f} | "
            f"{result.median_final_abs_counts[ki_index, kp_index]:.1f} |"
        )

    lines.extend(["", "```c"])
    for case in cases:
        result = results[case.key]
        ki_index, kp_index = result.best_index
        kp_num, kp_div = fraction_pair(float(KP_VALUES[kp_index]))
        ki_num, ki_div = fraction_pair(float(KI_VALUES[ki_index]))
        suffix = case.macro_suffix
        lines.extend([
            f"#define CAL_PI_KP_NUM_{suffix} {kp_num}",
            f"#define CAL_PI_KP_DIV_{suffix} {kp_div}",
            f"#define CAL_PI_KI_NUM_{suffix} {ki_num}",
            f"#define CAL_PI_KI_DIV_{suffix} {ki_div}",
        ])
    lines.extend(["```", "", "## Ajuste de la no linealidad", ""])
    lines.append(
        "El ajuste usa una zona muerta con transición softplus, pendiente central "
        "libre y una compresión cuadrática suavizada. Los parámetros ajustados son "
        f"zona muerta={parameters[0]:.2f} códigos, ancho={parameters[1]:.2f}, "
        f"escala central={parameters[2]:.4f}, inicio de compresión="
        f"{parameters[3]:.2f} códigos y factor de compresión={parameters[4]:.4f}. "
        f"El RMSE contra los siete puntos crudos es {rmse_uv:.0f} µV. La curva se "
        "extendió en forma impar a los códigos negativos."
    )
    lines.extend(["", "![Ajuste de la no linealidad](figuras/ajuste_no_linealidad.png)", ""])

    no_limit, with_limit = limiter_times
    no_limit_text = (
        "no se observó antes de 30000 muestras"
        if no_limit is None else f"se observó a las {no_limit} muestras"
    )
    with_limit_text = (
        "no se observó antes de 30000 muestras"
        if with_limit is None else f"se observó a las {with_limit} muestras"
    )
    lines.extend([
        "## Limitador de un código por muestra",
        "",
        "Se aplicó a la etapa 3 una perturbación equivalente a 60 códigos, con "
        "el mismo ruido en las dos variantes. Sin limitador la entrada estable "
        f"{no_limit_text}; con el limitador histórico, {with_limit_text}. Esta "
        "prueba de gran señal "
        "moderada mide el costo que el limitador imponía cuando el PI pedía un "
        "salto legítimo; si no converge también deja visible la incompatibilidad "
        "del limitador con la sintonía rápida.",
        "",
        "![Comparación del limitador](figuras/comparacion_limitador.png)",
        "",
        "## Hipótesis y alcance",
        "",
        f"- Se ejecutaron {MONTE_CARLO_RUNS} corridas por cada uno de los "
        f"{len(KP_VALUES) * len(KI_VALUES)} pares Kp-Ki y por cada caso. La semilla "
        "es fija para hacer el resultado reproducible.",
        "- El datasheet oficial del CY8C58LP no publica un offset típico tabulado: "
        "garantiza 2 mV máximos entre −40 y 70 °C, 2,5 mV en el rango completo, y "
        f"una deriva máxima de ±30 µV/°C ([Infineon]({DATASHEET_URL})). Se sorteó "
        "uniformemente ±2 mV, una hipótesis conservadora, y una deriva final "
        f"uniforme de ±{DRIFT_LIMIT_UV:.0f} µV de entrada, equivalente a una "
        f"excursión térmica de ±{THERMAL_EXCURSION_C:.0f} °C al peor coeficiente.",
        "- Se modeló un operacional efectivo por etapa. En la etapa 0 su offset "
        "se multiplica por 1/2/4/8 según el PGA; en las demás, por la ganancia "
        "referencia-a-tap suministrada, porque no se informó la ganancia de ruido "
        "de cada topología. Ésta es la hipótesis que más conviene reemplazar si se "
        "dispone del esquema de ganancias de ruido.",
        "- La ganancia de planta varía 3% RMS entre placas virtuales. La no "
        "linealidad ajustada del IDAC se aplica a todas las etapas y se escala por "
        "los µV/código medidos de cada una.",
        f"- El filtro tiene τ={FILTER_TAU_SAMPLES:.0f} muestras y el ruido blanco "
        f"posterior al filtro es {NOISE_RMS_UV:.0f} µV RMS. El ADC se cuantiza a "
        f"{ADC_UV_PER_COUNT:.3f} µV/count.",
        "- Como no se especificó una banda muerta numérica, se usó para cada caso "
        "medio del mayor salto de salida entre códigos enteros más 3σ de ruido. "
        "Esto evita exigir al PI un error menor que la resolución física del "
        "actuador. Los valores resultantes fueron:",
        "",
        "| Caso | banda [counts] | banda en error_dac |",
        "|---|---:|---:|",
    ])
    for case in cases:
        lines.append(
            f"| {case.display_name} | ±{case.dead_band_counts} | "
            f"±{case.dead_band_dac:.5f} |"
        )
    lines.extend([
        "",
        "- La planta analógica fuera del FIR se considera instantánea. El comando "
        "se redondea al entero más cercano y se satura en ±255; la integral se "
        "congela dentro de banda y usa anti-windup condicional.",
        f"- La generación completa tardó {elapsed_seconds:.1f} s en esta máquina.",
        "",
        "## Figuras del barrido y trazas",
        "",
    ])
    for case in cases:
        lines.extend([
            f"### {case.display_name}",
            "",
            f"![Mapa {case.display_name}](figuras/mapa_{case.key}.png)",
            "",
            f"![Traza {case.display_name}](figuras/traza_{case.key}.png)",
            "",
        ])
    (SCRIPT_DIR / "RESULTADOS.md").write_text("\n".join(lines), encoding="utf-8")


def print_recommendations(cases: list[StageCase], results: dict[str, SweepResult]) -> None:
    """Imprime al final la tabla compacta pedida para verificar la corrida."""

    print("\nRECOMENDACIONES PI")
    print(f"{'Caso':<24} {'Kp':>9} {'Ki':>9} {'Conv.':>8} {'p95':>8}")
    print("-" * 62)
    for case in cases:
        result = results[case.key]
        ki_index, kp_index = result.best_index
        kp = float(KP_VALUES[kp_index])
        ki = float(KI_VALUES[ki_index])
        print(
            f"{case.macro_suffix:<24} {fraction_label(kp):>9} "
            f"{fraction_label(ki):>9} "
            f"{100 * result.convergence_fraction[ki_index, kp_index]:>7.1f}% "
            f"{format_sample(result.p95_samples[ki_index, kp_index]):>8}"
        )


def main() -> None:
    """Orquesta el ajuste, barrido, selección, gráficos e informe."""

    start = time.perf_counter()
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    parameters, rmse_uv = fit_nonlinearity()
    dac_lut = build_dac_lut(parameters)
    cases = make_stage_cases(dac_lut)
    plot_nonlinearity(parameters, rmse_uv)

    results: dict[str, SweepResult] = {}
    for index, case in enumerate(cases):
        print(f"Simulando {case.display_name} ({index + 1}/{len(cases)})...", flush=True)
        result = simulate_grid(case, dac_lut, RANDOM_SEED + 10_000 * index)
        results[case.key] = result
        plot_heatmap(case, result)
        plot_best_trace(case, result, dac_lut, RANDOM_SEED + 700 + index)

    stage3 = next(case for case in cases if case.stage == 3)
    limiter_times = plot_limiter_comparison(stage3, results[stage3.key], dac_lut)
    elapsed = time.perf_counter() - start
    write_markdown(cases, results, parameters, rmse_uv, limiter_times, elapsed)
    print_recommendations(cases, results)
    print(f"\nResultados escritos en: {SCRIPT_DIR}")
    print(f"Tiempo total: {elapsed:.1f} s")


if __name__ == "__main__":
    main()
