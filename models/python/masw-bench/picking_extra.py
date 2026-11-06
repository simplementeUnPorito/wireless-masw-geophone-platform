"""Pickers adicionales para imagenes de dispersion."""
from __future__ import annotations

import numpy as np
from sklearn.cluster import DBSCAN

from picking import detect_peaks


def _peak_cloud(A, fgrid, cgrid, mask):
    """Construye puntos (f, c, amplitud, fila) desde maximos locales."""
    image = np.asarray(A, dtype=np.float64)
    fgrid = np.asarray(fgrid, dtype=np.float64).reshape(-1)
    cgrid = np.asarray(cgrid, dtype=np.float64).reshape(-1)
    if image.shape != (fgrid.size, cgrid.size):
        raise ValueError("A debe tener forma (len(fgrid), len(cgrid))")
    if mask is not None:
        valid_mask = np.asarray(mask, dtype=bool)
        if valid_mask.shape != image.shape:
            raise ValueError("mask debe tener la misma forma que A")
    else:
        valid_mask = np.ones(image.shape, dtype=bool)
    points = []
    rows = []
    indices = []
    for i in range(fgrid.size):
        valid = valid_mask[i] & np.isfinite(image[i])
        row = np.where(valid, np.maximum(image[i], 0.0), 0.0)
        if not np.any(row > 0):
            continue
        peaks = detect_peaks(row, cgrid)
        peaks = peaks[valid[peaks]]
        for j in peaks:
            points.append((fgrid[i], cgrid[j], row[j]))
            rows.append(i)
            indices.append(j)
    if not points:
        return (np.empty((0, 3), dtype=np.float64),
                np.empty(0, dtype=np.int64), np.empty(0, dtype=np.int64))
    return (np.asarray(points, dtype=np.float64),
            np.asarray(rows, dtype=np.int64), np.asarray(indices, dtype=np.int64))


def _cluster_results(A, fgrid, cgrid, mask, eps_f, eps_c, min_muestras):
    """Agrupa la nube y devuelve curvas con peso y velocidad mediana."""
    if not np.isfinite(eps_f) or eps_f <= 0 or not np.isfinite(eps_c) or eps_c <= 0:
        raise ValueError("eps_f y eps_c deben ser positivos")
    if int(min_muestras) < 1:
        raise ValueError("min_muestras debe ser al menos uno")
    cloud, rows, indices = _peak_cloud(A, fgrid, cgrid, mask)
    if cloud.shape[0] == 0:
        return []
    normalized = np.column_stack((cloud[:, 0] / float(eps_f),
                                  cloud[:, 1] / float(eps_c)))
    labels = DBSCAN(eps=1.0, min_samples=int(min_muestras)).fit_predict(normalized)
    results = []
    for label in np.unique(labels[labels >= 0]):
        members = np.flatnonzero(labels == label)
        curve = np.full(len(fgrid), np.nan, dtype=np.float64)
        for row in np.unique(rows[members]):
            same_row = members[rows[members] == row]
            best = same_row[int(np.argmax(cloud[same_row, 2]))]
            curve[row] = cgrid[indices[best]]
        results.append({
            "curve": curve,
            "weight": float(np.sum(cloud[members, 2])),
            "median": float(np.median(cloud[members, 1])),
        })
    return results


def pick_clustering_modos(A, fgrid, cgrid, mask=None, eps_f=3.0,
                          eps_c=12.0, min_muestras=4, **kw):
    """Devuelve una curva por cluster DBSCAN, ordenadas como M0, M1, M2.

    Se detectan maximos locales por fila y se agrupan las coordenadas
    normalizadas ``(f/eps_f, c/eps_c)``. Cada fila conserva el pico de mayor
    amplitud dentro del cluster. Las curvas se ordenan por velocidad mediana
    creciente; esa convencion interpreta M0 como la rama coherente mas lenta.

    DBSCAN no garantiza que cada cluster corresponda a un modo fisico. Los
    parametros deben escalarse a la resolucion y continuidad esperadas. Los
    puntos no finitos, enmascarados o clasificados como ruido se omiten.
    """
    results = _cluster_results(A, fgrid, cgrid, mask, eps_f, eps_c, min_muestras)
    results.sort(key=lambda item: (item["median"], -item["weight"]))
    return [item["curve"] for item in results]


def pick_clustering(A, fgrid, cgrid, mask=None, eps_f=3.0, eps_c=12.0,
                    min_muestras=4, **kw):
    """Selecciona la rama coherente mas lenta entre los clusters con peso.

    El peso de un cluster es la amplitud acumulada de sus picos. Primero se
    descartan los clusters cuyo peso es menor que el maximo; si hay empate se
    elige el de menor velocidad mediana, asociado por convencion a M0. Si no
    hay ningun cluster valido devuelve una curva completa de NaN.

    La amplitud solo decide entre clusters de igual coherencia observada; la
    identificacion del modo fundamental sigue siendo una hipotesis fisica.
    """
    fgrid = np.asarray(fgrid, dtype=np.float64).reshape(-1)
    results = _cluster_results(A, fgrid, cgrid, mask, eps_f, eps_c, min_muestras)
    if not results:
        return np.full(fgrid.size, np.nan, dtype=np.float64)
    max_weight = max(item["weight"] for item in results)
    strongest = [item for item in results
                 if np.isclose(item["weight"], max_weight, rtol=1e-12, atol=0.0)]
    return min(strongest, key=lambda item: item["median"])["curve"]
