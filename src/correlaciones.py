"""S3 tarea 32 · Analisis de correlacion de las variables del modelo (exploracion, P6 §7).

Pregunta: ¿que variables se mueven junto con la falla (y) y cuales repiten la misma informacion entre si?

Datos: las filas de entrenamiento de la tabla celda x dia (enero a julio de 2023, 383,508 filas) sin el hueco de
abril (en_hueco_abril = 0: ahi y = 0 es falta de captura, no ausencia de falla), con las 42 variables del mejor
modelo (las de modelado.parquet mas las 3 de historia que calcula src/modelos.py). Se usa solo el entrenamiento
para no mirar la prueba.

    Pearson   correlacion lineal con los valores tal cual (sensible a los valores extremos de los conteos)
    Spearman  correlacion de los rangos: mide si suben juntas aunque no sea en linea recta. Como casi todas las
              variables son conteos muy sesgados (la mayoria de las celdas-dia vale 0), es la mas confiable aqui
    Con y (0/1), Pearson es la correlacion punto-biserial y Spearman la de rangos con dos grupos.

Correlacion no es causa: una variable puede correlacionar con y porque comparte una causa con ella (la lluvia, el
tamano de la celda o el sesgo de reporte). El analisis solo dice que variables llevan informacion y cuales son
redundantes; que contribuye en el modelo lo dice SHAP (t20, src/shap_modelo.py).

Salidas
    data/processed/correlaciones.csv        (cfg.ARCH_CORRELACIONES) variable, grupo, pearson_y, spearman_y, rango
    data/processed/correlaciones_pares.csv  pares de variables con |Spearman| >= 0.8
    docs/figuras/correlaciones_1_y.png, correlaciones_2_matriz.png

Uso: python src/correlaciones.py     (segundos)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402
import modelos as MO  # noqa: E402
from estilo_graficas import COLOR_NIVEL, SERIES, TEXTO_SECUNDARIO, aplicar_estilo, guardar  # noqa: E402

ARCH_PARES = cfg.DIR_PROCESSED / "correlaciones_pares.csv"
UMBRAL_PAR = 0.8

# Grupos de variables (los usa tambien src/shap_modelo.py)
GRUPOS = ["historia de la celda", "historia de las vecinas", "encharcamientos recientes", "lluvia en la ciudad",
          "calendario", "contexto de la zona"]
COLOR_GRUPO = dict(zip(GRUPOS, [SERIES[0], SERIES[2], SERIES[6], SERIES[4], SERIES[3], "#9c9c9c"]))


def grupo(v: str) -> str:
    if v.startswith(("ench_celda", "ench_vecinas", "hist_encharcamiento")):
        return "encharcamientos recientes"
    if v.startswith("ench_ciudad"):
        return "lluvia en la ciudad"
    if "vecinas" in v:
        return "historia de las vecinas"
    if v.startswith(("hist_", "fallas_")) or v in ("dias_desde_ultima_falla", "tasa_hist_celda", "dias_con_falla_30d"):
        return "historia de la celda"
    if v in ("dia_semana", "temporada_lluvias", "mes"):
        return "calendario"
    return "contexto de la zona"


def variables() -> list[str]:
    with open(MO.ARCH_MEJOR, encoding="utf-8") as f:
        return json.load(f)["variables"]


def datos(df: pd.DataFrame | None = None) -> pd.DataFrame:
    df = MO.cargar_tabla() if df is None else df
    ok = (df["particion"] == "entrenamiento") & (df["en_hueco_abril"] == 0)
    return df.loc[ok, variables() + ["y"]].reset_index(drop=True)


def calcular(d: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Devuelve (tabla contra y, matriz de Spearman entre variables, pares redundantes)."""
    vs = [c for c in d.columns if c != "y"]
    x = d[vs].astype(float)
    pearson = x.corrwith(d["y"].astype(float))
    rangos = pd.concat([x, d["y"].astype(float)], axis=1).rank()
    spearman_todo = rangos.corr()                     # Pearson de los rangos = Spearman
    tabla = pd.DataFrame({"variable": vs, "grupo": [grupo(v) for v in vs], "pearson_y": pearson.to_numpy(),
                          "spearman_y": spearman_todo.loc[vs, "y"].to_numpy()})
    tabla["abs_spearman"] = tabla["spearman_y"].abs()
    tabla = tabla.sort_values("abs_spearman", ascending=False).reset_index(drop=True)
    tabla["rango"] = np.arange(1, len(tabla) + 1)
    matriz = spearman_todo.loc[vs, vs]
    sup = np.triu(np.ones(matriz.shape, dtype=bool), 1)
    pares = (matriz.where(sup).stack().rename("spearman").reset_index()
             .rename(columns={"level_0": "variable_1", "level_1": "variable_2"}))
    pares = pares[pares["spearman"].abs() >= UMBRAL_PAR].sort_values("spearman", ascending=False, key=abs)
    pares["grupo_1"] = pares["variable_1"].map(grupo)
    pares["grupo_2"] = pares["variable_2"].map(grupo)
    return tabla.drop(columns="abs_spearman"), matriz, pares.reset_index(drop=True)


# ---------------------------------------------------------------- figuras

def fig_y(tabla: pd.DataFrame, n_filas: int, n: int = 20):
    t = tabla.head(n).iloc[::-1]
    fig, ax = plt.subplots(figsize=(8.6, 6.4))
    yy = np.arange(len(t))
    ax.hlines(yy, 0, t["spearman_y"], color="#d0d0d0", linewidth=1, zorder=1)
    ax.scatter(t["spearman_y"], yy, s=46, color=[COLOR_GRUPO[g] for g in t["grupo"]], zorder=3,
               edgecolor="white", linewidth=1.5, label="Spearman (rangos)")
    ax.scatter(t["pearson_y"], yy, s=38, facecolor="white", edgecolor=TEXTO_SECUNDARIO, linewidth=1.2, zorder=2,
               label="Pearson (valores)")
    ax.set_yticks(yy, t["variable"], fontsize=8.5)
    ax.axvline(0, color=TEXTO_SECUNDARIO, linewidth=0.8)
    ax.set_xlabel("correlación con y (falla en las 72 horas siguientes)")
    ax.grid(axis="y", visible=False)
    ax.set_title(f"Las {n} variables más correlacionadas con la falla: casi todas son historia de la celda",
                 pad=26)
    grupos_vistos = [g for g in GRUPOS if g in set(t["grupo"])]
    manejadores = [plt.Line2D([], [], marker="o", linestyle="", markersize=7, color=COLOR_GRUPO[g]) for g in grupos_vistos]
    manejadores.append(plt.Line2D([], [], marker="o", linestyle="", markersize=7, markerfacecolor="white",
                                  markeredgecolor=TEXTO_SECUNDARIO))
    ax.legend(manejadores, [f"Spearman · {g}" for g in grupos_vistos] + ["Pearson"], loc="upper left",
              bbox_to_anchor=(0, -0.09), ncol=2, fontsize=8)
    ax.text(0, 1.015, f"Entrenamiento (enero a julio de 2023, sin el hueco de abril), {n_filas:,} celdas-día",
            transform=ax.transAxes, fontsize=8.5, color=TEXTO_SECUNDARIO)
    return fig


def fig_matriz(tabla: pd.DataFrame, matriz: pd.DataFrame):
    orden = (tabla.assign(g=tabla["grupo"].map(GRUPOS.index)).sort_values(["g", "rango"])["variable"].tolist())
    m = matriz.loc[orden, orden].to_numpy()
    cmap = LinearSegmentedColormap.from_list("div", [SERIES[1], "#f2f2f2", COLOR_NIVEL["alto"]])
    fig, ax = plt.subplots(figsize=(10, 9))
    im = ax.imshow(m, cmap=cmap, vmin=-1, vmax=1, interpolation="nearest")
    ax.set_xticks(range(len(orden)), orden, rotation=90, fontsize=6.5)
    ax.set_yticks(range(len(orden)), orden, fontsize=6.5)
    ax.grid(False)
    # separadores de grupo
    gs = [grupo(v) for v in orden]
    for i in range(1, len(gs)):
        if gs[i] != gs[i - 1]:
            ax.axhline(i - 0.5, color="white", linewidth=2)
            ax.axvline(i - 0.5, color="white", linewidth=2)
    cb = fig.colorbar(im, ax=ax, shrink=0.6, pad=0.02)
    cb.set_label("Spearman", color=TEXTO_SECUNDARIO)
    cb.outline.set_visible(False)
    ax.set_title("Historia, vecinas y tamaño de la zona repiten casi la misma información;\n"
                 "los encharcamientos y la lluvia aportan algo distinto (Spearman entre variables)", fontsize=10)
    return fig


def main() -> None:
    aplicar_estilo()
    d = datos()
    tabla, matriz, pares = calcular(d)
    tabla.to_csv(cfg.ARCH_CORRELACIONES, index=False, encoding="utf-8")
    pares.to_csv(ARCH_PARES, index=False, encoding="utf-8")
    print(f"Filas: {len(d):,} (entrenamiento sin hueco de abril); variables: {len(tabla)}; tasa de y {d['y'].mean():.3f}")
    print("\nTop 10 contra y (ordenado por |Spearman|):")
    print(tabla.head(10).round(3).to_string(index=False))
    print("\nAl final (menos correlacionadas):")
    print(tabla.tail(5).round(3).to_string(index=False))
    print(f"\nPares con |Spearman| >= {UMBRAL_PAR}: {len(pares)}")
    print(pares.round(3).to_string(index=False))
    for nombre, f in [("correlaciones_1_y", fig_y(tabla, len(d))), ("correlaciones_2_matriz", fig_matriz(tabla, matriz))]:
        guardar(f, nombre)
        plt.close(f)
    print(f"\nGuardado {cfg.ARCH_CORRELACIONES.name}, {ARCH_PARES.name}, correlaciones_1_y.png y correlaciones_2_matriz.png")


if __name__ == "__main__":
    main()
