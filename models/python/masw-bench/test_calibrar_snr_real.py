"""Pruebas baratas de las invariantes anti-sesgo de la calibracion SNR."""
import json
from pathlib import Path

import numpy as np

from calibrar_snr_real import calibrate_threshold
import picking_kf as pkf


def test_cobertura_es_restriccion_no_score():
    contrast = np.arange(2.0, 12.0)
    supported = np.ones(10, bool)
    valid = np.ones(10, bool)
    threshold, evidence, cap = calibrate_threshold(
        contrast, supported, valid, target_coverage=0.90,
        support_quantile=0.50,
    )
    assert evidence > cap
    assert threshold == cap
    assert np.mean(contrast >= threshold) >= 0.90


def test_soporte_limita_umbral_si_es_mas_conservador():
    contrast = np.array([1.1, 1.2, 1.3, 2, 3, 4, 5, 6, 7, 8])
    supported = np.array([1, 1, 1, 1, 1, 0, 0, 0, 0, 0], bool)
    valid = np.ones(10, bool)
    threshold, evidence, cap = calibrate_threshold(
        contrast, supported, valid, target_coverage=0.50,
        support_quantile=0.20,
    )
    assert threshold == evidence
    assert evidence < cap


def test_umbral_trivial_se_codifica_como_desactivado():
    contrast = np.ones(8)
    threshold, _, _ = calibrate_threshold(
        contrast, np.ones(8, bool), np.ones(8, bool),
    )
    assert threshold == 0.0


def test_dp_censurado_no_hereda_el_umbral_sintetico():
    assert pkf.pick_dp_censurado.__kwdefaults__["snr_min"] == 0.0


def test_morlet_se_calibra_para_cada_ancho_usado():
    from rutas_bench import CACHE

    path = CACHE / "snr_min_real.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert set(data["morlet_by_n_cycles"]) == {"4", "6", "8", "10"}
    assert data["transforms"]["cwt_morlet"] == data["morlet_by_n_cycles"]["6"]


if __name__ == "__main__":
    test_cobertura_es_restriccion_no_score()
    test_soporte_limita_umbral_si_es_mas_conservador()
    test_umbral_trivial_se_codifica_como_desactivado()
    test_dp_censurado_no_hereda_el_umbral_sintetico()
    test_morlet_se_calibra_para_cada_ancho_usado()
    print("OK 5 regresiones anti-sesgo de calibracion SNR")
