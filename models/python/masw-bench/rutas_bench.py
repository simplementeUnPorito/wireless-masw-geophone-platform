"""Rutas de salida compartidas por los generadores del benchmark MASW."""

from __future__ import annotations

import sys
from pathlib import Path


_SHARED = next(
    (parent / "scripts" / "shared")
    for parent in Path(__file__).resolve().parents
    if (parent / "scripts" / "shared" / "rutas.py").is_file()
)
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from rutas import dir_salida  # noqa: E402


CACHE = dir_salida("calculos_modelados", "python", "masw_bench", "cache")
DATOS = dir_salida(
    "calculos_modelados", "python", "masw_bench", "informe", "datos"
)
FIGURAS_ENTREGABLES = dir_salida("masw", "informe", "figuras", entregable=True)
INFORME_ENTREGABLES = dir_salida("masw", "informe", entregable=True)
FIGURAS = dir_salida("calculos_modelados", "python", "masw_bench", "figuras")
FIGURAS_INFORME = dir_salida(
    "calculos_modelados", "python", "masw_bench", "figuras_informe"
)
BENCH_ROOT = dir_salida("calculos_modelados", "python", "masw_bench")
