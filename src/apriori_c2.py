"""S3 tarea 15 · Reglas de asociacion con Apriori sobre el cubo C2 (P6 §18, reglas de asociacion).

Pregunta (docs/analisis_cubos.md, C2): ¿que fallas aparecen juntas en la misma celda y la misma semana?

Transacciones: cada fila del cubo C2 (dw.mv_c2_coocurrencia_celda_semana, exportado a
data/processed/olap/cubo_c2_coocurrencia_celda_semana.csv) es una celda H3 en una semana ISO de 2023 con al menos un
evento; sus articulos son las familias que se reportaron (bache, coladera, desazolve, encharcamiento, fuga, socavon,
otra_drenaje). Se quitan las semanas 15 a 17 (12 al 30 de abril): ahi falta la captura de SACMEX y la canasta queda
incompleta.

Metodo: mlxtend.frequent_patterns.apriori (soporte minimo 1%) y association_rules (confianza minima 30%); se
ordenan por lift. Lift = confianza / soporte del consecuente: cuantas veces mas probable es el consecuente cuando
aparece el antecedente que en una celda-semana cualquiera (lift 1 = independencia).

Control por permutacion: las celdas con muchas fallas tienen de todo, y eso por si solo infla el lift (una celda
activa reporta baches y fugas casi todas las semanas sin que una cosa tenga que ver con la otra). Para separar ese
efecto se arma la rejilla completa celda x semana y, dentro de cada celda, se barajan al azar las semanas de cada
familia (N_PERMUTACIONES veces). Eso conserva cuantas semanas reporta cada celda cada familia, pero rompe la
coincidencia en la misma semana. lift_controlado = lift real en la rejilla / lift medio de las permutaciones: si es
mayor que 1, las familias aparecen juntas en la misma semana mas de lo que explica la actividad de la celda.

Salidas
    data/processed/apriori_reglas.csv     reglas con soporte, confianza, lift y lift controlado por celda
    docs/figuras/apriori_1_reglas.png

Uso: python src/apriori_c2.py     (segundos)
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from mlxtend.frequent_patterns import apriori, association_rules
from mlxtend.preprocessing import TransactionEncoder

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402
from estilo_graficas import COLOR_FAMILIA, SERIES, TEXTO_SECUNDARIO, aplicar_estilo, guardar  # noqa: E402

ARCH_C2 = cfg.DIR_OLAP / "cubo_c2_coocurrencia_celda_semana.csv"
ARCH_REGLAS = cfg.DIR_PROCESSED / "apriori_reglas.csv"
SEMANAS_HUECO = (15, 16, 17)
SOPORTE_MIN = 0.01
CONFIANZA_MIN = 0.30
TOP = 15
N_PERMUTACIONES = 50
SEMILLA = 2023


def transacciones(excluir_hueco: bool = True) -> pd.DataFrame:
    """Matriz booleana celda-semana x familia, con el tipo de cronicidad de la celda (C5)."""
    c2 = pd.read_csv(ARCH_C2, encoding="utf-8")
    if excluir_hueco:
        c2 = c2[~c2["semana_iso"].isin(SEMANAS_HUECO)]
    canastas = c2["familias"].map(ast.literal_eval)
    te = TransactionEncoder()
    x = pd.DataFrame(te.fit(canastas).transform(canastas), columns=te.columns_, index=c2.index)
    x.attrs["celda"] = c2["celda_h3"].to_numpy()
    x.attrs["semana"] = c2["semana_iso"].to_numpy()
    x.attrs["celdas"] = c2["celda_h3"].nunique()
    return x


def rejilla(x: pd.DataFrame) -> tuple[np.ndarray, list[str]]:
    """Arreglo booleano celda x semana x familia con todas las semanas del ano (sin el hueco), con ceros."""
    celdas, ic = np.unique(x.attrs["celda"], return_inverse=True)
    semanas = [w for w in range(1, 53) if w not in SEMANAS_HUECO]
    iw = pd.Index(semanas).get_indexer(x.attrs["semana"])
    g = np.zeros((len(celdas), len(semanas), x.shape[1]), dtype=bool)
    g[ic, iw, :] = x.to_numpy()
    return g, list(x.columns)


def _lift_rejilla(g: np.ndarray, ia: list[int], ic: list[int]) -> float:
    a = g[:, :, ia].all(axis=2)
    c = g[:, :, ic].all(axis=2)
    return float((a & c).mean() / (a.mean() * c.mean()))


def lift_controlado(x: pd.DataFrame, r: pd.DataFrame, n: int = N_PERMUTACIONES, semilla: int = SEMILLA) -> pd.DataFrame:
    g, cols = rejilla(x)
    pos = {c: i for i, c in enumerate(cols)}
    idx = [([pos[i] for i in a], [pos[i] for i in c]) for a, c in zip(r["antecedents"], r["consequents"])]
    real = np.array([_lift_rejilla(g, ia, ic) for ia, ic in idx])
    rng = np.random.default_rng(semilla)
    perm = np.zeros((n, len(idx)))
    nc, nw, nf = g.shape
    for k in range(n):
        orden = np.argsort(rng.random((nc, nw, nf)), axis=1)      # barajar semanas por celda y familia
        gp = np.take_along_axis(g, orden, axis=1)
        perm[k] = [_lift_rejilla(gp, ia, ic) for ia, ic in idx]
    r = r.copy()
    r["lift_rejilla"] = real
    r["lift_permutado"] = perm.mean(axis=0)
    r["lift_controlado"] = real / perm.mean(axis=0)
    r["p_permutacion"] = (1 + (perm >= real).sum(axis=0)) / (n + 1)
    return r


def reglas(x: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    frecuentes = apriori(x, min_support=SOPORTE_MIN, use_colnames=True)
    r = association_rules(frecuentes, metric="confidence", min_threshold=CONFIANZA_MIN)
    r = r[r["lift"] > 1].copy()
    r["antecedente"] = r["antecedents"].map(lambda s: " + ".join(sorted(s)))
    r["consecuente"] = r["consequents"].map(lambda s: " + ".join(sorted(s)))
    r["regla"] = r["antecedente"] + " → " + r["consecuente"]
    r["n_articulos"] = r["antecedents"].map(len) + r["consequents"].map(len)
    r = lift_controlado(x, r)
    r = r.sort_values(["lift", "support"], ascending=False).reset_index(drop=True)
    cols = ["regla", "antecedente", "consecuente", "n_articulos", "antecedent support", "consequent support", "support",
            "confidence", "lift", "conviction", "lift_rejilla", "lift_permutado", "lift_controlado", "p_permutacion"]
    return frecuentes, r[cols]


def soporte_familias(x: pd.DataFrame) -> pd.Series:
    return x.mean().sort_values(ascending=False)


def fig_reglas(r: pd.DataFrame, n: int = TOP):
    t = r.head(n).iloc[::-1]
    fig, ax = plt.subplots(figsize=(10.5, 6.6))
    yy = np.arange(len(t))
    ax.hlines(yy, t[["lift", "lift_controlado"]].min(axis=1), t[["lift", "lift_controlado"]].max(axis=1),
              color="#d0d0d0", linewidth=1.2)
    ax.scatter(t["lift_controlado"], yy, s=44, facecolor="white", edgecolor=SERIES[1], linewidth=1.6, zorder=3,
               label="lift controlado por la actividad de la celda (permutación de semanas)")
    ax.scatter(t["lift"], yy, s=30 + 900 * t["support"], color=SERIES[0], edgecolor="white", linewidth=1.2, zorder=3,
               label="lift de Apriori (tamaño = soporte)")
    for y, (_, f) in zip(yy, t.iterrows()):
        ax.text(max(f["lift"], f["lift_controlado"]) + 0.08, y, f"conf. {100 * f['confidence']:.0f}%, "
                f"sop. {100 * f['support']:.1f}%", va="center", fontsize=7.5, color=TEXTO_SECUNDARIO)
    ax.axvline(1, color=TEXTO_SECUNDARIO, linewidth=0.8)
    ax.text(1.01, len(t) - 0.4, "independencia", fontsize=8, color=TEXTO_SECUNDARIO)
    ax.set_yticks(yy, t["regla"], fontsize=8.5)
    ax.set_xlim(min(0.8, t["lift_controlado"].min() - 0.1), max(t["lift"].max(), t["lift_controlado"].max()) + 1.0)
    ax.set_xlabel("lift")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="upper center", bbox_to_anchor=(0.3, -0.1), ncol=1, fontsize=8)
    mediana = t["lift_controlado"].median()
    mejor = t.loc[t["lift_controlado"].idxmax()]
    ax.set_title(f"Gran parte del lift viene de que las celdas activas reportan de todo: descontando la actividad de "
                 f"cada celda,\nel lift baja a {mediana:.1f} (mediana); la regla que se sostiene es "
                 f"{mejor['regla']} ({mejor['lift_controlado']:.1f})", fontsize=10.5)
    return fig


def main() -> None:
    aplicar_estilo()
    pd.set_option("display.width", 240, "display.max_colwidth", 70)
    x = transacciones()
    print(f"Transacciones (celda-semana con al menos un evento, sin las semanas {SEMANAS_HUECO[0]} a "
          f"{SEMANAS_HUECO[-1]}): {len(x):,} de {x.attrs['celdas']:,} celdas")
    print("\nSoporte de cada familia:")
    print(soporte_familias(x).round(3).to_string())
    frecuentes, r = reglas(x)
    print(f"\nConjuntos frecuentes (soporte >= {SOPORTE_MIN}): {len(frecuentes)}; reglas con confianza >= "
          f"{CONFIANZA_MIN} y lift > 1: {len(r)}")
    cols = ["regla", "support", "confidence", "lift", "lift_permutado", "lift_controlado", "p_permutacion"]
    print(f"\nTop {TOP} por lift (control con {N_PERMUTACIONES} permutaciones de semanas dentro de cada celda):")
    print(r.head(TOP)[cols].round(3).to_string(index=False))
    print(f"\nReglas del top {TOP} con lift controlado > 1: {int((r.head(TOP)['lift_controlado'] > 1).sum())} de "
          f"{min(TOP, len(r))}; de todas: {int((r['lift_controlado'] > 1).sum())} de {len(r)}")
    print("\nReglas de 2 articulos (las mas faciles de leer), por lift controlado:")
    print(r[r["n_articulos"] == 2].sort_values("lift_controlado", ascending=False)[cols].round(3)
          .head(12).to_string(index=False))
    enc = r[r["antecedente"].str.contains("encharcamiento")]
    print("\nReglas con encharcamiento en el antecedente:")
    print(enc[cols].round(3).to_string(index=False) if len(enc) else "  ninguna con estos umbrales")
    r.to_csv(ARCH_REGLAS, index=False, encoding="utf-8")
    f = fig_reglas(r)
    guardar(f, "apriori_1_reglas")
    plt.close(f)
    print(f"\nGuardado {ARCH_REGLAS.name} y apriori_1_reglas.png")


if __name__ == "__main__":
    main()
