"""Modelo ejecutable del autocalibrado tal como corre en el PSoC.

Este archivo complementa ``simular_pi.py``. El barrido original sirvio para
una primera sintonia, pero aproximaba el FIR por un polo y sorteaba offsets tan
chicos que BP/SUM/LP solian empezar dentro de la banda. Aqui se prueban errores
que obligan a actuar y se usan tres datos que ya existen en el repositorio:

* los 128 coeficientes Q1.23 de ``FIR_calibration.h``;
* la conversion entera counts <-> codigo IDAC del firmware;
* la transferencia firmada completa medida para ``Vref_LP`` el 2026-09-03.

El objetivo del modelo no es inventar precision analogica. Es falsar una
sintonia antes de grabarla: detectar oscilacion por el retardo real del FIR,
saturacion, sesgo final y dependencia del signo del codigo.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import argparse
import json
import re

import numpy as np


ADC_UV_PER_COUNT = 5_000_000.0 / 262_144.0
IDAC_UV_PER_CODE = 1_875.0
FS_HZ = 2_604.0
DAC_MIN = -255
DAC_MAX = 255
DEADBAND_DAC_CODES = 1

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[3]
FIR_HEADER = (
    REPO_ROOT
    / "src/firmware/psoc/AcondicionamientoAnalogico.cydsn/FIR_calibration.h"
)

# Curva de la salida respecto de Vref_LP. Se resta el punto de codigo cero:
# el controlador solo necesita el cambio que produce el actuador. Los extremos
# se conservan porque muestran la saturacion real de ambos signos.
LP_CODES = np.array(
    [-255, -224, -192, -160, -128, -96, -64, 0,
      32,   64,   96,  128,  160, 192, 224, 255],
    dtype=float,
)
LP_COUNTS_ABSOLUTE = np.array(
    [39102.0, 39887.5, 42149.9, 44474.5, 46708.5, 48820.2, 50599.3,
     52469.1, 53398.6, 54282.0, 55175.4, 56047.2, 56892.7, 57748.3,
     58600.6, 58836.1],
    dtype=float,
)
LP_DELTA_UV = (
    LP_COUNTS_ABSOLUTE - LP_COUNTS_ABSOLUTE[LP_CODES == 0][0]
) * ADC_UV_PER_COUNT


@dataclass(frozen=True)
class Stage:
    key: str
    label: str
    uv_per_code: float
    configured_gain_x1000: int
    measured_gain_x1000: int
    deadband_counts: int
    kp: float
    ki: float
    lock_samples: int
    nonlinear_lp: bool = False


@dataclass(frozen=True)
class Strategy:
    name: str
    control_period: int
    lock_samples: int | None = None
    kp: float | None = None
    ki: float | None = None
    control_domain: str = "legacy_dac"
    gain_mode: str = "configured"
    post_change_hold: int = 0


STAGES = (
    Stage("pga1", "GEO_PGA 1x", 57.7, 31, 31, 5, 4.0, 0.5, 512),
    Stage("pga2", "GEO_PGA 2x", 108.7, 58, 58, 7, 4.0, 0.5, 512),
    Stage("pga4", "GEO_PGA 4x", 220.2, 117, 117, 10, 4.0, 1.0, 512),
    Stage("pga8", "GEO_PGA 8x", 448.7, 239, 239, 17, 4.0, 1.0, 512),
    Stage("bp", "GEO_BP", 190.2, 101, 101, 9, 2.0, 1.0, 1024),
    Stage("sum", "GEO_SUM", 770.1, 411, 411, 26, 2.0, 1.0, 512),
    # 651 era la ganancia inferida antes de medir la curva completa. Cerca del
    # punto de trabajo la placa da 29 counts/codigo = 0,295 V/V.
    Stage("lp", "GEO_LP", 0.0, 651, 295, 39, 2.0, 1.0, 1024, True),
)


STRATEGIES = (
    Strategy("firmware_actual", control_period=1),
    Strategy("counts_pi_continuo", control_period=1, lock_samples=32,
             kp=1.0, ki=1.0, control_domain="counts", gain_mode="measured"),
    Strategy("counts_pi_hold96", control_period=1, lock_samples=32,
             kp=1.0, ki=1.0, control_domain="counts", gain_mode="predictive",
             post_change_hold=96),
    Strategy("counts_pi_hold128", control_period=1, lock_samples=32,
             kp=1.0, ki=1.0, control_domain="counts", gain_mode="predictive",
             post_change_hold=128),
    Strategy("counts_pi_hold128_1_075", control_period=1, lock_samples=32,
             kp=1.0, ki=0.75, control_domain="counts", gain_mode="predictive",
             post_change_hold=128),
    Strategy("counts_pi_hold128_075_075", control_period=1, lock_samples=32,
             kp=0.75, ki=0.75, control_domain="counts", gain_mode="predictive",
             post_change_hold=128),
    Strategy("counts_pi_hold128_075_05", control_period=1, lock_samples=32,
             kp=0.75, ki=0.5, control_domain="counts", gain_mode="predictive",
             post_change_hold=128),
    Strategy("counts_pi_hold128_05_05", control_period=1, lock_samples=32,
             kp=0.5, ki=0.5, control_domain="counts", gain_mode="predictive",
             post_change_hold=128),
    Strategy("counts_pi_hold128_05_05_fixed", control_period=1, lock_samples=32,
             kp=0.5, ki=0.5, control_domain="counts", gain_mode="measured",
             post_change_hold=128),
)


def load_fir_coefficients(path: Path = FIR_HEADER) -> np.ndarray:
    """Lee el array Q1.23 del mismo header compilado por el firmware."""

    text = path.read_text(encoding="utf-8")
    match = re.search(
        r"FIR_CALIBRATION_COEFFS_Q23_BYTES\s*\{(?P<body>.*?)\n\}",
        text,
        flags=re.S,
    )
    if match is None:
        raise ValueError(f"no se encontro el FIR de calibracion en {path}")
    byte_values = [
        int(value, 16)
        for value in re.findall(r"0x([0-9A-Fa-f]{2})u", match.group("body"))
    ]
    if len(byte_values) % 4:
        raise ValueError("el array Q1.23 no contiene palabras de cuatro bytes")
    words = np.frombuffer(bytes(byte_values), dtype="<i4")
    coefficients = words.astype(float) / (1 << 23)
    if coefficients.size != 128:
        raise ValueError(f"se esperaban 128 taps y aparecieron {coefficients.size}")
    if not np.isclose(coefficients.sum(), 1.0, atol=1e-7):
        raise ValueError(f"la ganancia DC del FIR no es uno: {coefficients.sum()}")
    return coefficients


def round_nearest(values: np.ndarray | float) -> np.ndarray:
    """Redondeo simetrico equivalente a ``cal_round_div_i64``."""

    array = np.asarray(values, dtype=float)
    return np.where(array < 0.0, np.ceil(array - 0.5), np.floor(array + 0.5))


def counts_to_idac(error_counts: np.ndarray) -> np.ndarray:
    return round_nearest(error_counts * ADC_UV_PER_COUNT / IDAC_UV_PER_CODE)


def plant_response_uv(stage: Stage, codes: np.ndarray,
                      gain_scale: np.ndarray) -> np.ndarray:
    """Cambio del tap respecto de codigo cero para cada placa virtual."""

    codes_f = np.asarray(codes, dtype=float)
    if stage.nonlinear_lp:
        nominal = np.interp(codes_f, LP_CODES, LP_DELTA_UV)
    else:
        nominal = stage.uv_per_code * codes_f
    return nominal * gain_scale


def lp_chord_gain_x1000(codes: np.ndarray) -> np.ndarray:
    """Ganancia 0->codigo de la curva medida, util para PI posicional."""

    code = np.asarray(codes, dtype=float)
    response = np.interp(code, LP_CODES, LP_DELTA_UV)
    center_slope = (
        np.interp(1.0, LP_CODES, LP_DELTA_UV)
        - np.interp(0.0, LP_CODES, LP_DELTA_UV)
    )
    uv_per_code = np.full_like(code, center_slope, dtype=float)
    np.divide(response, code, out=uv_per_code, where=np.abs(code) >= 1.0)
    return np.clip(np.abs(uv_per_code) * 1000.0 / IDAC_UV_PER_CODE, 200.0, 850.0)


def error_bucket(error: np.ndarray, span: int) -> np.ndarray:
    absolute = np.abs(error)
    bucket = np.where(
        absolute <= span,
        0,
        1 + (absolute - span - 1) // span,
    )
    return np.where(error < 0, -bucket, bucket).astype(np.int32)


def simulate(
    stage: Stage,
    strategy: Strategy,
    *,
    runs: int,
    max_samples: int,
    seed: int,
) -> dict[str, float | int | str]:
    """Monte Carlo vectorizado de una etapa y una estrategia."""

    rng = np.random.default_rng(seed)
    fir = load_fir_coefficients()
    ntaps = fir.size

    # Se elige primero un codigo raiz alcanzable y se construye el offset que
    # obliga al controlador a encontrarlo. Asi ambos signos y la no linealidad
    # se ejercitan en vez de declarar exito desde la muestra cero.
    root_codes = rng.integers(-192, 193, size=runs)
    gain_scale = np.clip(rng.normal(1.0, 0.08, size=runs), 0.72, 1.28)
    offset_uv = -plant_response_uv(stage, root_codes, gain_scale)
    offset_uv += rng.normal(0.0, 150.0, size=runs)

    codes = np.zeros(runs, dtype=np.int16)
    integral = np.zeros(runs, dtype=np.int64)
    raw_uv = offset_uv + plant_response_uv(stage, codes, gain_scale)
    raw_counts = round_nearest(raw_uv / ADC_UV_PER_COUNT).astype(np.int32)

    # Tras el settle inicial de al menos N taps, toda la historia contiene la
    # etapa actual. Esto permite medir aparte el costo fijo de ese settle.
    history = np.repeat(raw_counts[:, None], ntaps, axis=1).astype(float)
    cursor = 0
    stable = np.zeros(runs, dtype=np.int32)
    last_bucket = np.zeros(runs, dtype=np.int32)
    have_last = np.zeros(runs, dtype=bool)
    converged_at = np.full(runs, max_samples + 1, dtype=np.int32)
    active = np.ones(runs, dtype=bool)
    saturated = np.zeros(runs, dtype=bool)
    sign_changes = np.zeros(runs, dtype=np.int32)
    last_error_sign = np.zeros(runs, dtype=np.int8)
    peak_abs_counts = np.abs(raw_counts).astype(float)
    hold_remaining = np.zeros(runs, dtype=np.int32)

    kp = stage.kp if strategy.kp is None else strategy.kp
    ki = stage.ki if strategy.ki is None else strategy.ki
    lock_samples = stage.lock_samples if strategy.lock_samples is None else strategy.lock_samples

    for sample in range(max_samples):
        order = (cursor - np.arange(ntaps)) % ntaps
        filtered_counts = round_nearest(history[:, order] @ fir).astype(np.int32)
        measured = filtered_counts
        error_counts = -measured
        error_dac = counts_to_idac(error_counts).astype(np.int32)
        if strategy.control_domain == "counts":
            control_input = error_counts
            deadband = stage.deadband_counts
        else:
            control_input = error_dac
            deadband = DEADBAND_DAC_CODES
        control_error = np.where(
            np.abs(control_input) <= deadband, 0, control_input
        ).astype(np.int32)
        bucket = error_bucket(control_input, deadband)

        current_sign = np.sign(error_counts).astype(np.int8)
        sign_changes += (
            active & (last_error_sign != 0) & (current_sign != 0)
            & (current_sign != last_error_sign)
        )
        last_error_sign = np.where(current_sign != 0, current_sign, last_error_sign)
        peak_abs_counts = np.maximum(peak_abs_counts, np.abs(measured))

        hold_remaining = np.maximum(hold_remaining - 1, 0)
        update = (
            active & (hold_remaining == 0)
            & ((sample % strategy.control_period) == 0)
        )
        changed = np.zeros(runs, dtype=bool)
        if np.any(update):
            configured_gain = (
                stage.measured_gain_x1000
                if strategy.gain_mode in ("measured", "predictive")
                else stage.configured_gain_x1000
            )
            gain_x1000 = np.full(runs, float(configured_gain))

            # En dominio counts se conserva la fraccion que el firmware actual
            # pierde al redondear error_counts a un IDAC antes de dividir por
            # la ganancia de etapa.
            scale = (
                ADC_UV_PER_COUNT / IDAC_UV_PER_CODE
                if strategy.control_domain == "counts" else 1.0
            )

            def effort_for(gain: np.ndarray) -> np.ndarray:
                p = round_nearest(control_error * scale * kp * 1000.0 / gain)
                i = round_nearest(integral * scale * ki * 1000.0 / gain)
                return p + i

            effort = effort_for(gain_x1000)
            if stage.nonlinear_lp and strategy.gain_mode == "predictive":
                # Dos iteraciones bastan para elegir la pendiente de cuerda
                # correspondiente al codigo que el PI esta por pedir.
                for _ in range(2):
                    predicted = np.clip(effort, DAC_MIN, DAC_MAX)
                    gain_x1000 = lp_chord_gain_x1000(predicted)
                    effort = effort_for(gain_x1000)

            desired = np.clip(effort, DAC_MIN, DAC_MAX).astype(np.int16)
            saturated |= update & ((effort < DAC_MIN) | (effort > DAC_MAX))
            changed = update & (desired != codes)

            can_integrate = (
                ((effort >= DAC_MIN) & (effort <= DAC_MAX))
                | ((effort > DAC_MAX) & (control_error < 0))
                | ((effort < DAC_MIN) & (control_error > 0))
            )
            integral += np.where(update & can_integrate & (control_error != 0),
                                 control_error, 0)
            codes = np.where(update, desired, codes).astype(np.int16)
            hold_remaining = np.where(changed, strategy.post_change_hold,
                                      hold_remaining)

        stable = np.where(
            active & (hold_remaining == 0) & have_last
            & (bucket == last_bucket) & ~changed,
            stable + 1,
            np.where(active & (hold_remaining == 0), 1, 0),
        )
        have_last |= active
        last_bucket = np.where(active, bucket, last_bucket)
        just_converged = active & (bucket == 0) & (stable >= lock_samples)
        converged_at[just_converged] = sample + 1
        active[just_converged] = False
        if not np.any(active):
            break

        raw_uv = offset_uv + plant_response_uv(stage, codes, gain_scale)
        noisy_counts = round_nearest(
            raw_uv / ADC_UV_PER_COUNT + rng.normal(0.0, 1.0, size=runs)
        )
        cursor = (cursor + 1) % ntaps
        history[:, cursor] = noisy_counts

    converged = converged_at <= max_samples
    values = converged_at[converged]
    final_uv = offset_uv + plant_response_uv(stage, codes, gain_scale)
    return {
        "stage": stage.key,
        "strategy": strategy.name,
        "runs": runs,
        "convergence_pct": 100.0 * float(np.mean(converged)),
        "median_control_samples": float(np.median(values)) if values.size else float("nan"),
        "p95_control_samples": float(np.percentile(values, 95)) if values.size else float("nan"),
        "p95_total_ms": (
            1000.0 * (ntaps + float(np.percentile(values, 95))) / FS_HZ
            if values.size else float("nan")
        ),
        "saturation_pct": 100.0 * float(np.mean(saturated)),
        "p95_sign_changes": float(np.percentile(sign_changes, 95)),
        "p95_final_abs_counts": float(
            np.percentile(np.abs(final_uv) / ADC_UV_PER_COUNT, 95)
        ),
        "p95_peak_abs_counts": float(np.percentile(peak_abs_counts, 95)),
    }


def validate_model() -> None:
    fir = load_fir_coefficients()
    assert fir.size == 128
    assert np.isclose(fir.sum(), 1.0, atol=1e-7)
    assert np.isclose(np.sum(np.arange(fir.size) * fir), 63.5, atol=1e-6)
    assert np.all(np.diff(LP_DELTA_UV) > 0.0)
    assert counts_to_idac(np.array([0, 98, 99, -98, -99])).tolist() == [0, 1, 1, -1, -1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=160)
    parser.add_argument("--max-samples", type=int, default=8_000)
    parser.add_argument("--seed", type=int, default=20260903)
    parser.add_argument("--json", type=Path)
    parser.add_argument("--stages", nargs="*", choices=[s.key for s in STAGES])
    parser.add_argument("--strategies", nargs="*",
                        choices=[s.name for s in STRATEGIES])
    parser.add_argument("--self-test", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    validate_model()
    if args.self_test:
        print("modelo exacto: self-test OK")
        return 0

    results = []
    selected_stages = [s for s in STAGES if not args.stages or s.key in args.stages]
    selected_strategies = [
        s for s in STRATEGIES
        if not args.strategies or s.name in args.strategies
    ]
    for stage_index, stage in enumerate(selected_stages):
        for strategy in selected_strategies:
            result = simulate(
                stage,
                strategy,
                runs=args.runs,
                max_samples=args.max_samples,
                # Misma poblacion virtual para todas las estrategias de una
                # etapa: la comparacion de velocidad no mezcla suerte del RNG.
                seed=args.seed + 1000 * stage_index,
            )
            results.append(result)
            print(
                f"{stage.label:13s} {strategy.name:20s} "
                f"ok={result['convergence_pct']:6.2f}% "
                f"p95={result['p95_total_ms']:8.1f} ms "
                f"sat={result['saturation_pct']:6.2f}% "
                f"cambios_signo={result['p95_sign_changes']:5.1f} "
                f"error={result['p95_final_abs_counts']:7.1f} counts"
            )

    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        serializable = [
            {
                key: (None if isinstance(value, float) and np.isnan(value) else value)
                for key, value in result.items()
            }
            for result in results
        ]
        args.json.write_text(json.dumps(serializable, indent=2) + "\n",
                             encoding="utf-8")
        print(f"resultados JSON: {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
