"""Inversion de la curva de dispersion a un perfil Vs(z).

El ranking del benchmark NO termina en la imagen de dispersion: una imagen
espectacular que produce un Vs(z) inestable no sirve. Aca se cierra el pipeline.

Directo: `disba` (Thomson-Haskell acelerado) para calcular la curva de
dispersion teorica de un perfil estratificado.
Inverso: evolucion diferencial de scipy sobre los espesores y Vs de N capas,
con Vp y densidad ligados a Vs por relaciones empiricas (no hay informacion en
la curva de Rayleigh para resolverlos por separado).

Modos:
  fundamental  solo el modo 0
  multimodo    modo 0 + modos superiores con peso configurable

EL DESAJUSTE VA EN RELATIVO
---------------------------
Con desajuste absoluto en m/s la inversion recuperaba perfiles muy lejos de la
verdad y aun asi "ajustaba bien": los puntos de baja frecuencia, donde c es
dos o tres veces mayor, se llevan todo el peso y la estructura somera queda
sin restringir. Parecia no-unicidad de la onda superficial y no lo era. Con
desajuste relativo el ajuste mejora, pero eso solo NO alcanza: con 2 % de ruido
y 6 semillas la inversion libre converge de forma consistente a un perfil
equivocado (Vs = 557 m/s en superficie, 107 % de error, CV 26 %). La ambiguedad
rigido-sobre-blando es real en cuanto hay ruido.

Lo que la resuelve es imponer Vs NO DECRECIENTE con la profundidad:

    libre                     error 107,5 %   CV 26,5 %
    Vs monotono (h libres)    error   5,2 %   CV  0,5 %   <- default
    h geometrico              error  73,4 %   CV 95,5 %
    monotono + h geometrico   error  10,6 %   CV  0,0 %

Por eso `monotono` viene activado y `h_geometrico` desactivado. La monotonia es
un SUPUESTO FISICO declarado, no un resultado: si el sitio tuviera una
inversion de velocidad real, la esconderia. Hay que decirlo al reportar.

PROFUNDIDAD CONFIABLE
---------------------
No se premia profundidad sin soporte. La maxima profundidad que se reporta es
la menor entre:
  - lambda_max/2 de la curva efectivamente medida (soporte fisico), y
  - la profundidad donde la incertidumbre de Vs supera un umbral relativo.
Un perfil que baja a 30 m con datos que solo llegan a lambda=12 m no aporta
informacion: por debajo del soporte el resultado lo fija el regularizador, no
la medicion.
"""
from __future__ import annotations

import numpy as np
from scipy.optimize import differential_evolution

_EPS = 1e-12

try:
    from disba import PhaseDispersion
    _TIENE_DISBA = True
except Exception:                                        # pragma: no cover
    _TIENE_DISBA = False


# ------------------------------------------------------- relaciones empiricas
def vp_de_vs(vs, nu=0.35):
    """Vp a partir de Vs y nu escalar o por capa."""
    nu = np.asarray(nu, float)
    nu = np.clip(nu, 0.0, 0.49)
    return np.asarray(vs, float) * np.sqrt(
        (2 - 2 * nu) / np.maximum(1 - 2 * nu, 1e-6)
    )


def rho_de_vp(vp):
    """Densidad por Gardner (rho = 310 * Vp^0.25), en g/cm3 para disba."""
    return 0.31 * np.power(np.maximum(vp, 1.0), 0.25)


def perfil_a_modelo(h, vs, nu=0.35):
    """(espesores [m], vs [m/s]) -> modelo de disba; nu puede ser por capa."""
    vs = np.asarray(vs, float)
    vp = vp_de_vs(vs, nu)
    rho = rho_de_vp(vp)
    h = np.asarray(h, float)
    # disba: filas [espesor, vp, vs, rho] en km, km/s, km/s, g/cm3.
    # La ultima capa es semiespacio: espesor 0.
    thk = np.append(h, 0.0) / 1000.0
    return np.column_stack([thk, vp / 1000.0, vs / 1000.0, rho])


def curva_teorica(h, vs, freqs, *, nu=0.35, modo=0):
    """Velocidad de fase Rayleigh teorica. NaN donde el modo no existe."""
    if not _TIENE_DISBA:
        raise RuntimeError("disba no esta instalado")
    modelo = perfil_a_modelo(h, vs, nu)
    pd = PhaseDispersion(*modelo.T)
    t = 1.0 / np.asarray(freqs, float)[::-1]             # disba pide periodos crecientes
    try:
        cp = pd(t, mode=int(modo), wave="rayleigh")
    except Exception:
        return np.full(len(freqs), np.nan)
    c = np.full(len(freqs), np.nan)
    per = np.asarray(cp.period)
    vel = np.asarray(cp.velocity) * 1000.0
    # Un modo superior puede no existir para un perfil dado: disba devuelve un
    # resultado vacio y hay que salir con NaN, no romper. Es informacion util
    # para el objetivo (la penalizacion por modo inexistente lo castiga).
    if per.size == 0 or vel.size == 0:
        return c
    fs_ = 1.0 / per
    idx = np.argsort(fs_)
    c_interp = np.interp(freqs, fs_[idx], vel[idx], left=np.nan, right=np.nan)
    dentro = (freqs >= fs_.min() - _EPS) & (freqs <= fs_.max() + _EPS)
    c[dentro] = c_interp[dentro]
    return c


# ------------------------------------------------------------------- inversion
def espesores_log(n_capas, z_max, factor=1.5):
    """Espesores crecientes con la profundidad (progresion geometrica).

    La resolucion de la onda superficial cae con la profundidad, asi que capas
    de espesor uniforme desperdician parametros abajo y no alcanzan a
    representar la estructura fina de arriba. Con capas uniformes sobre 25 m y
    4 capas, la capa superior mide 6 m y no puede describir un estrato de 2 m.
    """
    w = factor ** np.arange(n_capas - 1, dtype=float)
    return w / w.sum() * float(z_max)


def _desempaquetar(x, n_capas, z_max, *, monotono=False, h_fijo=None):
    """Vector del optimizador -> (espesores, vs).

    Con `h_fijo` los espesores no se invierten (quedan geometricos) y el
    optimizador solo busca Vs: menos parametros, mucho mas estable.

    Con `monotono` Vs se construye como acumulacion de incrementos positivos,
    o sea no puede decrecer con la profundidad. Es un supuesto fisico fuerte
    que resuelve la ambiguedad de capa rigida sobre blanda; hay que declararlo
    y desactivarlo si se sospecha una inversion de velocidad real.
    """
    if h_fijo is not None:
        h = np.asarray(h_fijo, float)
        vs_raw = x
    else:
        fr = np.abs(x[:n_capas - 1]) + 1e-3
        h = fr / fr.sum() * z_max
        vs_raw = x[n_capas - 1:]
    if monotono:
        vs = np.cumsum(np.abs(vs_raw))
    else:
        vs = np.asarray(vs_raw, float)
    return h, vs


def _misfit(c_obs, c_mod, sigma=None):
    """Desajuste RELATIVO. En absoluto los puntos de baja frecuencia, que
    tienen c mucho mayor, dominan el ajuste y la parte somera queda sin peso."""
    pedidos = np.isfinite(c_obs)
    m = pedidos & np.isfinite(c_mod)
    if m.sum() < 3:
        return 1e6
    if sigma is not None:
        d = (c_obs[m] - c_mod[m]) / np.maximum(np.asarray(sigma, float)[m], 1.0)
    else:
        d = (c_obs[m] - c_mod[m]) / np.maximum(np.abs(c_obs[m]), _EPS)
    # Castiga que el modelo NO PREDIGA puntos que si se pidieron (modo que no
    # existe en ese perfil). El denominador son los puntos pedidos, no el largo
    # del vector: los NaN que uno mismo excluyo antes de invertir no son culpa
    # del modelo, y contarlos inflaba el desajuste por un factor 2,6.
    penal = 1.0 + 2.0 * (1.0 - m.sum() / max(int(pedidos.sum()), 1))
    return float(np.sqrt(np.mean(d ** 2)) * penal)


def rugosidad(vs):
    """Rugosidad relativa del perfil: RMS de la SEGUNDA diferencia de Vs,
    normalizada por el Vs medio.

    Se penaliza la curvatura y no el gradiente a proposito. Penalizar la
    primera diferencia castigaria cualquier contraste de velocidad, que es
    justamente lo que se quiere medir; penalizar la segunda deja pasar un
    gradiente suave y castiga que el perfil oscile capa a capa, que es la forma
    tipica en que la no unicidad se manifiesta.
    """
    vs = np.asarray(vs, float)
    if vs.size < 3:
        return 0.0
    d2 = np.diff(vs, 2)
    return float(np.sqrt(np.mean(d2 ** 2)) / max(np.mean(np.abs(vs)), _EPS))


def invertir(freqs, c_obs, *, n_capas=5, z_max=None, vs_min=40.0, vs_max=600.0,
             nu=0.35, sigma=None, modos=None, pesos_modos=None,
             seed=0, maxiter=60, popsize=18, workers=1, polish=True,
             monotono=True, h_geometrico=False, factor_h=1.5, lam_reg=0.0,
             h_fijas=None, x0=None):
    """Invierte c(f) a un perfil Vs(z).

    `modos`: None o [0] para fundamental; [0,1] o [0,1,2] para multimodo. En
    multimodo `c_obs` debe ser una lista de curvas, una por modo.

    `h_fijas` son ESPESORES fijos, no profundidades de interfaz. `x0` permite
    inyectar una solucion factible conocida en las coordenadas internas del
    optimizador; es util para comparar modelos anidados sin confundir una mala
    convergencia con preferencia del dato.

    Devuelve un dict con el perfil, el misfit y diagnosticos.
    """
    if not _TIENE_DISBA:
        raise RuntimeError("disba no esta instalado")
    freqs = np.asarray(freqs, float)
    multim = modos is not None and len(modos) > 1
    curvas = c_obs if multim else [np.asarray(c_obs, float)]
    modos = list(modos) if modos is not None else [0]
    pesos = np.asarray(pesos_modos if pesos_modos is not None
                       else [1.0] + [0.5] * (len(modos) - 1), float)

    fin = np.isfinite(curvas[0])
    if fin.sum() < 5:
        return {"ok": False, "motivo": "curva con menos de 5 puntos validos"}
    lam = curvas[0][fin] / np.maximum(freqs[fin], _EPS)
    lam_max = float(np.nanmax(lam))
    if z_max is None:
        # soporte fisico: no se modela mas hondo que lambda_max/2
        z_max = float(np.clip(lam_max / 2.0, 3.0, 60.0))

    # `h_fijas` permite imponer las interfaces desde una fuente EXTERNA (por
    # ejemplo las de un sondeo electrico vertical). Es la unica forma de
    # preguntarle al dato sismico si acepta una inversion de velocidad en una
    # profundidad que otro metodo ya identifico: si las interfaces son libres,
    # el optimizador las mueve para evitar el conflicto y la pregunta no se
    # llega a hacer.
    if h_fijas is not None:
        h_fijo = np.asarray(h_fijas, float)
        if (h_fijo.ndim != 1 or h_fijo.size < 1 or
                not np.all(np.isfinite(h_fijo)) or np.any(h_fijo <= 0)):
            raise ValueError("h_fijas debe ser un vector no vacio de espesores positivos")
        if float(np.sum(h_fijo)) >= float(z_max):
            raise ValueError("la ultima interfaz fija debe quedar por encima de z_max")
        n_capas = int(h_fijo.size + 1)
    else:
        h_fijo = espesores_log(n_capas, z_max, factor_h) if h_geometrico else None
    nu_modelo = np.asarray(nu, float)
    if nu_modelo.ndim == 0:
        nu_modelo = float(np.clip(nu_modelo, 0.0, 0.49))
    elif nu_modelo.shape == (n_capas,):
        if not np.all(np.isfinite(nu_modelo)):
            raise ValueError("nu por capa contiene valores no finitos")
        nu_modelo = np.clip(nu_modelo, 0.0, 0.49)
    else:
        raise ValueError("nu debe ser escalar o tener un valor por capa (%d)" % n_capas)
    if monotono:
        # incrementos positivos: vs[0]=d0, vs[k]=vs[k-1]+dk
        lim_vs = [(vs_min, vs_max)] + [(0.0, vs_max - vs_min)] * (n_capas - 1)
    else:
        lim_vs = [(vs_min, vs_max)] * n_capas
    limites = ([] if (h_geometrico or h_fijas is not None)
               else [(0.05, 1.0)] * (n_capas - 1)) + lim_vs

    def objetivo(x):
        h, vs = _desempaquetar(x, n_capas, z_max, monotono=monotono, h_fijo=h_fijo)
        if np.any(vs < vs_min) or np.any(vs > vs_max):
            return 1e6
        total = 0.0
        for w, modo, c_o in zip(pesos, modos, curvas):
            c_m = curva_teorica(h, vs, freqs, nu=nu_modelo, modo=modo)
            total += w * _misfit(np.asarray(c_o, float), c_m, sigma)
        total = total / max(pesos.sum(), _EPS)
        # Regularizacion de Occam sobre la curvatura del perfil. Va en las
        # mismas unidades que el desajuste (los dos son RMS relativos), asi que
        # lam_reg se lee como "cuantos puntos de desajuste relativo vale un
        # punto de rugosidad relativa".
        if lam_reg:
            total = total + float(lam_reg) * rugosidad(vs)
        return total

    res = differential_evolution(
        objetivo, limites, seed=int(seed), maxiter=int(maxiter),
        popsize=int(popsize), tol=1e-4, mutation=(0.4, 1.0), recombination=0.8,
        polish=bool(polish), workers=int(workers),
        updating="deferred" if workers != 1 else "immediate", x0=x0)

    h, vs = _desempaquetar(res.x, n_capas, z_max, monotono=monotono, h_fijo=h_fijo)
    c_fit = curva_teorica(h, vs, freqs, nu=nu_modelo, modo=modos[0])
    # el misfit que se REPORTA es el de los datos, sin el termino de
    # regularizacion: si no, no se puede comparar entre valores de lam_reg
    mis_datos = float(res.fun)
    if lam_reg:
        mis_datos = float(res.fun) - float(lam_reg) * rugosidad(vs)
    z = np.concatenate([[0.0], np.cumsum(h)])
    return {"ok": bool(np.isfinite(res.fun)) and res.fun < 1e5,
            "h": h, "vs": vs, "z": z, "z_max": z_max,
            "misfit": max(mis_datos, 0.0), "misfit_objetivo": float(res.fun),
            "rugosidad": rugosidad(vs), "lam_reg": float(lam_reg), "c_fit": c_fit,
            "lambda_max": lam_max, "n_capas": int(n_capas),
            "nu": (float(nu_modelo) if np.ndim(nu_modelo) == 0
                   else np.asarray(nu_modelo, float)),
            "seed": int(seed), "nfev": int(res.nfev),
            "opt_success": bool(res.success), "opt_message": str(res.message),
            "modos": modos, "monotono": bool(monotono),
            "h_geometrico": bool(h_geometrico),
            "h_fijas": None if h_fijo is None else np.asarray(h_fijo, float)}


def vs_en_z(resultado, z_query):
    """Perfil escalonado evaluado en z_query."""
    h, vs = resultado["h"], resultado["vs"]
    bordes = np.concatenate([[0.0], np.cumsum(h), [np.inf]])
    out = np.full(len(z_query), np.nan)
    for i, zq in enumerate(np.asarray(z_query, float)):
        k = int(np.searchsorted(bordes, zq, side="right") - 1)
        out[i] = vs[min(max(k, 0), len(vs) - 1)]
    return out


def vs30(resultado):
    """Vs30 = 30 / sum(dz/Vs). Solo tiene sentido si el perfil llega a 30 m
    CON SOPORTE; si no, se devuelve NaN y el motivo."""
    if resultado.get("lambda_max", 0) / 2.0 < 30.0:
        return np.nan, ("sin soporte: lambda_max/2 = %.1f m < 30 m"
                        % (resultado.get("lambda_max", 0) / 2.0))
    z = np.linspace(0, 30, 301)
    v = vs_en_z(resultado, z)
    dz = z[1] - z[0]
    return float(30.0 / np.sum(dz / np.maximum(v, _EPS))), "ok"


def profundidad_confiable(resultado, vs_std=None, z_query=None, tol_rel=0.25):
    """Menor profundidad entre el soporte de longitud de onda y donde la
    incertidumbre relativa de Vs supera `tol_rel`."""
    z_sop = resultado.get("lambda_max", 0.0) / 2.0
    if vs_std is None or z_query is None:
        return float(z_sop), "solo soporte de longitud de onda"
    v = vs_en_z(resultado, z_query)
    rel = np.asarray(vs_std, float) / np.maximum(v, _EPS)
    malo = np.where(rel > tol_rel)[0]
    z_inc = float(z_query[malo[0]]) if malo.size else float(np.max(z_query))
    if z_inc < z_sop:
        return z_inc, "limitado por incertidumbre de Vs"
    return float(z_sop), "limitado por soporte de longitud de onda"


def metricas_vs(perfiles, z_query):
    """Estabilidad de Vs(z) entre varias inversiones (bootstrap o multi-seed)."""
    V = np.array([vs_en_z(p, z_query) for p in perfiles if p.get("ok")])
    if V.shape[0] < 2:
        return {"vs_std_med": np.nan, "vs_cv_med": np.nan, "n": int(V.shape[0])}
    with np.errstate(all="ignore"):
        med = np.nanmedian(V, axis=0)
        std = np.nanstd(V, axis=0)
        cv = std / np.maximum(med, _EPS)
    return {"vs_std_med": float(np.nanmedian(std)),
            "vs_cv_med": float(np.nanmedian(cv)),
            "vs_med": med, "vs_std": std, "n": int(V.shape[0])}
