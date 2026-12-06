"""S5 tarea 36 · Diagramas de arquitectura del proyecto (secciones 9 a 12 y 16 de la Práctica 6).

Cada diagrama se arma una sola vez como lista de cajas, líneas y textos con coordenadas en píxeles (100 px por
pulgada), y de esa misma lista salen dos archivos: el PNG para el reporte (docs/figuras/) y el .drawio que se abre
y se edita en diagrams.net (docs/diagramas/). Así el PNG y el editable nunca dicen cosas distintas.

    arquitectura_1_general     §10: fuentes, ETL, base histórica, modelo multidimensional, lattice de cubos,
                               machine learning y tablero; a la derecha, cómo se comprueba cada capa
    arquitectura_2_despliegue  §11: dónde corre cada pieza y por qué protocolo (diagrama de despliegue UML)
    arquitectura_3_flujo_etl   §12: extracción, limpieza, transformación, carga y validación, con ejemplos reales
    arquitectura_4_crisp_dm    §9: las seis fases de CRISP-DM y lo que se hizo en cada una
    arquitectura_5_kdd         las siete etapas de KDD con sus archivos y cuántos datos quedan en cada paso
    arquitectura_6_ml          §16: dataset, partición, transformación (y su equivalente en Spark), modelos,
                               evaluación y uso de las probabilidades en los niveles y el ruteo

Estado de las piezas: las que dependen de una tarea que todavía no deja su archivo en el repositorio (la app,
los niveles por escenario, el clustering, las reglas de asociación, el libro de Tableau) se dibujan con borde
punteado. El estado se revisa cada vez que corre el script (ver ESTADO), así que basta con volver a correrlo
cuando esas tareas terminen.

Al final revisa que ningún texto se salga de su caja ni se encime con otra caja o con otro texto. Si encuentra
algo lo dice y termina con código 1.

Uso: python src/diagramas_arquitectura.py
"""

from __future__ import annotations

import html
import json
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Ellipse, FancyBboxPatch, Polygon, Rectangle  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402
from estilo_graficas import SERIES, TEXTO, TEXTO_SECUNDARIO  # noqa: E402

DIR_FIGURAS = cfg.RAIZ / "docs" / "figuras"
DIR_DRAWIO = cfg.RAIZ / "docs" / "diagramas"

PX_POR_PT = 100 / 72          # el lienzo mide 100 px por pulgada
INTERLINEA = 1.22
SEPARACION = 3                # px entre renglones de una caja

def _familias(preferidas: list[str]) -> list[str]:
    """Las familias de la lista que sí están instaladas (así matplotlib no avisa por cada una que falta)."""
    from matplotlib import font_manager
    hay = {f.name for f in font_manager.fontManager.ttflist}
    return [f for f in preferidas if f in hay] or ["DejaVu Sans"]


FUENTE = _familias(["Arial", "Liberation Sans", "DejaVu Sans"])
MONO = _familias(["Menlo", "Consolas", "Liberation Mono", "DejaVu Sans Mono"])
BORDE = "#4d4d4d"
LINEA = "#5c5c5c"
BLANCO = "#ffffff"

# Un color por capa de la arquitectura: (borde, relleno). Los bordes son la paleta del proyecto; el texto siempre
# va en negro o gris (nunca en el color de la capa).
CAPA = {
    "fuentes": ("#8c8c8c", "#f3f3f3"),
    "etl": (SERIES[0], "#e8f1fc"),
    "base": ("#1757ac", "#dde8f7"),
    "multidim": (SERIES[1], "#fdeee6"),
    "lattice": (SERIES[3], "#fdf4dc"),
    "ml": (SERIES[2], "#e2f6f0"),
    "tablero": (SERIES[6], "#eeebfc"),
}


# ---------------------------------------------------------------- estado de las piezas que dependen de otras tareas

def _codigo_usa(patrones: tuple[str, ...]) -> bool:
    """True si alguna celda de código de un notebook o algún script de src/ usa alguno de los patrones."""
    for nb in (cfg.RAIZ / "notebooks").glob("*.ipynb"):
        try:
            celdas = json.loads(nb.read_text(encoding="utf-8")).get("cells", [])
        except (OSError, json.JSONDecodeError):
            continue
        codigo = "\n".join("".join(c.get("source", [])) for c in celdas if c.get("cell_type") == "code")
        if any(p in codigo for p in patrones):
            return True
    propios = {"verificar_entorno.py", "diagramas_modelos.py", "diagramas_arquitectura.py"}
    for py in (cfg.RAIZ / "src").glob("*.py"):
        if py.name not in propios and any(p in py.read_text(encoding="utf-8") for p in patrones):
            return True
    return False


def _existe(*rutas: Path) -> bool:
    return any(r.exists() for r in rutas)


ESTADO = {
    "app": lambda: _existe(cfg.RAIZ / "app" / "app.py"),
    "niveles": lambda: _existe(cfg.DIR_PROCESSED / "predicciones.parquet"),
    "clustering": lambda: _existe(cfg.ARCH_TIPOLOGIAS, cfg.RAIZ / "notebooks" / "07_clustering.ipynb"),
    "apriori": lambda: _codigo_usa(("frequent_patterns", "apriori(")),
    "tableau": lambda: any(cfg.RAIZ.rglob("*.twb*")),
    "shap": lambda: _codigo_usa(("import shap", "shap.")),
    "calibracion": lambda: _codigo_usa(("calibration_curve", "CalibratedClassifierCV")),
}


def listo(pieza: str) -> bool:
    return bool(ESTADO[pieza]())


# ---------------------------------------------------------------- cifras (se leen de las salidas cuando existen)

def cifras() -> dict:
    c = {
        "filas_modelado": 654_858, "celdas": 1_809, "dias": 362, "variables": 42, "columnas_transformadas": 49,
        "variables_modelado": 40, "variables_nuevas": 3,
        "pr_auc_mejor": 0.745, "pr_auc_base": 0.698, "mejor": "LightGBM", "radio_knox": 500, "ventana_knox": 24,
        "filas_entrenamiento": 383_508, "filas_prueba": 271_350, "dif_spark": 2.7e-14,
    }
    avisos = []
    try:
        import pandas as pd
        m = pd.read_parquet(cfg.ARCH_MODELADO, columns=["celda_h3", "fecha", "particion"])
        c["filas_modelado"], c["celdas"], c["dias"] = len(m), m["celda_h3"].nunique(), m["fecha"].nunique()
        c["filas_entrenamiento"] = int((m["particion"] == "entrenamiento").sum())
        c["filas_prueba"] = int((m["particion"] == "prueba").sum())
        import pyarrow.parquet as pq
        from modelos import CONTROL
        columnas = [n for n in pq.read_schema(cfg.ARCH_MODELADO).names if n not in CONTROL]
        c["variables_modelado"] = len(columnas)          # 40 con mes (39 + factor_subregistro de t11)
    except Exception as e:  # noqa: BLE001
        avisos.append(f"modelado.parquet: {e}")
    try:
        mm = json.loads((cfg.DIR_PROCESSED / "modelos" / "mejor_modelo.json").read_text(encoding="utf-8"))
        c["variables"] = len(mm["variables"])           # las que entran al modelo: sin mes y con las 3 de t17
        if "columnas" in locals():
            c["variables_nuevas"] = len([v for v in mm["variables"] if v not in columnas])
        c["pr_auc_mejor"] = mm["metricas_prueba"][mm["mejor_modelo"]]["pr_auc"]
        c["mejor"] = {"lightgbm": "LightGBM", "random_forest": "Random Forest",
                      "arbol_entropia": "árbol"}.get(mm["mejor_modelo"], mm["mejor_modelo"])
    except Exception as e:  # noqa: BLE001
        avisos.append(f"mejor_modelo.json: {e}")
    try:
        # La línea base se calcula en notebooks/05_baseline.ipynb; si su fila no está en metricas_modelos.csv se
        # recalcula con la misma probabilidad guardada en probabilidades_modelos.parquet (average precision)
        import pandas as pd
        met = pd.read_csv(cfg.ARCH_METRICAS)
        fila = met[(met["modelo"] == "linea_base") & (met["conjunto"] == "prueba")]
        if len(fila):
            c["pr_auc_base"] = float(fila["pr_auc"].iloc[0])
        else:
            from sklearn.metrics import average_precision_score
            p = pd.read_parquet(cfg.DIR_PROCESSED / "probabilidades_modelos.parquet",
                                columns=["conjunto", "y", "p_linea_base"])
            p = p[p["conjunto"] == "prueba"]
            c["pr_auc_base"] = float(average_precision_score(p["y"], p["p_linea_base"]))
    except Exception as e:  # noqa: BLE001
        avisos.append(f"la PR-AUC de la línea base: {e}")
    try:
        k = json.loads((cfg.DIR_PROCESSED / "knox_parametros.json").read_text(encoding="utf-8"))
        c["radio_knox"], c["ventana_knox"] = int(k["radio_m"]), int(k["ventana_h"])
    except Exception as e:  # noqa: BLE001
        avisos.append(f"knox_parametros.json: {e}")
    try:
        s = json.loads((cfg.DIR_PROCESSED / "equivalencia_spark.json").read_text(encoding="utf-8"))
        c["columnas_transformadas"] = int(s["columnas_sklearn"])
        c["dif_spark"] = float(s["max_dif_abs_con_las_mismas_medianas"])
    except Exception as e:  # noqa: BLE001
        avisos.append(f"equivalencia_spark.json: {e}")
    for a in avisos:
        print(f"  aviso: se usa la cifra documentada porque no se pudo leer {a}")
    return c


# ---------------------------------------------------------------- lienzo: cajas, líneas y textos

@dataclass
class Renglon:
    texto: str
    tam: float = 9.0
    color: str = TEXTO
    negrita: bool = False
    mono: bool = False


def T(texto: str, tam: float = 10.0) -> Renglon:
    """Título de una caja."""
    return Renglon(texto, tam, TEXTO, True)


def D(texto: str, tam: float = 8.6) -> Renglon:
    """Detalle de una caja (gris)."""
    return Renglon(texto, tam, TEXTO_SECUNDARIO)


def M(texto: str, tam: float = 8.2) -> Renglon:
    """Nombre de archivo o código (monoespaciado)."""
    return Renglon(texto, tam, TEXTO_SECUNDARIO, mono=True)


def E(texto: str, tam: float = 8.6) -> Renglon:
    """Estereotipo UML («device», «artifact», ...)."""
    return Renglon(texto, tam, TEXTO_SECUNDARIO)


@dataclass
class Forma:
    tipo: str                 # caja, panel, componente, artefacto, cilindro, nodo, elipse, punto
    x: float
    y: float
    w: float
    h: float
    renglones: list = field(default_factory=list)
    borde: str = BORDE
    fondo: str = BLANCO
    punteada: bool = False
    alinear: str = "center"   # center | left
    vertical: str = "center"  # center | top
    grosor: float = 1.3
    contenedor: bool = False  # puede tener otras formas encima (paneles y nodos)
    profundidad: float = 14   # solo nodos UML (cubo)

    def area_texto(self) -> tuple[float, float, float, float]:
        x0, y0, x1, y1 = self.x + 6, self.y + 4, self.x + self.w - 6, self.y + self.h - 4
        if self.tipo == "componente":
            x0 = self.x + 24
        elif self.tipo == "artefacto":
            x1 = self.x + self.w - 10
        elif self.tipo == "cilindro":
            y0, y1 = self.y + 2 * self.tapa(), self.y + self.h - self.tapa() * 0.6
        elif self.tipo == "elipse":
            x0, x1 = self.x + self.w * 0.12, self.x + self.w * 0.88
            y0, y1 = self.y + self.h * 0.14, self.y + self.h * 0.86
        return x0, y0, x1, y1

    def tapa(self) -> float:
        return min(9.0, self.h * 0.12)

    def nombre(self) -> str:
        return self.renglones[0].texto.split("\n")[0] if self.renglones else f"{self.tipo} en ({self.x:.0f}, {self.y:.0f})"


@dataclass
class Linea:
    puntos: list
    color: str = LINEA
    ancho: float = 1.4
    punteada: bool = False
    flecha: str = "fin"       # fin | ambas | ninguna


@dataclass
class Texto:
    x: float
    y: float
    renglones: list
    alinear: str = "center"   # left | center | right
    vertical: str = "center"  # top | center
    fondo: bool = True
    revisar: bool = True
    medida: tuple | None = None   # caja ocupada en el PNG (la usa el .drawio)


class Lienzo:
    def __init__(self, nombre: str, ancho: int, alto: int, titulo: str, subtitulo: str = ""):
        self.nombre, self.ancho, self.alto = nombre, ancho, alto
        self.formas: list[Forma] = []
        self.lineas: list[Linea] = []
        self.textos: list[Texto] = []
        self.texto(30, 22, [Renglon(titulo, 16, TEXTO, True)], alinear="left", vertical="top", fondo=False)
        if subtitulo:
            self.texto(30, 56, [Renglon(subtitulo, 10.5, TEXTO_SECUNDARIO)], alinear="left", vertical="top",
                       fondo=False)

    def forma(self, tipo, x, y, w, h, renglones=(), **kw) -> Forma:
        f = Forma(tipo, x, y, w, h, list(renglones), **kw)
        self.formas.append(f)
        return f

    def linea(self, puntos, **kw) -> Linea:
        ln = Linea([tuple(p) for p in puntos], **kw)
        self.lineas.append(ln)
        return ln

    def texto(self, x, y, renglones, **kw) -> Texto:
        t = Texto(x, y, list(renglones), **kw)
        self.textos.append(t)
        return t


def _alto(r: Renglon) -> float:
    return (r.texto.count("\n") + 1) * r.tam * PX_POR_PT * INTERLINEA


def _alto_bloque(renglones) -> float:
    return sum(_alto(r) for r in renglones) + SEPARACION * max(0, len(renglones) - 1)


# ---------------------------------------------------------------- PNG (matplotlib)

def _dibujar_forma(ax, f: Forma) -> None:
    ls = (0, (4, 3)) if f.punteada else "-"
    z = 1 if f.contenedor else 2
    if f.tipo in ("caja", "panel"):
        radio = 10 if f.tipo == "panel" else 6
        ax.add_patch(FancyBboxPatch((f.x, f.y), f.w, f.h, boxstyle=f"round,pad=0,rounding_size={radio}",
                                    fc=f.fondo, ec=f.borde, lw=f.grosor, ls=ls, zorder=z))
    elif f.tipo == "rect":
        ax.add_patch(Rectangle((f.x, f.y), f.w, f.h, fc=f.fondo, ec=f.borde, lw=f.grosor, ls=ls, zorder=z))
    elif f.tipo == "componente":
        ax.add_patch(Rectangle((f.x + 10, f.y), f.w - 10, f.h, fc=f.fondo, ec=f.borde, lw=f.grosor, ls=ls, zorder=z))
        for k in (0.30, 0.62):
            ax.add_patch(Rectangle((f.x, f.y + f.h * k - 5), 20, 10, fc=BLANCO, ec=f.borde, lw=1, zorder=z + 0.1))
    elif f.tipo == "artefacto":
        d = 11
        ax.add_patch(Polygon([(f.x, f.y), (f.x + f.w - d, f.y), (f.x + f.w, f.y + d), (f.x + f.w, f.y + f.h),
                              (f.x, f.y + f.h)], closed=True, fc=f.fondo, ec=f.borde, lw=f.grosor, ls=ls, zorder=z))
        ax.add_patch(Polygon([(f.x + f.w - d, f.y), (f.x + f.w - d, f.y + d), (f.x + f.w, f.y + d)], closed=True,
                             fc=BLANCO, ec=f.borde, lw=1, zorder=z + 0.1))
    elif f.tipo == "cilindro":
        t = f.tapa()
        ax.add_patch(Rectangle((f.x, f.y + t), f.w, f.h - 2 * t, fc=f.fondo, ec="none", zorder=z))
        ax.add_patch(Ellipse((f.x + f.w / 2, f.y + f.h - t), f.w, 2 * t, fc=f.fondo, ec=f.borde, lw=f.grosor,
                             ls=ls, zorder=z))
        ax.add_patch(Rectangle((f.x, f.y + t), f.w, f.h - 2 * t, fc=f.fondo, ec="none", zorder=z + 0.05))
        ax.plot([f.x, f.x], [f.y + t, f.y + f.h - t], color=f.borde, lw=f.grosor, ls=ls, zorder=z + 0.1)
        ax.plot([f.x + f.w, f.x + f.w], [f.y + t, f.y + f.h - t], color=f.borde, lw=f.grosor, ls=ls, zorder=z + 0.1)
        ax.add_patch(Ellipse((f.x + f.w / 2, f.y + t), f.w, 2 * t, fc=f.fondo, ec=f.borde, lw=f.grosor, ls=ls,
                             zorder=z + 0.1))
    elif f.tipo == "nodo":
        d = f.profundidad
        ax.add_patch(Polygon([(f.x, f.y), (f.x + d, f.y - d), (f.x + f.w + d, f.y - d), (f.x + f.w, f.y)],
                             closed=True, fc="#e6e6e6", ec="#333333", lw=1, zorder=z))
        ax.add_patch(Polygon([(f.x + f.w, f.y), (f.x + f.w + d, f.y - d), (f.x + f.w + d, f.y + f.h - d),
                              (f.x + f.w, f.y + f.h)], closed=True, fc="#cfcfcf", ec="#333333", lw=1, zorder=z))
        ax.add_patch(Rectangle((f.x, f.y), f.w, f.h, fc=f.fondo, ec="#333333", lw=1, ls=ls, zorder=z))
    elif f.tipo == "elipse":
        ax.add_patch(Ellipse((f.x + f.w / 2, f.y + f.h / 2), f.w, f.h, fc=f.fondo, ec=f.borde, lw=f.grosor, ls=ls,
                             zorder=z))
    elif f.tipo == "punto":
        ax.add_patch(Ellipse((f.x + f.w / 2, f.y + f.h / 2), f.w, f.h, fc=f.fondo, ec=f.borde, lw=1, zorder=3.5))
    else:
        raise ValueError(f.tipo)


ASCENSO = 0.93   # de la parte de arriba de un renglón a su línea base, en fracción del tamaño de letra


def _escribir(ax, x, y, r: Renglon, ha: str, z: float, fondo: bool = False) -> list:
    """Escribe un renglón (puede traer saltos de línea) con su parte de arriba en y. Cada línea se coloca por su
    línea base, así los títulos con acento («Extracción») quedan a la misma altura que los que no lo tienen."""
    caja = dict(boxstyle="square,pad=0.15", fc=BLANCO, ec="none") if fondo else None
    artistas = []
    for k, linea in enumerate(r.texto.split("\n")):
        yb = y + (k * INTERLINEA + ASCENSO) * r.tam * PX_POR_PT
        artistas.append(ax.text(x, yb, linea, ha=ha, va="baseline", fontsize=r.tam, color=r.color,
                                fontweight="bold" if r.negrita else "normal", family=MONO if r.mono else FUENTE,
                                bbox=caja, zorder=z))
    return artistas


def _textos_de_forma(ax, f: Forma) -> list:
    if not f.renglones:
        return []
    x0, y0, x1, y1 = f.area_texto()
    total = _alto_bloque(f.renglones)
    yy = y0 + 2 if f.vertical == "top" else (y0 + y1) / 2 - total / 2
    xx, ha = ((x0 + x1) / 2, "center") if f.alinear == "center" else (x0 + 2, "left")
    z = 1.2 if f.contenedor else 4
    artistas = []
    for r in f.renglones:
        artistas += _escribir(ax, xx, yy, r, ha, z)
        yy += _alto(r) + SEPARACION
    return artistas


def _dibujar_linea(ax, ln: Linea) -> None:
    xs, ys = zip(*ln.puntos)
    ax.plot(xs, ys, color=ln.color, lw=ln.ancho, ls=(0, (5, 3)) if ln.punteada else "-", solid_capstyle="butt",
            zorder=1.5)
    estilo = dict(arrowstyle="-|>", color=ln.color, lw=ln.ancho, mutation_scale=11, shrinkA=0, shrinkB=0,
                  linestyle="-")

    def punta(desde, hasta):
        (xa, ya), (xb, yb) = desde, hasta
        largo = max(((xb - xa) ** 2 + (yb - ya) ** 2) ** 0.5, 1e-9)
        paso = min(9.0, largo)
        ax.annotate("", xy=hasta, xytext=(xb - (xb - xa) / largo * paso, yb - (yb - ya) / largo * paso),
                    arrowprops=estilo, zorder=1.6)

    if ln.flecha in ("fin", "ambas"):
        punta(ln.puntos[-2], ln.puntos[-1])
    if ln.flecha == "ambas":
        punta(ln.puntos[1], ln.puntos[0])


def _texto_libre(ax, t: Texto) -> list:
    total = _alto_bloque(t.renglones)
    yy = t.y if t.vertical == "top" else t.y - total / 2
    artistas = []
    for r in t.renglones:
        artistas += _escribir(ax, t.x, yy, r, t.alinear, 5, fondo=t.fondo)
        yy += _alto(r) + SEPARACION
    return artistas


def _caja_en_datos(ax, artista, renderer) -> tuple[float, float, float, float]:
    bb = artista.get_window_extent(renderer)
    (xa, ya), (xb, yb) = ax.transData.inverted().transform([(bb.x0, bb.y0), (bb.x1, bb.y1)])
    return min(xa, xb), min(ya, yb), max(xa, xb), max(ya, yb)


def _se_enciman(a, b, margen: float = 0.5) -> bool:
    return a[0] < b[2] - margen and b[0] < a[2] - margen and a[1] < b[3] - margen and b[1] < a[3] - margen


def dibujar_png(lz: Lienzo, ruta: Path) -> list[str]:
    plt.rcParams["font.family"] = FUENTE
    fig = plt.figure(figsize=(lz.ancho / 100, lz.alto / 100), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, lz.ancho)
    ax.set_ylim(lz.alto, 0)
    ax.axis("off")

    en_formas = []
    for f in lz.formas:
        _dibujar_forma(ax, f)
        en_formas += [(a, f) for a in _textos_de_forma(ax, f)]
    for ln in lz.lineas:
        _dibujar_linea(ax, ln)
    libres = [(a, t) for t in lz.textos for a in _texto_libre(ax, t)]

    fig.canvas.draw()
    rend = fig.canvas.get_renderer()
    problemas = []
    for a, f in en_formas:
        c = _caja_en_datos(ax, a, rend)
        x0, y0, x1, y1 = f.area_texto()
        if c[0] < x0 - 0.5 or c[2] > x1 + 0.5 or c[1] < y0 - 0.5 or c[3] > y1 + 0.5:
            problemas.append(f"{lz.nombre}: «{a.get_text()[:40]}» se sale de la caja «{f.nombre()}»")
    cajas_libres = []
    for a, t in libres:
        c = _caja_en_datos(ax, a, rend)
        t.medida = c if t.medida is None else (min(t.medida[0], c[0]), min(t.medida[1], c[1]),
                                               max(t.medida[2], c[2]), max(t.medida[3], c[3]))
        if c[0] < 0 or c[1] < 0 or c[2] > lz.ancho or c[3] > lz.alto:
            problemas.append(f"{lz.nombre}: «{a.get_text()[:40]}» se sale del lienzo")
        if t.revisar:
            cajas_libres.append((c, a.get_text()))
            for f in lz.formas:
                if not f.contenedor and f.tipo != "punto" and _se_enciman(c, (f.x, f.y, f.x + f.w, f.y + f.h)):
                    problemas.append(f"{lz.nombre}: la etiqueta «{a.get_text()[:40]}» se encima con «{f.nombre()}»")
    for (c1, s1), (c2, s2) in combinations(cajas_libres, 2):
        if _se_enciman(c1, c2):
            problemas.append(f"{lz.nombre}: se enciman «{s1[:30]}» y «{s2[:30]}»")
    simples = [f for f in lz.formas if not f.contenedor]
    for f1, f2 in combinations(simples, 2):
        if _se_enciman((f1.x, f1.y, f1.x + f1.w, f1.y + f1.h), (f2.x, f2.y, f2.x + f2.w, f2.y + f2.h)):
            problemas.append(f"{lz.nombre}: se enciman las cajas «{f1.nombre()}» y «{f2.nombre()}»")

    fig.savefig(ruta, dpi=200, facecolor="white")
    plt.close(fig)
    return problemas


# ---------------------------------------------------------------- draw.io

def _px(tam: float) -> int:
    return round(tam * PX_POR_PT)


def _html(renglones) -> str:
    partes = []
    for r in renglones:
        s = html.escape(r.texto, quote=False).replace("\n", "<br>")
        fuente = "font-family:Courier New;" if r.mono else ""
        s = f'<span style="font-size:{_px(r.tam)}px;color:{r.color};{fuente}">{s}</span>'
        partes.append(f"<b>{s}</b>" if r.negrita else s)
    return "<br>".join(partes)


def dibujar_drawio(lz: Lienzo, ruta: Path) -> None:
    archivo = ET.Element("mxfile", host="app.diagrams.net")
    diagrama = ET.SubElement(archivo, "diagram", name=lz.nombre, id=lz.nombre)
    modelo = ET.SubElement(diagrama, "mxGraphModel", dx="0", dy="0", grid="1", gridSize="10", page="1",
                           pageWidth=str(lz.ancho), pageHeight=str(lz.alto), background="#ffffff")
    raiz = ET.SubElement(modelo, "root")
    ET.SubElement(raiz, "mxCell", id="0")
    ET.SubElement(raiz, "mxCell", id="1", parent="0")
    contador = iter(range(2, 100_000))

    def celda(valor, estilo, x, y, w, h):
        c = ET.SubElement(raiz, "mxCell", id=f"c{next(contador)}", value=valor, style=estilo, vertex="1",
                          parent="1")
        ET.SubElement(c, "mxGeometry", x=f"{x:.1f}", y=f"{y:.1f}", width=f"{w:.1f}", height=f"{h:.1f}",
                      **{"as": "geometry"})

    for f in lz.formas:
        base = (f"whiteSpace=wrap;html=1;fillColor={f.fondo};strokeColor={f.borde};strokeWidth={f.grosor};"
                f"fontFamily=Arial;fontColor={TEXTO};align={'center' if f.alinear == 'center' else 'left'};"
                f"verticalAlign={'middle' if f.vertical == 'center' else 'top'};"
                f"{'dashed=1;' if f.punteada else ''}")
        if f.tipo in ("caja", "panel"):
            estilo = f"rounded=1;absoluteArcSize=1;arcSize={20 if f.tipo == 'panel' else 12};" + base
        elif f.tipo == "rect":
            estilo = "rounded=0;" + base
        elif f.tipo == "componente":
            estilo = "shape=component;jettyWidth=20;jettyHeight=10;spacingLeft=22;" + base
        elif f.tipo == "artefacto":
            estilo = "shape=note;size=11;" + base
        elif f.tipo == "cilindro":
            estilo = f"shape=cylinder3;boundedLbl=1;backgroundOutline=1;size={f.tapa():.0f};" + base
        elif f.tipo == "nodo":
            d = f.profundidad
            estilo = (f"shape=cube;size={d:.0f};direction=south;darkOpacity=0.05;darkOpacity2=0.15;"
                      f"spacingTop={d + 4:.0f};spacingRight={d:.0f};" + base)
            celda(_html(f.renglones), estilo, f.x, f.y - d, f.w + d, f.h + d)
            continue
        elif f.tipo in ("elipse", "punto"):
            estilo = "ellipse;" + base
        else:
            raise ValueError(f.tipo)
        if f.vertical == "top":
            estilo += "spacingTop=4;"
        celda(_html(f.renglones), estilo, f.x, f.y, f.w, f.h)

    for ln in lz.lineas:
        inicio = "block" if ln.flecha == "ambas" else "none"
        fin = "block" if ln.flecha in ("fin", "ambas") else "none"
        estilo = (f"html=1;rounded=0;endArrow={fin};endFill=1;startArrow={inicio};startFill=1;endSize=7;"
                  f"startSize=7;strokeColor={ln.color};strokeWidth={ln.ancho};{'dashed=1;' if ln.punteada else ''}")
        e = ET.SubElement(raiz, "mxCell", id=f"c{next(contador)}", value="", style=estilo, edge="1", parent="1")
        g = ET.SubElement(e, "mxGeometry", relative="1", **{"as": "geometry"})
        (x0, y0), (x1, y1) = ln.puntos[0], ln.puntos[-1]
        ET.SubElement(g, "mxPoint", x=f"{x0:.1f}", y=f"{y0:.1f}", **{"as": "sourcePoint"})
        ET.SubElement(g, "mxPoint", x=f"{x1:.1f}", y=f"{y1:.1f}", **{"as": "targetPoint"})
        if len(ln.puntos) > 2:
            arr = ET.SubElement(g, "Array", **{"as": "points"})
            for (x, y) in ln.puntos[1:-1]:
                ET.SubElement(arr, "mxPoint", x=f"{x:.1f}", y=f"{y:.1f}")

    for t in lz.textos:
        if t.medida is None:
            continue
        x0, y0, x1, y1 = t.medida
        estilo = (f"text;html=1;align={t.alinear};verticalAlign=middle;fontFamily=Arial;spacing=0;"
                  f"{'labelBackgroundColor=#ffffff;' if t.fondo else ''}")
        celda(_html(t.renglones), estilo, x0 - 4, y0 - 2, x1 - x0 + 8, y1 - y0 + 4)

    ET.indent(archivo)
    ET.ElementTree(archivo).write(ruta, encoding="utf-8", xml_declaration=False)


# ---------------------------------------------------------------- ayudas de composición

def repartir(x0: float, ancho: float, n: int, sep: float) -> list[tuple[float, float]]:
    """n columnas iguales dentro de [x0, x0 + ancho] con separación sep: lista de (x, w)."""
    w = (ancho - sep * (n - 1)) / n
    return [(x0 + i * (w + sep), w) for i in range(n)]


def flechas_en_fila(lz: Lienzo, cajas: list[Forma], **kw) -> None:
    for a, b in zip(cajas, cajas[1:]):
        y = a.y + a.h / 2
        lz.linea([(a.x + a.w, y), (b.x, y)], **kw)


# ---------------------------------------------------------------- 1. arquitectura general (§10)

def arquitectura_general(c: dict) -> Lienzo:
    W, H = 1300, 1640
    lz = Lienzo("arquitectura_1_general", W, H, "Arquitectura general del sistema",
                "Siete capas, de los datos abiertos al ruteo. Cada caja es un archivo, una tabla o un script del "
                "repositorio; a la derecha, cómo se comprueba cada capa.")
    X_ETQ, W_ETQ = 30, 150
    X_CMP, W_CMP = 206, 800
    X_VAL, W_VAL = 1022, 248
    lz.texto(X_VAL + W_VAL / 2, 100, [T("Cómo se comprueba", 10.5)], fondo=False)

    filas = {}

    def fila(clave, numero, nombre, y, h, capa, detalle=""):
        borde, fondo = CAPA[capa]
        rengs = [Renglon(numero, 15, TEXTO, True), T(nombre, 11)]
        if detalle:
            rengs.append(M(detalle, 7.8))
        lz.forma("caja", X_ETQ, y, W_ETQ, h, rengs, borde=borde, fondo=fondo, grosor=1.6)
        lz.forma("panel", X_CMP, y, W_CMP, h, borde=borde, fondo=fondo, grosor=1.6, contenedor=True)
        filas[clave] = (y, h)

    def validacion(clave, texto):
        y, h = filas[clave]
        lz.forma("caja", X_VAL, y, W_VAL, h, [D(texto, 8.6)], borde="#9c9c9c", fondo=BLANCO, alinear="left")

    def entre(clave_a, clave_b, etiqueta, x=None):
        ya, ha = filas[clave_a]
        yb, _ = filas[clave_b]
        x = X_CMP + W_CMP / 2 if x is None else x
        lz.linea([(x, ya + ha), (x, yb)], ancho=2.2, color="#444444")
        lz.texto(x + 12, (ya + ha + yb) / 2, [D(etiqueta, 8.6)], alinear="left")

    # 1. Fuentes
    fila("fuentes", "1", "Fuentes de\ndatos", 120, 112, "fuentes", "datos.cdmx.gob.mx\nOpenStreetMap")
    y, h = filas["fuentes"]
    piezas = [("Reportes de agua", "SACMEX · CSV 2022 a 2024\n313,756 filas"),
              ("Solicitudes *0311", "ADIP (Locatel) · CSV 2023\n569,362 filas"),
              ("Capas geográficas", "alcaldías, colonias, CP,\nCenso, IDS y Atlas (AGEB)"),
              ("Red vial", "OpenStreetMap (osmnx)\nred para autos")]
    for (x, w), (t, d) in zip(repartir(X_CMP + 16, W_CMP - 32, 4, 18), piezas):
        lz.forma("artefacto", x, y + 14, w, h - 28, [T(t, 9.8), D(d, 8.4)], borde=CAPA["fuentes"][0])
    validacion("fuentes", "• Huella SHA-256 de cada archivo\n  en docs/fuentes_datos.md\n• Fecha y URL de descarga")

    # 2. ETL
    fila("etl", "2", "ETL", 282, 112, "etl", "actualizar_cubos.py\n(10 pasos en orden)")
    y, h = filas["etl"]
    piezas = [("Extracción", "descargar_capas.py\nsql/01 y 02 (\\copy)"),
              ("Limpieza", "sql/04_staging.sql: tipos,\n2023, repetidas, banderas"),
              ("Transformación", "hechos_evento.py · capas.py\nmalla_h3.py · grafo_vial.py"),
              ("Carga", "COPY y to_sql (Python)\nsql/08 y sql/09")]
    cajas = [lz.forma("caja", x, y + 14, w, h - 28, [T(t, 9.8), D(d, 8.4)], borde=CAPA["etl"][0])
             for (x, w), (t, d) in zip(repartir(X_CMP + 16, W_CMP - 32, 4, 26), piezas)]
    flechas_en_fila(lz, cajas)
    validacion("etl", "• sql/03: conteos de la carga cruda\n• sql/05: 18 de 18 cifras de la P1\n"
                      "  «coincide»")

    # 3. Base de datos histórica
    fila("base", "3", "Base de datos\nhistórica", 444, 140, "base", "PostgreSQL 17 o 18\nbase cdmx_riesgo")
    y, h = filas["base"]
    x_pg = X_CMP + 230
    lz.forma("panel", x_pg, y + 10, W_CMP - 246, h - 20, [Renglon("PostgreSQL · base cdmx_riesgo", 8.6,
             TEXTO_SECUNDARIO, True)], borde="#8aa6cf", fondo=BLANCO, punteada=True, grosor=1, contenedor=True,
             vertical="top", alinear="left")
    archivos = lz.forma("artefacto", X_CMP + 16, y + 22, 196, h - 44,
                        [T("data/processed/", 9.8), D("parquet y GraphML que\nleen los scripts de Python", 8.4)],
                        borde=CAPA["base"][0])
    piezas = [("raw", "copia fiel de los CSV\n883,118 filas"),
              ("stg", "limpio, solo 2023\nhechos_evento: 223,353"),
              ("geo", "capas en texto WKT\nceldas_h3: 1,809")]
    for (x, w), (t, d) in zip(repartir(x_pg + 14, W_CMP - 246 - 28, 3, 18), piezas):
        lz.forma("cilindro", x, y + 34, w, h - 46, [T(t, 10), D(d, 8.4)], borde=CAPA["base"][0])
    validacion("base", "• sql/07_calidad.sql: nulos,\n  reglas entre atributos y\n  atípicos en stg.v_anomalias\n"
                       "• Nada se borra: banderas")

    # 4. Modelo multidimensional
    fila("multidim", "4", "Modelo\nmultidimensional", 634, 196, "multidim", "esquema dw\n(sql/08)")
    y, h = filas["multidim"]
    cx, cy = X_CMP + 300, y + h / 2 + 6
    centro = lz.forma("caja", cx - 82, cy - 30, 164, 60, [T("dw.hechos_evento", 9.6), D("223,353 eventos", 8.4)],
                      borde=CAPA["multidim"][0], fondo="#fbd9c7", grosor=1.6)
    dims_izq = ["dim_tiempo (365)", "dim_hora (24)", "dim_celda (1,809)"]
    dims_der = ["dim_familia (8)", "dim_canal (26)", "dim_ubicacion (4)"]
    for lado, dims in (("izq", dims_izq), ("der", dims_der)):
        for k, nombre in enumerate(dims):
            yy = cy - 62 + k * 46
            xx = cx - 82 - 56 - 142 if lado == "izq" else cx + 82 + 56
            lz.forma("caja", xx, yy, 142, 28, [M(nombre, 7.8)], borde=CAPA["multidim"][0])
            if lado == "izq":
                lz.linea([(xx + 142, yy + 14), (centro.x, cy)], flecha="ninguna", ancho=1)
            else:
                lz.linea([(centro.x + centro.w, cy), (xx, yy + 14)], flecha="ninguna", ancho=1)
    colonia = lz.forma("caja", cx - 76, y + 12, 152, 28, [M("dim_colonia (1,814)", 7.8)],
                       borde=CAPA["multidim"][0])
    lz.linea([(cx, colonia.y + colonia.h), (cx, centro.y)], flecha="ninguna", ancho=1)
    x_der = X_CMP + 600
    lz.forma("caja", x_der, y + 16, 184, 76, [T("Esquema estrella", 9.6),
             D("grano: un evento\nmedidas: n_eventos,\ndias_atencion, concluido", 8.2)], borde=CAPA["multidim"][0])
    lz.forma("caja", x_der, y + 104, 184, 76, [T("dw.v_hechos", 9.6),
             D("vista desnormalizada\nque usan los cubos\ny el tablero", 8.2)], borde=CAPA["multidim"][0])
    validacion("multidim", "• stg.hechos_evento = dw.hechos_evento\n  = dw.v_hechos: 223,353 filas\n"
                           "• Miembro «sin dato» (id = -1):\n  ningún hecho queda sin llave")

    # 5. Lattice de cubos
    fila("lattice", "5", "Lattice de\ncubos", 880, 160, "lattice", "lattice_olap.py\n(sql/09)")
    y, h = filas["lattice"]
    _mini_lattice(lz, X_CMP + 22, y + 14, 190, h - 28)
    piezas = [("16 cuboides", "4 dimensiones: familia,\nespacio, tiempo y canal\n(81 con jerarquías)"),
              ("Greedy HRU", "4 cuboides materializados\ncosto de consulta −78%"),
              ("8 cubos de negocio", "dw.mv_c1 a dw.mv_c8\nROLLUP, CUBE y\nGROUPING SETS")]
    for (x, w), (t, d) in zip(repartir(X_CMP + 230, W_CMP - 246, 3, 16), piezas):
        lz.forma("caja", x, y + 20, w, h - 40, [T(t, 9.8), D(d, 8.4)], borde=CAPA["lattice"][0])
    validacion("lattice", "• Cada cuboide suma los mismos\n  223,353 eventos (lo comprueba\n  lattice_olap.py)\n"
                          "• Lectura en docs/analisis_cubos.md")

    # 6. Machine learning
    fila("ml", "6", "Machine\nLearning", 1090, 262, "ml", "Python 3.12\nscikit-learn\nLightGBM")
    y, h = filas["ml"]
    cols = repartir(X_CMP + 16, W_CMP - 32, 4, 26)
    piezas_a = [("artefacto", "modelado.parquet", f"celda × día: {c['filas_modelado']:,} filas\n"
                 f"{c['variables_modelado']} variables · y a 72 h", True),
                ("caja", "Clasificación", f"árbol, Random Forest y\nLightGBM: PR-AUC {c['pr_auc_mejor']:.3f}\n"
                 f"(línea base {c['pr_auc_base']:.3f})", True),
                ("caja", "Niveles de riesgo", "bajo, medio, alto, crítico\npor temporada (t18 y t19)",
                 listo("niveles")),
                ("caja", "Ruteo adaptativo", "largo × (1 + λ · riesgo)\ngrafo de 125,039 nodos", True)]
    fila_a = [lz.forma(tipo, x, y + 16, w, 96, [T(t, 9.8), D(d, 8.4)], borde=CAPA["ml"][0], punteada=not ok)
              for (x, w), (tipo, t, d, ok) in zip(cols, piezas_a)]
    flechas_en_fila(lz, fila_a)
    piezas_b = [("Regresión (t11)", "sesgo de reporte:\nbinomial negativa", True),
                ("Clustering (t14)", "tipologías de zona\nK-Means y DBSCAN (C5)", listo("clustering")),
                ("Asociación (t15)", "reglas Apriori\nsobre el cubo C2", listo("apriori")),
                ("Secuencias (t10)", f"prueba de Knox: {c['radio_knox']} m\ny {c['ventana_knox']} h tras "
                 "encharcar", True)]
    fila_b = [lz.forma("caja", x, y + 148, w, 96, [T(t, 9.8), D(d, 8.4)], borde=CAPA["ml"][0], punteada=not ok)
              for (x, w), (t, d, ok) in zip(cols, piezas_b)]
    lz.linea([(fila_b[0].x + fila_b[0].w / 2, fila_b[0].y), (fila_a[0].x + fila_a[0].w / 2, fila_a[0].y + 96)])
    lz.texto(fila_b[0].x + fila_b[0].w / 2 + 8, (fila_b[0].y + fila_a[0].y + 96) / 2,
             [D("factor_subregistro", 8)], alinear="left")
    lz.linea([(fila_b[3].x + fila_b[3].w / 2, fila_b[3].y), (fila_a[3].x + fila_a[3].w / 2, fila_a[3].y + 96)])
    lz.texto(fila_b[3].x + fila_b[3].w / 2 + 8, (fila_b[3].y + fila_a[3].y + 96) / 2,
             [D("radio y ventana", 8)], alinear="left")
    validacion("ml", "• validar_fuga.py: ninguna\n  variable usa fechas futuras\n• Validación temporal por días\n"
                     "• Prueba: agosto a diciembre\n• Ruteo: 37 de 37 pruebas\n  contra networkx")

    # 7. Tablero
    fila("tablero", "7", "Dashboard", 1402, 124, "tablero", "Streamlit\nTableau")
    y, h = filas["tablero"]
    piezas = [("componente", "App Streamlit (t24)", "niveles por fecha y\nescenario; ruta segura\ncontra ruta corta",
               listo("app")),
              ("componente", "Tableau", "exploración de los\ncubos (CSV de olap/)", listo("tableau")),
              ("artefacto", "Notebooks 01 a 09", "ejecutados, con figuras\nen docs/figuras/", True),
              ("artefacto", "Rutas en GeoJSON", "contrato de la P1;\nalertas con formato\nde Waze", True)]
    for (x, w), (tipo, t, d, ok) in zip(repartir(X_CMP + 16, W_CMP - 32, 4, 18), piezas):
        lz.forma(tipo, x, y + 14, w, h - 28, [T(t, 9.6), D(d, 8.2)], borde=CAPA["tablero"][0], punteada=not ok)
    validacion("tablero", "• Capturas y salidas de cada\n  sección en docs/evidencias/")

    # Flechas entre capas
    entre("fuentes", "etl", "HTTPS: portal de datos abiertos y Overpass API (osmnx)")
    entre("etl", "base", "COPY, INSERT y to_sql (psycopg 3 y SQLAlchemy)")
    entre("base", "multidim", "sql/08: llaves sustitutas y miembro «sin dato»")
    entre("multidim", "lattice", "dw.v_hechos → sql/09 y lattice_olap.py")
    entre("lattice", "ml", "cubos C2 y C5 para Apriori y clustering")
    entre("ml", "tablero", "probabilidades, niveles y rutas")
    # Los scripts de Python leen archivos, no la base: flecha por el canal entre etiquetas y paneles
    yb = archivos.y + archivos.h - 14
    x_canal = X_ETQ + W_ETQ + 13
    ya, ha = filas["ml"]
    lz.linea([(archivos.x, yb), (x_canal, yb), (x_canal, ya + 64), (fila_a[0].x, ya + 64)], ancho=1.6,
             color=CAPA["base"][0])
    y_base, h_base = filas["base"]
    lz.texto(X_CMP + 16, (y_base + h_base + filas["multidim"][0]) / 2,
             [D("hechos_evento, celdas_h3 y grafo pasan a Python como archivos", 8.2)], alinear="left")

    # Leyenda
    yl = 1560
    lz.forma("caja", 40, yl, 40, 22, borde="#666666", punteada=True)
    lz.texto(90, yl + 11, [D("borde punteado: la tarea todavía no deja su archivo en el repositorio (se actualiza "
                             "al volver a correr src/diagramas_arquitectura.py)", 8.6)], alinear="left", fondo=False)
    lz.linea([(40, yl + 48), (80, yl + 48)], ancho=1.6, color=CAPA["base"][0])
    lz.texto(90, yl + 48, [D("flecha azul: datos que van de la capa 3 a la 6 en archivos (data/processed/), "
                             "sin pasar por la base", 8.6)], alinear="left", fondo=False)
    return lz


def _mini_lattice(lz: Lienzo, x: float, y: float, w: float, h: float) -> None:
    """Lattice base de 4 dimensiones (16 cuboides) con los que materializa el greedy HRU rellenos."""
    lz.forma("panel", x, y, w, h, borde=CAPA["lattice"][0], fondo=BLANCO, grosor=1, contenedor=True)
    dims = "FETC"
    niveles = [[frozenset(s) for s in combinations(dims, k)] for k in range(5)]
    elegidos = {frozenset("FETC")} | {frozenset(s) for s in combinations(dims, 3)}
    alto_util = h - 46
    pos = {}
    for k, nivel in enumerate(niveles):
        yy = y + 12 + k * alto_util / 4
        for i, s in enumerate(nivel):
            xx = x + w / 2 + (i - (len(nivel) - 1) / 2) * 26
            pos[s] = (xx, yy)
    for k in range(4):
        for a in niveles[k]:
            for b in niveles[k + 1]:
                if a < b:
                    lz.linea([pos[a], pos[b]], flecha="ninguna", ancho=0.6, color="#b3b3b3")
    for s, (xx, yy) in pos.items():
        lz.forma("punto", xx - 5, yy - 5, 10, 10, borde="#7a5a00", fondo=SERIES[3] if s in elegidos else BLANCO)
    lz.texto(x + w / 2, y + h - 11, [D("relleno: materializados (HRU)", 7.6)], fondo=False, revisar=False)


# ---------------------------------------------------------------- 2. despliegue (§11)

def despliegue(c: dict) -> Lienzo:
    W, H = 1300, 1100
    lz = Lienzo("arquitectura_2_despliegue", W, H, "Despliegue: dónde corre cada pieza",
                "Diagrama de despliegue UML. Todo el procesamiento corre en una computadora del equipo; en la nube "
                "solo están las fuentes, el repositorio y los reportes.")
    nodo = dict(contenedor=True, vertical="top")
    lz.forma("nodo", 30, 132, 920, 900, [E("«device»", 9), T("Computadora del equipo", 12),
             D("Windows o macOS, con las versiones fijas de requirements.txt", 9)], profundidad=22, **nodo)

    # PostgreSQL y su cliente
    pg = lz.forma("nodo", 60, 250, 350, 372, [E("«execution environment»", 8.6), T("PostgreSQL 17 o 18", 11),
                  D("base cdmx_riesgo · puerto 5432", 8.6)], fondo=CAPA["base"][1], **nodo)
    esquemas = [("raw", "copia fiel de los dos CSV"), ("stg", "2023 limpio y hechos_evento"),
                ("geo", "capas y celdas_h3 en WKT"), ("dw", "estrella, v_hechos y 8 cubos")]
    for k, (nombre, det) in enumerate(esquemas):
        lz.forma("componente", 85, 332 + k * 70, 300, 60, [E("«schema»", 8), T(nombre, 9.6), D(det, 8.2)],
                 fondo=BLANCO, borde=CAPA["base"][0])
    psql = lz.forma("componente", 85, 668, 300, 62, [E("«tool»", 8), T("psql", 9.6), D("corre sql/01 a sql/09", 8.2)],
                    fondo=BLANCO)
    lz.linea([(235, psql.y), (235, pg.y + pg.h)])
    lz.texto(243, (psql.y + pg.y + pg.h) / 2, [D("psql -f · \\copy", 8)], alinear="left")

    # Python
    py = lz.forma("nodo", 500, 250, 410, 482, [E("«execution environment»", 8.6), T("Python 3.12 (.venv)", 11),
                  D("pandas · scikit-learn · LightGBM · geopandas · h3 · osmnx", 8.4)], fondo=CAPA["ml"][1], **nodo)
    artefactos = [("ETL en Python", "descargar_capas.py · capas.py · hechos_evento.py\n"
                                    "malla_h3.py · grafo_vial.py · actualizar_cubos.py"),
                  ("Variables y modelos", "variables.py · modelado.py · sesgo_reporte.py\n"
                                          "modelos.py · metricas.py · knox.py"),
                  ("Ruteo", "ruteo.py · evaluar_ruteo.py · verificar_ruteo.py"),
                  ("Notebooks 01 a 09", "Jupyter con el kernel cdmx_riesgo"),
                  ("data/processed/", "parquet · GraphML · joblib · CSV · JSON")]
    for k, (nombre, det) in enumerate(artefactos):
        lz.forma("artefacto", 522, 334 + k * 77, 366, 64, [T(nombre, 9.6), D(det, 8.2)], borde=CAPA["ml"][0])
    lz.linea([(py.x, 430), (pg.x + pg.w + pg.profundidad, 430)], flecha="ambas")
    lz.texto(455, 470, [E("«protocol»", 7.8), D("TCP 5432\npsycopg 3\nSQLAlchemy", 7.8)])

    # Spark
    sp = lz.forma("nodo", 60, 800, 350, 196, [E("«execution environment»", 8.6), T("Java 21 · Spark 4.3", 11),
                  D("pyspark en modo local, sin clúster", 8.6)], fondo="#fff4e8", **nodo)
    lz.forma("componente", 85, 884, 300, 84, [E("«library»", 8), T("Spark ML (t35)", 9.6),
             D("StringIndexer · OneHotEncoder · Imputer\nVectorAssembler · StandardScaler", 8.2)], fondo=BLANCO,
             borde=CAPA["multidim"][0])
    lz.linea([(py.x, 700), (455, 700), (455, 900), (sp.x + sp.w + sp.profundidad, 900)])
    lz.texto(455, 800, [E("«protocol»", 7.8), D("py4j", 7.8)])

    # Streamlit
    st = lz.forma("nodo", 500, 800, 410, 196, [E("«execution environment»", 8.6), T("Streamlit 1.67", 11),
                  D("app/app.py · puerto 8501", 8.6)], fondo=CAPA["tablero"][1], **nodo)
    lz.forma("componente", 522, 884, 366, 84, [E("«component»", 8), T("App demo (t24)", 9.6),
             D("mapa de niveles (folium), escenario\ny ruta segura contra ruta corta", 8.2)], fondo=BLANCO,
             borde=CAPA["tablero"][0], punteada=not listo("app"))
    lz.linea([(705, py.y + py.h), (705, st.y - st.profundidad)])
    lz.texto(713, (py.y + py.h + st.y - st.profundidad) / 2, [D("importa ruteo.py y lee los parquet", 8)],
             alinear="left")

    # Nube y usuario
    nube = lz.forma("nodo", 1030, 132, 240, 560, [E("«device»", 9), T("Servicios en la nube", 11)],
                    profundidad=20, **nodo)
    servicios = [("Datos abiertos CDMX", "CSV de SACMEX y *0311\ny capas geográficas"),
                 ("OpenStreetMap", "Overpass API: red vial\n(la baja osmnx)"),
                 ("GitHub", "código, SQL, notebooks\ny evidencias"),
                 ("Google Drive", "reportes y presentación")]
    for k, (nombre, det) in enumerate(servicios):
        lz.forma("componente", 1048, 222 + k * 112, 204, 92, [E("«component»", 8), T(nombre, 9.4), D(det, 8.2)],
                 fondo="#f3f3f3", borde=CAPA["fuentes"][0])
    lz.linea([(nube.x, 430), (py.x + py.w + py.profundidad, 430)], flecha="ambas")
    lz.texto(1001, 470, [E("«protocol»", 7.6), D("HTTPS\ndescargas\ny git", 7.6)])
    nav = lz.forma("nodo", 1030, 780, 240, 216, [E("«device»", 9), T("Usuario", 11), D("cualquier computadora", 8.6)],
                   profundidad=20, **nodo)
    lz.forma("componente", 1048, 876, 204, 92, [E("«execution environment»", 7.6), T("Navegador web", 9.4),
             D("mapa, escenario y ruta", 8.2)], fondo=BLANCO, borde=CAPA["tablero"][0])
    lz.linea([(st.x + st.w + st.profundidad, 930), (nav.x, 930)])
    lz.texto(1001, 965, [E("«protocol»", 7.6), D("HTTP\n:8501", 7.6)])

    yl = 1060
    lz.forma("caja", 40, yl - 11, 40, 22, borde="#666666", punteada=True)
    lz.texto(90, yl, [D("borde punteado: la tarea todavía no deja su archivo en el repositorio", 8.6)],
             alinear="left", fondo=False)
    return lz


# ---------------------------------------------------------------- 3. flujo ETL (§12)

def flujo_etl(c: dict) -> Lienzo:
    W, H = 1300, 912
    lz = Lienzo("arquitectura_3_flujo_etl", W, H, "Flujo ETL: de los CSV del portal a la estrella, los cubos y la "
                "tabla de modelado", "Cuatro etapas en orden; abajo, la validación que cierra cada una. Los "
                "ejemplos son registros reales de 2023.")
    cols = repartir(30, 1240, 4, 34)
    borde, fondo = CAPA["etl"]
    volumen = ["raw: 313,756 + 569,362 filas",
               "stg: 2023, con banderas de calidad",
               "hechos_evento: 223,353 eventos\n(98.16% con celda H3)",
               f"dw: 223,353 hechos · 8 cubos\nmodelado: {c['filas_modelado']:,} celda-día"]
    etapas = [
        ("1  Extracción", "descargar_capas.py\nsql/01_crear_tablas.sql\nsql/02_cargar_datos.sql\ngrafo_vial.py",
         "• Baja las capas del portal y anota\n  URL, fecha y huella SHA-256\n• Copia los dos CSV tal cual al\n"
         "  esquema raw (NA → NULL)\n• Baja la red vial de OSM con\n  osmnx y deja la componente\n  fuertemente conexa",
         "\\copy raw.reportes_agua\n  FROM 'ReportesAgua20222024.csv'\n  WITH (FORMAT csv, HEADER true,\n"
         "        NULL 'NA')\n→ COPY 313756"),
        ("2  Limpieza", "sql/04_staging.sql\nsql/07_calidad.sql",
         "• Tipos de dato y solo 2023\n• Filas repetidas: se marcan,\n  no se borran: 39 en 2023\n  (12,729 de 2022 a 2024)\n"
         "• Hueco de abril marcado: 13\n  reportes del 12 al 30 (6,174 en\n  las mismas fechas de marzo)\n"
         "• Coordenada válida: dentro de\n  la CDMX y distinta de 0\n"
         "• Edad fuera de 10 a 110 → NULL\n• Reglas entre atributos y\n  atípicos en stg.v_anomalias",
         "id_stg 928 = id_stg 927\n(R-20230103-0102, Fuga)\n→ fila_repetida = true\n\n"
         "id_stg 41368 · 2023-04-13\n→ hueco_abril = true"),
        ("3  Transformación", "capas.py · hechos_evento.py\nmalla_h3.py · variables.py\nmodelado.py",
         "• Tipo original → 8 familias\n  (stg.mapa_familia)\n• fecha + hora → fecha_hora\n"
         "• Nivel de ubicación 1 a 4; sin\n  coordenada, el punto del CP\n• Punto → alcaldía, colonia,\n"
         "  AGEB, CP y celda H3 (res 8)\n• Contexto por celda (Censo, IDS,\n  Atlas, vialidad) y ventanas\n"
         "  que solo usan días ≤ t",
         "SACMEX 65623 · Hundimiento\n2023-07-10 13:43:40\n(19.3601, -99.1308)\n→ socavon · nivel 1\n"
         "→ Iztapalapa\n→ celda 8849958587fffff"),
        ("4  Carga", "bd.copiar (COPY FROM STDIN)\ncapas.a_postgres (to_sql)\nsql/08_modelo_estrella.sql\n"
         "sql/09_cubos_olap.sql",
         "• stg.hechos_evento y geo.* se\n  cargan desde Python\n• Dimensiones con llave\n  sustituta y miembro -1\n"
         "• Hechos con sus 7 llaves\n• 8 vistas materializadas\n• parquet para los modelos",
         "evento 118196\n→ id_tiempo 20230710\n→ id_hora 13 · id_celda 634\n→ id_familia 8 (socavon)\n"
         "→ dw.hechos_evento"),
    ]
    validaciones = ["sql/03_verificacion.sql: conteos,\nfechas, nulos y 153 puntos\nfuera del rectángulo de la CDMX",
                    "sql/05_conteos_p1.sql: las 18\ncifras de la P1 dicen «coincide»",
                    "98.16% de eventos con celda;\nvalidar_fuga.py: en 8 cortes\nninguna variable usa el futuro",
                    "stg = dw = v_hechos: 223,353\nfilas; cada cuboide suma\nlos mismos 223,353 eventos"]
    y_vol, y_col, h_col = 112, 192, 496
    y_val, h_val = 728, 92
    for (x, w), (titulo, scripts, hace, ejemplo), vol, val in zip(cols, etapas, volumen, validaciones):
        lz.forma("caja", x + 10, y_vol, w - 20, 52, [D(vol, 8.6)], borde="#9c9c9c", fondo="#f3f3f3")
        lz.forma("panel", x, y_col, w, h_col, [T(titulo, 12.5)], borde=borde, fondo=fondo, contenedor=True,
                 vertical="top", alinear="left", grosor=1.6)
        lz.forma("caja", x + 12, y_col + 40, w - 24, 80, [M(scripts, 7.9)], fondo=BLANCO, borde="#9db9e0",
                 alinear="left")
        lz.forma("caja", x + 12, y_col + 132, w - 24, 216, [Renglon("Qué hace", 9.2, TEXTO, True), D(hace, 8.5)],
                 fondo=BLANCO, borde="#9db9e0", alinear="left", vertical="top")
        lz.forma("caja", x + 12, y_col + 360, w - 24, 122, [Renglon("Ejemplo", 9.2, TEXTO, True), M(ejemplo, 7.9)],
                 fondo="#fffbea", borde=SERIES[3], alinear="left", vertical="top")
        lz.linea([(x + w / 2, y_col + h_col), (x + w / 2, y_val)], color=CAPA["ml"][0])
        lz.forma("caja", x + 10, y_val, w - 20, h_val, [Renglon("Validación", 9.2, TEXTO, True), D(val, 8.5)],
                 borde=CAPA["ml"][0], fondo="#eef9f5")
    for (x1, w1), (x2, _) in zip(cols, cols[1:]):
        lz.linea([(x1 + w1, y_col + 240), (x2, y_col + 240)], ancho=2.2, color="#444444")
        lz.linea([(x1 + w1 - 10, y_vol + 26), (x2 + 10, y_vol + 26)], ancho=1.4)
    lz.texto(30, 848, [D("Orquestación: src/actualizar_cubos.py corre los pasos en orden (capas, grafo si falta, "
                         "hechos, malla, calidad, estrella, cubos, lattice, modelado y prueba de fuga).", 8.8),
                       D("En la computadora de prueba la cadena completa tardó 108 s sin volver a bajar el grafo; con "
                         "--solo-cubos solo refresca las vistas materializadas y exporta los CSV.", 8.8)],
             alinear="left", vertical="top", fondo=False)
    return lz


# ---------------------------------------------------------------- 4. CRISP-DM (§9)

def crisp_dm(c: dict) -> Lienzo:
    W, H = 1300, 790
    lz = Lienzo("arquitectura_4_crisp_dm", W, H, "CRISP-DM aplicado al proyecto",
                "Las seis fases, lo que se hizo en cada una y el sprint en que se trabajó. Las flechas punteadas son "
                "vueltas que sí ocurrieron.")
    fases = {
        "negocio": ((60, 120, 400, 150), "1  Comprensión del negocio", "S1",
                    "• Pregunta: qué zonas tendrán una falla en\n  las próximas 72 h y cómo rodearlas\n"
                    "• Objetivo v2: clasificar el riesgo en 4\n  niveles y usarlo como peso del ruteo\n"
                    "• Éxito: superar a la línea base en PR-AUC;\n  CE5 del acta de la P1 para el ruteo"),
        "datos": ((840, 120, 400, 150), "2  Comprensión de los datos", "S1 y S2",
                  "• SACMEX 2022 a 2024 y *0311 2023:\n  883,118 filas, más capas y red vial\n"
                  "• EDA espacio-temporal y calidad\n  (01_eda, sql/07_calidad.sql)\n"
                  "• Hallazgos: hueco de abril; 60% del\n  *0311 sin coordenada útil"),
        "preparacion": ((840, 340, 400, 150), "3  Preparación de los datos", "S1 a S3",
                        "• Staging, capas, malla H3 res 8 y tabla\n  integrada de 223,353 eventos\n"
                        "• Estrella, lattice y 8 cubos OLAP\n"
                        f"• Tabla celda × día: {c['filas_modelado']:,} filas\n  y {c['variables_modelado']} variables sin fuga"),
        "modelado": ((840, 560, 400, 150), "4  Modelado", "S3 a S5",
                     "• Clasificación: línea base, logística,\n  árbol, Random Forest y LightGBM\n"
                     "• Knox, sesgo de reporte, clustering\n  y reglas de asociación\n"
                     "• Ruteo con el riesgo como costo"),
        "evaluacion": ((60, 560, 400, 150), "5  Evaluación", "S4 y S5",
                       "• Partición temporal: ene a jul / ago a dic\n"
                       f"• PR-AUC {c['pr_auc_mejor']:.3f} contra {c['pr_auc_base']:.3f} de la\n"
                       "  línea base; niveles monótonos\n"
                       "• Ruteo: el CE5 se cumple con λ = 1\n• Bootstrap por días e IC 95%"),
        "despliegue": ((60, 340, 400, 150), "6  Despliegue (propuesto)", "S5 y S6",
                       "• App en Streamlit: niveles por fecha\n  y escenario, ruta segura contra corta\n"
                       "• actualizar_cubos.py rehace todo con\n  un nuevo corte del portal\n"
                       "• Eventos externos con el formato\n  de las alertas de Waze"),
    }
    cajas = {}
    for clave, ((x, y, w, h), titulo, sprint, texto) in fases.items():
        borde = {"modelado": CAPA["ml"][0], "evaluacion": CAPA["ml"][0], "despliegue": CAPA["tablero"][0]}.get(
            clave, CAPA["etl"][0])
        cajas[clave] = lz.forma("caja", x, y, w, h, [T(titulo, 11.5), Renglon(f"Sprint {sprint}", 8.6,
                                TEXTO_SECUNDARIO, True), D(texto, 8.8)], borde=borde, fondo=BLANCO, grosor=1.8,
                                alinear="left", vertical="top")
    lz.forma("cilindro", 565, 322, 170, 186, [T("Datos", 12), D("CSV del portal\n→ PostgreSQL\n(raw, stg, geo, dw)\n"
             "→ parquet\n(celda × día)", 8.6)], borde=CAPA["base"][0], fondo=CAPA["base"][1], grosor=1.6)
    n, d, p, m, e, s = (cajas[k] for k in ("negocio", "datos", "preparacion", "modelado", "evaluacion", "despliegue"))
    gris = dict(ancho=2.2, color="#444444")
    vuelta = dict(ancho=1.4, punteada=True)
    lz.linea([(n.x + n.w, n.y + 62), (d.x, d.y + 62)], **gris)
    lz.texto(650, n.y + 46, [D("objetivo v2 y criterios de éxito", 8.4)])
    lz.linea([(d.x, d.y + 112), (n.x + n.w, n.y + 112)], **vuelta)
    lz.texto(650, n.y + 136, [D("los datos se publican con meses de rezago:\nruteo por escenario, no en tiempo real", 8.2)])
    lz.linea([(d.x + d.w / 2, d.y + d.h), (p.x + p.w / 2, p.y)], **gris)
    lz.texto(d.x + d.w / 2 + 10, (d.y + d.h + p.y) / 2, [D("banderas: hueco de abril y ubicación", 8.2)],
             alinear="left")
    lz.linea([(p.x + p.w / 2 - 40, p.y + p.h), (m.x + m.w / 2 - 40, m.y)], **gris)
    lz.linea([(m.x + m.w / 2 + 40, m.y), (p.x + p.w / 2 + 40, p.y + p.h)], **vuelta)
    lz.texto(m.x + m.w / 2 + 50, (p.y + p.h + m.y) / 2, [D("variables nuevas (t17)", 8.2)], alinear="left")
    lz.linea([(m.x, m.y + 80), (e.x + e.w, e.y + 80)], **gris)
    lz.texto(650, m.y + 64, [D("PR-AUC, PAI, niveles y CE5", 8.4)])
    lz.linea([(e.x + e.w / 2 - 60, e.y), (s.x + s.w / 2 - 60, s.y + s.h)], **gris)
    lz.texto(s.x + s.w / 2 - 50, (s.y + s.h + e.y) / 2, [D("niveles y λ = 1", 8.2)], alinear="left")
    # Vuelta de la evaluación al negocio: con los cortes de julio el CE5 solo se cumplía con λ = 2; eso llevó a
    # fijar los niveles por temporada (t19), y con ellos se cumple con λ = 1
    xv = e.x + e.w + 50
    lz.linea([(e.x + e.w, e.y + 40), (xv, e.y + 40), (xv, n.y + n.h + 26), (n.x + n.w - 60, n.y + n.h + 26),
              (n.x + n.w - 60, n.y + n.h)], **vuelta)
    lz.texto(n.x + n.w - 52, n.y + n.h + 44, [D("el CE5 llevó a fijar los\nniveles por temporada", 8.2)],
             alinear="left")
    yl = 752
    lz.linea([(40, yl), (85, yl)], **gris)
    lz.texto(95, yl, [D("paso siguiente", 8.6)], alinear="left", fondo=False)
    lz.linea([(230, yl), (275, yl)], **vuelta)
    lz.texto(285, yl, [D("vuelta a una fase anterior", 8.6)], alinear="left", fondo=False)
    return lz


# ---------------------------------------------------------------- 5. KDD

def kdd(c: dict) -> Lienzo:
    W, H = 1300, 480
    lz = Lienzo("arquitectura_5_kdd", W, H, "Etapas de KDD en el proyecto",
                "Qué hace cada etapa, con qué archivos y cuántos datos quedan al salir de ella.")
    etapas = [("1 Limpieza", "tipos, solo 2023 y\nbanderas de calidad;\nnada se borra",
               "sql/04_staging\nsql/07_calidad", "883,118 filas\ncrudas → 2023\ncon banderas"),
              ("2 Integración", "une SACMEX y *0311;\nubica cada evento\nen celda, CP y AGEB",
               "sql/06\nhechos_evento.py\ncapas.py", "223,353 eventos\ncon nivel de\nubicación"),
              ("3 Selección", "qué se analiza:\nestrella, cuboides\ny cubos de negocio",
               "sql/08_modelo\n_estrella\nsql/09_cubos_olap", "estrella, 16\ncuboides y\n8 cubos"),
              ("4 Transformación", "malla H3 y ventanas\npor celda y día que\nsolo usan días ≤ t",
               "malla_h3.py\nvariables.py\nmodelado.py", f"{c['filas_modelado']:,}\nceldas-día y\n{c['variables_modelado']} variables"),
              ("5 Minería", "clasificación,\nregresión, clustering,\nasociación, secuencias\ny desviaciones",
               "tareas 10, 11,\n14, 15, 16, 17\ny 33", "6 tareas de\nminería de datos"),
              ("6 Evaluación", "partición temporal,\nPR-AUC, PAI,\nniveles y CE5",
               "metricas.py\ntareas 18, 19,\n22, 23 y 34", f"PR-AUC {c['pr_auc_mejor']:.3f}\nniveles monótonos\nCE5 con λ = 1"),
              ("7 Representación", "app, mapas,\nSHAP y figuras",
               "tareas 20 y 24\ndocs/figuras/", "app, mapas\ny figuras")]
    cols = repartir(30, 1240, 7, 24)
    colores = [CAPA["etl"][0]] * 3 + [CAPA["base"][0], CAPA["ml"][0], CAPA["ml"][0], CAPA["tablero"][0]]
    cajas = []
    for (x, w), (titulo, hace, archivos, queda), color in zip(cols, etapas, colores):
        cajas.append(lz.forma("caja", x, 140, w, 146, [T(titulo, 10), D(hace, 8.2), M(archivos, 7.4)], borde=color,
                              fondo=BLANCO, grosor=1.8, vertical="top"))
        lz.forma("caja", x + 6, 310, w - 12, 70, [D(queda, 8.2)], borde="#9c9c9c", fondo="#f3f3f3")
        lz.linea([(x + w / 2, 286), (x + w / 2, 310)], ancho=1, flecha="ninguna", color="#9c9c9c")
    flechas_en_fila(lz, cajas, ancho=2.2, color="#444444")
    t, e = cajas[3], cajas[5]
    lz.linea([(e.x + e.w / 2, e.y), (e.x + e.w / 2, 112), (t.x + t.w / 2, 112), (t.x + t.w / 2, t.y)], ancho=1.4,
             punteada=True)
    lz.texto((t.x + t.w / 2 + e.x + e.w / 2) / 2, 112, [D("vuelta: variables nuevas (t17)", 8.2)])
    lz.texto(30, 400, [D("Abajo de cada etapa, lo que queda al salir. La flecha punteada es la vuelta de la "
                         "evaluación a la transformación: en t17 se agregaron tasa_hist_celda, tasa_hist_vecinas y", 8.8),
                       D("dias_con_falla_30d, que solo usan días anteriores (validar_fuga_extra lo comprueba); sin "
                         "ellas la PR-AUC de LightGBM baja de 0.7446 a 0.7433.", 8.8)],
             alinear="left", vertical="top", fondo=False)
    return lz


# ---------------------------------------------------------------- 6. arquitectura de machine learning (§16)

def _versiones(paquetes: list[str]) -> str:
    from importlib import metadata
    partes = []
    for p in paquetes:
        try:
            partes.append(f"{p} {'.'.join(metadata.version(p).split('.')[:2])}")
        except metadata.PackageNotFoundError:
            continue
    return " · ".join(partes)


def _pr_auc_prueba() -> dict:
    """PR-AUC de prueba de los cinco modelos, de probabilidades_modelos.parquet (la misma cuenta del notebook 06)."""
    nombres = {"linea_base": "Línea base", "regresion_logistica": "Logística", "arbol_entropia": "Árbol (entropía)",
               "random_forest": "Random Forest", "lightgbm": "LightGBM"}
    salida = {"Línea base": 0.698, "Logística": 0.695, "Árbol (entropía)": 0.723, "Random Forest": 0.740,
              "LightGBM": 0.745}
    try:
        import pandas as pd
        from sklearn.metrics import average_precision_score
        p = pd.read_parquet(cfg.DIR_PROCESSED / "probabilidades_modelos.parquet")
        p = p[p["conjunto"] == "prueba"]
        for col, nombre in nombres.items():
            if f"p_{col}" in p:
                salida[nombre] = float(average_precision_score(p["y"], p[f"p_{col}"]))
    except Exception as e:  # noqa: BLE001
        print(f"  aviso: PR-AUC de prueba documentada (no se pudo leer probabilidades_modelos.parquet: {e})")
    return salida


def arquitectura_ml(c: dict) -> Lienzo:
    import numpy as np
    import pandas as pd
    from sklearn.model_selection import TimeSeriesSplit

    W, H = 1300, 1250
    lz = Lienzo("arquitectura_6_ml", W, H, "Arquitectura de machine learning",
                "Del cuboide celda × día a las probabilidades que usan los niveles de riesgo y el ruteo. Las cifras "
                "son de la prueba (agosto a diciembre de 2023).")
    verde, verde_claro = CAPA["ml"]

    def seccion(y, h, titulo):
        lz.forma("panel", 30, y, 1240, h, [Renglon(titulo, 11, TEXTO, True)], borde=verde, fondo=verde_claro,
                 contenedor=True, vertical="top", alinear="left", grosor=1.4)

    # A. Dataset
    seccion(100, 170, "A  Dataset")
    entradas = [("hechos_evento.parquet", "223,353 eventos"), ("celdas_h3.parquet", "1,809 celdas y su contexto"),
                ("subregistro_celda.parquet", "factor_subregistro (t11)")]
    for k, (nombre, det) in enumerate(entradas):
        lz.forma("artefacto", 50, 136 + k * 44, 240, 38, [M(nombre, 7.8), D(det, 7.8)], borde=verde)
    var = lz.forma("caja", 350, 150, 260, 96, [T("variables.py · modelado.py", 9.6),
                   D("ventanas por celda y día que solo\nusan eventos con fecha ≤ t;\nvalidar_fuga.py lo comprueba", 8.2)],
                   borde=verde)
    for k in range(3):
        lz.linea([(290, 155 + k * 44), (320, 155 + k * 44), (320, 198), (var.x, 198)],
                 flecha="fin" if k == 1 else "ninguna")
    mod = lz.forma("artefacto", 670, 136, 330, 118, [T("modelado.parquet", 10),
                   D(f"{c['filas_modelado']:,} filas: {c['celdas']:,} celdas × {c['dias']} días\n"
                     f"{c['variables_modelado']} variables: encharcamientos recientes,\nhistorial por familia, contexto físico "
                     "y social\ny = 1 si hay falla en t+1 a t+3 (23.7%)", 8.2)], borde=verde)
    lz.linea([(var.x + var.w, 198), (mod.x, 198)])
    lz.forma("caja", 1040, 136, 210, 118, [T("Al modelo entran", 9.6), D(
             f"{c['variables_modelado'] - 1} (todas menos mes) y {c['variables_nuevas']}\nnuevas de t17: "
             f"{c['variables']}. Sin mes,\nporque agosto a diciembre no\nexisten en el ajuste", 8.2)],
             borde="#9c9c9c")

    # B. Partición temporal y validación
    seccion(290, 228, "B  Partición temporal y validación (nunca aleatoria)")
    x0, ancho = 170, 1060
    inicio = pd.Timestamp("2023-01-01")

    def xd(fecha) -> float:
        return x0 + (pd.Timestamp(fecha) - inicio).days / 365 * ancho

    yb = 340
    lz.forma("rect", xd("2023-01-01"), yb, xd("2023-08-01") - xd("2023-01-01"), 30, borde=verde, fondo="#c7eee2",
             contenedor=True)
    lz.texto(xd("2023-06-12"), yb + 15, [D(f"entrenamiento ({c['filas_entrenamiento']:,} filas)", 8.4)], fondo=False,
             revisar=False)
    lz.forma("rect", xd("2023-08-01"), yb, xd("2023-12-29") - xd("2023-08-01"), 30,
             [D(f"prueba: agosto a diciembre ({c['filas_prueba']:,} filas)", 8.4)], borde=CAPA["etl"][0],
             fondo="#d6e7fb")
    lz.forma("rect", xd("2023-04-09"), yb, xd("2023-05-01") - xd("2023-04-09"), 30, borde="#7f7f7f", fondo="#bdbdbd",
             grosor=1)
    lz.forma("rect", xd("2023-07-29"), yb, xd("2023-08-01") - xd("2023-07-29"), 30, borde="#333333", fondo="#333333",
             grosor=0.8)
    lz.texto(xd("2023-04-20"), yb - 11, [D("hueco de abril: fuera del ajuste", 7.8)], fondo=False)
    lz.texto(xd("2023-07-31"), yb - 11, [D("embargo de 3 días", 7.8)], fondo=False)
    meses = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    for k, mes in enumerate(meses):
        lz.texto(xd(f"2023-{k + 1:02d}-15"), yb + 42, [D(mes, 7.8)], fondo=False)
    dias = pd.date_range("2023-01-01", "2023-07-31")
    tss = TimeSeriesSplit(n_splits=4, gap=3)
    for k, (i_tr, i_va) in enumerate(tss.split(np.arange(len(dias)))):
        yy = yb + 62 + k * 24
        lz.texto(160, yy + 7, [D(f"pliegue {k + 1}", 8)], alinear="right", fondo=False)
        lz.forma("rect", xd(dias[i_tr[0]]), yy, xd(dias[i_tr[-1]] + pd.Timedelta(days=1)) - xd(dias[i_tr[0]]), 14,
                 borde=verde, fondo="#c7eee2", grosor=0.8)
        lz.forma("rect", xd(dias[i_va[0]]), yy, xd(dias[i_va[-1]] + pd.Timedelta(days=1)) - xd(dias[i_va[0]]), 14,
                 borde="#b35a00", fondo="#f7c79f", grosor=0.8)
    lz.texto(x0 + 640, yb + 100, [D("TimeSeriesSplit por días: 4 pliegues y hueco de 3 días.", 8.4),
                                  D("En verde se ajusta, en naranja se califica (PR-AUC).", 8.4),
                                  D("Se elige la combinación con mayor PR-AUC medio.", 8.4)],
             alinear="left", fondo=False)

    # C. Transformación (t35)
    seccion(538, 300, "C  Transformación (t35): una ColumnTransformer y su equivalente en Spark ML")
    filas_t = [("categóricas (2)\ndia_semana, temporada", ["OneHotEncoder"], ["StringIndexer", "OneHotEncoder"],
                "9 columnas"),
               ("conteos (31)\nencharcamientos, historial", ["mediana", "log1p", "z"],
                ["Imputer", "SQLTransformer\nLOG1P", "StandardScaler"], "31 columnas"),
               ("resto (9)\ncontexto, tasas, factor", ["mediana", "z"], ["Imputer", "StandardScaler"], "9 columnas")]
    lz.texto(145, 584, [Renglon(f"{c['variables']} variables", 9.4, TEXTO, True)], fondo=False)
    lz.texto(390, 584, [Renglon("scikit-learn", 9.4, TEXTO, True)], fondo=False)
    lz.texto(800, 584, [Renglon("Spark ML (pyspark 4.3)", 9.4, TEXTO, True)], fondo=False)
    for k, (grupo, sk, sp, sale) in enumerate(filas_t):
        yy = 604 + k * 62
        lz.forma("caja", 50, yy, 190, 50, [D(grupo, 8.2)], borde="#9c9c9c", alinear="left")
        cajas_sk = [lz.forma("caja", x, yy + 8, w, 34, [M(t, 7.8)], borde=verde)
                    for (x, w), t in zip(repartir(262, 256, len(sk), 14), sk)]
        flechas_en_fila(lz, cajas_sk, ancho=1.1)
        cajas_sp = [lz.forma("caja", x, yy + 4, w, 42, [M(t, 7.6)], borde=CAPA["multidim"][0])
                    for (x, w), t in zip(repartir(600, 400, len(sp), 14), sp)]
        flechas_en_fila(lz, cajas_sp, ancho=1.1)
        lz.texto(559, yy + 25, [Renglon("≡", 13, TEXTO_SECUNDARIO, True)], fondo=False)
        lz.forma("caja", 1050, yy + 8, 200, 34, [D(sale, 8.2)], borde="#9c9c9c")
        lz.linea([(1000, yy + 25), (1050, yy + 25)], ancho=1.1)
    yy = 604 + 3 * 62
    lz.forma("caja", 262, yy, 256, 34, [M("ColumnTransformer", 7.8)], borde=verde, fondo="#c7eee2")
    lz.forma("caja", 600, yy, 400, 34, [M("VectorAssembler", 7.8)], borde=CAPA["multidim"][0], fondo="#fbd9c7")
    lz.forma("caja", 1050, yy, 200, 34, [T(f"{c['columnas_transformadas']} columnas", 9)], borde="#9c9c9c")
    lz.texto(50, yy + 17, [D(f"misma matriz: diferencia\nmáxima {c['dif_spark']:.1e} con\nlas mismas medianas", 8)],
             alinear="left", vertical="center", fondo=False)

    # D. Modelos y evaluación
    seccion(858, 200, "D  Modelos (t16 y t17), validación y prueba")
    pr = _pr_auc_prueba()
    modelos = [("Línea base", "tasa histórica\nde la celda", "t16"), ("Logística", "class_weight\nbalanced", "t16"),
               ("Árbol (entropía)", "ganancia de\ninformación", "t17"), ("Random Forest", "200 árboles", "t17"),
               ("LightGBM", "boosting por\nhistogramas", "t17")]
    mejor = max(pr, key=pr.get)
    for (x, w), (nombre, det, tarea) in zip(repartir(50, 1200, 5, 18), modelos):
        es = nombre == mejor
        lz.forma("caja", x, 898, w, 104, [T(nombre, 10), D(f"{det} ({tarea})", 8.2),
                 Renglon(f"PR-AUC {pr[nombre]:.3f}", 9.4, TEXTO, True)], borde=verde,
                 fondo="#c7eee2" if es else BLANCO, grosor=2.4 if es else 1.3)
    lz.texto(50, 1014, [D("Hiperparámetros con la validación de B; el árbol usa entropía (como ID3). Prueba: bootstrap "
                          "por días de la diferencia contra la línea base, IC 95%.", 8.6),
                        D("t34: matriz de confusión, accuracy, precision, recall y F1 en el corte de alto + crítico "
                          "(metricas_umbral.csv).", 8.6)], alinear="left", vertical="top", fondo=False)

    # E. Salidas y uso
    seccion(1078, 140, "E  Salidas y uso")
    salidas = [("artefacto", "probabilidades_\nmodelos.parquet", "p de los 5 modelos por\ncelda y día", True),
               ("caja", "Niveles (t18, t19)", "calibración y cortes\npor temporada", listo("niveles")),
               ("caja", "Ruteo (t21, t22)", "largo × (1 + λ · riesgo)\nλ = 1 por omisión", True),
               ("caja", "App (t24)", "mapa de niveles y\nruta segura", listo("app")),
               ("artefacto", "modelos/*.joblib", "SHAP (t20) y\nla app", True)]
    cajas = [lz.forma(tipo, x, 1112, w, 92, [T(t, 9.2), D(d, 8.2)], borde=verde, punteada=not ok)
             for (x, w), (tipo, t, d, ok) in zip(repartir(50, 1200, 5, 30), salidas)]
    flechas_en_fila(lz, cajas[:4])
    lz.texto(30, 1236, [D("Librerías: " + _versiones(["pandas", "numpy", "scikit-learn", "lightgbm", "pyspark", "scipy",
                                                      "statsmodels", "networkx", "matplotlib"]), 8.6)],
             alinear="left", fondo=False)
    return lz


# ---------------------------------------------------------------- principal

DIAGRAMAS = [arquitectura_general, despliegue, flujo_etl, crisp_dm, kdd, arquitectura_ml]


def main() -> int:
    DIR_FIGURAS.mkdir(parents=True, exist_ok=True)
    DIR_DRAWIO.mkdir(parents=True, exist_ok=True)
    c = cifras()
    problemas = []
    for hacer in DIAGRAMAS:
        lz = hacer(c)
        png = DIR_FIGURAS / f"{lz.nombre}.png"
        problemas += dibujar_png(lz, png)
        dibujar_drawio(lz, DIR_DRAWIO / f"{lz.nombre}.drawio")
        print(f"Guardado {png.relative_to(cfg.RAIZ)} y docs/diagramas/{lz.nombre}.drawio")
    pendientes = [p for p in ESTADO if not listo(p)]
    print("Piezas con borde punteado (sin archivo todavía): " + (", ".join(pendientes) if pendientes else "ninguna"))
    if problemas:
        print(f"\n{len(problemas)} problemas de acomodo:")
        for p in problemas:
            print("  " + p)
        return 1
    print("Revisión de acomodo: ningún texto se sale de su caja ni se encima.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
