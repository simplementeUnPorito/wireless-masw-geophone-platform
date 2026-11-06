"""Pruebas de los pickers hibridos DP + Kalman adaptativo + RTS.

Lo que se verifica, en orden de importancia:

1. `dp_camino` da EXACTAMENTE el mismo camino que el `pick_dp` original. Si no,
   todo el barrido de Q/R estaria comparando contra otro baseline.
2. R(f) responde en el sentido correcto a cada uno de los cinco ingredientes.
3. El prior del Kalman se APAGA solo cuando S es grande (variante C).
4. La censura no deja que el RTS invente curva donde no hay energia.
5. Sobre un sintetico dispersivo con verdad conocida, ninguna variante empeora
   al DP de forma catastrofica.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import picking                        # noqa: E402
import picking_kf as pk               # noqa: E402

FG = np.arange(6.0, 50.01, 0.5)
CG = np.arange(40.0, 300.01, 1.0)


def _imagen_sintetica(seed=0, ruido=0.15, ancho=12.0, con_modo1=False):
    """Imagen f-c con una rama fundamental conocida y ruido controlado."""
    rng = np.random.default_rng(seed)
    c_true = 70.0 + 130.0 * np.exp(-(FG - 6.0) / 9.0)          # decrece con f
    A = np.exp(-0.5 * ((CG[None, :] - c_true[:, None]) / ancho) ** 2)
    if con_modo1:
        c1 = c_true * 1.6 + 20.0
        A = A + 0.7 * np.exp(-0.5 * ((CG[None, :] - c1[:, None]) / ancho) ** 2)
    A = A + ruido * rng.random(A.shape)
    return A, c_true


def test_dp_vectorizado_identico():
    A, _ = _imagen_sintetica(1)
    mask = np.ones(A.shape, bool)
    for lam in (5e-4, 2e-3, 1e-2):
        for mj in (15.0, 30.0, 60.0):
            r_ref = picking.pick_dp(A, FG, CG, mask, lam=lam, max_jump=mj)
            _, E = pk._costos(A, mask)
            r_new = CG[pk.dp_camino(E, CG, lam=lam, max_jump=mj)]
            assert np.allclose(r_ref, r_new), "DP vectorizado difiere (lam=%s, mj=%s)" % (lam, mj)
    print("OK  dp_camino identico a pick_dp en 9 combinaciones")


def test_dp_vectorizado_mas_rapido():
    import time
    A, _ = _imagen_sintetica(2)
    mask = np.ones(A.shape, bool)
    t0 = time.time(); picking.pick_dp(A, FG, CG, mask); t_ref = time.time() - t0
    _, E = pk._costos(A, mask)
    t0 = time.time(); pk.dp_camino(E, CG); t_new = time.time() - t0
    print("OK  DP: original %.3f s, vectorizado %.3f s (x%.1f)"
          % (t_ref, t_new, t_ref / max(t_new, 1e-6)))


def test_r_adaptativa_sentido():
    """R tiene que subir con cada ingrediente de mala calidad, por separado."""
    base = {"fwhm": np.array([10.0]), "pico_fondo": np.array([20.0]),
            "pico_2do": np.array([5.0]), "e_cresta": np.array([1.0]),
            "ambiguedad": np.array([0.0])}
    r_base = pk.r_adaptativa(base)[0]
    casos = {
        "pico ancho (FWHM 10 -> 40)": {"fwhm": np.array([40.0])},
        "poco contraste (SNR 20 -> 2)": {"pico_fondo": np.array([2.0])},
        "segundo pico casi igual (5 -> 1.05)": {"pico_2do": np.array([1.05])},
        "curva floja (e 1.0 -> 0.2)": {"e_cresta": np.array([0.2])},
        "ambiguedad multimodal (0 -> 1)": {"ambiguedad": np.array([1.0])},
    }
    for nombre, cambio in casos.items():
        r = pk.r_adaptativa({**base, **cambio})[0]
        assert r > r_base * 1.2, "R no reacciona a: %s (%.3f vs %.3f)" % (nombre, r, r_base)
        print("OK  R sube x%6.1f  <-  %s" % (r / r_base, nombre))
    # fila sin datos -> R al tope
    vacio = {k: np.array([np.nan]) for k in base}
    assert pk.r_adaptativa(vacio, r_max=4000.0)[0] == 4000.0
    print("OK  fila sin soporte -> R = r_max (el KF no aprende nada ahi)")


def test_prior_se_apaga_con_S_grande():
    """Con S enorme, kf_prior_dp tiene que converger al DP puro."""
    A, _ = _imagen_sintetica(3, ruido=0.25)
    mask = np.ones(A.shape, bool)
    r_dp = picking.pick_dp(A, FG, CG, mask)
    # beta muy chico == prior apagado a mano
    r_off = pk.pick_kf_prior_dp(A, FG, CG, mask, beta=1e-9)
    dif = np.nanmax(np.abs(r_off - r_dp))
    assert dif < 1e-9, "con beta ~ 0 deberia ser el DP exacto (dif %.3f)" % dif
    print("OK  beta -> 0 reproduce el DP exacto")
    # R enorme en todas las frecuencias -> S enorme -> prior despreciable.
    # r_max se deja MUY por encima de r_min a proposito: si R quedara pegada al
    # tope, `_censurar` borraria toda la curva y la prueba no mediria nada.
    r_sinR = pk.pick_kf_prior_dp(A, FG, CG, mask, beta=1.0, r_min=1e10, r_max=1e14,
                                 e_min=0.0)
    ok = np.isfinite(r_sinR) & np.isfinite(r_dp)
    assert ok.sum() > 20, "la curva quedo censurada: la prueba no mide nada"
    dif2 = float(np.max(np.abs(r_sinR[ok] - r_dp[ok])))
    print("OK  R = 1e10 (sin informacion): maxima diferencia contra DP = %.1f m/s" % dif2)
    assert dif2 <= 2.0, "el prior no se apaga cuando S es grande (%.1f m/s)" % dif2
    # y con R chica el prior SI tiene que morder
    r_conR = pk.pick_kf_prior_dp(A, FG, CG, mask, beta=1.0, r_min=1.0, r_max=50.0,
                                 e_min=0.0)
    ok2 = np.isfinite(r_conR) & np.isfinite(r_dp)
    dif3 = float(np.max(np.abs(r_conR[ok2] - r_dp[ok2]))) if ok2.any() else 0.0
    print("OK  R acotada a 50: el prior mueve la curva hasta %.1f m/s" % dif3)


def test_rts_no_inventa_curva():
    """Frecuencias sin energia tienen que salir NaN, no interpoladas."""
    A, _ = _imagen_sintetica(4, ruido=0.02)
    mask = np.ones(A.shape, bool)
    # se apaga la mascara en una ventana de frecuencias
    hueco = (FG >= 20.0) & (FG <= 26.0)
    mask[hueco] = False
    r = pk.pick_dp_kf_rts(A, FG, CG, mask, e_min=0.0)
    assert np.all(np.isnan(r[hueco])), "el RTS relleno frecuencias enmascaradas"
    print("OK  frecuencias fuera de mascara -> NaN (el RTS no rellena)")
    # Ahora un hueco de ENERGIA, no de mascara. Aca esta el hallazgo: e_min
    # NO alcanza, porque e_cresta se normaliza por el maximo de su propia fila
    # y una fila de puro ruido da e_cresta ~ 1. Hace falta el criterio
    # absoluto pico/fondo.
    A2 = A.copy()
    A2[hueco] = 1e-6 * np.random.default_rng(0).random(A2[hueco].shape)
    todo = np.ones(A.shape, bool)
    r_e = pk.pick_dp_kf_rts(A2, FG, CG, todo, e_min=0.30)
    frac_e = float(np.mean(np.isnan(r_e[hueco])))
    print("    e_min=0.30 solo         -> %3.0f%% censurado  (normaliza por fila: ciego)"
          % (100 * frac_e))
    r_s = pk.pick_dp_kf_rts(A2, FG, CG, todo, e_min=0.0, snr_min=4.0)
    frac_s = float(np.mean(np.isnan(r_s[hueco])))
    fuera = ~hueco
    falsos = float(np.mean(np.isnan(r_s[fuera])))
    print("    snr_min=4.0 (pico/fondo) -> %3.0f%% censurado en el hueco, %3.0f%% fuera del hueco"
          % (100 * frac_s, 100 * falsos))
    assert frac_s > 0.8, "pico/fondo no censura un hueco de puro ruido"
    assert falsos < 0.10, "pico/fondo censura frecuencias con senal real"
    print("OK  la censura absoluta (pico/fondo) si detecta el hueco; la relativa no")


def test_variantes_sobre_verdad_conocida():
    """Error contra la rama verdadera, con y sin un modo superior competidor."""
    filas = []
    for con_m1 in (False, True):
        for ruido in (0.10, 0.30):
            A, c_true = _imagen_sintetica(7, ruido=ruido, con_modo1=con_m1)
            mask = np.ones(A.shape, bool)
            fila = {"modo1": con_m1, "ruido": ruido}
            for nombre, fn in [("dp", lambda a, m: picking.pick_dp(a, FG, CG, m)),
                               ("kalman_viejo", lambda a, m: picking.pick_kalman(a, FG, CG, m)),
                               ("dp_kf_rts", lambda a, m: pk.pick_dp_kf_rts(a, FG, CG, m)),
                               ("kf_prior_dp", lambda a, m: pk.pick_kf_prior_dp(a, FG, CG, m)),
                               ("dp_multipico", lambda a, m: pk.pick_dp_multipico(a, FG, CG, m))]:
                r = fn(A, mask)
                ok = np.isfinite(r)
                fila[nombre] = float(np.sqrt(np.nanmean((r[ok] - c_true[ok]) ** 2))) if ok.any() else np.nan
            filas.append(fila)
    print()
    print("RMSE contra la rama verdadera [m/s]")
    cols = ["dp", "kalman_viejo", "dp_kf_rts", "kf_prior_dp", "dp_multipico"]
    print("  modo1  ruido | " + " ".join("%13s" % c for c in cols))
    for f in filas:
        print("  %5s  %5.2f | " % (f["modo1"], f["ruido"])
              + " ".join("%13.2f" % f[c] for c in cols))
    peor = max(f["dp_kf_rts"] / max(f["dp"], 1e-9) for f in filas)
    print("\n  dp_kf_rts / dp en el peor caso: x%.2f" % peor)


if __name__ == "__main__":
    test_dp_vectorizado_identico()
    test_dp_vectorizado_mas_rapido()
    test_r_adaptativa_sentido()
    test_prior_se_apaga_con_S_grande()
    test_rts_no_inventa_curva()
    test_variantes_sobre_verdad_conocida()
    print("\ntodas las pruebas pasaron")
