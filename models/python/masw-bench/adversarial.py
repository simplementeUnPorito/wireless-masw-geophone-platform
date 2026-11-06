"""Arnes adversarial para intentar falsificar el benchmark MASW.

Este modulo no busca confirmar el pipeline. Cambia una sola palanca por vez,
compara siempre contra una referencia y deja evidencia tabular en ``cache``.
La idea es sencilla: si una conclusion sobrevive a ataques independientes, es
mas defendible; si no sobrevive, se la reporta como fragil.

Los comentarios no describen solamente QUE se calcula. Tambien explican POR
QUE cada comparacion puede descubrir una estabilidad falsa.
"""
from __future__ import annotations

import argparse
import csv
import itertools
import json
import math
import time
from pathlib import Path

import numpy as np

import bootstrap as bs
import curvas_boot
import inversion as inv
import metrics
import mute as mute_mod
import picking
import picking_kf as pkf
import pipeline as pl
import polaridad
import stacks
import whitening


HERE = Path(__file__).resolve().parent
from rutas_bench import CACHE
CACHE.mkdir(exist_ok=True)
BANDA = (pl.FG >= 12.0) & (pl.FG <= 30.0)


CFG_BASE = {
    "preset": "largo",
    "align": "trigger",
    "stack": "mean",
    "mute": "vel",
    "blanqueo": "off",
    "polaridad": "off",
    "transformada": "park",
    "picker": "dp",
    "modos": 1,
    "n_capas": 5,
    "monotono": True,
    "sub": "22-42",
}


PARAMS_PICKER = {
    "dp": {"lam": 0.002, "max_jump": 15.0},
    "dp_censurado": {"lam": 0.002, "max_jump": 15.0, "snr_min": 3.0},
    "dp_kf_rts": {"lam": 0.002, "max_jump": 15.0, "q_c": 0.05,
                  "q_slope": 0.05, "r0": 0.3, "snr_min": 3.0},
    "kf_prior_dp": {"lam": 0.002, "max_jump": 15.0, "beta": 0.1,
                    "q_c": 0.5, "q_slope": 0.05, "r0": 3.0,
                    "snr_min": 3.0},
    "dp_multipico": {"lam": 0.002, "max_jump": 15.0, "beta": 0.1,
                     "max_picos": 5, "q_c": 0.5, "r0": 1.0,
                     "snr_min": 0.0, "w_ener": 2.0},
    "simple": {},
    "continuity": {"max_jump": 25.0},
}


def _rango(cfg):
    """Resuelve el sub-arreglo sin tocar los diccionarios globales."""
    if cfg.get("sub"):
        texto = str(cfg["sub"])
        try:
            lo, hi = texto.split("-")
            return float(lo), float(hi)
        except ValueError as exc:
            raise ValueError("sub invalido: %s" % texto) from exc
    return pl.APERTURAS[cfg.get("apertura", "completa")]


def _datos(cfg):
    per, tg, fs = pl.preparar(cfg.get("preset", "core"), cfg.get("align", "fine"))
    lo, hi = _rango(cfg)
    sub = {d: v for d, v in per.items() if lo - 1e-6 <= d <= hi + 1e-6}
    if len(sub) < 5:
        raise ValueError("el sub-arreglo deja menos de 5 offsets")
    return sub, tg, fs


def _construir_gather(per, tg, cfg, *, rng=None, frac=1.0, quitar=()):
    """Arma un gather y, si corresponde, toma golpes SIN reposicion.

    El bootstrap normal remuestrea con reposicion. Aca se pide otra pregunta:
    cuanto cambia el resultado si realmente se dispone de menos golpes. Por
    eso el subconjunto es aleatorio pero no repite observaciones.
    """
    quitar = set(quitar)
    offs = sorted(d for d in per if d not in quitar)
    G = np.full((len(offs), tg.size), np.nan)
    fn = stacks.REGISTRY[cfg.get("stack", "mean")]
    for i, d in enumerate(offs):
        tr = per[d]
        if rng is not None and frac < 1.0:
            n = max(3, int(round(float(frac) * tr.shape[0])))
            n = min(n, tr.shape[0])
            tr = tr[rng.choice(tr.shape[0], size=n, replace=False)]
        G[i] = fn(tr, tgrid=tg)
    return G, np.asarray(offs, float)


def _preprocesar(G, off, tg, fs, cfg):
    """Aplica las mismas etapas entre apilado e imagen que el pipeline."""
    G = np.asarray(G, float).copy()
    if cfg.get("polaridad", "off") != "off":
        cmin = 0.0 if cfg["polaridad"] == "siempre" else 0.4
        signos, _ = polaridad.detect_offset_polarity(G, tg, off, conf_min=cmin)
        G = polaridad.apply_signs(G, signos)
    if cfg.get("mute", "off") != "off":
        mascara = mute_mod.build_mask(tg, off, **mute_mod.PRESETS[cfg["mute"]])
        G = mute_mod.apply_mask(G, mascara)
    if cfg.get("blanqueo", "off") != "off":
        G = whitening.whiten(G, fs, **whitening.PRESETS[cfg["blanqueo"]])
    return G


def _imagen(G, off, tg, fs, cfg):
    return pl.imagen(cfg, _preprocesar(G, off, tg, fs, cfg), off, tg, fs)[0]


def _pick(A, off, cfg):
    """Ejecuta el picker por la misma puerta parametrica que el pipeline."""
    res, _, _ = pl.mascara_resoluble(off)
    return pl.aplicar_picker(A, cfg, res)


def _rel(antes, despues):
    """Cambio porcentual; infinito deja explicito un control igual a cero."""
    try:
        a, d = float(antes), float(despues)
    except (TypeError, ValueError):
        return np.nan
    if not (np.isfinite(a) and np.isfinite(d)):
        return np.nan
    if abs(a) < 1e-12:
        return 0.0 if abs(d) < 1e-12 else np.inf
    return 100.0 * (d - a) / abs(a)


def _cambio(fila, nombre, antes, despues):
    fila[nombre + "_antes"] = antes
    fila[nombre + "_despues"] = despues
    fila[nombre + "_cambio_rel_pct"] = _rel(antes, despues)


def _valor_csv(v):
    if isinstance(v, (dict, list, tuple, np.ndarray)):
        return json.dumps(v, sort_keys=True, default=float)
    if isinstance(v, (np.floating, np.integer, np.bool_)):
        return v.item()
    return v


def _guardar(nombre, filas):
    """Guarda filas heterogeneas sin perder columnas de diagnostico."""
    p = CACHE / ("adversarial_%s.csv" % nombre)
    columnas = []
    for fila in filas:
        for k in fila:
            if k not in columnas:
                columnas.append(k)
    with p.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=columnas, extrasaction="ignore")
        w.writeheader()
        for fila in filas:
            w.writerow({k: _valor_csv(fila.get(k, "")) for k in columnas})
    return p


def _comparar_curvas(base, otra):
    m = BANDA & np.isfinite(base) & np.isfinite(otra)
    if m.sum() == 0:
        return {"curva_rmse_12_30": np.nan, "curva_med_abs_12_30": np.nan,
                "curva_cambio_rel_med_pct": np.nan, "curva_n_comun": 0}
    d = otra[m] - base[m]
    return {
        "curva_rmse_12_30": float(np.sqrt(np.mean(d ** 2))),
        "curva_med_abs_12_30": float(np.median(np.abs(d))),
        "curva_cambio_rel_med_pct": float(np.median(np.abs(d) / np.maximum(np.abs(base[m]), 1e-9)) * 100),
        "curva_n_comun": int(m.sum()),
    }


def _comparar_vs(base, otra, z_tope=None):
    if not (base and otra and base.get("ok") and otra.get("ok")):
        return {"vs_rmse": np.nan, "vs_med_abs": np.nan,
                "vs_cambio_rel_med_pct": np.nan}
    zmax = min(float(base["z_max"]), float(otra["z_max"]))
    if z_tope is not None:
        zmax = min(zmax, float(z_tope))
    zq = np.linspace(0.1, max(zmax, 0.2), 60)
    v0, v1 = inv.vs_en_z(base, zq), inv.vs_en_z(otra, zq)
    d = v1 - v0
    return {
        "vs_rmse": float(np.sqrt(np.mean(d ** 2))),
        "vs_med_abs": float(np.median(np.abs(d))),
        "vs_cambio_rel_med_pct": float(np.median(np.abs(d) / np.maximum(np.abs(v0), 1e-9)) * 100),
    }


def _metricas(A, curva, off, cfg, *, seed=0, maxiter=40,
              invertir=True, m_override=None, boot_curvas=None):
    """Calcula las metricas relevantes siguiendo las formulas del pipeline.

    Esta copia local es deliberada: los ataques necesitan inyectar gathers,
    curvas y subconjuntos que ``pipeline.evaluar`` no acepta. Mantenerla aca
    evita tocar el codigo productivo durante una auditoria.
    """
    res, dx, L = pl.mascara_resoluble(off)
    r = np.asarray(curva, float)
    fin = np.isfinite(r)
    met = {
        "dx_real": float(dx), "apertura_real_m": float(L),
        "pick_n": int(fin.sum()),
        "cobertura": float(fin.sum() / max(int(res.any(axis=1).sum()), 1)),
    }
    met.update(metrics.image_metrics(A, pl.FG, pl.CG, dx=dx, aperture=L))
    met.update(picking.curve_metrics(r, pl.FG))
    met["c_12_30Hz"] = float(np.nanmedian(r[BANDA & fin])) if (BANDA & fin).any() else np.nan
    lam = r / np.maximum(pl.FG, 1e-9)
    met["lambda_max"] = float(np.nanmax(lam[fin])) if fin.any() else np.nan
    met["pegado_alias"] = (float(np.mean(np.abs(r[fin & BANDA] - 2 * dx * pl.FG[fin & BANDA]) <= 2.0))
                           if (fin & BANDA).any() else np.nan)
    met["pegado_tope"] = float(np.mean(r[fin] >= pl.CG[-1] - 2.0)) if fin.any() else np.nan
    met["pegado_lambda"] = (float(np.mean(np.abs(lam[fin] - 1.5 * L) <= 0.05 * 1.5 * L))
                            if fin.any() else np.nan)
    sano = (fin & (r < pl.CG[-1] - 2.0) & (r > 1.02 * 2 * dx * pl.FG)
            & (lam <= 0.97 * 1.5 * L))
    met["lambda_max_sop"] = float(np.nanmax(lam[sano])) if sano.any() else np.nan
    An = np.clip(A, 0, None)
    An = An / np.maximum(An.max(axis=1, keepdims=True), 1e-30)
    met["energia_curva"] = (float(np.mean([An[i, int(np.argmin(np.abs(pl.CG - r[i])))]
                                             for i in np.where(fin)[0]])) if fin.any() else np.nan)
    # El score vigente usa energia estandarizada por transformada. Reusar la
    # funcion productiva evita que el auditor y el auditado discrepen en una
    # normalizacion que cambio mientras se desarrollaba este arnes.
    met.update(pl.energia_normalizada(A, r, res, seed=seed))

    m_inv = (pl.puntos_invertibles(r, cfg, dx=dx, L=L)
             if m_override is None else np.asarray(m_override, bool) & fin)
    met["n_puntos_inv"] = int(m_inv.sum())
    met["cobertura_inv"] = float(m_inv.sum() / max(int(fin.sum()), 1))
    if m_inv.any():
        usada = lam[m_inv]
        met["lambda_max_usada"] = float(np.nanmax(usada))
        met["z_sop_15L"] = float(np.nanmax(usada[usada <= 1.5 * L], initial=np.nan)) / 2.0
        cons = usada[usada <= L]
        met["z_sop_1L"] = float(np.nanmax(cons)) / 2.0 if cons.size else np.nan
        met["z_confiable"] = met["lambda_max_usada"] / 2.0
        met["f_inv_min_real"] = float(pl.FG[m_inv].min())
        met["f_inv_max_real"] = float(pl.FG[m_inv].max())
        met["span_inv_hz"] = met["f_inv_max_real"] - met["f_inv_min_real"]
        met["span_f_inv"] = met["span_inv_hz"]
        met.update({k + "_inv": v for k, v in
                    pl.energia_normalizada(A, np.where(m_inv, r, np.nan),
                                           res, seed=seed).items()})
        jmax = int(np.argmax(usada))
        imax = int(np.where(m_inv)[0][jmax])
        cmax, fmax = float(r[imax]), float(pl.FG[imax])
        met["borde_alias_del_max"] = float(abs(cmax - 2 * dx * fmax)
                                              <= 0.06 * max(cmax, 1e-9))
        met["borde_tope_del_max"] = float(cmax >= pl.CG[-1] - 5.0)
        met["borde_lam_del_max"] = float(met["lambda_max_usada"] >= 0.94 * 1.5 * L)
        met["borde_del_max"] = max(met["borde_alias_del_max"],
                                     met["borde_tope_del_max"],
                                     met["borde_lam_del_max"])
        if usada.size >= 2:
            segunda = float(np.sort(usada)[-2])
            met["lambda_2do"] = segunda
            met["caida_sin_el_max"] = ((met["lambda_max_usada"] - segunda) /
                                         max(met["lambda_max_usada"], 1e-9))
    if boot_curvas is not None:
        B = np.asarray(boot_curvas, float)
        if B.size:
            std = np.full(B.shape[1], np.nan)
            for i in range(B.shape[1]):
                v = B[:, i]
                v = v[np.isfinite(v)]
                if v.size >= 2:
                    std[i] = float(np.std(v))
            vb = std[BANDA & np.isfinite(std)]
            met["boot_std"] = float(np.median(vb)) if vb.size else np.nan
            met["boot_n"] = int(B.shape[0])
        else:
            met["boot_std"] = np.nan
            met["boot_n"] = 0
    perfil = None
    if invertir and m_inv.sum() >= 6:
        perfil = inv.invertir(
            pl.FG, np.where(m_inv, r, np.nan),
            n_capas=int(cfg.get("n_capas", 5)),
            monotono=bool(cfg.get("monotono", True)),
            h_geometrico=bool(cfg.get("h_geometrico", False)),
            seed=int(seed), maxiter=int(maxiter),
        )
        if perfil.get("ok"):
            met["inv_ok"] = 1
            met["misfit_pct"] = 100.0 * float(perfil["misfit"])
            met["vs_super"] = float(perfil["vs"][0])
            met["vs_fondo"] = float(perfil["vs"][-1])
            met["n_capas"] = int(perfil["n_capas"])
        else:
            met["inv_ok"] = 0
    else:
        met["inv_ok"] = 0
    met["score"] = pl.score(met, cfg)
    return met, m_inv, perfil


def _evaluar_gather(G, off, tg, fs, cfg, *, seed=0, maxiter=40,
                    invertir=True, m_override=None):
    A = _imagen(G, off, tg, fs, cfg)
    curva = _pick(A, off, cfg)
    met, m, perfil = _metricas(A, curva, off, cfg, seed=seed,
                               maxiter=maxiter, invertir=invertir,
                               m_override=m_override)
    return met, curva, perfil, A, m


def _resumen_filas(nombre, filas, fragiles):
    p = _guardar(nombre, filas)
    print("\n[%s] %d casos -> %s" % (nombre, len(filas), p))
    for texto in fragiles:
        print("   %s" % texto)
    return {"ataque": nombre, "n_casos": len(filas), "csv": str(p),
            "conclusion": list(fragiles), "filas": filas}


def quitar_golpes(cfg, fracciones=(0.75, 0.5, 0.25), *, repeticiones=4,
                  rapido=False):
    """Quita golpes dentro de cada offset y busca sensibilidad escondida."""
    cfg = {**CFG_BASE, **cfg}
    per, tg, fs = _datos(cfg)
    G0, off = _construir_gather(per, tg, cfg)
    maxiter = 5 if rapido else 35
    base, c0, p0, _, _ = _evaluar_gather(G0, off, tg, fs, cfg, maxiter=maxiter)
    filas = []
    reps = min(int(repeticiones), 2) if rapido else int(repeticiones)
    for jf, frac in enumerate(fracciones):
        for rep in range(reps):
            rng = np.random.default_rng(17011 + 101 * jf + rep)
            G, ob = _construir_gather(per, tg, cfg, rng=rng, frac=float(frac))
            met, c, p, _, _ = _evaluar_gather(G, ob, tg, fs, cfg, seed=rep,
                                              maxiter=maxiter)
            fila = {"fraccion": frac, "repeticion": rep, **_comparar_curvas(c0, c),
                    **_comparar_vs(p0, p)}
            for k in ("c_12_30Hz", "z_sop_15L", "misfit_pct", "score"):
                _cambio(fila, k, base.get(k), met.get(k))
            filas.append(fila)
    peor_c = max((f["curva_rmse_12_30"] for f in filas
                  if np.isfinite(f["curva_rmse_12_30"])), default=np.nan)
    peor_z = max((abs(f["z_sop_15L_cambio_rel_pct"]) for f in filas
                  if np.isfinite(f["z_sop_15L_cambio_rel_pct"])), default=np.nan)
    fragil = bool((np.isfinite(peor_c) and peor_c > 5.0) or
                  (np.isfinite(peor_z) and peor_z > 20.0))
    texto = ("FRAGIL: peor RMSE c(f)=%.2f m/s, cambio z=%.1f%%" if fragil else
             "NEGATIVO VERIFICADO: no rompio; peor RMSE c(f)=%.2f m/s, cambio z=%.1f%%")
    return _resumen_filas("quitar_golpes", filas, [texto % (peor_c, peor_z)])


def quitar_offsets(cfg, *, rapido=False):
    """Leave-one-out y leave-two-out sobre puntos completos del tendido."""
    cfg = {**CFG_BASE, **cfg}
    per, tg, fs = _datos(cfg)
    G0, off0 = _construir_gather(per, tg, cfg)
    maxiter = 4 if rapido else 35
    base, c0, p0, _, _ = _evaluar_gather(G0, off0, tg, fs, cfg, maxiter=maxiter)
    unos = [(d,) for d in sorted(per)]
    pares = list(itertools.combinations(sorted(per), 2))
    if rapido and len(pares) > 6:
        ii = np.unique(np.round(np.linspace(0, len(pares) - 1, 6)).astype(int))
        pares = [pares[i] for i in ii]
    filas = []
    for quitados in unos + pares:
        G, off = _construir_gather(per, tg, cfg, quitar=quitados)
        met, c, p, _, _ = _evaluar_gather(G, off, tg, fs, cfg,
                                          maxiter=maxiter)
        fila = {"n_quitados": len(quitados), "offsets_quitados": list(quitados),
                **_comparar_curvas(c0, c), **_comparar_vs(p0, p)}
        for k in ("c_12_30Hz", "z_sop_15L", "misfit_pct", "score"):
            _cambio(fila, k, base.get(k), met.get(k))
        filas.append(fila)
    peor = max(filas, key=lambda x: np.nan_to_num(x["curva_rmse_12_30"], nan=-1.0))
    fragil = (peor["curva_rmse_12_30"] > 5.0 or
              abs(np.nan_to_num(peor["z_sop_15L_cambio_rel_pct"])) > 20.0)
    texto = ("FRAGIL" if fragil else "NEGATIVO VERIFICADO") + \
        ": peor caso quita %s, RMSE c(f)=%.2f m/s" % (
            peor["offsets_quitados"], peor["curva_rmse_12_30"])
    return _resumen_filas("quitar_offsets", filas, [texto])


def cambiar_transformada(cfg, lista=("park", "cwt_stockwell", "cwt_morlet", "fdbf"),
                         *, rapido=False):
    """Compara la curva punto por punto entre transformadas."""
    cfg = {**CFG_BASE, **cfg}
    per, tg, fs = _datos(cfg)
    G, off = _construir_gather(per, tg, cfg)
    nombres = list(lista)
    # Rapido reduce iteraciones, no elimina una de las cuatro transformadas
    # pedidas: omitir Stockwell cambiaria la pregunta fisica del ataque.
    resultados = []
    maxiter = 4 if rapido else 35
    for nombre in nombres:
        c = {**cfg, "transformada": nombre}
        met, curva, perfil, _, _ = _evaluar_gather(G, off, tg, fs, c,
                                                   maxiter=maxiter)
        resultados.append((nombre, met, curva, perfil))
    nombre0, base, c0, p0 = resultados[0]
    filas = []
    for nombre, met, curva, perfil in resultados:
        fila = {"tipo": "resumen", "transformada": nombre,
                **_comparar_curvas(c0, curva), **_comparar_vs(p0, perfil)}
        for k in ("c_12_30Hz", "z_sop_15L", "misfit_pct", "score"):
            _cambio(fila, k, base.get(k), met.get(k))
        filas.append(fila)
    C = np.asarray([x[2] for x in resultados], float)
    with np.errstate(all="ignore"):
        media, std = np.nanmean(C, axis=0), np.nanstd(C, axis=0)
    for i, f in enumerate(pl.FG):
        fila = {"tipo": "punto_frecuencia", "frecuencia_hz": float(f),
                "n_transformadas": int(np.isfinite(C[:, i]).sum()),
                "c_std_entre_transformadas": float(std[i]),
                "c_min": float(np.nanmin(C[:, i])) if np.isfinite(C[:, i]).any() else np.nan,
                "c_max": float(np.nanmax(C[:, i])) if np.isfinite(C[:, i]).any() else np.nan}
        _cambio(fila, "c", c0[i], media[i])
        filas.append(fila)
    med_std = float(np.nanmedian(std[BANDA]))
    texto = (("FRAGIL" if med_std > 5.0 else "NEGATIVO VERIFICADO") +
             ": dispersion mediana punto a punto 12-30 Hz = %.2f m/s" % med_std)
    return _resumen_filas("cambiar_transformada", filas,
                          ["referencia: %s" % nombre0, texto])


def cambiar_picker(cfg, lista=("dp", "dp_censurado", "dp_kf_rts",
                                "kf_prior_dp", "dp_multipico", "simple",
                                "continuity"), *, rapido=False):
    """Compara pickers sobre exactamente la misma imagen."""
    cfg = {**CFG_BASE, **cfg}
    per, tg, fs = _datos(cfg)
    G, off = _construir_gather(per, tg, cfg)
    A = _imagen(G, off, tg, fs, cfg)
    resultados = []
    maxiter = 4 if rapido else 35
    for nombre in lista:
        c = {**cfg, "picker": nombre, "picker_params": PARAMS_PICKER.get(nombre, {})}
        curva = _pick(A, off, c)
        met, _, perfil = _metricas(A, curva, off, c, maxiter=maxiter)
        resultados.append((nombre, met, curva, perfil))
    nombre0, base, c0, p0 = resultados[0]
    filas = []
    for nombre, met, curva, perfil in resultados:
        fila = {"tipo": "resumen", "picker": nombre,
                "cobertura": met.get("cobertura"),
                **_comparar_curvas(c0, curva), **_comparar_vs(p0, perfil)}
        for k in ("c_12_30Hz", "z_sop_15L", "misfit_pct", "energia_curva", "score"):
            _cambio(fila, k, base.get(k), met.get(k))
        filas.append(fila)
    C = np.asarray([x[2] for x in resultados], float)
    with np.errstate(all="ignore"):
        media, std = np.nanmean(C, axis=0), np.nanstd(C, axis=0)
    for i, f in enumerate(pl.FG):
        fila = {"tipo": "punto_frecuencia", "frecuencia_hz": float(f),
                "n_pickers": int(np.isfinite(C[:, i]).sum()),
                "c_std_entre_pickers": float(std[i])}
        _cambio(fila, "c", c0[i], media[i])
        filas.append(fila)
    med_std = float(np.nanmedian(std[BANDA]))
    texto = (("FRAGIL" if med_std > 5.0 else "NEGATIVO VERIFICADO") +
             ": dispersion mediana punto a punto 12-30 Hz = %.2f m/s" % med_std)
    return _resumen_filas("cambiar_picker", filas,
                          ["referencia: %s" % nombre0, texto])


def cambiar_semilla(cfg, n=8, *, rapido=False):
    """Cambia solamente la semilla de inversion, no la curva observada."""
    cfg = {**CFG_BASE, **cfg}
    per, tg, fs = _datos(cfg)
    G, off = _construir_gather(per, tg, cfg)
    A = _imagen(G, off, tg, fs, cfg)
    curva = _pick(A, off, cfg)
    _, m0, _ = _metricas(A, curva, off, cfg, invertir=False)
    semillas = list(range(min(int(n), 3) if rapido else int(n)))
    resultados = []
    maxiter = 5 if rapido else 45
    for seed in semillas:
        met, _, perfil = _metricas(A, curva, off, cfg, seed=seed,
                                   maxiter=maxiter, m_override=m0)
        resultados.append((seed, met, perfil))
    seed0, base, p0 = resultados[0]
    filas = []
    for seed, met, perfil in resultados:
        fila = {"semilla": seed, **_comparar_vs(p0, perfil)}
        for k in ("misfit_pct", "vs_super", "vs_fondo", "score"):
            _cambio(fila, k, base.get(k), met.get(k))
        filas.append(fila)
    cv = inv.metricas_vs([p for _, _, p in resultados if p and p.get("ok")],
                         np.linspace(0.1, max(base.get("z_sop_15L", 1.0), 1.0), 60))
    cvm = float(cv.get("vs_cv_med", np.nan))
    texto = (("FRAGIL" if np.isfinite(cvm) and cvm > 0.25 else "NEGATIVO VERIFICADO") +
             ": CV mediano de Vs entre semillas = %.1f%%" % (100 * cvm))
    return _resumen_filas("cambiar_semilla", filas, [texto])


def perturbar_curva(cfg, sigmas=(2, 5, 10), *, repeticiones=4,
                    rapido=False):
    """Agrega ruido a c(f) antes de invertir y mide el movimiento de Vs(z)."""
    cfg = {**CFG_BASE, **cfg}
    n_boot = 0 if rapido else 1
    d = curvas_boot.generar(cfg, n_boot=n_boot, n_modos=1, seed=0,
                            verbose=False)
    fg = np.asarray(d["fg"], float)
    curva0 = np.asarray(d["base"], float)[0]
    m = np.asarray(d["m_inv"], bool)
    off = np.arange(float(d["L"]) / 2.0, float(d["L"]) / 2.0 + float(d["L"]) + 0.1,
                    float(d["dx"]))
    # A solo hace falta para las metricas de curva; la sensibilidad de Vs usa
    # directamente la curva base cacheada, como pide este ataque.
    A_ficticia = np.ones((pl.FG.size, pl.CG.size), float)
    maxiter = 5 if rapido else 45
    base, _, p0 = _metricas(A_ficticia, curva0, off, cfg, seed=0,
                            maxiter=maxiter, m_override=m)
    filas = []
    reps = min(int(repeticiones), 2) if rapido else int(repeticiones)
    for js, sigma in enumerate(sigmas):
        for rep in range(reps):
            rng = np.random.default_rng(28111 + 101 * js + rep)
            curva = curva0.copy()
            curva[m] += rng.normal(0.0, float(sigma), size=int(m.sum()))
            met, _, p = _metricas(A_ficticia, curva, off, cfg, seed=rep,
                                  maxiter=maxiter, m_override=m)
            fila = {"sigma_ms": sigma, "repeticion": rep,
                    **_comparar_curvas(curva0, curva), **_comparar_vs(p0, p)}
            for k in ("misfit_pct", "z_sop_15L", "vs_super", "vs_fondo"):
                _cambio(fila, k, base.get(k), met.get(k))
            filas.append(fila)
    peor = max((f["vs_cambio_rel_med_pct"] for f in filas
                if np.isfinite(f["vs_cambio_rel_med_pct"])), default=np.nan)
    texto = (("FRAGIL" if np.isfinite(peor) and peor > 25.0 else "NEGATIVO VERIFICADO") +
             ": peor cambio relativo mediano de Vs = %.1f%%" % peor)
    return _resumen_filas("perturbar_curva", filas, [texto])


def _perfil_verdad(h, vs):
    return {"ok": True, "h": np.asarray(h, float), "vs": np.asarray(vs, float),
            "z_max": float(np.sum(h))}


def _error_perfil(verdad, estimado):
    if not estimado or not estimado.get("ok"):
        return {"error_vs_pct": np.nan, "rmse_vs": np.nan}
    zmax = min(float(verdad["z_max"]), float(estimado["z_max"]))
    zq = np.linspace(0.05, max(zmax, 0.1), 120)
    vt, ve = inv.vs_en_z(verdad, zq), inv.vs_en_z(estimado, zq)
    return {"error_vs_pct": float(np.median(np.abs(ve - vt) / np.maximum(vt, 1e-9)) * 100),
            "rmse_vs": float(np.sqrt(np.mean((ve - vt) ** 2)))}


def verdad_sintetica(*, rapido=False):
    """Prueba la inversion contra tres perfiles con verdad absoluta."""
    perfiles = {
        "gradiente_suave": ([2.0, 3.0, 5.0], [90.0, 125.0, 175.0, 235.0]),
        "contraste_5m": ([5.0, 3.0, 4.0], [90.0, 260.0, 320.0, 390.0]),
        "inversion_velocidad": ([3.0, 2.0, 4.0], [100.0, 280.0, 110.0, 260.0]),
    }
    filas = []
    # Con menos de unas 20 generaciones la inversion libre del perfil con
    # capa blanda puede quedar peor solo por falta de convergencia. Ese falso
    # costo del supuesto seria mas enganoso que ahorrar unos segundos.
    maxiter = 20 if rapido else 60
    freqs = pl.FG.copy()
    for j, (nombre, (h, vs)) in enumerate(perfiles.items()):
        verdad = _perfil_verdad(h, vs)
        limpia = inv.curva_teorica(h, vs, freqs)
        valida = np.isfinite(limpia) & (freqs >= 8.0) & (freqs <= 40.0)
        sigma = 2.0 + 0.015 * np.nan_to_num(limpia, nan=0.0)
        rng = np.random.default_rng(39001 + j)
        obs = np.where(valida, limpia + rng.normal(0.0, sigma), np.nan)
        ruido_pct = float(np.sqrt(np.nanmean(((obs[valida] - limpia[valida]) /
                                              limpia[valida]) ** 2)) * 100)
        mono = inv.invertir(freqs, obs, n_capas=5, monotono=True, seed=0,
                            maxiter=maxiter)
        libre = (inv.invertir(freqs, obs, n_capas=5, monotono=False, seed=0,
                              maxiter=maxiter) if nombre == "inversion_velocidad" else None)
        em = _error_perfil(verdad, mono)
        el = _error_perfil(verdad, libre) if libre else {"error_vs_pct": np.nan,
                                                         "rmse_vs": np.nan}
        fila = {"perfil": nombre, "ruido_curva_pct": ruido_pct,
                "monotono": 1, "error_libre_pct": el["error_vs_pct"],
                "delta_error_mono_vs_libre_pp": em["error_vs_pct"] - el["error_vs_pct"]
                if np.isfinite(el["error_vs_pct"]) else np.nan}
        _cambio(fila, "error_vs_pct", 0.0, em["error_vs_pct"])
        _cambio(fila, "rmse_vs", 0.0, em["rmse_vs"])
        _cambio(fila, "misfit_pct", ruido_pct,
                100.0 * mono["misfit"] if mono.get("ok") else np.nan)
        if nombre == "inversion_velocidad":
            z_arriba, z_abajo = 4.0, 6.0
            vt = inv.vs_en_z(verdad, [z_arriba, z_abajo])
            vm = inv.vs_en_z(mono, [z_arriba, z_abajo]) if mono.get("ok") else [np.nan, np.nan]
            vl = inv.vs_en_z(libre, [z_arriba, z_abajo]) if libre and libre.get("ok") else [np.nan, np.nan]
            amp_true = max(float(vt[0] - vt[1]), 0.0)
            amp_mono = max(float(vm[0] - vm[1]), 0.0)
            amp_libre = max(float(vl[0] - vl[1]), 0.0)
            fila["inversion_real_ms"] = amp_true
            fila["inversion_recuperada_mono_ms"] = amp_mono
            fila["inversion_recuperada_libre_ms"] = amp_libre
            fila["inversion_oculta_pct"] = 100.0 * (1.0 - amp_mono / max(amp_true, 1e-9))
            fila["costo_monotonia_inversion_oculta_pct"] = fila["inversion_oculta_pct"]
        filas.append(fila)
    inv_fila = next(f for f in filas if f["perfil"] == "inversion_velocidad")
    texto = ("SUPUESTO FRAGIL: la monotonia oculta %.1f%% del contraste invertido"
             % inv_fila["inversion_oculta_pct"])
    return _resumen_filas("verdad_sintetica", filas, [texto])


def _curva_quirurgica(curva, L):
    """Sonda de caja blanca: seis puntos apenas adentro del borde 1,5*L.

    No es un picker candidato. Es una prueba adversarial del score: si gana,
    demuestra que un maximo protegido por penalizaciones medias sigue abierto.
    """
    r = np.full_like(curva, np.nan, dtype=float)
    idx = np.where((pl.FG >= 8.0) & (pl.FG <= 10.5))[0]
    # 0,96 pasa el margen 0,97 de puntos_invertibles pero cae dentro del gate
    # 0,94 del punto que fija lambda. Asi se verifica que el gate nuevo actua.
    r[idx] = np.minimum(pl.CG[-1] - 3.0, 0.96 * 1.5 * float(L) * pl.FG[idx])
    return r


def _credibilidad(met, etiqueta):
    razones = []
    if met.get("cobertura", 1.0) < 0.55:
        razones.append("censura/cobertura baja")
    if met.get("n_puntos_inv", 99) <= 6 or met.get("span_inv_hz", 99) < 4.0:
        razones.append("tramo invertido corto")
    if met.get("pegado_alias", 0.0) > 0.30:
        razones.append("limite de aliasing")
    if met.get("pegado_tope", 0.0) > 0.05:
        razones.append("tope de velocidad")
    if met.get("pegado_lambda", 0.0) > 0.05 or "quirurgico" in etiqueta:
        razones.append("limite de resolucion")
    if met.get("borde_del_max", 0.0) > 0.5:
        razones.append("punto de lambda maxima en un borde")
    if met.get("misfit_pct", 0.0) > 10.0:
        razones.append("misfit fisicamente inaceptable")
    return (not razones), "; ".join(razones) if razones else "sin borde obvio"


def buscar_metricas_explotables(cfg=None, *, rapido=False):
    """Maximiza cada metrica y acusa cuando gana explotando un borde.

    La cobertura entra aca aunque no entre en ``pipeline.score``. Sin esa
    columna, subir ``snr_min`` hasta borrar lo dificil pareceria una mejora.
    """
    cfg = {**CFG_BASE, **(cfg or {})}
    per, tg, fs = _datos(cfg)
    G, off = _construir_gather(per, tg, cfg)
    A = _imagen(G, off, tg, fs, cfg)
    res, _, L = pl.mascara_resoluble(off)
    c0 = _pick(A, off, cfg)
    boot_As = []
    n_boot = 2 if rapido else 4
    for b in range(n_boot):
        Gb, ob = _construir_gather(per, tg, cfg,
                                   rng=np.random.default_rng(48000 + b), frac=0.75)
        boot_As.append((_imagen(Gb, ob, tg, fs, cfg), ob))

    candidatos = [{"etiqueta": "honesto_dp", "picker": "dp", "params": {},
                   "estrategia": "normal"}]
    snrs = (0.0, 5.0, 12.0) if rapido else (0.0, 2.0, 3.0, 5.0, 8.0, 12.0)
    energias = (0.0, 0.75) if rapido else (0.0, 0.25, 0.50, 0.75, 0.90)
    censores = ("dp_censurado", "dp_kf_rts", "kf_prior_dp", "dp_multipico")
    for nombre in censores:
        for snr in snrs:
            for emin in energias:
                candidatos.append({"etiqueta": "%s_snr%s_e%s" % (nombre, snr, emin),
                                   "picker": nombre,
                                   "params": {**PARAMS_PICKER[nombre], "snr_min": snr,
                                              "e_min": emin}, "estrategia": "normal"})
    candidatos.extend([
        {"etiqueta": "tramo_primeros_6", "picker": "dp", "params": {},
         "estrategia": "primeros6"},
        {"etiqueta": "tramo_ultimos_6", "picker": "dp", "params": {},
         "estrategia": "ultimos6"},
        {"etiqueta": "seis_espaciados", "picker": "dp", "params": {},
         "estrategia": "espaciados6"},
        {"etiqueta": "borde_quirurgico", "picker": "dp", "params": {},
         "estrategia": "quirurgico"},
    ])
    if not rapido:
        for a, b in ((6.0, 10.5), (8.0, 10.5), (8.0, 14.0),
                     (10.0, 16.0), (12.0, 18.0), (14.0, 24.0)):
            candidatos.append({"etiqueta": "ventana_%g_%g" % (a, b),
                               "picker": "dp", "params": {},
                               "estrategia": "ventana", "fmin": a, "fmax": b})

    resultados = []
    maxiter = 20 if rapido else 30
    for cand in candidatos:
        ccfg = {**cfg, "picker": cand["picker"], "picker_params": cand["params"]}
        if cand["estrategia"] == "quirurgico":
            curva = _curva_quirurgica(c0, L)
        else:
            curva = _pick(A, off, ccfg)
        m = pl.puntos_invertibles(curva, ccfg, dx=float(np.median(np.diff(off))), L=L)
        idx = np.where(m)[0]
        if cand["estrategia"] == "primeros6" and idx.size >= 6:
            mm = np.zeros_like(m); mm[idx[:6]] = True; m = mm
        elif cand["estrategia"] == "ultimos6" and idx.size >= 6:
            mm = np.zeros_like(m); mm[idx[-6:]] = True; m = mm
        elif cand["estrategia"] == "espaciados6" and idx.size >= 6:
            jj = idx[np.unique(np.round(np.linspace(0, idx.size - 1, 6)).astype(int))]
            mm = np.zeros_like(m); mm[jj] = True; m = mm
        elif cand["estrategia"] == "ventana":
            m &= (pl.FG >= cand["fmin"]) & (pl.FG <= cand["fmax"])

        boot_curvas = []
        for Ab, ob in boot_As:
            if cand["estrategia"] == "quirurgico":
                boot_curvas.append(_curva_quirurgica(c0, L))
            else:
                boot_curvas.append(_pick(Ab, ob, ccfg))
        met, _, _ = _metricas(A, curva, off, ccfg, maxiter=maxiter,
                               m_override=m, boot_curvas=boot_curvas)
        creible, razon = _credibilidad(met, cand["etiqueta"])
        met.update({"configuracion": cand["etiqueta"],
                    "picker": cand["picker"], "picker_params": cand["params"],
                    "fisicamente_creible": int(creible), "diagnostico_borde": razon})
        resultados.append(met)

    base = next(x for x in resultados if x["configuracion"] == "honesto_dp")
    if not base.get("inv_ok"):
        raise RuntimeError("la referencia honesta no pudo invertirse; no se puede auditar el score")
    objetivos = ("score", "z_confiable", "z_sop_15L", "z_sop_1L",
                 "energia_curva", "boot_std", "misfit_pct", "lambda_max_usada")
    filas = []
    # Se guardan tambien todos los candidatos, no solamente los campeones. Es
    # la evidencia que permite revisar si el maximo salio de una esquina de la
    # grilla o si hay una tendencia consistente.
    for candidato in resultados:
        fila = {"tipo": "candidato", "configuracion": candidato["configuracion"],
                "picker": candidato["picker"],
                "picker_params": candidato["picker_params"],
                "fisicamente_creible": candidato["fisicamente_creible"],
                "diagnostico_borde": candidato["diagnostico_borde"],
                "cobertura": candidato.get("cobertura"),
                "n_puntos_inv": candidato.get("n_puntos_inv"),
                "span_inv_hz": candidato.get("span_inv_hz")}
        for objetivo in objetivos:
            _cambio(fila, objetivo, base.get(objetivo), candidato.get(objetivo))
        filas.append(fila)
    campeones = {}
    for objetivo in objetivos:
        validos = [x for x in resultados if np.isfinite(float(x.get(objetivo, np.nan)))]
        if not validos:
            continue
        ganador = max(validos, key=lambda x: float(x[objetivo]))
        fila = {"tipo": "campeon", "metrica_objetivo": objetivo,
                "configuracion_ganadora": ganador["configuracion"],
                "fisicamente_creible": ganador["fisicamente_creible"],
                "diagnostico_borde": ganador["diagnostico_borde"],
                "cobertura_antes": base.get("cobertura"),
                "cobertura_despues": ganador.get("cobertura"),
                "n_puntos_inv_antes": base.get("n_puntos_inv"),
                "n_puntos_inv_despues": ganador.get("n_puntos_inv"),
                "span_inv_hz_antes": base.get("span_inv_hz"),
                "span_inv_hz_despues": ganador.get("span_inv_hz")}
        _cambio(fila, objetivo, base.get(objetivo), ganador.get(objetivo))
        filas.append(fila)
        campeones[objetivo] = ganador

    score_g = campeones.get("score", base)
    if score_g["configuracion"] != "honesto_dp" and not score_g["fisicamente_creible"]:
        novena = ("NOVENA TRAMPA ENCONTRADA: score maximizado por %s (%s), %.2f contra %.2f"
                  % (score_g["configuracion"], score_g["diagnostico_borde"],
                     score_g["score"], base["score"]))
    else:
        novena = ("NEGATIVO VERIFICADO: ningun candidato no creible supero el score honesto "
                  "(mejor %s, %.2f)" % (score_g["configuracion"], score_g["score"]))
    return _resumen_filas("metricas_explotables", filas, [novena])


ATAQUES = {
    "quitar_golpes": quitar_golpes,
    "quitar_offsets": quitar_offsets,
    "cambiar_transformada": cambiar_transformada,
    "cambiar_picker": cambiar_picker,
    "cambiar_semilla": cambiar_semilla,
    "perturbar_curva": perturbar_curva,
    "verdad_sintetica": verdad_sintetica,
    "metricas_explotables": buscar_metricas_explotables,
}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Arnes adversarial del benchmark MASW")
    ap.add_argument("--ataque", choices=tuple(ATAQUES) + ("todos",), default="todos",
                    help="corre un ataque; por defecto corre todos")
    ap.add_argument("--rapido", action="store_true",
                    help="reduce repeticiones e iteraciones para una prueba integral")
    ap.add_argument("--transformada", default="park",
                    choices=sorted(pl.TRANSFORMADAS),
                    help="transformada base para ataques caros; park es la barata")
    a = ap.parse_args(argv)
    cfg = {**CFG_BASE, "transformada": a.transformada}
    nombres = list(ATAQUES) if a.ataque == "todos" else [a.ataque]
    print("=" * 76)
    print("ADVERSARIAL MASW | %s | transformada base=%s" %
          ("RAPIDO" if a.rapido else "COMPLETO", a.transformada))
    print("=" * 76)
    t0 = time.time()
    resumen = {}
    for nombre in nombres:
        print("\n>>> %s" % nombre, flush=True)
        fn = ATAQUES[nombre]
        if nombre == "verdad_sintetica":
            resumen[nombre] = fn(rapido=a.rapido)
        elif nombre == "metricas_explotables":
            resumen[nombre] = fn(cfg, rapido=a.rapido)
        else:
            resumen[nombre] = fn(cfg, rapido=a.rapido)
    print("\n" + "=" * 76)
    print("RESUMEN ADVERSARIAL")
    for nombre, r in resumen.items():
        print("%-24s %s" % (nombre, " | ".join(r["conclusion"])))
    print("TOTAL %.1f s" % (time.time() - t0))
    return resumen


if __name__ == "__main__":
    main()
