"""S3 tarea 12 · Tabla de modelado celda x dia (data/processed/modelado.parquet).

Una fila por celda H3 res 8 y dia t de 2023 (del 1 de enero al 28 de diciembre, porque la ventana
objetivo de 72 h necesita los tres dias siguientes). Columnas:
    variables de la seccion 5.3 (ver src/variables.py y docs/diccionario_variables.md); factor_subregistro
                      viene de src/sesgo_reporte.py (correrlo antes)
    y                 1 si hay al menos una falla secundaria en la celda en los dias t+1 a t+3
    n_fallas_72h      cuantas fallas hubo en esa ventana
    particion         'entrenamiento' (ene a jul) o 'prueba' (ago a dic)
    en_hueco_abril    la ventana [t, t+3] toca el hueco de captura de abril (12 al 30)
    historia_completa t tiene al menos 90 dias de historia (desde el 31 de marzo)

Uso: python src/modelado.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402
from variables import a_tabla, calcular_variables  # noqa: E402


def construir() -> pd.DataFrame:
    hechos = pd.read_parquet(cfg.ARCH_HECHOS, columns=["familia", "fecha", "celda_h3", "nivel_ubicacion"])
    celdas = pd.read_parquet(cfg.ARCH_CELDAS).drop(columns="geometry", errors="ignore")
    # factor_subregistro (t11): propension social a reportar, ajustada solo con enero a julio
    if cfg.ARCH_SUBREGISTRO.exists():
        sub = pd.read_parquet(cfg.ARCH_SUBREGISTRO, columns=["celda_h3", "factor_subregistro"])
        celdas = celdas.merge(sub, on="celda_h3", how="left")
    fechas = pd.date_range(cfg.FECHA_INICIO, cfg.FECHA_FIN, freq="D")

    df = a_tabla(calcular_variables(hechos, celdas, fechas), celdas, fechas)
    df = df[df["n_fallas_72h"].notna()].copy()
    df["y"] = (df["n_fallas_72h"] > 0).astype("int8")
    df["particion"] = (df["fecha"] <= cfg.FIN_ENTRENAMIENTO).map({True: "entrenamiento", False: "prueba"})
    hueco_ini, hueco_fin = pd.Timestamp("2023-04-12"), pd.Timestamp("2023-04-30")
    df["en_hueco_abril"] = ((df["fecha"] + pd.Timedelta(days=cfg.HORIZONTE_DIAS) >= hueco_ini)
                            & (df["fecha"] <= hueco_fin)).astype("int8")
    df["historia_completa"] = (df["fecha"] >= pd.Timestamp(cfg.FECHA_INICIO) + pd.Timedelta(days=89)).astype("int8")
    return df.reset_index(drop=True)


def main() -> None:
    df = construir()
    df.to_parquet(cfg.ARCH_MODELADO, index=False)
    print(f"Guardado {cfg.ARCH_MODELADO.relative_to(cfg.RAIZ)}: {len(df):,} filas x {df.shape[1]} columnas "
          f"({df.celda_h3.nunique():,} celdas x {df.fecha.nunique()} dias)")
    print(f"Proporcion de positivos (y = 1): {df.y.mean():.2%}")
    print(df.groupby("particion")["y"].agg(filas="size", positivos="sum", tasa="mean").to_string())


if __name__ == "__main__":
    main()
