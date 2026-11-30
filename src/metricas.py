"""Metricas y niveles de riesgo compartidos por todos los modelos (secciones 5.6 y 5.7).

    evaluar(...)          PR-AUC, ROC-AUC, Brier, recall y PAI en alto + critico
    cortes_niveles(p)     cortes de probabilidad para critico (5%), alto (10%), medio (25%), bajo (60%)
    asignar_niveles(...)  nivel de cada celda-dia
    tabla_niveles(...)    tasa real de fallas por nivel y si sube de forma monotona
    guardar_metricas(...) agrega o reemplaza la fila de un modelo en data/processed/metricas_modelos.csv
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402

NIVELES = ["bajo", "medio", "alto", "critico"]
# Proporcion acumulada de celdas-dia por debajo de cada corte: bajo 60%, medio 25%, alto 10%, critico 5%
CUANTILES = [0.60, 0.85, 0.95]
FRACCION_ALTO_CRITICO = 0.15


def _marcar_top(p: np.ndarray, frac: float) -> np.ndarray:
    """Marca el frac superior por probabilidad (desempates al azar estable para no premiar empates)."""
    p = np.asarray(p, dtype=float)
    orden = np.lexsort((np.random.default_rng(0).random(len(p)), -p))
    marca = np.zeros(len(p), dtype=bool)
    marca[orden[: int(round(frac * len(p)))]] = True
    return marca


def recall_top(y, p, frac: float = FRACCION_ALTO_CRITICO) -> float:
    """% de celdas-dia con falla que caen en el frac de mayor probabilidad."""
    y = np.asarray(y)
    return float(y[_marcar_top(p, frac)].sum() / max(y.sum(), 1))


def pai(n_fallas, p, area, frac: float = FRACCION_ALTO_CRITICO) -> float:
    """Indice de precision predictiva: % de fallas capturadas / % de area marcada."""
    n_fallas, area = np.asarray(n_fallas, dtype=float), np.asarray(area, dtype=float)
    m = _marcar_top(p, frac)
    pct_fallas = n_fallas[m].sum() / max(n_fallas.sum(), 1e-9)
    pct_area = area[m].sum() / max(area.sum(), 1e-9)
    return float(pct_fallas / pct_area) if pct_area > 0 else float("nan")


def evaluar(modelo: str, y, p, n_fallas=None, area=None, conjunto: str = "prueba", notas: str = "") -> dict:
    y, p = np.asarray(y), np.asarray(p, dtype=float)
    fila = {
        "modelo": modelo, "conjunto": conjunto, "n": len(y), "tasa_positivos": float(y.mean()),
        "pr_auc": float(average_precision_score(y, p)),
        "roc_auc": float(roc_auc_score(y, p)),
        "brier": float(brier_score_loss(y, np.clip(p, 0, 1))),
        "recall_alto_critico": recall_top(y, p),
    }
    if n_fallas is not None and area is not None:
        fila["pai_alto_critico"] = pai(n_fallas, p, area)
    fila["notas"] = notas
    return fila


def cortes_niveles(p_validacion) -> np.ndarray:
    """Cortes fijados en el conjunto de validacion (seccion 5.6)."""
    return np.quantile(np.asarray(p_validacion, dtype=float), CUANTILES)


def asignar_niveles(p, cortes) -> pd.Categorical:
    idx = np.searchsorted(np.asarray(cortes), np.asarray(p, dtype=float), side="right")
    return pd.Categorical.from_codes(idx, categories=NIVELES, ordered=True)


def tabla_niveles(y, niveles) -> tuple[pd.DataFrame, bool]:
    """Tasa real de fallas por nivel; la condicion de validez es que suba de bajo a critico."""
    t = (pd.DataFrame({"y": np.asarray(y), "nivel": niveles})
         .groupby("nivel", observed=False)["y"].agg(celdas_dia="size", con_falla="sum", tasa_real="mean"))
    t["pct_celdas_dia"] = 100 * t["celdas_dia"] / t["celdas_dia"].sum()
    t["pct_fallas"] = 100 * t["con_falla"] / t["con_falla"].sum()
    monotona = bool(t["tasa_real"].is_monotonic_increasing)
    return t, monotona


def guardar_metricas(filas: list[dict], archivo: Path = cfg.ARCH_METRICAS) -> pd.DataFrame:
    nuevas = pd.DataFrame(filas)
    if archivo.exists():
        viejas = pd.read_csv(archivo)
        clave = set(zip(nuevas["modelo"], nuevas["conjunto"]))
        viejas = viejas[[(m, c) not in clave for m, c in zip(viejas["modelo"], viejas["conjunto"])]]
        nuevas = pd.concat([viejas, nuevas], ignore_index=True)
    nuevas.to_csv(archivo, index=False)
    return nuevas
