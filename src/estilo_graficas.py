"""Estilo comun de las graficas de matplotlib (paleta validada, ejes discretos, marcas delgadas).

Uso en notebooks:
    from estilo_graficas import aplicar_estilo, SERIES, SECUENCIAL, guardar
    aplicar_estilo()
"""

from __future__ import annotations

from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap

# Paleta categorica en orden fijo (no se cicla; mas de 8 series se agrupan en "otro")
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
# Un color fijo por familia de falla, para que la familia tenga el mismo color en todas las graficas
COLOR_FAMILIA = {
    "fuga": SERIES[0], "bache": SERIES[1], "desazolve": SERIES[2], "coladera": SERIES[3],
    "encharcamiento": SERIES[6], "socavon": SERIES[7], "otra_drenaje": SERIES[5], "otro": "#9c9c9c",
}
# Rampa secuencial azul (claro = poco, oscuro = mucho)
PASOS_AZUL = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
SECUENCIAL = LinearSegmentedColormap.from_list("azul", PASOS_AZUL)
# Niveles de riesgo ordinales (bajo a critico) en la misma rampa, sin el paso mas claro
COLOR_NIVEL = {"bajo": "#84b9f3", "medio": "#338ced", "alto": "#1b64be", "critico": "#0e3d7e"}

TEXTO = "#191919"
TEXTO_SECUNDARIO = "#666666"
REJILLA = "#e5e5e5"

DIR_FIGURAS = Path(__file__).resolve().parents[1] / "docs" / "figuras"


def aplicar_estilo() -> None:
    mpl.rcParams.update({
        "figure.dpi": 110, "savefig.dpi": 160, "savefig.bbox": "tight",
        "font.size": 10, "axes.titlesize": 11, "axes.titleweight": "bold", "axes.titlelocation": "left",
        "axes.edgecolor": REJILLA, "axes.labelcolor": TEXTO_SECUNDARIO, "axes.grid": True,
        "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True,
        "grid.color": REJILLA, "grid.linewidth": 0.8,
        "xtick.color": TEXTO_SECUNDARIO, "ytick.color": TEXTO_SECUNDARIO,
        "lines.linewidth": 2, "axes.prop_cycle": mpl.cycler(color=SERIES),
        "legend.frameon": False, "text.color": TEXTO,
    })


def guardar(fig, nombre: str) -> Path:
    DIR_FIGURAS.mkdir(parents=True, exist_ok=True)
    ruta = DIR_FIGURAS / f"{nombre}.png"
    fig.savefig(ruta)
    return ruta


def barras(ax, etiquetas, valores, color=SERIES[0], horizontal=False, fmt="{:,.0f}", etiquetar=True):
    """Barras delgadas con separacion y etiqueta de valor discreta al final de cada barra."""
    if horizontal:
        b = ax.barh(etiquetas, valores, color=color, height=0.7, edgecolor="white", linewidth=1)
        ax.grid(axis="y", visible=False)
    else:
        b = ax.bar(etiquetas, valores, color=color, width=0.7, edgecolor="white", linewidth=1)
        ax.grid(axis="x", visible=False)
    if etiquetar:
        ax.bar_label(b, labels=[fmt.format(v) for v in valores], padding=2, fontsize=8, color=TEXTO_SECUNDARIO)
    return b


plt.rcParams["axes.unicode_minus"] = False
