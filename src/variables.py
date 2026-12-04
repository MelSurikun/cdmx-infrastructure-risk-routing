"""S3 tarea 13 · Ingenieria de variables para la tabla celda x dia (seccion 5.3 del documento de contexto).

Todas las variables del dia t usan solo eventos con fecha <= t. La variable objetivo usa los dias t+1 a t+3.
Se trabaja con matrices celda x dia de conteos, asi las ventanas son restas de sumas acumuladas.
El diccionario de cada variable esta en docs/diccionario_variables.md.
"""

from __future__ import annotations

import sys
from pathlib import Path

import h3
import numpy as np
import pandas as pd
from scipy import sparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402

FAMILIAS_HISTORIAL = ["bache", "coladera", "desazolve", "fuga", "socavon", "otra_drenaje", "encharcamiento"]
VENTANAS_ENCHARCAMIENTO = [1, 3, 7]  # dias; se ajustan con la prueba de Knox (t10)
VENTANAS_HISTORIAL = [30, 90]
VARIABLES_ESTATICAS = ["peligro_inundacion", "peligro_inundacion_max", "km_via", "densidad_vial",
                       "pct_vias_primarias", "pob", "densidad_pob", "pct_sin_internet", "ids", "pct_area_urbana",
                       "factor_subregistro"]


def matriz_conteos(hechos: pd.DataFrame, celdas: list[str], fechas: pd.DatetimeIndex,
                   familias: list[str] | None = None) -> np.ndarray:
    """Conteo de eventos por celda (filas) y dia (columnas)."""
    h = hechos if familias is None else hechos[hechos["familia"].isin(familias)]
    i = pd.Index(celdas).get_indexer(h["celda_h3"])
    j = fechas.get_indexer(pd.to_datetime(h["fecha"]))
    ok = (i >= 0) & (j >= 0)
    m = np.zeros((len(celdas), len(fechas)), dtype=np.float32)
    np.add.at(m, (i[ok], j[ok]), 1)
    return m


def suma_ventana(m: np.ndarray, w: int) -> np.ndarray:
    """Suma de los dias [t-w+1, t] para cada t (incluye el dia t)."""
    s = np.concatenate([np.zeros((m.shape[0], 1), dtype=np.float64), np.cumsum(m, axis=1, dtype=np.float64)], axis=1)
    t = np.arange(m.shape[1])
    ini = np.maximum(0, t + 1 - w)
    return (s[:, t + 1] - s[:, ini]).astype(np.float32)


def suma_futura(m: np.ndarray, h: int) -> np.ndarray:
    """Suma de los dias [t+1, t+h]; NaN cuando la ventana se sale del periodo."""
    s = np.concatenate([np.zeros((m.shape[0], 1), dtype=np.float64), np.cumsum(m, axis=1, dtype=np.float64)], axis=1)
    n = m.shape[1]
    t = np.arange(n)
    fin = np.minimum(n, t + 1 + h)
    out = (s[:, fin] - s[:, t + 1]).astype(np.float32)
    out[:, t + h >= n] = np.nan
    return out


def dias_desde_ultimo(m: np.ndarray, tope: int = 365) -> np.ndarray:
    """Dias desde el ultimo evento hasta t (0 si hubo evento el dia t; tope si nunca hubo)."""
    out = np.empty_like(m)
    ultimo = np.full(m.shape[0], -np.inf)
    for t in range(m.shape[1]):
        ultimo = np.where(m[:, t] > 0, t, ultimo)
        out[:, t] = np.minimum(t - ultimo, tope)
    return out


def matriz_vecinas(celdas: list[str]) -> sparse.csr_matrix:
    """Adyacencia del anillo k = 1 (6 vecinas), sin la celda misma."""
    idx = {c: k for k, c in enumerate(celdas)}
    filas, cols = [], []
    for c, k in idx.items():
        for v in h3.grid_disk(c, 1):
            if v != c and v in idx:
                filas.append(k)
                cols.append(idx[v])
    return sparse.csr_matrix((np.ones(len(filas), dtype=np.float32), (filas, cols)), shape=(len(celdas), len(celdas)))


def eventos_modelables(hechos: pd.DataFrame) -> pd.DataFrame:
    """Eventos con celda y con nivel de ubicacion aceptado para el modelo."""
    return hechos[hechos["celda_h3"].notna() & hechos["nivel_ubicacion"].isin(cfg.NIVELES_UBICACION_OBJETIVO)]


def calcular_variables(hechos: pd.DataFrame, celdas: pd.DataFrame, fechas: pd.DatetimeIndex) -> dict[str, np.ndarray]:
    """Devuelve {nombre: matriz celda x dia} con las variables dinamicas y la objetivo."""
    hechos = eventos_modelables(hechos)
    lista = celdas["celda_h3"].tolist()
    A = matriz_vecinas(lista)
    v: dict[str, np.ndarray] = {}

    ench = matriz_conteos(hechos, lista, fechas, [cfg.FAMILIA_PRIMARIA])
    ench_vec = np.asarray(A @ ench, dtype=np.float32)
    for w in VENTANAS_ENCHARCAMIENTO:
        v[f"ench_celda_{w}d"] = suma_ventana(ench, w)
        v[f"ench_vecinas_{w}d"] = suma_ventana(ench_vec, w)

    for fam in FAMILIAS_HISTORIAL:
        m = matriz_conteos(hechos, lista, fechas, [fam])
        for w in VENTANAS_HISTORIAL:
            v[f"hist_{fam}_{w}d"] = suma_ventana(m, w)

    obj = matriz_conteos(hechos, lista, fechas, cfg.FAMILIAS_OBJETIVO)
    obj_vec = np.asarray(A @ obj, dtype=np.float32)
    v["fallas_7d"] = suma_ventana(obj, 7)
    v["fallas_vecinas_7d"] = suma_ventana(obj_vec, 7)
    v["fallas_vecinas_30d"] = suma_ventana(obj_vec, 30)
    v["dias_desde_ultima_falla"] = dias_desde_ultimo(obj)

    # Aproximacion de lluvia: encharcamientos en toda la ciudad (mismo valor para todas las celdas)
    ciudad = ench.sum(axis=0, keepdims=True)
    v["ench_ciudad_1d"] = np.repeat(suma_ventana(ciudad, 1), len(lista), axis=0)
    v["ench_ciudad_3d"] = np.repeat(suma_ventana(ciudad, 3), len(lista), axis=0)

    # Objetivo: fallas secundarias en t+1 a t+HORIZONTE
    v["n_fallas_72h"] = suma_futura(obj, cfg.HORIZONTE_DIAS)
    return v


def a_tabla(v: dict[str, np.ndarray], celdas: pd.DataFrame, fechas: pd.DatetimeIndex) -> pd.DataFrame:
    """Pasa las matrices a formato largo (una fila por celda y dia) y agrega variables de tiempo y estaticas."""
    nc, nd = len(celdas), len(fechas)
    df = pd.DataFrame({
        "celda_h3": np.repeat(celdas["celda_h3"].to_numpy(), nd),
        "fecha": np.tile(fechas.to_numpy(), nc),
    })
    for nombre, m in v.items():
        df[nombre] = m.reshape(-1)
    df["mes"] = df["fecha"].dt.month.astype("int8")
    df["dia_semana"] = df["fecha"].dt.dayofweek.astype("int8")
    df["temporada_lluvias"] = df["mes"].isin(cfg.MESES_LLUVIA).astype("int8")
    est = celdas.set_index("celda_h3")[[c for c in VARIABLES_ESTATICAS if c in celdas.columns]]
    df = df.join(est, on="celda_h3")
    return df
