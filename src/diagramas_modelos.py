"""Dibuja los diagramas de modelos/ como PNG para el reporte en Word.

    modelos/img/modelo_estrella.png   tabla de hechos al centro y sus 7 dimensiones
    modelos/img/lattice.png           lattice base de 16 cuboides; resalta los que elige el greedy HRU
    modelos/img/flujo_datos.png       capas raw -> stg -> dw y archivos de data/processed
    modelos/img/modelos_propuestos.png  todos los modelos del proyecto con su estado
                                        (al terminar una tarea, cambiar "falta" por "hecho" en modelos_propuestos())

Uso: python src/diagramas_modelos.py   (la lattice usa data/processed/olap/lattice_*.csv si existen)
"""

from __future__ import annotations

import sys
from itertools import combinations
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import FancyBboxPatch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402
from estilo_graficas import SERIES, TEXTO, TEXTO_SECUNDARIO, aplicar_estilo  # noqa: E402

DIR_IMG = cfg.RAIZ / "modelos" / "img"
AZUL_CLARO = "#e8f1fc"
GRIS_CLARO = "#f3f3f3"


def caja(ax, x, y, w, h, titulo, filas, color=SERIES[0], fondo=AZUL_CLARO, tam=7.5, paso=0.034, inicio=0.07):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.01,rounding_size=0.015",
                                facecolor=fondo, edgecolor=color, linewidth=1.4))
    ax.text(x + w / 2, y + h - 0.025, titulo, ha="center", va="top", fontsize=tam + 1.5, weight="bold", color=TEXTO)
    for i, f in enumerate(filas):
        ax.text(x + 0.012, y + h - inicio - i * paso, f, ha="left", va="top", fontsize=tam, color=TEXTO_SECUNDARIO,
                family="monospace")


def estrella() -> None:
    fig, ax = plt.subplots(figsize=(12, 8.5))
    ax.set_xlim(0, 1); ax.set_ylim(-0.03, 1); ax.axis("off")
    hechos = ["PK id_evento", "FK id_tiempo", "FK id_hora", "FK id_celda", "FK id_colonia", "FK id_familia",
              "FK id_canal", "FK nivel_ubicacion", "fuente (degenerada)", "id_origen (degenerada)", "cve_mun",
              "n_eventos (medida)", "dias_atencion (medida)", "concluido (medida)"]
    caja(ax, 0.38, 0.27, 0.24, 0.52, "dw.hechos_evento", hechos, color=SERIES[1], fondo="#fdeee6")
    dims = {
        "dw.dim_tiempo": ((0.03, 0.70, 0.25, 0.27), ["PK id_tiempo (AAAAMMDD)", "fecha, dia_mes, nombre_dia",
                          "semana_iso, mes, trimestre, anio", "temporada (lluvias, secas)", "fin_de_semana",
                          "hueco_abril_sacmex, _0311"]),
        "dw.dim_hora": ((0.03, 0.47, 0.25, 0.15), ["PK id_hora", "hora (0 a 23)", "franja"]),
        "dw.dim_celda": ((0.03, -0.01, 0.25, 0.42), ["PK id_celda", "celda_h3 (res 8)", "cve_mun, alcaldia, ciudad",
                         "pob, densidad_pob", "km_via, densidad_vial", "pct_vias_primarias", "pct_sin_internet",
                         "ids, estrato_ids", "nivel_peligro_inundacion", "celda_urbana"]),
        "dw.dim_colonia": ((0.38, 0.03, 0.24, 0.17), ["PK id_colonia", "cve_colonia, colonia", "cve_mun, alcaldia"]),
        "dw.dim_familia": ((0.72, 0.70, 0.25, 0.23), ["PK id_familia", "familia", "rol (primario, secundario)",
                           "sistema (agua, pavimento)", "en_variable_objetivo"]),
        "dw.dim_canal": ((0.72, 0.43, 0.25, 0.19), ["PK id_canal", "canal", "tipo_canal", "fuente"]),
        "dw.dim_ubicacion": ((0.72, 0.13, 0.25, 0.21), ["PK nivel_ubicacion (1 a 4)", "descripcion", "tiene_celda",
                             "usada_en_modelo"]),
    }
    for titulo, ((x, y, w, h), filas) in dims.items():
        caja(ax, x, y, w, h, titulo, filas)
        cx, cy = x + w / 2, y + h / 2
        destino_x = 0.38 if cx < 0.5 else 0.62
        if 0.3 < cx < 0.7:
            ax.annotate("", xy=(0.5, 0.27), xytext=(cx, y + h), arrowprops=dict(arrowstyle="-", color=TEXTO_SECUNDARIO, lw=1))
        else:
            ax.annotate("", xy=(destino_x, min(max(cy, 0.30), 0.76)), xytext=(x + w if cx < 0.5 else x, cy),
                        arrowprops=dict(arrowstyle="-", color=TEXTO_SECUNDARIO, lw=1))
    ax.set_title("Modelo estrella: un renglón por evento (reporte SACMEX o solicitud *0311)", loc="left")
    fig.savefig(DIR_IMG / "modelo_estrella.png")
    plt.close(fig)


def lattice() -> None:
    dims = ["familia", "celda_h3", "mes", "tipo_canal"]
    corto = {"familia": "F", "celda_h3": "E", "mes": "T", "tipo_canal": "C"}
    costos_csv, hru_csv = cfg.DIR_OLAP / "lattice_costos.csv", cfg.DIR_OLAP / "lattice_hru.csv"
    filas = pd.read_csv(costos_csv).set_index("cuboide")["filas"].to_dict() if costos_csv.exists() else {}
    elegidos = pd.read_csv(hru_csv)["materializa"].tolist() if hru_csv.exists() else []

    fig, ax = plt.subplots(figsize=(12, 6.5))
    ax.axis("off")
    pos = {}
    for k in range(len(dims), -1, -1):
        nivel = list(combinations(dims, k))
        y = k
        for i, comb in enumerate(nivel):
            x = (i - (len(nivel) - 1) / 2) * 1.9
            nombre = " x ".join(comb) if comb else "total"
            pos[comb] = (x, y)
            elegido = nombre in elegidos
            etiqueta = "".join(corto[d] for d in comb) or "todo"
            n = filas.get(nombre)
            ax.text(x, y, f"{etiqueta}\n{n:,} filas" if n is not None else etiqueta, ha="center", va="center", fontsize=8,
                    color=TEXTO, bbox=dict(boxstyle="round,pad=0.4", facecolor=SERIES[1] if elegido else AZUL_CLARO,
                                           edgecolor=SERIES[1] if elegido else SERIES[0], alpha=0.9 if elegido else 1))
    for comb, (x, y) in pos.items():
        for d in comb:
            hijo = tuple(c for c in comb if c != d)
            hx, hy = pos[hijo]
            ax.plot([x, hx], [y - 0.15, hy + 0.15], color="#c8c8c8", linewidth=0.7, zorder=0)
    ax.set_ylim(-0.6, 4.6)
    ax.set_title("Lattice base de 16 cuboides. F familia, E espacio (celda), T tiempo (mes), C canal. "
                 "Naranja: elegidos por el greedy HRU", loc="left", fontsize=10)
    fig.savefig(DIR_IMG / "lattice.png")
    plt.close(fig)


def flujo() -> None:
    fig, ax = plt.subplots(figsize=(12, 3.0))
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    etapas = [
        ("Fuentes", ["SACMEX 2022 a 2024", "*0311 2023", "Capas del portal", "OpenStreetMap"], GRIS_CLARO, "#9c9c9c"),
        ("raw (copia fiel)", ["raw.reportes_agua", "raw.solicitudes_0311"], AZUL_CLARO, SERIES[0]),
        ("stg y geo (limpio)", ["stg.reportes_agua", "stg.solicitudes_0311", "stg.hechos_evento", "geo.* (capas, celdas)"],
         AZUL_CLARO, SERIES[0]),
        ("dw (estrella y cubos)", ["dw.hechos_evento", "dw.dim_* (7)", "dw.mv_c1 ... mv_c8"], "#fdeee6", SERIES[1]),
        ("Python (modelo)", ["celdas_h3.parquet", "grafo.graphml", "modelado.parquet", "metricas_modelos.csv"],
         "#e6f7f2", SERIES[2]),
    ]
    w = 0.17
    for i, (titulo, filas, fondo, borde) in enumerate(etapas):
        x = 0.015 + i * 0.198
        caja(ax, x, 0.05, w, 0.85, titulo, filas, color=borde, fondo=fondo, tam=8, paso=0.13, inicio=0.24)
        if i:
            ax.annotate("", xy=(x - 0.003, 0.5), xytext=(x - 0.025, 0.5),
                        arrowprops=dict(arrowstyle="-|>", color=TEXTO_SECUNDARIO, lw=1.2))
    ax.set_title("Flujo de datos del proyecto (scripts numerados en sql/ y src/)", loc="left")
    fig.savefig(DIR_IMG / "flujo_datos.png")
    plt.close(fig)


ESTADOS = {  # relleno, borde, estilo de linea
    "hecho": ("#d6e7fb", SERIES[0], "-"),
    "parcial": ("#fdeee6", SERIES[1], "-"),
    "falta": ("#ffffff", "#9c9c9c", "--"),
}


def modelo(ax, x, y, w, h, titulo, tecnica, salida, estado, tarea):
    fondo, borde, linea = ESTADOS[estado]
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.004,rounding_size=0.01",
                                facecolor=fondo, edgecolor=borde, linewidth=1.3, linestyle=linea))
    ax.text(x + 0.008, y + h - 0.012, titulo, ha="left", va="top", fontsize=8.6, weight="bold", color=TEXTO)
    ax.text(x + w - 0.006, y + h - 0.012, tarea, ha="right", va="top", fontsize=7, color=TEXTO_SECUNDARIO)
    ax.text(x + 0.008, y + h - 0.040, tecnica, ha="left", va="top", fontsize=7.3, color=TEXTO_SECUNDARIO)
    ax.text(x + 0.008, y + 0.010, salida, ha="left", va="bottom", fontsize=7.3, color=TEXTO, style="italic")


def modelos_propuestos() -> None:
    """Mapa de todos los modelos del proyecto: OLAP, mineria descriptiva, prediccion y decision."""
    fig, ax = plt.subplots(figsize=(15, 9))
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    w, h = 0.178, 0.098
    columnas = [
        (0.010, "1. Datos", [
            ("Staging y calidad", "SQL, banderas sin borrar (P02)", "stg.*, stg.v_anomalias", "hecho", "t3"),
            ("Capas y malla H3", "h3 res 8 + Censo, IDS y Atlas", "1,809 celdas con contexto", "hecho", "t4 t5"),
            ("Tabla de eventos", "une SACMEX y *0311", "hechos_evento: 223,353", "hecho", "t8"),
            ("Grafo vial", "osmnx, red para autos", "grafo.graphml, celda por arista", "hecho", "t6"),
        ]),
        (0.210, "2. OLAP: qué pasó", [
            ("Modelo estrella", "hechos por evento + 7 dimensiones", "dw.hechos_evento, dw.dim_*", "hecho", "P03"),
            ("Lattice de cuboides", "recursiva: 16 y 81 cuboides", "costo de cada cuboide", "hecho", "P04"),
            ("Selección greedy HRU", "qué cuboides materializar", "4 vistas: costo 78% menor", "hecho", "P04"),
            ("8 cubos de negocio", "GROUPING SETS, ROLLUP, CUBE", "respuestas C1 a C8 + CSV", "hecho", "P04"),
            ("Tablero", "Tableau Public con los CSV", "6 hojas interpretadas", "parcial", "t9"),
        ]),
        (0.410, "3. Caracterización", [
            ("Prueba de Knox", "espacio y tiempo, 199 permutaciones", "ventanas de tiempo y distancia", "falta", "t10"),
            ("Sesgo de reporte", "binomial negativa por AGEB", "factor_subregistro", "falta", "t11"),
            ("Tipologías de zona", "K-means, k de 3 a 7, codo y silueta", "3 a 5 tipos de zona con nombre", "falta", "t14"),
            ("Reglas de asociación", "Apriori sobre el cubo C2", "top 15 reglas con lift", "falta", "t15"),
        ]),
        (0.610, "4. Predicción a 72 h", [
            ("Tabla celda × día", "variables hasta t, objetivo t+1 a t+3", "654,858 filas, prueba de fuga", "hecho", "t12 t13"),
            ("Línea base", "tasa histórica de la celda", "PR-AUC 0.698", "hecho", "t16"),
            ("Regresión logística", "balanced, validación temporal", "PR-AUC 0.695 (0.707 sin abril)", "hecho", "t16"),
            ("Árbol, RF y LightGBM", "búsqueda con validación temporal", "debe superar a la línea base", "falta", "t17"),
            ("Calibración y niveles", "calibrar; cortes 5, 10, 25 y 60%", "bajo, medio, alto, crítico", "falta", "t18 t19"),
            ("Interpretabilidad", "SHAP e importancia de variables", "qué hace crítica una zona", "falta", "t20"),
        ]),
        (0.810, "5. Decisión", [
            ("Ruteo adaptativo", "Dijkstra: largo × (1 + λ·riesgo)", "ruta segura contra ruta corta", "falta", "t21"),
            ("Evaluación del ruteo", "100 pares, días con encharcamiento", "% riesgo evitado y % distancia extra", "falta", "t22"),
            ("App demo", "Streamlit + folium", "mapa, escenario y rutas", "falta", "t24"),
        ]),
    ]
    alto_col = 0.80
    for x, titulo, cajas in columnas:
        ax.text(x, 0.955, titulo, ha="left", va="center", fontsize=10.5, weight="bold", color=TEXTO)
        sep = (alto_col - len(cajas) * h) / max(len(cajas) - 1, 1)
        sep = min(sep, 0.035)
        for i, c in enumerate(cajas):
            y = 0.925 - h - i * (h + sep)
            modelo(ax, x, y, w, h, *c)
    for x in [0.193, 0.393, 0.593, 0.793]:
        ax.annotate("", xy=(x + 0.012, 0.955), xytext=(x - 0.002, 0.955),
                    arrowprops=dict(arrowstyle="-|>", color=TEXTO_SECUNDARIO, lw=1.3))
    for estado, etiqueta, xl in [("hecho", "hecho", 0.010), ("parcial", "parcial", 0.075), ("falta", "falta", 0.140)]:
        fondo, borde, linea = ESTADOS[estado]
        ax.add_patch(FancyBboxPatch((xl, 0.018), 0.018, 0.022, boxstyle="round,pad=0.002", facecolor=fondo,
                                    edgecolor=borde, linewidth=1.3, linestyle=linea))
        ax.text(xl + 0.024, 0.029, etiqueta, va="center", fontsize=8, color=TEXTO_SECUNDARIO)
    ax.text(0.99, 0.029, "Estado al 30 de noviembre de 2026", ha="right", va="center", fontsize=8, color=TEXTO_SECUNDARIO)
    ax.set_title("Modelos propuestos del proyecto: de los datos a la ruta", loc="left", fontsize=12)
    fig.savefig(DIR_IMG / "modelos_propuestos.png")
    plt.close(fig)


def main() -> None:
    aplicar_estilo()
    DIR_IMG.mkdir(parents=True, exist_ok=True)
    estrella(); lattice(); flujo(); modelos_propuestos()
    print(f"Diagramas guardados en {DIR_IMG.relative_to(cfg.RAIZ)}")


if __name__ == "__main__":
    main()
