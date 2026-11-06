"""Pipeline completo, de la senal cruda al perfil Vs(z), en una sola funcion.

Una configuracion recorre:

  golpes -> QC -> alineacion -> polaridad -> apilado -> gather
         -> apertura -> mute -> blanqueo -> transformada -> imagen
         -> picker (1 o varios modos) -> inversion -> Vs(z)

y devuelve TODAS las metricas de una vez, incluidas las de inversion. El
ranking no puede pararse en la imagen: una imagen espectacular que da un Vs(z)
inestable no sirve para nada.
"""
from __future__ import annotations

import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import bootstrap as bs, imaging, inversion as inv, metrics, mute as mute_mod   # noqa: E402
import picking, polaridad, stacks, transforms_extra as tx, whitening           # noqa: E402
import picking_extra as pex, transforms_hires as th                             # noqa: E402
import picking_kf as pkf                                                        # noqa: E402
from geophone_scope.masw_dispersion import common_finite_window                # noqa: E402

FG = np.arange(6.0, 50.01, 0.5)
CG = np.arange(40.0, 300.01, 1.0)
DX, APERTURA = 2.0, 40.0
RES = metrics.resolvable_mask(FG, CG, DX, APERTURA)
BANDA = (FG >= 12) & (FG <= 30)

# Presupuesto de segundos por configuracion para el bootstrap de c(f).
PRESUPUESTO_BOOT_S = 120.0
# Ventana maxima [s] que ve la transformada (ver `imagen`).
VENTANA_IMG_S = 3.0

TRANSFORMADAS = {**imaging.REGISTRY, **tx.REGISTRY, **th.REGISTRY}
PICKERS = {**picking.REGISTRY, "clustering": pex.pick_clustering, **pkf.REGISTRY}

APERTURAS = {
    "completa": (10.0, 50.0),
    "cercana": (10.0, 30.0),
    "lejana": (26.0, 50.0),
    "media": (16.0, 42.0),
}

_prep_cache: dict = {}


def preparar(preset="core", align="fine"):
    k = (preset, align)
    if k not in _prep_cache:
        _prep_cache[k] = bs.prepare(preset, align, verbose=False)
    return _prep_cache[k]


def construir_gather(cfg, seed=0, rng=None):
    """Gather (n_offsets, n_tiempo) segun la configuracion."""
    per_off, tg, fs = preparar(cfg.get("preset", "core"), cfg.get("align", "fine"))
    lo, hi = APERTURAS[cfg.get("apertura", "completa")]
    sub = {d: v for d, v in per_off.items() if lo - 1e-6 <= d <= hi + 1e-6}
    if len(sub) < 5:
        raise ValueError("apertura %s deja %d offsets" % (cfg.get("apertura"), len(sub)))
    G, off = bs.build_from(sub, tg, fs, cfg.get("stack", "mean"), rng=rng)
    if cfg.get("polaridad", "off") != "off":
        cmin = 0.0 if cfg["polaridad"] == "siempre" else 0.4
        signos, _ = polaridad.detect_offset_polarity(G, tg, off, conf_min=cmin)
        G = polaridad.apply_signs(G, signos)
    if cfg.get("mute", "off") != "off":
        G = mute_mod.apply_mask(G, mute_mod.build_mask(tg, off, **mute_mod.PRESETS[cfg["mute"]]))
    if cfg.get("blanqueo", "off") != "off":
        G = whitening.whiten(G, fs, **whitening.PRESETS[cfg["blanqueo"]])
    return G, off, tg, fs


def recortar_ventana(t, m, fs, cfg):
    """Recorta la ventana que ve la transformada. Se usa TANTO en la imagen
    principal como en cada pasada del bootstrap: si solo se aplica en una, el
    bootstrap trabaja sobre la ventana completa y tarda diez veces mas (se
    midieron 600 s por configuracion en vez de 150)."""
    vmax = float(cfg.get("ventana_img_s", VENTANA_IMG_S))
    if vmax > 0 and (t[-1] - t[0]) > vmax:
        k = int(round(vmax * fs))
        return t[:k], m[:, :k]
    return t, m


def mascara_resoluble(off):
    """Zona resoluble para LA APERTURA REAL de este sub-arreglo.

    Usar la apertura global fija es un error grave: con apertura='cercana'
    (10-30 m, L=20 m) la mascara seguia permitiendo lambda hasta 60 m, y el
    picker encontraba puntos de c alta en baja frecuencia que declaraban
    lambda=40 m y 20 m de profundidad con un tendido de 20 m. La profundidad
    tiene que estar acotada por la apertura que realmente se uso.
    """
    off = np.asarray(off, float)
    dx = float(np.median(np.diff(np.sort(off)))) if off.size > 1 else DX
    L = float(off.max() - off.min())
    return metrics.resolvable_mask(FG, CG, dx, L), dx, L


def _kwargs_transformada(cfg):
    """Parametros de la transformada, que viajan en la config con prefijo param_.

    Sin este passthrough el barrido fino registraba los valores pero nunca los
    aplicaba, y todas las variantes daban exactamente el mismo resultado. Se
    usa TANTO en la imagen principal como en el bootstrap: si solo se aplica en
    una, `boot_std` mide la reproducibilidad de una transformada distinta de la
    que produjo el resultado.
    """
    kw = {k[len("param_"):]: v for k, v in cfg.items() if k.startswith("param_")}
    return {k: (float(v) if isinstance(v, str) and v.replace(".", "").replace("-", "").isdigit()
                else v) for k, v in kw.items()}


def imagen(cfg, G, off, tg, fs):
    t, m = common_finite_window(tg, G, t_min=0.0)
    if t.size < 64:
        raise ValueError("ventana comun demasiado corta")
    # Recorte de la ventana que ve la TRANSFORMADA. El paquete de onda
    # superficial vive en el primer segundo y medio; con la apertura de 50 m y
    # c ~ 70 m/s la llegada mas tardia es 0,7 s. Una ventana de 8 s agrega ruido
    # tardio y multiplica por diez el costo de las transformadas tiempo-frecuencia
    # (una CWT sobre 8 s tarda minutos por imagen). Se comprobo antes que la
    # imagen FFT es insensible a este recorte.
    t, m = recortar_ventana(t, m, fs, cfg)
    fn = TRANSFORMADAS[cfg["transformada"]]
    kw = _kwargs_transformada(cfg)
    t0 = time.time()
    A = fn(m.T, off, fs, CG, FG, **kw)
    return A, time.time() - t0


def _kwargs_picker(cfg):
    """Parametros efectivos del picker, en dict o JSON, con fallback por columna."""
    raw = cfg.get("picker_params", {})
    if isinstance(raw, str):
        raw = json.loads(raw or "{}")
    elif raw is None or (isinstance(raw, (float, np.floating)) and np.isnan(raw)):
        raw = {}
    if not isinstance(raw, dict):
        raise TypeError("picker_params debe ser dict o JSON de objeto")
    kw = dict(raw)
    for k, v in cfg.items():
        if not str(k).startswith("picker_param_"):
            continue
        if (v is None or (isinstance(v, str) and v == "")
                or (isinstance(v, (float, np.floating)) and np.isnan(v))):
            continue
        kw.setdefault(str(k)[len("picker_param_"):], v)
    # Al reanudar desde CSV los escalares llegan como texto. Convertirlos aqui
    # mantiene identico el camino en memoria y el camino reproducido del cache.
    salida = {}
    for k, v in kw.items():
        if isinstance(v, str):
            try:
                v = float(v)
            except ValueError:
                pass
        salida[k] = v
    return salida


def aplicar_picker(A, cfg, mask):
    """Unica puerta al picker para no perder Q/R/SNR entre pipeline y bootstrap."""
    return PICKERS[cfg.get("picker", "dp")](A, FG, CG, mask,
                                             **_kwargs_picker(cfg))


def curvas_por_modo(A, cfg, n_modos=1, res=None):
    """Curva del fundamental y, si se piden, de modos superiores.

    Los modos superiores se buscan por ENCIMA de la rama ya extraida, que es
    donde estan fisicamente, enmascarando la zona ya usada.
    """
    mask = (RES if res is None else res).copy()
    curvas = []
    for k in range(int(n_modos)):
        r = aplicar_picker(A, cfg, mask)
        curvas.append(r)
        if k + 1 < n_modos:
            m2 = mask.copy()
            for i in range(FG.size):
                if np.isfinite(r[i]):
                    m2[i] &= CG > r[i] * 1.15        # el modo siguiente va mas rapido
            mask = m2
    return curvas


def puntos_invertibles(r, cfg, margen=1.06, dx=None, L=None):
    """Puntos de la curva que se pueden invertir de verdad.

    Se descartan los que quedan APOYADOS sobre el limite de aliasing
    (c ~ 2*dx*f). Ahi el picker no eligio un maximo de la imagen: lo puso la
    mascara. Meterlos en la inversion obliga a ajustar una rama que crece con
    la frecuencia, algo que ningun perfil estratificado normal puede reproducir,
    y el desajuste se dispara (se median 57-64 % antes de este filtro).
    """
    fin = np.isfinite(r)
    dentro = np.zeros_like(fin)
    dxx = DX if dx is None else float(dx)
    dentro[fin] = r[fin] > margen * (2 * dxx) * FG[fin]
    # NOVENA CARA DE LA TRAMPA (auditoria adversarial 2026-08-23). Los tres
    # bordes endurecidos vivian en `sano`, que alimenta `lambda_max_sop`, una
    # metrica que se REPORTA pero que el score no lee nunca. El score consume
    # z_confiable, que sale de `lam_usada`, que sale de ESTA mascara, que solo
    # filtraba aliasing y el borde de resolucion SIN margen. Habia dos caminos
    # paralelos para lo mismo: uno endurecido y muerto, y este, crudo y vivo.
    #
    # Medido: un picker que inventa 6 puntos en 8-10,5 Hz con c=297 (justo por
    # debajo del umbral de pegado_tope) saca score 16,45 contra 5,99 del
    # pipeline honesto sobre el mismo gather, con misfit 0,063 % porque seis
    # puntos casi planos en 2,5 Hz los ajusta cualquier semiespacio.
    dentro[fin] &= r[fin] < CG[-1] - 2.0
    if L is not None:
        dentro[fin] &= (r[fin] / np.maximum(FG[fin], 1e-9)) <= 0.97 * 1.5 * float(L)
    banda = (FG >= cfg.get("f_inv_min", 8.0)) & (FG <= cfg.get("f_inv_max", 45.0))
    m = fin & dentro & banda
    # Un tramo contiguo: puntos sueltos no aportan y desestabilizan. De los
    # tramos posibles se elige el de MAYOR longitud de onda, no el mas largo.
    # El tramo mas largo suele ser el de alta frecuencia, que es justamente el
    # que la mascara empuja contra el limite de aliasing; el de baja frecuencia
    # es el que lleva la informacion de profundidad y donde la rama real cae
    # dentro de la zona resoluble.
    # El minimo de tramo era 4 pero el gate de inversion es 6: un tramo espurio
    # de 4 o 5 puntos ganaba la seleccion y despues mataba la configuracion
    # entera con "menos de 6 puntos para invertir". Falso negativo: la busqueda
    # tiraba pipelines buenos. Los dos minimos tienen que ser el mismo numero.
    # Y la contiguidad se endurece a > 1: con > 2 dos tramos separados por un
    # solo NaN se fusionaban en uno.
    if m.sum() >= 6:
        idx = np.where(m)[0]
        cortes = [c for c in np.split(idx, np.where(np.diff(idx) > 1)[0] + 1) if c.size >= 6]
        if not cortes:
            return np.zeros_like(m)
        def lam_max_de(seg):
            return float(np.max(r[seg] / np.maximum(FG[seg], 1e-9)))
        mejor = max(cortes, key=lam_max_de)
        m2 = np.zeros_like(m)
        m2[mejor] = True
        return m2
    return m


def energia_normalizada(A, r, mask, *, n_alea=30, seed=0):
    """Energia de la curva estandarizada contra los dos extremos de la imagen.

        energia_norm = (e_curva - e_aleatoria) / (e_simple - e_aleatoria)

    0 significa "no mejor que elegir al azar dentro de la zona resoluble" y 1
    significa "siguio el maximo enmascarado de cada fila". Es comparable entre
    transformadas, cosa que la version cruda no era.

    Devuelve ademas `energia_rama`: fraccion de filas en que la curva cae
    DENTRO del lobulo a media altura del maximo enmascarado. Esa es la que
    distingue "sigue LA rama" de "pasa por zonas brillantes"; la energia sola
    no sabe que rama se sigue y un modo superior fuerte le da valor alto.
    """
    Ac = np.clip(np.asarray(A, float), 0, None)
    M = np.where(mask, Ac, np.nan) if mask is not None else Ac
    mx = np.nanmax(M, axis=1)
    Mn = M / np.maximum(mx[:, None], 1e-30)
    fin = np.isfinite(r) & np.isfinite(mx) & (mx > 0)
    if not fin.any():
        return {"energia_norm": np.nan, "energia_rama": np.nan, "energia_mask": np.nan}
    idx = np.where(fin)[0]
    jj = np.array([int(np.argmin(np.abs(CG - r[i]))) for i in idx])
    e_curva = float(np.nanmean(Mn[idx, jj]))
    e_simple = 1.0                                   # por construccion de Mn
    rng = np.random.default_rng(int(seed))
    vals = []
    for i in idx:
        ok = np.where(np.isfinite(Mn[i]))[0]
        if ok.size:
            vals.append(np.nanmean(Mn[i, rng.choice(ok, size=min(n_alea, ok.size),
                                                    replace=ok.size < n_alea)]))
    e_alea = float(np.mean(vals)) if vals else 0.0
    den = max(e_simple - e_alea, 1e-6)
    # fraccion de filas en que la curva cae dentro del lobulo a media altura
    dentro = 0
    for k, i in enumerate(idx):
        fila = Mn[i]
        i_pk = int(np.nanargmax(fila))
        media = np.nan_to_num(fila, nan=0.0) >= 0.5
        a = b = i_pk
        while a > 0 and media[a - 1]:
            a -= 1
        while b < fila.size - 1 and media[b + 1]:
            b += 1
        dentro += int(a <= jj[k] <= b)
    return {"energia_mask": round(e_curva, 4),
            "energia_norm": round(float((e_curva - e_alea) / den), 4),
            "energia_rama": round(dentro / max(len(idx), 1), 4)}


def evaluar(cfg, seed=0, *, con_inversion=True, n_boot=0, maxiter_inv=40):
    """Corre el pipeline entero y devuelve todas las metricas."""
    rng = np.random.default_rng(seed)
    G, off, tg, fs = construir_gather(cfg, seed)
    A, rt_img = imagen(cfg, G, off, tg, fs)

    res, dx_real, L_real = mascara_resoluble(off)
    met = {"n_canales": int(off.size), "runtime_img_s": round(rt_img, 3),
           "dx_real": round(dx_real, 2), "apertura_real_m": round(L_real, 1)}
    met.update(metrics.image_metrics(A, FG, CG, dx=dx_real, aperture=L_real))

    n_modos = int(cfg.get("modos", 1))
    curvas = curvas_por_modo(A, cfg, n_modos, res=res)
    r0 = curvas[0]
    met.update(picking.curve_metrics(r0, FG))
    fin = np.isfinite(r0)
    met["c_12_30Hz"] = float(np.nanmedian(r0[BANDA & fin])) if (BANDA & fin).any() else np.nan
    lam = r0[fin] / np.maximum(FG[fin], 1e-9)
    met["lambda_max"] = float(np.nanmax(lam)) if lam.size else np.nan
    met["f_util_min"] = float(FG[fin].min()) if fin.any() else np.nan
    met["f_util_max"] = float(FG[fin].max()) if fin.any() else np.nan
    # saturacion contra bordes: una cresta pegada a un limite es reproducible
    # sin ser informativa
    met["pegado_alias"] = (float(np.mean(np.abs(r0[fin & BANDA] - 2 * dx_real * FG[fin & BANDA]) <= 2.0))
                           if (fin & BANDA).any() else np.nan)
    # Saturacion contra el TOPE de la grilla de velocidad. Es la que infla la
    # longitud de onda: una cresta clavada en c_max a 6 Hz declara lambda = 50 m
    # y una profundidad de 19 m sin ningun sustento en el dato.
    met["pegado_tope"] = float(np.mean(r0[fin] >= CG[-1] - 2.0)) if fin.any() else np.nan
    # lambda_max SOPORTADA: ignora los puntos saturados contra cualquier borde
    # Los TRES bordes con margen. Sin margen en el de resolucion, un solo punto
    # apoyado en lambda = 1,5*L fija lambda_max (que es un maximo) mientras que
    # la penalizacion pegado_lambda (que es una media) no se dispara. Esa
    # asimetria hacia que el ganador declarara lambda_sop = 30,0 m con L = 20 m,
    # o sea exactamente el borde de la mascara.
    sano = (fin & (r0 < CG[-1] - 2.0) & (r0 > 1.02 * 2 * dx_real * FG)
            & (r0 / np.maximum(FG, 1e-9) <= 0.97 * 1.5 * L_real))
    met["lambda_max_sop"] = (float(np.nanmax(r0[sano] / np.maximum(FG[sano], 1e-9)))
                             if sano.any() else np.nan)
    # Saturacion contra el LIMITE DE RESOLUCION (lambda = 1,5*L). Es la quinta
    # forma de declarar profundidad sin soporte: el picker simple sobre el
    # sub-arreglo cercano daba lambda = 30,0 m con L = 20 m, o sea exactamente
    # el borde de la mascara. La profundidad era el limite, no la medicion.
    lam_r = r0 / np.maximum(FG, 1e-9)
    met["pegado_lambda"] = (float(np.mean(np.abs(lam_r[fin] - 1.5 * L_real) <= 0.05 * 1.5 * L_real))
                            if fin.any() else np.nan)
    # Energia de la imagen A LO LARGO de la curva. Un picker que "flota" puede
    # tener un bootstrap excelente (siempre devuelve la misma curva suave) sin
    # seguir maximos reales. Esto lo detecta.
    An_ = np.clip(A, 0, None)
    An_ = An_ / np.maximum(An_.max(axis=1, keepdims=True), 1e-30)
    met["energia_curva"] = (float(np.mean([An_[i, int(np.argmin(np.abs(CG - r0[i])))]
                                           for i in np.where(fin)[0]])) if fin.any() else np.nan)
    # `energia_curva` sale normalizada por la fila COMPLETA, asi que mezcla
    # "que tan bien seguiste el maximo" con "que tan lejos esta el maximo
    # global de la zona resoluble", y su umbral absoluto de 0,70 no es
    # comparable entre transformadas: medido, una curva ALEATORIA dentro de la
    # mascara saca 0,42 en park y 0,64 en music. El umbral cae en medio del
    # rango util de unas y por encima del de otras, y castiga mas al buen
    # picker de la transformada de piso bajo. Peor: una curva pegada al tope de
    # la grilla le gana a la aleatoria en 9 de 10 transformadas, o sea que la
    # metrica PREMIA la conducta que la primera cara de la trampa quiso matar.
    #
    # `energia_norm` arregla las tres cosas: normaliza dentro de la MASCARA y
    # estandariza contra los dos extremos medidos sobre la MISMA imagen
    # (curva aleatoria = 0, pick_simple = 1). Cuesta milisegundos.
    met.update(energia_normalizada(A, r0, res, seed=seed))
    # Profundidad con las DOS convenciones de resolucion, porque el titular
    # depende de cual se adopte: lambda <= 1,5*L es la permisiva habitual,
    # lambda <= L la conservadora.
    if sano.any():
        lam_s = r0[sano] / np.maximum(FG[sano], 1e-9)
        met["z_sop_15L"] = float(np.nanmax(lam_s[lam_s <= 1.5 * L_real], initial=np.nan)) / 2.0
        cons = lam_s[lam_s <= 1.0 * L_real]
        met["z_sop_1L"] = float(np.nanmax(cons, initial=np.nan)) / 2.0 if cons.size else np.nan

    # Reproducibilidad de c(f). El numero de remuestreos se ajusta al costo
    # MEDIDO de la imagen: con el preset largo (8 s de ventana) una CWT tarda
    # minutos por imagen y 8 remuestreos convierten una configuracion en media
    # hora. Se fija un presupuesto y se reparte; si ni una sola pasada entra en
    # el presupuesto, se salta el bootstrap y se deja constancia en boot_n=0.
    if n_boot > 0 and rt_img > 0:
        cabe = int(PRESUPUESTO_BOOT_S / max(rt_img, 1e-3))
        n_boot = int(np.clip(cabe, 0, n_boot))
        if n_boot < 3:
            n_boot = 0
            met["boot_saltado"] = "imagen de %.0f s: no entra en el presupuesto de %.0f s" % (
                rt_img, PRESUPUESTO_BOOT_S)
    if n_boot > 0:
        per_off, tgp, fsp = preparar(cfg.get("preset", "core"), cfg.get("align", "fine"))
        lo, hi = APERTURAS[cfg.get("apertura", "completa")]
        sub = {d: v for d, v in per_off.items() if lo - 1e-6 <= d <= hi + 1e-6}
        cs = []
        kw_tx = _kwargs_transformada(cfg)
        for _ in range(int(n_boot)):
            Gb, ob = bs.build_from(sub, tgp, fsp, cfg.get("stack", "mean"), rng=rng)
            # La polaridad es parte de la construccion del gather: si se aplica
            # en la imagen principal y no aca, el bootstrap mide otra cadena.
            if cfg.get("polaridad", "off") != "off":
                _cmin = 0.0 if cfg["polaridad"] == "siempre" else 0.4
                _sg, _ = polaridad.detect_offset_polarity(Gb, tgp, ob, conf_min=_cmin)
                Gb = polaridad.apply_signs(Gb, _sg)
            if cfg.get("mute", "off") != "off":
                Gb = mute_mod.apply_mask(Gb, mute_mod.build_mask(tgp, ob, **mute_mod.PRESETS[cfg["mute"]]))
            if cfg.get("blanqueo", "off") != "off":
                Gb = whitening.whiten(Gb, fsp, **whitening.PRESETS[cfg["blanqueo"]])
            tb, mb = common_finite_window(tgp, Gb, t_min=0.0)
            if tb.size < 64:
                continue
            tb, mb = recortar_ventana(tb, mb, fsp, cfg)
            # Mismos parametros que la imagen principal. Sin este passthrough
            # el bootstrap media la reproducibilidad de OTRA transformada
            # (la de parametros por defecto), no la de la configuracion.
            Ab = TRANSFORMADAS[cfg["transformada"]](mb.T, ob, fsp, CG, FG, **kw_tx)
            cs.append(aplicar_picker(Ab, cfg, res))
        B = np.array(cs) if cs else np.zeros((0, FG.size))
        with np.errstate(all="ignore"), warnings.catch_warnings():
            # Una familia muy censurada puede dejar columnas enteras NaN. Es
            # informacion (boot_std no estimable), no una excepcion que deba
            # inundar un barrido largo con miles de RuntimeWarning.
            warnings.simplefilter("ignore", RuntimeWarning)
            dispersion = np.nanstd(B, axis=0)[BANDA] if B.size else np.array([])
            met["boot_std"] = (float(np.nanmedian(dispersion))
                               if np.isfinite(dispersion).any() else np.nan)
            met["boot_n"] = int(B.shape[0])

    if not con_inversion:
        return met

    # ------------------------------------------------------------- inversion
    m_inv = puntos_invertibles(r0, cfg, dx=dx_real, L=L_real)
    met["n_puntos_inv"] = int(m_inv.sum())
    if m_inv.sum() < 6:
        met.update({"inv_ok": 0, "inv_motivo": "menos de 6 puntos para invertir"})
        return met
    modos_inv = list(range(n_modos)) if cfg.get("inv_multimodo") and n_modos > 1 else [0]
    c_in = ([np.where(m_inv, curvas[k], np.nan) for k in modos_inv]
            if len(modos_inv) > 1 else np.where(m_inv, r0, np.nan))
    met["f_inv_min_real"] = float(FG[m_inv].min())
    met["f_inv_max_real"] = float(FG[m_inv].max())
    t0 = time.time()
    r = inv.invertir(FG, c_in, n_capas=int(cfg.get("n_capas", 5)),
                     monotono=bool(cfg.get("monotono", True)),
                     h_geometrico=bool(cfg.get("h_geometrico", False)),
                     modos=modos_inv if len(modos_inv) > 1 else None,
                     seed=seed, maxiter=int(maxiter_inv))
    met["runtime_inv_s"] = round(time.time() - t0, 2)
    if not r.get("ok"):
        met.update({"inv_ok": 0, "inv_motivo": r.get("motivo", "no convergio")})
        return met
    v30, motivo30 = inv.vs30(r)
    met.update({
        "inv_ok": 1, "misfit_pct": round(100 * r["misfit"], 3),
        "z_max_modelo": round(r["z_max"], 2),
        "vs30": v30, "vs30_motivo": motivo30,
        "vs_super": round(float(r["vs"][0]), 1),
        "vs_fondo": round(float(r["vs"][-1]), 1),
        "n_capas": r["n_capas"], "monotono": int(r["monotono"]),
        "inv_modos": len(modos_inv),
    })
    # el soporte se calcula con la lambda SANA, no con la que inflan los
    # puntos saturados contra un borde de la grilla
    # La profundidad tiene que salir de las longitudes de onda que ENTRARON a la
    # inversion, no de cualquier punto de la cresta. Antes lambda_max_sop se
    # calculaba sobre todos los puntos sanos, y podia venir de uno que despues
    # quedaba fuera del tramo invertido: se reportaban 14,9 m a partir de una
    # lambda de 30 m cuando los puntos usados solo llegaban a 22 m.
    # ENERGIA SOBRE LOS PUNTOS INVERTIDOS. Es lo unico que la auditoria midio
    # capaz de ver una curva fabricada, y la verificacion de ese informe es
    # tajante: el filtro de bordes de `puntos_invertibles` NO alcanza, porque
    # una trampa que se sienta a c=297 (con el tope en 300) pasa igual y el
    # score se queda en 16,445 con y sin parche. Las brechas medidas entre la
    # curva honesta y la fabricada son:
    #
    #   energia_curva (89 filas, norm. por fila)     0,661 vs 0,640   0,021
    #   energia normalizada por mascara, 89 filas    0,859 vs 0,847   0,012
    #   energia sobre los PUNTOS INVERTIDOS          0,815 vs 0,654   0,161
    #
    # La leccion general: todo filtro de borde con tolerancia fija se evade
    # sentandose apenas adentro. Contra algo que optimiza, la defensa tiene que
    # ser una medida de CONSISTENCIA CON EL DATO en el mismo punto que fija el
    # titular, no una barrera geometrica.
    met.update({("%s_inv" % k): v for k, v in
                energia_normalizada(A, np.where(m_inv, r0, np.nan), res, seed=seed).items()})
    # DECIMA CARA (arnes adversarial, misma noche): los pickers con censura que
    # se agregaron para que el DP dejara de inventar curva se pueden dar vuelta
    # y usar para GANAR. Medido: dp_censurado con e_min=0,75 sube el score de
    # 5,83 a 7,55 (+29,5 %) borrando el 61 % de la curva. Todo mejora cuando se
    # tiran los puntos dificiles: el desajuste baja, el bootstrap baja, la
    # energia sube. Lo unico que empeora es la cobertura, y la cobertura no
    # estaba en el score.
    #
    # Es la misma leccion otra vez, y por eso conviene escribirla: cada control
    # nuevo que se agrega es una palanca nueva. La censura es correcta como
    # comportamiento y explotable como metrica, y las dos cosas son ciertas a
    # la vez.
    n_res = int(np.sum(res.any(axis=1) & (FG >= cfg.get("f_inv_min", 8.0))
                       & (FG <= cfg.get("f_inv_max", 45.0))))
    met["cobertura"] = round(float(fin[(FG >= cfg.get("f_inv_min", 8.0))
                                       & (FG <= cfg.get("f_inv_max", 45.0))].sum())
                             / max(n_res, 1), 4)
    met["n_freq_banda"] = n_res
    lam_usada = r0[m_inv] / np.maximum(FG[m_inv], 1e-9)
    lam_sop = float(np.nanmax(lam_usada)) if lam_usada.size else np.nan
    # REGLA GENERAL contra la decima cara: todo lo que se PREMIA aca es un
    # MAXIMO (z = max de lambda) y todo lo que lo vigila era una MEDIA
    # (pegado_alias, pegado_lambda, energia_curva). Una media nunca detecta un
    # maximo fijado por un solo punto: con 1 punto de 89 la media da 0,011 y
    # ningun umbral se dispara. La vigilancia tiene que ser una propiedad DEL
    # PUNTO que fija el maximo.
    if lam_usada.size:
        j_max = int(np.argmax(lam_usada))
        i_max = int(np.where(m_inv)[0][j_max])
        c_max_pt, f_max_pt = float(r0[i_max]), float(FG[i_max])
        met["f_del_lambda_max"] = round(f_max_pt, 2)
        met["borde_alias_del_max"] = float(abs(c_max_pt - 2 * dx_real * f_max_pt)
                                           <= 0.06 * max(c_max_pt, 1e-9))
        met["borde_tope_del_max"] = float(c_max_pt >= CG[-1] - 5.0)
        met["borde_lam_del_max"] = float(lam_sop >= 0.94 * 1.5 * L_real)
        met["borde_del_max"] = float(max(met["borde_alias_del_max"],
                                         met["borde_tope_del_max"],
                                         met["borde_lam_del_max"]))
        # Segundo mayor lambda del tramo: si z se derrumba al sacar un punto,
        # ese z no es una medicion sino un punto suelto.
        if lam_usada.size >= 2:
            seg = float(np.sort(lam_usada)[-2])
            met["lambda_2do"] = round(seg, 2)
            met["caida_sin_el_max"] = round(float((lam_sop - seg) / max(lam_sop, 1e-9)), 3)
        # ancho de banda del tramo invertido: un misfit sobre 2,5 Hz no es
        # comparable con uno sobre 10 Hz
        met["span_f_inv"] = round(float(FG[m_inv].max() - FG[m_inv].min()), 2)
    if not np.isfinite(lam_sop):
        lam_sop = met.get("lambda_max_sop", np.nan)
    if not np.isfinite(lam_sop):
        lam_sop = r["lambda_max"]
    met["lambda_max_usada"] = round(float(lam_sop), 2)
    z_sop = float(lam_sop) / 2.0
    met["z_soporte"] = round(float(z_sop), 2)
    # las dos convenciones, ahora sobre las lambdas efectivamente usadas
    met["z_sop_15L"] = round(float(np.nanmax(lam_usada[lam_usada <= 1.5 * L_real],
                                             initial=np.nan)) / 2.0, 2)         if lam_usada.size else np.nan
    _cons = lam_usada[lam_usada <= 1.0 * L_real] if lam_usada.size else np.array([])
    met["z_sop_1L"] = round(float(np.nanmax(_cons)) / 2.0, 2) if _cons.size else np.nan
    met["z_confiable"] = round(float(z_sop), 2)      # sin ensamble aun
    met["_perfil"] = r
    return met


def evaluar_con_ensamble(cfg, seed=0, *, n_boot=12, n_seeds_inv=4, maxiter_inv=50):
    """Version cara para finalistas: bootstrap de c(f) e inversion multi-semilla,
    de donde sale la incertidumbre de Vs(z) y la profundidad confiable real."""
    met = evaluar(cfg, seed, con_inversion=True, n_boot=n_boot, maxiter_inv=maxiter_inv)
    if not met.get("inv_ok"):
        return met
    G, off, tg, fs = construir_gather(cfg, seed)
    A, _ = imagen(cfg, G, off, tg, fs)
    # La mascara y los limites tienen que ser los del SUB-ARREGLO, no los
    # globales. Sin `res=` el picker de esta rama usaba RES (dx=2, L=40) y
    # permitia lambda hasta 60 m sobre un tendido de 20 o 24 m: es la cuarta
    # cara de la trampa de profundidad, viva todavia en la rama de ensamble.
    # Y `puntos_invertibles` sin dx/L usaba DX global y no acotaba por 1,5*L.
    res_e, dx_e, L_e = mascara_resoluble(off)
    r0 = curvas_por_modo(A, cfg, int(cfg.get("modos", 1)), res=res_e)[0]
    fin = puntos_invertibles(r0, cfg, dx=dx_e, L=L_e)
    perfiles = [inv.invertir(FG, np.where(fin, r0, np.nan),
                             n_capas=int(cfg.get("n_capas", 5)),
                             monotono=bool(cfg.get("monotono", True)),
                             seed=s, maxiter=maxiter_inv)
                for s in range(int(n_seeds_inv))]
    zq = np.linspace(0.2, max(met["z_soporte"], 1.0), 60)
    mv = inv.metricas_vs(perfiles, zq)
    met["vs_cv_med"] = round(float(mv["vs_cv_med"]), 4) if np.isfinite(mv["vs_cv_med"]) else np.nan
    met["vs_std_med"] = round(float(mv["vs_std_med"]), 2) if np.isfinite(mv["vs_std_med"]) else np.nan
    if "vs_std" in mv:
        z_conf, motivo = inv.profundidad_confiable(perfiles[0], mv["vs_std"], zq)
        met["z_confiable"] = round(float(z_conf), 2)
        met["z_motivo"] = motivo
    met["_perfiles"] = perfiles
    met["_zq"] = zq
    met["_mv"] = mv
    return met


_SESGO = None


def sesgo_prior(nombre):
    """|sesgo| de la transformada sobre el sintetico de verdad conocida."""
    global _SESGO
    if _SESGO is None:
        try:
            import sesgo_transformadas as st
            _SESGO = st.cargar() or {}
        except Exception:
            _SESGO = {}
    d = _SESGO.get(str(nombre)) or {}
    v = d.get("sesgo")
    return abs(float(v)) if v is not None else np.nan


def score(met, cfg=None):
    """Score global. Se reporta ademas cada metrica por separado en las tier
    lists: este numero es solo para ordenar la busqueda y podar.

    REESCRITO tras la auditoria adversarial del 2026-08-23, que encontro la
    NOVENA cara de la trampa de profundidad y midio que un picker que inventa
    seis puntos saca 16,45 contra 5,99 del pipeline honesto sobre el mismo
    gather. El diagnostico de fondo de esa auditoria es estructural y vale la
    pena escribirlo entero, porque explica la forma que tiene esta funcion:

        todo lo que se PREMIA es un MAXIMO (z = max de lambda sobre los puntos
        invertidos) y todo lo que lo VIGILA era una MEDIA sobre la curva entera
        (pegado_alias, pegado_lambda, energia_curva). Una media nunca detecta
        un maximo fijado por un solo punto: con un punto de 89 la media da
        0,011 y ningun umbral se dispara. Mientras la cantidad premiada y la
        que la vigila esten en escalas distintas, cada parche puntual mueve el
        agujero de lugar en vez de cerrarlo.

    Los cambios, en orden de importancia:

    1. GATES DUROS antes de puntuar. Una configuracion que apoya el punto que
       fija lambda contra cualquier borde, o que ajusta con mas de 10 % de
       desajuste, o cuyo tramo invertido es mas angosto que 4 Hz, no compite:
       queda descalificada. Antes eran castigos lineales que se compraban con
       un par de metros de profundidad.
    2. La vigilancia es del PUNTO que fija el maximo (`borde_del_max`), no un
       promedio de la curva.
    3. z entra SATURANTE. Antes era 1:1 sin techo, asi que un metro de
       profundidad compraba 2,86 puntos porcentuales de desajuste y ganar el
       metro 15 valia lo mismo que ganar el metro 5.
    4. La energia entra estandarizada por transformada (`energia_norm`), no
       con un umbral absoluto de 0,70 que en park castiga al dp legitimo y en
       music deja pasar una curva aleatoria.
    5. boot_std ~ 0 pasa a ser BANDERA ROJA en vez de premio. Se midieron 22
       filas con cero exacto, todas con 24-49 % de sus puntos clavados en la
       linea de aliasing: el desvio nulo venia de que la curva es una funcion
       deterministica de la geometria, no del dato.
    6. El misfit se corrige por grados de libertad. Ajustar 6 puntos en 2,5 Hz
       con 9 parametros es trivial; ajustar 21 puntos en 10 Hz no. Medido:
       corr(n_puntos_inv, misfit_pct) = +0,50 sobre 404 filas, o sea que la
       mitad de la varianza del misfit la explicaba cuantos puntos habia.
    7. La AUSENCIA del prior de exactitud ya no exime (antes sparse_l1 y music
       no estaban en el JSON de sesgos y se ahorraban hasta 12,5 puntos), y el
       castigo satura para que sst no quede condenada de antemano.
    """
    def _no(motivo):
        """Descalifica DEJANDO CONSTANCIA. Un -1000 mudo hace que todas las
        configuraciones rechazadas empaten en el fondo y que no se pueda saber
        si una familia entera fallo por la misma razon o por nueve distintas.
        En la validacion del benchmark balanceado nueve familias quedaron en
        -1000 y hubo que reconstruir a mano cual gate habia disparado."""
        met["score_motivo"] = motivo
        return -1e3

    if not met.get("inv_ok"):
        return _no("la inversion no convergio: %s" % met.get("inv_motivo", "sin motivo"))

    mis = float(met.get("misfit_pct", 100.0) or 100.0)
    n_pts = float(met.get("n_puntos_inv", 0) or 0)
    n_par = 2.0 * float(met.get("n_capas", 5) or 5) - 1.0
    span = float(met.get("span_f_inv", np.nan))
    # desajuste corregido por grados de libertad
    mis_c = mis * float(np.sqrt(n_pts / max(n_pts - n_par, 1.0))) if n_pts > 0 else mis

    # ------------------------------------------------------------- gates duros
    if float(met.get("borde_del_max", 0.0) or 0.0) > 0.5:
        return _no("el punto que fija lambda_max esta apoyado contra un borde")
    if mis_c > 10.0:
        return _no("desajuste corregido %.1f %% > 10 %%" % mis_c)
    if np.isfinite(span) and span < 4.0:
        return _no("tramo invertido de %.1f Hz < 4 Hz: no comparable" % span)
    if float(met.get("pegado_alias", 0.0) or 0.0) > 0.30:
        return _no("%.0f %% de la curva apoyada en la linea de aliasing"
                   % (100 * float(met.get("pegado_alias", 0.0) or 0.0)))
    # GATE de consistencia con el dato SOBRE LOS PUNTOS QUE SOSTIENEN EL
    # TITULAR. Es el unico control medido capaz de detectar una curva
    # fabricada, porque es el unico que mira exactamente los puntos que fijan z
    # en vez de promediar las 89 filas y diluir la fabricacion.
    en_inv = float(met.get("energia_mask_inv", np.nan))
    if np.isfinite(en_inv) and en_inv < 0.70:
        return _no("energia sobre los puntos invertidos %.2f < 0,70" % en_inv)
    # `energia_rama_inv` NO es gate: se calibro sobre 26 sub-arreglos honestos y
    # su p05 es 0,471, o sea que un umbral en 0,50 corta configuraciones
    # legitimas. 14-42 da rama_inv = 0,364 con un desajuste de 1,12 %, que es de
    # los mejores del barrido. El criterio es informativo (los medio-lejanos que
    # ganan en la seccion 4-bis dan 0,90-0,95) pero no discrimina limpio en el
    # extremo bajo, asi que entra como castigo graduado mas abajo.
    #
    # `energia_mask_inv` SI es gate y esta bien calibrado: p05 de las honestas
    # 0,810, minimo observado 0,776, y la curva fabricada de la auditoria daba
    # 0,654. Separacion limpia, sin solapamiento.
    ra_inv = float(met.get("energia_rama_inv", np.nan))
    # GATE DE COBERTURA (decima cara). Sin esto, censurar las frecuencias
    # dificiles es una estrategia ganadora: todo mejora menos la cobertura, y
    # la cobertura no se miraba. Un picker que entrega el 40 % de la banda no
    # esta midiendo mejor, esta midiendo menos.
    cob = float(met.get("cobertura", np.nan))
    if np.isfinite(cob) and cob < 0.70:
        return _no("cobertura %.2f < 0,70: el picker entrega menos, no mide mejor" % cob)
    # boot_std ~ 0 es sospechoso pero por si solo NO alcanza para descalificar:
    # sobre 4 remuestreos un cero exacto puede ser una cresta genuinamente muy
    # estable. Se descalifica cuando hay EVIDENCIA SUFICIENTE (>= 6 remuestreos)
    # Y coincide con saturacion contra la linea de aliasing, que es la
    # combinacion que la auditoria midio en las 22 filas con cero exacto: el
    # desvio nulo venia de que la curva es una funcion deterministica de la
    # geometria (c = 2*dx*f) y no del dato. Sin esa coincidencia es solo una
    # bandera amarilla y se cobra como castigo.
    boot = float(met.get("boot_std", np.nan))
    peg_al = float(met.get("pegado_alias", 0.0) or 0.0)
    n_boot_ = float(met.get("boot_n", 0) or 0)
    if np.isfinite(boot) and boot < 0.05 and n_boot_ >= 3:
        if n_boot_ >= 6 and peg_al > 0.10:
            return _no("boot_std nulo con %.0f %% de alias: el estimador no mira el dato"
                       % (100 * peg_al))
        met["boot_sospechoso"] = 1

    # -------------------------------------------------------------- puntuacion
    z = float(met.get("z_confiable", 0.0) or 0.0)
    # z saturante: la escala natural es la profundidad que el tendido puede
    # sostener. 15 m es el orden de lo alcanzable con 40 m de apertura, asi que
    # por encima de eso cada metro extra vale cada vez menos.
    s = 15.0 * float(np.tanh(z / 15.0))
    s -= 0.35 * mis_c
    if np.isfinite(boot):
        s -= 0.25 * min(boot, 40.0)
        if met.get("boot_sospechoso"):
            s -= 3.0                     # bandera amarilla: varianza casi nula
    else:
        s -= 1.5                         # bootstrap salteado no puede salir gratis
    cv = float(met.get("vs_cv_med", np.nan))
    if np.isfinite(cv):
        s -= 12.0 * cv
    s -= 8.0 * max(0.0, float(met.get("pegado_alias", 0.0) or 0.0) - 0.15)
    s -= 20.0 * float(met.get("pegado_tope", 0.0) or 0.0)

    # energia estandarizada: 0 = no mejor que elegir al azar, 1 = siguio el
    # maximo enmascarado. Ahora si es comparable entre transformadas.
    en = float(met.get("energia_norm", np.nan))
    if np.isfinite(en):
        s -= 8.0 * max(0.0, 0.55 - en)
    else:
        s -= 6.0 * max(0.0, 0.70 - float(met.get("energia_curva", 0.70) or 0.70))
    rama = float(met.get("energia_rama", np.nan))
    if np.isfinite(rama):
        s -= 6.0 * max(0.0, 0.60 - rama)     # la curva no cae en el lobulo del pico
    if np.isfinite(ra_inv):
        s -= 8.0 * max(0.0, 0.75 - ra_inv)   # mediana de las honestas: 0,773

    # penalizar que z dependa de un solo punto
    caida = float(met.get("caida_sin_el_max", np.nan))
    if np.isfinite(caida):
        s -= 10.0 * max(0.0, caida - 0.15)
    if np.isfinite(cob):
        s -= 12.0 * max(0.0, 0.90 - cob)     # castigo progresivo por encima del gate

    # prior de exactitud de la transformada, saturado, y sin exencion por falta
    # de dato: en un score adversarial "dato faltante" nunca puede ser barato.
    if cfg is not None:
        b = sesgo_prior(cfg.get("transformada", ""))
        s -= 0.6 * (min(float(b), 10.0) if np.isfinite(b) else 5.0)
    met["score_motivo"] = ""
    return float(s)
