"""Pickers hibridos DP + Kalman adaptativo + RTS.

El picker Kalman que ya estaba en `picking.py` mide la velocidad tomando el
pico local mas CERCANO a la prediccion, con una R constante. Eso tiene dos
problemas medidos (HALLAZGOS 5-ter): sigue menos los maximos reales de la
imagen que el DP (energia_curva 0,665 contra 0,742) y su bootstrap sale
excelente porque devuelve casi siempre la misma curva suave con relativa
independencia del dato. Estabilidad falsa.

Aca se implementan cuatro variantes que atacan eso:

  A) `dp`                baseline, en picking.py. No se toca.
  B) `dp_kf_rts`         DP obtiene c(f); el KF la toma como OBSERVACION con
                         una R(f) ADAPTATIVA construida desde la calidad de la
                         cresta en cada frecuencia; despues suaviza el RTS.
  C) `kf_prior_dp`       el KF predice c_hat(f) y su covarianza S(f); el DP se
                         corre de nuevo con la penalizacion (c-c_hat)^2/S
                         sumada al costo. Con S grande el prior desaparece
                         solo, sin necesidad de apagarlo a mano.
  D) `dp_multipico`      se detectan varios picos por frecuencia y el camino se
                         busca sobre ese trellis reducido combinando energia,
                         continuidad e innovacion de Kalman.

LA REGLA QUE NO SE NEGOCIA
--------------------------
El RTS suaviza pero NO puede mover la curva a frecuencias donde no hay energia.
Si en una frecuencia la cresta no tiene soporte, la salida es NaN, no una
extrapolacion suave. Por eso todas las variantes pasan por `_censurar`, que
borra los puntos cuya energia normalizada sobre la curva cae por debajo de
`e_min` o cuya R quedo pegada a Rmax. Sin esa censura estas variantes ganan
`boot_std` exactamente igual que el Kalman viejo: inventando curva.

R(f) ADAPTATIVA
---------------
La varianza de la posicion de un pico se comporta como

    sigma_c^2 ~ (FWHM / 2,355)^2 / SNR

o sea: pico ancho y poco contraste, medicion mala. A eso se le suman dos
factores de ambiguedad multiplicativos:

    f_sep  = 1 + alpha_sep  / max(pico/segundo_pico - 1, eps)
    f_ener = 1 + alpha_ener * (1 - e_cresta) / max(e_cresta, eps)

El primero explota cuando hay un segundo modo casi tan fuerte como el elegido
(pico/segundo -> 1). El segundo explota cuando el punto elegido tiene poca
amplitud respecto del maximo de su fila, que es justo el caso de la curva que
"flota" sobre la imagen. R queda acotada a [Rmin, Rmax].
"""
from __future__ import annotations

import numpy as np

from picking import detect_peaks, pick_dp, pick_simple

_EPS = 1e-30
_INF = 1e6


# --------------------------------------------------------------------------
# calidad de la cresta, frecuencia por frecuencia
# --------------------------------------------------------------------------
def metricas_fila(A, fgrid, cgrid, mask=None, curva=None):
    """Por cada frecuencia: calidad local de la cresta.

    Son las versiones POR FILA de las que `metrics.image_metrics` calcula
    globalmente (mediana sobre la banda). Devuelve un dict de arrays de largo
    len(fgrid), con NaN donde la fila no tiene nada dentro de la mascara.

    `curva` es opcional: si se da, `e_cresta` se evalua sobre ESA curva (que es
    lo que importa para juzgar el picker); si no, sobre el maximo de la fila.
    """
    A = np.clip(np.asarray(A, float), 0, None)
    n_f, n_c = A.shape
    dc = float(cgrid[1] - cgrid[0])
    out = {k: np.full(n_f, np.nan) for k in
           ("pico_fondo", "pico_2do", "fwhm", "e_cresta", "ambiguedad", "n_picos")}
    for i in range(n_f):
        fila = A[i]
        val = np.ones(n_c, bool) if mask is None else np.asarray(mask[i], bool)
        val = val & np.isfinite(fila)
        if not val.any() or fila[val].max() <= 0:
            continue
        mx_fila = float(fila.max())                     # maximo de la fila COMPLETA
        row = np.where(val, fila, 0.0)
        pk = float(row.max())
        if pk <= 0:
            continue
        i_pk = int(np.argmax(row))
        rown = row / pk                                 # normalizada dentro de la mascara
        fondo = float(np.median(row[val]))
        out["pico_fondo"][i] = pk / max(fondo, _EPS)
        # ancho a media altura del lobulo que contiene al pico
        media = rown >= 0.5
        a = b = i_pk
        while a > 0 and media[a - 1]:
            a -= 1
        while b < n_c - 1 and media[b + 1]:
            b += 1
        out["fwhm"][i] = (b - a + 1) * dc
        fuera = row.copy()
        fuera[a:b + 1] = 0.0
        out["pico_2do"][i] = pk / max(float(fuera.max()), _EPS)
        # picos significativos: ambiguedad multimodal
        picos = detect_peaks(row, cgrid, min_rel=0.35, max_peaks=8)
        picos = picos[val[picos]] if picos.size else picos
        out["n_picos"][i] = float(picos.size)
        if picos.size >= 2:
            amps = np.sort(row[picos])[::-1] / pk
            # entropia normalizada de las amplitudes de los picos: 0 = un solo
            # pico domina, 1 = todos iguales (ambiguedad maxima)
            p = amps / max(amps.sum(), _EPS)
            out["ambiguedad"][i] = float(-(p * np.log(p + _EPS)).sum() / np.log(p.size))
        else:
            out["ambiguedad"][i] = 0.0
        # energia SOBRE la curva, normalizada por el maximo de la fila completa.
        # Se normaliza por la fila COMPLETA a proposito: si un picker elige un
        # punto flojo porque el maximo real cae fuera de la mascara, tiene que
        # notarse.
        if curva is not None and np.isfinite(curva[i]):
            j = int(np.argmin(np.abs(cgrid - curva[i])))
            out["e_cresta"][i] = float(fila[j]) / max(mx_fila, _EPS)
        else:
            out["e_cresta"][i] = pk / max(mx_fila, _EPS)
    return out


def r_adaptativa(q, *, r0=1.0, r_min=1.0, r_max=4000.0,
                 alpha_sep=1.0, alpha_ener=2.0, alpha_amb=1.0):
    """R(f) a partir de las metricas por fila. Devuelve varianza en (m/s)^2.

    R chica donde la cresta es fuerte, angosta y sin competencia; R grande
    donde es ancha, floja o ambigua. Los NaN (fila sin soporte) salen como
    `r_max`: el KF no aprende nada ahi, que es exactamente lo correcto.
    """
    fwhm = np.asarray(q["fwhm"], float)
    snr = np.asarray(q["pico_fondo"], float)
    sep = np.asarray(q["pico_2do"], float)
    ener = np.asarray(q["e_cresta"], float)
    amb = np.asarray(q["ambiguedad"], float)

    sigma = np.where(np.isfinite(fwhm), fwhm / 2.355, np.nan)
    base = sigma ** 2 / np.maximum(snr - 1.0, 0.05)
    f_sep = 1.0 + alpha_sep / np.maximum(sep - 1.0, 0.05)
    f_ener = 1.0 + alpha_ener * (1.0 - np.clip(ener, 0, 1)) / np.maximum(np.clip(ener, 0, 1), 0.05)
    f_amb = 1.0 + alpha_amb * np.clip(amb, 0, 1)

    R = float(r0) * base * f_sep * f_ener * f_amb
    R = np.where(np.isfinite(R), R, np.inf)
    return np.clip(R, float(r_min), float(r_max))


# --------------------------------------------------------------------------
# Kalman [c, dc/df] + RTS, con R por frecuencia
# --------------------------------------------------------------------------
def kf_rts_curva(z, fgrid, R, *, q_c=0.5, q_slope=0.05, suavizar=True,
                 p0_c=1e4, p0_s=1e2):
    """Filtro + suavizador sobre una curva c(f) ya extraida.

    Estado x = [c, dc/df]. Transicion c_{k+1} = c_k + (dc/df)*df.
    Q se arma con el modelo de aceleracion blanca continua sobre `q_slope`,
    mas un termino directo `q_c` sobre la posicion:

        Q = [[q_c*df + q_slope*df^3/3,  q_slope*df^2/2],
             [q_slope*df^2/2,           q_slope*df    ]]

    `z` con NaN significa medicion ausente: el filtro predice y no actualiza.
    Devuelve (c_suavizada, dcdf, S_pred, P_c) donde S_pred es la covarianza de
    la innovacion en cada frecuencia (la que necesita el prior del DP).
    """
    z = np.asarray(z, float)
    n = z.size
    df = float(np.median(np.diff(fgrid)))
    F = np.array([[1.0, df], [0.0, 1.0]])
    Q = np.array([[q_c * df + q_slope * df ** 3 / 3.0, q_slope * df ** 2 / 2.0],
                  [q_slope * df ** 2 / 2.0, q_slope * df]])
    H = np.array([[1.0, 0.0]])
    I2 = np.eye(2)

    fin = np.where(np.isfinite(z))[0]
    if fin.size < 3:
        return (np.full(n, np.nan), np.full(n, np.nan),
                np.full(n, np.inf), np.full(n, np.inf))
    # arranque: primera medicion valida y pendiente por diferencias finitas
    i0 = int(fin[0])
    if fin.size >= 2:
        pend = (z[fin[1]] - z[fin[0]]) / max((fgrid[fin[1]] - fgrid[fin[0]]), 1e-9)
    else:
        pend = 0.0
    x = np.array([z[i0], pend])
    P = np.diag([float(p0_c), float(p0_s)])

    xf = np.zeros((n, 2)); Pf = np.zeros((n, 2, 2))
    xp = np.zeros((n, 2)); Pp = np.zeros((n, 2, 2))
    Sp = np.full(n, np.inf)
    for i in range(n):
        if i > 0:
            x = F @ x
            P = F @ P @ F.T + Q
        xp[i] = x; Pp[i] = P
        Ri = float(R[i]) if np.isfinite(R[i]) else np.inf
        Si = float(P[0, 0] + Ri)
        Sp[i] = Si
        if np.isfinite(z[i]) and np.isfinite(Ri):
            K = (P @ H.T / max(Si, _EPS)).ravel()
            x = x + K * (z[i] - x[0])
            J = I2 - np.outer(K, H.ravel())
            P = J @ P @ J.T + Ri * np.outer(K, K)      # Joseph: mantiene P >= 0
        P = 0.5 * (P + P.T)
        xf[i] = x; Pf[i] = P

    if not suavizar:
        return xf[:, 0], xf[:, 1], Sp, Pf[:, 0, 0]

    xs = xf.copy(); Ps = Pf.copy()
    for i in range(n - 2, -1, -1):
        try:
            C = np.linalg.solve(Pp[i + 1], F @ Pf[i]).T
        except np.linalg.LinAlgError:
            C = Pf[i] @ F.T @ np.linalg.pinv(Pp[i + 1])
        xs[i] = xf[i] + C @ (xs[i + 1] - xp[i + 1])
        Ps[i] = Pf[i] + C @ (Ps[i + 1] - Pp[i + 1]) @ C.T
    return xs[:, 0], xs[:, 1], Sp, Ps[:, 0, 0]


# --------------------------------------------------------------------------
# DP vectorizado, con costo extra opcional
# --------------------------------------------------------------------------
def dp_camino(E, cgrid, *, lam=2e-3, max_jump=30.0, extra=None):
    """Camino de costo minimo. `E` es (n_f, n_c) de costos por nodo.

    Version vectorizada del DP de picking.py: la grilla de c es uniforme, asi
    que la penalizacion de salto solo depende del DESPLAZAMIENTO y es la misma
    para toda la fila. Eso permite resolver cada fila con una ventana
    deslizante en vez de un bucle sobre las 261 velocidades. El resultado es
    identico al del DP original (se verifica en test_picking_kf.py); importa
    porque el barrido de Q/R corre el DP cientos de veces.
    """
    E = np.array(E, float, copy=True)
    if extra is not None:
        E = E + np.asarray(extra, float)
    n_f, n_c = E.shape
    dc = float(cgrid[1] - cgrid[0])
    w = max(1, int(max_jump / dc))
    pen = lam * (np.arange(-w, w + 1) * dc) ** 2         # (2w+1,)

    cost = np.full((n_f, n_c), np.inf)
    back = np.zeros((n_f, n_c), np.int32)
    cost[0] = E[0]
    idx0 = np.arange(n_c)
    for i in range(1, n_f):
        prev = np.concatenate([np.full(w, np.inf), cost[i - 1], np.full(w, np.inf)])
        # ventana (n_c, 2w+1): fila j = cost[i-1, j-w .. j+w]
        vent = np.lib.stride_tricks.sliding_window_view(prev, 2 * w + 1)
        tot = vent + pen[::-1][None, :]
        # pen es simetrica, el reverso no cambia nada, pero deja explicito que
        # la columna k corresponde al desplazamiento (k - w)
        k = np.argmin(tot, axis=1)
        cost[i] = tot[idx0, k] + E[i]
        back[i] = np.clip(idx0 + (k - w), 0, n_c - 1)
    path = np.zeros(n_f, np.int32)
    path[-1] = int(np.argmin(cost[-1]))
    for i in range(n_f - 1, 0, -1):
        path[i - 1] = back[i, path[i]]
    return path


def _costos(A, mask):
    """Costo por nodo = -log(amplitud), con los nodos fuera de mascara al tope."""
    M = np.where(mask, np.clip(A, 0, None), -np.inf) if mask is not None else np.clip(A, 0, None)
    E = -np.log(np.clip(M, 1e-30, None))
    E[~np.isfinite(E)] = _INF
    E[M == -np.inf] = _INF
    return M, E


def _censurar(r, M, q, *, e_min=0.0, snr_min=0.0, R=None, r_max=None):
    """Borra los puntos sin soporte real.

    - filas enteramente fuera de la mascara -> NaN (igual que el DP);
    - energia RELATIVA sobre la curva por debajo de `e_min` -> NaN;
    - contraste pico/fondo de la fila por debajo de `snr_min` -> NaN;
    - R pegada al tope (el filtro no midio nada ahi) -> NaN.

    Es lo que impide que el RTS "rellene" frecuencias sin energia y consiga un
    bootstrap excelente inventando curva.

    POR QUE HACEN FALTA LOS DOS CRITERIOS
    -------------------------------------
    `e_cresta` esta normalizada por el maximo de SU PROPIA FILA, asi que mide
    "el picker eligio el maximo de esta fila o un punto flojo", no "esta fila
    tiene algo". Una fila de puro ruido tiene e_cresta ~ 1 si el picker cae
    sobre su maximo: la prueba `test_rts_no_inventa_curva` lo detecto con un
    hueco de amplitud 1e-6, que e_min NO censuraba.

    Lo absoluto tiene que ser `pico_fondo` = pico / mediana de la fila, que es
    invariante de escala pero SI distingue ruido de cresta: ruido uniforme da
    ~2, una rama coherente da 10 a 100. No se usa el maximo GLOBAL de la imagen
    como referencia a proposito: las filas de baja frecuencia son legitimamente
    mas debiles, y censurarlas por eso sesgaria contra la unica banda que
    aporta profundidad.
    """
    r = np.asarray(r, float).copy()
    r[M.max(axis=1) == -np.inf] = np.nan
    if q is not None:
        if e_min > 0:
            e = np.asarray(q["e_cresta"], float)
            r[np.isfinite(e) & (e < float(e_min))] = np.nan
        if snr_min > 0:
            s = np.asarray(q["pico_fondo"], float)
            r[~np.isfinite(s) | (s < float(snr_min))] = np.nan
    if R is not None and r_max is not None:
        r[np.asarray(R, float) >= 0.999 * float(r_max)] = np.nan
    return r


# --------------------------------------------------------------------------
# B) DP -> Kalman adaptativo -> RTS
# --------------------------------------------------------------------------
def pick_dp_kf_rts(A, fgrid, cgrid, mask=None, *,
                   lam=2e-3, max_jump=30.0,
                   q_c=0.5, q_slope=0.05,
                   r0=1.0, r_min=1.0, r_max=4000.0,
                   alpha_sep=1.0, alpha_ener=2.0, alpha_amb=1.0,
                   e_min=0.0, snr_min=0.0, rts=True, **kw):
    """DP obtiene c(f); el KF la filtra con R(f) adaptativa; el RTS suaviza."""
    M, _ = _costos(A, mask)
    z = pick_dp(A, fgrid, cgrid, mask, lam=lam, max_jump=max_jump)
    q = metricas_fila(A, fgrid, cgrid, mask, curva=z)
    R = r_adaptativa(q, r0=r0, r_min=r_min, r_max=r_max,
                     alpha_sep=alpha_sep, alpha_ener=alpha_ener, alpha_amb=alpha_amb)
    c, _dc, _S, _P = kf_rts_curva(z, fgrid, R, q_c=q_c, q_slope=q_slope, suavizar=rts)
    return _censurar(c, M, q, e_min=e_min, snr_min=snr_min, R=R, r_max=r_max)


# --------------------------------------------------------------------------
# C) Kalman-prior DP
# --------------------------------------------------------------------------
def pick_kf_prior_dp(A, fgrid, cgrid, mask=None, *,
                     lam=2e-3, max_jump=30.0,
                     q_c=0.5, q_slope=0.05,
                     r0=1.0, r_min=1.0, r_max=4000.0,
                     alpha_sep=1.0, alpha_ener=2.0, alpha_amb=1.0,
                     beta=1.0, e_min=0.0, snr_min=0.0, **kw):
    """Segunda pasada de DP con el prior del Kalman sumado al costo.

    El termino que se agrega en cada nodo es

        beta * (c_j - c_hat_i)^2 / S_i

    con c_hat y S la prediccion CAUSAL del filtro (sin RTS: usar la suavizada
    seria mirar el futuro dos veces y el prior dejaria de ser un prior). Donde
    S es grande el termino tiende a cero solo: el prior se apaga en las
    frecuencias donde el filtro no sabe nada, que es la propiedad que se pedia.
    """
    M, E = _costos(A, mask)
    z = pick_dp(A, fgrid, cgrid, mask, lam=lam, max_jump=max_jump)
    q = metricas_fila(A, fgrid, cgrid, mask, curva=z)
    R = r_adaptativa(q, r0=r0, r_min=r_min, r_max=r_max,
                     alpha_sep=alpha_sep, alpha_ener=alpha_ener, alpha_amb=alpha_amb)
    c_hat, _dc, S, _P = kf_rts_curva(z, fgrid, R, q_c=q_c, q_slope=q_slope, suavizar=False)
    d = cgrid[None, :] - np.asarray(c_hat, float)[:, None]
    Sm = np.asarray(S, float)[:, None]
    extra = float(beta) * d ** 2 / np.maximum(Sm, _EPS)
    extra[~np.isfinite(extra)] = 0.0
    # normalizacion: E es -log(amplitud), de orden 1-30. El prior se escala para
    # que su valor tipico sea comparable y beta se interprete como "cuantas
    # unidades de -log(amplitud) vale una sigma de desvio del prior".
    extra = np.clip(extra, 0.0, 50.0)
    path = dp_camino(E, cgrid, lam=lam, max_jump=max_jump, extra=extra)
    r = cgrid[path].astype(float)
    q2 = metricas_fila(A, fgrid, cgrid, mask, curva=r)
    return _censurar(r, M, q2, e_min=e_min, snr_min=snr_min, R=R, r_max=r_max)


# --------------------------------------------------------------------------
# D) DP multi-pico probabilistico
# --------------------------------------------------------------------------
def pick_dp_multipico(A, fgrid, cgrid, mask=None, *,
                      lam=2e-3, max_jump=30.0, max_picos=5, min_rel=0.20,
                      q_c=0.5, q_slope=0.05,
                      r0=1.0, r_min=1.0, r_max=4000.0,
                      alpha_sep=1.0, alpha_ener=2.0, alpha_amb=1.0,
                      beta=1.0, w_ener=1.0, e_min=0.0, snr_min=0.0, **kw):
    """Camino optimo sobre un trellis de PICOS, no sobre la grilla entera.

    Costo de nodo   = w_ener * (-log(amplitud normalizada))
    Costo de arista = lam * (dc)^2, con |dc| <= max_jump
    Prior           = beta * (c - c_hat)^2 / S, del Kalman causal

    Trabajar sobre picos en vez de sobre las 261 velocidades tiene una razon
    fisica: entre picos no hay nada que elegir, y la grilla completa deja que
    el camino se deslice por el flanco de un lobulo pagando poca energia.
    """
    M, _ = _costos(A, mask)
    n_f = fgrid.size
    z0 = pick_dp(A, fgrid, cgrid, mask, lam=lam, max_jump=max_jump)
    q0 = metricas_fila(A, fgrid, cgrid, mask, curva=z0)
    R = r_adaptativa(q0, r0=r0, r_min=r_min, r_max=r_max,
                     alpha_sep=alpha_sep, alpha_ener=alpha_ener, alpha_amb=alpha_amb)
    c_hat, _dc, S, _P = kf_rts_curva(z0, fgrid, R, q_c=q_c, q_slope=q_slope, suavizar=False)

    Aq = np.clip(np.asarray(A, float), 0, None)
    filas = []                       # lista de (indices_c, costo_nodo)
    for i in range(n_f):
        val = np.ones(cgrid.size, bool) if mask is None else np.asarray(mask[i], bool)
        row = np.where(val & np.isfinite(Aq[i]), Aq[i], 0.0)
        if row.max() <= 0:
            filas.append((np.array([], int), np.array([])))
            continue
        pk = detect_peaks(row, cgrid, min_rel=min_rel, max_peaks=int(max_picos))
        pk = pk[val[pk]] if pk.size else pk
        if pk.size == 0:
            pk = np.array([int(np.argmax(row))])
        amp = row[pk] / max(float(row.max()), _EPS)
        cn = float(w_ener) * (-np.log(np.clip(amp, 1e-6, None)))
        if np.isfinite(c_hat[i]) and np.isfinite(S[i]):
            pr = float(beta) * (cgrid[pk] - c_hat[i]) ** 2 / max(float(S[i]), _EPS)
            cn = cn + np.clip(pr, 0.0, 50.0)
        filas.append((pk, cn))

    activas = [i for i, (pk, _) in enumerate(filas) if pk.size]
    if len(activas) < 4:
        return np.full(n_f, np.nan)
    coste = {}
    padre = {}
    i0 = activas[0]
    coste[i0] = filas[i0][1].copy()
    padre[i0] = -np.ones(filas[i0][0].size, int)
    for a, b in zip(activas[:-1], activas[1:]):
        ca, cb = cgrid[filas[a][0]], cgrid[filas[b][0]]
        d = cb[:, None] - ca[None, :]
        salto = np.abs(d) <= float(max_jump) * max(1, b - a)
        trans = lam * d ** 2 + np.where(salto, 0.0, 1e5)
        tot = coste[a][None, :] + trans
        k = np.argmin(tot, axis=1)
        coste[b] = tot[np.arange(cb.size), k] + filas[b][1]
        padre[b] = k
    r = np.full(n_f, np.nan)
    ult = activas[-1]
    j = int(np.argmin(coste[ult]))
    for i in activas[::-1]:
        r[i] = cgrid[filas[i][0][j]]
        if i != activas[0]:
            j = int(padre[i][j])
    q2 = metricas_fila(A, fgrid, cgrid, mask, curva=r)
    return _censurar(r, M, q2, e_min=e_min, snr_min=snr_min, R=R, r_max=r_max)


# --------------------------------------------------------------------------
# ablacion: DP + censura, SIN Kalman
# --------------------------------------------------------------------------
def pick_dp_censurado(A, fgrid, cgrid, mask=None, *, lam=2e-3, max_jump=30.0,
                      e_min=0.0, snr_min=0.0, **kw):
    """El DP de siempre, pero borrando los puntos sin energia real.

    Existe para AISLAR el efecto. El banco de sinteticos mostro que el DP
    entrega curva en el 100 % de las frecuencias de un hueco donde solo hay
    ruido, mientras que las variantes con censura entregan 0 %. Sin esta
    ablacion no se puede saber si la mejora viene del Kalman o simplemente de
    haber empezado a censurar; y la censura es mucho mas barata que el filtro.

    ``snr_min`` queda desactivado por defecto: 3,0 provenia del banco sintetico
    y sobre Park real borraba el 92 % de la banda. Los valores transportables
    se generan por transformada y parametrizacion efectiva (incluido el numero
    de ciclos Morlet) con ``calibrar_snr_real.py``; exigir que el llamador los
    pase explicitamente evita volver a heredar una escala ajena.
    """
    M, _ = _costos(A, mask)
    r = pick_dp(A, fgrid, cgrid, mask, lam=lam, max_jump=max_jump)
    q = metricas_fila(A, fgrid, cgrid, mask, curva=r)
    return _censurar(r, M, q, e_min=e_min, snr_min=snr_min)


REGISTRY = {
    "dp_censurado": pick_dp_censurado,
    "dp_kf_rts": pick_dp_kf_rts,
    "dp_kf": lambda *a, **k: pick_dp_kf_rts(*a, **{**k, "rts": False}),
    "kf_prior_dp": pick_kf_prior_dp,
    "dp_multipico": pick_dp_multipico,
}


def con_parametros(nombre, **params):
    """Devuelve el picker `nombre` con parametros fijados.

    Se usa en el barrido de Q/R: cada punto de la grilla es un picker distinto
    que entra al pipeline por la interfaz normal (A, fgrid, cgrid, mask).
    """
    fn = REGISTRY[nombre]

    def envuelto(A, fgrid, cgrid, mask=None, **kw):
        return fn(A, fgrid, cgrid, mask, **{**params, **kw})

    envuelto.__name__ = "%s(%s)" % (nombre, ",".join("%s=%s" % kv for kv in sorted(params.items())))
    return envuelto
