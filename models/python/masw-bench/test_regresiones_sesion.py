"""Regresiones pequenas para los arreglos que cerraron la sesion recuperada."""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np

import combinatoria as cb
import inversion as inv
import pipeline as pl


def _curva_sintetica():
    f = np.arange(8.0, 20.5, 0.5)
    c = inv.curva_teorica(np.array([2.06, 2.09]),
                          np.array([80.0, 150.0, 190.0]), f)
    return f, c


def test_h_fijas_valida_y_trazable():
    f, c = _curva_sintetica()
    h = np.array([2.06, 2.09])
    r = inv.invertir(f, c, h_fijas=h, monotono=True,
                     maxiter=2, popsize=5, seed=0)
    assert r["ok"]
    assert np.allclose(r["h"], h)
    assert np.allclose(r["h_fijas"], h)
    assert "opt_success" in r and "opt_message" in r


def test_h_fijas_rechaza_geometria_invalida():
    f, c = _curva_sintetica()
    for h in (np.array([]), np.array([np.nan]), np.array([-1.0, 2.0]),
              np.array([20.0])):
        try:
            inv.invertir(f, c, h_fijas=h, z_max=10.0, maxiter=1, popsize=5)
        except ValueError:
            continue
        raise AssertionError("h_fijas invalida aceptada: %r" % h)


def test_nu_por_capa():
    f, c = _curva_sintetica()
    r = inv.invertir(f, c, h_fijas=np.array([2.06, 2.09]),
                     nu=np.array([0.25, 0.35, 0.49]),
                     maxiter=2, popsize=5, seed=0)
    assert r["ok"]
    assert np.allclose(r["nu"], [0.25, 0.35, 0.49])
    try:
        inv.invertir(f, c, h_fijas=np.array([2.06, 2.09]),
                     nu=np.array([0.25, 0.35]), maxiter=1, popsize=5)
    except ValueError:
        pass
    else:
        raise AssertionError("nu con largo distinto de n_capas fue aceptado")


def test_registro_reanuda_sin_sobrescribir():
    tag = "_smoke_resume_%d" % os.getpid()
    p = cb.CACHE / ("experimentos_%s.csv" % tag)
    try:
        a = cb.Registro(tag)
        a.agregar({"familia": "a", "config_base_id": "a_1", "stack": "mean",
                   "score": 1.0, "estado": "ok", "error": ""})
        b = cb.Registro(tag, reanudar=True)
        assert len(b.filas) == 1
        b.agregar({"familia": "b", "config_base_id": "b_1", "stack": "mean",
                   "score": 2.0, "estado": "ok", "error": ""})
        c = cb.Registro(tag, reanudar=True)
        assert len(c.filas) == 2
        assert {f["familia"] for f in c.filas} == {"a", "b"}
    finally:
        p.unlink(missing_ok=True)
        Path(str(p) + ".tmp").unlink(missing_ok=True)


def test_parametros_picker_llegan_a_la_puerta_unica():
    vistos = {}

    def falso(A, fgrid, cgrid, mask=None, **kw):
        vistos.update(kw)
        return np.zeros(len(fgrid))

    pl.PICKERS["_test_params"] = falso
    try:
        cfg = {"picker": "_test_params",
               "picker_params": '{"snr_min": 1.28}',
               "picker_param_beta": "0.1"}
        pl.aplicar_picker(np.ones((pl.FG.size, pl.CG.size)), cfg, pl.RES)
        assert vistos == {"snr_min": 1.28, "beta": 0.1}
        vistos.clear()
        pl.aplicar_picker(np.ones((pl.FG.size, pl.CG.size)),
                          {"picker": "_test_params", "picker_params": np.nan,
                           "picker_param_q_c": "0.05"}, pl.RES)
        assert vistos == {"q_c": 0.05}
    finally:
        pl.PICKERS.pop("_test_params", None)


if __name__ == "__main__":
    test_h_fijas_valida_y_trazable()
    print("OK h_fijas valida, acotada y trazable")
    test_h_fijas_rechaza_geometria_invalida()
    print("OK h_fijas rechaza NaN, negativos y fuera de soporte")
    test_nu_por_capa()
    print("OK nu escalar o por capa, con validacion de longitud")
    test_registro_reanuda_sin_sobrescribir()
    print("OK Registro reanuda sin sobrescribir filas")
    test_parametros_picker_llegan_a_la_puerta_unica()
    print("OK parametros Q/R/SNR llegan al picker por una puerta unica")
